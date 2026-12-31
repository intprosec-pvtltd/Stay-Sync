import 'dart:convert';
import 'dart:math';
import 'dart:typed_data';
import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import '../../app/controller.dart';
import '../../core/design.dart';

class ResidentBulkPage extends StatefulWidget {
  const ResidentBulkPage({super.key});
  @override State<ResidentBulkPage> createState()=>_ResidentBulkPageState();
}
class _ResidentBulkPageState extends State<ResidentBulkPage>{
  Map<String,dynamic>? settings,preview,result;
  List<Map<String,dynamic>> invitations=[];
  String? error,operationId;
  bool busy=false,initialized=false;
  @override void didChangeDependencies(){super.didChangeDependencies();if(!initialized){initialized=true;load();}}
  Future<bool> work(Future<void> Function() task)async{
    if(busy)return false;
    setState((){busy=true;error=null;});
    try{await task();return true;}catch(e){if(mounted)setState(()=>error='$e');return false;}
    finally{if(mounted)setState(()=>busy=false);}
  }
  Future<void> load()async{
    final app=AppScope.read(context);
    await work(()async{
      final config=await app.api.request('/v3/resident-import/template');
      final rows=await app.api.request('/v3/resident-import/invitations');
      if(mounted)setState((){settings=Map<String,dynamic>.from(config as Map);invitations=(rows as List).map((x)=>Map<String,dynamic>.from(x as Map)).toList();});
    });
  }
  Future<void> upload()async{
    final app=AppScope.read(context);
    await work(()async{
      final file=await FilePicker.platform.pickFiles(type:FileType.custom,allowedExtensions:['csv','xlsx'],withData:true);
      if(file==null||!mounted)return;
      final item=file.files.single;
      if(item.bytes==null||item.size>2*1024*1024)throw Exception('Select a CSV or Excel file up to 2 MB.');
      setState((){preview=null;result=null;});
      final data=await app.api.upload('/v3/resident-import/preview',item.name,item.bytes!,item.extension?.toLowerCase()=='xlsx'?'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet':'text/csv');
      if(mounted)setState((){preview=Map<String,dynamic>.from(data as Map);operationId=List.generate(32,(_)=>Random.secure().nextInt(16).toRadixString(16)).join();});
    });
  }
  Future<void> create()async{
    if(busy||preview==null||operationId==null)return;
    final app=AppScope.read(context),rows=preview!['rows'] as List;
    final confirmed=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Create resident accounts?'),content:Text('Create ${rows.length} residents and queue individual login SMS messages.'),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Create accounts'))]));
    if(confirmed!=true||!mounted)return;
    await work(()async{
      final data=await app.api.request('/v3/resident-import/commit',method:'POST',body:{'rows':rows.map((r)=>r['data']).toList(),'operation_id':operationId});
      if(mounted)setState((){result=Map<String,dynamic>.from(data as Map);preview=null;});
      try{await app.refresh();}catch(_){}
    });
    if(mounted&&result!=null)await load();
  }
  Future<void> resend(Map<String,dynamic> row)async{
    final app=AppScope.read(context);
    final yes=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Resend login SMS?'),content:Text('Generate new temporary access for ${row['name']}. Previous temporary access will stop working.'),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Resend'))]));
    if(yes!=true||!mounted)return;
    final sent=await work(()async{await app.api.request('/v3/resident-import/invitations/${row['id']}/resend',method:'POST');});
    if(sent&&mounted)await load();
  }
  @override Widget build(BuildContext context){
    final rows=preview?['rows'] as List? ?? [];
    final configured=settings?['sms_configured']==true;
    return PageBody(title:'Bulk resident upload',refresh:load,children:[
      Surface(child:Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[
        const Text('Upload up to 100 residents using the CSV or Excel template.'),
        const SizedBox(height:12),
        if(settings!=null)...[
          OutlinedButton.icon(onPressed:busy?null:()=>saveBytes(context,Uint8List.fromList(utf8.encode((settings!['columns'] as List).join(',')+'\r\n')),'StaySync_resident_import.csv'),icon:const Icon(Icons.download),label:const Text('Download CSV template')),
          for(final property in settings!['properties'] as List)Text('Property ID ${property['id']} · ${property['name']}'),
          const SizedBox(height:12),
          if(!configured)Text('Invitation SMS is not configured. Preview only.',style:TextStyle(color:Theme.of(context).colorScheme.error)),
        ],
        FilledButton.icon(onPressed:busy?null:upload,icon:const Icon(Icons.upload_file),label:const Text('Choose CSV or XLSX')),
      ])),
      if(busy)const LinearProgressIndicator(),
      if(error!=null)Surface(child:Text(error!,style:TextStyle(color:Theme.of(context).colorScheme.error))),
      if(preview!=null)...[
        SectionTitle('Review ${rows.length} residents'),
        Text('${preview!['valid_count']} valid records'),
        for(final row in rows)Surface(child:ListTile(contentPadding:EdgeInsets.zero,leading:Icon(row['valid']==true?Icons.check_circle_outline:Icons.error_outline,color:row['valid']==true?Colors.green:Theme.of(context).colorScheme.error),title:Text('${row['data']['name']??'Row ${row['row']}'}'),subtitle:Text(row['valid']==true?'${row['data']['phone']} · Room ${row['data']['room']}, bed ${row['data']['bed']}':'${row['error']}'))),
        FilledButton(onPressed:busy||!configured||preview!['sms_configured']!=true||preview!['valid_count']!=rows.length?null:create,child:Text('Create ${rows.length} accounts & queue SMS')),
      ],
      if(result!=null)Surface(child:Text('${result!['created']} resident accounts created.')),
      const SectionTitle('Invitation status'),
      OutlinedButton.icon(onPressed:busy?null:load,icon:const Icon(Icons.refresh),label:const Text('Refresh status')),
      if(invitations.isEmpty)const EmptyState('No bulk invitations yet.'),
      for(final row in invitations)Surface(child:Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[
        Text('${row['name']}',style:const TextStyle(fontWeight:FontWeight.bold)),
        Text('${row['phone']} · ${row['status']}'),
        if(configured&&!['pending','sending','activated','cancelled'].contains(row['status']))TextButton(onPressed:busy?null:()=>resend(row),child:const Text('Resend login SMS')),
      ])),
      const Text('Accepted means submitted to the SMS provider, not confirmed delivery.'),
    ]);
  }
}
