"""Domain models for the hexagonal media ingestion core."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, Optional, Tuple


class MediaFamily(str, Enum):
    PODCAST = "podcast"
    ARTICLE = "article"
    YOUTUBE = "youtube"
    SOCIAL_VIDEO = "social_video"
    AUDIO = "audio"
    TEXT = "text"
    UNKNOWN = "unknown"


class MediaType(str, Enum):
    PODCAST_EPISODE = "podcast_episode"
    ARTICLE = "article"
    YOUTUBE_VIDEO = "youtube_video"
    SHORT_VIDEO = "short_video"
    IMAGE_POST = "image_post"
    AUDIO_FILE = "audio_file"
    SHARED_TEXT = "shared_text"
    UNKNOWN = "unknown"


class SourcePlatform(str, Enum):
    SPOTIFY = "spotify"
    APPLE_PODCASTS = "apple_podcasts"
    DEEZER = "deezer"
    RSS = "rss"
    YOUTUBE = "youtube"
    INSTAGRAM = "instagram"
    TIKTOK = "tiktok"
    X = "x"
    REDDIT = "reddit"
    FACEBOOK = "facebook"
    WHATSAPP = "whatsapp"
    #: Text shared from a note-taking app -- iOS Notes, Google Keep, Samsung
    #: Notes. Neither platform tells a share extension which app the item came
    #: from (`ShareIntent` carries no host field on either side), so this is the
    #: source of *any* shared text whose origin the OS does not name: the owner's
    #: decision on task-380, whose accepted consequence is that a paragraph
    #: forwarded from a messaging app is saved as a note. `WHATSAPP` stays the
    #: source of voice notes, which arrive as an audio attachment.
    NOTES = "notes"
    WEB = "web"
    DIRECT_URL = "direct_url"
    UNKNOWN = "unknown"


class SharedContentType(str, Enum):
    TEXT = "text"
    AUDIO = "audio"
    #: Several messages selected together in a messaging app (a WhatsApp
    #: multi-selection): their texts and voice notes, in order, saved as one media.
    CONVERSATION = "conversation"


class ConversationMessageKind(str, Enum):
    TEXT = "text"
    VOICE = "voice"


@dataclass(frozen=True)
class ConversationMessage:
    """One message of a shared conversation, in the order it was selected.

    A text carries its words; a voice note carries the audio object the endpoint
    promoted, and the duration it probed from the bytes (0 when unreadable).
    """

    kind: ConversationMessageKind
    text: Optional[str] = None
    audio_s3_key: Optional[str] = None
    content_mime_type: Optional[str] = None
    original_name: Optional[str] = None
    duration_seconds: int = 0


class ProcessingLifecycleStatus(str, Enum):
    PENDING = "pending"
    CLASSIFYING = "classifying"
    RESOLVING = "resolving"
    DOWNLOADING = "downloading"
    EXTRACTING = "extracting"
    TRANSCRIBING = "transcribing"
    READY_FOR_ARTIFACTS = "ready_for_artifacts"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass(frozen=True)
class UserContext:
    user_id: str
    user_email: str


@dataclass(frozen=True)
class IngestUrlRequest:
    url: str
    source_app: Optional[str] = None
    locale: Optional[str] = None
    transcript_language: Optional[str] = None
    idempotency_key: Optional[str] = None
    folder_id: Optional[str] = None
    #: The page as the reader's browser drew it, cleaned by the extension. Read by
    #: the article resolver only, instead of downloading the page; ignored by every
    #: other resolver. Never stored: only the text extracted from it is.
    page_html: Optional[str] = None


@dataclass(frozen=True)
class IngestUrlCommand:
    user: UserContext
    request: IngestUrlRequest


@dataclass(frozen=True)
class IngestSharedContentRequest:
    share_type: SharedContentType
    source_platform: SourcePlatform
    source_app: Optional[str] = None
    locale: Optional[str] = None
    idempotency_key: Optional[str] = None
    text: Optional[str] = None
    content_hash: Optional[str] = None
    content_mime_type: Optional[str] = None
    original_name: Optional[str] = None
    content_size_bytes: Optional[int] = None
    staged_audio_s3_key: Optional[str] = None
    # Real duration of the shared audio, probed from the bytes by the endpoint.
    # The orchestrator needs it to charge the audio quota for what it is about to
    # transcribe (task-250 Layer 1); 0 or None means "could not be determined".
    audio_duration_seconds: Optional[int] = None
    folder_id: Optional[str] = None
    # Page a shared text was selected on (the request's `source_url`). It belongs
    # to this account's save, never to the content: shared text is keyed by its
    # own hash, so two accounts sharing the same words share one media, and an
    # address on the content would show one reader where the other was browsing.
    origin_url: Optional[str] = None
    # share_type=conversation: the messages in selection order, and the identity
    # of the whole selection the endpoint derived (`content_hash`).
    conversation: Tuple[ConversationMessage, ...] = ()


@dataclass(frozen=True)
class IngestSharedContentCommand:
    user: UserContext
    request: IngestSharedContentRequest


@dataclass(frozen=True)
class ClassifiedUrl:
    media_family: MediaFamily
    source_platform: SourcePlatform
    resolver_key: str


@dataclass(frozen=True)
class ResolveContext:
    command: IngestUrlCommand
    normalized_url: str
    media_key: str
    classification: ClassifiedUrl
    #: The address names a feed (`/feed`, `.xml`, `feeds.`) and is read as a page
    #: first: the article resolver raises `FeedAddressNotAPage` unless the answer
    #: is an HTML document, and the feed route takes over.
    feed_address: bool = False


@dataclass(frozen=True)
class ResolvedMedia:
    media_key: str
    normalized_url: str
    media_family: MediaFamily
    media_type: MediaType
    source_platform: SourcePlatform
    resolver_key: str
    title: Optional[str] = None
    # Cover and publisher, when the resolver's provider already returns them, so
    # a tile is complete from the submit request onwards (task-302 §3.2).
    cover_url: Optional[str] = None
    creator_name: Optional[str] = None
    audio_url: Optional[str] = None
    audio_s3_key: Optional[str] = None
    raw_text: Optional[str] = None
    # A shared conversation holding voice notes: transcribed message by message by
    # the Deepgram worker, which assembles the text. Empty for everything else.
    conversation: Tuple[ConversationMessage, ...] = ()
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class IngestionOutcome:
    media_item_id: str
    job_id: str
    status: ProcessingLifecycleStatus
    media_key: str
    normalized_url: str
    deduplicated: bool = False
    duplicate_of_media_item_id: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
