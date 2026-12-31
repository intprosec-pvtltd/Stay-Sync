import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:pg_resident/app/controller.dart';
import 'package:pg_resident/core/design.dart';
import 'package:pg_resident/core/navigation_card.dart';
import 'package:pg_resident/features/dashboard/dashboard.dart';
import 'package:pg_resident/features/finance/finance.dart';
import 'package:pg_resident/features/management/entity_form.dart';
import 'package:pg_resident/features/management/property_onboarding.dart';
import 'widget_test.dart' as fixtures;

Widget wrap(AppController app, Widget child)=>AppScope(controller:app,child:MaterialApp(home:child));
void main(){
  test('verified owners require incomplete primary property setup',(){
    final app=fixtures.controller('owner');addTearDown(app.dispose);
    (app.data['profile'] as Map)['verified_login_phone']='+919876500987';
    expect(needsPropertyOnboarding(app),isTrue);
    (app.data['properties'][0] as Map)['floor_count']=0;
    expect(needsPropertyOnboarding(app),isFalse);
  });
  testWidgets('resident directory uses responsive feature cards',(tester)async{
    final app=fixtures.controller('resident');addTearDown(app.dispose);
    await tester.pumpWidget(wrap(app,const FeatureMenu()));
    expect(find.text('My PG Life'),findsOneWidget);
    expect(find.widgetWithText(NavigationCard, 'My rent & receipts'), findsOneWidget);
    expect(find.widgetWithText(NavigationCard, 'My accommodation'), findsOneWidget);
    final rent = tester.getTopLeft(find.text('My rent & receipts'));
    final accommodation = tester.getTopLeft(find.text('My accommodation'));
    expect(accommodation.dx, greaterThan(rent.dx));
    expect(rent.dy, accommodation.dy);
    expect(tester.takeException(), isNull);
  });
  testWidgets('rent has compact filter and two separate payment actions',(tester)async{
    tester.view.devicePixelRatio=1;tester.view.physicalSize=const Size(390,1200);addTearDown(tester.view.resetPhysicalSize);addTearDown(tester.view.resetDevicePixelRatio);
    final app=fixtures.controller('resident');addTearDown(app.dispose);
    await tester.pumpWidget(wrap(app,const RentPage()));
    expect(find.byType(CompactFilter<String>),findsOneWidget);
    expect(find.text('Pay now'),findsOneWidget);
    expect(find.text('Submit payment proof'),findsOneWidget);
  });
  testWidgets('room floor dropdown is limited by selected property',(tester)async{
    final app=fixtures.controller('owner');addTearDown(app.dispose);
    (app.data['properties'][0] as Map)['floor_count']=2;
    app.selectProperty(0);
    await tester.pumpWidget(wrap(app,const EntityForm(kind:'room')));
    final dropdown=find.byType(DropdownButtonFormField<String>);
    final field=tester.widget<DropdownButtonFormField<String>>(dropdown);
    expect(field.initialValue,'Ground');
    await tester.tap(dropdown);await tester.pumpAndSettle();
    expect(find.text('Floor 2'),findsOneWidget);
    expect(find.text('Floor 3'),findsNothing);
  });
}
