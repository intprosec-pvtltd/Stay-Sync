import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:pg_resident/app/controller.dart';
import 'package:pg_resident/core/api_client.dart';
import 'package:pg_resident/features/account/account.dart';
import 'package:pg_resident/features/operations/operations.dart';

class Release6038Api extends ApiClient {
  final requests=<String>[];
  final state=<String,dynamic>{
    'profile':{'id':2,'role':'resident','name':'QA Resident','email':'old@example.test','login_phone':'+919876543210','tenant':{'id':1,'name':'QA PG'}},
    'notifications':[{'id':44,'title':'Announcement','body':'Open notice','destination':'announcements','entity_id':10,'property_id':0,'created_at':'2026-12-28T10:00:00Z','read':false}],
    'notices':[{'id':10,'title':'Exact announcement','body':'Only this announcement','property_id':0,'created_at':'2026-12-28T10:00:00Z'}],
  };
  @override Future<dynamic> request(String path,{String method='GET',Map<String,dynamic>? body})async{
    requests.add('$method $path');
    if(path=='/v3/state')return state;
    if(path=='/v3/notifications/44/target')return {'destination':'announcements','entity_id':10,'property_id':0};
    return <String,dynamic>{};
  }
}
void main(){
  testWidgets('Resident profile has no email or alternate contact', (tester)async{
    final api=Release6038Api();
    final app=AppController(client:api)..data=Map.of(api.state);
    addTearDown(app.dispose);
    await tester.pumpWidget(AppScope(controller:app,child:const MaterialApp(home:ProfileEditorPage())));
    await tester.pumpAndSettle();
    expect(find.widgetWithText(TextFormField,'Email'),findsNothing);
    expect(find.text('Alternate contact (optional)'),findsNothing);
    expect(find.text('Login mobile'),findsOneWidget);
    await tester.pumpWidget(const SizedBox.shrink());
  });
  testWidgets('Notification resolves authenticated target and opens exact announcement',(tester)async{
    final api=Release6038Api();
    final app=AppController(client:api)..data=Map.of(api.state);
    addTearDown(app.dispose);
    await tester.pumpWidget(AppScope(controller:app,child:const MaterialApp(home:NotificationsPage())));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Announcement'));
    await tester.pumpAndSettle();
    expect(api.requests,contains('GET /v3/notifications/44/target'));
    expect(api.requests,contains('POST /v3/read/alert/44'));
    expect(find.text('Exact announcement'),findsOneWidget);
    expect(find.text('Only this announcement'),findsOneWidget);
    await tester.pumpWidget(const SizedBox.shrink());
  });
}
