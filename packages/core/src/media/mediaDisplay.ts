import type { TranslationKey } from "../i18n/runtime";
import type { MediaType } from "../types/media";

/**
 * How a media row is drawn, as data: the glyph of its type, the label of its
 * type, and the marker of its library status.
 *
 * The same switches as `mobile/src/lib/mediaTypeDisplay.ts` and
 * `mobile/src/lib/mediaStatusMarker.ts`, without their platform pieces: the icon
 * is an Ionicons *name* (each app draws it its own way) and the label a
 * catalogue *key*. The glyph table is the only one: the web app reads it since
 * task-476, the mobile app since task-646.
 */

/**
 * The Ionicons names a media type can be drawn with, as literals: each app's
 * type check then proves the glyph exists in what it draws with — the mobile
 * `Ionicons.glyphMap`, the web's generated `ICON_PATHS` — instead of a missing
 * one falling back to another glyph without a word (task-646).
 */
export type MediaTypeGlyph =
  | "headset"
  | "newspaper"
  | "play-circle"
  | "images"
  | "mic"
  | "reader"
  | "document-attach"
  | "link";

/**
 * Ionicons name of the glyph of a media type, drawn solid on its badge's fill
 * when the media has no picture (task-646). A microphone for an audio, which is
 * most often a voice note, not musical notes; a newspaper for an article; a page
 * of text for a shared text, not the "Aa" of a formatting tool.
 */
export function mediaTypeIconName(type: MediaType | string | null | undefined): MediaTypeGlyph {
  switch (type) {
    case "podcast_episode":
      return "headset";
    case "article":
      return "newspaper";
    case "youtube_video":
    case "short_video":
      return "play-circle";
    // A publication made of pictures, so the stacked-photos glyph rather than
    // the single-frame one: a carousel is the common case (task-385).
    case "image_post":
      return "images";
    case "audio_file":
    case "audio":
      return "mic";
    case "shared_text":
      return "reader";
    case "document":
      return "document-attach";
    default:
      return "link";
  }
}

/** Catalogue key of the type written out, in the badge's capitals: "PODCAST", "ARTICLE", … */
export function mediaTypeLabelKey(type: MediaType | string | null | undefined): TranslationKey {
  switch (type) {
    case "podcast_episode":
      return "mediaType.podcast";
    case "article":
      return "mediaType.article";
    case "youtube_video":
      return "mediaType.video";
    case "short_video":
      return "mediaType.short";
    case "image_post":
      return "mediaType.imagePost";
    case "audio_file":
    case "audio":
      return "mediaType.audio";
    case "shared_text":
      return "mediaType.text";
    case "document":
      return "mediaType.document";
    default:
      return "mediaType.link";
  }
}

/**
 * Catalogue key of the one line a media page shows while its text is being
 * prepared, worded after what the media *is*.
 *
 * Only a source with sound is transcribed, so only an audio or a video says so;
 * everything that is read — an article, a document, a photo post, a note, a
 * type not resolved yet — has its content extracted. The type is what decides,
 * never the job's stage: the API reports `extracting` for an article too, which
 * is how a web page once announced "Extracting audio content…" (TestFlight
 * feedback AM6k6fv3QCFz8rAOZnqS9KM). Nor the platform: a YouTube link and an
 * audio file reached by a direct URL are told apart by their type alone.
 */
export function mediaProcessingLabelKey(type: MediaType | string | null | undefined): TranslationKey {
  switch (type) {
    case "podcast_episode":
    case "audio_file":
    case "audio":
      return "media.processing.audio";
    case "youtube_video":
    case "short_video":
      return "media.processing.video";
    default:
      return "media.processing.extracting";
  }
}

export type MediaStatusMarker = "failed" | "processing" | null;

/**
 * Which marker a vignette shows for the lifecycle of its library entry, or
 * neither: `failed` earns the failure badge, `pending` and `processing` the
 * processing state, `ready` and an absent value nothing.
 */
export function mediaStatusMarker(status?: string | null): MediaStatusMarker {
  if (status === "failed") return "failed";
  if (status === "pending" || status === "processing") return "processing";
  return null;
}

/**
 * The colour family of a media type's badge, named by role so each app maps it
 * onto its own palette: the mobile `getMediaTypeBadgeTones` (theme colours, and
 * why each family has its hue) and the web `.badge.tone-*` classes. One mapping,
 * so a media shows the same pill on every surface of both apps.
 *
 * Text, documents and links keep the neutral tonal surface: they are the
 * catch-all, and a tint of their own would leave no type looking ordinary.
 */
export type MediaTypeBadgeTone = "primary" | "video" | "short" | "audio" | "imagePost" | "article" | "neutral";

export function mediaTypeBadgeTone(type: MediaType | string | null | undefined): MediaTypeBadgeTone {
  switch (type) {
    case "podcast_episode":
      return "primary";
    case "youtube_video":
      return "video";
    case "short_video":
      return "short";
    case "audio_file":
    case "audio":
      return "audio";
    case "image_post":
      return "imagePost";
    case "article":
      return "article";
    default:
      return "neutral";
  }
}
