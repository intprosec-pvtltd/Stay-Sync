import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:pg_resident/features/subscription/owner_subscription_page.dart';

Map<String,dynamic> fixture(int count,{bool needsProfile=false})=>{
 'current_period':'2026-12','current_covered':false,'billable_residents':count,'billable_owners':0,'billable_users':count,
 'pricing':{'tax_enabled':needsProfile,'prices_include_tax':false},'upi':{'enabled':false},
 'estimate':{'amount_cents':count*3422,'subtotal_cents':count*2900,'gst_cents':count*522,'profile_required':needsProfile,'custom_required':false,'resident_rate_cents':count==0?0:2900},
 'plans':[{'id':'starter','name':'Starter','min_residents':1,'max_residents':60,'rate_cents':2900,'features':['Property management']}],
 'entitlement':{'status':'pending','trial_days':15},'billing_profile':null,'invoices':[],'payments':[]
};
void main(){
 testWidgets('enabled corporate account opens issued invoice QR after confirmation',(tester) async{
  final requests=<String>[];
  // Pixel PNG used only as an image-decoder fixture; never a merchant QR.
  const pixel='data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGP4//8/AAX+Av4N70a4AAAAAElFTkSuQmCC';
  final result=fixture(1)
    ..['upi']={'enabled':true,'upi_id':'qa@invalid','payee':'QA only','account_qr':pixel}
    ..['invoices']=[{'id':'qa-invoice','period':'2026-12','status':'unpaid','amount_cents':2900}];
  final client=MockClient((r) async{
    requests.add('${r.method} ${r.url.path}');
    if(r.url.path.endsWith('/me/direct-order/qa-invoice'))return http.Response(jsonEncode({
      'amount_cents':2900,'upi_id':'qa@invalid','payee':'QA only','qr_data':pixel,
    }),200);
    return http.Response(jsonEncode(result),200);
  });
  addTearDown(client.close);
  await tester.pumpWidget(MaterialApp(home:OwnerSubscriptionPage(apiBase:'http://qa.test',bearerToken:'test',client:client)));
  await tester.pumpAndSettle();
  expect(requests.where((r)=>r.contains('/direct-order/')),isEmpty);
  await tester.tap(find.text('Continue payment'));await tester.pumpAndSettle();
  await tester.tap(find.text('Pay now'));await tester.pumpAndSettle();
  await tester.scrollUntilVisible(find.text('Scan and pay ₹29.00'),120,scrollable:find.byType(Scrollable).first);
  expect(find.text('Scan and pay ₹29.00'),findsOneWidget);
  expect(requests,contains('POST /api/owner-subscriptions/me/direct-order/qa-invoice'));
  expect(requests.where((r)=>r.contains('/me/invoice/')),isEmpty);
 });

 testWidgets('zero residents show no amount due or payment action',(tester) async{
  final client=MockClient((_) async=>http.Response(jsonEncode(fixture(0)),200));
  addTearDown(client.close);
  await tester.pumpWidget(MaterialApp(home:OwnerSubscriptionPage(apiBase:'http://qa.test',bearerToken:'test',client:client)));
  await tester.pumpAndSettle();
  expect(find.text('₹29.00 / person'),findsNothing);
  expect(find.text('Active billable residents'),findsOneWidget);
  expect(find.text('0'),findsOneWidget);
  expect(find.text('Continue to payment'),findsNothing);
  expect(tester.takeException(),isNull);
 });
 testWidgets('empty billing profile cannot be posted',(tester) async{
  int writes=0;
  final client=MockClient((r) async{if(r.method=='POST')writes++;return http.Response(jsonEncode(fixture(2,needsProfile:true)),200);});
  addTearDown(client.close);
  await tester.pumpWidget(MaterialApp(home:OwnerSubscriptionPage(apiBase:'http://qa.test',bearerToken:'test',client:client)));
  await tester.pumpAndSettle();
  await tester.tap(find.text('Renew subscription'));await tester.pumpAndSettle();
  await tester.scrollUntilVisible(find.widgetWithText(FilledButton,'Add invoice details'),150,scrollable:find.byType(Scrollable).first);
  await tester.ensureVisible(find.widgetWithText(FilledButton,'Add invoice details'));
  await tester.pumpAndSettle();
  await tester.tap(find.widgetWithText(FilledButton,'Add invoice details'));
  await tester.pumpAndSettle();
  await tester.tap(find.widgetWithText(FilledButton,'Save'));
  await tester.pumpAndSettle();
  expect(writes,0);expect(find.text('Enter your name'),findsOneWidget);
  expect(tester.takeException(),isNull);
 });
 testWidgets('validation failure does not render raw exception or false price',(tester) async{
  final client=MockClient((_) async=>http.Response(jsonEncode({'detail':[{'type':'string_too_short','msg':'String should have at least 2 characters'}]}),422));
  addTearDown(client.close);
  await tester.pumpWidget(MaterialApp(home:OwnerSubscriptionPage(apiBase:'http://qa.test',bearerToken:'test',client:client)));
  await tester.pumpAndSettle();
  expect(find.text('Please check your billing details and try again.'),findsOneWidget);
  expect(find.textContaining('string_too_short'),findsNothing);
  expect(find.textContaining('₹0.00'),findsNothing);
 });
}
