import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:pg_resident/app/controller.dart';
import 'package:pg_resident/core/api_client.dart';
import 'package:pg_resident/core/app_theme.dart';
import 'package:pg_resident/features/dashboard/copilot_page.dart';

class HistoryApi extends ApiClient {
  final requests = <Map<String, dynamic>>[];
  final expiry =
      DateTime.now().add(const Duration(days: 7)).millisecondsSinceEpoch / 1000;
  bool deleted = false;
  static const id = '12345678123456781234567812345678';

  Map<String, dynamic> get item => {
    'id': id,
    'title': 'Rent question',
    'expires_at': expiry,
    'updated_at': DateTime.now().millisecondsSinceEpoch / 1000,
  };

  @override
  Future<dynamic> request(
    String path, {
    String method = 'GET',
    Map<String, dynamic>? body,
  }) async {
    if (path.endsWith('/status'))
      return {'model_configured': true, 'history_days': 7};
    if (path.endsWith('/topics')) return [];
    if (path.endsWith('/threads')) return deleted ? [] : [item];
    if (path.endsWith('/threads/$id')) {
      if (method == 'DELETE') {
        deleted = true;
        return {'deleted': true};
      }
      return {
        ...item,
        'turns': [
          {
            'question': 'Rent question',
            'answer': 'Open My rent and receipts.',
            'sources': [],
          },
        ],
      };
    }
    if (path.endsWith('/ask')) {
      requests.add(Map<String, dynamic>.from(body!));
      return {
        'thread_id': id,
        'expires_at': expiry,
        'answer': 'Select an invoice.',
        'sources': [],
        'mode': 'rag',
        'availability': 'ready',
      };
    }
    return {};
  }
}

void main() {
  test('workspace bottom navigation uses workspace background', () {
    expect(
      buildPgTheme().navigationBarTheme.backgroundColor,
      workspaceBackground,
    );
  });

  testWidgets(
    'reopens chat, sends thread context, new chat retains history, deletes saved chat',
    (tester) async {
      final api = HistoryApi();
      final app = AppController(client: api)
        ..data = {
          'profile': {
            'id': 1,
            'role': 'resident',
            'tenant': {'id': 1},
          },
        };
      addTearDown(app.dispose);
      Widget page() => AppScope(
        controller: app,
        child: const MaterialApp(home: CopilotPage()),
      );
      await tester.pumpWidget(page());
      await tester.pumpAndSettle();
      expect(find.text('Rent question'), findsOneWidget);
      expect(find.text('Open My rent and receipts.'), findsOneWidget);
      await tester.enterText(find.byType(TextField), 'What next?');
      await tester.pump();
      await tester.tap(find.byTooltip('Send question'));
      await tester.pumpAndSettle();
      expect(api.requests.single['thread_id'], HistoryApi.id);
      expect(api.requests.single['save_history'], true);
      expect(api.requests.single.containsKey('conversation'), false);
      expect(find.text('Select an invoice.'), findsOneWidget);
      Future<void> menu(String label) async {
        await tester.tap(find.byTooltip('AI options'));
        await tester.pumpAndSettle();
        await tester.tap(find.text(label));
        await tester.pumpAndSettle();
      }

      await menu('New chat');
      expect(find.text('Rent question'), findsNothing);
      expect(api.deleted, false);
      await menu('Chat history');
      expect(find.text('Recent chats'), findsOneWidget);
      await tester.tap(find.text('Rent question'));
      await tester.pumpAndSettle();
      expect(find.text('Open My rent and receipts.'), findsOneWidget);
      await menu('Delete chat');
      await tester.tap(find.text('Delete'));
      await tester.pumpAndSettle();
      expect(api.deleted, true);
      expect(find.text('Rent question'), findsNothing);
      await tester.pumpWidget(const SizedBox.shrink());
      await tester.pumpWidget(page());
      await tester.pumpAndSettle();
      expect(find.text('Rent question'), findsNothing);
      await tester.pumpWidget(const SizedBox.shrink());
    },
  );
}
