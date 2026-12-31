# Stay Sync Manage • 1.0.22 (6046)

Baseline: uploaded complete source, Git commit
`87d0d4bb9b78300181dfee4d7c6b3e486c30a972`.

## Included changes

1. Owner web overview redesigned with a compact sidebar, responsive bento layout,
   real rent history, occupancy, pending tasks, recent payments and property/month
   filters. Rent data is attributed to current assignments when filtering historical
   invoices by property; the graph is derived from real invoices, not sample figures.
2. Web owner sign-in, owner registration, mobile OTP, matching privacy/terms,
   password confirmation, password recovery and existing first-login property setup.
3. Both web dashboards use reusable in-app confirmation dialogs, including
   exact resident mobile/name and last-owner organization email confirmation.
   Native browser confirm/prompt/alert calls were replaced.
4. Owner and administrator property, room and highest-numbered-bed deletion
   dialogs and tenant-scoped backend checks. Admin uses existing authorized
   operational deletion path and records the platform admin audit. Owner floor
   removal uses the same dialog. Removing a numbered bed unassigns its resident
   without destroying financial history; the last remaining bed is removed by
   deleting the room. Reserved short stays/cleaning must be resolved before
   shrinking bed capacity; existing room/property behavior is unchanged.
5. Tenant-scoped owner/resident deletion preserves financial history; when the
   final active owner is explicitly confirmed, organization operational data can
   be removed. Existing subscription invoices remain. Backend HTTP 409
   confirmation requirements are handled; no actual production deletion was run.
6. Transparent Stay Sync logo in both sidebars; IntProSec footer remains.
7. CSV/XLSX bulk resident creation in owner web and mobile, up to 100 rows and 2 MB,
   download template, property mapping, preview, validation, duplicates and
   vacancies, atomic creation, idempotent commit. Email is optional. No OCR/PDF
   import; one resident per row. SMS queue and explicit resend, status tracking,
   72-hour temporary password and mandatory first login password change.
8. Security deposit field beside monthly rent on mobile and web. Separate paise
   ledger, owner records verified collections/refunds, resident sees own record,
   historical ledger remains after linked account removal. No automated bank/UPI
   transfer, deductions or change to rent. Refund limited to actual amount held;
   after refund/exit the collection account closes. Last-owner organization
   deletion removes its operational deposit records without sending refunds.
9. Four resident volume tiers: Starter 1–30 ₹49, Growth 31–60 ₹29, Business
   61–120 ₹26, Scale 121+ ₹23 per resident per month. No Enterprise. Existing
   owner ₹29/month rate, taxes at checkout and historical invoices unchanged.
10. Daily owner food-poll reminder if today's or tomorrow's breakfast/lunch/dinner
    polls are missing at 06:00 IST. Catch-up 06:00–08:00 after restarts; once per
    owner per day. No repeated push for an already completed schedule.
11. Android notification status icon uses a monochrome house brand mark; the
    foreground notification includes the existing app launcher artwork and time.
    Background iOS/Android appearance depends on OS display and permissions.
12. Mobile update dialog uses Stay Sync logo, latest/minimum policy and Update
    now button. Existing supported clients check the public update policy.
    iOS store defaults to the known App Store ID. No force policy is enabled
    by deploying this code alone.
13. Preserve existing iOS icons, mobile dashboard layout fixes, Explore integration,
    SMS OTP transport, 2Factor credentials, billing, short stay and rent tasks.

## Safe local integration

Use the changed-files ZIP, not a wholesale copy of the full source over your
working tree. From PowerShell:

```powershell
Set-Location "C:\Stay Sync\Manage"
$patch = "$env:USERPROFILE\Downloads\StaySync_Manage_Release_6046_Changed_Files.zip"
# Use ZIP hash from the delivered SHA256 file.
$expected = '<SHA256 from SHA256_6046.txt>'
if((Get-FileHash $patch -Algorithm SHA256).Hash -ne $expected){throw "ZIP mismatch"}
$stage = Join-Path $env:TEMP ("StaySync6046_" + [guid]::NewGuid().ToString("N"))
Expand-Archive -LiteralPath $patch -DestinationPath $stage
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$stage\scripts\merge_6046.ps1" -Repo "C:\Stay Sync\Manage" -Archive $patch -ArchiveSHA256 $expected -PlanOnly
if($LASTEXITCODE -ne 0){throw "Preflight failed"}
# Review all output before applying:
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$stage\scripts\merge_6046.ps1" -Repo "C:\Stay Sync\Manage" -Archive $patch -ArchiveSHA256 $expected
```

The script checks the baseline commit, raw incoming SHA256, and baseline text
SHA256 with normalized CRLF/LF. It refuses local conflicts, creates a development
branch and backs up only changed existing files. No automatic push or deployment.

## Local QA

Use the isolated QA environment, not production credentials/database. Install
the new dependency in the QA venv (`openpyxl`):

```powershell
Set-Location "C:\Stay Sync\Manage"
# Use your existing isolated Python QA interpreter
& $python -m pip install -r .\backend\requirements.txt
& $python .\scripts\qa_6046.py --repo "C:\Stay Sync\Manage" --workers 2
if($LASTEXITCODE -ne 0){throw "Backend QA failed"}
Set-Location .\web
npm ci
node --test
npm run build
Set-Location ..\platform-admin
npm ci
npm run build
Set-Location ..\mobile
flutter pub get --enforce-lockfile
flutter analyze
flutter test
flutter build apk --debug
adb devices -l
adb install -r .\build\app\outputs\flutter-apk\app-debug.apk
```

For full runtime isolation use a QA backend with a disposable database and
`--dart-define=API_URL=http://127.0.0.1:8000`, after `adb reverse tcp:8000 tcp:8000`.
The default Flutter endpoint is production; do not use destructive deletion or
test SMS against actual customer accounts.

## Production dependencies and gates

- Keep the production branch for Hostinger owner and admin deployments (previously
  `main`). Confirm current linked Git revision; push reviewed release changes only
  after QA, then verify the served assets and Web App deployment commit. Deploy the
  compatible backend first with existing PostgreSQL and protected OTP/Explore
  config preserved. Check `/api/health` includes `"release_build":6046` and OpenAPI
  lists the new owner-dashboard, resident-import and resident-deposits routes.
- No schema drop or destructive data migration. New features reuse the existing
  document table with additive document types. Install updated requirements in
  the candidate release's Python virtual environment. Keep existing service,
  reverse proxy, production configuration and rent timers intact. Validate with
  disposable QA tenants before use. Check provider configuration without printing
  API keys or private credential values.
- SMS invitation route is deliberately disabled until an approved separate DLT
  content template is configured. Do not change working OTP CTIDs or transport.
  Configure `RESIDENT_INVITE_SMS_ENABLED=1`, `TWOFACTOR_RESIDENT_INVITE_CTID`
  (new, approved), and `TWOFACTOR_RESIDENT_INVITE_TEXT` with exact approved text
  using the named placeholders `{pg_name}`, `{phone}`, `{password}` exactly once.
  Example proposed content (not provider-approved):
  "Welcome to {pg_name}. Stay Sync Manage login mobile: {phone}. Temporary
  password: {password}. Change your password at first login. - IntProSec"
  The provider must approve the actual text, variable lengths and mapping. Use
  current TWOFACTOR_API_KEY, sender and PEID only through the protected environment.
  Enable only after a controlled test with an authorized test phone. SMS accepted
  means the provider accepted submission, NOT confirmed handset delivery.
  Unknown delivery is not automatically retried; explicit resend rotates the
  password so old temporary access stops working.
- Food reminder requires `PUSH_ENABLED=1`, working Firebase server/client
  configuration and resident/owner device permission. Set
  `OWNER_MEAL_REMINDERS_ENABLED=1` (default); no extra rent timer change needed.
- Publish Android/iOS build 6046 to public store first. In Manage Admin > Mobile
  Updates choose platform separately, set version 1.0.22 and latest build 6046;
  set minimum build 6046 only once publicly installable, if mandatory rollout is
  desired. Minimum 0 leaves it optional. Older binaries lacking the update
  checker cannot be retrofitted with a dialog by backend changes.
- User-requested branding and professional layout are implemented in source;
  actual Hostinger deployment, cache verification, production mobile build,
  real SMS / push delivery and production database tests remain to be performed
  by the project operator after source integration.
