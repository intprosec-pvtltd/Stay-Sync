# Stay Sync AI — local simulated model credentials and live configuration

Build 6031 deliberately supports two different modes. A local simulator checks the HTTP and conversation-history flow without any external API, cost, or real AI key. It is **not a language model** and the app labels it **QA simulation**. A real conversational model can be connected later via a trusted OpenAI-compatible chat-completions endpoint.

## QA simulator credentials (synthetic; local only)
| Setting | Value |
| --- | --- |
| COPILOT_LLM_URL | http://127.0.0.1:8011/v1/chat/completions |
| COPILOT_LLM_MODEL | staysync-qa-simulator |
| COPILOT_LLM_KEY | staysync-qa-local-only |
| COPILOT_LLM_MODE | qa_simulated |
| STAYSYNC_ENV | development |
| STAYSYNC_QA_ONLY | 1 |

The backend rejects the simulator model in production, without explicit isolated QA flags, or when the configured host is not loopback. The simulator itself listens only on 127.0.0.1, has a fixed synthetic test key and performs no external requests.

## Start local QA (Windows PowerShell)

First merge the Build 6031 changed and new files into your isolated QA project (including scripts/qa_copilot_model.py). Stop the previous QA backend and retain its existing test database and QA-only launcher. Do not copy production environment settings, signing keys or a production database into QA.

Terminal 1 — start model simulator from the previously used QA source:
```powershell
$qa = "$env:TEMP\StaySync_6029_QA_20261226_120442"
Set-Location "$qa\source"
& "$qa\venv\Scripts\python.exe" .\scripts\qa_copilot_model.py --qa
```

Terminal 2 — before starting the existing simulated-SMS QA backend:
```powershell
$qa = "$env:TEMP\StaySync_6029_QA_20261226_120442"
$env:STAYSYNC_ENV = "development"
$env:STAYSYNC_QA_ONLY = "1"
$env:COPILOT_LLM_MODE = "qa_simulated"
$env:COPILOT_LLM_URL = "http://127.0.0.1:8011/v1/chat/completions"
$env:COPILOT_LLM_MODEL = "staysync-qa-simulator"
$env:COPILOT_LLM_KEY = "staysync-qa-local-only"
Set-Location "$qa\source\backend"
& "$qa\venv\Scripts\python.exe" .\qa_full_server.py
```

The launcher in the prior local QA environment is machine-specific and is intentionally not copied from production or included in the source release. It must preserve the QA model variables above; if it clears them, set them inside the QA launch configuration before importing the backend. The app connects to backend port 8000 (not model port 8011).

The existing QA owner's mobile number/password and platform-admin credentials remain unchanged. Registration and number-change OTPs continue to be printed by the previously configured QA SMS mock. They are not genuine SMS messages. The historical demo accounts seeded by the backend when DEMO_SEED=true are owner@demo.pg, resident@demo.pg and staff@demo.pg, with Demo123! as the original demo password, accessible only if legacy email sign-in is enabled in the QA environment. They do not represent production or guaranteed mobile-login credentials. Never enable demo seeding or use the demo password in production.

## Connect a real provider later
Configure these values ONLY in the backend service environment or private server .env:
```dotenv
COPILOT_LLM_MODE=live
COPILOT_LLM_URL=https://your-trusted-provider.example/v1/chat/completions
COPILOT_LLM_MODEL=provider-model-identifier
COPILOT_LLM_KEY=your-private-provider-key
```
Use the actual URL, model identifier and key issued by your chosen provider. A local model server can use an HTTP loopback URL instead. No model credential belongs in Flutter, the Git repository, a source ZIP or a chat message. Restart only the backend after configuration. The assistant's authenticated /api/v3/copilot/status response gives configuration state without exposing credentials.

The backend sends only retrieved role-authorized app documentation and recent explicitly submitted messages (after basic identifier/credential screening). It never fetches account data for the model or gives it mutation tools. Basic screening is not a guarantee against all personal information; users should not submit private data. Conversation context is signed with a separate derived key, scoped to the signed-in account and role, limited to four recent turns and 30 minutes, and kept in the mobile chat's memory. It is not persisted as a new database conversation table. The provider receives context when configured and has its own data-handling policies.

When a real model is not configured or unavailable, the app explicitly displays guide/offline mode with app documentation. This mode does not pretend to be live generative AI.
