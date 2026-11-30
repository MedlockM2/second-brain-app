/**
 * The files a user sent with a save, and how the app opens them (task-647).
 *
 * The owner's decision, without a benchmark ("restons pragmatiques"): no viewer
 * of our own. A document, a text or an image goes to the system's — QuickLook on
 * iOS, a sheet over the app; the app of the phone that reads it on Android, which
 * the owner accepts the reader leaves the app for. Both need a local copy, so the
 * file is downloaded to the app's cache first. An audio is played in the app by
 * `MediaAudioFiles`.
 *
 * Links come from `GET /api/media/{id}/file` and expire (`expires_in_seconds`):
 * each opening asks the route again, so a page left open for hours never hands a
 * dead link to the download.
 */

import { Platform } from "react-native";
import { Directory, File, Paths } from "expo-file-system";
import type { MediaFile, MediaFilesResponse } from "@media-summarizer/core/types/media";
import { apiRequest } from "./apiClient";
import { openFileAsync, previewFileAsync } from "../../modules/file-viewer";

/**
 * How an opening ended, for the sentence the page shows. Never a technical
 * cause: `unavailable` covers an expired link that could not be renewed, a
 * failed download and a missing viewer alike.
 */
export type OpenMediaFileOutcome = "opened" | "noApp" | "unavailable";

/** GET /api/media/{mediaItemId}/file */
export function fetchMediaFiles(mediaItemId: string): Promise<MediaFilesResponse> {
  return apiRequest<MediaFilesResponse>(
    `/api/media/${encodeURIComponent(mediaItemId)}/file`,
    { method: "GET" },
  );
}

/** The name a cached copy is written under: the original one, minus anything that is a path. */
function cacheName(fileName: string): string {
  const base = fileName.split(/[\\/]/).pop()?.trim() ?? "";
  return base && base !== "." && base !== ".." ? base : "file";
}

/**
 * A local copy of the file, downloaded once per save and name.
 *
 * The bytes behind a save never change, so a copy already in the cache is
 * reused; the system may empty the cache at any time, which only costs a new
 * download.
 */
async function localCopy(mediaItemId: string, file: MediaFile): Promise<File> {
  const directory = new Directory(Paths.cache, "media-files", mediaItemId);
  directory.create({ intermediates: true, idempotent: true });
  const target = new File(directory, cacheName(file.file_name));
  if (target.exists && target.size > 0) return target;
  return File.downloadFileAsync(file.url, target, { idempotent: true });
}

/**
 * Opens the first file of a save with the system's viewer. Resolves once the
 * viewer is up (Android) or closed again (iOS); never rejects.
 */
export async function openMediaFile(mediaItemId: string): Promise<OpenMediaFileOutcome> {
  try {
    const { files } = await fetchMediaFiles(mediaItemId);
    const file = files[0];
    if (!file) return "unavailable";
    const copy = await localCopy(mediaItemId, file);
    if (Platform.OS === "ios") {
      await previewFileAsync(copy.uri);
      return "opened";
    }
    if (Platform.OS === "android") {
      return await openFileAsync(copy.contentUri, file.content_type);
    }
    return "unavailable";
  } catch {
    return "unavailable";
  }
}
