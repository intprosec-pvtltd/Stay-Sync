import 'stay_sync_ai_mark.dart';
import 'dart:async';
import 'home_tour.dart';
import '../../core/localization.dart';
import 'package:flutter/material.dart';
import '../../app/controller.dart';
import '../../app/router.dart';
import '../../core/design.dart';
import '../../core/app_theme.dart';
import '../management/property_reviews.dart';
String comeinGreeting(DateTime now) {
  final hour = now.hour;
  if (hour < 12) return 'Good morning';
  if (hour < 17) return 'Good afternoon';
  return 'Good evening';
}
class Dashboard extends StatefulWidget {
  const Dashboard({
    super.key,this.forceGuide=false,this.navKey
  });
  final bool forceGuide;
  final GlobalKey? navKey;
  @override State<Dashboard> createState() => _DashboardState();
}
class _DashboardState extends State<Dashboard> {
  bool showRent = true;
  final keys=<String,GlobalKey>{for(final name in ['notifications','guide','copilot','verification','properties','subscription','reviews','polls','chat','balance','dues','rooms','residents','complaints','notices'])name:GlobalKey()};
  bool running=false;
  Timer? timer;
  bool guideScheduled=false;
  @override void didChangeDependencies(){
    super.didChangeDependencies();
    final profile=AppScope.of(context).profile;
    if(guideScheduled||(!widget.forceGuide&&(profile['tenant']?['id']==null||profile['id']==null)))return;
    guideScheduled=true;
    timer=Timer(const Duration(seconds:2),()=>autoGuide(0));
  }
  @override void dispose(){timer?.cancel();super.dispose();}
  Future<void> autoGuide(int attempt)async{
    if(!mounted)return;
    if(ModalRoute.of(context)?.isCurrent!=true||!TickerMode.valuesOf(context).enabled){if(attempt<12)timer=Timer(const Duration(seconds:2),()=>autoGuide(attempt+1));return;}
    final app=AppScope.read(context);
    try {
      final generation=app.sessionGeneration;
      final seen=await app.hasSeenHomeTour();
      if(!mounted||!app.signedIn||app.sessionGeneration!=generation)return;
      if(ModalRoute.of(context)?.isCurrent!=true||!TickerMode.valuesOf(context).enabled){
        if(attempt<12)timer=Timer(const Duration(seconds:2),()=>autoGuide(attempt+1));
        return;
      }
      if(widget.forceGuide||!seen){await guide();}
      else if(app.profile['home_tour_seen']!=true){await app.markHomeTourSeen();}
    }catch(_){}
  }
  Future<void> guide()async{
    if(running||!mounted)return;
    running=true;
    final app=AppScope.read(context);
    final generation=app.sessionGeneration;
    final steps=<TourStep>[
      TourStep(keys['notifications']!,'Notifications','Read alerts and important PG updates.'),
      TourStep(keys['guide']!,'Home tour','Restart this walkthrough whenever you need help.'),
      TourStep(keys['copilot']!,'Stay Sync AI','Tap the Stay Sync AI icon to ask questions. Drag it anywhere on Home to move it.'),
      if(!app.owner&&!app.staff)TourStep(keys['verification']!,'Identity proof','Submit or check your photo and identity document.'),
      if(app.owner)TourStep(keys['properties']!,'Manage properties','Add or edit your PG locations and view rooms.'),
      if(app.profile['role']=='owner')TourStep(keys['subscription']!,'My subscription','Check your plan and billing status.'),
      if(!app.staff)TourStep(keys['reviews']!,'Property reviews','View or submit accommodation feedback.'),
      if(const {'owner','resident'}.contains(app.profile['role']))TourStep(keys['polls']!,'Food polls','Vote on meals or prepare for resident headcounts.'),
      if(app.profile['role']=='resident')TourStep(keys['chat']!,'Private chat','Message your PG owner directly.'),
      TourStep(keys['balance']!,app.staff?'Tasks':app.owner?'Rent collected':'Rent balance',app.staff?'Open assigned maintenance tasks.':app.owner?'Review collected rent, expenses and reports. Tap the eye to hide amounts.':'View outstanding rent and payment options.'),
      if(app.owner)...[
        TourStep(keys['dues']!,'Rent pending','Review outstanding invoices and collections.'),
        TourStep(keys['rooms']!,'Vacant beds','Open rooms and check capacity.'),
        TourStep(keys['residents']!,'Residents','Manage resident details and access.'),
        TourStep(keys['complaints']!,'Open issues','Review and update maintenance requests.'),
      ],
      TourStep(keys['notices']!,'Announcements','Tap a notice to view the full update.'),
      if(widget.navKey!=null)TourStep(widget.navKey!,'Navigation',app.staff?'Home, Tasks and Profile.':app.owner?'Home, Manage, Community, Reports and Account.':'Home, Explore, Community and Profile.'),
    ];
    try{
      // Mark before the overlay opens, including Skip, Back and interrupted sessions.
      await app.markHomeTourSeen();
      if(mounted&&app.signedIn&&app.sessionGeneration==generation)await presentHomeTour(context,steps);
    }finally{running=false;}
  }
  Widget target(String name,Widget child)=>KeyedSubtree(key:keys[name],child:child);

  @override Widget build(BuildContext context){
    final app=AppScope.of(context);
    final inv=app.rows('invoices').where((i)=>!app.owner||i[
      'period'
    ]==app.period).toList();
    final billed=inv.fold<double>(0,
    (s,
    r)=>s+amount(r[
      'amount'
    ])),
    collected=inv.fold<double>(0,
    (s,
    r)=>s+amount(r[
      'paid'
    ]));
    final expenses=app.rows('expenses').where((e)=>e[
      'period'
    ]==app.period).fold<double>(0,
    (s,
    r)=>s+amount(r[
      'amount'
    ]));
    final residents=app.rows('residents').where((r)=>r['is_active']!=false&&r['property_id']!=-1).toList(),
    rooms=app.rows('rooms');
    final beds=rooms.fold<int>(0,
    (s,
    r)=>s+((r[
      'beds'
    ]as num?)?.toInt()??0));
    final issues=app.rows('complaints').where((r)=>r[
      'status'
    ]!='resolved').length;
    return PageBody(title:'',homeHeader:true,eager:true,notificationKey:keys['notifications'],
    refresh:app.refresh,
    floatingPreferenceKey:'stay_sync_ai_position_v1:${app.api.baseUrl}:${app.profile['tenant']?['id']}:${app.profile['id']}',
    floatingActionButton:FloatingActionButton(
      key:keys['copilot'],
      heroTag:null,
      tooltip:'Stay Sync AI',
      shape:const CircleBorder(),
      backgroundColor:Theme.of(context).colorScheme.surface,
      elevation:3,
      onPressed:()=>openPage(context,'copilot'),
      child:const StaySyncAiMark(size:37),
    ),
    actions:[
      if(widget.forceGuide)IconButton(tooltip:'Back',onPressed:()=>Navigator.maybePop(context),icon:const Icon(Icons.close)),
      target('guide',IconButton(tooltip:'Home tour',icon:const Icon(Icons.flag_outlined),onPressed:guide)),
    ],
    children:[
      const Center(child:OfficialBrand(width:155)),
      if(!app.owner)Text(app.staff?tr(context,'YOUR ASSIGNED WORK'):tr(context,'WELCOME HOME'),
      style:TextStyle(color:secondaryText(context),
      fontSize:12,
      letterSpacing:1.0,
      fontWeight:FontWeight.w800)),
      const SizedBox(height:7),
      Text('${tr(context,comeinGreeting(DateTime.now()))}, ${'${app.profile['name']}'.split(' ').first}.',
      style:const TextStyle(fontSize:27,
      fontWeight:FontWeight.w900)),
      const SizedBox(height:7),
      if(!app.owner)Text('${app.profile['tenant']?['name']} · ${app.profile['room']??'Room not assigned'}',
      style:TextStyle(fontSize:14,
      color:secondaryText(context))),
      const SizedBox(height:14),
      if(!app.staff) LayoutBuilder(builder:(ctx,constraints){
        final columns=constraints.maxWidth>=660?3:2;
        final tileWidth=(constraints.maxWidth-(columns-1)*10)/columns;
        Widget tile(String key,String title,IconData icon,VoidCallback action)=>target(key,SizedBox(width:tileWidth,child:Card(
          margin:EdgeInsets.zero,clipBehavior:Clip.antiAlias,elevation:0,
          shape:RoundedRectangleBorder(borderRadius:BorderRadius.circular(18),side:BorderSide(color:Theme.of(context).colorScheme.outlineVariant)),
          child:InkWell(onTap:action,child:ConstrainedBox(constraints:const BoxConstraints(minHeight:108),child:Padding(padding:const EdgeInsets.all(14),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
            Icon(icon,size:28,color:Theme.of(context).colorScheme.primary),const SizedBox(height:10),
            Text(tr(context,title),style:const TextStyle(fontWeight:FontWeight.w700,fontSize:14)),
          ])))))));
        return Wrap(spacing:10,runSpacing:10,children:[
          if(!app.owner)tile('verification','Resident verification',Icons.badge_outlined,()=>openPage(context,'identityProof')),
          if(app.owner)tile('properties','Manage properties',Icons.home_work_outlined,()=>openPage(context,'properties')),
          if(app.profile['role']=='owner')tile('subscription','My Subscription',Icons.card_membership_outlined,()=>openPage(context,'ownerSubscription')),
          if(const {'owner','manager','resident'}.contains(app.profile['role']))tile('reviews',app.profile['role']=='resident'?'Review your PG':'Property reviews',Icons.reviews_outlined,()=>Navigator.of(context).push(MaterialPageRoute(builder:(_)=>const PropertyReviewsPage()))),
          if(const {'owner','resident'}.contains(app.profile['role']))tile('polls','Food polls',Icons.restaurant_outlined,()=>openPage(context,'mealPolls')),
          if(app.profile['role']=='resident')tile('chat','Chat with PG owner',Icons.chat_outlined,()=>openPage(context,'privateChat')),
        ]);
      }),
      const SizedBox(height:14),
      target('balance',app.staff?HeroCard(label:'Assigned maintenance requests',
      value:'$issues',
      detail:'Keep residents informed with progress updates.',
      child:FilledButton.tonal(onPressed:()=>openPage(context,
      'complaints'),
      child:const Text('View tasks'))):HeroCard(label:app.owner?'Rent collected':'Your rent balance',
      value:app.owner && !showRent ? '₹ •••••' : inr(app.owner?collected:billed-collected),
      detail:app.owner?'${billed==0?0:(collected/billed*100).round()}% collected · ${showRent?inr(billed-collected):'₹ •••••'} outstanding':tr(context,inv.isEmpty?'No invoices yet':'Pay directly to your PG owner'),
      trailing:app.owner?IconButton(tooltip:showRent?'Hide financial amounts':'Show financial amounts',
        onPressed:()=>setState(()=>showRent=!showRent),
        icon:Icon(showRent?Icons.visibility_off_outlined:Icons.visibility_outlined,color:Colors.white)):null,
      child:app.owner?Column(children:[
        LinearProgressIndicator(value:billed==0?0:(collected/billed).clamp(0,
        1).toDouble(),
        minHeight:7,
        color:blush,
        backgroundColor:Colors.white24,
        borderRadius:BorderRadius.circular(8)),
        const SizedBox(height:15),
        Row(children:[
          Expanded(child:Text('Expenses\n${showRent?inr(expenses):'₹ •••••'}',
          style:const TextStyle(color:Colors.white,
          fontSize:12))),
          Expanded(child:Text('Net cashflow\n${showRent?inr(collected-expenses):'₹ •••••'}',
          style:const TextStyle(color:Colors.white,
          fontSize:12))),
          TextButton(onPressed:()=>openPage(context,
          'reports'),
          child:Text(tr(context,'View →'),
          style:TextStyle(color:Colors.white)))
        ])
      ]):FilledButton.tonal(onPressed:()=>openPage(context,
      'rent'),
      child:Text(tr(context,'View rent & payment →'))))),
      if(app.owner)Wrap(spacing:12,
      runSpacing:12,
      children:[
        _metric(context,
        'Rent pending',
        showRent?inr(billed-collected):'₹ •••••',
        Icons.schedule,
        'dues'),
        _metric(context,
        'Vacant beds',
        '${(beds-residents.where((r)=>'${r['room']}'.isNotEmpty).length).clamp(0,beds)}',
        Icons.bed_outlined,
        'rooms'),
        _metric(context,
        'Residents',
        '${residents.length}',
        Icons.people_outline,
        'residents'),
        _metric(context,
        'Open issues',
        '$issues',
        Icons.handyman_outlined,
        'complaints')
      ]),
      target('notices',const SectionTitle('Announcements')),
      for(final n in app.rows('notices').where((n)=>n[
        'status'
      ]!='archived').take(2))Surface(onTap:()=>openPage(context,
      'postDetail',
      id:n[
        'id'
      ] as int),
      child:Column(crossAxisAlignment:CrossAxisAlignment.start,
      children:[
        Text('${n['title']}',
        style:const TextStyle(fontWeight:FontWeight.w800)),
        const SizedBox(height:8),
        Text('${n['body']}',
        maxLines:2,
        overflow:TextOverflow.ellipsis,
        style:TextStyle(fontSize:12,
        color:secondaryText(context)))
      ])),
      if(app.rows('notices').isEmpty)const EmptyState('No announcements yet.')
    ]);
  } Widget _metric(BuildContext context,
  String label,
  String value,
  IconData icon,
  String route)=>target(route,SizedBox(width:MediaQuery.sizeOf(context).width<350 || MediaQuery.textScalerOf(context).scale(14)>19 ? MediaQuery.sizeOf(context).width-36 : (MediaQuery.sizeOf(context).width-48)/2,
  child:Surface(onTap:()=>openPage(context,
  route),
  child:Column(crossAxisAlignment:CrossAxisAlignment.start,
  children:[
    Icon(icon,
    color:Theme.of(context).colorScheme.primary),
    const SizedBox(height:14),
    Text(value,
    style:const TextStyle(fontWeight:FontWeight.w900,
    fontSize:21)),
    const SizedBox(height:4),
    Text(tr(context,label),
    style:TextStyle(color:secondaryText(context),
    fontSize:13))
  ]))));
} class FeatureMenu extends StatelessWidget {
  const FeatureMenu({
    super.key
  });
  @override Widget build(BuildContext context){
    final app=AppScope.of(context);
    final entries=app.owner? <(String,
    String,
    IconData)>[
      ('properties',
      'Properties',
      Icons.apartment_outlined),
      ('rooms',
      'Rooms & beds',
      Icons.bed_outlined),
      ('residents',
      'Residents',
      Icons.people_outline),
      ('dues',
      'Dues & collections',
      Icons.payments_outlined),
      ('payments',
      'Payment verification',
      Icons.verified_outlined),
      ('expenses',
      'Expenses',
      Icons.trending_up),
      ('reports',
      'Reports & analytics',
      Icons.bar_chart),
      ('staff',
      'Team & staff',
      Icons.badge_outlined),
      if(shortStayEnabled && app.profile['role']=='owner')('shortStay','Short Stay Requests',Icons.calendar_month_outlined),
      ('booking',
      'Bookings & allocation',
      Icons.book_online_outlined),
      ('paymentMethods',
      'UPI & bank details',
      Icons.account_balance_outlined),
      if(app.profile['role']=='owner')(
      'ownerSubscription',
      'My subscription',
      Icons.receipt_long_outlined)
    ]:<(String,
    String,
    IconData)>[
      ('rent',
      'My rent & receipts',
      Icons.receipt_long_outlined),
      ('accommodation',
      'My accommodation',
      Icons.home_outlined)
    ];
    entries.addAll([
      ('complaints',
      app.owner?'Complaints':'My complaints',
      Icons.handyman_outlined),
      ('facilities',
      'Facility outages',
      Icons.water_drop_outlined),
      ('announcements',
      'Announcements',
      Icons.campaign_outlined),
      ('meals',
      'Food menu',
      Icons.restaurant_outlined),
      ('community',
      'Community chat',
      Icons.forum_outlined),
      ('account',
      'Profile & settings',
      Icons.settings_outlined)
    ]);
    return Scaffold(
      backgroundColor:Theme.of(context).brightness==Brightness.dark?Theme.of(context).scaffoldBackgroundColor:workspaceBackground,
      appBar:workspaceAppBar(context,app.owner?'Manage':'Explore'),
      body:SafeArea(top:false,bottom:false,child:LayoutBuilder(builder:(context,constraints){
        final columns=constraints.maxWidth>=700?3:2;
        final width=(constraints.maxWidth-36-(columns-1)*12)/columns;
        return ListView(padding:const EdgeInsets.fromLTRB(18,18,18,24),children:[
          Text(tr(context,app.owner?'Manage your PG':'My PG Life'),style:Theme.of(context).textTheme.headlineSmall?.copyWith(fontWeight:FontWeight.w800)),
          const SizedBox(height:16),
          if(!app.owner&&!app.staff) ...[
            for(final e in entries)Surface(onTap:()=>openPage(context,e.$1),child:ListTile(
              contentPadding:EdgeInsets.zero,leading:Icon(e.$3,color:Theme.of(context).colorScheme.primary,size:26),
              title:Text(tr(context,e.$2),style:const TextStyle(fontWeight:FontWeight.w700)),trailing:const Icon(Icons.chevron_right))),
          ]else Wrap(spacing:12,runSpacing:0,children:[
            for(final e in entries)SizedBox(width:width,child:Surface(onTap:()=>openPage(context,e.$1),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
              Icon(e.$3,color:Theme.of(context).colorScheme.primary,size:27),
              const SizedBox(height:14),
              Text(tr(context,e.$2),style:const TextStyle(fontWeight:FontWeight.w800,fontSize:13)),
              const SizedBox(height:4),
              const Icon(Icons.chevron_right,size:16)
            ])))
          ])
        ]);
      })));
  }
}
