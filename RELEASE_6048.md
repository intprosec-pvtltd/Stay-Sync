# Stay Sync Manage — release 6048 (1.0.23)
Cumulative source release incorporating 6046 and festival 6047, and the next approved UI and onboarding adjustments.

- Owner web: modern phone + password sign-in, owner registration, recovery, individual password visibility, links and terms. Professional overview, responsive layout, shared confirmation dialogs and transparent sidebar branding. Admin retains matching sidebar and festival management.
- Mobile: whole-card navigation with press feedback, aligned rows, no redundant navigation arrows on dashboard/Manage cards, homepage appearance control, Explore banner and dedicated link card, direct resident-to-owner chat when one eligible contact exists, compact monthly due-day picker.
- Resident onboarding: single explicit confirmation for collection of first month's rent and security deposit; separate invoice/payment and refundable deposit entries, default unpaid. Legacy callers retain existing behavior. Resident list shortcuts cleaned up; dedicated deposit workspace, resident-specific balances and refund actions, refreshed rent and accommodation screens.
- Bulk CSV/XLSX upload and reviewed import, invitation SMS containing PG name, registered phone and temporary password, first-login password change. SMS delivery still requires approved provider template and production configuration.
- Subscription display/catalog: Try (1–30, ₹49), Work (31–60, ₹29), Consistent (61–120, ₹26), Win (121+, ₹23), per resident/month. Stable retained tier IDs, no Enterprise tier; historical invoices unchanged. Owner's ₹29/month remains separate.
- SyncMate branding for AI assistance; existing assistance and provider functionality retained.
- Forced update policy and owner meal reminders retained from 6046; activate minimum supported build only after corresponding store releases are available.
- Festival greeting scheduler, randomized five variants, admin configuration, records and active production settings preserved. No new festival schema changes in 6048.
- Existing Explore integration, account deletion safeguards, resident verification, support, 2Factor authentication, rent scheduler, direct UPI and mobile changes retained.

Recovery does not reveal whether a number is registered to an unauthenticated caller; SMS is sent only for eligible accounts. Recording a collection/refund is an audited ledger operation, not an automatic bank transfer. The Explore card uses the existing accommodation illustration. Google/Apple store rollout and real-device, SMS, and FCM checks are separate release gates.
