import 'core/mobile_update.dart';
import 'core/push_notifications.dart';
import 'package:flutter/material.dart';
import 'package:flutter/foundation.dart' as foundation;
import 'package:flutter/scheduler.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'app/controller.dart';
import 'app/router.dart';
import 'core/app_theme.dart';
import 'features/auth/auth_screens.dart';
import 'features/account/account.dart';
import 'features/account/app_feedback.dart';
import 'features/account/identity_proof.dart';
import 'features/management/property_onboarding.dart';
Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await StaySyncPush.initialize();
  runApp(const PGApp());
} class PGApp extends StatefulWidget {
  const PGApp({
    super.key,
    this.controller
  });
  final AppController? controller;
  @override State<PGApp> createState()=>_PGAppState();
} class _PGAppState extends State<PGApp> with WidgetsBindingObserver{
  late final AppController controller;
  @override void initState(){
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    controller=widget.controller??AppController();
    if(widget.controller==null)controller.initialize();
    controller.addListener(_onStateChanged);
    _onStateChanged();
  }
  String? _renderedChrome;
  bool _chromeScheduled = false;
  String get _phase {
    if (controller.restoring) return 'restoring';
    if (!controller.onboardingSeen) return 'welcome';
    if (!controller.signedIn) return 'sign-in';
    final p = controller.profile;
    final identity = "${p['tenant']?['id']}:${p['id']}:${p['role']}";
    if (p['must_change_password'] == true) return 'password:$identity';
    if (p['role'] == 'resident' &&
        (controller.data['identity_onboarding'] as Map?)?['needs_submission'] == true) {
      return 'identity:$identity';
    }
    if (needsPropertyOnboarding(controller)) return 'property-setup:$identity';
    return 'workspace:$identity';
  }
  String get _chrome => '$_phase:${controller.languageCode}:${controller.effectiveThemeMode}';
  void _onStateChanged(){
    // Never rebuild MaterialApp/Navigator for ordinary data refreshes. AppScope
    // notifies the individual data-dependent widgets instead.
    if (_renderedChrome != null && _renderedChrome != _chrome && !_chromeScheduled) {
      if (WidgetsBinding.instance.schedulerPhase != SchedulerPhase.persistentCallbacks) {
        // Schedule the ancestor before inherited dependents can rebuild with a
        // cleared profile (e.g. when a session expires on an open form).
        setState(() {});
      } else {
      _chromeScheduled = true;
      WidgetsBinding.instance.addPostFrameCallback((_) {
        _chromeScheduled = false;
        if (mounted && _renderedChrome != _chrome) setState(() {});
      });
      WidgetsBinding.instance.ensureVisualUpdate();
      }
    }
    if(controller.signedIn && controller.api.token!=null){
      final id='${controller.profile['id'] ?? ''}';
      StaySyncPush.register(controller.api,id);
    }
  }
  @override void didChangeAppLifecycleState(AppLifecycleState state){
    if(state==AppLifecycleState.resumed){
      controller.renewOnActivity();
      StaySyncPush.checkPermission();
      if(!foundation.kIsWeb && foundation.defaultTargetPlatform==foundation.TargetPlatform.iOS &&
          controller.signedIn && controller.api.token!=null){
        StaySyncPush.register(controller.api,'${controller.profile['id'] ?? ''}');
      }
    }
  }
  @override void dispose(){
    WidgetsBinding.instance.removeObserver(this);
    controller.removeListener(_onStateChanged);
    if(widget.controller==null)controller.dispose();
    super.dispose();
  }
  @override Widget build(BuildContext context) {
    _renderedChrome = _chrome;
    // A new authentication phase must not retain a former user's routes,
    // dialogs, form keys or inherited dependencies.
    return AppScope(key: ValueKey(_phase), controller:controller,
      child:MaterialApp(title:'Stay Sync Manage',
        debugShowCheckedModeBanner:false,
        theme:buildPgTheme(), darkTheme:buildPgDarkTheme(),
        themeMode:controller.effectiveThemeMode,
        locale:Locale(controller.languageCode),
        supportedLocales:const [Locale('en'),Locale('hi'),Locale('ta'),Locale('te'),Locale('kn'),Locale('ml')],
        localizationsDelegates:const [GlobalMaterialLocalizations.delegate,GlobalWidgetsLocalizations.delegate,GlobalCupertinoLocalizations.delegate],
        builder:(context,child){
          final workspace=Listener(behavior:HitTestBehavior.translucent,onPointerDown:(_)=>controller.renewOnActivity(),child:child);
          // Injected controllers are used for isolated UI tests and previews.
          // Production bootstrap always uses the release policy.
          return widget.controller==null?MobileUpdateGate(client:controller.api,child:workspace):workspace;
        },
        home:controller.restoring?const SplashScreen():!controller.onboardingSeen?const WelcomeScreen():!controller.signedIn?const SignInScreen():controller.profile['must_change_password']==true?const FirstLoginPasswordPage():controller.profile['role']=='resident' && (controller.data['identity_onboarding'] as Map?)?['needs_submission']==true?const IdentityProofPage():needsPropertyOnboarding(controller)?const PropertyOnboardingPage():SubscriptionAccessGate(controller:controller)));
  }

}


/// Subscription gate applies to owner organizations after server enforcement
/// has been enabled. All actual permissions are enforced independently by API.
class SubscriptionAccessGate extends StatefulWidget {
  const SubscriptionAccessGate({super.key,required this.controller});
  final AppController controller;
  @override State<SubscriptionAccessGate> createState()=>_SubscriptionAccessGateState();
}
class _SubscriptionAccessGateState extends State<SubscriptionAccessGate> {
  bool busy=false;
  String? error;
  Future<void> startTrial() async {
    setState(() {busy=true;error=null;});
    try {
      await widget.controller.mutate('/trial/start');
    } catch(e) {
      if(mounted)setState(()=>error='Could not start trial. Please refresh or contact support.');
    } finally {
      if(mounted)setState(()=>busy=false);
    }
  }
  @override Widget build(BuildContext context) {
    final c=AppScope.of(context);
    final trial=c.trial;
    final status='${trial?['status']??''}';
    final gated=c.profile['role']=='owner' && trial?['enforcement_enabled']==true
      && const {'pending','trial_expired','paid_expired','suspended'}.contains(status);
    if(!gated) {
      if (const {'owner','resident'}.contains(c.profile['role'])) {
        final account = feedbackAccount(c);
        return FeedbackReminder(key: ValueKey(account), account: account, child: const AppShell());
      }
      return const AppShell();
    }
    final pending=status=='pending';
    final iosStatusOnly=!foundation.kIsWeb && foundation.defaultTargetPlatform==foundation.TargetPlatform.iOS;
    return Scaffold(
      appBar:AppBar(title:const Text('Stay Sync subscription')),
      body:SafeArea(child:Center(child:ConstrainedBox(
        constraints:const BoxConstraints(maxWidth:440),
        child:ListView(shrinkWrap:true,padding:const EdgeInsets.all(24),children:[
          Icon(pending?Icons.timelapse:Icons.lock_clock_outlined,size:58,color:const Color(0xff68427b)),
          const SizedBox(height:18),
          Text(iosStatusOnly?(pending?'Start your trial':'Subscription inactive'):(pending?'Choose your plan':'Payment required to continue'),
            textAlign:TextAlign.center,style:const TextStyle(fontSize:23,fontWeight:FontWeight.w800)),
          const SizedBox(height:12),
          Text(iosStatusOnly
              ?(pending?'Try Stay Sync free for 15 days.':'Your subscription is inactive. Refresh your subscription status.')
              :(pending?'Try Stay Sync free for 15 days, or subscribe now.'
              :'Your plan has ended. Make a payment to continue using Stay Sync.'),
              textAlign:TextAlign.center),
          const SizedBox(height:22),
          if(!iosStatusOnly)const Text('Flexible plans based on your resident count',textAlign:TextAlign.center),
          const SizedBox(height:20),
          if(pending)FilledButton.icon(onPressed:busy?null:startTrial,
              icon:const Icon(Icons.hourglass_top),label:const Text('Start 15-day free trial')),
          const SizedBox(height:10),
          OutlinedButton.icon(onPressed:busy?null:()=>openPage(context,'ownerSubscription'),
              icon:Icon(iosStatusOnly?Icons.info_outline:Icons.payments_outlined),label:Text(iosStatusOnly?'View subscription status':'View plans')),
          TextButton(onPressed:busy?null:() async {
            setState(()=>busy=true);
            try{await c.refresh();}catch(_){ if(mounted)setState(()=>error='Could not refresh subscription status.'); }
            finally{if(mounted)setState(()=>busy=false);}
          },child:Text(iosStatusOnly?'Refresh subscription status':'Refresh payment status')),
          TextButton(onPressed:busy?null:()=>c.logout(),child:const Text('Sign out')),
          if(error!=null)Padding(padding:const EdgeInsets.all(8),child:Text(error!,textAlign:TextAlign.center,
              style:const TextStyle(color:Colors.red))),
          if(busy)const Center(child:CircularProgressIndicator()),
          const SizedBox(height:12),
          const Text('Your information stays saved.',textAlign:TextAlign.center,
              style:TextStyle(fontSize:12)),
        ]),
      ))),
    );
  }
}
