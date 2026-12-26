import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:pg_resident/app/controller.dart';
import 'package:pg_resident/core/api_client.dart';
import 'package:pg_resident/core/design.dart';
import 'package:pg_resident/features/dashboard/dashboard.dart';
import 'package:pg_resident/features/dashboard/floating_ai.dart';
import 'package:pg_resident/features/dashboard/copilot_page.dart';
import 'widget_test.dart' as fixtures;

class ConversationApi extends ApiClient {
  final requests = <Map<String, dynamic>>[];
  @override
  Future<dynamic> request(
    String path, {
    String method = 'GET',
    Map<String, dynamic>? body,
  }) async {
    if (path.endsWith('/topics'))
      return [
        {'title': 'Rent', 'route': 'rent'},
      ];
    if (path.endsWith('/status'))
      return {'model_configured': true, 'conversation_context': true};
    if (path.endsWith('/ask')) {
      requests.add(Map<String, dynamic>.from(body!));
      return {
        'answer': requests.length == 1
            ? 'Open My rent.'
            : 'Select the invoice.',
        'sources': [
          {'title': 'My rent', 'route': 'rent'},
        ],
        'mode': 'rag',
        'availability': 'ready',
        'conversation': 'thread-${requests.length}',
      };
    }
    return {};
  }
}

void main() {
  setUp(() => SharedPreferences.setMockInitialValues({}));

  testWidgets(
    'AI overlay uses full content area and remembers dragged position',
    (tester) async {
      tester.view.devicePixelRatio = 1;
      tester.view.physicalSize = const Size(360, 720);
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      final app = fixtures.controller('owner');
      addTearDown(app.dispose);
      final profile = app.profile;
      final prefs = await SharedPreferences.getInstance();
      await prefs.setBool(
        'home_tour_v1:${app.api.baseUrl}:${profile['tenant']?['id']}:${profile['id']}:${profile['role']}',
        true,
      );
      Widget home() => AppScope(
        controller: app,
        child: const MaterialApp(home: Dashboard()),
      );
      await tester.pumpWidget(home());
      await tester.pumpAndSettle();
      final overlay = find.byType(FloatingAiOverlay);
      final movable = find.byKey(const ValueKey('home-ai-drag-handle'));
      final content = find.byType(SingleChildScrollView);
      expect(
        tester.getRect(content).bottom,
        closeTo(tester.getRect(overlay).bottom, 1),
      );
      final initial = tester.getCenter(movable);
      final logo = tester.getCenter(find.byType(OfficialBrand));
      await tester.drag(movable, const Offset(-140, -220));
      await tester.pumpAndSettle();
      final moved = tester.getCenter(movable);
      expect(moved.dx, lessThan(initial.dx - 80));
      expect(moved.dy, lessThan(initial.dy - 100));
      expect(find.text('Stay Sync AI'), findsNothing);
      await tester.drag(movable, const Offset(-1000, -1000));
      await tester.pumpAndSettle();
      final clamped = tester.getRect(movable);
      expect(clamped.left, greaterThanOrEqualTo(tester.getRect(overlay).left));
      expect(clamped.top, greaterThanOrEqualTo(tester.getRect(overlay).top));
      await tester.drag(content, const Offset(0, -260));
      await tester.pumpAndSettle();
      expect(
        tester.getCenter(find.byType(OfficialBrand)).dy,
        lessThan(logo.dy),
      );
      await tester.pumpWidget(const SizedBox.shrink());
      await tester.pumpWidget(home());
      await tester.pumpAndSettle();
      expect(tester.getCenter(movable).dx, closeTo(clamped.center.dx, 1));
      expect(tester.getCenter(movable).dy, closeTo(clamped.center.dy, 1));
      await tester.pumpWidget(const SizedBox.shrink());
    },
  );

  testWidgets('conversation sends signed context and new chat clears it', (
    tester,
  ) async {
    final api = ConversationApi();
    final app = AppController(client: api)
      ..data = {
        'profile': {
          'role': 'resident',
          'id': 1,
          'tenant': {'id': 1},
        },
      };
    addTearDown(app.dispose);
    await tester.pumpWidget(
      AppScope(
        controller: app,
        child: const MaterialApp(home: CopilotPage()),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('stay-sync-ai-mark')), findsOneWidget);
    expect(
      find.text('Do not share passwords or personal details.'),
      findsNothing,
    );
    expect(find.text('Stay Sync AI'), findsOneWidget);
    Future<void> send(String value) async {
      await tester.enterText(find.byType(TextField), value);
      await tester.pump();
      await tester.tap(find.byTooltip('Send question'));
      await tester.pumpAndSettle();
    }

    await send('How do I pay rent?');
    expect(api.requests.first.containsKey('conversation'), isFalse);
    expect(find.text('Open My rent.'), findsOneWidget);
    expect(find.text('From app guide'), findsNothing);
    await send('What next?');
    expect(api.requests.last['conversation'], 'thread-1');
    expect(find.text('Select the invoice.'), findsOneWidget);
    expect(find.byKey(const ValueKey('stay-sync-ai-mark')), findsOneWidget);
    await tester.tap(find.byTooltip('AI options'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('New chat'));
    await tester.pumpAndSettle();
    expect(find.text('Open My rent.'), findsNothing);
    await send('Hello');
    expect(api.requests.last.containsKey('conversation'), isFalse);
    await tester.pumpWidget(const SizedBox.shrink());
  });
}
