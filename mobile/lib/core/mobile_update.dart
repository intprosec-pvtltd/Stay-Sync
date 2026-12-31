import 'dart:convert';
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'api_client.dart';

/// Public release metadata only. A cached mandatory policy continues to apply
/// offline; first-time network failure does not lock out a valid installation.
class MobileUpdateGate extends StatefulWidget {
  const MobileUpdateGate({super.key, required this.client, required this.child, this.loadPolicy});
  final ApiClient client;
  final Widget child;
  final Future<dynamic> Function(String platform)? loadPolicy;
  @override
  State<MobileUpdateGate> createState() => _MobileUpdateGateState();
}
class _MobileUpdateGateState extends State<MobileUpdateGate> with WidgetsBindingObserver {
  static const channel=MethodChannel('staysync/update');
  Map<String,dynamic>? policy;
  int installedBuild=0,dismissed=0;
  bool checking=false,initial=true,opening=false;
  String? error;
  String? get platform=>kIsWeb?null:switch(defaultTargetPlatform){TargetPlatform.android=>'android',TargetPlatform.iOS=>'ios',_=>null};
  int get latest=>(policy?['latest_build'] as num?)?.toInt()??0;
  int get minimum=>(policy?['minimum_build'] as num?)?.toInt()??0;
  bool get requiredUpdate=>installedBuild>0&&minimum>installedBuild;
  bool get available=>installedBuild>0&&latest>installedBuild&&(requiredUpdate||latest>dismissed);
  String get key=>'mobile_update:${widget.client.baseUrl}:${platform??''}';
  @override void initState(){super.initState();WidgetsBinding.instance.addObserver(this);check();}
  @override void dispose(){WidgetsBinding.instance.removeObserver(this);super.dispose();}
  @override void didChangeAppLifecycleState(AppLifecycleState state){if(state==AppLifecycleState.resumed)check();}
  bool valid(Map<String,dynamic> data,String p){
    final latest=data['latest_build'],minimum=data['minimum_build'];
    if(latest is! int||minimum is! int||latest<0||minimum<0||minimum>latest)return false;
    if(latest==0)return true;
    final url=Uri.tryParse('${data['store_url']??''}');
    if(url==null||url.scheme!='https'||url.userInfo.isNotEmpty||url.hasPort||url.hasFragment)return false;
    return p=='android'?url.host=='play.google.com'&&url.path=='/store/apps/details'&&url.queryParameters['id']=='com.intprosec.pg_resident':url.host=='apps.apple.com'&&RegExp(r'/id[0-9]+$').hasMatch(url.path);
  }
  Future<void> check() async {
    final p=platform;
    if(checking)return;
    if(p==null){if(mounted)setState(()=>initial=false);return;}
    if(mounted)setState(()=>checking=true);
    try{
      final installed=await channel.invokeMethod<int>('build').timeout(const Duration(seconds:2))??0;
      if(mounted)setState(()=>installedBuild=installed);
      SharedPreferences? prefs;
      try{prefs=await SharedPreferences.getInstance().timeout(const Duration(seconds:2));}catch(_){}
      if(!mounted)return;
      Map<String,dynamic>? cached;
      try{final c=jsonDecode(prefs?.getString('$key.policy')??'null');if(c is Map){final d=Map<String,dynamic>.from(c);if(valid(d,p))cached=d;}}catch(_){}
      setState((){installedBuild=installed;policy=cached??policy;dismissed=prefs?.getInt('$key.dismissed')??0;});
      final raw=await (widget.loadPolicy?.call(p)??ApiClient(baseUrl:widget.client.baseUrl).request('/v3/mobile-release/$p')).timeout(const Duration(seconds:6));
      if(raw is! Map||!mounted)return;
      final next=Map<String,dynamic>.from(raw);
      if(!valid(next,p))return;
      setState((){policy=next;error=null;});
      await prefs?.setString('$key.policy',jsonEncode(next));
    }catch(_){
      if(mounted&&requiredUpdate)setState(()=>error='Could not check the update policy. Retry when online.');
    } finally{if(mounted)setState((){initial=false;checking=false;});}
  }
  Future<void> openStore()async{
    if(opening)return;
    setState(()=>opening=true);
    try{await channel.invokeMethod('open',{'url':policy?['store_url']});}
    catch(_){if(mounted)setState(()=>error='Could not open the store. Search for Stay Sync Manage in your app store.');}
    finally{if(mounted)setState(()=>opening=false);}
  }
  Future<void> later()async{
    final value=latest;
    setState(()=>dismissed=value);
    try{await (await SharedPreferences.getInstance()).setInt('$key.dismissed',value);}catch(_){}
  }
  @override Widget build(BuildContext context){
    final theme=Theme.of(context);
    final blocked=initial||available;
    // Keep the Navigator mounted throughout policy changes. Prevent pointer,
    // focus and accessibility actions underneath the modal.
    return Stack(fit:StackFit.expand,children:[
      ExcludeSemantics(excluding:blocked,child:ExcludeFocus(excluding:blocked,child:IgnorePointer(ignoring:blocked,child:widget.child))),
      if(blocked)Positioned.fill(child:ModalBarrier(dismissible:false,color:initial||requiredUpdate?theme.scaffoldBackgroundColor:Colors.black54)),
      if(initial)const Center(child:CircularProgressIndicator()),
      if(!initial&&available)
        SafeArea(child:Center(child:SingleChildScrollView(padding:const EdgeInsets.all(16),child:Material(
          color:theme.colorScheme.surface,borderRadius:BorderRadius.circular(24),
          child:ConstrainedBox(constraints:const BoxConstraints(maxWidth:360),child:Padding(
            padding:const EdgeInsets.all(24),child:Column(mainAxisSize:MainAxisSize.min,children:[
              Image.asset('assets/branding/stay_sync_logo_transparent.png',height:86,fit:BoxFit.contain),
              const SizedBox(height:16),
              Text(requiredUpdate?'Update required':'Update available',style:theme.textTheme.headlineSmall,textAlign:TextAlign.center),
              const SizedBox(height:8),Text('Stay Sync Manage ${policy?['version']??''}',textAlign:TextAlign.center),
              const SizedBox(height:8),
              Text(requiredUpdate?'Update the app to continue using Stay Sync Manage.':'A new version of Stay Sync Manage is ready.',textAlign:TextAlign.center),
              if('${policy?['notes']??''}'.isNotEmpty)Padding(padding:const EdgeInsets.symmetric(vertical:10),child:Text('${policy?['notes']}',textAlign:TextAlign.center,maxLines:8,overflow:TextOverflow.ellipsis)),
              if(error!=null)Text(error!,style:TextStyle(color:theme.colorScheme.error),textAlign:TextAlign.center),
              const SizedBox(height:14),FilledButton.icon(onPressed:opening?null:openStore,icon:const Icon(Icons.download_rounded),label:const Text('Update now')),
              if(requiredUpdate)TextButton(onPressed:checking?null:check,child:const Text('Check again')) else TextButton(onPressed:later,child:const Text('Later')),
            ]),
          )),
        )))),
    ]);
  }
}
