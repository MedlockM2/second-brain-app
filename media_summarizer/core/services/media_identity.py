"""
Media identity helpers.

This module defines the canonical URL normalization policy and the deterministic
media key generation used for cross-media idempotence.

It also owns the **source type** of a URL (`MediaSourceType`,
`classify_source_type`): the single place that decides what kind of thing a link
points at. Both the canonicalization below and the ingestion classifier
(`core/media_ingestion/adapters/classifiers.py`) read that one answer, because
two host tables deciding the same question is how they come to disagree.

`WEB_ARTICLE` is a *recognised* type with its own criterion, not the leftover of
a chain of per-domain branches (task-392): whether a URL is an article decides
whether its text is fetched before its identity is settled, so it cannot be a
classification default.

A content key comes in one of two families, told apart by its prefix and by nothing
else (task-403):

- `mkey_v1_<digest>` -- built from a public locator. Every account that saves that
  content lands on it, which is what makes one processing and one artifact
  generation serve them all;
- `acct_mkey_v1_<digest>` -- built from material that carries the account, i.e. a
  file the user sent. No other account can compute it. The prefix is the recipe
  *declaring* what it hashed: the account itself is inside the digest and cannot be
  read back, so a reader has nothing else to go on.
"""

from __future__ import annotations

import hashlib
import re
from enum import Enum
from typing import Dict, List, Tuple
from urllib.parse import parse_qsl, quote, unquote, urlencode, urlsplit, urlunsplit

_TRACKING_QUERY_PREFIXES = ("utm_", "__cft__")
_TRACKING_QUERY_KEYS = {
    "fbclid",
    # Facebook's share and click tracking (TASK-636): `mibextid` and `rdid` on
    # the app's share links, `__tn__` and `__cft__[0]` on links clicked in a feed.
    "mibextid",
    "rdid",
    "__tn__",
    "gclid",
    "igshid",
    "mc_cid",
    "mc_eid",
    "ref",
    "source",
    "_r",
    "_t",
}

_YOUTUBE_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "music.youtube.com",
    "youtu.be",
    "www.youtu.be",
}
_INSTAGRAM_HOSTS = {"instagram.com", "www.instagram.com"}
_X_HOSTS = {"x.com", "www.x.com", "twitter.com", "www.twitter.com"}
#: A Reddit thread, and the short host of the share links Reddit gave out (TASK-633).
_REDDIT_HOSTS = {"reddit.com", "www.reddit.com", "old.reddit.com", "redd.it"}
#: Facebook's web, mobile and basic hosts, and the short host of its video share
#: links (TASK-636).
_FACEBOOK_HOSTS = {
    "facebook.com",
    "www.facebook.com",
    "m.facebook.com",
    "web.facebook.com",
    "mbasic.facebook.com",
    "fb.watch",
}
_TIKTOK_SHORT_HOSTS = {"vm.tiktok.com", "vt.tiktok.com"}
_TIKTOK_HOSTS = {
    "tiktok.com",
    "www.tiktok.com",
    "m.tiktok.com",
    *_TIKTOK_SHORT_HOSTS,
}
_SPOTIFY_HOSTS = {"open.spotify.com", "www.open.spotify.com"}
_APPLE_PODCASTS_HOSTS = {"podcasts.apple.com", "www.podcasts.apple.com"}
_DEEZER_HOSTS = {"deezer.com", "www.deezer.com"}

#: A host that serves feeds and nothing else. `feeds.example.com` is a feed even
#: when its path says nothing.
_FEED_HOST_PREFIXES = ("feeds.", "rss.")
#: Path extensions that make a URL a direct audio import rather than a page.
_AUDIO_EXTENSIONS = (
    ".mp3",
    ".m4a",
    ".aac",
    ".ogg",
    ".wav",
    ".flac",
    ".opus",
)

_MULTI_SLASH_RE = re.compile(r"/+")


class MediaSourceType(str, Enum):
    """What kind of source a URL points at, decided once for the whole pipeline.

    The values are stable identifiers, not display labels. `WEB_ARTICLE` is the
    last *criterion*, not a fallback bucket: a link is an article when it is an
    http(s) page on a host we recognise no platform for, and whose path is
    neither a feed nor a media file. Everything a page is not has its own member,
    so adding a source means adding a member here rather than another `elif`
    somewhere downstream.
    """

    YOUTUBE = "youtube"
    INSTAGRAM = "instagram"
    TIKTOK = "tiktok"
    X = "x"
    REDDIT = "reddit"
    FACEBOOK = "facebook"
    SPOTIFY = "spotify"
    APPLE_PODCASTS = "apple_podcasts"
    DEEZER = "deezer"
    FEED = "feed"
    AUDIO_FILE = "audio_file"
    WEB_ARTICLE = "web_article"


#: The hosts each platform source type is recognised by. Published so the
#: ingestion classifier and the share showcase read the same table.
PLATFORM_HOSTS: Dict[MediaSourceType, frozenset[str]] = {
    MediaSourceType.YOUTUBE: frozenset(_YOUTUBE_HOSTS),
    MediaSourceType.INSTAGRAM: frozenset(_INSTAGRAM_HOSTS),
    MediaSourceType.TIKTOK: frozenset(_TIKTOK_HOSTS),
    MediaSourceType.X: frozenset(_X_HOSTS),
    MediaSourceType.REDDIT: frozenset(_REDDIT_HOSTS),
    MediaSourceType.FACEBOOK: frozenset(_FACEBOOK_HOSTS),
    MediaSourceType.SPOTIFY: frozenset(_SPOTIFY_HOSTS),
    MediaSourceType.APPLE_PODCASTS: frozenset(_APPLE_PODCASTS_HOSTS),
    MediaSourceType.DEEZER: frozenset(_DEEZER_HOSTS),
}

#: Published for the same reason as `PLATFORM_HOSTS`: the list the share showcase
#: names has to be the list that decides acceptance.
AUDIO_URL_EXTENSIONS: Tuple[str, ...] = _AUDIO_EXTENSIONS

#: Source types whose canonical URL is the publisher's own URL, cleaned of
#: tracking parameters and nothing else. There is no id to extract and no
#: platform route to rewrite.
_URL_PRESERVING_SOURCE_TYPES = frozenset(
    {
        MediaSourceType.APPLE_PODCASTS,
        MediaSourceType.DEEZER,
        MediaSourceType.FEED,
        MediaSourceType.AUDIO_FILE,
        MediaSourceType.WEB_ARTICLE,
        # A share link (`/r/<sub>/s/<code>`, `redd.it/<id>`) cannot be resolved
        # from AWS -- Reddit refuses it -- so the URL stays as it was given.
        MediaSourceType.REDDIT,
        # Same for Facebook (TASK-636): its share links (`/share/r|v|p/<code>`,
        # `fb.watch/<code>`) answer AWS with a login wall, and `/watch/?v=`,
        # `permalink.php?story_fbid=&id=` or `photo/?fbid=` carry their identity
        # in the query, so the URL is kept as given, tracking aside.
        MediaSourceType.FACEBOOK,
    }
)


def _normalize_host(host: str) -> str:
    return (host or "").strip().lower()


def _normalize_path(path: str) -> str:
    # Keep path semantics while normalizing repeated slashes and trailing slash.
    raw = _MULTI_SLASH_RE.sub("/", (path or "").strip())
    if not raw:
        return "/"
    if not raw.startswith("/"):
        raw = "/" + raw
    if raw != "/" and raw.endswith("/"):
        raw = raw[:-1]
    # Quote each segment to keep deterministic escaping. A segment is decoded
    # first: a shared link usually arrives already percent-encoded (`%C3%A0`),
    # and quoting it as-is escapes the `%` itself (`%25C3%25A0`) -- a different
    # URL, which the publisher answers with a 404. Decoding first also gives a
    # link with raw accents and its encoded form the same canonical URL.
    return "/".join(quote(unquote(seg), safe=":@+") for seg in raw.split("/"))


def _path_segments(path: str) -> Tuple[str, ...]:
    return tuple(segment for segment in path.split("/") if segment)


_SPOTIFY_LOCALE_SEGMENT_RE = re.compile(r"^intl-[a-z]{2}(?:-[a-z0-9]+)?$", re.IGNORECASE)


def spotify_path_segments(path: str) -> Tuple[str, ...]:
    """A Spotify path's segments without the locale prefix Spotify adds.

    Spotify serves the same episode at `/episode/<id>` and `/intl-fr/episode/<id>`
    (any language code), and a reader in France often copies the second. Every
    reader of a Spotify path — the classifier, the resolver's canonical URL, the
    identity key below — goes through here so both spellings are one episode.
    """
    segments = _path_segments(path)
    if segments and _SPOTIFY_LOCALE_SEGMENT_RE.match(segments[0]):
        return segments[1:]
    return segments


def _path_looks_like_feed(path: str) -> bool:
    """Whether a path names a feed rather than a page.

    A `feed` segment makes a feed only at the end of the path or followed by one
    format segment (`/feed`, `/category/x/feed`, `/feed/rss2`, `/feed/podcast`,
    `/feed/@author`). Anywhere else it is a word of the site's own routing:
    `linkedin.com/feed/update/urn:li:activity:<id>` is a post, not a feed.
    """
    if path.endswith(".rss") or path.endswith(".xml"):
        return True
    segments = _path_segments(path)
    return "feed" in segments[-2:]


def _path_looks_like_audio_file(path: str) -> bool:
    return path.endswith(_AUDIO_EXTENSIONS)


def classify_source_type(*, host: str, path: str) -> MediaSourceType:
    """The source type of one URL, from its host and path.

    The order below is the order the pipeline has always used and is load-bearing
    in one place: the feed criterion is read **before** the platform hosts, so
    `youtube.com/feeds/videos.xml` is a feed rather than a video. Everything else
    is disjoint.

    Returns `WEB_ARTICLE` when the URL is a page: no platform owns the host, the
    path is not a feed and does not end in an audio extension. That is the
    explicit criterion task-392 asked for -- an article is recognised, not left
    over.
    """
    normalized_host = _normalize_host(host)
    normalized_path = (path or "/").lower()

    if normalized_host in _SPOTIFY_HOSTS:
        return MediaSourceType.SPOTIFY
    if normalized_host in _APPLE_PODCASTS_HOSTS:
        return MediaSourceType.APPLE_PODCASTS
    if normalized_host in _DEEZER_HOSTS:
        return MediaSourceType.DEEZER
    if _path_looks_like_feed(normalized_path) or normalized_host.startswith(
        _FEED_HOST_PREFIXES
    ):
        return MediaSourceType.FEED
    if normalized_host in _YOUTUBE_HOSTS:
        return MediaSourceType.YOUTUBE
    if normalized_host in _INSTAGRAM_HOSTS:
        return MediaSourceType.INSTAGRAM
    if normalized_host in _X_HOSTS:
        return MediaSourceType.X
    if normalized_host in _TIKTOK_HOSTS:
        return MediaSourceType.TIKTOK
    if normalized_host in _REDDIT_HOSTS:
        return MediaSourceType.REDDIT
    if normalized_host in _FACEBOOK_HOSTS:
        return MediaSourceType.FACEBOOK
    if _path_looks_like_audio_file(normalized_path):
        return MediaSourceType.AUDIO_FILE
    return MediaSourceType.WEB_ARTICLE


def _strip_tracking_query(query: str) -> List[Tuple[str, str]]:
    parsed = parse_qsl(query, keep_blank_values=True)
    kept: List[Tuple[str, str]] = []
    for key, value in parsed:
        lowered = key.lower()
        if lowered in _TRACKING_QUERY_KEYS:
            continue
        if any(lowered.startswith(prefix) for prefix in _TRACKING_QUERY_PREFIXES):
            continue
        kept.append((key, value))
    kept.sort(key=lambda item: (item[0], item[1]))
    return kept


def _canon_youtube(host: str, path: str, query_items: List[Tuple[str, str]]) -> Tuple[str, str, str]:
    original_host = host
    host = "youtube.com"
    path = _normalize_path(path)
    query_map: Dict[str, str] = {}
    for key, value in query_items:
        lowered = key.lower()
        if lowered == "v" and value:
            query_map["v"] = value

    if original_host in {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"}:
        if (
            path.startswith("/shorts/")
            or path.startswith("/embed/")
            or path.startswith("/live/")
        ):
            parts = [p for p in path.split("/") if p]
            if len(parts) >= 2 and parts[1]:
                query_map["v"] = parts[1]
                path = "/watch"
        elif path == "/watch":
            pass
        elif path and path != "/":
            # Normalize uncommon watch URL variants as-is if no clear video id.
            pass

    # youtu.be short links map to /watch?v=<id>
    if original_host in {"youtu.be", "www.youtu.be"} and path and path != "/watch" and path != "/":
        parts = [p for p in path.split("/") if p]
        if parts and len(parts[0]) >= 6 and "v" not in query_map and parts[0] not in {"watch", "shorts", "embed"}:
            query_map["v"] = parts[0]
            path = "/watch"

    if path == "/watch" and query_map.get("v"):
        query = urlencode([("v", query_map["v"])])
        return host, path, query

    # No video: a channel, a playlist, a search. It is read as a web page, at
    # the address the user shared (`?list=` is the playlist).
    return host, path, urlencode(query_items, doseq=True)


def _canon_instagram(path: str, query_items: List[Tuple[str, str]]) -> Tuple[str, str, str]:
    host = "instagram.com"
    path = _normalize_path(path)
    parts = [p for p in path.split("/") if p]
    if len(parts) >= 2 and parts[0] in {"p", "reel", "tv"}:
        return host, f"/{parts[0]}/{parts[1]}", ""
    # Not a post: read as a web page, at the address the user shared.
    return host, path, urlencode(query_items, doseq=True)


def _canon_tiktok(host: str, path: str, query_items: List[Tuple[str, str]]) -> Tuple[str, str, str]:
    path = _normalize_path(path)
    parts = [p for p in path.split("/") if p]
    # Keep canonical user/video and user/photo routes, and t-short routes.
    if len(parts) >= 3 and parts[0].startswith("@") and parts[1] in ("video", "photo"):
        return "tiktok.com", f"/{parts[0]}/{parts[1]}/{parts[2]}", ""
    if len(parts) >= 2 and parts[0] == "t":
        return "tiktok.com", f"/t/{parts[1]}", ""
    # An unexpanded share link: its path is an opaque redirect code that only
    # means anything on the host that issued it. Collapsing the host to
    # `tiktok.com` here used to strand the code on a domain where it matches no
    # route at all, and the classifier rejected every link the TikTok share
    # button produces. Short links are normally expanded upstream
    # (`short_url_resolver`); this branch is what keeps one that could not be
    # expanded ingestible.
    if host in _TIKTOK_SHORT_HOSTS:
        return host, path, ""
    # Neither a post nor a share link: read as a web page, at the address the
    # user shared.
    return "tiktok.com", path, urlencode(query_items, doseq=True)


def _canon_spotify(path: str) -> Tuple[str, str, str]:
    host = "open.spotify.com"
    parts = list(spotify_path_segments(_normalize_path(path)))
    path = "/" + "/".join(parts) if parts else "/"
    if len(parts) >= 2:
        path = f"/{parts[0]}/{parts[1]}"
    return host, path, ""


def _extract_x_status_id(path: str) -> str | None:
    parts = [p for p in _normalize_path(path).split("/") if p]
    if len(parts) >= 3 and parts[0] == "i" and parts[1] == "status" and parts[2].isdigit():
        return parts[2]
    if (
        len(parts) >= 4
        and parts[0] == "i"
        and parts[1] == "web"
        and parts[2] == "status"
        and parts[3].isdigit()
    ):
        return parts[3]
    if len(parts) >= 3 and parts[1] == "status" and parts[2].isdigit():
        return parts[2]
    return None


def _canon_x(path: str, query_items: List[Tuple[str, str]]) -> Tuple[str, str, str]:
    status_id = _extract_x_status_id(path)
    if status_id:
        return "x.com", f"/i/status/{status_id}", ""
    # Not a post (a profile, a search): read as a web page, at the address the
    # user shared.
    return "x.com", _normalize_path(path), urlencode(query_items, doseq=True)


def canonicalize_media_url(url: str) -> str:
    """
    Canonicalize a media URL using deterministic rules.

    Rules (v1):
    - normalize scheme/host case, remove fragments and default ports
    - normalize path separators and trailing slashes
    - remove known tracking query params and sort remaining query params
    - apply platform-specific canonicalization for YouTube/Instagram/TikTok/Spotify
      to the links a platform worker serves; any other link of those platforms
      keeps its query, since it is read as a web page at that address

    The dispatch reads `classify_source_type` rather than testing hosts again: the
    types that need no rewriting are named (`_URL_PRESERVING_SOURCE_TYPES`), so a
    web article goes through this function as a recognised type instead of as the
    tail of a domain chain (task-392).
    """
    if not isinstance(url, str) or not url.strip():
        raise ValueError("media URL must be a non-empty string")

    split = urlsplit(url.strip())
    scheme = (split.scheme or "https").lower()
    host = _normalize_host(split.hostname or "")
    if not host:
        raise ValueError("media URL must include a host")

    # Remove default ports; preserve non-defaults.
    netloc = host
    if split.port and not (
        (scheme == "http" and split.port == 80)
        or (scheme == "https" and split.port == 443)
    ):
        netloc = f"{host}:{split.port}"

    path = _normalize_path(split.path)
    query_items = _strip_tracking_query(split.query)

    source_type = classify_source_type(host=host, path=path)

    if source_type is MediaSourceType.YOUTUBE:
        netloc, path, query = _canon_youtube(host, path, query_items)
    elif source_type is MediaSourceType.INSTAGRAM:
        netloc, path, query = _canon_instagram(path, query_items)
    elif source_type is MediaSourceType.TIKTOK:
        netloc, path, query = _canon_tiktok(host, path, query_items)
    elif source_type is MediaSourceType.X:
        netloc, path, query = _canon_x(path, query_items)
    elif source_type is MediaSourceType.SPOTIFY:
        netloc, path, query = _canon_spotify(path)
    elif source_type in _URL_PRESERVING_SOURCE_TYPES:
        query = urlencode(query_items, doseq=True)
    else:  # pragma: no cover - every member is handled above
        raise ValueError(f"unhandled media source type '{source_type.value}'")

    return urlunsplit((scheme, netloc, path, query, ""))


#: Prefix of a content identity anybody may land on: what is hashed behind it is a
#: public locator, so two accounts computing the same digest are pointing at the same
#: public thing and one processing serves both. The version is what a decision to
#: re-key every media would bump.
SHARED_MEDIA_KEY_PREFIX = "mkey_v1_"

#: Prefix of a content identity that belongs to **one account**. The account is part
#: of the hashed material and stays unreadable there (task-393); this prefix is the
#: recipe *declaring* that it is in there, and it is the only thing a reader has to go
#: on -- a digest says nothing about what went into it, so a predicate that tries to
#: recognise an upload by inspecting the key can only ever be wrong (task-403).
ACCOUNT_SCOPED_MEDIA_KEY_PREFIX = "acct_mkey_v1_"


def _content_key(*, prefix: str, material: str) -> str:
    digest = hashlib.sha256(material.encode("utf-8")).hexdigest()
    return f"{prefix}{digest}"


def generate_media_key(canonical_url: str) -> str:
    """The content identity of a **public** locator, shared by every account.

    Any recipe whose material carries the account goes through
    :func:`generate_account_scoped_media_key` instead. The prefix is what separates
    the two families, and nothing downstream can tell them apart otherwise.
    """
    if not isinstance(canonical_url, str) or not canonical_url.strip():
        raise ValueError("canonical URL must be a non-empty string")
    return _content_key(prefix=SHARED_MEDIA_KEY_PREFIX, material=canonical_url)


def generate_account_scoped_media_key(locator: str) -> str:
    """The content identity of material that carries the account it belongs to.

    Same digest as any other key -- the account is hashed in and never readable -- and
    a different prefix, which is the recipe declaring what it hashed. That declaration
    is what lets :func:`is_account_scoped_media_key` answer at all: reading the digest
    for a user id cannot work, and reading the *locator* is not an option either since
    only the key travels with a request.
    """
    if not isinstance(locator, str) or not locator.strip():
        raise ValueError("locator must be a non-empty string")
    return _content_key(prefix=ACCOUNT_SCOPED_MEDIA_KEY_PREFIX, material=locator)


def derive_media_identity(media_url: str) -> Tuple[str, str]:
    """Return (canonical_url, media_key) from a raw URL."""
    canonical_url = canonicalize_media_url(media_url)
    return canonical_url, generate_media_key(canonical_url)


#: Version of the article content-identity recipe. Bumping it re-keys every
#: article, which is a decision and not a refactor -- hence a named constant.
ARTICLE_CONTENT_IDENTITY_VERSION = "v1"


def article_content_fingerprint(article_text: str) -> str:
    """The fingerprint of an article's body, exactly as it will be stored.

    Taken on the *extracted* text and not on the HTML: the markup around an
    article changes on every request (ad slots, CSRF tokens, a "3 comments"
    counter), so hashing the page would make each save a new media and would
    break the half of task-392 that matters most -- an unchanged article stays
    mutualised, within an account and across accounts.

    Strict by design: any change to the body is a different article. A publisher
    that appends a live counter *to the body* will therefore re-key on each save,
    which is the direction the owner chose (a stale text is the failure to avoid,
    a duplicate save is not).
    """
    if not isinstance(article_text, str) or not article_text.strip():
        raise ValueError("article text must be a non-empty string")
    return hashlib.sha256(article_text.encode("utf-8")).hexdigest()


def generate_article_media_key(
    *,
    canonical_url: str,
    content_fingerprint: str,
) -> str:
    """The content identity of a web article: its URL *and* the text it served.

    Two saves of the same unchanged page produce the same key and stay
    deduplicated; a rewritten page produces a different one, so it becomes a
    different media -- with its own transcript and, because `build_artifact_id`
    hashes content ids, its own artifacts. Serving the previous text's summary
    for the new text is what this makes impossible (task-392).

    The URL stays in the material: two unrelated pages that happen to carry the
    same text (a syndicated article, an empty placeholder) remain two medias,
    each opening its own source link.
    """
    if not isinstance(canonical_url, str) or not canonical_url.strip():
        raise ValueError("canonical URL must be a non-empty string")
    if not isinstance(content_fingerprint, str) or not content_fingerprint.strip():
        raise ValueError("content fingerprint must be a non-empty string")
    locator = (
        f"article:{ARTICLE_CONTENT_IDENTITY_VERSION}:"
        f"{canonical_url.strip()}#text-sha256={content_fingerprint.strip()}"
    )
    return generate_media_key(locator)


#: Version of the uploaded-file content-identity recipe, same role as
#: `ARTICLE_CONTENT_IDENTITY_VERSION`: bumping it re-keys every upload, which is a
#: decision rather than a refactor.
UPLOAD_CONTENT_IDENTITY_VERSION = "v1"


class UploadedFileKind(str, Enum):
    """Which upload pipeline a file was sent through.

    Part of the identity material because the pipeline behind a key is not
    interchangeable: the very same bytes submitted as a document are parsed, and
    submitted as audio are transcribed, so the two cannot share one media.
    """

    DOCUMENT = "document"
    AUDIO = "audio"


def generate_uploaded_file_media_key(
    *,
    kind: UploadedFileKind,
    owner_user_id: str,
    content_fingerprint: str,
) -> str:
    """The content identity of a file a user uploaded: its bytes, inside its account.

    Two properties, both deliberate (task-393):

    - **The fingerprint is of the content**, never of the file's name or its size.
      A name and a byte count identify nothing: two different documents that
      happen to share both were confounded — the user opened the wrong one — and
      the same document re-sent under another name was re-parsed and re-paid.
    - **The owner stays in the material**, so an uploaded file's identity never
      crosses accounts. A private document or voice note is not mutualisable
      content: two accounts uploading identical bytes get two medias, two
      transcripts and two sets of artifacts. This is the one place that decides
      it, and it is the opposite choice from a public URL, whose identity is the
      URL alone precisely so that everybody shares one processing.

    The key is emitted through :func:`generate_account_scoped_media_key`, so the
    recipe also *says* that the account is in the material. Both halves matter and
    neither replaces the other: the hashed owner is what makes two accounts two
    contents, the prefix is what lets a reader know it without being able to see it
    (task-403).

    ``content_fingerprint`` is expected to carry its algorithm (``md5-<hex>``,
    ``sha256-<hex>``): the label is what keeps two fingerprints of the same bytes
    taken with different algorithms from ever being compared as equal.
    """
    if not isinstance(owner_user_id, str) or not owner_user_id.strip():
        raise ValueError("owner user id must be a non-empty string")
    if not isinstance(content_fingerprint, str) or not content_fingerprint.strip():
        raise ValueError("content fingerprint must be a non-empty string")
    locator = (
        f"upload:{UPLOAD_CONTENT_IDENTITY_VERSION}:{kind.value}:"
        f"{owner_user_id.strip()}#content={content_fingerprint.strip()}"
    )
    return generate_account_scoped_media_key(locator)


def is_account_scoped_media_key(*, media_key: str) -> bool:
    """Whether this content identity belongs to one account rather than to the web.

    Reads the declaration the recipe made -- :data:`ACCOUNT_SCOPED_MEDIA_KEY_PREFIX`
    -- and nothing else. A key is a digest: the account an upload's identity is built
    around is in there, unreadable, which is the point (task-393). So the only honest
    answer comes from the recipe saying which family it produced; a predicate that
    tried to spot the account in the key answered False for every upload, because
    there is nothing to spot (task-403).

    True means: no other account can ever compute this content id, so there is nothing
    cross-account to reuse and nothing to share a generation with.
    """
    return (media_key or "").strip().startswith(ACCOUNT_SCOPED_MEDIA_KEY_PREFIX)
