import 'stay_sync_ai_mark.dart';
import 'dart:async';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import '../../app/controller.dart';
import '../../app/router.dart';
import '../../core/api_client.dart';

/// Saved chats belong to the authenticated account and expire on the server.
/// Role-scoped shortcuts are server supplied, never generated navigation.
class CopilotPage extends StatefulWidget {
  const CopilotPage({super.key});

  @override
  State<CopilotPage> createState() => _CopilotPageState();
}

class _CopilotPageState extends State<CopilotPage> {
  final input = TextEditingController();
  final scroll = ScrollController();
  final messages = <Map<String, dynamic>>[];
  List<Map<String, dynamic>> topics = [];
  String? conversation;
  String? threadId;
  double? expiresAt;
  Timer? expiryTimer;
  bool loadingHistory = true;
  bool initialLoading = true;
  bool busy = false;
  String? availability;
  bool liveOperations = false;
  String? providerIssue;
  String? retryQuestion;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => load());
  }

  @override
  void dispose() {
    expiryTimer?.cancel();
    input.dispose();
    scroll.dispose();
    super.dispose();
  }

  Future<void> load() async {
    if (!mounted) return;
    final api = AppScope.read(context).api;
    try {
      final result = await api.request('/v3/copilot/topics');
      if (mounted && result is List) {
        setState(
          () => topics = result
              .whereType<Map>()
              .map((v) => Map<String, dynamic>.from(v))
              .toList(),
        );
      }
    } catch (_) {
      // A typed question remains available if feature browsing fails.
    }
    if (!mounted) return;
    try {
      final result = await api.request('/v3/copilot/status');
      if (mounted &&
          result is Map &&
          result['model_configured'] is bool &&
          availability == null) {
        setState(() {
          liveOperations = result['live_operations'] == true;
          availability = result['simulation'] == true
              ? 'simulated'
              : result['model_configured'] == true
              ? 'configured'
              : 'not_configured';
        });
      }
    } catch (_) {}
    if (!mounted) return;
    try {
      final result = await api.request('/v3/copilot/threads');
      if (result is List && result.isNotEmpty && result.first is Map) {
        final id = (result.first as Map)['id'];
        if (id is String && mounted) await restoreThread(id);
      }
    } catch (_) {
      // History remains accessible through the menu once the server is back.
    } finally {
      if (mounted)
        setState(() {
          loadingHistory = false;
          initialLoading = false;
        });
    }
  }

  void notify(String text) {
    if (mounted) {
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(text)));
    }
  }

  void trackExpiry() {
    expiryTimer?.cancel();
    final expiry = expiresAt;
    if (expiry == null) return;
    final remaining =
        (expiry * 1000).ceil() - DateTime.now().millisecondsSinceEpoch;
    expiryTimer = Timer(
      Duration(milliseconds: remaining > 0 ? remaining : 0),
      () {
        if (!mounted) return;
        if (busy || loadingHistory) {
          expiryTimer = Timer(const Duration(seconds: 1), trackExpiry);
          return;
        }
        resetChat();
        notify('This chat has expired.');
      },
    );
  }

  Future<void> restoreThread(String id) async {
    final data = await AppScope.read(
      context,
    ).api.request('/v3/copilot/threads/$id');
    if (!mounted) return;
    if (data is! Map ||
        data['id'] != id ||
        data['turns'] is! List ||
        data['expires_at'] is! num) {
      throw StateError('Invalid history');
    }
    final expiry = (data['expires_at'] as num).toDouble();
    if (expiry * 1000 <= DateTime.now().millisecondsSinceEpoch) {
      throw const ApiException(404, 'Chat expired');
    }
    final restored = <Map<String, dynamic>>[];
    for (final turn in (data['turns'] as List).whereType<Map>()) {
      if (turn['question'] is String && turn['answer'] is String) {
        restored.add({'user': true, 'text': turn['question']});
        restored.add({
          'user': false,
          'text': turn['answer'],
          'sources': turn['sources'],
          'live': turn['live_data'] == true,
        });
      }
    }
    setState(() {
      threadId = id;
      expiresAt = expiry;
      conversation = null;
      retryQuestion = null;
      messages
        ..clear()
        ..addAll(restored);
      input.clear();
    });
    trackExpiry();
    bottom();
  }

  Future<void> showHistory() async {
    if (busy || loadingHistory) return;
    setState(() => loadingHistory = true);
    try {
      final data = await AppScope.read(
        context,
      ).api.request('/v3/copilot/threads');
      if (!mounted) return;
      if (data is! List) throw StateError('History unavailable');
      final chats = data.whereType<Map>().toList();
      final selected = await showModalBottomSheet<String>(
        context: context,
        isScrollControlled: true,
        showDragHandle: true,
        builder: (sheetContext) => SafeArea(
          top: false,
          child: FractionallySizedBox(
            heightFactor: .65,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Padding(
                  padding: const EdgeInsets.fromLTRB(20, 0, 20, 10),
                  child: Text(
                    'Recent chats',
                    style: Theme.of(sheetContext).textTheme.titleLarge,
                  ),
                ),
                const Padding(
                  padding: EdgeInsets.symmetric(horizontal: 20),
                  child: Text('Chats are automatically deleted after 7 days.'),
                ),
                const SizedBox(height: 10),
                Expanded(
                  child: chats.isEmpty
                      ? const Center(child: Text('No saved chats'))
                      : ListView.separated(
                          itemCount: chats.length,
                          separatorBuilder: (_, _) => const Divider(height: 1),
                          itemBuilder: (_, index) {
                            final chat = chats[index];
                            final updated = chat['updated_at'];
                            final date = updated is num
                                ? DateTime.fromMillisecondsSinceEpoch(
                                    (updated * 1000).toInt(),
                                    isUtc: true,
                                  ).toLocal()
                                : null;
                            return ListTile(
                              leading: const Icon(
                                Icons.chat_bubble_outline_rounded,
                              ),
                              title: Text(
                                '${chat['title'] ?? 'Chat'}',
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                              ),
                              subtitle: date == null
                                  ? null
                                  : Text(
                                      MaterialLocalizations.of(
                                        sheetContext,
                                      ).formatMediumDate(date),
                                    ),
                              selected: chat['id'] == threadId,
                              trailing: const Icon(Icons.chevron_right_rounded),
                              onTap: chat['id'] is String
                                  ? () => Navigator.pop(
                                      sheetContext,
                                      chat['id'] as String,
                                    )
                                  : null,
                            );
                          },
                        ),
                ),
              ],
            ),
          ),
        ),
      );
      if (selected != null && mounted) await restoreThread(selected);
    } catch (_) {
      notify('Could not open chat history. Please try again.');
    } finally {
      if (mounted) setState(() => loadingHistory = false);
    }
  }

  Future<void> deleteChat() async {
    if (busy || loadingHistory || messages.isEmpty) return;
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('Delete chat?'),
        content: const Text(
          'This conversation will be removed from your chat history.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(dialogContext, false),
            child: const Text('Cancel'),
          ),
          TextButton(
            onPressed: () => Navigator.pop(dialogContext, true),
            child: const Text('Delete'),
          ),
        ],
      ),
    );
    if (!mounted || confirmed != true) return;
    final id = threadId;
    if (id == null) {
      resetChat();
      return;
    }
    setState(() => loadingHistory = true);
    try {
      await AppScope.read(
        context,
      ).api.request('/v3/copilot/threads/$id', method: 'DELETE');
      if (mounted) {
        setState(() => loadingHistory = false);
        resetChat();
      }
    } on ApiException catch (e) {
      if (mounted && e.statusCode == 404) {
        setState(() => loadingHistory = false);
        resetChat();
      } else {
        notify('Could not delete chat. Please try again.');
      }
    } catch (_) {
      notify('Could not delete chat. Please try again.');
    } finally {
      if (mounted) setState(() => loadingHistory = false);
    }
  }

  void bottom() {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted && scroll.hasClients) {
        scroll.animateTo(
          scroll.position.maxScrollExtent,
          duration: const Duration(milliseconds: 180),
          curve: Curves.easeOut,
        );
      }
    });
  }

  Future<void> ask(String raw, {bool retry = false}) async {
    final question = raw.trim();
    if (busy || loadingHistory || question.length < 2 || question.length > 400)
      return;
    if (expiresAt != null &&
        expiresAt! * 1000 <= DateTime.now().millisecondsSinceEpoch) {
      resetChat();
    }
    final api = AppScope.read(context).api;
    setState(() {
      if (retry && messages.isNotEmpty && messages.last['error'] == true) {
        messages.removeLast();
      } else {
        // An earlier retry is abandoned only when starting a new question.
        if (messages.isNotEmpty && messages.last['error'] == true)
          messages.removeLast();
        messages.add({'user': true, 'text': question});
      }
      retryQuestion = null;
      busy = true;
      input.clear();
    });
    bottom();
    try {
      final result = await api.request(
        '/v3/copilot/ask',
        method: 'POST',
        body: {
          'question': question,
          'language': AppScope.read(context).languageCode,
          'save_history': true,
          'time_zone_offset_minutes': DateTime.now().timeZoneOffset.inMinutes,
          if (threadId != null) 'thread_id': threadId,
          if (threadId == null && conversation != null)
            'conversation': conversation,
        },
      );
      if (result is! Map ||
          result['answer'] is! String ||
          (result['answer'] as String).trim().isEmpty) {
        throw StateError('Invalid response');
      }
      if (mounted) {
        setState(() {
          if (result['thread_id'] is String && result['expires_at'] is num) {
            threadId = result['thread_id'] as String;
            expiresAt = (result['expires_at'] as num).toDouble();
          }
          if (result['availability'] == 'private' && messages.isNotEmpty) {
            messages.last['text'] = '[Private information not saved]';
          }
          if (result['conversation'] is String)
            conversation = result['conversation'] as String;
          if (result['availability'] is String &&
              result['availability'] != 'private' &&
              result['mode'] != 'local' && result['mode'] != 'operations') {
            availability = result['availability'] as String;
            providerIssue = result['provider_issue'] as String?;
          }
          messages.add({
            'user': false,
            'text': result['answer'],
            'sources': result['sources'],
            'live': result['live_data'] == true,
            'contextReset': result['context_reset'] == true,
          });
        });
        trackExpiry();
      }
    } catch (error) {
      if (mounted) {
        final conflictMessage =
            error is ApiException &&
                (error.statusCode == 404 || error.statusCode == 409)
            ? error.message
            : null;
        setState(() {
          retryQuestion = conflictMessage != null ? null : question;
          messages.add({
            'user': false,
            'text': conflictMessage ?? 'Could not connect. Please try again.',
            'error': true,
          });
        });
      }
    } finally {
      if (mounted) {
        setState(() => busy = false);
        bottom();
      }
    }
  }

  void resetChat() {
    if (busy || loadingHistory) return;
    expiryTimer?.cancel();
    setState(() {
      threadId = null;
      expiresAt = null;
      conversation = null;
      retryQuestion = null;
      messages.clear();
      input.clear();
    });
  }

  List<Map<String, dynamic>> suggestions(String role) {
    if (role == 'owner' && liveOperations) {
      return [
        {'title': 'Vacant rooms?', 'question': 'How many rooms and beds are vacant?'},
        {'title': 'Residents?', 'question': 'How many residents stay in my PG?'},
        {'title': 'Monthly expenses?', 'question': 'Show expenses this month'},
      ];
    }
    final priorities = switch (role) {
      'owner' => ['properties', 'residents', 'dues'],
      'resident' => ['rent', 'mealPolls', 'privateChat'],
      'manager' => ['properties', 'residents', 'reports'],
      _ => ['complaints', 'notifications', 'profileEditor'],
    };
    final featured = <Map<String, dynamic>>[];
    for (final route in priorities) {
      final matches = topics.where((t) => t['route'] == route);
      if (matches.isNotEmpty) featured.add(matches.first);
    }
    return (featured.isEmpty ? topics : featured).take(3).toList();
  }

  Future<void> selectTopic() async {
    if (busy || loadingHistory || topics.isEmpty) return;
    String query = '';
    final selected = await showModalBottomSheet<String>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (sheetContext) => StatefulBuilder(
        builder: (context, update) {
          final visible = topics
              .where(
                (t) => '${t['title']}'.toLowerCase().contains(
                  query.trim().toLowerCase(),
                ),
              )
              .toList();
          return SafeArea(
            top: false,
            child: Padding(
              padding: EdgeInsets.only(
                bottom: MediaQuery.viewInsetsOf(context).bottom,
              ),
              child: FractionallySizedBox(
                heightFactor: .68,
                child: Column(
                  children: [
                    Padding(
                      padding: const EdgeInsets.fromLTRB(18, 0, 18, 12),
                      child: TextField(
                        onChanged: (v) => update(() => query = v),
                        decoration: const InputDecoration(
                          prefixIcon: Icon(Icons.search),
                          hintText: 'Find a feature',
                        ),
                      ),
                    ),
                    Expanded(
                      child: ListView.builder(
                        itemCount: visible.length,
                        itemBuilder: (_, i) => ListTile(
                          title: Text('${visible[i]['title']}'),
                          trailing: const Icon(Icons.chevron_right),
                          onTap: () => Navigator.pop(
                            sheetContext,
                            '${visible[i]['title']}',
                          ),
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ),
          );
        },
      ),
    );
    if (mounted && selected != null) await ask(selected);
  }

  Future<void> privacy() async {
    await showDialog<void>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('About Stay Sync AI'),
        content: Text(
          'Stay Sync AI explains app features. For signed-in PG owners it can retrieve read-only, current operational totals. It cannot change account records. Live reports and their conversation turns stay in the Stay Sync backend. '
          'When a model is connected, your questions and recent conversation context may be sent to the configured AI provider. '
          'Do not share passwords, OTPs or personal details. Chats are private to your account and automatically removed seven days after creation. You can delete a chat sooner. The AI provider has its own data-handling policy.\n\n'
          '${availability == 'not_configured'
              ? 'The language model is not configured; live owner reports and app guidance remain available.'
              : availability == 'unavailable'
              ? 'The language model could not respond; live owner reports and app guidance remain available.'
              : availability == 'simulated'
              ? 'You are using the local QA simulator, not a live language model.'
              : 'Start a new chat any time or reopen a recent chat from the history menu.'}',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context),
            child: const Text('Close'),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final colors = theme.colorScheme;
    final isDark = theme.brightness == Brightness.dark;
    final role = '${AppScope.of(context).profile['role']}';
    final featured = suggestions(role);
    final guideMode =
        availability == 'not_configured' || availability == 'unavailable';
    return Scaffold(
      backgroundColor: colors.surface,
      resizeToAvoidBottomInset: true,
      appBar: AppBar(
        backgroundColor: colors.surface,
        foregroundColor: colors.onSurface,
        iconTheme: IconThemeData(color: colors.onSurface),
        actionsIconTheme: IconThemeData(color: colors.onSurface),
        titleTextStyle: theme.textTheme.titleMedium?.copyWith(
          color: colors.onSurface,
        ),
        surfaceTintColor: Colors.transparent,
        elevation: 0,
        scrolledUnderElevation: 0,
        systemOverlayStyle: SystemUiOverlayStyle(
          statusBarColor: colors.surface,
          statusBarIconBrightness: isDark ? Brightness.light : Brightness.dark,
          statusBarBrightness: isDark ? Brightness.dark : Brightness.light,
          systemNavigationBarColor: colors.surface,
          systemNavigationBarIconBrightness: isDark
              ? Brightness.light
              : Brightness.dark,
        ),
        titleSpacing: 0,
        title: Row(
          children: [
            const StaySyncAiMark(
              key: ValueKey('stay-sync-ai-mark'),
              size: 30,
            ),
            const SizedBox(width: 10),
            Expanded(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    'Stay Sync AI',
                    overflow: TextOverflow.ellipsis,
                    style: theme.textTheme.titleMedium?.copyWith(
                      color: colors.onSurface,
                      fontWeight: FontWeight.w800,
                    ),
                  ),
                  if (guideMode || availability == 'simulated' || liveOperations)
                    Text(
                      availability == 'simulated'
                          ? 'QA simulation'
                          : liveOperations && guideMode
                          ? 'Live reports · Guide fallback'
                          : liveOperations
                          ? 'Live reports & assistant'
                          : availability == 'unavailable'
                          ? (providerIssue == 'quota' ? 'AI limit reached · Guide mode' : 'Model offline · Guide mode')
                          : 'Guide mode',
                      style: theme.textTheme.labelSmall?.copyWith(
                        color: colors.onSurfaceVariant,
                      ),
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                ],
              ),
            ),
          ],
        ),
        actions: [
          PopupMenuButton<String>(
            tooltip: 'AI options',
            onSelected: (value) {
              if (value == 'new') resetChat();
              if (value == 'history') showHistory();
              if (value == 'delete') deleteChat();
              if (value == 'features') selectTopic();
              if (value == 'about') privacy();
            },
            itemBuilder: (_) => [
              PopupMenuItem(
                value: 'new',
                enabled: !busy && !loadingHistory,
                child: const Text('New chat'),
              ),
              PopupMenuItem(
                value: 'history',
                enabled: !busy && !loadingHistory,
                child: const Text('Chat history'),
              ),
              PopupMenuItem(
                value: 'delete',
                enabled: !busy && !loadingHistory && messages.isNotEmpty,
                child: const Text('Delete chat'),
              ),
              PopupMenuItem(
                value: 'features',
                enabled: !busy && !loadingHistory && topics.isNotEmpty,
                child: const Text('Browse features'),
              ),
              const PopupMenuItem(
                value: 'about',
                child: Text('About & privacy'),
              ),
            ],
          ),
          const SizedBox(width: 4),
        ],
      ),
      body: SafeArea(
        top: false,
        child: Column(
          children: [
            Expanded(
              child: initialLoading && messages.isEmpty
                  ? const Center(child: CircularProgressIndicator())
                  : messages.isEmpty
                  ? Center(
                      child: SingleChildScrollView(
                        padding: const EdgeInsets.all(20),
                        child: Column(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Text(
                              'How can I help?',
                              textAlign: TextAlign.center,
                              style: theme.textTheme.headlineSmall?.copyWith(
                                color: colors.onSurface,
                                fontWeight: FontWeight.w800,
                              ),
                            ),
                            if (featured.isNotEmpty) ...[
                              const SizedBox(height: 16),
                              Wrap(
                                alignment: WrapAlignment.center,
                                spacing: 8,
                                runSpacing: 4,
                                children: [
                                  for (final topic in featured)
                                    ActionChip(
                                      label: Text('${topic['title']}'),
                                      onPressed: loadingHistory
                                          ? null
                                          : () => ask('${topic['question'] ?? topic['title']}'),
                                      backgroundColor:
                                          colors.surfaceContainerLow,
                                      side: BorderSide(
                                        color: colors.outlineVariant,
                                      ),
                                    ),
                                ],
                              ),
                            ],
                          ],
                        ),
                      ),
                    )
                  : ListView(
                      controller: scroll,
                      keyboardDismissBehavior:
                          ScrollViewKeyboardDismissBehavior.onDrag,
                      padding: const EdgeInsets.fromLTRB(17, 14, 17, 18),
                      children: [
                        for (final message in messages)
                          _message(context, message),
                        if (busy)
                          Align(
                            alignment: Alignment.centerLeft,
                            child: Padding(
                              padding: const EdgeInsets.symmetric(vertical: 12),
                              child: Row(
                                mainAxisSize: MainAxisSize.min,
                                children: [
                                  SizedBox(
                                    width: 14,
                                    height: 14,
                                    child: CircularProgressIndicator(
                                      strokeWidth: 2,
                                      color: colors.primary,
                                    ),
                                  ),
                                  const SizedBox(width: 8),
                                  Text(
                                    'Thinking…',
                                    style: theme.textTheme.bodySmall?.copyWith(
                                      color: colors.onSurfaceVariant,
                                    ),
                                  ),
                                ],
                              ),
                            ),
                          ),
                      ],
                    ),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(12, 7, 12, 9),
              child: DecoratedBox(
                decoration: BoxDecoration(
                  color: colors.surfaceContainerLow,
                  border: Border.all(color: colors.outlineVariant),
                  borderRadius: BorderRadius.circular(28),
                ),
                child: Padding(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 6,
                    vertical: 4,
                  ),
                  child: Row(
                    crossAxisAlignment: CrossAxisAlignment.end,
                    children: [
                      Expanded(
                        child: TextField(
                          controller: input,
                          minLines: 1,
                          maxLines: 4,
                          maxLength: 400,
                          textInputAction: TextInputAction.send,
                          onSubmitted: ask,
                          style: TextStyle(color: colors.onSurface),
                          decoration: InputDecoration(
                            hintText: 'Message Stay Sync AI',
                            hintStyle: TextStyle(
                              color: colors.onSurfaceVariant,
                            ),
                            counterText: '',
                            filled: false,
                            isDense: true,
                            contentPadding: const EdgeInsets.fromLTRB(
                              12,
                              13,
                              6,
                              13,
                            ),
                            border: InputBorder.none,
                            enabledBorder: InputBorder.none,
                            focusedBorder: InputBorder.none,
                          ),
                        ),
                      ),
                      ValueListenableBuilder<TextEditingValue>(
                        valueListenable: input,
                        builder: (_, value, __) => IconButton.filled(
                          style: IconButton.styleFrom(
                            backgroundColor: colors.primary,
                            foregroundColor: colors.onPrimary,
                          ),
                          constraints: const BoxConstraints.tightFor(
                            width: 44,
                            height: 44,
                          ),
                          tooltip: 'Send question',
                          onPressed:
                              busy ||
                                  loadingHistory ||
                                  value.text.trim().length < 2
                              ? null
                              : () => ask(input.text),
                          icon: const Icon(
                            Icons.arrow_upward_rounded,
                            size: 21,
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _message(BuildContext context, Map<String, dynamic> message) {
    final theme = Theme.of(context);
    final colors = theme.colorScheme;
    final user = message['user'] == true;
    final seen = <String>{};
    final sources = <Map>[];
    if (!user && message['sources'] is List) {
      for (final source in (message['sources'] as List).whereType<Map>()) {
        final route = source['route'];
        if (route is String && route != 'copilot' && seen.add(route))
          sources.add(source);
      }
    }
    if (user) {
      return Padding(
        padding: const EdgeInsets.only(bottom: 18),
        child: Align(
          alignment: Alignment.centerRight,
          child: FractionallySizedBox(
            widthFactor: .87,
            alignment: Alignment.centerRight,
            child: Align(
              alignment: Alignment.centerRight,
              child: Container(
                decoration: BoxDecoration(
                  color: colors.primaryContainer,
                  borderRadius: BorderRadius.circular(18),
                ),
                padding: const EdgeInsets.symmetric(
                  horizontal: 15,
                  vertical: 12,
                ),
                child: Text(
                  '${message['text']}',
                  style: theme.textTheme.bodyMedium?.copyWith(
                    color: colors.onPrimaryContainer,
                    height: 1.35,
                  ),
                ),
              ),
            ),
          ),
        ),
      );
    }
    return Padding(
      padding: const EdgeInsets.only(bottom: 20, right: 4),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          if (message['contextReset'] == true)
            Padding(
              padding: const EdgeInsets.only(bottom: 6),
              child: Text(
                'Previous context expired. Starting fresh.',
                style: theme.textTheme.labelSmall?.copyWith(
                  color: colors.onSurfaceVariant,
                ),
              ),
            ),
          if (message['live'] == true)
            Padding(
              padding: const EdgeInsets.only(bottom: 6),
              child: Row(mainAxisSize: MainAxisSize.min, children: [
                Icon(Icons.insights_outlined, size: 15, color: colors.primary),
                const SizedBox(width: 5),
                Text('Live PG records', style: theme.textTheme.labelSmall?.copyWith(color: colors.primary)),
              ]),
            ),
          SelectionArea(
            child: Container(
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(color:colors.surfaceContainerLow,borderRadius:BorderRadius.circular(16)),
              child: Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
                for(final line in '${message['text']}'.split(RegExp(r'\n+')).where((line)=>line.trim().isNotEmpty))
                  Padding(padding:const EdgeInsets.symmetric(vertical:4),child:Text(
                    line.trim().replaceFirst(RegExp(r'^[-*•]\s*'),'• '),
                    style:theme.textTheme.bodyMedium?.copyWith(color:colors.onSurface,height:1.4,fontSize:15,fontWeight:line.contains(' · Live records')?FontWeight.w700:FontWeight.normal),
                  )),
              ]),
            ),
          ),
          if (sources.isNotEmpty) ...[
            const SizedBox(height: 8),
            Wrap(
              spacing: 7,
              runSpacing: 4,
              children: [
                for (final source in sources.take(4))
                  ActionChip(
                    avatar: Icon(
                      Icons.arrow_outward_rounded,
                      size: 15,
                      color: colors.primary,
                    ),
                    label: Text(
                      '${source['title']}',
                      overflow: TextOverflow.ellipsis,
                    ),
                    side: BorderSide(color: colors.outlineVariant),
                    backgroundColor: colors.surface,
                    onPressed: () =>
                        openPage(context, source['route'] as String),
                  ),
              ],
            ),
          ],
          if (message['error'] == true && retryQuestion != null)
            TextButton(
              onPressed: busy ? null : () => ask(retryQuestion!, retry: true),
              child: const Text('Retry'),
            ),
        ],
      ),
    );
  }
}
