# Stay Sync Manage — Release 6030
App version: **1.0.7+6030**. Complete source based on 6029, including both 6029 guide and AI-button hotfixes.

## New changes
- Modern Stay Sync AI: compact branded header, concise role-scoped suggested questions, searchable feature list, conversation bubbles, progress feedback, compact composer and grounded feature shortcuts. Existing assistant API and authorization remain in place. The knowledge base explains verified login number changes.
- Home walkthrough: a compact anchored bubble with a pointer, soft highlight, step progress, Back, Skip, Next/Finish and close controls. Scrolls the target into view and falls back to a safe panel placement if it cannot fit. Can be restarted from the flag.
- Home: centered official branding, flag beside the notification bell, circular bottom-right Stay Sync AI icon with a dedicated reserved space below the scroll viewport.
- Edit profile: displays the account's login mobile independently from optional alternate contact details. The new Change login mobile action requires the current password and a fresh SMS OTP on the new number. On successful confirmation it updates the existing verified binding and profile contact number, preserves the account and tenant, revokes old login sessions and reset grants, disables old push-device sessions, and requires signing in again with the new number. Duplicate numbers, stale/replayed codes and unauthorized requests are rejected. The server owns verification; updating an alternate contact never changes the login identifier.

## Backend and deployment
No new database table, database deletion, or schema migration is introduced. The existing verified-phone, OTP challenge, rate limit, security metadata and push-device tables are reused. Existing users and account history remain intact. The new backend must be deployed before the updated client. Old client contracts are preserved. Keep the project's original production application ID, signing keys, Firebase configuration and environment values; copy only source updates into the existing repo. Do not use the temporary QA application ID for a Play Store or TestFlight build.

SMS verification uses the existing REGISTER template only if it is approved for generic mobile verification. Otherwise configure BOTH TWOFACTOR_CHANGE_CTID and TWOFACTOR_CHANGE_TEXT with the approved DLT template (the OTP placeholder is {otp}). QA SMS must be mocked; the isolated QA server's console OTP is not live delivery. No SMS API key is included.

## Retained capabilities
All source files from the 6029 complete package remain included, as are the seven earlier features: onboarding guide, app-knowledge AI assistant, phone-first owner registration with mandatory property onboarding after login, reduced UI copy, food polls, server-managed app-version notices, and per-bed short-stay capacity. No web/admin functionality is removed. Prior QA notes and manifests are included for historical reference. See QA_6030.md for current validation limits, and RELEASE_6030_MANIFEST.json for changed paths and base/incoming SHA-256 values.
