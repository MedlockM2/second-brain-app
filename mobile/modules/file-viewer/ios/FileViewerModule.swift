import ExpoModulesCore
import QuickLook

/// The system viewer for a file the user imported (task-647): QuickLook, a sheet
/// presented over the app, which the owner chose over an in-house viewer. The
/// JavaScript side downloads the file to the app's cache first, because
/// QuickLook only previews local files.
public class FileViewerModule: Module {
  /// Kept alive while the sheet is up: QLPreviewController holds its data source
  /// and delegate weakly.
  private var session: PreviewSession?

  public func definition() -> ModuleDefinition {
    Name("FileViewer")

    /// Presents the file and resolves once the reader has closed the sheet, so
    /// the caller knows it is back on its own screen.
    AsyncFunction("previewAsync") { (fileUri: String, promise: Promise) in
      guard let url = URL(string: fileUri), url.isFileURL else {
        promise.reject("ERR_FILE_VIEWER_URI", "previewAsync expects a local file:// URL")
        return
      }
      guard let presenter = self.topViewController() else {
        promise.reject("ERR_FILE_VIEWER_NO_SCREEN", "No view controller to present QuickLook from")
        return
      }
      let session = PreviewSession(item: url) { [weak self] in
        self?.session = nil
        promise.resolve(nil)
      }
      self.session = session
      let controller = QLPreviewController()
      controller.dataSource = session
      controller.delegate = session
      presenter.present(controller, animated: true)
    }.runOnQueue(.main)
  }

  private func topViewController() -> UIViewController? {
    guard var top = appContext?.utilities?.currentViewController() else {
      return nil
    }
    while let presented = top.presentedViewController {
      top = presented
    }
    return top
  }
}

/// One file, one sheet: the data source QuickLook reads and the delegate that
/// says when it was dismissed.
final class PreviewSession: NSObject, QLPreviewControllerDataSource, QLPreviewControllerDelegate {
  private let item: NSURL
  private let onDismiss: () -> Void

  init(item: URL, onDismiss: @escaping () -> Void) {
    self.item = item as NSURL
    self.onDismiss = onDismiss
  }

  func numberOfPreviewItems(in controller: QLPreviewController) -> Int {
    return 1
  }

  func previewController(_ controller: QLPreviewController, previewItemAt index: Int) -> QLPreviewItem {
    return item
  }

  func previewControllerDidDismiss(_ controller: QLPreviewController) {
    onDismiss()
  }
}
