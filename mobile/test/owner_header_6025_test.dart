import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:pg_resident/app/controller.dart';
import 'package:pg_resident/app/router.dart';
import 'package:pg_resident/core/app_theme.dart';
import 'package:pg_resident/core/design.dart';
import 'package:pg_resident/features/account/account.dart';
import 'package:pg_resident/features/dashboard/dashboard.dart';
import 'widget_test.dart' as fixtures;

void main() {
  test('owner joining-code destination is no longer registered', () {
    expect(ownerRoutes.contains('joiningCode'), isFalse);
    expect(pageFor('joiningCode'), isA<HelpPage>());
  });

  testWidgets('owner Manage menu omits joining code but keeps residents', (tester) async {
    tester.view.physicalSize = const Size(420, 1400);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final app = fixtures.controller('owner');
    addTearDown(app.dispose);
    await tester.pumpWidget(AppScope(controller: app,
      child: MaterialApp(theme: buildPgTheme(), home: const FeatureMenu())));
    expect(find.text('Resident joining code'), findsNothing);
    expect(find.text('Residents'), findsOneWidget);
  });

  for (final dark in [false, true]) {
    testWidgets('shared header and notification contrast (${dark ? 'dark' : 'light'})', (tester) async {
      final app = fixtures.controller('owner');
      addTearDown(app.dispose);
      app.data['notifications'] = [{'id': 1, 'read': false}];
      final theme = dark ? buildPgDarkTheme() : buildPgTheme();
      await tester.pumpWidget(AppScope(controller: app,
        child: MaterialApp(theme: theme, home: const PageBody(title: 'Add room', children: []))));
      final bar = tester.widget<AppBar>(find.byType(AppBar));
      final background = bar.backgroundColor ?? theme.appBarTheme.backgroundColor!;
      final foreground = theme.appBarTheme.foregroundColor!;
      expect(background, dark ? theme.colorScheme.surface : plum);
      expect(foreground.computeLuminance(), greaterThan(background.computeLuminance()));
      expect((foreground.computeLuminance() + .05) / (background.computeLuminance() + .05), greaterThanOrEqualTo(4.5));
      expect(theme.appBarTheme.systemOverlayStyle!.statusBarIconBrightness, Brightness.light);
      expect(find.byTooltip('1 unread notifications'), findsOneWidget);
      expect(find.byIcon(Icons.notifications_none_outlined), findsOneWidget);
      expect(tester.takeException(), isNull);
    });
  }
}
