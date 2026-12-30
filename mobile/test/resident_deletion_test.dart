import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:pg_resident/app/controller.dart';
import 'package:pg_resident/core/api_client.dart';
import 'package:pg_resident/features/management/management.dart';

class ResidentApi extends ApiClient {
  ResidentApi({this.eligible = true, this.historyRetained = false});

  final bool eligible;
  final bool historyRetained;
  final data = <String, dynamic>{
    'profile': {'id': 1, 'role': 'owner', 'tenant': {'id': 1}},
    'residents': [
      {'id': 7, 'name': 'QA Resident', 'email': 'qa@example.test', 'login_phone': '+919876543210', 'room': '101'},
    ],
  };
  int deletes = 0;

  @override
  Future<dynamic> request(String path, {
    String method = 'GET',
    Map<String, dynamic>? body,
  }) async {
    if (path == '/v3/residents/7/deletion-review') return {'eligible': eligible, 'history_retained': historyRetained};
    if (path == '/v3/residents/7' && method == 'DELETE') {
      expect(body, {'confirm_phone': '+919876543210'});
      deletes++;
      data['residents'] = [];
      return {'deleted': true};
    }
    if (path == '/v3/state') return data;
    return <String, dynamic>{};
  }
}

Future<void> showResidents(WidgetTester tester, ResidentApi api) async {
  final controller = AppController(client: api)..data = Map.of(api.data);
  await tester.pumpWidget(
    AppScope(controller: controller, child: const MaterialApp(home: ResidentsPage())),
  );
  await tester.tap(find.byTooltip('Actions for QA Resident'));
  await tester.pumpAndSettle();
  await tester.tap(find.text('Remove resident'));
  await tester.pumpAndSettle();
}

void main() {
  testWidgets('Owner confirms the login mobile before permanent deletion', (tester) async {
    final api = ResidentApi();
    await showResidents(tester, api);
    final confirm = find.widgetWithText(TextButton, 'Delete permanently');
    final email = find.widgetWithText(TextField, 'Resident mobile number');
    expect(tester.widget<TextButton>(confirm).onPressed, isNull);
    await tester.enterText(email, '+919876543211');
    await tester.pump();
    expect(tester.widget<TextButton>(confirm).onPressed, isNull);
    await tester.enterText(email, '+919876543210');
    await tester.pump();
    await tester.tap(confirm);
    await tester.pumpAndSettle();
    expect(api.deletes, 1);
    expect(find.text('No matching residents.'), findsOneWidget);
  });

  testWidgets('Ineligible resident stops removal before confirmation', (tester) async {
    final api = ResidentApi(eligible: false);
    await showResidents(tester, api);
    expect(find.text('This resident cannot be removed. Contact support if the issue persists.'), findsOneWidget);
    expect(find.text('Remove resident?'), findsNothing);
    expect(api.deletes, 0);
  });

  testWidgets('Owner can remove resident with retained history', (tester) async {
    final api = ResidentApi(historyRetained: true);
    await showResidents(tester, api);

    expect(find.text('Remove resident?'), findsOneWidget);

    final email = find.widgetWithText(TextField, 'Resident mobile number');
    final confirm = find.widgetWithText(TextButton, 'Delete permanently');

    expect(tester.widget<TextButton>(confirm).onPressed, isNull);

    await tester.enterText(email, '+919876543210');
    await tester.pump();

    await tester.tap(confirm);
    await tester.pumpAndSettle();

    expect(api.deletes, 1);
    expect(find.text('No matching residents.'), findsOneWidget);
  });
}
