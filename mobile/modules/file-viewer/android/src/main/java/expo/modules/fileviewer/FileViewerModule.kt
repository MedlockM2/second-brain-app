package expo.modules.fileviewer

import android.content.ActivityNotFoundException
import android.content.Intent
import android.net.Uri
import expo.modules.kotlin.exception.Exceptions
import expo.modules.kotlin.functions.Queues
import expo.modules.kotlin.modules.Module
import expo.modules.kotlin.modules.ModuleDefinition

/** Resolved, not rejected: the user can act on it, and it needs its own sentence. */
private const val OUTCOME_OPENED = "opened"
private const val OUTCOME_NO_APP = "noApp"

/**
 * Hands a downloaded file to the app of the phone that reads it (task-647): the
 * owner accepts that the reader leaves the app, rather than an in-house viewer.
 *
 * The file is passed as a `content://` URI — the one `expo-file-system` exposes
 * through its own FileProvider for a file in the app's cache — with a
 * *temporary* read grant: the receiving app may read this one file for as long
 * as its activity lives, and nothing else of ours.
 */
class FileViewerModule : Module() {
  override fun definition() = ModuleDefinition {
    Name("FileViewer")

    AsyncFunction("openAsync") { contentUri: String, mimeType: String ->
      val activity = appContext.currentActivity ?: throw Exceptions.MissingActivity()
      val intent = Intent(Intent.ACTION_VIEW).apply {
        setDataAndType(Uri.parse(contentUri), mimeType)
        addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
      }
      try {
        activity.startActivity(intent)
        OUTCOME_OPENED
      } catch (_: ActivityNotFoundException) {
        OUTCOME_NO_APP
      }
    }.runOnQueue(Queues.MAIN)
  }
}
