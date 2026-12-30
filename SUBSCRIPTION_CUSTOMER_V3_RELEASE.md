# Stay Sync Manage — Subscription customer experience and mobile UI correction

Release: 2026-12-17, revision 6021 (recommended local Android build number). Base: `StaySync_Manage_Complete_Direct_UPI_GST_20261217.zip`.

## Delivered
- Restored the earlier two-column owner Manage feature tile presentation, responsive to wider displays. Kept all latest feature routes. Removed its extra top app bar; corrected the AppShell empty SafeArea when there is no notification banner. Bottom navigation and notification access elsewhere remain intact.
- Clean subscription page in Flutter and React with backend-driven volume tiers, entitlement state, 15-day trial for eligible organizations, monthly/quarterly/annual quotes, final-price confirmation, billing history and direct UPI checkout. Owner web sidebar has a dedicated Subscription item. Rent collection settings are unchanged.
- Default tiers: Starter 1–60 ₹29, Growth 61–150 ₹26, Business 151–250 ₹23, Scale 251–500 ₹20, Enterprise 501+ custom (per resident per month). Admin overrides remain authoritative. All paid tiers retain the existing feature entitlement, with the resident count determining the volume price. No new feature-based access restrictions were invented.
- Billing form validates trimmed name, address, state and optional GSTIN before submit, with state dropdown. Backend validation errors are mapped to readable messages rather than raw Pydantic arrays. GSTIN checksum and tax registration checks remain server-side.
- Missing tax profile prompts for billing details only when required. Zero billable residents have no amount due, but the catalog still shows the actual starting rate. API or quote failure never renders a made-up zero amount.
- GST is still computed server-side and shown in statutory invoice PDFs and admin reports. The customer plan page shows only the rate, any necessary plain-language tax notice, final payable price and optional billing details. No change to configured tax-inclusive/exclusive pricing.
- Both clients confirm the exact server quote. New optional expected_amount_cents invoice parameter rejects price changes before a new invoice is issued, and rejects conflicting term/amount when an invoice already exists. Existing callers remain compatible. Manual verified UPI payments, amount-specific QR, duplicate safeguards and immutable invoice history retained.
- No new migration, dependency, deletion, or change to Explore. Existing SQLite billing ledger, admin settings, customer records, UPI and GST configuration are retained.

## QA executed
- 47 backend tests passed across nine suites in isolated test databases: new customer catalog/quote guards (3), direct UPI (5), historic GST billing (2), cross-product integration (4), platform admin (1), v3 regression (23), platform operations (7), trial enforcement (1), QR persistence (1).
- 52 owner web Node contract tests passed, including 3 new subscription contract tests. JSX parser reports zero syntax diagnostics in both changed JSX files. Python compilation passes for the changed modules and test.
- An initial run accidentally reused billing ledgers from previous QA, causing 2 duplicate/paid invoice failures. The final run used fresh isolated ledger and application database paths and passed all selected tests. No production database was involved.
- The backend integration tests use the existing temporary pwdlib-compatible test adapter in this environment; it is excluded from the delivered source. Run with actual dependencies on Windows.
- Three Flutter widget tests are included (zero-resident plan display, invalid billing form, friendly HTTP 422). Not executed here: Flutter SDK unavailable. Production Vite build not executed: required Vite package not in offline npm cache. Local Android compilation, real mobile UI, browser visual acceptance, live QR/deep-link and actual merchant bank verification remain required.
- No claim of automatic bank verification or recurring UPI AutoPay. Subscription coverage is still calendar-month based with manual renewal and verified activation. Advanced prior release items (credit/debit notes, statutory reporting, automatic expiry/recovery, new rent/guest direct QR UI, iOS-specific integration) are not completed by this UI patch. Review direct UPI GST release notes for outstanding items.

## Apply safely
1. Back up the existing Manage project, including manual_qa databases and existing private configuration. Stop Manage API and owner frontend before patching. Do not touch Explore or old gateway volumes.
2. Extract the patch into `C:\StaySync-Integration-QA\Manage` (ZIP paths are relative to Manage project root). Alternatively extract full source to a new directory, retaining original QA data and environment.
3. Restart the existing Manage QA backend with the same persisted keys and exact database paths. No new dependencies or migrations for this patch.
4. Run backend tests in isolated databases, web contract tests, `npm.cmd run build`, then `flutter analyze`, `flutter test`, and build APK 6021. Install with adb install -r. Do not uninstall.
5. Verify actual resident count, billing profile validation, all tier rates, plan dates, monthly/quarterly/annual quotes, QR total, UTR submission, bank review, activation and invoice download on the local device. Do not enable live payments or GST without approved merchant details and valid GST configuration.
