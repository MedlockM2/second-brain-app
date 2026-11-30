/**
 * Label and colours of a media type.
 *
 * One mapping for every surface that shows a media row — the inbox vignette, the
 * media detail page, the Sources tab of a folder. The glyph lives in
 * `packages/core` (`mediaTypeIconName`), the one table both apps read since
 * task-646; the label and the colours stay here because they need the app's
 * catalogue and palette. The label is what the media page writes beside its
 * fallback glyph, which is decorative (task-410 §2.3); the badge's colours joined
 * when the unsorted-review card started drawing the same pill, and the fallback's
 * when a vignette without a picture started wearing them (task-646).
 */

import { t } from "../i18n";
import type { MediaType } from "@media-summarizer/core/types/media";
import { mediaTypeBadgeTone } from "@media-summarizer/core/media/mediaDisplay";
import type { ThemeColors } from "../constants/theme";

/** The type written out, in the badge's capitals: "PODCAST", "ARTICLE", … */
export function getMediaTypeLabel(type: MediaType): string {
  switch (type) {
    case "podcast_episode":
      return t("mediaType.podcast");
    case "article":
      return t("mediaType.article");
    case "youtube_video":
      return t("mediaType.video");
    case "short_video":
      return t("mediaType.short");
    case "image_post":
      return t("mediaType.imagePost");
    case "audio_file":
    case "audio":
      return t("mediaType.audio");
    case "shared_text":
      return t("mediaType.text");
    case "document":
      return t("mediaType.document");
    default:
      return t("mediaType.link");
  }
}

/**
 * The fill of the media-type badge and the ink that goes on it.
 *
 * The two travel together because they cannot be chosen independently: the
 * amber fill needs `onPrimary` over it (`textMain` measures 1.5:1 on the dark
 * amber and 8.9:1 on the light one, so a single ink cannot serve both modes),
 * while every other fill keeps `textMain`, which stays legible on both palettes
 * (7.8:1 at worst, `audioContainer` at night).
 *
 * Takes the palette as an argument rather than importing it: a plain function
 * cannot call `useThemeColors`, and its caller already holds the palette.
 *
 * Shared by the Search and Library vignette and the unsorted-review card, so the
 * one media shows the same pill on both.
 */
export function getMediaTypeBadgeTones(
  type: MediaType,
  Colors: ThemeColors,
): { fill: string; ink: string } {
  switch (mediaTypeBadgeTone(type)) {
    case "primary":
      return { fill: Colors.primary, ink: Colors.onPrimary };
    case "video":
      return { fill: Colors.errorContainer, ink: Colors.textMain };
    // A short is its own family, not a shade of the video red (task-435): the
    // blue-grey of the palette's ink family, same Lab lightness and chroma as
    // `errorContainer` but 242° away in hue, and six times less chromatic than
    // the podcast amber. `textMain` on it: 10.52:1 light, 7.86:1 dark.
    case "short":
      return { fill: Colors.shortVideoContainer, ink: Colors.textMain };
    // Every family that has one gets its own hue, on the short's recipe (see
    // `audioContainer` in the theme): green for what is listened to without a
    // picture, orchid for a photo post, sea-green for an article.
    case "audio":
      return { fill: Colors.audioContainer, ink: Colors.textMain };
    case "imagePost":
      return { fill: Colors.imagePostContainer, ink: Colors.textMain };
    case "article":
      return { fill: Colors.articleContainer, ink: Colors.textMain };
    default:
      return { fill: Colors.surfaceContainerHigh, ink: Colors.textMain };
  }
}

/**
 * The colours of a media's fallback — what stands in for its picture — and of
 * its glyph (task-646, direction A of `mobile-design-mockups/vignette_sans_image/`).
 *
 * The fill is the badge's, so the vignette and the pill beside it read as one
 * family. The glyph is drawn solid in the family's ink: its other-mode tint for
 * the tinted families (`audioGlyph` on `audioContainer`…), the badge's own pair
 * for the podcast, and `textSubtle` on the neutral surface for text, documents
 * and links. The contrast of every pair is listed in `theme.ts`.
 */
export function getMediaTypeFallbackTones(
  type: MediaType | string | null | undefined,
  Colors: ThemeColors,
): { fill: string; ink: string } {
  switch (mediaTypeBadgeTone(type)) {
    case "primary":
      return { fill: Colors.primary, ink: Colors.onPrimary };
    case "video":
      return { fill: Colors.errorContainer, ink: Colors.videoGlyph };
    case "short":
      return { fill: Colors.shortVideoContainer, ink: Colors.shortVideoGlyph };
    case "audio":
      return { fill: Colors.audioContainer, ink: Colors.audioGlyph };
    case "imagePost":
      return { fill: Colors.imagePostContainer, ink: Colors.imagePostGlyph };
    case "article":
      return { fill: Colors.articleContainer, ink: Colors.articleGlyph };
    default:
      return { fill: Colors.surfaceContainerHigh, ink: Colors.textSubtle };
  }
}
