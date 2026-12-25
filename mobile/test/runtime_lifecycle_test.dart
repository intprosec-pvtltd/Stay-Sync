import 'dart:async';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:pg_resident/app/controller.dart';
import 'package:pg_resident/core/api_client.dart';
import 'package:pg_resident/core/managed_dialog.dart';
import 'package:pg_resident/main.dart';
import 'package:pg_resident/features/auth/auth_screens.dart';
import 'widget_test.dart' as fixtures;

class _DelayedApi extends ApiClient {
  final pending = <Completer<dynamic>>[];
  @override Future<dynamic> request(String path, {String method='GET', Map<String,dynamic>? body}) {
    if(path=='/v3/state') {
      final response=Completer<dynamic>();
      pending.add(response);
      return response.future;
    }
    return Future<dynamic>.value(<String,dynamic>{});
  }
}

void main() {
  test('a late state response cannot overwrite a more recent refresh', () async {
    final api=_DelayedApi();
    final app=AppController(client:api);
    addTearDown(app.dispose);
    final first=app.refresh();
    final second=app.refresh();
    api.pending[1].complete({'profile': {'id': 2, 'role': 'resident'}});
    await second;
    api.pending[0].complete({'profile': {'id': 1, 'role': 'owner'}});
    await first;
    expect(app.profile['id'],2);
  });

  testWidgets('dialog controllers remain alive until the overlay closes', (tester) async {
    bool disposed=false;
    await tester.pumpWidget(MaterialApp(home:Scaffold(body:Builder(builder:(context) => TextButton(
      onPressed:() async {
        final controller=TextEditingController(text:'Test');
        await showManagedDialog<void>(context:context,builder:(dialogContext)=>AlertDialog(
          content:TextField(controller:controller),
          actions:[TextButton(onPressed:()=>Navigator.pop(dialogContext),child:const Text('Done'))]));
        controller.dispose();
        disposed=true;
      }, child:const Text('Open'))))));
    await tester.tap(find.text('Open'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Done'));
    await tester.pump();
    expect(disposed,isFalse);
    await tester.pumpAndSettle();
    expect(disposed,isTrue);
    expect(tester.takeException(),isNull);
  });

  testWidgets('ordinary refresh preserves open route and logout removes it', (tester) async {
    SharedPreferences.setMockInitialValues({});
    final app=fixtures.controller('owner');
    addTearDown(app.dispose);
    await tester.pumpWidget(PGApp(controller:app));
    final nav=Navigator.of(tester.element(find.byType(Scaffold).first));
    unawaited(nav.push<void>(MaterialPageRoute<void>(builder:(context)=>Scaffold(
      appBar:AppBar(title:const Text('Private test route')),
      body:Text(AppScope.of(context).profile['name']?.toString()??'')))));
    await tester.pumpAndSettle();
    app.selectPeriod('2026-12');
    await tester.pumpAndSettle();
    expect(find.text('Private test route'),findsOneWidget);
    expect(identical(nav,Navigator.of(tester.element(find.text('Private test route')))),isTrue);
    // Exercise the authenticated-to-anonymous UI transition without a real backend.
    app.data={};
    app.selectProperty(null);
    await tester.pumpAndSettle();
    expect(find.byType(SignInScreen),findsOneWidget);
    expect(find.text('Private test route'),findsNothing);
    expect(tester.takeException(),isNull);
    await tester.pumpWidget(const SizedBox.shrink());
  });
}
