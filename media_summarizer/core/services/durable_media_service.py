"""
Durable library persistence — the use-case layer of task-240/220.

Every user save goes through :func:`save_media_for_user`, which creates or reuses
exactly one ``user_media`` row. This is the write half of Option A
(``docs/research/task-218-durable-media-library-persistence/README.md`` §4.3).

Since task-220 (Phase 3) the API *reads* this table too, which changed the
failure contract of the save path: a save whose durable row is missing is a save
the user cannot see, so it now fails the request instead of being swallowed. The
Phase-1 ``try_save_media_for_user`` wrapper that absorbed those failures is gone.

Failure policy, straight from §6.5 and from the incident that motivated the whole
benchmark:

- The **save path** (:func:`save_media_for_user`) logs ``durable_media.write_failed``
  at ERROR and re-raises. That event is alarmed
  (``infrastructure/terraform/modules/platform/durable_media_alerts.tf``). A
  durable write that fails silently is precisely how a library loses rows for two
  months without anyone noticing, so it is never swallowed here.
- The **mirror path** (:func:`mirror_job`) logs the same alarmed event but does
  not raise. It only refreshes a denormalised snapshot; failing the pipeline over
  a status hint would trade a cosmetic staleness for a real processing failure.
  The caller decides which contract applies.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Sequence

from media_summarizer.core.models.processing_job import JobStatus, ProcessingJob
from media_summarizer.core.models.user_media import (
    StoredFile,
    UserMediaRecord,
    UserMediaStatus,
    new_media_item_id,
)
from media_summarizer.core.services.folder_service import ensure_default_folder
from media_summarizer.utils import database_async
from media_summarizer.utils import user_media as user_media_store
from media_summarizer.utils.language_codes import normalize_language_code
from media_summarizer.utils.logging_config import log_event

logger = logging.getLogger(__name__)

# The single alarmed event name. Both the API save path and the worker mirror
# emit it, and durable_media_alerts.tf filters it on every log group, so a
# failure is visible wherever it happens.
EVENT_WRITE_FAILED = "durable_media.write_failed"
EVENT_CREATED = "durable_media.created"
EVENT_SKIPPED = "durable_media.skipped"


class DurableMediaWriteError(RuntimeError):
    """The durable library row could not be written."""


# Pipeline status -> library status. Deliberately lossy: the three in-flight
# pipeline stages collapse into one "processing", because the library only needs
# to know whether the entry is usable. The fine-grained stages stay in the
# expirable processing_jobs row, which is the only place they belong.
_JOB_STATUS_TO_LIBRARY_STATUS = {
    JobStatus.PENDING: UserMediaStatus.PENDING,
    JobStatus.EXTRACTING: UserMediaStatus.PROCESSING,
    JobStatus.TRANSCRIBING: UserMediaStatus.PROCESSING,
    JobStatus.SUMMARIZING: UserMediaStatus.PROCESSING,
    JobStatus.COMPLETED: UserMediaStatus.READY,
    JobStatus.FAILED: UserMediaStatus.FAILED,
    # A cancelled job will never produce artifacts, so from the library's point of
    # view the entry is as unusable as a failed one. The reason why lives in the
    # job row for as long as it exists.
    JobStatus.CANCELLED: UserMediaStatus.FAILED,
}


def map_job_status(status: Optional[JobStatus]) -> Optional[UserMediaStatus]:
    """Project a pipeline status onto the library status, or None if unknown.

    Returning None rather than guessing keeps ``processing_status`` honest: an
    unmapped pipeline state is *no information*, and AC #7 requires the attribute
    to be genuinely nullable.
    """
    if status is None:
        return None
    return _JOB_STATUS_TO_LIBRARY_STATUS.get(status)


async def _resolve_folder_id(user_id: str, folder_id: Optional[str]) -> Optional[str]:
    """Fall back to the user's default folder so a row is always navigable.

    Best-effort: if the folder lookup fails, the row is still saved without a
    folder rather than the save being lost. An unfiled item is a small annoyance;
    a dropped save is the bug this table exists to prevent.
    """
    if folder_id:
        return folder_id
    try:
        default_folder = await ensure_default_folder(user_id)
        return default_folder.id
    except Exception as exc:  # noqa: BLE001 - never fail a save over a folder
        logger.warning(
            "Could not resolve default folder for user %s: %s", user_id, exc
        )
        return None


async def save_media_for_user(
    *,
    user_id: str,
    media_key: str,
    title: Optional[str] = None,
    title_label_key: Optional[str] = None,
    creator_name: Optional[str] = None,
    source_url: Optional[str] = None,
    source_platform: Optional[str] = None,
    media_type: Optional[str] = None,
    duration_seconds: Optional[int] = None,
    thumbnail_url: Optional[str] = None,
    language: Optional[str] = None,
    folder_id: Optional[str] = None,
    job_id: Optional[str] = None,
    processing_status: Optional[UserMediaStatus] = UserMediaStatus.PENDING,
    origin_url: Optional[str] = None,
    stored_files: Sequence[StoredFile] = (),
) -> str:
    """Persist the durable library row for a save. Returns its ``media_item_id``.

    Every call represents a distinct user save and therefore creates a fresh
    opaque id. Pipeline idempotence remains separate and keyed by ``media_key``.

    ``title`` and ``title_label_key`` are the two halves of one decision made by
    `derive_stored_title`: a real title, or the key of the label the app renders
    with the save date (task-400). Exactly one of them is set.

    ``stored_files`` are the files the user sent with this save, already at their
    canonical keys (task-641): the row is what serves and purges them.

    Raises:
        DurableMediaWriteError: the row could not be written. Callers on the save
            path must decide whether to fail the request; the failure is already
            logged and alarmed by the time this is raised.
    """
    if not (user_id or "").strip() or not (media_key or "").strip():
        exc = ValueError("user_id and media_key are required to save media")
        log_event(
            logger,
            logging.ERROR,
            EVENT_WRITE_FAILED,
            f"Cannot create a durable media row: {exc}",
            user_id=user_id,
            media_key=media_key,
            job_id=job_id,
            reason="invalid_identity",
        )
        raise DurableMediaWriteError(str(exc))

    # This common save path covers URLs, shared text, podcasts and uploads,
    # including deduplicated saves. Never consult the profile again to choose
    # this entry's language after its creation.
    user = await database_async.get_user_by_id(user_id)
    if user is None:
        raise DurableMediaWriteError("Cannot save media without its owner")
    reading_language = normalize_language_code(user.reading_language)
    media_item_id = new_media_item_id()

    resolved_folder_id = await _resolve_folder_id(user_id, folder_id)
    now = datetime.now(timezone.utc)
    record = UserMediaRecord(
        user_id=user_id,
        media_item_id=media_item_id,
        media_key=media_key,
        reading_language=reading_language,
        title=title,
        title_label_key=title_label_key,
        creator_name=creator_name,
        source_url=source_url,
        source_platform=source_platform,
        media_type=media_type,
        duration_seconds=duration_seconds,
        thumbnail_url=thumbnail_url,
        language=language,
        folder_id=resolved_folder_id,
        origin_url=origin_url,
        stored_files=list(stored_files),
        saved_at=now,
        updated_at=now,
        processing_status=processing_status,
        last_job_id=job_id,
    )

    try:
        stored = await user_media_store.create(record)
    except Exception as exc:  # noqa: BLE001 - every failure mode must be alarmed
        log_event(
            logger,
            logging.ERROR,
            EVENT_WRITE_FAILED,
            f"Durable user_media write failed: {exc}",
            user_id=user_id,
            media_key=media_key,
            media_item_id=media_item_id,
            job_id=job_id,
            error_type=type(exc).__name__,
            exc_info=True,
        )
        raise DurableMediaWriteError(
            f"Durable user_media write failed for {media_item_id}"
        ) from exc

    log_event(
        logger,
        logging.INFO,
        EVENT_CREATED,
        "Durable user_media save created",
        user_id=user_id,
        media_item_id=media_item_id,
        media_key=media_key,
        job_id=job_id,
        folder_id=resolved_folder_id,
    )
    return stored.media_item_id


async def user_holds_media(
    *,
    user_id: str,
    media_key: str,
    exclude_media_item_id: Optional[str] = None,
) -> bool:
    """Does this user already have this content in their library?

    The question the audio quota asks before debiting (task-281). It is *not* the
    question the global idempotence ledger answers: that one says whether the
    pipeline still has work to do, for everybody at once, while this one is
    scoped to a single owner and ignores processing entirely. A media the user
    already holds costs them nothing to file again, whether or not a job runs.

    Scoped to the user and to nothing else: every folder and every processing
    status counts as held, because the rule is about owning the
    content, not about where it was filed. Soft-deleted rows do not count -- a
    user who deleted an item no longer holds it, so re-saving it debits again.

    ``exclude_media_item_id`` is the save currently being made. The durable row
    is written before the quota gate runs (task-218 §4.3), so without excluding
    it every save would find itself and never debit anything. The underlying read
    is strongly consistent, so the row a save wrote a moment earlier is visible
    to the save that follows it.

    Fails *open* (returns False, so the caller debits): the lookup hits the table
    the save path just wrote to successfully, so an error here is close to
    impossible, and the failure mode that must not exist is a quota anyone can
    open by making a read fail.
    """
    media_key = (media_key or "").strip()
    if not (user_id or "").strip() or not media_key:
        return False

    try:
        records = await user_media_store.list_for_user_by_media_key(user_id, media_key)
    except Exception as exc:  # noqa: BLE001 - never fail a save over a quota read
        log_event(
            logger,
            logging.WARNING,
            "durable_media.holds_lookup_failed",
            f"Could not establish whether the user already holds the media: {exc}",
            user_id=user_id,
            media_key=media_key,
            error_type=type(exc).__name__,
        )
        return False

    return any(
        record.media_item_id != exclude_media_item_id for record in records
    )


async def charge_reused_content(
    *,
    user_id: str,
    media_key: str,
    media_item_id: str,
    ledger_row: Optional[Dict[str, Any]],
) -> None:
    """Charge a save of content another account already had processed (rule 12).

    The pipeline being skipped is not the same statement as the save being free:
    an account saving a media processed for somebody else is debited the settled
    value of that processing (its collection, transcription or parsing), as if it
    had been done for it, without any provider call — plus the preview and the
    translation in this save's reading language when they already exist, which this
    save then reuses (rule 12 of the task-547 decision,
    ``budget_guard.charge_content_reuse``). In another language they do not exist
    yet: they are generated for this save and paid on their real calls.

    Free when this account already holds the content, in any folder (task-281):
    re-filing is organising, not processing.

    Refused like a new processing when the month does not cover the value: the row
    this save created is withdrawn and :class:`BudgetRefusedError` reaches the
    endpoint, which answers with the typed refusal. The value is charged once per
    save: the operation is the save's own library id. ``ledger_row`` is the
    content's ``media_idempotence`` row, which keeps that value.
    """
    # Imported here so that the library reads, which load this module everywhere,
    # do not load the budget ledger with it.
    from media_summarizer.core.services import beta_budget, budget_guard
    from media_summarizer.core.services.budget_guard import BudgetRefusedError

    if await user_holds_media(
        user_id=user_id,
        media_key=media_key,
        exclude_media_item_id=media_item_id,
    ):
        log_event(
            logger,
            logging.INFO,
            "budget.reuse_already_held",
            "User already holds this deduplicated media; the save is free",
            user_id=user_id,
            media_key=media_key,
            media_item_id=media_item_id,
        )
        await beta_budget.observe(
            user_id, outcome="reused", operation_id=media_item_id, components=["refile"],
        )
        return

    reading_language: Optional[str] = None
    try:
        record = await user_media_store.get_user_media(user_id, media_item_id)
        reading_language = record.reading_language if record is not None else None
    except Exception as exc:  # noqa: BLE001 - the import value still applies
        log_event(
            logger,
            logging.WARNING,
            "budget.reuse_language_unreadable",
            "Library row unreadable; the reuse is charged its import only",
            user_id=user_id,
            media_item_id=media_item_id,
            error_type=type(exc).__name__,
        )

    try:
        charged = await budget_guard.charge_content_reuse(
            user_id,
            media_item_id=media_item_id,
            ledger_row=ledger_row,
            reading_language=reading_language,
        )
    except BudgetRefusedError:
        await withdraw_refused_save(user_id=user_id, media_item_id=media_item_id)
        raise
    log_event(
        logger,
        logging.INFO,
        "budget.reuse_charged",
        "Save of content processed for another account charged its value",
        user_id=user_id,
        media_key=media_key,
        media_item_id=media_item_id,
        charged_nano_eur=charged,
    )


async def withdraw_refused_save(*, user_id: str, media_item_id: str) -> None:
    """Take back the library row of a save the budget refused. Best effort.

    The row is written before the content is known to be a duplicate (task-218
    §4.3); a refused save must not leave it behind as an entry the user never got.
    """
    try:
        await user_media_store.mark_deleted(
            user_id=user_id, media_item_id=media_item_id, grace_days=0
        )
    except Exception as exc:  # noqa: BLE001 - the refusal still reaches the client
        log_event(
            logger,
            logging.WARNING,
            "budget.refused_save_withdraw_failed",
            "Could not withdraw the library row of a refused save",
            user_id=user_id,
            media_item_id=media_item_id,
            error_type=type(exc).__name__,
        )


def media_duration_seconds(job: ProcessingJob) -> Optional[float]:
    """The media's own length as the pipeline established it, or None.

    Two keys carry it, both named `audio_duration_seconds`:

    - ``transcription_metadata``: the length of the audio Deepgram processed
      (its ``metadata.duration``), so the measured length of every podcast,
      upload, voice note, reel and caption-less clip it transcribed;
    - ``extraction_metadata``: the length a platform reported before any
      transcription (yt-dlp on the TikTok direct-media path).

    Nothing else is a media length. A transcript that did not come from audio
    (article, post, document, photo, native captions) has no duration here, and
    None is what tells the app to show none rather than a guess.
    """
    for metadata in (job.transcription_metadata, job.extraction_metadata):
        if not isinstance(metadata, dict):
            continue
        try:
            seconds = float(metadata.get("audio_duration_seconds") or 0)
        except (TypeError, ValueError):
            continue
        if seconds > 0:
            return seconds
    return None


def display_attributes_from_job(job: ProcessingJob) -> Dict[str, Any]:
    """The content metadata a job carries, as durable-row attributes.

    Shared by the worker mirror and by a deduplicated save, because both answer
    the same question -- what does this content actually look like -- and a save
    that skipped the pipeline has nothing but what was known at submission time
    (often no title at all, just the label key the app draws, no creator, no
    cover) until this is applied.

    Only non-empty values are returned, so a job that does not know a field
    cannot blank out what another one resolved. That is also what keeps a generic
    title correct: a job with no title of its own leaves ``title`` unset and the
    row's ``title_label_key`` keeps being the thing the app renders.
    """
    attributes: Dict[str, Any] = {}
    for source_attr, target_attr in (
        ("title", "title"),
        ("creator_name", "creator_name"),
        ("source_url", "source_url"),
        ("source_platform", "source_platform"),
        ("media_type", "media_type"),
        ("media_image", "thumbnail_url"),
    ):
        value = getattr(job, source_attr, None)
        if value:
            attributes[target_attr] = value

    # The media's own length, not any of the job's *processing* durations:
    # job.total_duration and job.transcription_duration are how long the pipeline
    # took and must never end up here. Copied onto the row because the job
    # expires and the row is what the detail screen falls back to.
    duration = int(media_duration_seconds(job) or 0)
    if duration > 0:
        attributes["duration_seconds"] = duration
    return attributes


async def _provision_review_blurb(*, user_id: str, media_item_id: str) -> None:
    """Give a deduplicated save the source preview its row would otherwise never get.

    A duplicate runs no job, so the completion event that normally queues the blurb
    (``workers/events/media_completed_worker``) fired long ago — for another user's
    row, or for an earlier save of this same user. Nothing else was ever going to
    look at this row, which is how a save ended up announced as ``ready`` with no
    card on it, or announced as unavailable while the content had one elsewhere
    (task-391).

    Both cases are handled by ``trigger_review_blurb_generation``: this user already
    has the content's artifact, and it is copied onto the new row; or they have never
    held this content, and a generation is queued under their own scope.

    Imported locally because ``review_blurb_service`` imports this module for
    :func:`resolve_content_transcript`.

    Swallows everything. The strict part of the finalisation is the status write; a
    preview that could not be provisioned must not turn a successful save into a 500,
    and ``scripts/backfill_review_blurbs.py`` picks up whatever this missed.
    """
    try:
        from media_summarizer.core.services.review_blurb_service import (
            trigger_review_blurb_generation,
        )

        await trigger_review_blurb_generation(user_id, media_item_id)
    except Exception as exc:  # noqa: BLE001 - a preview never fails a save
        log_event(
            logger,
            logging.WARNING,
            "review_blurb.trigger_failed",
            "Failed to provision the review_blurb of a deduplicated save (non-fatal)",
            user_id=user_id,
            media_item_id=media_item_id,
            error_type=type(exc).__name__,
        )


async def finalize_deduplicated_save(
    *,
    user_id: str,
    media_item_id: str,
    processing_status: UserMediaStatus,
    content_job: Optional[ProcessingJob],
) -> Optional[str]:
    """Make a save of already-known content arrive complete.

    A duplicate does not run a job for the newly created library row, so the
    normal worker mirror will never update it. Four things therefore happen
    here, and nowhere else:

    1. the terminal ``processing_status`` is persisted. This write is strict,
       unlike :func:`mirror_attributes`: returning a successful response while
       the row still says ``pending`` would leave the client polling work that
       will never happen;
    2. the content's real title, creator and cover replace the placeholder the
       submission derived, because they are what the reused content is actually
       called (task-390);
    3. the transcript is submitted for indexing under *this* save's id, since an
       Algolia record is keyed by the save and this one has none yet;
    4. the source preview is provisioned for *this* row (task-391), copied from
       the content's existing artifact or generated for a user who has never held
       this content.

    ``content_job`` is the job that processed the content and may belong to
    another user; when it is ``None`` the job has expired or could not be read,
    and the status is still persisted from what the ledger said. Its id is
    returned only when ownership can be proved, so a foreign job never becomes a
    pointer on the caller's library row.
    """
    owned_job_id: Optional[str] = None
    if content_job is not None and content_job.user_id == user_id:
        owned_job_id = content_job.id

    attributes: Dict[str, Any] = {"processing_status": processing_status}
    if content_job is not None:
        attributes.update(display_attributes_from_job(content_job))
    if owned_job_id:
        attributes["last_job_id"] = owned_job_id

    try:
        updated = await user_media_store.update_attributes(
            user_id=user_id,
            media_item_id=media_item_id,
            attributes=attributes,
        )
    except Exception as exc:  # noqa: BLE001 - save-path failures are alarmed
        log_event(
            logger,
            logging.ERROR,
            EVENT_WRITE_FAILED,
            f"Durable duplicate finalization failed: {exc}",
            user_id=user_id,
            media_item_id=media_item_id,
            error_type=type(exc).__name__,
            exc_info=True,
        )
        raise DurableMediaWriteError(
            f"Durable duplicate finalization failed for {media_item_id}"
        ) from exc

    if not updated:
        log_event(
            logger,
            logging.ERROR,
            EVENT_WRITE_FAILED,
            "Durable row disappeared before duplicate finalization",
            user_id=user_id,
            media_item_id=media_item_id,
            reason="missing_row",
        )
        raise DurableMediaWriteError(
            f"Durable row missing during duplicate finalization for {media_item_id}"
        )

    # Both of the following need the content to be readable, which is exactly what
    # a READY status backed by a live job means: the transcript the index and the
    # preview both read hangs off that job.
    if processing_status == UserMediaStatus.READY and content_job is not None:
        # Imported here so a module every worker loads does not require the
        # indexing queue to be configured just to read a library row.
        from media_summarizer.core.services.search_index_dispatch import (
            enqueue_transcript_indexing,
        )

        await enqueue_transcript_indexing(
            media_item_id=media_item_id,
            user_id=user_id,
            job_id=content_job.id,
        )
        await _provision_review_blurb(user_id=user_id, media_item_id=media_item_id)

    return owned_job_id


@dataclass(frozen=True)
class ContentTranscript:
    """Where one content's text lives, and what reading it needs to know.

    Addressed by the content and by nothing else: it is read off the global
    ``media_idempotence`` row of a ``media_key``, which carries no user id and is
    outside the scope of any account purge. That is the whole point (task-432) —
    a transcript is deduplicated across accounts, so naming it on the job row of
    whichever account happened to submit first made the text of a shared media
    disappear the day that account was deleted.

    ``job_id`` is the content job, kept for correlation: the log line of a
    translation dispatch, the prefix an object purge sweeps. It may name a job that
    expired or that belongs to another account, so **nothing may read it to find a
    transcript** — this object already is the answer.

    ``media_type`` and ``source_platform`` come from the caller's own library row,
    which has carried them since the save was written. They classify the text for
    rendering (``_detect_source_format``) and name the platform in a translation
    request; neither is pipeline state.
    """

    media_key: str
    transcript_s3_key: str
    job_id: Optional[str] = None
    source_language: Optional[str] = None
    media_type: Optional[str] = None
    source_platform: Optional[str] = None


async def resolve_content_transcript(
    record: UserMediaRecord,
) -> Optional[ContentTranscript]:
    """Where the text of this save's content lives, or ``None`` if it has none.

    The one read path for a transcript location (task-432): the global content
    ledger, never a job row. Every caller that needs the text goes through here —
    raw content, artifact generation and therefore the digests — so none of them
    depends on a job row of another account surviving.

    ``None`` is a normal answer and means "there is no readable text for this
    content": an ingestion still running, one that produced nothing, or a content
    whose objects have been purged. Callers distinguish those cases from the
    library row's own status, which is the only honest source for it
    (``artifact_service._is_still_being_ingested``).

    Library reads must not call this. Invariant I3 stands: whether a save is
    visible, named and organised never depends on the pipeline.
    """
    if record is None or not record.media_key:
        return None

    from media_summarizer.utils import media_idempotence

    try:
        ledger = await media_idempotence.already_processed(record.media_key)
    except Exception as exc:  # noqa: BLE001 - an unreadable ledger is not a 500
        logger.warning(
            "Could not load content ledger for %s: %s", record.media_key, exc
        )
        return None

    transcript_s3_key = media_idempotence.transcript_s3_key_of(ledger)
    if not transcript_s3_key:
        return None

    job_id = str((ledger or {}).get("job_id") or "") or None
    return ContentTranscript(
        media_key=record.media_key,
        transcript_s3_key=transcript_s3_key,
        job_id=job_id,
        source_language=media_idempotence.source_language_of(ledger),
        media_type=record.media_type,
        source_platform=record.source_platform,
    )


async def resolve_pipeline_job(
    record: UserMediaRecord,
    *,
    content_job_id: Optional[str] = None,
) -> Optional[ProcessingJob]:
    """The processing job behind a library row, as *enrichment only*.

    What it answers: how far the pipeline got, what the provider said, what the
    author wrote under the media, when the media was published. Every one of those
    is detail that only ever lived on a job row, and every caller here treats
    ``None`` as a normal outcome — a job is allowed to expire under a row that
    stays (invariant I3).

    What it must never answer: **where the transcript is**. That is
    :func:`resolve_content_transcript`, and keeping a second source for it is what
    made a shared media unreadable the moment the account whose job produced it was
    erased (task-432).

    ``content_job_id`` comes from the content ledger the caller already read, so
    this costs one ``GetItem`` and not a second ledger round-trip. Without one, the
    row's own ``last_job_id`` is tried and ownership-checked: a pointer that
    resolves to somebody else's job tells this caller nothing.
    """
    if record is None:
        return None

    from media_summarizer.utils import database_async

    if content_job_id:
        try:
            job = await database_async.get_processing_job_by_id(content_job_id)
        except Exception as exc:  # noqa: BLE001 - a dead job is not an error here
            logger.warning("Could not load content job %s: %s", content_job_id, exc)
        else:
            if job is not None:
                return job

    if record.last_job_id and record.last_job_id != content_job_id:
        try:
            job = await database_async.get_processing_job_by_id(record.last_job_id)
        except Exception as exc:  # noqa: BLE001 - a dead job is not an error here
            logger.warning("Could not load direct job %s: %s", record.last_job_id, exc)
        else:
            if job is not None and job.user_id == record.user_id:
                return job
    return None


async def mirror_attributes(
    *,
    user_id: str,
    media_item_id: str,
    attributes: Dict[str, Any],
) -> bool:
    """Best-effort refresh of denormalised attributes on an existing row.

    Never raises: a stale snapshot is a display detail, and the pipeline must not
    fail because a hint could not be refreshed. Failures still emit the alarmed
    event so "best-effort" does not mean "invisible".
    """
    if not media_item_id or not attributes:
        return False

    try:
        return await user_media_store.update_attributes(
            user_id=user_id,
            media_item_id=media_item_id,
            attributes=attributes,
        )
    except Exception as exc:  # noqa: BLE001 - best-effort by contract
        log_event(
            logger,
            logging.ERROR,
            EVENT_WRITE_FAILED,
            f"Durable user_media attribute mirror failed: {exc}",
            user_id=user_id,
            media_item_id=media_item_id,
            attributes=sorted(attributes.keys()),
            error_type=type(exc).__name__,
            exc_info=True,
        )
        return False


async def mirror_job(job: ProcessingJob) -> bool:
    """Push a content job's state onto every save that shares its media key.

    Without this, ``processing_status`` would freeze at ``pending`` forever and
    metadata the pipeline discovers late (a YouTube title, an audio duration)
    would never reach the durable record — hollowing out AC #5 while technically
    satisfying it at creation time.

    The job id is copied only to rows owned by the job's user. Other users still
    receive the content status and metadata, while resolving the transcript via
    ``media_key``; this keeps the global processing identity from becoming a
    cross-account pointer on their rows.
    """
    if not job or not job.user_id:
        return False

    # Metadata the pipeline resolves after the save (a YouTube title, the real
    # media type, the artwork), plus the status projection.
    attributes: Dict[str, Any] = display_attributes_from_job(job)

    library_status = map_job_status(job.status)
    if library_status is not None:
        attributes["processing_status"] = library_status

    updated = False
    seen: set[tuple[str, str]] = set()

    # Update the initiating save first. This remains reliable during rollout
    # even before the new GSI has finished backfilling.
    if job.media_item_id:
        direct_attributes = {**attributes, "last_job_id": job.id}
        updated = await mirror_attributes(
            user_id=job.user_id,
            media_item_id=job.media_item_id,
            attributes=direct_attributes,
        )
        seen.add((job.user_id, job.media_item_id))

    if not job.media_key:
        return updated

    try:
        records = await user_media_store.list_by_media_key(job.media_key)
    except Exception as exc:  # noqa: BLE001 - direct mirror already succeeded
        logger.warning("Could not fan out media_key %s: %s", job.media_key, exc)
        return updated

    for record in records:
        target = (record.user_id, record.media_item_id)
        if target in seen:
            continue
        target_attributes = dict(attributes)
        if record.user_id == job.user_id:
            target_attributes["last_job_id"] = job.id
        refreshed = await mirror_attributes(
            user_id=record.user_id,
            media_item_id=record.media_item_id,
            attributes=target_attributes,
        )
        updated = refreshed or updated
        seen.add(target)

    return updated
