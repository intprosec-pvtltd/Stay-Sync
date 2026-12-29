# Stay Sync Manage — 1.0.14 (6037)

Cumulative update from the verified release 6036 source. Existing Android and iOS bundle identifiers, API URL, web applications, migrations, official subscription tax calculations, AI assistant, language preference, rent-day automation, owner proof review, billing, and dashboards are retained.

## User-facing changes

1. Profile photograph: circular crop preview with drag, zoom, reset and save to a square image; property photographs retain their original upload flow.
2. Community directory: authenticated profile avatars, names, assigned room numbers and owner tags; expanded photo preview. Chat messages also display avatars.
3. Privacy: Android secure window while sensitive community screens are visible; iOS masks ongoing capture and app-switcher previews while the protection is active. iOS still screenshots cannot be reliably prevented. No guarantee against external cameras or modified operating systems.
4. Private owner/resident messaging: camera, gallery and PDF/TXT or image attachments; authenticated retrieval only for the existing conversation pair. 10 MB cap, basic content validation, private storage; no public URL.
5. Community: @ mention picker (or type @), same-community mention validation and alerts; validated reply target; existing sender-only edits and unsend within 15 minutes; delete for me; visible-message read receipts, sender-only seen list. Property and tenant scopes retained. Guest messaging retains its existing limited capabilities.
6. Resident identity: stage photo and ID together before a single Submit verification action; camera, gallery and PDF/file, local image preview, retake, upload status, consent and resumable partial submission. Approved photograph replacement retained. Both proofs remain mandatory; review is still performed by the owner.
7. Owner/resident home: compact feature tiles, two columns on phones and three on wider layouts; rent summary remains just below. 
8. Resident Explore/Manage: single-column feature list. Owner Manage remains as before.
9. Owner subscription: concise current plan/status, billable resident count, expiry, history and renewal entry. Renewal displays selected resident tier, term (monthly/quarterly/annual), server-quoted total, invoice-specific corporate UPI ID/QR, transaction reference and required payment proof in the new mobile flow. Existing admin verification and activation remain authoritative; duplicate unpaid invoices and pending payments are guarded. iOS retains status-only subscription presentation and does not add an in-app external checkout. Payment and access verification must be performed on staging devices.

## Backend changes

- Additive `private_chat_files` table created by the existing SQLAlchemy startup schema preparation; no old chat data is rewritten.
- Community read receipts and renewal reminders use scoped records in the existing `comein_v3_documents` table.
- Extend current subscription invoice API to permit the next uncovered billing term of a verified active paid entitlement, with an atomic single-unpaid-invoice guard.
- Trial and paid entitlement reminders: 7, 3, 1 and 0 days, deduplicated per expiry/milestone. Existing owner/manager trial/payment gate remains the access policy. Resident access is unchanged.

## Before deployment

See QA_6037.md. Back up production database, subscription ledger, chat media and configuration. Deploy backend before mobile clients. Existing web dashboards are unchanged. Verify the existing protected configuration enables `TRIAL_ENFORCEMENT_ENABLED=true` and `TRIAL_REMINDERS_ENABLED=true` before testing an expired owner account; do not enable enforcement on production without checking all existing entitlements. The reminder worker is best-effort and runs every four hours; set up one monitored external scheduler if exact delivery requires it. See docs/rent-automation-6036.md for the previously approved rent scheduler and adapt release-specific paths. No live data/configuration or store submissions have been changed.
