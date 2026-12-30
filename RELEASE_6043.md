# Stay Sync Manage — 1.0.19 (6043)

Cumulative release on 6042. No previous source files removed.

## Subscription
- Responsive, compact resident-rate cards. Highlights the applicable renewal tier using billable **resident** count, not total people.
- Base prices only in the pricing catalogue, without GST explanations. Per-active-owner rate separately displayed from the server-estimate data. Owner web catalogue uses the same concise pricing presentation.
- Rates and actual calculations unchanged: 1–30 ₹49, 31–60 ₹29, 61–120 ₹26, 121–250 ₹23, 251+ ₹29 per resident/month; active owner ₹29/month. The above-250 legacy rate is retained as requested.
- Actual tax, immutable original invoices, payment confirmation, quotes, trial and entitlement logic remain unchanged. Web checkout and official invoices retain tax details. iOS remains subscription-status-only.

## Food polls
- Existing realistic meal assets retained. Smaller up-to-104 logical-pixel image, right-centred in the header, with less blank space. Long menu and serving-window text wrap independently.
- Open owner polls with pending residents expose Send reminder. Owner confirms before sending; server enforces a five-minute per-poll cooldown after a reminder. Completed responses, closed polls and cross-property/organization residents are excluded. A reminder is a new property-scoped inbox record with an independent push job; delayed pushes skip residents who have since voted.
- Each meal publication makes a fresh notification event with its own delivery ledger. The previous daily publication is superseded in the inbox (one daily publication summary per PG/date), not overwritten. Prior notification taps continue to resolve their original meal unless dismissed/inaccessible. New publication is unread even after a previous daily alert was read/dismissed.
- Notification inbox refresh: lightweight authenticated endpoint, foreground push-triggered refresh, fifteen-second foreground refresh, refresh on resume and after mark-read. Polls refresh without flicker every ten seconds when visible and on resume. Notification targets open the requested date and scroll to the meal.
- No notification is created by GET/polling or repeated tap during cooldown.

## Deployment
Merge the changed-files ZIP into the existing Release 6042 tree with the supplied preflight/backup script. Do not replace the local repository with the complete ZIP because the production OTP hotfix and customized local app-icon assets may differ from the baseline. The full ZIP contains every baseline source file, including protected files as they existed in the supplied 6042 archive.
Deploy the backend first, then the mobile binaries and owner web dashboard. No new database columns/tables or new environment variables are required; notification metadata is stored in the existing document table. Existing Firebase/FCM setup is unchanged. No production data, settings, integration credentials, iOS app icons, or 2Factor transport files were modified by this release.
