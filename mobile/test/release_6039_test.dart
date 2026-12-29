import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:pg_resident/app/controller.dart';
import 'package:pg_resident/core/api_client.dart';
import 'package:pg_resident/core/app_theme.dart';
import 'package:pg_resident/features/community/chat.dart';
import 'package:pg_resident/features/dashboard/dashboard.dart';

class Release6039Api extends ApiClient {
  Release6039Api():super(baseUrl:'https://qa.example.test');
  int tourCalls=0;
  Map<String,dynamic>? editBody;
  final message=<String,dynamic>{
    'id':12,'property_id':0,'author_id':4,'author':'QA Resident',
    'author_role':'resident','author_room':'101','author_photo_revision':0,
    'body':'Before editing','created_at':DateTime.now().toUtc().toIso8601String(),
    'edited':false,'deleted':false,'attachments':[],'mentions':[],
  };
  @override
  Future<dynamic> request(String path,{String method='GET',Map<String,dynamic>? body})async{
    if(path=='/v3/home-tour/seen'){tourCalls++;return {'seen':true};}
    if(path=='/v3/community-capabilities')return {'property_scoped':true};
    if(path=='/v3/messages/12'&&method=='PATCH'){
      editBody=Map<String,dynamic>.from(body!);
      message['body']=editBody!['body'];message['edited']=true;
      return {'ok':true};
    }
    if(path.startsWith('/v3/messages?'))return [Map<String,dynamic>.of(message)];
    return {'ok':true};
  }
}

Map<String,dynamic> state({int id=4,bool seen=false})=>{
  'profile':{'id':id,'role':'resident','name':'QA Resident',
    'room':'101','tenant':{'id':9,'name':'QA PG'},'photo_revision':0,
    'home_tour_seen':seen},
  'accommodation':{'property':'QA PG','property_id':0},
};

void main(){
  TestWidgetsFlutterBinding.ensureInitialized();
  setUp(()=>SharedPreferences.setMockInitialValues({}));

  test('tour acknowledgement survives a new controller and is account scoped',()async{
    final api=Release6039Api();
    final app=AppController(client:api)..data=state();
    addTearDown(app.dispose);
    expect(await app.hasSeenHomeTour(),isFalse);
    await app.markHomeTourSeen();
    expect(await app.hasSeenHomeTour(),isTrue);
    expect((await SharedPreferences.getInstance()).getBool(app.homeTourKey),isTrue);
    expect(api.tourCalls,1);
    final again=AppController(client:Release6039Api())..data=state();
    addTearDown(again.dispose);
    expect(await again.hasSeenHomeTour(),isTrue);
    again.data=state(id:5);
    expect(await again.hasSeenHomeTour(),isFalse);
    again.data=state(id:5,seen:true);
    expect(await again.hasSeenHomeTour(),isTrue);
  });

  test('confirmed own photo revision is immediately published without state refresh',(){
    final app=AppController(client:Release6039Api())..data=state();
    addTearDown(app.dispose);
    app.recordOwnPhotoRevision(5,1,app.sessionGeneration);
    expect(app.profile['photo_revision'],0);
    app.recordOwnPhotoRevision(4,2,app.sessionGeneration);
    expect(app.profile['photo_revision'],2);
    app.recordOwnPhotoRevision(4,3,app.sessionGeneration-1);
    expect(app.profile['photo_revision'],2);
    app.recordOwnPhotoRevision(4,0,app.sessionGeneration);
    expect(app.profile['photo_revision'],0);
  });

  testWidgets('dashboard acknowledges tour before dismissal and never auto-replays on re-entry',(tester)async{
    final api=Release6039Api();
    final app=AppController(client:api)..data=state();
    addTearDown(app.dispose);
    final again=AppController(client:Release6039Api())..data=state();
    addTearDown(again.dispose);
    Widget home(AppController c)=>AppScope(controller:c,child:MaterialApp(theme:buildPgTheme(),home:const Dashboard()));
    await tester.pumpWidget(home(app));
    await tester.pump(const Duration(seconds:2));
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('home-tour-panel')),findsOneWidget);
    expect((await SharedPreferences.getInstance()).getBool(app.homeTourKey),isTrue);
    await tester.tap(find.text('Skip'));
    await tester.pumpAndSettle();
    await tester.pumpWidget(const SizedBox.shrink());
    await tester.pumpWidget(home(again));
    await tester.pump(const Duration(seconds:3));
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('home-tour-panel')),findsNothing);
    await tester.tap(find.byTooltip('Home tour'));
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('home-tour-panel')),findsOneWidget);
    await tester.tap(find.text('Skip'));
    await tester.pumpAndSettle();
    await tester.pumpWidget(const SizedBox.shrink());
  });

  for(final role in ['owner','resident']){
  testWidgets('$role community actions fit short screen and save the correct message',(tester)async{
    tester.view.devicePixelRatio=1;
    tester.view.physicalSize=const Size(360,490);
    addTearDown(tester.view.resetDevicePixelRatio);
    addTearDown(tester.view.resetPhysicalSize);
    final api=Release6039Api();
    api.message['author_role']=role;
    final fixture=state();
    (fixture['profile'] as Map)['role']=role;
    fixture['properties']=[{'id':0,'name':'QA PG'}];
    final app=AppController(client:api)..data=fixture;
    addTearDown(app.dispose);
    await tester.pumpWidget(AppScope(controller:app,child:MaterialApp(
      theme:buildPgTheme(),
      builder:(context,child)=>MediaQuery(
        data:MediaQuery.of(context).copyWith(textScaler:TextScaler.linear(1.25),
          padding:const EdgeInsets.only(bottom:24)),
        child:child!,
      ),
      home:const ChatPage(),
    )));
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Message actions'));
    await tester.pumpAndSettle();
    final sheet=find.byType(BottomSheet);
    expect(sheet,findsOneWidget);
    expect(tester.takeException(),isNull);
    final list=find.descendant(of:sheet,matching:find.byType(Scrollable)).first;
    await tester.scrollUntilVisible(find.text('Delete for me'),80,scrollable:list);
    expect(find.text('Delete for me').hitTestable(),findsOneWidget);
    expect(tester.takeException(),isNull);
    await tester.ensureVisible(find.text('Edit'));
    await tester.tap(find.text('Edit'));
    await tester.pumpAndSettle();
    final field=find.byType(TextField);
    expect(tester.widget<TextField>(field).controller!.text,'Before editing');
    expect(find.text('Editing your message'),findsOneWidget);
    tester.view.viewInsets=const FakeViewPadding(bottom:180);
    addTearDown(tester.view.resetViewInsets);
    await tester.pumpAndSettle();
    expect(tester.takeException(),isNull);
    await tester.enterText(field,'After editing');
    tester.view.resetViewInsets();
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Save edited message'));
    await tester.pumpAndSettle();
    expect(api.editBody?['body'],'After editing');
    expect(api.editBody?['property_id'],0);
    expect(find.text('After editing'),findsOneWidget);
    expect(find.byTooltip('Send message'),findsOneWidget);
    expect(tester.takeException(),isNull);
    await tester.pumpWidget(const SizedBox.shrink());
  });
  }
}
