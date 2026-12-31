# Stay Sync Manage — 6047 festival-only update

Base: complete Release 6046 source (mobile version 1.0.22+6046). Backend health
reports release_build 6047. The owner web and mobile source/assets are unchanged.
This update does not include the later planned login, navigation, deposit,
Explore-banner or naming redesigns.

## Feature

* 33 Indian festivals, cultural celebrations and national observances for 2027;
  165 distinct original English greeting messages. Several related regional
  occasions share a greeting. Future years and additional regional dates can
  be entered in Manage Admin → Festival Greetings.
* New Year: 2027-01-01 00:00 IST (2026-12-31 18:30 UTC). Other default times:
  08:00 IST. Each event's date and time can be edited before it starts.
* One randomly selected greeting per eligible active owner, manager, resident
  or staff account. Targeted inbox notification; at most one push attempt to
  the latest active registered device. Disabled accounts are excluded;
  denied/unconfigured permissions and no active device skip push delivery.
  New sign-ups after the event batch completes do not get belated wishes.
* Six-hour catch-up window ending no later than midnight local time. No
  subsequent-day backfill. FCM TTL is limited to the remaining event window
  and 30 minutes. Actual handset arrival depends on network, permission and OS.
* Durable DB markers, transactional serialization and pre-send claim prevent
  duplicate greetings even across worker restarts. Ambiguous provider failure
  or interruption after the claim is shown as uncertain, not automatically
  retried. Provider accepted does not mean delivered to the handset.
* Existing FCM app identity, Android icon from the 6046 manifest, channel and
  iOS notification identity are retained. Older clients use their installed
  notification icon. Existing notification inbox shows the title and message;
  opening the push uses the already-supported Announcements route.
* Backend and platform-admin controls are administrator-authenticated and
  audited. Master switch, individual event enablement, date verification,
  five editable messages and persisted delivery counts. Pausing prevents new
  scheduling and unclaimed pushes; already in-flight pushes cannot be recalled.
* Additive database tables only; no destructive schema updates. Erasing an
  eligible account cleans up its greeting alerts and markers without treating
  them as operational history. Existing SMS/2Factor, Explore integration,
  tenant filtering, billing and mobile code are otherwise unchanged.

## Calendar references

Default dates were based on the 2027 Indian central-government holiday calendar,
including the restricted dates in the NHAI calendar, Andhra Pradesh High Court
calendar and the Indian High Commission in Nicosia cultural calendar:

- https://nhai.gov.in/assets/pdf/NHAI_Table_Calendar_2027.pdf
- https://cdnbbsr.s3waas.gov.in/s3ec031a04f965818a8533f5613003c7db/uploads/2026/12/2026120139.pdf
- https://www.hcinicosia.gov.in/page/festivals-and-cultural-calendar/

The catalog is a major-occasion starter calendar, not an exhaustive list of
every Indian local celebration. Eid al-Fitr, Eid al-Adha, Muharram and Milad
depend on regional/moon-sighting confirmation; Holi and April regional New
Year grouping may vary. Those events are initially disabled and require
explicit date verification. All calendar dates may be reviewed by the admin.
The recurring fixed calendar is not blindly copied into future years because
lunar festivals move. Solemn observances use respectful rather than celebratory text.

## Safe local merge

Use the Changed Files ZIP. It contains the exact additive/modified files,
manifest, and `scripts/merge_festival_6047.ps1`. Follow the same verified
archive workflow as 6046. Check the SHA-256 given with the downloaded ZIP.
First run the script with `-PlanOnly`; it compares the incoming hashes and
the known 6046 file hashes, tolerates Windows CRLF, and refuses conflicts.
Then rerun without `-PlanOnly` to create a development branch and backup and
apply only the festival overlay. Do not replace your repo with the full ZIP.

```powershell
Set-Location "C:\Stay Sync\Manage"
$repo = (Get-Location).Path
$patch = "$env:USERPROFILE\Downloads\StaySync_Manage_Festival_6047_Changed_Files.zip"
$expected = "INSERT_THE_SHA256_PROVIDED_WITH_THE_ARCHIVE"
if ((Get-FileHash -LiteralPath $patch -Algorithm SHA256).Hash -ne $expected) { throw "Checksum mismatch" }
$stage = Join-Path $env:TEMP ("StaySyncFestival6047_" + [guid]::NewGuid().ToString("N"))
Expand-Archive -LiteralPath $patch -DestinationPath $stage
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$stage\scripts\merge_festival_6047.ps1" -Repo $repo -Archive $patch -ArchiveSHA256 $expected -PlanOnly
if ($LASTEXITCODE -ne 0) { throw "Preflight failed" }
# Review the preflight, then run exactly the same command without -PlanOnly.
```

Run `scripts/qa_6046.py` using your existing QA Python environment. Run
`npm ci; npm run build` in platform-admin and `npm ci; node --test; npm run build`
in web. Check native exit codes after each command. The current 6046 APK already
contains the push icon and routing; no new mobile build is necessary.

## Deployment and New Year activation

Nothing is sent by simply merging or deploying this update. The database master
switch is **OFF** by default. Backend config is also **OFF** unless explicitly
set. Before midnight:

1. Check production Git branch, backend WorkingDirectory/ExecStart and DB backup.
   Deploy the tested 6047 backend source through your existing release workflow.
   If production is still older than 6046, this full source also contains the
   previously validated 6046 changes; do not deploy over a different baseline
   without reviewing those changes. Retain existing production env, DB, storage,
   2Factor settings and Firebase credentials. Do not copy the example env.
2. Deploy the admin frontend from the Git branch Hostinger actually watches
   (previous screenshots showed `main`). Confirm its served asset is current.
3. Confirm `curl -fsS https://manage-api.intprosec.com/api/health` returns
   `release_build: 6047`. Test an existing push to a disposable QA account using
   current FCM integration, not a live bulk broadcast.
4. In the existing service's environment configuration, set
   `FESTIVAL_GREETINGS_ENABLED=1` and verify `PUSH_ENABLED=1` and valid Firebase
   credentials are already configured. If using systemd, use
   `sudo systemctl edit staysync-manage.service` to add only
   `[Service]` and `Environment="FESTIVAL_GREETINGS_ENABLED=1"` to a drop-in.
   Do not overwrite other settings. Restart only the validated new backend.
5. In Manage Admin → Festival Greetings, verify Push configuration available,
   New Year event enabled and confirmed, date 1 Jan 2027, time 00:00 IST.
   Then explicitly click Enable greetings and confirm. Other confirmed festival
   events are pre-enabled; tentative dates need explicit confirmation first.
6. Delivery counts can be refreshed in the same page. At midnight, the scheduler
   starts the event and enqueues batches. Push acceptance is not proof of
   handset receipt. Do not manually resend uncertain attempts.

If deployed after midnight but before 06:00 IST, enabling can trigger catch-up;
after 06:00 IST, that Jan 1 event will not automatically send. Changing a
started event cannot reset its deduplication. Pausing stops new batches and
unclaimed queued jobs; it cannot revoke a push in flight. For rollback, pause
greetings, unset the server flag and use your existing release rollback plan.
Retain the database delivery markers; do not delete them to force a repeat send.
