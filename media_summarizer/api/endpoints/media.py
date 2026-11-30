"""
Media API endpoints.

Provides operations on media items (processing jobs from the user's perspective).
Supports URL ingestion, file upload (document parsing), status retrieval, and folder assignment via PATCH.

Upload: presigned PUT URL — binary never transits through this API. API Gateway
base64-encodes the request body into the Lambda event, so Lambda's 6 MiB
synchronous payload ceiling caps any HTTP body at 4 718 592 raw bytes; above that
the gateway answers `Request Entity Too Large` itself, before the request reaches
FastAPI, which made the upload size limits this module advertises unreachable.
Clients therefore ask `POST /api/media/upload-url` for a presigned PUT, send the
bytes straight to S3, and hand the resulting key to the ingestion endpoint. Same
pattern as `endpoints/bug_reports.py`.
"""

from __future__ import annotations

import base64
import binascii
import logging
import os
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import TYPE_CHECKING, Any, Dict, List, Optional
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field, field_validator

from media_summarizer.api.dependencies.auth import get_current_user
from media_summarizer.api.dependencies.media_access import get_media_for_user
from media_summarizer.api.models.media_contracts import (
    LEGACY_PROCESSING_JOB_STATUS_MAP,
)
from media_summarizer.api.models.media_contracts import (
    MediaItemContract as CanonicalMediaItemContract,
)
from media_summarizer.api.models.media_contracts import (
    MediaItemStatus as CanonicalMediaItemStatus,
)
from media_summarizer.api.models.media_contracts import (
    MediaStatusResponse as CanonicalMediaStatusResponse,
)
from media_summarizer.api.models.media_contracts import (
    MediaType as CanonicalMediaType,
)
from media_summarizer.api.models.media_contracts import (
    ProcessingJobContract as CanonicalProcessingJobContract,
)
from media_summarizer.api.models.media_contracts import (
    ProcessingJobLifecycleStatus as CanonicalJobLifecycle,
)
from media_summarizer.api.models.media_contracts import (
    ProcessingProgress as CanonicalProcessingProgress,
)
from media_summarizer.api.models.media_contracts import (
    ReviewBlurbStatus as CanonicalReviewBlurbStatus,
)
from media_summarizer.api.models.media_contracts import (
    SourcePlatform as CanonicalSourcePlatform,
)
from media_summarizer.api.models.media_contracts import (
    TranscriptInfo as CanonicalTranscriptInfo,
)
from media_summarizer.api.models.media_contracts import (
    TranscriptStatus as CanonicalTranscriptStatus,
)
from media_summarizer.core.media_ingestion.title_derivation import (
    MAX_TITLE_LENGTH,
    derive_stored_title,
    title_label_key_for_file_name,
)
from media_summarizer.core.models import MediaFailureCode, ProcessingJob
from media_summarizer.core.models.auth import AuthUser
from media_summarizer.core.models.media_artifact import MediaArtifactStatus
from media_summarizer.core.models.user_media import (
    ReviewBlurb,
    StoredFileKind,
    UserMediaRecord,
    UserMediaStatus,
)
from media_summarizer.core.ports.document_parser import DocumentFormat
from media_summarizer.core.services import (
    audio_duration_probe,
    beta_budget,
    budget_guard,
    cover_capture,
    folder_service,
    media_deletion_service,
    media_rename_service,
    media_search_service,
    stored_files,
)
from media_summarizer.core.services.artifact_service import (
    resolve_internal_review_blurb,
)
from media_summarizer.core.services.budget_guard import BudgetRefusedError, TextEstimate
from media_summarizer.core.services.durable_media_service import (
    media_duration_seconds,
    resolve_content_transcript,
    resolve_pipeline_job,
    save_media_for_user,
)
from media_summarizer.core.services.media_identity import (
    UploadedFileKind,
    generate_uploaded_file_media_key,
)
from media_summarizer.core.services.media_search_service import (
    DEFAULT_SORT_DIRECTION,
    SearchFilters,
    SortDirection,
)
from media_summarizer.core.services.raw_content_service import (
    DEFAULT_RAW_CONTENT_VARIANT,
    RawContentNotAvailableError,
    RawContentVariant,
    get_raw_content,
)
from media_summarizer.core.services.short_url_resolver import resolve_tiktok_short_link
from media_summarizer.core.services.transcript_translation import TranslationPayer
from media_summarizer.infrastructure.resolvers.linked_document_download import (
    LinkedDocumentTooLarge,
    LinkedDocumentUnreadable,
    download_linked_pdf,
)
from media_summarizer.utils import database_async, s3, sqs
from media_summarizer.utils.env import required_env
from media_summarizer.utils.language_codes import normalize_language_code
from media_summarizer.utils.logging_config import bind_log_context, log_event, reset_log_context

if TYPE_CHECKING:
    from media_summarizer.core.media_ingestion.domain import SharedContentType

router = APIRouter()
logger = logging.getLogger(__name__)

DEEPGRAM_TRANSCRIPTION_QUEUE = required_env("DEEPGRAM_TRANSCRIPTION_QUEUE")
DOCUMENT_PARSING_QUEUE = required_env("DOCUMENT_PARSING_QUEUE")
DOCUMENT_BUCKET = required_env("DOCUMENT_BUCKET")
AUDIO_BUCKET = required_env("AUDIO_BUCKET")

# Pre-signed URL validity for audio uploads (10 minutes)
AUDIO_PRESIGNED_URL_EXPIRATION = int(os.environ.get("AUDIO_PRESIGNED_URL_EXPIRATION", "600"))

# Upload size ceilings, one per kind of file (TASK-620). Fixed rather than read
# from the environment because `packages/core/src/types/upload.ts` mirrors them
# exactly, so that the app refuses before the network what the server refuses;
# an override here would only move where the rejection happens.
#
# Documents: what the parsers were sized for (task-91).
MAX_DOCUMENT_UPLOAD_SIZE_BYTES = 50 * 1024 * 1024
# Every audio -- imported, shared to the app, recorded -- has the same ceiling,
# owner decision of 2026-11-08. The product limit is the duration
# (`max_minutes_per_item` per plan, enforced on the probed duration); size only
# depends on the encoding, and 250 MB is about 240 min (the highest per-item
# ceiling) at 128 kbps. The Deepgram worker transcribes it in pull mode, so the
# file is never held in a Lambda's memory.
MAX_AUDIO_UPLOAD_SIZE_BYTES = 250 * 1024 * 1024

# Shared content limits (aligned with mobile client constants)
MAX_SHARED_TEXT_LENGTH = int(os.environ.get("MAX_SHARED_TEXT_LENGTH", "50000"))
# The address a shared selection came from. Browsers cap a URL far above this, but
# an address longer than 2 048 characters is not one a reader will ever follow.
MAX_SHARED_SOURCE_URL_LENGTH = 2048
SUPPORTED_SHARED_AUDIO_MIME_TYPES = frozenset([
    "audio/ogg",
    "audio/opus",
    "audio/mp4",
    "audio/mpeg",
    "audio/x-m4a",
    "audio/aac",
    "audio/wav",
    "audio/x-wav",
    "audio/flac",
    "audio/amr",
])

_AUDIO_EXTENSIONS = (".mp3", ".m4a", ".aac", ".ogg", ".wav", ".flac", ".opus", ".webm")

_SHARED_AUDIO_MIME_EXTENSIONS = {
    "audio/ogg": "ogg",
    "audio/opus": "opus",
    "audio/mp4": "m4a",
    "audio/mpeg": "mp3",
    "audio/x-m4a": "m4a",
    "audio/aac": "aac",
    "audio/wav": "wav",
    "audio/x-wav": "wav",
    "audio/flac": "flac",
    "audio/amr": "amr",
}

# Where a presigned PUT lands. The ingestion endpoint then copies the object to
# its canonical key -- `{job_id}/{file_name}` for a document, `{job_id}.{ext}` for
# an audio upload -- and drops the staged copy, so the workers and the deletion
# cascade keep resolving objects from the job id alone. What a client uploads and
# never submits expires through the lifecycle rule on this prefix
# (infrastructure/terraform/modules/platform/s3.tf).
UPLOAD_STAGING_PREFIX = "uploads"

# Presigned PUT validity: S3 checks it when the PUT starts, not when it ends, so
# a 250 MB audio started in time still completes over a slow connection; short
# enough that a URL read from a log later is worthless.
UPLOAD_PRESIGNED_URL_EXPIRATION = int(os.environ.get("UPLOAD_PRESIGNED_URL_EXPIRATION", "900"))

# Presigned GET validity for the pre-storage duration probe, which reads a few
# kilobytes of container header and trailer through Range requests.
UPLOAD_PROBE_URL_EXPIRATION = 300


class UploadTarget(str, Enum):
    """Which ingestion flow a staged upload is destined for.

    Decides the staging bucket, the accepted formats and the size ceiling, so one
    presigned-URL endpoint serves the three upload entrypoints without any of them
    re-deriving those rules.
    """

    DOCUMENT = "document"
    AUDIO = "audio"
    SHARED_AUDIO = "shared_audio"


class UploadFingerprintFailure(str, Enum):
    """Why S3 could not hand back an identity of the bytes a client uploaded.

    Stable values: they are logged and returned in ``X-Upload-Error-Code``, so a
    log search and a client branch keep meaning the same thing. Each member is a
    case where the value S3 reports is *not* a function of the body alone — see
    ``_upload_content_fingerprint``.
    """

    #: S3 reported neither an ETag nor an additional checksum for the object, or
    #: reported an ETag whose shape is not a digest we recognise.
    MISSING = "upload_fingerprint_missing"
    #: The ETag (or the only checksum stored) was computed over parts rather than
    #: over the whole body -- the `"<hex>-<n>"` shape of a multipart upload. Its
    #: value depends on how the transfer was split, so identical bytes can produce
    #: two different ones.
    MULTIPART = "upload_fingerprint_multipart"
    #: The object is encrypted with a key S3 manages for us (SSE-KMS, DSSE-KMS) or
    #: one the client supplied (SSE-C). The ETag is then an opaque digest of the
    #: ciphertext, not the MD5 of the plaintext, and no additional checksum was
    #: stored to fall back on.
    ENCRYPTED = "upload_fingerprint_encrypted"


@dataclass(frozen=True)
class StagedUpload:
    """An object a client PUT, once vouched for against the caller and the ceiling."""

    bucket: str
    key: str
    file_name: str
    size_bytes: int
    content_type: str
    #: Identity of the bytes, algorithm-labelled (`md5-<hex>`, `sha256-<hex>`).
    #: Comes from S3 -- this API never holds the body -- and is guaranteed to be a
    #: function of the content alone: `_resolve_staged_upload` refuses the
    #: submission rather than handing back a value that is not.
    content_fingerprint: str


#: An ETag or a checksum computed part by part carries a `-<part count>` suffix.
_COMPOSITE_DIGEST_RE = re.compile(r"-\d+$")

#: An ETag is the MD5 of the body only when S3 stored the object either in the
#: clear or under SSE-S3. `head_object` omits the field entirely for an unencrypted
#: object, hence the empty string.
_ETAG_IS_BODY_MD5_ENCRYPTION = frozenset({"", "AES256"})

#: 32 lowercase hex characters: the shape of an MD5, and the only ETag shape worth
#: reading as one.
_MD5_HEX_RE = re.compile(r"^[0-9a-f]{32}$")

#: Additional checksums S3 can carry for an object, strongest first, with the
#: label each one gets in the fingerprint. Unlike the ETag these are taken on the
#: plaintext, so they survive any encryption mode -- which is exactly what makes
#: them the fallback when the ETag cannot be read as the body's MD5. S3 stores a
#: full-object `ChecksumCRC64NVME` on its own for uploads that ask for no
#: checksum at all, so this fallback is real and not theoretical: verified on the
#: dev documents bucket, where a raw presigned PUT and a multipart upload of the
#: same 27 bytes both reported `ChecksumCRC64NVME: ZGEHrG1waXA=`,
#: `ChecksumType: FULL_OBJECT`.
_S3_CHECKSUM_FIELDS: tuple[tuple[str, str], ...] = (
    ("ChecksumSHA256", "sha256"),
    ("ChecksumSHA1", "sha1"),
    ("ChecksumCRC64NVME", "crc64nvme"),
    ("ChecksumCRC32C", "crc32c"),
    ("ChecksumCRC32", "crc32"),
)


def _staging_bucket_for(target: UploadTarget) -> str:
    return DOCUMENT_BUCKET if target is UploadTarget.DOCUMENT else AUDIO_BUCKET


def _upload_content_fingerprint(
    metadata: Dict[str, Any],
) -> str | UploadFingerprintFailure:
    """The identity of an uploaded object's bytes, read from S3's own metadata.

    This API never sees the body -- the client PUTs it straight to S3 -- so the
    fingerprint has to come from S3. Two sources, and the order between them is
    the point:

    1. **The ETag**, when it really is the MD5 of the body. That holds for a
       single-part PUT of an object S3 kept in the clear or under SSE-S3, which is
       what every upload here is: a presigned URL authorizes ``PutObject`` and
       nothing else, and both staging buckets pin SSE-S3
       (``infrastructure/terraform/modules/platform/s3.tf``). Preferred because it
       is the strongest digest S3 offers here and is identical for identical bytes
       whatever the client did or did not send.
    2. **An additional checksum**, when it covers the whole object. Taken on the
       plaintext, so it stays a content identity under any encryption mode, and
       present even when nobody asked: S3 computes a full-object CRC64NVME by
       itself. This is what carries the two cases where the ETag stops being the
       body's MD5.

    Everything else is refused rather than assumed away (task-393). A digest
    computed part by part -- the ``"<hex>-<n>"`` shape, or ``ChecksumType``
    ``COMPOSITE`` -- is a function of how the transfer was split, not of the
    content; an ETag under SSE-KMS/DSSE-KMS/SSE-C is a digest of the ciphertext.
    Returning such a value would silently reintroduce the defect this replaced --
    a key that does not identify the content -- so the caller turns the failure
    into a 422 rather than into a wrong library entry.
    """
    etag = str(metadata.get("ETag") or "").strip().strip('"').lower()
    encryption = str(metadata.get("ServerSideEncryption") or "").strip()
    client_key_encrypted = bool(metadata.get("SSECustomerAlgorithm"))
    etag_is_composite = bool(etag) and bool(_COMPOSITE_DIGEST_RE.search(etag))
    checksums_cover_parts = (
        str(metadata.get("ChecksumType") or "").strip().upper() == "COMPOSITE"
    )

    if (
        _MD5_HEX_RE.match(etag)
        and not client_key_encrypted
        and encryption in _ETAG_IS_BODY_MD5_ENCRYPTION
    ):
        return f"md5-{etag}"

    if not checksums_cover_parts:
        for field, label in _S3_CHECKSUM_FIELDS:
            raw = str(metadata.get(field) or "").strip()
            if not raw or _COMPOSITE_DIGEST_RE.search(raw):
                continue
            try:
                digest = base64.b64decode(raw, validate=True).hex()
            except (binascii.Error, ValueError):
                continue
            if digest:
                return f"{label}-{digest}"

    if etag_is_composite or checksums_cover_parts:
        return UploadFingerprintFailure.MULTIPART
    if client_key_encrypted or encryption not in _ETAG_IS_BODY_MD5_ENCRYPTION:
        return UploadFingerprintFailure.ENCRYPTED
    return UploadFingerprintFailure.MISSING


def _max_upload_bytes_for(target: UploadTarget) -> int:
    return (
        MAX_DOCUMENT_UPLOAD_SIZE_BYTES
        if target is UploadTarget.DOCUMENT
        else MAX_AUDIO_UPLOAD_SIZE_BYTES
    )


def _upload_extension(file_name: str) -> str:
    """Lowercase extension without its dot, empty when the name carries none."""
    return file_name.rsplit(".", 1)[-1].lower() if "." in file_name else ""


def _staging_file_name(file_name: Optional[str]) -> str:
    """The client's file name, minus anything that could reshape the S3 key."""
    cleaned = os.path.basename((file_name or "").strip().replace("\\", "/")).strip()
    return "upload" if cleaned in ("", ".", "..") else cleaned


def _validate_upload_format(
    target: UploadTarget, *, file_name: str, content_type: Optional[str]
) -> None:
    """Refuse an unusable format before a URL is issued, not after the transfer.

    Same wording as the flow it targets, so the client keeps showing the message
    it showed when the format check happened on the ingestion call.
    """
    ext = _upload_extension(file_name)
    if target is UploadTarget.DOCUMENT:
        if not ext or ext not in DocumentFormat.supported_extensions():
            supported = ", ".join(sorted(DocumentFormat.supported_extensions()))
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported file format: '.{ext}'. Supported formats: {supported}",
            )
        return
    if target is UploadTarget.AUDIO:
        if not ext or f".{ext}" not in _AUDIO_EXTENSIONS:
            supported = ", ".join(_AUDIO_EXTENSIONS)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported audio format: '.{ext}'. Supported formats: {supported}",
            )
        return
    mime = (content_type or "").strip().lower()
    if not mime or mime not in SUPPORTED_SHARED_AUDIO_MIME_TYPES:
        supported_list = ", ".join(sorted(SUPPORTED_SHARED_AUDIO_MIME_TYPES))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported audio MIME type: '{mime}'. Supported: {supported_list}.",
        )


async def _discard_staged_upload(bucket: str, key: str) -> None:
    """Drop a staged object once consumed or refused, without failing the request.

    A leftover is a cost, not a bug: the lifecycle rule on the staging prefix
    collects it. Losing the submission over it would be the actual bug.
    """
    try:
        await s3.delete_object(bucket=bucket, key=key)
    except Exception as exc:
        log_event(
            logger,
            logging.WARNING,
            "media.upload.staged_cleanup_failed",
            "Staged upload could not be deleted; the lifecycle rule will collect it",
            s3_bucket=bucket,
            s3_key=key,
            error_type=type(exc).__name__,
        )


async def _resolve_staged_upload(
    upload_key: Optional[str],
    *,
    user_id: str,
    target: UploadTarget,
) -> StagedUpload:
    """Resolve the object a client PUT, and vouch for it. Shared by all three flows.

    Ownership comes first and is decided on the key alone, before any S3 call: a
    key that does not sit under ``uploads/{caller}/`` is refused with 403, so this
    endpoint cannot be turned into a probe for another user's objects. Then the
    object must exist -- a submission whose PUT never landed says so, instead of
    failing in a worker two minutes later -- and the ceiling is enforced on the
    size S3 reports, never on a figure the client claims.

    Last, the object gets a content fingerprint, which is what every upload flow
    builds its ``media_key`` from (task-393). It is derived here rather than in each
    flow so that a case where S3's digest is not a function of the body cannot be
    handled in one flow and forgotten in another.
    """
    key = (upload_key or "").strip()
    if not key:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Field 'upload_key' is required: ask POST /api/media/upload-url for a "
                "presigned URL and upload the file first."
            ),
        )
    if not key.startswith(f"{UPLOAD_STAGING_PREFIX}/{user_id}/"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This upload does not belong to you.",
        )
    file_name = key.rsplit("/", 1)[-1]
    if not file_name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Malformed upload_key: it must end with the uploaded file name.",
        )

    bucket = _staging_bucket_for(target)
    try:
        metadata: Dict[str, Any] = await s3.get_object_metadata(bucket, key)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"No uploaded file found at '{key}'. Send the file to the presigned URL "
                "before submitting it."
            ),
        )

    size_bytes = int(metadata.get("ContentLength") or 0)
    if size_bytes <= 0:
        await _discard_staged_upload(bucket, key)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty",
        )
    max_bytes = _max_upload_bytes_for(target)
    if size_bytes > max_bytes:
        await _discard_staged_upload(bucket, key)
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File too large. Maximum size: {max_bytes // (1024 * 1024)}MB",
        )

    fingerprint = _upload_content_fingerprint(metadata)
    if isinstance(fingerprint, UploadFingerprintFailure):
        # No fallback on the file's name and size: that is precisely the key that
        # confounded two different documents and re-charged the same one twice
        # (task-393). A submission we cannot identify is refused, loudly, so the
        # cause shows up in the logs instead of in a user's library.
        log_event(
            logger,
            logging.ERROR,
            "media.upload.fingerprint_unavailable",
            "S3 reported no content fingerprint for a staged upload; submission refused",
            user_id=user_id,
            upload_target=target.value,
            s3_bucket=bucket,
            s3_key=key,
            error_code=fingerprint.value,
            server_side_encryption=str(metadata.get("ServerSideEncryption") or ""),
        )
        await _discard_staged_upload(bucket, key)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Uploaded file has no content fingerprint. Please send it again.",
            headers={"X-Upload-Error-Code": fingerprint.value},
        )

    return StagedUpload(
        bucket=bucket,
        key=key,
        file_name=file_name,
        size_bytes=size_bytes,
        content_type=str(metadata.get("ContentType") or "application/octet-stream"),
        content_fingerprint=fingerprint,
    )


async def _promote_staged_upload(
    staged: StagedUpload, *, bucket: str, key: str
) -> None:
    """Move a staged object to its canonical key, server side.

    The workers and the deletion cascade address objects by job id --
    ``{job_id}/...`` in the document bucket, ``{job_id}.{ext}`` in the audio one,
    and ``media_purge_service`` sweeps those prefixes knowing nothing else -- so a
    per-user staging key cannot be the final one. The copy runs inside S3: the
    bytes never come back through this Lambda, and Content-Type and user metadata
    are preserved since no metadata directive is set.
    """
    await s3.copy_object(
        source_bucket=staged.bucket,
        source_key=staged.key,
        dest_bucket=bucket,
        dest_key=key,
    )
    await _discard_staged_upload(staged.bucket, staged.key)


async def _probe_staged_audio_duration(staged: StagedUpload) -> int:
    """Duration of a staged audio object, read over a presigned GET.

    The bytes are no longer in memory, so the container header/trailer is fetched
    with a couple of Range requests instead. Same contract as before: a container
    the probe cannot read yields 0, which the callers treat as "accept, debit one
    provisional minute, settle after transcription" -- a metadata failure never
    refuses a submission.
    """
    probe_url = await s3.generate_presigned_url(
        bucket=staged.bucket,
        key=staged.key,
        expiration=UPLOAD_PROBE_URL_EXPIRATION,
        http_method="GET",
    )
    return await audio_duration_probe.probe_duration_seconds_from_url(probe_url) or 0


def _budget_refusal(refusal: BudgetRefusedError) -> HTTPException:
    """A beta budget refusal as the API answers it: its code and public figures.

    Never a sentence, never an amount: the app words the code in the reader's
    language and shows a percentage (TASK-550, TASK-551).
    """
    return HTTPException(
        status_code=refusal.http_status,
        detail=refusal.error_body(),
        headers=refusal.headers(),
    )


async def _precheck_budget(user_id: str) -> None:
    """Refuse a new paid processing at once when the month has nothing left.

    The atomic admission happens where the provider call is bounded (task-549,
    rule 4 of the task-547 decision); this is the answer a submission gets when
    nothing could be admitted anyway, or when the counter cannot be read (rule 7).
    """
    try:
        await budget_guard.precheck(user_id)
    except BudgetRefusedError as refusal:
        log_event(
            logger,
            logging.INFO,
            "budget.submission_refused",
            "Submission refused by the beta budget",
            error_code=refusal.error_code,
        )
        raise _budget_refusal(refusal) from refusal


async def _resolve_media_organization(
    *,
    user_id: str,
    folder_id: Optional[str],
) -> Optional[str]:
    """Validate the folder a submission asks for and return it resolved.

    Single dialect of "where does this save go", shared by every ingestion
    entrypoint (URL, shared content, document upload, audio upload) so a mobile
    gesture cannot end up with a weaker check than another. Enforces that the
    folder exists and belongs to the caller.

    Returns the resolved folder id, or ``None`` when nothing was asked for —
    ``save_media_for_user`` then falls back to the user's default folder. Raises
    ``HTTPException`` 400 on any violation.
    """
    resolved_folder_id: Optional[str] = None
    requested_folder_id = folder_id.strip() if folder_id else None
    if requested_folder_id:
        folder = await database_async.get_folder_by_id(requested_folder_id)
        if folder is None or folder.user_id != user_id:
            logger.warning(f"Folder not found or not owned: {requested_folder_id}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Folder not found",
            )
        resolved_folder_id = folder.id

    return resolved_folder_id


class IngestUrlRequest(BaseModel):
    url: str = Field(..., description="URL to ingest (podcast RSS, YouTube, TikTok, Instagram, article, or direct audio)")
    source_app: Optional[str] = Field(None, description="Source app that submitted the URL")
    locale: Optional[str] = Field(None, description="Client locale")
    transcript_language: Optional[str] = Field(
        None,
        description=(
            "Optional override of the preferred transcript language code, e.g. 'fr'. "
            "When omitted, the authenticated user's reading_language is used."
        ),
    )
    idempotency_key: Optional[str] = Field(None, description="Client idempotency key")
    folder_id: Optional[str] = Field(
        None, description="Optional folder ID to assign to the media item"
    )
    page_html: Optional[str] = Field(
        None,
        description=(
            "The page as the browser drew it, cleaned by the extension (no script, "
            "style, svg, iframe...), at most ARTICLE_EXTRACT_MAX_HTML_BYTES of UTF-8 "
            "(2 000 000 by default; 413 beyond). Read instead of downloading the page "
            "when the URL is a web page, ignored for every other source. Never stored."
        ),
    )


class IngestUrlResponse(BaseModel):
    media_item_id: str
    status: str
    source_platform: str


class UploadUrlRequest(BaseModel):
    target: UploadTarget = Field(
        ...,
        description=(
            "Ingestion flow the file is meant for: `document` for POST /api/media/upload, "
            "`audio` for POST /api/media/upload-audio, `shared_audio` for "
            "POST /api/media/ingest-shared-content with share_type=audio."
        ),
    )
    filename: str = Field(
        ...,
        min_length=1,
        max_length=255,
        description="Name of the file being uploaded. Its extension decides the format check.",
    )
    content_type: Optional[str] = Field(
        None,
        description=(
            "MIME type the client will send with the PUT. Required for `shared_audio`, "
            "whose format check is MIME-based."
        ),
    )
    file_size: int = Field(
        ...,
        gt=0,
        description=(
            "Size in bytes, checked against the ceiling before a URL is issued so a "
            "hopeless transfer never starts. Re-checked from S3 at submission."
        ),
    )


class UploadUrlResponse(BaseModel):
    upload_url: str = Field(
        ..., description="Presigned S3 PUT URL. Send the raw bytes to it, no form encoding."
    )
    upload_key: str = Field(
        ..., description="Key to hand back to the ingestion endpoint once the PUT succeeded."
    )
    expires_in: int = Field(..., description="Validity of the presigned URL, in seconds.")


class UploadDocumentRequest(BaseModel):
    upload_key: str = Field(
        ..., description="Key returned by POST /api/media/upload-url for target=document."
    )
    folder_id: Optional[str] = Field(
        None, description="Optional folder ID to assign to the media item"
    )


class UploadAudioRequest(BaseModel):
    upload_key: str = Field(
        ..., description="Key returned by POST /api/media/upload-url for target=audio."
    )
    folder_id: Optional[str] = Field(
        None, description="Optional folder ID to assign to the media item"
    )


class SharedConversationMessage(BaseModel):
    """One message of a shared conversation, in selection order."""

    kind: str = Field(..., description="'text' or 'voice'")
    text: Optional[str] = Field(None, description="The message body, for kind=text")
    upload_key: Optional[str] = Field(
        None,
        description=(
            "Key returned by POST /api/media/upload-url for target=shared_audio, "
            "for kind=voice."
        ),
    )
    content_mime_type: Optional[str] = Field(None, description="MIME type of a voice note")
    original_name: Optional[str] = Field(None, description="File name of a voice note")


class IngestSharedContentRequest(BaseModel):
    share_type: str = Field(..., description="'text', 'audio' or 'conversation'")
    source_platform: str = Field(..., description="Platform the content was shared from")
    source_app: Optional[str] = None
    idempotency_key: Optional[str] = None
    locale: Optional[str] = None
    text: Optional[str] = Field(None, description="Shared message, required for share_type=text")
    source_url: Optional[str] = Field(
        None,
        description=(
            "Address of the page the text was selected on (browser extension). "
            "share_type=text only; an absolute http(s) URL. Kept on this account's "
            "library row and returned as media_item.origin_url; never part of the "
            "media identity."
        ),
    )
    content_mime_type: Optional[str] = Field(
        None, description="MIME type of the shared audio, required for share_type=audio"
    )
    original_name: Optional[str] = Field(
        None, description="File name as the sharing app knew it, used for the title"
    )
    upload_key: Optional[str] = Field(
        None,
        description=(
            "Key returned by POST /api/media/upload-url for target=shared_audio. "
            "Required for share_type=audio."
        ),
    )
    folder_id: Optional[str] = Field(
        None, description="Optional folder ID to assign to the media item"
    )
    messages: Optional[List[SharedConversationMessage]] = Field(
        None,
        description=(
            "Required for share_type=conversation: the selected messages (texts and "
            "voice notes) in order, saved as one media."
        ),
    )


class UploadDocumentResponse(BaseModel):
    media_item_id: str
    status: str
    source_platform: str = "document"
    file_name: str


class UploadAudioResponse(BaseModel):
    media_item_id: str
    status: str
    source_platform: str = "audio"


class IngestSharedContentResponse(BaseModel):
    media_item_id: str
    status: str
    source_platform: str
    deduplicated: Optional[bool] = None
    duplicate_of_media_item_id: Optional[str] = None


# ---------- Media update models ----------

class PatchMediaRequest(BaseModel):
    """Partial update of one library item: its folder, its title, or both.

    Which fields the caller *sent* is what drives the dispatch, so an explicit
    ``"folder_id": null`` (move to Uncategorized) stays distinguishable from a
    body that says nothing about the folder. An empty body updates nothing and is
    refused rather than answered with a success that changed no row.
    """

    folder_id: Optional[str] = Field(
        None,
        description="Folder ID to assign the media to (null for Uncategorized)",
    )
    title: Optional[str] = Field(
        None,
        min_length=1,
        max_length=MAX_TITLE_LENGTH,
        description=(
            "New user-facing title. Trimmed, with runs of whitespace collapsed; "
            f"1 to {MAX_TITLE_LENGTH} characters once trimmed, which is the same "
            "ceiling the ingestion pipeline derives titles under. A blank or "
            "whitespace-only value is refused."
        ),
    )

    @field_validator("title")
    @classmethod
    def _validate_title(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        return media_rename_service.normalize_title(value)


class PatchMediaResponse(BaseModel):
    status: str = "success"
    media_id: str
    folder_id: Optional[str] = Field(
        None,
        description="The folder the item now sits in. Absent on a title-only patch.",
    )
    previous_folder_id: Optional[str] = None
    title: Optional[str] = Field(
        None,
        description="The stored title, trimmed. Absent when the patch did not touch it.",
    )


# ---------- Deletion models ----------

class DeleteMediaResponse(BaseModel):
    status: str = "success"
    media_item_id: str = Field(
        ...,
        description=(
            "The durable library id that was deleted. May differ from the id in the "
            "path while reads still resolve through processing_jobs (task-220)."
        ),
    )
    deleted_at: Optional[str] = Field(
        None, description="When the item left the user's library (ISO-8601 UTC)"
    )
    purge_at: int = Field(
        ...,
        description=(
            "Epoch seconds after which the item and everything it owns are "
            "irreversibly destroyed. Until then the deletion is recoverable by support."
        ),
    )
    grace_days: int = Field(
        ..., description="Days between the deletion and the irreversible purge"
    )


# ---------- Search / List models ----------

class MediaSearchItem(BaseModel):
    """One row of the library list, projected from the durable ``user_media`` record.

    ``status`` is the *library* processing status (pending/processing/ready/failed)
    and is nullable by contract: the entry exists in the library whether or not
    anything is known about its processing (task-220, invariant I3). The former
    ``completed_at`` / ``error_message`` fields are gone -- they were processing-job
    attributes, and a list read no longer reads jobs.
    """

    media_item_id: str
    title: Optional[str] = None
    # Set only when ``title`` is null: the key of the label the app renders as
    # "<label> — <created_at>" in the reader's own language (task-400). The two are
    # mutually exclusive, and a client that does not know the key falls back to its
    # own "Untitled".
    title_label_key: Optional[str] = None
    # The triage card mirrored from the ``review_blurb`` artifact (task-323): the
    # hook, its bullets and who it is for. Null until that artifact completes, and
    # null forever on an item whose generation failed -- a row without a blurb is a
    # normal row.
    review_blurb: Optional[ReviewBlurb] = None
    # Publisher of the media -- channel, show, site, account (task-304). Nullable
    # by contract: shared text, documents and audio files have none, and the tile
    # simply omits its second line.
    creator_name: Optional[str] = None
    source_platform: Optional[str] = None
    media_type: Optional[str] = None
    status: Optional[str] = None
    folder_id: Optional[str] = None
    source_url: Optional[str] = None
    media_image: Optional[str] = None
    created_at: str
    updated_at: str


class MediaSearchResponse(BaseModel):
    status: str = "success"
    items: List[MediaSearchItem]
    total: int = Field(..., description="Total number of items matching filters")
    next_cursor: Optional[str] = Field(None, description="Cursor for next page")
    has_more: bool = Field(..., description="Whether more items are available")


# ---------- Canonical contract mapping ----------

# Map ProcessingJob.media_type (DB-stored) to the canonical MediaType enum.
# ProcessingJob stores coarse values like "video"/"podcast"/"article"/"audio"/"document";
# the canonical contract distinguishes platform-specific subtypes.
_LEGACY_MEDIA_TYPE_MAP = {
    "podcast": CanonicalMediaType.PODCAST_EPISODE,
    "podcast_episode": CanonicalMediaType.PODCAST_EPISODE,
    "article": CanonicalMediaType.ARTICLE,
    "audio": CanonicalMediaType.AUDIO_FILE,
    "audio_file": CanonicalMediaType.AUDIO_FILE,
    "shared_text": CanonicalMediaType.SHARED_TEXT,
    "document": CanonicalMediaType.ARTICLE,
    # An Instagram photo post (task-384). The worker writes `image_post` on the
    # job and the mirror copies it to the library row, so without this entry the
    # detail endpoint answered `unknown` for a media it had fully ingested.
    "image_post": CanonicalMediaType.IMAGE_POST,
}


def _canonical_media_type(
    media_type: Optional[str], source_platform: Optional[str]
) -> CanonicalMediaType:
    raw = (media_type or "").lower().strip()
    if raw in _LEGACY_MEDIA_TYPE_MAP:
        return _LEGACY_MEDIA_TYPE_MAP[raw]
    if raw == "video":
        platform = (source_platform or "").lower().strip()
        if platform in ("tiktok", "instagram", "x"):
            return CanonicalMediaType.SHORT_VIDEO
        if platform == "youtube":
            return CanonicalMediaType.YOUTUBE_VIDEO
        return CanonicalMediaType.YOUTUBE_VIDEO
    try:
        return CanonicalMediaType(raw)
    except ValueError:
        return CanonicalMediaType.UNKNOWN


def _canonical_source_platform(source_platform: Optional[str]) -> CanonicalSourcePlatform:
    raw = (source_platform or "").lower().strip()
    try:
        return CanonicalSourcePlatform(raw)
    except ValueError:
        return CanonicalSourcePlatform.UNKNOWN


# Library status -> job lifecycle, used when the operational job is gone.
#
# An expired job does not make readable content pending again. The content ledger
# separately gates success below: without a transcript or a surviving job the
# item is unavailable, rather than an ingestion that could still finish.
_LIBRARY_STATUS_TO_JOB_LIFECYCLE = {
    UserMediaStatus.PENDING: CanonicalJobLifecycle.PENDING,
    UserMediaStatus.PROCESSING: CanonicalJobLifecycle.EXTRACTING,
    UserMediaStatus.READY: CanonicalJobLifecycle.COMPLETED,
    UserMediaStatus.FAILED: CanonicalJobLifecycle.FAILED,
}


def _canonical_job_status(
    record: UserMediaRecord, job: Optional[ProcessingJob], *, transcript_available: bool
) -> CanonicalJobLifecycle:
    """Project processing state only after the content ledger publishes the text.

    A completed job precedes its completion-event consumer. Until that consumer
    publishes the transcript, the reader must keep polling rather than open an
    empty page. With no surviving job and no transcript, nothing can finish: the
    content is unavailable, not an ingestion to wait for indefinitely.
    """
    if job is not None:
        lifecycle = LEGACY_PROCESSING_JOB_STATUS_MAP.get(
            job.status.value, CanonicalJobLifecycle.PENDING
        )
    else:
        lifecycle = _LIBRARY_STATUS_TO_JOB_LIFECYCLE.get(
            record.processing_status, CanonicalJobLifecycle.COMPLETED
        )
    if lifecycle in (
        CanonicalJobLifecycle.COMPLETED,
        CanonicalJobLifecycle.READY_FOR_ARTIFACTS,
    ) and not transcript_available:
        return (
            CanonicalJobLifecycle.EXTRACTING
            if job is not None
            else CanonicalJobLifecycle.FAILED
        )
    return lifecycle


def _canonical_media_item_status(job_status: CanonicalJobLifecycle) -> CanonicalMediaItemStatus:
    if job_status == CanonicalJobLifecycle.PENDING:
        return CanonicalMediaItemStatus.INGESTED
    if job_status == CanonicalJobLifecycle.RESOLVING:
        return CanonicalMediaItemStatus.RESOLVING
    if job_status == CanonicalJobLifecycle.READY_FOR_ARTIFACTS:
        return CanonicalMediaItemStatus.READY_FOR_ARTIFACTS
    if job_status == CanonicalJobLifecycle.FAILED:
        return CanonicalMediaItemStatus.FAILED
    if job_status == CanonicalJobLifecycle.CANCELLED:
        return CanonicalMediaItemStatus.CANCELLED
    if job_status == CanonicalJobLifecycle.COMPLETED:
        return CanonicalMediaItemStatus.READY_FOR_ARTIFACTS
    return CanonicalMediaItemStatus.PROCESSING


def _canonical_progress(job_status: CanonicalJobLifecycle) -> CanonicalProcessingProgress:
    # Coarse percentages keyed off the lifecycle stage; the worker pipeline doesn't
    # publish a finer-grained value yet.
    stage_pct = {
        CanonicalJobLifecycle.PENDING: 0,
        CanonicalJobLifecycle.CLASSIFYING: 5,
        CanonicalJobLifecycle.RESOLVING: 15,
        CanonicalJobLifecycle.EXTRACTING: 35,
        CanonicalJobLifecycle.TRANSCRIBING: 65,
        CanonicalJobLifecycle.READY_FOR_ARTIFACTS: 90,
        CanonicalJobLifecycle.COMPLETED: 100,
        CanonicalJobLifecycle.FAILED: 0,
        CanonicalJobLifecycle.CANCELLED: 0,
    }
    return CanonicalProcessingProgress(
        percentage=stage_pct.get(job_status, 0),
        stage=job_status,
    )


def _canonical_transcript(
    job_status: CanonicalJobLifecycle,
    record: UserMediaRecord,
    job: Optional[ProcessingJob],
    source_language: Optional[str] = None,
) -> CanonicalTranscriptInfo:
    if job_status in (
        CanonicalJobLifecycle.READY_FOR_ARTIFACTS,
        CanonicalJobLifecycle.COMPLETED,
    ):
        status = CanonicalTranscriptStatus.READY
    elif job_status == CanonicalJobLifecycle.FAILED:
        status = CanonicalTranscriptStatus.FAILED
    elif job_status == CanonicalJobLifecycle.TRANSCRIBING:
        status = CanonicalTranscriptStatus.TRANSCRIBING
    elif job_status == CanonicalJobLifecycle.EXTRACTING:
        status = CanonicalTranscriptStatus.EXTRACTING
    else:
        status = CanonicalTranscriptStatus.PENDING

    # Provider details live on the expirable job. The content's source language
    # survives beside its transcript in the ledger, independently of that job.
    tx_meta = (
        job.transcription_metadata
        if job is not None and isinstance(job.transcription_metadata, dict)
        else {}
    )
    ext_meta = (
        job.extraction_metadata
        if job is not None and isinstance(job.extraction_metadata, dict)
        else {}
    )

    source = tx_meta.get("provider") or ext_meta.get("transcript_source")
    if isinstance(source, str):
        source = source.strip().removesuffix("_pending").removesuffix("_pending_cdn_fallback") or None
    else:
        source = None

    segments = tx_meta.get("segments_count")
    try:
        segments = int(segments) if segments is not None else None
    except (TypeError, ValueError):
        segments = None

    language = next(
        (
            normalized
            for value in (
                source_language,
                tx_meta.get("detected_language"),
                tx_meta.get("language"),
                ext_meta.get("language"),
                record.language,
            )
            if (normalized := normalize_language_code(value)) is not None
        ),
        None,
    )

    # The media's own length, or nothing: the app hides the figure when it is
    # absent, which is right for a source that has no duration (an article, a
    # document, a photo) or whose length was never measured. The job's figure
    # wins because it is the measured one; the library row holds a copy of it
    # that outlives the job, plus the podcast index's length on the search path.
    duration = media_duration_seconds(job) if job is not None else None
    if duration is None and record.duration_seconds and record.duration_seconds > 0:
        duration = float(record.duration_seconds)

    # No transcript key here any more (task-432): the location of a transcript has
    # exactly one source, the content ledger, and publishing a second one off a job
    # row is what let an account erasure leave readers pointing at nothing. The
    # client never used the value either -- it cannot read the bucket.
    return CanonicalTranscriptInfo(
        status=status,
        source=source,
        language=language,
        segments_count=segments,
        duration_seconds=duration,
    )


# Artifact lifecycle -> what a reader needs to know about the preview. The two
# in-flight values collapse into one: a reader waiting for the preview has no use
# for the difference between "queued" and "generating".
_ARTIFACT_STATUS_TO_REVIEW_BLURB_STATUS = {
    MediaArtifactStatus.QUEUED: CanonicalReviewBlurbStatus.PENDING,
    MediaArtifactStatus.GENERATING: CanonicalReviewBlurbStatus.PENDING,
    MediaArtifactStatus.READY: CanonicalReviewBlurbStatus.READY,
    MediaArtifactStatus.FAILED: CanonicalReviewBlurbStatus.FAILED,
}

# A job that has stopped moving. Past it, an absent internal entry is either a
# trigger that has not run yet -- it runs *after* the job, off the completion
# event -- or one that was lost; `_REVIEW_BLURB_TRIGGER_GRACE_SECONDS` is what
# separates the two.
_TERMINAL_JOB_LIFECYCLES = (
    CanonicalJobLifecycle.COMPLETED,
    CanonicalJobLifecycle.FAILED,
    CanonicalJobLifecycle.CANCELLED,
)

# How long after the end of processing an *absent* internal entry still means "not
# requested yet" rather than "lost" (task-418). The trigger does not run inside the
# job: the job completes, an event is published, SQS delivers it to the
# `media_completed_events` worker, and the worker's `_trigger_review_blurb` is what
# writes the `queued` entry. Every read that lands inside that window used to be
# answered `failed`, which is doubly wrong -- the generation is not lost, and the
# client arms no poll on a terminal verdict, so the preview that arrives a second
# later was only picked up by leaving the screen and coming back.
#
# 20 s is that path, measured rather than rounded. On `-dev`, the 72 saves that hold
# both instants put `entry.created_at - job.completed_at` at 2.0 s minimum, 9.4 s
# median, 11.2 s at p90 and 11.9 s at maximum -- the spread is a cold start of the
# 256 MB container-image worker, since the queue has no delivery delay and its
# event-source mapping long-polls, and the worker's own work before the write (job
# read, watcher list, translations armed, transcript indexing enqueued, then the scope
# resolution's S3 transcript read) is round trips, not computation. 20 s is 1.7x the
# slowest sample observed, which is the margin a cold start deserves.
#
# It stays a third of the client's wait (`PREVIEW_POLL_MAX_ATTEMPTS` x
# `PREVIEW_POLL_DELAY_MS` = 60 s in `mobile/src/components/CompletedDetailView.tsx`)
# on purpose: a generation that really was lost must turn terminal *while the reader
# is still polling*, so the section answers in the same visit instead of leaving a
# spinner the client eventually abandons on its own ceiling.
_REVIEW_BLURB_TRIGGER_GRACE_SECONDS = int(
    os.environ.get("REVIEW_BLURB_TRIGGER_GRACE_SECONDS", "20")
)


def _as_aware_utc(value: Optional[datetime]) -> Optional[datetime]:
    """UTC-normalise an instant so an age comparison can never raise."""
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _within_review_blurb_trigger_grace(
    record: UserMediaRecord,
    job: Optional[ProcessingJob],
) -> bool:
    """Is the end of processing recent enough that the trigger may not have run yet?

    ``job.completed_at`` is the instant the pipeline stopped, i.e. the instant the
    completion event was published, so it is the only reference that measures the
    delivery window rather than something adjacent to it. It is absent on a row whose
    operational job has expired, and on a save that never ran a job at all (a
    deduplicated one); ``record.updated_at`` then stands in. That fallback is a
    ceiling, not an equivalent -- a background write bumps it, so it can only make
    the row look *younger* than it is, which at worst keeps a lost generation
    ``pending`` for one more grace window.

    Both absent means no instant to measure, and the honest answer is then "not
    recent": the grace exists to cover a window that just opened, and a row that
    cannot date itself is not evidence of one. Naive timestamps are UTC-normalised so
    a legacy writer's value can never make a subtraction raise.
    """
    completed_at = job.completed_at if job is not None else None
    reference = _as_aware_utc(completed_at) or _as_aware_utc(record.updated_at)
    if reference is None:
        return False
    age = (datetime.now(timezone.utc) - reference).total_seconds()
    return age < _REVIEW_BLURB_TRIGGER_GRACE_SECONDS


async def _resolve_review_blurb(
    record: UserMediaRecord,
    job: Optional[ProcessingJob],
    job_status: CanonicalJobLifecycle,
) -> tuple[Optional[ReviewBlurb], CanonicalReviewBlurbStatus]:
    """Resolve preview prose and status together, independently of ingestion.

    No entry shortly after completion means the completion hook has not run yet.
    The artifact service bounds stalled generations and reads a ready preview
    directly when its denormalised library copy has not arrived.
    """
    blurb, artifact_status = await resolve_internal_review_blurb(record)
    if artifact_status is None:
        pending = (
            job_status not in _TERMINAL_JOB_LIFECYCLES
            or _within_review_blurb_trigger_grace(record, job)
        )
        return blurb, (
            CanonicalReviewBlurbStatus.PENDING
            if pending
            else CanonicalReviewBlurbStatus.FAILED
        )
    return blurb, _ARTIFACT_STATUS_TO_REVIEW_BLURB_STATUS.get(
        artifact_status, CanonicalReviewBlurbStatus.PENDING
    )


def _build_media_item_contract(
    record: UserMediaRecord,
    job: Optional[ProcessingJob],
    job_status: CanonicalJobLifecycle,
    cover_url: Optional[str] = None,
    source_language: Optional[str] = None,
    review_blurb_status: CanonicalReviewBlurbStatus = (
        CanonicalReviewBlurbStatus.PENDING
    ),
) -> CanonicalMediaItemContract:
    """Project the durable library row onto the canonical media item contract.

    The record is the authority for identity, metadata and organization; the job
    is only an enrichment, and every field it used to provide has a durable
    counterpart. ``media_item_id`` is the opaque id of this save. ``title`` is
    the row's own display title -- the same field the list endpoint projects, so
    the detail header and the inbox vignette cannot disagree.

    ``review_blurb_status`` comes in rather than being read here: resolving it
    costs one indexed query (``_resolve_review_blurb``), and the default
    keeps a caller that has nothing to read from paying for it -- the ingestion
    response is built microseconds after the row, when the preview is trivially
    ``pending``.
    """
    return CanonicalMediaItemContract(
        media_item_id=record.media_item_id,
        media_key=record.media_key or record.media_item_id,
        title=record.title,
        title_label_key=record.title_label_key,
        media_image=cover_url,
        creator_name=record.creator_name,
        original_url=record.source_url or "",
        normalized_url=record.source_url or "",
        origin_url=record.origin_url,
        media_type=_canonical_media_type(record.media_type, record.source_platform),
        source_platform=_canonical_source_platform(record.source_platform),
        status=_canonical_media_item_status(job_status),
        transcript=_canonical_transcript(job_status, record, job, source_language),
        review_blurb=record.review_blurb,
        review_blurb_status=review_blurb_status,
        folder_id=record.folder_id,
        file_kind=stored_files.file_kind(record.stored_files),
        created_at=record.saved_at.isoformat(),
        updated_at=record.updated_at.isoformat(),
    )


def _media_failure_code(stored: Optional[str]) -> Optional[MediaFailureCode]:
    """The failure code to serve, or ``None`` when it is not one we publish.

    The job column is a plain string, so a code no longer in the vocabulary --
    a row written by a worker that has since been rewritten -- must not make the
    response unserializable. It is dropped instead, and the client falls back to
    its generic failure copy.
    """
    if not stored:
        return None
    try:
        return MediaFailureCode(stored)
    except ValueError:
        return None


def _build_processing_job_contract(
    record: UserMediaRecord,
    job: Optional[ProcessingJob],
    job_status: CanonicalJobLifecycle,
) -> CanonicalProcessingJobContract:
    """Processing state as an *enrichment* of the library row.

    Deliberately still a required, non-null block of the response: the mobile
    client dereferences ``processing_job.status`` unconditionally, and the point of
    task-220 is that an expired job stops being visible to users -- not that it
    starts returning null and crashing the app. When no job survives, the block is
    synthesized from the durable row: the timestamps become the library's own, the
    dangling ``last_job_id`` is reported as the job id (correlation only, it may no
    longer resolve), and pipeline-only fields are simply absent.
    """
    if job is not None:
        return CanonicalProcessingJobContract(
            job_id=job.id,
            status=job_status,
            progress=_canonical_progress(job_status),
            created_at=job.created_at.isoformat(),
            updated_at=job.updated_at.isoformat(),
            started_at=job.started_at.isoformat() if job.started_at else None,
            completed_at=(
                job.completed_at.isoformat()
                if job.completed_at and job_status in _TERMINAL_JOB_LIFECYCLES
                else None
            ),
            error_code=_media_failure_code(job.error_code),
        )

    is_terminal = job_status in (
        CanonicalJobLifecycle.COMPLETED,
        CanonicalJobLifecycle.FAILED,
        CanonicalJobLifecycle.CANCELLED,
    )
    return CanonicalProcessingJobContract(
        job_id=record.last_job_id or record.media_item_id,
        status=job_status,
        progress=_canonical_progress(job_status),
        created_at=record.saved_at.isoformat(),
        updated_at=record.updated_at.isoformat(),
        started_at=None,
        completed_at=record.updated_at.isoformat() if is_terminal else None,
        error_code=None,
    )


# ---------- Endpoints ----------

@router.get("", response_model=MediaSearchResponse)
async def search_media(
    q: Optional[str] = None,
    folder_id: Optional[str] = None,
    source: Optional[str] = None,
    type: Optional[str] = None,
    status_filter: Optional[str] = None,
    url: Optional[str] = None,
    cursor: Optional[str] = None,
    limit: int = 20,
    sort: SortDirection = DEFAULT_SORT_DIRECTION,
    current_user: AuthUser = Depends(get_current_user),
) -> MediaSearchResponse:
    """Search and list user's media items with metadata filters.

    Query Parameters:
        q: Text search on title (case-insensitive substring match)
        folder_id: Filter by folder (includes subfolders)
        source: Filter by source platform (youtube, tiktok, web, audio, etc.)
        type: Filter by media type (video, article, podcast, audio)
        status_filter: Filter by job status (pending, completed, failed, etc.)
        url: The saves of this address, compared canonically -- what the browser
            extension asks to say "already in your library" (task-487 follow-up)
        cursor: Pagination cursor from previous response
        limit: Page size (1-100, default 20)
        sort: Chronological direction -- "desc" (default, newest first) or "asc"
            (oldest first, for a triage pass through the backlog). Typed as a
            Literal, so any other value is a 422 rather than a silent fallback to
            the default.
    """
    try:
        filters = SearchFilters(
            q=q,
            folder_id=folder_id,
            source=source,
            media_type=type,
            status=status_filter,
            url=url,
        )

        result = await media_search_service.search_media(
            user_id=current_user.id,
            filters=filters,
            cursor=cursor,
            limit=limit,
            sort_direction=sort,
        )

        items = [MediaSearchItem(**item) for item in result.items]

        return MediaSearchResponse(
            status="success",
            items=items,
            total=result.total_filtered,
            next_cursor=result.next_cursor,
            has_more=result.has_more,
        )

    except Exception as e:
        logger.error(f"Error searching media for user {current_user.id}: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to search media items",
        )


@router.post("/ingest-url", response_model=IngestUrlResponse, status_code=status.HTTP_202_ACCEPTED)
async def ingest_url(
    payload: IngestUrlRequest,
    request: Request,
    current_user: AuthUser = Depends(get_current_user),
):
    from media_summarizer.core.media_ingestion.domain import (
        IngestUrlCommand,
        UserContext,
    )
    from media_summarizer.core.media_ingestion.domain import (
        IngestUrlRequest as DomainIngestUrlRequest,
    )
    from media_summarizer.core.media_ingestion.errors import (
        InvalidUrlError,
        LinkedDocumentFound,
        MediaIngestionError,
        UnsupportedUrlError,
    )
    from media_summarizer.core.media_ingestion.wiring import (
        build_default_ingest_url_use_case,
    )
    from media_summarizer.infrastructure.resolvers.trafilatura_article_resolver import (
        DEFAULT_ARTICLE_MAX_HTML_BYTES,
    )

    url = (payload.url or "").strip()
    if not url:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="url is required")
    # A page read by the browser has no right to more than a page read by the
    # server (task-490 §2). The extension measures before sending and sends the
    # URL alone past this, so only a client that ignores the rule gets here.
    if payload.page_html and len(payload.page_html.encode("utf-8")) > DEFAULT_ARTICLE_MAX_HTML_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail={"error_code": "PAGE_HTML_TOO_LARGE", "max_bytes": DEFAULT_ARTICLE_MAX_HTML_BYTES},
        )

    token = bind_log_context(user_id=current_user.id)
    try:
        log_event(
            logger,
            logging.INFO,
            "media.ingest.started",
            "Media ingest URL received",
        )

        user = await database_async.get_user_by_id(current_user.id)
        if not user:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")

        # Where the save goes: the folder must belong to the caller.
        resolved_folder_id = await _resolve_media_organization(
            user_id=user.id,
            folder_id=payload.folder_id,
        )

        # A share link carries an opaque redirect code, not a media id, so
        # expand it before anything reads it: the classifier cannot tell what it
        # points at, and `media_key` -- derived from the canonical URL right
        # after this -- would differ for two shares of the same media, which is
        # what deduplication and the "already held" quota exemption rest on.
        # Best effort: an unresolvable link is submitted as-is.
        url = await resolve_tiktok_short_link(url)

        # Budget check before processing. Submitting a URL costs nothing by
        # itself: what a link costs is decided by the provider call it ends up
        # making, and only the worker that resolves it knows whether there is
        # anything to transcribe and how long it is. So this only refuses a month
        # with nothing left -- the import is admitted downstream, before its first
        # paid call (task-549).
        await _precheck_budget(user.id)

        # Transcript language (task-216): the user's reading_language preference
        # (task-190) is the default; an explicit payload value overrides it for
        # this single submission (e.g. keep an EN video's original transcript).
        transcript_language = normalize_language_code(
            payload.transcript_language
        ) or normalize_language_code(user.reading_language)

        # Build the domain command
        domain_request = DomainIngestUrlRequest(
            url=url,
            source_app=payload.source_app,
            locale=payload.locale,
            transcript_language=transcript_language,
            idempotency_key=payload.idempotency_key,
            folder_id=resolved_folder_id,
            page_html=payload.page_html or None,
        )
        command = IngestUrlCommand(
            user=UserContext(user_id=current_user.id, user_email=user.email),
            request=domain_request,
        )

        # Execute the use case
        use_case = build_default_ingest_url_use_case()
        outcome = await use_case.execute(command)

        # Nothing is charged here whatever the platform, unless this save reused
        # content another account had processed (rule 12, charged by the
        # orchestrator): this submission has not made a provider call yet.

        log_event(
            logger,
            logging.INFO,
            "media.ingest.created",
            "Media item created and queued",
            media_item_id=outcome.media_item_id,
            source_platform=outcome.metadata.get("source_platform"),
            transcript_language=transcript_language,
            transcript_language_source=(
                "request_override" if payload.transcript_language else "reading_language"
            ),
        )

        return IngestUrlResponse(
            media_item_id=outcome.media_item_id,
            status=outcome.status.value,
            source_platform=outcome.metadata.get("source_platform", "unknown"),
        )

    except HTTPException:
        raise
    except LinkedDocumentFound as found:
        # The link answers a PDF: a document, not an article (task-639).
        document = await _ingest_linked_document(
            user=user, url=found.url, folder_id=resolved_folder_id
        )
        return IngestUrlResponse(
            media_item_id=document.media_item_id,
            status=document.status,
            source_platform="document",
        )
    except BudgetRefusedError as refusal:
        # A save of content another account processed, or an article whose
        # preview and translation the month does not cover: refused like a new
        # processing, its library row withdrawn by the orchestrator.
        raise _budget_refusal(refusal)
    except InvalidUrlError as exc:
        log_event(
            logger,
            logging.WARNING,
            "media.ingest.invalid_url",
            "Invalid URL provided for ingestion",
            error_message=str(exc),
        )
        # The exception's own text is a parser's account of the URL — it quotes the
        # scheme it could not resolve and, when a share hands over a path, part of
        # that path. It stays in the log line above; the client gets the code and
        # words its own sentence (task-397).
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "error_code": "INVALID_URL",
                "message": "This link could not be read.",
            },
        )
    except UnsupportedUrlError as exc:
        # The URL is valid, we just do not ingest that kind of media. That is a
        # client-side fact and not a bug, so it must not fall through to the
        # generic 500 below, which replaced it with "Failed to ingest URL".
        log_event(
            logger,
            logging.WARNING,
            "media.ingest.unsupported_url",
            "Unsupported URL provided for ingestion",
            error_message=str(exc),
            # Host and path only: they name the kind of page (a Spotify track, an
            # Instagram story) that a tester tried, which is what tells us whether
            # to support it. The query string is dropped, it carries share
            # trackers (`si=`, `igsh=`) tied to the sender.
            url_host=urlsplit(url).hostname,
            url_path=urlsplit(url).path[:200],
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "error_code": "UNSUPPORTED_URL",
                "message": "This kind of link is not supported yet.",
            },
        )
    except MediaIngestionError as exc:
        log_event(
            logger,
            logging.ERROR,
            "media.ingest.failed",
            "Media ingestion failed in use case",
            error_type=type(exc).__name__,
            error_code="INGEST_FAILED",
            exc_info=exc,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to ingest URL",
        )
    except Exception as exc:
        log_event(
            logger,
            logging.ERROR,
            "media.ingest.failed",
            "Media ingest failed unexpectedly",
            error_type=type(exc).__name__,
            error_code="INGEST_FAILED",
            exc_info=exc,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to ingest URL",
        )
    finally:
        reset_log_context(token)


@router.post("/upload-url", response_model=UploadUrlResponse)
async def create_upload_url(
    payload: UploadUrlRequest,
    current_user: AuthUser = Depends(get_current_user),
) -> UploadUrlResponse:
    """Issue a presigned PUT so the client sends its file straight to S3.

    The ingestion endpoints cannot receive bytes at all: API Gateway base64-encodes
    the body into the Lambda event, so anything past 4 718 592 raw bytes is refused
    by the gateway with `Request Entity Too Large` before FastAPI is reached. Format
    and size are checked here, so a file that would be refused anyway never gets
    transferred, and the key is namespaced under the caller's id -- which is what
    lets the ingestion endpoint prove the object is the caller's own.
    """
    file_name = _staging_file_name(payload.filename)
    _validate_upload_format(
        payload.target, file_name=file_name, content_type=payload.content_type
    )

    max_bytes = _max_upload_bytes_for(payload.target)
    if payload.file_size > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File too large. Maximum size: {max_bytes // (1024 * 1024)}MB",
        )

    # One directory per request: two uploads of the same file name never collide,
    # and no object here can be addressed by guessing a file name.
    upload_key = f"{UPLOAD_STAGING_PREFIX}/{current_user.id}/{uuid.uuid4().hex}/{file_name}"
    bucket = _staging_bucket_for(payload.target)
    try:
        upload_url = await s3.generate_presigned_url(
            bucket=bucket,
            key=upload_key,
            expiration=UPLOAD_PRESIGNED_URL_EXPIRATION,
            http_method="PUT",
        )
    except Exception as exc:
        log_event(
            logger,
            logging.ERROR,
            "media.upload_url.failed",
            "Could not sign the upload URL",
            error_type=type(exc).__name__,
            error_code="UPLOAD_URL_FAILED",
            exc_info=exc,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not prepare the upload",
        )

    log_event(
        logger,
        logging.INFO,
        "media.upload_url.issued",
        "Presigned upload URL issued",
        user_id=current_user.id,
        upload_target=payload.target.value,
        s3_key=upload_key,
        file_size_bytes=payload.file_size,
    )
    return UploadUrlResponse(
        upload_url=upload_url,
        upload_key=upload_key,
        expires_in=UPLOAD_PRESIGNED_URL_EXPIRATION,
    )


async def _submit_staged_document(
    *,
    user: Any,
    staged: StagedUpload,
    folder_id: Optional[str],
    origin: str,
) -> UploadDocumentResponse:
    """Turn a staged document into a library row, a job and a parsing message.

    The one place a document enters the pipeline, whether the client PUT it itself
    (`origin="upload"`) or the server fetched it from a shared link
    (`origin="link"`, task-639): the identity, the title, the durable row, the job
    and the budget admission by the parsing worker are the same for both.
    """
    resolved_folder_id = folder_id
    file_name = staged.file_name
    # Content identity of this document: the fingerprint of its bytes, inside
    # this account (task-393). Neither the file's name nor its size is in it --
    # the two together identify no content, so `report.pdf` overwrote
    # `report.pdf`. Computed before the job so it can seed the durable library
    # id.
    media_key = generate_uploaded_file_media_key(
        kind=UploadedFileKind.DOCUMENT,
        owner_user_id=user.id,
        content_fingerprint=staged.content_fingerprint,
    )

    # Title stored right away (task-266): the cleaned filename when it says
    # something -- "Grant Deed_Security.pdf" reads "Grant Deed Security" --
    # otherwise a label key the app renders with the upload date, which is the
    # owner's rule for a camera capture or a library pick whose name is
    # `IMG_4821`. The key is chosen from the extension rather than from the
    # media type: every import is filed as a `document` row, and an image among
    # them must still read "Photo" (task-400).
    # The parsing worker upgrades the title later if the document carries one.
    derived_title = derive_stored_title(
        [],
        label_key=title_label_key_for_file_name(file_name),
        file_name_candidates=[file_name],
    )
    media_title = derived_title.title
    # No cover here, for any format: this handler never sees the bytes. The
    # parsing worker builds it once the object sits at its canonical key and
    # the parse is done, and mirrors it back -- the photo itself for a capture
    # or a gallery pick (task-302 §4, rows 9-10), the render of page 1 for a
    # document (task-344). No creator either: an uploaded file has no publisher
    # we can read.

    # The job is built before the library row only for its id, which names the
    # document's canonical key: the row records that key (task-641), because the
    # job expires and the row is what serves and purges the file.
    job = ProcessingJob(
        user_id=user.id,
        user_email=user.email,
        source_url="",
        source_platform="document",
        media_type="document",
        title=media_title,
    )
    document_s3_key = f"{job.id}/{file_name}"

    # Durable library entry first (task-240, task-218 §4.3): the job, the S3
    # object and the queue message are operational and may be retried; what
    # the user saved must not depend on any of them surviving. Since task-220
    # the library is read from this row, so a failure here fails the upload:
    # returning 202 for a save the user will never see is worse than an error.
    durable_media_item_id = await save_media_for_user(
        user_id=user.id,
        media_key=media_key,
        title=media_title,
        title_label_key=derived_title.label_key,
        source_platform="document",
        media_type="document",
        folder_id=resolved_folder_id,
        stored_files=[
            stored_files.document_file(
                key=document_s3_key,
                file_name=file_name,
                declared_content_type=staged.content_type,
            )
        ],
    )

    # Pointer to the durable library row this job is working for. The job
    # deliberately stays free of `media_key`: the completion events and the
    # watcher fan-out key off it, and this upload path has no entry in the
    # global idempotence ledger to point at.
    job.media_item_id = durable_media_item_id
    job = await database_async.create_processing_job(job)

    # Move the uploaded object to the key the parsing worker and the deletion
    # cascade expect. Server-side copy: the bytes stay inside S3.
    await _promote_staged_upload(staged, bucket=DOCUMENT_BUCKET, key=document_s3_key)

    # Enqueue document parsing message
    await sqs.send_message(
        queue_name=DOCUMENT_PARSING_QUEUE,
        message_body={
            "job_id": job.id,
            "user_id": user.id,
            "document_s3_key": document_s3_key,
            "file_name": file_name,
            "media_key": media_key,
        },
    )

    # The minutes this document costs are charged by the parsing worker, which
    # is the only place the page count exists.

    log_event(
        logger,
        logging.INFO,
        "media.upload.created",
        "Document uploaded and queued for parsing",
        origin=origin,
        media_item_id=durable_media_item_id,
        job_id=job.id,
        source_platform="document",
        file_name=file_name,
        file_size_bytes=staged.size_bytes,
    )

    return UploadDocumentResponse(
        media_item_id=durable_media_item_id,
        status=job.status.value,
        source_platform="document",
        file_name=file_name,
    )


async def _ingest_linked_document(
    *,
    user: Any,
    url: str,
    folder_id: Optional[str],
) -> UploadDocumentResponse:
    """Import the PDF a shared link answers, through the document pipeline (task-639).

    The server fetches the bytes the client never held: they go to the same
    per-user staging key a presigned PUT would have used, are vouched for by their
    own MD5 (what S3's ETag would have said), and are then submitted exactly like
    an upload. Refused loudly -- never truncated, never filed as a failed article
    -- when the file is over the document ceiling or cannot be read as a PDF.
    """
    max_bytes = _max_upload_bytes_for(UploadTarget.DOCUMENT)
    try:
        document = await download_linked_pdf(url, max_bytes=max_bytes)
    except LinkedDocumentTooLarge as exc:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail={"error_code": "DOCUMENT_LINK_TOO_LARGE", "max_bytes": exc.max_bytes},
        ) from exc
    except LinkedDocumentUnreadable as exc:
        log_event(
            logger,
            logging.WARNING,
            "media.linked_document.unreadable",
            "Linked document could not be downloaded as a PDF",
            error_code="DOCUMENT_LINK_UNREADABLE",
            reason=exc.reason,
        )
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"error_code": "DOCUMENT_LINK_UNREADABLE"},
        ) from exc

    try:
        file_name = _staging_file_name(document.file_name)
        staging_key = f"{UPLOAD_STAGING_PREFIX}/{user.id}/{uuid.uuid4().hex}/{file_name}"
        await s3.upload_file_object(
            DOCUMENT_BUCKET,
            staging_key,
            document.body,
            content_type=document.content_type,
        )
    finally:
        document.body.close()

    staged = StagedUpload(
        bucket=DOCUMENT_BUCKET,
        key=staging_key,
        file_name=file_name,
        size_bytes=document.size_bytes,
        content_type=document.content_type,
        content_fingerprint=document.content_fingerprint,
    )
    return await _submit_staged_document(
        user=user, staged=staged, folder_id=folder_id, origin="link"
    )


@router.post("/upload", response_model=UploadDocumentResponse, status_code=status.HTTP_202_ACCEPTED)
async def upload_document(
    payload: UploadDocumentRequest,
    current_user: AuthUser = Depends(get_current_user),
):
    """
    Ingest a document the client already uploaded, for parsing and summarization.

    Supported formats: PDF, DOCX, PPTX, XLSX, TXT, MD, RTF, JPG, JPEG, PNG, TIFF,
    BMP, HEIF.
    The bytes are not in this request: `upload_key` points at the object the client
    PUT to the presigned URL from `POST /api/media/upload-url`. The document is then
    parsed using LlamaParse (primary) with fallback to Unstructured API, and fed
    into the downstream LLM pipeline. A text file takes neither provider: it is
    already its own text, so the worker decodes it and it costs nothing (task-380).

    `folder_id` is optional and places the resulting library row
    exactly like every other ingestion entrypoint does.

    Returns 202 Accepted with the media_item_id to poll for status.
    """
    token = bind_log_context(user_id=current_user.id, source_platform="document")
    try:
        staged = await _resolve_staged_upload(
            payload.upload_key,
            user_id=current_user.id,
            target=UploadTarget.DOCUMENT,
        )
        file_name = staged.file_name
        _validate_upload_format(
            UploadTarget.DOCUMENT, file_name=file_name, content_type=staged.content_type
        )

        user = await database_async.get_user_by_id(current_user.id)
        if not user:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")

        # Where the save goes (task-264). Validated before the quota check so an
        # unusable folder costs nothing to the user's allowance.
        resolved_folder_id = await _resolve_media_organization(
            user_id=user.id,
            folder_id=payload.folder_id,
        )

        # Budget check before processing. The pages are counted in the file by the
        # parsing worker, which admits the import from them before LlamaParse is
        # called (task-549); this only refuses a month with nothing left. A text
        # file pays no parser, but its preview and translation are still paid
        # calls, so it is checked like any other import.
        await _precheck_budget(user.id)

        return await _submit_staged_document(
            user=user,
            staged=staged,
            folder_id=resolved_folder_id,
            origin="upload",
        )

    except HTTPException:
        raise
    except Exception as exc:
        log_event(
            logger,
            logging.ERROR,
            "media.upload.failed",
            "Document upload failed",
            error_type=type(exc).__name__,
            error_code="UPLOAD_FAILED",
            exc_info=exc,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to upload document",
        )
    finally:
        reset_log_context(token)


@router.post("/upload-audio", response_model=UploadAudioResponse, status_code=status.HTTP_202_ACCEPTED)
async def upload_audio(
    payload: UploadAudioRequest,
    current_user: AuthUser = Depends(get_current_user),
):
    """
    Ingest an audio file the client already uploaded, for transcription via Deepgram.

    Supported formats: MP3, M4A, AAC, OGG, WAV, FLAC, OPUS, WEBM.
    The bytes are not in this request: `upload_key` points at the object the client
    PUT to the presigned URL from `POST /api/media/upload-url`. The object is moved
    to its job-scoped key, then a pre-signed GET URL is generated and sent to the
    Deepgram transcription worker.

    `folder_id` is optional and places the resulting library row
    exactly like every other ingestion entrypoint does.

    Returns 202 Accepted with the media_item_id to poll for status.
    """
    token = bind_log_context(user_id=current_user.id, source_platform="audio")
    try:
        staged = await _resolve_staged_upload(
            payload.upload_key,
            user_id=current_user.id,
            target=UploadTarget.AUDIO,
        )
        file_name = staged.file_name
        _validate_upload_format(
            UploadTarget.AUDIO, file_name=file_name, content_type=staged.content_type
        )
        ext = _upload_extension(file_name)

        user = await database_async.get_user_by_id(current_user.id)
        if not user:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")

        # Where the save goes (task-264). Validated before the quota check so an
        # unusable folder costs nothing to the user's allowance.
        resolved_folder_id = await _resolve_media_organization(
            user_id=user.id,
            folder_id=payload.folder_id,
        )

        # The file is already in S3, so its real duration is read from the
        # container over a presigned GET — a couple of Range requests, not a
        # download. This is the one path that knows the length up front, so the
        # import is admitted on the beta budget in this request, below, once its
        # library row exists: refused before anything is queued, and "too long
        # for one import" refused as such. A container we cannot parse yields 0,
        # which reserves the per-item ceiling (rule 3 of the task-547 decision).
        await _precheck_budget(user.id)
        upload_duration_seconds = await _probe_staged_audio_duration(staged)

        # Same content-key convention as the document upload: the fingerprint of
        # the bytes, scoped to this account (task-393). The library id is
        # independent and random, so re-uploading creates another save even when
        # the content key is identical.
        media_key = generate_uploaded_file_media_key(
            kind=UploadedFileKind.AUDIO,
            owner_user_id=user.id,
            content_fingerprint=staged.content_fingerprint,
        )

        # Cleaned filename when it carries a name of its own, otherwise the
        # `audio_note` label key the app renders with the upload date (task-266,
        # task-400). A voice memo exported as `AUD-20260817-WA0002.opus` has no
        # title to read, and the raw filename was never one.
        derived_title = derive_stored_title(
            [],
            media_type="audio",
            source_platform="audio",
            file_name_candidates=[file_name],
        )
        media_title = derived_title.title
        # No cover and no creator for an audio upload, by construction: the file
        # goes straight to Deepgram, and reading an ID3 `APIC`/`artist` tag would
        # need `mutagen` in the runtime for a payoff limited to ripped podcast
        # episodes, which already get real artwork through the podcast path
        # (task-302 §4, row 11). The tile keeps its media-type icon.

        # Create processing job
        job = ProcessingJob(
            user_id=user.id,
            user_email=user.email,
            source_url="",
            source_platform="audio",
            media_type="audio",
            title=media_title,
        )

        # The job-scoped key the object is promoted to below, recorded on the row
        # so the file outlives the job (task-641).
        audio_s3_key = f"{job.id}.{ext}"
        audio_files = [
            stored_files.audio_file(
                key=audio_s3_key,
                file_name=file_name,
                declared_content_type=staged.content_type,
            )
        ]

        # Durable library entry first (task-240, task-218 §4.3). The folder is
        # organization, so it lands on the library row -- never on the job -- and
        # the row is written before the job so nothing user-owned depends on the
        # pipeline.
        durable_media_item_id = await save_media_for_user(
            user_id=user.id,
            media_key=media_key,
            title=media_title,
            title_label_key=derived_title.label_key,
            source_platform="audio",
            media_type="audio",
            folder_id=resolved_folder_id,
            stored_files=audio_files,
        )
        job.media_item_id = durable_media_item_id

        # One conditional write for the whole import: the transcription bounded by
        # the measured duration, its preview and its translation (rules 4 and 10).
        # The operation is the library row, the one the worker claims under.
        measured_seconds = float(upload_duration_seconds) if upload_duration_seconds > 0 else None
        try:
            await budget_guard.admit_import(
                user.id,
                operation_id=durable_media_item_id,
                acquisition=lambda ctx: [
                    beta_budget.transcription_line(ctx, duration_seconds=measured_seconds)
                ],
                text=TextEstimate(duration_seconds=measured_seconds),
                media_item_id=durable_media_item_id,
            )
        except BudgetRefusedError as refusal:
            from media_summarizer.utils import user_media as user_media_store

            await user_media_store.mark_deleted(
                user_id=user.id, media_item_id=durable_media_item_id, grace_days=0
            )
            raise _budget_refusal(refusal) from refusal

        job = await database_async.create_processing_job(job)

        # Move the uploaded object to the job-scoped key the transcription worker
        # and the deletion cascade expect. Server-side copy: no bytes come back
        # through this Lambda.
        await _promote_staged_upload(staged, bucket=AUDIO_BUCKET, key=audio_s3_key)

        # Generate pre-signed S3 GET URL (10 min validity)
        presigned_url = await s3.generate_presigned_url(
            bucket=AUDIO_BUCKET,
            key=audio_s3_key,
            expiration=AUDIO_PRESIGNED_URL_EXPIRATION,
            http_method="GET",
        )

        # Enqueue transcription message with the pre-signed URL.
        #
        # `media_key` rides along like it does on the document upload: the
        # transcription worker forwards it to the completion event, and that event
        # is what records the transcript location on the content ledger -- the one
        # place the read path resolves a transcript from (task-432). Leaving it out
        # published a completion event with no content identity at all, which the
        # consumer dropped before doing anything: no ledger row, and therefore no
        # readable text for an uploaded audio file.
        await sqs.send_message(
            queue_name=DEEPGRAM_TRANSCRIPTION_QUEUE,
            message_body={
                "job_id": job.id,
                "user_id": user.id,
                "media_key": media_key,
                "source_platform": "audio",
                "audio_url": presigned_url,
                "audio_s3_key": audio_s3_key,
                "original_name": file_name,
                "audio_duration_seconds": upload_duration_seconds,
                "deepgram_mode": "pull",
            },
        )
        # A recording made on the web is WebM, which iOS cannot play back.
        await stored_files.request_listening_copies(
            audio_files, queue_name=DEEPGRAM_TRANSCRIPTION_QUEUE
        )

        log_event(
            logger,
            logging.INFO,
            "media.upload_audio.created",
            "Audio file uploaded and queued for transcription",
            media_item_id=durable_media_item_id,
            job_id=job.id,
            source_platform="audio",
            file_name=file_name,
            file_size_bytes=staged.size_bytes,
            audio_s3_key=audio_s3_key,
        )

        return UploadAudioResponse(
            media_item_id=durable_media_item_id,
            status=job.status.value,
            source_platform="audio",
        )

    except HTTPException:
        raise
    except Exception as exc:
        log_event(
            logger,
            logging.ERROR,
            "media.upload_audio.failed",
            "Audio upload failed",
            error_type=type(exc).__name__,
            error_code="AUDIO_UPLOAD_FAILED",
            exc_info=exc,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to upload audio file",
        )
    finally:
        reset_log_context(token)


async def _stage_shared_conversation(
    messages: List[SharedConversationMessage], *, user_id: str
) -> tuple:
    """Validate a shared conversation and stage its voice notes.

    Returns the domain messages in order and the identity of the selection. Empty
    texts are dropped (a selection can carry a media message with no words); what
    is left must hold at least one message and at most
    ``MAX_CONVERSATION_MESSAGES``. Texts share one ceiling with a shared note,
    ``MAX_SHARED_TEXT_LENGTH`` over the whole selection; each voice note meets the
    checks of a single shared voice note. A voice note is moved under
    ``shared-audio/<user>/conversation/<selection hash>/``, where it stays: the
    library row lists it so the app can play it back (task-641), and the purges
    delete it with the save or the account.
    """
    from media_summarizer.core.media_ingestion.conversation import (
        MAX_CONVERSATION_MESSAGES,
        conversation_content_hash,
    )
    from media_summarizer.core.media_ingestion.domain import (
        ConversationMessage,
        ConversationMessageKind,
    )

    kept: List[SharedConversationMessage] = []
    for message in messages:
        kind = (message.kind or "").strip().lower()
        if kind == "text":
            if (message.text or "").strip():
                kept.append(message)
        elif kind == "voice":
            kept.append(message)
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid message kind: '{message.kind}'. Must be 'text' or 'voice'.",
            )
    if not kept:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Field 'messages' is required and must hold at least one message for share_type=conversation.",
        )
    if len(kept) > MAX_CONVERSATION_MESSAGES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Too many messages ({len(kept)}). Maximum is {MAX_CONVERSATION_MESSAGES}.",
        )
    text_length = sum(
        len((m.text or "").strip()) for m in kept if m.kind.strip().lower() == "text"
    )
    if text_length > MAX_SHARED_TEXT_LENGTH:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Text is too long ({text_length} characters). Maximum is {MAX_SHARED_TEXT_LENGTH}.",
        )

    staged_voices: Dict[int, Any] = {}
    identity: List[tuple] = []
    for index, message in enumerate(kept):
        if message.kind.strip().lower() == "text":
            identity.append(("text", (message.text or "").strip()))
            continue
        staged = await _resolve_staged_upload(
            message.upload_key, user_id=user_id, target=UploadTarget.SHARED_AUDIO
        )
        mime = (message.content_mime_type or staged.content_type or "").strip().lower()
        _validate_upload_format(
            UploadTarget.SHARED_AUDIO, file_name=staged.file_name, content_type=mime
        )
        staged_voices[index] = (staged, mime)
        identity.append(("voice", staged.content_fingerprint))

    if staged_voices:
        # Same early answer as a single voice note: a month with nothing left is
        # an HTTP error on the share sheet, not a job failing a second later.
        await _precheck_budget(user_id)

    selection_hash = conversation_content_hash(identity)
    domain_messages: List[Any] = []
    for index, message in enumerate(kept):
        if index not in staged_voices:
            domain_messages.append(
                ConversationMessage(
                    kind=ConversationMessageKind.TEXT, text=(message.text or "").strip()
                )
            )
            continue
        staged, mime = staged_voices[index]
        duration = await _probe_staged_audio_duration(staged)
        ext = _SHARED_AUDIO_MIME_EXTENSIONS.get(mime, "audio")
        key = f"shared-audio/{user_id}/conversation/{selection_hash}/{index}.{ext}"
        await _promote_staged_upload(staged, bucket=AUDIO_BUCKET, key=key)
        domain_messages.append(
            ConversationMessage(
                kind=ConversationMessageKind.VOICE,
                audio_s3_key=key,
                content_mime_type=mime,
                original_name=message.original_name or staged.file_name,
                duration_seconds=duration,
            )
        )

    log_event(
        logger,
        logging.INFO,
        "media.ingest_shared_content.conversation_staged",
        "Shared conversation staged",
        content_hash=selection_hash,
        message_count=len(domain_messages),
        voice_note_count=len(staged_voices),
    )
    return tuple(domain_messages), selection_hash


def _validate_shared_source_url(
    raw: Optional[str], share_type: SharedContentType
) -> Optional[str]:
    """The page address a shared selection came from, or ``None`` when absent.

    Only a text share has a page behind it: an audio share is a file, and an
    address sent with one is refused rather than silently dropped. The value is
    an absolute ``http(s)`` URL with a host; nothing else is followed or fetched,
    it is only kept on the caller's library row and shown back to them.
    """
    from media_summarizer.core.media_ingestion.domain import (
        SharedContentType as _SharedContentType,
    )

    if raw is None:
        return None
    value = raw.strip()
    if not value:
        return None
    if share_type != _SharedContentType.TEXT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Field 'source_url' is only accepted with share_type=text.",
        )
    if len(value) > MAX_SHARED_SOURCE_URL_LENGTH:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Field 'source_url' is too long ({len(value)} characters). "
                f"Maximum is {MAX_SHARED_SOURCE_URL_LENGTH}."
            ),
        )
    parsed = urlsplit(value)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.hostname:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Field 'source_url' must be an absolute http(s) URL.",
        )
    return value


@router.post("/ingest-shared-content", response_model=IngestSharedContentResponse, status_code=status.HTTP_202_ACCEPTED)
async def ingest_shared_content(
    payload: IngestSharedContentRequest,
    current_user: AuthUser = Depends(get_current_user),
):
    """
    Ingest shared content (text or audio) from mobile share intents.

    Accepts JSON. The `share_type` field determines which path is taken:
    - "text": requires the `text` field with the shared note content. Its
      `source_platform` is `notes` -- neither iOS nor Android tells a share
      extension which app the text came from, so a shared text is a note
      (task-380). `whatsapp` remains the platform of a shared voice note.
    - "audio": requires `upload_key` (the object the client PUT to the presigned URL
      from `POST /api/media/upload-url` with target=shared_audio), `content_mime_type`,
      and `original_name`.

    Returns 202 Accepted with the media_item_id to poll for status.
    """
    from media_summarizer.core.media_ingestion.domain import (
        IngestSharedContentCommand,
        SharedContentType,
        SourcePlatform,
        UserContext,
    )
    from media_summarizer.core.media_ingestion.domain import (
        IngestSharedContentRequest as DomainIngestSharedContentRequest,
    )
    from media_summarizer.core.media_ingestion.errors import (
        MediaIngestionError,
        ResolutionError,
    )
    from media_summarizer.core.media_ingestion.wiring import (
        build_default_ingest_shared_content_use_case,
    )

    token = bind_log_context(user_id=current_user.id, source_platform="shared_content")
    try:
        # Validate share_type
        share_type_clean = (payload.share_type or "").strip().lower()
        if share_type_clean not in ("text", "audio", "conversation"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Invalid share_type: '{payload.share_type}'. "
                    "Must be 'text', 'audio' or 'conversation'."
                ),
            )

        # Validate source_platform
        source_platform_clean = (payload.source_platform or "").strip().lower()
        try:
            domain_source_platform = SourcePlatform(source_platform_clean)
        except ValueError:
            valid_platforms = ', '.join(sp.value for sp in SourcePlatform)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid source_platform: '{payload.source_platform}'. Must be one of: {valid_platforms}.",
            )

        domain_share_type = SharedContentType(share_type_clean)

        # Verify user exists
        user = await database_async.get_user_by_id(current_user.id)
        if not user:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")

        # Where the save goes: the folder must belong to the caller.
        resolved_folder_id = await _resolve_media_organization(
            user_id=user.id,
            folder_id=payload.folder_id,
        )

        # Branch based on share_type
        staged_audio_s3_key: Optional[str] = None
        content_hash: Optional[str] = None
        content_size_bytes: Optional[int] = None
        shared_audio_duration_seconds: int = 0
        conversation: tuple = ()

        origin_url = _validate_shared_source_url(payload.source_url, domain_share_type)

        if domain_share_type == SharedContentType.TEXT:
            # Validate text field
            text_content = (payload.text or "").strip()
            if not text_content:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Field 'text' is required and must not be empty for share_type=text.",
                )
            if len(text_content) > MAX_SHARED_TEXT_LENGTH:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Text is too long ({len(text_content)} characters). Maximum is {MAX_SHARED_TEXT_LENGTH}.",
                )

        elif domain_share_type == SharedContentType.AUDIO:
            staged = await _resolve_staged_upload(
                payload.upload_key,
                user_id=current_user.id,
                target=UploadTarget.SHARED_AUDIO,
            )

            mime = (payload.content_mime_type or staged.content_type or "").strip().lower()
            _validate_upload_format(
                UploadTarget.SHARED_AUDIO, file_name=staged.file_name, content_type=mime
            )

            content_size_bytes = staged.size_bytes

            # Content fingerprint for deduplication: the identity of the bytes S3
            # holds, derived in `_resolve_staged_upload` for every upload flow
            # alike (task-393). The same share sent twice lands on the same
            # `media_key` without this API ever holding the bytes to hash them; a
            # fingerprint that would not be a function of the content is refused
            # there, so there is nothing left to check here.
            content_hash = staged.content_fingerprint

            # The duration comes from the container over a presigned GET. The
            # import is admitted on the beta budget in the ingestion orchestrator,
            # where its job exists (``audio_quota_gate``); this check is only here
            # to answer the share sheet with a real HTTP error when the month has
            # nothing left, instead of a job that fails a second later.
            await _precheck_budget(current_user.id)
            shared_audio_duration_seconds = await _probe_staged_audio_duration(staged)

            # Move the object to the content-addressed key the ingestion
            # orchestrator hands to the transcription worker. Server-side copy.
            ext = _SHARED_AUDIO_MIME_EXTENSIONS.get(mime, "audio")
            staged_audio_s3_key = f"shared-audio/{current_user.id}/{content_hash}.{ext}"
            await _promote_staged_upload(
                staged, bucket=AUDIO_BUCKET, key=staged_audio_s3_key
            )

            log_event(
                logger,
                logging.INFO,
                "media.ingest_shared_content.audio_staged",
                "Shared audio file staged to S3",
                audio_s3_key=staged_audio_s3_key,
                content_hash=content_hash,
                file_size_bytes=content_size_bytes,
            )

        elif domain_share_type == SharedContentType.CONVERSATION:
            conversation, content_hash = await _stage_shared_conversation(
                payload.messages or [], user_id=current_user.id
            )

        # Build the domain command
        domain_request = DomainIngestSharedContentRequest(
            share_type=domain_share_type,
            source_platform=domain_source_platform,
            source_app=payload.source_app,
            locale=payload.locale,
            idempotency_key=payload.idempotency_key,
            text=payload.text if domain_share_type == SharedContentType.TEXT else None,
            content_hash=content_hash,
            content_mime_type=payload.content_mime_type,
            original_name=payload.original_name,
            content_size_bytes=content_size_bytes,
            staged_audio_s3_key=staged_audio_s3_key,
            audio_duration_seconds=shared_audio_duration_seconds,
            folder_id=resolved_folder_id,
            origin_url=origin_url,
            conversation=conversation,
        )
        command = IngestSharedContentCommand(
            user=UserContext(user_id=current_user.id, user_email=user.email),
            request=domain_request,
        )

        # Execute the use case
        use_case = build_default_ingest_shared_content_use_case()
        outcome = await use_case.execute(command)

        log_event(
            logger,
            logging.INFO,
            "media.ingest_shared_content.created",
            "Shared content ingested successfully",
            media_item_id=outcome.media_item_id,
            share_type=share_type_clean,
            source_platform=source_platform_clean,
            deduplicated=outcome.deduplicated,
        )

        return IngestSharedContentResponse(
            media_item_id=outcome.media_item_id,
            status=outcome.status.value,
            source_platform=source_platform_clean,
            deduplicated=outcome.deduplicated if outcome.deduplicated else None,
            duplicate_of_media_item_id=outcome.duplicate_of_media_item_id,
        )

    except HTTPException:
        raise
    except BudgetRefusedError as refusal:
        raise _budget_refusal(refusal)
    except ResolutionError as exc:
        log_event(
            logger,
            logging.WARNING,
            "media.ingest_shared_content.validation_failed",
            "Shared content validation failed in use case",
            error_message=str(exc),
        )
        # Not the exception's text: `ResolutionError` names the resolver that gave
        # up and appends whatever it raised, which is a fact for the log line above
        # (task-397). The app owns the wording, and the confirmation screen already
        # refuses an empty note or an unsupported attachment before it gets here.
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This shared content could not be read",
        )
    except MediaIngestionError as exc:
        log_event(
            logger,
            logging.ERROR,
            "media.ingest_shared_content.failed",
            "Shared content ingestion failed",
            error_type=type(exc).__name__,
            error_code="INGEST_SHARED_CONTENT_FAILED",
            exc_info=exc,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to ingest shared content",
        )
    except Exception as exc:
        log_event(
            logger,
            logging.ERROR,
            "media.ingest_shared_content.failed",
            "Shared content ingestion failed unexpectedly",
            error_type=type(exc).__name__,
            error_code="INGEST_SHARED_CONTENT_FAILED",
            exc_info=exc,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to ingest shared content",
        )
    finally:
        reset_log_context(token)


@router.get("/{media_item_id}", response_model=CanonicalMediaStatusResponse)
async def get_media_item(
    media_item_id: str,
    request: Request,
    current_user: AuthUser = Depends(get_current_user),
):
    token = bind_log_context(user_id=current_user.id, media_item_id=media_item_id)
    try:
        # Ownership is the key: the durable row is looked up under
        # (user_id, media_item_id), so another user's item is indistinguishable
        # from a non-existent one and no separate 403 branch is needed.
        record = await get_media_for_user(media_item_id, current_user.id)

        # Processing state is an optional enrichment. A missing job is a normal,
        # expected outcome once the operational row has expired. The content
        # ledger names the job to look at; it is read here and nowhere else in
        # this handler, so the lookup costs one GetItem.
        transcript = await resolve_content_transcript(record)
        job = await resolve_pipeline_job(
            record, content_job_id=transcript.job_id if transcript else None
        )
        job_status = _canonical_job_status(
            record, job, transcript_available=transcript is not None
        )

        log_event(
            logger,
            logging.INFO,
            "media.get.succeeded",
            "Media item retrieved",
            media_item_id=media_item_id,
            status=job_status.value,
            has_job=job is not None,
        )

        # No artifact list here any more (task-270): a scope holds a timestamped
        # history, several entries per type, and the AI tab reads it from
        # GET /api/artifacts?scope=media&scope_id=... in one call. Embedding a
        # "current artifact per type" projection here is the assumption the
        # append-only model removes.
        # A re-hosted cover is stored as an `s3://` locator; the client must
        # never see one, so it is signed here exactly as the list endpoint does
        # (task-302 §5.5). A hotlinked URL passes straight through.
        cover_url = await cover_capture.resolve_cover_url(record.thumbnail_url)

        # Resolve the source preview as one content/status pair. An artifact can
        # finish after the library read above, before its projection is copied;
        # the service then reads the ready body instead of announcing an empty
        # preview. Ingestion readiness never waits for this separate generation.
        review_blurb, review_blurb_status = await _resolve_review_blurb(
            record, job, job_status
        )
        record = record.model_copy(update={"review_blurb": review_blurb})

        return CanonicalMediaStatusResponse(
            media_item=_build_media_item_contract(
                record,
                job,
                job_status,
                cover_url=cover_url,
                source_language=transcript.source_language if transcript else None,
                review_blurb_status=review_blurb_status,
            ),
            processing_job=_build_processing_job_contract(record, job, job_status),
        )

    except HTTPException:
        raise
    except Exception as exc:
        log_event(
            logger,
            logging.ERROR,
            "media.get.failed",
            "Failed to retrieve media item",
            media_item_id=media_item_id,
            error_type=type(exc).__name__,
            error_code="GET_FAILED",
            exc_info=exc,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve media item",
        )
    finally:
        reset_log_context(token)


@router.delete("/{media_item_id}", response_model=DeleteMediaResponse)
async def delete_media_item(
    media_item_id: str,
    current_user: AuthUser = Depends(get_current_user),
) -> DeleteMediaResponse:
    """Delete one media item from the user's library.

    The item disappears from every read surface immediately and is destroyed for
    good after the grace window (see ``core/services/media_deletion_service.py``
    and ``docs/DATA_RETENTION.md``). This is the only path in the system allowed
    to schedule a library row for purge.

    Idempotent: deleting an already-deleted item returns 200 with the original
    ``purge_at`` rather than 404, so a client retrying on a flaky network cannot
    turn a successful deletion into an error — nor push the purge date out.
    """
    token = bind_log_context(user_id=current_user.id, media_item_id=media_item_id)
    try:
        result = await media_deletion_service.delete_media_for_user(
            user_id=current_user.id,
            media_item_id=media_item_id,
        )
        return DeleteMediaResponse(
            media_item_id=result.media_item_id,
            deleted_at=result.deleted_at,
            purge_at=result.purge_at,
            grace_days=media_deletion_service.PURGE_GRACE_DAYS,
        )
    except media_deletion_service.MediaNotFound:
        log_event(
            logger,
            logging.WARNING,
            "media.delete.not_found",
            "Media item not found",
            media_item_id=media_item_id,
            error_code="MEDIA_NOT_FOUND",
        )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Media item not found"
        )
    except Exception as exc:
        log_event(
            logger,
            logging.ERROR,
            "media.delete.failed",
            "Failed to delete media item",
            media_item_id=media_item_id,
            error_type=type(exc).__name__,
            error_code="DELETE_FAILED",
            exc_info=exc,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete media item",
        )
    finally:
        reset_log_context(token)


@router.patch("/{media_id}", response_model=PatchMediaResponse)
async def patch_media(
    media_id: str,
    payload: PatchMediaRequest,
    current_user: AuthUser = Depends(get_current_user),
) -> PatchMediaResponse:
    """Update one library item: move it to a folder, rename it, or both.

    The two halves are independent use cases and are dispatched as such — a
    folder move to ``folder_service``, a rename to ``media_rename_service``,
    which also refreshes the title denormalized on the search index.
    """
    sent = payload.model_fields_set
    wants_folder = "folder_id" in sent
    wants_title = "title" in sent
    if not wants_folder and not wants_title:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Nothing to update: send folder_id, title, or both",
        )

    response = PatchMediaResponse(status="success", media_id=media_id)
    try:
        if wants_folder:
            result = await folder_service.assign_folder_to_media(
                user_id=current_user.id,
                media_id=media_id,
                folder_id=payload.folder_id,
            )
            response.media_id = result["media_id"]
            response.folder_id = result["folder_id"]
            response.previous_folder_id = result["previous_folder_id"]

        if wants_title:
            response.title = await media_rename_service.rename_media_for_user(
                user_id=current_user.id,
                media_item_id=media_id,
                title=payload.title or "",
            )

        return response
    except media_rename_service.MediaNotFound:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Media item not found"
        )
    except ValueError as e:
        # `folder_service` and `media_rename_service` both raise these, and both
        # word them by id — "Folder <uuid> not found", "Media item <uuid> not
        # found". The id belongs in the log, not on the wire (task-397).
        logger.warning(f"Rejected media patch {media_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This change was refused",
        )
    except Exception as e:
        logger.error(f"Error patching media {media_id}: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update media item",
        )


# ---------- Raw Content models ----------

class RawContentResponse(BaseModel):
    status: str = "success"
    media_item_id: str
    content: str = Field(..., description="Formatted raw content (transcript, extracted text, OCR)")
    content_type: str = Field(..., description="MIME type of the content (text/plain)")
    media_type: Optional[str] = Field(None, description="Type of media (podcast, article, video, audio)")
    source_format: Optional[str] = Field(
        None,
        description="Content family of the source material (plain_text, article_text, social_post, ocr, markdown)",
    )
    translation: Optional[dict] = Field(
        None,
        description=(
            "Translation provenance when the content was translated to the "
            "save's fixed reading_language (task-545): is_translated, "
            "translated_from, target_language, detected_language, "
            "detection_method, translation_pending, translation_status. "
            "translation_status is one of: queued, in_progress, done, failed, null. "
            "When translation_pending is true (status queued/in_progress), "
            "the client should poll again. On status=failed, do not poll. "
            "Always null when variant=original: that read resolves no translation."
        ),
    )
    variant: RawContentVariant = Field(
        DEFAULT_RAW_CONTENT_VARIANT,
        description=(
            "Which body this response carries (task-419), echoing the ?variant= "
            "query parameter: 'translated' (the default) is the cached translation "
            "when one exists and the source text otherwise; 'original' is always "
            "the source text."
        ),
    )


# ---------- Raw Content endpoint ----------

@router.get("/{media_item_id}/raw-content", response_model=RawContentResponse)
async def get_media_raw_content(
    media_item_id: str,
    request: Request,
    variant: RawContentVariant = DEFAULT_RAW_CONTENT_VARIANT,
    current_user: AuthUser = Depends(get_current_user),
):
    """Retrieve the raw content (transcript, extracted text, or OCR result) for a media item.

    Returns the formatted source content regardless of media type:
    - Audio/Video/Podcast: formatted transcript (Deepgram, captions, RSS)
    - Articles: extracted text (trafilatura)
    - Social posts: raw text of the post
    - Images/PDFs: OCR result

    The response format is consistent: plain text whose paragraphs are separated
    by a blank line. Clients split on blank lines to render paragraphs.

    Query Parameters:
        variant: Which body to serve (task-419). Left out, or ``translated``, the
            answer is the cached translation into the language captured on this
            save, or the source text while that translation is unavailable.
            Changing the account's preference never changes this target.
            ``original`` serves the source text even when a translation is cached — the "View the original" control of the Reader
            tab — and resolves no translation, so it neither reads nor arms one.
            Anything else is a 422.
    """
    token = bind_log_context(user_id=current_user.id, media_item_id=media_item_id)
    try:
        record = await get_media_for_user(media_item_id, current_user.id)

        # Unlike the library reads, this one genuinely needs the text. Its
        # location is the content's, resolved off the global ledger, so a save
        # that reuses another account's ingestion keeps reading it after that
        # account is erased (task-432). No location at all is a 404 on the
        # content, not on the item.
        transcript = await resolve_content_transcript(record)
        if transcript is None:
            log_event(
                logger,
                logging.INFO,
                "media.raw_content.not_available",
                "Raw content unavailable: the content ledger names no transcript",
                media_item_id=media_item_id,
            )
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Raw content is no longer available for this media item",
            )

        raw = await get_raw_content(
            transcript,
            reading_language=record.reading_language,
            variant=variant,
            # A missing translation this read asks for is charged to this save.
            payer=TranslationPayer(user_id=current_user.id, operation_id=media_item_id),
        )

        log_event(
            logger,
            logging.INFO,
            "media.raw_content.succeeded",
            "Raw content retrieved",
            media_item_id=media_item_id,
            source_format=raw.source_format,
            content_length=len(raw.content),
            is_translated=(raw.translation or {}).get("is_translated", False),
            variant=raw.variant,
        )

        return RawContentResponse(
            status="success",
            media_item_id=media_item_id,
            content=raw.content,
            content_type=raw.content_type,
            media_type=raw.media_type,
            source_format=raw.source_format,
            translation=raw.translation,
            variant=raw.variant,
        )

    except RawContentNotAvailableError as exc:
        log_event(
            logger,
            logging.INFO,
            "media.raw_content.not_available",
            "Raw content not yet available",
            media_item_id=media_item_id,
        )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        )
    except HTTPException:
        raise
    except Exception as exc:
        log_event(
            logger,
            logging.ERROR,
            "media.raw_content.failed",
            "Failed to retrieve raw content",
            media_item_id=media_item_id,
            error_type=type(exc).__name__,
            error_code="RAW_CONTENT_FAILED",
            exc_info=exc,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve raw content",
        )
    finally:
        reset_log_context(token)


# ---------- Stored file endpoint ----------


class MediaFile(BaseModel):
    url: str = Field(
        ...,
        description=(
            "Presigned S3 GET, served inline with the original name and the exact "
            "Content-Type. Valid for `expires_in_seconds`; ask the route again on a 403."
        ),
    )
    file_name: str = Field(..., description="The file's name as the user sent it")
    content_type: str = Field(..., description="MIME type of the bytes behind `url`")
    kind: StoredFileKind = Field(..., description="document, image, text or audio")


class MediaFilesResponse(BaseModel):
    media_item_id: str
    files: List[MediaFile] = Field(
        ...,
        description=(
            "One entry for an import or a shared voice note; one per voice note, in "
            "the conversation's order, for a shared conversation."
        ),
    )
    expires_in_seconds: int


@router.get("/{media_item_id}/file", response_model=MediaFilesResponse)
async def get_media_file(
    media_item_id: str,
    current_user: AuthUser = Depends(get_current_user),
):
    """Links to the file(s) the user sent with this save (task-641).

    The original, as sent: the apps open a document, an image or a text with what
    the device has and play an audio themselves. An audio in a container iOS
    cannot play (Ogg/Opus, WebM, AMR) is served as its AAC listening copy once the
    worker has produced it, and as the original until then.

    404 for a media of another account, a deleted one, or one with no file (a
    link, a shared text): the same answer for all three, as everywhere under
    ``/api/media``.
    """
    token = bind_log_context(user_id=current_user.id, media_item_id=media_item_id)
    try:
        record = await get_media_for_user(media_item_id, current_user.id)
        if not record.stored_files:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="This media item has no file",
            )
        served = await stored_files.served_files(record.stored_files)
        log_event(
            logger,
            logging.INFO,
            "media.file.served",
            "Stored file links signed",
            media_item_id=media_item_id,
            file_count=len(served),
            file_kind=served[0].kind.value,
            listening_copies=sum(
                1 for entry in served if entry.content_type == stored_files.LISTENING_COPY_CONTENT_TYPE
            ),
        )
        return MediaFilesResponse(
            media_item_id=media_item_id,
            files=[
                MediaFile(
                    url=entry.url,
                    file_name=entry.file_name,
                    content_type=entry.content_type,
                    kind=entry.kind,
                )
                for entry in served
            ],
            expires_in_seconds=stored_files.FILE_URL_EXPIRATION_SECONDS,
        )
    except HTTPException:
        raise
    except Exception as exc:
        log_event(
            logger,
            logging.ERROR,
            "media.file.failed",
            "Failed to sign the stored file links",
            media_item_id=media_item_id,
            error_type=type(exc).__name__,
            error_code="MEDIA_FILE_FAILED",
            exc_info=exc,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve the media file",
        )
    finally:
        reset_log_context(token)
