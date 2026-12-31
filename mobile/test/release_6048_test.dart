import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:pg_resident/core/navigation_card.dart';
import 'package:pg_resident/features/management/management.dart';
import 'package:pg_resident/features/dashboard/dashboard.dart';
import 'release_6042_test.dart' as qa;

void main() {
  testWidgets('Navigation cards remain equal height, clickable and arrow-free', (tester) async {
    var tapped=0;
    await tester.pumpWidget(MaterialApp(home:Scaffold(body:Column(children:navigationRows([
      NavigationCard(title:'Resident verification',icon:Icons.badge_outlined,onTap:()=>tapped++),
      NavigationCard(title:'My complaints',icon:Icons.handyman_outlined,value:'0',minimumHeight:130,onTap:()=>tapped++),
    ],2)))));
    final cards=find.byType(Card);
    expect(cards,findsNWidgets(2));
    expect(tester.getSize(cards.first).height,tester.getSize(cards.last).height);
    expect(find.byIcon(Icons.arrow_outward),findsNothing);
    await tester.tap(find.text('Resident verification'));
    await tester.pumpAndSettle();
    expect(tapped,1);
    expect(tester.takeException(),isNull);
  });
  testWidgets('Due day picker confirms the selected day', (tester) async {
    int? selected;
    await tester.pumpWidget(MaterialApp(home:Scaffold(body:Builder(builder:(context)=>TextButton(
      onPressed:()async{selected=await showDialog<int>(context:context,builder:(_)=>const RentDayDialog(selected:1));},
      child:const Text('Select'))))));
    await tester.tap(find.text('Select'));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.text('31'));
    await tester.tap(find.text('31'));
    await tester.tap(find.text('Confirm'));
    await tester.pumpAndSettle();
    expect(selected,31);
  });
  testWidgets('Home shows theme control, SyncMate and full-width Explore shortcut', (tester) async {
    tester.view.devicePixelRatio=1;
    tester.view.physicalSize=const Size(390,1700);
    addTearDown(tester.view.resetDevicePixelRatio);
    addTearDown(tester.view.resetPhysicalSize);
    final app=qa.controller('resident');
    addTearDown(app.dispose);
    await tester.pumpWidget(qa.screen(app,const Dashboard()));
    await tester.pumpAndSettle();
    expect(find.byTooltip('App theme'),findsOneWidget);
    expect(find.byTooltip('SyncMate'),findsOneWidget);
    expect(find.text('Find your next stay'),findsNothing);
    final explore=find.widgetWithText(NavigationCard,'Stay Sync Explore');
    expect(explore,findsOneWidget);
    final community=find.widgetWithText(NavigationCard,'Community');
    expect(tester.getSize(explore).width,greaterThan(tester.getSize(community).width));
    expect(find.byIcon(Icons.arrow_outward),findsNothing);
    expect(tester.takeException(),isNull);
    await tester.pumpWidget(const SizedBox.shrink());
  });
}
