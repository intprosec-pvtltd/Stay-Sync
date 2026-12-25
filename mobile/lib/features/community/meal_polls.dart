import 'dart:async';
import 'package:flutter/material.dart';
import '../../app/controller.dart';
import '../../core/design.dart';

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
    final isClosed=poll?['closed']==true;
    final id=poll?['id'];
    final cutoff=poll==null?'':('${poll['closes_at']}').substring(11,16);
    return Surface(child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
      Row(children:[Icon(meal=='breakfast'?Icons.free_breakfast_outlined:meal=='lunch'?Icons.lunch_dining_outlined:Icons.dinner_dining_outlined),
        const SizedBox(width:10),Expanded(child:Text(label(meal),style:Theme.of(context).textTheme.titleLarge)),
        if(poll!=null)StatusPill(isClosed?'Closed':'Open')]),
      const SizedBox(height:12),
      if(poll==null)...[
        const Text('No poll published for this meal.'),
        if(owner)TextButton.icon(onPressed:busy||loading||propertyId==null?null:()=>create(meal),icon:const Icon(Icons.add),label:const Text('Create poll')),
      ]else...[
        if(!owner) const Text('Are you joining?'),
        const SizedBox(height:8),
        Text('Voting closes at $cutoff IST',style:Theme.of(context).textTheme.bodySmall),
        const SizedBox(height:12),
        Text('Having · ${poll['yes']}'),const SizedBox(height:4),
        LinearProgressIndicator(value:(poll['eligible'] as num)>0?(poll['yes'] as num)/(poll['eligible'] as num):0),
        const SizedBox(height:10),
        Text('Skipping · ${poll['no']}'),const SizedBox(height:4),
        LinearProgressIndicator(value:(poll['eligible'] as num)>0?(poll['no'] as num)/(poll['eligible'] as num):0),
        const SizedBox(height:14),
        Text('${poll['not_responded']} not responded · ${poll['eligible']} residents'),
        if(owner)...[
          const SizedBox(height:10),
          Text('Prepare for ${poll['yes']} confirmed',style:const TextStyle(fontWeight:FontWeight.bold)),
          if(!isClosed)OutlinedButton(onPressed:busy||loading?null:()async{
            if(await ask(context,'Close voting for this meal?')&&mounted)await mutate('/v3/meal-polls/$id/close');
          },child:const Text('Close poll')),
        ]else...[
          const SizedBox(height:12),
          Wrap(spacing:8,runSpacing:8,children:[
            for(final value in [true,false])ChoiceChip(avatar:Icon(value?Icons.check_circle_outline:Icons.cancel_outlined),label:Text(value?'Having':'Skipping'),selected:poll['my_vote']==value,
              onSelected:busy||loading||isClosed?null:(_)=>mutate('/v3/meal-polls/$id/vote',method:'PUT',body:{'attending':value})),
          ]),
          if(!isClosed)const Text('You can change your response before voting closes.'),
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
      Surface(child:ListTile(contentPadding:EdgeInsets.zero,leading:const Icon(Icons.calendar_today_outlined),title:Text(date),
        trailing:const Icon(Icons.chevron_right),onTap:busy||loading?null:selectDate)),
      if(error!=null)Surface(child:Text(error!,style:TextStyle(color:Theme.of(context).colorScheme.error))),
      if(loading||busy)const LinearProgressIndicator(),
      if(owner&&selected==null)const EmptyState('Select an active PG to manage food polls.')
      else for(final meal in meals)pollCard(meal),
    ]);
  }
}
