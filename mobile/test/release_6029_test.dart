import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:pg_resident/app/controller.dart';
import 'package:pg_resident/core/api_client.dart';
import 'package:pg_resident/core/mobile_update.dart';
import 'package:pg_resident/features/dashboard/dashboard.dart';
import 'package:pg_resident/features/dashboard/home_tour.dart';
import 'package:pg_resident/features/dashboard/copilot_page.dart';
import 'package:pg_resident/features/auth/auth_screens.dart';
import 'widget_test.dart' as fixtures;

class KnowledgeApi extends ApiClient {
  @override Future<dynamic> request(String path,{String method='GET',Map<String,dynamic>? body})async{
    if(path.endsWith('/topics'))return [{'title':'Rent','route':'rent'}];
    if(path.endsWith('/ask'))return {'answer':'Home → View rent.','sources':[{'title':'My rent','route':'rent'}],'mode':'knowledge'};
    return {};
  }
}
void main(){
  setUp(()=>SharedPreferences.setMockInitialValues({}));
  testWidgets('owner signup does not request property name', (tester)async{
    final app=fixtures.controller('owner');addTearDown(app.dispose);
    await tester.pumpWidget(AppScope(controller:app,child:const MaterialApp(home:RegistrationScreen())));
    expect(find.text('Property Name'),findsNothing);
    await tester.pumpWidget(const SizedBox.shrink());
  });
  testWidgets('home guide highlights controls and supports next, back and skip',(tester)async{
    final app=fixtures.controller('owner');addTearDown(app.dispose);
    await tester.pumpWidget(AppScope(controller:app,child:const MaterialApp(home:Dashboard())));
    await tester.tap(find.byTooltip('Home tour'));
    await tester.pumpAndSettle();
    expect(find.text('Next'),findsOneWidget);
    await tester.tap(find.text('Next'));await tester.pumpAndSettle();
    expect(find.text('Back'),findsOneWidget);
    await tester.tap(find.text('Back'));await tester.pumpAndSettle();
    await tester.tap(find.text('Skip'));await tester.pumpAndSettle();
    expect(find.text('Next'),findsNothing);
    await tester.pumpWidget(const SizedBox.shrink());
  });
  testWidgets('compact home tour panel stays visible and can always dismiss',(tester)async{
    tester.view.devicePixelRatio=1;
    tester.view.physicalSize=const Size(320,600);
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final target=GlobalKey(), missing=GlobalKey();
    await tester.pumpWidget(MaterialApp(home:Scaffold(
      body:Builder(builder:(context)=>Column(children:[
        Text('Notification target',key:target),
        TextButton(onPressed:()=>presentHomeTour(context,[
          TourStep(target,'Notifications','Read alerts and important PG updates.'),
          TourStep(missing,'Missing feature','The guide must still be dismissible.'),
        ]),child:const Text('Start')),
      ])),
    )));
    await tester.tap(find.text('Start'));await tester.pumpAndSettle();
    final panel=find.byKey(const ValueKey('home-tour-panel'));
    expect(panel,findsOneWidget);
    expect(tester.getRect(panel).bottom,lessThanOrEqualTo(600));
    expect(find.text('Next').hitTestable(),findsOneWidget);
    await tester.tap(find.text('Next'));await tester.pumpAndSettle();
    expect(find.text('Missing feature'),findsOneWidget);
    expect(find.text('Skip').hitTestable(),findsOneWidget);
    expect(find.text('Back').hitTestable(),findsOneWidget);
    expect(find.text('Finish').hitTestable(),findsOneWidget);
    await tester.binding.handlePopRoute();await tester.pumpAndSettle();
    expect(panel,findsNothing);
    await tester.tap(find.text('Start'));await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Close guide'));await tester.pumpAndSettle();
    expect(panel,findsNothing);
  });
  testWidgets('Stay Sync AI is a floating bot button on home',(tester)async{
    tester.view.devicePixelRatio=1;
    tester.view.physicalSize=const Size(360,720);
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final app=fixtures.controller('owner');addTearDown(app.dispose);
    await tester.pumpWidget(AppScope(controller:app,child:const MaterialApp(home:Dashboard())));
    await tester.pump();
    final bot=find.byTooltip('Stay Sync AI');
    expect(bot,findsOneWidget);
    expect(find.byType(FloatingActionButton),findsOneWidget);
    expect(find.text('AI Copilot'),findsNothing);
    expect(tester.getCenter(bot).dx,greaterThan(180));
    expect(tester.getCenter(bot).dy,greaterThan(500));
    await tester.tap(bot);await tester.pumpAndSettle();
    expect(find.text('Stay Sync AI'),findsOneWidget);
    await tester.pumpWidget(const SizedBox.shrink());
  });
  testWidgets('Copilot retrieves instructions and displays allowed navigation',(tester)async{
    final app=AppController(client:KnowledgeApi())..data={'profile':{'role':'resident','id':1,'tenant':{'id':1}}};
    addTearDown(app.dispose);
    await tester.pumpWidget(AppScope(controller:app,child:const MaterialApp(home:CopilotPage())));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Rent'));await tester.pumpAndSettle();
    expect(find.text('Home → View rent.'),findsOneWidget);
    expect(find.text('My rent'),findsOneWidget);
    await tester.pumpWidget(const SizedBox.shrink());
  });
  testWidgets('optional update opens the store, mandatory update cannot be dismissed',(tester)async{
    final calls=<MethodCall>[];
    const channel=MethodChannel('staysync/update');
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger.setMockMethodCallHandler(channel,(call)async{calls.add(call);return call.method=='build'?6029:true;});
    addTearDown(()=>TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger.setMockMethodCallHandler(channel,null));
    final client=ApiClient(baseUrl:'https://test.release');
    Map<String,dynamic> policy={'latest_build':6030,'minimum_build':0,'version':'1.0.7','store_url':'https://play.google.com/store/apps/details?id=com.intprosec.pg_resident','notes':'New release'};
    Widget gate()=>MaterialApp(home:MobileUpdateGate(client:client,loadPolicy:(_)async=>policy,child:const Scaffold(body:Text('Workspace'))));
    await tester.pumpWidget(gate());await tester.pumpAndSettle();
    expect(find.text('Update available'),findsOneWidget);
    await tester.tap(find.text('Update now'));await tester.pumpAndSettle();
    expect(calls.any((call)=>call.method=='open'),isTrue);
    await tester.tap(find.text('Later'));await tester.pumpAndSettle();
    expect(find.text('Update available'),findsNothing);
    policy={...policy,'minimum_build':6030};
    await tester.pumpWidget(const SizedBox.shrink());
    await tester.pumpWidget(gate());await tester.pumpAndSettle();
    expect(find.text('Update required'),findsOneWidget);
    expect(find.text('Later'),findsNothing);
    await tester.pumpWidget(const SizedBox.shrink());
  });
}
