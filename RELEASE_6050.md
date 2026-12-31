# Stay Sync Manage 6050 — 1.0.25+6050

Cumulative update of the complete validated release 6049 source. No prior product feature, migration, push configuration, source asset or release file is removed.

## Changes
1. Mobile Home numeric cards display the icon and the live value in a horizontal top row, with the title below. Non-numeric cards use the same compact header and minimum height, keeping aligned labels, adaptive row heights, full-card tap targets, restrained animation, hidden-rent behavior and accessible wrapping.
2. The resident Explore grid contains its eight operational shortcuts only. The duplicate Profile & settings card is removed there; the resident Profile navigation tab and owner Account functions still work.
3. A compact direct sun/moon toggle sits beside the Home tour flag and notification bell for owners, managers and residents. One tap switches the current effective light/dark theme, including a previously saved System preference, using the existing authenticated profile update. While saving it prevents repeat input; failures remain visible and the server state stays authoritative. No theme dropdown. Existing theme assets and navigation are retained.
4. The existing owner-only daily 06:00 IST reminder now checks breakfast/lunch/dinner polls AND the separate published food menu for today and tomorrow at each active PG. Recurring weekday menus and date-specific overrides count; whitespace-only meals do not. One alert per owner per date, with real counts and no duplicate on restart; catch-up remains 06:00–08:00 IST. If all required menus and polls are present, no alert is created. Pending delivery retries are suppressed after completion or the reminder date. Push requires the existing enabled Firebase configuration and an eligible registered device.
5. The alert opens Food polls, with a new Manage food menu shortcut to the existing menu editor. Blank poll menu snapshots can display a later-published matching menu; populated historical snapshots remain intact. No new table, provider, or notification broadcast channel.
6. Preserve Android branded small notification drawable, purple accent and launcher large icon for native foreground notifications; iOS uses the branded AppIcon asset in system notifications. Android OS controls tint/shape and iOS does not allow a custom small icon per notification. Full-colour launcher image is not guaranteed for Android background pushes.
7. Update app version, Codemagic build and backend health marker. Existing festival greeting history, timed delivery and deep-link routing, bulk imports/SMS, deposits, force update, Explore promotion, rounded favicons, both dashboards and 2Factor configuration remain intact.

## Delivery
This release is source only. Run the included isolated QA and device checks before deploying. Do not change the production festival schedule or raise forced-update minimum until the signed 6050 mobile builds are publicly available. See DEPLOY_6050.md and QA_6050.md.
