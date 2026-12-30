import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:pg_resident/app/controller.dart';
import 'package:pg_resident/core/api_client.dart';
import 'package:pg_resident/core/app_theme.dart';
import 'package:pg_resident/features/account/identity_proof.dart';
import 'package:pg_resident/features/dashboard/dashboard.dart';
import 'package:pg_resident/features/management/short_stay.dart';

class Release6041Api extends ApiClient {
  Release6041Api():super(baseUrl:'https://qa.example.test');
  Map<String,dynamic>? rates;
  @override
  Future<dynamic> request(String path,{String method='GET',Map<String,dynamic>? body}) async {
    if(path=='/identity/proofs/me')return [];
    if(path=='/identity/portrait/me')return null;
    if(path=='/v3/short-stay/properties/0/rates'&&method=='PUT'){
      rates=Map<String,dynamic>.from(body!);
      return {'ok':true};
    }
    if(path=='/v3/short-stay/rooms')return {
      'platform_enabled':true,
      'properties':[{'property_id':0,'property_name':'QA PG','settings':rates}],
      'rooms':[{'room_id':1,'room_name':'201','property_id':0,'property_name':'QA PG',
        'beds':6,'monthly_occupied':true,'monthly_occupied_beds':4,'automatic':rates!=null,
        'settings':rates==null?null:{...rates!,'available_beds_today':2}}],
    };
    if(path=='/v3/short-stay/bookings')return [];
    return {};
  }
}

AppController controller(Release6041Api api,String role)=>AppController(client:api)..data={
  'profile':{'id':1,'role':role,'name':'QA user','tenant':{'id':1,'name':'QA PG'}},
  'properties':[{'id':0,'name':'QA PG'}],
  'accommodation':{'property_id':0,'property':'QA PG'},
};
Widget mount(AppController c,Widget home)=>AppScope(controller:c,child:MaterialApp(theme:buildPgTheme(),home:home));

void main(){
  testWidgets('verification uses one photo upload action with source choices',(tester)async{
    final app=controller(Release6041Api(),'resident');
    addTearDown(app.dispose);
    await tester.pumpWidget(mount(app,const IdentityProofPage()));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.text('Upload photo'));
    await tester.tap(find.text('Upload photo'));
    await tester.pumpAndSettle();
    expect(find.text('Camera'),findsOneWidget);
    expect(find.text('Gallery'),findsOneWidget);
    expect(find.text('Image file'),findsOneWidget);
    Navigator.of(tester.element(find.text('Camera'))).pop();
    await tester.pumpAndSettle();
    await tester.pumpWidget(const SizedBox.shrink());
  });
  testWidgets('resident Explore shows two cards in the first row',(tester)async{
    final app=controller(Release6041Api(),'resident');
    addTearDown(app.dispose);
    tester.view.devicePixelRatio=1;
    tester.view.physicalSize=const Size(390,844);
    addTearDown(tester.view.resetDevicePixelRatio);
    addTearDown(tester.view.resetPhysicalSize);
    await tester.pumpWidget(mount(app,const FeatureMenu()));
    await tester.pumpAndSettle();
    final a=tester.getTopLeft(find.text('My rent & receipts'));
    final b=tester.getTopLeft(find.text('My accommodation'));
    expect(b.dx,greaterThan(a.dx));
    expect(a.dy,b.dy);
    expect(tester.takeException(),isNull);
    await tester.pumpWidget(const SizedBox.shrink());
  });
  testWidgets('short stays save one property nightly rate and show automatic vacancies',(tester)async{
    final api=Release6041Api();
    final app=controller(api,'owner');
    addTearDown(app.dispose);
    await tester.pumpWidget(mount(app,const ShortStayOwnerPage()));
    await tester.pumpAndSettle();
    await tester.tap(find.byType(DropdownButtonFormField<int>));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Availability').last);
    await tester.pumpAndSettle();
    final rateButton = find.text('Set property rate');
    final verticalScroll = find.byWidgetPredicate(
      (widget) => widget is Scrollable &&
          widget.axisDirection == AxisDirection.down &&
          widget.physics is! NeverScrollableScrollPhysics,
    ).hitTestable();
    expect(verticalScroll, findsOneWidget);
    await tester.scrollUntilVisible(
      rateButton,
      100,
      scrollable: verticalScroll,
      maxScrolls: 30,
    );
    await tester.pumpAndSettle();
    expect(rateButton, findsOneWidget);
    await tester.tap(find.text('Set property rate'));
    await tester.pumpAndSettle();
    await tester.enterText(find.widgetWithText(TextField,'Nightly rate per bed (₹)'),'450');
    await tester.tap(find.text('Save rates'));
    await tester.pumpAndSettle();
    expect(api.rates?['nightly'],45000);
    expect(api.rates?.containsKey('capacity'),isFalse);
    await tester.ensureVisible(find.text('2 free'));
    expect(find.text('2 free'),findsOneWidget);
    expect(tester.takeException(),isNull);
    await tester.pumpWidget(const SizedBox.shrink());
  });
}
