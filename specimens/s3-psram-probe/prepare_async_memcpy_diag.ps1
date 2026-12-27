param(
    [string]$CanonicalIdfRoot = 'C:/Users/_/.codex/esp-idf-v5.5.5',
    [string]$InstrumentedIdfRoot = '',
    [ValidateSet('callbacks','raw-status','freeze-frame','freeze-frame-rx-null','freeze-frame-rx-null-live-status','freeze-frame-rx-null-extmem-status','freeze-frame-rx-null-extmem-backlog-control','freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-groupkeeper-backlog4-control','transaction-geometry-v3.17-descriptor-ownership-1752')][string]$Variant = 'callbacks'
)
$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../..')).Path
$patchRoot = Join-Path $PSScriptRoot 'patches'
$manifestName = if ($Variant -eq 'transaction-geometry-v3.17-descriptor-ownership-1752') { 'gdma-transaction-geometry-v3.17-descriptor-ownership-1752-manifest.json' } elseif ($Variant -eq 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-groupkeeper-backlog4-control') { 'gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-groupkeeper-backlog4-control-manifest.json' } elseif ($Variant -eq 'freeze-frame-rx-null-extmem-backlog-control') { 'gdma-freeze-frame-rx-null-extmem-backlog-control-manifest.json' } elseif ($Variant -eq 'freeze-frame-rx-null-extmem-status') { 'gdma-freeze-frame-rx-null-extmem-status-manifest.json' } elseif ($Variant -eq 'freeze-frame-rx-null-live-status') { 'gdma-freeze-frame-rx-null-live-status-manifest.json' } elseif ($Variant -eq 'freeze-frame-rx-null') { 'gdma-freeze-frame-rx-null-manifest.json' } elseif ($Variant -eq 'freeze-frame') {
    'gdma-freeze-frame-manifest.json'
} elseif ($Variant -eq 'raw-status') {
    'gdma-raw-status-manifest.json'
} else { 'gdma-instrumentation-manifest.json' }
$manifestPath = Join-Path $patchRoot $manifestName
$manifest = Get-Content -Raw -LiteralPath $manifestPath | ConvertFrom-Json
if ([string]::IsNullOrWhiteSpace($InstrumentedIdfRoot)) {
    $InstrumentedIdfRoot = if ($Variant -eq 'transaction-geometry-v3.17-descriptor-ownership-1752') {
        'C:/cyd-diviner/esp-idf-v5.5.5-gdma-v3.17-descriptor-ownership-1752'
    } elseif ($Variant -eq 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-groupkeeper-backlog4-control') {
        'C:/cyd-diviner/esp-idf-v5.5.5-gdma-freeze-frame-rx-null-extmem-channelrecreate-groupkeeper'
    } elseif ($Variant -eq 'freeze-frame-rx-null-extmem-backlog-control') {
        'C:/cyd-diviner/esp-idf-v5.5.5-gdma-freeze-frame-rx-null-extmem-backlog-control'
    } elseif ($Variant -eq 'freeze-frame-rx-null-extmem-status') {
        'C:/cyd-diviner/esp-idf-v5.5.5-gdma-freeze-frame-rx-null-extmem'
    } elseif ($Variant -eq 'freeze-frame-rx-null-live-status') {
        'C:/cyd-diviner/esp-idf-v5.5.5-gdma-freeze-frame-rx-null-live'
    } else { 'C:/cyd-diviner/esp-idf-v5.5.5-gdma-instrumented' }
}
$patchPath = Join-Path $patchRoot $manifest.patch_file
$target = [IO.Path]::GetFullPath($InstrumentedIdfRoot).TrimEnd([char]'\',[char]'/')
$canonical = [IO.Path]::GetFullPath($CanonicalIdfRoot).TrimEnd([char]'\',[char]'/')
if ($target -eq $canonical) { throw 'Instrumented IDF must use its own worktree, separate from the canonical installation' }

function Get-LfNormalizedSha256([string]$Path) {
    $source = [IO.File]::ReadAllText($Path).Replace("`r`n", "`n")
    $bytes = [Text.Encoding]::UTF8.GetBytes($source)
    $sha = [Security.Cryptography.SHA256]::Create()
    try { return ([BitConverter]::ToString($sha.ComputeHash($bytes))).Replace('-', '') }
    finally { $sha.Dispose() }
}

function Assert-PinnedTree([string]$Path, [bool]$ExpectPatch) {
    $head = (& git -C $Path rev-parse HEAD).Trim()
    if ($LASTEXITCODE -ne 0 -or $head -ne $manifest.base_commit) { throw "Unexpected ESP-IDF worktree revision: $head" }
    $expectedFiles = if ($ExpectPatch) { $manifest.patched_files_sha256_lf_normalized } else { $manifest.base_files_sha256 }
    foreach ($entry in $expectedFiles.PSObject.Properties) {
        $sourcePath = Join-Path $Path $entry.Name
        if ($entry.Value -eq 'ABSENT') {
            if (Test-Path -LiteralPath $sourcePath) { throw "Pinned source file should be absent: $($entry.Name)" }
            continue
        }
        if (-not (Test-Path -LiteralPath $sourcePath)) { throw "Pinned source file is missing: $($entry.Name)" }
        $actual = Get-LfNormalizedSha256 $sourcePath
        if ($actual -ne $entry.Value) { throw "Pinned ESP-IDF source hash mismatch: $($entry.Name)" }
    }
}

if ((Get-FileHash -Algorithm SHA256 -LiteralPath $patchPath).Hash -ne $manifest.patch_sha256) {
    throw 'Saved GDMA instrumentation patch hash differs from its manifest'
}
$canonicalHead = (& git -C $canonical rev-parse HEAD).Trim()
if ($LASTEXITCODE -ne 0 -or $canonicalHead -ne $manifest.base_commit) {
    throw "Canonical ESP-IDF tree is not at the required pinned commit: $canonicalHead"
}

$registeredPaths = @()
foreach ($line in (& git -C $canonical worktree list --porcelain)) {
    if ($line.StartsWith('worktree ')) { $registeredPaths += [IO.Path]::GetFullPath($line.Substring(9)).TrimEnd([char]'\',[char]'/') }
}
$registered = $registeredPaths -contains $target
if (Test-Path -LiteralPath $target) {
    if (-not $registered) { throw "Target path exists but is not a registered Git worktree: $target" }
} else {
    & git -C $canonical worktree add --detach $target $manifest.base_commit
    if ($LASTEXITCODE -ne 0) { throw 'Failed to create detached instrumented ESP-IDF worktree' }
}

$status = @(& git -C $target status --porcelain)
if ($LASTEXITCODE -ne 0) { throw 'Could not inspect instrumented worktree state' }
if ($status.Count -eq 0) {
    Assert-PinnedTree $target $false
    & git -C $target apply --check $patchPath
    if ($LASTEXITCODE -ne 0) { throw 'GDMA patch does not apply cleanly to the pinned ESP-IDF worktree' }
    & git -C $target apply $patchPath
    if ($LASTEXITCODE -ne 0) { throw 'Failed to apply GDMA diagnostics patch' }
    & git -C $target add --intent-to-add -- components/esp_hw_support/include/esp_async_memcpy_debug.h
    if ($LASTEXITCODE -ne 0) { throw 'Failed to include the new diagnostic header in the patch checks' }
} else {
    Assert-PinnedTree $target $true
    $expectedStatus = @($manifest.git_status)
    $actualStatusText = @($status | Sort-Object) -join "`n"
    $expectedStatusText = @($expectedStatus | Sort-Object) -join "`n"
    if ($actualStatusText -ne $expectedStatusText) {
        throw 'Instrumented IDF worktree contains unexpected staged or unstaged changes'
    }
}

Assert-PinnedTree $target $true
& git -C $target diff --check
if ($LASTEXITCODE -ne 0) { throw 'Instrumented ESP-IDF worktree failed git diff --check' }
Write-Output "Instrumented ESP-IDF is ready at $target (base $($manifest.base_commit))."
