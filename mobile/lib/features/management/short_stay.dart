import 'package:flutter/material.dart';
import '../../app/controller.dart';
import '../../core/api_client.dart';

String _money(dynamic value) => '₹${((value as num? ?? 0)/100).toStringAsFixed(2)}';

Future<Map<String,dynamic>?> _fields(BuildContext context,String title,Map<String,String> initial,{Set<String> numbers=const {},Set<String> secret=const {}}) async {
  final controllers=initial.map((k,v)=>MapEntry(k,TextEditingController(text:v)));
  final result=await showDialog<Map<String,dynamic>>(context:context,builder:(ctx)=>AlertDialog(title:Text(title),content:SingleChildScrollView(child:Column(mainAxisSize:MainAxisSize.min,children:[for(final e in controllers.entries)TextField(controller:e.value,obscureText:secret.contains(e.key),keyboardType:numbers.contains(e.key)?TextInputType.number:TextInputType.text,decoration:InputDecoration(labelText:e.key))])),actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,controllers.map((k,c)=>MapEntry(k,numbers.contains(k)?int.tryParse(c.text):c.text.trim()))),child:const Text('Continue'))]));
  for(final c in controllers.values){c.dispose();}return result;
}
class ShortStayOwnerPage extends StatefulWidget {
  const ShortStayOwnerPage({super.key});
  @override State<ShortStayOwnerPage> createState()=>_ShortStayOwnerPageState();
}
class _ShortStayOwnerPageState extends State<ShortStayOwnerPage>{
  List rooms=[],bookings=[];bool busy=false,enabled=false;String? error;
  @override void initState(){super.initState();WidgetsBinding.instance.addPostFrameCallback((_){if(mounted)load();});}
  Future<void> load({String? path,String method='POST',Map<String,dynamic>? body})async{
    if(busy)return;setState((){busy=true;error=null;});final api=AppScope.of(context).api;
    try{if(path!=null)await api.request(path,method:method,body:body);final r=await api.request('/v3/short-stay/rooms') as Map;final b=await api.request('/v3/short-stay/bookings') as List;if(mounted)setState((){rooms=r['rooms'] as List;enabled=r['platform_enabled']==true;bookings=b;});}catch(e){if(mounted)setState(()=>error='$e');}finally{if(mounted)setState(()=>busy=false);}
  }
  Future<void> configure(Map r)async{
    final s=r['settings'] as Map? ?? {};final data=await _fields(context,'Short stay room settings',{'nightly':'${s['nightly']??75000}','weekly':'${s['weekly']??0}','food_daily':'${s['food_daily']??25000}','deposit':'${s['deposit']??0}','capacity':'${s['capacity']??r['beds']}','min_nights':'${s['min_nights']??1}','max_nights':'${s['max_nights']??30}'},numbers:{'nightly','weekly','food_daily','deposit','capacity','min_nights','max_nights'});
    if(data!=null&&mounted)await load(path:'/v3/short-stay/rooms/${r['room_id']}',method:'PUT',body:{...data,'enabled':true});
  }
  Future<void> review(Map b)async{
    if(busy)return;
    setState((){busy=true;error=null;});
    final api=AppScope.of(context).api;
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
    if(action=='payment'||action=='refund'){final fields=await _fields(context,'Record $action (amount in paise)',{'amount':'','reference':''},numbers:{'amount'});if(fields==null)return;data.addAll(fields);}
    if(!mounted)return;
    final confirmed=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:Text(action.replaceAll('_',' ')),content:const Text('Confirm this booking action?'),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Confirm'))]));
    if(confirmed==true&&mounted)await load(path:'/v3/short-stay/bookings/${b['id']}/action',body:data);
  }
  Future<void> messages(Map b)async{
    final api=AppScope.of(context).api;final path='/v3/short-stay/bookings/${b['id']}/messages';
    try{final rows=await api.request(path) as List;if(!mounted)return;final data=await _fields(context,'Guest messages: ${rows.map((m)=>"${m['sender']}: ${m['body']}").join(' • ')}',{'body':''});if(data!=null&&mounted)await load(path:path,body:data);}catch(e){if(mounted)setState(()=>error='$e');}
  }
  List<String> actions(Map b)=>switch(b['status']){'requested'=>[],'approved'=>['invite','check_in','payment','cancel','no_show'],'checked_in'=>['invite','payment','check_out',if('${b['extension']}'.isNotEmpty)...['approve_extension','reject_extension']],'checkout_requested'=>['payment','check_out'],'completed'||'cancelled'||'no_show'=>['refund'],_=>[]};
  Widget bookingCard(Map b)=>Card(child:ExpansionTile(
    title:Text('${b['name']} · ${b['status']}'),
    subtitle:Text('${b['property_name']} · ${b['room_name']} · ${b['arrival']} → ${b['departure']}'),
    children:[ListTile(title:Text('Total ${_money(b['total'])} · Paid ${_money(b['paid'])}'),
      subtitle:Text('Guests: ${b['guests']} · ${b['food']==true?'With food':'Without food'}\nEmail: ${b['email_status']} · ${b['overdue']==true?'OVERDUE':''}\n${b['email']} · ${b['phone']}')),
      if('${b['response_note']??''}'.isNotEmpty)ListTile(title:const Text('Owner response'),subtitle:Text('${b['response_note']}')),
      Wrap(children:[if(b['status']=='requested')FilledButton(onPressed:busy?null:()=>review(b),child:const Text('Check availability & respond')),
        if(b['status']=='checked_in'||b['status']=='checkout_requested')TextButton(onPressed:busy?null:()=>messages(b),child:const Text('Guest requests')),
        for(final a in actions(b))TextButton(onPressed:busy?null:()=>action(b,a),child:Text(a.replaceAll('_',' ')))]) ]));
  @override Widget build(BuildContext context)=>Scaffold(appBar:AppBar(title:const Text('Short Stay Requests'),actions:[IconButton(onPressed:busy?null:()=>load(),icon:const Icon(Icons.refresh))]),body:ListView(padding:const EdgeInsets.all(16),children:[
    if(busy)const LinearProgressIndicator(),if(error!=null)Text(error!,style:TextStyle(color:Theme.of(context).colorScheme.error)),
    if(!enabled)const Text('New bookings are disabled by Platform Admin. Existing bookings remain manageable.'),
    Text('Incoming requests (${bookings.where((b)=>b['status']=='requested').length})',style:Theme.of(context).textTheme.titleLarge),
    const Text('Requests will arrive from Stay Sync Explore when integration is enabled. Review the requested dates before responding.'),
    if(!bookings.any((b)=>b['status']=='requested'))const ListTile(title:Text('No pending requests')),
    for(final b in bookings.where((b)=>b['status']=='requested'))bookingCard(b),
    const Divider(),const Text('Confirmed bookings & history'),
    for(final b in bookings.where((b)=>b['status']!='requested'))bookingCard(b),
    const Divider(),ExpansionTile(title:const Text('Short stay room settings'),subtitle:const Text('Configure eligible rooms and rates for future Explore requests'),children:[
    const Text('Dedicated rooms · rates in paise (₹1 = 100 paise)'),
    for(final r in rooms)roomCard(r),
    ]),
  ]));
  Widget roomCard(Map r){
    final settings=r['settings'] as Map?;
    final configured=settings?['enabled']==true;
    return Card(child:ListTile(
      title:Text('${r['property_name']} · ${r['room_name']}'),
      subtitle:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
        Text(r['monthly_occupied']==true?'Occupied by monthly resident':configured?'Short stay enabled':'Not enabled'),
        if(configured)Text('Nightly ${_money(settings?['nightly'])} · Cleaning ${settings?['cleaning']}'),
        Wrap(children:[
          if(enabled&&r['monthly_occupied']!=true)TextButton(onPressed:busy?null:()=>configure(r),child:const Text('Configure')),
          if(configured)TextButton(onPressed:busy?null:()=>load(path:'/v3/short-stay/rooms/${r['room_id']}',method:'PUT',body:{for(final k in ['nightly','weekly','food_daily','deposit','capacity','min_nights','max_nights'])k:settings?[k],'enabled':false}),child:const Text('Disable')),
          if(configured&&settings?['cleaning']==true)TextButton(onPressed:busy?null:()=>load(path:'/v3/short-stay/rooms/${r['room_id']}/ready'),child:const Text('Mark ready')),
        ]),
      ]),
    ));
  }

}

class ShortStayGuestPage extends StatefulWidget{
  const ShortStayGuestPage({super.key});
  @override State<ShortStayGuestPage> createState()=>_ShortStayGuestPageState();
}
class _ShortStayGuestPageState extends State<ShortStayGuestPage>{
  final api=ApiClient();final id=TextEditingController(),secret=TextEditingController(),password=TextEditingController();Map? booking;String? error;bool busy=false;
  @override void dispose(){id.dispose();secret.dispose();password.dispose();super.dispose();}
  Future<void> run(String path,{String method='POST',Map<String,dynamic>? body})async{
    if(busy)return;setState((){busy=true;error=null;});try{final result=await api.request('/short-stay/guest/$path',method:method,body:body) as Map;if(path=='login'){api.token=result['token'] as String;secret.clear();password.clear();}if(path=='logout')api.token=null;if(mounted)setState(()=>booking=path=='logout'?null:path=='login'?result['booking'] as Map:result);}catch(e){if(mounted)setState(()=>error='$e');}finally{if(mounted)setState(()=>busy=false);}
  }
  Future<void> services()async{
    try{final result=await api.request('/short-stay/guest/services') as Map;if(!mounted)return;final content=[...result['meals'] as List,...result['facilities'] as List,...result['messages'] as List].map((m)=> (m as Map).entries.where((e)=>e.key!='id'&&e.key!='created').map((e)=>'${e.key}: ${e.value}').join(' · ')).join('\n');final data=await _fields(context,content.isEmpty?'PG services':content,{'body':''});if(data!=null&&mounted){await api.request('/short-stay/guest/services',method:'POST',body:data);if(mounted)ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('Request sent')));}}catch(e){if(mounted)setState(()=>error='$e');}
  }
  @override Widget build(BuildContext context){final b=booking;return Scaffold(appBar:AppBar(title:const Text('Short Stay Guest')),body:ListView(padding:const EdgeInsets.all(20),children:[if(busy)const LinearProgressIndicator(),if(error!=null)Text(error!),if(b==null)...[const Text('For approved bookings only. Use your emailed booking ID and activation code. On first sign-in, choose a password of at least 12 characters. On later sign-ins, enter your password in the code/password field.'),TextField(controller:id,decoration:const InputDecoration(labelText:'Booking ID')),TextField(controller:secret,obscureText:true,decoration:const InputDecoration(labelText:'Activation code or password')),TextField(controller:password,obscureText:true,decoration:const InputDecoration(labelText:'New password (first sign-in only)')),FilledButton(onPressed:busy?null:()=>run('login',body:{'booking_id':id.text.trim(),'secret':secret.text,'password':password.text}),child:const Text('Sign in'))]else...[Text('${b['property_name']} · Room ${b['room_name']}',style:Theme.of(context).textTheme.titleLarge),Text('${b['arrival']} → ${b['departure']} · ${b['status']}'),Text('Guests: ${b['guests']} · Food: ${b['food']==true?'Included':'Not included'}'),Text('Booking statement: ${_money(b['total'])} · Paid ${_money(b['paid'])} · Refunded ${_money(b['refunded'])}'),if(b['overdue']==true)const Text('Departure overdue. Contact your PG owner.'),OutlinedButton(onPressed:busy?null:()=>run('booking',method:'GET'),child:const Text('Refresh')),if(b['status']=='checked_in')...[OutlinedButton(onPressed:busy?null:services,child:const Text('Food, facilities & service requests')),FilledButton(onPressed:busy?null:()=>run('checkout'),child:const Text('Request check-out')),OutlinedButton(onPressed:busy?null:()async{final d=await _fields(context,'Extend stay',{'departure':''});if(d!=null&&mounted)await run('extension',body:d);},child:const Text('Request extension (YYYY-MM-DD)'))],if(b['status']=='completed')OutlinedButton(onPressed:busy?null:()async{final d=await _fields(context,'Review your stay',{'rating':'5','review':''},numbers:{'rating'});if(d!=null&&mounted)await run('review',body:d);},child:const Text('Review stay')),TextButton(onPressed:busy?null:()=>run('logout'),child:const Text('Sign out'))]]));}
}
