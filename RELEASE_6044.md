# Stay Sync Manage — Release 6044 (1.0.20)

Base: Release 6043 (1.0.19+6043).

Mobile-only functional update:
- Help & Support: 12 logical pixels between the status filter and the ticket results (including the empty state).
- FAQ: opening a question collapses the previous one; tapping the open question collapses it. The list retains existing question/answer copy and the rounded cards.
- Owner Food polls: Create poll opens the voting deadline picker, then Publish creates the poll immediately. The separate optional menu/serving-time form is removed for breakfast, lunch and dinner. Cancel creates nothing. Selected PG/date and deadline are checked before submission.
- Existing weekly menus, existing meal details, votes, headcounts, reminders and notification flows are preserved. Backend validation remains authoritative.

No backend, 2Factor integration, native icons, owner web or admin dashboard changes. The archive is a complete reference source; use the changed-files ZIP to merge into a locally customized project. Build metadata is incremented for future Android/iOS submissions.

## Merge
Verify the changed-files archive SHA256 using the separately provided checksum. Extract to a temporary directory. Run scripts/merge_6044.ps1 with -Repo, -Archive, -ArchiveSHA256, and -PlanOnly. After successful preflight, run again without -PlanOnly. The script preserves protected OTP files and the current iOS icons, creates a backup and branch, and verifies copied files. No destructive git resets are used.

To rebuild a full reference archive locally, use scripts/rebuild_6044.ps1 with the original verified 6043 complete ZIP, the 6044 changed-files ZIP, its SHA256 and an unused output path.
