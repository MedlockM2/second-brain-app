"""Default URL classifier adapter for media ingestion."""

from __future__ import annotations

import ipaddress
import logging
import os
import re
from urllib.parse import parse_qs, urlsplit

from media_summarizer.core.media_ingestion.domain import (
    ClassifiedUrl,
    MediaFamily,
    SourcePlatform,
)
from media_summarizer.core.media_ingestion.errors import (
    DEFAULT_INVALID_URL_MESSAGE,
    DEFAULT_UNSUPPORTED_URL_MESSAGE,
    InvalidUrlError,
    UnsupportedUrlError,
)
from media_summarizer.core.media_ingestion.ports import UrlClassifierPort
from media_summarizer.core.services.media_identity import (
    AUDIO_URL_EXTENSIONS as _AUDIO_EXTENSIONS,
)
from media_summarizer.core.services.media_identity import (
    PLATFORM_HOSTS,
    MediaSourceType,
    classify_source_type,
    spotify_path_segments,
)

logger = logging.getLogger(__name__)

#: The short hosts, kept here because they change how a *path* is validated, not
#: which source type the URL has: their path is an opaque redirect code.
_YOUTUBE_SHORT_HOSTS = {"youtu.be", "www.youtu.be"}
_TIKTOK_SHORT_HOSTS = {"vm.tiktok.com", "vt.tiktok.com"}
_SUPPORTED_SCHEMES = {"http", "https"}
_FORBIDDEN_HOSTS = {"localhost"}
_DEFAULT_BLOCKED_DOMAINS = {
    "malware.test",
    "phishing.test",
    "localhost.localdomain",
}
_UNSUPPORTED_SCHEME_MESSAGE = (
    "Unsupported URL scheme. Only http:// and https:// are allowed."
)
_UNSUPPORTED_HOST_MESSAGE = "Unsupported URL host."
_UNSAFE_URL_FORMAT_MESSAGE = "Unsupported unsafe URL format."
_BLOCKED_DOMAIN_MESSAGE = "Blocked URL host by safety policy."
_MAX_URL_LENGTH = 2048
_HOST_LABEL_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")

#: The hosts each platform is recognised by, published for `share_targets.py`.
#:
#: Derived from the source-type table in `core/services/media_identity.py`, which
#: is the single place a host is attached to a platform (task-392). This mapping
#: only translates that table into the `SourcePlatform` vocabulary the API and the
#: share showcase speak.
#:
#: The paywall used to list the platforms it accepts as prose retyped in eleven
#: translation catalogues, and that prose had drifted from this table: it
#: advertised Instagram photo posts, which the worker refused at the time, and
#: never mentioned WhatsApp, `music.youtube.com`, `twitter.com` or the short
#: TikTok links. Publishing the table is what lets the showcase be *derived* from
#: what decides acceptance instead of being maintained beside it.
#:
#: Platforms with no host of their own are absent on purpose: `WHATSAPP` arrives
#: as a share rather than a link, `WEB` is the terminal fallback for any host,
#: `DIRECT_URL` is decided by the path extension below, and `UNKNOWN` is a
#: sentinel. `share_targets.py` decides which of those are worth offering.
RECOGNISED_HOSTS: dict[SourcePlatform, frozenset[str]] = {
    SourcePlatform.SPOTIFY: PLATFORM_HOSTS[MediaSourceType.SPOTIFY],
    SourcePlatform.APPLE_PODCASTS: PLATFORM_HOSTS[MediaSourceType.APPLE_PODCASTS],
    SourcePlatform.DEEZER: PLATFORM_HOSTS[MediaSourceType.DEEZER],
    SourcePlatform.YOUTUBE: PLATFORM_HOSTS[MediaSourceType.YOUTUBE],
    SourcePlatform.INSTAGRAM: PLATFORM_HOSTS[MediaSourceType.INSTAGRAM],
    SourcePlatform.TIKTOK: PLATFORM_HOSTS[MediaSourceType.TIKTOK],
    SourcePlatform.X: PLATFORM_HOSTS[MediaSourceType.X],
    SourcePlatform.REDDIT: PLATFORM_HOSTS[MediaSourceType.REDDIT],
    SourcePlatform.FACEBOOK: PLATFORM_HOSTS[MediaSourceType.FACEBOOK],
}

#: Path extensions that turn any URL into a direct audio import. Published for
#: the same reason: the list the showcase names has to be the list the
#: classifier reads.
AUDIO_URL_EXTENSIONS: tuple[str, ...] = _AUDIO_EXTENSIONS


def _parse_domain_set(raw_value: str) -> frozenset[str]:
    domains: set[str] = set()
    for entry in (raw_value or "").split(","):
        candidate = entry.strip().lower().strip(".")
        if candidate:
            domains.add(candidate)
    return frozenset(domains)


_BLOCKED_DOMAIN_SUFFIXES = frozenset(_DEFAULT_BLOCKED_DOMAINS).union(
    _parse_domain_set(os.environ.get("INGEST_URL_BLOCKED_DOMAINS", ""))
)
_ALLOWED_DOMAIN_SUFFIXES = _parse_domain_set(
    os.environ.get("INGEST_URL_ALLOWED_DOMAINS", "")
)


def _path_segments(path: str) -> tuple[str, ...]:
    return tuple(segment for segment in path.split("/") if segment)


def _host_has_invalid_pattern(host: str) -> bool:
    if not host or host.startswith(".") or host.endswith(".") or ".." in host:
        return True
    if len(host) > 253:
        return True
    labels = host.split(".")
    return any(not _HOST_LABEL_RE.match(label) for label in labels)


def _host_matches_domain_suffix(host: str, domain: str) -> bool:
    return host == domain or host.endswith(f".{domain}")


def _host_is_blocked_by_policy(host: str) -> bool:
    if any(
        _host_matches_domain_suffix(host, allowed_domain)
        for allowed_domain in _ALLOWED_DOMAIN_SUFFIXES
    ):
        return False
    return any(
        _host_matches_domain_suffix(host, blocked_domain)
        for blocked_domain in _BLOCKED_DOMAIN_SUFFIXES
    )


def _host_is_forbidden(host: str) -> bool:
    if host in _FORBIDDEN_HOSTS:
        return True
    try:
        parsed_host = ipaddress.ip_address(host)
    except ValueError:
        return False
    return (
        parsed_host.is_private
        or parsed_host.is_loopback
        or parsed_host.is_link_local
        or parsed_host.is_reserved
        or parsed_host.is_multicast
        or parsed_host.is_unspecified
    )


# The podcast worker resolves one episode to its audio; each platform resolver
# refuses a link that names none. A show is a podcast's page -- the equivalent of a
# channel -- and is read as a web page: until 2026-12-01 it went to the worker and
# failed as a vanished media although the show was there.


def _is_spotify_episode_path(path: str) -> bool:
    segments = spotify_path_segments(path)
    return len(segments) >= 2 and segments[0] == "episode"


def _is_apple_podcast_episode(path: str, query_params: dict[str, list[str]]) -> bool:
    """`/podcast/<slug>/id<show>?i=<episode>`: the episode is the `i` parameter."""
    episode_ids = query_params.get("i") or []
    return "podcast" in _path_segments(path) and any(
        value.strip() for value in episode_ids
    )


def _is_deezer_episode_path(path: str) -> bool:
    segments = _path_segments(path)
    return "episode" in segments[:-1]


def _is_youtube_video_path(
    *,
    host: str,
    path: str,
    query_params: dict[str, list[str]],
) -> bool:
    if host in _YOUTUBE_SHORT_HOSTS:
        return bool(_path_segments(path))
    if path == "/watch":
        return bool((query_params.get("v") or [""])[0].strip())
    return (
        path.startswith("/shorts/")
        or path.startswith("/live/")
        or path.startswith("/embed/")
    )


def _is_instagram_video_path(path: str) -> bool:
    return (
        path.startswith("/reel/")
        or path.startswith("/p/")
        or path.startswith("/tv/")
    )


def _is_tiktok_video_path(*, host: str, path: str) -> bool:
    # An unexpanded share link: the path is an opaque redirect code, so nothing
    # here can tell what it points at. Accept it and let the worker, which
    # follows the redirect through yt-dlp, find out.
    if host in _TIKTOK_SHORT_HOSTS:
        return bool(_path_segments(path))
    return (path.startswith("/@") and "/video/" in path) or path.startswith("/t/")


def _is_reddit_thread_path(*, host: str, path: str) -> bool:
    """A thread, or a share link Reddit resolves to one (TASK-633).

    ``/r/<sub>/comments/<id>/…`` and ``/comments/<id>`` on the Reddit hosts, the
    app's share links ``/r/<sub>/s/<code>``, and ``redd.it/<id>``. A subreddit,
    a user page or a search is not a thread.
    """
    parts = _path_segments(path)
    if host == "redd.it":
        return len(parts) == 1
    if len(parts) >= 2 and parts[0] == "comments":
        return True
    return len(parts) >= 4 and parts[0] == "r" and parts[2] in {"comments", "s"}


#: What a Facebook link points at (TASK-636): a video goes to the video actors and
#: is transcribed, a post to the posts actor with its images and comments.
FACEBOOK_VIDEO = "video"
FACEBOOK_POST = "post"


def facebook_link_kind(*, host: str, path: str, query_params: dict[str, list[str]]) -> str | None:
    """``FACEBOOK_VIDEO``, ``FACEBOOK_POST``, or ``None`` for a link that is neither.

    Videos: ``/reel/<id>``, ``/watch/?v=<id>``, ``/<x>/videos/…``,
    ``fb.watch/<code>``, and the app's share links ``/share/r/`` and ``/share/v/``.
    Posts: ``/<x>/posts/…``, ``/permalink.php``, ``/story.php``,
    ``/groups/<x>/posts|permalink/<id>``, ``/photo/?fbid=``, ``/photo.php?fbid=``,
    ``/<x>/photos/…``, and every other share link: ``/share/p/``, a share link
    with a letter not seen yet, and one with none (``/share/<code>/``, refused on
    2026-11-24 although the posts actor reads it). A page, a profile or a group on
    its own, a story, an event, the marketplace and every other path are ``None``:
    the classifier reads them as web pages.
    """
    parts = tuple(segment.lower() for segment in _path_segments(path))
    has = lambda key: bool((query_params.get(key) or [""])[0].strip())  # noqa: E731
    if host == "fb.watch":
        return FACEBOOK_VIDEO if len(parts) == 1 else None
    if not parts:
        return None
    head = parts[0]
    if head == "share":
        # The share button's links: the letter, when there is one, says what the
        # code points at. Whatever it points at, the posts actor follows the code
        # (a photo to its post) and hands a video post to the video actors.
        if len(parts) >= 3:
            return FACEBOOK_VIDEO if parts[1] in ("r", "v") else FACEBOOK_POST
        return FACEBOOK_POST if len(parts) == 2 else None
    if head == "reel":
        return FACEBOOK_VIDEO if len(parts) >= 2 else None
    if head == "watch":
        return FACEBOOK_VIDEO if has("v") else None
    if head in ("permalink.php", "story.php"):
        return FACEBOOK_POST if has("story_fbid") else None
    if head in ("photo", "photo.php"):
        return FACEBOOK_POST if has("fbid") else None
    if head == "groups":
        return FACEBOOK_POST if len(parts) >= 4 and parts[2] in ("posts", "permalink") else None
    if head in ("stories", "events", "marketplace"):
        return None
    if len(parts) >= 3 and parts[1] == "videos":
        return FACEBOOK_VIDEO
    if len(parts) >= 3 and parts[1] in ("posts", "photos"):
        return FACEBOOK_POST
    return None


def _is_x_post_path(path: str) -> bool:
    parts = _path_segments(path)
    if len(parts) >= 3 and parts[0] == "i" and parts[1] == "status":
        return parts[2].isdigit()
    if len(parts) >= 4 and parts[0] == "i" and parts[1] == "web" and parts[2] == "status":
        return parts[3].isdigit()
    return len(parts) >= 3 and parts[1] == "status" and parts[2].isdigit()


def _log_safety_decision(
    *,
    decision: str,
    reason: str,
    scheme: str,
    host: str,
) -> None:
    logger.info(
        "ingestion_url_safety_decision",
        extra={
            "decision": decision,
            "reason": reason,
            "scheme": scheme,
            "host": host,
        },
    )


def _web_page() -> ClassifiedUrl:
    """A web page: any other http(s) page, and a platform's page no worker serves.

    The second is a channel, a profile, a playlist, a search, a music track, a
    link of a shape not seen yet. A link is refused for its safety only, never for its shape
    (owner decision of 2026-11-30, after a Facebook share link the posts actor
    reads had been refused): a list of the shapes a platform serves is always one
    shape behind. What the reader gets decides instead -- the page as the
    extension saw it, the page the site serves, or, when the site serves its
    sign-in or consent page, a failed import (`core/web_page.access_challenge`,
    `sign_in_redirect`): never that page summarised as what the user saved.
    """
    return ClassifiedUrl(
        media_family=MediaFamily.ARTICLE,
        source_platform=SourcePlatform.WEB,
        resolver_key="article.default",
    )


class RuleBasedUrlClassifier(UrlClassifierPort):
    """
    Deterministic URL classifier.

    Two questions, answered in order. **What kind of source is this URL?** is not
    answered here: `classify_source_type` owns it, so the canonical URL policy and
    this routing table cannot disagree about a host (task-392). What is answered
    here is **what the pipeline does with that source type** -- which family, which
    platform, which resolver. A platform's link goes to its worker when the path is
    one that worker serves, and is read as a web page otherwise (`_web_page`).
    """

    def classify(self, normalized_url: str, *, rendered_page: bool = False) -> ClassifiedUrl:
        """`rendered_page`: the browser drew this URL as an HTML page, so it is no feed."""
        url = (normalized_url or "").strip()
        if not url:
            raise InvalidUrlError(DEFAULT_INVALID_URL_MESSAGE)
        if len(url) > _MAX_URL_LENGTH:
            raise InvalidUrlError(DEFAULT_INVALID_URL_MESSAGE)

        try:
            split = urlsplit(url)
        except ValueError as exc:
            raise InvalidUrlError(DEFAULT_INVALID_URL_MESSAGE) from exc

        scheme = (split.scheme or "").lower()
        host = (split.hostname or "").lower()
        path = (split.path or "/").lower()
        query_params = parse_qs(split.query, keep_blank_values=True)
        try:
            _ = split.port
        except ValueError as exc:
            raise InvalidUrlError(DEFAULT_INVALID_URL_MESSAGE) from exc

        if scheme not in _SUPPORTED_SCHEMES:
            _log_safety_decision(
                decision="deny",
                reason="unsupported_scheme",
                scheme=scheme,
                host=host,
            )
            raise UnsupportedUrlError(_UNSUPPORTED_SCHEME_MESSAGE)
        if not host:
            _log_safety_decision(
                decision="deny",
                reason="missing_host",
                scheme=scheme,
                host=host,
            )
            raise InvalidUrlError(DEFAULT_INVALID_URL_MESSAGE)
        if split.username or split.password:
            _log_safety_decision(
                decision="deny",
                reason="user_info_not_allowed",
                scheme=scheme,
                host=host,
            )
            raise UnsupportedUrlError(_UNSAFE_URL_FORMAT_MESSAGE)
        if _host_has_invalid_pattern(host):
            _log_safety_decision(
                decision="deny",
                reason="invalid_host_pattern",
                scheme=scheme,
                host=host,
            )
            raise InvalidUrlError(DEFAULT_INVALID_URL_MESSAGE)
        if _host_is_forbidden(host):
            _log_safety_decision(
                decision="deny",
                reason="forbidden_host_or_ip",
                scheme=scheme,
                host=host,
            )
            raise UnsupportedUrlError(_UNSUPPORTED_HOST_MESSAGE)
        if _host_is_blocked_by_policy(host):
            _log_safety_decision(
                decision="deny",
                reason="blocked_domain_policy",
                scheme=scheme,
                host=host,
            )
            raise UnsupportedUrlError(_BLOCKED_DOMAIN_MESSAGE)

        _log_safety_decision(
            decision="allow",
            reason="passed_safety_checks",
            scheme=scheme,
            host=host,
        )

        source_type = classify_source_type(host=host, path=path)
        # The feed criterion reads the address only (`/feed`, `.xml`, `feeds.`); a
        # page the browser rendered as HTML settles it the other way.
        if rendered_page and source_type is MediaSourceType.FEED:
            source_type = MediaSourceType.WEB_ARTICLE

        if source_type is MediaSourceType.SPOTIFY:
            if not _is_spotify_episode_path(path):
                return _web_page()
            return ClassifiedUrl(
                media_family=MediaFamily.PODCAST,
                source_platform=SourcePlatform.SPOTIFY,
                resolver_key="podcast.default",
            )

        if source_type is MediaSourceType.APPLE_PODCASTS:
            if not _is_apple_podcast_episode(path, query_params):
                return _web_page()
            return ClassifiedUrl(
                media_family=MediaFamily.PODCAST,
                source_platform=SourcePlatform.APPLE_PODCASTS,
                resolver_key="podcast.default",
            )

        if source_type is MediaSourceType.DEEZER:
            if not _is_deezer_episode_path(path):
                return _web_page()
            return ClassifiedUrl(
                media_family=MediaFamily.PODCAST,
                source_platform=SourcePlatform.DEEZER,
                resolver_key="podcast.default",
            )

        if source_type is MediaSourceType.FEED:
            return ClassifiedUrl(
                media_family=MediaFamily.PODCAST,
                source_platform=SourcePlatform.RSS,
                resolver_key="podcast.default",
            )

        if source_type is MediaSourceType.YOUTUBE:
            if not _is_youtube_video_path(
                host=host,
                path=path,
                query_params=query_params,
            ):
                return _web_page()
            return ClassifiedUrl(
                media_family=MediaFamily.YOUTUBE,
                source_platform=SourcePlatform.YOUTUBE,
                resolver_key="youtube.default",
            )

        if source_type is MediaSourceType.INSTAGRAM:
            if not _is_instagram_video_path(path):
                return _web_page()
            return ClassifiedUrl(
                media_family=MediaFamily.SOCIAL_VIDEO,
                source_platform=SourcePlatform.INSTAGRAM,
                resolver_key="instagram.default",
            )

        if source_type is MediaSourceType.X:
            if not _is_x_post_path(path):
                return _web_page()
            return ClassifiedUrl(
                media_family=MediaFamily.ARTICLE,
                source_platform=SourcePlatform.X,
                resolver_key="x.default",
            )

        if source_type is MediaSourceType.REDDIT:
            if not _is_reddit_thread_path(host=host, path=path):
                return _web_page()
            return ClassifiedUrl(
                media_family=MediaFamily.ARTICLE,
                source_platform=SourcePlatform.REDDIT,
                resolver_key="reddit.default",
            )

        if source_type is MediaSourceType.FACEBOOK:
            # A video or a post goes to Apify, page sent by the extension or not
            # (TASK-636): Facebook shows AWS a login wall. Any other page is read
            # as the extension sent it, or ends at that wall.
            kind = facebook_link_kind(host=host, path=path, query_params=query_params)
            if kind is None:
                return _web_page()
            return ClassifiedUrl(
                media_family=MediaFamily.SOCIAL_VIDEO if kind == FACEBOOK_VIDEO else MediaFamily.ARTICLE,
                source_platform=SourcePlatform.FACEBOOK,
                resolver_key="facebook.default",
            )

        if source_type is MediaSourceType.TIKTOK:
            # A photo post has no audio track for the TikTok worker: its page is
            # read, caption and all, like any other TikTok page but a video.
            if not _is_tiktok_video_path(host=host, path=path):
                return _web_page()
            return ClassifiedUrl(
                media_family=MediaFamily.SOCIAL_VIDEO,
                source_platform=SourcePlatform.TIKTOK,
                resolver_key="tiktok.default",
            )

        if source_type is MediaSourceType.AUDIO_FILE:
            return ClassifiedUrl(
                media_family=MediaFamily.AUDIO,
                source_platform=SourcePlatform.DIRECT_URL,
                resolver_key="audio.default",
            )

        if source_type is MediaSourceType.WEB_ARTICLE:
            # A recognised type, reached on its own criterion (an http(s) page, no
            # platform host, no feed or media path) rather than by falling off the
            # end of the chain. `article.default` fetches the page before the
            # content identity is settled, so what "web article" means has to be a
            # decision and not a leftover (task-392).
            return _web_page()

        # Unreachable: every `MediaSourceType` member is answered above. Raising
        # rather than guessing is what makes a new member a compile-time-ish
        # failure instead of a silent article.
        raise UnsupportedUrlError(DEFAULT_UNSUPPORTED_URL_MESSAGE)
