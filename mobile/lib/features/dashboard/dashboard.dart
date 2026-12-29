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
      if(!app.owner&&!app.staff)TourStep(keys['complaints']!,'My complaints','Report an issue or follow its progress.'),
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
      LayoutBuilder(builder:(ctx,constraints){
        final theme=Theme.of(context);
        final single=constraints.maxWidth<270||MediaQuery.textScalerOf(context).scale(14)>21;
        final columns=single?1:constraints.maxWidth>=720?4:2;
        final tileWidth=(constraints.maxWidth-(columns-1)*10)/columns;
        Widget tile(String key,String title,IconData icon,VoidCallback action,{String? value,bool wide=false,Color? tint}){
          final color=tint??theme.colorScheme.primary;
          final content=SizedBox(width:wide?constraints.maxWidth:tileWidth,child:Card(
            margin:EdgeInsets.zero,elevation:0,clipBehavior:Clip.antiAlias,
            color:Color.alphaBlend(color.withValues(alpha:.065),theme.colorScheme.surface),
            shape:RoundedRectangleBorder(borderRadius:BorderRadius.circular(20),side:BorderSide(color:theme.colorScheme.outlineVariant)),
            child:InkWell(onTap:action,child:ConstrainedBox(constraints:BoxConstraints(minHeight:value==null?106:130),
              child:Padding(padding:const EdgeInsets.all(14),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
                Row(children:[Icon(icon,color:color,size:25),const Spacer(),Icon(Icons.arrow_outward,size:16,color:theme.colorScheme.onSurfaceVariant)]),
                const SizedBox(height:12),
                if(value!=null)...[Text(value,style:theme.textTheme.headlineSmall?.copyWith(fontWeight:FontWeight.w800)),const SizedBox(height:3)],
                Text(tr(context,title),style:theme.textTheme.titleSmall?.copyWith(fontWeight:FontWeight.w700)),
              ]))))));
          return keys.containsKey(key)?target(key,content):content;
        }
        final dashboardTiles = <Widget>[
          if(app.owner)tile('properties','Manage properties',Icons.home_work_outlined,()=>openPage(context,'properties')),
          if(app.profile['role']=='owner')tile('subscription','My Subscription',Icons.card_membership_outlined,()=>openPage(context,'ownerSubscription')),
          SizedBox(width:constraints.maxWidth,child:target('balance',app.staff?HeroCard(label:'Assigned maintenance requests',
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
      child:Text(tr(context,'View rent & payment →')))))),
          if(app.owner)...[
            tile('dues','Rent pending',Icons.schedule,()=>openPage(context,'dues'),value:showRent?inr(billed-collected):'₹ •••••'),
            tile('rooms','Vacant beds',Icons.bed_outlined,()=>openPage(context,'rooms'),value:'${(beds-residents.where((r)=>'${r['room']}'.isNotEmpty).length).clamp(0,beds)}'),
            tile('residents','Residents',Icons.people_outline,()=>openPage(context,'residents'),value:'${residents.length}'),
            tile('complaints','Open issues',Icons.handyman_outlined,()=>openPage(context,'complaints'),value:'$issues'),
            if(shortStayEnabled&&app.profile['role']=='owner')tile('shortStay','Short stays',Icons.calendar_month_outlined,()=>openPage(context,'shortStay')),
          ],
          if(!app.owner&&!app.staff)...[
            tile('accommodation','My accommodation',Icons.bed_outlined,()=>openPage(context,'accommodation'),wide:true),
            tile('verification','Resident verification',Icons.badge_outlined,()=>openPage(context,'identityProof')),
            tile('complaints','My complaints',Icons.handyman_outlined,()=>openPage(context,'complaints'),value:'$issues'),
          ],
          if(const {'owner','resident'}.contains(app.profile['role']))tile('polls','Food polls',Icons.restaurant_outlined,()=>openPage(context,'mealPolls')),
          if(app.profile['role']=='resident')tile('chat','Chat with PG owner',Icons.chat_outlined,()=>openPage(context,'privateChat')),
          if(const {'owner','manager','resident'}.contains(app.profile['role']))tile('reviews',app.profile['role']=='resident'?'Review your PG':'Property reviews',Icons.reviews_outlined,()=>Navigator.of(context).push(MaterialPageRoute(builder:(_)=>const PropertyReviewsPage()))),
          if(!app.staff)tile('community','Community',Icons.forum_outlined,()=>openPage(context,'community')),
        ];

        // Release 6045: Resident-only equal-height dashboard rows.
        if (!app.owner && !app.staff &&
            app.profile['role'] == 'resident') {
          final shortcuts = dashboardTiles.skip(2).toList();

          return Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              dashboardTiles[0],
              const SizedBox(height: 10),
              dashboardTiles[1],
              for (var start = 0;
                  start < shortcuts.length;
                  start += columns) ...[
                const SizedBox(height: 10),
                if (columns == 1)
                  shortcuts[start]
                else
                  IntrinsicHeight(
                    child: Row(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        for (var offset = 0;
                            offset < columns;
                            offset++) ...[
                          if (offset > 0)
                            const SizedBox(width: 10),
                          Expanded(
                            child: start + offset < shortcuts.length
                                ? shortcuts[start + offset]
                                : const SizedBox.shrink(),
                          ),
                        ],
                      ],
                    ),
                  ),
              ],
            ],
          );
        }

        return Wrap(
          spacing: 10,
          runSpacing: 10,
          children: dashboardTiles,
        );
      }),
      target('notices',SectionTitle('Announcements',action:app.staff?null:()=>openPage(context,'announcements'))),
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
  }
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
          Wrap(spacing:12,runSpacing:0,children:[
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
