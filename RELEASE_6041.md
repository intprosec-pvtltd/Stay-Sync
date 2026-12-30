# Stay Sync Manage — 1.0.17 (6041)

Base: complete Release 6039; includes the iOS wordmark icon introduced in the iOS-only 6040 build. All previously supplied source files are retained. The 21 iOS PNGs are rendered from the same supplied branding asset on an opaque white background; their binary encoding can differ from the Windows-generated 6040 PNGs. Keep approved local 6040 icons if applying to that branch.

## Mobile
- Verification: one + upload action for each photograph and Aadhaar/ID proof, with camera, gallery and appropriate file picker. Existing crop/preview, consent, security restrictions and owner review remain.
- Food polls: distinct dosa, rice and dinner plate illustrations; preserve meal voting and existing poll actions.
- Community: dedicated people icon for PG members, retaining the existing private messaging, polls and notifications.
- Resident Explore: compact two-column cards on phones, three on wider screens.
- Short stays: one nightly bed rate per property, optional meals and deposit, stay duration limits; automatic vacancy inventory. No manual room-by-room activation for new property-level settings. Owner can pause new bookings, view current free beds, and mark cleaned beds ready. Prior room rates are supported until the property rate is configured. Booking history and booked prices remain intact.

## Backend
- Resident creation supports a missing, null or blank email via a unique internal non-deliverable identifier. Phone login and invitation remain mandatory where already required. Do not delete the existing users.email column: historical users and logins depend on it.
- Date-based per-bed availability considers monthly assignments, active/approved short stays and cleaning. Monthly allocations and room changes are checked against outstanding reservations. Property rate changes do not reprice existing bookings.
- Owner and admin resident directories support phone-based confirmation (name only for accounts without a login phone).

## Owner web and Manage Admin
- Owner dashboard: concise KPI cards, cleaner spacing, recent operations and quick actions; responsive layout and existing navigation retained.
- Web short stays: same property-level pricing and vacancy controls.
- Admin: linked resident and non-last owner deletion revokes access and removes active account/assignment, retaining linked historical records (same pattern as owner resident removal). An unlinked account can be permanently deleted.
- Last active owner's deletion requires explicit separate organization confirmation and deletes that tenant, its users and linked operational SQL records in a single transaction. Referenced private/chat storage is cleaned after commit; failures are reported. Other tenants are not deleted.
- Separate immutable subscription ledger, platform audit and anonymized aggregate usage records are deliberately retained; no automatic refunds or deletion of external Stay Sync Explore records. Review external listing cleanup separately. Production requires PostgreSQL; disposable SQLite QA databases are not suitable for a persistent external billing ledger.

## Excluded
2Factor / SMS transport, phone authentication, production environment configuration and credentials are not changed. The separately applied production OTP hotfix was not supplied as source; these unchanged files in the archive are the Release 6039 versions. Preserve deployed/local hotfixes and production environment settings. Apply changed files only after verifying local hashes, rather than replacing the whole deployed backend. No VPS, Play Store, App Store or production database action is part of this package.
