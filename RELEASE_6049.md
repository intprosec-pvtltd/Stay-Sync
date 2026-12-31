# Stay Sync Manage 6049 — 1.0.24+6049

Cumulative source update based on 6048, including the production festival-only 6047 backport.

## Changes in this release
1. Mobile Home: the complete Stay Sync Explore NavigationCard spans the last grid row for owners, managers and residents. Card press animation and tap action are retained. The previous inline Explore advertisement has been removed.
2. Explore promotional poster: a new responsive native dialog with original illustrative artwork, Close button and Explore PGs action, shown about five seconds after entry to the authenticated Home in each new app session. It waits when another page, dialog, home tour, app background or error state is active. It does not repeat on tab switches or Home recreation within that session. It links through the existing allowlisted native channel to https://staysyncexplore.com/. Staff are excluded as before. No external image requests.
3. Owner web registration: one required aligned checkbox, two inline legal links opening separate accessible native dialogs with the existing full legal text and version. The checkbox is initially unchecked and OTP and final registration still require consent. Existing phone, password and registration flow preserved.
4. Owner and Manage Admin: identical versioned rounded brand favicons in 16, 32, 48 and 180px PNG sizes, transparent outside rounded corners. Legacy assets, logo and IntProSec footer unchanged.
5. Festival greeting notification: backend explicitly identifies the authenticated recipient's festival metadata and returns the exact stored greeting body/date. 6049 mobile opens a dedicated greeting detail page and marks the corresponding notification read. Normal PG announcements retain their original target. Existing old clients receive the original compatible destination until they update. All stored festival events and notification payloads are preserved; historical wishes work on the updated client after the updated backend is deployed.
6. Android notification branding: updated white rounded Stay Sync doorway glyph for the FCM small icon and foreground native notifications, consistent purple notification accent and existing full-colour launcher large icon for foreground notifications. Expanded notification text in foreground. Android controls status-bar foreground tint and small-icon presentation. iOS uses the existing branded AppIcon selected in the Runner Xcode target; all current branded icon renditions and native Firebase foreground presentation retained. iOS does not permit an arbitrary per-push small icon.
7. Include two already-confirmed 6048 widget-test corrections (NavigationCard and rent due-day label). Update Flutter and Codemagic build numbers and health marker to 6049.

## Preserved
All previous backend, owner/admin web, Flutter, Android/iOS, Explore bridge, SyncMate, resident bulk import, invite SMS, refundable deposit ledger, OTP, legal consent, update enforcement, owner meal reminders, festival scheduler and delivery history behavior. No production database, environment file, signing credentials, Firebase credentials or live configuration is included or changed. The archive does not contain dependencies or built mobile artifacts.

## Ordering
Deploy the 6049 backend only after the already-scheduled New Year dispatch completes and verified backups are created. Verify API health and existing greetings history. Then publish both dashboards, build/sign and submit mobile apps, and verify stores and installed devices before changing minimum supported build. See DEPLOY_6049.md.
