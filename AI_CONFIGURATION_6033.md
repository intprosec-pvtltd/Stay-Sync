# Stay Sync AI — Gemini configuration (6033)

Gemini 3.5 Flash-Lite is the recommended starting model if your Google AI Studio project has free-tier access. Model availability, quota, latency and provider data handling are controlled by Google. No production SLA is guaranteed and no paid access is enabled automatically.

Use a freshly rotated key from https://aistudio.google.com/api-keys. Store it only in the backend environment. Never paste it into chat, screenshots, source, Flutter, APK or shared logs. Review the provider's data terms before accepting actual customer prompts; this assistant is app help, not access to business/customer records.

Official documentation: https://ai.google.dev/gemini-api/docs/get-started
Compatibility: https://ai.google.dev/gemini-api/docs/openai
Pricing and limits: https://ai.google.dev/gemini-api/docs/pricing and https://ai.google.dev/gemini-api/docs/rate-limits

Stop the old QA backend and update its isolated source to 6033 while preserving its QA SQLite database and simulated OTP. In the same PowerShell session, set:

    $qa = "$env:TEMP\StaySync_6029_QA_20261226_120442"
    $env:STAYSYNC_ENV = "development"
    $env:STAYSYNC_QA_ONLY = "1"
    $env:COPILOT_LLM_MODE = "live"
    $env:COPILOT_LLM_URL = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
    $env:COPILOT_LLM_MODEL = "gemini-3.5-flash-lite"
    $key = Read-Host "Enter your rotated Gemini API key" -AsSecureString
    $ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($key)
    try {
      $env:COPILOT_LLM_KEY = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr)
    } finally {
      [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr)
      Remove-Variable key,ptr
    }
    Set-Location "$qa\source\backend"
    & "$qa\venv\Scripts\python.exe" .\qa_full_server.py

The machine-specific QA launcher must already exist; preserve its isolated DB and test-only OTP. If it overrides Copilot variables, adjust its private configuration before importing main.py. When finished, stop the backend and clear the process key. Production uses protected server environment configuration, NOT QA flags or database.

Model status model_configured=true does not prove successful generation. Ask a natural question, check mode=rag and availability=ready. If provider_issue=quota, the free-tier limit was reached: Guide mode is an honest fallback. If free access is denied, check your project eligibility. The local simulator validates transport/history only, not language-model quality.

Example conversation:
1. A resident has raised a complent. How do I see their room?
2. What if I want to assign it to staff?
3. How much for an owner and 10 residents?
4. How is GST calculated?
5. What is today's date?
6. Thanks. What else can you help me with?
7. Reopen the saved chat and ask a follow-up.
