# Stay Sync Manage Release 6031

Mobile version **1.0.8+6031**. Based on the complete verified Release 6030 source. No original file is removed, no production data is modified, and no production credentials or signing material is added.

## Home
- True transparent overlay for the floating Stay Sync AI button. There is no dedicated background band or reserved bottom gap. Drag the sparkle button around the safe content area; tap to open. A normalized per-account/device preference preserves its position and clamps it after rotation/resizing.
- Compact, centered official logo in the fixed Home header; flag and notification bell share the header. This prevents the logo being partially scrolled away, while leaving more space for the home content.
- Removed the root-level refresh-progress strip that could overlap the status bar. Refresh behaviour is retained. Navigation selection animation no longer leaves a previous selection capsule visible during switching.

## Stay Sync AI
- One branded sparkle mark in the chat header, with explicit foreground/status-bar styling in light and dark modes. No robot icons or duplicate marks in the empty state or messages.
- Clean reading area, right-aligned user messages, compact feature chips and composer. Removed the repetitive guide attribution and footer text; privacy, feature search and New chat are available from AI options. Relevant source shortcuts remain role-authorized.
- Conversational API with bounded, signed, account/role-scoped context, follow-up-aware retrieval and 54 existing role-filtered knowledge entries. Natural-language generation uses a configured chat-completions provider, with an honest guide-mode fallback if unavailable.
- Included a local loopback-only synthetic QA model and a clearly labeled simulation state. It is not genuine AI generation, makes no external calls and is blocked outside explicitly isolated development mode. See AI_CONFIGURATION_6031.md for the complete simulated credentials and live provider configuration.

## Preserved functionality
Existing owner, resident and staff workflows, post-mobile-verification property onboarding, mobile-number change, rent, food polls, short-stay bed allocation, subscriptions, admin/web services, app update policy, property and account management and home tour are retained.

## Rollout
No new database schema is required. Deploy the backend before the new APK so conversation context and availability state are supported. Keep the original production application ID, Firebase configuration, signing keys and private environment. Do not deploy the QA simulator or temporary QA identity to production. Run all local QA tests and validate the live provider separately before rollout. Do not force a minimum build before the store version is available.
