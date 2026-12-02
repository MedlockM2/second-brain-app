# Ingestion Workers and Providers Reference

Authoritative reference for the ingestion pipeline. Lists each source type's
primary extraction path, fallback chain, terminal failure behavior, and
downstream hand-off.

Last verified against codebase: 2026-09-09 (task-383: the author's description is persisted on the job and enters the artifact corpus; nothing descriptive is handed to Deepgram).

---

## Table of Contents

1. [Article](#article)
2. [Podcast](#podcast)
3. [YouTube](#youtube)
4. [Instagram Reel](#instagram-reel)
5. [Instagram Post](#instagram-post)
6. [TikTok](#tiktok)
7. [X (Twitter)](#x-twitter)
8. [Document](#document)
9. [Audio (direct URL / upload)](#audio-direct-url--upload)
10. [RSS Feed Polling](#rss-feed-polling)
11. [Cross-cutting: Transcript Language Detection & Translation](#cross-cutting-transcript-language-detection--translation)
12. [Transcript Translation Worker (task-200)](#transcript-translation-worker-task-200)
13. [Cross-cutting: How a failure is written down (task-359)](#cross-cutting-how-a-failure-is-written-down-task-359)
14. [Cross-cutting: How a failed message is retried (task-573)](#cross-cutting-how-a-failed-message-is-retried-task-573)
15. [Cross-cutting: Where the author's description goes (task-383)](#cross-cutting-where-the-authors-description-goes-task-383)
16. [Cross-cutting: Deepgram Modes](#cross-cutting-deepgram-modes)
17. [Decision Tree: URL Classification and Routing](#decision-tree-url-classification-and-routing)
18. [References](#references)

---

## Article

**Source type**: `web_article` — a recognised type since task-392, decided by
`classify_source_type` on its own criterion, not the last `else` of the chain.
**Also read here**: a known platform's page that no platform worker serves — a YouTube
channel, playlist or search, an Instagram, X or TikTok profile, a TikTok photo post, a
subreddit, a Spotify track, a Facebook page or event (`classifiers.py::_web_page`). A
link is refused for its safety only (`docs/URL_SAFETY_POLICY.md`), never for its shape:
an allowlist of shapes is always one shape behind, and on 2026-11-24 it refused a
Facebook share link the posts actor reads (owner decision of 2026-11-30). For those
pages the URL keeps its query (`?list=` is the playlist). What the reader gets decides:
the page as the extension sent it, the page the site serves, or a failed import when the
site serves its sign-in or consent page (below) — never that page summarised as the
user's content.
**Reader (shared)**: `media_summarizer/infrastructure/resolvers/trafilatura_article_resolver.py`
(`ArticleContentFetcherPort`, defined in `core/ports/article_content.py`)
**Two callers, one reader**:

| Caller | When | Timeout |
|---|---|---|
| `ArticleResolver` (`core/media_ingestion/adapters/resolvers.py`) | a user saves a URL — **inside the HTTP request** | `ARTICLE_FETCH_TIMEOUT_SECONDS` (12 s, against the API's 30 s ceiling) |
| `workers/article_extraction_worker.py` | an item published by `rss_feed_poll_worker`, job already created | `ARTICLE_EXTRACT_TIMEOUT_SECONDS` (20 s) |

The API path reads the page *before* the content identity is settled, because
`media_key` for an article is `sha256` over the canonical URL **and** a `sha256` of
the extracted text: a page that was rewritten is a different media (task-392). The
fingerprint is taken on the extracted, already-normalized text — never on the raw
HTML, whose ads and CSRF tokens would make every save a new media.

### Primary path

| Provider/library | Identifier | Extracts | Key env vars |
|---|---|---|---|
| trafilatura | `trafilatura.extract()` | Clean text from HTML (no comments, tables, links) | `TRANSCRIPT_BUCKET`, `ARTICLE_FETCH_TIMEOUT_SECONDS`, `ARTICLE_EXTRACT_TIMEOUT_SECONDS`, `ARTICLE_EXTRACT_MAX_HTML_BYTES`, `ARTICLE_EXTRACT_USER_AGENT`, `ARTICLE_EXTRACTION_QUEUE` (RSS path only) |

Workflow (identical in both callers, since both go through the port):
1. HTTP GET the normalized URL via `httpx` (streaming, respects `ARTICLE_EXTRACT_MAX_HTML_BYTES`)
2. Validate `Content-Type` is `text/html` or `application/xhtml+xml`
3. Extract clean text with `trafilatura.extract(output_format="txt")`
4. Upload text to S3 as `{job_id}.txt`
5. Publish `episode_completion_status(status=success)` to `EPISODE_COMPLETED_EVENTS_QUEUE`

On the API path, steps 4-5 happen in `ProcessingJobSubmissionOrchestrator._settle_article_submission`: nothing is enqueued, the job is already completed when the request returns.

Ref: `trafilatura_article_resolver.py::TrafilaturaArticleResolver.fetch`, `resolvers.py::ArticleResolver.resolve`

### Fallback chain

No fallback — failure is terminal.

### Terminal failure mode

- Mark `ProcessingJob` as failed (`error_step="article_extraction"`)
- Publish `episode_completion_status(status=failure)` to `EPISODE_COMPLETED_EVENTS_QUEUE`
- `ArticleFetchErrorCode` (provider-level, in the port) → user-facing `error_code` → observability `reason` (see [how a failure is written down](#cross-cutting-how-a-failure-is-written-down-task-359)):
  - a 401, 402 or 403 is **not** a failure here: the site refuses our static reader, not the page, and the page goes to the browser worker (see [below](#pages-a-browser-has-to-read-and-the-videos-they-embed)); only a browser that is refused too fails the job as `SOURCE_ACCESS_BLOCKED`
  - nor is a **read timeout**: the site took the connection and withheld its answer, the other way an edge refuses our reader (`answer_withheld`), and the page goes to the browser worker too
  - `MEDIA_UNAVAILABLE` ← `http_client_error` / `article_http_error` on any other 4xx but 429 (+`http_status`, `final_url`)
  - `PROVIDER_RATE_LIMITED` ← `http_rate_limited` (429); `PROVIDER_UNAVAILABLE` ← `http_server_error` / `article_http_error` (5xx), `transport_error` / `article_fetch_transport_error`
  - `NOT_AN_ARTICLE_PAGE` ← `not_html` / `article_unsupported_content_type` (+`content_type`, `final_url`)
  - `ARTICLE_TEXT_NOT_FOUND` ← `page_too_large` / `html_too_large`, `extraction_failed` / `trafilatura_error`, `empty_text` / `empty_text_after_extraction`
  - `PROVIDER_TIMED_OUT` ← `timeout` / `article_fetch_timeout` (+`timeout_seconds`): a host that could not be reached at all (connect timeout)
  - `INVALID_JOB_MESSAGE` ← `missing_job_id`, `missing_normalized_url`, `processing_job_not_found` (RSS path only)
  - `UNEXPECTED_ERROR` ← `unexpected_error` / `article_fetch_unexpected_exception`, `unexpected_exception`
- **On the API path, a retryable cause releases the idempotence reservation.** A 5xx,
  a timeout or a reset connection deletes the `reserved` ledger row instead of moving
  it to `failed`; a verdict on the page itself (a PDF, no body) keeps the row and
  publishes the failure event. Without that split, one outage would answer every
  later save of that URL with the same failure, for ever, without re-reading it.

Ref: `core/ports/article_content.py::MEDIA_FAILURE_CODE_BY_ARTICLE_FETCH_ERROR`, `orchestrators.py::_fail_unreadable_article`, `article_extraction_worker.py::_mark_job_failed`

### Downstream dependencies

Publishes to `EPISODE_COMPLETED_EVENTS_QUEUE` (terminates inline with success/failure event).

### Pages a browser has to read, and the videos they embed

The reader also inspects the HTML it downloaded (`core/web_page.py::inspect_static_html`,
no extra request) and hands the page to the **web page render worker** when either:

- **the text is drawn by JavaScript**: the static extraction is under 150 words *and* the
  HTML shows why -- a framework marker (`self.__next_f`, `__NEXT_DATA__`, `__NUXT__`,
  `window.__INITIAL_STATE__`, an empty `#root`/`#app`, a `<noscript>` whose text asks to
  enable JavaScript, in any markup) or less than 1 % of visible text per byte of HTML.
  Welcome to the Jungle's company page serves 749 characters for 512 KB;
- **the page embeds videos**: iframes or `<video>` of a known player, `og:video`, a JSON-LD
  `VideoObject`;
- **an anti-bot edge answered with its challenge** (`core/web_page.py::access_challenge`):
  at most 200 visible words *and* a vendor's interstitial marker (Cloudflare `_cf_chl_opt`,
  DataDome `captcha-delivery.com`, HUMAN `px-captcha`, Akamai `/_sec/cp_challenge/`, AWS
  WAF `gokuProps`, Imperva's incident id, Sucuri's JS challenge, a captcha widget), a
  challenge title (`Client Challenge`, `Just a moment...`, `Access Denied`, `Accès
  restreint`...), a sentence asking to prove you are human or to disable an ad blocker, or
  a visible plea to enable JavaScript. Never a site's domain. Such a page often answers
  **200**: on 2026-11-11 a news site served its Fastly "Client Challenge" to the API's
  fetch, and before this check its "JavaScript is disabled in your browser" was stored,
  summarised and translated as the article. Nothing of a challenge is kept -- no text, no
  title, no cover -- and the browser worker gets the page. A **sign-in page** is one too
  (`sign_in_form`): a password field and a request to sign in (`Log in`, `Se connecter`,
  `Connexion`, `Anmelden`...) within the same 200 words;
- **the site redirected the reader to its sign-in or consent page**
  (`core/web_page.py::sign_in_redirect`, kinds `consent_redirect` and
  `sign_in_redirect`): the download ended on a `consent.` host, a `login.`, `signin.` or
  `accounts.` host, or a path segment `login`, `login.php`, `signin`, `sign-in`,
  `sign_in` or `authwall`, when the link itself was not such a page. Measured from a
  French address on 2026-11-30: a YouTube channel or playlist lands on
  `consent.youtube.com`, "Avant d'accéder à YouTube", 374 words of cookie policy that
  the word ceiling above lets through. Recognised by where it lands, never by the site;
- **the site refused the static reader with a 401, 402 or 403**
  (`trafilatura_article_resolver.py::_refused_page`, render reason
  `http_access_refused:<status>`). The static request is always made first, and an edge
  that scores its fingerprint or the Lambda's address often lets a real browser through.
  Measured from a Lambda in eu-west-3 on 2026-11-12: melenchon2027.fr (Cloudflare) and
  leboncoin.fr (DataDome) answered 403 and lemonde.fr 402 to the static reader, and 200
  with the real page to the browser (10-18 s); reddit.com, lequipe.fr (Akamai) and
  seloger.com (DataDome) refused the browser too. The same Cloudflare page answered the
  static reader 200 from another Lambda address: the refusal depends on the address.
- **the site held the static reader without answering until its read timeout**
  (`trafilatura_article_resolver.py::_withheld_page`, render reason `answer_withheld`).
  The same refusal as a 403, said by silence: on 2026-12-02 asos.com (Akamai) held every
  httpx request for the full 12 s, answered curl a 403, and served headless Chromium the
  product page in 6 s (measured from a French home address, not yet from a Lambda). A connect timeout is not handed over: a host the reader cannot
  reach, a browser on the same address cannot reach either.

The `<noscript>` blocks asking for JavaScript are removed before any extraction, static or
rendered (`core/web_page.py::without_javascript_prompts`): trafilatura reads them like any
markup, and their sentence is never the page's.

A shell's or a challenge's served HTML has no text to fingerprint, so its `media_key` is
the URL-derived one, as for a page that could not be read; a static page with videos keeps
the text-fingerprinted key. The API marks the job `extracting` and enqueues
`WEB_PAGE_RENDER_QUEUE`; the RSS worker does the same for a feed item.

**Worker**: `workers/web_page_render_worker.py`, function `media-summarizer-web-render-<env>`
(its own image, `infrastructure/docker/lambda-web-render.Dockerfile`: the shared worker
code plus Chromium; 2 GB memory, 2 GB `/tmp`, 300 s).

1. Render the page in headless Chromium (`infrastructure/web_render/chromium_renderer.py`).
   The full Chromium in its new headless mode, never Playwright's "headless shell": the
   shell announces `HeadlessChrome` in its user agent *and* its `Sec-CH-UA` client hints,
   and CloudFront-fronted sites answer it 403 (welcometothejungle.com, 2026-11-10). Images,
   fonts and media are not downloaded; the JSON the page's scripts load is kept. A page the
   browser is shown as a challenge -- with a 200, or a 4xx whose body is a challenge -- is
   given `WEB_RENDER_CHALLENGE_WAIT_SECONDS` (15 s) to run its checks and reload into the
   page, and is then read with the status of its last main-frame navigation; one that is
   still a challenge, or that ended on a sign-in or consent page (`sign_in_redirect`),
   fails the job (`SOURCE_ACCESS_BLOCKED`, `render_access_challenge`, +`access_challenge`
   naming its kind). `external_call.succeeded` carries
   `access_challenge` and `challenge_cleared`.
2. Extract the text from the rendered DOM with the same trafilatura call as a static
   article, and the title, publisher and cover with the same metadata reader.
3. Find the videos (`core/web_page.py`): player URLs in the DOM and the frames, and
   `{provider, id}` pairs in the JSON the page loaded -- a click-to-play gallery has no
   iframe until clicked (Welcome to the Jungle sends `{"source": "vimeo",
   "external_reference": "1181846851"}`). Known players: Vimeo, YouTube, Dailymotion,
   Wistia, Loom, plus direct media files and HLS streams.
4. Download each video's audio with yt-dlp (`infrastructure/web_render/video_audio.py`)
   into `AUDIO_BUCKET` as `{job_id}.video-N.<ext>`. At most `WEB_PAGE_MAX_VIDEOS` (5)
   videos, each up to `WEB_PAGE_MAX_VIDEO_DURATION_SECONDS` (1800 s) and 200 MB, and
   `WEB_PAGE_MAX_TOTAL_VIDEO_SECONDS` (3600 s) in all. A video that cannot be had is left
   out and logged (`web_page.video_skipped`); the page goes on without it. **YouTube is
   skipped outright**: it asks every Lambda address to sign in (task-309). Measured from a
   Lambda in eu-west-3 on 2026-11-10: Vimeo's player config, HLS playlists and segments,
   and yt-dlp's full download all answered normally.
5. **No video kept**: the text is admitted on the budget and stored as `{job_id}.txt`, like
   an article. **Videos kept**: the plan (page text + videos) goes to `TRANSCRIPT_BUCKET` as
   `{job_id}.web_page.json`, the transcription is admitted with one budget part per video
   (`audio_quota_gate`, as for the voice notes of a shared conversation), and the Deepgram
   worker gets `web_page_plan_s3_key`.

The Deepgram worker (`deepgram_worker._process_web_page`) transcribes each video in pull
mode under its own budget part, then stores page and videos as one Markdown text,
`{job_id}.md` (`core/web_page.py::compose_sections`):

```
## [page] Frénésie : photos, vidéos, recrutement

…the page's text…

## [video 1/3 · 1:14 · vimeo · https://i.vimeocdn.com/…] Rencontrez Benoît, Co-fondateur

…what is said in the video…
```

The `.md` suffix keeps `raw_content_service` from re-paragraphing the headings; the
translation prompt keeps the bracketed tag as-is; the readers
(`packages/core/src/media/transcriptSections.ts`, mobile `TranscriptReader`, web
`ReadingBody`) draw each part under its own header (mockup
`mobile-design-mockups/media_reading_sections/`). The audio is deleted once the success
event is out.

Failures: a render the browser could not load is `PROVIDER_UNAVAILABLE` (retried) or
`SOURCE_ACCESS_BLOCKED` (the page answered 401, 402 or 403, or its anti-bot challenge never
let the browser through) or `MEDIA_UNAVAILABLE` (any other 4xx, or a site's own "page not
found" drawn with a 200: a short page titled `404`, `Page not found`, `Page introuvable`...,
`render_not_found_page`, `core/web_page.py::not_found_page`); a rendered page with
neither text nor a usable video is `ARTICLE_TEXT_NOT_FOUND`; a budget refusal carries the
budget's code.

Ref: `core/web_page.py`, `workers/web_page_render_worker.py`, `deepgram_worker.py::_process_web_page`

---

## Podcast

**Source type**: `podcast`
**Worker file**: `media_summarizer/workers/podcastindex_resolution_worker.py`

### Primary path

| Provider/library | Identifier | Extracts | Key env vars |
|---|---|---|---|
| PodcastIndex.org API | `PodcastPlatformResolverRegistry` (Spotify, Apple, Deezer, RSS) | Audio enclosure URL from episode metadata | `PODCASTINDEX_API_KEY`, `PODCASTINDEX_API_SECRET`, `PODCASTINDEX_RESOLUTION_QUEUE`, `PODCASTINDEX_EPISODE_CANDIDATES`, `PODCASTINDEX_MAX_RETRIES` |

Workflow:
1. `podcastindex_resolution_worker` consumes `podcastindex-resolution-queue`
2. Marks the job `EXTRACTING` (was `mark_extracting()` post task-175 — historically `RSS_RESOLVING`)
3. Dispatches via `PodcastPlatformResolverRegistry` based on the source platform:
   - **Spotify**: oEmbed metadata → PodcastIndex `byfeedid` search → episode title fuzzy match
   - **Apple Podcasts**: oEmbed metadata → PodcastIndex `episodes/byitunesid` direct lookup (preferred) with `byfeedid` + title-match fallback when the iTunes-ID lookup misses
   - **Deezer**: Deezer public API metadata → PodcastIndex feed search → episode match
   - **RSS**: Direct feed XML parsing + optional PodcastIndex enrichment
4. Resolved audio URL is enqueued to `deepgram-transcription-queue` with `deepgram_mode="pull"`

Ref: `podcastindex_resolution_worker.py::_resolve_audio_url`, `podcast_platform_resolvers.py::SpotifyPodcastPlatformResolver`, `podcast_platform_resolvers.py::ApplePodcastsPlatformResolver` (line 800 — `byitunesid` path), `podcast_platform_resolvers.py::DeezerPodcastPlatformResolver`, `podcast_platform_resolvers.py::RssPodcastPlatformResolver`

### Fallback chain

| Step | Trigger condition | Action |
|---|---|---|
| 1 (primary) | `feed_url` + `episode_guid` present in message AND RSS `<podcast:transcript>` tag yields valid transcript | Upload pre-existing transcript to S3, publish completion event, skip Deepgram entirely (provider=`podcasting_2.0`) |
| 2 (fallback) | Tag absent / fetch fails / transcript too short / no `feed_url` or `episode_guid` | Enqueue to `deepgram-transcription-queue` with `deepgram_mode="pull"` (Deepgram fetches the audio enclosure URL directly) |

The Podcasting 2.0 short-circuit is implemented in `podcastindex_resolution_worker.py::_try_rss_transcript_short_circuit` (line 140) which calls `utils/rss_transcript.py::fetch_rss_transcript()`. When successful, the completion event carries `"provider": "podcasting_2.0"` in its `transcription_metadata`.

Ref: `podcastindex_resolution_worker.py::_try_rss_transcript_short_circuit` (line 140), `utils/rss_transcript.py::fetch_rss_transcript`

### Terminal failure mode

A non-resolved outcome raises the failure its `PodcastResolverErrorCode` is ranked as in `_RESOLVER_FAILURES`; the `reason` token is the resolver code itself. The Lambda handler then fails the job or retries the message ([how a failed message is retried](#cross-cutting-how-a-failed-message-is-retried-task-573)).

| `PodcastResolverErrorCode` | Nature | `error_code` |
|---|---|---|
| `upstream_lookup_failed` (the index did not answer), `resolution_pending` | transient: retried, the job fails on the last delivery | `PROVIDER_UNAVAILABLE` |
| `episode_not_found` | permanent: the job fails at once | `MEDIA_UNAVAILABLE` |
| `invalid_platform_url` | permanent | `MEDIA_UNAVAILABLE` |
| `audio_url_not_found` | permanent | `NO_TRANSCRIBABLE_MEDIA` |
| `unsupported_platform`, `platform_not_implemented` | permanent | `INVALID_JOB_MESSAGE` |

A message without `job_id` or `normalized_url`, or naming a job that does not exist, is a permanent `INVALID_JOB_MESSAGE`.

Ref: `podcast_resolver_foundation.py::PodcastResolverErrorCode`, `podcastindex_resolution_worker.py::_RESOLVER_FAILURES`, `podcastindex_resolution_worker.py::process_message`

### Downstream dependencies

Hands off to `deepgram-transcription-queue` with `deepgram_mode="pull"` (Deepgram fetches the audio host directly — open CDNs like libsyn / simplecast / megaphone / anchor.fm are friendly).

---

## Shared Apify orchestration

Instagram, TikTok and YouTube use
`media_summarizer/infrastructure/apify_adapter.py` as their only Apify HTTP
adapter. The adapter starts an actor through `POST /v2/acts/{actor}/runs`, adds
one ad-hoc webhook covering `SUCCEEDED`, `FAILED`, `ABORTED` and `TIMED-OUT`,
then returns the run and dataset IDs immediately. It never polls a run.

The worker persists the run correlation and continuation context on the
`ProcessingJob` before returning. The authenticated
`POST /api/webhooks/apify` endpoint accepts the terminal notification, checks
that its run and dataset match the current job, and places a continuation on
the same ingestion queue. A conditional DynamoDB claim makes duplicate or stale
callbacks no-ops. The worker then reads the already-terminal dataset through
the adapter and resumes its platform-specific pipeline.

Every start also places a delayed message on that same queue with
`DelaySeconds=900`. It expires a still-waiting job with the explicit
`apify_callback_deadline_exceeded` failure reason, but does nothing after a
callback has been claimed or the job has reached a terminal state. All three
worker Lambdas use a 60-second timeout and their SQS queues use a 360-second
visibility timeout.

Runtime configuration is owned by the adapter:
`APIFY_REQUEST_TIMEOUT_SECONDS`, `APIFY_ACTOR_TIMEOUT_SECONDS`, the three
platform credentials and actor IDs, `APIFY_WEBHOOK_URL`, and
`APIFY_WEBHOOK_SECRET`. Terraform injects the API Gateway callback URL into the
workers. The shared Bearer credential belongs only in the runtime Secrets
Manager secret and must never be committed.

---

## YouTube

**Source type**: `youtube`
**Worker file**: `media_summarizer/workers/youtube_ingestion_worker.py`

### Paths (Apify, task-309; audio fallback, TASK-643)

| Provider/library | Identifier | Extracts | Key env vars |
|---|---|---|---|
| Apify | YouTube Transcript actor, id from `APIFY_YOUTUBE_TRANSCRIPT_ACTOR_ID` | Transcript text (flat field or timed segments), plus best-effort title / channel / thumbnail | `YOUTUBE_INGESTION_QUEUE`, `TRANSCRIPT_BUCKET`, `EPISODE_COMPLETED_EVENTS_QUEUE`, `APIFY_YOUTUBE_API_TOKEN`, `APIFY_YOUTUBE_TRANSCRIPT_ACTOR_ID` |
| Apify → Deepgram | YouTube audio actor, id from `APIFY_YOUTUBE_AUDIO_ACTOR_ID` (Terraform, `titan_network~titan-youtube-audio`), only for a video without captions | An MP3 link on the actor's storage (~24 h), transcribed by the Deepgram worker | `APIFY_YOUTUBE_API_TOKEN`, `APIFY_YOUTUBE_AUDIO_ACTOR_ID`, `DEEPGRAM_TRANSCRIPTION_QUEUE` |

Workflow:
1. Extract `video_id` from the normalized URL
2. Start the actor run asynchronously via `apify_orchestration.start_run_for_job`, persisting the run and arming an SQS backstop; the invocation returns `mode="apify_pending"`
3. On the actor callback, fetch the terminal dataset and parse the configured actor's flat transcript field (see "Supported actor dialects")
4. Upload to S3 as `{job_id}.txt`, debit the flat captions unit (task-287), publish the success event with `strategy_used="apify_transcript"`

**A video without captions goes through the audio fallback (TASK-643).** When the
captions actor answers `apify_transcripts_disabled` (captions disabled, or none in
any language) or `apify_empty_transcript`, the worker does not fail the import:

1. It closes the captions run on the beta budget at its measured cost (an error
   row is not billed), and keeps the video's title, channel, thumbnail,
   description and duration from that row: no later step returns them.
2. It starts the audio actor as a second try of the same import
   (`replace_active_run=True`). The run is reserved for `⌈minutes × 1.2 / 10⌉`
   results, one result being 10 MB of delivered MP3 (0.00005 USD each).
3. On its callback, the run is settled at its measured cost. The MP3 link goes
   to `gate_audio_transcription`, then to the Deepgram queue in
   `pull_with_push_fallback` mode (`resolver_key="youtube.audio"`). The Deepgram
   worker transcribes it in `language=multi` and completes the job like any
   audio import.
4. A run that delivers no audio is tried once more. After two, the import fails
   with `NO_TRANSCRIPT_AVAILABLE` (`apify_audio_unavailable`), and the actor's
   own error stays in `provider_detail`. A video without speech fails in the
   Deepgram worker with `NO_SPEECH_DETECTED`.

Why this actor, and not an AI transcription actor or yt-dlp:
`docs/research/task-642-youtube-audio-sans-sous-titres/README.md`. It was the
only one of five audio actors that YouTube did not block on all five test
videos, and Deepgram reads its links directly. The audio costs ~0.0003 USD per
hour, so the import's cost is the transcription: 0.0052 USD/min.

There is no yt-dlp attempt: an actor failure on a video *with* captions is still
terminal.

Ref: `youtube_ingestion_worker.py::process_youtube_message`, `youtube_ingestion_worker.py::_start_apify_transcript_run`, `youtube_ingestion_worker.py::_parse_apify_transcript`, `youtube_ingestion_worker.py::_on_captions_disabled`, `youtube_ingestion_worker.py::_on_audio_callback`, `youtube_ingestion_worker.py::_transcribe_audio`

#### Why yt-dlp was removed

yt-dlp used to be the primary path with Apify as an IP-block fallback (task-177).
Measured on dev on 2026-08-20: 10 of 12 YouTube jobs succeeded via
`apify_youtube_transcript`, **zero** via yt-dlp, and every yt-dlp attempt logged
`Sign in to confirm you're not a bot`. The dead round-trip billed ~6.4 s per
invocation against ~1.6 s for pure-Apify ones, on every save. task-309 deleted
the branch rather than demoting it. task-310 then did the same for Instagram
(6/6 IP-blocked). The yt-dlp package remains in the image for the **TikTok
worker**, its last consumer, which still uses it successfully (2/2 saves via
`native_subtitles` on 2026-08-20).

Apify uses the dedicated `APIFY_YOUTUBE_API_TOKEN` credential and
`APIFY_YOUTUBE_TRANSCRIPT_ACTOR_ID`; both are read only by the shared adapter.

#### Supported actor dialects

The actor ID is **runtime configuration read from Secrets Manager**, so the code cannot assume which actor is in use: the Lambda bootstrap (`workers/lambda_handlers.py`) applies the secret with `os.environ.setdefault`, meaning the secret always wins over the code default. The worker therefore declares one input/output dialect per supported actor in `_APIFY_ACTOR_DIALECTS` and adapts both the payload and the parsing. Schemas verified live against the Apify build API on 2026-08-05:

| Actor | Input | Flat transcript field | `language` input | Notes |
|---|---|---|---|---|
| `starvibe~youtube-video-transcript` | `{"youtube_url": "<url>", "include_transcript_text": true, "language": "<iso-639-1>"}` | `transcript_text` | Yes (`^[a-z]{2}$`) | Language-aware target of task-216. Reports the delivered language as a code (`"fr"`). $0.005/dataset item. |
| `scrape-creators~best-youtube-transcripts-scraper` | `{"videoUrls": ["<url>"]}` | `transcript_only_text` | No — only `videoUrls` is accepted | Currently deployed in `dev`. No language control possible; reports the delivered language as an English name (`"English"`). |

Sending `language` to an actor that does not declare it would be rejected as `invalid-input` (HTTP 400), so `_build_apify_transcript_payload` only adds it when the dialect sets `supports_language`. Response parsing (`_apify_item_transcript_text`) reads the dialect's flat transcript field, falling back to concatenating the `text` of each `transcript[]` segment. The delivered language goes through `resolve_language_code` (which maps both `"fr"` and `"English"` to a bare ISO 639-1 code) before being persisted in `transcription_metadata.language`, which is what the task-192 translation step consumes via `job_source_language_hint`.

An actor ID with no known dialect fails fast with `apify_actor_unsupported:<actor-id>` **before any HTTP call**, plus a `config.actor_unsupported` ERROR log naming the configured ID and the supported set — a misconfigured secret is diagnosable instead of surfacing as an opaque provider 400.

#### Rollout prerequisite — coordinated secret update required

> **The task-216 language control on the Apify path is inert until the runtime secret is switched.** As of 2026-08-05 the deployed `media-summarizer-runtime-dev` secret holds `APIFY_YOUTUBE_TRANSCRIPT_ACTOR_ID = "scrape-creators~best-youtube-transcripts-scraper"`, which has no `language` input. Deploying the code alone is safe (that actor is a supported dialect and keeps working exactly as before, just without language selection), but the user's `reading_language` will **not** reach the Apify fallback until an operator updates the secret.

To enable it, update `APIFY_YOUTUBE_TRANSCRIPT_ACTOR_ID` in the runtime secret
through the Secrets Manager console or the owner's controlled secret-update
workflow before, or atomically with, the deploy. Do not export the complete
runtime secret to a tracked file or paste it into task notes.

The Lambda picks the new value up on its next cold start (secrets are loaded once per cold start). `.env.example` documents the same value, and the supported actors, for a new environment — Terraform carries no secret values (task-221 §7.3). If an environment is left on `scrape-creators`, the worker emits a `transcription.language_request_unsupported` WARNING per affected job and records `extraction_metadata.language_supported=false`, so the gap is visible in logs rather than silent.

#### Failure details

Apify failure details are the `ApifyTranscriptFailure` enum (`apify_token_missing`, `apify_actor_missing`, `apify_actor_unsupported`, `apify_network`, `apify_payment_required`, `apify_auth_error`, `apify_server_error`, `apify_client_error`, `apify_invalid_json`, `apify_no_results`, `apify_invalid_result`, `apify_actor_error`, `apify_empty_transcript`, `apify_geo_restricted`, `apify_age_restricted`, `apify_video_unavailable`, `apify_transcripts_disabled`, `apify_audio_unavailable`). They surface in `YouTubeIngestionError.details`, in `extraction_metadata.failure_details`, and in the failure event `reason` — treat them as an observability contract.

An actor item with `status="error"` is mapped to a specific failure by `_classify_actor_error`, which matches on a substring of the lowercased `error_category`, first match wins, in this order: `geo` / `region` / `country` → `apify_geo_restricted` (`GEO_RESTRICTED`); `transcript` / `caption` / `subtitle` → `apify_transcripts_disabled` (`NO_TRANSCRIPT_AVAILABLE`); `age` / `sign_in` / `login` → `apify_age_restricted` (`AGE_RESTRICTED`); `unavailable` / `private` / `deleted` / `removed` / `not_found` → `apify_video_unavailable` (`MEDIA_UNAVAILABLE`); anything else → `apify_actor_error` (`MEDIA_UNAVAILABLE`). The transcript family is tested before age and unavailable because their tokens are broader: `age` is a substring of `language` and `unavailable` matches `transcripts_unavailable`, so a public video whose captions are turned off (`transcripts_disabled`) would otherwise tell the reader the video is age-restricted or gone from its source. The raw category is not part of the details token; it travels as `actor_error_category` in the failure context. All five are terminal for the captions actor. `language_not_available` never reaches the classifier: the callback branch retries it on the video's default track first. `apify_transcripts_disabled` and `apify_empty_transcript` are not raised to the user. They send the video to the audio fallback above, and only `apify_audio_unavailable` (two audio runs without an MP3) ends the import as `NO_TRANSCRIPT_AVAILABLE`.

### Transcript language selection (task-216)

The target transcript language is **not** decided by the worker and there is no global default env var (`YOUTUBE_TRANSCRIPT_LANGUAGE` was removed). It is resolved by the API in `POST /api/media/ingest-url`:

1. explicit `transcript_language` in the request body (per-submission override), else
2. the authenticated user's `reading_language` preference (task-190), else
3. nothing — no language is sent to the provider.

The value is normalized to a bare lowercase ISO 639-1 code (`normalize_language_code` in `utils/language_codes.py`) and travels API → orchestrator → SQS `transcript_language` → worker. The worker reads it via `_requested_transcript_language` (which also accepts `language` / `locale` as weaker hints for non-API producers) and uses it on the Apify path:

- **Apify** (the only path): `language` is sent in the actor input **when the configured actor supports it**, so the actor returns that language's captions directly and no downstream translation LLM call is needed. See "Rollout prerequisite" above — this requires the runtime secret to name `starvibe~youtube-video-transcript`.

Three degradation levels on the Apify path, all of them non-fatal:

| Situation | Behaviour | Recorded as |
|---|---|---|
| Actor supports `language`, video has that language | Transcript returned directly in the target language | `language_supported=true`, `language_fallback=false` |
| Actor supports `language`, video does **not** have it (`status="error"`, `error_category="language_not_available"`) | Retry **once** without `language` to take the video's default track; `transcription.language_fallback` INFO log | `language_supported=true`, `language_fallback=true` |
| Configured actor has no `language` input at all (e.g. `scrape-creators`) | Request skipped, video default captions used; `transcription.language_request_unsupported` WARNING log naming the configured and language-aware actor IDs | `language_supported=false` |

In the last two cases the task-192 pipeline (detection + LLM translation) brings the transcript to the user's `reading_language`. Requesting a language is therefore a cost optimisation (one saved LLM call), never a correctness requirement.

Verified live against the Apify API on 2026-08-05 with `starvibe~youtube-video-transcript`: EN video + `language=en` → `en`; same EN video + `language=fr` → real French track; FR video + `language=fr` → `fr`; ES video + `language=es` → `es`; ES video + `language=ja` → `language_not_available`, fallback to the default track. Omitting `language` on that ES video returns Catalan, which is why the language is always sent when known. The same EN video run through the deployed `scrape-creators` actor asking `fr` returns `en` with `language_supported=false`, confirming the degradation path.

Ref: `youtube_ingestion_worker.py::process_youtube_message`, `youtube_ingestion_worker.py::_start_apify_transcript_run`, `youtube_ingestion_worker.py::_parse_apify_transcript`, `youtube_ingestion_worker.py::_apify_actor_dialect`, `youtube_ingestion_worker.py::_build_apify_transcript_payload`, `youtube_ingestion_worker.py::_requested_transcript_language`, `utils/language_codes.py::resolve_language_code`

### Terminal failure mode

- A permanent `YouTubeIngestionError` at once; a retryable one on the queue's last delivery (`SQS_MAX_RECEIVE_COUNT`, 3) — [how a failed message is retried](#cross-cutting-how-a-failed-message-is-retried-task-573)
- Mark job failed (`error_step="youtube_ingestion"`)
- Publish `episode_completion_status(status=failure)`
- User-facing `error_code` → observability `reason` (see [how a failure is written down](#cross-cutting-how-a-failure-is-written-down-task-359)); the `reason` values are `ApifyTranscriptFailure` members, unchanged:
  - `MEDIA_UNAVAILABLE` ← `missing_video_id`, `video_unavailable`, `actor_error`
  - `GEO_RESTRICTED` ← `geo_restricted` · `AGE_RESTRICTED` ← `age_restricted`
  - `PROVIDER_RESULT_INVALID` ← `no_results` · `NO_TRANSCRIPT_AVAILABLE` ← `audio_unavailable` (the audio fallback delivered nothing twice; `transcripts_disabled` and `empty_transcript` now reroute to it)
  - `NO_SPEECH_DETECTED` ← raised by the Deepgram worker for an audio-fallback video without speech
  - `PROVIDER_CONFIG_ERROR` ← `actor_unsupported` (unset actor id / rejected token)
  - `PROVIDER_UNAVAILABLE` ← `apify_run_not_succeeded` (retryable)
  - `INVALID_JOB_MESSAGE` ← `missing_job_id`, `missing_normalized_url`, `processing_job_not_found`, `apify_context_mismatch`
  - `UNEXPECTED_ERROR` ← `unexpected_exception`
- The actor's own `error_category` is not a code: it travels as `actor_error_category` inside `error_metadata`

Ref: `youtube_ingestion_worker.py::YouTubeIngestionError`, `youtube_ingestion_worker.py::ApifyTranscriptFailure`, `youtube_ingestion_worker.py::_classify_actor_error`

### Downstream dependencies

- Apify transcript success: `EPISODE_COMPLETION_EVENTS_QUEUE` env var, default queue `episode-completion-events` (inline)
- Audio fallback (TASK-643): `DEEPGRAM_TRANSCRIPTION_QUEUE`, through `utils/deepgram_dispatch.enqueue_deepgram_transcription`; the Deepgram worker publishes the completion event

---

## Instagram Reel

**Source type**: `instagram-reel`
**Worker file**: `media_summarizer/workers/instagram_ingestion_worker.py`
**Resolver**: `media_summarizer/infrastructure/resolvers/instagram_apify_resolver.py::InstagramApifyResolver`

### Primary path

| Provider/library | Identifier | Extracts | Key env vars |
|---|---|---|---|
| Apify Instagram Reel Scraper | `apify~instagram-reel-scraper` (configurable via `APIFY_INSTAGRAM_REEL_ACTOR_ID`) | `audioUrl` (preferred) or `videoUrl`, `displayUrl`, caption, owner | `INSTAGRAM_INGESTION_QUEUE`, `APIFY_INSTAGRAM_API_TOKEN`, `APIFY_INSTAGRAM_REEL_ACTOR_ID` |

Apify is the **only** path since task-310. A yt-dlp attempt used to run first for free; measured on dev on 2026-08-20 it was IP-blocked on 6 attempts out of 6 (2026-08-18 → 2026-08-20) while all 10 Instagram jobs in `processing_jobs-dev` resolved through `apify~instagram-reel-scraper`. Every reel paid for that dead round-trip before Apify did the real work, so the branch was deleted rather than demoted.

Since task-274 the API never resolves Instagram inline: `POST /api/media/ingest-url` persists the job, enqueues `instagram-ingestion-queue` and returns. An Apify run measured at 63-100 s could not fit the 30 s ceiling API Gateway imposes on the request, so every save timed out with nothing persisted while the actor run was billed and thrown away. The API-side resolver (`adapters/resolvers.py::InstagramResolver`) only classifies.

Workflow:
1. `instagram_ingestion_worker` consumes `instagram-ingestion-queue` and marks the job `EXTRACTING`
2. `InstagramApifyResolver.resolve()` classifies the content type and immediately raises `InstagramApifyRequired` — reels, IGTV and posts alike. It never calls a provider
3. The worker starts the matching actor (Reel Scraper for reel/IGTV, Post Scraper for `/p/`), persists the run correlation and returns. On the callback continuation it feeds the terminal dataset to `resolve_apify_dataset(...)`, which picks `audioUrl` (preferred) or `videoUrl`
4. The worker hands the URL to the Deepgram queue with `deepgram_mode="push"` (Instagram CDNs block Deepgram's own fetch, so the Deepgram worker downloads the bytes and posts them), carrying the derived title (task-266) and `quota_source_platform="instagram"` so the minutes are not billed a second time as audio. **Nothing descriptive travels to Deepgram**: the caption stays on the job (see [where the author's description goes](#cross-cutting-where-the-authors-description-goes-task-383)). It used to be passed as `caption`/`comments`/`comments_count`, which the Deepgram worker never read — task-383 deleted those parameters

Ref: `instagram_apify_resolver.py::InstagramApifyResolver.resolve`, `instagram_apify_resolver.py::InstagramApifyResolver.resolve_apify_dataset`, `instagram_ingestion_worker.py::process_instagram_message`

### Fallback chain

There is **no fallback chain** for Instagram — a single provider, then a single handoff:

| Step | Trigger condition | Action |
|---|---|---|
| 1 (only path) | The URL classifies as reel or IGTV | Start `apify~instagram-reel-scraper` (configurable via `APIFY_INSTAGRAM_REEL_ACTOR_ID`) with `{"username": [<url>], "resultsLimit": 1}`, persist the run and return. On callback, parse the dataset; the resolver picks `audioUrl` (preferred) or `videoUrl` (fallback) |
| 2 (Deepgram handoff) | Apify produced an `audio_url` | `enqueue_deepgram_transcription(..., deepgram_mode="push", source_platform="instagram", quota_source_platform="instagram")` |
| 3 (callback absent) | No terminal callback is claimed within 15 minutes | The delayed same-queue backstop marks the waiting job failed and publishes `apify_callback_deadline_exceeded` |

An actor failure is terminal: nothing else resolves Instagram, so the job fails with a user-readable reason rather than escalating. The `__e2e_force_ip_block__` sentinel no longer applies here — it existed to force the Apify branch while yt-dlp was primary, and TikTok is now its only consumer.

Ref: `instagram_apify_resolver.py::InstagramApifyResolver.resolve`, `instagram_apify_resolver.py::_resolve_reel`

### Terminal failure mode

- User-facing `error_code` → observability `reason` (see [how a failure is written down](#cross-cutting-how-a-failure-is-written-down-task-359)):
  - Every code the resolver raises through `NonRetryableProviderResolutionError` reaches the job unchanged, on the first message as on the Apify callback; on the callback its context (`actor_error`, the actor's raw `error` token) lands in `error_metadata`:
    - `NO_TRANSCRIBABLE_MEDIA` ← `instagram_content_type_unknown`
    - `AGE_RESTRICTED` ← `instagram_reel_age_restricted` (the actor answered `restricted_page` with an age-gate reason: Instagram shows the reel to signed-in adult accounts only, and the item carries the caption and cover but no audio or video)
    - `MEDIA_UNAVAILABLE` ← `instagram_reel_result_error` (any other actor error item), `instagram_reel_no_result`, `instagram_post_no_result` (the scraper found no post: private or deleted)
    - `PROVIDER_RESULT_INVALID` ← `instagram_reel_no_media_url` (the scraper returned the reel without its media URL)
  - `PROVIDER_RESULT_INVALID` ← `no_transcript_or_audio_url` (a resolved video post without an audio URL)
  - `PROVIDER_UNAVAILABLE` ← `apify_run_not_succeeded` (retryable)
  - `PROVIDER_RESULT_INVALID` ← `apify_result_invalid` (the callback's stored content type does not parse)
  - `POST_TEXT_EMPTY` / `PROVIDER_UNAVAILABLE` ← `instagram_image_post_no_text` (photo posts only: the first when the OCR ran and found no text and the post has no caption either, the second when the parsing chain itself failed on every image)
  - `INVALID_JOB_MESSAGE` ← `missing_job_id`, `missing_normalized_url`, `processing_job_not_found`
  - `UNEXPECTED_ERROR` ← `unexpected_exception`, `instagram_image_transcript_store_failed` (permanent: the images are already parsed and billed)
- A permanent failure at once, a retryable one on the queue's last delivery (`SQS_MAX_RECEIVE_COUNT`, 3): the job is marked failed (`error_step="instagram_ingestion"`) and a failure event is published — [how a failed message is retried](#cross-cutting-how-a-failed-message-is-retried-task-573)

Ref: `instagram_ingestion_worker.py::InstagramIngestionError`, `instagram_ingestion_worker.py::process_message`

### Downstream dependencies

- Apify produced an `audio_url`: `deepgram-transcription-queue` (`push`, then Deepgram publishes the completion event)
- All terminal errors: `EPISODE_COMPLETED_EVENTS_QUEUE` env var, default queue `episode-completed-events` (failure event)

---

## Instagram Post

**Source type**: `instagram-post`
**Worker file**: same `instagram_ingestion_worker.py` worker, distinct branch in `InstagramApifyResolver`

### Primary path

| Provider/library | Identifier | Extracts | Key env vars |
|---|---|---|---|
| Apify Instagram Post Scraper | `apify~instagram-post-scraper` (configurable via `APIFY_INSTAGRAM_POST_ACTOR_ID`) | Image URLs, caption, comments, post type (single / carousel / video-post) | `APIFY_INSTAGRAM_API_TOKEN`, `APIFY_INSTAGRAM_POST_ACTOR_ID` (read by the shared adapter) |
| LlamaParse, then Unstructured | see [Document](#document) — the chain lives in `core/services/document_parsing_service.py` and is shared with `document_parsing_worker` | The text printed inside each image of the post | `LLAMAPARSE_API_KEY`, `UNSTRUCTURED_API_KEY` |

URL classification scans every path segment for a known indicator (`reel`, `p`, `tv`) so both `/p/<id>/` and `/<username>/p/<id>/` shapes resolve to the same content type.

Since task-384 a photo post is **read**, not refused: what a carousel of slides, a screenshot or an infographic carries is text, and the parsing chain the document worker already pays for reads exactly that. There is no separate worker and no new queue — the OCR happens inside the Instagram Apify callback invocation, which is why that Lambda has a 300 s timeout where the other resolvers have 60 s.

Workflow split inside the resolver:
- **URL path `/p/...` (image post or carousel)** → returns a `MediaType.IMAGE_POST` payload (image URLs + caption). The worker downloads each image *on the callback* (the CDN URLs are signed with `oh`/`oe` and expire within days, so they are never persisted for a later run), parses them through the shared chain, and writes one `## Image N` section per slide into the transcript. A single-image post gets its text with no heading at all.
- **URL path `/p/...` containing video** → currently treated as `IMAGE_POST` by the post scraper (the V1 pipeline does not split video posts from image posts; video posts surface only via `/reel/...` URLs).

Guards on the parsing loop, all in `instagram_ingestion_worker.py`: at most `INSTAGRAM_IMAGE_PARSE_MAX_IMAGES` (10) slides, a wall-clock budget of `INSTAGRAM_IMAGE_PARSE_BUDGET_SECONDS` (240 s) that stops the loop before the Lambda ceiling, a `INSTAGRAM_IMAGE_MAX_BYTES` (20 MB) cap per download, and each temporary file deleted right after it is parsed.

The job completes in place: transcript uploaded to `TRANSCRIPT_BUCKET` as `{job_id}.md` (the `.md` suffix is what makes `raw_content_service` leave the section headings alone), `set_transcription_metadata(provider=…, images_parsed=…, source="instagram_image_ocr")` (no duration key: a photo post has none, so the API returns `transcript.duration_seconds: null`), `mark_completed`, then a success `episode_completion_status` event — the same shape `x_ingestion_worker` uses for a text-only post. `job.media_type` becomes `image_post`, which the detail endpoint maps to the canonical `MediaType.IMAGE_POST`.

Ref: `instagram_apify_resolver.py::_detect_instagram_content_type`, `instagram_apify_resolver.py::_resolve_post`, `instagram_ingestion_worker.py::_complete_image_post`, `core/services/document_parsing_service.py`

### Fallback chain

| Step | Trigger condition | Action |
|---|---|---|
| 1 | The post has images | Parse each one through LlamaParse, then Unstructured for that image if LlamaParse fails (the shared document chain) |
| 2 | No image yielded any text, but the post has a caption | The caption *becomes* the transcript body. The author's description is then omitted from the media detail (`source_description_in_transcript` on the job metadata) rather than shown twice |
| 3 | No text and no caption | Terminal failure — there is nothing to summarise |

The caption is never concatenated to the OCR text: when the images speak, they are the document; the caption stays where task-383 put it, in `resolver_metadata`, and is served as the author's description.

Only the user's minutes are debited, once per job, through `record_document_consumption` in the shared service (1 minute per 5 pages, same rate as an uploaded document) plus the LlamaParse pool counter keyed on `llamaparse:<job_id>`. No quota *gate* is added here: `check_submission_allowed` already ran at submission, and refusing a job halfway through its own ingestion would leave the user with a failure they cannot act on.

### Terminal failure mode

Provider failures from the post-scraper actor (auth, quota, run not succeeded) use the same `InstagramIngestionError` taxonomy as Reels: `PROVIDER_UNAVAILABLE` / `PROVIDER_RESULT_INVALID`. The two failures specific to a photo post, both written with `reason="instagram_image_post_no_text"`:

- `POST_TEXT_EMPTY` — every image was parsed successfully and none contained text, and the post has no caption either. The post is pictures without words; nothing is broken.
- `PROVIDER_UNAVAILABLE` — the parsing chain itself did not get to read the images: a download failed, both providers errored, or the budget ran out before any slide was parsed. Our failure, not the post's, so the detail screen does not offer to request support for the source.

### Downstream dependencies

- A parsed post → no transcription queue: the job is completed in place by the Instagram worker, exactly as an X post is. `EPISODE_COMPLETED_EVENTS_QUEUE` receives the success event, which is what gets the media indexed for search, its `review_blurb` generated and any artifact waiting on it resumed (`workers/events/media_completed_worker.py`)
- Errors → `EPISODE_COMPLETED_EVENTS_QUEUE` env var, default queue `episode-completed-events` (failure event)

---

## TikTok

**Source type**: `tiktok`
**Worker file**: `media_summarizer/workers/tiktok_ingestion_worker.py`

### Primary path

| Provider/library | Identifier | Extracts | Key env vars |
|---|---|---|---|
| yt-dlp | `yt_dlp.YoutubeDL` with `writesubtitles=True`, `subtitleslangs=["all"]` | Native subtitle text (VTT / SRT / JSON) from TikTok CDN | `TIKTOK_INGESTION_QUEUE`, `YTDLP_TIMEOUT_SECONDS`, `TIKTOK_SUBTITLE_FETCH_TIMEOUT_SECONDS` (rate limiter via `tiktok_limiter`) |

Workflow:
1. `tiktok_ingestion_worker` consumes `tiktok-ingestion-queue` and marks the job `EXTRACTING`
2. Strip the `__e2e_force_ip_block__` sentinel via `strip_e2e_force_ip_block_sentinel(...)` (skips yt-dlp and goes straight to Apify when present)
3. Acquire a rate-limit slot via `tiktok_limiter.acquire_tiktok_slot()`
4. Run `yt_dlp.YoutubeDL.extract_info(url, download=False)` with subtitle options
5. Collect `requested_subtitles` + `subtitles` candidates, fetch and parse the best-priority one
6. Upload transcript to S3 as `{job_id}.txt`

Ref: `tiktok_ingestion_worker.py::_extract_tiktok_info`, `tiktok_ingestion_worker.py::_fetch_native_subtitles`, `tiktok_ingestion_worker.py::_parse_caption_payload`, `utils/ingestion_sentinels.py::strip_e2e_force_ip_block_sentinel`

### Fallback chain

| Step | Trigger condition | Action |
|---|---|---|
| 1 | yt-dlp raises with TikTok status `10204` / `"IP address is blocked"` (`_looks_like_ip_blocked_error`), OR sentinel forces it | Start the Apify TikTok Transcript actor asynchronously with `{"videos": [<url>]}`, persist the run and return. The callback continuation parses the WEBVTT `transcript` field via `_parse_timed_text_payload` and uploads it (`strategy_used="apify_native_transcript"`) |
| 2 | yt-dlp succeeded but `NativeSubtitlesUnavailable` (no captions on the video) | Resolve direct media URL from yt-dlp `info` via `_resolve_direct_media_url`, hand off via `enqueue_deepgram_transcription` with `deepgram_mode="pull_with_push_fallback"` (`strategy_used` from `_build_fallback_extraction_metadata`) |

When the Apify actor returns `success=false` or no transcript, the job fails terminally — the new actor does not expose a media URL, so there is no chained Deepgram path from the IP-block branch.

The IP-block matcher accepts both the legacy `10204` token and the modern phrasings (`ip address is blocked`, `ip block`, `geo block`). It does NOT match geo restrictions, deleted videos, rate limits, or generic yt-dlp errors — those propagate as terminal `extractor_failed` / `unsupported_content`.

E2E test seam: a sentinel query param `__e2e_force_ip_block__=1` forces the Apify branch. The shared helper lives in `utils/ingestion_sentinels.py`.

Apify uses the dedicated `APIFY_TIKTOK_API_TOKEN` credential and
`APIFY_TIKTOK_TRANSCRIPT_ACTOR_ID`; both are read only by the shared adapter.

Ref: `tiktok_ingestion_worker.py::process_tiktok_message`, `tiktok_ingestion_worker.py::_start_apify_fallback`, `tiktok_ingestion_worker.py::_complete_apify_fallback`, `tiktok_ingestion_worker.py::_extract_apify_transcript_text`, `tiktok_ingestion_worker.py::_looks_like_ip_blocked_error`, `tiktok_ingestion_worker.py::_resolve_direct_media_url`

### Terminal failure mode

- A permanent `TikTokIngestionError` at once; a retryable one on the queue's last delivery (`SQS_MAX_RECEIVE_COUNT`, 3) — [how a failed message is retried](#cross-cutting-how-a-failed-message-is-retried-task-573)
- User-facing `error_code` → observability `reason` (see [how a failure is written down](#cross-cutting-how-a-failure-is-written-down-task-359)):
  - `MEDIA_UNAVAILABLE` ← `missing_tiktok_id`, `yt_dlp_media_unavailable` (private / deleted)
  - `LIVE_CONTENT_UNSUPPORTED` ← `live_content_not_supported`
  - `NO_TRANSCRIBABLE_MEDIA` ← `no_transcribable_media_url`, `missing_media_url`
  - `NO_TRANSCRIPT_AVAILABLE` ← `apify_no_transcript` (actor ran, returned nothing usable)
  - `PROVIDER_RATE_LIMITED` ← `tiktok_limiter_exhausted`, `yt_dlp_rate_limited` (retryable)
  - `PROVIDER_TIMED_OUT` ← `yt_dlp_timeout` (retryable)
  - `PROVIDER_UNAVAILABLE` ← `yt_dlp_failed`, `subtitle_fetch_failed`, `subtitle_http_error` (+`http_status`), `apify_run_not_succeeded`
  - `INVALID_JOB_MESSAGE` ← `missing_job_id`, `missing_normalized_url`, `processing_job_not_found`, `apify_context_missing_url`
  - `UNEXPECTED_ERROR` ← `unexpected_exception`

Ref: `tiktok_ingestion_worker.py::_mark_job_failed`, `tiktok_ingestion_worker.py::TikTokIngestionError`

### Downstream dependencies

- Native subtitle success: `EPISODE_COMPLETION_EVENTS_QUEUE` env var, default `episode-completion-events` (inline)
- Apify transcript fallback success: `EPISODE_COMPLETION_EVENTS_QUEUE` (inline)
- yt-dlp succeeded + no captions: `deepgram-transcription-queue` (`pull_with_push_fallback`, then Deepgram publishes the completion event)

---

## Reddit

**Source type**: `reddit` (TASK-633)
**Worker file**: `media_summarizer/workers/reddit_ingestion_worker.py`

Every Reddit link — `/r/<sub>/comments/<id>/…`, `/comments/<id>`, the app's share links `/r/<sub>/s/<code>`, `redd.it/<id>`, on `reddit.com`, `www.` or `old.` — goes through Apify, with or without the page the browser extension sent. Reddit refuses AWS addresses whatever the client, so nothing is downloaded or rendered first.

| Order | Provider | Identifier | Extracts | Key env vars |
|---|---|---|---|---|
| 1 | Apify actor | `kaix~reddit-scraper` (`mode: post`, whole thread) | Post and every comment (`depth`, `stickied`, `distinguished`); accepts `redd.it` | `APIFY_REDDIT_API_TOKEN` (runtime secret), `APIFY_REDDIT_PRIMARY_ACTOR_ID` |
| 2 | Apify actor | `automation-lab~reddit-scraper`, only when 1 fails or returns no post | Post and up to `APIFY_REDDIT_FALLBACK_MAX_COMMENTS` comments; refuses `redd.it`; no pinned/moderator flags | `APIFY_REDDIT_FALLBACK_ACTOR_ID`, `APIFY_REDDIT_FALLBACK_MAX_COMMENTS` |
| 3 | The page the extension sent | `resolvers/reddit_thread.read_reddit_thread`, kept on S3 by the orchestrator | Post and the comments the page had inserted | — |

Measured on 2026-11-19 on a 269-comment thread: kaix 270 items for 0.0069 USD, automation-lab 263 items for 0.2007 USD. Both texts go through `render_thread` (`## <title>`, context line, post, `## Comments (N of total)`), laid out by the shared `resolvers/discussion_text.render_discussion`, after `discussion_text.clean_body`. Each run is settled at the larger of `usageTotalUsd` and its charged events priced at the barème (`provider_tariffs.apify`).

---

## Facebook

**Source type**: `facebook` (TASK-636)
**Worker file**: `media_summarizer/workers/facebook_ingestion_worker.py`

Every public Facebook video or post link on `facebook.com`, `www.`, `m.`, `web.`, `mbasic.` or `fb.watch` goes through Apify, with or without the page the browser extension sent: Facebook shows AWS a login wall, and its share links do not resolve there. The URL is kept as given (tracking parameters aside). Videos: `/reel/<id>`, `/watch/?v=`, `/<x>/videos/…`, `fb.watch/<code>`, `/share/r/`, `/share/v/`. Posts: `/<x>/posts/…`, `/permalink.php`, `/story.php`, `/groups/<x>/posts|permalink/<id>`, `/photo/?fbid=`, `/photo.php?fbid=`, `/<x>/photos/…`, and every other share link — `/share/p/`, a letter not seen yet, or none (`/share/<code>/`): the posts actor follows the code, from a photo to its post, and a video post goes on to the video actors. Anything else (page, profile or group alone, stories, events, marketplace) is read as a web page (see [Article](#article)): as the extension sent it, or ending at Facebook's sign-in wall.

| Path | Order | Identifier | Extracts | Key env vars |
|---|---|---|---|---|
| Video | 1 | `neuro-scraper~facebook-video-details-scraper` | Caption, `audioUrl`, duration, owner, Facebook's own transcript (metadata only) | `APIFY_FACEBOOK_VIDEO_ACTOR_ID` |
| Video | 2 | `lance_api~facebook-video-downloader-api`, only when 1 fails or has no audio/video URL | `audioUrl`/`videoUrl`, duration, author. Its `title` is invented and never read | `APIFY_FACEBOOK_VIDEO_FALLBACK_ACTOR_ID` |
| Post | 1 | `apify~facebook-posts-scraper` | Text, author/page/group, date, outside link, photos, comment count, `isVideo`. A lone photo returns its `container_story`, read again | `APIFY_FACEBOOK_POST_ACTOR_ID` |
| Post | 2 | `thedoor~facebook-comment-scraper` | Comments and replies (`depth`, `replyto_comment_id`), up to the cap | `APIFY_FACEBOOK_COMMENT_ACTOR_ID`, `APIFY_FACEBOOK_MAX_COMMENTS` (200) |

All four share `APIFY_FACEBOOK_API_TOKEN` (runtime secret). A video's audio goes to Deepgram in `push` mode; it gets no comments. A video post follows the video path with the post's text as caption. A post's photos go through the shared OCR chain (`workers/post_images.py`), and the whole is stored as one text by `discussion_text.render_discussion`: context line, text, outside link, `## Image N` per image that gave text, `## Comments (N of total)`. Each run is closed at the larger of `usageTotalUsd` and its charged events at the barème; on 2026-11-20 a reel cost 0.0014 USD, a post 0.006 USD, 107 comments 0.027 USD.

---

## X (Twitter)

**Source type**: `x`
**Worker file**: `media_summarizer/workers/x_ingestion_worker.py`

### Primary path

| Provider/library | Identifier | Extracts | Key env vars |
|---|---|---|---|
| X API v2 | `GET /tweets/{tweet_id}` with `tweet.fields=...,note_tweet` and `expansions=author_id` | Tweet text (preferring `note_tweet.text` for long-form), author username/name | `X_API_BEARER_TOKEN`, `X_API_BASE_URL`, `X_API_TIMEOUT_SECONDS`, `X_INGESTION_QUEUE` |

Workflow:
1. Receive message with pre-extracted `tweet_id` (set by `XPostResolver` upstream)
2. Mark job `EXTRACTING` (post task-175)
3. Call X API v2 lookup endpoint, prefer `note_tweet.text` then fall back to `data.text`
4. Upload text to S3 as `{job_id}.txt`
5. Set `podcast_title = "X - @<username>"`, `episode_title` = first line truncated to 120 chars

Ref: `x_ingestion_worker.py::_lookup_post`, `x_ingestion_worker.py::process_x_message`

### Fallback chain

No fallback — failure is terminal. Single provider (X API v2). Video tweets are not handled in V1 (only text content is extracted).

### Terminal failure mode

- A permanent `XIngestionError` at once; a retryable one on the queue's last delivery (`SQS_MAX_RECEIVE_COUNT`, 3) — [how a failed message is retried](#cross-cutting-how-a-failed-message-is-retried-task-573). A post X has answered and billed but that could not be stored fails at once with `UNEXPECTED_ERROR` ← `x_post_store_failed`: a redelivery would pay for the lookup again
- User-facing `error_code` → observability `reason` (see [how a failure is written down](#cross-cutting-how-a-failure-is-written-down-task-359)); the HTTP status is in `error_metadata`, not in the reason token:
  - `MEDIA_UNAVAILABLE` ← `x_lookup_not_found` (404), `x_lookup_forbidden` (403)
  - `POST_TEXT_EMPTY` ← `x_post_text_empty`
  - `PROVIDER_AUTH_FAILED` ← `x_lookup_auth_failed` (401) · `PROVIDER_CREDITS_DEPLETED` ← `x_lookup_credits_depleted` (402)
  - `PROVIDER_CONFIG_ERROR` ← `missing_bearer_token`
  - `PROVIDER_RATE_LIMITED` ← `x_lookup_rate_limited` (429, retryable)
  - `PROVIDER_TIMED_OUT` ← `x_lookup_timeout` (retryable)
  - `PROVIDER_UNAVAILABLE` ← `x_lookup_server_error` (5xx, retryable), `x_lookup_transport_error` (retryable), `x_lookup_client_error`
  - `PROVIDER_RESULT_INVALID` ← `x_lookup_missing_data`
  - `INVALID_JOB_MESSAGE` ← `missing_job_id`, `missing_normalized_url`, `missing_tweet_id`, `processing_job_not_found`
  - `UNEXPECTED_ERROR` ← `unexpected_exception`

Ref: `x_ingestion_worker.py::_mark_job_failed`, `x_ingestion_worker.py::XIngestionError`

### Downstream dependencies

Publishes to `EPISODE_COMPLETED_EVENTS_QUEUE`. Never enqueues to Deepgram.

---

## Document

**Source type**: `document`
**Worker file**: `media_summarizer/workers/document_parsing/worker.py`

### Primary path

| Provider/library | Identifier | Extracts | Key env vars |
|---|---|---|---|
| LlamaParse (cloud API) | `LlamaParseResolver` via `https://api.cloud.llamaindex.ai/api/parsing` | Structured markdown from PDF / DOCX / PPTX / XLSX / images (with OCR) | `LLAMAPARSE_API_KEY`, `LLAMAPARSE_TIMEOUT_SECONDS`, `LLAMAPARSE_POLL_INTERVAL`, `LLAMAPARSE_MAX_POLLS`, `DOCUMENT_BUCKET`, `TRANSCRIPT_BUCKET`, `DOCUMENT_PARSING_QUEUE`, `DOCUMENT_PARSING_VISIBILITY_TIMEOUT` |
| (none) | `PlainTextResolver` | TXT / MD / RTF, decoded in-process — the file already *is* its text (task-380) | none |

**The chain is not owned by this worker.** Since task-384 `parse_document_with_fallback`
and the metering that follows it live in `core/services/document_parsing_service.py`,
because the Instagram photo-post branch parses images through the very same chain and
a worker importing another worker would be the wrong dependency edge. The worker keeps
what is specific to an uploaded file: the S3 download, the page render for the cover,
the transcript upload.

**The text formats never reach a provider.** `parse_document_with_fallback` routes
`TEXT_FORMATS` to `PlainTextResolver` before LlamaParse is called, so there is no
primary/fallback pair for them: nothing a second provider could read better than
the bytes themselves. They also report `page_count: 0`, which is what
`record_document_consumption` reads to charge zero minutes instead of rounding up
to the single page every other format has.

Workflow:
1. Download document from `DOCUMENT_BUCKET` (S3) to a temp file
2. Detect format from file extension via `DocumentFormat.from_extension()`
3. Mark job `EXTRACTING` (post task-175 — historically `mark_transcribing`)
4. Upload to LlamaParse, poll for job completion, retrieve markdown result
5. Upload markdown to `TRANSCRIPT_BUCKET` as `{job_id}.md`

E2E test seam: Upload a file with a filename starting with `__e2e_force_llamaparse_failure__` (e.g. `__e2e_force_llamaparse_failure__sample.pdf`) to trigger a simulated rate-limit error in `LlamaParseResolver.parse`, exercising the fallback in E2E tests. This approach avoids Lambda env-var propagation delays and requires no IAM permissions.

Ref: `core/services/document_parsing_service.py::parse_document_with_fallback`, `infrastructure/resolvers/llamaparse_resolver.py::LlamaParseResolver.parse`

### Fallback chain

| Step | Trigger condition | Action |
|---|---|---|
| 1 | LlamaParse returns ANY `ParseError` (rate limit, timeout, API error, auth error, network error) | Fall back to Unstructured API |

Ref: `core/services/document_parsing_service.py::parse_document_with_fallback`

**Fallback provider:**

| Provider/library | Identifier | Extracts | Key env vars |
|---|---|---|---|
| Unstructured API (cloud) | `UnstructuredResolver` via `https://api.unstructuredapp.io/general/v0/general` | Structured elements rendered to markdown | `UNSTRUCTURED_API_KEY`, `UNSTRUCTURED_API_URL`, `UNSTRUCTURED_TIMEOUT_SECONDS` |

Ref: `infrastructure/resolvers/unstructured_resolver.py::UnstructuredResolver`

### Terminal failure mode

- Both LlamaParse and Unstructured fail → `ParseError` with combined message (`provider="llamaparse+unstructured"`)
- The worker raises a permanent failure (`DOCUMENT_PARSE_FAILED`, `reason` = the parser's code, `document_format` in `error_metadata`): both parsers have answered, another delivery gets the same result. The Lambda handler marks the job failed and publishes the failure event ([how a failed message is retried](#cross-cutting-how-a-failed-message-is-retried-task-573)). The provider's own wording goes to the `worker.document_parsing.failed` log only, never on the job.
- Also permanent: an unsupported extension (`DOCUMENT_PARSE_FAILED`), an empty file (`MEDIA_FILE_EMPTY` ← `document_file_empty`), a malformed message (`INVALID_JOB_MESSAGE`), and a parsed text that could not be stored (`UNEXPECTED_ERROR` ← `parsed_document_store_failed`: the pages are billed, a redelivery would parse them again)
- Anything else (an S3 download error...) is retried; the job fails with `UNEXPECTED_ERROR` on the last delivery

Ref: `document_parsing/worker.py::process_document_parsing_message`

### Downstream dependencies

- `EPISODE_COMPLETED_EVENTS_QUEUE` (success event with `provider` set to the resolver that succeeded)
- `SEARCH_INDEXING_QUEUE` (best-effort search index update)

---

## Audio (direct URL / upload)

**Source type**: `audio`
**Worker files**:
- `POST /api/media/ingest-url` with `.mp3`/`.m4a`/etc. → `media_summarizer/api/endpoints/media.py:355` enqueues to `deepgram-transcription-queue` directly
- `POST /api/media/upload-audio` (file upload) → S3 staging then enqueue to Deepgram with a pre-signed URL
- All consume `media_summarizer/workers/transcription/deepgram_worker.py`

### Primary path

| Provider/library | Identifier | Extracts | Key env vars |
|---|---|---|---|
| Deepgram | `nova-3` model via `https://api.deepgram.com/v1/listen` | Full transcript text | `DEEPGRAM_API_KEY`, `DEEPGRAM_API_URL`, `DEEPGRAM_MODEL`, `DEEPGRAM_TIMEOUT_SECONDS`, `DEEPGRAM_TRANSCRIPTION_QUEUE`, `AUDIO_BUCKET`, `TRANSCRIPT_BUCKET` |

Two input modes:
- **Pull mode** (`audio_url`): Deepgram fetches the audio URL itself (`call_deepgram_api`)
- **Push mode** (`audio_s3_key` or downloaded bytes): worker downloads, POSTs raw bytes (`call_deepgram_api_from_bytes`)

Workflow:
1. Worker reads `audio_url` and `audio_s3_key` from the message (and falls back to job state if missing)
2. Reads explicit `deepgram_mode` from the message body, validates against `VALID_DEEPGRAM_MODES = ("pull", "push", "pull_with_push_fallback")`
3. Marks job `TRANSCRIBING`
4. If `audio_s3_key` present → always push (download from S3, post bytes)
5. Else dispatch on `deepgram_mode` (see [Deepgram Modes](#cross-cutting-deepgram-modes))
6. Upload transcript to S3 as `{job_id}.txt`, publish success event with minutes-used computed from `audio_duration_seconds`. That key (Deepgram's `metadata.duration`, the length of the audio it processed) is the only duration in `transcription_metadata`: it is the media length the detail endpoint serves. The call's own latency is stored on `job.transcription_duration` only

Ref: `transcription/deepgram_worker.py::process_deepgram_message`, `transcription/deepgram_worker.py::call_deepgram_api`, `transcription/deepgram_worker.py::call_deepgram_api_from_bytes`

### Fallback chain

Built into Deepgram mode dispatch (only `pull_with_push_fallback` falls back automatically; `pull` and `push` modes do not).

### Terminal failure mode

Both error types derive from the common failure classes and carry a `MediaFailureCode`; the Lambda handler fails the job and publishes the failure event ([how a failed message is retried](#cross-cutting-how-a-failed-message-is-retried-task-573)).

- `NonRetryableDeepgramError` (permanent): the job fails at once
  - `PROVIDER_AUTH_FAILED` ← `deepgram_api_key_missing`, `deepgram_key_refused` (401); `PROVIDER_CREDITS_DEPLETED` ← `deepgram_credit_exhausted` (402)
  - `NO_TRANSCRIPT_AVAILABLE` ← `deepgram_request_refused` (400/404/415/422: Deepgram cannot read this audio), `deepgram_unexpected_status`
  - `PROVIDER_RESULT_INVALID` ← `deepgram_request_forbidden` (403 that is not a remote-content block: our request, not the audio; does not trip the Deepgram circuit)
  - `NO_SPEECH_DETECTED` ← `deepgram_transcript_empty` (the audio was transcribed and holds no words: silence, music, a muted microphone)
  - `MEDIA_UNAVAILABLE` ← `deepgram_remote_content_blocked_pull_mode` (the producer declared `pull` but the CDN blocks Deepgram: producer misrouted), `audio_download_blocked` / `audio_download_not_found` / `audio_download_failed` (push download)
  - `MEDIA_FILE_EMPTY` ← `audio_download_empty`, `audio_bytes_empty`; `ITEM_TOO_LARGE` ← `audio_too_large_for_push`
  - `INVALID_JOB_MESSAGE` ← `missing_job_id`, `invalid_job_id`, `invalid_deepgram_mode`, `missing_audio_source`, `invalid_audio_url`, `audio_url_is_feed`
  - After the request left, never retried by SQS because Deepgram may have billed it: `PROVIDER_RESULT_INVALID` ← `deepgram_invalid_json`; `PROVIDER_TIMED_OUT` / `PROVIDER_UNAVAILABLE` ← `deepgram_request_lost` (timeout or transport error on the last in-delivery try); `UNEXPECTED_ERROR` ← `transcript_store_failed`
- Transient, back to SQS, the job failing on the last delivery: `RetryableDeepgramError` (`PROVIDER_RATE_LIMITED` ← `deepgram_rate_limited` on a 429, `PROVIDER_UNAVAILABLE` ← `deepgram_server_error` on a 5xx: nothing was processed), a connection that never opened, `audio_download_timeout` / `audio_download_transport_error` (push download, nothing billed yet)
- Test flag: `FORCE_DEEPGRAM_PUSH_MODE=1` simulates a `RemoteContentError` on `pull_with_push_fallback` to exercise the push fallback in E2E

Ref: `transcription/deepgram_worker.py::NonRetryableDeepgramError`, `transcription/deepgram_worker.py::RetryableDeepgramError`, `transcription/deepgram_worker.py::RemoteContentError`

### Downstream dependencies

Publishes to `EPISODE_COMPLETED_EVENTS_QUEUE` (terminates inline with success/failure event).

---

## RSS Feed Polling

**Source type**: feed-derived items (audio enclosure or article link)
**Worker file**: `media_summarizer/workers/rss_feed_poll_worker.py`

The RSS poll worker is the only producer that bypasses the URL classifier — it knows the item type from the feed metadata and routes directly:

| Item type | Target queue | `deepgram_mode` |
|---|---|---|
| Audio enclosure (`item_type=audio` + `audio_url`) | `deepgram-transcription-queue` | `pull` |
| Article (`item_type=article` or no audio URL) | `article-extraction-queue` | n/a |

Self-scheduling: the worker re-enqueues a poll trigger every `RSS_POLL_INTERVAL_SECONDS` (default 3600s, capped at the SQS max delay of 900s per message).

Ref: `rss_feed_poll_worker.py::_route_item_to_pipeline`, `rss_feed_poll_worker.py::_schedule_next_poll`

---

## Cross-cutting: Transcript Language Detection & Translation

A single, **source-agnostic** detect+translate step serves **every** source —
YouTube, TikTok, Instagram, audio/podcast (Deepgram), article, image OCR, document
(PDF/DOCX/PPTX), text file (TXT/MD/RTF), X, shared notes, and any future source. It
is **not** wired per source: every ingestion publishes its transcript key on the
one completion event, which records it on the content ledger
(`media_idempotence.transcript_s3_key`, task-432), so one insertion point covers
the whole matrix. That ledger row — keyed on `media_key`, carrying no user id — is
also the only place a *reader* resolves a transcript from: a job row belongs to one
account and is deleted with it, while a transcript is shared by every account that
saved the same media.

**What it is for (task-398): the reader's full text, and nothing else.** Two
triggers ask for a translated transcript, both through the same atomic reservation
(`transcript_translation.reserve_and_dispatch_translation`):

- **At ingestion (task-414)** — the completion-events consumer, once the
  transcript is uploaded and the job completed, arms the translation into the
  captured reading languages of the submitting account’s saves
  (`ingestion_translation_service.arm_transcript_translations`), so a foreign media
  is translated before anyone opens it. Enqueue only: nothing waits on it.
- **At read time, as a fallback** — `GET /api/media/{id}/raw-content` (cache miss
  → atomic reservation → SQS enqueue → async worker) covers what ingestion could
  not know: a reading language changed afterwards, or a save of already-processed
  content by another account. It answers with the original text while the
  translation runs.

**Artifact generation
does not come through here.** Each generator reads the source's *original*
transcript and is told the output language through `parameters["language"]` (the
requester's reading language) and `corpus.language_instruction`, so an artifact
asked for on a freshly ingested foreign media starts immediately instead of
waiting 60-90 s for a full transcript translation.

**Note (task-203):** the synchronous `prewarm_translated_transcript()` call that
previously ran in every ingestion worker before `job.mark_completed()` was
**removed**, which eliminated the 45 s blocking timeout wasted on every long
transcript. The `persist_detected_language()` side-effect moved into the async
translation worker, and the artifact resolver detects the language locally for its
corpus header. task-414 brought the *start* of the translation back to ingestion
without bringing the wait back: the arming runs in the completion-events consumer,
after the ingestion job is already completed, and only enqueues.

### Pipeline position

```
[any source worker] -> transcript in S3 (-> media_idempotence.transcript_s3_key)
        |              -> job completed -> [episode-completed-events]
        |
        +--> media_completed_worker (task-414, proactive)
        |        1. captured reading languages of the submitting account (deduplicated)
        |        2. detect language (source tag, else one S3 read + langdetect)
        |        3. reserve + enqueue [transcript-translation-queue]
        |
        +--> GET /api/media/{id}/raw-content   (reader, fallback)
        |        1. detect language
        |        2. decide translation
        |        3. read lock state; reserve + enqueue only if nobody did
        |
        +--> transcript-translation worker translates (LLM_MODEL, gpt-6-luna)
        |        -> translated transcript in S3
        |
        +--> POST /api/artifacts                (generation)
                 reads the ORIGINAL transcript; the reading language travels in
                 parameters["language"] -> [artifact-generator-queue]
```

### Step behavior

| Phase | Detail |
|---|---|
| **Detect** | Prefer a reliable source tag when present (the `language` the Deepgram worker stores in `transcription_metadata`: the language most of its words are tagged with in `language=multi` mode, YouTube subtitle language, `<podcast:transcript language>`). Otherwise classify the text locally with **`langdetect`** (free, deterministic via `DetectorFactory.seed=0`). Persists `detected_language` (ISO 639-1) on `transcription_metadata`. |
| **Decide** | Translate only when `detected_language != reading_language` (user preference from task-190) **and** the target is one of the 11 V1 languages (task-189: FR, EN, ES, DE, IT, PT, NL, JA, ZH, AR, HI). |
| **Translate** | The shared model of `core/services/llm_config.py` (`LLM_MODEL`, `gpt-6-luna`, Standard processing, `reasoning_effort` = `LLM_REASONING_EFFORT`), since the owner extended the task-72 decision to this step on 2026-10-27 (task-556); it ran on the GPT-5-nano of task-189 before. The task-189 prompt, sent as the `developer` message, preserves oral register, paragraphs, timestamps and speaker labels. **No chunking**: Luna's window is 1 050 000 tokens; what binds first is its 128 000-token output maximum, reasoning included (model page, read 2026-10-28). |
| **Persist** | Translated transcript written to the same `TRANSCRIPT_BUCKET` under a deterministic key `…​.translated.<target>.<ext>` with S3 metadata `is-translated`, `translated-from`, `target-language`. |
| **Downstream** | Only the reader: `/raw-content` serves the translated key once it exists. Artifact generation never reads it — it reads the original transcript and gets its output language from `parameters["language"]` (task-398). |

### Detection method choice (justification)

Local `langdetect` is preferred over an LLM-based detection prompt because the most
common path is "content already in the user's language" — local detection keeps that
path **zero-cost** and reserves the paid LLM call for transcripts that genuinely
need translating. This matches the task-189 benchmark's explicit guidance.

### Idempotence

The translation cache key is `(transcript_s3_key, target_language)`, materialized as the
deterministic translated S3 key. Before translating, the step checks
`s3.object_exists(...)`; an existing object is reused and never re-translated.
Artifact idempotence is independent of it: `artifact_id` hashes the original
transcript's sources plus `parameters` (reading language included).

### Observability

`translation.completed` / `translation.skipped` / `translation.cache_hit` /
`translation.failed` structured logs carry: `source`, `detected_language`,
`target_language`, `detection_method` (`source_tag` | `langdetect` | `unknown`),
`model` (on `translation.completed`, the model the provider says answered),
`prompt_tokens` / `cached_tokens` / `cache_write_tokens` / `completion_tokens`,
`usage_estimated`, `duration_ms`, `estimated_cost_eur` (priced by `llm_pricing.py`,
like every other LLM call), and `translated` (bool).

### Failure handling

Translation is retried with exponential backoff (`TRANSLATION_MAX_RETRIES`, default 3).
On terminal failure the lock records the failure kind and `/raw-content` keeps
serving the original transcript, which the transcript reader surfaces as a
"Translation unavailable" badge. Nothing else is affected: no artifact waits on a
translation, so a refused one fails nothing but itself (task-398).

| Env var | Default | Purpose |
|---|---|---|
| `LLM_MODEL` / `LLM_REASONING_EFFORT` | `gpt-6-luna` / `medium` | The shared model and effort of `llm_config.py` (task-556); there is no translation-specific model. |
| `TRANSLATION_TIMEOUT_SECONDS` | `180` | Per-call timeout. |
| `TRANSLATION_MAX_RETRIES` | `3` | Retry attempts before fallback. |
| `TRANSLATION_BACKOFF_BASE_SECONDS` | `1.0` | Exponential backoff base. |

Ref: `core/services/transcript_translation.py::ensure_translated_transcript` and
`::reserve_and_dispatch_translation` (the single enqueue gate),
`core/services/ingestion_translation_service.py` (proactive trigger, called by
`workers/events/media_completed_worker.py`),
`core/services/raw_content_service.py` (fallback trigger),
`core/services/artifact_service.py::resolve_source` (reads the
original transcript, detects its language for the corpus header).

---

## Transcript Translation Worker (task-200, task-203)

**Worker file**: `media_summarizer/workers/transcript_translation_worker.py`
**Queue**: `transcript-translation-queue` (`visibility_timeout_seconds=600`, `maxReceiveCount=3`, DLQ: `transcript-translation-dlq`)
**Lambda handler**: `media_summarizer.workers.lambda_handlers.transcript_translation_handler`
**Lambda config**: `memory_size=512`, `timeout=300`

### Purpose

**The sole path for transcript translation** (task-203 removed the blocking prewarm
from ingestion workers). Its messages come from two producers sharing one gate,
`reserve_and_dispatch_translation`: the completion-events consumer at the end of
every ingestion (task-414, reading language of each saver), and `/raw-content`
when a reader needs a language nobody armed yet. Either reserves a translation
slot via the state machine (DynamoDB) and enqueues a job to this worker. The
worker translates the transcript asynchronously (no API Gateway timeout
constraint).

### Translation State Machine (task-203)

Translation idempotence is enforced via a dedicated DynamoDB table
(`translation_idempotence`) with the following state lifecycle:

```
(none) --> queued --> in_progress --> done
                         |
                         +--> failed (re-authorizes future reserve)
```

**Table**: `translation_idempotence` (hash key: `translation_fingerprint`)
**Fingerprint**: SHA-256 of `{transcript_s3_key}::{target_language}`
**Module**: `media_summarizer/utils/translation_idempotence.py`

| Operation | Who | Effect |
|---|---|---|
| `reserve_translation()` | `reserve_and_dispatch_translation()`, called by the completion-events consumer (task-414) and by `/raw-content` | Atomically creates `queued` record (ConditionExpression: `attribute_not_exists OR status=failed`). Only the first caller wins, whichever trigger it is. |
| `mark_translation_in_progress()` | Translation worker (on start) | `queued -> in_progress` |
| `mark_translation_done()` | Translation worker (on success) | `-> done` |
| `mark_translation_failed()` | Translation worker (on terminal failure) | `-> failed` (allows retry on next access) |

This eliminates the thundering herd bug where N concurrent `/raw-content` polls
each enqueued a separate translation job.

### Message schema

```json
{
  "transcript_s3_key": "string (required) -- S3 key of the original transcript",
  "target_language": "string (required) -- ISO 639-1 target language",
  "source_language_hint": "string|null -- reliable source-provided language tag",
  "source": "string|null -- source platform name for logging",
  "job_id": "string|null -- processing job ID for persist_detected_language"
}
```

### Behavior

1. Marks translation state `queued -> in_progress`.
2. Downloads the original transcript from S3 (`TRANSCRIPT_BUCKET`).
3. Calls `ensure_translated_transcript(...)` -- this function is fully idempotent
   (checks `s3.object_exists` for the translated key before doing any LLM work).
4. On success: marks state `-> done` and persists `detected_language` on the job
   (moved here from the removed prewarm, AC#2).
5. On terminal failure (`TranscriptTranslationError` after retries exhausted):
   marks state `-> failed`. Does NOT re-raise (prevents SQS retry of an already-
   exhausted attempt).
6. On unexpected error: marks state `-> failed` and does not re-raise either
   (task-573): the error may come after chunks the LLM already translated and
   billed, and a redelivery would reclaim the failed lock and pay again. The
   reader's next `/raw-content` poll reserves the translation anew. Only a failed
   S3 download of the original, before any LLM call, is re-raised and retried.

### `/raw-content` contract (task-200, updated task-203, task-419)

The `GET /api/media/:id/raw-content` endpoint **never** calls LLM translation
synchronously. Its behavior:

| Scenario | Response | `translation` metadata |
|---|---|---|
| No `reading_language` on user | Original content | `null` |
| Same language (no translation needed) | Original content | `{is_translated: false, translation_pending: false, translation_status: null, ...}` |
| Cached translation exists in S3 | Translated content | `{is_translated: true, translation_pending: false, translation_status: "done", ...}` |
| Translation queued/in_progress | **Original content** (immediate) | `{is_translated: false, translation_pending: true, translation_status: "queued"\|"in_progress", ...}` |
| Translation failed | **Original content** | `{is_translated: false, translation_pending: true, translation_status: "queued", ...}` (re-attempts reservation) |
| `?variant=original` (task-419) | **Original content**, whatever is cached | `null` — no translation resolved at all |

When the client receives `translation_pending: true`, it displays the original
content immediately and polls `/raw-content` every ~3 seconds until either:
- `translation_pending: false` (translation done), or
- `translation_status: "failed"` (stop polling, show failure badge).

#### Variant selection (`?variant=`, task-419)

`variant` picks which body the response carries, and every response echoes the
one it served in a top-level `variant` field:

- `translated` — the default, and the only behaviour before task-419: the whole
  table above.
- `original` — the source text even when a translation is cached, for the "View
  the original" switch on the Reader's "Full text" title row. It resolves **no**
  translation: no language detection, no read of the translation lock, no atomic
  reservation, no download of the translated object. A read of the source text
  must never arm or re-arm a translation, and the client needs nothing from that
  metadata — the switch only exists once a default read has answered
  `is_translated: true`, so the languages are already in hand.

The original is always reachable because `build_translated_transcript_key()`
derives the translated key from the content's own transcript key: the two bodies
are two objects, and the ledger's `transcript_s3_key` is unconditionally the
source one. This is a choice of body in the response, not a second store.

Two bodies in one response was the alternative, and was rejected on weight: the
default read is the hot path (every open of the Reader tab, plus one read per
tick of the translation poll — up to 20 per wait), and carrying the source text
alongside the translation would double all of them to serve a control most
readers never tap, on transcripts that reach hundreds of kilobytes. The tap pays
one request instead, and pays it once: the mobile screen keeps the source text in
state, so switching back and forth afterwards costs no network.

The translation worker typically completes within 10-90 seconds depending on
transcript length.

### Observability

Structured logs:
- `worker.translation_started` -- worker begins processing (status: in_progress)
- `worker.translation_completed` -- success (includes `detected_language`, `target_language`, `is_translated`, `duration_ms`)
- `worker.translation_terminal_failure` -- retries exhausted (status: failed)
- `worker.translation_unexpected_error` -- unexpected error (status: failed)
- `worker.s3_download_failed` -- transcript download failed (status: failed)
- `worker.invalid_message` -- missing required fields (not retried, no state change)
- `worker.empty_transcript` -- empty transcript file (status: done, nothing to translate)
- `worker.persist_language_failed` -- non-fatal: detected language not persisted on job

State machine logs (from `translation_idempotence.py`):
- `translation_idempotence.reserved` -- reservation acquired by caller
- `translation_idempotence.already_reserved` -- reservation rejected (another caller won)
- `translation_idempotence.failed` -- terminal failure recorded

Additionally, `ensure_translated_transcript` logs `translation.completed` / `translation.cache_hit` / `translation.failed` with full cost and token metrics.

### Env vars

| Env var | Default | Purpose |
|---|---|---|
| `TRANSCRIPT_TRANSLATION_QUEUE` | `transcript-translation-queue` | SQS queue name. |
| `TRANSCRIPT_BUCKET` | `media-summarizer-transcripts` | S3 bucket for transcripts. |
| `LLM_MODEL` / `LLM_REASONING_EFFORT` | `gpt-6-luna` / `medium` | Shared LLM model and effort (`llm_config.py`, task-556). |
| `TRANSLATION_TIMEOUT_SECONDS` | `180` | Per-LLM-call timeout (shared). |
| `TRANSLATION_MAX_RETRIES` | `3` | Retry attempts within the worker (shared). |
| `TRANSLATION_IDEMPOTENCE_TABLE` | `translation_idempotence` | DynamoDB table for state machine (task-203). |

---

## Cross-cutting: How a failure is written down (task-359)

A worker that gives up writes **two separate things**, and confusing them is the
defect task-359 fixed (an English sentence reached an `fr-FR` screen).

| What | Where it lands | Who reads it | Vocabulary |
|---|---|---|---|
| `error_code` | `ProcessingJob.error_code`, served by `GET /api/media/{id}` | the **app**, which renders a sentence in the reader's language | `MediaFailureCode` — `media_summarizer/core/models/failure_codes.py` |
| `reason` + context | `ProcessingJob.error_metadata`, served only by the operational `GET /jobs/{id}` | **us**, when debugging | free-form lower-snake tokens, per worker |
| the provider's own wording | CloudWatch, via `exc_info` on the terminal `log_event` | **us** | whatever the provider said |

No worker builds a user-facing sentence any more, and no free-text sentence is
persisted. `media_summarizer/utils/user_facing_errors.py` — which used to
pattern-match `str(e)` in the former `base_worker.py` retry net to *guess* a friendly English line — is
deleted; an unclaimed exception is now `UNEXPECTED_ERROR`, full stop.

Every ingestion worker raises a thin subclass of `IngestionFailure`
(`media_summarizer/core/models/ingestion_failures.py`), or one of its two fixed
forms, `PermanentIngestionFailure` and `TransientIngestionFailure`:

```python
raise XIngestionError(
    MediaFailureCode.PROVIDER_RATE_LIMITED,
    details="x_lookup_rate_limited",   # the stable observability token
    retryable=True,
    http_status=429,                   # -> error_metadata, never in the code
)
```

The `details` token is the *old* per-worker error code, kept verbatim so log
queries and runbooks still work; it is what the per-worker "Terminal failure mode"
sections below list. Anything variable (an HTTP status, an Apify run id, a content
type, a duration) is a keyword argument and lands in `error_metadata` next to
`reason`, per AIP-193's rule that request-specific information belongs in metadata
"so that machine actors do not need to parse error messages".

Which `MediaFailureCode` each worker can emit:

| Worker | Codes |
|---|---|
| `article_extraction_worker.py` | `SOURCE_ACCESS_BLOCKED`, `MEDIA_UNAVAILABLE`, `NOT_AN_ARTICLE_PAGE`, `ARTICLE_TEXT_NOT_FOUND`, `PROVIDER_RATE_LIMITED`, `PROVIDER_UNAVAILABLE`, `PROVIDER_TIMED_OUT`, `INVALID_JOB_MESSAGE`, `UNEXPECTED_ERROR` |
| `youtube_ingestion_worker.py` | `MEDIA_UNAVAILABLE`, `GEO_RESTRICTED`, `AGE_RESTRICTED`, `NO_TRANSCRIPT_AVAILABLE`, `PROVIDER_RESULT_INVALID`, `PROVIDER_UNAVAILABLE`, `PROVIDER_CONFIG_ERROR`, `INVALID_JOB_MESSAGE`, `UNEXPECTED_ERROR` |
| `instagram_ingestion_worker.py` | `MEDIA_UNAVAILABLE`, `NO_TRANSCRIBABLE_MEDIA`, `POST_TEXT_EMPTY`, `PROVIDER_UNAVAILABLE`, `PROVIDER_RESULT_INVALID`, `INVALID_JOB_MESSAGE`, `UNEXPECTED_ERROR` |
| `tiktok_ingestion_worker.py` | `MEDIA_UNAVAILABLE`, `LIVE_CONTENT_UNSUPPORTED`, `NO_TRANSCRIBABLE_MEDIA`, `NO_TRANSCRIPT_AVAILABLE`, `PROVIDER_UNAVAILABLE`, `PROVIDER_RATE_LIMITED`, `PROVIDER_TIMED_OUT`, `INVALID_JOB_MESSAGE`, `UNEXPECTED_ERROR` |
| `x_ingestion_worker.py` | `MEDIA_UNAVAILABLE`, `POST_TEXT_EMPTY`, `PROVIDER_UNAVAILABLE`, `PROVIDER_RATE_LIMITED`, `PROVIDER_TIMED_OUT`, `PROVIDER_RESULT_INVALID`, `PROVIDER_AUTH_FAILED`, `PROVIDER_CREDITS_DEPLETED`, `PROVIDER_CONFIG_ERROR`, `INVALID_JOB_MESSAGE`, `UNEXPECTED_ERROR` |
| `document_parsing/worker.py` | `DOCUMENT_PARSE_FAILED`, `MEDIA_FILE_EMPTY` |
| `apify_orchestration.py` (callback backstop) | `PROVIDER_TIMED_OUT` |
| Beta budget refusals (task-549): `audio_quota_gate.py`, `deepgram_worker.py`, `document_parsing/worker.py`, `apify_orchestration.py` (through `ingestion_failures`), `x_ingestion_worker.py`, `instagram_ingestion_worker.py` | `BUDGET_EXHAUSTED`, `ITEM_TOO_LARGE`, `BUDGET_UNAVAILABLE` |
| `core/media_ingestion/adapters/orchestrators.py` | `SUBMISSION_FAILED` |

Adding a member to `MediaFailureCode` requires an entry in `ERROR_CODE_MESSAGES`
(`mobile/src/lib/getFriendlyErrorMessage.ts`) and a translated line in the eleven
catalogues under `mobile/src/i18n/` in the same commit — a code the app does not
know degrades to the generic failure line. Exception: the three budget codes of
task-549 replaced `OUT_OF_MINUTES` and `ITEM_TOO_LONG` without their client entries,
which TASK-550 (contract and types) and TASK-551 (wording) deliver; until then they
read as the generic failure line.

Ref: `core/models/failure_codes.py::MediaFailureCode`, `core/models/ingestion_failures.py::IngestionFailure`, `workers/sqs_delivery.py`

---

## Cross-cutting: How a failed message is retried (task-573)

Every SQS worker runs on Lambda, through `lambda_handlers._build_handler`. There is
no polling loop: the event source mapping delivers one message per invocation
(`batch_size = 1`) and declares `function_response_types = ["ReportBatchItemFailures"]`
(`infrastructure/terraform/modules/platform/lambda_workers.tf`). A message the handler
lists in `batchItemFailures` comes back after its visibility timeout; any other one
is deleted. Before task-573 the flag was missing, so Lambda ignored the list and
deleted every message: an exception was lost on its first delivery and the job
stayed in progress for ever.

What the handler does with an exception its worker lets escape is decided in one
place, `workers/sqs_delivery.py::settle_failure`, from the `retryable` attribute of
`IngestionFailure`:

| Exception | Message | Job (ingestion workers) |
|---|---|---|
| permanent (`retryable=False`) | acknowledged | failed at once with the exception's code |
| transient (`retryable=True`) | back to SQS | failed with the exception's code on the last delivery, then the message goes to the DLQ |
| anything else | back to SQS | failed with `UNEXPECTED_ERROR` on the last delivery, then DLQ |

The last delivery is `ApproximateReceiveCount ≥ SQS_MAX_RECEIVE_COUNT`. That variable
is injected by Terraform from `local.worker_max_receive_count` (3), the same local
every queue's redrive policy reads (`sqs.tf`), so the two cannot drift. The
ingestion workers that classify their own errors (article, YouTube, TikTok,
Instagram, X) read the same value through `sqs_delivery.is_last_delivery`.

Failing a job follows the path of failures the workers already handle (the
unreadable article in `orchestrators.py`): `mark_failed`, `update_processing_job`
(which mirrors `user_media`, what the app reads), then an
`episode_completion_status` `failure` event (`media_key`, `canonical_job_id`,
`reason: CODE:token`) that closes the `media_idempotence` reservation, the import
budget and the artifact waits. A job already terminal is never rewritten: the
worker that put it there owns its outcome. Only the eight ingestion handlers fail a
job (`fails_job=True`); the artifact, chat, translation, indexing, event, RSS and
push workers own no job, so their messages are retried, then dead-lettered.

**Paid providers.** A retry is a real second call. A failure raised after a paid
call succeeded is therefore permanent unless the retry is idempotent, and each such
choice is commented where the error is raised: Deepgram (`transcript_store_failed`,
`deepgram_invalid_json`, `deepgram_request_lost`), X (`x_post_store_failed`),
Instagram's image OCR (`instagram_image_transcript_store_failed`), document parsing
(`parsed_document_store_failed`), the translation worker (unexpected errors are
acknowledged). The Apify workers are idempotent: a redelivery finds the run on the
job (`apify_orchestration.start_run_for_job`) or re-reads the same dataset through
the callback claim. The artifact worker is idempotent through its generation claim.

---

## Cross-cutting: Where the author's description goes (task-383)

Instagram, TikTok and YouTube each let the author write a text block next to the media — a caption, a clip caption, a video description. It is the only human-*written* material those platforms expose, and it often states what the audio never does. It has exactly one destination: the job's `extraction_metadata`, from where the artifact pipeline reads it back. No new DynamoDB attribute, no S3 object, and **no hand-off to Deepgram** — a transcription payload has no reader for it.

| Platform | Written by | Key on `extraction_metadata` | Absent when |
|---|---|---|---|
| Instagram reel / IGTV / post | `instagram_apify_resolver.py::_extract_caption` → `resolver_metadata` | `resolver_metadata.caption` | The actor returned no caption |
| TikTok (yt-dlp native subtitles, yt-dlp → Deepgram) | `tiktok_ingestion_worker.py::_build_native_extraction_metadata`, `::_build_fallback_extraction_metadata` from `info["description"]` | `source_description` | — |
| TikTok (Apify transcript fallback) | nobody | *(key absent)* | Always: that actor returns a transcript and no metadata at all |
| YouTube (Apify transcript) | `youtube_ingestion_worker.py::_build_apify_extraction_metadata` from `_APIFY_DESCRIPTION_FIELDS` | `source_description` | The actor returned none of the probed spellings — a tolerated miss, exactly like the title and the thumbnail |
| X (Twitter) | — | *(key absent)* | Always, and correctly: the tweet text **is** the transcript (`x_ingestion_worker.py`) |

Two spellings, one reader: `core/media_ingestion/source_description.py::job_source_description` is the only place that knows both. It strips the text, never truncates it, and returns `None` when the job carries none.

From there the value travels the path `published`/`captured` already traced: `ResolvedSource.description` (`artifact_service.py::resolve_source`) → the `description` key of `sources[]` in the generation message (`artifact_service.py::build_generation_message`) → the source dict of `core/services/llm_corpus.py::download_transcripts` → its own `--- author description ---` block in `core/services/llm_corpus.py::build_corpus_block`, ahead of the transcript and never inside the `|`-joined header line. That covers the five user-requested artifact types **and** the automatic review blurb, which shares the same corpus builder.

Its bytes count twice over, in `ResolvedSource.byte_length` and in the worker's post-translation recount, so `MAX_FOLDER_CORPUS_TOKENS` measures what is really sent to the model. A missing description is never a failure: no retry, no error log, and the source simply carries no description block.

Ref: `core/media_ingestion/source_description.py`, `core/services/artifact_service.py::resolve_source`, `core/services/llm_corpus.py::build_corpus_block`, `core/services/llm_corpus.py::source_description_instruction`

---

## Cross-cutting: Deepgram Modes

Since task-158, each producer worker / endpoint declares an explicit `deepgram_mode` in the SQS message body sent to `deepgram-transcription-queue`. This eliminates wasted pull-attempt timeouts for sources where Deepgram cannot fetch audio directly (CDN IP-blocking).

The `media_summarizer/utils/deepgram_dispatch.py` helper centralises the SQS payload construction. All workers that hand off to Deepgram should call `enqueue_deepgram_transcription(...)` rather than building the message body inline — the helper enforces the canonical schema (`job_id`, `audio_url`, `deepgram_mode`, `source_platform`, ...) and prevents drift.

### Mode definitions

| Mode | Behavior |
|---|---|
| `pull` | Deepgram fetches the URL itself. A `REMOTE_CONTENT_ERROR` from Deepgram fails loudly (producer misrouted). |
| `push` | Worker downloads audio bytes, POSTs them to Deepgram. Required for CDNs that block Deepgram IPs. |
| `pull_with_push_fallback` | Try pull first; on `RemoteContentError` fall back to push. |

### Producer-to-mode mapping

| Producer worker / call site | `deepgram_mode` | Source |
|---|---|---|
| YouTube ingestion worker (yt-dlp succeeded, no subtitles found) | `push` | `youtube_ingestion_worker.py` |
| TikTok ingestion worker (yt-dlp succeeded, no native captions) | `pull_with_push_fallback` | `tiktok_ingestion_worker.py` (via `enqueue_deepgram_transcription`) |
| Instagram ingestion worker (Apify produced an `audio_url`) | `push` | `instagram_ingestion_worker.py` (via `enqueue_deepgram_transcription`) |
| Orchestrator: `audio_s3_key` present (staged audio) | `pull` | `orchestrators.py` (`audio_s3_key` branch) |
| Orchestrator: generic `audio_url` fallback | `pull_with_push_fallback` | `orchestrators.py` (generic audio_url branch) |
| PodcastIndex resolution worker | `pull` | `podcastindex_resolution_worker.py` |
| RSS feed poll worker (audio item) | `pull` | `rss_feed_poll_worker.py` |
| `POST /api/media/ingest-url` (audio source platform) | `pull_with_push_fallback` | `api/endpoints/media.py` |
| `POST /api/media/upload-audio` (S3 pre-signed URL) | `pull` | `api/endpoints/media.py` |

### Backward compatibility

Messages with no `deepgram_mode` field default to `pull` and trigger a `WARNING` log (`transcription.missing_deepgram_mode`) to flag missed call sites.

Ref: `transcription/deepgram_worker.py::VALID_DEEPGRAM_MODES`, `transcription/deepgram_worker.py::process_deepgram_message`, `utils/deepgram_dispatch.py::enqueue_deepgram_transcription`

### Known drift: completion-events queue name

Two env-var names exist in the codebase for what is logically the same downstream queue: `EPISODE_COMPLETION_EVENTS_QUEUE` (default queue `episode-completion-events`, used by TikTok / YouTube / PodcastIndex workers) and `EPISODE_COMPLETED_EVENTS_QUEUE` (default queue `episode-completed-events`, used by Article / Instagram / X / Document / Deepgram workers). In each environment one of the two values is set so that all producers actually publish to the same SQS queue, but the inconsistency is real and should be unified in a future cleanup task.

---

## Decision Tree: URL Classification and Routing

The `RuleBasedUrlClassifier` in `media_summarizer/core/media_ingestion/adapters/classifiers.py` deterministically routes every ingested URL to the appropriate queue.

### Classification table

| Host pattern | Path condition | MediaFamily | SourcePlatform | resolver_key | Target queue |
|---|---|---|---|---|---|
| `open.spotify.com` | `/episode/<id>` | PODCAST | SPOTIFY | `podcast.default` | `podcastindex-resolution-queue` |
| `podcasts.apple.com` | `podcast` segment and an `?i=<episode>` parameter | PODCAST | APPLE_PODCASTS | `podcast.default` | `podcastindex-resolution-queue` |
| `*.deezer.com` | `/episode/<id>` | PODCAST | DEEZER | `podcast.default` | `podcastindex-resolution-queue` |
| `*.rss`, `*.xml`, `feeds.*`, `rss.*`, path with `feed` segment | feed-like, and the address did not answer an HTML page | PODCAST | RSS | `podcast.default` | `podcastindex-resolution-queue` |
| `youtube.com`, `youtu.be`, `m.*`, `music.*` | `/watch?v=`, `/shorts/`, `/live/`, `/embed/` | YOUTUBE | YOUTUBE | `youtube.default` | `youtube-ingestion-queue` |
| `instagram.com` | `/reel/*`, `/p/*`, `/tv/*` | SOCIAL_VIDEO | INSTAGRAM | `instagram.default` | `instagram-ingestion-queue` (every shape; the worker completes image posts in place, from the text of their images) |
| `x.com`, `twitter.com` | `/{user}/status/{id}`, `/i/status/{id}`, `/i/web/status/{id}` | ARTICLE | X | `x.default` | `x-ingestion-queue` |
| `tiktok.com`, `vm.tiktok.com` | `/@user/video/*` or `/t/*` | SOCIAL_VIDEO | TIKTOK | `tiktok.default` | `tiktok-ingestion-queue` |
| any | path ends with `.mp3/.m4a/.aac/.ogg/.wav/.flac/.opus` | AUDIO | DIRECT_URL | `audio.default` | `deepgram-transcription-queue` |
| any | an http(s) page that is none of the above → source type `web_article` | ARTICLE | WEB | `article.default` | **none** — read inline in the request (task-392) |

A podcast platform's show page (Spotify `/show/<id>`, Apple without `?i=`, Deezer
`/show/<id>`) names no episode, which every platform resolver needs: it is read as a
web page, like a channel. A feed-looking address shared without the page's HTML is
read as a page first (`IngestUrlUseCase._resolve_feed_address`): an HTML answer makes
it a web article -- `linkedin.com/feed` is a sign-in wall, not a feed -- and any other
answer (XML, a 401/402/403, an outage) keeps the feed route.

Which source type a URL *is* is not decided in this file: `classify_source_type`
in `core/services/media_identity.py` owns that, so the canonical-URL policy and
this routing table cannot disagree about a host. The classifier decides what the
pipeline *does* with a source type, and whether the path is one that platform
actually serves.

`article-extraction-queue` is still live, fed only by `rss_feed_poll_worker`.

Ref: `classifiers.py::RuleBasedUrlClassifier.classify`, `media_identity.py::classify_source_type`

### ASCII routing diagram

```
                          +-------------------+
                          |  POST /api/media  |
                          |  ingest-url       |
                          +--------+----------+
                                   |
                          +--------v----------+
                          | URL Normalization |
                          +--------+----------+
                                   |
                          +--------v----------+
                          | RuleBasedUrl      |
                          | Classifier        |
                          +--------+----------+
                                   |
   +----------+-----------+--------+----------+--------+--------+----------+
   |          |           |                   |        |        |          |
   v          v           v                   v        v        v          v
[PODCAST] [YOUTUBE]  [INSTAGRAM]            [X]    [TIKTOK]  [AUDIO]   [ARTICLE]
   |          |           |                   |        |        |          |
   v          v           v                   v        v        v          v
podcast-   youtube-   instagram-           x-ingest tiktok-  deepgram-  no queue:
index-     ingest-    ingest-              -queue   ingest-  transcr-   read in
queue      queue      queue                         queue    queue      the request
   |          |           |                   |        |        |          |
   v          v           v                   v        v        v          v
[RSS 2.0   [Apify     [Apify Reel          [X API  [yt-dlp     [Deepgram [Trafilatura]
 short-     transcript Scraper →            v2]     native;      pull /
 circuit    actor;     audio_url →                 Apify on      push /
 OR         no         Deepgram                    IP block;     pull_with_
 Deepgram   fallback]  push]                       Apify         push_
 pull]                                             WEBVTT;       fallback]
                                                   yt-dlp→
                                                   Deepgram
                                                   pull_with_
                                                   push_fallback
                                                   if no captions]
```

---

## References

### Source code paths

| Symbol | Path |
|---|---|
| `RuleBasedUrlClassifier` | `media_summarizer/core/media_ingestion/adapters/classifiers.py` |
| `ProcessingJobSubmissionOrchestrator` | `media_summarizer/core/media_ingestion/adapters/orchestrators.py` |
| `PodcastResolver` / `ArticleResolver` / `YouTubeResolver` / `XPostResolver` / `TikTokResolver` / `AudioResolver` / `InstagramResolver` | `media_summarizer/core/media_ingestion/adapters/resolvers.py` |
| `InstagramApifyResolver` | `media_summarizer/infrastructure/resolvers/instagram_apify_resolver.py` |
| `ArticleContentFetcherPort` (the article reader's contract, shared by the API path and the RSS worker) | `media_summarizer/core/ports/article_content.py` |
| `TrafilaturaArticleResolver` | `media_summarizer/infrastructure/resolvers/trafilatura_article_resolver.py` |
| `LlamaParseResolver` | `media_summarizer/infrastructure/resolvers/llamaparse_resolver.py` |
| `UnstructuredResolver` | `media_summarizer/infrastructure/resolvers/unstructured_resolver.py` |
| `SpotifyPodcastPlatformResolver` / `ApplePodcastsPlatformResolver` / `DeezerPodcastPlatformResolver` / `RssPodcastPlatformResolver` | `media_summarizer/workers/podcast_platform_resolvers.py` |
| `article_extraction_worker` | `media_summarizer/workers/article_extraction_worker.py` |
| `youtube_ingestion_worker` | `media_summarizer/workers/youtube_ingestion_worker.py` |
| `tiktok_ingestion_worker` | `media_summarizer/workers/tiktok_ingestion_worker.py` |
| `instagram_ingestion_worker` | `media_summarizer/workers/instagram_ingestion_worker.py` |
| `x_ingestion_worker` | `media_summarizer/workers/x_ingestion_worker.py` |
| `deepgram_worker` | `media_summarizer/workers/transcription/deepgram_worker.py` |
| `document_parsing/worker` | `media_summarizer/workers/document_parsing/worker.py` |
| `podcastindex_resolution_worker` | `media_summarizer/workers/podcastindex_resolution_worker.py` |
| `rss_feed_poll_worker` | `media_summarizer/workers/rss_feed_poll_worker.py` |
| `rss_transcript` (utility, wired via `podcastindex_resolution_worker._try_rss_transcript_short_circuit`) | `media_summarizer/utils/rss_transcript.py` |
| `tiktok_limiter` | `media_summarizer/utils/tiktok_limiter.py` |
| `deepgram_dispatch` (canonical SQS payload builder for Deepgram producers) | `media_summarizer/utils/deepgram_dispatch.py` |
| `source_description` (task-383: canonical `extraction_metadata` key and the single reader of the author's description) | `media_summarizer/core/media_ingestion/source_description.py` |
| `ingestion_sentinels` (per-request E2E test seam forcing the TikTok IP-block branch) | `media_summarizer/utils/ingestion_sentinels.py` |
| `transcript_translation_worker` (task-200: async translation for /raw-content cache miss) | `media_summarizer/workers/transcript_translation_worker.py` |
| `raw_content_service` (task-200: /raw-content no longer calls LLM synchronously) | `media_summarizer/core/services/raw_content_service.py` |

### Artifact generation (unified worker — task-195)

All artifact generation (flashcards, notes, quiz, summary_short) is handled by a single unified worker consuming one SQS queue (`artifact-generator-queue`). The worker dispatches to per-kind generators via a registry keyed on `MediaArtifactType`.

| Component | Path |
|---|---|
| Unified worker (retries, validation, status transitions) | `media_summarizer/workers/artifact_generator/worker.py` |
| Common LLM layer, shared with the chat worker (request from `llm_config`, refusal classification, usage and cost, buffered and streamed modes) — task-460 | `media_summarizer/core/services/llm_client.py` |
| Common corpus (transcript download, byte measure and token estimate, corpus-first prompt layout and its shared instruction fragments) — task-460 | `media_summarizer/core/services/llm_corpus.py` |
| Generator registry | `media_summarizer/workers/artifact_generator/generators/__init__.py` |
| FlashcardsGenerator (prompt + pydantic schema + structured outputs) | `media_summarizer/workers/artifact_generator/generators/flashcards.py` |
| NotesGenerator (prompt + pydantic schema; `context` and `notable_quotes` with a required `source_ref`, task-537) | `media_summarizer/workers/artifact_generator/generators/notes.py` |
| QuizGenerator (prompt + pydantic schema + structured outputs) | `media_summarizer/workers/artifact_generator/generators/quiz.py` |
| SummaryShortGenerator (prompt + pydantic schema) | `media_summarizer/workers/artifact_generator/generators/summary_short.py` |

**Model** (owner decision of 2026-10-10, task-439, replacing the per-kind split of task-72): one OpenAI model, `gpt-6-luna` in Standard processing, for every kind, the internal `review_blurb`, the re-translation of an existing artifact (task-395) and the future chat. It is read from a single place, `media_summarizer/core/services/llm_config.py`; no generator chooses its own model.

| Variable | Shipped value | Role |
|---|---|---|
| `LLM_MODEL` | `gpt-6-luna` | The model called. Also embedded in `generator_version` (`<type>:<model>:<prompt-version>`), in the `translated:` version of a translation, and in the `prompt_cache_key`. |
| `LLM_REASONING_EFFORT` | `medium` | Sent explicitly as `reasoning_effort` (provider default, also what the task-72 models ran at). |
| `LLM_MAX_OUTPUT_TOKENS` | `32000` | `max_output_tokens`, reasoning included; the model's maximum is 128 000. Above OpenAI's 25 000 minimum for reasoning models, and kept low because the allowance weighs on the tokens-per-minute limit. Shared by the chat and every artifact. |

No `temperature` is sent: the model page documents no sampling parameter. Every generator with a JSON schema sends it as Structured Outputs. The usage stored on an entry (`llm_usage`) carries the `model` the provider says answered and its `cache_write_tokens`; `llm_pricing.py` prices them at Luna's Standard rates ($0.10 input, $0.01 cached input, $0.125 cache write, $0.50 output per 1M tokens, doubled input/cache and 1.5x output above 272K prompt tokens — https://developers.openai.com/api/docs/pricing, read 2026-10-10). Since 2026-10-27 (task-556) the transcript translation step calls the same `LLM_MODEL` with the same `LLM_REASONING_EFFORT`, and its usage is priced by the same `llm_pricing.py`; it does not send `LLM_MAX_OUTPUT_TOKENS`, which would cut any translation longer than 32 000 tokens.

**Runtime settings to retire.** The worker no longer reads `OPENAI_MODEL`, `SUMMARY_SHORT_LLM_MODEL`, `SUMMARY_DETAILED_LLM_MODEL`, `NOTES_LLM_MODEL`, `FLASHCARDS_LLM_MODEL`, `QUIZ_LLM_MODEL`, `LLM_TEMPERATURE` nor the `*_ARTIFACT_GENERATOR_VERSION` overrides. The runtime secret `media-summarizer-runtime-<env>` holds credentials only: the model is not a secret and is set in code, next to its price. `OPENAI_MODEL`, the only one of these keys it still held, was removed from dev and prod on 2026-10-10. The `providers.llm` item of `pricing_config` is descriptive (nothing reads it); neither `pricing_config-dev` nor `pricing_config-prod` stored a `providers` row on 2026-10-10. No data migration: entries generated before keep their own `generator_version`, which names their model.

**For the chat tasks (task-431).** Every chat LLM call builds its request from `llm_config.response_parameters()` and records its usage through `llm_pricing.estimate_llm_cost_eur`, from the first delivery.

**The endpoint (task-613, owner decision of 2026-11-06).** Every LLM call goes to the Responses API, `POST /v1/responses` (`LLM_API_URL`); there is no other path. Each request carries `model`, `reasoning: {effort}`, `store: false` and, except the full-text translation, `max_output_tokens`, all from `llm_config.response_parameters()`. The messages go as they are into `input`, a Structured Outputs schema into `text.format` (`{"type": "json_schema", "name", "strict", "schema"}`, from each generator's `text_format()`), and no `previous_response_id` is sent: the chat rebuilds its history from DynamoDB. Tools are accepted at any reasoning effort on this endpoint (the chat's web search, task-614).

**The common LLM layer (task-460).** Every LLM call of the repository on the `llm_config` model goes through `media_summarizer/core/services/llm_client.py`; the artifact worker holds no LLM code of its own any more. A caller passes a list of messages with their roles (`system`/`developer`, `user`, `assistant`), an optional Structured Outputs `text_format` and an optional `prompt_cache_key` — never a model or an output ceiling, which come from `response_parameters()` for everyone, the chat included (`LLM_MAX_OUTPUT_TOKENS`, owner decision of 2026-10-10). Two modes:

- `complete(...)` — buffered, the default. Every artifact type, the review blurb and the re-translation use it with a single `user` message. Returns `LlmResult(content, usage, status, incomplete_reason)`; the text is read from the `output_text` parts of the response's `message` items.
- `stream(..., on_delta=...)` — taken only by the chat. Sends `stream: true`, reads the provider's typed SSE events line by line, awaits `on_delta(text)` for each `response.output_text.delta` (returning `False` closes the connection and stops the provider: the stop path of Decision point 6), and reads the status, `incomplete_details` and `usage` off the terminal `response.completed` or `response.incomplete` event; `response.failed` and `error` events are classified by `llm_failure`. A failure **before** the first delta raises what `complete` raises (`LlmProviderRefusedError`, an `aiohttp` error), which the chat may retry within its own bounds; **after** it, `LlmStreamInterruptedError` carries the delivered text, an estimated usage and the failure axes of `llm_failure`. No total timeout in this mode: `LLM_TIMEOUT_SECONDS` bounds the silence between two reads. The response's `status` and `incomplete_details.reason` come back in both modes (`incomplete` on `max_output_tokens` = cut by the output ceiling, `LlmResult.output_limit_reached`).

When a stream ends without its usage chunk (stopped or cut), `estimate_usage` fills it from the bytes sent and the text received, through `llm_corpus.estimate_tokens`, and marks it `usage_estimated: true` on `ArtifactLlmUsage` so the observed cost is never written as zeros; the field is absent from a normal call's usage. `record_observed_cost(user_id, usage, idempotency_token=...)` stores the cost for the period, keyed by the unit of work (`artifact_cost:<artifact_id>` for artifacts).

The corpus the chat reads is built by the same `llm_corpus` functions as the artifacts' — `download_transcripts`, `corpus_byte_length`, `build_corpus_block`, `PROMPT_PREAMBLE` and the instruction fragments — and the chat puts its instructions, history and question **after** the corpus, which keeps the corpus a stable cached prefix.

**The chat worker (task-463).** `media_summarizer/workers/chat_worker.py`, Lambda `media-summarizer-worker-chat` (`local.workers.chat`, handler `chat_handler`, shared worker image, 512 MB, timeout 600 s, its own `maximum_concurrency = 10`), consuming `chat-queue` (visibility 660 s = timeout + 60 s, `maxReceiveCount = 3`, retention 1 day, DLQ `chat-dlq`). Independent of the artifact worker (Decision point 2 of task-430): it calls the provider through `llm_client.stream` and builds its request with `chat_prompt.build_messages` — the same module and budget rule the API accepted the turn with — so the model, reasoning and output ceiling are `llm_config`'s (`gpt-6-luna`).

- **Message**: `{user_id, conversation_id, turn_id, turn_index, attempt_id}`, sent by the API right after it admitted the turn on the beta budget and accepted it (`chat_service.send_turn`, task-470, task-549); everything else is re-read from the `chat` table. A failed send seals the turn `failed` / `dispatch_failed` and releases its budget.
- **Idempotence**: `chat_db.claim_attempt` under a 30-second lease (`CHAT_LEASE_SECONDS`), renewed every 10 s by a heartbeat for the whole generation (the model's reasoning before its first token and the waits between retries included); a duplicate delivery or an attempt already ended is acknowledged without a provider call. Each provider call is a try of the turn's budget operation: settled on its usage when text was shown, released otherwise (`docs/BETA_BUDGET_CONTROL.md` §7).
- **Stream**: deltas are flushed as numbered fragments (TTL one day) at most every 200 ms, each write fenced on the attempt still being `generating`; a refused write or renewal means the turn was sealed by someone else (a stop, or a reader that found it lost), and the worker stops. The stop request is re-read every second; a stop closes the provider stream and seals the partial answer `interrupted` / `cancelled`.
- **Endings**: `completed`; `incomplete` on `max_output_tokens` → `interrupted` / `output_limit` with its text, or `failed` / `output_limit` with none (no automatic retry); a provider failure after text → `interrupted` / `provider_error` with the partial text; a failure before any text → two short retries when transient, none when permanent per `llm_failure`, then `failed`; each wait is `max(1 s or 3 s, Retry-After)` plus up to 0.5 s of jitter, and a `Retry-After` above 10 s (`MAX_RETRY_WAIT_SECONDS`) fails the turn at once (see **LLM rate policy** below). Every seal goes through `chat_db.seal_turn`, which commits the final text and state before anything announces the end. A turn sealed `failed` with no visible text is not charged: its budget attempt is released (task-549).
- **Recovery policy**: **no automatic recovery** (owner amendment of 2026-10-11 under Decision point 4 of task-430, task-470). A lost turn is sealed and the user asks again with the app's retry button. Lost means `queued` for more than 300 s, or `generating` with a lease expired more than 15 s ago (`core/models/chat.is_attempt_lost`). It is sealed `failed` / `generation_lost` with its budget released when no text was visible, `interrupted` / `provider_error` with its fragments' text otherwise. The seal is made by whoever reads the turn next: the app's read of the conversation, the next send on the account, or the worker itself. A message delivered after its attempt is already lost is sealed, not answered late. A redelivery after a crash finds the attempt `generating`: the claim is refused, the turn is sealed once its lease is past its grace, and the generation is never relaunched. The queue's visibility only has to exceed the timeout.
- **Usage and cost**: `llm_usage` on the turn (estimated and marked `usage_estimated` when a stream ended without its usage chunk), the observed cost recorded under `chat_cost:<turn_id>:<attempt_id>`. Failures emit `llm.generation_failed` with `worker="chat"`, and `chat` is in `llm_worker_keys` (`llm_alerts.tf`), so provider refusals on this path raise the same alarms as the artifacts'.
- **Known gap**: the snapshot does not carry the authors' descriptions (they would weigh on every conversation write), so the chat corpus omits the description block an artifact includes; the corpus prefix then differs from the artifacts' for a source that has one, and only the cache sharing suffers.

**LLM rate policy (task-459 Decision, 2026-10-11; task-466).** The chat and every artifact draw on the same OpenAI organization limit for `gpt-6-luna`, and **nothing in the repository counts tokens per minute across them during the beta**: no shared counter, no reservation before a call, no `LLM_TPM_LIMIT`, no priority class, and `LLM_MAX_OUTPUT_TOKENS = 32 000` stays the one output ceiling for every call. What bounds the load is the existing concurrency (the chat worker's `maximum_concurrency = 10`, the artifact worker's own) and a reactive 429.

- **Why it is enough.** The account is on OpenAI's **Build** tier (2 000 000 TPM, 5 000 RPM for `gpt-6-luna`, read by the owner on 2026-10-10), and moves to **Launch** (10 000 000 TPM) by itself as cumulative top-ups reach 100 $. The worst case of the benchmark — 20 simultaneous calls on folders at the corpus ceiling — reaches 152 % of the Build TPM, a load a dozen beta testers do not produce. Growth that would raise the load also raises the tier: at Launch the same worst case is about 30 % of the TPM. A peak that still happens becomes a wait or an uncharged failure, never lost data.
- **On a 429, the chat** (`workers/chat_worker.py`): the refusal carries `Retry-After` in seconds when the header is present and readable — a number of seconds or an HTTP date (`LlmProviderRefusedError.retry_after_seconds`, parsed by `llm_failure.parse_retry_after`; the classification is unchanged). Before any text, each of the at most two retries waits `max(backoff, Retry-After)` plus random jitter, `Retry-After` being a **minimum**: a refused call counts against the limit too, so retrying earlier deepens the throttle. A `Retry-After` above `MAX_RETRY_WAIT_SECONDS` (10 s, what an interactive turn can hold) is not waited out: the turn is sealed `failed` with `error_code = provider_refused_rate_limit` and its budget released, with no further call. Retries are logged as `chat.provider_retry` (with `retry_after_seconds` and `wait_seconds`), abandoned waits as `chat.provider_retry_abandoned`.
- **On a 429, the artifacts** (and the re-translation): unchanged. The artifact worker fails the entry and re-raises the `TRANSIENT` failure, which the Lambda handler reports in `batchItemFailures` ([how a failed message is retried](#cross-cutting-how-a-failed-message-is-retried-task-573)); the redelivery's claim declines the already-failed entry before any LLM call, so nothing is generated or billed twice.
- **The signal.** The `llm-provider-refused` alarm (`infrastructure/terraform/modules/platform/llm_alerts.tf`, threshold 0) fires on any `llm.generation_failed` carrying a `refusal_reason`, `rate_limit` included, from the artifact, translation and chat workers. No other alarm is added.
- **When to reopen** (Decision point 5): the alarm fires on `rate_limit` outside an incident, the corpus ceiling rises, or the app opens to the public while the account is still on Build. The documented options are then a shared token bucket in DynamoDB (M2, with a bucket rather than fixed windows) and M5, in `docs/research/task-459-llm-token-rate-control/README.md`.

**Queue**: `artifact-generator-queue` (single queue for all 5 kinds, `visibility_timeout_seconds=1800`, `maxReceiveCount=3`, DLQ: `artifact-generator-dlq`)

**Producer**: `artifact_service.get_artifact_queue()` returns `artifact-generator-queue` for all `MediaArtifactType` values. Messages include `artifact_type` in the body to route to the correct generator.

### Benchmark / decision READMEs

| Task | Topic | Path |
|---|---|---|
| task-90 | Document parsing provider selection (LlamaParse → Unstructured) | `docs/research/task-90-document-parser-benchmark/README.md` |
| task-158 | Deepgram explicit mode routing | (no research README — direct implementation) |
| task-175 | JobStatus vocabulary refactor (drop `RSS_RESOLVING` / `DOWNLOADING`, introduce `EXTRACTING`, drop progress percentage) | `backlog/tasks/task-175 - ...md` |
| task-184 | LlamaParse fallback test seam — replace Lambda env-var toggle with per-request filename sentinel | `backlog/tasks/task-184 - ...md` |
| task-185 | TikTok IP-block fallback test seam — sentinel URL + migration to Apify TikTok transcript actor | `backlog/tasks/task-185 - ...md` |
| task-189 | Transcript translation provider selection (GPT-5-nano, 11 V1 languages, no chunking; model replaced by `gpt-6-luna` on 2026-10-27, task-556) | `docs/research/task-189-transcript-translation-benchmark/README.md` |
| task-190 | Reading-language user preference (foundation for translation target language) | `backlog/tasks/task-190 - ...md` |
| task-192 | Common source-agnostic transcript detect+translate step + mobile "Translated from XX" badge | `backlog/tasks/task-192 - ...md` |
| task-200 | Async transcript translation worker for /raw-content cache miss (removes synchronous LLM from API Gateway path) | `backlog/tasks/task-200 - ...md` |

### Domain models

| Model | Path |
|---|---|
| `JobStatus` enum | `media_summarizer/core/models/processing_job.py` |
| `SourcePlatform` enum | `media_summarizer/core/media_ingestion/domain.py` |
| `MediaFamily` enum | `media_summarizer/core/media_ingestion/domain.py` |
| `MediaType` enum (incl. `IMAGE_POST`) | `media_summarizer/core/media_ingestion/domain.py` |
| `ClassifiedUrl` | `media_summarizer/core/media_ingestion/domain.py` |
| `DocumentFormat` | `media_summarizer/core/ports/document_parser.py` |
| `ParseErrorCode` | `media_summarizer/core/ports/document_parser.py` |
| `PodcastResolverErrorCode` | `media_summarizer/core/media_ingestion/adapters/podcast_resolver_foundation.py` |
