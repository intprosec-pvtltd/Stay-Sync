# Verify and merge only the Release 6043 changed paths; preserve local OTP and iOS icons.
param(
    [Parameter(Mandatory=$true)][string]$Repo,
    [Parameter(Mandatory=$true)][string]$Archive,
    [Parameter(Mandatory=$true)][string]$ArchiveSHA256,
    [switch]$PlanOnly
)
$ErrorActionPreference = 'Stop'
$Repo = (Resolve-Path -LiteralPath $Repo).Path
$Archive = (Resolve-Path -LiteralPath $Archive).Path
if ((Get-FileHash -LiteralPath $Archive).Hash -ne $ArchiveSHA256) { throw 'Archive checksum mismatch.' }
Set-Location -LiteralPath $Repo
git rev-parse --is-inside-work-tree | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Repository not found.' }
if (!(Select-String -LiteralPath 'mobile/pubspec.yaml' -Pattern '^version:\s*1\.0\.18\+6042\s*$' -Quiet)) { throw 'Expected Release 6042 baseline.' }
$stage = Join-Path $env:TEMP ('StaySync6043_' + [guid]::NewGuid().ToString('N'))
try {
    Expand-Archive -LiteralPath $Archive -DestinationPath $stage
    $m = Get-Content -LiteralPath (Join-Path $stage 'RELEASE_6043_MANIFEST.json') -Raw | ConvertFrom-Json
    if ($m.release -ne 6043 -or $m.base_release -ne 6042) { throw 'Wrong release manifest.' }
    $paths = @($m.updated_files) + @($m.new_files)
    if ($paths.Count -ne 24 -or @($paths | Sort-Object -Unique).Count -ne $paths.Count) { throw 'Invalid manifest path count.' }
    $protected = @('backend/sms_transport.py','backend/phone_auth.py','backend/main.py','backend/production_config.py')
    $protectedHashes = @{}
    foreach ($file in $protected) {
        $p = Join-Path $Repo $file
        if (!(Test-Path -LiteralPath $p -PathType Leaf)) { throw "Missing protected file: $file" }
        $protectedHashes[$file] = (Get-FileHash -LiteralPath $p).Hash
    }
    $icons = Get-ChildItem -LiteralPath (Join-Path $Repo 'mobile/ios/Runner/Assets.xcassets/AppIcon.appiconset') -File
    foreach ($icon in $icons) { $protectedHashes[$icon.FullName] = (Get-FileHash -LiteralPath $icon.FullName).Hash }
    $copy = @(); $conflicts = @(); $checked = @{}
    foreach ($file in $paths) {
        if ($protected -contains $file -or $file -like 'mobile/ios/Runner/Assets.xcassets/AppIcon.appiconset/*' -or $file -match '(^/|\.\.|:|\\)') { throw "Protected or unsafe path: $file" }
        $local = Join-Path $Repo $file
        $incoming = Join-Path $stage $file
        $entry = $m.checksums.PSObject.Properties[$file]
        if (!(Test-Path -LiteralPath $incoming -PathType Leaf)) { throw "Missing file: $file" }
        $h = (Get-FileHash -LiteralPath $incoming).Hash
        if (!$entry -and $file -ne 'RELEASE_6043_MANIFEST.json') { throw "Missing checksum: $file" }
        if ($entry -and $h -ne $entry.Value.incoming_sha256) { throw "Incoming checksum mismatch: $file" }
        $checked[$file] = $null
        if (Test-Path -LiteralPath $local -PathType Leaf) {
            $cur = (Get-FileHash -LiteralPath $local).Hash
            $checked[$file] = $cur
            if ($cur -eq $h) { continue }
            if ($m.updated_files -notcontains $file -or (@($entry.Value.base_sha256)+@($entry.Value.accepted_base_sha256)) -notcontains $cur) { $conflicts += $file; continue }
        } elseif ($m.updated_files -contains $file) { $conflicts += $file; continue }
        $copy += $file
    }
    Write-Host "Ready: $($copy.Count)  Conflicts: $($conflicts.Count)"
    if ($conflicts.Count) { $conflicts | ForEach-Object { Write-Host "CONFLICT: $_" -ForegroundColor Red }; throw 'No project files modified.' }
    if ($PlanOnly) { Write-Host 'Preflight passed. No files modified.' -ForegroundColor Green; return }
    $stamp = Get-Date -Format yyyyMMdd_HHmmss
    $backup = Join-Path (Split-Path $Repo) "Backups/Before_6043_$stamp"
    New-Item -ItemType Directory -Path $backup | Out-Null
    git branch --show-current | Set-Content -LiteralPath (Join-Path $backup 'previous-branch.txt')
    git rev-parse HEAD | Set-Content -LiteralPath (Join-Path $backup 'previous-commit.txt')
    git status --short | Set-Content -LiteralPath (Join-Path $backup 'status-before.txt')
    foreach ($file in $copy) {
        $local = Join-Path $Repo $file
        if ($checked[$file]) {
            if ((Get-FileHash -LiteralPath $local).Hash -ne $checked[$file]) { throw "File changed after preflight: $file" }
            $save = Join-Path $backup $file
            New-Item -ItemType Directory -Path (Split-Path $save) -Force | Out-Null
            Copy-Item -LiteralPath $local -Destination $save
            if ((Get-FileHash -LiteralPath $save).Hash -ne $checked[$file]) { throw "Backup verification failed: $file" }
        } elseif (Test-Path -LiteralPath $local) { throw "New file appeared: $file" }
    }
    $copy | Set-Content -LiteralPath (Join-Path $backup 'merge-files.txt')
    $m.new_files | Set-Content -LiteralPath (Join-Path $backup 'new-files.txt')
    git switch -c "development/staysync-6043-$stamp"
    if ($LASTEXITCODE -ne 0) { throw 'Branch creation failed.' }
    foreach ($file in $copy) {
        $local = Join-Path $Repo $file
        New-Item -ItemType Directory -Path (Split-Path $local) -Force | Out-Null
        Copy-Item -LiteralPath (Join-Path $stage $file) -Destination $local -Force
    }
    foreach ($file in $paths) {
        if ((Get-FileHash -LiteralPath (Join-Path $Repo $file)).Hash -ne (Get-FileHash -LiteralPath (Join-Path $stage $file)).Hash) { throw "Final verification failed: $file" }
    }
    foreach ($key in $protectedHashes.Keys) {
        $p = if ([IO.Path]::IsPathRooted($key)) { $key } else { Join-Path $Repo $key }
        if ((Get-FileHash -LiteralPath $p).Hash -ne $protectedHashes[$key]) { throw "Protected file changed: $key" }
    }
    Write-Host "Release 6043 verified. Backup: $backup" -ForegroundColor Green
    git status --short
} finally {
    if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Recurse -Force }
}
