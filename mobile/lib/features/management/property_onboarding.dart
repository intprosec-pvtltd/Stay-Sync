import 'package:flutter/material.dart';
import '../../app/controller.dart';
import '../../core/api_client.dart';

bool needsPropertyOnboarding(AppController app){
  if(app.profile['role']!='owner'||'${app.profile['verified_login_phone']??''}'.isEmpty)return false;
  final p=app.find('properties',0);if(p==null)return false;
  return p['floor_count']==null||'${p['city']??''}'.trim().length<2||'${p['address']??''}'.trim().length<5;
}
class PropertyOnboardingPage extends StatefulWidget{
  const PropertyOnboardingPage({super.key});
  @override State<PropertyOnboardingPage> createState()=>_PropertyOnboardingPageState();
}
class _PropertyOnboardingPageState extends State<PropertyOnboardingPage>{
  final form=GlobalKey<FormState>();final name=TextEditingController(),city=TextEditingController(),address=TextEditingController();
  int? floors;bool initialized=false,busy=false;String? error;
  @override void didChangeDependencies(){super.didChangeDependencies();if(initialized)return;initialized=true;final p=AppScope.of(context).find('properties',0)??{};name.text=p['name']=='Set up your PG'?'':'${p['name']??''}';city.text='${p['city']??''}';address.text='${p['address']??''}';floors=(p['floor_count'] as num?)?.toInt();}
  @override void dispose(){name.dispose();city.dispose();address.dispose();super.dispose();}
  Future<void> save()async{if(busy||!form.currentState!.validate())return;final app=AppScope.of(context);setState((){busy=true;error=null;});try{await app.mutate('/v3/property-onboarding',method:'PUT',body:{'name':name.text.trim(),'city':city.text.trim(),'address':address.text.trim(),'floor_count':floors});}catch(e){if(mounted)setState(()=>error=e is ApiException?e.message:'Could not save property. Try again.');}finally{if(mounted)setState(()=>busy=false);}}
  @override Widget build(BuildContext context)=>PopScope(canPop:false,child:Scaffold(appBar:AppBar(automaticallyImplyLeading:false,title:const Text('Set up your PG'),actions:[TextButton(style:TextButton.styleFrom(foregroundColor:Theme.of(context).appBarTheme.foregroundColor),onPressed:busy?null:()=>AppScope.of(context).logout(),child:const Text('Sign out'))]),body:SafeArea(child:Center(child:ConstrainedBox(constraints:const BoxConstraints(maxWidth:520),child:Form(key:form,child:ListView(padding:const EdgeInsets.all(24),children:[
    Text('Complete your property details',style:Theme.of(context).textTheme.headlineSmall),const SizedBox(height:8),const Text('Mobile number verified. Add your property details to continue.'),const SizedBox(height:24),
    for(final field in [(name,'Property name',2),(city,'City',2),(address,'Full address',5)])...[
      TextFormField(controller:field.$1,enabled:!busy,decoration:InputDecoration(labelText:field.$2),maxLines:field.$2=='Full address'?3:1,validator:(v)=>(v??'').trim().length<field.$3?'Enter ${field.$2.toLowerCase()}.':null),const SizedBox(height:16)],
    DropdownButtonFormField<int>(initialValue:floors,isExpanded:true,decoration:const InputDecoration(labelText:'Floors above ground'),items:[for(var i=0;i<=100;i++)DropdownMenuItem(value:i,child:Text(i==0?'Ground only':'Ground + $i'))],onChanged:busy?null:(v)=>setState(()=>floors=v),validator:(v)=>v==null?'Select the number of floors.':null),
    const SizedBox(height:8),const Text('Example: Ground + 2 means Ground, Floor 1 and Floor 2.'),const SizedBox(height:24),if(error!=null)Text(error!,style:TextStyle(color:Theme.of(context).colorScheme.error)),FilledButton(onPressed:busy?null:save,child:Text(busy?'Saving…':'Save and continue'))
  ])))))));
}
