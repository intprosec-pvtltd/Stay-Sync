import 'dart:convert';
import 'package:flutter/foundation.dart' as foundation;
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:pg_resident/features/subscription/owner_subscription_page.dart';

void main() {
  testWidgets('iOS shows existing access, no software subscription checkout',
      (tester) async {
    final requests = <String>[];
    final client = MockClient((request) async {
      requests.add('${request.method} ${request.url.path}');
      return http.Response(jsonEncode({
        'billable_residents': 12, 'billable_owners': 1, 'billable_users': 13,
        'entitlement': {'status': 'paid', 'paid_until': '2027-01-31'},
        'invoices': [
          {'id': 'due', 'period': '2027-02', 'status': 'unpaid', 'amount_cents': 34800},
          {'id': 'paid', 'period': '2027-01', 'status': 'paid', 'amount_cents': 34800},
        ],
        'upi': {'enabled': true},
      }), 200);
    });
    addTearDown(client.close);
    await tester.pumpWidget(MaterialApp(home: OwnerSubscriptionPage(
      apiBase: 'https://qa.test', bearerToken: 'test', client: client,
    )));
    await tester.pumpAndSettle();
    expect(find.text('Active'), findsOneWidget);
    expect(find.text('Access until 2027-01-31'), findsOneWidget);
    expect(find.text('Paid invoice history'), findsOneWidget);
    expect(find.text('2027-01 · Paid'), findsOneWidget);
    expect(find.textContaining('2027-02'), findsNothing);
    expect(find.text('Pay now'), findsNothing);
    expect(find.text('Continue to payment'), findsNothing);
    expect(find.text('Compare plans'), findsNothing);
    expect(requests, ['GET /api/owner-subscriptions/me']);
    expect(tester.takeException(), isNull);
  }, variant: const TargetPlatformVariant({foundation.TargetPlatform.iOS}));
}
