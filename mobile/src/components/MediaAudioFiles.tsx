/**
 * The players of a media's audio files, on its page (task-647): one for a
 * recorded note, an imported audio or a shared voice message, one per voice
 * message and in order for a shared conversation.
 *
 * Reduced to what the owner asked for: play and pause, a progress bar the reader
 * can drag, and the elapsed time over the total. No speed, no background play,
 * no transcript sync.
 *
 * Design (owner, 2026-11-30, no mockup): the counterpart of `AudioNoteRecorder`
 * in Amber Clarity. A `surfaceContainerLow` block with no line and no shadow; the
 * one amber fill is the play button (`primary`, `onPrimary` glyph), the action;
 * the bar is drawn in `primaryInk` on `surfaceContainerHigh`, because `primary`
 * is too pale on the block for a thin stroke; the clock is `small` in
 * `textSubtle`, tabular and left to right, like the recorder's timer. The green
 * of the AUDIO badge stays the badge's.
 *
 * Links expire: one is renewed before it is handed to the player when it is about
 * to, so a page left open for hours plays without an error.
 */

import { useCallback, useEffect, useRef, useState } from "react";
import {
  I18nManager,
  Pressable,
  StyleSheet,
  Text,
  View,
  type AccessibilityActionEvent,
  type GestureResponderEvent,
  type LayoutChangeEvent,
} from "react-native";
import { Ionicons } from "@expo/vector-icons";
import { setAudioModeAsync, useAudioPlayer, useAudioPlayerStatus } from "expo-audio";
import type { MediaFile, MediaFilesResponse } from "@media-summarizer/core/types/media";
import { formatPlaybackClock } from "@media-summarizer/core/media/playback";
import { BorderRadius, Spacing, TouchTarget, Typography, type Theme } from "../constants/theme";
import { useThemeColors, useThemedStyles } from "../contexts/ThemeContext";
import { t } from "../i18n";
import { fetchMediaFiles } from "../services/mediaFiles";

/** A link closer than this to its expiry is renewed rather than used. */
const LINK_RENEW_MARGIN_SECONDS = 300;
/** What the accessibility increment and decrement move the playback by. */
const ACCESSIBILITY_STEP_SECONDS = 10;

interface Links {
  files: MediaFile[];
  /** Epoch ms after which the links are renewed before use. */
  renewAt: number;
}

export function MediaAudioFiles({ mediaItemId }: { mediaItemId: string }): React.JSX.Element | null {
  const styles = useThemedStyles(makeStyles);
  const [links, setLinks] = useState<Links | null>(null);
  const [failed, setFailed] = useState(false);
  const linksRef = useRef<Links | null>(null);

  const adopt = useCallback((response: MediaFilesResponse): Links => {
    const next: Links = {
      files: response.files.filter((file) => file.kind === "audio"),
      renewAt: Date.now() + Math.max(0, response.expires_in_seconds - LINK_RENEW_MARGIN_SECONDS) * 1000,
    };
    linksRef.current = next;
    setLinks(next);
    setFailed(false);
    return next;
  }, []);

  useEffect(() => {
    let cancelled = false;
    fetchMediaFiles(mediaItemId).then(
      (response) => {
        if (!cancelled) adopt(response);
      },
      () => {
        if (!cancelled) setFailed(true);
      },
    );
    return () => {
      cancelled = true;
    };
  }, [mediaItemId, adopt]);

  const load = useCallback(async (): Promise<Links | null> => {
    try {
      return adopt(await fetchMediaFiles(mediaItemId));
    } catch {
      return null;
    }
  }, [adopt, mediaItemId]);

  /** A link still good to hand to the player: the current one, or a renewed one. */
  const freshUrl = useCallback(
    async (index: number): Promise<string | null> => {
      let current = linksRef.current;
      if (!current || Date.now() >= current.renewAt) current = await load();
      return current?.files[index]?.url ?? null;
    },
    [load],
  );

  if (!links) {
    return failed ? <Text style={styles.unavailable}>{t("media.fileUnavailable")}</Text> : null;
  }
  if (links.files.length === 0) return null;
  return (
    <View style={styles.list}>
      {links.files.map((file, index) => (
        <AudioFilePlayer
          key={`${index}:${file.file_name}`}
          initialUrl={file.url}
          index={index}
          label={links.files.length > 1 ? t("media.audio.voiceMessage", { index: index + 1 }) : null}
          freshUrl={freshUrl}
        />
      ))}
    </View>
  );
}

interface AudioFilePlayerProps {
  initialUrl: string;
  index: number;
  /** "Voice message 2" in a conversation; nothing for a single file. */
  label: string | null;
  freshUrl: (index: number) => Promise<string | null>;
}

function AudioFilePlayer({ initialUrl, index, label, freshUrl }: AudioFilePlayerProps): React.JSX.Element {
  const Colors = useThemeColors();
  const styles = useThemedStyles(makeStyles);
  const player = useAudioPlayer({ uri: initialUrl }, { updateInterval: 250 });
  const status = useAudioPlayerStatus(player);
  const sourceUrl = useRef(initialUrl);
  const [trackWidth, setTrackWidth] = useState(0);
  // Seconds under the finger while the bar is dragged: the bar follows the
  // finger, the player only seeks on release.
  const [scrub, setScrub] = useState<number | null>(null);

  const duration = status.duration > 0 ? status.duration : 0;
  const position = Math.min(scrub ?? status.currentTime, duration || Number.POSITIVE_INFINITY);
  const ratio = duration > 0 ? Math.min(1, Math.max(0, position / duration)) : 0;
  const clock = `${formatPlaybackClock(position)} / ${formatPlaybackClock(duration)}`;

  const toggle = useCallback(async () => {
    if (status.playing) {
      player.pause();
      return;
    }
    const url = await freshUrl(index);
    if (url && url !== sourceUrl.current) {
      // A renewed link: same file, so playback resumes where it was.
      const at = status.currentTime;
      player.replace({ uri: url });
      sourceUrl.current = url;
      if (at > 0) await player.seekTo(at);
    }
    if (status.didJustFinish || (duration > 0 && status.currentTime >= duration - 0.25)) {
      await player.seekTo(0);
    }
    // A voice message plays with the ringer switch off, as a video would.
    await setAudioModeAsync({ playsInSilentMode: true }).catch(() => {});
    player.play();
  }, [duration, freshUrl, index, player, status.currentTime, status.didJustFinish, status.playing]);

  const secondsAt = (event: GestureResponderEvent): number => {
    if (trackWidth <= 0 || duration <= 0) return 0;
    const share = Math.min(1, Math.max(0, event.nativeEvent.locationX / trackWidth));
    // The bar fills from the reading edge, the right one in Arabic.
    return (I18nManager.isRTL ? 1 - share : share) * duration;
  };

  const seek = (seconds: number) => {
    void player.seekTo(Math.min(duration, Math.max(0, seconds)));
  };

  const onAccessibilityAction = (event: AccessibilityActionEvent) => {
    const step = event.nativeEvent.actionName === "increment" ? ACCESSIBILITY_STEP_SECONDS : -ACCESSIBILITY_STEP_SECONDS;
    seek(status.currentTime + step);
  };

  return (
    <View style={styles.block}>
      <Pressable
        onPress={() => void toggle()}
        style={({ pressed }) => [styles.play, pressed && styles.playPressed]}
        accessibilityRole="button"
        accessibilityLabel={status.playing ? t("media.audio.pause") : t("media.audio.play")}
      >
        <Ionicons name={status.playing ? "pause" : "play"} size={24} color={Colors.onPrimary} />
      </Pressable>

      <View style={styles.body}>
        {label ? (
          <Text style={styles.label} numberOfLines={1}>
            {label}
          </Text>
        ) : null}
        <View
          style={styles.seekZone}
          onLayout={(event: LayoutChangeEvent) => setTrackWidth(event.nativeEvent.layout.width)}
          onStartShouldSetResponder={() => duration > 0}
          onMoveShouldSetResponder={() => duration > 0}
          onResponderGrant={(event) => setScrub(secondsAt(event))}
          onResponderMove={(event) => setScrub(secondsAt(event))}
          onResponderRelease={(event) => {
            const target = secondsAt(event);
            setScrub(null);
            seek(target);
          }}
          onResponderTerminate={() => setScrub(null)}
          accessible
          accessibilityRole="adjustable"
          accessibilityLabel={label ? `${label}, ${t("media.audio.position")}` : t("media.audio.position")}
          accessibilityValue={{ text: clock }}
          accessibilityActions={[{ name: "increment" }, { name: "decrement" }]}
          onAccessibilityAction={onAccessibilityAction}
        >
          {/* Children never take the touch, so `locationX` is measured on the zone. */}
          <View style={styles.track} pointerEvents="none">
            <View style={[styles.fill, { width: `${ratio * 100}%` }]} />
            <View style={[styles.thumb, { start: `${ratio * 100}%` }]} />
          </View>
        </View>
        <Text style={styles.clock}>{clock}</Text>
      </View>
    </View>
  );
}

const TRACK_HEIGHT = Spacing.xs;
const THUMB_SIZE = Spacing.md;

const makeStyles = ({ colors: Colors }: Theme) =>
  StyleSheet.create({
    list: { gap: Spacing.sm, marginBottom: Spacing.md },
    block: {
      flexDirection: "row",
      alignItems: "center",
      gap: Spacing.md,
      padding: Spacing.md,
      borderRadius: BorderRadius.lg,
      backgroundColor: Colors.surfaceContainerLow,
    },
    play: {
      width: TouchTarget.minimum,
      height: TouchTarget.minimum,
      borderRadius: BorderRadius.full,
      backgroundColor: Colors.primary,
      alignItems: "center",
      justifyContent: "center",
    },
    playPressed: { opacity: 0.8 },
    body: { flex: 1 },
    label: { ...Typography.label, color: Colors.textMain },
    // The finger's target is the full minimum height; the drawn track is thin.
    seekZone: { minHeight: TouchTarget.minimum, justifyContent: "center" },
    track: {
      height: TRACK_HEIGHT,
      borderRadius: BorderRadius.full,
      backgroundColor: Colors.surfaceContainerHigh,
    },
    fill: {
      height: "100%",
      borderRadius: BorderRadius.full,
      backgroundColor: Colors.primaryInk,
    },
    thumb: {
      position: "absolute",
      top: (TRACK_HEIGHT - THUMB_SIZE) / 2,
      width: THUMB_SIZE,
      height: THUMB_SIZE,
      marginStart: -THUMB_SIZE / 2,
      borderRadius: BorderRadius.full,
      backgroundColor: Colors.primaryInk,
    },
    clock: {
      ...Typography.small,
      color: Colors.textSubtle,
      fontVariant: ["tabular-nums"],
      writingDirection: "ltr",
    },
    unavailable: { ...Typography.small, color: Colors.textSubtle, marginBottom: Spacing.md },
  });
