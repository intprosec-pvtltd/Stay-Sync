import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:pg_resident/app/controller.dart';
import 'package:pg_resident/core/api_client.dart';
import 'package:pg_resident/core/app_theme.dart';
import 'package:pg_resident/core/design.dart';
import 'package:pg_resident/features/account/account.dart';
import 'package:pg_resident/features/account/help_tickets.dart';
import 'package:pg_resident/features/community/meal_polls.dart';

class Release6044Api extends ApiClient {
  final tickets=<Map<String,dynamic>>[];
  final published=<Map<String,dynamic>>[];
  final profile={'id':1,'role':'owner','tenant':{'id':1},'name':'QA Owner'};

  @override Future<dynamic> request(String path,{String method='GET',Map<String,dynamic>? body}) async {
    if(path.startsWith('/v3/support/help?'))return tickets;
    if(path=='/v3/meal-polls'&&method=='POST'){
      published.add(Map<String,dynamic>.from(body!));
      return {'ok':true};
    }
    if(path.startsWith('/v3/meal-polls?'))return {
      'polls':[
        for(var i=0;i<published.length;i++) {
          ...published[i], 'id':i+10,'closed':false,'eligible':1,
          'yes':0,'no':0,'not_responded':1,
          'closes_at':"${published[i]['day']}T${published[i]['closes_at']}:00+05:30",
        }
      ]
    };
    return {};
  }
}

void viewport(WidgetTester tester,Size size){
  tester.view.devicePixelRatio=1;
  tester.view.physicalSize=size;
  addTearDown(tester.view.resetDevicePixelRatio);
  addTearDown(tester.view.resetPhysicalSize);
}

AppController controller(Release6044Api api)=>AppController(client:api)
  ..data={'profile':api.profile,'properties':[{'id':0,'name':'Test PG'}]};

void main(){
  for(final populated in [false,true]){
    testWidgets('status filter has a 12dp gap before ${populated?'ticket':'empty'} card',(tester) async{
      viewport(tester,const Size(360,1100));
      final api=Release6044Api();
      if(populated)api.tickets.add({'id':'T1','subject':'Sample ticket','status':'open','category':'technical'});
      final app=controller(api);
      addTearDown(app.dispose);
      await tester.pumpWidget(AppScope(controller:app,child:MaterialApp(theme:buildPgTheme(),
        home:const Scaffold(body:SingleChildScrollView(padding:EdgeInsets.all(18),child:HelpTicketsPanel())))));
      await tester.pumpAndSettle();
      final filter=find.byType(DropdownButtonFormField<String>);
      final content=populated?find.text('Sample ticket'):find.byType(EmptyState);
      final card=find.ancestor(of:content,matching:find.byType(Card)).first;
      expect(tester.getTopLeft(card).dy-tester.getBottomLeft(filter).dy,greaterThanOrEqualTo(12));
      expect(tester.takeException(),isNull);
      await tester.pumpWidget(const SizedBox.shrink());
    });
  }

  testWidgets('opening another FAQ closes the previous answer and tapping again closes it',(tester) async{
    viewport(tester,const Size(360,1600));
    final api=Release6044Api();
    final app=controller(api);
    addTearDown(app.dispose);
    await tester.pumpWidget(AppScope(controller:app,child:MaterialApp(theme:buildPgTheme(),home:const HelpPage())));
    await tester.pumpAndSettle();
    final first=find.text('How do I pay rent?');
    final second=find.text('How do I report an issue?');
    final firstAnswer=find.textContaining('Pay your PG owner using the displayed UPI');
    final secondAnswer=find.textContaining('Open Complaints, describe the issue');
    await tester.scrollUntilVisible(first,100,scrollable:find.byType(Scrollable).first);
    await tester.tap(first);await tester.pumpAndSettle();
    expect(firstAnswer,findsOneWidget);
    expect(secondAnswer,findsNothing);
    await tester.ensureVisible(second);
    await tester.tap(second);await tester.pumpAndSettle();
    expect(firstAnswer,findsNothing);
    expect(secondAnswer,findsOneWidget);
    await tester.tap(second);await tester.pumpAndSettle();
    expect(secondAnswer,findsNothing);
    expect(tester.takeException(),isNull);
    await tester.pumpWidget(const SizedBox.shrink());
  });

  testWidgets('all meals publish from deadline picker without optional details; cancel creates nothing',(tester) async{
    viewport(tester,const Size(360,850));
    final api=Release6044Api();
    final app=controller(api);
    addTearDown(app.dispose);
    await tester.pumpWidget(AppScope(controller:app,child:MaterialApp(theme:buildPgTheme(),home:const MealPollsPage())));
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Next day'));
    await tester.pumpAndSettle();
    final dateLabel=find.byWidgetPredicate((w)=>w is Text&&RegExp(r'^\d{4}-\d{2}-\d{2}$').hasMatch(w.data??''));
    final selectedDate=tester.widget<Text>(dateLabel).data!;

    Finder createButton(String name)=>find.descendant(
      of:find.ancestor(of:find.text(name),matching:find.byType(Card)).first,
      matching:find.text('Create poll'));
    Future<void> openPicker(String name) async{
      final button=createButton(name);
      await tester.ensureVisible(button);
      await tester.pumpAndSettle();
      await tester.tap(button);
      await tester.pumpAndSettle();
      expect(find.byType(TimePickerDialog),findsOneWidget);
    }

    await openPicker('Breakfast');
    await tester.tap(find.descendant(of:find.byType(TimePickerDialog),matching:
      find.byWidgetPredicate((w)=>w is Text&&w.data?.toLowerCase()=='cancel')));
    await tester.pumpAndSettle();
    expect(api.published,isEmpty);
    for(final meal in [('Breakfast','07:00'),('Lunch','11:00'),('Dinner','17:00')]){
      await openPicker(meal.$1);
      await tester.tap(find.descendant(of:find.byType(TimePickerDialog),matching:
        find.byWidgetPredicate((w)=>w is Text&&w.data?.toLowerCase()=='publish')));
      await tester.pumpAndSettle();
      expect(api.published.last,{'property_id':0,'day':selectedDate,'meal':meal.$1.toLowerCase(),'closes_at':meal.$2});
      expect(find.byType(TimePickerDialog),findsNothing);
      expect(find.text('Menu (optional)'),findsNothing);
      expect(find.text('Serving from (optional)'),findsNothing);
      expect(find.text('Serving until (optional)'),findsNothing);
    }
    expect(api.published.length,3);
    expect(tester.takeException(),isNull);
    await tester.pumpWidget(const SizedBox.shrink());
  });
}
