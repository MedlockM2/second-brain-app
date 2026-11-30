"""
Durable canonical record of a media item saved by a user.

THE source of truth for "what is in my library". Introduced by task-240 per the
owner-validated Option A of
``docs/research/task-218-durable-media-library-persistence/README.md`` (§4.1-4.3).

How it relates to the other stores:

    user_media          durable, user-owned. Never expires unless the user
                        deletes the item. Answers "what did I save, how is it
                        organized, is it ready".
    processing_jobs     purely operational and expirable. Answers "what is the
                        pipeline doing right now". Its disappearance must be
                        invisible to the library.
    media_artifacts     user-owned generated content, scoped by media_key.
    media_idempotence   global per-content processing ledger, keyed by media_key.

Identity
--------
``media_item_id`` identifies one user save, while ``media_key`` identifies the
content globally. Saving the same content twice therefore creates two opaque
``mi_`` ids that may carry different folders while both point at the same
transcript and artifact history.

Nullability
-----------
``processing_status`` and ``last_job_id`` are ``None`` by default and stay
optional forever (invariant I3). They are denormalised operational hints: the
library must render fully without them, and ``last_job_id`` is explicitly allowed
to point at a job that no longer exists.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional
from uuid import uuid4

from pydantic import BaseModel, Field

# Bumped when the persisted shape changes in a way readers must know about.
USER_MEDIA_SCHEMA_VERSION = 1

# Sort-key segment used when a row has no folder, so folder_sort_key is always
# present and the folder LSI never silently drops an item.
NO_FOLDER_SEGMENT = "none"


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


class UserMediaStatus(str, Enum):
    """Lifecycle of the *library entry*, not of the pipeline.

    Deliberately coarse: the library only needs to know whether the entry is
    usable. The fine-grained pipeline stages stay in ``processing_jobs``, which
    is allowed to disappear.
    """

    PENDING = "pending"
    PROCESSING = "processing"
    READY = "ready"
    FAILED = "failed"


def new_media_item_id() -> str:
    """Return the opaque id of one save, independent from content identity."""
    return f"mi_{uuid4().hex}"


def build_folder_sort_key(folder_id: Optional[str], saved_at: datetime) -> str:
    """Composite LSI range key: one folder's contents in a single Query."""
    return f"{folder_id or NO_FOLDER_SEGMENT}#{saved_at.isoformat()}"


class StoredFileKind(str, Enum):
    """What a file the user sent is, as the apps decide how to open it (task-641).

    Stable values: they are returned by the API and stored on the row.
    """

    DOCUMENT = "document"
    IMAGE = "image"
    TEXT = "text"
    AUDIO = "audio"


class StoredFileBucket(str, Enum):
    """Which bucket holds a stored file, by role rather than by name.

    The row outlives any one environment's naming: the name is read from the
    environment (``DOCUMENT_BUCKET``, ``AUDIO_BUCKET``) when the file is served or
    deleted.
    """

    DOCUMENTS = "documents"
    AUDIO = "audio"


class StoredFile(BaseModel):
    """One file the user sent with this save, kept as they sent it (task-641).

    Written once by the create path, alongside the row: an imported document,
    text or image, a recorded or imported audio, a shared voice note, each voice
    note of a shared conversation in its order, the PDF a shared link answered.
    Nothing else names these objects durably -- the processing job that knows
    them expires after 90 days -- so this is what the file route serves and what
    the purges delete.
    """

    bucket: StoredFileBucket
    key: str
    #: The name the file had on the user's device, which the download carries.
    file_name: str
    #: The MIME type of the bytes as stored, which the download carries.
    content_type: str
    kind: StoredFileKind

    def to_dynamodb_item(self) -> Dict[str, str]:
        return {
            "bucket": self.bucket.value,
            "key": self.key,
            "file_name": self.file_name,
            "content_type": self.content_type,
            "kind": self.kind.value,
        }


def parse_stored_files(raw: Any) -> List[StoredFile]:
    """The ``stored_files`` attribute of a raw row, the entries this reader knows.

    Tolerant like the rest of ``from_dynamodb_item``: an entry in a shape this
    reader does not know is dropped rather than making the row unreadable. Used
    directly by the purge stream, which holds the raw image and not a record.
    """
    if not isinstance(raw, list):
        return []
    files: List[StoredFile] = []
    for entry in raw:
        if not isinstance(entry, dict):
            continue
        try:
            files.append(StoredFile(**entry))
        except ValueError:
            continue
    return files


class ReviewBlurb(BaseModel):
    """The triage card: what this is, and what is in it.

    Two fields rather than one paragraph because the triage screen is scanned, not
    read: the user has three seconds and three buttons. ``hook`` is the headline,
    ``points`` the bullets. A third field naming the audience shipped briefly and
    was dropped — it repeated what the hook already said.
    """

    hook: str
    points: List[str] = Field(default_factory=list)


class UserMediaRecord(BaseModel):
    """One saved media item, owned by exactly one user."""

    # --- identity / ownership (write-once, by the create path only) ----------
    user_id: str
    media_item_id: str
    # Content identity. Maps a library row back to the global processing ledger and
    # to other users' copies of the same content. Two shapes, and the prefix is what
    # tells them apart: `mkey_v1_<sha256>` for content a public locator names, which
    # every account shares, and `acct_mkey_v1_<sha256>` for a file this account sent,
    # which no other account can compute (see `services/media_identity.py`).
    media_key: str
    # Account preference captured once for this save, independent of the source
    # language below. Re-saving the content may capture a different language.
    reading_language: Optional[str] = None

    # --- display metadata ----------------------------------------------------
    title: Optional[str] = None
    # What to call the item when nothing named it (task-400). A stable key --
    # ``photo``, ``article``, ``x_post``, ``saved_item``... -- that the app maps to
    # its own catalogues and renders as "<label> — <saved_at>" in the reader's
    # language. Building that sentence here would freeze English and a C-locale
    # date into the row, which is what an fr-FR tester saw as "Article — 10 Sep
    # 2026".
    #
    # `title` wins whenever it is set: a worker that later learns the real title
    # writes it and this key simply stops being read, so no write has to remove it
    # (``update_attributes`` cannot REMOVE anyway).
    title_label_key: Optional[str] = None
    # Who publishes the media, not who wrote it: a channel, a show, a site, an
    # account (task-302 §7.3). One field, publisher-first -- in five of six
    # sources the entity a reader recognises is the publisher, not a person.
    creator_name: Optional[str] = None
    source_url: Optional[str] = None
    source_platform: Optional[str] = None
    media_type: Optional[str] = None
    duration_seconds: Optional[int] = None
    thumbnail_url: Optional[str] = None
    language: Optional[str] = None
    # The page a shared text was selected on, as the browser extension sent it
    # (`source_url` of ingest-shared-content). Written once by the create path and
    # by nothing else: unlike `source_url`, which is the content's locator and is
    # refreshed from the job on every save of the same content, this address is
    # what *this* user was reading, so no mirror or duplicate finalisation may
    # copy it across accounts.
    origin_url: Optional[str] = None
    # The files the user sent with this save, in their order (task-641). Empty for
    # a link, a shared text or anything else the pipeline fetched itself. Written
    # by the create path only; a deduplicated save of the same file carries the
    # same keys, because they are derived from the content.
    stored_files: List[StoredFile] = Field(default_factory=list)

    # --- mirrored generated content (task-323) --------------------------------
    # The triage card of the ``review_blurb`` artifact, copied here when that
    # artifact completes so the library list renders it without one artifact lookup
    # and one S3 download per row. The artifact stays the source of truth; this is a
    # read cache, always nullable (an item whose blurb has not been generated, or
    # whose generation failed, is a normal library row).
    #
    # Absent from ``to_dynamodb_item``: nothing can have generated a blurb for a
    # media the user is saving right now, so the attribute only ever appears through
    # the ``update_attributes`` copy. That is also why adding it is not a schema
    # change readers must know about — hence no ``USER_MEDIA_SCHEMA_VERSION`` bump,
    # and none either when it went from prose to the three structured fields.
    review_blurb: Optional[ReviewBlurb] = None

    # --- organization (user-authored: never clobbered by the pipeline) -------
    # Exactly one folder, defaulting to the user's "Uncategorized" folder so an
    # entry is always reachable through folder navigation.
    folder_id: Optional[str] = None

    # --- ordering ------------------------------------------------------------
    saved_at: datetime = Field(default_factory=_now_utc)
    updated_at: datetime = Field(default_factory=_now_utc)

    # --- denormalised operational hints (nullable by contract, invariant I3) --
    processing_status: Optional[UserMediaStatus] = None
    # Pointer for debugging and correlation. Global content reads prefer
    # media_key; direct document/audio uploads use this owned pointer.
    last_job_id: Optional[str] = None

    # --- soft deletion: written ONLY by the user-deletion use case -----------
    deleted_at: Optional[datetime] = None
    purge_at: Optional[int] = None

    schema_version: int = USER_MEDIA_SCHEMA_VERSION

    @property
    def folder_sort_key(self) -> str:
        return build_folder_sort_key(self.folder_id, self.saved_at)

    @property
    def is_deleted(self) -> bool:
        return self.deleted_at is not None

    def to_dynamodb_item(self) -> Dict[str, Any]:
        """Serialize for the one-row-per-save create.

        Only the create path uses this. Every later mutation is an
        attribute-level ``UpdateItem`` (invariant I1), so this method never has
        to preserve a field written by someone else.

        ``deleted_at`` and ``purge_at`` are deliberately never emitted here: a
        freshly saved row is not in a deleted state, and only the deletion use
        case may write them.
        """
        item: Dict[str, Any] = {
            "user_id": self.user_id,
            "media_item_id": self.media_item_id,
            "media_key": self.media_key,
            "reading_language": self.reading_language,
            "saved_at": self.saved_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "folder_sort_key": self.folder_sort_key,
            "schema_version": self.schema_version,
        }
        optional: Dict[str, Any] = {
            "title": self.title,
            "title_label_key": self.title_label_key,
            "creator_name": self.creator_name,
            "source_url": self.source_url,
            "source_platform": self.source_platform,
            "media_type": self.media_type,
            "duration_seconds": self.duration_seconds,
            "thumbnail_url": self.thumbnail_url,
            "language": self.language,
            "origin_url": self.origin_url,
            "folder_id": self.folder_id,
            "processing_status": (
                self.processing_status.value if self.processing_status else None
            ),
            "last_job_id": self.last_job_id,
        }
        for key, value in optional.items():
            if value is not None and value != "":
                item[key] = value
        if self.stored_files:
            item["stored_files"] = [f.to_dynamodb_item() for f in self.stored_files]
        return item

    @classmethod
    def from_dynamodb_item(cls, item: Dict[str, Any]) -> "UserMediaRecord":
        payload = dict(item)
        # Derived on write, recomputed from folder_id + saved_at on read.
        payload.pop("folder_sort_key", None)

        for field_name in ("saved_at", "updated_at", "deleted_at"):
            raw = payload.get(field_name)
            if isinstance(raw, str) and raw:
                payload[field_name] = datetime.fromisoformat(raw)
            elif raw in ("", None):
                payload.pop(field_name, None)

        status = payload.get("processing_status")
        if status:
            try:
                payload["processing_status"] = UserMediaStatus(status)
            except ValueError:
                # A status from a future or legacy writer must not make the whole
                # library row unreadable: degrade to "unknown" rather than raise.
                payload["processing_status"] = None
        else:
            payload.pop("processing_status", None)

        # DynamoDB numbers come back as Decimal.
        for field_name in ("duration_seconds", "purge_at", "schema_version"):
            raw = payload.get(field_name)
            if raw is not None:
                try:
                    payload[field_name] = int(raw)
                except (TypeError, ValueError):
                    payload.pop(field_name, None)

        # Same policy as ``processing_status`` above: a blurb written in a shape this
        # reader does not know — the v1 prose, a half-purged row — must not make the
        # whole library row unreadable. Drop the attribute and keep the row.
        blurb = payload.get("review_blurb")
        if blurb is not None and not isinstance(blurb, dict):
            payload.pop("review_blurb", None)

        payload["stored_files"] = parse_stored_files(payload.get("stored_files"))

        return cls(**payload)
