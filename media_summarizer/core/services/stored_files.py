"""
The files a user sent with a save: what they are, how they are served, how they go.

Task-641. The owner's rule (2026-11-27): the apps open an imported document,
image or text with what the device already has -- QuickLook on iOS, the app that
reads it on Android, the browser on the web -- and play an audio themselves. So
the server serves each original exactly as the user sent it, with one exception:
an audio iOS cannot play gets a listening copy.

Where the files are named
-------------------------
On the library row (``UserMediaRecord.stored_files``), written by the create
path. The processing job that also knows the keys expires after 90 days, and the
row is the only durable record of a save, so it is the one place every reader
here -- the file route, the media purge, the account purge -- looks.

The listening copy
------------------
AVPlayer plays neither Ogg Opus nor WebM, Safari does not play Ogg Opus
reliably, and AMR plays nowhere reliably. A WhatsApp voice note is Ogg Opus and
the web app records WebM, so an audio in one of those containers gets an AAC copy
(`.m4a`) next to it: ``<original key>.listen.m4a``. Derived from the original key
rather than recorded, which keeps it inside every prefix the purges already sweep
(``<job_id>``, ``shared-audio/<user_id>/``) and lets the route find it with one
HEAD. The Deepgram worker produces it, best-effort (``listening_copy`` there):
when it is missing the route serves the original.
"""

from __future__ import annotations

import asyncio
import logging
import os
from dataclasses import dataclass
from typing import Iterable, List, Optional
from urllib.parse import quote

from media_summarizer.core.models.user_media import (
    StoredFile,
    StoredFileBucket,
    StoredFileKind,
)
from media_summarizer.utils import s3, sqs
from media_summarizer.utils.env import required_env
from media_summarizer.utils.logging_config import log_event

logger = logging.getLogger(__name__)

#: How long a file link stays valid. Long enough for a reader to listen to the
#: longest audio one import admits (240 min) without a reload: a player streams
#: with Range requests that all carry the same URL, and each one is checked
#: against this expiry. S3 ends the link earlier when the temporary credentials
#: of the Lambda role that signed it expire first; either way the client asks the
#: route again on a 403.
FILE_URL_EXPIRATION_SECONDS = 6 * 3600

#: The containers that get a listening copy, by extension of the stored key.
LISTENING_COPY_SOURCE_EXTENSIONS = frozenset({"ogg", "opus", "webm", "amr"})
LISTENING_COPY_SUFFIX = ".listen.m4a"
LISTENING_COPY_CONTENT_TYPE = "audio/mp4"

#: Exact MIME types of every extension the import accepts. Taken from the
#: extension, never from what the client declared on its PUT: the download has to
#: say what the bytes are, and the extension is what the format check vouched for.
_DOCUMENT_CONTENT_TYPES = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "txt": "text/plain",
    "text": "text/plain",
    "md": "text/markdown",
    "markdown": "text/markdown",
    "rtf": "application/rtf",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "tiff": "image/tiff",
    "tif": "image/tiff",
    "bmp": "image/bmp",
    "heif": "image/heif",
    "heic": "image/heic",
}
_AUDIO_CONTENT_TYPES = {
    "mp3": "audio/mpeg",
    "m4a": "audio/mp4",
    "aac": "audio/aac",
    # A `.opus` file is Ogg-encapsulated Opus (RFC 7845): its container is Ogg.
    "ogg": "audio/ogg",
    "opus": "audio/ogg",
    "wav": "audio/wav",
    "flac": "audio/flac",
    "webm": "audio/webm",
    "amr": "audio/amr",
}
_TEXT_EXTENSIONS = frozenset({"txt", "text", "md", "markdown", "rtf"})
_IMAGE_EXTENSIONS = frozenset({"jpg", "jpeg", "png", "tiff", "tif", "bmp", "heif", "heic"})


def _extension(name: str) -> str:
    base = name.rsplit("/", 1)[-1]
    return base.rsplit(".", 1)[-1].lower() if "." in base else ""


def bucket_name(bucket: StoredFileBucket) -> str:
    if bucket is StoredFileBucket.DOCUMENTS:
        return required_env("DOCUMENT_BUCKET")
    return required_env("AUDIO_BUCKET")


# ---------------------------------------------------------------------------
# Describing a file at creation
# ---------------------------------------------------------------------------


def document_file(*, key: str, file_name: str, declared_content_type: str) -> StoredFile:
    """An imported document, text or image, or the PDF a shared link answered."""
    ext = _extension(file_name)
    if ext in _IMAGE_EXTENSIONS:
        kind = StoredFileKind.IMAGE
    elif ext in _TEXT_EXTENSIONS:
        kind = StoredFileKind.TEXT
    else:
        kind = StoredFileKind.DOCUMENT
    return StoredFile(
        bucket=StoredFileBucket.DOCUMENTS,
        key=key,
        file_name=file_name,
        content_type=_DOCUMENT_CONTENT_TYPES.get(ext)
        or declared_content_type
        or "application/octet-stream",
        kind=kind,
    )


def audio_file(
    *, key: str, file_name: Optional[str], declared_content_type: Optional[str]
) -> StoredFile:
    """A recorded, imported or shared audio, or one voice note of a conversation.

    The stored key's extension decides the MIME type: for a shared voice note it
    was itself derived from the declared type, and for an import it is the one
    the format check accepted.
    """
    ext = _extension(key)
    name = (file_name or "").strip() or key.rsplit("/", 1)[-1]
    return StoredFile(
        bucket=StoredFileBucket.AUDIO,
        key=key,
        file_name=name,
        content_type=_AUDIO_CONTENT_TYPES.get(ext)
        or (declared_content_type or "").strip().lower()
        or "application/octet-stream",
        kind=StoredFileKind.AUDIO,
    )


def file_kind(files: Iterable[StoredFile]) -> Optional[StoredFileKind]:
    """What the save's file is, for the detail response: ``None`` when it has none.

    A save holds either one file or the voice notes of one conversation, so the
    first file's kind is the kind of all of them.
    """
    for stored in files:
        return stored.kind
    return None


# ---------------------------------------------------------------------------
# Listening copy
# ---------------------------------------------------------------------------


def key_needs_listening_copy(key: str) -> bool:
    """Whether an audio stored under this key gets a listening copy."""
    return _extension(key) in LISTENING_COPY_SOURCE_EXTENSIONS


def needs_listening_copy(stored: StoredFile) -> bool:
    return stored.kind is StoredFileKind.AUDIO and key_needs_listening_copy(stored.key)


def listening_copy_key(key: str) -> str:
    return f"{key}{LISTENING_COPY_SUFFIX}"


#: The field of a Deepgram queue message that asks for a listening copy instead
#: of a transcription. Its value is the original's key in ``AUDIO_BUCKET``.
LISTENING_COPY_MESSAGE_FIELD = "listening_copy_s3_key"


async def request_listening_copies(files: Iterable[StoredFile], *, queue_name: str) -> None:
    """Ask the Deepgram worker for the listening copy of each audio that needs one.

    One message per file, on the transcription queue: that worker is the only
    one whose image carries ffmpeg, and a message of its own gives the
    transcoding its own invocation and timeout, so a slow encode never eats into
    a transcription. Best-effort like the copy itself: a message that cannot be
    sent is logged and the route serves the original.
    """
    for stored in files:
        if not needs_listening_copy(stored):
            continue
        try:
            await sqs.send_message(
                queue_name=queue_name,
                message_body={LISTENING_COPY_MESSAGE_FIELD: stored.key},
            )
        except Exception as exc:  # noqa: BLE001 - never fails the save
            log_event(
                logger,
                logging.WARNING,
                "media.listening_copy.not_requested",
                "Could not ask for the listening copy of an audio; the original is served",
                audio_s3_key=stored.key,
                error_type=type(exc).__name__,
            )


# ---------------------------------------------------------------------------
# Serving
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ServedFile:
    url: str
    file_name: str
    content_type: str
    kind: StoredFileKind


def _content_disposition(file_name: str) -> str:
    """``inline`` with the original name, readable by every client.

    RFC 6266: an ASCII ``filename`` for the clients that read only that one, and
    the exact UTF-8 name in ``filename*``.
    """
    ascii_name = (
        file_name.encode("ascii", "replace").decode("ascii").replace('"', "'").replace("\\", "_")
    )
    return f"inline; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(file_name, safe='')}"


async def _served_object(stored: StoredFile) -> tuple[str, str, str]:
    """``(key, file_name, content_type)`` to serve for one stored file."""
    if needs_listening_copy(stored):
        copy_key = listening_copy_key(stored.key)
        try:
            exists = await s3.object_exists(bucket_name(stored.bucket), copy_key)
        except Exception as exc:  # noqa: BLE001 - the original is always servable
            logger.warning(
                "Could not look up the listening copy of %s: %s", stored.key, type(exc).__name__
            )
            exists = False
        if exists:
            stem = os.path.splitext(stored.file_name)[0] or stored.file_name
            return copy_key, f"{stem}.m4a", LISTENING_COPY_CONTENT_TYPE
    return stored.key, stored.file_name, stored.content_type


async def served_files(files: List[StoredFile]) -> List[ServedFile]:
    """Signed, inline links to every stored file, in their order."""
    objects = await asyncio.gather(*(_served_object(stored) for stored in files))
    urls = await s3.generate_presigned_downloads(
        [
            (bucket_name(stored.bucket), key, content_type, _content_disposition(name))
            for stored, (key, name, content_type) in zip(files, objects)
        ],
        expiration=FILE_URL_EXPIRATION_SECONDS,
    )
    return [
        ServedFile(url=url, file_name=name, content_type=content_type, kind=stored.kind)
        for url, stored, (_, name, content_type) in zip(urls, files, objects)
    ]


# ---------------------------------------------------------------------------
# Deleting
# ---------------------------------------------------------------------------


async def delete_stored_files(files: Iterable[StoredFile]) -> int:
    """Delete these files and their listening copies. Returns how many objects.

    Unconditional, like ``media_purge_service.purge_job_objects``: whether the
    files may go is the caller's decision. Deleting a key that is already gone
    succeeds, so a replayed purge is harmless and a copy that was never produced
    costs one no-op request.
    """
    deleted = 0
    for stored in files:
        bucket = bucket_name(stored.bucket)
        keys = [stored.key]
        if needs_listening_copy(stored):
            keys.append(listening_copy_key(stored.key))
        for key in keys:
            await s3.delete_object(bucket, key)
            deleted += 1
    return deleted
