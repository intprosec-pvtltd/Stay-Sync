# Stay Sync Manage — release 6038
Mobile version **1.0.15+6038**; complete source based on release 6037, including the two Windows QA fixes (subscription expiry lookup and vertical resident directory test).

## Changes
- Screenshot privacy is scoped to enlarged resident photographs (photo dialogs, not community feeds or ordinary navigation). Android secure window; iOS recording/app-switcher overlay only, since iOS cannot block still screenshots. Ordinary thumbnails remain visible.
- Add resident/search, subscription renewal/trial button spacing, and side-by-side verification open/download actions with consistent gaps.
- Genuine file download: Android scoped MediaStore Downloads/Stay Sync; iOS file destination picker. Identity PDF opens a native PDF viewer (Android requires an installed viewer). No sharing sheet for proof downloads. CSV/receipt exports use the same save helper.
- Reports export action sits at the bottom of a scrollable responsive screen, above navigation.
- In-app and FCM notification taps use one authenticated target endpoint. Resolve complaint, facility, announcement, rent invoice, payment, resident proof, private conversation, community message, grouped meal polls, short-stay booking, subscription, accommodation, support ticket and support access. Community opens the targeted message at the start of its authorized history and can switch to latest. Old alerts missing record IDs fall back to their feature page; unavailable/deleted/unauthorized targets receive feedback. Identity notices retain the legacy server destination for 6037 compatibility but resolve to the resident verification page on 6038, with document/photo ordering.
- Foreground Android notification taps retain unique alert IDs; cold-start FCM/native notification details retained. Targeted self-alerts such as automated invoice/reminder notifications are delivered; broadcast self-notifications are still excluded.
- Community mentions appear after typing @; no dedicated default button.
- Owner photo changes appear immediately after the upload succeeds; refresh retries without reporting a successful upload as failed.
- Remove resident email from mobile user-facing profile/account and resident details. Resident invitations remain phone-first. Remove alternate contact from profile editors. Keep verified login mobile and owner email. Do not delete historical internal identity/email data. Permanent resident removal uses confirmed login mobile, or exact name for legacy accounts with no assigned mobile.
- Existing subscription calculations, payment proof verification, rent scheduler, web/admin APIs, and previous release functionality are retained.

## Deployment
Deploy updated backend before distributing mobile 6038. No database migration needed for these changes (existing alert metadata uses JSON); no live data changed by packaging. Older mobile clients continue to receive legacy destinations. Review native download, PDF, notification, privacy and UI behavior on both physical Android phones and iOS before release. See QA_6038.md.
