/**
 * The clock of an audio player (task-647): `m:ss`, or `h:mm:ss` from one hour,
 * so the elapsed time and the total read alike on mobile and on the web.
 * Written left to right whatever the reading direction, like the recorder's
 * timer: a clock is not a sentence.
 */
export function formatPlaybackClock(seconds: number): string {
  const total = Number.isFinite(seconds) && seconds > 0 ? Math.floor(seconds) : 0;
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const secs = String(total % 60).padStart(2, "0");
  return hours > 0 ? `${hours}:${String(minutes).padStart(2, "0")}:${secs}` : `${minutes}:${secs}`;
}
