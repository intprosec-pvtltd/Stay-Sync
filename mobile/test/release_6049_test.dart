import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:pg_resident/app/controller.dart';
import 'package:pg_resident/app/router.dart';
import 'package:pg_resident/core/api_client.dart';
import 'package:pg_resident/core/explore_promotion.dart';
import 'package:pg_resident/features/dashboard/dashboard.dart';
import 'package:pg_resident/features/operations/festival_greeting.dart';
import 'release_6042_test.dart' as qa;

class FestivalQaApi extends ApiClient {
  FestivalQaApi():super(baseUrl:'https://qa.example.test');
  final requests=<String>[];
  @override
  Future<dynamic> request(String path,{String method='GET',Map<String,dynamic>? body}) async {
    requests.add('$method $path');
    if(path=='/v3/notifications/89/target')return {
      'destination':'announcements','kind':'festival_greeting','festival_event':'new-year-eve-2026',
      'title':'Happy New Year!','body':'Enjoy the last sunset of the year.',
      'created_at':'2026-12-31T12:55:00+00:00',
    };
    if(path=='/v3/notifications')return {'notifications':[]};
    return {'ok':true};
  }
}
void main(){
  testWidgets('Explore poster appears after five seconds and never repeats during the same app session',(tester)async{
    tester.view.devicePixelRatio=1;
    tester.view.physicalSize=const Size(390,850);
    addTearDown(tester.view.resetDevicePixelRatio);
    addTearDown(tester.view.resetPhysicalSize);
    final app=qa.controller('resident');addTearDown(app.dispose);
    // No tour or permission overlay in this deterministic test.
    await tester.pumpWidget(qa.screen(app,Dashboard(navKey:GlobalKey())));
    await tester.pump(const Duration(seconds:4));
    expect(find.byType(ExplorePromotionDialog),findsNothing);
    await tester.pump(const Duration(seconds:1));
    await tester.pumpAndSettle();
    expect(find.byType(ExplorePromotionDialog),findsOneWidget);
    expect(find.text('Find your next stay'),findsOneWidget);
    await tester.tap(find.byTooltip('Close Explore promotion'));
    await tester.pumpAndSettle();
    await tester.pump(const Duration(seconds:10));
    expect(find.byType(ExplorePromotionDialog),findsNothing);
    expect(app.explorePromotionPending,isFalse);
    // Recreating Home in the same session does not re-show the ad.
    await tester.pumpWidget(const SizedBox.shrink());
    await tester.pumpWidget(qa.screen(app,Dashboard(navKey:GlobalKey())));
    await tester.pump(const Duration(seconds:6));
    expect(find.byType(ExplorePromotionDialog),findsNothing);
    expect(tester.takeException(),isNull);
    await tester.pumpWidget(const SizedBox.shrink());
  });
  testWidgets('Festival tap opens actual message, marks read, bypasses notice list',(tester)async{
    final api=FestivalQaApi();
    final app=AppController(client:api)..data={'profile':{'id':8,'role':'resident','name':'QA'}};
    addTearDown(app.dispose);
    await tester.pumpWidget(qa.screen(app,Scaffold(body:Builder(builder:(context)=>TextButton(
      onPressed:()=>openNotification(context,89),child:const Text('Open greeting'),
    )))));
    await tester.tap(find.text('Open greeting'));
    await tester.pumpAndSettle();
    expect(find.byType(FestivalGreetingPage),findsOneWidget);
    expect(find.text('Happy New Year!'),findsOneWidget);
    expect(find.text('Enjoy the last sunset of the year.'),findsOneWidget);
    expect(api.requests,contains('POST /v3/read/alert/89'));
    expect(api.requests,isNot(contains('GET /v3/state')));
    await tester.tap(find.text('Close'));
    await tester.pumpAndSettle();
    expect(find.text('Open greeting'),findsOneWidget);
    expect(tester.takeException(),isNull);
    await tester.pumpWidget(const SizedBox.shrink());
  });
}
