# Notification and support update — 2026-12-02
Base archive c047120. Source-only integration, not a validated production release.

## Changes
- Existing support OTP flow preserved; admin can instead request explicit in-app approval. Request expires after five minutes, diagnostic access after fifteen minutes, with existing scope restrictions and audit records. Revocation ends access immediately on server.
- Help ticket text conversations, categories, history, admin replies and closure. Screenshot upload not implemented in this update.
- Shared resident/owner Android notification permission explanation, daily-at-most dialog on shell entry, persistent non-blocking reminder when denied, settings shortcut, resume check, last reported account status in admin. Status is last report, not live and not per-device. Missing Firebase is shown in notification preferences.
- New high-importance Android channel `staysync_alerts_v2`, explicit default sound/vibration and pre-Android-8 defaults; manifest and FCM payload match. User OS mute/DND still takes priority. A new channel has its own settings; users should review them. Existing old app builds may use fallback channels until updated.
- Notification taps route to the in-app Notifications list; existing alert list handles destination navigation. Cold-start taps on locally generated foreground alerts not separately validated. iOS/APNs not configured or tested here.
- New SQLAlchemy tables created by existing startup create_all. No destructive migration. Account deletion cleans new records.

## Local validation
Python source compilation passed. Backend pytest collection blocked by missing pwdlib; installing packages failed due DNS/network restriction. Flutter/Dart and Android SDK are not available here; admin dependencies are not installed. No runtime, physical phone, or production Firebase validation. Do not deploy before those tests.

## Windows local test
From backend (use isolated SQLite, not production):
```powershell
python -m pip install -r requirements.txt -r requirements-dev.txt
$env:DATABASE_URL='sqlite:///./staysync_support_qa.db'
$env:DEMO_SEED='false'
$env:PUSH_ENABLED='0'
python -m pytest -q tests/test_platform_operations.py
```
From platform-admin: `npm ci` then `npm run build`.
From mobile: `flutter pub get`, `flutter analyze`, `flutter test`.

## Live push prerequisites
Set backend PUSH_ENABLED=1 and FIREBASE_SERVICE_ACCOUNT_JSON using a server secret, never package the service account. Build Android with the actual Firebase client identifiers for com.intprosec.pg_resident:
```powershell
flutter build apk --debug --dart-define=API_URL=https://manage-api.intprosec.com --dart-define=FIREBASE_API_KEY=$env:FIREBASE_API_KEY --dart-define=FIREBASE_APP_ID=$env:FIREBASE_APP_ID --dart-define=FIREBASE_SENDER_ID=$env:FIREBASE_SENDER_ID --dart-define=FIREBASE_PROJECT_ID=$env:FIREBASE_PROJECT_ID
```
Use a staging API instead of production for initial integration. Test on both resident and owner: fresh permission grant/denial, settings return, sound and heads-up in foreground/background/normal close/locked device, DND and muted channel, token refresh/logout, tap to notification list, support reply and consent expiry/revoke. Force-stop prevents delivery until reopen. Verify worker logs and API usage without exposing secrets. Verify notification channel settings and no unexpected account data on lock screen. Source archive version is 1.0.0+4; set a versionCode higher than all Play Console uploads before release. No version change was made here.

## Archive hygiene
Removed bundled Windows .venv-test and private/chat/subscription upload runtime directories (may contain personal information); not source code. Recreate runtime directories through app setup; retain production storage separately. No changes were made to live data or GitHub.
