import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:pg_resident/app/controller.dart';
import 'package:pg_resident/core/api_client.dart';
import 'package:pg_resident/core/design.dart';
import 'package:pg_resident/features/account/change_login_mobile.dart';
import 'package:pg_resident/features/dashboard/dashboard.dart';
import 'package:pg_resident/features/dashboard/home_tour.dart';
import 'widget_test.dart' as fixtures;

class ChangeApi extends ApiClient {
  final requests = <Map<String, dynamic>>[];
  @override
  Future<dynamic> request(String path, {String method = 'GET', Map<String, dynamic>? body}) async {
    requests.add({'path': path, 'method': method, ...?body});
    if (path.endsWith('/confirm')) {
      return {'ok': true, 'login_phone': '+919876500432'};
    }
    return {'ok': true};
  }
}

class ChangeController extends AppController {
  ChangeController({required super.client});
  String? oldNumber, newNumber;
  Object? changedAccount;
  @override
  Future<void> completeLoginMobileChange(String old, String next, {required Object? accountId}) async {
    oldNumber = old;
    newNumber = next;
    changedAccount = accountId;
  }
}

void main() {
  setUp(() => SharedPreferences.setMockInitialValues({}));
  testWidgets('flag shares notification header, brand centered', (tester) async {
    tester.view.devicePixelRatio = 1;
    tester.view.physicalSize = const Size(360, 720);
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final app = fixtures.controller('owner');
    addTearDown(app.dispose);
    await tester.pumpWidget(AppScope(controller: app, child: const MaterialApp(home: Dashboard())));
    await tester.pumpAndSettle();
    final flag = tester.getCenter(find.byTooltip('Home tour'));
    final bell = tester.getCenter(find.byTooltip('Notifications'));
    expect(flag.dy, closeTo(bell.dy, 1));
    expect(flag.dx, lessThan(bell.dx));
    expect(tester.getCenter(find.byType(OfficialBrand)).dx, closeTo(180, 2));
    await tester.pumpWidget(const SizedBox.shrink());
  });

  testWidgets('tour bubble appears next to target with compact controls', (tester) async {
    tester.view.devicePixelRatio = 1;
    tester.view.physicalSize = const Size(360, 720);
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final key = GlobalKey();
    await tester.pumpWidget(MaterialApp(home: Scaffold(body: Builder(builder: (context) =>
      Column(children: [
        Align(alignment: Alignment.topCenter, child: Icon(Icons.notifications, key: key, size: 40)),
        TextButton(onPressed: () => presentHomeTour(context, [
          TourStep(key, 'Notifications', 'Read your alerts.'),
          TourStep(key, 'More', 'Other alerts.'),
        ]), child: const Text('Start')),
      ]),
    ))));
    final target = tester.getRect(find.byKey(key));
    await tester.tap(find.text('Start'));
    await tester.pumpAndSettle();
    final panel = tester.getRect(find.byKey(const ValueKey('home-tour-panel')));
    expect(panel.top, greaterThanOrEqualTo(target.bottom));
    expect(panel.top - target.bottom, lessThan(40));
    expect(panel.bottom, lessThan(720));
    final next = find.widgetWithText(FilledButton, 'Next');
    expect(next.hitTestable(), findsOneWidget);
    expect(tester.getSize(next).width, lessThan(panel.width / 2));
    await tester.tap(next);
    await tester.pumpAndSettle();
    expect(find.text('Back').hitTestable(), findsOneWidget);
    await tester.tap(find.text('Skip'));
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('home-tour-panel')), findsNothing);
  });

  testWidgets('change login mobile requests OTP then uses confirmed number', (tester) async {
    final api = ChangeApi();
    final app = ChangeController(client: api)
      ..data = {'profile': {'id': 17, 'role': 'owner', 'login_phone': '+919876500431',
        'verified_login_phone': '+919876500431', 'tenant': {'id': 1}}};
    addTearDown(app.dispose);
    await tester.pumpWidget(AppScope(controller: app, child: const MaterialApp(home: ChangeLoginMobilePage())));
    final fields = find.byType(TextFormField);
    await tester.enterText(fields.at(0), '9876500432');
    await tester.enterText(fields.at(1), 'CurrentPassword123!');
    await tester.tap(find.text('Send verification code'));
    await tester.pumpAndSettle();
    expect(api.requests.single['path'], '/v3/phone/change/request');
    expect(app.newNumber, isNull);
    await tester.enterText(find.byType(TextFormField), '123456');
    await tester.tap(find.text('Verify code'));
    await tester.pumpAndSettle();
    expect(api.requests.last['path'], '/v3/phone/change/confirm');
    expect(api.requests.last['code'], '123456');
    expect(app.oldNumber, '+919876500431');
    expect(app.newNumber, '+919876500432');
    expect(app.changedAccount, 17);
    await tester.pumpWidget(const SizedBox.shrink());
  });
}
