import 'package:flutter/material.dart';
import '../../app/controller.dart';
import '../../core/design.dart';
import '../auth/phone_verification.dart';

/// Change the phone that is used for sign-in and SMS recovery. The backend,
/// not the profile form, is the authority for a verified number.
class ChangeLoginMobilePage extends StatefulWidget {
  const ChangeLoginMobilePage({super.key});

  @override
  State<ChangeLoginMobilePage> createState() => _ChangeLoginMobilePageState();
}

class _ChangeLoginMobilePageState extends State<ChangeLoginMobilePage> {
  final form = GlobalKey<FormState>();
  final mobile = TextEditingController();
  final password = TextEditingController();
  bool busy = false, showPassword = false;
  String? error;

  @override
  void dispose() {
    mobile.dispose();
    password.dispose();
    super.dispose();
  }

  Future<void> send() async {
    if (busy || !form.currentState!.validate()) return;
    final app = AppScope.read(context);
    final number = normalizeMobile(mobile.text)!;
    final old = '${app.profile['login_phone'] ?? ''}';
    final accountId = app.profile['id'];
    if (number == old &&
        '${app.profile['verified_login_phone'] ?? ''}'.isNotEmpty) {
      setState(() => error = 'This is already your verified login number.');
      return;
    }
    setState(() {
      busy = true;
      error = null;
    });
    FocusScope.of(context).unfocus();

    // Keep the password in memory only for this flow. It is never persisted.
    final currentPassword = password.text;
    bool verified = false;
    try {
      Future<void> request() async {
        await app.api.request(
          '/v3/phone/change/request',
          method: 'POST',
          body: {'phone': number, 'current_password': currentPassword},
        );
      }

      await request();
      if (!mounted) return;
      await Navigator.of(context).push<String>(
        MaterialPageRoute(
          builder: (_) => PhoneCodePage(
            phone: number,
            resend: request,
            verify: (code) async {
              final result = await app.api.request(
                '/v3/phone/change/confirm',
                method: 'POST',
                body: {
                  'phone': number,
                  'current_password': currentPassword,
                  'code': code,
                },
              );
              if (result is! Map ||
                  result['ok'] != true ||
                  result['login_phone'] != number) {
                throw StateError(
                  'The mobile change could not be confirmed. Sign in again.',
                );
              }
              verified = true;
              return 'verified';
            },
          ),
        ),
      );
    } catch (e) {
      if (mounted) setState(() => error = '$e');
    } finally {
      if (verified) {
        // The old session is already invalid on the server. Forget its saved
        // login hint even if the verification route was closed during the flow.
        if (mounted) {
          password.clear();
          feedback(context, 'Mobile updated. Sign in with your new number.');
        }
        await app.completeLoginMobileChange(old, number, accountId: accountId);
      } else if (mounted) {
        password.clear();
        setState(() => busy = false);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    return PopScope(
      canPop: !busy,
      child: PageBody(
        title: 'Change login mobile',
        children: [
          Surface(
            child: Form(
              key: form,
              child: Column(
                children: [
                  Align(
                    alignment: Alignment.centerLeft,
                    child: Text(
                      'New mobile number',
                      style: Theme.of(context).textTheme.titleMedium,
                    ),
                  ),
                  const SizedBox(height: 10),
                  TextFormField(
                    controller: mobile,
                    enabled: !busy,
                    keyboardType: TextInputType.phone,
                    onChanged: (_) => setState(() => error = null),
                    decoration: mobileDecoration(
                      context,
                      mobile.text,
                      label: true,
                    ),
                    validator: (v) => mobileError(context, v),
                  ),
                  const SizedBox(height: 14),
                  TextFormField(
                    controller: password,
                    enabled: !busy,
                    obscureText: !showPassword,
                    decoration: InputDecoration(
                      labelText: 'Current password',
                      suffixIcon: IconButton(
                        tooltip: showPassword
                            ? 'Hide password'
                            : 'Show password',
                        onPressed: () =>
                            setState(() => showPassword = !showPassword),
                        icon: Icon(
                          showPassword
                              ? Icons.visibility_off_outlined
                              : Icons.visibility_outlined,
                        ),
                      ),
                    ),
                    validator: (v) => (v ?? '').isEmpty
                        ? 'Enter your current password'
                        : null,
                  ),
                  if (error != null)
                    Padding(
                      padding: const EdgeInsets.only(top: 12),
                      child: Text(
                        error!,
                        style: TextStyle(color: colors.error),
                      ),
                    ),
                  const SizedBox(height: 16),
                  FilledButton.icon(
                    onPressed: busy ? null : send,
                    icon: const Icon(Icons.sms_outlined),
                    label: Text(
                      busy ? 'Please wait…' : 'Send verification code',
                    ),
                  ),
                  const SizedBox(height: 8),
                  Text(
                    'After verification, use the new number to sign in.',
                    textAlign: TextAlign.center,
                    style: Theme.of(context).textTheme.bodySmall?.copyWith(
                      color: colors.onSurfaceVariant,
                    ),
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}
