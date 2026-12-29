import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:pg_resident/app/controller.dart';
import 'package:pg_resident/core/api_client.dart';
import 'package:pg_resident/core/app_theme.dart';
import 'package:pg_resident/features/community/meal_polls.dart';
import 'package:pg_resident/features/subscription/owner_subscription_page.dart';
import 'subscription_customer_v3_test.dart' show fixture;

class Meal6043Api extends ApiClient {
  int yes=0;
  String? reminderAt;
  final calls=<String>[];
  final profile={'id':1,'role':'owner','tenant':{'id':1},'name':'QA Owner'};
  Map<String,dynamic> get poll=>{'id':10,'property_id':0,'day':'2026-12-30','meal':'breakfast',
    'closes_at':'2026-12-30T07:00:00+05:30','closed':false,'yes':yes,'no':0,'eligible':1,
    'not_responded':1-yes,'reminder_available_at':reminderAt,'menu':'Dosa'};
  @override Future<dynamic> request(String path,{String method='GET',Map<String,dynamic>? body}) async {
    calls.add('$method $path');
    if(path.startsWith('/v3/meal-polls?'))return {'polls':[poll]};
    if(path=='/v3/meal-polls/10/remind'){
      reminderAt=DateTime.now().add(const Duration(minutes:5)).toIso8601String();
      return {'notified':1,'reminder_available_at':reminderAt};
    }
    if(path=='/v3/notifications')return {'notifications':[{'id':2,'read':false}]};
    return {};
  }
}

void main(){
  testWidgets('compact catalog shows server rates and current tier without GST prose',(tester) async{
    tester.view.devicePixelRatio=1;tester.view.physicalSize=const Size(360,900);
    addTearDown(tester.view.resetDevicePixelRatio);addTearDown(tester.view.resetPhysicalSize);
    final result=fixture(31)
      ..['plans']=[
        for(final p in [[1,30,4900],[31,60,2900],[61,120,2600],[121,250,2300],[251,null,2900]])
          {'id':'tier-${p[0]}','name':'Tier ${p[0]}','min_residents':p[0],'max_residents':p[1],'rate_cents':p[2]},
      ];
    (result['estimate'] as Map)['owner_rate_cents']=2900;
    final client=MockClient((_)async=>http.Response(jsonEncode(result),200));
    addTearDown(client.close);
    await tester.pumpWidget(MaterialApp(theme:buildPgTheme(),home:OwnerSubscriptionPage(apiBase:'https://qa.test',bearerToken:'test',client:client)));
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(find.text('Resident pricing'),120,scrollable:find.byType(Scrollable).first);
    await tester.pumpAndSettle();
    expect(find.text('Per resident / month'),findsOneWidget);
    expect(find.text('₹49'),findsOneWidget);
    expect(find.text('₹26'),findsOneWidget);
    expect(find.text('₹23'),findsOneWidget);
    expect(find.text('251+ residents'),findsOneWidget);
    expect(find.text('Your tier'),findsOneWidget);
    expect(find.textContaining('GST'),findsNothing);
    expect(tester.takeException(),isNull);
    await tester.pumpWidget(const SizedBox.shrink());
  });

  testWidgets('owner reminder, compact meal image and live headcount',(tester) async{
    tester.view.devicePixelRatio=1;tester.view.physicalSize=const Size(360,850);
    addTearDown(tester.view.resetDevicePixelRatio);addTearDown(tester.view.resetPhysicalSize);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
    final api=Meal6043Api();
    final app=AppController(client:api)..data={'profile':api.profile,'properties':[{'id':0,'name':'Test PG'}]};
    addTearDown(app.dispose);
    await tester.pumpWidget(AppScope(controller:app,child:MaterialApp(theme:buildPgTheme(),home:const MealPollsPage())));
    await tester.pumpAndSettle();
    final image=find.byWidgetPredicate((w)=>w is Image&&w.image is AssetImage&&(w.image as AssetImage).assetName=='assets/meals/breakfast.webp');
    expect(image,findsOneWidget);
    expect(tester.getSize(image).width,lessThanOrEqualTo(104));
    expect(tester.getCenter(image).dx,greaterThan(tester.getCenter(find.text('Breakfast')).dx));
    expect(find.text('Prepare 0 meals'),findsOneWidget);
    await tester.ensureVisible(find.text('Send reminder'));await tester.pumpAndSettle();
    await tester.tap(find.text('Send reminder'));await tester.pumpAndSettle();
    await tester.tap(find.text('Confirm'));await tester.pumpAndSettle();
    expect(api.calls,contains('POST /v3/meal-polls/10/remind'));
    final button=tester.widget<OutlinedButton>(find.ancestor(of:find.text('Reminder sent · wait 5 min'),matching:find.byWidgetPredicate((w)=>w is OutlinedButton)));
    expect(button.onPressed,isNull);
    api.yes=1;
    await tester.pump(const Duration(seconds:10));
    await tester.pumpAndSettle();
    expect(find.text('Prepare 1 meal'),findsOneWidget);
    expect(find.text('Send reminder'),findsNothing);
    expect(tester.takeException(),isNull);
    await tester.pumpWidget(const SizedBox.shrink());
  });

  test('notification refresh replaces inbox without full state reload',() async{
    final api=Meal6043Api();
    final app=AppController(client:api)..data={'profile':api.profile,'notifications':[{'id':1,'read':true}],'properties':[{'id':0}]};
    addTearDown(app.dispose);
    await app.refreshNotifications();
    expect(app.rows('notifications').single['id'],2);
    expect(app.rows('notifications').single['read'],false);
    expect(app.rows('properties').single['id'],0);
    expect(api.calls,['GET /v3/notifications']);
  });
}
