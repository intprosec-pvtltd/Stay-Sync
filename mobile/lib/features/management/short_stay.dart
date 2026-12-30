import 'package:pg_resident/core/design.dart';
import '../../core/managed_dialog.dart';
import '../../core/direct_payment_card.dart';
import '../../core/password_policy.dart';
import '../../core/session_manager.dart';
import 'dart:async';
import 'package:flutter/material.dart';
import '../../app/controller.dart';
import '../../core/api_client.dart';

String _money(dynamic value) => '₹${((value as num? ?? 0)/100).toStringAsFixed(2)}';
String _rupees(dynamic value)=>((value as num? ?? 0)/100).toStringAsFixed(2);
int? _paise(dynamic value){final raw='$value'.trim();if(!RegExp(r'^\d+(\.\d{1,2})?$').hasMatch(raw))return null;final parts=raw.split('.');final whole=int.tryParse(parts.first);if(whole==null||whole>10000000)return null;return whole*100+(parts.length==2?int.parse(parts[1].padRight(2,'0')):0);}
int _depositLimit(Map b){final value=b['refundable_deposit'];if(value is num)return value.toInt();if(b['status']!='completed')return 0;final paid=(b['paid'] as num? ?? 0).toInt(),refunded=(b['refunded'] as num? ?? 0).toInt(),deposit=(b['deposit'] as num? ?? 0).toInt(),total=(b['total'] as num? ?? 0).toInt();return (paid-refunded-(total-deposit)).clamp(0,(deposit-refunded).clamp(0,deposit)).toInt();}
int _cancellationLimit(Map b)=>['cancelled','rejected','no_show'].contains(b['status'])?((b['paid'] as num? ?? 0)-(b['refunded'] as num? ?? 0)).clamp(0,1000000000).toInt():0;

Future<Map<String,dynamic>?> _fields(BuildContext context,String title,Map<String,String> initial,{Set<String> numbers=const {},Set<String> secret=const {}}) async {
  final controllers=initial.map((k,v)=>MapEntry(k,TextEditingController(text:v)));
  final result=await showManagedDialog<Map<String,dynamic>>(context:context,builder:(ctx)=>AlertDialog(title:Text(title),content:SingleChildScrollView(child:Column(mainAxisSize:MainAxisSize.min,children:[for(final e in controllers.entries)TextField(controller:e.value,obscureText:secret.contains(e.key),keyboardType:numbers.contains(e.key)?TextInputType.number:TextInputType.text,decoration:InputDecoration(labelText:e.key))])),actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,controllers.map((k,c)=>MapEntry(k,numbers.contains(k)?int.tryParse(c.text):c.text.trim()))),child:const Text('Continue'))]));
  for(final c in controllers.values){c.dispose();}return result;
}
class ShortStayOwnerPage extends StatefulWidget {
  const ShortStayOwnerPage({super.key,this.bookingId});
  final String? bookingId;
  @override State<ShortStayOwnerPage> createState()=>_ShortStayOwnerPageState();
}
class _ShortStayOwnerPageState extends State<ShortStayOwnerPage>{
  List rooms=[],bookings=[],properties=[];bool busy=false,moreHistory=true;String? error;
  @override void initState(){super.initState();WidgetsBinding.instance.addPostFrameCallback((_){if(mounted)load();});}
  Future<void> load({String? path,String method='POST',Map<String,dynamic>? body})async{
    if(busy)return;setState((){busy=true;error=null;});final api=AppScope.read(context).api;
    try{if(path!=null)await api.request(path,method:method,body:body);final r=await api.request('/v3/short-stay/rooms') as Map;final b=widget.bookingId==null?await api.request('/v3/short-stay/bookings') as List:[await api.request('/v3/short-stay/bookings/${Uri.encodeComponent(widget.bookingId!)}/notification-target')];if(mounted)setState((){rooms=r['rooms'] as List;properties=r['properties'] as List? ?? [];bookings=b;moreHistory=b.length==500;if(widget.bookingId!=null&&b.isNotEmpty){final status=b.first['status'];filter=status=='requested'?0:const ['approved','checked_in','checkout_requested'].contains(status)?1:2;}});}catch(e){if(mounted)setState(()=>error='$e');}finally{if(mounted)setState(()=>busy=false);}
  }
  Future<void> configure(Map property)async{
    final settings=property['settings'] as Map? ?? {};
    final data=await showDialog<Map<String,dynamic>>(context:context,builder:(_)=>_PropertyStayRatesDialog(settings:settings,propertyName:'${property['property_name']}'));
    if(data!=null&&mounted)await load(path:'/v3/short-stay/properties/${property['property_id']}/rates',method:'PUT',body:data);
  }
  Future<void> review(Map b)async{
    if(busy)return;
    setState((){busy=true;error=null;});
    final api=AppScope.read(context).api;
    Map? availability;
    try{availability=await api.request('/v3/short-stay/bookings/${b['id']}/availability') as Map;}
    catch(e){if(mounted)setState(()=>error='$e');}
    finally{if(mounted)setState(()=>busy=false);}
    if(!mounted||availability==null)return;
    final canApprove=availability['available']==true;
    final reason='${availability['reason']}';
    final choice=await showDialog<String>(context:context,builder:(ctx)=>AlertDialog(
      title:const Text('Review incoming request'),
      content:Text('$reason\nRoom: ${b['room_name']}\n${b['arrival']} → ${b['departure']}\nGuests: ${b['guests']} · ${b['food']==true?'With food':'Without food'}\nTotal: ${_money(b['total'])} (including deposit ${_money(b['deposit'])})\nApproval rechecks availability and sends a guest invitation.'),
      actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Cancel')),TextButton(onPressed:()=>Navigator.pop(ctx,'reject'),child:const Text('Reject')),FilledButton(onPressed:canApprove?()=>Navigator.pop(ctx,'approve'):null,child:const Text('Approve'))]));
    if(choice==null||!mounted)return;
    final response=await _fields(context,'${choice=='approve'?'Approval':'Rejection'} response to guest',{'response_note':''});
    if(response!=null&&mounted)await load(path:'/v3/short-stay/bookings/${b['id']}/action',body:{'action':choice,...response});
  }
  Future<void> action(Map b,String action)async{
    Map<String,dynamic> data={'action':action};
    final isRefund=action=='refund'||action=='cancellation_refund';
    if(action=='payment'||isRefund){
      final limit=action=='refund'?_depositLimit(b):action=='cancellation_refund'?_cancellationLimit(b):((b['total'] as num? ?? 0)-(b['paid'] as num? ?? 0)+(b['refunded'] as num? ?? 0)).clamp(0,1000000000).toInt();
      if(limit<=0){setState(()=>error='No amount is available for this action.');return;}
      final fields=await _fields(context,action=='refund'?'Record deposit refund · max ${_money(limit)}':action=='cancellation_refund'?'Record cancellation refund · max ${_money(limit)}':'Record payment · balance ${_money(limit)}',{'Amount (₹)':isRefund?_rupees(limit):'','Transaction reference':'',if(action=='cancellation_refund')'Cancellation reason':''});
      if(fields==null||!mounted)return;final amount=_paise(fields['Amount (₹)']);final ref='${fields['Transaction reference']??''}'.trim();final reason='${fields['Cancellation reason']??''}'.trim();
      if(amount==null||amount<=0||amount>limit||ref.isEmpty||(action=='cancellation_refund'&&reason.length<8)){setState(()=>error='Enter an amount within ${_money(limit)}, an actual transaction reference, and cancellation reason where required.');return;}
      data.addAll({'amount':amount,'reference':ref,if(action=='cancellation_refund')'response_note':reason});
    }
    if(!mounted)return;
    final confirmed=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:Text(_actionLabel(action)),content:Text(isRefund?'Confirm that the refund has already been transferred. Completed stays only return the collected refundable deposit. This action records the refund; it does not send money.':action=='payment'?'Confirm actual payment received. This records the transaction only.':action=='approve_extension'?'Confirm extra stay charges of ${_money(b['extension_amount'])}.':action=='approve_meals'?'Approve the requested meal charge of ${_money(b['meal_upgrade']?['amount'])}.':action=='reset_guest_access'?'Send a new one-time code to the booked guest email. The current password remains valid until the guest uses the code to reset it.':action=='check_in'?'Confirm arrival and verified deposit collection.':action=='check_out'?'Full payment must be recorded. Guest access ends immediately. Record the actual deposit refund afterwards.':'Confirm this booking action?'),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Confirm'))]));
    if(confirmed==true&&mounted)await load(path:'/v3/short-stay/bookings/${b['id']}/action',body:data);
  }
  String _actionLabel(String a)=>switch(a){'refund'=>'Record deposit refund','cancellation_refund'=>'Record cancellation refund','payment'=>'Record payment','check_in'=>'Check in','check_out'=>'Complete checkout','invite'=>'Resend invitation','reset_guest_access'=>'Reset guest password',_=>a.replaceAll('_',' ')};
  Future<void> messages(Map b)async{
    final api=AppScope.read(context).api;
    await Navigator.of(context).push(MaterialPageRoute(builder:(_)=>_StayConversationPage(api:api,booking:b,owner:true)));
    if(mounted)load();
  }
  Future<void> activity(Map b)async{
    final api=AppScope.read(context).api;
    try{final rows=await api.request('/v3/short-stay/bookings/${b['id']}/activity') as List;if(!mounted)return;await showDialog<void>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Booking activity & transactions'),content:SizedBox(width:double.maxFinite,child:ListView(shrinkWrap:true,children:[for(final a in rows)ListTile(title:Text('${a['action']}'.replaceAll('_',' ')),subtitle:Text('${_chatTime(a['created'])}\n${a['detail']??''}'))])),actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Close'))]));}catch(e){if(mounted)setState(()=>error='$e');}
  }
  List<String> actions(Map b)=>switch(b['status']){'requested'=>[],'approved'=>[b['guest_activated']==true?'reset_guest_access':'invite','check_in',if((b['balance'] as num? ?? 0)>0)'payment','cancel','no_show'],'checked_in'=>[b['guest_activated']==true?'reset_guest_access':'invite',if((b['balance'] as num? ?? 0)>0)'payment','check_out',if('${b['extension']??''}'.isNotEmpty)...['approve_extension','reject_extension'],if(b['meal_upgrade']?['status']=='pending')...['approve_meals','reject_meals']],'checkout_requested'=>[b['guest_activated']==true?'reset_guest_access':'invite',if((b['balance'] as num? ?? 0)>0)'payment','check_out'],'completed'=>[if(_depositLimit(b)>0)'refund'],'cancelled'||'no_show'||'rejected'=>[if(_cancellationLimit(b)>0)'cancellation_refund'],_=>[]};
  Widget bookingCard(Map b)=>Card(clipBehavior:Clip.antiAlias,child:ExpansionTile(
    initiallyExpanded:widget.bookingId==b['id'],
    tilePadding:const EdgeInsets.symmetric(horizontal:16,vertical:6),childrenPadding:const EdgeInsets.fromLTRB(16,0,16,16),
    title:Text('${b['name']} · ${b['room_name']}',style:const TextStyle(fontWeight:FontWeight.w700)),
    subtitle:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[Text('${b['property_name']} · ${b['arrival']} → ${b['departure']}'),const SizedBox(height:4),Chip(label:Text(_status(b['status'])),visualDensity:VisualDensity.compact)]),
    children:[_value('Accommodation & meals',_money((b['total'] as num? ?? 0)-(b['deposit'] as num? ?? 0))),_value('Refundable deposit',_money(b['deposit'])),_value('Booking total',_money(b['total'])),_value('Paid',_money(b['paid'])),_value('Refunded',_money(b['refunded'])),_value('Balance',_money(b['balance'])),if(b['status']=='completed')_value('Deposit still refundable',_money(_depositLimit(b))),
      const Divider(),Text('Guests: ${b['guests']} · ${b['food']==true||b['meal_upgrade']?['status']=='approved'?'Meals included':'No meals'}'),if(b['meal_upgrade']!=null)_value('Meal add-on (${b['meal_upgrade']['status']})',_money(b['meal_upgrade']['amount'])),if(b['extension_amount']!=null)_value('Extension charge',_money(b['extension_amount'])),if(b['status']=='approved')_value('Deposit due before check-in',_money(b['deposit_due'])),Text('Invitation: ${b['email_status']} · ${b['email']}'),if(b['overdue']==true)_notice(context,'Departure overdue'),if('${b['response_note']??''}'.isNotEmpty)_notice(context,'Owner response: ${b['response_note']}'),
      if(b['status']=='requested')SizedBox(width:double.infinity,child:FilledButton.icon(onPressed:busy?null:()=>review(b),icon:const Icon(Icons.fact_check_outlined),label:const Text('Check availability & respond'))),
      Wrap(spacing:8,runSpacing:8,children:[OutlinedButton.icon(onPressed:busy?null:()=>messages(b),icon:const Icon(Icons.chat_outlined),label:const Text('Conversation')),OutlinedButton(onPressed:busy?null:()=>activity(b),child:const Text('Activity & transactions')),
      for(final a in actions(b))OutlinedButton(onPressed:busy?null:()=>action(b,a),child:Text(_actionLabel(a)))]) ]));
  Future<void> olderBookings()async{if(busy||!moreHistory)return;setState(()=>busy=true);try{final rows=await AppScope.read(context).api.request('/v3/short-stay/bookings?offset=${bookings.length}&limit=500') as List;if(mounted)setState((){bookings=[...bookings,...rows.where((r)=>!bookings.any((b)=>b['id']==r['id']))];moreHistory=rows.length==500;});}catch(e){if(mounted)setState(()=>error='$e');}finally{if(mounted)setState(()=>busy=false);}}
  int filter=0;
  @override Widget build(BuildContext context){final incoming=bookings.where((b)=>b['status']=='requested').toList();final current=bookings.where((b)=>['approved','checked_in','checkout_requested'].contains(b['status'])).toList();final history=bookings.where((b)=>!['requested','approved','checked_in','checkout_requested'].contains(b['status'])).toList();final vacant=rooms.fold<int>(0,(sum,r)=>sum+((r['settings']?['available_beds_today'] as num?)?.toInt()??0));final cleaning=rooms.where((r)=>r['settings']?['cleaning']==true).length;final active=bookings.where((b)=>['checked_in','checkout_requested'].contains(b['status'])).length;return Scaffold(appBar:AppBar(title:const Text('Short Stay'),actions:[IconButton(onPressed:busy?null:()=>load(),icon:const Icon(Icons.refresh))]),body:RefreshIndicator(onRefresh:()=>load(),child:ListView(padding:const EdgeInsets.all(16),children:[
    if(busy)const LinearProgressIndicator(),if(error!=null)_notice(context,error!,error:true),

    GridView.count(crossAxisCount:2,shrinkWrap:true,physics:const NeverScrollableScrollPhysics(),crossAxisSpacing:8,mainAxisSpacing:8,childAspectRatio:1.65,children:[_stat('Requests',incoming.length,Icons.pending_actions),_stat('Active guests',active,Icons.people_outline),_stat('Available beds',vacant,Icons.bed_outlined),_stat('Cleaning required',cleaning,Icons.cleaning_services_outlined)]),const SizedBox(height:14),
    CompactFilter<int>(label:'Short Stay view',value:filter,options:const [0,1,2,3],labelFor:(v)=>const ['Requests','Active stays','History','Availability'][v],onChanged:(v)=>setState(()=>filter=v)),const SizedBox(height:12),
    if(filter==3)...[for(final p in properties)propertyCard(p),if(properties.isEmpty)const ListTile(title:Text('No properties yet'))]else...[Text(['Incoming requests','Confirmed & active stays','Booking history'][filter],style:Theme.of(context).textTheme.titleLarge),if((filter==0?incoming:filter==1?current:history).isEmpty)const Card(child:ListTile(leading:Icon(Icons.event_available),title:Text('Nothing in this category'))),for(final b in (filter==0?incoming:filter==1?current:history))bookingCard(b),if(moreHistory)OutlinedButton(onPressed:busy?null:olderBookings,child:const Text('Load older bookings'))],
  ])));}
  Widget _stat(String label,int count,IconData icon)=>Card(child:Padding(padding:const EdgeInsets.all(10),child:Column(crossAxisAlignment:CrossAxisAlignment.start,mainAxisAlignment:MainAxisAlignment.center,children:[Icon(icon,color:Theme.of(context).colorScheme.primary),Text('$count',style:Theme.of(context).textTheme.headlineSmall),Flexible(child:Text(label,style:Theme.of(context).textTheme.labelMedium))])));
  Widget propertyCard(Map p){
    final settings=p['settings'] as Map?;
    final rows=rooms.where((r)=>r['property_id']==p['property_id']).toList();
    final count=rows.fold<int>(0,(sum,r)=>sum+((r['settings']?['available_beds_today'] as num?)?.toInt()??0));
    return _section(context,'${p['property_name']}',Icons.apartment_outlined,[
      _value('Available beds today','$count'),
      _value('Nightly rate per bed',settings==null?'Not set':_money(settings['nightly'])),
      FilledButton.tonalIcon(onPressed:busy?null:()=>configure(p),icon:const Icon(Icons.edit_outlined),label:Text(settings==null?'Set property rate':'Edit property rate')),
      if(settings!=null&&settings['enabled']!=true)const Text('New short-stay bookings paused'),
      if(settings==null)const Text('Set a rate to open vacant beds automatically.'),
      for(final r in rows)roomCard(r),
      if(rows.isEmpty)const Text('No rooms yet'),
    ]);
  }
  Widget roomCard(Map r){
    final settings=r['settings'] as Map?;
    final vacant=(settings?['available_beds_today'] as num?)?.toInt()??0;
    return Padding(padding:const EdgeInsets.only(top:8),child:Card(child:Padding(
      padding:const EdgeInsets.all(12),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
        Row(children:[const Icon(Icons.bed_outlined),const SizedBox(width:8),Expanded(child:Text('Room ${r['room_name']}',style:Theme.of(context).textTheme.titleSmall)),Chip(label:Text('$vacant free'))]),
        Text("${r['monthly_occupied_beds']??0} monthly · ${r['beds']} total beds"),
        if(r['automatic']!=true&&settings?['enabled']==true)const Text('Legacy room rate'),
        if(settings?['cleaning']==true)OutlinedButton.icon(onPressed:busy?null:()=>load(path:'/v3/short-stay/rooms/${r['room_id']}/ready'),icon:const Icon(Icons.cleaning_services_outlined),label:const Text('Mark cleaned & ready')),
      ]),
    )));
  }

}

class ShortStayGuestPage extends StatefulWidget {
  const ShortStayGuestPage({super.key});
  @override State<ShortStayGuestPage> createState()=>_ShortStayGuestPageState();
}
class _ShortStayGuestPageState extends State<ShortStayGuestPage> with WidgetsBindingObserver {
  final api=ApiClient();
  final id=TextEditingController(),secret=TextEditingController(),password=TextEditingController(),confirm=TextEditingController();
  Map? booking;
  final guestSessions=SessionManager();
  DateTime? lastRenew;
  String? error;
  bool busy=false,isActivationMode=true,showSecret=false,foreground=true;
  Timer? poll,lockTimer;
  DateTime? lockedUntil;
  int get remaining=>lockedUntil==null?0:((lockedUntil!.difference(DateTime.now()).inMilliseconds+999)~/1000).clamp(0,900).toInt();
  ModalRoute<dynamic>? _route;
  @override void didChangeDependencies(){super.didChangeDependencies();_route=ModalRoute.of(context);}
  @override void initState(){super.initState();WidgetsBinding.instance.addObserver(this);WidgetsBinding.instance.addPostFrameCallback((_) async {String? saved;try{saved=await guestSessions.restoreGuestToken();}catch(_){return;}if(!mounted||saved==null||busy||api.token!=null)return;api.token=saved;await run('session/renew',silent:true);});poll=Timer.periodic(const Duration(seconds:20),(_){if(mounted&&foreground&&booking!=null&&!busy&&_route?.isCurrent==true)run('booking',method:'GET',silent:true);});}
  @override void didChangeAppLifecycleState(AppLifecycleState state){foreground=state==AppLifecycleState.resumed;if(foreground&&booking!=null&&!busy)renewGuest();}
  void renewGuest(){if(!foreground||booking==null||busy||api.token==null||(lastRenew!=null&&DateTime.now().difference(lastRenew!)<const Duration(minutes:1)))return;lastRenew=DateTime.now();unawaited(run('session/renew',silent:true));}
  @override void dispose(){poll?.cancel();lockTimer?.cancel();WidgetsBinding.instance.removeObserver(this);id.dispose();secret.dispose();password.dispose();confirm.dispose();super.dispose();}
  void lockout(String message){final match=RegExp(r'retry in (\d+) seconds').firstMatch(message);lockedUntil=DateTime.now().add(Duration(seconds:int.tryParse(match?.group(1)??'')??900));lockTimer?.cancel();lockTimer=Timer.periodic(const Duration(seconds:1),(t){if(!mounted||remaining==0)t.cancel();if(mounted)setState((){});});}
  Future<void> run(String path,{String method='POST',Map<String,dynamic>? body,bool silent=false}) async {
    if(!mounted||busy)return;setState((){busy=true;if(!silent)error=null;});
    try {
      final result=await api.request('/short-stay/guest/$path',method:method,body:body) as Map;
      if(path=='login'){if(!mounted)return;api.token=result['token'] as String;await guestSessions.saveGuestToken(api.token!);if(!mounted)return;secret.clear();password.clear();confirm.clear();}
      if(mounted)setState((){booking=path=='login'?result['booking'] as Map:result;error=null;});
    } catch(e){if(e is ApiException&&e.statusCode==401&&path!='login')await guestSessions.clearGuest();if(!mounted)return;setState((){error='$e';if(e is ApiException&&e.statusCode==429&&path=='login')lockout(e.message);if(e is ApiException&&e.statusCode==409&&path=='login'){if(e.message.startsWith('This booking is already activated')){isActivationMode=false;secret.clear();password.clear();confirm.clear();}else if(e.message.startsWith('Activate your stay first')){isActivationMode=true;secret.clear();}}if(e is ApiException&&e.statusCode==401&&path!='login'){api.token=null;booking=null;isActivationMode=false;error='Your stay has ended or your session expired. Only active bookings can sign in.';}});}
    finally{if(mounted)setState(()=>busy=false);}
  }
  void signIn(){
    if(busy||remaining>0)return;
    if(!RegExp(r'^[a-fA-F0-9]{32}$').hasMatch(id.text.replaceAll(RegExp(r'\s+'),'') )||(isActivationMode?secret.text.trim():secret.text).length<(isActivationMode?12:8)){setState(()=>error='Enter the complete booking ID and valid ${isActivationMode?'invitation code':'password'}.');return;}
    if(isActivationMode){final issue=passwordIssue(password.text);if(issue!=null||password.text!=confirm.text){setState(()=>error=issue??'Passwords must match.');return;}}
    run('login',body:{'booking_id':id.text.replaceAll(RegExp(r'\s+'),'').toLowerCase(),'mode':isActivationMode?'activate':'signin','secret':isActivationMode?secret.text.trim():secret.text,'password':isActivationMode?password.text:''});
  }
  Future<void> signOut()async{
    if(busy)return;setState(()=>busy=true);
    try{await api.request('/short-stay/guest/logout',method:'POST');}catch(_){/* Local credentials are cleared even if session has expired. */}
    api.token=null;await guestSessions.clearGuest();if(!mounted)return;secret.clear();password.clear();confirm.clear();if(mounted)setState((){booking=null;isActivationMode=false;busy=false;error=null;});
  }
  Future<void> community()async{await Navigator.of(context).push(MaterialPageRoute(builder:(_)=>_GuestCommunityPage(api:api)));if(mounted)run('booking',method:'GET');}
  Future<void> services()async{await Navigator.of(context).push(MaterialPageRoute(builder:(_)=>_GuestServicesPage(api:api)));if(mounted)run('booking',method:'GET');}
  Future<void> extend(Map b)async{final end=DateTime.tryParse('${b['departure']}')??DateTime.now();final first=end.add(const Duration(days:1));final selected=await showDatePicker(context:context,initialDate:first,firstDate:first,lastDate:first.add(const Duration(days:89)));if(selected!=null&&mounted){final days=DateTime.utc(selected.year,selected.month,selected.day).difference(DateTime.utc(end.year,end.month,end.day)).inDays;final guests=(b['guests'] as num? ?? 1).toInt();final rate=(b['daily_rate'] as num? ?? 0).toInt()*(b['shared']==true?guests:1)+(b['food']==true||b['meal_upgrade']?['status']=='approved'?(b['meal_daily'] as num? ?? 0).toInt()*guests:0);final yes=await showDialog<bool>(context:context,builder:(c)=>AlertDialog(title:const Text('Confirm extension request'),content:Text('$days extra day(s) · ${_money(days*rate)} additional charges after owner approval. Your existing deposit is not charged again.'),actions:[TextButton(onPressed:()=>Navigator.pop(c,false),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(c,true),child:const Text('Request extension'))]));if(yes==true&&mounted)run('extension',body:{'departure':selected.toIso8601String().substring(0,10)});}}
  Future<void> checkout()async{final ok=await showDialog<bool>(context:context,builder:(c)=>AlertDialog(title:const Text('Request checkout?'),content:const Text('Your owner must record full payment before checkout. Guest login and community access end when checkout is confirmed. Please submit any stay feedback before checkout.'),actions:[TextButton(onPressed:()=>Navigator.pop(c,false),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(c,true),child:const Text('Request checkout'))]));if(ok==true&&mounted)run('checkout');}
  Future<void> review(Map b)async{final d=await _fields(context,'Review your stay',{'Rating (1–5)':'${(b['rating'] as num? ?? 0)>0?b['rating']:5}','Review':'${b['review']??''}'},numbers:{'Rating (1–5)'});if(d==null||!mounted)return;final rating=d['Rating (1–5)'];if(rating is! int||rating<1||rating>5){setState(()=>error='Choose a rating from 1 to 5.');return;}run('review',body:{'rating':rating,'review':d['Review']});}
  @override Widget build(BuildContext context){final b=booking;final theme=Theme.of(context);final status='${b?['status']??''}';final active=status=='checked_in'||status=='checkout_requested';return Listener(onPointerDown:(_)=>renewGuest(),child:Scaffold(appBar:AppBar(title:Text(b==null?'Short Stay Guest':'My stay'),actions:[if(b!=null)IconButton(tooltip:'Refresh booking',onPressed:busy?null:()=>run('booking',method:'GET'),icon:const Icon(Icons.refresh))]),body:SafeArea(child:ListView(padding:const EdgeInsets.all(18),children:[
    if(busy)const LinearProgressIndicator(),if(error!=null)_notice(context,error!,error:true),
    if(b==null)...[
      Card(child:Padding(padding:const EdgeInsets.all(20),child:Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[Icon(Icons.hotel_outlined,size:48,color:theme.colorScheme.primary),const SizedBox(height:12),Text(isActivationMode?'Activate your stay':'Welcome back',style:theme.textTheme.headlineSmall,textAlign:TextAlign.center),const SizedBox(height:8),Text(isActivationMode?'Use the invitation emailed after your booking was approved.':'Use your booking ID and the password you created when activating your stay.',textAlign:TextAlign.center),const SizedBox(height:18),SegmentedButton<bool>(segments:const [ButtonSegment(value:true,label:Text('First visit')),ButtonSegment(value:false,label:Text('Sign in again'))],selected:{isActivationMode},onSelectionChanged:busy?null:(v)=>setState((){isActivationMode=v.first;secret.clear();password.clear();confirm.clear();error=null;})),const SizedBox(height:18),TextField(controller:id,decoration:const InputDecoration(labelText:'Booking ID',prefixIcon:Icon(Icons.confirmation_number_outlined))),const SizedBox(height:12),TextField(controller:secret,obscureText:!showSecret,enableSuggestions:false,autocorrect:false,decoration:InputDecoration(labelText:isActivationMode?'Invitation code':'Guest password',suffixIcon:IconButton(onPressed:()=>setState(()=>showSecret=!showSecret),icon:Icon(showSecret?Icons.visibility_off:Icons.visibility)))),if(isActivationMode)...[const SizedBox(height:12),TextField(controller:password,obscureText:true,enableSuggestions:false,decoration:const InputDecoration(labelText:'Create password (8+ characters)')),const SizedBox(height:12),TextField(controller:confirm,obscureText:true,enableSuggestions:false,decoration:const InputDecoration(labelText:'Confirm password'))],const SizedBox(height:18),FilledButton(onPressed:busy||remaining>0?null:signIn,child:Text(remaining>0?'Retry in ${remaining~/60}:${(remaining%60).toString().padLeft(2,'0')}':isActivationMode?'Activate & sign in':'Sign in')),const SizedBox(height:8),const Text('Invitation expired or forgot your password? Ask your PG owner to send a new activation or password-reset invitation. Use First visit with the emailed code. Never share your credentials.',textAlign:TextAlign.center)]))),
    ]else...[
      Card(color:theme.colorScheme.primaryContainer,child:Padding(padding:const EdgeInsets.all(20),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[Row(children:[const Icon(Icons.apartment_outlined),const Spacer(),Chip(label:Text(_status(status)))]),Text('${b['property_name']}',style:theme.textTheme.headlineSmall?.copyWith(fontWeight:FontWeight.bold)),Text('Room ${b['room_name']} · ${b['guests']} guest(s)'),const SizedBox(height:14),Text('${b['arrival']}  →  ${b['departure']}',style:theme.textTheme.titleMedium),Text(b['food']==true||b['meal_upgrade']?['status']=='approved'?'Meals included':'Meals not included')]))),
      if(status=='approved')_notice(context,'Your booking is approved. Ask your owner to confirm check-in. Services and community chat unlock when you arrive.'),
      if(b['overdue']==true)_notice(context,'Departure is overdue. Contact the owner to complete checkout.'),
      if(status=='checkout_requested')_notice(context,'Checkout requested. Your owner will confirm settlement and departure.'),
      if(status=='approved')_notice(context,'Deposit due before check-in: ${_money(b['deposit_due'])}. Settle all charges before departure.'),
      _section(context,'Booking statement',Icons.receipt_long,[ _value('Accommodation & meals',_money((b['total'] as num? ?? 0)-(b['deposit'] as num? ?? 0))),_value('Refundable deposit',_money(b['deposit'])),_value('Total',_money(b['total'])),_value('Paid',_money(b['paid'])),_value('Refunded',_money(b['refunded'])),_value('Balance',_money(b['balance'])),if((b['balance'] as num? ?? 0)>0)...[DirectPaymentCard(key:ValueKey(b['id']),amountPaise:(b['balance'] as num).toInt(),loadOrder:()=>api.request('/short-stay/guest/upi-checkout',method:'POST')),const Padding(padding:EdgeInsets.only(top:8),child:Text('After payment, share the transaction reference with your PG owner. Your statement updates after verification.'))],if(status=='completed')_value('Deposit still refundable',_money(b['refundable_deposit']))]),
      if(active)_section(context,'During your stay',Icons.home_outlined,[ _feature('PG community','Chat with residents and your PG team',Icons.forum_outlined,busy?null:community),_feature('Food, facilities & services','View services and message your owner',Icons.room_service_outlined,busy?null:services),if(status=='checked_in')_feature('Extend stay','Request a later departure date',Icons.event_available_outlined,busy?null:()=>extend(b)),if(status=='checked_in')_feature('Request checkout','Notify your owner when ready to depart',Icons.exit_to_app,busy?null:checkout)]),
      if(active)_section(context,'Your feedback before checkout',Icons.star_outline,[_feature((b['rating'] as num? ?? 0)>0?'Edit stay review':'Review your stay','Share your actual experience with the PG team',Icons.rate_review_outlined,busy?null:()=>review(b))]),
      const SizedBox(height:12),OutlinedButton.icon(onPressed:busy?null:signOut,icon:const Icon(Icons.logout),label:const Text('Sign out')),
    ]]))));}
}
String _status(dynamic s)=>switch('$s'){'requested'=>'Pending request','approved'=>'Approved','checked_in'=>'Checked in','checkout_requested'=>'Checkout requested','completed'=>'Completed','no_show'=>'No show','cancelled'=>'Cancelled','rejected'=>'Rejected',_=>'$s'.replaceAll('_',' ')};
Widget _notice(BuildContext context,String text,{bool error=false})=>Card(color:error?Theme.of(context).colorScheme.errorContainer:Theme.of(context).colorScheme.secondaryContainer,child:Padding(padding:const EdgeInsets.all(14),child:Row(crossAxisAlignment:CrossAxisAlignment.start,children:[Icon(error?Icons.error_outline:Icons.info_outline),const SizedBox(width:10),Expanded(child:Text(text))])));
Widget _value(String label,String value)=>Padding(padding:const EdgeInsets.symmetric(vertical:6),child:Row(children:[Expanded(child:Text(label)),const SizedBox(width:12),Text(value,style:const TextStyle(fontWeight:FontWeight.w600))]));
Widget _section(BuildContext context,String title,IconData icon,List<Widget> children)=>Card(child:Padding(padding:const EdgeInsets.all(16),child:Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[Row(children:[Icon(icon,color:Theme.of(context).colorScheme.primary),const SizedBox(width:8),Expanded(child:Text(title,style:Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight:FontWeight.bold)))]),const Divider(),...children])));
Widget _feature(String title,String subtitle,IconData icon,VoidCallback? action)=>ListTile(contentPadding:EdgeInsets.zero,leading:Icon(icon),title:Text(title),subtitle:Text(subtitle),trailing:const Icon(Icons.chevron_right),onTap:action);

class _GuestCommunityPage extends StatefulWidget {
  const _GuestCommunityPage({required this.api}); final ApiClient api;
  @override State<_GuestCommunityPage> createState()=>_GuestCommunityPageState();
}
class _GuestCommunityPageState extends State<_GuestCommunityPage> with WidgetsBindingObserver {
  final input=TextEditingController();List rows=[];String? error;bool loading=false,sending=false,allowed=false,foreground=true;Timer? timer;
  @override void initState(){super.initState();WidgetsBinding.instance.addObserver(this);load();timer=Timer.periodic(const Duration(seconds:8),(_){if(foreground&&allowed)load();});}
  @override void didChangeAppLifecycleState(AppLifecycleState s){foreground=s==AppLifecycleState.resumed;if(foreground)load();}
  @override void dispose(){timer?.cancel();WidgetsBinding.instance.removeObserver(this);input.dispose();super.dispose();}
  Future<void> load()async{if(!mounted||loading)return;loading=true;try{final result=await widget.api.request('/short-stay/guest/community') as List;if(mounted)setState((){rows=result;allowed=true;error=null;});}catch(e){if(mounted)setState((){rows=[];allowed=false;error='$e';});}finally{loading=false;}}
  Future<void> send()async{final text=input.text.trim();if(!allowed||sending||text.isEmpty)return;setState(()=>sending=true);try{await widget.api.request('/short-stay/guest/community',method:'POST',body:{'body':text});if(!mounted)return;input.clear();await load();}catch(e){if(mounted)setState((){error='$e';if(e is ApiException&&(e.statusCode==401||e.statusCode==403)){allowed=false;rows=[];}});}finally{if(mounted)setState(()=>sending=false);}}
  @override Widget build(BuildContext context)=>Scaffold(appBar:AppBar(title:const Text('PG community'),actions:[IconButton(onPressed:load,icon:const Icon(Icons.refresh))]),body:SafeArea(child:Column(children:[Padding(padding:const EdgeInsets.all(12),child:Text('Messages from your PG since check-in. Access ends at checkout.',style:Theme.of(context).textTheme.bodySmall)),if(error!=null)_notice(context,error!,error:true),Expanded(child:ListView(padding:const EdgeInsets.all(12),children:[if(rows.isEmpty&&allowed)const Center(child:Text('Start a conversation.')),for(final m in rows)Align(alignment:m['mine']==true?Alignment.centerRight:Alignment.centerLeft,child:Card(color:m['mine']==true?Theme.of(context).colorScheme.primaryContainer:null,child:Padding(padding:const EdgeInsets.all(12),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[Text(m['mine']==true?'You':'${m['author']} · ${m['author_role']=='short_stay_guest'?'Guest':m['author_role']}',style:Theme.of(context).textTheme.labelMedium),Text('${m['body']}')]))))])),Padding(padding:const EdgeInsets.all(12),child:Row(children:[Expanded(child:TextField(controller:input,enabled:allowed&&!sending,maxLength:1000,decoration:const InputDecoration(hintText:'Write a message',counterText:''))),IconButton.filled(onPressed:allowed&&!sending?send:null,icon:const Icon(Icons.send))]))])));
}
class _GuestServicesPage extends StatefulWidget {
  const _GuestServicesPage({required this.api}); final ApiClient api;
  @override State<_GuestServicesPage> createState()=>_GuestServicesPageState();
}
class _GuestServicesPageState extends State<_GuestServicesPage> {
  Map? data; String? error; bool busy=false;
  @override void initState(){super.initState();load();}
  Future<void> load()async{if(busy)return;setState(()=>busy=true);try{final r=await widget.api.request('/short-stay/guest/services') as Map;if(mounted)setState((){data=r;error=null;});}catch(e){if(mounted)setState((){error='$e';data=null;});}finally{if(mounted)setState(()=>busy=false);}}
  Future<void> meals(Map q)async{final yes=await showDialog<bool>(context:context,builder:(c)=>AlertDialog(title:const Text('Add meals to your stay?'),content:Text('${q['start']} to ${q['end']} (checkout day excluded)\nAdditional cost: ${_money(q['amount'])}. This is added only after owner approval.'),actions:[TextButton(onPressed:()=>Navigator.pop(c,false),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(c,true),child:const Text('Request meals'))]));if(yes!=true||!mounted)return;setState(()=>busy=true);try{await widget.api.request('/short-stay/guest/meals',method:'POST',body:Map<String,dynamic>.from(q));}catch(e){if(mounted)setState(()=>error='$e');}finally{if(mounted)setState(()=>busy=false);}if(mounted)await load();}
  Future<void> chat()async{await Navigator.of(context).push(MaterialPageRoute(builder:(_)=>_StayConversationPage(api:widget.api,booking:const {},owner:false)));if(mounted)load();}
  @override Widget build(BuildContext context){final d=data;return Scaffold(appBar:AppBar(title:const Text('Stay services'),actions:[IconButton(onPressed:busy?null:load,icon:const Icon(Icons.refresh))]),body:ListView(padding:const EdgeInsets.all(16),children:[if(busy)const LinearProgressIndicator(),if(error!=null)_notice(context,error!,error:true),if(d!=null)...[
    _section(context,'Meals',Icons.restaurant_outlined,[Text(d['meals_included']==true?'Meals included in your stay':'Meals not included in your current booking'),if(d['meal_upgrade']!=null)_value('Add-on ${d['meal_upgrade']['status']}',_money(d['meal_upgrade']['amount'])),if(d['meal_quote'] is Map)...[const SizedBox(height:8),_value('Add meals for remaining stay',_money(d['meal_quote']['amount'])),FilledButton(onPressed:busy?null:()=>meals(d['meal_quote'] as Map),child:const Text('Request meal add-on'))],if((d['meals'] as List).isEmpty)const Text('No meal schedule published.'),for(final m in d['meals'] as List)ListTile(title:Text('${m['day']}'),subtitle:Text('${m['breakfast']} · ${m['lunch']} · ${m['dinner']}'))]),
    _section(context,'Facilities',Icons.apartment_outlined,[if((d['facilities'] as List).isEmpty)const Text('No facilities listed yet.'),for(final f in d['facilities'] as List)ListTile(title:Text('${f['title']}'),subtitle:Text('${f['status']} · ${f['details']}'))]),
    _section(context,'Contact your PG owner',Icons.forum_outlined,[_feature('Open conversation','Ask for assistance, food or other services',Icons.chat_outlined,busy?null:chat)])]]));}
}
String _chatTime(dynamic raw){if(raw is! num)return '';final d=DateTime.fromMillisecondsSinceEpoch((raw*1000).round());String pad(int n)=>n.toString().padLeft(2,'0');return '${pad(d.day)}/${pad(d.month)} ${pad(d.hour)}:${pad(d.minute)}';}
class _StayConversationPage extends StatefulWidget {
  const _StayConversationPage({required this.api,required this.booking,required this.owner});final ApiClient api;final Map booking;final bool owner;
  @override State<_StayConversationPage> createState()=>_StayConversationPageState();
}
class _StayConversationPageState extends State<_StayConversationPage>{
  final input=TextEditingController();final scroll=ScrollController();List rows=[];String? error;bool busy=false,sending=false,allowed=false,more=true;Timer? timer;
  String get path=>widget.owner?'/v3/short-stay/bookings/${widget.booking['id']}/messages':'/short-stay/guest/services';
  bool get writable=>!widget.owner||['checked_in','checkout_requested'].contains(widget.booking['status']);
  ModalRoute<dynamic>? _route;
  @override void didChangeDependencies(){super.didChangeDependencies();_route=ModalRoute.of(context);}
  @override void initState(){super.initState();load();timer=Timer.periodic(const Duration(seconds:8),(_){if(mounted&&_route?.isCurrent==true)load();});}
  @override void dispose(){timer?.cancel();input.dispose();scroll.dispose();super.dispose();}
  Future<void> load({bool older=false})async{if(!mounted||busy)return;busy=true;try{final raw=await widget.api.request(older&&rows.isNotEmpty?'$path?before=${rows.first['id']}':path);final result=(widget.owner?raw:raw['messages']) as List;if(!mounted)return;final initial=rows.isEmpty;setState((){rows=[...rows.where((m)=>!result.any((n)=>n['id']==m['id'])),...result]..sort((a,b)=>(a['id'] as num).compareTo(b['id'] as num));allowed=writable;error=null;if(initial||older)more=result.length==100;});if(initial)WidgetsBinding.instance.addPostFrameCallback((_){if(mounted&&scroll.hasClients)scroll.jumpTo(scroll.position.maxScrollExtent);});}catch(e){if(mounted)setState((){allowed=false;error='$e';if(!widget.owner&&e is ApiException&&(e.statusCode==401||e.statusCode==403))rows=[];});}finally{busy=false;}}
  Future<void> send()async{final msg=input.text.trim();if(!allowed||sending||msg.length<2)return;setState(()=>sending=true);try{await widget.api.request(path,method:'POST',body:{'body':msg});if(mounted)input.clear();await load();WidgetsBinding.instance.addPostFrameCallback((_){if(mounted&&scroll.hasClients)scroll.animateTo(scroll.position.maxScrollExtent,duration:const Duration(milliseconds:220),curve:Curves.easeOut);});}catch(e){if(mounted)setState((){error='$e';if(e is ApiException&&(e.statusCode==401||e.statusCode==403)){allowed=false;if(!widget.owner)rows=[];}});}finally{if(mounted)setState(()=>sending=false);}}
  @override Widget build(BuildContext context){final theme=Theme.of(context);return Scaffold(appBar:AppBar(title:Text(widget.owner?'Guest conversation':'Message your PG owner'),actions:[IconButton(onPressed:()=>load(),icon:const Icon(Icons.refresh))]),body:SafeArea(child:Column(children:[if(widget.owner)Padding(padding:const EdgeInsets.all(12),child:Text('${widget.booking['name']} · ${widget.booking['room_name']} · ${writable?'Active stay':'Archived conversation'}')),if(error!=null)_notice(context,error!,error:true),Expanded(child:ListView(controller:scroll,padding:const EdgeInsets.all(12),children:[if(widget.owner&&more&&rows.isNotEmpty)TextButton(onPressed:()=>load(older:true),child:const Text('Load earlier messages')),if(rows.isEmpty)const Center(child:Padding(padding:EdgeInsets.all(24),child:Text('No messages yet'))),for(final m in rows)Align(alignment:m['sender']==(widget.owner?'owner':'guest')?Alignment.centerRight:Alignment.centerLeft,child:Container(constraints:BoxConstraints(maxWidth:MediaQuery.sizeOf(context).width*.78),margin:const EdgeInsets.only(bottom:10),padding:const EdgeInsets.all(12),decoration:BoxDecoration(color:m['sender']==(widget.owner?'owner':'guest')?theme.colorScheme.primaryContainer:theme.colorScheme.surfaceContainerHighest,borderRadius:BorderRadius.circular(15)),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[Text(m['sender']==(widget.owner?'owner':'guest')?'You':widget.owner?'Guest':'PG owner',style:theme.textTheme.labelMedium),const SizedBox(height:4),Text('${m['body']}'),const SizedBox(height:5),Text(_chatTime(m['created']),style:theme.textTheme.labelSmall)]))) ])),if(writable)Padding(padding:const EdgeInsets.all(12),child:Row(crossAxisAlignment:CrossAxisAlignment.end,children:[Expanded(child:TextField(controller:input,enabled:allowed&&!sending,maxLength:2000,minLines:1,maxLines:4,decoration:const InputDecoration(hintText:'Write a message',counterText:''))),const SizedBox(width:8),IconButton.filled(onPressed:allowed&&!sending?send:null,icon:const Icon(Icons.send))]))else const Padding(padding:EdgeInsets.all(12),child:Text('Booking history · conversation is read-only'))])));}
}
class _PropertyStayRatesDialog extends StatefulWidget {
  const _PropertyStayRatesDialog({required this.settings,required this.propertyName});
  final Map settings;
  final String propertyName;
  @override State<_PropertyStayRatesDialog> createState()=>_PropertyStayRatesDialogState();
}
class _PropertyStayRatesDialogState extends State<_PropertyStayRatesDialog>{
  late final Map<String,TextEditingController> fields;
  late bool enabled;
  String? error;
  @override void initState(){
    super.initState();
    final s=widget.settings;
    enabled=s['enabled']!=false;
    fields={
      'Nightly rate per bed (₹)':TextEditingController(text:s['nightly']==null?'':_rupees(s['nightly'])),
      'Meals per guest/day (₹)':TextEditingController(text:_rupees(s['food_daily']??0)),
      'Deposit per booking (₹)':TextEditingController(text:_rupees(s['deposit']??0)),
      'Minimum nights':TextEditingController(text:'${s['min_nights']??1}'),
      'Maximum nights':TextEditingController(text:'${s['max_nights']??30}'),
    };
  }
  @override void dispose(){for(final c in fields.values)c.dispose();super.dispose();}
  void save(){
    final nightly=_paise(fields['Nightly rate per bed (₹)']!.text);
    final meals=_paise(fields['Meals per guest/day (₹)']!.text);
    final deposit=_paise(fields['Deposit per booking (₹)']!.text);
    final min=int.tryParse(fields['Minimum nights']!.text);
    final max=int.tryParse(fields['Maximum nights']!.text);
    if(nightly==null||nightly<=0||nightly>10000000||meals==null||meals>10000000||deposit==null||deposit>10000000||min==null||max==null||min<1||max>90||min>max){setState(()=>error='Enter valid prices and stay limits.');return;}
    Navigator.pop(context,{'enabled':enabled,'nightly':nightly,'food_daily':meals,'deposit':deposit,'min_nights':min,'max_nights':max});
  }
  @override Widget build(BuildContext context)=>AlertDialog(
    title:Text(widget.propertyName),
    content:SingleChildScrollView(child:Column(mainAxisSize:MainAxisSize.min,crossAxisAlignment:CrossAxisAlignment.start,children:[
      SwitchListTile(contentPadding:EdgeInsets.zero,title:const Text('Allow short stays'),value:enabled,onChanged:(v)=>setState(()=>enabled=v)),
      const Text('One guest = one vacant bed. Existing bookings keep their price.'),
      for(final entry in fields.entries)Padding(padding:const EdgeInsets.only(top:10),child:TextField(controller:entry.value,keyboardType:const TextInputType.numberWithOptions(decimal:true),decoration:InputDecoration(labelText:entry.key),onChanged:(_)=>setState((){}))),
      if((_paise(fields['Nightly rate per bed (₹)']!.text)??0)>0)...[
        const SizedBox(height:8),
        for(final nights in [2,3,7])_value('$nights nights / bed',_money((_paise(fields['Nightly rate per bed (₹)']!.text)??0)*nights)),
      ],
      if(error!=null)Text(error!,style:TextStyle(color:Theme.of(context).colorScheme.error)),
    ])),
    actions:[TextButton(onPressed:()=>Navigator.pop(context),child:const Text('Cancel')),FilledButton(onPressed:save,child:const Text('Save rates'))],
  );
}
