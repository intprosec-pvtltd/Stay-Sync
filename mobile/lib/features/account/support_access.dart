import '../../core/managed_dialog.dart';
import 'dart:async';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import '../../app/controller.dart';
import '../../core/design.dart';

class SupportAccessPage extends StatefulWidget {
  const SupportAccessPage({super.key});
  @override State<SupportAccessPage> createState()=>_SupportAccessPageState();
}
class _SupportAccessPageState extends State<SupportAccessPage> with WidgetsBindingObserver {
  List<Map<String,dynamic>> rows=[], legacy=[];
  Map<String,dynamic>? issued;
  Timer? timer;
  bool busy=false, loading=false, foreground=true;
  int tick=0;
  String? error;
  String get base=>'/v3/support/assistance';
  ModalRoute<dynamic>? _route;
  @override void didChangeDependencies() {
    super.didChangeDependencies();
    _route = ModalRoute.of(context);
  }
  @override void initState(){super.initState();WidgetsBinding.instance.addObserver(this);WidgetsBinding.instance.addPostFrameCallback((_){if(mounted)load();});timer=Timer.periodic(const Duration(seconds:1),(_){if(!mounted||!foreground||_route?.isCurrent!=true)return;setState(()=>tick++);if(tick%15==0)load(quiet:true);});}
  @override void didChangeAppLifecycleState(AppLifecycleState state){foreground=state==AppLifecycleState.resumed;if(foreground&&mounted)load(quiet:true);}
  @override void dispose(){timer?.cancel();WidgetsBinding.instance.removeObserver(this);super.dispose();}
  String date(dynamic v)=>v is num?DateTime.fromMillisecondsSinceEpoch((v*1000).toInt()).toLocal().toString().substring(0,16):'—';
  int remaining(dynamic v)=>v is num?(v-DateTime.now().millisecondsSinceEpoch/1000).ceil().clamp(0,86400).toInt():0;
  String countdown(int n)=>'${(n~/3600).toString().padLeft(2,'0')}:${(n%3600~/60).toString().padLeft(2,'0')}:${(n%60).toString().padLeft(2,'0')}';
  Future<void> load({bool quiet=false}) async {if(loading||busy)return;loading=true;if(!quiet)setState(()=>error=null);final api=AppScope.read(context).api;try{final data=await api.request(base) as List;final old=await api.request('/v3/support/tickets') as List;if(mounted)setState((){rows=data.map((r)=>Map<String,dynamic>.from(r as Map)).toList();legacy=old.map((r)=>Map<String,dynamic>.from(r as Map)).where((r)=>r['status']=='open').toList();if(issued!=null&&!rows.any((r)=>r['id']==issued!['id']&&r['status']=='pending'))issued=null;error=null;});}catch(e){if(mounted)setState(()=>error=e.toString());}finally{loading=false;}}
  Future<void> generate() async {
    final issue=TextEditingController(),password=TextEditingController(),ticket=TextEditingController();final form=GlobalKey<FormState>();String scope='diagnostics';bool consent=false;
    final data=await showManagedDialog<Map<String,dynamic>>(context:context,builder:(ctx)=>StatefulBuilder(builder:(ctx,local)=>AlertDialog(title:const Text('Authorize account assistance'),content:SingleChildScrollView(child:Form(key:form,child:Column(mainAxisSize:MainAxisSize.min,children:[TextFormField(controller:issue,maxLength:2000,minLines:2,maxLines:4,decoration:const InputDecoration(labelText:'Describe the issue'),validator:(v)=>(v??'').trim().length<5?'Describe the issue':null),TextFormField(controller:ticket,maxLength:32,decoration:const InputDecoration(labelText:'Related ticket ID (optional)')),DropdownButtonFormField<String>(initialValue:scope,decoration:const InputDecoration(labelText:'Permitted access'),items:const [DropdownMenuItem(value:'diagnostics',child:Text('Diagnostics only')),DropdownMenuItem(value:'profile_correction',child:Text('Diagnostics + name correction'))],onChanged:(v){if(v!=null)local(()=>scope=v);}),TextFormField(controller:password,obscureText:true,decoration:const InputDecoration(labelText:'Confirm your password'),validator:(v)=>(v??'').isEmpty?'Enter your password':null),CheckboxListTile(value:consent,onChanged:(v)=>local(()=>consent=v??false),title:const Text('I authorize temporary access for up to 24 hours. I can revoke it anytime.'))]))),actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Cancel')),FilledButton(onPressed:!consent?null:(){if(form.currentState?.validate()==true)Navigator.pop(ctx,{'issue':issue.text.trim(),'scope':scope,'password':password.text,'consent':true,'ticket_id':ticket.text.trim().isEmpty?null:ticket.text.trim()});},child:const Text('Generate code'))])));
    issue.dispose();password.dispose();ticket.dispose();if(data==null||!mounted)return;final api=AppScope.read(context).api;setState(()=>busy=true);try{final result=await api.request(base,method:'POST',body:data);if(mounted)setState((){issued=Map<String,dynamic>.from(result as Map);error=null;});}catch(e){if(mounted)setState(()=>error=e.toString());}finally{if(mounted){setState(()=>busy=false);await load();}}
  }
  Future<void> revoke(String id,{bool old=false}) async {if(!await ask(context,'End this support authorization?')||!mounted)return;final api=AppScope.read(context).api;setState(()=>busy=true);try{await api.request(old?'/v3/support/tickets/$id/revoke':'$base/$id/revoke',method:'POST');if(mounted)setState(()=>issued=null);}catch(e){if(mounted)setState(()=>error=e.toString());}finally{if(mounted){setState(()=>busy=false);await load();}}}
  @override Widget build(BuildContext context){final theme=Theme.of(context);final current=issued;final codeLive=current!=null&&remaining(current['code_expires'])>0;final active=rows.any((r)=>r['status']=='active'&&remaining(r['expires_at'])>0);return PageBody(title:'Account Assistance',subtitle:'Secure technical support for your account',children:[
    WorkspaceIntro(icon:Icons.shield_outlined,title:'You control access',description:'Allow an authorized IntProSec engineer to diagnose an account issue. Never share your password or login OTP.',child:Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[
      const Text('1. Authorize the permitted access.\n2. Share your login mobile and one-time support code.\n3. Revoke access whenever you wish.'),
      const SizedBox(height:12),
      const Wrap(spacing:8,runSpacing:8,children:[Chip(label:Text('Code: 5 minutes')),Chip(label:Text('Session: up to 24 hours'))]),
      const SizedBox(height:14),FilledButton.icon(onPressed:busy||active?null:generate,icon:const Icon(Icons.key),label:const Text('Generate support code'))
    ])),
    if(busy)const LinearProgressIndicator(),if(error!=null)Text(error!,style:TextStyle(color:theme.colorScheme.error)),
    if(current!=null&&codeLive)Surface(child:Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[const Text('Temporary support code'),Container(padding:const EdgeInsets.all(16),margin:const EdgeInsets.symmetric(vertical:12),decoration:BoxDecoration(color:theme.colorScheme.primaryContainer,borderRadius:BorderRadius.circular(12)),child:SelectableText('${current['code']}',style:theme.textTheme.headlineMedium?.copyWith(fontWeight:FontWeight.w800,letterSpacing:5,color:theme.colorScheme.onPrimaryContainer),textAlign:TextAlign.center)),Text('Mobile: ${current['phone']}'),Text('Expires in ${countdown(remaining(current['code_expires']))}'),OutlinedButton.icon(onPressed:()async{await Clipboard.setData(ClipboardData(text:'${current['code']}'));if(context.mounted)ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('Support code copied')));},icon:const Icon(Icons.copy),label:const Text('Copy code'))])),
    const SectionTitle('Assistance history'),if(rows.isEmpty)const Surface(child:Text('No assistance requests yet.')),
    for(final row in rows)Surface(child:Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[Text('${row['issue']}',style:theme.textTheme.titleMedium),Wrap(spacing:8,runSpacing:6,crossAxisAlignment:WrapCrossAlignment.center,children:[StatusPill('${row['status']}'),Text(row['scope']=='profile_correction'?'Name correction permitted':'Diagnostics only')]),Text('Requested ${date(row['created_at'])}'),if(row['agent']!=null)Text('Engineer: ${row['agent']}'),if(row['status']=='active')Text('Access remaining: ${countdown(remaining(row['expires_at']))}'),if('${row['resolution']??''}'.isNotEmpty)Text('Resolution: ${row['resolution']}'),if(['pending','active'].contains(row['status']))OutlinedButton(onPressed:busy?null:()=>revoke('${row['id']}'),child:const Text('Revoke access'))])),
    if(legacy.isNotEmpty)...[const SectionTitle('Earlier support requests'),for(final row in legacy)Surface(child:Column(children:[Text('${row['id']} · ${row['issue']}'),OutlinedButton(onPressed:busy?null:()=>revoke('${row['id']}',old:true),child:const Text('Revoke previous access'))]))]
  ]);}
}
