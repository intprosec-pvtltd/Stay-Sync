param(
    [string]$PythonExe = '',
    [switch]$WebBuild,
    [switch]$MobileTest
)
$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot -Parent
if (!$PythonExe) { $PythonExe=Join-Path $root 'backend\.venv\Scripts\python.exe' }
if (!(Test-Path -LiteralPath $PythonExe)) { throw 'Install backend dependencies in a local QA virtual environment or pass -PythonExe with an absolute path.' }
$PythonExe=(Resolve-Path -LiteralPath $PythonExe).Path
$scratch=Join-Path $env:TEMP ('StaySync_SupportGuest_QA_'+[guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $scratch | Out-Null
$settings=@{
    STAYSYNC_QA_ONLY='1'; ASSISTANCE_SUPERVISOR_ADMIN_IDS=''; ASSISTANCE_EXPIRY_WORKER='0'; STAYSYNC_ENV='development'; DEMO_SEED='false'; PUSH_ENABLED='0'; TRIAL_ENFORCEMENT_ENABLED='false'; ALLOW_LEGACY_EMAIL_REGISTRATION='false'; ALLOW_LEGACY_EMAIL_LOGIN='true';
    SECRET_KEY='qa-secret-isolated-never-production-12345'; PHONE_OTP_SECRET='qa-otp-isolated-never-production-12345'; PLATFORM_ADMIN_JWT_SECRET='qa-admin-isolated-never-production-12345';
    TWILIO_ACCOUNT_SID=''; TWILIO_AUTH_TOKEN=''; TWILIO_FROM_NUMBER=''; TWILIO_MESSAGING_SERVICE_SID='';
    SMTP_HOST=''; SMTP_USER=''; SMTP_PASSWORD=''; RESET_EMAIL_FROM=''; SMTP_FROM=''; RESEND_API_KEY=''; MAILJET_API_KEY=''; MAILJET_SECRET_KEY=''; MAILJET_FROM_EMAIL='';
    COMEIN_PRIVATE_STORAGE=(Join-Path $scratch 'private'); COMEIN_CHAT_STORAGE=(Join-Path $scratch 'chat'); DATABASE_URL=''; STAYSYNC_SUBSCRIPTION_DB=''; STAYSYNC_SUBSCRIPTION_MEDIA_DIR=''
}
$saved=@{};foreach($name in $settings.Keys){$saved[$name]=[Environment]::GetEnvironmentVariable($name,'Process')}
function Assert-Exit($message){ if($LASTEXITCODE -ne 0){throw $message} }
Push-Location (Join-Path $root 'backend')
try {
    # Python dotenv may load .env; run on the clean extracted QA source, not a live checkout.
    if(Test-Path '.env'){throw 'Remove the live .env from this QA copy before running tests.'}
    foreach($name in $settings.Keys){[Environment]::SetEnvironmentVariable($name,$settings[$name],'Process')}
    $suites=@('tests/test_guest_invitation_format.py','tests/test_short_stay_capacity.py','tests/test_short_stay_policy.py','tests/test_production_guest_workflow.py','tests/test_short_stay.py','tests/test_platform_operations.py','tests/test_safe_account_deletion.py','tests/test_phone_auth_phase2.py','tests/test_support_management_v2.py','tests/test_provider_registry_short_stay.py','tests/test_dual_product_update.py')
    foreach($suite in $suites){
        $name=[IO.Path]::GetFileNameWithoutExtension($suite)
        $dir=Join-Path $scratch $name;New-Item -ItemType Directory -Path $dir | Out-Null
        $env:DATABASE_URL='sqlite:///'+((Join-Path $dir 'test.db').Replace('\','/'))
        $env:STAYSYNC_SUBSCRIPTION_DB=Join-Path $dir 'billing.db';$env:STAYSYNC_SUBSCRIPTION_MEDIA_DIR=Join-Path $dir 'media'
        & $PythonExe -m pytest -q $suite;Assert-Exit "Failed: $suite"
    }
} finally {foreach($name in $settings.Keys){[Environment]::SetEnvironmentVariable($name,$saved[$name],'Process')};Pop-Location}
Push-Location (Join-Path $root 'web')
try {
    $files=@(Get-ChildItem 'tests' -File -Filter '*.test.mjs' | ForEach-Object {$_.FullName})
    & node --test @files;Assert-Exit 'Web tests failed'
    if($WebBuild){& npm.cmd ci;Assert-Exit 'Owner web dependency install failed';& npm.cmd run build;Assert-Exit 'Owner web build failed'}
} finally {Pop-Location}
if($WebBuild){Push-Location (Join-Path $root 'platform-admin');try{& npm.cmd ci;Assert-Exit 'Admin dependency install failed';& npm.cmd run build;Assert-Exit 'Admin build failed'}finally{Pop-Location}}
if($MobileTest){Push-Location (Join-Path $root 'mobile');try{& flutter pub get;Assert-Exit 'Flutter dependency install failed';& flutter analyze;Assert-Exit 'Flutter analysis failed';& flutter test;Assert-Exit 'Flutter tests failed'}finally{Pop-Location}}
Write-Host "Selected QA checks completed. Isolated data: $scratch" -ForegroundColor Green
