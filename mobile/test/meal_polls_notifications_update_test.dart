import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:pg_resident/app/controller.dart';
import 'package:pg_resident/core/api_client.dart';
import 'package:pg_resident/features/community/meal_polls.dart';
import 'package:pg_resident/features/operations/operations.dart';

class PollApi extends ApiClient {
  bool? vote;
  final dismissed=<int>{};
  final calls=<String>[];
  Map<String,dynamic> get profile=>{'id':2,'role':'resident','tenant':{'id':1}};
  List<Map<String,dynamic>> get notifications=>[
    for(final id in [1,2])if(!dismissed.contains(id))
      {'id':id,'title':'Notification $id','body':'Test message','destination':'mealPolls','created_at':'2026-12-22T12:00:00Z','read':false},
  ];
  Map<String,dynamic> get poll=>{'id':10,'meal':'breakfast','closes_at':'2026-12-22T23:59:00+05:30','closed':false,
    'yes':vote==true?1:0,'no':vote==false?1:0,'not_responded':vote==null?1:0,'eligible':1,'my_vote':vote};
  @override Future<dynamic> request(String path,{String method='GET',Map<String,dynamic>? body}) async {
    calls.add('$method $path');
    if(path=='/v3/state')return {'profile':profile,'notifications':notifications};
    if(path=='/v3/notifications')return {'notifications':notifications};
    if(path=='/trial/me')return {};
    if(path.startsWith('/v3/meal-polls?'))return {'polls':[poll]};
    if(path=='/v3/meal-polls/10/vote'){vote=body!['attending'] as bool;return poll;}
    if(path=='/v3/notifications/dismiss'){dismissed.addAll((body!['ids'] as List).cast<int>());return {'ok':true};}
    return {};
  }
}

void main(){
  testWidgets('resident can change a food response and counts update',(tester) async{
    final api=PollApi();
    final app=AppController(client:api)..data={'profile':api.profile};
    addTearDown(app.dispose);
    await tester.pumpWidget(AppScope(controller:app,child:const MaterialApp(home:MealPollsPage())));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.text('Having'));
    await tester.tap(find.text('Having'));
    await tester.pumpAndSettle();
    expect(api.vote,true);
    expect(find.text('Having · 1'),findsOneWidget);
    await tester.tap(find.text('Skipping'));
    await tester.pumpAndSettle();
    expect(api.vote,false);
    expect(find.text('Skipping · 1'),findsOneWidget);
    expect(find.text('Create poll'),findsNothing);
    await tester.pumpWidget(const SizedBox.shrink());
  });
  testWidgets('hide one notification then clear remaining account inbox',(tester) async{
    final api=PollApi();
    final app=AppController(client:api)..data={'profile':api.profile,'notifications':api.notifications};
    addTearDown(app.dispose);
    await tester.pumpWidget(AppScope(controller:app,child:const MaterialApp(home:NotificationsPage())));
    await tester.pumpAndSettle();
    await tester.drag(find.byKey(const ValueKey('notification-1')),const Offset(-650,0));
    await tester.pumpAndSettle();
    expect(api.dismissed,contains(1));
    expect(find.text('Notification 1'),findsNothing);
    expect(find.text('Notification 2'),findsOneWidget);
    await tester.tap(find.byTooltip('Clear all notifications'));
    await tester.pumpAndSettle();
    // ask() uses Confirm as its affirmative button.
    await tester.tap(find.text('Confirm'));
    await tester.pumpAndSettle();
    expect(api.dismissed,{1,2});
    expect(find.text('You’re all caught up.'),findsOneWidget);
    await tester.pumpWidget(const SizedBox.shrink());
  });
}
