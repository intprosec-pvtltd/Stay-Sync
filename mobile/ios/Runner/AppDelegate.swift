import Flutter
import UIKit

@main
@objc class AppDelegate: FlutterAppDelegate, FlutterImplicitEngineDelegate {
  override func application(
    _ application: UIApplication,
    didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]?
  ) -> Bool {
    return super.application(application, didFinishLaunchingWithOptions: launchOptions)
  }

  func didInitializeImplicitFlutterEngine(_ engineBridge: FlutterImplicitEngineBridge) {
    GeneratedPluginRegistrant.register(with: engineBridge.pluginRegistry)
    let messenger = engineBridge.applicationRegistrar.messenger()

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
