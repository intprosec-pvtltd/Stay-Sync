# Festival release 6047 QA

Tested on an isolated Linux workspace, using the complete Release 6046 baseline.
Final full backend suite: **70 files passed, 0 failed**. The isolated test runner
used separate temporary SQLite databases and disabled actual SMS and Firebase
delivery. Festival-specific tests passed **4/4**, with real Firebase Admin
message constructors and mocked send calls. They cover:

- Valid calendar and five distinct bounded messages; missing approval rejected.
- Unauthenticated admin access denied; authorized admin calendar edits, master
  switch and configuration guard.
- Default-off switch; New Year midnight IST window and six-hour expiry.
- Concurrent scheduler runs, durable marker, persisted random message and
  restart-safe seeding.
- Tenant-scoped inbox access, active-user eligibility, one selected device,
  denied permission / no token skip and no retry after an ambiguous timeout.
- Existing account deletion review does not treat greeting history as a
  blocker; started events cannot be rescheduled to bypass deduplication.

Owner web tests: **67 passed, 0 failed**; production Vite build passed.
Manage Admin Vite build passed. Existing react-hot-toast bundler warning
(use client ignored) remains non-blocking.
No web owner or mobile source was modified. Mobile version 1.0.22+6046 and
all its source/asset hashes remain unchanged relative to the supplied baseline.
No APK or iOS build was needed or run for this server/admin-only update.

Not tested: real production PostgreSQL, Firebase credentials or handset
delivery; real production activation; Windows PowerShell script execution.
The merge script contains plan-only checking and backup with per-file
SHA-256; ZIP paths and content hashes were independently verified in Python.
Production feature flags remain off; obtain successful VPS/FCM smoke check
and enable explicitly in Manage Admin before the first scheduled wish.
