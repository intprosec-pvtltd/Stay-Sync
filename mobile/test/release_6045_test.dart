import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:pg_resident/features/dashboard/dashboard.dart';
import 'release_6042_test.dart' as qa;

void main() {
  for (final width in [340.0, 360.0, 412.0, 800.0]) {
    testWidgets(
      'Resident dashboard responsive layout at $width',
      (tester) async {
        tester.view.devicePixelRatio = 1;
        tester.view.physicalSize = Size(width, 1600);

        addTearDown(tester.view.resetDevicePixelRatio);
        addTearDown(tester.view.resetPhysicalSize);

        final app = qa.controller('resident');
        addTearDown(app.dispose);

        await tester.pumpWidget(
          qa.screen(app, const Dashboard()),
        );
        await tester.pumpAndSettle();

        Finder card(String label) => find.ancestor(
          of: find.text(label),
          matching: find.byType(Card),
        ).first;

        for (final label in [
          'My accommodation',
          'Resident verification',
          'My complaints',
          'Food polls',
          'Chat with PG owner',
          'Review your PG',
          'Community',
        ]) {
          expect(card(label), findsOneWidget);
        }

        final verification =
            tester.getRect(card('Resident verification'));
        final complaints =
            tester.getRect(card('My complaints'));

        expect(
          verification.height,
          closeTo(complaints.height, 0.1),
        );

        expect(
          verification.width,
          closeTo(complaints.width, 0.1),
        );

        expect(
          verification.top,
          closeTo(complaints.top, 0.1),
        );

        expect(
          verification.bottom,
          closeTo(complaints.bottom, 0.1),
        );

        expect(tester.takeException(), isNull);

        await tester.pumpWidget(const SizedBox.shrink());
      },
    );
  }

  testWidgets(
    'Resident dashboard supports large accessibility text',
    (tester) async {
      tester.view.devicePixelRatio = 1;
      tester.view.physicalSize = const Size(360, 1800);

      addTearDown(tester.view.resetDevicePixelRatio);
      addTearDown(tester.view.resetPhysicalSize);

      final app = qa.controller('resident');
      addTearDown(app.dispose);

      await tester.pumpWidget(
        qa.screen(
          app,
          Builder(
            builder: (context) => MediaQuery(
              data: MediaQuery.of(context).copyWith(
                textScaler: const TextScaler.linear(2),
              ),
              child: const Dashboard(),
            ),
          ),
        ),
      );

      await tester.pumpAndSettle();

      expect(find.text('Resident verification'), findsOneWidget);
      expect(find.text('My complaints'), findsOneWidget);
      expect(tester.takeException(), isNull);

      await tester.pumpWidget(const SizedBox.shrink());
    },
  );
}