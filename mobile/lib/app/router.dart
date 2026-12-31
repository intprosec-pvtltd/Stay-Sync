import 'dart:async';
import '../features/dashboard/copilot_page.dart';
import '../features/management/property_reviews.dart';
import '../features/management/short_stay.dart';
import '../core/push_notifications.dart';
import 'package:shared_preferences/shared_preferences.dart';
import '../core/localization.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'controller.dart';
import '../core/design.dart';
import '../core/app_theme.dart' show workspaceBackground;
import '../features/subscription/owner_subscription_page.dart';
import '../features/dashboard/dashboard.dart';
import '../features/management/management.dart';
import '../features/management/entity_form.dart';
import '../features/finance/finance.dart';
import '../features/operations/operations.dart';
import '../features/operations/festival_greeting.dart';
import '../features/community/chat.dart';
import '../features/community/private_chat.dart';
import '../features/community/meal_polls.dart';
import '../features/account/account.dart';
import '../features/account/support_access.dart';
import '../features/account/identity_proof.dart';
// Short Stay is enabled by default; the backend enforces booking permissions.
const shortStayEnabled = true;
const ownerRoutes={
  'properties',
  'propertyDetail',
  'rooms',
  'roomDetail',
  'allocation',
  'residents',
  'residentDetail',
  'residentProofReview',
  'dues',
  'payments',
  'reports',
  'analytics',
  'expenses',
  'staff',
  'staffDetail',
  'booking',
  'shortStay',
  'ownerSubscription',
  'paymentMethodsEditor'
};
Widget pageFor(String route,
{
  int? id,
  Map<String,
  dynamic> args=const {
  }
})=>switch(route){
  'home'=>const Dashboard(),
  'homeGuide'=>const Dashboard(forceGuide:true),
  'copilot'=>const CopilotPage(),
  'propertyReviews'=>const PropertyReviewsPage(),
  'tools'=>const FeatureMenu(),
  'properties'=>const PropertiesPage(),
  'propertyDetail'=>PropertyDetailPage(id:id??0),
  'rooms'=>const RoomsPage(),
  'roomDetail'=>RoomDetailPage(id:id!),
  'allocation'=>AllocationPage(roomId:id!),
  'residents'=>const ResidentsPage(),
  'residentDetail'=>ResidentDetailPage(id:id!),
  'staff'=>const StaffPage(),
  'staffDetail'=>StaffDetailPage(id:id!),
  'booking'=>const BookingsPage(),
  'shortStay'=>shortStayEnabled ? ShortStayOwnerPage(bookingId:args['target_id'] as String?) : const HelpPage(),
  'entity'=>EntityForm(kind:args[
    'kind'
  ] as String,
  id:id,
  initial:args[
    'initial'
  ] as Map<String,
  dynamic>? ?? {
  }),
  'rent'||'dues'=>RentPage(invoiceId:id),
  'payments'=>const PaymentsPage(),
  'paymentDetail'=>PaymentDetailPage(id:id!),
  'submitPayment'=>SubmitPaymentPage(invoiceId:id!,initialAmountPaise:args['amount_paise'] as int?),
  'payRent'=>RentCheckoutPage(invoiceId:id!),
  'receipt'=>ReceiptPage(id:id!),
  'reports'||'analytics'=>const ReportsPage(),
  'expenses'=>const ExpensesPage(),
  'paymentMethods'=>const PaymentMethodsPage(),
  'complaints'=>const ComplaintsPage(),
  'complaintDetail'=>ComplaintDetailPage(id:id!),
  'newComplaint'=>const NewComplaintPage(),
  'facilities'=>FacilitiesPage(facilityId:id),
  'announcements'=>const AnnouncementsPage(),
  'postDetail'=>NoticeDetailPage(id:id!),
  'meals'=>const MealsPage(),
  'notifications'=>const NotificationsPage(),
  'community'=>ChatPage(propertyId:args['property_id'] as int?,messageId:id),
  'privateChat'=>PrivateChatInbox(peerId:id),
  'mealPolls'=>MealPollsPage(pollId:id),
  'groupInfo'=>GroupInfoPage(propertyId:args['property_id'] as int? ?? 0),
  'account'=>const AccountPage(),
  'identityProof'=>const IdentityProofPage(),
  'residentProofReview'=>IdentityProofPage(residentId:id!,documentFirst:args['document_first']==true),
  'profileEditor'=>const ProfileEditorPage(),
  'password'=>const PasswordPage(),
  'appearance'=>const AppearancePage(),
  'notificationSettings'=>const NotificationPreferencesPage(),
  'accommodation'=>const AccommodationPage(),
  'support'=>HelpPage(ticketId:args['target_id'] as String?),
  'supportAccess'=>const SupportAccessPage(),
  'legal'=>const LegalPage(),
  _=>const HelpPage(),
};
Future<void> openPage(BuildContext context,
String route,
{
  int? id,
  Map<String,
  dynamic> args=const {
  }
}) async {
  final app=AppScope.read(context);
  if(route=='propertyReviews'&&!const {'owner','manager','resident'}.contains(app.profile['role']))return;
  if(route=='identityProof'&&app.profile['role']!='resident')return;
  if(route=='accommodation'&&app.profile['role']!='resident')return;
  if(const {'privateChat','mealPolls'}.contains(route)&&!const {'owner','resident'}.contains(app.profile['role'])){feedback(context,'Only PG owners and residents can use this feature.');return;}
  if (route == 'shortStay' && !shortStayEnabled) {
    feedback(context, 'Short Stay is not available in this release.');
    return;
  }
  if((route=='ownerSubscription'||route=='shortStay') && app.profile['role']!='owner'){
    feedback(context, 'PG owner access is required.');
    return;
  }
  if(ownerRoutes.contains(route)&&!app.owner){
    feedback(context,
    'Your account does not have access to that page.');
    return;
  } if(route=='entity'&&!app.owner){
    feedback(context,
    'Owner access is required.');
    return;
  }
  final target = route=='ownerSubscription'
      ? OwnerSubscriptionPage(apiBase:app.api.baseUrl, bearerToken:app.api.token??'', currentBearerToken:()=>app.api.token)
      : pageFor(route,id:id,args:args);
  await Navigator.push<void>(context,
      route=='copilot'&&!MediaQuery.of(context).disableAnimations
          ? PageRouteBuilder<void>(
              pageBuilder:(_,animation,secondaryAnimation)=>target,
              transitionDuration:const Duration(milliseconds:230),
              reverseTransitionDuration:const Duration(milliseconds:180),
              transitionsBuilder:(_,animation,secondaryAnimation,child)=>FadeTransition(
                opacity:CurvedAnimation(parent:animation,curve:Curves.easeOut),
                child:SlideTransition(position:Tween<Offset>(begin:const Offset(0,.025),end:Offset.zero).animate(CurvedAnimation(parent:animation,curve:Curves.easeOut)),child:child)))
          : MaterialPageRoute(builder:(_)=>target));
  if(route=='ownerSubscription'&&app.signedIn){try{await app.refresh();}catch(_){/* Retain the last verified entitlement until refresh succeeds. */}}
} Future<void> editEntity(BuildContext context,
String kind,
{
  int? id,
  Map<String,
  dynamic> initial=const {
  }
})=>openPage(context,
'entity',
id:id,
args:{
  'kind':kind,
  'initial':initial
});
/// All notification taps use the authenticated server record rather than
/// trusting destinations embedded in a push or routing everything to a list.
Future<void> openNotification(BuildContext context,int alertId) async {
  final app=AppScope.read(context);
  final accountId=app.profile['id'], generation=app.sessionGeneration;
  bool active()=>app.signedIn&&app.profile['id']==accountId&&app.sessionGeneration==generation;
  try {
    final target=await app.api.request('/v3/notifications/$alertId/target') as Map;
    if(!context.mounted||!active())return;
    if(target['kind']=='festival_greeting') {
      // The server resolves the actual, user-specific greeting (including
      // old announcements-backed greetings). Never trust raw FCM text.
      await app.api.request('/v3/read/alert/$alertId',method:'POST');
      if(!context.mounted||!active())return;
      try{await app.refreshNotifications();}catch(_){}
      if(!context.mounted||!active())return;
      await Navigator.of(context).push<void>(MaterialPageRoute(builder:(_)=>FestivalGreetingPage(
        title:'${target['title']??'Festival wishes'}',
        message:'${target['body']??''}',
        createdAt:'${target['created_at']??''}',
      )));
      return;
    }
    await app.refresh();
    if(!context.mounted||!active())return;
    final raw=target['entity_id'];
    final id=int.tryParse('${raw??''}');
    final propertyId=int.tryParse('${target['property_id']??''}');
    final destination='${target['destination']}';
    final route=switch(destination){
      'complaints' when id!=null => 'complaintDetail',
      'announcements' when id!=null => 'postDetail',
      'payments' when id!=null => 'paymentDetail',
      _=>destination,
    };
    const allowed={'residentProofReview','residents','complaints','complaintDetail','announcements','postDetail','facilities','payments','paymentDetail','rent','accommodation','community','privateChat','mealPolls','shortStay','support','supportAccess','ownerSubscription'};
    if(!allowed.contains(route))throw StateError('Notification destination unavailable');
    if((ownerRoutes.contains(route)||route=='paymentDetail')&&!app.owner)throw StateError('Access unavailable');
    final table=switch(route){
      'residentProofReview'=>'residents','complaintDetail'=>'complaints','postDetail'=>'notices',
      'paymentDetail'=>'payments','facilities'=>'facilities','rent'=>'invoices',_=>null,
    };
    if(table!=null&&id!=null&&app.find(table,id)==null)throw StateError('Record unavailable');
    if(route=='residentProofReview'&&id==null)throw StateError('Resident unavailable');
    if(propertyId!=null&&app.owner&&route!='community'){
      final property=app.find('properties',propertyId);
      if(property==null||property['archived']==true)throw StateError('PG unavailable');
      app.selectProperty(propertyId);
    }
    if(route=='rent'&&id!=null&&app.owner){
      final invoice=app.find('invoices',id);
      if(invoice!=null)app.selectPeriod('${invoice['period']}');
    }
    await app.api.request('/v3/read/alert/$alertId',method:'POST');
    try{await app.refreshNotifications();}catch(_){/* Opening the record still works if inbox refresh fails. */}
    if(!context.mounted||!active())return;
    await openPage(context,route,id:id,args:{
      if(propertyId!=null)'property_id':propertyId,
      if(raw!=null)'target_id':'$raw',
      if(route=='residentProofReview')'document_first':target['title']=='Resident ID proof submitted',
    });
  } catch (_) {
    if(context.mounted)feedback(context,'This notification is no longer available, or the record could not be opened. Refresh and try again.');
  }
}

class AppShell extends StatefulWidget {
  const AppShell({
    super.key
  });
  @override State<AppShell> createState()=>_AppShellState();
} class _AppShellState extends State<AppShell> with WidgetsBindingObserver {
  bool _permissionChecked = false;
  bool _permissionDialog = false;
  Timer? _inboxTimer;
  bool _inboxRefreshing=false,_inboxAgain=false;
  @override void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    StaySyncPush.opened.addListener(_openNotification);
    StaySyncPush.received.addListener(_refreshInbox);
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if(!mounted)return;
      if(AppScope.read(context).api.token!=null){
        _inboxTimer=Timer.periodic(const Duration(seconds:15),(_)=>_refreshInbox());
        _refreshInbox();
      }
      _checkPermission();_openNotification();
    });
  }
  @override void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    StaySyncPush.opened.removeListener(_openNotification);
    StaySyncPush.received.removeListener(_refreshInbox);
    _inboxTimer?.cancel();
    super.dispose();
  }
  @override void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {StaySyncPush.checkPermission();_refreshInbox();}
  }
  void _refreshInbox() {
    if(!mounted||WidgetsBinding.instance.lifecycleState!=AppLifecycleState.resumed)return;
    final app=AppScope.read(context);
    if(!app.signedIn||app.api.token==null)return;
    if(_inboxRefreshing){_inboxAgain=true;return;}
    unawaited(_readInbox(app));
  }
  Future<void> _readInbox(AppController app) async {
    _inboxRefreshing=true;
    try{
      await app.refreshNotifications();
    }catch(_){/* Keep the last verified inbox and retry on the next tick. */}
    finally{
      _inboxRefreshing=false;
      if(_inboxAgain){_inboxAgain=false;_refreshInbox();}
    }
  }
  void _openNotification() {
    if (!mounted || StaySyncPush.opened.value == null) return;
    final alertId=StaySyncPush.openedAlertId;
    StaySyncPush.openedAlertId=null;
    StaySyncPush.openedEntityId=null;
    StaySyncPush.opened.value=null;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if(mounted&&AppScope.read(context).signedIn){
        if(alertId!=null){openNotification(context,alertId);}
        else{openPage(context,'notifications');}
      }
    });
  }
  Future<void> _checkPermission() async {
    if (_permissionChecked || !mounted) return;
    _permissionChecked = true;
    final app = AppScope.read(context);
    if (!const {'resident','owner'}.contains(app.profile['role'])) return;
    await StaySyncPush.checkPermission(client:app.api);
    if (!mounted || !StaySyncPush.ready || StaySyncPush.status.value != 'denied') return;
    final prefs = await SharedPreferences.getInstance();
    final key = 'notification_reminder_${app.profile['id']}';
    final last = prefs.getInt(key) ?? 0;
    if (DateTime.now().millisecondsSinceEpoch - last < 86400000 || !mounted) return;
    await prefs.setInt(key, DateTime.now().millisecondsSinceEpoch);
    if (!mounted) return;
    _permissionDialog = true;
    try {
      final enable = await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(
        title:const Text('Enable notifications for a better experience'),
        content:const Text('Receive rent reminders, payment updates, PG announcements, support replies and important security alerts.'),
        actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Continue without notifications')),
          FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Enable notifications'))]));
      if (enable == true && mounted) await StaySyncPush.requestPermission();
    } finally { _permissionDialog = false; }
  }

  final GlobalKey _navKey=GlobalKey();
  int tab=0;
  final List<int> _history = [];
  final Set<String> _visited = {};
  bool _confirmingExit = false;
  Future<void> _back() async {
    if (_history.isNotEmpty) {
      setState(() => tab = _history.removeLast());
      return;
    }
    if (_confirmingExit) return;
    _confirmingExit = true;
    try {
      final exit = await showDialog<bool>(context: context, builder: (dialogContext) => AlertDialog(
        title: const Text('Exit Stay Sync?'),
        content: const Text('Do you want to close the application?'),
        actions: [TextButton(onPressed: () => Navigator.pop(dialogContext, false), child: const Text('Cancel')),
          TextButton(onPressed: () => Navigator.pop(dialogContext, true), child: const Text('Exit'))]));
      if (exit == true && mounted) await SystemNavigator.pop();
    } finally { _confirmingExit = false; }
  }

  bool refreshing=false;
  @override Widget build(BuildContext context){
    final app=AppScope.of(context);
    final owner=app.owner;
    final staff=app.staff;
    final destinations=staff?[
      'home',
      'complaints',
      'account'
    ]:owner?[
      'home',
      'tools',
      'community',
      'reports',
      'account'
    ]:[
      'home',
      'tools',
      'community',
      'account'
    ];
    if(tab>=destinations.length) { tab=0; _history.clear(); }
    _history.removeWhere((i) => i >= destinations.length);
    final page=destinations[tab];
    _visited.add(page);
    _visited.removeWhere((p)=>!destinations.contains(p));
    return PopScope(canPop: false, onPopInvokedWithResult: (didPop, result) { if (!didPop) _back(); },
    child: Scaffold(body:Column(children:[
      if (const {'resident','owner'}.contains(app.profile['role'])) ValueListenableBuilder<String>(valueListenable:StaySyncPush.status,builder:(context,status,_) {
        if (!StaySyncPush.ready || status != 'denied') return const SizedBox.shrink();
        return SafeArea(bottom:false,child:MaterialBanner(content:const Text('Notifications are off. Enable them to avoid missing important updates.'),actions:[TextButton(onPressed:() async { if (_permissionDialog) return; await StaySyncPush.requestPermission(); if (StaySyncPush.status.value == 'denied') await StaySyncPush.openSettings(); },child:const Text('Enable'))]));
      }),
      Expanded(child:app.error!=null?Center(child:Column(mainAxisSize:MainAxisSize.min,
      children:[
        Text(app.error!),
        TextButton(onPressed:()=>perform(context,
        app.refresh),
        child:const Text('Retry'))
      ])):IndexedStack(index:tab,children:[
        for(final destination in destinations) KeyedSubtree(key:ValueKey(destination),
          child:TickerMode(enabled:destination==page,child:_visited.contains(destination)?(destination=='home'?Dashboard(navKey:_navKey):pageFor(destination)):const SizedBox.shrink()))
      ]))
    ]),
    bottomNavigationBar:NavigationBar(key:_navKey,selectedIndex:tab,
    backgroundColor:Theme.of(context).brightness==Brightness.dark?Theme.of(context).scaffoldBackgroundColor:workspaceBackground,
    surfaceTintColor:Colors.transparent,
    animationDuration:Duration.zero,
    onDestinationSelected:(i)async{
      if (i != tab) setState(() { _history.add(tab); tab=i; });
      if(i==0&&!refreshing){
        setState(()=>refreshing=true);
        await perform(context,
        app.refresh);
        if(mounted)setState(()=>refreshing=false);
      }
    },
    destinations:[
      for(final route in destinations)NavigationDestination(icon:Icon(switch(route){
        'home'=>Icons.home_outlined,
        'tools'=>Icons.grid_view_outlined,
        'reports'=>Icons.bar_chart_outlined,
        'community'=>Icons.forum_outlined,
        'complaints'=>Icons.handyman_outlined,
        _=>Icons.person_outline
      }),
      label:tr(context,switch(route){
        'home'=>'Home',
        'tools'=>owner?'Manage':'Explore',
        'reports'=>'Reports',
        'community'=>'Community',
        'complaints'=>'Tasks',
        _=>owner?'Account':'Profile'
      }))
    ])));
  }
}
