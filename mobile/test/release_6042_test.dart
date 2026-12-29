import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:pg_resident/app/controller.dart';
import 'package:pg_resident/core/api_client.dart';
import 'package:pg_resident/core/app_theme.dart';
import 'package:pg_resident/features/community/meal_polls.dart';
import 'package:pg_resident/features/dashboard/dashboard.dart';
import 'package:pg_resident/features/operations/operations.dart';

class Release6042Api extends ApiClient {
  Release6042Api():super(baseUrl:'https://qa.example.test');
  @override Future<dynamic> request(String path,{String method='GET',Map<String,dynamic>? body})async{
    if(path.startsWith('/v3/meal-polls?'))return {'polls':[
      {'id':1,'meal':'breakfast','menu':'Dosa and chutney','serving_start':'07:30','serving_end':'09:30','closes_at':'2026-12-30T07:00:00+05:30','closed':false,'eligible':1,'yes':0,'no':0,'not_responded':1},
    ]};
    return {};
  }
}
AppController controller(String role)=>AppController(client:Release6042Api())..data={
  'profile':{'role':role,'name':'QA person','tenant':{'name':'QA PG'}},
  'properties':[{'id':0,'name':'QA PG'}],
  'accommodation':{'property':'QA PG','property_id':0},
};
Widget screen(AppController app,Widget home)=>AppScope(controller:app,child:MaterialApp(theme:buildPgTheme(),home:home));

void main(){
  testWidgets('resident complaint form has one attachment action and no priority',(tester)async{
    final app=controller('resident');addTearDown(app.dispose);
    await tester.pumpWidget(screen(app,const NewComplaintPage()));
    await tester.pumpAndSettle();
    expect(find.text('Priority'),findsNothing);
    await tester.ensureVisible(find.text('Add attachment'));
    await tester.tap(find.text('Add attachment'));
    await tester.pumpAndSettle();
    for(final source in ['Camera','Gallery','Document']){
      expect(find.text(source),findsOneWidget);
    }
    Navigator.of(tester.element(find.text('Camera'))).pop();
    await tester.pumpAndSettle();
    expect(tester.takeException(),isNull);
    await tester.pumpWidget(const SizedBox.shrink());
  });
  testWidgets('photo background and real poll menu appear on narrow phones',(tester)async{
    tester.view.devicePixelRatio=1;tester.view.physicalSize=const Size(340,850);
    addTearDown(tester.view.resetDevicePixelRatio);addTearDown(tester.view.resetPhysicalSize);
    final app=controller('resident');addTearDown(app.dispose);
    await tester.pumpWidget(screen(app,const MealPollsPage()));
    await tester.pumpAndSettle();
    expect(find.text('Dosa and chutney'),findsOneWidget);
    expect(find.byWidgetPredicate((w)=>w is Image&&w.image is AssetImage&&(w.image as AssetImage).assetName=='assets/meals/breakfast.webp'),findsOneWidget);
    expect(find.text('Having'),findsOneWidget);
    expect(find.text('Skipping'),findsOneWidget);
    expect(tester.takeException(),isNull);
    await tester.pumpWidget(const SizedBox.shrink());
  });
  for(final role in ['owner','resident']){
    testWidgets('$role bento home retains feature shortcuts',(tester)async{
      tester.view.devicePixelRatio=1;tester.view.physicalSize=const Size(360,900);
      addTearDown(tester.view.resetDevicePixelRatio);addTearDown(tester.view.resetPhysicalSize);
      final app=controller(role);addTearDown(app.dispose);
      await tester.pumpWidget(screen(app,const Dashboard()));
      await tester.pumpAndSettle();
      for(final label in role=='owner'?['Manage properties','My Subscription','Vacant beds','Open issues','Short stays','Food polls']:['My accommodation','Resident verification','My complaints','Chat with PG owner','Food polls']){
        expect(find.text(label),findsOneWidget);
      }
      expect(tester.takeException(),isNull);
      await tester.pumpWidget(const SizedBox.shrink());
    });
  }
}
