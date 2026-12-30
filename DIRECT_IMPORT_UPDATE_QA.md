# Stay Sync — Direct Manage sign-in and property import correction

Baseline: complete Integration Update archives dated 2026-12-16. No local database, credentials or mobile binary included.

- Manage owner and resident email/password verification uses a dedicated trusted bridge route; ordinary Manage login remains phone/password. Temporary password and disabled-account restrictions remain enforced. Explore maps residents to tenant accounts, never to owner permissions. Existing unrelated Explore accounts with matching email are not automatically merged.
- Explore binds the authenticated identity to its existing linked account record. The owner import API derives the Manage owner and tenant IDs from that server-side mapping, never from browser input. Manage rechecks owner role, account activity and property ownership for every read. Direct imports accept a property ID rather than a one-time code; existing independent-owner code and credentials workflows remain available.
- Owner login opens property selection. Name/address/city are imported from Manage; missing locality, PG type and coordinates must still be confirmed. A manual exact-coordinate option works when Google Maps is unavailable. No default pin is silently accepted. Payment, publication and moderation gates are unchanged. Production email verification remains required by Explore.
- No mobile code has been changed: previous debug APK targets loopback and permits cleartext in debug only. Device connectivity requires ADB reverse and device-side diagnosis. The supplied screenshot alone does not establish a mobile network failure's cause.

## Verification
- Explore web contract tests: 78 passed, including 2 new checks.
- Explore selected backend suites (direct identity/import and existing code import): 8 passed, simulated Manage bridge.
- Manage selected backend suite: 4 passed, isolated SQLite and temporary Argon2 adapter (pwdlib absent; adapter not packaged).
- Python compilation and JSX syntax checks passed. Real two-service browser/device smoke testing, Vite production build and PostgreSQL tests remain pending. No claims about actual Firebase or UPI delivery.
