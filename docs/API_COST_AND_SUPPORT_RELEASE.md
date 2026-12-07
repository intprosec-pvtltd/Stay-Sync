# Stay Sync Manage API cost and support release

This package extends the complete source from baseline commit `96553a3`. It contains the backend, Flutter application, owner web application, platform admin dashboard, tests, existing supporting files, and the following changes.

## API Cost & Revenue Management

Open **API Cost & Revenue Management** in the platform admin sidebar. Select a reporting month and save the contracted per-unit rate, shared free allowance, and optional budget in INR for each provider. Enter the provider invoice reference and monthly INR amount under **Rates and invoice reconciliation**. Reachable budget thresholds appear in the provider table. Use **Export CSV** to download the monthly summary, provider reconciliation, and customer breakdowns.

- Usage captures Twilio SMS submissions, FCM sends and retries, and the configured password-recovery email transport (Mailjet, Resend, or SMTP). Each event captures the known user, organization, current subscription or trial status, and applicable PG at submission time. Registration SMS and other events without a known user remain unattributed. A known organization can have usage without a PG attribution.
- Estimates use accepted or delivered units and subtract the monthly free allowance in submission order. Failed attempts are reported separately. An SMS unit for estimation is a provider submission. Segment charges, currency conversion, provider fees and other billing differences are handled by entering the actual monthly invoice total. Provider-specific estimates remain pending until the month has a rate, including an explicit zero rate where applicable.
- Delivery counts use a Twilio response that reports delivery or an authenticated FCM device receipt. The updated Flutter client acknowledges foreground messages and notifications opened from the background or cold start. FCM acceptance remains visible for messages without a device receipt. Email metrics represent provider acceptance or failure.
- Revenue uses **paid subscription invoices** by invoice period and excludes GST. If both ledgers contain a paid invoice for the same organization and period, the legacy paid invoice takes precedence. A paid invoice found in only one ledger is counted from that ledger. Rent payments and unpaid invoices are excluded. API contribution equals subscription revenue minus the reported API cost.
- Reconciliation uses manually entered invoice totals, one total per provider per UTC month. Consolidate multiple invoices for a provider before entering the total. Actual charges remain at provider level unless the invoice itself identifies attributable usage. The overall reconciled contribution appears once all providers with activity have a recorded invoice total. User, PG and organization allocation uses estimated usage costs.
- Google Maps, payment gateway and DigiLocker are configurable provider entries for future metering. Their integrations can call `api_usage.record` when implemented. No usage is inferred for providers with no submitted events. Local OCR has no third-party API meter.
- Metering starts once this backend is in use. Historical subscription revenue uses existing invoices. Historical provider charges can be entered manually through reconciliation. SMS and email continue through the existing transport if a telemetry write fails, and the backend logs the failure.

## Customer Support & Tickets

1. In the platform admin sidebar open **Customer Support & Tickets**. Enter the customer's verified phone number, access scope, and issue to create a ticket for an active owner or resident.
2. Send the support code after the customer asks for assistance. The SMS describes the ticket, requested scope, and five-minute expiry. The customer shares this dedicated code only with the agent they contacted.
3. Enter the code against the same ticket. It can be used once and grants the creating administrator 15 minutes of ticket-specific access. Invalid attempts are limited, and support sends share the configured global SMS allowance and rate limits.
4. Open **View authorized diagnostics**. Account scope covers the account, organization and assignment status. Billing scope covers subscription status and the resident's outstanding invoice count where applicable. Ticket activity records authorization, diagnostic access, revocation and closure using administrator audit records.
5. Enter resolution notes and close the ticket. The administrator can also revoke access before closing it. Owners and residents can review or revoke open requests in **Account → Support access** on mobile. Owners can also revoke requests from **Settings → Support access** on the owner web application. Customer notifications are targeted in-app and use push when configured. Support access expires automatically and uses the platform administrator session for all checks.

Store issue and resolution notes without copying credentials, OTPs, identity documents or payment details. Normal account login, password recovery and role checks continue to use their existing endpoints. No customer token is issued by the support module.

## Configuration and verification

- Existing backend startup creates the five additive tables for usage, provider rates, reconciled invoices, support tickets and push receipts. Keep the existing `DATABASE_URL` and `STAYSYNC_SUBSCRIPTION_DB` configuration and persistent volumes during an upgrade.
- Support SMS uses the existing Twilio configuration and `PHONE_OTP_SECRET`. Push and email use their existing provider settings. Provider acceptance and failure paths were tested with provider responses simulated locally. Production provider credentials and device delivery still need environment-specific verification.
- The original SQLite schema was opened by the new backend and verified with an existing record and a second startup. Both web applications built successfully.
- The four new integration tests passed. A combined backend run reported 101 passed, five failures and 14 setup errors. The same failing test names appeared on the unmodified baseline. All 34 tests in the three affected test files passed when those files ran in separate processes.
- The modified Dart sources passed parsing. Flutter dependency retrieval and a device build were not completed in this environment. PostgreSQL deployment was not exercised.
