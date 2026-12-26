import 'property_defaults.dart';
import '../../core/email_validation.dart';
import '../auth/phone_verification.dart';
import 'package:flutter/material.dart';
import '../../app/controller.dart';
import '../../core/design.dart';
import '../../core/api_client.dart';
class FieldSpec {
  const FieldSpec(this.key,
  this.label,
  {
    this.options,
    this.number=false,
    this.secret=false,
    this.required=true,
    this.defaultValue='',
    this.lines=1
  });
  final String key,
  label,
  defaultValue;
  final List<String>? options;
  final bool number,
  secret,
  required;
  final int lines;
} List<FieldSpec> fieldsFor(String kind,
{
  bool editing=false
})=>switch(kind){
  'property'=>const [
    FieldSpec('name',
    'Property name'),
    FieldSpec('city',
    'City'),
    FieldSpec('address',
    'Address',
    lines:2),
    FieldSpec('floor_count','Floors above ground (0–100)',number:true),
    FieldSpec('upi',
    'UPI ID',
    required:false)
  ],
  'room'=>const [
    FieldSpec('name',
    'Room number'),
    FieldSpec('floor',
    'Floor',
    defaultValue:'Ground'),
    FieldSpec('beds',
    'Bed capacity',
    number:true,
    defaultValue:'2')
  ],
  'resident'||'staff'=>[
    const FieldSpec('name',
    'Full name'),
    const FieldSpec('email',
    'Email'),
    FieldSpec('phone',
    'Phone',
    required:kind=='staff'&&!editing),
    if(!editing)const FieldSpec('password',
    'Initial password',
    secret:true),
    if(kind=='resident')...const [
      FieldSpec('monthly_rent','Monthly rent (₹)',number:true,defaultValue:'0'),
      FieldSpec('rent_due_day','Monthly rent due day (1–31)',number:true,defaultValue:'1'),
      FieldSpec('room',
      'Room number',
      required:false),
      FieldSpec('bed',
      'Bed number',
      number:true,
      defaultValue:'0')
    ]else const FieldSpec('job',
    'Job / assignment')
  ],
  'expense'=>const [
    FieldSpec('description',
    'Description'),
    FieldSpec('category',
    'Category',
    options:[
      'Utilities',
      'Operations',
      'Food',
      'Maintenance',
      'General'
    ]),
    FieldSpec('amount',
    'Amount (₹)',
    number:true),
    FieldSpec('period',
    'Period YYYY-MM')
  ],
  'booking'=>const [
    FieldSpec('name',
    'Enquirer name'),
    FieldSpec('phone',
    'Phone'),
    FieldSpec('room',
    'Preferred room',
    required:false),
    FieldSpec('status',
    'Status',
    options:[
      'Enquiry',
      'Contacted',
      'Closed',
      'Cancelled'
    ])
  ],
  'facility'=>const [
    FieldSpec('title',
    'Title'),
    FieldSpec('details',
    'Details and timing',
    lines:4),
    FieldSpec('category',
    'Facility',
    options:[
      'water',
      'power',
      'wifi',
      'maintenance',
      'other'
    ]),
    FieldSpec('status',
    'Status',
    options:[
      'scheduled',
      'outage',
      'maintenance',
      'restored',
      'normal'
    ])
  ],
  'notice'=>const [
    FieldSpec('title',
    'Title'),
    FieldSpec('body',
    'Announcement',
    lines:5),
    FieldSpec('category',
    'Priority',
    options:[
      'general',
      'important'
    ]),
    FieldSpec('status',
    'Status',
    options:[
      'active',
      'archived'
    ])
  ],
  'meal'=>const [
    FieldSpec('day',
    'Day',
    options:[
      'Monday',
      'Tuesday',
      'Wednesday',
      'Thursday',
      'Friday',
      'Saturday',
      'Sunday'
    ]),
    FieldSpec('breakfast',
    'Breakfast'),
    FieldSpec('lunch',
    'Lunch'),
    FieldSpec('dinner',
    'Dinner')
  ],
  _=>[
  ]
};
class EntityForm extends StatefulWidget {
  const EntityForm({
    super.key,
    required this.kind,
    this.id,
    this.initial=const {
    }
  });
  final String kind;
  final int? id;
  final Map<String,
  dynamic> initial;
  @override State<EntityForm> createState()=>_EntityFormState();
} class _EntityFormState extends State<EntityForm>{
  final form=GlobalKey<FormState>();
  late List<FieldSpec> fields;
  final controls=<String,
  TextEditingController>{
  };
  final rentStart=TextEditingController();
  bool autoMonthlyRent=false;
  bool busy=false;
  String? error;
  int property=0;
  @override void initState(){
    super.initState();
    if(widget.kind=='resident'){
      rentStart.text=widget.initial['rent_start_date']?.toString()??'';
      autoMonthlyRent=widget.initial['auto_monthly_rent']==true;
    }
    fields=fieldsFor(widget.kind,
    editing:widget.id!=null);
    for(final f in fields){
      controls[
        f.key
      ]=TextEditingController(text:'${widget.initial[f.key]??f.defaultValue}');
      if(f.options!=null&&!f.options!.contains(controls[
        f.key
      ]!.text))controls[
        f.key
      ]!.text=f.options!.first;
    }property=(widget.initial['property_id'] as num?)?.toInt()??(widget.kind=='resident'&&widget.id!=null?0:-1);
  } @override void didChangeDependencies(){
    super.didChangeDependencies();
    final app=AppScope.of(context);
    final selected=app.propertyId;
    if(widget.id==null&&property==-1&&const {'room','resident'}.contains(widget.kind)){
      property=firstCreationProperty(app.rows('properties'))??-1;
    }else if(property==-1&&selected!=null&&['room','resident','staff','expense','facility','notice','meal','booking'].contains(widget.kind)){
      property=selected;
    }
    if(widget.kind=='expense'&&controls[
      'period'
    ]!.text.isEmpty)controls[
      'period'
    ]!.text=AppScope.of(context).period;
  } @override void dispose(){
    rentStart.dispose();
    for(final c in controls.values)c.dispose();
    super.dispose();
  } Future<void> save()async{
    if(busy||!form.currentState!.validate())return;
    if(widget.id==null&&const {'room','resident'}.contains(widget.kind)&&!activeCreationProperties(AppScope.of(context).rows('properties')).any((p)=>p['id']==property)){
      setState(()=>error='Select an active PG property before saving.');
      return;
    }
    if(widget.kind=='resident'&&autoMonthlyRent){
      if(rentStart.text.isEmpty){
        setState(()=>error='Select the rent start date.');
        return;
      }
      final rent=num.tryParse(controls['monthly_rent']!.text);
      if(rent==null||!rent.isFinite||rent<=0){
        setState(()=>error='Enter a positive monthly rent.');
        return;
      }
    }
    if(['room','resident','staff','expense','facility','notice','meal','booking'].contains(widget.kind)&&property<0){
      setState(()=>error='Select the PG property before saving.');
      return;
    }
    setState((){
      busy=true;
      error=null;
    });
    final app=AppScope.of(context);
    final payload=<String,
    dynamic>{
      for(final f in fields)f.key:f.number?num.parse(controls[
        f.key
      ]!.text.trim()):controls[
        f.key
      ]!.text.trim()
    };
    if(widget.kind=='resident'){
      payload['rent_start_date']=rentStart.text.trim();
      payload['auto_monthly_rent']=autoMonthlyRent;
    }
    if([
      'room',
      'resident',
      'staff',
      'expense',
      'booking',
      'facility',
      'notice',
      'meal'
    ].contains(widget.kind))payload[
      'property_id'
    ]=property;
    if(widget.kind=='notice')payload[
      'important'
    ]=payload[
      'category'
    ]=='important';
    try{
      await app.save(widget.kind,
      payload,
      id:widget.id);
      if(mounted){
        feedback(context,
        'Saved');
        Navigator.pop(context);
      }
    }catch(e){
      if(mounted)setState(()=>error=e is ApiException
          ? e.message
          : 'Unable to save changes. Please try again.');
    }finally{
      if(mounted)setState(()=>busy=false);
    }
  }

  Widget _residentAllocation(AppController app) {
    final currentRoom = controls['room']!.text;
    final currentBed = int.tryParse(controls['bed']!.text) ?? 0;
    final rooms = <String, List<int>>{};
    for (final room in app.rows('rooms')) {
      if ((room['property_id'] ?? 0) != property) continue;
      final name = '${room['name']}';
      final capacity = (room['beds'] as num?)?.toInt() ?? 0;
      final used = app.rows('residents').where((other) =>
        other['id'] != widget.id && (other['property_id'] ?? 0) == property && other['room'] == name).toList();
      final occupied = used.map((other) => other['bed']).toSet();
      final available = [
        if (used.length < capacity)
          for (var bed = 1; bed <= capacity; bed++)
            if (!occupied.contains(bed)) bed,
      ];
      if (available.isNotEmpty) rooms[name] = available;
    }
    if (currentRoom.isNotEmpty && (currentBed > 0 || currentRoom == widget.initial['room'])) {
      final beds = rooms.putIfAbsent(currentRoom, () => []);
      if (!beds.contains(currentBed)) beds.add(currentBed);
    }
    final selected = rooms.containsKey(currentRoom) ? currentRoom : '';
    final beds = rooms[selected] ?? const <int>[];
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      DropdownButtonFormField<String>(
        key: ValueKey('room-$property'),
        initialValue: selected,
        isExpanded: true,
        decoration: const InputDecoration(labelText: 'Room'),
        items: [
          const DropdownMenuItem(value: '', child: Text('Unassigned')),
          for (final entry in rooms.entries)
            DropdownMenuItem(value: entry.key, child: Text(entry.key, overflow: TextOverflow.ellipsis)),
        ],
        onChanged: busy ? null : (room) => setState(() {
          controls['room']!.text = room ?? '';
          controls['bed']!.text = '0';
        }),
      ),
      if (rooms.isEmpty)
        const Padding(padding: EdgeInsets.only(top: 8), child: Text('No rooms with available beds in this PG.')),
      if (selected.isNotEmpty) ...[
        const SizedBox(height: 14),
        DropdownButtonFormField<int>(
          key: ValueKey('bed-$property-$selected'),
          initialValue: beds.contains(currentBed) ? currentBed : null,
          decoration: const InputDecoration(labelText: 'Bed number *'),
          items: beds.map((bed) => DropdownMenuItem(value: bed, child: Text('Bed $bed'))).toList(),
          onChanged: busy ? null : (bed) => setState(() => controls['bed']!.text = '${bed ?? 0}'),
          validator: (bed) {
            final legacy = currentBed == 0 && widget.id != null &&
                selected == widget.initial['room'] &&
                property == (widget.initial['property_id'] ?? 0) &&
                (widget.initial['bed'] ?? 0) == 0;
            return bed == null && !legacy ? 'Choose an available bed.' : null;
          },
        ),
      ],
      const SizedBox(height: 16),
    ]);
  }

  Widget _floorField(AppController app){
    final pg=app.find('properties',property);final count=(pg?['floor_count'] as num?)?.toInt();
    final selected=controls['floor']!.text;
    final legacy=widget.id!=null&&property==(widget.initial['property_id']??0)&&selected==widget.initial['floor'];
    final configured=pg?['floors'] as List?;
    final options=<String>[if(configured!=null)...configured.map((f)=>'$f') else if(count!=null)...['Ground',for(var i=1;i<=count;i++)'Floor $i']];
    if(legacy&&selected.isNotEmpty&&!options.contains(selected))options.add(selected);
    return Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
      DropdownButtonFormField<String>(key:ValueKey('floor-$property-$count-${options.join(',')}'),initialValue:options.contains(selected)?selected:null,isExpanded:true,
        decoration:const InputDecoration(labelText:'Floor *'),items:options.map((v)=>DropdownMenuItem(value:v,child:Text(v))).toList(),
        onChanged:busy||options.isEmpty?null:(v)=>setState(()=>controls['floor']!.text=v??''),
        validator:(v)=>v==null?'Set the property floor count and select a floor.':null),
      if(count==null)const Padding(padding:EdgeInsets.only(top:8),child:Text('Set floors above ground in the property details before adding rooms.')),
    ]);
  }

  @override Widget build(BuildContext context){
    final app=AppScope.of(context);
    final creatingAllocation=widget.id==null&&const {'room','resident'}.contains(widget.kind);
    final properties=creatingAllocation?activeCreationProperties(app.rows('properties')):app.rows('properties').where((p)=>p['archived']!=true).toList();
    return PageBody(title:'${widget.id==null?'Add':'Edit'} ${widget.kind}',
    subtitle:'Fields marked * are required.',
    children:[
      Surface(child:Form(key:form,
      child:Column(children:[
        if([
          'room',
          'resident',
          'staff',
          'expense',
          'booking',
          'facility',
          'notice',
          'meal'
        ].contains(widget.kind))... [
          if(creatingAllocation&&properties.length==1&&properties.first['id']==property)
            ListTile(contentPadding:EdgeInsets.zero,leading:const Icon(Icons.apartment_outlined),title:Text('${properties.first['name']}'),subtitle:const Text('PG property'))
          else DropdownButtonFormField<int>(key:ValueKey('entity-property-$property'),isExpanded:true,
          initialValue:properties.any((p)=>p['id']==property)?property:null,
          decoration:InputDecoration(labelText:widget.kind=='facility'?'Outage affecting PG *':widget.kind=='notice'?'Publish announcement for PG *':widget.kind=='expense'?'Record expense for PG *':widget.kind=='meal'?'Publish meal menu for PG *':widget.kind=='booking'?'Enquiry for PG *':'Property'),
          hint:const Text('Choose the correct PG'),
          items:properties.map((p)=>DropdownMenuItem(value:p['id'] as int,
          child:Text('${p['name']}',overflow:TextOverflow.ellipsis))).toList(),
          onChanged:busy?null:(v)=>setState((){
            if(widget.kind=='resident' && property!=v){
              controls['room']!.clear();
              controls['bed']!.text='0';
            }
            if(widget.kind=='room'&&property!=v)controls['floor']!.text='Ground';
            property=v??-1;
          })),
          const SizedBox(height:16)
        ],
        for(final f in fields.where((f)=>widget.kind!='resident'||!{'room','bed'}.contains(f.key)))Padding(padding:const EdgeInsets.only(bottom:16),
        child:widget.kind=='room'&&f.key=='floor'? _floorField(app):f.options!=null?DropdownButtonFormField<String>(isExpanded:true,
        initialValue:controls[
          f.key
        ]!.text,
        decoration:InputDecoration(labelText:f.label),
        items:f.options!.map((v)=>DropdownMenuItem(value:v,
        child:Text(v))).toList(),
        onChanged:(v)=>controls[
          f.key
        ]!.text=v??''):TextFormField(controller:controls[
          f.key
        ],
        obscureText:f.secret,
        maxLines:f.secret?1:f.lines,
        keyboardType:f.number?const TextInputType.numberWithOptions(decimal:true):f.key=='email'?TextInputType.emailAddress:TextInputType.text,
        decoration:InputDecoration(labelText:'${f.label}${f.required?' *':''}'),
        validator:(v){
          final value=v?.trim()??'';
          if(f.required&&value.isEmpty)return '${f.label} is required.';
          if((widget.kind=='facility'||widget.kind=='notice')&&
              (f.key=='title'||f.key=='details'||f.key=='body')&&
              value.isNotEmpty&&value.length<3){
            return 'Enter at least 3 characters for ${f.label.toLowerCase()}.';
          }
          if(f.number&&num.tryParse(value)?.isFinite!=true)return 'Enter a number';
          if(f.key=='rent_due_day' && (int.tryParse(value)==null || int.parse(value)<1 || int.parse(value)>31))return 'Choose a day from 1 to 31';
          if(f.key=='monthly_rent'&&(num.tryParse(value)??-1)<0)return 'Monthly rent cannot be negative';
          if(f.key=='floor_count'&&(int.tryParse(value)==null||int.parse(value)<0||int.parse(value)>100))return 'Use a whole number from 0–100';
          if(f.key=='beds'&&((int.tryParse(value)??0)<1||(int.tryParse(value)??0)>100))return 'Use a whole number from 1–100';
          if(f.secret&&value.length<8)return 'Use at least 8 characters';
          if(f.key=='email')return emailError(value);
          if(f.key=='phone'&&widget.kind=='staff'&&widget.id==null)return mobileError(context,value);
          return null;
        })),
        if(widget.kind=='resident')...[
          const SizedBox(height:12),
          TextFormField(
            controller:rentStart,
            readOnly:true,
            decoration:const InputDecoration(
              labelText:'Rent start date',
              suffixIcon:Icon(Icons.calendar_today_outlined),
            ),
            onTap:busy?null:() async {
              final first=DateTime(2000);
              final last=DateTime(2100);
              final stored=DateTime.tryParse(rentStart.text)??DateTime.now();
              final initial=stored.isBefore(first)?first:stored.isAfter(last)?last:stored;
              final selected=await showDatePicker(
                context:context,
                initialDate:initial,
                firstDate:first,
                lastDate:last,
              );
              if(selected!=null&&mounted){
                setState(()=>rentStart.text=selected.toIso8601String().substring(0,10));
              }
            },
            validator:(value){
              if(autoMonthlyRent&&(value??'').isEmpty){
                return 'Select the rent start date';
              }
              return null;
            },
          ),
          SwitchListTile(
            contentPadding:EdgeInsets.zero,
            secondary:const Icon(Icons.autorenew),
            title:const Text('Automatic monthly billing'),
            subtitle:const Text('Generate monthly rent invoices automatically'),
            value:autoMonthlyRent,
            onChanged:busy?null:(value)=>setState(()=>autoMonthlyRent=value),
          ),
          const SizedBox(height:12),
        ],
        if(widget.kind=='resident') _residentAllocation(app),
        if(error!=null)Padding(padding:const EdgeInsets.only(bottom:15),
        child:Semantics(liveRegion:true,
        child:Text(error!,
        style:const TextStyle(color:Colors.red,
        fontSize:14,height:1.4)))),
        FilledButton(onPressed:busy?null:save,
        child:Text(busy?'Saving…':'Save changes'))
      ])))
    ]);
  }
}
