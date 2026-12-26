# Stay Sync Manage — Release 6033 (1.0.10)
Base: complete release 6032. No previous source files removed.

## Complaint reporting
- Resident submissions capture their PG, assigned room and bed from server-side records. Owner/manager complaint cards and detail pages show resident name, room and bed; details also display PG and submission date where recorded.
- Legacy web ticket API and owner web complaint table expose the same authorized reporter information. Assignment and status controls remain. Staff see only assigned tickets, residents only their own.
- Existing tickets fall back to current room within the same reported PG when no submission snapshot exists. Missing historic room data is not invented. Former residents' room/bed is unavailable; snapshots are removed during linked resident deletion. No Aadhaar, credentials, KYC or private financial records are included.

## Subscription billing
- Every distinct active owner and active billable resident counts once per organization. PG count and bed capacity do not affect billing.
- Every tier uses ₹29/person/month plus 18% GST (exclusive). Owner alone ₹34.22; owner and one resident ₹68.44; owner and ten residents ₹376.42. Existing authorized discounts are preserved and applied before GST.
- Existing free trials, exclusions, inactive-user exclusion, entitlement, bank verification, payment confirmation and issued invoices remain intact. A projected charge is not a request for payment.
- Admin PG Owners, overview, subscription details, mobile and owner web use the backend billable people count. Volume labels and features remain, but all tiers share ₹29. Custom/slab rate changes are rejected unless they match the fixed rate.
- New GST invoice issuance fails closed until valid supplier registration (legal name, address, GSTIN, state, SAC) and customer billing profile are saved. Estimates remain visible. No supplier details are fabricated. Confirm tax treatment with your organization before issuing production invoices.
- Historical invoice and payment records are never repriced.

## Stay Sync AI
- Gemini OpenAI-compatible live adapter improved using role-scoped retrieval, spelling correction, intent prioritization, contextual follow-ups and grounded conversational prompting. Updated complaint and subscription guide.
- Date/time answered locally. General questions do not force unrelated feature links. No private business/account records supplied to the model.
- Larger bounded generation budget, limited concurrent provider calls, one retry for explicit transient 502/503/504; no retries for quota/auth failure. Quota exhaustion is clearly labeled in the app.
- Existing account-isolated seven-day chat history, privacy filtering and simulator preserved. Actual live quality and quota depend on provider, project and QA results.
- See AI_CONFIGURATION_6033.md and QA_6033.md.

## Version
Flutter 1.0.10+6033; Codemagic 1.0.10/6033. No deployment, signing changes, destructive database migration or credential changes performed.
