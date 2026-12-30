import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:pg_resident/app/controller.dart';
import 'package:pg_resident/core/app_theme.dart';
import 'package:pg_resident/features/dashboard/dashboard.dart';
import 'package:pg_resident/features/management/management.dart';
import 'package:pg_resident/features/finance/finance.dart';
import 'widget_test.dart' as fixtures;

Widget wrap(AppController app, Widget child)=>AppScope(controller:app,
  child:MaterialApp(theme:buildPgTheme(),home:child));
void main(){
  testWidgets('Owner home has a matching header and requested card order',(tester)async{
    tester.view.devicePixelRatio=1;
    tester.view.physicalSize=const Size(450,1500);
    addTearDown(tester.view.resetDevicePixelRatio);
    addTearDown(tester.view.resetPhysicalSize);
    final app=fixtures.controller('owner');
    addTearDown(app.dispose);
    await tester.pumpWidget(wrap(app,const Dashboard()));
    final scaffold=tester.widget<Scaffold>(find.byType(Scaffold).first);
    final header=tester.widget<AppBar>(find.byType(AppBar).first);
    expect(header.backgroundColor,scaffold.backgroundColor);
    expect(find.textContaining('YOUR PORTFOLIO'),findsNothing);
    final a=tester.getTopLeft(find.text('Manage properties')).dy;
    final b=tester.getTopLeft(find.text('My Subscription')).dy;
    final c=tester.getTopLeft(find.text('Property reviews')).dy;
    expect(a,b);
    expect(b,lessThan(c));
    expect(tester.getTopLeft(find.text('Manage properties')).dx,lessThan(tester.getTopLeft(find.text('My Subscription')).dx));
  });

  testWidgets('Manage has a themed top header and notification counter',(tester)async{
    final app=fixtures.controller('owner');
    addTearDown(app.dispose);
    app.data['notifications']=[{'id':1,'read':false}];
    await tester.pumpWidget(wrap(app,const FeatureMenu()));
    expect(find.byType(AppBar),findsOneWidget);
    expect(find.text('Manage'),findsOneWidget);
    expect(find.byTooltip('1 unread notifications'),findsOneWidget);
    expect(tester.takeException(),isNull);
  });
  testWidgets('Owner can confirm deletion of a secondary property; legacy archive action is gone',(tester)async{
    tester.view.devicePixelRatio=1;
    tester.view.physicalSize=const Size(450,1500);
    addTearDown(tester.view.resetDevicePixelRatio);
    addTearDown(tester.view.resetPhysicalSize);
    final app=fixtures.controller('owner');
    addTearDown(app.dispose);
    (app.data['properties'] as List).add({'id':42,'name':'Extra PG','city':'Bengaluru',
      'address':'Test address','upi':'','archived':true});
    await tester.pumpWidget(wrap(app,const PropertyDetailPage(id:42)));
    expect(find.text('Archive property'),findsNothing);
    expect(find.text('Restore property'),findsNothing);
    expect(find.text('UPI · Not configured'),findsOneWidget);
    await tester.ensureVisible(find.text('Delete property'));
    await tester.tap(find.text('Delete property'));
    await tester.pumpAndSettle();
    expect(find.textContaining('Permanently delete'),findsOneWidget);
    await tester.tap(find.text('Cancel'));
    await tester.pumpAndSettle();
    expect(find.byType(PropertyDetailPage),findsOneWidget);
  });
  for(final status in ['trial_active','paid']){
    testWidgets('UPI setup is visible during $status',(tester)async{
      final app=fixtures.controller('owner');
      addTearDown(app.dispose);
      app.trial={'status':status};
      await tester.pumpWidget(wrap(app,const PaymentMethodsPage()));
      expect(find.text('UPI ID'),findsOneWidget);
      expect(find.text('Not configured'),findsOneWidget);
      expect(tester.takeException(),isNull);
    });
  }
}
