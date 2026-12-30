import 'localization.dart';
import 'package:flutter/foundation.dart' show kIsWeb, defaultTargetPlatform, TargetPlatform;
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:file_picker/file_picker.dart';
import 'package:intl/intl.dart';
import '../app/controller.dart';
import '../app/router.dart' show openPage;
import 'app_theme.dart';
import '../features/dashboard/floating_ai.dart';
String inr(dynamic value)=>NumberFormat.currency(locale:'en_IN',
symbol:'₹',
decimalDigits:0).format(amount(value));
String friendlyDate(dynamic value) {
  final d = DateTime.tryParse('$value');
  if (d == null) return '';
  final local = d.toLocal();
  return DateFormat('d MMM yyyy, h:mm a').format(local);
}
String indiaTime(dynamic value){
  final d=DateTime.tryParse('$value');
  return d==null?'':DateFormat('h:mm a').format(d.toUtc().add(const Duration(hours:5,
  minutes:30)));
} class OfficialBrand extends StatelessWidget {
  const OfficialBrand({super.key, this.width = 170, this.iconOnly = false});
  final double width;
  final bool iconOnly;
  @override
  Widget build(BuildContext context) => Image.asset(
    iconOnly
      ? 'assets/branding/stay_sync_icon_clean.png'
      : Theme.of(context).brightness == Brightness.dark
        ? 'assets/branding/stay_sync_logo_dark.png'
        : 'assets/branding/stay_sync_logo_transparent.png',
    width: width,
    height: iconOnly ? width : width * (Theme.of(context).brightness == Brightness.dark ? 0.78 : 0.70),
    fit: BoxFit.contain,
    semanticLabel: 'Stay Sync – To Manage',
  );
}
class Attribution extends StatelessWidget {
  const Attribution({super.key});
  @override Widget build(BuildContext context)=>Padding(
    padding:const EdgeInsets.symmetric(vertical:14),
    child:Center(child:Semantics(
      label:'by IntProSec, Intelligence Protection Security',
      child:Row(mainAxisAlignment:MainAxisAlignment.center,
        mainAxisSize:MainAxisSize.min,children:[
          Text('by',style:TextStyle(fontSize:15,color:secondaryText(context),fontWeight:FontWeight.w500)),
          const SizedBox(width:8),
          Image.asset(Theme.of(context).brightness == Brightness.dark ? 'assets/brand/intprosec_on_dark.png' : 'assets/brand/intprosec_dark.webp',width:142,height:49,fit:BoxFit.contain,
            semanticLabel:'IntProSec company logo'),
        ]))));
}
AppBar workspaceAppBar(BuildContext context,String title,{List<Widget> actions=const [],bool homeHeader=false,Key? notificationKey}) => AppBar(
    backgroundColor:homeHeader?(Theme.of(context).brightness==Brightness.dark?Theme.of(context).scaffoldBackgroundColor:workspaceBackground):null,
    foregroundColor:homeHeader?Theme.of(context).colorScheme.onSurface:null,
    iconTheme:homeHeader?IconThemeData(color:Theme.of(context).colorScheme.onSurface):null,
    actionsIconTheme:homeHeader?IconThemeData(color:Theme.of(context).colorScheme.onSurface):null,
    surfaceTintColor:homeHeader?Colors.transparent:null,
    elevation:homeHeader?0:null,
    scrolledUnderElevation:homeHeader?0:null,
    systemOverlayStyle:homeHeader?SystemUiOverlayStyle(
      statusBarColor:Theme.of(context).brightness==Brightness.dark?Theme.of(context).scaffoldBackgroundColor:workspaceBackground,
      statusBarIconBrightness:Theme.of(context).brightness==Brightness.dark?Brightness.light:Brightness.dark,
      statusBarBrightness:Theme.of(context).brightness,
      systemNavigationBarColor:Theme.of(context).brightness==Brightness.dark?Theme.of(context).scaffoldBackgroundColor:workspaceBackground,
      systemNavigationBarIconBrightness:Theme.of(context).brightness==Brightness.dark?Brightness.light:Brightness.dark,
      systemNavigationBarContrastEnforced:false):null,
    automaticallyImplyLeading:!homeHeader,
    toolbarHeight:title.isEmpty?48:null,
    title:Text(tr(context,title),
    maxLines:1,overflow:TextOverflow.ellipsis,
    style:const TextStyle(fontWeight:FontWeight.w800,
    fontSize:22)),
    actions:[
      ...actions,
      if (title != 'Notifications')
        Builder(builder:(bellContext){
          final app=AppScope.of(bellContext);
          final unread=app.rows('notifications').where((n)=>n['read']!=true).length;
          return IconButton(
            key:notificationKey,
            tooltip:unread==0?'Notifications':'$unread unread notifications',
            onPressed:()=>openPage(bellContext,'notifications'),
            icon:Badge(
              isLabelVisible:unread>0,
              backgroundColor:lavender,
              textColor:plum,
              label:Text(unread>99?'99+':'$unread'),
              child:const Icon(Icons.notifications_none_outlined),
            ),
          );
        }),
    ]);
class PageBody extends StatelessWidget {
  const PageBody({
    super.key,
    required this.title,
    required this.children,
    this.subtitle,
    this.homeHeader=false,
    this.eager=false,
    this.notificationKey,
    this.floatingActionButton,
    this.bottomAction,
    this.floatingPreferenceKey,
    this.actions=const [
    ],
    this.refresh
  });
  final String title;
  final bool homeHeader,eager;
  final Key? notificationKey;
  final Widget? floatingActionButton, bottomAction;
  final String? floatingPreferenceKey;
  final String? subtitle;
  final List<Widget> children,
  actions;
  final Future<void> Function()? refresh;
  @override Widget build(BuildContext context){
    final dark=Theme.of(context).brightness==Brightness.dark;
    final content=<Widget>[
      if(subtitle!=null)Padding(padding:const EdgeInsets.only(bottom:18),
      child:Text(tr(context,subtitle!),style:TextStyle(color:secondaryText(context),fontSize:14,height:1.45))),
      ...children
    ];
    const padding=EdgeInsets.fromLTRB(18,14,18,30);
    final Widget list=eager?SingleChildScrollView(padding:padding,physics:const AlwaysScrollableScrollPhysics(),child:Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:content)):
      ListView(padding:padding,physics:const AlwaysScrollableScrollPhysics(),children:content);
    final Widget page = refresh==null?list:RefreshIndicator(onRefresh:refresh!,child:list);
    return Scaffold(backgroundColor:dark?Theme.of(context).scaffoldBackgroundColor:workspaceBackground,appBar:workspaceAppBar(context,title,actions:actions,homeHeader:homeHeader,notificationKey:notificationKey),
    body:SafeArea(top:false,child:bottomAction!=null?Column(children:[Expanded(child:page),Padding(padding:const EdgeInsets.fromLTRB(18,8,18,12),child:SizedBox(width:double.infinity,child:bottomAction))]):floatingActionButton==null?page:FloatingAiOverlay(
      preferenceKey:floatingPreferenceKey??'floating_ai_position',
      button:floatingActionButton!,child:page,
    )));
  }
} class Surface extends StatelessWidget {
  const Surface({
    super.key,
    required this.child,
    this.padding=const EdgeInsets.all(15),
    this.onTap
  });
  final Widget child;
  final EdgeInsets padding;
  final VoidCallback? onTap;
  @override Widget build(BuildContext context)=>Card(margin:const EdgeInsets.only(bottom:10),
  child:InkWell(onTap:onTap,
  borderRadius:BorderRadius.circular(16),
  child:Padding(padding:padding,
  child:child)));
} class SectionTitle extends StatelessWidget {
  const SectionTitle(this.text,
  {
    super.key,
    this.action,
    this.label='View all'
  });
  final String text,
  label;
  final VoidCallback? action;
  @override Widget build(BuildContext context)=>Padding(padding:const EdgeInsets.only(top:16,
  bottom:10),
  child:Row(children:[
    Expanded(child:Text(tr(context,text),
    style:const TextStyle(fontSize:17,
    fontWeight:FontWeight.w700))),
    if(action!=null)TextButton(onPressed:action,
    child:Text(tr(context,label)))
  ]));
} class StatusPill extends StatelessWidget {
  const StatusPill(this.status,
  {
    super.key
  });
  final String status;
  @override Widget build(BuildContext context){
    final good=[
      'paid',
      'approved',
      'resolved',
      'restored',
      'normal',
      'closed',
      'completed',
      'active',
      'success'
    ].contains(status.toLowerCase());
    final red=[
      'rejected',
      'overdue',
      'submitted',
      'failed',
      'revoked',
      'expired'
    ].contains(status.toLowerCase());
    final dark=Theme.of(context).brightness==Brightness.dark;
    final color=dark?(good?const Color(0xFF82E0BE):red?const Color(0xFFFFB4BB):const Color(0xFFFFCB99)):(good?successGreen:red?const Color(0xFFB94D64):const Color(0xFFAE7148));
    return Container(padding:const EdgeInsets.symmetric(horizontal:9,
    vertical:5),
    decoration:BoxDecoration(color:color.withValues(alpha:.12),
    borderRadius:BorderRadius.circular(8)),
    child:Text(tr(context,status.replaceAll('_',
    ' ')),
    style:TextStyle(fontSize:12,
    fontWeight:FontWeight.w700,
    color:color)));
  }
} class HeroCard extends StatelessWidget {
  const HeroCard({
    super.key,
    required this.label,
    required this.value,
    this.detail='',
    this.child,
    this.trailing
  });
  final String label,
  value,
  detail;
  final Widget? child, trailing;
  @override Widget build(BuildContext context)=>Container(margin:const EdgeInsets.symmetric(vertical:12),
  width:double.infinity,
  padding:const EdgeInsets.all(23),
  decoration:BoxDecoration(borderRadius:BorderRadius.circular(18),
  gradient:const LinearGradient(colors:[
    plum,
    Color(0xFF58366C)
  ],
  begin:Alignment.topLeft,
  end:Alignment.bottomRight)),
  child:Column(crossAxisAlignment:CrossAxisAlignment.start,
  children:[
    Row(children:[Expanded(child:Text(tr(context,label),
    style:const TextStyle(color:Color(0xFFF2DDF4),
    fontSize:12))),if(trailing!=null)trailing!]),
    const SizedBox(height:10),
    Text(value,
    style:const TextStyle(fontSize:32,
    color:Colors.white,
    fontWeight:FontWeight.w900)),
    if(detail.isNotEmpty)Padding(padding:const EdgeInsets.only(top:8),
    child:Text(tr(context,detail),
    style:const TextStyle(color:Colors.white70,
    fontSize:12))),
    if(child!=null)...[
      const SizedBox(height:17),
      child!
    ]
  ]));
} class FeatureTile extends StatelessWidget {
  const FeatureTile({
    super.key,
    required this.title,
    required this.icon,
    required this.onTap,
    this.subtitle=''
  });
  final String title,
  subtitle;
  final IconData icon;
  final VoidCallback onTap;
  @override Widget build(BuildContext context)=>Surface(onTap:onTap,
  child:Row(children:[
    Container(padding:const EdgeInsets.all(10),
    decoration:BoxDecoration(color:lavender.withValues(alpha:.17),
    borderRadius:BorderRadius.circular(13)),
    child:Icon(icon,
    color:Theme.of(context).colorScheme.primary,
    size:22)),
    const SizedBox(width:11),
    Expanded(child:Column(crossAxisAlignment:CrossAxisAlignment.start,
    children:[
      Text(tr(context,title),
      style:const TextStyle(fontWeight:FontWeight.w800,
      fontSize:15)),
      if(subtitle.isNotEmpty)Text(tr(context,subtitle),
      style:TextStyle(fontSize:13,height:1.4,
      color:secondaryText(context)))
    ])),
    const Icon(Icons.chevron_right,
    size:19)
  ]));
} class EmptyState extends StatelessWidget {
  const EmptyState(this.message,
  {
    super.key,
    this.action
  });
  final String message;
  final Widget? action;
  @override Widget build(BuildContext context)=>Padding(padding:const EdgeInsets.symmetric(vertical:35),
  child:Column(children:[
    const Icon(Icons.inbox_outlined,
    color:lavender,
    size:38),
    const SizedBox(height:12),
    Text(tr(context,message),
    textAlign:TextAlign.center,
    style:TextStyle(color:secondaryText(context))),
    if(action!=null)...[
      const SizedBox(height:15),
      action!
    ]
  ]));
} 
Future<bool> ask(BuildContext context, String text) async {
  final result = await showDialog<bool>(
    context: context,
    builder: (dialogContext) => AlertDialog(
      title: Text(tr(dialogContext,'Please confirm'),),
      content: Text(tr(dialogContext,text)),
      actionsPadding: const EdgeInsets.fromLTRB(18, 4, 18, 18),
      actions: [
        Row(children: [
          Expanded(child: OutlinedButton(
            onPressed: () => Navigator.pop(dialogContext, false),
            child: Text(tr(dialogContext,'Cancel')))),
          const SizedBox(width: 12),
          Expanded(child: FilledButton(
            onPressed: () => Navigator.pop(dialogContext, true),
            child: Text(tr(dialogContext,'Confirm')))),
        ]),
      ],
    ),
  );
  return result ?? false;
}
void feedback(BuildContext context,
Object value){
  if(context.mounted)ScaffoldMessenger.of(context).showSnackBar(SnackBar(content:Text('$value'),
  behavior:SnackBarBehavior.floating));
} Future<bool> perform(BuildContext context,
Future<void> Function() fn,
{
  String? success
}) async {
  try{
    await fn();
    if(context.mounted&&success!=null)feedback(context,
    success);
    return true;
  }catch(e){
    if(context.mounted)feedback(context,
    e);
    return false;
  }
} Future<void> saveBytes(BuildContext context,
Uint8List bytes,
String name) async {
  try{
    if(!kIsWeb&&defaultTargetPlatform==TargetPlatform.android){
      final saved=await const MethodChannel('staysync/files').invokeMethod<String>('download',{'name':name,'bytes':bytes});
      if(context.mounted)feedback(context,saved==null?'Download failed':'Saved to Downloads: $saved');
      return;
    }
    final path=await FilePicker.platform.saveFile(dialogTitle:'Save $name',
    fileName:name,
    bytes:bytes);
    if(context.mounted)feedback(context,
    path==null?'Save cancelled':'File saved');
  }catch(e){
    if(context.mounted)feedback(context,
    e);
  }
} Future<void> showFile(BuildContext context,
String path,
String filename,
{
  bool image=false
}) async {
  final app=AppScope.of(context);
  try{
    final bytes=await app.api.download(path);
    if(!context.mounted)return;
    await showDialog<void>(
      context: context,
      builder: (dialogContext) => Dialog(
        insetPadding: const EdgeInsets.symmetric(horizontal: 20, vertical: 26),
        child: Padding(
          padding: const EdgeInsets.all(18),
          child: ConstrainedBox(
            constraints: BoxConstraints(maxHeight: MediaQuery.sizeOf(dialogContext).height * .76),
            child: Column(mainAxisSize: MainAxisSize.min, children: [
              Row(children: [
                const Icon(Icons.attachment_outlined, color: lavender),
                const SizedBox(width: 9),
                const Expanded(child: Text('Attachment',
                  style: TextStyle(fontWeight: FontWeight.w800, fontSize: 17))),
                IconButton(tooltip: 'Close', onPressed: () => Navigator.pop(dialogContext),
                  icon: const Icon(Icons.close)),
              ]),
              const SizedBox(height: 12),
              if (image) Flexible(child: ClipRRect(
                borderRadius: BorderRadius.circular(12),
                child: InteractiveViewer(child: Image.memory(bytes, fit: BoxFit.contain)),
              )) else const Flexible(child: Center(child: Icon(Icons.description_outlined, size: 65))),
              const SizedBox(height: 16),
              SizedBox(width: double.infinity, child: FilledButton.icon(
                onPressed: () => saveBytes(context, bytes, filename),
                icon: const Icon(Icons.download_outlined),
                label: const Text('Save file'),
              )),
            ]),
          ),
        ),
      ),
    );
  }catch(e){
    if(context.mounted)feedback(context,
    e);
  }
} Future<void> copyValue(BuildContext context,
String value) async {
  await Clipboard.setData(ClipboardData(text:value));
  if(context.mounted)feedback(context,
  'Copied');
}

/// Consistent introduction for task-oriented support screens. No network state.
class WorkspaceIntro extends StatelessWidget {
  const WorkspaceIntro({super.key, required this.icon, required this.title,
    required this.description, this.child});
  final IconData icon;
  final String title, description;
  final Widget? child;
  @override
  Widget build(BuildContext context) {
    final theme=Theme.of(context);
    final colors=theme.colorScheme;
    return Surface(child:Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[
      Row(crossAxisAlignment:CrossAxisAlignment.start,children:[
        Container(width:46,height:46,decoration:BoxDecoration(color:colors.primary.withValues(alpha:.10),borderRadius:BorderRadius.circular(12)),child:Icon(icon,color:colors.primary,size:24)),
        const SizedBox(width:12),
        Expanded(child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
          Text(title,style:theme.textTheme.titleLarge),const SizedBox(height:5),
          Text(description,style:theme.textTheme.bodyMedium?.copyWith(color:secondaryText(context)))
        ])),
      ]),
      if(child!=null)...[const SizedBox(height:18),child!]
    ]));
  }
}

/// A compact, accessible filter which does not wrap across the screen.
class CompactFilter<T> extends StatelessWidget {
  const CompactFilter({super.key,required this.value,required this.options,required this.onChanged,this.label='Filter',this.labelFor});
  final T value; final List<T> options; final ValueChanged<T> onChanged; final String label; final String Function(T)? labelFor;
  @override Widget build(BuildContext context)=>DropdownButtonFormField<T>(
    key:ValueKey('$label-$value'),initialValue:value,isExpanded:true,
    decoration:InputDecoration(labelText:label,prefixIcon:const Icon(Icons.filter_list_rounded),isDense:true),
    items:options.map((v)=>DropdownMenuItem<T>(value:v,child:Text(labelFor?.call(v)??v.toString(),overflow:TextOverflow.ellipsis))).toList(),
    onChanged:(v){if(v!=null)onChanged(v);});
}
