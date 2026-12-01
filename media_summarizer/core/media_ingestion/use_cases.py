"""Application use-cases for media ingestion."""

from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import replace

from media_summarizer.core.media_ingestion.conversation import (
    format_conversation,
    format_text_message,
    message_lines,
)
from media_summarizer.core.media_ingestion.domain import (
    ConversationMessageKind,
    IngestionOutcome,
    IngestSharedContentCommand,
    IngestUrlCommand,
    MediaFamily,
    MediaType,
    ResolveContext,
    ResolvedMedia,
    SharedContentType,
    SourcePlatform,
)
from media_summarizer.core.media_ingestion.errors import (
    DEFAULT_INVALID_URL_MESSAGE,
    FeedAddressNotAPage,
    InvalidUrlError,
    MediaIngestionError,
    ResolutionError,
)
from media_summarizer.core.media_ingestion.ports import SubmissionOrchestratorPort
from media_summarizer.core.media_ingestion.router import ResolverRoute, ResolverRouter
from media_summarizer.core.media_ingestion.title_derivation import (
    first_markdown_heading,
    first_sentence,
    select_title,
)
from media_summarizer.core.services.media_identity import (
    derive_media_identity,
    generate_account_scoped_media_key,
    generate_media_key,
)
from media_summarizer.utils.logging_config import log_event

logger = logging.getLogger(__name__)

#: A run of horizontal whitespace *inside* a line -- collapsed, because it says
#: nothing. Anchored on a non-space so leading indentation (a list, a quoted
#: block) survives.
_HORIZONTAL_RUN_RE = re.compile(r"(?<=\S)[ \t\u00a0]{2,}")
#: Three or more newlines read exactly like two.
_EXCESS_BLANK_LINES_RE = re.compile(r"\n{3,}")


def _normalize_shared_text(raw_text: str) -> str:
    """Shared note text, with its lines kept (task-380).

    This used to collapse *every* whitespace run into a single space, newlines
    included, which had two consequences a note cannot afford: the whole note
    became one paragraph, and `first_sentence` no longer saw the first line --
    the very line its author wrote as its title. So only horizontal runs are
    collapsed here, and blank-line runs are capped.
    """
    unified = (raw_text or "").replace("\r\n", "\n").replace("\r", "\n")
    lines = [_HORIZONTAL_RUN_RE.sub(" ", line).rstrip() for line in unified.split("\n")]
    return _EXCESS_BLANK_LINES_RE.sub("\n\n", "\n".join(lines)).strip()


def _share_locator(
    *,
    source_platform: str,
    share_type: str,
    content_hash: str,
    owner_user_id: str | None = None,
) -> str:
    """The deterministic locator a shared payload is identified by.

    ``owner_user_id`` is what keeps a shared **file** private (task-393): a voice
    note someone shares is content of theirs, so its identity carries the account
    and two users sharing identical bytes get two medias, two transcriptions and
    two sets of artifacts. Shared *text* keeps an unscoped locator — it is not a
    file upload, and its mutualisation is decided elsewhere.

    A locator built with an owner is keyed through
    ``generate_account_scoped_media_key``, never through ``generate_media_key``: once
    the locator is hashed, the prefix is the only readable trace left of the scoping
    (task-403).
    """
    owner_scope = (owner_user_id or "").strip()
    scope = f"{owner_scope}/" if owner_scope else ""
    return f"share://{source_platform}/{share_type}/{scope}{content_hash}"


class IngestUrlUseCase:
    """
    Orchestrates the media ingestion core flow.

    Flow:
    1) canonicalize and derive media identity
    2) route URL to classification + resolver through central router
    3) resolve media payload via routed resolver
    4) submit processing via orchestrator port
    """

    def __init__(
        self,
        *,
        router: ResolverRouter,
        orchestrator: SubmissionOrchestratorPort,
    ) -> None:
        self._router = router
        self._orchestrator = orchestrator

    async def execute(self, command: IngestUrlCommand) -> IngestionOutcome:
        raw_url = (command.request.url or "").strip()
        if not raw_url:
            raise InvalidUrlError(DEFAULT_INVALID_URL_MESSAGE)

        try:
            normalized_url, media_key = derive_media_identity(raw_url)
        except ValueError as exc:
            raise InvalidUrlError(DEFAULT_INVALID_URL_MESSAGE) from exc

        # A page the reader's browser drew (the extension's `page_html`) is HTML,
        # whatever its address suggests: `linkedin.com/feed` is a page, not a feed.
        route = self._router.route(
            normalized_url, rendered_page=bool(command.request.page_html)
        )

        resolve_context = ResolveContext(
            command=command,
            normalized_url=normalized_url,
            media_key=media_key,
            classification=route.classification,
        )

        if route.classification.source_platform is SourcePlatform.RSS:
            resolved = await self._resolve_feed_address(route, resolve_context)
        else:
            resolved = await self._resolve(route, resolve_context)

        return await self._orchestrator.submit(command=command, resolved=resolved)

    async def _resolve_feed_address(
        self, feed_route: ResolverRoute, context: ResolveContext
    ) -> ResolvedMedia:
        """Read a feed-looking address as a page first; what it serves decides.

        The feed criterion reads the address only (`/feed`, `.xml`, `feeds.`).
        `linkedin.com/feed` shared from the app was taken for a feed: the podcast
        worker tried it for ten minutes, then failed it as "the source could not
        be reached" (2026-11-23). An HTML answer now makes it a page -- here a
        sign-in wall, which fails as one. Any other answer keeps the feed route.
        """
        page_route = self._router.route(context.normalized_url, rendered_page=True)
        try:
            resolved = await self._resolve(
                page_route,
                replace(
                    context,
                    classification=page_route.classification,
                    feed_address=True,
                ),
            )
        except FeedAddressNotAPage:
            log_event(
                logger,
                logging.INFO,
                "media.ingest.feed_address_read",
                "Feed-looking address read as a feed",
                served="feed",
            )
            return await self._resolve(feed_route, context)
        log_event(
            logger,
            logging.INFO,
            "media.ingest.feed_address_read",
            "Feed-looking address served a page",
            served="page",
        )
        return resolved

    @staticmethod
    async def _resolve(route: ResolverRoute, context: ResolveContext) -> ResolvedMedia:
        try:
            return await route.resolver.resolve(context)
        except MediaIngestionError:
            raise
        except Exception as exc:
            raise ResolutionError(
                f"Resolver '{route.resolver.key}' failed: {exc}"
            ) from exc


class IngestSharedContentUseCase:
    """
    Orchestrates shared-content ingestion without URL classification.

    Flow:
    1) validate shared payload metadata from API/mobile
    2) derive deterministic locator + media key
    3) normalize into `ResolvedMedia`
    4) submit through the shared orchestrator port
    """

    def __init__(
        self,
        *,
        orchestrator: SubmissionOrchestratorPort,
    ) -> None:
        self._orchestrator = orchestrator

    async def execute(
        self,
        command: IngestSharedContentCommand,
    ) -> IngestionOutcome:
        request = command.request
        source_platform = request.source_platform
        share_type = request.share_type

        if share_type == SharedContentType.TEXT:
            normalized_text = _normalize_shared_text(request.text or "")
            if not normalized_text:
                raise ResolutionError("Shared text payload is empty.")

            content_hash = hashlib.sha256(
                f"{source_platform.value}:text:{normalized_text}".encode("utf-8")
            ).hexdigest()
            locator = _share_locator(
                source_platform=source_platform.value,
                share_type=share_type.value,
                content_hash=content_hash,
            )
            resolved = ResolvedMedia(
                media_key=generate_media_key(locator),
                normalized_url=locator,
                media_family=MediaFamily.TEXT,
                media_type=MediaType.SHARED_TEXT,
                source_platform=source_platform,
                resolver_key="shared.text",
                raw_text=normalized_text,
                # Shared text carries no metadata at all, so the note's own
                # opening line is the title (task-266): the same rule X already
                # applies to a post body. The heading candidate comes first
                # because a note written in Markdown opens with `# Launch plan`,
                # and `first_sentence` would keep the `#` verbatim (task-380).
                title=select_title(
                    [
                        first_markdown_heading(normalized_text),
                        first_sentence(normalized_text),
                    ]
                ),
                # No cover and no creator, by construction rather than by
                # omission: there is no provider to ask and the sharer is the
                # user themselves (task-302 §4, row 7). The tile renders its
                # media-type icon and drops its second line.
                cover_url=None,
                creator_name=None,
                metadata={
                    "share_type": share_type.value,
                    "resolver_key": "shared.text",
                    "media_family": MediaFamily.TEXT.value,
                    "media_type": MediaType.SHARED_TEXT.value,
                    "source_platform": source_platform.value,
                    "content_hash": content_hash,
                },
            )
            return await self._orchestrator.submit(command=command, resolved=resolved)

        if share_type == SharedContentType.AUDIO:
            content_hash = (request.content_hash or "").strip().lower()
            staged_audio_s3_key = (request.staged_audio_s3_key or "").strip()
            if not content_hash:
                raise ResolutionError("Shared audio content hash is required.")
            if not staged_audio_s3_key:
                raise ResolutionError("Shared audio staging key is required.")

            locator = _share_locator(
                source_platform=source_platform.value,
                share_type=share_type.value,
                content_hash=content_hash,
                owner_user_id=command.user.user_id,
            )
            resolved = ResolvedMedia(
                # Account-scoped identity, declared as such: a shared voice note is
                # a file this account sent (task-403).
                media_key=generate_account_scoped_media_key(locator),
                normalized_url=locator,
                media_family=MediaFamily.AUDIO,
                media_type=MediaType.AUDIO_FILE,
                source_platform=source_platform,
                resolver_key="shared.audio",
                # No title here on purpose: the orchestrator derives it from
                # `metadata["original_name"]` below, and a WhatsApp voice note
                # whose name is `PTT-20260817-WA0003.opus` legitimately falls
                # through to the "Voice note — <date>" label (task-266).
                #
                # No cover and no creator either, and deliberately so: reading an
                # ID3 `APIC`/`artist` tag would need `mutagen` in the runtime and
                # only ever pays off for a ripped podcast episode, which already
                # has real artwork through the podcast path (task-302 §11).
                audio_s3_key=staged_audio_s3_key,
                metadata={
                    "share_type": share_type.value,
                    "resolver_key": "shared.audio",
                    "media_family": MediaFamily.AUDIO.value,
                    "media_type": MediaType.AUDIO_FILE.value,
                    "source_platform": source_platform.value,
                    "content_hash": content_hash,
                    "content_mime_type": request.content_mime_type,
                    "original_name": request.original_name,
                    "content_size_bytes": request.content_size_bytes,
                    "audio_duration_seconds": int(request.audio_duration_seconds or 0),
                },
            )
            return await self._orchestrator.submit(command=command, resolved=resolved)

        if share_type == SharedContentType.CONVERSATION:
            return await self._submit_conversation(command)

        raise ResolutionError("Unsupported shared content type.")

    async def _submit_conversation(
        self, command: IngestSharedContentCommand
    ) -> IngestionOutcome:
        """A selection of messages, saved as one media (see ``conversation``).

        Its identity is the whole selection, scoped to the account: the voice notes
        in it are files this account sent (task-393), and the texts are part of the
        same exchange. With no voice note the text is complete here and stored as a
        note's is; with any, the Deepgram worker transcribes them and assembles it.
        """
        request = command.request
        source_platform = request.source_platform
        messages = request.conversation
        content_hash = (request.content_hash or "").strip().lower()
        if not messages:
            raise ResolutionError("Shared conversation has no message.")
        if not content_hash:
            raise ResolutionError("Shared conversation content hash is required.")

        locator = _share_locator(
            source_platform=source_platform.value,
            share_type=SharedContentType.CONVERSATION.value,
            content_hash=content_hash,
            owner_user_id=command.user.user_id,
        )
        texts = [
            m.text or "" for m in messages if m.kind == ConversationMessageKind.TEXT
        ]
        has_voice = any(m.kind == ConversationMessageKind.VOICE for m in messages)
        # The first words of the exchange name it, as a note's first line does. A
        # selection opening on voice notes is named from its first text, and one
        # made of voice notes only falls through to the "Shared note" label.
        first_text = next((lines[0] for t in texts if (lines := message_lines(t))), None)
        metadata = {
            "share_type": SharedContentType.CONVERSATION.value,
            "resolver_key": "shared.conversation",
            "media_family": MediaFamily.TEXT.value,
            "media_type": MediaType.SHARED_TEXT.value,
            "source_platform": source_platform.value,
            "content_hash": content_hash,
            "message_count": len(messages),
        }
        resolved = ResolvedMedia(
            media_key=generate_account_scoped_media_key(locator),
            normalized_url=locator,
            media_family=MediaFamily.TEXT,
            media_type=MediaType.SHARED_TEXT,
            source_platform=source_platform,
            resolver_key="shared.conversation",
            raw_text=(
                None
                if has_voice
                else format_conversation(format_text_message(t) for t in texts)
            ),
            conversation=messages if has_voice else (),
            title=select_title([first_sentence(first_text)]) if first_text else None,
            cover_url=None,
            creator_name=None,
            metadata=metadata,
        )
        return await self._orchestrator.submit(command=command, resolved=resolved)
