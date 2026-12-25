import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:pg_resident/app/controller.dart';
import 'package:pg_resident/core/api_client.dart';
import 'package:pg_resident/features/auth/auth_screens.dart';
import 'package:pg_resident/features/community/private_chat.dart';
import 'package:pg_resident/features/management/property_onboarding.dart';

class ChatFixtureApi extends ApiClient {
  final requests=<String>[];
  String role='resident';
  String stateRole='resident';
  bool firstLogin=true;
  @override Future<dynamic> request(String path,{String method='GET',Map<String,dynamic>? body}) async{
    requests.add('$method $path');
    if(path=='/v3/phone/login'){
      expect(body!['phone'],'+919876543210');
      return {'token':'test-token','tenant_id':10,'user':{'id':2,'role':role}};
    }
    if(path=='/v3/state')return {'profile':{'id':2,'role':stateRole,'name':'Resident','tenant':{'id':10},
      'must_change_password':firstLogin},'properties':[]};
    if(path=='/v3/private-chat/contacts')return [{'id':1,'role':'owner','name':'PG Owner','property_name':'Test PG','room':'','unread':0}];
    if(path=='/v3/private-chat/1/messages'&&method=='GET')return {'messages':[],'has_more':false};
    if(path=='/v3/private-chat/1/messages'&&method=='POST')return {'id':1,'sender_id':2,'recipient_id':1,'body':body!['body'],'created_at':'2026-12-22T12:00:00Z','read':false};
    return {};
  }
}
void main(){
  TestWidgetsFlutterBinding.ensureInitialized();
  setUp(() {
    SharedPreferences.setMockInitialValues({});
    FlutterSecureStorage.setMockInitialValues({});
  });
  test('resident login pins the account identity and never enters property setup',() async {
    final api=ChatFixtureApi();final app=AppController(client:api);
    addTearDown(app.dispose);
    await app.login('+919876543210','temp',false);
    expect(app.profile['role'],'resident');
    expect(app.profile['must_change_password'],true);
    expect(needsPropertyOnboarding(app),false);
    api.stateRole='owner';
    await expectLater(app.refresh(),throwsA(isA<ApiException>()));
    expect(app.signedIn,false);
    expect(api.token,isNull);
  });
  test('login rejects owner role on the resident path',() async{
    final api=ChatFixtureApi()..role='owner';final app=AppController(client:api);
    addTearDown(app.dispose);
    await expectLater(app.login('+919876543210','temp',false,expectedRole:'resident'),throwsA(isA<ApiException>()));
    expect(app.signedIn,false);
    expect(api.token,isNull);
  });
  testWidgets('regular sign-in has no account-type selector',(tester) async{
    final app=AppController(client:ChatFixtureApi());addTearDown(app.dispose);
    tester.view.physicalSize=const Size(420,1200);tester.view.devicePixelRatio=1;
    addTearDown(tester.view.resetPhysicalSize);addTearDown(tester.view.resetDevicePixelRatio);
    await tester.pumpWidget(AppScope(controller:app,child:const MaterialApp(home:SignInScreen())));
    expect(find.text('Select account type'),findsNothing);
    expect(find.text('Sign in as'),findsNothing);
    expect(find.text('Register as PG owner'),findsOneWidget);
  });
  testWidgets('resident can send text only via the private owner conversation',(tester) async{
    final api=ChatFixtureApi();final app=AppController(client:api);
    addTearDown(app.dispose);
    app.data={'profile':{'id':2,'role':'resident','tenant':{'id':10}}};
    await tester.pumpWidget(AppScope(controller:app,child:const MaterialApp(home:PrivateChatInbox())));
    await tester.pumpAndSettle();
    await tester.tap(find.text('PG Owner'));await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField),'Hello owner');
    await tester.tap(find.byTooltip('Send private message'));await tester.pumpAndSettle();
    expect(find.text('Hello owner'),findsOneWidget);
    expect(api.requests,contains('POST /v3/private-chat/1/messages'));
    expect(api.requests.where((r)=>r.startsWith('POST /v3/messages')),isEmpty);
    await tester.pumpWidget(const SizedBox.shrink());
  });
}
