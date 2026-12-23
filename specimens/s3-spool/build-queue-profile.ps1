param(
    [Parameter(Mandatory = $true)]
    [ValidateSet(16384, 32768)]
    [int]$TxQueueBytes,
    [ValidateSet('internal', 'hybrid')]
    [string]$MemoryLayout = 'internal',
    [ValidateSet('r5', 'r6', 'r7', 'r8', 'r9', 'r10')]
    [string]$Revision = 'r5',
    [switch]$TimingTelemetry,
    [switch]$EpochTelemetry,
    [switch]$TargetClockBracket,
    [string]$BuildTimestamp = '2026-11-30T16:52:00Z',
    [string]$FirmwareRoot = 'C:/cyd-diviner/s3-spool-firmware-queue',
    [string]$IdfRoot = 'C:/Users/_/.codex/esp-idf-v5.5.5',
    [string]$IdfToolsRoot = 'C:/Users/_/.codex/idf-tools-v5.5.5',
    [string]$BuildRoot = 'C:/cyd-diviner/s3-psram-queue-build',
    [string]$ArtifactOutputDirectory = ''
)
$ErrorActionPreference = 'Stop'
if ($MemoryLayout -eq 'hybrid' -and ($TxQueueBytes -ne 32768 -or $Revision -notin @('r6', 'r7', 'r8', 'r9', 'r10'))) {
    throw 'The hybrid memory layout requires a 32768-byte r6, r7, r8, r9 or r10 candidate'
}
if ($MemoryLayout -eq 'internal' -and $Revision -ne 'r5') {
    throw 'The internal layout is the immutable r5 comparison profile'
}
if ($TimingTelemetry -and ($MemoryLayout -ne 'hybrid' -or $Revision -notin @('r7', 'r8', 'r9', 'r10'))) {
    throw 'Timing telemetry is only available in a 32768-byte hybrid r7, r8, r9 or r10 profile'
}
if ($Revision -in @('r7', 'r8', 'r9', 'r10') -and -not $TimingTelemetry) {
    throw 'The r7, r8, r9 and r10 profiles require -TimingTelemetry'
}
if (($Revision -in @('r9', 'r10')) -ne [bool]$EpochTelemetry) {
    throw 'The r9 and r10 profiles require -EpochTelemetry'
}
if (($Revision -eq 'r10') -ne [bool]$TargetClockBracket) {
    throw 'Only the r10 profile requires -TargetClockBracket'
}
$firmware = (Resolve-Path -LiteralPath $FirmwareRoot).Path
if ((& git -C $IdfRoot rev-parse HEAD).Trim() -ne 'b774170ff46c393eeb5e495ea37936038d3f4f4f') { throw 'Unexpected IDF revision' }
if ((& git -C $firmware rev-parse HEAD).Trim() -ne '3ab3b65bb62f2d9427ee33c2c3b627427e729294') { throw 'Unexpected ESP-SDR revision' }
if ((& git -C "$firmware/components/esp-dsp" rev-parse HEAD).Trim() -ne 'a53a0756833c045311ea1d79a2badf495cdfde4c') { throw 'Unexpected ESP-DSP revision' }
& git -C $firmware diff --check
if ($LASTEXITCODE -ne 0) { throw 'Firmware source has whitespace errors' }
$untracked = (& git -C $firmware status --porcelain --untracked-files=normal | Where-Object { $_ -match '^\?\?' })
if ($untracked) { throw "Unrecorded firmware source file: $untracked" }
$patchName = if ($Revision -eq 'r10') {
    'safe-rx-quad-psram-spool-txq-timing-r10.patch'
} elseif ($Revision -eq 'r9') {
    'safe-rx-quad-psram-spool-txq-timing-r9.patch'
} elseif ($Revision -eq 'r8') {
    'safe-rx-quad-psram-spool-txq-timing-r8.patch'
} elseif ($Revision -eq 'r7') {
    'safe-rx-quad-psram-spool-txq-timing-r7.patch'
} elseif ($MemoryLayout -eq 'hybrid') {
    'safe-rx-quad-psram-spool-txq-hybrid-r6.patch'
} else {
    'safe-rx-quad-psram-spool-txq-sweep.patch'
}
$patch = Join-Path $PSScriptRoot "../s3-rabbit-hole/patches/$patchName"
$patch = (Resolve-Path -LiteralPath $patch).Path
$temporary = [System.IO.Path]::GetTempFileName()
try {
    & git -C $firmware diff --binary "--output=$temporary"
    if ($LASTEXITCODE -ne 0) { throw 'Cannot inspect source diff' }
    $utf8 = [System.Text.UTF8Encoding]::new($false)
    $actualBytes = $utf8.GetBytes(([System.IO.File]::ReadAllText($temporary)).Replace("`r`n", "`n"))
    $patchBytes = $utf8.GetBytes(([System.IO.File]::ReadAllText($patch)).Replace("`r`n", "`n"))
    $actual = [Convert]::ToHexString([System.Security.Cryptography.SHA256]::HashData($actualBytes))
    $expected = [Convert]::ToHexString([System.Security.Cryptography.SHA256]::HashData($patchBytes))
    if ($actual -ne $expected) { throw "Queue-sweep source patch mismatch $actual / $expected" }
} finally { Remove-Item -LiteralPath $temporary -Force }

$env:IDF_TOOLS_PATH = $IdfToolsRoot
$env:IDF_COMPONENT_MANAGER = '0'
$env:ESP_SDR_BUILD_TIMESTAMP = $BuildTimestamp
$python = Join-Path $IdfToolsRoot 'python_env/idf5.5_py3.12_env/Scripts/python.exe'
$env:Path = (Split-Path -Parent $python) + ';' + $env:Path
. (Join-Path $IdfRoot 'export.ps1')
$build = Join-Path $BuildRoot "txq-$TxQueueBytes-$MemoryLayout-$Revision"
$hybrid = if ($MemoryLayout -eq 'hybrid') { 'ON' } else { 'OFF' }
$timing = if ($TimingTelemetry) { 'ON' } else { 'OFF' }
$epoch = if ($EpochTelemetry) { 'ON' } else { 'OFF' }
$targetClock = if ($TargetClockBracket) { 'ON' } else { 'OFF' }
$defaults = "$firmware/sdkconfig.defaults.esp32s3;$PSScriptRoot/../s3-rabbit-hole/sdkconfig.psram.defaults"
& $python "$IdfRoot/tools/idf.py" -C $firmware -B $build `
    -D IDF_TARGET=esp32s3 -D "SDKCONFIG=$build/sdkconfig" `
    -D "SDKCONFIG_DEFAULTS=$defaults" -D ESP_SDR_STREAMING=OFF `
    -D RING_PROBE=OFF -D SAMPLE_RATE_PROBE=OFF -D FILTER_REGISTER_PROBE=OFF `
    -D S3_RF_PROBE=OFF -D S3_IQS_TELEMETRY=ON -D S3_IQS_SPOOL=ON `
    -D "S3_IQS_TXQ_BYTES:STRING=$TxQueueBytes" -D "S3_IQS_TXQ_HYBRID:BOOL=$hybrid" `
    -D "S3_IQS_TXQ_TIMING:BOOL=$timing" -D "S3_IQS_EPOCH_TELEMETRY:BOOL=$epoch" `
    -D "S3_TARGET_CLOCK_BRACKET:BOOL=$targetClock" build
if ($LASTEXITCODE -ne 0) { throw 'Queue profile build failed; do not flash' }
$cache = Get-Content -LiteralPath "$build/CMakeCache.txt"
if ($cache -notcontains "S3_IQS_TXQ_BYTES:STRING=$TxQueueBytes") { throw 'CMake did not retain the requested TX queue capacity' }
if ($cache -notcontains "S3_IQS_TXQ_HYBRID:BOOL=$hybrid") { throw 'CMake did not retain the requested queue memory layout' }
if ($cache -notcontains "S3_IQS_TXQ_TIMING:BOOL=$timing") { throw 'CMake did not retain the requested timing telemetry mode' }
if ($cache -notcontains "S3_IQS_EPOCH_TELEMETRY:BOOL=$epoch") { throw 'CMake did not retain the requested epoch telemetry mode' }
if ($cache -notcontains "S3_TARGET_CLOCK_BRACKET:BOOL=$targetClock") { throw 'CMake did not retain the requested target clock bracket mode' }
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
$variant = if ($MemoryLayout -eq 'hybrid') { "txq$TxQueueBytes-hybrid-$Revision" } else { "txq$TxQueueBytes-$Revision" }
$artifactName = "esp-sdr-iqs-spool-quad-psram-$variant-0.1.0.bin"
$artifactDirectory = if ([string]::IsNullOrWhiteSpace($ArtifactOutputDirectory)) {
    Join-Path $PSScriptRoot 'artifacts'
} else {
    [System.IO.Path]::GetFullPath($ArtifactOutputDirectory)
}
$artifact = Join-Path $artifactDirectory $artifactName
$receipt = Join-Path $artifactDirectory "psram-spool-build-receipt-$variant.json"
if ((Test-Path -LiteralPath $artifact) -or (Test-Path -LiteralPath $receipt)) {
    throw 'Refusing to overwrite a prior queue-profile artifact or receipt'
}
$builtAtUtc = (Get-Item -LiteralPath "$build/esp_sdr.bin").LastWriteTimeUtc.ToString('yyyy-MM-ddTHH:mm:ss.fffffffZ')
New-Item -ItemType Directory -Path (Split-Path -Parent $artifact) -Force | Out-Null
Copy-Item -LiteralPath "$build/esp_sdr.bin" -Destination $artifact
$segmentCount = [int]($TxQueueBytes / [Math]::Min($TxQueueBytes, 16384))
$segmentMemory = if ($MemoryLayout -eq 'hybrid') { @('internal', 'psram') } else { @('internal') * $segmentCount }
$schema = if ($TargetClockBracket) { 's3-psram-spool-build/5' } elseif ($EpochTelemetry) { 's3-psram-spool-build/4' } elseif ($TimingTelemetry) { 's3-psram-spool-build/3' } elseif ($MemoryLayout -eq 'hybrid') { 's3-psram-spool-build/2' } else { 's3-psram-spool-build/1' }
$record = [ordered]@{
    schema = $schema
    source_patch_sha256_lf = $expected
    upstream_commit = '3ab3b65bb62f2d9427ee33c2c3b627427e729294'
    esp_dsp_commit = 'a53a0756833c045311ea1d79a2badf495cdfde4c'
    idf_commit = 'b774170ff46c393eeb5e495ea37936038d3f4f4f'
    artifact = $artifactName
    bytes = (Get-Item $artifact).Length
    sha256 = (Get-FileHash -Algorithm SHA256 $artifact).Hash
    sdkconfig_sha256 = (Get-FileHash -Algorithm SHA256 "$build/sdkconfig").Hash
    build_timestamp = $env:ESP_SDR_BUILD_TIMESTAMP
    psram_mode = 'quad'
    psram_mhz = 40
    txq_capacity_bytes = $TxQueueBytes
    txq_segment_bytes = [Math]::Min($TxQueueBytes, 16384)
    txq_segment_count = $segmentCount
    txq_segment_memory = $segmentMemory
    txq_timing_telemetry = [bool]$TimingTelemetry
    txq_internal_admission = [ordered]@{
        pre_rx_min_free_bytes = 40960
        pre_rx_min_largest_block_bytes = 8192
        after_wifi_min_free_bytes = 20480
        after_wifi_min_largest_block_bytes = 4096
    }
    queue_admission_schema = 's3-iqs-queue-admission/1'
    spool_capacity_bytes = 1262400
    spool_guard_bytes_each = 32
    telemetry_reserve_bytes = $(if ($EpochTelemetry) { 14636 } else { 14536 })
    static_layout_guards = 'linker-enforced; unchanged'
    linker_layout = $linkerLayout
    physical_execution = 'NOT-RUN'
}
if ($EpochTelemetry) {
    $record.Remove('build_timestamp')
    $record.source_profile_timestamp = $env:ESP_SDR_BUILD_TIMESTAMP
    $record.built_at_utc = $builtAtUtc
    $record.linker_layout['map_sha256'] = (Get-FileHash -Algorithm SHA256 -LiteralPath $mapPath).Hash
    $record.iqs_epoch_telemetry = $true
}
if ($TargetClockBracket) {
    $record.target_clock_bracket = $true
}
$record | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $receipt -Encoding utf8
Write-Output ($record | ConvertTo-Json -Depth 6 -Compress)
