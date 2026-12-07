import 'package:flutter/material.dart';
import '../../app/controller.dart';
import '../../core/design.dart';

class HelpTicketsPanel extends StatefulWidget {
  const HelpTicketsPanel({super.key});
  @override State<HelpTicketsPanel> createState()=>_HelpTicketsPanelState();
}
class _HelpTicketsPanelState extends State<HelpTicketsPanel> {
  List<Map<String,dynamic>> tickets=[];
  bool busy=false;
  String? error;
  @override void initState(){super.initState();WidgetsBinding.instance.addPostFrameCallback((_) {if(mounted) load();});}
  Future<void> load({String? path,Map<String,dynamic>? body}) async {
    if(busy)return;
    setState((){busy=true;error=null;});
    final api=AppScope.of(context).api;
    try {
      if(path!=null)await api.request(path,method:'POST',body:body);
      final data=await api.request('/v3/support/help') as List;
      if(mounted)setState(()=>tickets=data.map((e)=>Map<String,dynamic>.from(e as Map)).toList());
    }catch(e){if(mounted)setState(()=>error=e.toString());}
    finally{if(mounted)setState(()=>busy=false);}
  }
  Future<void> compose({String? id}) async {
    final input=TextEditingController();
    String category='technical';
    final data=await showDialog<Map<String,dynamic>>(context:context,builder:(ctx)=>StatefulBuilder(builder:(ctx,setLocal)=>AlertDialog(
      title:Text(id==null?'Raise a support ticket':'Reply to support'),
      content:Column(mainAxisSize:MainAxisSize.min,children:[
        if(id==null)DropdownButton<String>(value:category,items:[for(final c in ['technical','account','payment','other'])DropdownMenuItem(value:c,child:Text(c))],onChanged:(v){if(v!=null)setLocal(()=>category=v);}),
        TextField(controller:input,maxLength:2000,maxLines:4,decoration:const InputDecoration(labelText:'Describe your issue or reply'))]),
      actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Cancel')),FilledButton(onPressed:(){if(input.text.trim().length>=(id==null?5:1))Navigator.pop(ctx,{'body':input.text.trim(),if(id==null)'category':category});},child:const Text('Send'))])));
    input.dispose();
    if(data!=null&&mounted)await load(path:id==null?'/v3/support/help':'/v3/support/help/$id/reply',body:data);
  }
  @override Widget build(BuildContext context)=>Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[
    FilledButton.icon(onPressed:busy?null:()=>compose(),icon:const Icon(Icons.add),label:const Text('Raise a support ticket')),
    OutlinedButton(onPressed:busy?null:()=>load(),child:const Text('Refresh tickets')),
    if(busy)const LinearProgressIndicator(),if(error!=null)Text(error!),
    if(!busy&&tickets.isEmpty)const Text('No support tickets yet.'),
    for(final t in tickets)Surface(child:ExpansionTile(title:Text('${t['category']} · ${t['status']}'),subtitle:Text('Ticket ${t['id']}'),children:[
      for(final m in (t['messages'] as List? ?? []))ListTile(title:Text('${m['sender']}'),subtitle:Text('${m['body']}')),
      if(t['status']=='open')TextButton(onPressed:busy?null:()=>compose(id:t['id'] as String),child:const Text('Reply'))]))
  ]);
}
