# Stay Sync Manage — mobile runtime stability update

Baseline: StaySync_Manage_Complete_Direct_Import_Update_20261216.zip.

## Changes
- Isolate app-level navigation from ordinary controller notifications; reset authenticated route tree on identity/phase changes.
- Ignore out-of-order state responses and responses belonging to previous sessions. Guard logout, renewal and disposed controller paths.
- Keep externally owned dialog text controllers alive until exit animation completes (help tickets, assistance, short-stay action and identity proof dialogs).
- Use non-listening context reads in asynchronous API/event paths; capture login and signup validation strings during build; cache route dependencies for periodic support polling.
- Guard guest and chat callbacks after disposal. Use current bearer token for subscription requests.
- Enable Short Stay in mobile navigation without a build-time opt-in. Keep strong password checks.
- Add three Flutter regression tests covering dialog lifecycle, state refresh order and navigation/session changes.

## Verification and limitations
49 existing web contract tests passed (no web or backend source changes). Flutter SDK is unavailable in the packaging environment; new Flutter tests, analyzer and APK build are NOT run here. The screenshot is a Flutter inherited-element descendant assertion, but the full device stack trace was not provided, so the exact triggering path remains unconfirmed. These are targeted lifecycle fixes, not a guarantee that every runtime error is resolved. Test on the actual device with debug assertions enabled. Firebase live delivery and gateway setup remain separate outstanding acceptance checks.

Apply patch at C:\StaySync-Integration-QA\Manage, retain local Firebase configuration and databases, then run flutter analyze, flutter test, and build with API_URL=http://127.0.0.1:8000 and build number 6019 (or higher than installed). No backend/Explore restart is required for this mobile-only patch.

## Compilation hotfix
The Windows analyzer reported expected_token at auth_screens.dart:394:84. Removed the extra closing parenthesis in RecoveryScreen TextFormField validator. All other source files remain byte-identical to the mobile runtime baseline. Archive CRC and file preservation verified; Flutter analyzer, tests and physical-device validation must be rerun on Windows.
