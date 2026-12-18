# Stay Sync Manage — Guest access, help desk and API cost update

Source baseline: uploaded `StaySync_Manage_Latest_20261216_104624.zip` (main, base commit e2314ca, plus local working-tree changes). This update is a source snapshot, not a Git commit or deployed release.

## Changes

### Short-stay guest access
- Explicit activation / returning sign-in mode, while retaining compatibility with legacy requests that omit `mode`.
- Booking ID normalization for upper-case and copied whitespace. Clear messages for activation state, expired invitation, invalid credentials and lockouts.
- Owner can resend an invitation to an unactivated guest, including when a successful prior invitation has expired. Activated guests have a separate password-reset action. Reset messages only go to the booking email; existing password remains valid until the guest redeems a fresh one-time code. Redeeming it rotates the session and changes the password. The owner never sees the code or guest password.
- Invite generation uses a fresh one-time token, 24-hour expiry, hash-only storage and guarded delivery-state updates to avoid an older send overwriting newer state. Inactive stays cannot log in. Existing lockout and checkout restrictions remain.
- HTML and equivalent plain-text invitation/reset messages, with escaped dynamic content, formatted booking data, activation instructions and security notice. Mailjet, Resend and SMTP transports accept HTML. Provider acceptance is not a delivery guarantee.
- Email attempts are attributed to the requesting owner/property for cost reporting where property attribution exists.

### Help desk and temporary diagnostic access
- New owner-web Help & support navigation and ticket center, with creation, reply, reopening, timestamps, status filtering, paging and resolution display. Separate consent-only support access section adds approval and revoke actions.
- Mobile help center: subject/category/description, input validation, conversation history, paging, status filter, reply and reopen. Improved access-request explanations and status. Support push-open routes use the corresponding screen for FCM messages; the existing native foreground notification remains a generic notification-inbox link.
- Platform admin ticket management: count summary, status/category filters, current-page search, paging, assignment/release, priority, reply, in-progress/waiting statuses, resolution and reopen. Existing consent-based diagnostics remain separate and read-only. Assignments are coordination metadata for platform administrators, not additional authorization to read customer records.
- Ticket metadata uses new `platform_help_details` table; existing ticket records remain readable without a backfill. New ticket metadata is included in eligible account-erasure cleanup. Ticket actions and diagnostic access still require the existing platform authentication; customer ticket reads/writes are scoped to the authenticated account and tenant.

### API Cost & Revenue Management
- Existing monthly provider rates, budgets, invoice reconciliation, revenue, breakdowns and CSV export retained. Added cost/usage grouping by provider operation, CSV operation section, refresh control and copying missing monthly rates (never overwrites existing rates).
- Added cost-catalog entries for 2Factor, AWS SES and Cashfree Secure ID; this does NOT activate or install those integrations. Existing Twilio, FCM, SMTP, Mailjet and Resend instrumentation is retained; SMTP activity appears under SMTP regardless of the underlying relay. Actual provider bills/rates must be entered by authorized staff; no invented live quota, credits or spend. Provider charges for failed or retried calls depend on the actual contract and are not guaranteed by estimated figures.

## Validation performed in this environment

- Python syntax compilation: passed.
- Dependency-free backend unit tests (invitation formatting/escaping and existing short-stay capacity/policy): 20 passed.
- Existing and new web contract tests: 24 passed.
- Modified JSX files parsed with TypeScript JSX parser: passed (syntax only, not a browser or production build).
- Backend guest integration: 1 passed, including activation, password reset, previous-session rejection and checkout. Backend platform operations: 7 passed, including ticket lifecycle and rate-copy tests. The older short-stay integration test (1 passed) and account deletion/security tests (6 passed) also passed using the adapter. The older short-stay test was corrected to match the uploaded source’s existing requirement to collect a deposit before check-in and invalidate sessions at checkout; production business rules were not relaxed. All four runs used isolated SQLite data, synthetic accounts, mocked provider delivery and a temporary Argon2-based QA adapter because the actual `pwdlib` package could not be installed. The adapter is NOT in this ZIP. These are provisional integration results, not normal dependency acceptance tests.
- Normal backend integration tests initially failed at collection (`ModuleNotFoundError: pwdlib`); an installation attempt could not obtain the package. Full owner/admin Vite builds could not run because `vite` was not cached and dependencies could not be installed offline. Flutter/Android SDK is unavailable here. No live VPS, PostgreSQL, real email/SMS/push delivery, browser/device testing, APK/AAB generation, or live Explore integration test was performed.

## Safe local QA (Windows PowerShell 5.1)

1. Extract the new source ZIP to a NEW folder, for example `C:\StaySync-Manage-QA\SupportGuest_20261216`. Do not overwrite your existing repo, and do not copy production `.env` into QA.
2. Use the existing local virtual environment if complete, or create a QA environment with Python 3.11/3.12 and install `backend\requirements-dev.txt`.
3. From extracted folder run:

```powershell
$root = 'C:\StaySync-Manage-QA\SupportGuest_20261216'
Set-Location $root
py -3.11 -m venv backend\.venv
& .\backend\.venv\Scripts\python.exe -m pip install -r .\backend\requirements-dev.txt
powershell -ExecutionPolicy Bypass -File .\scripts\Test-SupportGuestRelease.ps1 -WebBuild -MobileTest
```

If using a pre-existing complete Python environment, pass `-PythonExe 'C:\path\to\python.exe'` to the script and omit creating a new environment. The script uses separate temporary SQLite and billing files; it does not require production credentials. Restore only approved QA Firebase client configuration if the mobile build requires it; private signing files and environment secrets were excluded from the uploaded snapshot and cannot be reconstructed. The original source version report is retained unmodified as historical baseline evidence.

4. On a staging server using a backed-up or synthetic database, confirm that the new `platform_help_details` table is created by the existing SQLAlchemy startup `create_all` flow. No destructive migration is intended. Do not give the application broader DB permissions merely to create tables; have an authorized database administrator create the additive table if necessary.
5. Configure staging email with test recipient and use the staging API endpoint for web/admin builds and mobile builds. Use `--dart-define=ENABLE_SHORT_STAY=true` for the owner mobile short-stay feature (existing compile-time flag intentionally preserved). The guest login entry is available independently. Verify `VITE_API_URL` for web and platform-admin.
6. Run the existing full regression suite (`scripts\Test-Phase2.ps1`) using a separate QA environment; check any QA-only test skips. Run the following manual acceptance checks:
   - Explore request → owner approval → real test invitation → first activation → logout → password sign-in; resend expired invitation, reset an activated account, verify previous password and session invalidated only after reset is completed. Confirm revoked/completed booking cannot sign in; guest token cannot access resident APIs.
   - Mobile resident and owner ticket creation, platform-admin reply, status changes, priority, assignment, customer notification, resolve and reopen. Verify a different user cannot read/reply to another ticket; approve/reject/revoke diagnostic access; expired access must fail.
   - Web owner Help & support navigation, create/reply/reopen, filters and consent actions. Check desktop/mobile width, empty states, slow connections and errors.
   - API costs: select period, record test provider attempts, save rates and budgets, reconcile invoice, copy missing rates from another period, filter details and export CSV. Confirm actual provider billing data before relying on totals.
7. Do not deploy until acceptance checks pass. Back up original source, PostgreSQL and subscription SQLite ledger, storage, Nginx configuration and existing builds. Deploy backend first, then web/admin builds, then updated mobile build. Verify health, sign-in, invitation, ticket and Explore flows against staging before production.

## Build notes

Use the staging URL for QA APK. Example from the extracted `mobile` folder:

```powershell
flutter pub get
flutter build apk --debug --dart-define=ENABLE_SHORT_STAY=true --dart-define=API_URL=https://YOUR-STAGING-API
adb devices -l
adb install -r .\build\app\outputs\flutter-apk\app-debug.apk
```

The uploaded `pubspec.yaml` reports `1.0.0+4`; it is not evidence of the current Play Store build. Keep the existing package ID and signing identity, and choose a versionCode greater than the actual latest Play Console version before producing a release AAB. Do not publish this QA APK. Firebase, SMTP, DLT/SMS, gateway credentials and production deployment configuration must be restored locally, not shared in the ZIP.
