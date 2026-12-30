import 'dart:typed_data';
import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';
import '../../app/controller.dart';
import '../../app/router.dart';
import '../../core/design.dart';
import '../../core/app_theme.dart';
import '../finance/finance.dart';
import '../management/management.dart';
// The API provides the reporting resident and location at submission.
String complaintLocation(Map<String,dynamic> row) {
  final room = row['resident_room']?.toString() ?? '';
  final bed = row['resident_bed'];
  return [room.isEmpty ? 'Room unavailable' : 'Room $room',
    if(bed != null && bed.toString() != '0') 'Bed $bed'].join(' · ');
}
class ComplaintsPage extends StatefulWidget {
  const ComplaintsPage({
    super.key
  });
  @override State<ComplaintsPage> createState()=>_ComplaintsPageState();
} class _ComplaintsPageState extends State<ComplaintsPage>{
  String filter='All';
  @override Widget build(BuildContext context){
    final app=AppScope.of(context);
    final rows=app.rows('complaints').where((r)=>filter=='All'||r[
      'status'
    ]==filter).toList();
    return PageBody(title:app.owner?'Maintenance & complaints':app.staff?'My assigned tasks':'My complaints',
    refresh:app.refresh,
    children:[
      CompactFilter<String>(label:'Status',value:filter,options:const ['All','submitted','in_progress','resolved'],labelFor:(s)=>s.replaceAll('_',' '),onChanged:(v)=>setState(()=>filter=v)),
      const SizedBox(height:15),
      for(final r in rows)Surface(onTap:()=>openPage(context,
      'complaintDetail',
      id:r[
        'id'
      ]as int),
      child:Column(crossAxisAlignment:CrossAxisAlignment.start,
      children:[
        Row(children:[
          Expanded(child:Text('${r['category']}',
          style:const TextStyle(fontWeight:FontWeight.w800))),
          StatusPill('${r['status']}')
        ]),
        const SizedBox(height:10),
        Text('${r['description']}',
        maxLines:2,
        overflow:TextOverflow.ellipsis,
        style:TextStyle(color:secondaryText(context),
        fontSize:12)),
        const SizedBox(height:8),
        Text('PG: ${r['resident_property_name']??app.rows('properties').firstWhere((p)=>p['id']==(r['property_id']??0),orElse:()=>{'name':app.data['accommodation']?['property']??app.profile['tenant']?['name']??'Primary PG'})['name']} · Complaint #${r['id']}',style:TextStyle(color:secondaryText(context),fontSize:11)),
        if(app.owner||app.staff)...[
          const SizedBox(height:8),
          Row(children:[const Icon(Icons.person_outline,size:16),const SizedBox(width:6),
            Expanded(child:Text("${r['resident_name']??'Resident unavailable'} · ${complaintLocation(r)}",
              style:const TextStyle(fontSize:12,fontWeight:FontWeight.w600)))]),
          const SizedBox(height:10),
          Text('${r['priority']??'Medium'} priority',style:const TextStyle(fontSize:10,fontWeight:FontWeight.w700)),
        ]
      ])),
      if(rows.isEmpty)const EmptyState('No complaints in this view.'),
      if(!app.owner&&!app.staff)FilledButton.icon(onPressed:()=>openPage(context,
      'newComplaint'),
      icon:const Icon(Icons.add),
      label:const Text('Report an issue'))
    ]);
  }
} class NewComplaintPage extends StatefulWidget {
  const NewComplaintPage({
    super.key
  });
  @override State<NewComplaintPage> createState()=>_NewComplaintPageState();
} class _NewComplaintPageState extends State<NewComplaintPage>{
  final form=GlobalKey<FormState>();
  final title=TextEditingController(),
  description=TextEditingController();
  Uint8List? attachment;
  String? attachmentName;
  int? uploadedId;
  bool busy=false;
  @override void dispose(){
    title.dispose();
    description.dispose();
    super.dispose();
  }
  Future<void> chooseAttachment()async{
    final source=await showModalBottomSheet<String>(context:context,showDragHandle:true,useSafeArea:true,
      builder:(ctx)=>SafeArea(child:SingleChildScrollView(child:Column(mainAxisSize:MainAxisSize.min,children:[
        ListTile(leading:const Icon(Icons.camera_alt_outlined),title:const Text('Camera'),onTap:()=>Navigator.pop(ctx,'camera')),
        ListTile(leading:const Icon(Icons.photo_library_outlined),title:const Text('Gallery'),onTap:()=>Navigator.pop(ctx,'gallery')),
        ListTile(leading:const Icon(Icons.description_outlined),title:const Text('Document'),onTap:()=>Navigator.pop(ctx,'document')),
      ]))));
    if(source==null||!mounted)return;
    setState(()=>busy=true);
    try{
      String name;
      Uint8List? bytes;
      if(source=='document'){
        final result=await FilePicker.platform.pickFiles(type:FileType.custom,allowedExtensions:['pdf','jpg','jpeg','png','webp'],withData:true);
        if(result==null)return;
        final file=result.files.single;
        name=file.name;bytes=file.bytes;
      }else{
        final picked=await ImagePicker().pickImage(source:source=='camera'?ImageSource.camera:ImageSource.gallery,imageQuality:85,maxWidth:1800);
        if(picked==null)return;
        name=picked.name;bytes=await picked.readAsBytes();
      }
      if(bytes==null||bytes.isEmpty||bytes.length>5*1024*1024)throw Exception('Choose a non-empty file up to 5 MB.');
      if(!const {'image/jpeg','image/png','image/webp','application/pdf'}.contains(mimeType(name)))throw Exception('Choose a JPG, PNG, WebP or PDF file.');
      if(mounted)setState((){attachment=bytes;attachmentName=name;uploadedId=null;});
    }catch(e){if(mounted)feedback(context,e);}
    finally{if(mounted)setState(()=>busy=false);}
  }
  Future<void> submit()async{
    if(busy||!form.currentState!.validate())return;
    final app=AppScope.read(context);
    final category=title.text.trim(),details=description.text.trim();
    setState(()=>busy=true);
    try{
      final bytes=attachment,name=attachmentName;
      if(bytes!=null&&name!=null&&uploadedId==null){
        final result=await app.api.upload('/v3/files/complaint',name,bytes,mimeType(name));
        if(!mounted)return;
        uploadedId=result['id'] as int;
      }
      if(!mounted)return;
      final ok=await perform(context,()=>app.save('complaint',{'category':category,'description':details,'file_id':uploadedId}),success:'Complaint submitted');
      if(mounted&&ok)Navigator.pop(context);
    }catch(e){if(mounted)feedback(context,e);}
    finally{if(mounted)setState(()=>busy=false);}
  }
  @override Widget build(BuildContext context)=>PageBody(title:'Report an issue',children:[
    Surface(child:Form(key:form,child:Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[
      TextFormField(controller:title,enabled:!busy,maxLength:50,decoration:const InputDecoration(labelText:'Category / title'),
        validator:(v)=>(v??'').trim().length<2?'Use at least 2 characters':null),
      const SizedBox(height:12),
      TextFormField(controller:description,enabled:!busy,minLines:4,maxLines:7,maxLength:2000,decoration:const InputDecoration(labelText:'Description'),
        validator:(v)=>(v??'').trim().length<5?'Describe the issue in at least 5 characters':null),
      const SizedBox(height:12),
      Text('Attachment (optional)',style:Theme.of(context).textTheme.titleSmall),
      const SizedBox(height:8),
      if(attachment==null)OutlinedButton.icon(onPressed:busy?null:chooseAttachment,icon:const Icon(Icons.add),label:const Text('Add attachment'))
      else Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[
        if(mimeType(attachmentName!)!='application/pdf')
          ClipRRect(borderRadius:BorderRadius.circular(12),child:Image.memory(attachment!,height:120,fit:BoxFit.contain,errorBuilder:(_,error,stack)=>const Icon(Icons.broken_image_outlined))),
        ListTile(contentPadding:EdgeInsets.zero,leading:const Icon(Icons.attach_file),title:Text(attachmentName!,maxLines:2,overflow:TextOverflow.ellipsis),
          trailing:IconButton(tooltip:'Remove attachment',onPressed:busy?null:()=>setState((){attachment=null;attachmentName=null;uploadedId=null;}),icon:const Icon(Icons.close))),
        TextButton.icon(onPressed:busy?null:chooseAttachment,icon:const Icon(Icons.add),label:const Text('Replace attachment')),
      ]),
      const SizedBox(height:6),
      const Text('JPG, PNG, WebP or PDF · Up to 5 MB'),
      const SizedBox(height:18),
      FilledButton(onPressed:busy?null:submit,child:Text(busy?'Please wait…':'Submit complaint')),
    ])))
  ]);
} class ComplaintDetailPage extends StatefulWidget {
  const ComplaintDetailPage({
    super.key,
    required this.id
  });
  final int id;
  @override State<ComplaintDetailPage> createState()=>_ComplaintDetailPageState();
} class _ComplaintDetailPageState extends State<ComplaintDetailPage>{
  final note=TextEditingController();
  String? status;
  int? assigned;
  bool initialized=false,
  busy=false;
  @override void dispose(){
    note.dispose();
    super.dispose();
  }@override Widget build(BuildContext context){
    final app=AppScope.of(context),
    t=app.find('complaints',
    widget.id);
    if(t==null)return const PageBody(title:'Complaint',
    children:[
      EmptyState('Complaint not found or no longer assigned.')
    ]);
    if(!initialized){
      status='${t['status']}';
      assigned=t[
        'assigned_to'
      ]as int?;
      initialized=true;
    }return PageBody(title:'${t['category']}',
    subtitle:'Complaint #${widget.id} · ${t['resident_property_name']??app.rows('properties').firstWhere((p)=>p['id']==(t['property_id']??0),orElse:()=>{'name':app.data['accommodation']?['property']??app.profile['tenant']?['name']??'Primary PG'})['name']}',
    refresh:app.refresh,
    children:[
      Surface(child:Column(crossAxisAlignment:CrossAxisAlignment.start,
      children:[
        StatusPill('${t['status']}'),
        const SizedBox(height:14),
        Text('${t['description']}'),
        if(app.owner||app.staff)...[
          const SizedBox(height:12),Text('${t['priority']??'Medium'} priority',style:TextStyle(color:secondaryText(context),fontSize:12)),
        ],
        if(t[
          'file_id'
        ]!=null)TextButton.icon(onPressed:()=>openPrivateFile(context,
        t[
          'file_id'
        ]as int),
        icon:const Icon(Icons.attach_file),
        label:const Text('View attachment'))
      ])),
      if(app.owner||app.staff)Surface(child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
        Text('Reported by',style:Theme.of(context).textTheme.titleSmall),
        const SizedBox(height:12),
        Row(children:[const Icon(Icons.person_outline),const SizedBox(width:10),
          Expanded(child:Text("${t['resident_name']??'Resident unavailable'}",style:const TextStyle(fontWeight:FontWeight.w700)))]),
        const SizedBox(height:8),
        Row(children:[const Icon(Icons.bed_outlined),const SizedBox(width:10),Expanded(child:Text(complaintLocation(t)))]),
        const SizedBox(height:8),
        Row(children:[const Icon(Icons.apartment),const SizedBox(width:10),Expanded(child:Text("${t['resident_property_name']??'PG unavailable'}"))]),
        if(t['created_at']!=null && DateTime.tryParse(t['created_at'].toString())!=null)...[
          const SizedBox(height:8),
          Text('Reported: ${MaterialLocalizations.of(context).formatMediumDate(DateTime.parse(t['created_at'].toString()).toLocal())}',
            style:Theme.of(context).textTheme.bodySmall),
        ],
      ])),
      if(app.owner||app.staff)Surface(child:Column(children:[
        if(app.owner)DropdownButtonFormField<int>(isExpanded:true,
        initialValue:assigned??0,
        decoration:const InputDecoration(labelText:'Assigned staff'),
        items:[
          const DropdownMenuItem(value:0,
          child:Text('Unassigned')),
          for(final s in app.rows('staff'))DropdownMenuItem(value:s[
            'id'
          ]as int,
          child:Text('${s['name']}'))
        ],
        onChanged:(v)=>assigned=v==0?null:v),
        const SizedBox(height:16),
        DropdownButtonFormField<String>(isExpanded:true,
        initialValue:status,
        decoration:const InputDecoration(labelText:'Status'),
        items:[
          'submitted',
          'assigned',
          'in_progress',
          'resolved',
          'reopened'
        ].map((s)=>DropdownMenuItem(value:s,
        child:Text(s.replaceAll('_',
        ' ')))).toList(),
        onChanged:(v)=>status=v),
        const SizedBox(height:16),
        TextField(controller:note,
        minLines:2,
        maxLines:4,
        decoration:const InputDecoration(labelText:'Progress / resolution note')),
        const SizedBox(height:16),
        FilledButton(onPressed:busy?null:()async{
          if(note.text.trim().length<2){
            feedback(context,
            'Add an update note.');
            return;
          }setState(()=>busy=true);
          final ok=await perform(context,
          ()=>app.mutate('/v3/complaints/${widget.id}',
          method:'PATCH',
          body:{
            'status':status,
            'assigned_to':assigned,
            'note':note.text.trim()
          }),
          success:'Complaint updated');
          if(mounted){
            setState(()=>busy=false);
            if(ok)note.clear();
          }
        },
        child:Text(busy?'Saving…':'Save update'))
      ])),
      const SectionTitle('Request history'),
      for(final h in t[
        'history'
      ]as List? ?? [
      ])Surface(child:Column(crossAxisAlignment:CrossAxisAlignment.start,
      children:[
        Text('${h['status']}'.replaceAll('_',
        ' '),
        style:const TextStyle(fontWeight:FontWeight.w800)),
        const SizedBox(height:6),
        Text('${h['note']}'),
        Text(friendlyDate(h['at']),
        style:TextStyle(color:secondaryText(context),
        fontSize:10))
      ]))
    ]);
  }
} class FacilitiesPage extends StatefulWidget {
  const FacilitiesPage({super.key,this.facilityId});
  final int? facilityId;
  @override State<FacilitiesPage> createState()=>_FacilitiesPageState();
} class _FacilitiesPageState extends State<FacilitiesPage>{
  String filter='All';
  @override Widget build(BuildContext context){
    final app=AppScope.of(context);
    final rows=app.scoped('facilities').where((r)=>(widget.facilityId==null||r['id']==widget.facilityId)&&(filter=='All'||r[
      'status'
    ]==filter)).toList();
    return PageBody(title:'Facility updates',
    
    refresh:app.refresh,
    children:[
      if(app.owner)propertySelector(context),
      CompactFilter<String>(label:'Status',value:filter,options:const ['All','scheduled','outage','restored'],onChanged:(v)=>setState(()=>filter=v)),
      const SizedBox(height:15),
      for(final f in rows)Surface(child:Column(crossAxisAlignment:CrossAxisAlignment.start,
      children:[
        Row(children:[
          Expanded(child:Text('${f['title']}',
          style:const TextStyle(fontWeight:FontWeight.w800))),
          StatusPill('${f['status']}')
        ]),
        const SizedBox(height:12),
        Row(children:[Icon(Icons.apartment_rounded,size:19,color:Theme.of(context).colorScheme.primary),const SizedBox(width:8),Expanded(child:Text('PG: ${app.rows('properties').firstWhere((p)=>p['id']==(f['property_id']??0),orElse:()=>{'name':app.data['accommodation']?['property']??app.profile['tenant']?['name']??'Primary PG'})['name']}',style:TextStyle(color:Theme.of(context).colorScheme.primary,fontSize:14,fontWeight:FontWeight.w700)))]),
        const SizedBox(height:8),
        Text('${f['details']}',
        style:const TextStyle(fontSize:12)),
        Text('${f['category']}',
        style:TextStyle(color:secondaryText(context),
        fontSize:10)),
        if((f[
          'history'
        ]as List? ?? [
        ]).isNotEmpty)ExpansionTile(tilePadding:EdgeInsets.zero,
        title:const Text('Status history',
        style:TextStyle(fontSize:11)),
        children:[
          for(final h in f[
            'history'
          ]as List)ListTile(dense:true,
          title:Text('${h['status']}'),
          subtitle:Text(friendlyDate(h['at'])))
        ]),
        if(app.owner)TextButton(onPressed:()=>editEntity(context,
        'facility',
        id:f[
          'id'
        ]as int,
        initial:f),
        child:const Text('Edit update'))
      ])),
      if(rows.isEmpty)const EmptyState('No facility updates in this view.'),
      if(app.owner)addButton(context,
      'Publish update',
      'facility')
    ]);
  }
} class AnnouncementsPage extends StatefulWidget {
  const AnnouncementsPage({
    super.key
  });
  @override State<AnnouncementsPage> createState()=>_AnnouncementsPageState();
} class _AnnouncementsPageState extends State<AnnouncementsPage>{
  @override Widget build(BuildContext context){
    final app=AppScope.of(context);
    final notices=app.scoped('notices').where((n)=>n['status']!='archived').toList();
    return PageBody(title:'Announcements',
    refresh:app.refresh,
    children:[
      if(app.owner)propertySelector(context),
      for(final n in notices)Surface(onTap:()=>openPage(context,
      'postDetail',
      id:n[
        'id'
      ]as int),
      child:Column(crossAxisAlignment:CrossAxisAlignment.start,
      children:[
        Row(children:[
          Expanded(child:Text('${n['title']}',
          style:const TextStyle(fontWeight:FontWeight.w800))),
          if(n[
            'important'
          ]==true)const StatusPill('Important')
        ]),
        const SizedBox(height:12),
        Row(children:[Icon(Icons.apartment_rounded,size:19,color:Theme.of(context).colorScheme.primary),const SizedBox(width:8),Expanded(child:Text('PG: ${app.rows('properties').firstWhere((p)=>p['id']==(n['property_id']??0),orElse:()=>{'name':app.data['accommodation']?['property']??app.profile['tenant']?['name']??'Primary PG'})['name']}',style:TextStyle(color:Theme.of(context).colorScheme.primary,fontSize:14,fontWeight:FontWeight.w700)))]),
        const SizedBox(height:8),
        Text('${n['body']}',
        maxLines:3,
        overflow:TextOverflow.ellipsis,
        style:TextStyle(color:secondaryText(context),
        fontSize:12)),
        const SizedBox(height:10),
        Text(n[
          'read'
        ]==true?'Read':'Unread',
        style:const TextStyle(color:lavender,
        fontSize:10))
      ])),
      if(notices.isEmpty)const EmptyState('No announcements here yet.'),
      if(app.owner)addButton(context,
      'New announcement',
      'notice')
    ]);
  }
} class NoticeDetailPage extends StatefulWidget {
  const NoticeDetailPage({
    super.key,
    required this.id
  });
  final int id;
  @override State<NoticeDetailPage> createState()=>_NoticeDetailPageState();
} class _NoticeDetailPageState extends State<NoticeDetailPage>{
  bool marked=false;
  @override void didChangeDependencies(){
    super.didChangeDependencies();
    if(!marked){
      marked=true;
      final app=AppScope.of(context);
      Future.microtask(()async{
        try{
          await app.mutate('/v3/read/notice/${widget.id}');
        }catch(_){
        }
      });
    }
  }@override Widget build(BuildContext context){
    final app=AppScope.of(context),
    n=app.find('notices',
    widget.id);
    if(n==null)return const PageBody(title:'Announcement',
    children:[
      EmptyState('Notice unavailable.')
    ]);
    return PageBody(title:'${n['title']}',
    children:[
      Surface(child:Column(crossAxisAlignment:CrossAxisAlignment.start,
      children:[
        Row(children:[
          Icon(Icons.apartment_rounded,color:Theme.of(context).colorScheme.primary,size:22),
          const SizedBox(width:9),
          Expanded(child:Text('PG: ${app.rows('properties').firstWhere((p)=>p['id']==(n['property_id']??0),orElse:()=>{'name':app.profile['tenant']?['name']??app.data['accommodation']?['property']??'Primary PG'})['name']}',
            style:TextStyle(fontSize:15,fontWeight:FontWeight.w800,color:Theme.of(context).colorScheme.primary))),
        ]),
        const SizedBox(height:6),
        Text('Posted by your PG owner',style:TextStyle(color:secondaryText(context),fontSize:12)),
        const Divider(height:25),
        if(n[
          'important'
        ]==true)const StatusPill('Important'),
        const SizedBox(height:15),
        Text('${n['body']}',
        style:const TextStyle(height:1.7)),
        const SizedBox(height:20),
        Text(friendlyDate(n['created_at']),
        style:TextStyle(color:secondaryText(context),
        fontSize:10))
      ])),
      if(app.owner)... [
        FilledButton(onPressed:()=>editEntity(context,
        'notice',
        id:widget.id,
        initial:n),
        child:const Text('Edit announcement')),
        const SizedBox(height:12),
        OutlinedButton(onPressed:()async{
          if(await ask(context,
          'Change the archive status of this notice?')&&context.mounted)await perform(context,
          ()=>app.save('notice',
          {
            ...n,
            'status':n[
              'status'
            ]=='archived'?'active':'archived'
          },
          id:widget.id));
        },
        child:Text(n[
          'status'
        ]=='archived'?'Restore announcement':'Archive announcement'))
      ]
    ]);
  }
} class MealsPage extends StatelessWidget {
  const MealsPage({
    super.key
  });
  @override Widget build(BuildContext context){
    final app=AppScope.of(context);
    return PageBody(title:'Food menu',
    
    refresh:app.refresh,
    children:[
      if(const {'owner','resident'}.contains(app.profile['role']))FeatureTile(title:'Food polls',icon:Icons.poll_outlined,onTap:()=>openPage(context,'mealPolls')),
      if(app.owner)propertySelector(context),
      for(final m in app.scoped('meals'))Surface(child:Column(crossAxisAlignment:CrossAxisAlignment.start,
      children:[
        Text('🏢 ${app.rows('properties').firstWhere((p)=>p['id']==(m['property_id']??0),orElse:()=>{'name':app.data['accommodation']?['property']??app.profile['tenant']?['name']??'Primary PG'})['name']} · ${m['day']}',
        style:const TextStyle(fontSize:17,
        fontWeight:FontWeight.w800)),
        const SizedBox(height:12),
        for(final key in [
          'breakfast',
          'lunch',
          'dinner'
        ])Padding(padding:const EdgeInsets.only(bottom:12),
        child:Row(crossAxisAlignment:CrossAxisAlignment.start,
        children:[
          const Icon(Icons.restaurant_outlined,
          color:lavender,
          size:18),
          const SizedBox(width:10),
          Expanded(child:Text('${key[0].toUpperCase()}${key.substring(1)}\n${m[key]}',
          style:const TextStyle(height:1.5,
          fontSize:12)))
        ])),
        if(app.owner)TextButton(onPressed:()=>editEntity(context,
        'meal',
        id:m[
          'id'
        ]as int,
        initial:m),
        child:const Text('Edit menu'))
      ])),
      if(app.scoped('meals').isEmpty)const EmptyState('No meal menu published for this PG.'),
      if(app.owner)addButton(context,
      'Set daily menu',
      'meal')
    ]);
  }
} class NotificationsPage extends StatefulWidget {
  const NotificationsPage({
    super.key
  });
  @override State<NotificationsPage> createState() => _NotificationsPageState();
}
class _NotificationsPageState extends State<NotificationsPage> {
  bool _loading = false, _clearing=false;
  final _hidden=<int>{};
  Future<bool> _hide(List<int> ids) async {
    if(ids.isEmpty)return false;
    try{
      await AppScope.read(context).api.request('/v3/notifications/dismiss',method:'POST',body:{'ids':ids});
      return mounted;
    }catch(e){if(mounted)feedback(context,'$e');return false;}
  }
  Future<void> _clear(List<int> ids) async {
    if(_clearing||ids.isEmpty)return;
    if(!await ask(context,'Clear these notifications from your inbox?')||!mounted)return;
    setState(()=>_clearing=true);
    try{
      if(await _hide(ids)&&mounted){setState(()=>_hidden.addAll(ids));await _reload();}
    }finally{if(mounted)setState(()=>_clearing=false);}
  }
  Future<void> _reload() async {
    if (!mounted || _loading) return;
    _loading = true;
    try { await AppScope.read(context).refreshNotifications(); } catch (_) { /* Pull to refresh can be retried. */ }
    finally { _loading = false; }
  }
  @override void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) { if (mounted) _reload(); });
  }
  @override Widget build(BuildContext context){
    final app=AppScope.of(context),
    rows=app.rows('notifications').where((n)=>!_hidden.contains(n['id'])).toList();
    return PageBody(title:'Notifications',
    refresh:_reload,
    actions:[
      IconButton(tooltip:'Clear all notifications',onPressed:rows.isEmpty||_clearing?null:()=>_clear(rows.map((n)=>(n['id'] as num).toInt()).toList()),icon:const Icon(Icons.clear_all)),
      IconButton(tooltip:'Mark all read',
      onPressed:()=>perform(context,
      ()async{
        for(final n in rows.where((n)=>n[
          'read'
        ]!=true)){
          await app.api.request('/v3/read/alert/${n['id']}',
          method:'POST');
        }await app.refreshNotifications();
      }),
      icon:const Icon(Icons.done_all))
    ],
    children:[
      for(final n in rows)Dismissible(
        key:ValueKey('notification-${n['id']}'),
        direction:_clearing?DismissDirection.none:DismissDirection.horizontal,
        background:Container(margin:const EdgeInsets.only(bottom:12),alignment:Alignment.centerLeft,padding:const EdgeInsets.symmetric(horizontal:20),child:const Icon(Icons.visibility_off_outlined)),
        secondaryBackground:Container(margin:const EdgeInsets.only(bottom:12),alignment:Alignment.centerRight,padding:const EdgeInsets.symmetric(horizontal:20),child:const Icon(Icons.visibility_off_outlined)),
        confirmDismiss:(_)=>_hide([(n['id'] as num).toInt()]),
        onDismissed:(_){setState(()=>_hidden.add((n['id'] as num).toInt()));_reload();},
        child:Surface(onTap:()async{
        await openNotification(context,(n['id'] as num).toInt());
      },
      child:Row(children:[
        const Icon(Icons.notifications_outlined,
        color:lavender),
        const SizedBox(width:12),
        Expanded(child:Column(crossAxisAlignment:CrossAxisAlignment.start,
        children:[
          Text('${n['title']}',
          style:TextStyle(fontWeight:n[
            'read'
          ]==true?FontWeight.w500:FontWeight.w800)),
          if(n['property_id']!=null)Text('PG: ${app.rows('properties').firstWhere((p)=>p['id']==(n['property_id']??0),orElse:()=>{'name':app.data['accommodation']?['property']??app.profile['tenant']?['name']??'Primary PG'})['name']}',style:TextStyle(fontSize:10,color:secondaryText(context))),
          Text('${n['body']}',
          style:TextStyle(color:secondaryText(context),
          fontSize:11)),
          Text(friendlyDate(n['created_at']),
          style:TextStyle(color:secondaryText(context),
          fontSize:9))
        ])),
        if(n[
          'read'
        ]!=true)const CircleAvatar(radius:4,
        backgroundColor:lavender),
        IconButton(tooltip:'Hide notification',onPressed:_clearing?null:()async{final id=(n['id'] as num).toInt();if(await _hide([id])&&mounted){setState(()=>_hidden.add(id));await _reload();}},icon:const Icon(Icons.close,size:18)),
      ]))),
      if(rows.isEmpty)const EmptyState('You’re all caught up.')
    ]);
  }
}
