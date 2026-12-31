import Flutter
import UIKit
import QuickLook

@main
@objc class AppDelegate: FlutterAppDelegate, FlutterImplicitEngineDelegate, QLPreviewControllerDataSource, QLPreviewControllerDelegate {
  private var previewURL: URL?
  func numberOfPreviewItems(in controller: QLPreviewController) -> Int { return previewURL == nil ? 0 : 1 }
  func previewController(_ controller: QLPreviewController, previewItemAt index: Int) -> QLPreviewItem { return previewURL! as NSURL }
  func previewControllerDidDismiss(_ controller: QLPreviewController) { if let url = previewURL { try? FileManager.default.removeItem(at: url) }; previewURL = nil }
  private var communityPrivacy = false
  private var appInactive = false
  private weak var privacyOverlay: UIView?

  private func refreshPrivacyOverlay() {
    // Public iOS APIs can detect ongoing capture and mask content, but cannot
    // prevent a system screenshot. Avoid unsupported secure-text-field hacks.
    let shouldCover = communityPrivacy && (appInactive || UIScreen.main.isCaptured)
    if !shouldCover {
      privacyOverlay?.removeFromSuperview()
      privacyOverlay = nil
      return
    }
    guard privacyOverlay == nil,
          let window = UIApplication.shared.connectedScenes.compactMap({ $0 as? UIWindowScene })
            .flatMap({ $0.windows }).first(where: { $0.isKeyWindow }) else { return }
    let shield = UIView(frame: window.bounds)
    shield.backgroundColor = .systemBackground
    shield.autoresizingMask = [.flexibleWidth, .flexibleHeight]
    let label = UILabel(frame: shield.bounds)
    label.autoresizingMask = [.flexibleWidth, .flexibleHeight]
    label.text = "Private resident photograph"
    label.textAlignment = .center
    label.textColor = .secondaryLabel
    shield.addSubview(label)
    window.addSubview(shield)
    privacyOverlay = shield
  }

  override func application(
    _ application: UIApplication,
    didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]?
  ) -> Bool {
    return super.application(application, didFinishLaunchingWithOptions: launchOptions)
  }

  func didInitializeImplicitFlutterEngine(_ engineBridge: FlutterImplicitEngineBridge) {
    GeneratedPluginRegistrant.register(with: engineBridge.pluginRegistry)
    let messenger = engineBridge.applicationRegistrar.messenger()

    let files = FlutterMethodChannel(name: "staysync/files", binaryMessenger: messenger)
    files.setMethodCallHandler { [weak self] call, result in
      guard call.method == "openPdf", let data = call.arguments as? FlutterStandardTypedData, let self = self else { result(FlutterMethodNotImplemented); return }
      do {
        guard let root = UIApplication.shared.connectedScenes.compactMap({ $0 as? UIWindowScene }).flatMap({ $0.windows }).first(where: { $0.isKeyWindow })?.rootViewController else {
          result(FlutterError(code: "PDF_UNAVAILABLE", message: "No active window", details: nil)); return
        }
        let url = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString + ".pdf")
        try data.data.write(to: url, options: .atomic)
        self.previewURL = url
        let viewer = QLPreviewController()
        viewer.dataSource = self
        viewer.delegate = self
        var top = root
        while let presented = top.presentedViewController { top = presented }
        top.present(viewer, animated: true)
        result(nil)
      } catch { result(FlutterError(code: "PDF_UNAVAILABLE", message: "Unable to open document", details: nil)) }
    }
    let privacy = FlutterMethodChannel(name: "staysync/privacy", binaryMessenger: messenger)
    privacy.setMethodCallHandler { [weak self] call, result in
      guard call.method == "secure", let secure = call.arguments as? Bool else {
        result(FlutterMethodNotImplemented)
        return
      }
      self?.communityPrivacy = secure
      self?.appInactive = UIApplication.shared.applicationState != .active
      self?.refreshPrivacyOverlay()
      result(nil)
    }
    NotificationCenter.default.addObserver(forName: UIScreen.capturedDidChangeNotification, object: nil, queue: .main) { [weak self] _ in
      self?.refreshPrivacyOverlay()
    }
    NotificationCenter.default.addObserver(forName: UIApplication.willResignActiveNotification, object: nil, queue: .main) { [weak self] _ in
      self?.appInactive = true
      self?.refreshPrivacyOverlay()
    }
    NotificationCenter.default.addObserver(forName: UIApplication.didBecomeActiveNotification, object: nil, queue: .main) { [weak self] _ in
      self?.appInactive = false
      self?.refreshPrivacyOverlay()
    }


    let updates = FlutterMethodChannel(name: "staysync/update", binaryMessenger: messenger)
    updates.setMethodCallHandler { call, result in
      if call.method == "build" {
        let build = Bundle.main.infoDictionary?["CFBundleVersion"] as? String ?? "0"
        result(Int(build) ?? 0)
      } else if call.method == "open" {
        guard let args = call.arguments as? [String: Any],
              let raw = args["url"] as? String,
              let url = URL(string: raw), url.scheme == "https", url.host == "apps.apple.com",
              url.lastPathComponent.range(of: "^id[0-9]+$", options: .regularExpression) != nil else {
          result(FlutterError(code: "INVALID_STORE", message: "Invalid App Store URL", details: nil))
          return
        }
        UIApplication.shared.open(url, options: [:]) { opened in
          if opened { result(true) }
          else { result(FlutterError(code: "STORE_UNAVAILABLE", message: "Cannot open App Store", details: nil)) }
        }
      } else { result(FlutterMethodNotImplemented) }
    }

    let explore = FlutterMethodChannel(name: "staysync/explore", binaryMessenger: messenger)
    explore.setMethodCallHandler { call, result in
      guard call.method == "open" else { result(FlutterMethodNotImplemented); return }
      guard let url = URL(string: "https://staysyncexplore.com/") else { result(FlutterError(code: "INVALID_URL", message: "Explore URL unavailable", details: nil)); return }
      UIApplication.shared.open(url, options: [:]) { opened in
        if opened { result(nil) } else { result(FlutterError(code: "UNAVAILABLE", message: "Cannot open Stay Sync Explore", details: nil)) }
      }
    }
    let notifications = FlutterMethodChannel(
      name: "staysync/notifications", binaryMessenger: messenger)
    notifications.setMethodCallHandler { call, result in
      guard call.method == "settings" else {
        result(FlutterMethodNotImplemented)
        return
      }
      guard let url = URL(string: UIApplication.openSettingsURLString) else {
        result(FlutterError(code: "SETTINGS_UNAVAILABLE",
                            message: "Cannot open app settings.", details: nil))
        return
      }
      UIApplication.shared.open(url, options: [:]) { opened in
        if opened {
          result(nil)
        } else {
          result(FlutterError(code: "SETTINGS_UNAVAILABLE",
                              message: "Cannot open app settings.", details: nil))
        }
      }
    }

    let upi = FlutterMethodChannel(name: "staysync/upi", binaryMessenger: messenger)
    upi.setMethodCallHandler { call, result in
      guard call.method == "open" else {
        result(FlutterMethodNotImplemented)
        return
      }
      guard let arguments = call.arguments as? [String: Any],
            let raw = arguments["uri"] as? String,
            let components = URLComponents(string: raw),
            components.scheme == "upi", components.host == "pay",
            components.path.isEmpty, components.user == nil,
            components.password == nil, components.port == nil,
            components.fragment == nil,
            let query = components.percentEncodedQuery, !query.isEmpty,
            let items = components.queryItems,
            items.filter({ $0.name == "pa" }).count == 1,
            let payee = items.first(where: { $0.name == "pa" })?.value,
            !payee.isEmpty,
            let genericURL = components.url,
            let googlePayURL = URL(string: "gpay://upi/pay?" + query) else {
        result(FlutterError(code: "INVALID_UPI_URI",
                            message: "Invalid payment details.", details: nil))
        return
      }
      // Google Pay uses an app-specific scheme on iOS. If unavailable, try
      // the generic UPI scheme. Opening an app is NOT proof of payment.
      UIApplication.shared.open(googlePayURL, options: [:]) { opened in
        if opened {
          result(nil)
          return
        }
        UIApplication.shared.open(genericURL, options: [:]) { fallbackOpened in
          if fallbackOpened {
            result(nil)
          } else {
            result(FlutterError(code: "UPI_UNAVAILABLE",
                                message: "No compatible UPI app found.", details: nil))
          }
        }
      }
    }
  }
}
