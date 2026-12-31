import 'dart:async';
import 'package:image_picker/image_picker.dart';
import 'package:file_picker/file_picker.dart';
import '../finance/finance.dart' show mimeType;
import 'chat.dart' show PrivateChatAttachment;
import 'package:flutter/material.dart';
import '../../app/controller.dart';
import '../../core/api_client.dart';
import '../../core/design.dart';

/// Only the server can decide who is an eligible owner/resident contact.
class PrivateChatInbox extends StatefulWidget {
  const PrivateChatInbox({super.key, this.peerId});
  final int? peerId;
  @override State<PrivateChatInbox> createState() => _PrivateChatInboxState();
}

class _PrivateChatInboxState extends State<PrivateChatInbox> with WidgetsBindingObserver {
  AppController? app;
  Timer? timer;
  List<Map<String, dynamic>> contacts = [];
  bool loading = true, fetching = false, foreground = true, opened = false;
  String? error;
  String search = '';
  String? identity;
  @override void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
  }
  @override void didChangeDependencies() {
    super.didChangeDependencies();
    app ??= AppScope.of(context);
    identity ??= _identity(app!);
    if (timer == null) {
      WidgetsBinding.instance.addPostFrameCallback((_) => load());
      timer = Timer.periodic(const Duration(seconds: 8), (_) => load());
    }
  }
  bool get active => mounted && foreground && app?.signedIn == true &&
      identity == _identity(app!) && (ModalRoute.of(context)?.isCurrent ?? true);
  @override void didChangeAppLifecycleState(AppLifecycleState state) {
    foreground = state == AppLifecycleState.resumed;
    if (foreground) load();
  }
  @override void dispose() {
    timer?.cancel();
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }
  Future<void> load() async {
    if (!active || fetching) return;
    fetching = true;
    try {
      final response = await app!.api.request('/v3/private-chat/contacts');
      if (!active) return;
      final next = (response as List).map((e) => Map<String,dynamic>.from(e as Map)).toList();
      setState(() {contacts = next; loading = false; error = null;});
      if (!opened && widget.peerId==null && app!.profile['role']=='resident' && next.length==1) {
        opened=true;
        timer?.cancel();
        if(mounted) {
          await Navigator.of(context).pushReplacement<void,void>(MaterialPageRoute<void>(
            builder:(_)=>PrivateChatThread(peer:next.single)));
        }
      } else if (!opened && widget.peerId != null) {
        opened = true;
        final matching = next.where((p) => p['id'] == widget.peerId);
        if (matching.isNotEmpty) await open(matching.first);
        else if (mounted) setState(() => error = 'This conversation is no longer available.');
      }
    } catch (e) {
      if (active) setState(() {
        if (e is ApiException && [401,403,404].contains(e.statusCode)) contacts = [];
        loading = false; error = '$e';
      });
    } finally { fetching = false; }
  }
  Future<void> open(Map<String,dynamic> peer) async {
    await Navigator.of(context).push(MaterialPageRoute<void>(
      builder: (_) => PrivateChatThread(peer: peer)));
    if (mounted) {
      // The inbox can refresh immediately after the selected thread closes.
      fetching = false;
      await load();
    }
  }
  @override Widget build(BuildContext context) {
    final owner = AppScope.of(context).profile['role'] == 'owner';
    final visible = contacts.where((p) => '${p['name']} ${p['property_name']} ${p['room']}'
        .toLowerCase().contains(search.toLowerCase())).toList();
    return Scaffold(
      appBar: workspaceAppBar(context, owner ? 'Private messages' : 'Chat with PG owner'),
      body: SafeArea(child: Column(children: [
        if (owner) Padding(padding: const EdgeInsets.all(16), child: TextField(
          onChanged: (s) => setState(() => search = s),
          decoration: const InputDecoration(prefixIcon: Icon(Icons.search), hintText: 'Search residents'))),
        if (error != null) Padding(padding: const EdgeInsets.all(12), child: Row(children: [
          Expanded(child: Text(error!)), TextButton(onPressed: load, child: const Text('Retry'))])),
        Expanded(child: loading ? const Center(child: CircularProgressIndicator()) :
          RefreshIndicator(onRefresh: load, child: ListView(
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
            physics: const AlwaysScrollableScrollPhysics(),
            children: [
              if (visible.isEmpty) const EmptyState('No available conversations.'),
              for (final p in visible) Padding(padding: const EdgeInsets.only(bottom: 10),
                child: Card(child: ListTile(
                  leading: const CircleAvatar(child: Icon(Icons.person_outline)),
                  title: Text('${p['name']}', style: const TextStyle(fontWeight: FontWeight.w700)),
                  subtitle: Text('${p['property_name']}${(p['room']??'').toString().isEmpty?'':' · Room ${p['room']}'}'
                    '\n${(p['last_message']??'').toString().isEmpty ? 'Start a private conversation' : p['last_message']}',
                    maxLines: 2, overflow: TextOverflow.ellipsis),
                  trailing: ((p['unread'] as num?) ?? 0) > 0
                    ? Badge(label: Text('${p['unread']}')) : const Icon(Icons.chevron_right),
                  onTap: () => open(p)))),
            ]))),
      ])));
  }
}

String _identity(AppController app) =>
    "${app.profile['tenant']?['id']}:${app.profile['id']}:${app.profile['role']}";

class PrivateChatThread extends StatefulWidget {
  const PrivateChatThread({super.key, required this.peer});
  final Map<String,dynamic> peer;
  @override State<PrivateChatThread> createState() => _PrivateChatThreadState();
}
class _PrivateChatThreadState extends State<PrivateChatThread> with WidgetsBindingObserver {
  final input = TextEditingController();
  final scroller = ScrollController();
  AppController? app;
  String? identity, error;
  Timer? timer;
  List<Map<String,dynamic>> rows = [];
  bool fetching = false, sending = false, loading = true, more = false, foreground = true, unavailable = false;
  int get peerId => widget.peer['id'] as int;
  String get path => '/v3/private-chat/$peerId';
  bool get active => mounted && foreground && app?.signedIn == true &&
      identity == _identity(app!) && (ModalRoute.of(context)?.isCurrent ?? true);

  @override void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
  }
  @override void didChangeDependencies() {
    super.didChangeDependencies();
    app ??= AppScope.of(context);
    identity ??= _identity(app!);
    if (timer == null) {
      WidgetsBinding.instance.addPostFrameCallback((_) => load());
      timer = Timer.periodic(const Duration(seconds: 5), (_) => load());
    }
  }
  @override void didChangeAppLifecycleState(AppLifecycleState state) {
    foreground = state == AppLifecycleState.resumed;
    if (foreground) load();
  }
  @override void dispose() {
    timer?.cancel();
    input.dispose();
    scroller.dispose();
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }
  void fail(Object e) {
    if (!active) return;
    setState(() {
      error = '$e'; loading = false;
      if (e is ApiException && [401,403,404].contains(e.statusCode)) {
        rows = []; unavailable = true;
      }
    });
  }
  Future<void> load({bool older = false}) async {
    if (!active || fetching || (older && (rows.isEmpty || !more))) return;
    fetching = true;
    try {
      final suffix = older ? '?before_id=${rows.first['id']}' : '';
      final response = Map<String,dynamic>.from(await app!.api.request('$path/messages$suffix') as Map);
      if (!active) return;
      final next = (response['messages'] as List).map((e) => Map<String,dynamic>.from(e as Map)).toList();
      final previous = <int,Map<String,dynamic>>{for(final row in rows) row['id'] as int: row};
      final overlap = next.any((r) => previous.containsKey(r['id']));
      // No overlap means a long gap since the last refresh: restart at the
      // newest page, then let the user load older history without a hidden gap.
      final reset = !older && (!overlap || next.isEmpty);
      if (reset) previous.clear();
      for (final row in next) {previous[row['id'] as int] = row;}
      final merged = previous.values.toList()..sort((a,b)=>(a['id'] as int).compareTo(b['id'] as int));
      final nearEnd = !scroller.hasClients || scroller.offset < 80;
      setState(() {
        rows = merged; loading = false; error = null; unavailable = false;
        if (older || reset) more = response['has_more'] == true;
      });
      if (!older && nearEnd) WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted && scroller.hasClients) scroller.jumpTo(0);
      });
      if (!older && rows.isNotEmpty && rows.any((r) => r['recipient_id'] == app!.profile['id'] && r['read'] != true)) {
        final high = rows.last['id'];
        await app!.api.request('$path/read', method: 'POST', body: {'up_to_id': high});
        if (active) setState(() {
          rows = rows.map((r) => r['recipient_id'] == app!.profile['id'] ? {...r,'read':true} : r).toList();
        });
      }
    } catch (e) { fail(e); }
    finally { fetching = false; }
  }
  Future<void> attach() async {
    if(sending||unavailable||!active)return;
    final choice=await showModalBottomSheet<String>(context:context,showDragHandle:true,builder:(ctx)=>SafeArea(child:Column(mainAxisSize:MainAxisSize.min,children:[
      ListTile(leading:const Icon(Icons.camera_alt_outlined),title:const Text('Camera'),onTap:()=>Navigator.pop(ctx,'camera')),
      ListTile(leading:const Icon(Icons.photo_library_outlined),title:const Text('Gallery'),onTap:()=>Navigator.pop(ctx,'gallery')),
      ListTile(leading:const Icon(Icons.attach_file),title:const Text('Document / PDF'),onTap:()=>Navigator.pop(ctx,'document')),
    ])));
    if(choice==null||!mounted||!active)return;
    setState(()=>sending=true);
    try{
      String name;
      List<int> bytes;
      if(choice=='document'){
        final result=await FilePicker.platform.pickFiles(type:FileType.custom,allowedExtensions:['jpg','jpeg','png','webp','pdf','txt'],withData:true);
        if(result==null)return;
        final f=result.files.single;
        if(f.bytes==null)throw Exception('Unable to read file');
        name=f.name;bytes=f.bytes!;
      }else{
        final x=await ImagePicker().pickImage(source:choice=='camera'?ImageSource.camera:ImageSource.gallery,imageQuality:85,maxWidth:1800);
        if(x==null)return;
        name=x.name;bytes=await x.readAsBytes();
      }
      if(!active)return;
      final result=Map<String,dynamic>.from(await app!.api.upload('$path/attachments',name,bytes,mimeType(name)) as Map);
      if(!active)return;
      setState((){if(!rows.any((r)=>r['id']==result['id']))rows=[...rows,result]..sort((a,b)=>(a['id'] as int).compareTo(b['id'] as int));});
      WidgetsBinding.instance.addPostFrameCallback((_) {if(mounted&&scroller.hasClients)scroller.jumpTo(0);});
    }catch(e){fail(e);}finally{if(mounted)setState(()=>sending=false);}
  }
  Future<void> send() async {
    final text = input.text.trim();
    if (text.isEmpty || text.length > 2000 || sending || unavailable || !active) return;
    setState(() {sending = true; error = null;});
    try {
      final result = Map<String,dynamic>.from(await app!.api.request('$path/messages',method:'POST',body:{'body':text}) as Map);
      if (!active) return;
      if (input.text.trim() == text) input.clear();
      setState(() {
        if (!rows.any((r) => r['id'] == result['id'])) rows = [...rows,result]..sort((a,b)=>(a['id'] as int).compareTo(b['id'] as int));
      });
      WidgetsBinding.instance.addPostFrameCallback((_) {if(mounted && scroller.hasClients) scroller.jumpTo(0);});
    } catch(e) { fail(e); }
    finally {if(mounted) setState(() => sending = false);}
  }
  @override Widget build(BuildContext context) {
    final self = AppScope.of(context).profile['id'];
    final theme = Theme.of(context).colorScheme;
    return Scaffold(appBar: workspaceAppBar(context, '${widget.peer['name']}'),
    body: SafeArea(child: Column(children:[
      Padding(padding:const EdgeInsets.all(12),child:Text('${widget.peer['property_name']} · Private conversation',
        style:Theme.of(context).textTheme.bodySmall)),
      if(error!=null) Padding(padding:const EdgeInsets.symmetric(horizontal:12),child:Row(children:[
        Expanded(child:Text(error!,style:TextStyle(color:theme.error))),TextButton(onPressed:()=>load(),child:const Text('Retry'))])),
      Expanded(child:loading?const Center(child:CircularProgressIndicator()):
        rows.isEmpty?const Center(child:Text('No messages yet. Send a private message.')):
        ListView.builder(reverse:true,controller:scroller,padding:const EdgeInsets.all(14),
          itemCount:rows.length+(more?1:0),itemBuilder:(context,i){
            if(i==rows.length)return TextButton(onPressed:()=>load(older:true),child:const Text('Load earlier messages'));
            final m=rows[rows.length-1-i];final mine=m['sender_id']==self;
            final date=DateTime.tryParse('${m['created_at']}')?.toLocal();
            return Align(alignment:mine?Alignment.centerRight:Alignment.centerLeft,
              child:Container(constraints:BoxConstraints(maxWidth:MediaQuery.sizeOf(context).width*.78),
                margin:const EdgeInsets.symmetric(vertical:4),padding:const EdgeInsets.all(12),
                decoration:BoxDecoration(color:mine?theme.primaryContainer:theme.surfaceContainerHighest,
                  borderRadius:BorderRadius.circular(16)),
                child:Column(crossAxisAlignment:CrossAxisAlignment.end,mainAxisSize:MainAxisSize.min,children:[
                  if((m['attachments'] as List? ?? []).isEmpty)SelectableText('${m['body']}',style:TextStyle(color:mine?theme.onPrimaryContainer:theme.onSurface)),
                  for(final attachment in (m['attachments'] as List? ?? []))PrivateChatAttachment(key:ValueKey('private-${attachment['id']}'),file:Map<String,dynamic>.from(attachment as Map)),
                  const SizedBox(height:5),Text('${date==null?'':friendlyDate(date.toIso8601String())}${mine?(m['read']==true?' · Read':' · Sent'):''}',
                    style:Theme.of(context).textTheme.labelSmall),
                ])));
          })),
      Padding(padding:const EdgeInsets.fromLTRB(12,8,12,12),child:Row(crossAxisAlignment:CrossAxisAlignment.end,children:[
        IconButton(tooltip:'Attach file',onPressed:sending||unavailable?null:attach,icon:const Icon(Icons.attach_file)),
        Expanded(child:TextField(controller:input,enabled:!unavailable,maxLength:2000,minLines:1,maxLines:4,
          decoration:const InputDecoration(hintText:'Write a message',counterText:''))),
        const SizedBox(width:8),
        IconButton.filled(tooltip:'Send private message',onPressed:sending||unavailable?null:send,
          icon:sending?const SizedBox(width:20,height:20,child:CircularProgressIndicator(strokeWidth:2)):const Icon(Icons.send)),
      ]))
    ])));
  }
}
