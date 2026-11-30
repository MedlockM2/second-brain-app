"""
The listening copy of a stored audio iOS cannot play (task-641).

AVPlayer plays neither Ogg Opus nor WebM, Safari does not play Ogg Opus
reliably, and AMR plays nowhere reliably. A WhatsApp voice note is Ogg Opus and
the web app records WebM, so those files get an AAC copy next to them, under the
key ``stored_files.listening_copy_key`` derives. The file route serves the copy
once it exists and the original until then.

Runs on the Deepgram queue, one message per file (``stored_files.
request_listening_copies``): this worker's image is the one that carries ffmpeg,
and a message of its own gives the encode its own invocation, so a slow one never
eats into a transcription's timeout.

Memory: the original is streamed from S3 into ffmpeg's stdin a chunk at a time,
and the copy is written to the Lambda's ephemeral disk then uploaded in 8 MB
parts, so neither file is ever held in memory (the task-620 constraint: an audio
import goes up to 250 MB).

Best-effort, always: this never raises. Whatever goes wrong is logged with a
stable outcome and the message is acknowledged; the route serves the original.
No quota is charged for it.
"""

from __future__ import annotations

import asyncio
import logging
import os
import shutil
import tempfile
import time
from contextlib import aclosing
from enum import Enum

from media_summarizer.core.services import stored_files
from media_summarizer.utils import s3
from media_summarizer.utils.env import required_env
from media_summarizer.utils.logging_config import log_event

logger = logging.getLogger(__name__)

#: Under the worker's 600 s Lambda timeout, with room left for the upload. Covers
#: the longest audio one import admits (240 min) by a wide margin: decoding Opus
#: and encoding AAC runs at tens of times real time on one core.
TRANSCODE_TIMEOUT_SECONDS = 480

#: Speech, for the most part -- voice notes and recordings. 64 kbit/s AAC-LC keeps
#: a 240-minute recording near 115 MB, well inside the 512 MB of ephemeral disk.
AAC_BITRATE = "64k"


class ListeningCopyOutcome(str, Enum):
    """Stable values of the ``outcome`` field of ``transcription.listening_copy``."""

    PRODUCED = "produced"
    ALREADY_PRESENT = "already_present"
    NOT_NEEDED = "not_needed"
    TRANSCODER_MISSING = "transcoder_missing"
    TRANSCODE_FAILED = "transcode_failed"
    TIMED_OUT = "timed_out"
    ERROR = "error"


async def _pipe_original(
    process: asyncio.subprocess.Process, *, bucket: str, key: str
) -> int:
    """Stream the original into ffmpeg, then wait for it. Returns the bytes sent."""
    assert process.stdin is not None
    sent = 0
    try:
        # Closed explicitly: when ffmpeg stops reading, the loop is left early and
        # the S3 connection must not wait for the garbage collector.
        async with aclosing(s3.stream_object(bucket, key)) as chunks:
            async for chunk in chunks:
                process.stdin.write(chunk)
                await process.stdin.drain()
                sent += len(chunk)
    except (BrokenPipeError, ConnectionResetError):
        # ffmpeg stopped reading -- it gave up on the input. Its exit code and
        # log say why; nothing more to send.
        pass
    finally:
        process.stdin.close()
    await process.wait()
    return sent


def _log(outcome: ListeningCopyOutcome, level: int, key: str, **fields: object) -> None:
    log_event(
        logger,
        level,
        "transcription.listening_copy",
        f"Listening copy: {outcome.value}",
        outcome=outcome.value,
        audio_s3_key=key,
        **fields,
    )


async def produce_listening_copy(key: str) -> ListeningCopyOutcome:
    """Write the AAC listening copy of ``key`` (in ``AUDIO_BUCKET``) if it lacks one."""
    try:
        return await _produce(key)
    except Exception as exc:  # noqa: BLE001 - best-effort: the original is served
        _log(
            ListeningCopyOutcome.ERROR,
            logging.WARNING,
            key,
            error_type=type(exc).__name__,
            exc_info=exc,
        )
        return ListeningCopyOutcome.ERROR


async def _produce(key: str) -> ListeningCopyOutcome:
    if not stored_files.key_needs_listening_copy(key):
        _log(ListeningCopyOutcome.NOT_NEEDED, logging.INFO, key)
        return ListeningCopyOutcome.NOT_NEEDED

    bucket = required_env("AUDIO_BUCKET")
    copy_key = stored_files.listening_copy_key(key)
    if await s3.object_exists(bucket, copy_key):
        # A redelivery, or a second share of the same voice note.
        _log(ListeningCopyOutcome.ALREADY_PRESENT, logging.INFO, key)
        return ListeningCopyOutcome.ALREADY_PRESENT

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        # Only the worker image links it onto the PATH (lambda.Dockerfile).
        _log(ListeningCopyOutcome.TRANSCODER_MISSING, logging.WARNING, key)
        return ListeningCopyOutcome.TRANSCODER_MISSING

    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="listening-copy-") as workdir:
        output_path = os.path.join(workdir, "copy.m4a")
        log_path = os.path.join(workdir, "ffmpeg.log")
        with open(log_path, "wb") as ffmpeg_log:
            process = await asyncio.create_subprocess_exec(
                ffmpeg,
                "-hide_banner",
                "-nostats",
                "-loglevel",
                "error",
                "-i",
                "pipe:0",
                "-vn",
                "-map_metadata",
                "-1",
                "-c:a",
                "aac",
                "-b:a",
                AAC_BITRATE,
                # The index at the head of the file, so a player starts before the
                # whole copy is downloaded. Needs a seekable output: the disk.
                "-movflags",
                "+faststart",
                "-f",
                "mp4",
                output_path,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=ffmpeg_log,
            )
            try:
                sent = await asyncio.wait_for(
                    _pipe_original(process, bucket=bucket, key=key),
                    timeout=TRANSCODE_TIMEOUT_SECONDS,
                )
            except asyncio.TimeoutError:
                process.kill()
                await process.wait()
                _log(
                    ListeningCopyOutcome.TIMED_OUT,
                    logging.WARNING,
                    key,
                    timeout_seconds=TRANSCODE_TIMEOUT_SECONDS,
                )
                return ListeningCopyOutcome.TIMED_OUT

        if process.returncode != 0 or not os.path.exists(output_path):
            with open(log_path, "rb") as ffmpeg_log_read:
                detail = ffmpeg_log_read.read()[-1000:].decode("utf-8", "replace")
            _log(
                ListeningCopyOutcome.TRANSCODE_FAILED,
                logging.WARNING,
                key,
                exit_code=process.returncode,
                source_size_bytes=sent,
                ffmpeg_error=detail.strip(),
            )
            return ListeningCopyOutcome.TRANSCODE_FAILED

        copy_size = os.path.getsize(output_path)
        await s3.upload_multipart_file(
            bucket,
            copy_key,
            output_path,
            content_type=stored_files.LISTENING_COPY_CONTENT_TYPE,
        )

    _log(
        ListeningCopyOutcome.PRODUCED,
        logging.INFO,
        key,
        listening_copy_s3_key=copy_key,
        source_size_bytes=sent,
        copy_size_bytes=copy_size,
        duration_ms=int((time.monotonic() - started) * 1000),
    )
    return ListeningCopyOutcome.PRODUCED
