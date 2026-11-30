import { requireOptionalNativeModule } from "expo";

/**
 * The system viewer for a file the user imported (task-647): QuickLook on iOS,
 * the app of the phone that reads it on Android. No in-house viewer, by the
 * owner's decision.
 *
 * Optional, so a binary built before this module still loads the bundle; the
 * `fingerprint` runtime version keeps such a binary from receiving this code
 * over the air in the first place.
 */

/** `noApp`: no app on the phone handles this type. Resolved, so it gets its own sentence. */
export type OpenFileOutcome = "opened" | "noApp";

interface FileViewerNativeModule {
  /** iOS: presents QuickLook and resolves once the sheet is dismissed. */
  previewAsync?(fileUri: string): Promise<void>;
  /** Android: `ACTION_VIEW` with a temporary read grant on the content URI. */
  openAsync?(contentUri: string, mimeType: string): Promise<OpenFileOutcome>;
}

const nativeModule = requireOptionalNativeModule<FileViewerNativeModule>("FileViewer");

export function isFileViewerAvailable(): boolean {
  return nativeModule !== null;
}

/** iOS. `fileUri` is a local `file://` URI, for QuickLook previews local files only. */
export async function previewFileAsync(fileUri: string): Promise<void> {
  if (!nativeModule?.previewAsync) throw new Error("FileViewer requires a new iOS binary");
  await nativeModule.previewAsync(fileUri);
}

/** Android. `contentUri` is the file's `content://` URI, `mimeType` its exact type. */
export async function openFileAsync(contentUri: string, mimeType: string): Promise<OpenFileOutcome> {
  if (!nativeModule?.openAsync) throw new Error("FileViewer requires a new Android binary");
  return nativeModule.openAsync(contentUri, mimeType);
}
