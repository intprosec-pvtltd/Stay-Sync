# Stay Sync Manage 6050 — production rollout
Use the supplied changed-files ZIP and its published SHA-256. The complete-source ZIP is for review/recovery, **not** a blind overwrite. The cumulative overlay accepts the known 6045, festival-backported 6045, 6047, 6048 and 6049 sources, including the two verified 6048 test corrections. Do not push the older uncommitted development branch or overwrite .env, signing keys, storage or live database.

## 1. Windows PowerShell — local QA merge
Open a Windows PowerShell window, not the Linux SSH prompt. Keep a backup of the work you already have. Substitute the published overlay SHA-256 for the placeholder below.

```powershell
$ErrorActionPreference = 'Stop'
$repo = 'C:\Stay Sync\Manage'
$patch = "$env:USERPROFILE\Downloads\StaySync_Manage_Release_6050_Changed_Files.zip"
$expected = 'PASTE_PUBLISHED_OVERLAY_SHA256'
if ((Get-FileHash -LiteralPath $patch -Algorithm SHA256).Hash -ne $expected) { throw 'Archive mismatch' }
$stage = Join-Path $env:TEMP ("StaySync6050_" + [guid]::NewGuid().ToString('N'))
Expand-Archive -LiteralPath $patch -DestinationPath $stage
$py = (Get-Command python -ErrorAction Stop).Source
Set-Location $repo
git status -sb
git fetch production --no-tags
if ($LASTEXITCODE -ne 0) { throw 'Fetch failed' }
& $py "$stage\apply_release.py" --root $repo --archive $patch --sha256 $expected
if ($LASTEXITCODE -ne 0) { throw 'Preflight failed. Do not apply.' }
# Review output before running apply:
$backup = "C:\Stay Sync\Backups\Manage_6050_$(Get-Date -Format yyyyMMdd_HHmmss)"
& $py "$stage\apply_release.py" --root $repo --archive $patch --sha256 $expected --apply --backup $backup
if ($LASTEXITCODE -ne 0) { throw 'Apply failed' }
git status --short
```

Use a fresh QA virtual environment with requirements installed; the existing QA runner strips production configuration and creates separate SQLite databases per test file. Do not run tests with the live PostgreSQL URL.

```powershell
Set-Location $repo
$qa = Join-Path $env:TEMP ("StaySync6050_QA_" + [guid]::NewGuid().ToString('N'))
& $py -m venv $qa
if ($LASTEXITCODE -ne 0) { throw 'venv failed' }
$qpy = "$qa\Scripts\python.exe"
& $qpy -m pip install -r "$repo\backend\requirements.txt" pytest httpx
if ($LASTEXITCODE -ne 0) { throw 'Dependencies failed' }
& $qpy "$repo\scripts\qa_6046.py" --repo $repo --workers 2
if ($LASTEXITCODE -ne 0) { throw 'Backend QA failed' }
foreach ($component in @('web','platform-admin')) {
    Set-Location "$repo\$component"
    npm ci
    if ($LASTEXITCODE -ne 0) { throw "$component dependencies failed" }
    if ($component -eq 'web') {
        node --test
        if ($LASTEXITCODE -ne 0) { throw 'Owner tests failed' }
    }
    npm run build
    if ($LASTEXITCODE -ne 0) { throw "$component build failed" }
}
Set-Location "$repo\mobile"
flutter pub get
if ($LASTEXITCODE -ne 0) { throw 'Flutter dependencies failed' }
flutter analyze
if ($LASTEXITCODE -ne 0) { throw 'Flutter analysis failed' }
flutter test
if ($LASTEXITCODE -ne 0) { throw 'Flutter tests failed' }
# APK for local QA using an isolated QA backend (replace this with your test URL).
flutter build apk --debug --dart-define=API_URL=http://127.0.0.1:8000
if ($LASTEXITCODE -ne 0) { throw 'APK build failed' }
adb devices -l
```

Allow device access to the running isolated QA API (for USB local backend, use `adb reverse tcp:8000 tcp:8000`). Review signatures before install; never uninstall a user's real app just to run QA. For production APK/AAB use production API `https://manage-api.intprosec.com` and existing correct release signing. Verify iOS build separately with Codemagic and existing provisioning. Test all new screens, paid/unpaid onboarding, no duplicate invoices, bulk preview/commit, deletion and refund safeguards using disposable QA accounts.

## 2. Windows — clean production branch (do not deploy until QA passes)

```powershell
Set-Location $repo
git fetch production --no-tags
if ($LASTEXITCODE -ne 0) { throw 'Fetch failed' }
git log -1 --oneline production/main
# Last observed production main: 56eb3dec (festival-only).
# If main has advanced, review the commits first; preflight rejects unknown source changes.
$stamp = Get-Date -Format yyyyMMdd_HHmmss
$deploy = "C:\StaySync_6050_Production_$stamp"
$branch = "deployment/staysync-6050-$stamp"
git worktree add -b $branch $deploy production/main
if ($LASTEXITCODE -ne 0) { throw 'Worktree failed' }
& $py "$stage\apply_release.py" --root $deploy --archive $patch --sha256 $expected
if ($LASTEXITCODE -ne 0) { throw 'Production baseline differs' }
& $py "$stage\apply_release.py" --root $deploy --archive $patch --sha256 $expected --apply --backup "C:\Stay Sync\Backups\Production_6050_$stamp"
if ($LASTEXITCODE -ne 0) { throw 'Overlay failed' }
Set-Location $deploy
$paths = (Get-Content "$stage\manifest.json" -Raw | ConvertFrom-Json).files.path
git add -- @paths
if ($LASTEXITCODE -ne 0) { throw 'Stage failed' }
git diff --cached --check
if ($LASTEXITCODE -ne 0) { throw 'Inspect whitespace errors; do not ignore' }
git diff --cached --stat
git status --short
```

Repeat backend QA, both dashboard builds and Flutter QA on this exact worktree. Review all changes before committing. Build and test the production backend and both dashboards together. Commit only the reviewed paths. Do not push before backend rollout gate.

After all QA passes, review the staged diff and commit (do not push yet):
```powershell
Set-Location $deploy
git diff --cached --stat
git diff --cached --check
if ($LASTEXITCODE -ne 0) { throw 'Review whitespace warnings before commit' }
git status --short
git commit -m "Stay Sync Manage 6050 - mobile card layout, theme toggle and owner meal reminders"
if ($LASTEXITCODE -ne 0) { throw 'Commit failed' }
git log -1 --oneline
```


## 3. VPS — read-only verification and backup
From Windows:
```powershell
scp $patch root@200.97.176.22:/root/
ssh root@200.97.176.22
```
At Linux prompt (do not paste PowerShell into SSH):
```bash
set -o pipefail
ROOT=/opt/staysync-manage/release-6045
ZIP=/root/StaySync_Manage_Release_6050_Changed_Files.zip
EXPECTED=PASTE_PUBLISHED_OVERLAY_SHA256
echo "$EXPECTED  $ZIP" | sha256sum -c -
STAGE=$(mktemp -d /root/staysync-6050-preflight.XXXXXX)
python3 -m zipfile -e "$ZIP" "$STAGE"
python3 "$STAGE/apply_release.py" --root "$ROOT" --archive "$ZIP" --sha256 "$EXPECTED" --scope backend
systemctl show staysync-manage.service -p WorkingDirectory -p ExecStart -p ActiveState --no-pager
curl -fsS https://manage-api.intprosec.com/api/health
TZ=Asia/Kolkata date
runuser -u postgres -- psql -X -d staysync_manage -c "SELECT enabled FROM staysync_festival_settings; SELECT key,day,local_time,enabled,confirmed FROM staysync_festival_events WHERE key='new-year-2027';"
```

Stop on any checksum or preflight error or if active path differs. **Do not interrupt the New Year notification dispatch.** Verify the event's delivery status in Manage Admin and schedule a maintenance window after it completes. Last confirmed live baseline is release 6045 with festival_backport 6047. If a later release was deployed, verify its actual active path and health marker and adjust ROOT intentionally; do not overwrite an unverified path. Existing credentials, DB connection and service entrypoint must remain intact.

Before stopping the service, create a fresh verified backup:
```bash
(
set -Eeuo pipefail
umask 077
BACKUP="/root/staysync-6050-backup-$(date +%Y%m%d_%H%M%S)"
mkdir "$BACKUP"
cd /tmp
runuser -u postgres -- pg_dump -Fc --dbname=staysync_manage > "$BACKUP/manage-postgresql.dump"
pg_restore --list "$BACKUP/manage-postgresql.dump" > "$BACKUP/postgresql-contents.txt"
pg_restore --file=/dev/null "$BACKUP/manage-postgresql.dump"
python3 - "$BACKUP" <<'PY'
from pathlib import Path
import sqlite3,sys
src=Path('/opt/staysync-manage/data/subscriptions/subscriptions.db')
assert src.is_file()
with sqlite3.connect(src.as_uri()+'?mode=ro',uri=True) as db:
    with sqlite3.connect(Path(sys.argv[1])/'subscriptions.db') as dest:
        db.backup(dest)
        assert dest.execute('PRAGMA quick_check').fetchone()[0]=='ok'
PY
cd "$BACKUP"
sha256sum manage-postgresql.dump subscriptions.db > SHA256SUMS
sha256sum -c SHA256SUMS
echo "Verified backup: $BACKUP"
)
```

The XLSX importer requires openpyxl >=3.1,<4; check the existing service virtual environment before deployment:
```bash
/opt/staysync-manage/release-6039/venv/bin/python -m pip show openpyxl
```
If missing, install only the required dependency under your approved maintenance process (no wholesale upgrade), then check import and `pip check`. Verify the existing startup launcher actually imports the release-6045 backend and will not force an older release/configuration. Inspect startup script privately; never paste credentials or environment values. Do not change the live service until these checks and the full local QA pass.

## 4. VPS — controlled backend deployment
After completing the above, set BACKUP to the verified backup path printed by the previous step. ROOT, ZIP, STAGE and EXPECTED must point to the values in Section 3. The following intentionally stops if they are missing. It does not restore live databases automatically. Keep a separate maintenance session available.

```bash
(
set -Eeuo pipefail
: "${ROOT:?}" "${ZIP:?}" "${STAGE:?}" "${EXPECTED:?}" "${BACKUP:?}"
test "$ROOT" = /opt/staysync-manage/release-6045
(cd "$BACKUP" && sha256sum -c SHA256SUMS)
CODEBACKUP="$BACKUP/source-before-6050"
python3 "$STAGE/apply_release.py" --root "$ROOT" --archive "$ZIP" --sha256 "$EXPECTED" --scope backend
systemctl stop staysync-manage.service
if ! python3 "$STAGE/apply_release.py" --root "$ROOT" --archive "$ZIP" --sha256 "$EXPECTED" --scope backend --apply --backup "$CODEBACKUP"; then
  echo 'Apply failed; inspect source and code backup before reopening service.'
  exit 1
fi
systemctl start staysync-manage.service
for i in $(seq 1 40); do
  if curl -fsS --max-time 5 https://manage-api.intprosec.com/api/health | python3 -c 'import json,sys; d=json.load(sys.stdin); assert d.get("status")=="ok" and d.get("release_build")==6050 and d.get("festival_backport")==6047'; then
    echo '6050 backend health verified.'
    exit 0
  fi
  sleep 2
done
echo 'Health verification FAILED. Do not push frontend. Inspect service logs and consider code rollback.'
exit 1
)
```

If startup fails or incompatible schema is detected, stop and review logs privately. Source-only rollback is available as `python3 "$STAGE/apply_release.py" --root "$ROOT" --rollback --backup "$BACKUP/source-before-6050"` **while the service is stopped**. It refuses to overwrite unrelated modifications. A database restore needs a separate recovery decision; do not discard newly created records. Recheck service health after rollback.

Verify festival master flag remains enabled, confirmed events unchanged, delivery counts retained, authentication and existing Explore integration healthy. Test backend APIs with QA accounts only. On the 6050 app, open an existing festival wish via notification inbox and test a targeted push on a disposable account; verify the same greeting body, read status, and ordinary announcement routing. Do not schedule a broadcast QA push. Do not enable any forced-update minimum yet.

## 5. Windows — publish dashboards
After backend health/API tests succeed and the clean deployment branch is committed:
```powershell
Set-Location $deploy
git status -sb
git fetch production --no-tags
if ($LASTEXITCODE -ne 0) { throw 'Fetch failed' }
git merge-base --is-ancestor production/main HEAD
if ($LASTEXITCODE -ne 0) { throw 'Main diverged; stop' }
git push --dry-run production HEAD:refs/heads/main
if ($LASTEXITCODE -ne 0) { throw 'Dry run failed' }
# Only after reviewing the exact commit and successful backend QA:
git push production HEAD:refs/heads/main
if ($LASTEXITCODE -ne 0) { throw 'Push failed' }
git ls-remote --heads production refs/heads/main
```

Hostinger owner and Manage Admin deployment dashboards must show the new commit, Completed/Current. Verify both served asset hashes and hard-refresh. Test sign-in, registration/recovery, separate legal dialogs, checkbox alignment and new favicon in both dashboards, bulk preview, real data overview, confirmation modals, deletion/refresh, separate deposits, subscription tiers, festival settings using safe QA accounts. Roll back dashboards with Hostinger previous deployment if required.

## 6. Production-only operational gates
- Bulk invitation SMS: confirm the exact approved 2Factor/DLT template including PG name, registered phone and temporary password. Set the invite CTID/text/enable variables using existing secret handling, without changing existing OTP credentials. Keep disabled until a controlled delivery test succeeds. Never paste temporary passwords into support logs.
- Owner food reminder: 06:00 IST (06:00–08:00 IST catch-up), one alert per owner/day if any active property is missing today/tomorrow scheduled menus or polls. Verify with an isolated QA database and an opted-in disposable owner only; do not broadcast a production test. Confirm both menu-only and poll-only cases, no repeat, no completed-plan alert, and the direct Food polls route.
- Mobile Android and iOS: sign release artifacts using existing store configuration; submit and verify publicly available. Only then set minimum supported builds and store URLs using Manage Admin Mobile Updates; verify older supported clients show the update gate and newer clients can continue. Do not force upgrades to an unavailable build.
- Festival: production scheduler already active, preserve master flag and delivery history. Do not resend New Year greetings to all users as a test.

## 7. Release 6050 mobile verification (includes 6049 regression)

- Start the QA app signed in as an owner, manager and resident: the Explore shortcut spans the full width of Home and the old inline ad is gone. The native poster opens after five seconds of an unobstructed Home, can be dismissed, and does not repeat on tab navigation. Reopen the app/new login and verify it appears again. Verify the CTA opens the actual Explore site and light/dark modes and small screens work.
- Test a **targeted** greeting on a disposable registered push account only, not a broadcast. Tap from Android and iOS notification shade/centre in background and cold start, and then from the in-app notification list. Verify exact personalised message and date, no empty announcement page, read state, and back navigation. Verify normal notices still open the actual announcement.
- Android: check the small notification silhouette, purple accent and foreground large icon on the actual device. iOS: confirm correct signed AppIcon and push appearance on a physical iPhone. OS-specific notification chrome and icon tint are outside app control.
- Festival greeting detail routing requires backend support introduced in 6049; deploy the 6050 backend before the 6050 mobile rollout. Do not raise the forced-update minimum until the actual store builds have been approved and are publicly installable. Preserve the currently scheduled New Year event and existing delivery rows.

- Check resident Home counts and titles, owner Home financial and occupancy counts, equal row heights, long currency and large text, full-card touch and reduced-motion settings. Explore has eight resident shortcuts; Profile remains in the bottom navigation. Tap the sun/moon control in light, dark and legacy System modes, confirm the direct switch and persisted preference after restarting and confirm a failed save does not pretend success. There is no palette dropdown.
- Open Food polls as owner and tap Manage food menu. Edit a disposable QA property's daily/weekday menu, return to polls, confirm a previously blank poll menu reflects the published menu.

## 8. Reuse the persistent 6049 local QA setup (optional)
The previous StaySync_6049_Local_QA.py launcher can use the same persistent isolated QA database. Stop the local backend with Ctrl+C in its own PowerShell window. Merge 6050 into your project, then refresh the Python source files in the **dedicated QA directory** (not the production repository) without touching data or secrets:
```powershell
$repo = 'C:\Stay Sync\Manage'
$qaRoot = 'C:\StaySync_QA\Manage6049'
if (!(Test-Path "$qaRoot\data\manage.sqlite")) { throw 'Check the existing QA folder path' }
Copy-Item "$repo\backend\*.py" "$qaRoot\backend" -Force
Copy-Item "$repo\backend\copilot_knowledge.json" "$qaRoot\backend" -Force
Set-Location $qaRoot
# Start your existing QA launcher with its previously configured virtual environment.
# Do not start the launcher from the Git project.
```
Verify that http://127.0.0.1:8000/api/health returns release_build 6050, start the two local web dashboards as before, and use your existing local QA login values. The QA launcher intentionally disables live push/SMS; use the backend tests for reminder creation and deduplication, and a separate controlled device test for actual push delivery. The production API and database must never be used by the disposable QA accounts. For the USB-connected Android phone, build with API_URL=http://127.0.0.1:8000, run adb reverse tcp:8000 tcp:8000, and install only a signing-compatible APK.
