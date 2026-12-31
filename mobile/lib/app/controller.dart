import 'dart:async';
import '../core/push_notifications.dart';
import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';
import '../core/api_client.dart';
import '../core/session_manager.dart';
class AppController extends ChangeNotifier {
  AppController({
    ApiClient? client
  }) : api = client ?? ApiClient();
  final ApiClient api;
  final SessionManager sessions = SessionManager();
  int _sessionGeneration = 0;
  int _refreshSequence = 0;
  int _notificationSequence = 0;
  bool _disposed = false;
  bool _signingOut = false;
  @override void notifyListeners() { if (!_disposed) super.notifyListeners(); }
  @override void dispose() { _disposed = true; _sessionGeneration++; super.dispose(); }
  Map<String,
  dynamic> data = {
  };
  Map<String,dynamic>? trial;
  String languageCode = 'en';
  /// Persist the chosen language and refresh the entire app.
  Future<void> setLanguage(String code) async {
    if (!const ['en', 'hi', 'ta', 'te', 'kn', 'ml'].contains(code)) return;
    if (languageCode == code) return;
    await (await SharedPreferences.getInstance()).setString('language_code', code);
    languageCode = code;
    notifyListeners();
  }
  // UI acknowledgements are account-scoped and survive logout. Keep the
  // legacy key so upgrades do not replay a completed/dismissed walkthrough.
  final Set<String> _seenHomeTours = {};
  String get homeTourKey => 'home_tour_v1:${api.baseUrl}:${profile['tenant']?['id']}:${profile['id']}:${profile['role']}';
  Future<bool> hasSeenHomeTour() async {
    if (!signedIn) return false;
    final key = homeTourKey;
    if (profile['home_tour_seen'] == true || _seenHomeTours.contains(key)) return true;
    try { return (await SharedPreferences.getInstance()).getBool(key) == true; }
    catch (_) { return false; }
  }
  Future<void> markHomeTourSeen() async {
    if (!signedIn) return;
    final key = homeTourKey, generation = _sessionGeneration;
    final serverSeen = profile['home_tour_seen'] == true;
    _seenHomeTours.add(key);
    try { await (await SharedPreferences.getInstance()).setBool(key, true); } catch (_) {}
    if (!serverSeen && !_disposed && generation == _sessionGeneration && signedIn && homeTourKey == key) {
      // Never make showing a guide depend on an available network.
      unawaited(_syncHomeTourSeen(key, generation));
    }
  }
  Future<void> _syncHomeTourSeen(String key, int generation) async {
    try {
      final response = await api.request('/v3/home-tour/seen', method:'POST');
      if (_disposed || generation != _sessionGeneration || !signedIn || homeTourKey != key ||
          response is! Map || response['seen'] != true) return;
      data = {...data, 'profile': {...profile, 'home_tour_seen':true}};
      notifyListeners();
    } catch (_) { /* The local acknowledgement survives; retry on next Home visit. */ }
  }
  // A successful upload has a server-issued revision. Publish immediately,
  // rather than waiting for a full state refresh, and invalidate older reads.
  int get sessionGeneration => _sessionGeneration;
  // Memory-only: one poster per signed-in app session, even when Home
  // is rebuilt or visited again. A new login or process can show it again.
  int? _explorePromotionGeneration;
  bool get explorePromotionPending => signedIn && !staff &&
      !_disposed && !_signingOut && _explorePromotionGeneration != _sessionGeneration;
  bool claimExplorePromotion() {
    if (!explorePromotionPending) return false;
    _explorePromotionGeneration = _sessionGeneration;
    return true;
  }
  void recordOwnPhotoRevision(int userId, int revision, int generation) {
    if (_disposed || _signingOut || generation != _sessionGeneration ||
        profile['id'] != userId || revision < 0) return;
    _refreshSequence++;
    data = {...data, 'profile': {...profile, 'photo_revision': revision}};
    notifyListeners();
  }
  bool restoring = true,
  onboardingSeen = false,
  busy = false;
  String? error;
  int? propertyId;
  String period = '${DateTime.now().year}-${DateTime.now().month.toString().padLeft(2, '0')}';
  Map<String,
  dynamic> get profile => Map<String,
  dynamic>.from(data[
    'profile'
  ] as Map? ?? {
  });
  bool get signedIn => profile.isNotEmpty;
  bool get owner => [
    'owner',
    'manager'
  ].contains(profile[
    'role'
  ]);
  bool get staff => profile[
    'role'
  ]=='staff';
  List<Map<String,
  dynamic>> rows(String key) => (data[
    key
  ] as List? ?? [
  ]).map((v)=>Map<String,
  dynamic>.from(v as Map)).toList();
  List<Map<String,
  dynamic>> scoped(String key) => rows(key).where((r)=>propertyId==null||(r[
    'property_id'
  ]??0)==propertyId).toList();
  Map<String,
  dynamic>? find(String key,
  int? id) {
    for(final r in rows(key)){
      if(r[
        'id'
      ]==id)return r;
    }return null;
  } ThemeMode get themeMode => switch ((profile[
    'preferences'
  ] as Map?)?[
    'appearance'
  ]) {
    'Dark'=>ThemeMode.dark,
    'System'=>ThemeMode.system,
    _=>ThemeMode.light
  };
  // Pre-authentication screens always retain their original light appearance.
  ThemeMode get effectiveThemeMode => restoring || !onboardingSeen || !signedIn ||
      profile['must_change_password'] == true ? ThemeMode.light : themeMode;
  // UI-only hint, scoped to the API environment. The server still verifies
  // every login and activation; this is never an authentication credential.
  String get _verifiedHintKey => 'verified_mobile_hints:${api.baseUrl}';
  List<String> _verifiedMobileHints = [];
  String? get lastVerifiedMobile => _verifiedMobileHints.isEmpty ? null : _verifiedMobileHints.first;
  bool isKnownVerifiedMobile(String? number) => number != null && _verifiedMobileHints.contains(number);
  Future<void> rememberVerifiedMobile(String number) async {
    _verifiedMobileHints = [number, ..._verifiedMobileHints.where((n) => n != number)].take(20).toList();
    try {
      await (await SharedPreferences.getInstance()).setStringList(_verifiedHintKey, _verifiedMobileHints);
    } catch (_) { /* A local hint failure must not invalidate a successful login. */ }
  }
  /// A verified-number change invalidates every existing JWT. Remove the old
  /// sign-in hint and clear the local session; the next login uses the new one.
  Future<void> completeLoginMobileChange(String oldNumber,String newNumber,{required Object? accountId}) async {
    if (_disposed || (signedIn && profile['id']!=accountId)) return;
    final generation=_sessionGeneration;
    _verifiedMobileHints = _verifiedMobileHints.where((n)=>n!=oldNumber).toList();
    await rememberVerifiedMobile(newNumber);
    if (!_disposed && generation==_sessionGeneration) await logout();
  }
  Future<void> initialize() async {
    try {
    final prefs=await SharedPreferences.getInstance();
    _verifiedMobileHints=prefs.getStringList(_verifiedHintKey)??[];
    onboardingSeen=prefs.getBool('onboarding_seen')??false;
    final code=prefs.getString('language_code')??'en';
    languageCode=['en','hi','ta','te','kn','ml'].contains(code)?code:'en';
      api.token=await sessions.restoreToken();
      if(api.token!=null){await renewOnActivity();if(api.token!=null)await refresh();}
    } catch(e){
      error='$e';
      if(e is ApiException && [
        401,
        403
      ].contains(e.statusCode)){
        api.token=null;
        await sessions.clear();
      }
    } restoring=false;
    notifyListeners();
  } Future<void> finishOnboarding() async {
    onboardingSeen=true;
    await (await SharedPreferences.getInstance()).setBool('onboarding_seen',
    true);
    notifyListeners();
  } Future<void> login(String phone,
  String password,
  bool remember, {String? expectedRole}) async {
    if (_disposed || _signingOut) return;
    final generation = ++_sessionGeneration;
    _lastRenewal = null;
    final result=await api.request('/v3/phone/login',
    method:'POST',
    body:{
      'phone':phone,
      'password':password,
      if(expectedRole!=null)'expected_role':expectedRole
    });
    if (_disposed || generation != _sessionGeneration) return;
    final loginUser=result['user'];
    if(loginUser is! Map || loginUser['id']==null ||
        !const {'owner','manager','resident','staff'}.contains(loginUser['role'])) {
      throw const ApiException(0,'The server did not return a valid account. Please update the backend and try again.');
    }
    final allowed=expectedRole=='owner'?const {'owner','manager'}:expectedRole=='staff'?const {'staff','manager'}:expectedRole=='resident'?const {'resident'}:const {'owner','manager','staff','resident'};
    if(!allowed.contains(loginUser['role']))throw const ApiException(403,'This account does not match the selected sign-in type.');
    api.token=result['token'] as String?;
    data={};trial=null;propertyId=null;
    if(api.token==null)throw const ApiException(0,
    'No session returned');
    try{
      await sessions.clear();
      await refresh(expectedUser: loginUser, expectedTenant: result['tenant_id']);
      if (_disposed || generation != _sessionGeneration) return;
      await rememberVerifiedMobile(phone);
      if (_disposed || generation != _sessionGeneration || api.token == null) return;
      if(remember)await sessions.saveToken(api.token!);
      else await sessions.clear();
    } catch(e){
      if (generation == _sessionGeneration) {
        api.token=null; data={}; trial=null; propertyId=null; await sessions.clear(); notifyListeners();
      }
      rethrow;
    }
  }
  DateTime? _lastRenewal;
  bool _renewing=false;
  Future<void> renewOnActivity() async {
    final original=api.token;
    final generation=_sessionGeneration;
    if(_disposed||_signingOut||original==null||_renewing||(_lastRenewal!=null&&DateTime.now().difference(_lastRenewal!)<const Duration(minutes:1)))return;
    _lastRenewal=DateTime.now();_renewing=true;
    try {
      final result=await api.request('/v3/session/renew',method:'POST');
      if(_disposed||generation!=_sessionGeneration||_signingOut||api.token!=original)return;
      final fresh=result['token'] as String?;
      if(fresh==null)return;
      final saved=await sessions.restoreToken();
      if(_disposed||generation!=_sessionGeneration||_signingOut||api.token!=original)return;
      api.token=fresh;
      if(saved!=null)await sessions.saveToken(fresh);
    } on ApiException catch(e) {
      if(e.statusCode==401&&!_disposed&&generation==_sessionGeneration&&!_signingOut&&api.token==original){
        _sessionGeneration++; _signingOut=true; api.token=null;
        try { await sessions.clear(); } catch (_) { /* Server already rejected session. */ }
        finally { data={};trial=null;propertyId=null;_lastRenewal=null;_signingOut=false;notifyListeners(); }
      }
    } catch(_) {} finally {_renewing=false;}
  }
  // Lightweight, account-scoped inbox updates; no dashboard reload on a push.
  Future<void> refreshNotifications() async {
    if (_disposed || _signingOut || !signedIn) return;
    final generation=_sessionGeneration, sequence=++_notificationSequence;
    final result=await api.request('/v3/notifications');
    if (_disposed || _signingOut || generation!=_sessionGeneration || sequence!=_notificationSequence ||
        result is! Map || result['notifications'] is! List) return;
    data={...data,'notifications':result['notifications']};
    notifyListeners();
  }
  Future<void> refresh({Map? expectedUser, dynamic expectedTenant}) async {
    if (_disposed || _signingOut) return;
    final generation = _sessionGeneration;
    final sequence = ++_refreshSequence;
    final notificationSequence=++_notificationSequence;
    final previous=profile;
    final result=await api.request('/v3/state');
    if (_disposed || _signingOut || generation != _sessionGeneration || sequence != _refreshSequence) return;
    final nextProfile=(result as Map)['profile'];
    final expected=expectedUser??(previous.isEmpty?null:previous);
    final tenant=expectedTenant??(previous['tenant'] as Map?)?['id'];
    if(nextProfile is! Map||nextProfile['id']==null||
        !const {'owner','manager','resident','staff'}.contains(nextProfile['role'])||
        (expected!=null&&(nextProfile['id']!=expected['id']||nextProfile['role']!=expected['role']))||
        (tenant!=null&&(nextProfile['tenant'] as Map?)?['id']!=tenant)){
      api.token=null;data={};trial=null;propertyId=null;
      await sessions.clear();notifyListeners();
      throw const ApiException(401,'Account identity could not be verified. Sign in again.');
    }
    Map<String,dynamic>? nextTrial;
    try {
      nextTrial = Map<String,dynamic>.from(await api.request('/trial/me') as Map);
    } catch (_) {
      nextTrial = null;
    }
    if (_disposed || _signingOut || generation != _sessionGeneration || sequence != _refreshSequence) return;
    final nextData=Map<String,dynamic>.from(result);
    if(notificationSequence!=_notificationSequence&&data.containsKey('notifications')){
      nextData['notifications']=data['notifications'];
    }
    data=nextData;
    if(propertyId!=null && (find('properties',propertyId)==null || find('properties',propertyId)?['archived']==true))propertyId=null;
    trial=nextTrial;
    error=null;
    notifyListeners();
  } Future<dynamic> mutate(String path,
  {
    String method='POST',
    Map<String,
    dynamic>? body
  }) async {
    final generation = _sessionGeneration;
    try {
      final result=await api.request(path,method:method,body:body);
      if (!_disposed && generation == _sessionGeneration) await refresh();
      return result;
    } on ApiException catch (e) {
      if (e.statusCode == 402 && !_disposed && generation == _sessionGeneration) {
        // Refresh subscription state so the owner sees the payment gate.
        try { await refresh(); } catch (_) {}
      }
      rethrow;
    }
  } Future<void> save(String kind,
  Map<String,
  dynamic> value,
  {
    int? id
  }) async {
    await mutate('/v3/entities/$kind${id==null?'':'/$id'}',
    method:id==null?'POST':'PUT',
    body:value);
  } Future<void> updateProfile(Map<String,
  dynamic> value) async {
    await mutate('/v3/profile',
    method:'PATCH',
    body:value);
  } Future<void> logout() async {
    if (_signingOut || _disposed) return;
    _signingOut = true;
    _sessionGeneration++;
    try{
      await StaySyncPush.unregister();
      if(api.token!=null)await api.request('/v3/logout',
      method:'POST');
    } catch (_) { /* Local logout must complete even when the server is unreachable. */ } finally {
      api.token=null;
      try { await sessions.clear(); } catch (_) { /* Clear in-memory session even if storage is unavailable. */ } finally {
        data={}; propertyId=null; trial=null; _lastRenewal=null;
        _signingOut=false; notifyListeners();
      }
    }
  } void selectProperty(int? id){
    propertyId=id;
    notifyListeners();
  } void selectPeriod(String value){
    period=value;
    notifyListeners();
  }
} class AppScope extends InheritedNotifier<AppController> {
  const AppScope({
    super.key,
    required AppController controller,
    required super.child
  }):super(notifier:controller);
  static AppController of(BuildContext context)=>context.dependOnInheritedWidgetOfExactType<AppScope>()!.notifier!;
  /// Event handlers and asynchronous callbacks should not create build dependencies.
  static AppController read(BuildContext context)=>context.getInheritedWidgetOfExactType<AppScope>()!.notifier!;
} double amount(dynamic value)=>double.tryParse('$value')??0;
