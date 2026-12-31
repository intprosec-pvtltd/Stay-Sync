import 'dart:convert';
import 'package:flutter/foundation.dart' as foundation;
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:http/http.dart' as http;
import 'package:image_picker/image_picker.dart';
import 'package:share_plus/share_plus.dart';

const billingStates = <String,String>{
 '01':'Jammu and Kashmir','02':'Himachal Pradesh','03':'Punjab','04':'Chandigarh','05':'Uttarakhand','06':'Haryana','07':'Delhi','08':'Rajasthan','09':'Uttar Pradesh','10':'Bihar','11':'Sikkim','12':'Arunachal Pradesh','13':'Nagaland','14':'Manipur','15':'Mizoram','16':'Tripura','17':'Meghalaya','18':'Assam','19':'West Bengal','20':'Jharkhand','21':'Odisha','22':'Chhattisgarh','23':'Madhya Pradesh','24':'Gujarat','26':'Dadra and Nagar Haveli and Daman and Diu','27':'Maharashtra','29':'Karnataka','30':'Goa','31':'Lakshadweep','32':'Kerala','33':'Tamil Nadu','34':'Puducherry','35':'Andaman and Nicobar Islands','36':'Telangana','37':'Andhra Pradesh','38':'Ladakh'};

class OwnerSubscriptionPage extends StatefulWidget {
 const OwnerSubscriptionPage({super.key,required this.apiBase,required this.bearerToken,this.currentBearerToken,this.client});
 final String apiBase,bearerToken;
 final String? Function()? currentBearerToken;
 final http.Client? client;
 @override State<OwnerSubscriptionPage> createState()=>_OwnerSubscriptionPageState();
}
class _OwnerSubscriptionPageState extends State<OwnerSubscriptionPage> with WidgetsBindingObserver {
 Map<String,dynamic>? data, quote, order;
 String? error, invoiceId;
 int months=1;
 bool busy=false, renewing=false;
 // First iOS beta: existing subscription access/status only. Keep the
 // Android checkout unchanged; production iOS billing requires review.
 bool get _iosStatusOnly => !foundation.kIsWeb && foundation.defaultTargetPlatform == foundation.TargetPlatform.iOS;
 late final http.Client client=widget.client??http.Client();
 final utr=TextEditingController();
 XFile? proof;
 String get root=>'${widget.apiBase.replaceFirst(RegExp(r'/$'),'')}/api/owner-subscriptions';
 Map<String,String> get headers {
  final token=widget.currentBearerToken==null?widget.bearerToken:widget.currentBearerToken!();
  if(token==null||token.isEmpty)throw const FormatException('Please sign in again.');
  return {'Authorization':'Bearer $token'};
 }
 @override void initState(){super.initState();WidgetsBinding.instance.addObserver(this);load();}
 @override void dispose(){WidgetsBinding.instance.removeObserver(this);utr.dispose();if(widget.client==null)client.close();super.dispose();}
 @override void didChangeAppLifecycleState(AppLifecycleState state){if(state==AppLifecycleState.resumed&&!busy)load();}
 String friendly(Object e){if(e is FormatException)return e.message;return 'Could not complete the request. Please try again.';}
 String responseError(http.Response r){
  if(r.statusCode==402)return 'Your subscription needs renewal.';
  if(r.statusCode==401)return 'Please sign in again.';
  if(r.statusCode==403)return 'This account cannot access subscription billing.';
  try{final d=(jsonDecode(r.body) as Map)['detail'];if(d is List)return 'Please check your billing details and try again.';
   if(d is String&&d.length<=180&&!d.contains('Traceback'))return d.contains('GST billing profile required')?'Add billing details before continuing.':d;
  }catch(_){}
  return 'Could not complete the request. Please try again.';
 }
 Future<Map<String,dynamic>> call(String path,{bool post=false,Object? body}) async {
  final u=Uri.parse(path=='/trial/start'?'${widget.apiBase.replaceFirst(RegExp(r'/$'),'')}/api/trial/start':'$root$path');
  final r=await (post?client.post(u,headers:{...headers,'Content-Type':'application/json'},body:jsonEncode(body??{})):client.get(u,headers:headers)).timeout(const Duration(seconds:20));
  if(r.statusCode>=400)throw FormatException(responseError(r));
  return Map<String,dynamic>.from(jsonDecode(r.body) as Map);
 }
 Future<void> run(Future<void> Function() fn) async {
  if(busy||!mounted)return;setState((){busy=true;error=null;});
  try{await fn();}catch(e){if(mounted){setState(()=>error=friendly(e));if(data!=null)ScaffoldMessenger.maybeOf(context)?.showSnackBar(SnackBar(content:Text(friendly(e))));}}finally{if(mounted)setState(()=>busy=false);}
 }
 Future<void> fetch() async {
  final result=await call('/me');
  if (_iosStatusOnly) {
    if (mounted) setState(() { data=result; quote=null; });
    return;
  }
  final q=months==1?Map<String,dynamic>.from(result['estimate'] as Map):await call('/me/quote?months=$months');
  final payments=result['payments'] as List? ?? [];
  final due=(result['invoices'] as List? ?? []).where((i)=>i is Map&&i['status']=='unpaid'&&(i['amount_cents'] as num? ?? 0)>0&&!payments.any((p)=>'${p['invoice_id']}'=='${i['id']}'&&p['status']=='pending')).toList();
  final account=result['upi'];
  if(mounted)setState((){
    data=result;quote=q;
    if(account?['enabled']!=true||order?['upi_id']!=account?['upi_id']||order?['payee']!=account?['payee']||!due.any((i)=>'${i['id']}'==invoiceId&&i['amount_cents']==order?['amount_cents'])){
      order=null;invoiceId=null;proof=null;utr.clear();
    }
  });

 }
 Future<void> load()=>run(fetch);
 Future<void> startTrial()=>run(() async {await call('/trial/start',post:true);await fetch();});
 Future<void> selectTerm(int n)=>run(() async {final q=await call('/me/quote?months=$n');if(mounted)setState((){months=n;quote=q;});});
 String money(dynamic paise)=>paise is num?'₹${(paise/100).toStringAsFixed(2)}':'—';
 // Show only the server-calculated total. Tax details remain in official invoices.
 Widget chargeLines(Map value,{bool total=false}){
  return total?Row(children:[const Expanded(child:Text('Total payable')),Text(money(value['amount_cents']),style:const TextStyle(fontWeight:FontWeight.w700))]):const SizedBox.shrink();
 }
 String label(int n)=>n==1?'Monthly':n==3?'Quarterly':'Annual';
 String status(dynamic value)=>switch('$value'){'paid'=>'Paid','pending'=>'Under review','approved'=>'Verified','rejected'=>'Not verified','unpaid'=>'Payment due',_=> '$value'.replaceAll('_',' ')};
 Widget card(Widget child)=>Card(elevation:0,margin:const EdgeInsets.only(bottom:12),shape:RoundedRectangleBorder(borderRadius:BorderRadius.circular(18),side:BorderSide(color:Theme.of(context).colorScheme.outlineVariant)),child:Padding(padding:const EdgeInsets.all(18),child:child));
 Future<void> editBilling() async {
  final old=Map<String,dynamic>.from(data?['billing_profile'] as Map? ?? {});
  final draft=Map<String,dynamic>.from(old);final form=GlobalKey<FormState>();
  String? state=billingStates.containsKey(draft['state'])?draft['state'] as String:null;
  final saved=await showDialog<Map<String,dynamic>>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Billing details'),content:Form(key:form,child:SingleChildScrollView(child:Column(mainAxisSize:MainAxisSize.min,children:[
   TextFormField(initialValue:'${draft['name']??''}',decoration:const InputDecoration(labelText:'Name or business name'),maxLength:160,validator:(v)=>(v??'').trim().length<2?'Enter your name':null,onSaved:(v)=>draft['name']=v!.trim()),
   TextFormField(initialValue:'${draft['address']??''}',decoration:const InputDecoration(labelText:'Billing address'),maxLength:500,maxLines:2,validator:(v)=>(v??'').trim().length<5?'Enter a valid address':null,onSaved:(v)=>draft['address']=v!.trim()),
   DropdownButtonFormField<String>(initialValue:state,isExpanded:true,decoration:const InputDecoration(labelText:'Billing state'),items:billingStates.entries.map((e)=>DropdownMenuItem(value:e.key,child:Text(e.value,overflow:TextOverflow.ellipsis))).toList(),onChanged:(v)=>state=v,validator:(v)=>v==null?'Select your billing state':null,onSaved:(v)=>draft['state']=v),
   TextFormField(initialValue:'${draft['gstin']??''}',decoration:const InputDecoration(labelText:'GSTIN (optional for businesses)'),maxLength:15,textCapitalization:TextCapitalization.characters,validator:(v){final x=(v??'').trim().toUpperCase();return x.isNotEmpty&&(!RegExp(r'^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][A-Z0-9]Z[A-Z0-9]$').hasMatch(x)||!x.startsWith(state??'!'))?'Check GSTIN and billing state':null;},onSaved:(v)=>draft['gstin']=(v??'').trim().toUpperCase()),
  ]))),actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Cancel')),FilledButton(onPressed:(){if(form.currentState!.validate()){form.currentState!.save();Navigator.pop(ctx,draft);}},child:const Text('Save'))]));
  if(saved==null||!mounted)return;
  await run(() async {await call('/me/billing-profile',post:true,body:saved);await fetch();});
 }
 Future<void> createInvoice() async {
  final q=quote;final period=data?['renewal_period']??data?['current_period'];
  if(q==null||q['supplier_required']==true||q['profile_required']==true||q['amount_cents'] is! int||q['amount_cents']<=0||period==null)return;
  final confirm=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Confirm subscription'),content:SingleChildScrollView(child:Column(mainAxisSize:MainAxisSize.min,crossAxisAlignment:CrossAxisAlignment.start,children:[Text('${label(months)} plan'),const SizedBox(height:8),chargeLines(q,total:true),const SizedBox(height:8),const Text('Manual renewal. No automatic debit.')])),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Continue'))]));
  if(confirm!=true||!mounted)return;
  await run(() async {final i=await call('/me/invoice/$period?months=$months&expected_amount_cents=${q['amount_cents']}',post:true);await fetch();if(data?['upi']?['enabled']==true&&i['status']!='paid'){final id='${i['id']}';final o=await call('/me/direct-order/$id',post:true);if(mounted)setState((){invoiceId=id;order=o;utr.clear();proof=null;});}});
 }
 Future<void> checkout(String id)=>run(() async {final o=await call('/me/direct-order/$id',post:true);if(mounted)setState((){invoiceId=id;order=o;utr.clear();proof=null;});});
 Future<void> openUpi() async {try{await const MethodChannel('staysync/upi').invokeMethod('open',{'uri':order?['upi_uri']});}catch(_){if(mounted)setState(()=>error='No compatible UPI app found. Scan the QR using another device.');}}
 Future<void> submit(String id)=>run(() async {
  final ref=utr.text.trim();if(ref.length<6||ref.length>64)throw const FormatException('Enter a valid transaction reference.');
  final req=http.MultipartRequest('POST',Uri.parse('$root/me/payments'));req.headers.addAll(headers);req.fields.addAll({'invoice_id':id,'utr':ref});
  if(proof==null)throw const FormatException('Attach a payment screenshot or receipt.');
  if(proof!=null)req.files.add(await http.MultipartFile.fromPath('proof',proof!.path,filename:proof!.name));
  final res=await http.Response.fromStream(await req.send().timeout(const Duration(seconds:30)));
  if(res.statusCode>=400)throw FormatException(responseError(res));
  if(mounted)setState((){order=null;invoiceId=null;proof=null;utr.clear();renewing=false;});await fetch();
 });
 Future<void> document(String id)=>run(() async {final d=await call('/invoice/$id/document');if(mounted)await Share.shareXFiles([XFile.fromData(base64Decode(d['data'] as String),mimeType:'application/pdf',name:d['filename'] as String)]);});
 Widget bill(Map i,List payments){
  final id='${i['id']}';final pending=payments.any((p)=>'${p['invoice_id']}'==id&&p['status']=='pending');final paid=i['status']=='paid';final end=i['tax_snapshot']?['period_end']??i['period'];
  return card(Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
   Row(children:[Expanded(child:Text('${i['period']}${end==i['period']?'':' – $end'}',style:const TextStyle(fontWeight:FontWeight.w700))),Chip(label:Text(pending?'Under review':status(i['status'])))]),
   Text(money(i['amount_cents']),style:Theme.of(context).textTheme.headlineSmall),
   if(i['tax_snapshot']!=null)TextButton.icon(onPressed:busy?null:()=>document(id),icon:const Icon(Icons.download_outlined),label:const Text('Download invoice')),
   if(pending)const Text('We are verifying your payment. Please do not pay again.') else if(!paid)...[
    if(data?['upi']?['enabled']==true&&invoiceId!=id)FilledButton(onPressed:busy?null:()=>checkout(id),child:const Text('Pay now')) else if(data?['upi']?['enabled']!=true)const Text('Corporate UPI is not enabled. Ask Stay Sync support to enable the subscription payment account.'),
    if(data?['upi']?['enabled']==true&&invoiceId==id&&order!=null)...[
     const Divider(),Center(child:Text('Scan and pay ${money(order!['amount_cents'])}',style:const TextStyle(fontWeight:FontWeight.bold))),
     Center(child:Image.memory(base64Decode((order!['qr_data'] as String).split(',').last),width:220,height:220,errorBuilder:(_,error,stack)=>const Text('Payment QR could not be displayed. Refresh and retry.'))),Center(child:Text('${order!['payee']}')),
     Center(child:SelectableText('${order!['upi_id']}')),
     const SizedBox(height:10),SizedBox(width:double.infinity,child:FilledButton.icon(onPressed:busy?null:openUpi,icon:const Icon(Icons.smartphone),label:const Text('Pay using UPI app'))),
     TextButton(onPressed:()=>Clipboard.setData(ClipboardData(text:'${order!['upi_id']}')),child:const Text('Copy UPI ID')),
     const Text('Already paid? Enter the transaction reference.'),TextField(controller:utr,maxLength:64,decoration:const InputDecoration(labelText:'Transaction reference')),
     TextButton.icon(onPressed:busy?null:() async {try{final x=await ImagePicker().pickImage(source:ImageSource.gallery,imageQuality:85);if(mounted)setState(()=>proof=x);}catch(_){if(mounted)setState(()=>error='Could not attach image.');}},icon:const Icon(Icons.attach_file),label:Text(proof?.name??'Attach payment proof')),
     FilledButton(onPressed:busy?null:()=>submit(id),child:const Text('Submit payment')),
    ]
   ]
  ]));
 }
 String rateLabel(dynamic paise)=>paise is num && paise%100==0?'₹${(paise/100).toStringAsFixed(0)}':money(paise);
 Widget _residentPricing(List plans, dynamic plan, dynamic ownerRate) {
  final theme=Theme.of(context),colors=theme.colorScheme;
  return card(Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[
    Text('Resident pricing',style:theme.textTheme.titleLarge?.copyWith(fontWeight:FontWeight.w800)),
    Text('Per resident / month',style:theme.textTheme.bodySmall),
    const SizedBox(height:14),
    LayoutBuilder(builder:(context,box){
      final columns=box.maxWidth>=268&&MediaQuery.textScalerOf(context).scale(14)<=19?2:1;
      final width=(box.maxWidth-(columns-1)*10)/columns;
      return Wrap(spacing:10,runSpacing:10,children:[
        for(final p in plans)Builder(builder:(_){
          final active=plan!=null&&p['id']==plan['id'];
          return SizedBox(width:width,child:Container(
            key:ValueKey('resident-tier-${p['id']}'),
            padding:const EdgeInsets.all(12),
            constraints:const BoxConstraints(minHeight:112),
            decoration:BoxDecoration(
              color:active?colors.primaryContainer:colors.surfaceContainerLow,
              borderRadius:BorderRadius.circular(16),
              border:Border.all(color:active?colors.primary:colors.outlineVariant,width:active?1.5:1),
            ),
            child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
              Text(p['max_residents']==null?"${p['min_residents']}+ residents":"${p['min_residents']}–${p['max_residents']} residents",
                style:theme.textTheme.labelLarge?.copyWith(color:active?colors.onPrimaryContainer:colors.onSurface)),
              const SizedBox(height:6),
              Text(p['rate_cents']==null?'Custom':rateLabel(p['rate_cents']),style:theme.textTheme.headlineSmall?.copyWith(fontWeight:FontWeight.w800,color:active?colors.onPrimaryContainer:colors.onSurface)),
              if(active)...[const SizedBox(height:6),Text('Your tier',style:theme.textTheme.labelSmall?.copyWith(color:colors.onPrimaryContainer,fontWeight:FontWeight.w700))],
            ]),
          ));
        }),
      ]);
    }),
    if(ownerRate is num)...[
      const SizedBox(height:12),
      Container(padding:const EdgeInsets.all(12),decoration:BoxDecoration(color:colors.surfaceContainerLow,borderRadius:BorderRadius.circular(12)),
        child:Row(children:[Icon(Icons.person_outline,color:colors.primary,size:20),const SizedBox(width:8),const Expanded(child:Text('Per active owner / month')),Text(rateLabel(ownerRate),style:theme.textTheme.titleMedium?.copyWith(fontWeight:FontWeight.w800))])),
    ],
  ]));
 }

 Widget _iosSubscriptionStatus(BuildContext context) {
  final d=data;
  final entitlement=d?['entitlement'] as Map?;
  final state=entitlement?['status'];
  final invoices=(d?['invoices'] as List?)??[];
  final paidInvoices=invoices.where((i)=>i is Map && i['status']=='paid');
  final legacy=d?['legacy_invoice'] as Map?;
  return Scaffold(
   appBar:AppBar(title:const Text('Subscription')),
   body:SafeArea(top:false,child:d==null&&busy
    ?const Center(child:CircularProgressIndicator())
    :RefreshIndicator(onRefresh:load,child:ListView(
     physics:const AlwaysScrollableScrollPhysics(),
     padding:const EdgeInsets.all(16),
     children:[
      if(error!=null)card(Row(children:[
       Expanded(child:Text(error!,style:TextStyle(color:Theme.of(context).colorScheme.error))),
       TextButton(onPressed:busy?null:load,child:const Text('Retry')),
      ])),
      if(d!=null)...[
       card(Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
        Text('Stay Sync Manage',style:Theme.of(context).textTheme.titleLarge),
        Text('Active billable residents: ${d['billable_residents']??0}'),
        if(state!=null)Chip(label:Text(switch(state){
         'paid'=>'Active','trial_active'=>'Free trial',
         'paid_expired'||'trial_expired'=>'Expired','suspended'=>'Suspended',
         _=>'Not subscribed',
        })),
        if(entitlement?['paid_until']!=null)Text("Access until ${entitlement!['paid_until']}"),
        if(state=='trial_active'&&entitlement?['expires_at']!=null)Text("Trial ends ${'${entitlement!['expires_at']}'.split('T').first}"),
        if(state=='trial_active')Text("${entitlement?['days_remaining']??0} trial days remaining"),
        if(state=='pending')FilledButton(onPressed:busy?null:startTrial,child:const Text('Start free trial')),
       ])),
       Text('Paid invoice history',style:Theme.of(context).textTheme.titleLarge),
       const SizedBox(height:8),
       if(paidInvoices.isEmpty && legacy?['status']!='paid')card(const Text('No paid invoices yet.')),
       if(legacy?['status']=='paid')card(Text("${legacy!['period']} · ${money(legacy['amount_cents'])} · Paid")),
       for(final i in paidInvoices)card(Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
        Text("${i['period']} · Paid",style:const TextStyle(fontWeight:FontWeight.w700)),
        Text(money(i['amount_cents'])),
        if(i['tax_snapshot']!=null)TextButton.icon(onPressed:busy?null:()=>document("${i['id']}"),
         icon:const Icon(Icons.download_outlined),label:const Text('Download invoice')),
       ])),
      ],
      if(busy)const Center(child:Padding(padding:EdgeInsets.all(12),child:CircularProgressIndicator())),
     ],
    )),
   ),
  );
 }

 @override Widget build(BuildContext context){
  if (_iosStatusOnly) return _iosSubscriptionStatus(context);
  final d=data,q=quote,theme=Theme.of(context);
  final invoices=(d?['invoices'] as List?)??[],payments=(d?['payments'] as List?)??[],plans=(d?['plans'] as List?)??[];
  final count=(d?['billable_users'] as num?)?.toInt()??0,residents=(d?['billable_residents'] as num?)?.toInt()??0;
  final entitlement=d?['entitlement'] as Map?,state=entitlement?['status'];
  final legacy=d?['legacy_invoice'] as Map?;
  final tierCount=residents;
  final selected=plans.where((p)=>tierCount>=(p['min_residents'] as int)&&(p['max_residents']==null||tierCount<=(p['max_residents'] as int))).toList();
  final plan=selected.isEmpty?null:selected.first;
  final currentPeriod='${d?['current_period']??''}';
  final paidRows=invoices.where((i)=>i['status']=='paid'&&'${i['period']}'.compareTo(currentPeriod)<=0&&'${i['tax_snapshot']?['period_end']??i['period']}'.compareTo(currentPeriod)>=0).toList();
  final paidResidents=paidRows.isEmpty?null:paidRows.first['residents'] as num?;
  final paidCount=paidResidents==0?1:paidResidents;
  final currentTiers=paidCount==null?[]:plans.where((p)=>paidCount>=(p['min_residents'] as int)&&(p['max_residents']==null||paidCount<=(p['max_residents'] as int))).toList();
  final currentPlan=state=='paid'&&paidRows.isNotEmpty&&paidRows.first['tax_snapshot']?['pricing_policy']!='resident_volume_6046'?null:state=='paid'&&currentTiers.isNotEmpty?currentTiers.first:plan;
  final pending=payments.any((p)=>p['status']=='pending');
  final due=invoices.where((i)=>i['status']=='unpaid').toList();
  final period=d?['renewal_period']??d?['current_period'];
  final expired=state=='paid_expired'||state=='trial_expired';
  final expiryKey = (state == 'trial_active' || state == 'trial_expired') ? 'expires_at' : 'paid_until';
  final expiry = entitlement?[expiryKey];
  final expiryLabel=expiry==null?'—':'$expiry'.split('T').first;
  final currentStatus=switch(state){'paid'=>'Active','trial_active'=>'Free trial','paid_expired'||'trial_expired'=>'Expired','suspended'=>'Suspended',_=>'Not subscribed'};
  return Scaffold(appBar:AppBar(
    title:Text(renewing?'Renew subscription':'Subscription'),
    leading:renewing?IconButton(icon:const Icon(Icons.arrow_back),onPressed:busy?null:()=>setState(()=>renewing=false)):null,
  ),body:SafeArea(top:false,child:d==null&&busy?const Center(child:CircularProgressIndicator()):RefreshIndicator(onRefresh:load,child:ListView(physics:const AlwaysScrollableScrollPhysics(),padding:const EdgeInsets.all(16),children:[
    if(error!=null)card(Row(children:[Expanded(child:Text(error!,style:TextStyle(color:theme.colorScheme.error))),TextButton(onPressed:busy?null:load,child:const Text('Retry'))])),
    if(d!=null&&!renewing)...[
      card(Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[
        Row(children:[Icon(Icons.card_membership_outlined,color:theme.colorScheme.primary,size:30),const SizedBox(width:10),
          Expanded(child:Text('${currentPlan?['name']??'Stay Sync Manage'}',style:theme.textTheme.titleLarge?.copyWith(fontWeight:FontWeight.w800))),Chip(label:Text(currentStatus))]),
        const Divider(height:28),
        Row(children:[const Expanded(child:Text('Active billable residents')),Text('$residents',style:theme.textTheme.titleLarge)]),
        const SizedBox(height:12),
        Row(children:[const Expanded(child:Text('Valid until')),Text(expiryLabel,style:const TextStyle(fontWeight:FontWeight.bold))]),
        if(state=='trial_active')Text('${entitlement?['days_remaining']??0} days of trial remaining'),
        if(expired)Text('Renew to restore full owner access.',style:TextStyle(color:theme.colorScheme.error)),
        const SizedBox(height:18),
        if(pending)const ListTile(contentPadding:EdgeInsets.zero,leading:Icon(Icons.hourglass_top),title:Text('Payment under review'),subtitle:Text('Do not pay again. Your plan renews after admin verification.'))
        else if(state=='suspended')const Text('Contact support to restore your subscription.')
        else if(count==0)const Text('Nothing to pay right now.')
        else FilledButton.icon(onPressed:busy?null:()=>setState(()=>renewing=true),icon:const Icon(Icons.autorenew),label:Text(due.isNotEmpty?'Continue payment':'Renew subscription')),
        if(state=='pending')const SizedBox(height:12),
        if(state=='pending')OutlinedButton(onPressed:busy?null:startTrial,child:Text('Start ${entitlement?['trial_days']??15}-day free trial')),
      ])),
      if(plans.isNotEmpty)_residentPricing(plans,plan,d['estimate']?['owner_rate_cents']??d['pricing']?['owner_rate_cents']),
      Text('Billing history',style:theme.textTheme.titleLarge),const SizedBox(height:10),
      if(invoices.isEmpty&&legacy==null)card(const Text('No invoices yet.')),
      if(legacy!=null)card(Text("${legacy['period']} · ${money(legacy['amount_cents'])} · ${status(legacy['status'])}")),
      for(final i in invoices)card(Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
        Row(children:[Expanded(child:Text('${i['period']}',style:const TextStyle(fontWeight:FontWeight.w700))),Chip(label:Text(payments.any((p)=>'${p['invoice_id']}'=='${i['id']}'&&p['status']=='pending')?'Under review':status(i['status'])))]),
        Text(money(i['amount_cents'])),
        if(i['tax_snapshot']!=null) TextButton.icon(onPressed:busy?null:()=>document('${i['id']}'),icon:const Icon(Icons.download_outlined),label:const Text('Download invoice')),
      ])),
    ],
    if(d!=null&&renewing)...[
      if(pending)card(const Text('Payment is awaiting verification. Please do not pay again.'))
      else if(due.isNotEmpty)...[
        for(final i in due)bill(i as Map,payments),
      ]else if(state=='suspended')card(const Text('Contact support to restore your subscription.'))
      else card(Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[
        Text('${plan?['name']??'Stay Sync Manage'}',style:theme.textTheme.titleLarge?.copyWith(fontWeight:FontWeight.bold)),
        Text('$residents active billable residents'),
        if(period!=null)Text('Billing starts: $period'),
        const SizedBox(height:14),
        const Text('Choose renewal period',style:TextStyle(fontWeight:FontWeight.w700)),
        Wrap(spacing:8,children:[for(final n in [1,3,12])ChoiceChip(label:Text(label(n)),selected:months==n,onSelected:busy?null:(_)=>selectTerm(n))]),
        const SizedBox(height:16),
        Text('Total payable',style:theme.textTheme.bodySmall),
        Text(money(q?['amount_cents']),style:theme.textTheme.headlineMedium?.copyWith(fontWeight:FontWeight.w800)),
        if(q?['custom_required']==true)const Text('Contact support for a custom quotation.')
        else if(q?['supplier_required']==true)const Text('Payment setup is incomplete. Contact support.')
        else if(q?['profile_required']==true)FilledButton(onPressed:busy?null:editBilling,child:const Text('Add invoice details'))
        else if(d['upi']?['enabled']!=true)const Text('UPI payment is not available. Contact support.')
        else FilledButton(onPressed:busy||q?['amount_cents']==null||q?['amount_cents']==0?null:createInvoice,child:const Text('Continue to payment')),
        const Text('Manual UPI payment. No automatic debit.'),
      ])),
    ],
    if(busy)const Center(child:Padding(padding:EdgeInsets.all(12),child:CircularProgressIndicator())),
  ]))));
 }
}
