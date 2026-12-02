"""Article reader: an HTTP fetch and a trafilatura extraction, behind the port.

The single implementation of `ArticleContentFetcherPort`. It used to live inside
`workers/article_extraction_worker.py`, where only the RSS path could reach it;
task-392 made the API path need the same bytes -- an article whose text changed is
a different media, so the text is read *before* the content identity is settled --
and a second copy of a fetch policy (redirects, content-type gate, size cap,
encoding fallback) is exactly how two paths come to disagree about what a page
says.

`trafilatura` is imported lazily, inside the extraction call. It pulls `lxml`, and
paying that import on every API cold start -- including the requests that never
touch an article -- is what the split image was built to avoid.
"""

from __future__ import annotations

import logging
import os
from typing import Any, Dict, Optional, Tuple

import httpx

from media_summarizer.core.media_ingestion.media_metadata import (
    normalize_cover_url,
    select_creator,
)
from media_summarizer.core.media_ingestion.title_derivation import select_title
from media_summarizer.core.ports.article_content import (
    ArticleContent,
    ArticleContentFetcherPort,
    ArticleFetchError,
    ArticleFetchErrorCode,
)
from media_summarizer.core.services.transcript_formatting import (
    count_paragraphs,
    normalize_transcript_text,
)
from media_summarizer.core.web_page import (
    PageSignals,
    inspect_static_html,
    without_javascript_prompts,
)
from media_summarizer.infrastructure.resolvers.article_markdown import (
    INCOMPLETE_MARKER,
    article_markdown,
)
from media_summarizer.utils.http_user_agent import BROWSER_USER_AGENT
from media_summarizer.utils.logging_config import log_event

logger = logging.getLogger(__name__)

#: The worker's budget. It runs on a 60 s Lambda and can afford a slow publisher.
DEFAULT_ARTICLE_FETCH_TIMEOUT_SECONDS = float(
    os.environ.get("ARTICLE_EXTRACT_TIMEOUT_SECONDS", "20")
)
#: The API's budget, and it is not a preference: API Gateway's HTTP API cuts the
#: request at 30 s and the ceiling is not configurable. A fetch that spends more
#: than this leaves no room for the library write, the reservation and the S3
#: upload that follow it in the same request.
API_ARTICLE_FETCH_TIMEOUT_SECONDS = float(
    os.environ.get("ARTICLE_FETCH_TIMEOUT_SECONDS", "12")
)
DEFAULT_ARTICLE_MAX_HTML_BYTES = max(
    1024, int(os.environ.get("ARTICLE_EXTRACT_MAX_HTML_BYTES", "2000000"))
)
#: We read a page the way a reader's browser would. The honest crawler string this
#: used to send was refused outright by anti-robot edges -- a 405 on a `GET` for a
#: page that serves 200 to a browser (task-399). `ARTICLE_EXTRACT_USER_AGENT`
#: remains the knob; the default now belongs to everyone who fetches a public page.
DEFAULT_ARTICLE_USER_AGENT = os.environ.get(
    "ARTICLE_EXTRACT_USER_AGENT",
    BROWSER_USER_AGENT,
)

_SUPPORTED_CONTENT_TYPES = ("text/html", "application/xhtml+xml")


def _is_supported_content_type(content_type: str) -> bool:
    value = (content_type or "").lower()
    return any(token in value for token in _SUPPORTED_CONTENT_TYPES)


def _http_failure(status_code: int) -> Tuple[ArticleFetchErrorCode, bool]:
    """``(code, retryable)`` for an HTTP status the page answered with.

    Four cases, and they are four different sentences for the reader: 429 is
    throttling and worth retrying, a 5xx is a passing outage, 401/402/403 is the
    site refusing our reader, and any other 4xx is the publisher's answer about
    the page -- the same answer the next attempt would get. 402 is how paywalls and
    bot walls refuse a reader too: on 2026-11-11 a news site answered an httpx
    client 402 with "your traffic has been identified as automated (bot)", for an
    article it serves a browser.
    """
    if status_code == 429:
        return ArticleFetchErrorCode.HTTP_RATE_LIMITED, True
    if status_code in (401, 402, 403):
        return ArticleFetchErrorCode.HTTP_ACCESS_REFUSED, False
    if status_code >= 500:
        return ArticleFetchErrorCode.HTTP_SERVER_ERROR, True
    return ArticleFetchErrorCode.HTTP_CLIENT_ERROR, False


def _word_count(text: str) -> int:
    return len([token for token in text.split() if token.strip()])


class TrafilaturaArticleResolver(ArticleContentFetcherPort):
    """Reads a page over HTTP and extracts its body with trafilatura."""

    def __init__(
        self,
        *,
        timeout_seconds: Optional[float] = None,
        max_html_bytes: Optional[int] = None,
        user_agent: Optional[str] = None,
    ) -> None:
        self._timeout_seconds = (
            timeout_seconds
            if timeout_seconds is not None
            else DEFAULT_ARTICLE_FETCH_TIMEOUT_SECONDS
        )
        self._max_html_bytes = max_html_bytes or DEFAULT_ARTICLE_MAX_HTML_BYTES
        self._user_agent = user_agent or DEFAULT_ARTICLE_USER_AGENT

    @property
    def provider_name(self) -> str:
        return "article_extractor"

    async def fetch(self, url: str) -> ArticleContent:
        requested_url = (url or "").strip()
        if not requested_url:
            raise ArticleFetchError(
                ArticleFetchErrorCode.UNEXPECTED_ERROR,
                details="missing_article_url",
            )

        try:
            fetched = await self._fetch_html(requested_url)
        except ArticleFetchError as exc:
            if exc.code is ArticleFetchErrorCode.HTTP_ACCESS_REFUSED:
                return self._refused_page(requested_url, exc)
            if exc.code is ArticleFetchErrorCode.ANSWER_WITHHELD:
                return self._withheld_page(requested_url)
            raise
        html = fetched["html"]
        final_url = fetched.get("final_url") or requested_url
        try:
            text = extract_clean_text(html)
        except ArticleFetchError as exc:
            # An application shell has no text in its HTML at all: that is not an
            # unreadable page but one to render (`core/web_page.py`).
            if exc.code != ArticleFetchErrorCode.EMPTY_TEXT:
                raise
            text = ""
        signals = inspect_static_html(
            html, extracted_text=text, requested_url=requested_url, final_url=final_url
        )
        if not text and not signals.needs_render:
            raise ArticleFetchError(
                ArticleFetchErrorCode.EMPTY_TEXT,
                details="empty_text_after_extraction",
            )
        title, creator_name, cover_url = extract_page_metadata(
            html, requested_url=final_url
        )
        if signals.access_challenge:
            # An anti-bot edge answered with its challenge instead of the page, or
            # the site with its sign-in or consent page: its sentence, its <title>
            # ("Client Challenge", "Avant d'accéder à YouTube") and its logo are not
            # the page's. Nothing of it is kept -- not as the text, not as the
            # identity, not as the title -- and the browser worker gets the page.
            text = ""
            title = None
            cover_url = None

        return ArticleContent(
            text=text,
            requested_url=requested_url,
            final_url=fetched.get("final_url"),
            http_status=fetched.get("http_status"),
            content_type=fetched.get("content_type"),
            title=title,
            creator_name=creator_name,
            cover_url=cover_url,
            language=None,
            char_count=len(text),
            word_count=_word_count(text),
            paragraph_count=count_paragraphs(text),
            provider=self.provider_name,
            extractor="trafilatura",
            signals=signals,
        )

    def read_html(self, html: str, *, url: str) -> Optional[ArticleContent]:
        """The article of a page the browser extension read on the reader's click.

        The same extraction, title, publisher and cover as a downloaded page, so
        a page reads the same whoever fetched it. What differs is what counts as
        unusable: a page with no text, or an anti-bot challenge drawn instead of
        the page, is ``None`` rather than a page to render -- the browser already
        rendered it -- and the resolver then downloads the page as if no HTML had
        come. Over the size ceiling is ``None`` too: the client must not send it,
        and a truncated document reads badly.
        """
        if not html or len(html.encode("utf-8")) > self._max_html_bytes:
            return None
        try:
            text = extract_clean_text(html)
        except ArticleFetchError:
            return None
        if inspect_static_html(html, extracted_text=text).access_challenge:
            return None
        title, creator_name, cover_url = extract_page_metadata(html, requested_url=url)
        return ArticleContent(
            text=text,
            requested_url=url,
            content_type="text/html",
            title=title,
            creator_name=creator_name,
            cover_url=cover_url,
            language=None,
            char_count=len(text),
            word_count=_word_count(text),
            paragraph_count=count_paragraphs(text),
            provider=self.provider_name,
            extractor="trafilatura",
        )

    def _refused_page(self, requested_url: str, error: ArticleFetchError) -> ArticleContent:
        """A page whose site refused our reader (401/402/403): the browser's to read.

        The refusal is about the client, not the page: an anti-bot edge scores an
        httpx request -- its TLS and HTTP/2 fingerprint, the Lambda's address -- and
        lets a real browser through. Measured from a Lambda in eu-west-3 on
        2026-11-12: melenchon2027.fr (Cloudflare) and leboncoin.fr (DataDome)
        answered 403 and lemonde.fr 402 to this reader, and 200 with the real page
        to the render worker; the same Cloudflare page answered 200 to a reader on
        another Lambda address. So the page goes to the browser like an application
        shell -- no text, no title, the URL as its identity -- and only a browser
        that is refused too fails the job as `SOURCE_ACCESS_BLOCKED`.
        """
        status = error.context.get("http_status")
        log_event(
            logger,
            logging.INFO,
            "resolver.access_refused",
            "Page refused the static reader; handing it to the browser",
            http_status=status,
        )
        return ArticleContent(
            text="",
            requested_url=requested_url,
            final_url=error.context.get("final_url"),
            http_status=status,
            provider=self.provider_name,
            extractor="trafilatura",
            signals=PageSignals(render_reasons=[f"http_access_refused:{status}"]),
        )

    def _withheld_page(self, requested_url: str) -> ArticleContent:
        """A page whose site held our reader without answering: the browser's too.

        The same refusal as a 403, said by silence (`ANSWER_WITHHELD`), and the same
        hand-off as `_refused_page`. A site that is merely slow gains from it as well:
        the browser has a longer budget than the API's 12 s.
        """
        log_event(
            logger,
            logging.INFO,
            "resolver.answer_withheld",
            "Page never answered the static reader; handing it to the browser",
            timeout_seconds=self._timeout_seconds,
        )
        return ArticleContent(
            text="",
            requested_url=requested_url,
            provider=self.provider_name,
            extractor="trafilatura",
            signals=PageSignals(render_reasons=["answer_withheld"]),
        )

    async def _fetch_html(self, url: str) -> Dict[str, Any]:
        headers = {
            "User-Agent": self._user_agent,
            "Accept": "text/html,application/xhtml+xml",
        }

        try:
            async with httpx.AsyncClient(
                timeout=self._timeout_seconds,
                follow_redirects=True,
                headers=headers,
            ) as client:
                async with client.stream("GET", url) as response:
                    status_code = response.status_code
                    content_type = (response.headers.get("content-type") or "").strip()
                    final_url = str(response.url)

                    if status_code >= 400:
                        code, retryable = _http_failure(status_code)
                        raise ArticleFetchError(
                            code,
                            details="article_http_error",
                            retryable=retryable,
                            http_status=status_code,
                            final_url=final_url,
                        )

                    if not _is_supported_content_type(content_type):
                        raise ArticleFetchError(
                            ArticleFetchErrorCode.NOT_HTML,
                            details="article_unsupported_content_type",
                            content_type=content_type or None,
                            final_url=final_url,
                        )

                    total = 0
                    chunks: list[bytes] = []
                    async for chunk in response.aiter_bytes():
                        total += len(chunk)
                        if total > self._max_html_bytes:
                            raise ArticleFetchError(
                                ArticleFetchErrorCode.PAGE_TOO_LARGE,
                                details="html_too_large",
                                html_bytes_limit=self._max_html_bytes,
                                final_url=final_url,
                            )
                        chunks.append(chunk)

                    encoding = response.encoding or "utf-8"
                    raw_html = b"".join(chunks)
                    try:
                        html = raw_html.decode(encoding, errors="replace")
                    except LookupError:
                        html = raw_html.decode("utf-8", errors="replace")

                    return {
                        "html": html,
                        "http_status": status_code,
                        "content_type": content_type,
                        "final_url": final_url,
                    }
        except ArticleFetchError:
            raise
        except httpx.ReadTimeout as exc:
            # Connected, and the answer never came: a refusal, not an outage
            # (`ArticleFetchErrorCode.ANSWER_WITHHELD`).
            raise ArticleFetchError(
                ArticleFetchErrorCode.ANSWER_WITHHELD,
                details="article_answer_withheld",
                retryable=True,
                exception_type=type(exc).__name__,
                timeout_seconds=self._timeout_seconds,
            ) from exc
        except httpx.TimeoutException as exc:
            raise ArticleFetchError(
                ArticleFetchErrorCode.TIMEOUT,
                details="article_fetch_timeout",
                retryable=True,
                exception_type=type(exc).__name__,
                timeout_seconds=self._timeout_seconds,
            ) from exc
        except httpx.HTTPError as exc:
            raise ArticleFetchError(
                ArticleFetchErrorCode.TRANSPORT_ERROR,
                details="article_fetch_transport_error",
                retryable=True,
                exception_type=type(exc).__name__,
            ) from exc
        except Exception as exc:
            raise ArticleFetchError(
                ArticleFetchErrorCode.UNEXPECTED_ERROR,
                details="article_fetch_unexpected_exception",
                exception_type=type(exc).__name__,
            ) from exc


def extract_clean_text(html: str) -> str:
    """The article body as Markdown: paragraphs apart, headings, quotes and lists kept.

    The rules (overlays and link blocks out, standfirst, paywall) are in
    `article_markdown`. The normalizer runs on the result because this string is
    both what gets stored and what gets fingerprinted into the media key: the two
    must be the same bytes. A paywalled page's text is closed by
    `INCOMPLETE_MARKER` after that, so a prose text is still cut into readable
    paragraphs first.

    The ``<noscript>`` blocks asking for JavaScript are removed first: trafilatura
    reads them like any markup, and their sentence ("JavaScript is disabled in
    your browser") is what a challenge page or an application shell would
    otherwise be stored as (`core/web_page.without_javascript_prompts`).
    """
    try:
        markdown, paywalled = article_markdown(without_javascript_prompts(html))
    except Exception as exc:
        raise ArticleFetchError(
            ArticleFetchErrorCode.EXTRACTION_FAILED,
            details="trafilatura_error",
            exception_type=type(exc).__name__,
        ) from exc

    text = normalize_transcript_text(markdown, source="article")
    if not text:
        raise ArticleFetchError(
            ArticleFetchErrorCode.EMPTY_TEXT,
            details="empty_text_after_extraction",
        )
    return f"{text}\n\n{INCOMPLETE_MARKER}" if paywalled else text

def extract_page_metadata(
    html: str, *, requested_url: str
) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """``(title, creator_name, cover_url)`` for one page, or ``None`` each.

    One `extract_metadata` call answers all three: trafilatura merges JSON-LD,
    OpenGraph and the `<title>` tag, and its `Document` exposes `image` (mapped
    from `og:image`/`twitter:image`), `sitename` and `author` (task-302 §2.3).
    The site name is the creator, the byline only its fallback -- for an article
    the publisher is what a reader recognises (task-302 §7.3).

    Any parsing failure is swallowed: a missing headline, creator or cover means
    a fallback, never a failed extraction.
    """
    import trafilatura

    try:
        document = trafilatura.extract_metadata(html, default_url=requested_url)
    except Exception:
        return None, None, None
    if document is None:
        return None, None, None

    site_name = getattr(document, "sitename", None)
    title = select_title(
        [getattr(document, "title", None)],
        authors=[getattr(document, "author", None)],
        site_names=[
            site_name,
            getattr(document, "hostname", None),
            requested_url,
        ],
    )
    creator_name = select_creator(
        [site_name, getattr(document, "author", None)],
        title=title,
    )
    cover_url = normalize_cover_url(getattr(document, "image", None))
    return title, creator_name, cover_url


def build_api_article_content_fetcher() -> ArticleContentFetcherPort:
    """The reader used on the API path, with the timeout that fits its 30 s ceiling."""
    return TrafilaturaArticleResolver(
        timeout_seconds=API_ARTICLE_FETCH_TIMEOUT_SECONDS
    )
