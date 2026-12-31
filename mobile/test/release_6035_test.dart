import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:pg_resident/app/controller.dart';
import 'package:pg_resident/core/api_client.dart';
import 'package:pg_resident/features/management/property_defaults.dart';
import 'package:pg_resident/features/management/entity_form.dart';
import 'package:pg_resident/features/management/management.dart';
import 'package:pg_resident/features/dashboard/copilot_page.dart';
import 'package:pg_resident/features/dashboard/stay_sync_ai_mark.dart';

class LiveApi extends ApiClient {
  final requests = <Map<String, dynamic>>[];
  @override
  Future<dynamic> request(String path,{String method='GET',Map<String,dynamic>? body}) async {
    if(path.endsWith('/status'))return {'model_configured':false,'live_operations':true};
    if(path.endsWith('/topics')||path.endsWith('/threads'))return [];
    if(path.endsWith('/ask')){
      requests.add(Map<String,dynamic>.from(body!));
      return {'answer':'Completely empty monthly rooms: 2.','mode':'operations','availability':'local_data',
        'live_data':true,'sources':[{'title':'Rooms & beds','route':'rooms'}],'conversation':'signed'};
    }
    return {};
  }
}

AppController controller({bool multiple=false,ApiClient? api}) {
  final app=AppController(client:api??LiveApi())..data={
    'profile':{'id':1,'name':'Owner','role':'owner','tenant':{'id':1,'name':'First PG'}},
    'properties':[
      {'id':0,'name':'First PG','floor_count':0,'floors':['Ground']},
      if(multiple) {'id':51,'name':'Second PG','floor_count':1,'floors':['Ground','Floor 1']},
      {'id':9,'name':'Archived PG','archived':true},
    ],
    'rooms':[
      {'id':1,'property_id':0,'name':'A101','beds':2,'floor':'Ground'},
      if(multiple){'id':2,'property_id':51,'name':'B201','beds':3,'floor':'Floor 1'},
    ],
    'residents':[],
  };
  if(multiple)app.propertyId=51;
  return app;
}

void main(){
  test('first active PG preserves API order and primary id 0',(){
    expect(firstCreationProperty([{'id':9,'archived':true},{'id':0},{'id':3}]),0);
    expect(firstCreationProperty([{'id':51},{'id':3}]),51);
    expect(firstCreationProperty([{'id':9,'archived':true}]),isNull);
  });
  testWidgets('room form single property shows confirmed name without dropdown', (tester) async{
    final app=controller();
    addTearDown(app.dispose);
    await tester.pumpWidget(AppScope(controller:app,child:const MaterialApp(home:EntityForm(kind:'room'))));
    await tester.pumpAndSettle();
    expect(find.text('First PG'),findsOneWidget);
    expect(find.byType(DropdownButtonFormField<int>),findsNothing);
    expect(find.text('Ground'),findsOneWidget);
    expect(tester.takeException(),isNull);
  });
  testWidgets('room form multi-property defaults first even from other home filter', (tester) async{
    final app=controller(multiple:true);
    addTearDown(app.dispose);
    await tester.pumpWidget(AppScope(controller:app,child:const MaterialApp(home:EntityForm(kind:'room'))));
    await tester.pumpAndSettle();
    final property=find.byType(DropdownButtonFormField<int>);
    expect(property,findsOneWidget);
    expect(tester.widget<DropdownButtonFormField<int>>(property).initialValue,0);
    await tester.tap(property);
    await tester.pumpAndSettle();
    await tester.tap(find.text('Second PG').last);
    await tester.pumpAndSettle();
    expect(tester.widget<DropdownButtonFormField<int>>(property).initialValue,51);
    final floor=find.byWidgetPredicate((w)=>w is DropdownButtonFormField<String> && w.key.toString().contains('floor-51-'));
    expect(floor,findsOneWidget);
    expect(tester.takeException(),isNull);
  });
  testWidgets('resident invite defaults first and changes allocation with property', (tester) async{
    tester.view.devicePixelRatio=1;
    tester.view.physicalSize=const Size(480,1500);
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final app=controller(multiple:true);
    addTearDown(app.dispose);
    await tester.pumpWidget(AppScope(controller:app,child:const MaterialApp(home:OwnerInviteResidentPage())));
    await tester.pumpAndSettle();
    final property=find.byKey(const ValueKey('invite-property-0'));
    expect(property,findsOneWidget);
    expect(find.widgetWithText(TextFormField,'Resident email'),findsNothing);
    expect(find.widgetWithText(TextFormField,'Rent start date'),findsNothing);
    expect(find.text('Monthly rent date · Day 1'),findsOneWidget);
    await tester.ensureVisible(property);
    await tester.tap(property);
    await tester.pumpAndSettle();
    await tester.tap(find.text('Second PG').last);
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('invite-room-51')),findsOneWidget);
    expect(tester.takeException(),isNull);
  });
  testWidgets('live owner reports remain available without model and use unique mark', (tester) async{
    final api=LiveApi();
    final app=controller(api:api);
    addTearDown(app.dispose);
    await tester.pumpWidget(AppScope(controller:app,child:const MaterialApp(home:CopilotPage())));
    await tester.pumpAndSettle();
    expect(find.byType(StaySyncAiMark),findsOneWidget);
    expect(find.text('Live reports · Guide fallback'),findsOneWidget);
    await tester.tap(find.text('Vacant rooms?'));
    await tester.pumpAndSettle();
    expect(api.requests.single['question'],'How many rooms and beds are vacant?');
    expect(api.requests.single['language'],'en');
    expect(find.text('Completely empty monthly rooms: 2.'),findsOneWidget);
    expect(find.text('Live PG records'),findsOneWidget);
    expect(tester.takeException(),isNull);
  });
}
