import 'dart:math';
import 'package:flutter/material.dart';
import '../../app/controller.dart';
import '../../core/design.dart';

String _money(dynamic p)=>inr((num.tryParse('$p')??0)/100);
String _depositStatus(Map<String,dynamic> r) {
  final due=num.tryParse('${r['outstanding_paise']}')??0;
  final held=num.tryParse('${r['held_paise']}')??0;
  final refunded=num.tryParse('${r['refunded_paise']}')??0;
  if(refunded>0)return held>0?'Partially refunded':'Fully refunded';
  if(due>0)return held>0?'Partially collected':'Payment pending';
  if(held>0)return 'Paid';
  return r['collection_closed']==true?'Closed':'No deposit due';
}
String _operationId()=>List.generate(32,(_)=>Random.secure().nextInt(16).toRadixString(16)).join();

/// Security deposit ledger: never initiates a payment or changes monthly rent.
class ResidentDepositsPage extends StatefulWidget {
  const ResidentDepositsPage({super.key,this.residentId});
  final int? residentId;
  @override State<ResidentDepositsPage> createState()=>_ResidentDepositsPageState();
}
class _ResidentDepositsPageState extends State<ResidentDepositsPage>{
  List<Map<String,dynamic>>? rows;
  String? error;
  bool loading=false;
  @override void didChangeDependencies(){super.didChangeDependencies();if(rows==null&&!loading&&error==null)load();}
  Future<void> load()async{
    final app=AppScope.of(context);
    if(loading)return;
    setState(()=>loading=true);
    try{
      final raw=await app.api.request('/v3/resident-deposits${widget.residentId==null?'':'/${widget.residentId}'}');
      final list=raw is List?raw:[raw];
      if(mounted)setState((){rows=list.map((x)=>Map<String,dynamic>.from(x as Map)).toList();error=null;});
    }catch(e){if(mounted)setState(()=>error='$e');}
    finally{if(mounted)setState(()=>loading=false);}
  }
  Future<void> transfer(Map<String,dynamic> row,String action)async{
    final app=AppScope.read(context);
    final result=await showDialog<Map<String,dynamic>>(context:context,barrierDismissible:false,builder:(_)=>_DepositTransferDialog(
      row:row,action:action,submit:(data)async=>Map<String,dynamic>.from(await app.api.request('/v3/resident-deposits/${row['resident_id']}/transactions',method:'POST',body:data) as Map)));
    if(result!=null&&mounted)setState(()=>rows=rows!.map((r)=>r['resident_id']==result['resident_id']?result:r).toList());
  }
  @override Widget build(BuildContext context){
    final owner=AppScope.of(context).profile['role']=='owner';
    final data=rows??<Map<String,dynamic>>[];
    num total(String key)=>data.fold<num>(0,(n,r)=>n+(num.tryParse('${r[key]}')??0));
    return PageBody(title:'Security deposits',refresh:load,children:[
      if(error!=null)Surface(child:Column(children:[Text(error!),TextButton(onPressed:loading?null:load,child:const Text('Retry'))])),
      if(loading)const LinearProgressIndicator(),
      if(rows!=null&&data.isEmpty)const EmptyState('No security deposits recorded.'),
      if(data.isNotEmpty)...[
        HeroCard(label:'Deposit held',value:_money(total('held_paise')),detail:owner?'${data.length} deposit accounts':'Refundable security deposit'),
        Surface(child:LayoutBuilder(builder:(context,box){
          final columns=box.maxWidth<250||MediaQuery.textScalerOf(context).scale(14)>21?1:2;
          final width=(box.maxWidth-(columns-1)*12)/columns;
          return Wrap(spacing:12,runSpacing:14,children:[
            for(final item in const [['Required','required_paise'],['Collected','collected_paise'],['Outstanding','outstanding_paise'],['Refunded','refunded_paise']])
              SizedBox(width:width,child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
                Text(item[0],style:Theme.of(context).textTheme.labelMedium),
                const SizedBox(height:3),
                Text(_money(total(item[1])),style:Theme.of(context).textTheme.titleLarge?.copyWith(fontWeight:FontWeight.w800)),
              ])),
          ]);
        })),
        if(owner)const SectionTitle('Resident deposits'),
      ],
      for(final row in data)Surface(child:Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[
        Row(crossAxisAlignment:CrossAxisAlignment.start,children:[
          const CircleAvatar(child:Icon(Icons.person_outline)),
          const SizedBox(width:12),
          Expanded(child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
            Text('${row['resident_name']??'Resident'}',style:Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight:FontWeight.w800)),
            if('${row['resident_phone']??''}'.isNotEmpty)Text('${row['resident_phone']}'),
            const SizedBox(height:5),
            Text(_depositStatus(row),style:TextStyle(color:Theme.of(context).colorScheme.primary,fontWeight:FontWeight.w600)),
          ])),
          const SizedBox(width:6),
          Flexible(child:Text(_money(row['held_paise']),textAlign:TextAlign.end,style:Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight:FontWeight.w800))),
        ]),
        const Divider(height:24),
        Text('Due: ${_money(row['outstanding_paise'])} · Returned: ${_money(row['refunded_paise'])}'),
        if(owner)...[
          const SizedBox(height:14),
          FilledButton.tonalIcon(onPressed:(num.tryParse('${row['outstanding_paise']}')??0)>0&&row['collection_closed']!=true&& (num.tryParse('${row['refunded_paise']}')??0)==0?()=>transfer(row,'collect'):null,icon:const Icon(Icons.add_circle_outline),label:const Text('Record collection')),
          const SizedBox(height:8),
          OutlinedButton.icon(onPressed:(num.tryParse('${row['held_paise']}')??0)>0?()=>transfer(row,'refund'):null,icon:const Icon(Icons.assignment_return_outlined),label:const Text('Record refund')),
        ],
        if((row['entries'] as List? ?? []).isNotEmpty)...[
          const Divider(height:24),
          ExpansionTile(tilePadding:EdgeInsets.zero,childrenPadding:EdgeInsets.zero,title:const Text('Transaction history'),children:[
            for(final entry in row['entries'] as List)ListTile(contentPadding:EdgeInsets.zero,title:Text('${entry['action']=='refund'?'Refund':'Collection'} · ${_money(entry['amount_paise'])}'),subtitle:Text('${entry['reference']}\n${'${entry['at']}'.split('T').first}')),
          ]),
        ],
      ])),
    ]);
  }
}
class _DepositTransferDialog extends StatefulWidget {
  const _DepositTransferDialog({required this.row,required this.action,required this.submit});
  final Map<String,dynamic> row;
  final String action;
  final Future<Map<String,dynamic>> Function(Map<String,dynamic>) submit;
  @override State<_DepositTransferDialog> createState()=>_DepositTransferDialogState();
}
class _DepositTransferDialogState extends State<_DepositTransferDialog>{
  final amount=TextEditingController(),reference=TextEditingController();
  final form=GlobalKey<FormState>(),operationId=_operationId();
  bool verified=false,busy=false;String? error;
  @override void dispose(){amount.dispose();reference.dispose();super.dispose();}
  Future<void> save()async{
    if(busy||!verified||!form.currentState!.validate())return;
    setState(()=>busy=true);
    try{final result=await widget.submit({'action':widget.action,'amount':amount.text.trim(),'reference':reference.text.trim(),'verified':true,'operation_id':operationId});
      if(mounted)Navigator.pop(context,result);
    }catch(e){if(mounted)setState(()=>error='$e');}
    finally{if(mounted)setState(()=>busy=false);}
  }
  @override Widget build(BuildContext context){
    final limit=(num.tryParse('${widget.row[widget.action=='refund'?'held_paise':'outstanding_paise']}')??0)/100;
    return PopScope(canPop:!busy,child:AlertDialog(title:Text(widget.action=='refund'?'Record deposit refund':'Record deposit collection'),content:SingleChildScrollView(child:Form(key:form,child:Column(mainAxisSize:MainAxisSize.min,children:[
      Text('Maximum: ${inr(limit)}. Record only an actual external transfer.'),const SizedBox(height:12),
      TextFormField(controller:amount,enabled:!busy,keyboardType:const TextInputType.numberWithOptions(decimal:true),decoration:const InputDecoration(labelText:'Amount (₹)'),validator:(v){final n=num.tryParse(v??'');return n==null||!n.isFinite||n<=0||n>limit?'Enter a valid amount':null;}),
      const SizedBox(height:12),TextFormField(controller:reference,enabled:!busy,maxLength:120,decoration:const InputDecoration(labelText:'Transfer reference'),validator:(v)=>(v??'').trim().length<3?'Enter reference':null),
      CheckboxListTile(contentPadding:EdgeInsets.zero,value:verified,onChanged:busy?null:(v)=>setState(()=>verified=v??false),title:const Text('I verified the external transfer.')),
      if(error!=null)Text(error!,style:TextStyle(color:Theme.of(context).colorScheme.error)),
    ]))),actions:[TextButton(onPressed:busy?null:()=>Navigator.pop(context),child:const Text('Cancel')),FilledButton(onPressed:busy||!verified?null:save,child:Text(busy?'Recording…':'Record'))]));
  }
}
