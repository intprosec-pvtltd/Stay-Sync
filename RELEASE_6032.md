# Stay Sync Manage — Build 6032

**Version:** 1.0.9+6032  
**Base:** Build 6031 / 1.0.8+6031, including the previously supplied Flutter test pump correction.

## Changes

- Home branding returned to the previous centered, full-size scrolling logo. Header retains the tour flag and notification bell side by side; logo is no longer pinned in the toolbar. Existing greeting, data cards, navigation, tour and draggable sparkle AI button remain.
- Bottom navigation background now matches the workspace in light and dark mode, without the white panel/tint. The home status and Android navigation areas use the workspace color with appropriate contrast.
- Live conversational model adapter for OpenAI Responses (recommended GPT-6 Luna), with Chat Completions and isolated QA simulator compatibility. The server preserves role-filtered RAG and contextual follow-ups, validates provider response format, refuses obvious credentials/private identifiers and never sends account record data or grants model actions.
- Real local date/day/time interpretation and improved retrieval filtering; "today day" no longer triggers rent settings. Guide mode remains marked honestly when a provider is missing or unavailable.
- Account-specific server chat history, automatic restoration of latest chat, recent chat picker, New chat and Delete chat. Seven-day fixed retention, automatic server cleanup, exact access-time expiry, per-role ownership checks and optimistic chat-update checks to avoid restoring a deleted chat after a model request.
- Account deletion integration erases temporary AI conversations while preserving required business/financial history.
- Previous mobile version update policy, signup/onboarding, food polls, short stay per-bed allocation, verified mobile-change flow, and all remaining source preserved.
- Build name/code updated in Flutter and Codemagic. No change to production package identifier/signing.

## Safe merge

This is a complete source archive, not only a patch. Use the release manifest to copy only listed changed/new files into the existing project; verify existing and incoming SHA256 values, back up overwritten files, and stop on any unexpected conflict. Do NOT overwrite local environment files, local QA launcher, signing keys, Firebase configuration, databases or generated dependencies. There are no deleted source files.

The manifest records the known locally applied 6031 widget-test pump correction as the primary base hash of `mobile/test/release_6031_test.dart`; the untouched 6031 archive hash is listed as an alternate acceptable base for that file. All other existing files are checked against the original 6031 archive. Merge into a separate branch/checkpoint and run the tests before deployment.

Backend must be updated and restarted before testing the new 6032 APK, or its history endpoints will be absent. Startup adds only the new history table through the existing additive schema process; back up the database before changing a production service. Do not reset production data. No real AI model is active until the backend API provider settings are configured as described in AI_CONFIGURATION_6032.md.

See QA_6032.md for the verified and outstanding checks.
