# Stay Sync Manage — Owner property, UPI and Manage header update
Source baseline: StaySync_Manage_Latest_20261222_110009.zip.

## Changes
- Owner mobile and web: permanent Delete property action with confirmation; no Archive/Restore property action or Archived badge. Previously archived records remain inactive and available for deletion only; they are not silently restored.
- New DELETE /api/v3/entities/property/{id}: owner-only, tenant-scoped; rejects the primary property (ID 0), linked room/resident/staff/operational documents, and Short Stay inventory or history. No cascading business data or financial history deletion. Deletes the eligible property and property configuration/photo records, revokes Explore linkage grants, records an audit event. Private uploaded QR files are not physically erased; their property association is removed. Explore will report exists=false; verify that separately cached public listings are unpublished.
- The primary property anchors the organization and legacy ID 0 references. To delete it would require a separate primary-property replacement/migration workflow. Existing linked records must be moved/resolved; retained history may require support.
- Property UPI and per-PG payment settings use the same configured value, including existing legacy property UPI fallback and explicit clearing. Changes do not copy another property's UPI or replace the company's subscription billing configuration. Owner payment settings are included for active trial and paid owners; normal subscription enforcement remains unchanged. Blank UPI shows Not configured. No real UPI ID is invented.
- Manage/Explore directory uses the existing themed top app bar and notification badge. SafeArea handles the body below it.
- Android/iOS source, Firebase client configuration, Codemagic workflow, web build and admin source retained. No database schema migration is needed for these changes.

## Validation
- Backend targeted regression: 38 passed, 14 dependency/deprecation warnings. Includes cross-tenant/role checks, linked records, existing archived records, photo/config cleanup, trial and paid UPI, property payment isolation, direct UPI, and platform checks. Isolated SQLite, not production PostgreSQL.
- Web: 53 passed (node --test web/tests/*.test.mjs), Vite production build succeeded. web/dist rebuilt.
- The pre-existing multi-property test used the same phone number for two different residents and failed in the unchanged baseline. Its fixture now uses two distinct numbers, without changing phone uniqueness rules.
- Changed Dart source and new widget test parsed without syntax errors. Flutter and Xcode were unavailable in this environment: flutter analyze, flutter test, APK/AAB, IPA signing/build and real-device testing remain required. Added widget tests for the header, delete confirmation and default UPI state.
- PostgreSQL locking was added for relevant property writes and deletion; concurrency testing against actual production-equivalent PostgreSQL remains pending.

## Deployment order
1. Back up the existing production database, private media and current source. Stage the API and test with disposable properties; do not delete production customer records during QA.
2. Deploy backend source before publishing the updated mobile/web frontend. Existing clients may still display Archive until updated, but the API rejects new archive requests.
3. Build/publish owner web from web/ (npm ci; npm run build). Admin is unchanged.
4. Merge mobile source into the existing local project. Preserve your private android/key.properties and original keystore on your PC; they are intentionally not included. Recreate local SDK settings with Flutter. Do not commit signing secrets.
5. In Windows PowerShell from the mobile directory:
   flutter clean
   flutter pub get
   flutter analyze
   flutter test
   flutter run --dart-define=API_URL=https://manage-api.intprosec.com
6. For release, use the existing Play Store application ID and an incremented build number greater than the highest already uploaded. For iOS use the existing Codemagic workflow and signing integration; ensure the TestFlight build number is unique and higher than the prior build. No build/version code was guessed or changed.
7. On Android and iOS verify an empty extra property deletes, linked properties reject deletion, primary is protected, legacy archived properties can be deleted, trial and paid owner UPI fields display and save, and Manage header/bell works.

No live deployment or release signing was performed.
