# Stay Sync Manage — Release 6039
Mobile app version **1.0.16+6039**, built from the verified complete Release 6038 archive.

## Resident profile photo
- Keep decoded crop image alive until the photo editor's closing animation has finished. Use the front camera for profile photos, preserve the circular crop, and report crop/upload failures without falsely reporting success.
- Publish the authenticated server's confirmed photo revision to the resident's app profile immediately; background refresh cannot prevent showing the saved photo. A slow state refresh no longer locks the photo editor. In-flight stale image loads cannot replace the new image.
- Add a retry option when the existing profile photograph could not be loaded. Removal updates the profile revision immediately.
- Normalize persisted display-photo metadata to JPEG. Preserve tenant access checks, the separate resident identity portrait/document process, and scoped photo-preview screenshot protection. Identity proofs are not republished as community profile photos.

## Home walkthrough
- Record the tour as seen before showing it, not only after completing the guide. Preserve the previous per-environment/user/tenant/role local preference, including people who already skipped or completed the walkthrough.
- New idempotent authenticated POST /api/v3/home-tour/seen records the account's acknowledgement using the existing v3 document table. GET /api/v3/profile and /api/v3/state include home_tour_seen. The local acknowledgement works even if the server sync fails; legacy local history is synced when Home is visited.
- Automatic walkthrough does not repeat on subsequent logins after acknowledgement; manual Home tour remains available. Account acknowledgement is erased with the user's other safe profile documents.
- Existing backend schema is reused; no new SQL tables or destructive migrations.

## Community conversation
- Replace the fixed-height action menu with a safe-area-aware, scrollable sheet: Reply, Copy, Seen by, Edit, Unsend for everyone and Delete for me stay accessible even on compact screens and larger fonts. Mention, attachment and receipt menus also scroll.
- Show a focused edit composer and explicit save checkmark. Capture property, message ID, text/reply/mentions before awaits; prevent duplicate edits or property switches during send. Keep the draft on failure and update the edited bubble after confirmed success. Stale polling responses cannot undo the confirmed edit. Retain server-enforced 15-minute ownership window and PG-scoped permissions.
- Disable attachment insertion while editing text and hide Edit on attachment-only messages; unsend/delete options remain available. Compact community header on narrow devices, use single-line title labels and reduce composer height when keyboard visible.
- Preserve business rules, subscription and rent automation, proof review, notifications, private chat and all previous release files.
- Carry forward the Release 6038 local Flutter analyzer fix (remove redundant dart:typed_data import from identity_proof.dart).

## Deployment
Apply the changed-files overlay using the manifest/rebuild script or use the complete ZIP. Deploy the matching backend before distributing the mobile app so the account-level walkthrough acknowledgement is available.
Run the QA checklist in QA_6039.md before deploying, committing or submitting to stores. This archive is source code, not a verified device build.
