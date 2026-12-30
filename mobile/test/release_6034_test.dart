import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:pg_resident/features/subscription/owner_subscription_page.dart';

void main() {
  testWidgets('owner sees total only; component charge calculation remains in backend', (tester) async {
    tester.view.devicePixelRatio = 1;
    tester.view.physicalSize = const Size(480, 1600);
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final result = {
      'current_period':'2026-12','current_covered':false,
      'billable_owners':1,'billable_residents':10,'billable_users':11,
      'pricing':{'tax_enabled':true,'prices_include_tax':false},
      'upi':{'enabled':false},
      'estimate':{
        'owners':1,'residents':10,'months':1,
        'owner_rate_cents':2900,'resident_rate_cents':2900,
        'owner_charge_cents':2900,'resident_charge_cents':29000,
        'gross_cents':31900,'discount_cents':0,
        'subtotal_cents':31900,'gst_cents':5742,'amount_cents':37642,
        'profile_required':false,'supplier_required':false,'custom_required':false,
      },
      'plans':[{'id':'starter','name':'Starter','min_residents':1,'max_residents':60,'rate_cents':2900,'features':['Property management']}],
      'entitlement':{'status':'trial_active','days_remaining':5},
      'billing_profile':{},'invoices':[],'payments':[],
    };
    final client=MockClient((_) async=>http.Response(jsonEncode(result),200));
    addTearDown(client.close);
    await tester.pumpWidget(MaterialApp(home:OwnerSubscriptionPage(apiBase:'http://qa.test',bearerToken:'test',client:client)));
    await tester.pumpAndSettle();
    expect(find.text('Owners (1 × ₹29.00)'),findsNothing);
    expect(find.text('Residents (10 × ₹29.00)'),findsNothing);
    expect(find.text('₹290.00'),findsNothing);
    expect(find.text('Subtotal before GST'),findsNothing);
    expect(find.text('₹319.00'),findsNothing);
    expect(find.text('GST (18%)'),findsNothing);
    expect(find.text('₹57.42'),findsNothing);
    expect(find.text('₹376.42'),findsNothing);
    await tester.tap(find.text('Renew subscription'));
    await tester.pumpAndSettle();
    expect(find.text('₹376.42'),findsOneWidget);
    expect(tester.takeException(),isNull);
  });
}
