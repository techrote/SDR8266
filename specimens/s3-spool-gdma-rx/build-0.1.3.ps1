param(
    [string]$FirmwareRoot = 'C:/cyd-diviner/s3-spool-firmware',
    [string]$IdfRoot = 'C:/Users/_/.codex/esp-idf-v5.5.5',
    [string]$IdfToolsRoot = 'C:/Users/_/.codex/idf-tools-v5.5.5',
    [string]$SourceDirectory = 'C:/cyd-diviner/s3-spool-gdma-rx-source-build-0.1.3',
    [string]$BuildDirectory = 'C:/cyd-diviner/s3-spool-gdma-rx-build-0.1.3'
)

$ErrorActionPreference = 'Stop'
$firmware = (Resolve-Path -LiteralPath $FirmwareRoot).Path
$idf = (Resolve-Path -LiteralPath $IdfRoot).Path
$tools = (Resolve-Path -LiteralPath $IdfToolsRoot).Path
$source = [System.IO.Path]::GetFullPath($SourceDirectory)
$build = [System.IO.Path]::GetFullPath($BuildDirectory)
$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../..')).Path
$basePatch = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../s3-rabbit-hole/patches/safe-rx-quad-psram-spool-adaptation.patch')).Path
$profilePatch = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../s3-spool/patches/s3-spool-250k2s-profile.patch')).Path
$integrationPatch = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot 'patches/s3-spool-gdma-integration-0.1.3.patch')).Path
$artifactDir = Join-Path $PSScriptRoot 'artifacts'
$imagePath = Join-Path $artifactDir 'esp-sdr-iqs-spool-gdma-quad-psram-250k2s-0.1.3.bin'
$receiptPath = Join-Path $artifactDir 'build-receipt-0.1.3.json'
$fullPatchPath = Join-Path $artifactDir 's3-spool-gdma-rx-full-source-0.1.3.patch'
$buildTimestamp = '2026-12-05T00:30:00Z'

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

function Get-LinkSymbolAddress([string]$MapText, [string]$Name) {
    $match = [regex]::Match($MapText, "(?m)^\s*(0x[0-9A-Fa-f]+)\s+$([regex]::Escape($Name))\s*=")
    if (-not $match.Success) { throw "Link map does not define $Name" }
    return [Convert]::ToUInt64($match.Groups[1].Value.Substring(2), 16)
}

function Format-LinkAddress([uint64]$Address) { return ('0x{0:x8}' -f $Address) }

if ((& git -C $idf rev-parse HEAD).Trim() -ne 'b774170ff46c393eeb5e495ea37936038d3f4f4f') { throw 'Unexpected ESP-IDF revision' }
if ((& git -C $firmware rev-parse HEAD).Trim() -ne '3ab3b65bb62f2d9427ee33c2c3b627427e729294') { throw 'Unexpected ESP-SDR revision' }
if ((& git -C "$firmware/components/esp-dsp" rev-parse HEAD).Trim() -ne 'a53a0756833c045311ea1d79a2badf495cdfde4c') { throw 'Unexpected ESP-DSP revision' }
& git -C $firmware diff --check
if ($LASTEXITCODE -ne 0) { throw 'Pinned ESP-SDR source has whitespace errors' }
if (& git -C $firmware status --porcelain --untracked-files=normal | Where-Object { $_ -match '^\?\?' }) {
    throw 'Pinned ESP-SDR source contains an unrecorded file'
}

$basePatchSha = Get-NormalizedSha256 $basePatch
$profilePatchSha = Get-NormalizedSha256 $profilePatch
$integrationPatchSha = Get-NormalizedSha256 $integrationPatch
if ($basePatchSha -ne '506D108586E0DB8933941910CC96E340FFA9A39700CBE64842299C6EFDE750EE' -or
    $profilePatchSha -ne '8B9BDC75EBA348FB9CE154BE619D4EA218A24D2A49698D923CD386EE01007941' -or
    $integrationPatchSha -ne 'FEF94B2F1337C00C9E1A439B6B634B5163964874BF45985A28A6DB80FDA6699B') {
    throw 'Pinned source overlay hashes do not match this specimen revision'
}
foreach ($path in @($source, $build, $imagePath, $receiptPath, $fullPatchPath)) {
    if (Test-Path -LiteralPath $path) { throw "Refusing to reuse or overwrite: $path" }
}

Invoke-Git (Split-Path -Parent $source) @('clone', '--local', '--no-hardlinks', $firmware, $source) 'Cannot create isolated pinned ESP-SDR source clone'
Invoke-Git $source @('submodule', 'update', '--init', '--reference', "$firmware/components/esp-dsp", '--', 'components/esp-dsp') 'Cannot materialize pinned ESP-DSP submodule'
if ((& git -C $source rev-parse HEAD).Trim() -ne '3ab3b65bb62f2d9427ee33c2c3b627427e729294') { throw 'Isolated ESP-SDR revision mismatch' }
if ((& git -C "$source/components/esp-dsp" rev-parse HEAD).Trim() -ne 'a53a0756833c045311ea1d79a2badf495cdfde4c') { throw 'Isolated ESP-DSP revision mismatch' }

foreach ($patch in @($basePatch, $profilePatch, $integrationPatch)) {
    Invoke-Git $source @('apply', '--check', $patch) "Overlay does not apply: $patch"
    Invoke-Git $source @('apply', $patch) "Cannot apply overlay: $patch"
}
& git -C $source diff --check
if ($LASTEXITCODE -ne 0) { throw 'Variant source has whitespace errors' }
if ((Get-Content -LiteralPath (Join-Path $source 'main/CMakeLists.txt') -Raw) -notmatch 'S3_IQS_GDMA_SPOOL') {
    throw 'GDMA spool build gate is missing from the source overlay'
}
$ringSource = Get-Content -LiteralPath (Join-Path $source 'main/common/ring_capture.c') -Raw
if ($ringSource -notmatch '#define IQS_SPOOL_GDMA_QUEUE_BATCHES 1u' -or
    $ringSource -notmatch '#define IQS_SPOOL_INTERNAL_MIN_FREE \(32u \* 1024u\)') {
    throw 'GDMA queue or measured internal-heap admission policy does not match specimen 0.1.2'
}
$receiverSource = Get-Content -LiteralPath (Join-Path $source 'main/targets/esp32s3/receiver.c') -Raw
if ($receiverSource -notmatch 'char id_text\[33\], line\[256\];') {
    throw 'SPOOL PATH line buffer fix is missing from specimen 0.1.3'
}

$temporaryPatch = [System.IO.Path]::GetTempFileName()
try {
    Invoke-Git $source @('diff', '--binary', "--output=$temporaryPatch") 'Cannot capture complete source overlay'
    $fullPatchShaRaw = (Get-FileHash -Algorithm SHA256 -LiteralPath $temporaryPatch).Hash
    $fullPatchShaLf = Get-NormalizedSha256 $temporaryPatch
    New-Item -ItemType Directory -Path $artifactDir -Force | Out-Null
    Copy-Item -LiteralPath $temporaryPatch -Destination $fullPatchPath
} finally {
    if (Test-Path -LiteralPath $temporaryPatch -PathType Leaf) { Remove-Item -LiteralPath $temporaryPatch -Force }
}

$env:IDF_TOOLS_PATH = $tools
$env:IDF_COMPONENT_MANAGER = '0'
$env:ESP_SDR_BUILD_TIMESTAMP = $buildTimestamp
$env:ESP_ROM_ELF_DIR = Join-Path $tools 'tools/esp-rom-elfs/20241011'
$python = Join-Path $tools 'python_env/idf5.5_py3.12_env/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw 'Pinned ESP-IDF Python 3.12 is missing' }
$env:Path = (Split-Path -Parent $python) + ';' + $env:Path
. (Join-Path $idf 'export.ps1')
$defaults = "$source/sdkconfig.defaults.esp32s3;$repoRoot/specimens/s3-rabbit-hole/sdkconfig.psram.defaults"
& $python "$idf/tools/idf.py" -C $source -B $build `
    -D IDF_TARGET=esp32s3 -D "SDKCONFIG=$build/sdkconfig" `
    -D "SDKCONFIG_DEFAULTS=$defaults" -D ESP_SDR_STREAMING=OFF `
    -D RING_PROBE=OFF -D SAMPLE_RATE_PROBE=OFF -D FILTER_REGISTER_PROBE=OFF `
    -D S3_RF_PROBE=OFF -D S3_IQS_TELEMETRY=ON -D S3_IQS_SPOOL=ON -D S3_IQS_GDMA_SPOOL=ON build
if ($LASTEXITCODE -ne 0) { throw 'S3 receiver spool GDMA build failed; do not flash' }

$config = Get-Content -LiteralPath "$build/sdkconfig"
foreach ($required in @(
    'CONFIG_SPIRAM=y', 'CONFIG_SPIRAM_MODE_QUAD=y', 'CONFIG_SPIRAM_SPEED_40M=y',
    'CONFIG_SPIRAM_USE_CAPS_ALLOC=y', '# CONFIG_SPIRAM_ALLOW_BSS_SEG_EXTERNAL_MEMORY is not set',
    'CONFIG_ESPTOOLPY_FLASHSIZE_4MB=y', 'CONFIG_ESPTOOLPY_FLASHMODE_DIO=y',
    'CONFIG_ESPTOOLPY_FLASHFREQ_80M=y', 'CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ_240=y')) {
    if ($config -notcontains $required) { throw "Configuration mismatch: $required" }
}
$cache = Get-Content -LiteralPath "$build/CMakeCache.txt"
foreach ($required in @('S3_IQS_GDMA_SPOOL:BOOL=ON', 'S3_IQS_SPOOL:BOOL=ON', 'S3_IQS_TELEMETRY:BOOL=ON')) {
    if ($cache -notcontains $required) { throw "Build option mismatch: $required" }
}
$projectInfo = Get-Content -LiteralPath "$build/project_description.json" -Raw | ConvertFrom-Json
if ('esp_mm' -notin $projectInfo.all_component_info.main.priv_reqs) { throw 'main component omits private esp_mm dependency' }
$compileCommands = Get-Content -LiteralPath "$build/compile_commands.json" -Raw
if ($compileCommands -notmatch 'components/esp_mm/include') { throw 'GDMA source compile lacks esp_mm public include path' }

$mapPath = Join-Path $build 'esp_sdr.map'
if (-not (Test-Path -LiteralPath $mapPath)) { throw 'Link map is missing' }
$mapText = [System.IO.File]::ReadAllText($mapPath)
$iramEnd = Get-LinkSymbolAddress $mapText '_iram_end'
$dataEnd = Get-LinkSymbolAddress $mapText '_data_end'
$bssEnd = Get-LinkSymbolAddress $mapText '_bss_end'
$iramLimit = [uint64]0x403a0000
$dataLimit = [uint64]0x3fcb0000
if ($iramEnd -gt $iramLimit -or $dataEnd -gt $dataLimit -or $bssEnd -gt $dataLimit) {
    throw 'S3 RF-ring linker guard would be exceeded'
}

$objdump = Join-Path $tools 'tools/xtensa-esp-elf/esp-14.2.0_20260121/xtensa-esp-elf/bin/xtensa-esp32s3-elf-objdump.exe'
$elfPath = Join-Path $build 'esp_sdr.elf'
if (-not (Test-Path -LiteralPath $objdump)) { throw 'Pinned Xtensa objdump is missing' }
$symbols = & $objdump -t $elfPath
$serviceLine = $symbols | Where-Object { $_ -match '\biqs_spool_gdma_service$' }
if (-not $serviceLine -or $serviceLine -notmatch '\.iram0\.text') { throw 'GDMA live service is not linked into IRAM' }
$serviceAddress = [regex]::Match($serviceLine, '^\s*([0-9A-Fa-f]+)').Groups[1].Value
$serviceDisassembly = & $objdump -d --disassemble=iqs_spool_gdma_service $elfPath
if ($serviceDisassembly | Select-String -Pattern '\bcall(?:0|4|8|12|x0|x4|x8|x12)\b') {
    throw 'GDMA live service contains a direct call and needs an IRAM dependency audit'
}

Copy-Item -LiteralPath (Join-Path $build 'esp_sdr.bin') -Destination $imagePath
$image = Get-Item -LiteralPath $imagePath
$imageSha = (Get-FileHash -Algorithm SHA256 -LiteralPath $imagePath).Hash.ToUpperInvariant()
$sourceHashes = [ordered]@{}
foreach ($relative in @('main/CMakeLists.txt', 'main/common/ring_capture.c', 'main/common/ring_capture.h', 'main/targets/esp32s3/receiver.c')) {
    $sourceHashes[$relative] = (Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $source $relative)).Hash.ToUpperInvariant()
}
$symbolsCompact = @{}
foreach ($name in @('iqs_spool_gdma_service', 'iqs_flush', 'ring_capture_run', 's3_core1_main')) {
    $line = $symbols | Where-Object { $_ -match "\b$([regex]::Escape($name))$" } | Select-Object -First 1
    if ($line) {
        $parts = ($line -split '\s+') | Where-Object { $_ }
        $symbolsCompact[$name] = [ordered]@{ address = "0x$($parts[0].ToLowerInvariant())"; section = $parts[3] }
    }
}
$record = [ordered]@{
    schema = 's3-psram-spool-build/1'
    specimen = 's3-spool-gdma-rx-0.1.3'
    specimen_version = '0.1.3'
    capture_profile = '250k-2s'
    path_capability = 'RX_IQS_SPOOL_GDMA_V1'
    source_patch_sha256_lf = $fullPatchShaLf
    source_patch_sha256_raw = $fullPatchShaRaw
    base_spool_patch_sha256_lf = $basePatchSha
    profile_overlay_patch_sha256_lf = $profilePatchSha
    integration_patch_sha256_lf = $integrationPatchSha
    variant_source_files_sha256 = $sourceHashes
    upstream_commit = '3ab3b65bb62f2d9427ee33c2c3b627427e729294'
    esp_dsp_commit = 'a53a0756833c045311ea1d79a2badf495cdfde4c'
    idf_commit = 'b774170ff46c393eeb5e495ea37936038d3f4f4f'
    artifact = [System.IO.Path]::GetFileName($imagePath)
    app_offset = '0x10000'
    bytes = $image.Length
    sha256 = $imageSha
    sdkconfig_sha256 = (Get-FileHash -Algorithm SHA256 -LiteralPath "$build/sdkconfig").Hash.ToUpperInvariant()
    build_timestamp = $buildTimestamp
    target = 'esp32s3'
    flash_mode = 'DIO'
    flash_mhz = 80
    flash_bytes = 4194304
    psram_mode = 'quad'
    psram_mhz = 40
    cpu_mhz = 240
    spool_capacity_bytes = 1262400
    spool_guard_bytes_each = 32
    capture_duration_ms = 2000
    input_rate_hz = 16000000
    decimation = 64
    configured_output_complex_pairs_per_s = 250000
    expected_complex_pairs = 500000
    gdma_batch_bytes = 8416
    gdma_slot_stride_bytes = 8448
    gdma_queue_slots = 1
    gdma_internal_min_free_bytes = 32768
    gdma_descriptor_lengths = @(4064, 4064, 288)
    gdma_max_transfer_cycles = 160000
    gdma_max_live_service_cycles = 170000
    gdma_live_stop_timeout_cycles = 4096
    gdma_post_capture_stop_timeout_cycles = 2400000
    gdma_live_service_elf = [ordered]@{ symbol = 'iqs_spool_gdma_service'; address = "0x$($serviceAddress.ToLowerInvariant())"; section = '.iram0.text'; contains_direct_calls = $false }
    live_path_symbols = $symbolsCompact
    linker_layout = [ordered]@{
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
    physical_execution = 'NOT-RUN'
}
$record | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath $receiptPath -Encoding utf8
Write-Output ($record | ConvertTo-Json -Depth 12 -Compress)
