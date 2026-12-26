import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:pg_resident/app/controller.dart';
import 'package:pg_resident/features/operations/operations.dart';

void main() {
  test('complaint location is readable and handles unknown bed', () {
    expect(complaintLocation({'resident_room':'101','resident_bed':2}), 'Room 101 · Bed 2');
    expect(complaintLocation({'resident_room':'202','resident_bed':0}), 'Room 202');
    expect(complaintLocation({}), 'Room unavailable');
  });

  testWidgets('owner complaint displays reporter and assigned room details', (tester) async {
    final app = AppController()..data = {
      'profile': {'id':1,'role':'owner','tenant':{'id':1,'name':'QA PG'}},
      'properties': [{'id':0,'name':'QA PG'}],
      'complaints': [
        {'id':1,'category':'Water','description':'Tap is leaking','status':'submitted','priority':'High',
        'resident_name':'QA Reporter','resident_room':'101','resident_bed':2,
        'resident_property_name':'QA PG','property_id':0}
      ],
      'staff':[],
    };
    addTearDown(app.dispose);
    await tester.pumpWidget(AppScope(controller:app,child:const MaterialApp(home:ComplaintDetailPage(id:1))));
    await tester.pumpAndSettle();
    expect(find.text('Reported by'), findsOneWidget);
    expect(find.text('QA Reporter'), findsOneWidget);
    expect(find.text('Room 101 · Bed 2'), findsOneWidget);
    expect(find.text('QA PG'), findsOneWidget);
    expect(tester.takeException(),isNull);
  });
}
