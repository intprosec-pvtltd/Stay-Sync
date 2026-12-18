# Stay Sync Manage — Clean dashboard layout update

Baseline: `StaySync_Manage_Complete_API_ShortStay_Update_20261216.zip` (344 files).

## Changes
- Manage Admin Short Stay: removed the entire redundant Booking activity banner (including Always enabled and eligibility explanation). Booking metrics now follow the page heading. Removed the visible register explanation and polling interval; preserved the 1,000-record limit in the compact metric label and heading tooltip. Search, filters, pagination, statuses, and background reads are unchanged.
- Manage Admin: removed the shared copyright/restricted-access content footer from all dashboard pages, including its CSS. This does not remove any authentication or authorization controls.
- Both web dashboards: removed repeated page-description subtitles; retained actual page titles, navigation, company logos and account controls. Removed redundant owner overview text.
- API Management: removed the visible automatic update interval, retained last-updated time, existing provider registry, warnings about cost/delivery semantics and polling.
- Mobile home/management directory: removed redundant generic dashboard and directory subtitles; retained resident property/room context, functional descriptions, branding and navigation.
- Important security/consent, payment, validation, empty-state and failure notices remain. The marked footer is the content footer, not the sidebar/login branding or mobile navigation.

## Verification
- Node web tests: 49 passed, 0 failed (including 3 new cleanup regressions, and 2 existing presentation assertions adjusted to the new requirement).
- TypeScript JSX parser: 12 files parsed without diagnostics; PostCSS: 10 stylesheets parsed.
- Backend files byte-for-byte unchanged compared with baseline. No new database migrations or changed booking availability logic.
- Full Vite build, Flutter analysis/tests, APK build and visual acceptance require local Windows verification (Vite dependencies and Flutter SDK not available here). No claim of physical-device verification.

## Apply
Use the incremental patch only on the previous API/Short Stay release. Back up local edits; stop both Vite servers before applying. Existing backend can stay running. Run `scripts/Test-SupportGuestRelease.ps1 -PythonExe <local-python> -WebBuild -MobileTest` and restart both dashboards. Rebuild the mobile APK with a version number above the installed QA version and install it with matching signing keys. No database reset, account deletion or production deployment required.
