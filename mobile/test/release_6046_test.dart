import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:pg_resident/app/controller.dart';
import 'package:pg_resident/core/api_client.dart';
import 'package:pg_resident/core/app_theme.dart';
import 'package:pg_resident/features/management/resident_bulk.dart';
import 'package:pg_resident/features/management/resident_deposits.dart';

class Release6046Api extends ApiClient {
  @override
  Future<dynamic> request(String path,{String method='GET',Map<String,dynamic>? body}) async {
    if(path=='/v3/resident-deposits')return [
      {'resident_id':100,'resident_name':'QA resident','required_paise':800000,'collected_paise':800000,'held_paise':500000,'outstanding_paise':0,'refunded_paise':300000,'entries':<dynamic>[]},
    ];
    if(path=='/v3/resident-import/template')return {'columns':['name','phone','property_id','room','bed','monthly_rent'],'properties':[{'id':0,'name':'QA PG'}],'sms_configured':false};
    if(path=='/v3/resident-import/invitations')return [];
    return {};
  }
}
void main(){
  for(final role in ['owner','resident']){
    testWidgets('$role security deposit ledger has appropriate permissions',(tester)async{
      tester.view.devicePixelRatio=1;tester.view.physicalSize=const Size(390,1100);
      addTearDown(tester.view.resetDevicePixelRatio);addTearDown(tester.view.resetPhysicalSize);
      final app=AppController(client:Release6046Api())..data={'profile':{'id':100,'role':role,'name':'QA','tenant':{'id':1}},'properties':<dynamic>[]};
      addTearDown(app.dispose);
      await tester.pumpWidget(AppScope(controller:app,child:MaterialApp(theme:buildPgTheme(),home:const ResidentDepositsPage())));
      await tester.pumpAndSettle();
      expect(find.text('Deposit held'),findsOneWidget);
      expect(find.text('Refunded'),findsOneWidget);
      expect(find.text('Record refund'),role=='owner'?findsOneWidget:findsNothing);
      expect(tester.takeException(),isNull);
      await tester.pumpWidget(const SizedBox.shrink());
    });
  }
  testWidgets('bulk import shows template, property ID and unconfigured SMS status',(tester)async{
    tester.view.devicePixelRatio=1;tester.view.physicalSize=const Size(390,1100);
    addTearDown(tester.view.resetDevicePixelRatio);addTearDown(tester.view.resetPhysicalSize);
    final app=AppController(client:Release6046Api())..data={'profile':{'id':1,'role':'owner','name':'QA','tenant':{'id':1}}};
    addTearDown(app.dispose);
    await tester.pumpWidget(AppScope(controller:app,child:MaterialApp(theme:buildPgTheme(),home:const ResidentBulkPage())));
    await tester.pumpAndSettle();
    expect(find.text('Download CSV template'),findsOneWidget);
    expect(find.text('Property ID 0 · QA PG'),findsOneWidget);
    expect(find.text('Invitation SMS is not configured. Preview only.'),findsOneWidget);
    expect(tester.takeException(),isNull);
    await tester.pumpWidget(const SizedBox.shrink());
  });
}
