import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

class DirectPaymentCard extends StatefulWidget {
  const DirectPaymentCard({super.key, required this.loadOrder, required this.amountPaise, this.actionLabel='Pay now',this.autoLoad=false});
  final Future<dynamic> Function() loadOrder;
  final int amountPaise;
  final String actionLabel;
  final bool autoLoad;
  @override State<DirectPaymentCard> createState()=>_DirectPaymentCardState();
}
class _DirectPaymentCardState extends State<DirectPaymentCard>{
  Map? order; String? error; bool loading=false;
  int generation=0;
  @override void initState(){super.initState();if(widget.autoLoad)WidgetsBinding.instance.addPostFrameCallback((_){if(mounted)load();});}
  @override void didUpdateWidget(covariant DirectPaymentCard old){
    super.didUpdateWidget(old);
    if(old.amountPaise!=widget.amountPaise){generation++;order=null;error=null;loading=false;}
  }
  Future<void> load()async{
    final epoch=++generation;
    setState((){loading=true;error=null;order=null;});
    try{
      final result=await widget.loadOrder() as Map;
      if(!mounted||epoch!=generation)return;
      if(result['amount_cents']!=widget.amountPaise)throw Exception('The balance changed. Refresh and try again.');
      final qr=result['qr_data'];final uri=result['upi_uri'];
      if(qr is! String||!qr.startsWith('data:image/png;base64,')||uri is! String||!uri.startsWith('upi://pay?'))throw Exception('Payment details unavailable.');
      setState(()=>order=result);
    }catch(e){if(mounted&&epoch==generation)setState(()=>error='${e}'.replaceFirst('Exception: ',''));}
    finally{if(mounted&&epoch==generation)setState(()=>loading=false);}
  }
  Future<void> open()async{
    final uri=order?['upi_uri'];if(uri is! String)return;
    try{await const MethodChannel('staysync/upi').invokeMethod('open',{'uri':uri});}
    catch(_){if(mounted)setState(()=>error='No compatible UPI app found. Scan the QR from another device.');}
  }
  @override Widget build(BuildContext context){
    final o=order;
    if(widget.amountPaise<=0)return const SizedBox.shrink();
    return Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[
      if(o==null)FilledButton.icon(onPressed:loading?null:load,icon:const Icon(Icons.qr_code),label:Text(loading?'Preparing payment…':widget.actionLabel)),
      if(o!=null)...[
        Center(child:Text('₹${(widget.amountPaise/100).toStringAsFixed(2)}',style:Theme.of(context).textTheme.headlineSmall)),
        Center(child:Container(color:Colors.white,padding:const EdgeInsets.all(8),child:Image.memory(base64Decode((o['qr_data'] as String).split(',').last),width:185,height:185,fit:BoxFit.contain))),
        Center(child:Text('${o['payee']}',style:const TextStyle(fontWeight:FontWeight.w700))),
        Center(child:SelectableText('${o['upi_id']}')),
        const SizedBox(height:8),FilledButton.icon(onPressed:open,icon:const Icon(Icons.smartphone),label:const Text('Pay using UPI app')),
        const Text('Check the recipient and amount. Payment is confirmed only after your PG owner verifies the credit.',textAlign:TextAlign.center),
      ],
      if(error!=null)Padding(padding:const EdgeInsets.only(top:8),child:Text(error!,style:TextStyle(color:Theme.of(context).colorScheme.error))),
    ]);
  }
}
