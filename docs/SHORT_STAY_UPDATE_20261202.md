# Short Stay & Guest Booking — Manage integration draft

## Baseline and deployment restrictions

Base archive: `StaySync_Manage_Updated_Source_20261202.zip` (the 15-file notification/support integration). This archive is a development candidate, not a production release. No APK was built, no repository was pushed, and no live data or Firebase configuration was changed. Existing notification/support changes are preserved. The local Windows branch may have changed since the archive; compare before merging. The feature is globally **off by default**. Enable only against an isolated QA database. The existing schema is extended with new tables via `Base.metadata.create_all`; take a backup and review migrations before deployment.

## Implemented code paths (not yet runtime-verified)

- Admin global enable/disable and latest bookings/revenue/status view. Owners opt in per dedicated vacant room, with nightly/weekly rates, optional food per guest per night, deposit, capacity and min/max nights. All amounts are integer paise. Dates are local Indian calendar dates; checkout date is exclusive. Room reservation locks and unique per-night keys prevent competing approvals. Existing V2 and V3 monthly room allocation/edit paths are guarded for dedicated inventory. The model deliberately reserves **whole rooms**, not individual shared beds. Active, overdue and cleaning states prevent release without owner confirmation. Monthly accounts and billing are separate.
- Explore server-to-server availability, booking creation and status routes; Explore UI/backend is not present in this archive. Owner cannot create walk-in requests in Manage; new requests must enter through the authenticated Explore bridge. No payment is automatically charged.
- Owner approval/rejection with response notes and email attempt, cancellation/no-show, automatic email invitation attempt after approval (delivery status tracked; retry via Invite while not activated), check-in, check-out, extension approval/rejection, manual payment/refund recording and cleaning readiness. Existing email providers reused; email service must be configured. Guest credential is a single-use 24-hour activation code, not an emailed permanent password. Guest chooses a password and signs in with booking ID. Guest session is separate from resident JWT and restricted to booking scope; PG services only during checked-in dates. Historical statement and review available after completed checkout. Guest sessions expire after 24h. Basic booking-scoped food menu, facilities and owner/guest service message thread. Owner alert jobs for incoming booking, extension, departure request, service request reuse existing notification pipeline.
- Guest UI added to sign-in screen. Owner feature menu includes Short Stay Requests; Platform Admin has Short Stay Management. UI uses text date/rate fields and reservation list rather than a full visual calendar. Existing Owner web app is preserved; short stay is currently exposed in Owner mobile, not Owner web.

## Integration contract for Explore backend

Generate a random 32+ character secret, set `SHORT_STAY_INTEGRATION_KEY` in Manage and the Explore **backend** only. Never embed it in Flutter, JavaScript, mobile builds or public config. The bridge authenticates the calling service, not the end user. Explore must authenticate its customer, verify their contact details, enforce customer-to-booking ownership, rate-limit calls, handle retries and prevent cross-account disclosure before exposing these routes. Use TLS in production. Do not expose the bridge as a public proxy. Manage is authoritative for reservation and final price.

| Method | Path | Parameters |
| --- | --- | --- |
| GET | `/api/short-stay/availability` | `arrival=YYYY-MM-DD&departure=YYYY-MM-DD&guests=1&food=true` |
| POST | `/api/short-stay/requests` | JSON below |
| GET | `/api/short-stay/requests/{booking_id}` | Use booking ID associated with the authenticated Explore customer |

All three require `X-Short-Stay-Key`. Example request body (synthetic):

```json
{"room_id":123,"name":"QA Guest","email":"guest@example.com","phone":"9876543210","arrival":"2026-12-10","departure":"2026-12-13","guests":1,"food":true}
```

Do not treat a submitted request as a confirmed booking. Approval reserves inventory. Owner email invitation is accepted/failed, not proof of inbox delivery. Keep guest session tokens out of logs. Guest login route `/api/short-stay/guest/login` uses `booking_id`, `secret` (activation code or chosen password) and `password` (first activation only). All guest self-service routes use its opaque bearer token. Do not reuse resident tokens. No financial gateway is connected to these records: owner records verified money received/refunded outside the app. The statement is not a tax invoice.

## Remaining work before release

- Actual Explore search/booking interface and verified server integration; idempotent request retries, mapping to Explore listing IDs and verified customer accounts.
- Dedicated shared-bed inventory, visual calendar, maintenance schedules, AC/gender filters, granular meal choices and check-in/out times, weekend pricing, cancellation policies, payment holds, early/late checkout pricing and corporate/GST invoices.
- Existing-account reuse, phone OTP and identity-document verification, guest password recovery, QR check-in, guest data retention/deletion/legal consent, verified reviews publication, real-time community/announcements, full Help & Support integration, guest push token registration and automated guest reminders. Owner notification delivery must still be tested on device. No automatic guest SMS or push delivery is implemented.
- Payment gateway, payment-proof workflow, immutable accounting/invoices, refund reconciliation, subscription/commission feature controls, per-PG admin overrides, detailed audit/reporting, and Owner web short-stay parity.
- Previous release outstanding: help-ticket screenshot attachments, combined backend test isolation, and actual Android sound/pop-up/background delivery.

## Testing on Windows (no APK build yet)

Use the existing backend venv and a fresh QA database, not production data. Disable push and do not enable live email during automated tests (the new test mocks its invitation email). Run in `backend`:

```powershell
$python = "$PWD\.venv\Scripts\python.exe"
$qa = "C:\PG-Platform\StaySync_ShortStay_QA_$(Get-Date -Format yyyyMMdd_HHmmss)"
New-Item -ItemType Directory -Path $qa -Force | Out-Null
$env:DATABASE_URL = 'sqlite:///' + (($qa -replace '\\','/') + '/short_stay.db')
$env:SECRET_KEY = [guid]::NewGuid().ToString('N')
$env:DEMO_SEED = 'false'
$env:PUSH_ENABLED = '0'
$env:TRIAL_ENFORCEMENT_ENABLED = 'false'
$env:COMEIN_PRIVATE_STORAGE = "$qa\private"
$env:COMEIN_CHAT_STORAGE = "$qa\chat"
& $python -m pytest tests/test_short_stay.py -v --tb=short
```

Then test existing modules in isolated processes as previously done; run Flutter `flutter analyze --no-pub` and `flutter test --no-pub`, and Admin `npm run build` separately. Do not build an APK until the user approves the remaining scope. Test PostgreSQL concurrency and check-in/check-out races as well as SQLite. The new integration test was authored but could not run in the artifact environment due to missing `pwdlib`; Python syntax was checked. Flutter/JS builds were not run in this artifact environment. This is not an acceptance or production-readiness certification.
