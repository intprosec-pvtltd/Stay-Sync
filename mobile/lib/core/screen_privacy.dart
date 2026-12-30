import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';

/// Android secure-window protection while enlarged resident photographs are visible.
/// iOS masks recordings and app-switcher snapshots where supported; a still screenshot cannot be prevented.
class ScreenPrivacy {
  static const _channel=MethodChannel('staysync/privacy');
  static int _leases=0;
  static Future<void> acquire() async {
    _leases++;
    if(_leases==1)await _set(true);
  }
  static Future<void> release() async {
    if(_leases==0)return;
    _leases--;
    if(_leases==0)await _set(false);
  }
  static Future<void> _set(bool secure) async {
    if(kIsWeb||!const {TargetPlatform.android,TargetPlatform.iOS}.contains(defaultTargetPlatform))return;
    try { await _channel.invokeMethod<void>('secure',secure); } on PlatformException { /* OS restriction unavailable */ } on MissingPluginException { /* older build */ }
  }
}
