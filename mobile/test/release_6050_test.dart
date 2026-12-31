import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:pg_resident/app/controller.dart';
import 'package:pg_resident/core/app_theme.dart';
import 'package:pg_resident/core/navigation_card.dart';
import 'package:pg_resident/core/theme_mode_toggle.dart';
import 'package:pg_resident/features/dashboard/dashboard.dart';
import 'package:pg_resident/features/community/meal_polls.dart';
import 'release_6042_test.dart' as qa;

class ThemeQaController extends AppController {
  ThemeQaController() : super(client: qa.Release6042Api()) {
    data = {
      'profile': {
        'role':'resident', 'name':'QA person', 'tenant':{'name':'QA PG'},
        'preferences':{'appearance':'System'},
      },
    };
  }
  final changes = <String>[];
  bool fail = false;
  @override
  Future<void> updateProfile(Map<String,dynamic> value) async {
    if(fail) throw StateError('Unable to save theme');
    changes.add(value['appearance'] as String);
    data = {...data, 'profile': {...profile, 'preferences':value}};
    notifyListeners();
  }
}

void main() {
  testWidgets('numeric card puts value beside icon and aligned titles below', (tester) async {
    var taps=0;
    await tester.pumpWidget(MaterialApp(home: Scaffold(body: Column(
      children:navigationRows([
        NavigationCard(title:'Resident verification',icon:Icons.badge_outlined,onTap:()=>taps++),
        NavigationCard(title:'My complaints',icon:Icons.handyman_outlined,value:'12',onTap:()=>taps++),
      ],2)))));
    final icon=tester.getCenter(find.byIcon(Icons.handyman_outlined));
    final value=tester.getCenter(find.text('12'));
    final label=tester.getTopLeft(find.text('My complaints'));
    expect(value.dx,greaterThan(icon.dx));
    expect((value.dy-icon.dy).abs(),lessThan(8));
    expect(label.dy,greaterThan(tester.getBottomRight(find.text('12')).dy));
    expect((label.dy-tester.getTopLeft(find.text('Resident verification')).dy).abs(),lessThan(1));
    expect(tester.getSize(find.byType(Card).first).height,tester.getSize(find.byType(Card).last).height);
    await tester.tap(find.text('12'));
    await tester.pumpAndSettle();
    expect(taps,1);
    expect(tester.takeException(),isNull);
  });

  testWidgets('long currency value and increased text size do not overflow',(tester)async{
    await tester.pumpWidget(MaterialApp(home:Scaffold(body:MediaQuery(
      data:const MediaQueryData(textScaler:TextScaler.linear(2)),
      child:Center(child:SizedBox(width:280,child:NavigationCard(
        title:'Rent pending',icon:Icons.schedule,value:'₹12,34,56,789.50',onTap:(){})))))));
    expect(find.text('₹12,34,56,789.50'),findsOneWidget);
    expect(tester.takeException(),isNull);
  });

  testWidgets('resident Explore has eight shortcuts and no redundant Profile card',(tester)async{
    tester.view.devicePixelRatio=1;
    tester.view.physicalSize=const Size(390,900);
    addTearDown(tester.view.resetDevicePixelRatio);
    addTearDown(tester.view.resetPhysicalSize);
    final app=qa.controller('resident');addTearDown(app.dispose);
    await tester.pumpWidget(qa.screen(app,const FeatureMenu()));
    await tester.pumpAndSettle();
    expect(find.text('Profile & settings'),findsNothing);
    expect(find.byType(NavigationCard),findsNWidgets(8));
    for(final title in ['My rent & receipts','My accommodation','Stay Sync Explore','My complaints',
      'Facility outages','Announcements','Food menu','Community chat']){
      expect(find.text(title),findsOneWidget);
    }
    expect(tester.takeException(),isNull);
    await tester.pumpWidget(const SizedBox.shrink());
  });

  testWidgets('sun and moon switch directly and save explicit light or dark mode',(tester)async{
    final app=ThemeQaController();addTearDown(app.dispose);
    tester.binding.platformDispatcher.platformBrightnessTestValue=Brightness.dark;
    addTearDown(tester.binding.platformDispatcher.clearPlatformBrightnessTestValue);
    await tester.pumpWidget(AppScope(controller:app,child:AnimatedBuilder(
      animation:app,builder:(context,child)=>MaterialApp(
        theme:buildPgTheme(),darkTheme:buildPgDarkTheme(),themeMode:app.themeMode,
        home:const Dashboard()))));
    await tester.pumpAndSettle();
    expect(tester.widget<ThemeModeToggle>(find.byType(ThemeModeToggle)).dark,isTrue);
    expect(find.byIcon(Icons.palette_outlined),findsNothing);
    await tester.tap(find.byType(ThemeModeToggle));
    await tester.pumpAndSettle();
    expect(app.changes,['Light']);
    expect(tester.widget<ThemeModeToggle>(find.byType(ThemeModeToggle)).dark,isFalse);
    expect(find.byType(PopupMenuButton<String>),findsNothing);
    await tester.tap(find.byType(ThemeModeToggle));
    await tester.pumpAndSettle();
    expect(app.changes,['Light','Dark']);
    expect(tester.widget<ThemeModeToggle>(find.byType(ThemeModeToggle)).dark,isTrue);
    app.fail=true;
    await tester.tap(find.byType(ThemeModeToggle));
    await tester.pumpAndSettle();
    expect(app.changes,['Light','Dark']);
    expect(tester.widget<ThemeModeToggle>(find.byType(ThemeModeToggle)).dark,isTrue);
    expect(tester.takeException(),isNull);
    await tester.pumpWidget(const SizedBox.shrink());
  });

  testWidgets('owners can reach Food menu from Food polls',(tester)async{
    final app=qa.controller('owner');addTearDown(app.dispose);
    await tester.pumpWidget(qa.screen(app,const MealPollsPage()));
    await tester.pumpAndSettle();
    expect(find.text('Manage food menu'),findsOneWidget);
    await tester.tap(find.text('Manage food menu'));
    await tester.pumpAndSettle();
    expect(find.text('Food menu'),findsOneWidget);
    expect(find.text('Set daily menu'),findsOneWidget);
    Navigator.of(tester.element(find.text('Food menu'))).pop();
    await tester.pumpAndSettle();
    expect(find.text('Manage food menu'),findsOneWidget);
    expect(tester.takeException(),isNull);
    await tester.pumpWidget(const SizedBox.shrink());
  });
}
