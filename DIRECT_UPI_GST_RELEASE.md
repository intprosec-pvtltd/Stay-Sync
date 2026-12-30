# Stay Sync Direct UPI + GST — release and QA notes

Release: 2026-12-17 | Local acceptance candidate; not production certified.

## Delivered
- Remove the active GitHub/Laravel gateway client from both products; retain old tables, payment records, uploaded QR metadata and historical documentation. New platform payment orders are created by the existing Python backends. No PHP, MariaDB or gateway API credentials needed.
- Manage: resident-only slab pricing, ₹29 up to 60, ₹26 up to 150, ₹23 up to 250, ₹20 up to 500, configured custom rate above 500. No owner fee on new invoices. Whole-count slab (not marginal). Monthly, quarterly and yearly terms; immutable price/count/tax snapshot, overlapping-period prevention, discounts/custom rates via admin APIs, existing subscription activation journal, history. Existing trials, access and renewal logic retained.
- Explore: configured listing price and duration, direct QR/UPI intent, independent/Manage-linked owner flows, existing complimentary entitlement logic, bank-reviewed payments and publication approval. Renewal uses configured listing fee.
- Both: exact paise amounts, UPI reference, generated PNG QR, payment URI, GST profile and supplier settings, GSTIN syntax/checksum, intra/inter-state split, tax-inclusive/exclusive configuration, PDF invoice records and GST CSV reports, normalized bank CSV matching, manual bank-credit verification, audit and duplicate-reference controls. No payment success is trusted merely from client response or screenshot.
- Android owner checkout includes native UPI-app chooser; React web checkout offers UPI link and QR. Existing owner rent/guest payment pathways remain unchanged.

## Important limitations / remaining requirements
- UPI and GST are disabled initially. Enable only with verified merchant UPI account and legitimate GST registration, confirmed SAC, rate and place-of-supply rules. GSTIN checksum is not registry verification. QR is a payment request, not a guarantee that a PSP enforces the amount. Manual approval must verify payee, exact received amount, bank reference and order. No automatic bank polling, actual bank settlement, signed bank webhooks or recurring AutoPay.
- Both product settings must be configured independently. For shared UTR protection in local QA, set DIRECT_UPI_SHARED_LEDGER_REQUIRED=1 on Explore and use the existing shared Manage bridge key. Production enforces shared claim on Explore. Historical cross-product bank references have not been backfilled; reconcile old records before cutover. A reserved reference may need reconciliation if remote claim succeeds but local commit fails.
- Unresolved old gateway orders are deliberately blocked from new checkout; reconcile manually before switching them. Do not delete the gateway DB/volumes or historical invoice/transaction tables. No new admin workflow to migrate/cancel these orders. No automatic order expiry/cancellation or refunds added.
- No new credit/debit-note workflow, standalone receipt workflow, statutory e-invoicing/IRN, statutory GSTR-1 schema, effective-date tax rate schedule or completed GST compliance certification. CSV is reporting data, not a GST return. Invoice PDF requires accountant acceptance, including legal timing/format, reverse charge, rounding and signing rules. Explore PDF is available after approval; tax invoice issuance timing requires review. Revenue exports are not accrual accounting.
- Existing PG owner rent/guest direct payment functionality is preserved, but the new QR/UPI UI is not added to those flows. Existing trial/grace/reminder functionality retained; no new full grace or reminder scheduler. No iOS-specific app intent fallback beyond web QR/link. No separate listing-renewal price yet; configured listing rate is reused. Custom rate and discount are admin APIs, not dedicated UI. No guaranteed preservation of all business behavior without device and full regression acceptance.
- Flutter SDK, Android build/device, production web bundles, actual PostgreSQL execution and live merchant settlement were unavailable in this environment. No device push delivery verified.

## Tests actually executed
- Manage selected backend suites: 44 passed (including 5 new direct UPI/GST unit tests). Temporary Argon2 adapter for unavailable pwdlib used only in the test environment; not included. Isolated databases.
- Explore all existing backend suites plus new direct UPI tests: 59 passed (6 additional subtests not counted). SQLite QA and mocked Manage bridge; not live payments.
- Manage web contract tests: 49 passed. Explore web contract tests: 78 passed. 23 JSX source files parsed, zero syntax diagnostics. Tests are not production web builds.
- Test fixtures changed for approved resident-only pricing, stronger passwords and replacement of retired gateway mocks.

## Test calculation examples (18% exclusive, if GST enabled)
| Scenario | Base INR | Tax INR | Total INR |
|---|---:|---:|---:|
| 45 residents monthly | 1305.00 | 234.90 | 1539.90 |
| 45 residents quarterly | 3915.00 | 704.70 | 4619.70 |
| 45 residents yearly | 15660.00 | 2818.80 | 18478.80 |
| Explore listing at ₹99 | 99.00 | 17.82 | 116.82 |

## Installation
1. Stop Manage and Explore backends and three Vite servers. Back up both QA directories and their real DB files (including billing DB) after stopping writers. Preserve Firebase configuration, env and shared integration key.
2. Apply combined patch into C:\StaySync-Integration-QA. Patch contains relative Manage/ and Explore/ paths. Remove ONLY the two retired backend/upi_gateway.py files after copying backup. Complete archives already omit these files. Do not overwrite live source or database.
3. Install qrcode[pil]>=8,<9 and reportlab>=4,<5 in both Python venvs. Restart same QA backends with original env. Add DIRECT_UPI_SHARED_LEDGER_REQUIRED=1 on Explore for integrated QA. Keep UPI_GATEWAY_* unset. Run tests and production web builds before device build.
4. Set authorized corporate UPI ID/name in Manage admin Owner subscription payments and Explore admin Billing & publication. Keep disabled until authorized. GST configuration in same panels requires valid supplier GSTIN/state/address/SAC and rate, verified by accountant. Use synthetic data on QA only; never pay a fake UPI ID. Save customer billing profile.
5. Manage quote → invoice → QR/UPI → submit UTR → admin verifies bank credit → activation. Explore listing → order → QR/UPI → submit UTR → admin verifies bank credit → approved property publication. Verify actual bank records separately; CSV matching is not approval. Check duplicate UTR across both products.
6. Build Flutter debug APK 6020 for local API with adb reverse. No uninstall or database reset. Stop old gateway Docker project only when replacement verified: docker compose -p staysync-upi stop (from its own folder). Do not use down -v.

## Bank CSV format
```csv
reference,amount_paise
QA123456,153990
```
This is an example only. Use actual verified bank records in production; normalized statement upload is review assistance.

