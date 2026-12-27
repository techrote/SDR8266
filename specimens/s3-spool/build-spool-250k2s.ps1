param(
    [string]$FirmwareRoot = 'C:/cyd-diviner/s3-spool-firmware',
    [string]$IdfRoot = 'C:/Users/_/.codex/esp-idf-v5.5.5',
    [string]$IdfToolsRoot = 'C:/Users/_/.codex/idf-tools-v5.5.5',
    [string]$SourceDirectory = 'C:/cyd-diviner/s3-spool-250k2s-source-20261205',
    [string]$BuildDirectory = 'C:/cyd-diviner/s3-psram-spool-250k2s-build-20261205'
)
$ErrorActionPreference = 'Stop'
$firmware = (Resolve-Path -LiteralPath $FirmwareRoot).Path
$source = [System.IO.Path]::GetFullPath($SourceDirectory)
$build = [System.IO.Path]::GetFullPath($BuildDirectory)
$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../..')).Path
$basePatch = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../s3-rabbit-hole/patches/safe-rx-quad-psram-spool-adaptation.patch')).Path
$profilePatch = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot 'patches/s3-spool-250k2s-profile.patch')).Path
$artifactDir = Join-Path $PSScriptRoot 'artifacts'
$imagePath = Join-Path $artifactDir 'esp-sdr-iqs-spool-quad-psram-250k2s-0.1.0.bin'
$receiptPath = Join-Path $artifactDir 'psram-spool-build-receipt-250k2s.json'
$sourcePatchArtifact = Join-Path $artifactDir 's3-spool-250k2s-full-source.patch'

function Get-NormalizedSha256([string]$Path) {
    $text = [System.IO.File]::ReadAllText($Path).Replace("`r`n", "`n")
    $bytes = [System.Text.UTF8Encoding]::new($false).GetBytes($text)
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try { return ([BitConverter]::ToString($sha.ComputeHash($bytes))).Replace('-', '') }
    finally { $sha.Dispose() }
}

function Invoke-Git([string]$WorkingDirectory, [string[]]$Arguments, [string]$Failure) {
    & git -C $WorkingDirectory @Arguments
    if ($LASTEXITCODE -ne 0) { throw $Failure }
}

if ((& git -C $IdfRoot rev-parse HEAD).Trim() -ne 'b774170ff46c393eeb5e495ea37936038d3f4f4f') { throw 'Unexpected ESP-IDF revision' }
if ((& git -C $firmware rev-parse HEAD).Trim() -ne '3ab3b65bb62f2d9427ee33c2c3b627427e729294') { throw 'Unexpected ESP-SDR revision' }
if ((& git -C "$firmware/components/esp-dsp" rev-parse HEAD).Trim() -ne 'a53a0756833c045311ea1d79a2badf495cdfde4c') { throw 'Unexpected ESP-DSP revision' }
& git -C $firmware diff --check
if ($LASTEXITCODE -ne 0) { throw 'Base firmware source has whitespace errors' }
if (& git -C $firmware status --porcelain --untracked-files=normal | Where-Object { $_ -match '^\?\?' }) {
    throw 'Base firmware source contains an unrecorded file'
}

$baseDiff = [System.IO.Path]::GetTempFileName()
try {
    Invoke-Git $firmware @('diff', '--binary', "--output=$baseDiff") 'Cannot inspect the base spool source diff'
    $baseActual = (Get-FileHash -Algorithm SHA256 -LiteralPath $baseDiff).Hash
    $baseExpected = Get-NormalizedSha256 $basePatch
    if ($baseActual -ne $baseExpected) { throw "Base spool patch mismatch: $baseActual / $baseExpected" }
} finally {
    if (Test-Path -LiteralPath $baseDiff -PathType Leaf) { Remove-Item -LiteralPath $baseDiff -Force }
}

if (Test-Path -LiteralPath $source) { throw "Refusing to reuse or overwrite source directory: $source" }
if (Test-Path -LiteralPath $build) { throw "Refusing to reuse or overwrite build directory: $build" }
if (Test-Path -LiteralPath $imagePath) { throw "Refusing to overwrite firmware artifact: $imagePath" }
if (Test-Path -LiteralPath $receiptPath) { throw "Refusing to overwrite build receipt: $receiptPath" }

Invoke-Git (Split-Path -Parent $source) @('clone', '--local', '--no-hardlinks', $firmware, $source) 'Cannot create isolated pinned firmware source clone'
Invoke-Git $source @('submodule', 'update', '--init', '--reference', "$firmware/components/esp-dsp", '--', 'components/esp-dsp') 'Cannot materialize pinned ESP-DSP submodule in the isolated source clone'
if ((& git -C $source rev-parse HEAD).Trim() -ne '3ab3b65bb62f2d9427ee33c2c3b627427e729294') { throw 'Isolated ESP-SDR revision mismatch' }
if ((& git -C "$source/components/esp-dsp" rev-parse HEAD).Trim() -ne 'a53a0756833c045311ea1d79a2badf495cdfde4c') { throw 'Isolated ESP-DSP revision mismatch' }

Invoke-Git $source @('apply', '--check', $basePatch) 'Base radio-off spool patch does not apply to the pinned ESP-SDR revision'
Invoke-Git $source @('apply', $basePatch) 'Cannot apply the reviewed base radio-off spool patch'
Invoke-Git $source @('apply', '--check', $profilePatch) '250k/2s profile patch does not apply to the base spool source'
Invoke-Git $source @('apply', $profilePatch) 'Cannot apply the 250k/2s profile patch'
& git -C $source diff --check
if ($LASTEXITCODE -ne 0) { throw 'Variant firmware source has whitespace errors' }

$variantDiff = [System.IO.Path]::GetTempFileName()
try {
    Invoke-Git $source @('diff', '--binary', "--output=$variantDiff") 'Cannot capture the combined variant source patch'
    $variantPatchSha = (Get-FileHash -Algorithm SHA256 -LiteralPath $variantDiff).Hash
    $combinedPatchSha = Get-NormalizedSha256 $variantDiff
    if (Test-Path -LiteralPath $sourcePatchArtifact) { throw "Refusing to overwrite combined source patch: $sourcePatchArtifact" }
    Copy-Item -LiteralPath $variantDiff -Destination $sourcePatchArtifact
} finally {
    if (Test-Path -LiteralPath $variantDiff -PathType Leaf) { Remove-Item -LiteralPath $variantDiff -Force }
}

$env:IDF_TOOLS_PATH = $IdfToolsRoot
$env:IDF_COMPONENT_MANAGER = '0'
$env:ESP_SDR_BUILD_TIMESTAMP = '2026-12-05T00:00:00Z'
$python = Join-Path $IdfToolsRoot 'python_env/idf5.5_py3.12_env/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw 'Pinned ESP-IDF Python is missing' }
$env:Path = (Split-Path -Parent $python) + ';' + $env:Path
. (Join-Path $IdfRoot 'export.ps1')
$defaults = "$source/sdkconfig.defaults.esp32s3;$PSScriptRoot/../s3-rabbit-hole/sdkconfig.psram.defaults"
& $python "$IdfRoot/tools/idf.py" -C $source -B $build `
    -D IDF_TARGET=esp32s3 -D "SDKCONFIG=$build/sdkconfig" `
    -D "SDKCONFIG_DEFAULTS=$defaults" -D ESP_SDR_STREAMING=OFF `
    -D RING_PROBE=OFF -D SAMPLE_RATE_PROBE=OFF -D FILTER_REGISTER_PROBE=OFF `
    -D S3_RF_PROBE=OFF -D S3_IQS_TELEMETRY=ON -D S3_IQS_SPOOL=ON build
if ($LASTEXITCODE -ne 0) { throw '250k/2s spool build failed; do not flash' }

$config = Get-Content -LiteralPath "$build/sdkconfig"
foreach ($required in @('CONFIG_SPIRAM_MODE_QUAD=y','CONFIG_SPIRAM_SPEED_40M=y',
    'CONFIG_SPIRAM_USE_CAPS_ALLOC=y','# CONFIG_SPIRAM_ALLOW_BSS_SEG_EXTERNAL_MEMORY is not set',
    'CONFIG_ESPTOOLPY_FLASHSIZE_4MB=y','CONFIG_ESPTOOLPY_FLASHMODE_DIO=y','CONFIG_ESPTOOLPY_FLASHFREQ_80M=y')) {
    if ($config -notcontains $required) { throw "Configuration mismatch: $required" }
}
$mapPath = Join-Path $build 'esp_sdr.map'
if (-not (Test-Path -LiteralPath $mapPath)) { throw 'Link map is missing; cannot record static layout guards' }
$mapText = [System.IO.File]::ReadAllText($mapPath)
function Get-LinkSymbolAddress([string]$name) {
    $match = [regex]::Match($mapText, "(?m)^\s*(0x[0-9A-Fa-f]+)\s+$([regex]::Escape($name))\s*=")
    if (-not $match.Success) { throw "Link map does not define $name" }
    return [Convert]::ToUInt64($match.Groups[1].Value.Substring(2), 16)
}
function Format-LinkAddress([uint64]$address) { return ('0x{0:x8}' -f $address) }
$iramEnd = Get-LinkSymbolAddress '_iram_end'
$dataEnd = Get-LinkSymbolAddress '_data_end'
$bssEnd = Get-LinkSymbolAddress '_bss_end'
$iramLimit = [uint64]0x403a0000
$dataLimit = [uint64]0x3fcb0000
if ($iramEnd -gt $iramLimit -or $dataEnd -gt $dataLimit -or $bssEnd -gt $dataLimit) {
    throw 'S3 static RF-ring linker guard would be exceeded'
}
$linkerLayout = [ordered]@{
    map = 'esp_sdr.map'
    iram_end = Format-LinkAddress $iramEnd
    iram_limit = Format-LinkAddress $iramLimit
    iram_margin_bytes = $iramLimit - $iramEnd
    data_end = Format-LinkAddress $dataEnd
    data_limit = Format-LinkAddress $dataLimit
    data_margin_bytes = $dataLimit - $dataEnd
    bss_end = Format-LinkAddress $bssEnd
    bss_limit = Format-LinkAddress $dataLimit
    bss_margin_bytes = $dataLimit - $bssEnd
    guards_passed = $true
}

New-Item -ItemType Directory -Path $artifactDir -Force | Out-Null
Copy-Item -LiteralPath "$build/esp_sdr.bin" -Destination $imagePath
$imageInfo = Get-Item -LiteralPath $imagePath
$imageSha = (Get-FileHash -Algorithm SHA256 -LiteralPath $imagePath).Hash
$sourceFileHashes = [ordered]@{}
foreach ($relative in @('main/targets/esp32s3/receiver.c','main/common/ring_capture.c')) {
    $sourceFileHashes[$relative] = (Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $source $relative)).Hash
}
$record = [ordered]@{
    schema = 's3-psram-spool-build/1'
    capture_profile = '250k-2s'
    source_patch_sha256_lf = $combinedPatchSha
    source_patch_sha256_raw = $variantPatchSha
    base_spool_patch_sha256_lf = $baseExpected
    profile_overlay_patch_sha256_lf = Get-NormalizedSha256 $profilePatch
    variant_source_files_sha256 = $sourceFileHashes
    upstream_commit = '3ab3b65bb62f2d9427ee33c2c3b627427e729294'
    esp_dsp_commit = 'a53a0756833c045311ea1d79a2badf495cdfde4c'
    idf_commit = 'b774170ff46c393eeb5e495ea37936038d3f4f4f'
    artifact = (Split-Path -Leaf $imagePath)
    bytes = $imageInfo.Length
    sha256 = $imageSha
    sdkconfig_sha256 = (Get-FileHash -Algorithm SHA256 -LiteralPath "$build/sdkconfig").Hash
    build_timestamp = $env:ESP_SDR_BUILD_TIMESTAMP
    psram_mode = 'quad'
    psram_mhz = 40
    spool_capacity_bytes = 1262400
    spool_guard_bytes_each = 32
    telemetry_reserve_bytes = 14536
    capture_duration_ms = 2000
    input_rate_hz = 16000000
    decimation = 64
    configured_output_complex_pairs_per_s = 250000
    expected_complex_pairs = 500000
    expected_iqs_frames = 977
    expected_iqs_stream_bytes = 1027356
    spool_capacity_margin_bytes = 235044
    maximum_iqs_frames = 1200
    maximum_stream_bytes = 1262400
    static_layout_guards = 'linker-enforced; unchanged'
    linker_layout = $linkerLayout
    physical_execution = 'NOT-RUN'
}
$record | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $receiptPath -Encoding utf8
Write-Output ($record | ConvertTo-Json -Depth 8 -Compress)
