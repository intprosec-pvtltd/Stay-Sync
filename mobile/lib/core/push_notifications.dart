import 'dart:async';
import 'dart:io';
import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:firebase_core/firebase_core.dart';
import 'package:firebase_messaging/firebase_messaging.dart';
import 'api_client.dart';

// The values below are Firebase *client app identifiers*, not service-account keys.
// Set them with --dart-define or FlutterFire during build. Missing config disables push.
class StaySyncPush {
  static const _apiKey=String.fromEnvironment('FIREBASE_API_KEY');
  static const _appId=String.fromEnvironment('FIREBASE_APP_ID');
  static const _senderId=String.fromEnvironment('FIREBASE_SENDER_ID');
  static const _projectId=String.fromEnvironment('FIREBASE_PROJECT_ID');
  static bool get configured=>[_apiKey,_appId,_senderId,_projectId].every((x)=>x.isNotEmpty);
  static final _channel=MethodChannel('staysync/notifications');
  static ApiClient? _client;
  static String? _registeredIdentity;
  static StreamSubscription<String>? _tokenChanges;
  static StreamSubscription<RemoteMessage>? _messages;
  static StreamSubscription<RemoteMessage>? _opened;
  static RemoteMessage? _initialMessage;
  static bool _ready = false;
  static bool get ready => _ready;
  static final status = ValueNotifier<String>('unknown');
  static final opened = ValueNotifier<String?>(null);
  static final received = ValueNotifier<int>(0);
  static int? openedEntityId, openedAlertId;
  static bool _registering = false;
  static String? _pendingIOSIdentity;
  static String? _pendingIOSSession;

  static Future<void> checkPermission({ApiClient? client}) async {
    try {
      if (Platform.isAndroid) {
        final enabled = await _channel.invokeMethod<bool>('status');
        status.value = enabled == true ? 'granted' : 'denied';
      } else if (_ready) {
        final settings = await FirebaseMessaging.instance.getNotificationSettings();
        final authorized = settings.authorizationStatus == AuthorizationStatus.authorized ||
            (Platform.isIOS && settings.authorizationStatus == AuthorizationStatus.provisional);
        status.value = authorized ? 'granted' : 'denied';
      }
    } catch (_) { status.value = 'unknown'; }
    final active = client ?? _client;
    if (active?.token != null) {
      try { await active!.request('/v3/push-permission', method:'POST', body:{'status': _ready ? status.value : 'unconfigured'}); } catch (_) {}
    }
  }

  static Future<void> requestPermission() async {
    if (_ready) {
      try { await FirebaseMessaging.instance.requestPermission(alert:true,badge:true,sound:true); } catch (_) {}
    }
    await checkPermission();
    if (Platform.isIOS && status.value == 'granted') {
      final active = _client;
      final identity = _pendingIOSIdentity;
      if (active != null && identity != null && active.token == _pendingIOSSession) {
        unawaited(register(active, identity));
      }
    }
  }

  static Future<void> openSettings() async {
    try { await _channel.invokeMethod('settings'); } catch (_) {}
  }

  static void _handleOpen(RemoteMessage msg) {
    unawaited(_acknowledge(msg));
    openedAlertId=int.tryParse('${msg.data['alert_id']??''}');
    openedEntityId=int.tryParse('${msg.data['entity_id']??''}');
    opened.value = '${msg.data['destination'] ?? 'notifications'}';
  }


  static Future<void> _acknowledge(RemoteMessage message) async {
    final active = _client;
    final session = active?.token;
    final receipt = message.data['receipt_key'];
    if (active == null || session == null || receipt == null) return;
    for (var attempt = 0; attempt < 3; attempt++) {
      if (_client != active || active.token != session) return;
      try {
        await active.request('/v3/push-receipts', method: 'POST', body: {'key': receipt});
        return;
      } on ApiException catch (error) {
        // A foreground message may arrive before its send transaction commits.
        if (error.statusCode != 404) return;
        await Future<void>.delayed(const Duration(seconds: 1));
      } catch (_) {
        return;
      }
    }
  }

  static Future<void> initialize() async {
    try {
      if (Firebase.apps.isEmpty) {
        if (Platform.isIOS) {
          // Use the iOS app's bundled Firebase configuration, never Android
          // build-time app IDs. The plist is registered in Runner Resources.
          await Firebase.initializeApp();
        } else if (configured) {
          await Firebase.initializeApp(options:const FirebaseOptions(apiKey:_apiKey,appId:_appId,messagingSenderId:_senderId,projectId:_projectId));
        } else {
          await Firebase.initializeApp();
        }
      }
      if (Platform.isIOS) {
        await FirebaseMessaging.instance.setForegroundNotificationPresentationOptions(
          alert: true, badge: true, sound: true,
        );
      }
      _ready = true;
      await checkPermission();
      _channel.setMethodCallHandler((call) async {
        if (call.method == 'opened') {openedAlertId=int.tryParse('${call.arguments??''}');openedEntityId=null;opened.value = 'notifications';}
      });
      if(Platform.isAndroid){try{final id=await _channel.invokeMethod<String>('takeOpened');if(id!=null){openedAlertId=int.tryParse(id);opened.value='notifications';}}catch(_){}}
      _initialMessage = await FirebaseMessaging.instance.getInitialMessage();
      _opened ??= FirebaseMessaging.onMessageOpenedApp.listen(_handleOpen);
      _messages??=FirebaseMessaging.onMessage.listen((msg) async {
        unawaited(_acknowledge(msg));
        received.value++;
        // iOS presents foreground notifications through its native FCM
        // presentation options. The custom show method is Android-only.
        if (Platform.isIOS) return;
        final notification=msg.notification;
        if(notification==null)return;
        try { await _channel.invokeMethod('show',{'title':notification.title??'Stay Sync Manage','body':notification.body??'New PG update', 'destination':'notifications','alert_id':'${msg.data['alert_id']??''}'}); }
        catch (_) { /* In-app alert remains available. */ }
      });
    } catch (_) { _ready = false; status.value = 'unconfigured'; debugPrint('Stay Sync push: Firebase initialization unavailable. Check client configuration.'); }
  }

  static Future<void> register(ApiClient client, String identity) async {
    if(client.token==null || identity.isEmpty || _registering)return;
    if (_registeredIdentity == identity && _client == client) return;
    _registering = true;
    final session = client.token;
    try {
    _client=client;
    if (Platform.isIOS) {
      _pendingIOSIdentity = identity;
      _pendingIOSSession = session;
    }
    await checkPermission(client:client);
    if (client.token != session || _client != client) return;
    if (!_ready) return;
    final initial = _initialMessage;
    _initialMessage = null;
    if (initial != null) _handleOpen(initial);
    try {
      if (Platform.isIOS) {
        // Firebase needs the APNs registration before requesting an FCM token.
        // APNs can become available shortly after permission is granted.
        String? apnsToken;
        for (var attempt = 0; attempt < 8; attempt++) {
          if (client.token != session || _client != client) return;
          apnsToken = await FirebaseMessaging.instance.getAPNSToken();
          if (apnsToken != null && apnsToken.isNotEmpty) break;
          if (attempt < 7) {
            await Future<void>.delayed(const Duration(milliseconds: 500));
          }
        }
        if (apnsToken == null || apnsToken.isEmpty ||
            client.token != session || _client != client) return;
      }
      // Legacy FCM token is required by the current FastAPI push-device API.
      // ignore: deprecated_member_use
      final token=await FirebaseMessaging.instance.getToken();
      if(token==null || token.isEmpty || client.token != session || _client != client)return;
      await client.request('/v3/push-tokens',method:'POST',body:{'token':token,'platform':Platform.isIOS?'ios':'android'});
      if (Platform.isIOS && (client.token != session || _client != client)) return;
      _registeredIdentity=identity;
      // Legacy refresh stream; migrate together with server-side FID delivery.
      // ignore: deprecated_member_use
      _tokenChanges??=FirebaseMessaging.instance.onTokenRefresh.listen((newToken) async {
        final active=_client;
        if(active==null || active.token==null)return;
        try {await active.request('/v3/push-tokens',method:'POST',body:{'token':newToken,'platform':Platform.isIOS?'ios':'android'});}catch(_){ }
      });
    } catch (_) { debugPrint('Stay Sync push: device registration failed; retry on next active refresh.'); }
    } finally { _registering = false; }
  }

  static Future<void> unregister() async {
    final active=_client;
    if(_ready && active!=null && active.token!=null) {
      try {
        final canReadToken = !Platform.isIOS ||
            (await FirebaseMessaging.instance.getAPNSToken()) != null;
        if (canReadToken) {
        // Legacy FCM token is required by the current FastAPI push-device API.
      // ignore: deprecated_member_use
      final token=await FirebaseMessaging.instance.getToken();
        if(token!=null)await active.request('/v3/push-tokens',method:'DELETE',body:{'token':token,'platform':Platform.isIOS?'ios':'android'});
        }
      } catch (_) { }
    }
    openedEntityId=null;
    openedAlertId=null;
    opened.value=null;
    _registeredIdentity=null;
    _pendingIOSIdentity=null;
    _pendingIOSSession=null;
    _client=null;
    await _tokenChanges?.cancel();_tokenChanges=null;
  }
}
