# Stay Sync Manage — Release 6035
Version 1.0.12+6035. Base: complete Release 6034 (1.0.11+6034).
 
## Highlights
- Stay Sync AI: owner-only live operational retrieval with natural-language questions and scoped follow-ups. Current monthly-stay vacancy, bed capacity and occupancy; active resident and staff counts; recorded rent, dues and expense reports; rent collected less recorded expenses; complaints; short-stay arrivals and current guests; enquiries; facilities; payment verification; food polls; announcements; properties.
- Ask across the organization, name an active PG, use first/second PG or ask by property. Current-state totals are explicitly labelled. Provide a reporting month for rent and expenses, rather than assuming daily cash accounting.
- The backend executes only fixed authenticated organization-scoped reads. It assembles financial and occupancy facts locally without sending live reports, business documents, or live-report turns to Gemini. Generic app questions still use the configured conversational guide model and role-scoped knowledge. The live reports do not need a provider key. Existing 7-day chat history remains account-scoped.
- Original Stay Sync AI interlocking S gradient icon, draggable floating action button above actual home content, single consistent mark in the chat header, navigation animation respecting reduced motion, and concise live-report suggestions.
- Creating rooms or residents starts on the first active PG in stable API order (primary property first when active, then creation order). A single PG is shown as the selected property without a redundant dropdown. Owners with multiple PGs can change selection; dependent floor or room/bed values reset. Existing edits are not moved automatically.
- Includes the confirmed 6034 revenue-test correction to compare revenue excluding GST (126000000 micros). The ₹29 per active owner and ₹29 per billable resident plus 18% GST formula, trials, invoices, complaint details, and earlier releases remain unchanged.

## Scope and limitations
- The reporting layer is a bounded, read-only structured data retrieval system, not unrestricted database access or a general-purpose SQL agent. It does not alter records, reveal private resident identity, or invent missing numbers. Unknown PGs, unsupported dates or oversized results ask for clarification. A property scope not stated starts with organization-wide totals; contextual follow-ups retain an explicitly chosen scope.
- Monthly bed vacancies exclude dedicated short-stay rooms and rooms with active short-stay reservations. Disabled logins still consume beds if residents remain assigned. Fully empty rooms and rooms with a free bed are distinct.
- Finance amounts are calculated from recorded invoice and expense months. Rent collected means amounts paid against those invoices, not the payment transaction date. Property-specific rent uses the current assignment, so historic transfers are not reconstructed. Rent collected less expenses is not total business profit; short-stay income is separate. Current status data are not historical occupancy snapshots.
- This package does not add a provider account, embed a key, change production credentials, or deploy anything. Gemini's live service requires the existing server-only configuration and working quota.
 
## Compatibility
All source files from the verified 6034 archive are retained. The 6035 manifest contains exact hashes and paths for the changed and newly added files; it is a full source archive, not a patch-only release. Existing runtime data, credentials, local configuration, signing files, generated dependency directories, and production databases are not bundled or overwritten by a manifest-only merge.
