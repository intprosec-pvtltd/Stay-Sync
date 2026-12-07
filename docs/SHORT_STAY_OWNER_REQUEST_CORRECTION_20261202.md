# Short Stay — owner request-only correction (2 December 2026)

Baseline: StaySync_Manage_ShortStay_Development_Source_20261202.zip, already merged and validated on Windows. This update does not change Explore, Owner web, Platform Admin, or the existing resident, support or notification files. No APK, push or database migration.

## Changes
- Removed the Manage mobile Walk-in button and POST /api/v3/short-stay/bookings; GET remains. The only booking creation route is POST /api/short-stay/requests, guarded by the server-side integration key. Existing bookings remain intact.
- Owner app shows incoming requests first, confirmed/history second, and collapsed room settings. Review shows dates, food preference, guests, selected room and existing quoted price with deposit. Approval is disabled in the review dialog if unavailable; the server independently rechecks and reserves the room on approval.
- Added GET /api/v3/short-stay/bookings/{bid}/availability (owner and tenant scoped). It is advisory, not a reservation. The approval endpoint remains authoritative.
- Owner can enter a response note (up to 500 characters) on approve or reject. Notes are stored in existing booking events and exposed to the authenticated Explore status API. Approval invitation email contains quoted amount and owner note. Rejection attempts a notification email without generating credentials; email status is accepted/failed, not proof of delivery. No automatic retry for rejection email. Existing activation, guest service and departure workflow retained.
- No schema changes. This correction uses existing dedicated-room inventory and room-specific requests; alternate room offers, property-level unallocated requests and quote negotiation are not implemented. Shared beds remain outside the current scope. Owner web intentionally unchanged; Explore integration deferred.

## Verification
Python syntax: passed. New/updated integration assertions cover removed POST (405), bridge access (403 without key), cross-tenant availability (404), availability before/after reservation, response note and rejection email, and existing guest lifecycle. Runtime test collection in artifact environment failed because pwdlib is absent. Flutter SDK unavailable; analyzer, tests and device UI must be verified on Windows. Prior test results apply to the previous archive, not this correction.

## Windows
Stop local servers before merge. Use the companion merge script (checks archive and old/new file hashes and backs up touched files). Use a new isolated SQLite QA database with DEMO_SEED=false, PUSH_ENABLED=0, mocked email and isolated storage, as in SHORT_STAY_UPDATE_20261202.md. Run `python -m pytest tests/test_short_stay.py -v --tb=short` using the project venv, then `flutter analyze --no-pub` and `flutter test --no-pub`. No APK build until approved. Actual Explore delivery and physical-device notifications remain unverified.
