# Rebuild the complete source archive without touching the installed repository.
param(
    [Parameter(Mandatory=$true)][string]$BaseZip,
    [Parameter(Mandatory=$true)][string]$PatchZip,
    [Parameter(Mandatory=$true)][string]$OutputZip,
    [Parameter(Mandatory=$true)][string]$PatchSHA256
)
$ErrorActionPreference = 'Stop'
$BaseZip = (Resolve-Path -LiteralPath $BaseZip).Path
$PatchZip = (Resolve-Path -LiteralPath $PatchZip).Path
$OutputZip = [IO.Path]::GetFullPath($OutputZip)
if (Test-Path -LiteralPath $OutputZip) { throw 'Output already exists. Rename it before continuing.' }
if ((Get-FileHash -LiteralPath $PatchZip -Algorithm SHA256).Hash -ne $PatchSHA256) { throw 'Patch checksum mismatch.' }
$work = Join-Path $env:TEMP ("StaySync6044_" + [Guid]::NewGuid().ToString('N'))
$patchDir = Join-Path $work 'patch'
$source = Join-Path $work 'source'
try {
    New-Item -ItemType Directory -Path $patchDir,$source | Out-Null
    Expand-Archive -LiteralPath $PatchZip -DestinationPath $patchDir
    $manifest = Get-Content -LiteralPath (Join-Path $patchDir 'RELEASE_6044_MANIFEST.json') -Raw | ConvertFrom-Json
    if ($manifest.release -ne 6044 -or $manifest.base_release -ne 6043) { throw 'Incorrect release manifest.' }
    $hash = (Get-FileHash -LiteralPath $BaseZip -Algorithm SHA256).Hash
    if (@($manifest.accepted_base_archive_sha256) -notcontains $hash) { throw 'Base archive checksum mismatch.' }
    Expand-Archive -LiteralPath $BaseZip -DestinationPath $source
    $baseCount = @(Get-ChildItem -LiteralPath $source -Recurse -Force -File).Count
    if ($baseCount -ne $manifest.base_file_count) { throw 'Unexpected base file count.' }
    foreach ($file in @($manifest.updated_files) + @($manifest.new_files)) {
        $local = Join-Path $source $file
        $incoming = Join-Path $patchDir $file
        $entry = $manifest.checksums.PSObject.Properties[$file]
        if ($manifest.updated_files -contains $file) {
            if (!(Test-Path -LiteralPath $local -PathType Leaf)) { throw "Missing baseline file: $file" }
            $allowed = @($entry.Value.base_sha256) + @($entry.Value.accepted_base_sha256)
            if ($allowed -notcontains (Get-FileHash -LiteralPath $local).Hash) { throw "Baseline mismatch: $file" }
        } elseif (Test-Path -LiteralPath $local) { throw "Unexpected existing file: $file" }
        if ($entry -and (Get-FileHash -LiteralPath $incoming).Hash -ne $entry.Value.incoming_sha256) { throw "Patch mismatch: $file" }
        New-Item -ItemType Directory -Path (Split-Path $local) -Force | Out-Null
        Copy-Item -LiteralPath $incoming -Destination $local -Force
    }
    foreach ($entry in $manifest.checksums.PSObject.Properties) {
        if ((Get-FileHash -LiteralPath (Join-Path $source $entry.Name)).Hash -ne $entry.Value.incoming_sha256) { throw "Verification failed: $($entry.Name)" }
    }
    $count = @(Get-ChildItem -LiteralPath $source -Recurse -Force -File).Count
    if ($count -ne $manifest.complete_file_count) { throw "Unexpected final file count: $count" }
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [IO.Compression.ZipFile]::CreateFromDirectory($source,$OutputZip)
    Write-Host "Release 6044 complete: $count files" -ForegroundColor Green
    Get-Item -LiteralPath $OutputZip
    Get-FileHash -LiteralPath $OutputZip -Algorithm SHA256
} finally {
    if (Test-Path -LiteralPath $work) { Remove-Item -LiteralPath $work -Recurse -Force }
}
