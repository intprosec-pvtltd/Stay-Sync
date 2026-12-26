# Stay Sync AI — Build 6032 configuration

## Recommended real conversational model

Use **OpenAI GPT-6 Luna**, model ID `gpt-6-luna`, with the OpenAI Responses endpoint. It is a low-cost focused model suited to this app's conversational help and role-filtered RAG. Official model information: https://developers.openai.com/api/docs/models/gpt-6-luna

The backend supports Responses and OpenAI-compatible Chat Completions. The default source deliberately contains **no live key** and makes **no paid request** until an operator configures a provider. The existing QA simulator is still supported and visibly labelled. The guide fallback is not a real LLM.

## Live model settings (backend ONLY)

Create an API key in the provider's own account, enable appropriate API billing/limits, and set these variables in the server service environment or protected private backend .env:

```dotenv
COPILOT_LLM_MODE=live
COPILOT_LLM_URL=https://api.openai.com/v1/responses
COPILOT_LLM_MODEL=gpt-6-luna
COPILOT_LLM_KEY=YOUR_REAL_API_KEY
```

Never include the real key in Flutter, an APK, Git, a source ZIP, a shell command entered in chat or a shared log. The Responses adapter sets `store: false`, limits output, uses reasoning effort none for this focused task, and does not request built-in tools or provide account-data access. The provider may still retain data according to its policies and account settings; the seven-day retention implemented here applies to Stay Sync's active chat storage, not provider retention or retained backups.

For the existing Windows local QA launcher, stop its previous backend, merge the new release into its isolated source, and set the variables **in the same PowerShell window before launching**:

```powershell
$qa = "$env:TEMP\StaySync_6029_QA_20261226_120442"
$env:STAYSYNC_ENV = "development"
$env:STAYSYNC_QA_ONLY = "1"
$env:COPILOT_LLM_MODE = "live"
$env:COPILOT_LLM_URL = "https://api.openai.com/v1/responses"
$env:COPILOT_LLM_MODEL = "gpt-6-luna"
$secret = Read-Host "Enter your private OpenAI API key" -AsSecureString
$ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secret)
try {
    $env:COPILOT_LLM_KEY = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr)
} finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr)
    Remove-Variable secret,ptr
}
Set-Location "$qa\source\backend"
& "$qa\venv\Scripts\python.exe" .\qa_full_server.py
```

This uses the machine-specific existing QA launcher (not included in the portable source). Preserve its isolated SQLite DB and simulated OTP configuration. If the launcher overrides the variables, remove its conflicting Copilot settings or set the variables in its private runtime configuration **before** it imports main.py. The key should not be printed or checked into the launcher. When done, stop the backend and clear the process variable with `Remove-Item Env:COPILOT_LLM_KEY`.

Check the authenticated `/api/v3/copilot/status` response. `model_configured: true` verifies settings are present, not that a real request succeeded. Ask a normal question and verify the real answer returns `mode: rag`, `availability: ready`; the UI must not display Guide mode or QA simulation. Test follow-ups and date questions. The date/time shortcut uses the device's validated timezone offset and does not contact the paid model.

## No-charge QA simulator (unchanged)

For first-pass testing without an API key, start `scripts/qa_copilot_model.py --qa` in a separate window, then restart the QA backend with:

```powershell
$env:STAYSYNC_ENV = "development"
$env:STAYSYNC_QA_ONLY = "1"
$env:COPILOT_LLM_MODE = "qa_simulated"
$env:COPILOT_LLM_URL = "http://127.0.0.1:8011/v1/chat/completions"
$env:COPILOT_LLM_MODEL = "staysync-qa-simulator"
$env:COPILOT_LLM_KEY = "staysync-qa-local-only"
```

The fixed QA key is synthetic and does not access any outside service. It is rejected in production. This exercise verifies the transport/history/UI, **not actual language-model quality**. The existing local SMS diagnostic is unrelated to the AI provider; no SMS, account, admin, signing, Firebase or deployment credential is replaced by this release.

## Chat privacy, lifetime and limits

Each saved chat is keyed to tenant, signed-in user and current role. Full safe-filtered history can be reopened. The newest four turns are sent to a connected model for conversational context. A chat expires exactly seven days from creation (not seven days from last activity), is immediately excluded from API reads after expiry, and a backend worker sweeps expired rows every minute while the service is running. Restarting the backend resumes the sweep. New chat leaves other chats intact; Delete chat removes the selected history immediately. There are explicit safety caps of 50 active chats and 100 completed question/answer turns per chat.

The new additive SQL table `staysync_copilot_threads` is created by the existing startup schema setup. Normal resident removal/account erasure clears AI history; it does not create a new blocker for deletion. The feature never grants access to payment, resident, property or personal records. Identifier/credential screening is best-effort; users should not enter sensitive details. Expired-record deletion applies to the active database, not external provider logs or pre-existing database backups.
