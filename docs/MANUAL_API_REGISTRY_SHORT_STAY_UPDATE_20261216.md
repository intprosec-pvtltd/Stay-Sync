# Stay Sync Manage — Manual API Registry & Short Stay Management

Release: 16 December 2026. Baseline: `StaySync_Manage_Complete_Professional_UI_20261216.zip`.

## API Management

- Provider cards and configuration list are sourced solely from `platform_api_provider_config`, not the hardcoded transport identifier catalogue. A database without manually configured entries shows zero registered providers and an Add API provider action.
- Existing configured entries, including archived entries, remain available. The release does not delete customer records, provider configuration, usage events, rates, invoices, or credentials.
- Previously reserved built-in identifiers can now be manually registered (e.g. `resend`, `google_maps`, `fcm`, `smtp`, `2factor`). Use the same identifier emitted by a supported transport to associate its telemetry. Built-in billing units remain fixed. Duplicate registry keys return HTTP 409. Editing an unregistered key returns 404.
- Cost & Revenue no longer includes zero-activity hardcoded provider placeholders. Reports include manually registered providers plus providers with actual usage, rates or invoices for that report month. Historic and pre-registration telemetry stays visible in usage, activity and financial reporting, even if no card is registered. The rate form no longer defaults to Twilio.
- Registry entries are metadata; they do not automatically enable or implement external transports. Existing instrumented transport functions and their internal identifiers remain intact, and no arbitrary external URLs are executed. Previous integration limitations remain unchanged.

## Short Stay Management

- Global availability is always true, including for existing databases where a legacy switch row is false. The older settings endpoint accepts `enabled: true` for compatibility and rejects `enabled: false` with HTTP 409. No platform enable/disable button remains.
- Property/room inventory configuration, dedicated capacity, occupancy, cleaning status, check-in/out, booking approval, tenant isolation and bridge authentication are unchanged. Enabling the feature does not make all rooms automatically bookable.
- Redesigned admin page includes an availability indicator, five live summary cards (recent bookings, awaiting approval, currently staying, overdue checkout and net collected), search, property and status filters (including no-show), pagination, colored statuses, responsive table, empty/loading/error states and automatic background refresh every 30 seconds.
- The register and summary cover the latest 1,000 records returned by the existing backend, not an unbounded lifetime financial report. Net collected is recorded payments less refunds. No fabricated statistics.
- Owner and mobile source files are unchanged. Both receive enabled status from the updated backend.

## Validation

- 46/46 web contract and logic tests passed (42 baseline + 4 new).
- 2/2 new backend integration tests passed, including empty registry, known provider manual creation, duplicate prevention, preserved telemetry/rates/invoices, legacy disabled switch, and rejection of global disable.
- 14/14 targeted existing backend tests passed: short-stay lifecycle (1), production guest workflow (1), platform operations (7), support management V2 (5).
- Backend integration tests ran in separate SQLite databases using a temporary Argon2 adapter because `pwdlib` is unavailable in the execution environment. This adapter is not part of the delivered archive. All external calls used test fixtures/synthetic telemetry; no live provider integration was tested.
- Python AST parsing (4 files), JSX/JS syntax parsing (4 files) and CSS parsing passed. Fresh Vite build and actual browser rendering were unavailable because dependencies are not cached; Flutter source is unchanged and Flutter is unavailable here. PostgreSQL and full Windows QA remain required before deployment.
- The QA PowerShell script now includes the new backend suite. Full QA must run in isolated databases using normal installed dependencies on Windows.

## Apply to existing QA

Stop QA backend and web servers; back up source and QA databases. Extract the patch into `C:\StaySync-Manage-QA\SupportGuest_20261216` (or extract complete archive into a separate clean directory). Run `scripts\Test-SupportGuestRelease.ps1` with the existing Python interpreter, `-WebBuild` and `-MobileTest`. Restart the backend using the existing `manual_qa` database and existing signing secrets if possible; no DB reset, destructive migration or new APK is needed for this specific update. Refresh platform admin after restarting Vite. Do not deploy until manual acceptance testing passes.
