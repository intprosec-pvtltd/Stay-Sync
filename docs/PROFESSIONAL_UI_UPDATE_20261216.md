# Stay Sync Manage — Professional UI update

Release baseline: `StaySync_Manage_Complete_Support_API_Update_20261216.zip` (334 files). This update is a presentation-layer refinement of the delivered Support & API Management V2 source. It is not a replacement backend or an expansion of assistance privileges.

## Implemented changes

### Owner web dashboard
- Consistent plum navigation, light neutral workspace, more readable page titles and descriptions, active navigation and keyboard focus indicators.
- Overview welcome panel, icon-supported metrics, and an actionable pending-payment and unresolved-maintenance summary using existing response data. Missing summary data is shown as unavailable, rather than generating sample figures.
- Consistent card, table, form, button, empty-state and modal styling across the existing owner modules; distinct ticket status labels and conversation styling.
- Improved ticket list instructions and numbered Account Assistance steps. Existing profile-only Settings, icon-only sign-out and background refresh behaviour retained.

### Platform admin dashboard
- Grouped navigation and page descriptions, improved layout and hierarchy for existing administrative pages, consistent form controls and tables.
- Customer Support ticket status treatments, more clearly delineated ticket details, conversation styling, and action areas.
- Unified API Management tabs and provider cards, readable usage statistics, filters, activity status treatments and configuration forms. Labels distinguish recorded non-failed attempts from guaranteed delivery; missing metrics are not presented as live measured values.
- Account Assistance workspace and session information styling remain separate from regular support tickets. Existing server-enforced restrictions and code/session lifetimes are unchanged.

### Flutter mobile application
- Improved shared light/dark component styling, page background, headings, cards, input focus, navigation sizing and action hierarchy. Existing login branding and authentication flow remain intact.
- Dashboard greeting appears before quick links, improved metric readability, and masking of additional rent amounts when the owner hides financial information.
- Management directory grouped into property/resident, finance, operational and account tasks; retained all route entries and removed a misleading fixed subscription amount from the directory label (no pricing change).
- Dedicated Support & Assistance account group, clearer support ticket creation, current-page ticket counts, readable status chips, conversation and empty-state treatment.
- Account Assistance introduction, explicit consent-related steps, code display and session status treatment. Support code remains single-use, five minutes; session remains up to 24 hours.

## Scope boundaries
- All original 334 source paths are preserved. Backend source, API routes, database migrations, dependencies, payment logic, login and short-stay business logic are unchanged from Support & API Management V2.
- This is a shared visual-system update plus targeted screen improvements, not an individually redesigned or visually verified version of every screen. Existing underlying screens and workflows remain in the complete archive.
- Previous limitations remain: restricted assistance workspace rather than full customer-screen impersonation; provider registration is not automatic API integration. Google/2Factor and other uninstrumented integrations, actual provider billing/quota synchronization and credentials remain separate work. No fake usage data has been introduced.
- No production database or VPS changes made. Existing QA database and installed application data need not be reset. Existing Firebase, signing and environment configuration excluded from the original upload are not included; retain original local configuration where needed.

## Validation performed here
- Node web contract/regression tests: 42 passed, 0 failed (38 existing + 4 new).
- Parsed all 12 React JSX files using TypeScript parser and all 9 CSS files using PostCSS, with no parse errors.
- Verified every baseline path is in the resulting complete ZIP and backend files are byte-identical to baseline.
- Two new Flutter widget tests exercise the shared support introduction on narrow screens with light and dark themes. These are included but not executed here.
- Fresh Vite builds unavailable: offline npm dependency installation returned ENOTCACHED for Vite 6.4.5. Flutter SDK is unavailable in this environment. Actual Flutter analyzer, widget tests, Android builds and live browser/phone usability checks remain pending on Windows. No claim of production readiness or pixel-perfect rendering is made.

## Windows verification
1. Stop the owner and admin Vite processes (Ctrl+C). Keep a copy of any local edits made since the baseline archive. The small patch overwrites only the listed source files. Extract into the existing QA project root (not into an extra nested directory).
2. Run `scripts/Test-SupportGuestRelease.ps1` with the existing backend Python interpreter and `-WebBuild -MobileTest`. The existing QA script discovers all web tests and Flutter tests automatically. Expected selected count if all existing and new tests pass: backend 53, web 42, Flutter 40; total 135. This is an expectation, not a new test result.
3. Restart the owner and admin web services and check responsive navigation, tables, forms, error states, settings, support tickets, assistance and all six API tabs. Retain the existing manual_qa database and existing backend environment. No migration required.
4. Build the debug mobile APK with a higher version code (6016, assuming 6015 currently installed) and API_URL=http://127.0.0.1:8000; install with ADB -r on the same QA-signed package. Keep adb reverse and local QA backend running. Do not deploy to live systems before manual acceptance.
