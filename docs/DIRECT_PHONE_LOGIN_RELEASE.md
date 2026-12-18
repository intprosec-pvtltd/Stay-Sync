# Direct phone and password sign-in — 16 December 2026

Scope: regular Stay Sync Manage owner, manager, resident and staff accounts. The mobile email-based activation screen and enrollment APIs are retired (HTTP 410). The owner web dashboard sends only a mobile number and password. Password hashes, account IDs, permissions, records and existing verified numbers are retained. The separate short-stay booking guest authentication and privileged platform administrator login are intentionally unchanged. Email remains contact information, and SMS OTP remains required for new self-service owner registration and eligible recovery.

## Existing accounts and production rollout

Do not deploy until you have backed up the database, checked a staging clone and reviewed contact-number ownership. Existing SMS-verified numbers work immediately. The existing globally unique phone binding table reserves an assigned login number with `verified_at=0`; this is deliberately NOT proof of SMS ownership. Such accounts can log in with their existing password, but cannot use SMS password reset or privileged OTP support diagnostics until independently verified. Normal help tickets remain available. Do not mark these numbers verified manually. Contact edits never replace a login number. Existing duplicate, invalid or missing contacts require administrator review. New resident invites, new staff and new platform-created owners can reserve a login number at creation. Provide the temporary password securely, and change it on first login.

Run these commands using the correct backend interpreter and the same database environment as the service, initially on QA/staging only:

```text
python provision_login_phones.py
python provision_login_phones.py --apply
python provision_login_phones.py --user-id ACCOUNT_ID --phone +COUNTRYNUMBER --apply
python provision_login_phones.py
```

First command audits only (no phone values printed); second assigns unique reviewed existing contact numbers. Third handles one account after ownership review. Do not pass a guessed or shared number. Verify that every active regular account has a login identifier before setting `ALLOW_LEGACY_EMAIL_LOGIN=false` in the service environment. Restart backend after changing it. The legacy email login and email reset API remain available ONLY when legacy mode is enabled for migration compatibility; the updated normal sign-in UI has no email option. Keep `ALLOW_LEGACY_EMAIL_REGISTRATION=false`. The updated app uses direct phone login; old activation APIs respond with HTTP 410 even in legacy mode.

For a forgotten password where SMS ownership is not verified, the PG owner can reissue resident access; authorized server operators may use `python provision_login_phones.py --user-id ACCOUNT_ID --reset-password --apply` ONLY after independently verifying the account holder under the support policy. It prompts for a temporary password and invalidates prior sessions. Never share passwords in logs or tickets. Contact support to resolve number changes; existing bindings are not silently overwritten.

## Existing local QA example

Stop the QA backend (Ctrl+C) in its original PowerShell window. Keep its isolated manual_qa environment. From the QA backend directory, run the migration audit. The seeded demo owner may have no phone; if unassigned, use `python provision_login_phones.py --email owner@demo.pg --phone +12025550101 --apply` with the original interpreter. This fictional number is for local QA only. Sign in with +12025550101 and the existing demo password. If a binding already exists, use that existing number instead. Set `$env:ALLOW_LEGACY_EMAIL_LOGIN='false'` before restarting uvicorn. Do not use production data or send real SMS to demo numbers.

## Verification

13 authentication tests and 7 platform-operations tests passed in isolated Linux QA with the temporary Argon2-compatible adapter (the normal pwdlib dependency was unavailable); 33 web contract tests passed; changed JSX parsed successfully; Python compiled. The adapter is not shipped. The updated PowerShell QA script adds the authentication suite. Windows/Flutter analysis and test, Vite builds, actual device, live SMS and email tests are outstanding. Prior dashboard changes and hotfixes are preserved.
