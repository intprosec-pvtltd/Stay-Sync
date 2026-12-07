import 'package:flutter/material.dart';

import '../../app/controller.dart';
import '../../core/design.dart';

class SupportAccessPage extends StatefulWidget {
  const SupportAccessPage({super.key});

  @override
  State<SupportAccessPage> createState() => _SupportAccessPageState();
}

class _SupportAccessPageState extends State<SupportAccessPage> {
  List<Map<String, dynamic>> _tickets = [];
  String? _error;
  bool _busy = true;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) _load();
    });
  }

  Future<void> _load({String? revoke, String? approve}) async {
    final api = AppScope.of(context).api;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      if (revoke != null) {
        await api.request('/v3/support/tickets/${Uri.encodeComponent(revoke)}/revoke',
          method: 'POST');
      }
      if (approve != null) await api.request('/v3/support/tickets/${Uri.encodeComponent(approve)}/approve', method: 'POST');
      final rows = await api.request('/v3/support/tickets') as List;
      if (mounted) {
        setState(() {
          _tickets = rows.map((row) => Map<String, dynamic>.from(row as Map)).toList();
        });
      }
    } catch (error) {
      if (mounted) setState(() => _error = error.toString());
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  String _status(Map<String, dynamic> ticket) {
    if (ticket['status'] == 'closed') return 'Closed';
    if (ticket['status'] == 'revoked') return 'Access revoked';
    final until = ticket['authorized_until'] as num?;
    if (until == null) return 'Awaiting authorization';
    final expiry = DateTime.fromMillisecondsSinceEpoch((until * 1000).toInt());
    if (expiry.isBefore(DateTime.now())) return 'Access expired';
    return 'Access ends at ${TimeOfDay.fromDateTime(expiry).format(context)}';
  }

  @override
  Widget build(BuildContext context) => PageBody(
    title: 'Support access',
    subtitle: 'Review access requests and revoke a support agent’s access.',
    children: [
      OutlinedButton.icon(
        onPressed: _busy ? null : () => _load(),
        icon: const Icon(Icons.refresh),
        label: const Text('Refresh'),
      ),
      if (_busy) const LinearProgressIndicator(),
      if (_error != null) Text(_error!),
      if (!_busy && _error == null && _tickets.isEmpty)
        const Text('No support access requests'),
      for (final ticket in _tickets)
        Surface(
          child: ListTile(
            title: Text('Ticket ${ticket['id']}'),
            subtitle: Text(
              "${ticket['scope'] == 'billing' ? 'Billing status' : 'Account status'} · ${_status(ticket)}\n${ticket['issue'] ?? ''}",
            ),
            trailing: ticket['status'] == 'open'
              ? Wrap(children:[
                if (ticket['approval_pending'] == true) TextButton(onPressed:_busy?null:() async { if (await ask(context,'Allow this agent 15 minutes of read-only access to the requested diagnostic scope?') && mounted) await _load(approve:ticket['id'] as String); },child:const Text('Approve')),
                TextButton(
                  onPressed: _busy ? null : () async {
                    final confirmed = await ask(context, 'Revoke access for this support ticket?');
                    if (confirmed && mounted) await _load(revoke: ticket['id'] as String);
                  },
                  child: Text(ticket['approval_pending']==true?'Reject':'Revoke'),
                )])
              : null,
          ),
        ),
    ],
  );
}
