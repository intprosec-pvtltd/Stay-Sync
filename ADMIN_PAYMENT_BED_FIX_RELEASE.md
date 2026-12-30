# Stay Sync — Admin, direct UPI and bed allocation update
Release: 2026-12-17 | Manage Android QA build target 6022

## Scope and behavior
- Both admin receiving-account screens require only UPI ID. Save generates an amount-free account QR; pause disables new direct checkout. The existing merchant name or configured legal name is used. The customer's checkout uses a separate QR with the amount and unique reference. GST, rates, bank reconciliation and historical records are retained in separate accounting sections.
- Explore administration has separate overview, ownership, listing/payment, and review/report routes. Billing has receiving account, listing pricing, payments, property approval and accounting sections. Existing complimentary listing rights are preserved. An outstanding order with a changed destination no longer exposes a payable QR to the old account.
- Manage subscription customers: effective status, paid-through date, search and status filter; existing management controls remain. No actual customer's entitlement is manually changed by this release.
- Resident and short-stay guest checkout pays the PG owner's configured UPI ID, not IntProSec. QR and Android UPI app launch supported in source. Resident outstanding/partial invoice validation and guest balance checks apply. Existing payment evidence and owner credit confirmation retained. Guest can share reference with owner via existing communication. No automatic credit verification is introduced.
- Multi-bed rooms with no explicit sharing mode default to individual-bed booking if there is no open legacy reservation. Explicitly private rooms and open legacy private bookings remain private. The first request records the chosen mode under room lock. Shared booking approvals consume guest count; availability reflects occupied/reserved beds; cancellation frees capacity. Existing private rooms must be switched to individual-bed booking by the owner after resolving open requests/stays and confirming per-bed rates.
- No bank API is configured. Manual verification remains essential. A submitted UTR, QR or app-return result is not proof of credit. CSV matching does not approve payments. Statutory GST details remain in accounting and invoices. No actual payment or production deployment was performed.

## QA evidence
| Suite | Result |
|---|---:|
| Manage selected backend cases | 73 passed |
| Explore backend, 20 isolated test files | 60 passed (+6 subtests) |
| Manage web contract suite | 52 passed |
| Explore web contract suite | 78 passed |
| Total distinct selected tests (excluding subtests) | 263 passed |

Explore all-in-one run had 18 failures associated with shared test database/module state; all 20 files passed in isolated processes. This is not a clean all-in-one regression result. Manage used an isolated QA authentication compatibility adapter for unavailable pwdlib (not shipped), isolated SQLite databases, simulated external providers. The opt-in production guest workflow passed with explicit QA flag, not production services. New/modified Python sources compiled and seven changed JSX files were syntax checked. Flutter SDK and production Vite dependencies unavailable in this environment: mobile compilation, device testing, production web builds and PostgreSQL/live-bank tests pending. Existing advanced accounting and automated recurring payment gaps remain. Do not deploy to production before acceptance.

## Apply patch on Windows
1. Stop both backends and all three frontends using Ctrl+C in their existing terminals. Retain QA environment variables. Back up both project folders, including manual_qa databases, before extraction. Never share backups/keys.
2. Extract combined patch into C:\StaySync-Integration-QA (not into Manage or Explore). Verify ADMIN_PAYMENT_BED_FIX_MANIFEST.json in both project roots. No files need deletion; no database reset; no gateway startup.
3. Restart services with the existing QA configuration (Manage 8000, Explore 8001, owner 5173, admin 5174, Explore web 5175). Keep the saved integration.key and existing auth secrets. For Manage retain local mock OTP startup, development environment and exact QA database paths; for Explore retain existing manual_qa/explore.db and development config. Do not substitute production values.
4. In Manage/mobile, run flutter pub get, flutter analyze, flutter test, then flutter build apk --debug --build-number=6022 --dart-define=API_URL=http://127.0.0.1:8000. Stop if any test/build fails. ADB reverse tcp:8000 tcp:8000, then install -r the debug APK on existing device. Do not uninstall.
5. Open Manage admin > Subscriptions > Subscription payments & settings > UPI account; Explore admin > Listings & payments > UPI account. Enter only authorized account ID, save and inspect QR. Test checkout amount before any real transfer. Leave GST disabled until legal supplier configuration verified.
6. In owner Short Stay > Rooms > Edit rates select individual-bed booking and verify per-bed rates (resolve old reservations first). Approve one guest in a six-bed room, confirm five remaining. Test second booking and cancellation. Explicit private mode intentionally reserves whole room.
7. Test subscription list effective status/paid-through date, customer checkout, rent checkout, guest checkout, verification and historical invoices. Compare app and web. Confirm actual bank credit independently before approving any payment.
