import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:pg_resident/core/app_theme.dart';
import 'package:pg_resident/core/design.dart';

void main() {
  for(final dark in [false,true]) {
    testWidgets('Support introduction fits a narrow screen (${dark?'dark':'light'})',(tester) async {
      tester.view.physicalSize=const Size(320,650);
      tester.view.devicePixelRatio=1;
      addTearDown(() {tester.view.resetPhysicalSize();tester.view.resetDevicePixelRatio();});
      var pressed=false;
      await tester.pumpWidget(MaterialApp(theme:dark?buildPgDarkTheme():buildPgTheme(),home:Scaffold(body:SafeArea(child:SingleChildScrollView(padding:const EdgeInsets.all(18),child:WorkspaceIntro(icon:Icons.shield_outlined,title:'You control access',description:'Authorize a temporary support session and revoke access at any time.',child:FilledButton(onPressed:()=>pressed=true,child:const Text('Generate support code'))))))));
      expect(find.text('You control access'),findsOneWidget);
      expect(find.text('Generate support code'),findsOneWidget);
      await tester.tap(find.text('Generate support code'));
      expect(pressed,isTrue);
      expect(tester.takeException(),isNull);
    });
  }
}
