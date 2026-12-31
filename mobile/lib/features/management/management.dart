import 'resident_bulk.dart';
import 'resident_deposits.dart';
import 'property_defaults.dart';
import '../auth/phone_verification.dart';
import '../../core/display_photo.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:share_plus/share_plus.dart';
import '../../app/controller.dart';
import '../../app/router.dart';
import '../../core/design.dart';
import '../../core/app_theme.dart';
Widget addButton(BuildContext context,
String label,
String kind)=>Padding(padding:const EdgeInsets.symmetric(vertical:10),
child:FilledButton.icon(onPressed:()=>editEntity(context,
kind),
icon:const Icon(Icons.add),
label:Text(label)));
Widget propertySelector(BuildContext context){
  final app=AppScope.of(context);
  return Padding(padding:const EdgeInsets.only(bottom:15),
  child:DropdownButtonFormField<int>(isExpanded:true,
  initialValue:app.propertyId??-1,
  decoration:const InputDecoration(labelText:'Property'),
  items:[
    const DropdownMenuItem(value:-1,
    child:Text('All properties')),
    for(final p in app.rows('properties').where((p)=>p['archived']!=true))DropdownMenuItem(value:p[
      'id'
    ] as int,
    child:Text('${p['name']}',
    overflow:TextOverflow.ellipsis))
  ],
  onChanged:(v)=>app.selectProperty(v==-1?null:v)));
} class PropertiesPage extends StatelessWidget {
  const PropertiesPage({
    super.key
  });
  @override Widget build(BuildContext context){
    final app=AppScope.of(context);
    return PageBody(title:'Your properties',
    
    refresh:app.refresh,
    children:[
      for(final p in app.rows('properties'))Surface(onTap:()=>openPage(context,
      'propertyDetail',
      id:p[
        'id'
      ]as int),
      child:Column(crossAxisAlignment:CrossAxisAlignment.start,
      children:[
        Row(children:[
          DisplayPhotoWidget(kind:'property', id:(p['id'] as num).toInt(), revision:p['archived']==true?0:((p['photo_revision'] as num?)?.toInt()??0), size:58),
          const SizedBox(width:12),
          Expanded(child:Text('${p['name']}',
          style:const TextStyle(fontWeight:FontWeight.w800,
          fontSize:17))),

        ]),
        const SizedBox(height:12),
        Text('${p['city']}\n${p['address']}',
        style:TextStyle(color:secondaryText(context),
        fontSize:12)),
        const SizedBox(height:10),
        Row(children:[const Icon(Icons.people_outline,size:20),const SizedBox(width:6),Text("${p['active_residents']??app.rows('residents').where((r)=>(r['property_id']??0)==p['id']&&r['is_active']!=false).length} active residents",style:const TextStyle(fontWeight:FontWeight.w700))]),
        const SizedBox(height:10),
        const Text('Open property →',
        style:TextStyle(fontWeight:FontWeight.w700,
        fontSize:12))
      ])),
      addButton(context,
      'Add property',
      'property')
    ]);
  }
} class PropertyDetailPage extends StatefulWidget {
  const PropertyDetailPage({
    super.key,
    required this.id
  });
  final int id;
  @override State<PropertyDetailPage> createState()=>_PropertyDetailPageState();
}
class _PropertyDetailPageState extends State<PropertyDetailPage>{
  bool deleting=false;
  int get id=>widget.id;
  Future<void> deleteProperty(AppController app, Map<String,dynamic> p) async {
    if(deleting)return;
    if(!await ask(context,'Permanently delete "${p['name']}"? This cannot be undone. All its rooms and floors will be deleted and associated residents will lose access. Active short stays will be cancelled; refunds must be verified separately. Historical financial records remain.')||!mounted)return;
    setState(()=>deleting=true);
    final ok=await perform(context,() async {
      await app.mutate('/v3/entities/property/$id',method:'DELETE');
    },success:'Property deleted');
    if(!mounted)return;
    if(ok)Navigator.of(context).pop();
    else setState(()=>deleting=false);
  }
  @override Widget build(BuildContext context){
    final app=AppScope.of(context),
    p=app.find('properties',
    id);
    if(p==null)return const PageBody(title:'Property',
    children:[
      EmptyState('Property not found.')
    ]);
    final rooms=app.rows('rooms').where((r)=>(r[
      'property_id'
    ]??0)==id).toList();
    final residents=app.rows('residents').where((r)=>(r[
      'property_id'
    ]??0)==id).toList();
    final inactive=p['archived']==true;
    final upi=(p['upi']??'').toString().trim();
    return PageBody(title:'${p['name']}',
    subtitle:'${p['address']}',
    children:[
      Surface(child:DisplayPhotoWidget(kind:'property', id:id, revision:inactive?0:((p['photo_revision'] as num?)?.toInt()??0), editable:!inactive, size:160)),
      HeroCard(label:'Property occupancy',
      value:'${residents.length} residents',
      detail:'${rooms.length} rooms · ${rooms.fold<int>(0,(s,r)=>s+(r['beds']as int))} beds'),
      Surface(child:Column(crossAxisAlignment:CrossAxisAlignment.start,
      children:[
        Text('City · ${p['city']}'),
        const SizedBox(height:8),
        Text(p['floor_count']==null?'Floors · Not configured':'Floors · ${(p['floors'] as List? ?? []).join(', ')}'),
        const SizedBox(height:8),
        Text(upi.isEmpty?'UPI · Not configured':'UPI · $upi'),
        const SizedBox(height:10),
        if(!inactive)TextButton(onPressed:()=>editEntity(context,
        'property',
        id:id,
        initial:p),
        child:const Text('Edit property'))
      ])),
      if(!inactive)FeatureTile(title:'Rooms & beds',
      icon:Icons.bed_outlined,
      onTap:(){
        app.selectProperty(id);
        openPage(context,
        'rooms');
      }),
      if(!inactive)FeatureTile(title:'Residents',
      icon:Icons.people_outline,
      onTap:(){
        app.selectProperty(id);
        openPage(context,
        'residents');
      }),
      if(app.profile['role']=='owner')
        OutlinedButton.icon(
          style:OutlinedButton.styleFrom(foregroundColor:Theme.of(context).colorScheme.error),
          onPressed:deleting?null:()=>deleteProperty(app,p),
          icon:const Icon(Icons.delete_outline),
          label:Text(deleting?'Deleting property…':'Delete property'))

    ]);
  }
} class RoomsPage extends StatefulWidget {
  const RoomsPage({
    super.key
  });
  @override State<RoomsPage> createState()=>_RoomsPageState();
} class _RoomsPageState extends State<RoomsPage>{
  String floor='All';
  bool deleting=false;
  @override Widget build(BuildContext context){
    final app=AppScope.of(context);
    final allRooms=app.scoped('rooms');
    // Build floor choices from rooms belonging to the currently selected PG.
    // No fixed number of floors is assumed.
    final availableFloors=allRooms
        .map((r)=>(r['floor']??'Ground').toString().trim())
        .map((f)=>f.isEmpty?'Ground':f)
        .toSet().toList();
    if(app.propertyId!=null){
      final configured=app.find('properties',app.propertyId!)?['floors'] as List? ?? [];
      for(final f in configured){if(!availableFloors.contains('$f'))availableFloors.add('$f');}
    }
    availableFloors.sort((a,b){
      if(a=='Ground')return -1;
      if(b=='Ground')return 1;
      final ai=int.tryParse(RegExp(r'^(?:Floor\s+)?(\d+)$',caseSensitive:false).firstMatch(a)?.group(1)??'');
      final bi=int.tryParse(RegExp(r'^(?:Floor\s+)?(\d+)$',caseSensitive:false).firstMatch(b)?.group(1)??'');
      if(ai!=null&&bi!=null)return ai.compareTo(bi);
      if(ai!=null)return -1;
      if(bi!=null)return 1;
      return a.toLowerCase().compareTo(b.toLowerCase());
    });
    final selectedFloor=floor=='All'||availableFloors.contains(floor)?floor:'All';
    final rooms=allRooms.where((r)=>selectedFloor=='All'||
      ((r['floor']??'Ground').toString().trim().isEmpty?'Ground':(r['floor']??'Ground').toString().trim())==selectedFloor).toList();
    return PageBody(title:'Rooms & beds',
    refresh:app.refresh,
    children:[
      propertySelector(context),
      addButton(context,'Add room','room'),
      CompactFilter<String>(label:'Floor',value:selectedFloor,options:['All',...availableFloors],onChanged:(v)=>setState(()=>floor=v)),
      if(app.profile['role']=='owner'&&app.propertyId!=null&&selectedFloor!='All')
        OutlinedButton.icon(
          style:OutlinedButton.styleFrom(foregroundColor:Theme.of(context).colorScheme.error),
          icon:const Icon(Icons.delete_outline),
          label:Text('Delete $selectedFloor'),
          onPressed:deleting?null:()async{
            final pid=app.propertyId!;
            if(!await ask(context,'Permanently delete $selectedFloor and every room and bed on it? Assigned residents will be unassigned and active short stays cancelled. Refunds are not automatic. Existing financial history stays.')||!context.mounted)return;
            setState(()=>deleting=true);
            final ok=await perform(context,()async{await app.mutate('/v3/entities/property/$pid/floors/${Uri.encodeComponent(selectedFloor)}',method:'DELETE');},success:'Floor deleted');
            if(mounted)setState((){deleting=false;if(ok)floor='All';});
          }),
      const SizedBox(height:15),
      for(final r in rooms)Surface(child:Column(crossAxisAlignment:CrossAxisAlignment.start,
      children:[
        Row(children:[
          Expanded(child:Text('Room ${r['name']}',
          style:const TextStyle(fontWeight:FontWeight.w800,
          fontSize:16))),
          Text('${r['floor']??'Ground'}',
          style:TextStyle(color:secondaryText(context),
          fontSize:11))
        ]),
        const SizedBox(height:6),
        Row(children:[
          Icon(Icons.apartment_rounded,size:19,color:Theme.of(context).colorScheme.primary),
          const SizedBox(width:5),
          Expanded(child:Text('${app.find('properties',(r['property_id'] as num?)?.toInt()??0)?['name']??'Primary PG'}',
            style:TextStyle(color:Theme.of(context).colorScheme.primary,fontSize:14,fontWeight:FontWeight.w700))),
        ]),
        const SizedBox(height:13),
        Wrap(spacing:8,
        runSpacing:8,
        children:[
          for(var i=1;
          i<=(r[
            'beds'
          ]as int);
          i++)_bed(context,
          app,
          r,
          i)
        ]),
        TextButton(onPressed:()=>openPage(context,
        'roomDetail',
        id:r[
          'id'
        ]as int),
        child:const Text('View room →')),
        if(app.profile['role']=='owner')TextButton.icon(
          style:TextButton.styleFrom(foregroundColor:Theme.of(context).colorScheme.error),
          icon:const Icon(Icons.delete_outline),
          label:const Text('Delete room'),
          onPressed:deleting?null:()async{
            if(!await ask(context,'Permanently delete room "${r['name']}" and its beds? Assigned residents will be unassigned and active short stays cancelled. Refunds are not automatic.')||!context.mounted)return;
            setState(()=>deleting=true);
            await perform(context,()async{await app.mutate('/v3/entities/room/${r['id']}',method:'DELETE');},success:'Room deleted');
            if(mounted)setState(()=>deleting=false);
          })
      ])),
      if(rooms.isEmpty)const EmptyState('No rooms in this view.'),
    ]);
  } Widget _bed(BuildContext context,
  AppController app,
  Map<String,
  dynamic> room,
  int bed){
    final people=app.rows('residents').where((p)=>p[
      'room'
    ]==room[
      'name'
    ]&&(p[
      'property_id'
    ]??0)==(room[
      'property_id'
    ]??0)&&p[
      'bed'
    ]==bed);
    final person=people.isEmpty?null:people.first;
    return InkWell(onTap:()=>openPage(context,
    'allocation',
    id:room[
      'id'
    ]as int),
    child:Container(width:(MediaQuery.sizeOf(context).width-100)/2,
    padding:const EdgeInsets.all(12),
    decoration:BoxDecoration(color:person==null?lavender.withValues(alpha:.12):successGreen.withValues(alpha:.10),
    borderRadius:BorderRadius.circular(13),
    border:Border.all(color:person==null?lavender.withValues(alpha:.35):successGreen.withValues(alpha:.2))),
    child:Column(crossAxisAlignment:CrossAxisAlignment.start,
    children:[
      Text('Bed $bed',
      style:const TextStyle(fontSize:11)),
      const SizedBox(height:6),
      Text(person==null?'Available':'${person['name']}',
      style:const TextStyle(fontWeight:FontWeight.w700,
      fontSize:12),
      maxLines:2)
    ])));
  }
} class RoomDetailPage extends StatelessWidget {
  const RoomDetailPage({
    super.key,
    required this.id
  });
  final int id;
  @override Widget build(BuildContext context){
    final app=AppScope.of(context),
    r=app.find('rooms',
    id);
    if(r==null)return const PageBody(title:'Room',
    children:[
      EmptyState('Room not found.')
    ]);
    final people=app.rows('residents').where((p)=>p[
      'room'
    ]==r[
      'name'
    ]&&(p[
      'property_id'
    ]??0)==(r[
      'property_id'
    ]??0)).toList();
    return PageBody(title:'Room ${r['name']}',
    subtitle:'${r['floor']??'Ground'}',
    children:[
      HeroCard(label:'Bed occupancy',
      value:'${people.length} / ${r['beds']}',
      detail:'${(r['beds']as int)-people.length} available beds'),
      for(final p in people)FeatureTile(title:'${p['name']}',
      subtitle:'Bed ${p['bed']??'not assigned'}',
      icon:Icons.person_outline,
      onTap:()=>openPage(context,
      'residentDetail',
      id:p[
        'id'
      ]as int)),
      FilledButton(onPressed:()=>openPage(context,
      'allocation',
      id:id),
      child:const Text('Assign / move resident')),
      const SizedBox(height:10),
      OutlinedButton(onPressed:()=>editEntity(context,
      'room',
      id:id,
      initial:r),
      child:const Text('Edit room')),
      if(app.profile['role']=='owner')...[
        const SizedBox(height:12),
        OutlinedButton.icon(
          style:OutlinedButton.styleFrom(foregroundColor:Theme.of(context).colorScheme.error),
          icon:const Icon(Icons.delete_outline),
          label:const Text('Delete room'),
          onPressed:()async{
            if(!await ask(context,'Permanently delete room "${r['name']}" and its beds? Assigned residents will be unassigned and active short stays cancelled. Refunds are not automatic.')||!context.mounted)return;
            final ok=await perform(context,()async{await app.mutate('/v3/entities/room/$id',method:'DELETE');},success:'Room deleted');
            if(ok&&context.mounted)Navigator.pop(context);
          }),
      ],
    ]);
  }
} class AllocationPage extends StatefulWidget {
  const AllocationPage({
    super.key,
    required this.roomId
  });
  final int roomId;
  @override State<AllocationPage> createState()=>_AllocationPageState();
} class _AllocationPageState extends State<AllocationPage>{
  int? resident,
  bed;
  final reason = TextEditingController();
  bool busy=false;
  @override void dispose(){reason.dispose();super.dispose();}
  @override Widget build(BuildContext context){
    final app=AppScope.of(context),
    room=app.find('rooms',
    widget.roomId);
    if(room==null)return const PageBody(title:'Assign bed',
    children:[
      EmptyState('Room not found.')
    ]);
    final occupied=app.rows('residents').where((r)=>r[
      'room'
    ]==room[
      'name'
    ]&&(r[
      'property_id'
    ]??0)==(room[
      'property_id'
    ]??0)&&r[
      'id'
    ]!=resident).map((r)=>r[
      'bed'
    ]).toSet();
    final available=List.generate(room[
      'beds'
    ]as int,
    (i)=>i+1).where((i)=>!occupied.contains(i)).toList();
    return PageBody(title:'Assign a bed',
    subtitle:'Room ${room['name']}',
    children:[
      Surface(child:Column(children:[
        DropdownButtonFormField<int>(isExpanded:true,
        decoration:const InputDecoration(labelText:'Resident'),
        items:app.rows('residents').map((r)=>DropdownMenuItem(value:r[
          'id'
        ]as int,
        child:Text('${r['name']}'))).toList(),
        onChanged:(v)=>setState((){
          resident=v;
          bed=null;
        })),
        const SizedBox(height:16),
        DropdownButtonFormField<int>(isExpanded:true,
        key:ValueKey(resident),
        decoration:const InputDecoration(labelText:'Available bed'),
        items:available.map((i)=>DropdownMenuItem(value:i,
        child:Text('Bed $i'))).toList(),
        onChanged:(v)=>setState(()=>bed=v)),
        const SizedBox(height:12),
        TextField(controller:reason, maxLength:300,
          decoration:const InputDecoration(labelText:'Reason for room assignment / transfer',
          hintText:'e.g. Requested a different room')),
        const SizedBox(height:10),
        FilledButton(onPressed:busy||resident==null||bed==null?null:()async{
          if(reason.text.trim().length < 3){
            feedback(context,'Enter a reason (at least 3 characters).');return;
          }
          setState(()=>busy=true);
          final ok=await perform(context, ()async{
            await app.api.request('/v3/residents/$resident/transfer-room',
              method:'POST', body:{'room_id':widget.roomId,'bed':bed,
              'reason':reason.text.trim()});
            await app.refresh();
          });
          if(mounted){
            setState(()=>busy=false);
            if(ok)Navigator.pop(context);
          }
        },
        child:Text(busy?'Updating…':'Confirm room / bed transfer')),
        const SizedBox(height:10),
        Text('The previous bed becomes available after transfer.',style:TextStyle(color:secondaryText(context),
        fontSize:11))
      ]))
    ]);
  }
}
Future<bool> _deleteResident(BuildContext context, AppController app,
    Map<String, dynamic> resident) async {
  final path = "/v3/residents/${resident['id']}";
  final mobile="${resident['login_phone']??''}".trim();
  final usePhone=mobile.isNotEmpty;
  final identifier=usePhone?mobile:'${resident['name']??''}'.trim();
  if (identifier.isEmpty) {
    feedback(context, 'This resident has no login identifier to confirm.');
    return false;
  }
  try {
    final review = await app.api.request('$path/deletion-review');
    if (!context.mounted) return false;
    if (review is! Map || review['eligible'] != true) {
      feedback(context, 'This resident cannot be removed. Contact support if the issue persists.');
      return false;
    }

    var entered = '';
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => StatefulBuilder(
        builder: (context, setDialogState) => AlertDialog(
          title: const Text('Remove resident?'),
          scrollable: true,
          content: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text("${resident['name']} will lose access. Their room and bed will be released. Required financial history will be retained."),
              const SizedBox(height: 12),
              Text('Type $identifier to confirm.'),
              TextField(
                decoration: InputDecoration(labelText:usePhone?'Resident mobile number':'Resident full name'),
                autocorrect: false,
                enableSuggestions: false,
                keyboardType:usePhone?TextInputType.phone:TextInputType.name,
                onChanged: (value) => setDialogState(() => entered = value.trim()),
              ),
            ],
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(dialogContext), child: const Text('Cancel')),
            TextButton(
              onPressed: entered == identifier
                  ? () => Navigator.pop(dialogContext, true)
                  : null,
              child: const Text('Delete permanently'),
            ),
          ],
        ),
      ),
    );
    if (confirmed != true || !context.mounted) return false;
    await app.api.request(path, method: 'DELETE', body: {if(usePhone)'confirm_phone':entered else 'confirm_resident_name':entered});
  } catch (error) {
    if (context.mounted) feedback(context, 'Unable to delete resident: $error');
    return false;
  }

  try {
    await app.refresh();
    if (context.mounted) feedback(context, 'Resident deleted.');
  } catch (_) {
    if (context.mounted) feedback(context, 'Resident deleted. Refresh the list to see the change.');
  }
  return true;
}

class ResidentsPage extends StatefulWidget {
  const ResidentsPage({
    super.key
  });
  @override State<ResidentsPage> createState()=>_ResidentsPageState();
} class _ResidentsPageState extends State<ResidentsPage>{
  String query='';
  @override Widget build(BuildContext context){
    final app=AppScope.of(context);
    final residents=app.scoped('residents').where((r)=>'${r['name']} ${r['room']}'.toLowerCase().contains(query.toLowerCase())).toList();
    return PageBody(title:'Residents',
    refresh:app.refresh,
    children:[
      propertySelector(context),
      if(app.profile['role']=='owner')FilledButton.icon(onPressed:()=>Navigator.push(context,MaterialPageRoute<void>(builder:(_)=>const OwnerInviteResidentPage())),icon:const Icon(Icons.person_add_alt_1),label:const Text('Add resident')),
      if(app.profile['role']=='owner')const SizedBox(height:12),
      if(app.profile['role']=='owner')OutlinedButton.icon(onPressed:()=>Navigator.push(context,MaterialPageRoute<void>(builder:(_)=>const ResidentBulkPage())),icon:const Icon(Icons.upload_file),label:const Text('Bulk upload residents')),
      const SizedBox(height:12),
      TextField(decoration:const InputDecoration(hintText:'Search name or room',
      prefixIcon:Icon(Icons.search)),
      onChanged:(v)=>setState(()=>query=v)),
      const SizedBox(height:15),
      for(final r in residents)Surface(onTap:()=>openPage(context,
      'residentDetail',id:r['id'] as int),
      child:Row(children:[
        DisplayPhotoWidget(kind:'user', id:(r['id'] as num).toInt(), revision:(r['photo_revision'] as num?)?.toInt()??0, size:48,viewable:true,protectPreview:true),
        const SizedBox(width:14),
        Expanded(child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
          Text('${r['name']}',style:const TextStyle(fontSize:16,fontWeight:FontWeight.w800)),
          const SizedBox(height:7),
          Row(children:[
            Icon(Icons.apartment_rounded,color:Theme.of(context).colorScheme.primary,size:19),
            const SizedBox(width:6),
            Expanded(child:Text('${app.find('properties', int.tryParse('${r['property_id']}')??-1)?['name'] ?? 'Not assigned'}',
              maxLines:2,overflow:TextOverflow.ellipsis,
              style:TextStyle(color:Theme.of(context).colorScheme.primary,fontSize:15,fontWeight:FontWeight.w700))),
          ]),
          const SizedBox(height:5),
          Text('Room ${r['room']??'—'} · Bed ${r['bed']??'—'}',
            style:TextStyle(color:secondaryText(context),fontSize:13)),
        ])),
        if (app.profile['role'] == 'owner')
          PopupMenuButton<String>(
            tooltip: 'Actions for ${r['name']}',
            onSelected: (_) => _deleteResident(context, app, r),
            itemBuilder: (_) => const [
              PopupMenuItem(value: 'delete', child: Text('Remove resident')),
            ],
          )
        else
          Icon(Icons.chevron_right_rounded,color:Theme.of(context).colorScheme.primary),
      ])),
      if(residents.isEmpty)const EmptyState('No matching residents.'),
    ]);
  }
} class ResidentDetailPage extends StatelessWidget {
  const ResidentDetailPage({
    super.key,
    required this.id
  });
  final int id;
  @override Widget build(BuildContext context){
    final app=AppScope.of(context),
    r=app.find('residents',
    id);
    if(r==null)return const PageBody(title:'Resident',
    children:[
      EmptyState('Resident not found.')
    ]);
    final inv=app.rows('invoices').where((i)=>i[
      'resident_id'
    ]==id).toList();
    return PageBody(title:'${r['name']}',
    subtitle:'Room ${r['room']} · Bed ${r['bed']??'—'} · Monthly rent ${inr(r['monthly_rent']??'0')}',
    children:[
      Surface(child:Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[
        Row(children:[
          DisplayPhotoWidget(kind:'user',id:id,revision:(r['photo_revision'] as num?)?.toInt()??0,size:64,viewable:true,protectPreview:true),
          const SizedBox(width:14),
          Expanded(child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
            Text('${r['name']}',style:Theme.of(context).textTheme.titleLarge?.copyWith(fontWeight:FontWeight.w800)),
            if('${r['phone']??''}'.isNotEmpty) Text('${r['phone']}'),
          ])),
        ]),
        const Divider(height:28),
        if(app.profile['role']=='owner')...[
          Text('Login mobile: ${(r['login_phone']??'').toString().isEmpty?'Not assigned':r['login_phone']}'),
          const SizedBox(height:8),
        ],
        Text('Monthly rent · ${inr(r['monthly_rent']??'0')}',style:const TextStyle(fontWeight:FontWeight.w700)),
        const SizedBox(height:8),
        if(app.profile['role']=='owner')OutlinedButton.icon(onPressed:()=>Navigator.push(context,MaterialPageRoute<void>(builder:(_)=>ResidentDepositsPage(residentId:id))),icon:const Icon(Icons.account_balance_wallet_outlined),label:const Text('Security deposit')),
        const SizedBox(height:12),
        FilledButton.icon(onPressed:()=>editEntity(context,'resident',id:id,initial:r),
          icon:const Icon(Icons.manage_accounts_outlined),label:const Text('Edit resident')),
      ])),
      HeroCard(label:'Outstanding rent',value:inr(inv.fold<double>(0,(total,invoice)=>total+amount(invoice['outstanding'])))),
      if(app.owner) FeatureTile(
        title:'Review identity proof',
        subtitle:'View documents uploaded by this resident and approve or reject',
        icon:Icons.assignment_ind_outlined,
        onTap:()=>openPage(context,'residentProofReview',id:id)),
      if(app.profile['role']=='owner'&&r['is_active']!=false)FeatureTile(title:'Private message',icon:Icons.chat_outlined,onTap:()=>openPage(context,'privateChat',id:id)),
      if(app.profile['role']=='owner'&&r['is_active']!=false)FeatureTile(title:'Reissue temporary login',
        subtitle:'Generate new one-time resident access details',icon:Icons.lock_reset,
        onTap:()async{
          final phone=await confirmResidentLoginNumber(context,r);
          if(phone==null||!context.mounted)return;
          try{
            final data=await app.api.request('/v3/residents/$id/reset-access',method:'POST',body:{'phone':phone});
            if(context.mounted)await showResidentCredentials(context,Map<String,dynamic>.from(data as Map));
            try{await app.refresh();}catch(_){if(context.mounted)feedback(context,'Login updated. Refresh the resident page to see changes.');}
          }catch(e){if(context.mounted)feedback(context,'$e');}
        }),
      if(app.profile['role']=='owner')
        OutlinedButton.icon(
          icon:const Icon(Icons.delete_forever_outlined),
          label:const Text('Remove resident'),
          onPressed: () async {
            final deleted = await _deleteResident(context, app, r);
            if (deleted && context.mounted) Navigator.pop(context);
          },
        ),
      const SectionTitle('Invoices'),
      for(final i in inv)Surface(child:ListTile(contentPadding:EdgeInsets.zero,
      title:Text('${i['period']} · ${inr(i['amount'])}'),
      subtitle:Text('Due ${i['due_date']} · Balance ${inr(i['outstanding'])}'))),
      FeatureTile(title:'Send rent reminder',
      
      icon:Icons.notifications_outlined,
      onTap:()=>perform(context,
      ()=>app.mutate('/v3/reminders/$id'),
      success:'In-app reminder sent')),
      FeatureTile(title:'Review payments',
      icon:Icons.payments_outlined,
      onTap:()=>openPage(context,
      'payments'))
    ]);
  }
} class StaffPage extends StatelessWidget {
  const StaffPage({
    super.key
  });
  @override Widget build(BuildContext context){
    final app=AppScope.of(context);
    return PageBody(title:'Team & staff',
    
    children:[
      propertySelector(context),
      for(final s in app.rows('staff').where((r)=>app.propertyId==null ||
        int.tryParse('${r['property_id']}')==app.propertyId))
        Surface(onTap:()=>openPage(context,'staffDetail',id:s['id'] as int),
        child:Row(children:[
          Icon(Icons.badge_outlined,color:Theme.of(context).colorScheme.primary,size:32),
          const SizedBox(width:14),
          Expanded(child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
            Text('${s['name']}',style:const TextStyle(fontSize:16,fontWeight:FontWeight.w800)),
            const SizedBox(height:6),
            Row(children:[
              Icon(Icons.apartment_rounded,color:Theme.of(context).colorScheme.primary,size:19),
              const SizedBox(width:6),
              Expanded(child:Text('${app.find('properties',int.tryParse('${s['property_id']}')??-1)?['name'] ?? 'Not assigned'}',
                maxLines:2,overflow:TextOverflow.ellipsis,
                style:TextStyle(fontSize:15,color:Theme.of(context).colorScheme.primary,fontWeight:FontWeight.w700))),
            ]),
            const SizedBox(height:5),
            Text('${s['job']??'Maintenance'}',style:TextStyle(color:secondaryText(context),fontSize:13)),
          ])),
          Icon(Icons.chevron_right_rounded,color:Theme.of(context).colorScheme.primary),
        ])),
      if(app.rows('staff').isEmpty)const EmptyState('No staff members yet.'),
      addButton(context,
      'Add staff member',
      'staff')
    ]);
  }
} class StaffDetailPage extends StatelessWidget {
  const StaffDetailPage({
    super.key,
    required this.id
  });
  final int id;
  @override Widget build(BuildContext context){
    final app=AppScope.of(context),
    s=app.find('staff',
    id);
    if(s==null)return const PageBody(title:'Staff',
    children:[
      EmptyState('Staff member not found.')
    ]);
    return PageBody(title:'${s['name']}',
    subtitle:'${s['job']??'Maintenance'}',
    children:[
      Surface(child:Row(children:[
        Icon(Icons.apartment_rounded,color:Theme.of(context).colorScheme.primary,size:23),
        const SizedBox(width:10),
        Expanded(child:Text('${app.find('properties',int.tryParse('${s['property_id']}')??-1)?['name'] ?? 'Not assigned'}',
          style:TextStyle(color:Theme.of(context).colorScheme.primary,fontSize:16,fontWeight:FontWeight.w700))),
      ])),
      Surface(child:Column(crossAxisAlignment:CrossAxisAlignment.start,
      children:[
        Text('${s['email']}'),
        Text('${s['phone']??''}'),
        TextButton(onPressed:()=>editEntity(context,
        'staff',
        id:id,
        initial:s),
        child:const Text('Edit staff details'))
      ])),
      const SectionTitle('Assigned tasks'),
      for(final t in app.rows('complaints').where((t)=>t[
        'assigned_to'
      ]==id))FeatureTile(title:'${t['category']}',
      subtitle:'${t['status']}',
      icon:Icons.handyman_outlined,
      onTap:()=>openPage(context,
      'complaintDetail',
      id:t[
        'id'
      ]as int)),
      FeatureTile(title:'Assign a task',
      icon:Icons.add_task,
      onTap:()=>openPage(context,
      'complaints'))
    ]);
  }
} class BookingsPage extends StatelessWidget {
  const BookingsPage({
    super.key
  });
  @override Widget build(BuildContext context){
    final app=AppScope.of(context);
    return PageBody(title:'Bookings & allocation',
    subtitle:'An enquiry does not reserve a bed or collect payment.',
    children:[
      propertySelector(context),
      for(final b in app.scoped('bookings'))Surface(child:Column(crossAxisAlignment:CrossAxisAlignment.start,
      children:[
        Row(children:[
          Expanded(child:Text('${b['name']}',
          style:const TextStyle(fontWeight:FontWeight.w800))),
          StatusPill('${b['status']}')
        ]),
        const SizedBox(height:10),
        Text('🏢 ${app.rows('properties').firstWhere((p)=>p['id']==(b['property_id']??0),orElse:()=>{'name':'Primary PG'})['name']}'),
        const SizedBox(height:5),
        Text('${b['phone']} · Preferred room ${b['room']}'),
        TextButton(onPressed:()=>editEntity(context,
        'booking',
        id:b[
          'id'
        ]as int,
        initial:b),
        child:const Text('Update enquiry'))
      ])),
      if(app.scoped('bookings').isEmpty)const EmptyState('No booking enquiries yet.'),
      addButton(context,
      'Add enquiry',
      'booking'),
      FeatureTile(title:'Approve resident & allocate a bed',
      icon:Icons.person_add_alt_1_outlined,
      onTap:()=>Navigator.push(context,MaterialPageRoute<void>(builder:(_)=>const OwnerInviteResidentPage()))),
      FeatureTile(title:'Room & bed map',
      icon:Icons.bed_outlined,
      onTap:()=>openPage(context,
      'rooms'))
    ]);
  }
}

Future<String?> confirmResidentLoginNumber(BuildContext context,Map<String,dynamic> resident) async {
  final assigned='${resident['login_phone']??''}';
  var value=assigned.isNotEmpty?assigned:'${resident['phone']??''}';
  final verified=resident['login_phone_verified']==true;
  final form=GlobalKey<FormState>();
  return showDialog<String>(context:context,builder:(ctx)=>AlertDialog(
    title:const Text('Reissue resident login'),
    content:Form(key:form,child:Column(mainAxisSize:MainAxisSize.min,children:[
      const Text('Confirm the login mobile number. Reissuing will invalidate the old password and sessions.'),
      const SizedBox(height:12),
      TextFormField(initialValue:value,readOnly:verified,keyboardType:TextInputType.phone,
        decoration:const InputDecoration(labelText:'Login mobile number'),
        validator:(v)=>mobileError(ctx,v),onChanged:(v)=>value=v),
      if(verified)const Text('Verified login numbers cannot be changed here.'),
    ])),
    actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Cancel')),
      FilledButton(onPressed:(){if(form.currentState!.validate())Navigator.pop(ctx,value.trim());},child:const Text('Generate'))]));
}

Future<void> showResidentCredentials(BuildContext context,Map<String,dynamic> credential) async {
  final text='Stay Sync Manage resident access\nMobile login: ${credential['phone'] ?? ''}\nTemporary password: ${credential['temporary_password']}\nValid for 72 hours. Open Stay Sync Manage and enter these credentials on the regular sign-in screen. Do not create a new account or enter PG details. Change your password immediately. Do not forward this message.';
  await showDialog<void>(context:context,barrierDismissible:false,builder:(dialogContext)=>AlertDialog(
    title:const Text('Resident access created'),
    content:SingleChildScrollView(child:Column(mainAxisSize:MainAxisSize.min,crossAxisAlignment:CrossAxisAlignment.start,children:[
      const Text('Credentials are displayed once. Copy or share them securely, then close this dialog.'),
      const SizedBox(height:12),SelectableText(text),
      Wrap(spacing:8,children:[
        TextButton.icon(onPressed:()=>Clipboard.setData(ClipboardData(text:'${credential['phone']??''}')),icon:const Icon(Icons.copy),label:const Text('Copy mobile')),
        TextButton.icon(onPressed:()=>Clipboard.setData(ClipboardData(text:'${credential['temporary_password']??''}')),icon:const Icon(Icons.copy),label:const Text('Copy password')),
      ]),
    ])),
    actions:[
      TextButton(onPressed:()async{await Clipboard.setData(ClipboardData(text:text));if(dialogContext.mounted)feedback(dialogContext,'Copied securely');},child:const Text('Copy')),
      TextButton(onPressed:()async{await Share.share(text,subject:'COME.in resident login');},child:const Text('Share')),
      FilledButton(onPressed:()=>Navigator.pop(dialogContext),child:const Text('Done')),
    ]));
}
class OwnerInviteResidentPage extends StatefulWidget {
  const OwnerInviteResidentPage({super.key});
  @override State<OwnerInviteResidentPage> createState()=>_OwnerInviteResidentPageState();
}
class _OwnerInviteResidentPageState extends State<OwnerInviteResidentPage> {
  final form=GlobalKey<FormState>();
  final name=TextEditingController(),phone=TextEditingController(),rent=TextEditingController(text:'0'),deposit=TextEditingController(text:'0');
  int propertyId=-1,bed=0,rentDueDay=1;String room='';bool busy=false,initialCollection=false;String? error;
  bool _propertyInitialized=false;
  @override void didChangeDependencies(){
    super.didChangeDependencies();
    if(!_propertyInitialized){final app=AppScope.of(context);final first=firstCreationProperty(app.rows('properties'));if(first!=null){propertyId=first;_propertyInitialized=true;}}
  }
  @override void dispose(){name.dispose();phone.dispose();rent.dispose();deposit.dispose();super.dispose();}
  Future<void> submit() async {
    if(busy||!form.currentState!.validate())return;
    final app=AppScope.of(context);
    if(!activeCreationProperties(app.rows('properties')).any((p)=>p['id']==propertyId)){
      setState(()=>error='Select an active PG property.');
      return;
    }
    final selectedRooms=app.rows('rooms').where((r)=>(r['property_id']??0)==propertyId&&r['name']==room).toList();
    if(room.isNotEmpty&&(selectedRooms.isEmpty||bed<0||bed>(selectedRooms.first['beds'] as num).toInt())||room.isEmpty&&bed!=0){
      setState(()=>error='Room or bed availability has changed. Select the room and bed again.');
      return;
    }
    setState(()=>busy=true);
    try{
      final data=await app.api.request('/v3/residents/invite',method:'POST',body:{'name':name.text.trim(),
        'phone':phone.text.trim(),'monthly_rent':rent.text.trim(),'deposit_amount':deposit.text.trim(),'rent_due_day':rentDueDay,
        'initial_collection':initialCollection,'single_rent_date':true,'auto_monthly_rent':(num.tryParse(rent.text.trim())??0)>0,'property_id':propertyId,'room':room,'bed':bed});
      if(mounted){await showResidentCredentials(context,Map<String,dynamic>.from(data as Map));try{await app.refresh();}catch(_){if(mounted)feedback(context,'Resident created. Refresh to see the new account.');}if(mounted)Navigator.pop(context);}
    }catch(e){if(mounted)setState(()=>error='$e');}
    finally{if(mounted)setState(()=>busy=false);}
  }
  @override Widget build(BuildContext context){
    final app=AppScope.of(context);
    final properties=activeCreationProperties(app.rows('properties'));
    if(properties.isEmpty)return const PageBody(title:'Create resident account',children:[EmptyState('Add an active PG property before inviting a resident.')]);
    final rooms=app.rows('rooms').where((r)=>(r['property_id']??0)==propertyId).toList();
    final matching=rooms.where((r)=>r['name']==room).toList();
    final capacity=matching.isEmpty?0:(matching.first['beds'] as num).toInt();
    return PageBody(title:'Create resident account',children:[
      Surface(child:Form(key:form,child:Column(children:[
        TextFormField(controller:name,decoration:const InputDecoration(labelText:'Resident full name'),validator:(v)=>(v??'').trim().length<2?'Enter a name':null),
        const SizedBox(height:12),
        TextFormField(controller:phone,keyboardType:TextInputType.phone,decoration:const InputDecoration(labelText:'Login mobile number'),validator:(v)=>mobileError(context,v)),
        const SizedBox(height:12),
        TextFormField(controller:rent,keyboardType:const TextInputType.numberWithOptions(decimal:true),
          decoration:const InputDecoration(labelText:'Monthly resident rent (₹)'),
          validator:(v){final n=num.tryParse(v?.trim()??'');if(n==null||!n.isFinite||n<0)return 'Enter a valid non-negative rent';
            return null;}),
        const SizedBox(height:12),
        TextFormField(controller:deposit,keyboardType:const TextInputType.numberWithOptions(decimal:true),decoration:const InputDecoration(labelText:'Refundable security deposit (₹)'),validator:(v){final n=num.tryParse(v??'');return n==null||!n.isFinite||n<0?'Enter a valid deposit amount':null;}),
        const SizedBox(height:12),
        CheckboxListTile(contentPadding:EdgeInsets.zero,value:initialCollection,
          onChanged:busy?null:(v)=>setState(()=>initialCollection=v??false),
          title:const Text('This month’s rent and security deposit have been collected.'),
          subtitle:ValueListenableBuilder<TextEditingValue>(valueListenable:rent,builder:(ctx,rentValue,child)=>ValueListenableBuilder<TextEditingValue>(
            valueListenable:deposit,builder:(ctx,depositValue,child)=>Text('Initial total: ${inr(amount(rentValue.text)+amount(depositValue.text))}')))),
        const SizedBox(height:8),
        OutlinedButton.icon(onPressed:busy?null:()async{
          final selected=await showDialog<int>(context:context,builder:(_)=>RentDayDialog(selected:rentDueDay));
          if(mounted&&selected!=null)setState(()=>rentDueDay=selected);
        },icon:const Icon(Icons.calendar_month_outlined),label:Text('Monthly rent date · Day $rentDueDay')),
        const SizedBox(height:4),
        const Text('Invoice is sent one day before the rent date.',style:TextStyle(fontSize:12)),
        const SizedBox(height:12),
        if(properties.length==1&&properties.first['id']==propertyId)
          ListTile(contentPadding:EdgeInsets.zero,leading:const Icon(Icons.apartment_outlined),title:Text('${properties.first['name']}'),subtitle:const Text('PG property'))
        else DropdownButtonFormField<int>(key:ValueKey('invite-property-$propertyId'),isExpanded:true,initialValue:properties.any((p)=>p['id']==propertyId)?propertyId:null,validator:(v)=>v==null?'Select a PG property':null,
          decoration:const InputDecoration(labelText:'PG property'),
          items:properties.map((p)=>DropdownMenuItem<int>(value:(p['id'] as num).toInt(),child:Text('${p['name']}',overflow:TextOverflow.ellipsis))).toList(),
          onChanged:busy?null:(v)=>setState((){propertyId=v??-1;room='';bed=0;})),
        const SizedBox(height:12),
        DropdownButtonFormField<String>(key:ValueKey('invite-room-$propertyId'),isExpanded:true,initialValue:rooms.any((r)=>r['name']==room)?room:'',
          decoration:const InputDecoration(labelText:'Room (optional)'),
          items:[const DropdownMenuItem(value:'',child:Text('Assign later')),
            for(final r in rooms)DropdownMenuItem(value:'${r['name']}',child:Text('${r['name']}'))],
          onChanged:busy?null:(v)=>setState((){room=v??'';bed=0;})),
        if(room.isNotEmpty)...[
          const SizedBox(height:12),
          DropdownButtonFormField<int>(key:ValueKey('invite-bed-$propertyId-$room'),initialValue:bed<=capacity?bed:0,decoration:const InputDecoration(labelText:'Bed number'),
            items:[const DropdownMenuItem(value:0,child:Text('Assign later')),
              for(var i=1;i<=capacity;i++)DropdownMenuItem(value:i,child:Text('Bed $i'))],onChanged:(v)=>setState(()=>bed=v??0)),
        ],
        if(error!=null)Padding(padding:const EdgeInsets.all(12),child:Text(error!,style:const TextStyle(color:Colors.red))),
        const SizedBox(height:18),
        FilledButton.icon(onPressed:busy?null:submit,icon:const Icon(Icons.person_add_alt_1),
          label:Text(busy?'Creating…':'Create & share access')),
      ]))),
    ]);
  }
}

/// Select a monthly day without an oversized dropdown or a fictitious month.
class RentDayDialog extends StatefulWidget {
  const RentDayDialog({super.key,required this.selected});
  final int selected;
  @override State<RentDayDialog> createState()=>_RentDayDialogState();
}
class _RentDayDialogState extends State<RentDayDialog> {
  late int day=widget.selected;
  @override Widget build(BuildContext context)=>AlertDialog(
    title:const Text('Rent due day'),
    content:SingleChildScrollView(child:SizedBox(width:320,child:Column(mainAxisSize:MainAxisSize.min,children:[
      Wrap(spacing:5,runSpacing:5,children:[for(var i=1;i<=31;i++)
        ChoiceChip(label:Text('$i'),selected:day==i,onSelected:(_)=>setState(()=>day=i))]),
      const SizedBox(height:10),
      const Text('For shorter months, rent is due on the last available day.'),
    ]))),
    actions:[TextButton(onPressed:()=>Navigator.pop(context),child:const Text('Cancel')),
      FilledButton(onPressed:()=>Navigator.pop(context,day),child:const Text('Confirm'))]);
}
