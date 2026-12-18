# Stay Sync Manage — Owner dashboard navigation and background refresh update

## Implemented
- Removed Settings from the Account sidebar menu. The existing profile card (avatar and owner name) opens the same Settings page directly. The page remains available for owners and managers, with an accessible name, tooltip and selected state.
- Sign out is icon-only with a tooltip and accessible name. Logout behavior and authorization are unchanged.
- Removed five manual refresh controls: global header, booking/guest list, reviews, Help & support, and Support access.
- Added quiet background polling every 30 seconds for shared dashboard data, the active operational page, expenses, reviews, help tickets, support access and account profile. Visible-tab focus and returning to the tab also trigger updates. The existing guest conversation polling remains unchanged.
- Refresh does not reload the browser, remount active views or reset draft forms. Existing successful data remains visible if a background request fails. Polling avoids overlapping scheduled requests and aborts in-flight scheduled requests on cleanup.
- Background operational refresh pauses during dialogs, mutations, and expanded booking history. Help ticket refresh pauses while replying or viewing older pages. The profile name is not overwritten while edited. Existing pagination, filters, navigation, account security, payment instructions, and write actions are retained. App rating continues to load on page entry and save explicitly, rather than polling an editable form.
- Preserved the three-file billing hotfix and both Flutter DropdownButtonFormField initialValue corrections applied during Windows QA. No new backend API or database migration.

## Validation
- 31/31 Node web tests passed (24 existing + 7 new). New tests exercise visible/background refresh scheduling, focus, overlap, cancellation, recovery after errors, navigation and source-level safeguards.
- All 10 owner web JavaScript/JSX modules passed TypeScript transpilation syntax checks. These checks do not substitute for a Vite build or browser acceptance test.
- Previous Windows QA (before this owner-only update): 35 backend, 24 web and 37 Flutter tests passed; both web production builds passed; Flutter analysis clean; Android debug APK built. The prior hotfix files are byte-identical in this package.
- New Vite production build not run here: npm offline cache lacked vite 6.4.5. Run npm ci and npm run build on the Windows PC, then verify the actual dashboard and background updates in a browser. No claim of new full end-to-end production verification.
- No production deployment performed. Original source paths retained; original excluded credentials and Firebase configuration remain excluded. Local Windows QA data and local config are not included.

## Manual browser checks
1. Log in as owner (and manager if available), click the bottom profile avatar/name, verify Settings opens and is absent from the sidebar. Save a test profile name; verify the footer updates.
2. Verify sign-out icon has a tooltip and logs out.
3. Change a resident, booking, complaint or support ticket from another session, then confirm the visible dashboard updates within a polling interval or on refocusing.
4. Type into an unsaved form and wait through a poll; ensure fields, filters, dialogs and scroll are not reset.
5. Test temporary network interruption and recovery. Verify no list is cleared by a failed background fetch.
6. Verify existing actions (guest invite, check-in, tickets, payment settings) still function.
