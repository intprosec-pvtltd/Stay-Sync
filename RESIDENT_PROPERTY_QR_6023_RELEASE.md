# Stay Sync 6023 — Resident rent, property onboarding and Explore QR update

Release date: 2026-12-17. Base: Manage 6022 and Explore Admin Payment Bed Fix (2026-12-17). This is a QA source release, not a production deployment.

## Changes
- Resident Explore/My PG Life restores the previous responsive grid with the existing feature routes. Owner grid remains unchanged.
- Rent has a single compact invoice-status selector and separate Pay now and Submit payment proof actions. Full-balance checkout automatically requests the amount-specific owner QR; partial amounts can be entered and prepared. The selected amount carries to the proof form. A returned UPI intent is not payment verification. Pending proof blocks duplicate payment actions; the actual ledger changes only after owner approval. Existing proof attachments and owner payment details are retained.
- Replaces multi-row status filters in rent, reports, rooms, complaints, outages and Short Stay with compact dropdowns; all original filter choices are retained.
- Property details now store `floor_count`, meaning floors ABOVE ground (0 = ground only, 2 = Ground + Floor 1 + Floor 2). Both mobile and owner web edit forms support the field; the room form uses a property-specific selector. A verified owner cannot create rooms in an unconfigured property. Server rejects out-of-range new room floors and reducing count below existing numbered floors. Existing legacy nonstandard floor labels can be retained during room edits. Older non-verified legacy clients still work with missing floor metadata. Basement/custom floor creation is not provided in the new selector.
- Verified owner with incomplete primary property details is routed to mandatory mobile setup after sign-in and before workspace/subscription gate. Prefills property name and existing details, requires city/address/floor count, and allows sign-out. `/api/v3/property-onboarding` requires verified owner; it is exempt from the trial payment gate solely for completing the initial property profile. No re-registration or database reset. This is a mobile navigation gate; no general API-wide first-login block is added.
- Explore admin: saves receiving UPI ID and returns a generated amount-free QR immediately; admin GET also returns preview. New account QR upload accepts PNG/JPG/WebP up to 2 MB, only for the saved UPI ID. Server decodes QR with OpenCV, verifies a single UPI payee matching the saved ID, rejects transaction-specific or fixed-amount QR, and stores a re-rendered PNG of its exact decoded payload (bank logo/image layout is not retained). Upload is stored separately from payment order snapshots, survives reload, and is cleared on UPI ID change. Checkout still uses exact order amount, not uploaded account QR. Upload/remove access is admin-only. Unsupported or unreadable bank QR formats are rejected, not assumed safe.
- In-page confirmation dialog replaces native browser confirm for Explore UPI account save, payment pause, QR upload/removal, GST settings and pending Short Stay cancellation. Bank-credit verification remains mandatory.
- New Explore dependency: `opencv-python-headless>=4.8,<5`. Existing qrcode/Pillow/reportlab dependencies remain. Install in the existing Explore virtualenv before startup. Windows wheel/production deployment must be validated locally; no paid QR API.

## Automated QA performed
| Suite | Passed | Failed |
|---|---:|---:|
| Manage phone authentication + verified owner onboarding and floor bounds | 14 | 0 |
| Manage six-bed booking and resident/guest checkout regressions | 2 | 0 |
| Manage V3 API regression | 23 | 0 |
| Explore direct UPI + marketplace (including QR upload authorization, validation, persistence and clearing) | 8 | 0 |
| Manage owner web Node contract checks | 53 | 0 |
| Explore frontend Node contract checks | 79 | 0 |
| Total selected tests | 179 | 0 |

All listed tests were actually executed in this environment, using disposable databases. Manage backend tests used a temporary Argon2-based compatibility adapter because `pwdlib` is unavailable here; adapter is not included in any deliverable. Explore QR decoder tested with OpenCV 4.13.0 and synthetic amount-free UPI QR payloads, not a real bank-issued QR. Python syntax validation passed for changed backend modules. JSX parser checks passed for OwnerOperations.jsx, PaymentForms.jsx, Marketplace.jsx. Node tests are contract/source tests, not browser E2E. All original package files preserved; no database, cache, test credentials, or generated test records added to ZIPs. New Flutter widget tests included but not executed (Flutter/Dart SDK unavailable). Production Vite bundles, device install, UPI app launch, actual corporate QR decode and bank transaction verification, actual mobile onboarding and visual acceptance remain pending. Full all-suite regression not rerun. Previous six-bed behavior preserved. No code has been deployed to the user's PC or VPS.

## Install locally
1. Stop both QA backends and all three frontends. Back up projects and the databases, keep `integration.key`.
2. Extract combined patch into `C:\StaySync-Integration-QA` (contains Manage/ and Explore/). Full ZIPs have project-relative paths and are alternatives, not additional patches. No files need to be deleted.
3. Install new dependency in Explore venv: `& "C:\StaySync-Explore\source-clean\backend\.venv\Scripts\python.exe" -m pip install "opencv-python-headless>=4.8,<5"`. Verify `import cv2, qrcode`.
4. Restart both backends with the existing local database configuration and shared key. Start owner web on 5173, Manage Admin on 5174, Explore on 5175. Hard reload.
5. In Manage/mobile run flutter pub get, flutter analyze, flutter test, then `flutter build apk --debug --build-number=6023 --dart-define=API_URL=http://127.0.0.1:8000`. With one authorized device connected, `adb reverse tcp:8000 tcp:8000` and `adb install -r .\build\app\outputs\flutter-apk\app-debug.apk`.
6. QA: verified owner setup, floor dropdown bounds, resident grid, rent filter, full/partial checkout, separate proof, duplicate-payment pending state, Explore admin QR save/upload/reload/wrong-ID rejection, UPI ID change, no native alerts. Do not transfer funds during preview tests. Keep manual bank approval until a trusted bank/PSP integration is available.
