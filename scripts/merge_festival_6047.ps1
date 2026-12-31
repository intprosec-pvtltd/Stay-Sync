# Run with Windows PowerShell 5.1 or PowerShell 7. Does not deploy or push.
param(
    [Parameter(Mandatory=$true)][string]$Repo,
    [Parameter(Mandatory=$true)][string]$Archive,
    [Parameter(Mandatory=$true)][ValidatePattern('^[A-Fa-f0-9]{64}$')][string]$ArchiveSHA256,
    [switch]$PlanOnly
)
$ErrorActionPreference='Stop'
$Repo=(Resolve-Path -LiteralPath $Repo).Path
$Archive=(Resolve-Path -LiteralPath $Archive).Path
if((Get-FileHash -LiteralPath $Archive -Algorithm SHA256).Hash -ne $ArchiveSHA256){throw 'Archive verification failed.'}
$stage=Join-Path $env:TEMP ('StaySyncFestival6047_'+[guid]::NewGuid().ToString('N'))
Expand-Archive -LiteralPath $Archive -DestinationPath $stage
try {
    Set-Location -LiteralPath $Repo
    git rev-parse --show-toplevel | Out-Null
    if($LASTEXITCODE -ne 0){throw 'Repository not found.'}
    git merge-base --is-ancestor 87d0d4b HEAD
    if($LASTEXITCODE -ne 0){throw 'Expected source commit 87d0d4b is not an ancestor of HEAD. Stop and review your branch.'}
    $manifest=Get-Content -Raw -LiteralPath (Join-Path $stage 'FESTIVAL_6047_MANIFEST.json') | ConvertFrom-Json
    if($manifest.release -ne 6047 -or $manifest.base_release -ne 6046 -or $manifest.base_commit -ne '87d0d4bb9b78300181dfee4d7c6b3e486c30a972'){throw 'Incorrect release manifest.'}
    if(!(Select-String -LiteralPath (Join-Path $Repo 'mobile/pubspec.yaml') -Pattern '^version:\s*1\.0\.22\+6046\s*$' -Quiet)){throw 'Expected validated Release 6046 mobile source. No changes made.'}
    $protected=@('backend/sms_transport.py','backend/phone_auth.py','backend/explore_bridge.py','backend/production_config.py')
    function Hash([string]$file,[bool]$text){
        if(!$text){return (Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash.ToLowerInvariant()}
        $enc=[System.Text.UTF8Encoding]::new($false,$true)
        $content=$enc.GetString([IO.File]::ReadAllBytes($file)).Replace("`r`n","`n")
        $sha=[Security.Cryptography.SHA256]::Create()
        try{return ([BitConverter]::ToString($sha.ComputeHash($enc.GetBytes($content)))).Replace('-','').ToLowerInvariant()}
        finally{$sha.Dispose()}
    }
    $copy=@();$conflicts=@()
    foreach($entry in $manifest.files){
        $path=[string]$entry.path
        if([IO.Path]::IsPathRooted($path) -or $path -match '(^|/)\.\.?(/|$)|[:\\]' -or $path -notmatch '^[A-Za-z0-9_.@ /-]+$'){throw "Invalid path: $path"}
        if($protected -contains $path -or $path -like 'mobile/*' -or $path -like 'web/*'){throw "Protected path: $path"}
        $incoming=Join-Path $stage $path;$local=Join-Path $Repo $path
        if(!(Test-Path -LiteralPath $incoming -PathType Leaf)){throw "Missing incoming file: $path"}
        if((Hash $incoming $false) -ne $entry.incoming_sha256){throw "Incoming file changed: $path"}
        if(Test-Path -LiteralPath $local -PathType Leaf){
            if((Hash $local ([bool]$entry.text)) -eq $entry.incoming_normalized_sha256){continue}
            if(!$entry.base_sha256 -or (Hash $local ([bool]$entry.text)) -ne $entry.base_normalized_sha256){$conflicts+=$path;continue}
        }elseif($entry.base_sha256){$conflicts+=$path;continue}
        $copy+=$entry
    }
    $localManifest=Join-Path $Repo 'FESTIVAL_6047_MANIFEST.json'
    if((Test-Path -LiteralPath $localManifest) -and (Hash $localManifest $true) -ne (Hash (Join-Path $stage 'FESTIVAL_6047_MANIFEST.json') $true)){$conflicts+='FESTIVAL_6047_MANIFEST.json'}
    Write-Host "Ready: $($copy.Count)  Conflicts: $($conflicts.Count)"
    if($conflicts.Count){$conflicts | ForEach-Object {Write-Host "CONFLICT: $_" -ForegroundColor Red};throw 'Preflight stopped. No project files modified.'}
    if($PlanOnly){Write-Host 'Preflight passed. No project files modified.' -ForegroundColor Green;return}
    $stamp=Get-Date -Format yyyyMMdd_HHmmss
    $backup=Join-Path (Split-Path $Repo -Parent) "Backups\Before_6047_$stamp"
    $branch="development/staysync-festival-6047-$stamp"
    git switch -c $branch
    if($LASTEXITCODE -ne 0){throw 'Branch creation failed.'}
    New-Item -ItemType Directory -Path $backup -Force | Out-Null
    $saved=@()
    foreach($entry in $copy){
        $local=Join-Path $Repo $entry.path
        if(Test-Path -LiteralPath $local){
            $target=Join-Path $backup $entry.path
            New-Item -ItemType Directory -Path (Split-Path $target) -Force | Out-Null
            Copy-Item -LiteralPath $local -Destination $target
            $saved+=$entry.path
        }
    }
    $copied=@()
    try {
        foreach($entry in $copy){
            $local=Join-Path $Repo $entry.path
            New-Item -ItemType Directory -Path (Split-Path $local) -Force | Out-Null
            $copied+=$entry.path
            Copy-Item -LiteralPath (Join-Path $stage $entry.path) -Destination $local -Force
            if((Hash $local $false) -ne $entry.incoming_sha256){throw "Post-copy verification failed: $($entry.path)"}
        }
        if(!(Test-Path -LiteralPath $localManifest)){
            Copy-Item -LiteralPath (Join-Path $stage 'FESTIVAL_6047_MANIFEST.json') -Destination $localManifest
        }
    } catch {
        foreach($path in $copied){
            $local=Join-Path $Repo $path
            if($saved -contains $path){Copy-Item -LiteralPath (Join-Path $backup $path) -Destination $local -Force}
            elseif(Test-Path -LiteralPath $local){Remove-Item -LiteralPath $local -Force}
        }
        throw
    }
    Write-Host "Release 6047 verified. Backup: $backup" -ForegroundColor Green
    Write-Host 'Festival-only overlay. Mobile version remains 6046. No commit, push, deployment or production data modification performed.'
    git status --short
} finally {
    Remove-Item -LiteralPath $stage -Recurse -Force
}
