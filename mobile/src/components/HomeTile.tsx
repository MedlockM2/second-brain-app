import React, { useRef } from "react";
import type { AnchorRect } from "./AnchoredContextMenu";
import type { RecentEngagement } from "@media-summarizer/core/types/engagements";
import { engagementDisplay } from "@media-summarizer/core/engagements/display";
import { useRecoverableImage } from "../hooks/useRecoverableImage";
import { View, Text, StyleSheet, Pressable } from "react-native";
import { Image } from "expo-image";
import { Ionicons } from "@expo/vector-icons";
import {
  Typography,
  Spacing,
  BorderRadius,
  type Theme,
} from "../constants/theme";
import { useThemeColors, useThemedStyles } from "../contexts/ThemeContext";
import type { MediaType } from "@media-summarizer/core/types/media";
import { getMediaTypeFallbackTones } from "../lib/mediaTypeDisplay";
import { mediaTypeIconName } from "@media-summarizer/core/media/mediaDisplay";
import { resolveMediaTitle } from "../lib/mediaTitle";
import { MediaFailureBadge, describeWithFailure } from "./MediaFailureBadge";
import {
  MediaProcessingSweep,
  describeWithProcessing,
} from "./MediaProcessingSweep";
import { mediaStatusMarker, type MediaStatusMarker } from "../lib/mediaStatusMarker";
import { t, tCount } from "../i18n";

/**
 * The tile of the Home screen's two horizontal rows (task-307).
 *
 * Recently added draws a parent cover, title and creator, with import markers.
 * Continue learning reuses the cover and adds the target's type badge, title,
 * parent subtitle and generation state. The row's item identity is the target.
 *
 * Its height is fixed (`TILE_HEIGHT`) rather than driven by its own text, so the
 * row it sits in is the same height whichever kinds of tile it holds — see the
 * constant's comment for what that was breaking on the Home screen.
 *
 * The cover is 16:9 and cropped with `contentFit="cover"`, the ratio validated
 * by the task-302 benchmark (§6.4): it matches the two highest-volume sources
 * (YouTube, `og:image`) and keeps every tile the same height. It is rendered
 * with `expo-image` for the three props §6.1-6.2 selected it for — a `cacheKey`
 * that survives the rotating signature of a re-hosted cover, a `recyclingKey` so
 * a recycled cell never shows the previous tile's picture, and an explicit
 * `memory-disk` policy.
 *
 * With no cover — or when loading one fails — the media-type glyph is drawn on
 * `surfaceContainerLow`. There is no third state: an empty grey rectangle is
 * the anti-pattern the benchmark names (§6.3).
 */

/**
 * Layout of the row, in one place because these three numbers are what decides
 * whether the next tile peeks at the right edge — which is the only thing
 * telling the user the row scrolls at all.
 *
 * 200 wide with a 16 px gutter puts the second tile's left edge at x=232. On the
 * narrowest phone this app targets (375 pt) that leaves ~143 pt of it visible,
 * and ~158 pt on a 390 pt screen: cut in both cases, never flush.
 */
export const TILE_WIDTH = 200;
/** 200 x 113 is 16:9 to within half a point. */
export const TILE_COVER_HEIGHT = 113;
export const TILE_GAP = Spacing.md;

/**
 * The text block under the cover is *reserved*, not measured — which is what
 * makes every tile the same height whatever it holds (task-332).
 *
 * A tile that sized itself to its content made the row size itself to whichever
 * tile happened to be tallest, and the gap the Home screen declares below a row
 * was then measured from that one tile. Two things make tiles disagree: a
 * folder tile always carries a subtitle (its item count) where a media tile
 * without a creator carries none, and a three-line title stands 40 dp taller than
 * a one-line one. So a row holding one media tile beside one folder tile left
 * a void under the media tile ~20 dp deeper than declared, and the next heading
 * read as pushed away. Reserving the worst case — three title lines plus one
 * subtitle line — makes the row's height independent of the kinds it holds, so
 * the gap between two Home blocks means what `inbox.tsx` says it means.
 *
 * Text stays top-aligned, so a short tile carries its slack at the bottom, where
 * it is the same on every tile of the row. The line heights are explicit for the
 * same reason the height is fixed: a height computed from tokens is only exact if
 * the text cannot pick its own leading. Android font padding may still spend a dp
 * or two past the box; nothing is clipped, and the tile's layout height is
 * constant either way, which is all the row's rhythm depends on.
 */
const TILE_TITLE_MAX_LINES = 3;
const TILE_TITLE_LINE_HEIGHT = 20;
const TILE_SUBTITLE_LINE_HEIGHT = 18;
export const TILE_HEIGHT =
  TILE_COVER_HEIGHT +
  Spacing.sm +
  TILE_TITLE_MAX_LINES * TILE_TITLE_LINE_HEIGHT +
  Spacing.xs +
  TILE_SUBTITLE_LINE_HEIGHT;

/** Up to four member covers, per the folder tile's mosaic. */
const MAX_MOSAIC_IMAGES = 4;

/**
 * What a tile can hold. Two shapes rather than one loose bag of optional fields:
 * a media item has a creator and one cover of its own where a folder has an
 * item count and borrows its members', and making that explicit is what keeps
 * the rendering branches honest.
 */
export type HomeTileItem = (
  | {
      kind: "media";
      id: string;
      title: string | null;
      /**
       * Set instead of `title` on a media nothing named, together with `savedAt`:
       * the tile reads them as "<label> — <save date>" through
       * `lib/mediaTitle.resolveMediaTitle` (task-400). Resolved here rather than
       * by the two builders that assemble these tiles, so the name follows a
       * language change on the next render like every other string on screen —
       * both rows are memoised on their payloads, which no locale change touches.
       */
      titleLabelKey: string | null;
      /** ISO 8601 save date of the media, half of the name above. */
      savedAt: string | null;
      creator: string | null;
      /** Already a fetchable URL: the API signs re-hosted covers on read. */
      imageUrl: string | null;
      /**
       * Stable identity of the picture, independent from the signature in the
       * URL. Callers holding an `updated_at` should fold it in so a replaced
       * cover invalidates; callers that do not (the engagement row) pass the id
       * alone rather than something that churns on every engagement.
       */
      cacheKey: string;
      mediaType: MediaType;
      /**
       * Lifecycle of the library entry, read through `mediaStatusMarker`: `failed`
       * earns a marker over the cover (task-381), `pending` and `processing` earn
       * the processing sweep (task-402), `ready` and an absent value earn neither.
       *
       * Optional, and set by "Recently added" alone. The engagement row that feeds
       * "Continue learning" carries no status on the wire — an item you have
       * already opened and read is not a failed import — so it leaves the field
       * alone rather than guessing a value for it.
       */
      status?: string | null;
      /**
       * Drawn for an import whose ingestion has not answered yet (task-568): it
       * looks like any vignette being processed, and opens the media page on the
       * submission's key, which waits there for the real media (task-603).
       */
      provisional?: boolean;
    }
  | {
      kind: "folder";
      id: string;
      name: string;
      itemCount: number;
      /** Up to four covers of its newest items. Possibly empty. */
      previewImages: string[];
    }) & { learning?: RecentEngagement };

interface HomeTileProps {
  item: HomeTileItem;
  onPress: (item: HomeTileItem) => void;
  onLongPress?: (item: HomeTileItem, anchor: AnchorRect) => void;
  /**
   * The refresh budget of `useProcessingRefresh` is spent and something on the row
   * is still on its way. The processing marker then stops moving without going
   * away (task-404 §7.4). Nothing else about the tile changes: this is not a
   * failure, and the tile says nothing it did not say a second earlier.
   */
  processingStalled?: boolean;
}

export function HomeTile({
  item,
  onPress,
  onLongPress,
  processingStalled = false,
}: HomeTileProps): React.JSX.Element {
  const rowRef = useRef<View>(null);
  const handleLongPress = () => {
    if (!onLongPress) return;
    rowRef.current?.measureInWindow((x, y, width, height) => onLongPress(item, { x, y, width, height }));
  };
  const styles = useThemedStyles(makeStyles);
  const Colors = useThemeColors();
  const learning = item.learning ? engagementDisplay(item.learning) : null;
  const badgeColors = learning?.tone === "notes" ? [Colors.artifactNotesTint, Colors.artifactNotesInk]
    : learning?.tone === "flashcards" ? [Colors.artifactFlashcardsTint, Colors.artifactFlashcardsInk]
    : learning?.tone === "quiz" ? [Colors.artifactQuizTint, Colors.artifactQuizInk]
    : learning?.tone === "discussion" ? [Colors.surfaceContainer, Colors.textMain]
    : [Colors.artifactSummaryTint, Colors.artifactSummaryInk];

  return (
    <Pressable
      ref={rowRef}
      onLongPress={onLongPress ? handleLongPress : undefined}
      accessibilityHint={onLongPress ? t("artifactActions.longPressHint") : undefined}
      accessibilityActions={onLongPress ? [{ name: "longpress", label: t("artifactActions.moreA11y") }] : undefined}
      onAccessibilityAction={handleLongPress}
      style={({ pressed }) => [styles.tile, pressed && styles.tilePressed]}
      onPress={() => onPress(item)}
      accessibilityLabel={learning?.accessibilityLabel ?? describeTile(item)}
      accessibilityRole="button"
    >
      <View>
        <TileCover item={item} processingStalled={processingStalled} />
        {learning && (
          <View style={styles.learningLabels} accessible={false}>
            <View style={[styles.learningBadge, { backgroundColor: badgeColors[0] }]}>
              <Ionicons name={learning.icon} size={14} color={badgeColors[1]} />
              <Text numberOfLines={1} style={[styles.learningLabel, { color: badgeColors[1] }]}>
                {learning.typeLabel}
              </Text>
            </View>
            {learning.stateLabel && (
              <Text numberOfLines={1} style={[styles.learningState, item.learning?.state === "failed" && { color: Colors.error }]}>
                {learning.stateLabel}
              </Text>
            )}
          </View>
        )}
      </View>
      <Text style={styles.title} numberOfLines={TILE_TITLE_MAX_LINES}>
        {learning?.title ?? tileTitle(item)}
      </Text>
      {(learning?.sourceTitle ?? tileSubtitle(item)) ? (
        <Text style={styles.subtitle} numberOfLines={1}>
          {learning?.sourceTitle ?? tileSubtitle(item)}
        </Text>
      ) : null}
    </Pressable>
  );
}

// --- Cover ---

function TileCover({
  item,
  processingStalled,
}: {
  item: HomeTileItem;
  processingStalled: boolean;
}): React.JSX.Element {
  const Colors = useThemeColors();
  const styles = useThemedStyles(makeStyles);
  const uri = item.kind === "media" ? item.imageUrl?.trim() ?? "" : "";
  const image = useRecoverableImage(uri, item.id, item);

  if (item.kind === "folder") {
    return <FolderMosaic item={item} />;
  }

  const showCover = image.showImage;
  const marker = tileStatusMarker(item);

  const fallback = getMediaTypeFallbackTones(item.mediaType, Colors);
  return (
    <View style={[styles.cover, showCover ? null : { backgroundColor: fallback.fill }]}>
      {showCover ? (
        <Image
          key={image.attempt}
          source={{ uri, cacheKey: item.cacheKey }}
          recyclingKey={item.id}
          cachePolicy="memory-disk"
          contentFit="cover"
          transition={150}
          priority="low"
          style={styles.coverImage}
          onError={image.onError}
          accessible={false}
        />
      ) : (
        <Ionicons
          name={mediaTypeIconName(item.mediaType)}
          size={32}
          color={fallback.ink}
        />
      )}

      {/* Over the cover rather than under the title: the tile has no meta row to
          put it in, and the two text lines below are already spoken for by the
          title and the creator. One branch per marker off a single value, so the
          badge and the sweep can never be drawn on the same cover. */}
      {marker === "failed" ? (
        <View style={styles.failureMarker} pointerEvents="none">
          <MediaFailureBadge />
        </View>
      ) : null}
      {marker === "processing" ? (
        <MediaProcessingSweep
          width={TILE_WIDTH}
          animated={!processingStalled}
        />
      ) : null}
    </View>
  );
}

/**
 * Which of the two status markers a tile shows, or neither.
 *
 * A folder has no import of its own, so it never carries a marker; for a media
 * the answer is `mediaStatusMarker`'s, shared with the library / search row so
 * both surfaces read one status the same way.
 */
function tileStatusMarker(item: HomeTileItem): MediaStatusMarker {
  if (item.kind === "folder") return null;
  return mediaStatusMarker(item.status);
}

/**
 * A folder has no cover of its own, so it borrows its members'.
 *
 * The layout is chosen by how many there are rather than by dropping them into a
 * fixed 2x2 grid: a grid with two pictures and two holes reintroduces the empty
 * rectangle §6.3 forbids. With none at all the tile falls back to the folder
 * glyph alone.
 */
function FolderMosaic({
  item,
}: {
  item: Extract<HomeTileItem, { kind: "folder" }>;
}): React.JSX.Element {
  const Colors = useThemeColors();
  const styles = useThemedStyles(makeStyles);
  const images = item.previewImages.filter(Boolean).slice(0, MAX_MOSAIC_IMAGES);

  if (images.length === 0) {
    // Just the folder. The name and the count are already the tile's two text
    // lines directly below, so putting them here too printed each of them twice
    // (owner call, 2026-08-21). Same silhouette as a media tile with no cover:
    // a tonal surface carrying a single glyph, never an empty grey rectangle.
    return (
      <View style={styles.cover}>
        <Ionicons name="folder" size={44} color={Colors.primary} />
      </View>
    );
  }

  const cell = (uri: string, index: number, style: object) => (
    <Image
      key={`${item.id}:${index}`}
      // A member cover is signed and its signature rotates, so the query string
      // is stripped: what identifies the picture is the object it points at. A
      // per-slot key would go stale the moment the folder's newest items
      // change, which is exactly when the mosaic must redraw.
      source={{ uri, cacheKey: stableImageIdentity(uri) }}
      recyclingKey={`${item.id}:${index}`}
      cachePolicy="memory-disk"
      contentFit="cover"
      transition={150}
      priority="low"
      style={style}
      accessible={false}
    />
  );

  if (images.length === 1) {
    return <View style={styles.cover}>{cell(images[0], 0, styles.coverImage)}</View>;
  }

  if (images.length === 2) {
    return (
      <View style={[styles.cover, styles.mosaicRow]}>
        {cell(images[0], 0, styles.mosaicHalf)}
        {cell(images[1], 1, styles.mosaicHalf)}
      </View>
    );
  }

  if (images.length === 3) {
    return (
      <View style={[styles.cover, styles.mosaicRow]}>
        {cell(images[0], 0, styles.mosaicHalf)}
        <View style={styles.mosaicColumn}>
          {cell(images[1], 1, styles.mosaicQuarter)}
          {cell(images[2], 2, styles.mosaicQuarter)}
        </View>
      </View>
    );
  }

  return (
    <View style={[styles.cover, styles.mosaicRow]}>
      <View style={styles.mosaicColumn}>
        {cell(images[0], 0, styles.mosaicQuarter)}
        {cell(images[1], 1, styles.mosaicQuarter)}
      </View>
      <View style={styles.mosaicColumn}>
        {cell(images[2], 2, styles.mosaicQuarter)}
        {cell(images[3], 3, styles.mosaicQuarter)}
      </View>
    </View>
  );
}

// --- Text ---

function tileTitle(item: HomeTileItem): string {
  if (item.kind === "folder") return item.name;
  return resolveMediaTitle({
    title: item.title,
    title_label_key: item.titleLabelKey,
    created_at: item.savedAt,
  });
}

/**
 * The one muted line under the title: the item count for a folder, the creator
 * for a media — and the processing state while there is one.
 *
 * The state takes that line rather than getting one of its own, which is the
 * whole reason the retained variant needs no badge: the line is empty for as long
 * as the creator is unresolved, which is most of the window this state lasts. It
 * takes it even when a creator *is* known, because the tile reserves exactly one
 * subtitle line and, for the few seconds it lasts, where the import stands is the
 * more useful of the two facts — the creator is not going anywhere and comes back
 * with the next refetch. Styled like any other subtitle, per the mockup.
 */
function tileSubtitle(item: HomeTileItem): string {
  if (item.kind === "folder") return formatItemCount(item.itemCount);
  if (tileStatusMarker(item) === "processing") {
    return t("mediaStatus.processingSubtitle");
  }
  return item.creator?.trim() ?? "";
}

function formatItemCount(count: number): string {
  return tCount("common.itemCount", count);
}

/**
 * A presigned cover carries its signature in the query string, so the full URL
 * changes on every read while the picture does not. The path is what identifies
 * the object; a third-party URL with no query is unaffected.
 */
function stableImageIdentity(uri: string): string {
  return uri.split("?")[0];
}

function describeTile(item: HomeTileItem): string {
  if (item.kind === "folder") {
    return t("home.tile.a11yFolder", {
      name: item.name,
      count: formatItemCount(item.itemCount),
    });
  }
  const creator = item.creator?.trim();
  const title = tileTitle(item);
  const label = creator
    ? t("home.tile.a11yByCreator", { title, creator })
    : title;
  // Still one label, and still one clause at most: the marker decides which
  // wrapper applies, the same way it decides what is drawn over the cover. The
  // sweep and the subtitle are both invisible to a screen reader — the sweep is
  // `accessible={false}` and this label replaces the tile's children — so this is
  // the only place the state is announced.
  const marker = tileStatusMarker(item);
  if (marker === "processing") return describeWithProcessing(label, true);
  return describeWithFailure(label, marker === "failed");
}

// --- Styles ---

const makeStyles = ({ colors: Colors }: Theme) =>
  StyleSheet.create({
    tile: {
      width: TILE_WIDTH,
      // Fixed, not minimum: the row's height must not depend on which kinds of tile
      // it happens to hold. Well past the 48 px touch floor, which the tile would
      // clear on its cover alone.
      height: TILE_HEIGHT,
    },
    learningLabels: {
      position: "absolute",
      bottom: Spacing.xs,
      start: Spacing.xs,
      end: Spacing.xs,
      gap: 3,
    },
    learningBadge: {
      flexDirection: "row",
      alignItems: "center",
      gap: 4,
      alignSelf: "flex-start",
      borderRadius: BorderRadius.sm,
      paddingHorizontal: Spacing.sm,
      paddingVertical: Spacing.xs,
      maxWidth: "100%",
    },
    learningLabel: { fontSize: 12, flexShrink: 1 },
    learningState: {
      alignSelf: "flex-start",
      backgroundColor: Colors.surface,
      color: Colors.textMain,
      paddingHorizontal: Spacing.xs,
      fontSize: 12,
    },
    tilePressed: {
      opacity: 0.7,
    },
    cover: {
      width: TILE_WIDTH,
      height: TILE_COVER_HEIGHT,
      borderRadius: BorderRadius.lg,
      backgroundColor: Colors.surfaceContainerLow,
      overflow: "hidden",
      alignItems: "center",
      justifyContent: "center",
    },
    coverImage: {
      width: "100%",
      height: "100%",
    },
    // Top-start, where nothing else on the cover lives, and inset by one step so the
    // pill's corner radius reads against the cover's own.
    failureMarker: {
      position: "absolute",
      top: Spacing.sm,
      start: Spacing.sm,
    },
    mosaicRow: {
      flexDirection: "row",
      gap: 2,
    },
    mosaicColumn: {
      flex: 1,
      gap: 2,
    },
    mosaicHalf: {
      flex: 1,
      height: "100%",
    },
    mosaicQuarter: {
      flex: 1,
      width: "100%",
    },
    title: {
      ...Typography.label,
      fontSize: 15,
      lineHeight: TILE_TITLE_LINE_HEIGHT,
      color: Colors.textMain,
      marginTop: Spacing.sm,
    },
    subtitle: {
      ...Typography.small,
      lineHeight: TILE_SUBTITLE_LINE_HEIGHT,
      color: Colors.textSubtle,
      marginTop: Spacing.xs,
    },
  });
