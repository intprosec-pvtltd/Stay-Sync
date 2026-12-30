import '../../core/managed_dialog.dart';
import 'dart:async';
import 'dart:convert';
import 'package:file_picker/file_picker.dart';
import 'package:share_plus/share_plus.dart';
import 'package:flutter/material.dart';
import '../../app/controller.dart';
import '../../core/design.dart';

class HelpTicketsPanel extends StatefulWidget {
  const HelpTicketsPanel({super.key,this.ticketId});
  final String? ticketId;
  @override State<HelpTicketsPanel> createState()=>_HelpTicketsPanelState();
}
class _HelpTicketsPanelState extends State<HelpTicketsPanel> {
  List<Map<String,dynamic>> tickets=[];
  bool busy=false, more=false;
  Timer? timer;
  bool polling=false;
  int offset=0;
  String? error, notice;
  String filter='all';
  String human(dynamic v){final text='$v'.replaceAll('_',' ');return text.isEmpty?text:text[0].toUpperCase()+text.substring(1);}
  String date(dynamic v)=>v is num?DateTime.fromMillisecondsSinceEpoch((v*1000).toInt()).toLocal().toString().substring(0,16):'';
  ModalRoute<dynamic>? _route;
  @override void didChangeDependencies() {
    super.didChangeDependencies();
    _route = ModalRoute.of(context);
  }
  @override void initState(){super.initState();WidgetsBinding.instance.addPostFrameCallback((_) {if(mounted) load();});timer=Timer.periodic(const Duration(seconds:15),(_){if(mounted&&_route?.isCurrent==true&&WidgetsBinding.instance.lifecycleState==AppLifecycleState.resumed&&widget.ticketId==null&&offset==0&&!busy&&!polling)quietLoad();});}
  @override void dispose(){timer?.cancel();super.dispose();}
  Future<void> quietLoad() async {polling=true;try{final data=await AppScope.read(context).api.request('/v3/support/help?offset=0&limit=50') as List;if(mounted&&!busy&&offset==0)setState((){tickets=data.map((e)=>Map<String,dynamic>.from(e as Map)).toList();more=data.length==50;});}catch(_){/* Keep last successful results. */}finally{polling=false;}}
  Future<void> attach(String id) async {final pick=await FilePicker.platform.pickFiles(type:FileType.custom,allowedExtensions:['pdf','png','jpg','jpeg'],withData:true);if(!mounted||pick==null)return;final f=pick.files.single;if(f.bytes==null||f.size>2*1024*1024){setState(()=>error='Choose a PDF or image up to 2 MB.');return;}await load(path:'/v3/support/help/$id/attachments',body:{'name':f.name,'content':base64Encode(f.bytes!)});}
  Future<void> openFile(String id,String file) async {try{final data=await AppScope.read(context).api.request('/v3/support/help/$id/attachments/$file') as Map;if(!mounted)return;await Share.shareXFiles([XFile.fromData(base64Decode(data['content'] as String),mimeType:data['mime'] as String,name:data['name'] as String)]);}catch(e){if(mounted)setState(()=>error=e.toString());}}
  Future<void> rate(String id) async {final rating=await showDialog<int>(context:context,builder:(ctx)=>SimpleDialog(title:const Text('Rate your support experience'),children:[for(int n=1;n<=5;n++)SimpleDialogOption(onPressed:()=>Navigator.pop(ctx,n),child:Text('$n / 5'))]));if(rating!=null&&mounted)await load(path:'/v3/support/help/$id/rating',body:{'rating':rating});}
  Future<void> load({String? path,Map<String,dynamic>? body,int? page}) async {
    if(!mounted||busy)return;
    setState((){busy=true;error=null;notice=null;});
    final api=AppScope.read(context).api;
    try {
      if(path!=null){await api.request(path,method:'POST',body:body);if(mounted)setState(()=>notice='Your request was submitted.');}
      final target=page??offset;
      final data=widget.ticketId==null?await api.request('/v3/support/help?offset=$target&limit=50') as List:[await api.request('/v3/support/help/${Uri.encodeComponent(widget.ticketId!)}/notification-target')];
      if(mounted)setState((){tickets=data.map((e)=>Map<String,dynamic>.from(e as Map)).toList();offset=target;more=data.length==50;});
    }catch(e){if(mounted)setState(()=>error=e.toString());}
    finally{if(mounted)setState(()=>busy=false);}
  }
  Future<void> compose({String? id,bool reopen=false}) async {
    final input=TextEditingController(),subject=TextEditingController();
    final form=GlobalKey<FormState>();
    String category='technical';
    final data=await showManagedDialog<Map<String,dynamic>>(context:context,builder:(ctx)=>StatefulBuilder(builder:(ctx,setLocal)=>AlertDialog(
      title:Text(id==null?'Raise a support ticket':reopen?'Reopen ticket':'Reply to support'),
      content:SingleChildScrollView(child:Form(key:form,child:Column(mainAxisSize:MainAxisSize.min,crossAxisAlignment:CrossAxisAlignment.stretch,children:[
        if(id==null)...[TextFormField(controller:subject,maxLength:160,decoration:const InputDecoration(labelText:'Subject'),validator:(v)=>v==null||v.trim().isEmpty?'Enter a subject':null),const SizedBox(height:10),DropdownButtonFormField<String>(initialValue:category,decoration:const InputDecoration(labelText:'Category'),items:[for(final c in ['technical','account','payment','other'])DropdownMenuItem(value:c,child:Text(human(c)))],onChanged:(v){if(v!=null)setLocal(()=>category=v);}),const SizedBox(height:10)],
        TextFormField(controller:input,maxLength:2000,minLines:3,maxLines:5,decoration:InputDecoration(labelText:reopen?'Reason for reopening':'Describe your issue or reply'),validator:(v)=>(v??'').trim().length<(id==null?5:1)?'Please enter a message':null),
        const Text('Never include passwords, OTPs or banking credentials.')]))),
      actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Cancel')),FilledButton(onPressed:(){if(form.currentState?.validate()==true)Navigator.pop(ctx,{'body':input.text.trim(),if(id==null)...{'category':category,'subject':subject.text.trim()}});},child:const Text('Submit'))])));
    input.dispose();subject.dispose();
    if(data!=null&&mounted)await load(path:id==null?'/v3/support/help':'/v3/support/help/$id/${reopen?'reopen':'reply'}',body:data,page:id==null?0:offset);
  }
  @override Widget build(BuildContext context){final theme=Theme.of(context);final visible=tickets.where((t)=>filter=='all'||t['status']==filter);return Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[
    WorkspaceIntro(icon:Icons.support_agent,title:'How can we help?',description:'Raise a ticket and follow the conversation with our IntProSec support team.',child:FilledButton.icon(onPressed:busy?null:()=>compose(),icon:const Icon(Icons.add),label:const Text('Raise a support ticket'))),
    const SectionTitle('My tickets'),
    Text('Tickets on this page',style:theme.textTheme.bodySmall),
    const SizedBox(height:8),
    Wrap(spacing:8,runSpacing:8,children:[
      for(final entry in [('open','Open'),('in_progress','In progress'),('waiting_customer','Waiting for you'),('closed','Closed')])
        Chip(label:Text('${entry.$2}: ${tickets.where((t)=>t['status']==entry.$1).length}'))
    ]),
    const SizedBox(height:12),
    DropdownButtonFormField<String>(initialValue:filter,decoration:const InputDecoration(labelText:'Filter by status'),items:[for(final s in ['all','open','in_progress','waiting_customer','closed'])DropdownMenuItem(value:s,child:Text(human(s)))],onChanged:(v){if(v!=null)setState(()=>filter=v);}),
    const SizedBox(height:12),
    if(busy)const LinearProgressIndicator(),if(error!=null)Padding(padding:const EdgeInsets.all(8),child:Text(error!,style:TextStyle(color:theme.colorScheme.error))),if(notice!=null)Text(notice!),
    if(!busy&&error==null&&visible.isEmpty)const Surface(child:EmptyState('No tickets in this view. Raise a ticket to contact our support team.')),
    for(final t in visible)Surface(child:ExpansionTile(initiallyExpanded:widget.ticketId==t['id'],key:ValueKey(t['id']),tilePadding:const EdgeInsets.symmetric(horizontal:8),childrenPadding:const EdgeInsets.all(12),title:Text('${t['subject']??t['category']}',style:const TextStyle(fontWeight:FontWeight.w600)),subtitle:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[Wrap(spacing:8,runSpacing:5,crossAxisAlignment:WrapCrossAlignment.center,children:[StatusPill('${t['status']}'),Text(human(t['category']),style:theme.textTheme.bodySmall)]),const SizedBox(height:4),Text(date(t['updated_at']),style:theme.textTheme.bodySmall)]),children:[
      SelectableText('Ticket ${t['id']}'),Text('Priority: ${human(t['priority']??'normal')}'),const SizedBox(height:8),
      for(final m in (t['messages'] as List? ?? []))Align(alignment:m['sender']=='customer'?Alignment.centerRight:Alignment.centerLeft,child:Card(color:m['sender']=='customer'?theme.colorScheme.primaryContainer:theme.colorScheme.surfaceContainerHighest,child:Padding(padding:const EdgeInsets.all(12),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[Text(m['sender']=='customer'?'You':'Support',style:theme.textTheme.labelMedium),const SizedBox(height:4),Text('${m['body']}'),Text(date(m['created_at']),style:theme.textTheme.labelSmall)])))),
      if('${t['resolution']??''}'.isNotEmpty)Text('Resolution: ${t['resolution']}'),
      for(final f in (t['attachments'] as List? ?? []))TextButton.icon(onPressed:()=>openFile('${t['id']}','${f['id']}'),icon:const Icon(Icons.attach_file),label:Text('${f['name']}')),
      if(t['status']!='closed')OutlinedButton.icon(onPressed:busy?null:()=>attach('${t['id']}'),icon:const Icon(Icons.attach_file),label:const Text('Attach screenshot or PDF')),
      if(t['status']=='closed')OutlinedButton.icon(onPressed:busy?null:()=>rate('${t['id']}'),icon:const Icon(Icons.star_outline),label:Text(t['rating']==null?'Rate support':'Rating: ${t['rating']}/5')),
      OutlinedButton.icon(onPressed:busy?null:()=>compose(id:t['id'] as String,reopen:t['status']=='closed'),icon:Icon(t['status']=='closed'?Icons.refresh:Icons.reply),label:Text(t['status']=='closed'?'Reopen ticket':'Reply'))])),
    if(offset>0||more)Row(mainAxisAlignment:MainAxisAlignment.spaceBetween,children:[TextButton(onPressed:busy||offset==0?null:()=>load(page:offset-50),child:const Text('Previous')),TextButton(onPressed:busy||!more?null:()=>load(page:offset+50),child:const Text('Next'))])
  ]);}
}
