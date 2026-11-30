import { formatPlaybackClock } from "@media-summarizer/core/media/playback";
import type { MediaFile } from "@media-summarizer/core/types/media";
import { useRef, useState, type CSSProperties } from "react";
import { useI18n } from "../../i18n/I18nProvider";
import { Icon } from "../Icon";

/**
 * The players of a media's audio files (task-647): one for a recording, an
 * imported audio or a shared voice message, one per voice message and in order
 * for a shared conversation.
 *
 * Drawn with the app's tokens, never `<audio controls>`, whose controls ignore
 * the theme: the same block as the mobile `MediaAudioFiles` — amber play button,
 * a `primary-ink` bar on `surface-container-high`, the clock in `text-subtle`.
 *
 * A link that has expired fails to load; the player then asks for a renewed one
 * and resumes where it was, with no error shown.
 */
export function AudioFiles({
  files,
  failed,
  renew,
}: {
  files: MediaFile[] | null;
  failed: boolean;
  /** Renewed links, in the same order; `null` when they could not be had. */
  renew: () => Promise<MediaFile[] | null>;
}) {
  const { t } = useI18n();
  if (!files) return failed ? <p className="small subtle aplayers-unavailable">{t("media.fileUnavailable")}</p> : null;
  const audio = files.filter((file) => file.kind === "audio");
  if (audio.length === 0) return null;
  return (
    <div className="aplayers">
      {audio.map((file, index) => (
        <AudioPlayer
          key={`${index}:${file.file_name}`}
          initialUrl={file.url}
          label={audio.length > 1 ? t("media.audio.voiceMessage", { index: index + 1 }) : null}
          renew={async () => (await renew())?.filter((f) => f.kind === "audio")[index]?.url ?? null}
        />
      ))}
    </div>
  );
}

function AudioPlayer({
  initialUrl,
  label,
  renew,
}: {
  initialUrl: string;
  label: string | null;
  renew: () => Promise<string | null>;
}) {
  const { t } = useI18n();
  const audio = useRef<HTMLAudioElement>(null);
  const [src, setSrc] = useState(initialUrl);
  const [playing, setPlaying] = useState(false);
  const [current, setCurrent] = useState(0);
  const [duration, setDuration] = useState(0);
  // Where to resume once a renewed link has loaded, and whether one was already
  // asked for this link, so a file that is really gone does not loop.
  const resumeAt = useRef<number | null>(null);
  const renewing = useRef(false);

  const total = Number.isFinite(duration) && duration > 0 ? duration : 0;
  const clock = `${formatPlaybackClock(current)} / ${formatPlaybackClock(total)}`;
  const share = total > 0 ? Math.min(100, (current / total) * 100) : 0;

  const toggle = () => {
    const element = audio.current;
    if (!element) return;
    if (element.paused) void element.play().catch(() => {});
    else element.pause();
  };

  const onError = async () => {
    if (renewing.current) return;
    renewing.current = true;
    const url = await renew();
    if (!url) return;
    resumeAt.current = audio.current?.currentTime ?? current;
    setSrc(url);
  };

  return (
    <div className="aplayer">
      <audio
        ref={audio}
        src={src}
        preload="metadata"
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
        onEnded={() => setPlaying(false)}
        onTimeUpdate={(event) => setCurrent(event.currentTarget.currentTime)}
        onDurationChange={(event) => setDuration(event.currentTarget.duration)}
        onLoadedMetadata={(event) => {
          setDuration(event.currentTarget.duration);
          renewing.current = false;
          if (resumeAt.current !== null) {
            event.currentTarget.currentTime = resumeAt.current;
            resumeAt.current = null;
          }
        }}
        onError={() => void onError()}
      />
      <button
        type="button"
        className="aplayer-play"
        onClick={toggle}
        aria-label={playing ? t("media.audio.pause") : t("media.audio.play")}
      >
        <Icon name={playing ? "pause" : "play"} size={24} />
      </button>
      <div className="aplayer-body">
        {label && <div className="aplayer-label ell">{label}</div>}
        <input
          type="range"
          className="aplayer-seek"
          min={0}
          max={total || 0}
          step={0.1}
          value={Math.min(current, total)}
          disabled={total === 0}
          style={{ "--played": `${share}%` } as CSSProperties}
          aria-label={label ? `${label}, ${t("media.audio.position")}` : t("media.audio.position")}
          aria-valuetext={clock}
          onChange={(event) => {
            const seconds = Number(event.currentTarget.value);
            setCurrent(seconds);
            if (audio.current) audio.current.currentTime = seconds;
          }}
        />
        <div className="aplayer-clock">{clock}</div>
      </div>
    </div>
  );
}
