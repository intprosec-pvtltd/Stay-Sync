import 'dart:async';
import 'package:flutter/material.dart';
import '../../app/controller.dart';
import '../../core/design.dart';
import '../../core/app_theme.dart' show secondaryText;

/// Property-scoped food headcounts, independent from ordinary community chat.
class MealPollsPage extends StatefulWidget {
  const MealPollsPage({super.key,this.pollId});
  final int? pollId;
  @override State<MealPollsPage> createState()=>_MealPollsPageState();
}
class _MealPollsPageState extends State<MealPollsPage> {
  static const meals=['breakfast','lunch','dinner'];
  DateTime day=DateTime.now().toUtc().add(const Duration(hours:5,minutes:30));
  int? propertyId;
  List<Map<String,dynamic>> polls=[];
  String? error;
  bool busy=false,loading=true,initialized=false;
  int revision=0;
  Timer? timer;
  bool get owner=>AppScope.read(context).profile['role']=='owner';
  String get date=>day.toIso8601String().substring(0,10);
  DateTime get indiaToday{final now=DateTime.now().toUtc().add(const Duration(hours:5,minutes:30));return DateTime(now.year,now.month,now.day);}
  DateTime get earliest=>indiaToday.subtract(const Duration(days:365));
  DateTime get latestDay=>indiaToday.add(const Duration(days:30));
  String label(String meal)=>meal[0].toUpperCase()+meal.substring(1);
  List<Map<String,dynamic>> properties(AppController app)=>app.rows('properties').where((p)=>p['archived']!=true).toList();
  @override void didChangeDependencies(){
    super.didChangeDependencies();
    if(initialized)return;
    initialized=true;
    final app=AppScope.of(context);
    if(owner){
      final available=properties(app);
      propertyId=available.any((p)=>p['id']==app.propertyId)?app.propertyId:(available.isEmpty?null:available.first['id'] as int);
    }
    WidgetsBinding.instance.addPostFrameCallback((_) {if(mounted)initialLoad();});
    timer=Timer.periodic(const Duration(seconds:15),(_){if(mounted&&!busy&&!loading&&ModalRoute.of(context)?.isCurrent==true)load(silent:true);});
  }
  @override void dispose(){timer?.cancel();super.dispose();}
  Future<void> initialLoad() async {
    final id=widget.pollId;
    if(id!=null){
      try{
        final result=await AppScope.read(context).api.request('/v3/meal-polls/$id');
        if(!mounted)return;
        setState((){day=DateTime.parse('${result['day']}');if(owner)propertyId=result['property_id'] as int;});
      }catch(e){if(mounted)feedback(context,'$e');}
    }
    if(mounted)await load();
  }
  Future<void> load({bool silent=false}) async {
    if(!mounted)return;
    final sequence=++revision;
    if(owner&&propertyId==null){setState((){loading=false;polls=[];});return;}
    if(!silent)setState(()=>loading=true);
    try{
      final response=await AppScope.read(context).api.request('/v3/meal-polls?day=$date${owner?'&property_id=$propertyId':''}');
      if(!mounted||sequence!=revision)return;
      setState((){polls=(response['polls'] as List).map((p)=>Map<String,dynamic>.from(p as Map)).toList();error=null;});
    }catch(e){if(mounted&&sequence==revision)setState(()=>error='$e');}
    finally{if(mounted&&sequence==revision)setState(()=>loading=false);}
  }
  Future<void> changeDate(DateTime selected) async {
    setState((){day=selected;polls=[];error=null;});
    await load();
  }
  Future<void> selectDate() async {
    final today=DateTime.now().toUtc().add(const Duration(hours:5,minutes:30));
    final picked=await showDatePicker(context:context,initialDate:DateTime(day.year,day.month,day.day),
      firstDate:DateTime(today.year,today.month,today.day).subtract(const Duration(days:365)),
      lastDate:DateTime(today.year,today.month,today.day).add(const Duration(days:30)));
    if(picked!=null&&mounted)await changeDate(picked);
  }
  Future<void> mutate(String path,{String method='POST',Map<String,dynamic>? body}) async {
    if(busy||!mounted)return;
    setState(()=>busy=true);
    ++revision;
    try{
      await AppScope.read(context).api.request(path,method:method,body:body);
      if(mounted)await load();
    }catch(e){if(mounted){feedback(context,'$e');await load();}}
    finally{if(mounted)setState(()=>busy=false);}
  }
  Future<void> create(String meal) async {
    final pid=propertyId;
    if(pid==null)return;
    final initial=TimeOfDay(hour:meal=='breakfast'?7:meal=='lunch'?11:17,minute:0);
    final cutoff=await showTimePicker(context:context,initialTime:initial,helpText:'Voting deadline (India time)');
    if(cutoff==null||!mounted||pid!=propertyId)return;
    final hour=cutoff.hour.toString().padLeft(2,'0'),minute=cutoff.minute.toString().padLeft(2,'0');
    await mutate('/v3/meal-polls',body:{'property_id':pid,'day':date,'meal':meal,'closes_at':'$hour:$minute'});
  }
  Widget pollCard(String meal){
    final matches=polls.where((p)=>p['meal']==meal);
    final poll=matches.isEmpty?null:matches.first;
    final closed=poll?['closed']==true;
    final id=poll?['id'];
    final deadline=DateTime.tryParse('${poll?['closes_at']??''}');
    final cutoff=deadline==null?'':indiaTime(deadline);
    final theme=Theme.of(context);
    final color=meal=='breakfast'?const Color(0xffad650b):meal=='lunch'?const Color(0xff16805a):const Color(0xff6255ab);
    final icon=meal=='breakfast'?Icons.free_breakfast_rounded:meal=='lunch'?Icons.lunch_dining_rounded:Icons.dinner_dining_rounded;
    final eligible=(poll?['eligible'] as num?)?.toInt()??0;
    final yes=(poll?['yes'] as num?)?.toInt()??0;
    final no=(poll?['no'] as num?)?.toInt()??0;
    final pending=(poll?['not_responded'] as num?)?.toInt()??0;
    final vote=poll?['my_vote'];
    Widget count(IconData icon,String title,int value,Color tint)=>Expanded(child:Column(children:[
      Icon(icon,color:tint,size:21),const SizedBox(height:5),
      Text('$value',style:theme.textTheme.titleLarge?.copyWith(fontWeight:FontWeight.w800)),
      Text(title,style:theme.textTheme.labelSmall,textAlign:TextAlign.center),
    ]));
    return Surface(padding:const EdgeInsets.all(16),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
      Row(children:[
        Container(width:50,height:50,decoration:BoxDecoration(color:color.withValues(alpha:.13),borderRadius:BorderRadius.circular(16)),child:Icon(icon,color:color,size:28)),
        const SizedBox(width:12),Expanded(child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
          Text(label(meal),style:theme.textTheme.titleLarge?.copyWith(fontWeight:FontWeight.w800)),
          if(poll!=null&&cutoff.isNotEmpty)Row(children:[Icon(Icons.schedule,size:15,color:secondaryText(context)),const SizedBox(width:4),Flexible(child:Text('$cutoff IST',style:theme.textTheme.labelMedium))]),
        ])),
        if(poll!=null)StatusPill(closed?'Closed':'Open'),
      ]),
      if(poll==null)...[
        const SizedBox(height:14),
        if(owner)SizedBox(width:double.infinity,child:FilledButton.tonalIcon(onPressed:busy||loading||propertyId==null?null:()=>create(meal),icon:const Icon(Icons.add),label:const Text('Create poll')))
        else Text('Not published',style:theme.textTheme.bodySmall),
      ]else...[
        const SizedBox(height:16),
        if(owner)...[
          Row(children:[count(Icons.check_circle_outline,'Having',yes,const Color(0xff16805a)),count(Icons.cancel_outlined,'Skipping',no,theme.colorScheme.error),count(Icons.hourglass_empty,'Pending',pending,secondaryText(context))]),
          const SizedBox(height:12),
          if(eligible>0)ClipRRect(borderRadius:BorderRadius.circular(6),child:SizedBox(height:8,child:Row(children:[
            if(yes>0)Expanded(flex:yes,child:Container(color:const Color(0xff16805a))),
            if(no>0)Expanded(flex:no,child:Container(color:theme.colorScheme.error)),
            if(pending>0)Expanded(flex:pending,child:Container(color:theme.colorScheme.outlineVariant)),
          ]))),
          const SizedBox(height:10),Row(children:[Expanded(child:Text('Prepare $yes meals',style:theme.textTheme.titleSmall?.copyWith(fontWeight:FontWeight.w800))),if(!closed)TextButton.icon(onPressed:busy||loading?null:()async{if(await ask(context,'Close voting for this meal?')&&mounted)await mutate('/v3/meal-polls/$id/close');},icon:const Icon(Icons.lock_outline,size:17),label:const Text('Close'))]),
          Text('$eligible residents',style:theme.textTheme.labelSmall),
        ]else...[
          Wrap(spacing:8,runSpacing:8,children:[
            for(final value in [true,false])ChoiceChip(
              avatar:Icon(value?Icons.check_circle_outline:Icons.cancel_outlined,size:18),
              label:Text(value?'Having':'Skipping'),selected:vote==value,
              onSelected:busy||loading||closed?null:(_)=>mutate('/v3/meal-polls/$id/vote',method:'PUT',body:{'attending':value}),
            ),
          ]),
          const SizedBox(height:10),
          Wrap(spacing:14,runSpacing:4,children:[Text('Having · $yes',style:theme.textTheme.labelMedium),Text('Skipping · $no',style:theme.textTheme.labelMedium),Text('Pending · $pending',style:theme.textTheme.labelMedium)]),
          const SizedBox(height:6),
          Row(children:[Icon(vote==null?Icons.info_outline:Icons.check_circle_outline,size:16,color:secondaryText(context)),const SizedBox(width:6),Expanded(child:Text(vote==null?(closed?'No response recorded':'Choose your response'):(closed?'Response saved':'Response saved · edit before deadline'),style:theme.textTheme.labelSmall))]),
        ],
      ],
    ]));
  }
  @override Widget build(BuildContext context){
    final app=AppScope.of(context);
    final props=properties(app);
    final selected=props.any((p)=>p['id']==propertyId)?propertyId:null;
    return PageBody(title:'Food polls',refresh:()=>load(),children:[
      if(owner)Surface(child:DropdownButtonFormField<int>(
        key:ValueKey(selected),initialValue:selected,isExpanded:true,decoration:const InputDecoration(labelText:'PG property'),
        items:[for(final p in props)DropdownMenuItem<int>(value:p['id'] as int,child:Text('${p['name']}',overflow:TextOverflow.ellipsis))],
        onChanged:busy||loading?null:(v){setState((){propertyId=v;polls=[];error=null;});load();})),
      Surface(padding:const EdgeInsets.symmetric(horizontal:8,vertical:4),child:Row(children:[IconButton(tooltip:'Previous day',onPressed:busy||loading||!DateTime(day.year,day.month,day.day).isAfter(earliest)?null:()=>changeDate(day.subtract(const Duration(days:1))),icon:const Icon(Icons.chevron_left)),Expanded(child:TextButton.icon(onPressed:busy||loading?null:selectDate,icon:const Icon(Icons.calendar_today_outlined),label:Text(date))),IconButton(tooltip:'Next day',onPressed:busy||loading||!DateTime(day.year,day.month,day.day).isBefore(latestDay)?null:()=>changeDate(day.add(const Duration(days:1))),icon:const Icon(Icons.chevron_right))])),
      if(error!=null)Surface(child:Text(error!,style:TextStyle(color:Theme.of(context).colorScheme.error))),
      if(loading||busy)const LinearProgressIndicator(),
      if(owner&&selected==null)const EmptyState('Select an active PG to manage food polls.')
      else for(final meal in meals)pollCard(meal),
    ]);
  }
}
