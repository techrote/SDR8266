param(
    [Parameter(Mandatory=$true)][string]$FirmwareRoot,
    [Parameter(Mandatory=$true)][string]$IdfRoot,
    [Parameter(Mandatory=$true)][string]$IdfToolsRoot,
    [Parameter(Mandatory=$true)][string]$BuildDirectory,
    [string]$ArtifactPath,
    [string]$ReceiptPath,
    [switch]$EnableIqsTelemetry
)
$ErrorActionPreference = 'Stop'
$firmware = (Resolve-Path -LiteralPath $FirmwareRoot).Path
$idfRoot = (Resolve-Path -LiteralPath $IdfRoot).Path
$idfToolsRoot = (Resolve-Path -LiteralPath $IdfToolsRoot).Path
$upstream = (& git -C $firmware rev-parse HEAD).Trim()
$espDsp = (& git -C (Join-Path $firmware 'components/esp-dsp') rev-parse HEAD).Trim()
$idf = (& git -C $idfRoot rev-parse HEAD).Trim()
if ($upstream -ne '3ab3b65bb62f2d9427ee33c2c3b627427e729294') {
    throw "Unexpected ESP-SDR source revision: $upstream"
}
if ($espDsp -ne 'a53a0756833c045311ea1d79a2badf495cdfde4c') {
    throw "Unexpected esp-dsp submodule revision: $espDsp"
}
if ($idf -ne 'b774170ff46c393eeb5e495ea37936038d3f4f4f') {
    throw "This specimen build uses the installed ESP-IDF 5.5.5 commit; found $idf"
}
$patch = Join-Path $PSScriptRoot 'patches/safe-rx-adaptation.patch'
if (-not (Test-Path -LiteralPath $patch)) { throw "Adaptation patch missing: $patch" }
& git -C $firmware diff --check
if ($LASTEXITCODE -ne 0) { throw 'Patched firmware has whitespace errors.' }
$untracked = (& git -C $firmware status --porcelain --untracked-files=normal | Where-Object { $_ -match '^\?\?' })
if ($untracked) { throw "Unexpected untracked file in FirmwareRoot: $untracked" }
$actualPatch = [System.IO.Path]::GetTempFileName()
try {
    & git -C $firmware diff --binary "--output=$actualPatch"
    if ($LASTEXITCODE -ne 0) { throw 'Could not inspect the applied source patch.' }
    $expectedPatchHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $patch).Hash
    $actualPatchHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $actualPatch).Hash
    if ($actualPatchHash -ne $expectedPatchHash) {
        throw "Firmware source diff does not match the recorded patch ($actualPatchHash)."
    }
} finally {
    Remove-Item -LiteralPath $actualPatch -Force -ErrorAction SilentlyContinue
}
if (-not $ArtifactPath) {
    if ($EnableIqsTelemetry) { $ArtifactPath = Join-Path $PSScriptRoot 'artifacts/esp-sdr-s3-iqs-telemetry-v2-0.1.0.bin' }
    else { $ArtifactPath = Join-Path $PSScriptRoot 'artifacts/esp-sdr-s3-safe-rx-0.1.0.bin' }
}
if (-not $ReceiptPath) {
    if ($EnableIqsTelemetry) { $ReceiptPath = Join-Path $PSScriptRoot 'artifacts/iqs-telemetry-v2-build-receipt.json' }
    else { $ReceiptPath = Join-Path $PSScriptRoot 'artifacts/build-receipt.json' }
}
$artifactDirectory = Split-Path -Parent $ArtifactPath
$receiptDirectory = Split-Path -Parent $ReceiptPath
New-Item -ItemType Directory -Force -Path $artifactDirectory,$receiptDirectory | Out-Null
$pythonDirectory = Join-Path $idfToolsRoot 'python_env/idf5.5_py3.12_env/Scripts'
$pythonExe = Join-Path $pythonDirectory 'python.exe'
if (-not (Test-Path -LiteralPath $pythonExe)) { throw "ESP-IDF Python missing: $pythonExe" }
New-Item -ItemType Directory -Force -Path $BuildDirectory | Out-Null
$env:IDF_TOOLS_PATH = $idfToolsRoot
$env:IDF_COMPONENT_MANAGER = '0'
$telemetryOption = if ($EnableIqsTelemetry) { 'ON' } else { 'OFF' }
$env:Path = $pythonDirectory + ';' + $env:Path
. (Join-Path $idfRoot 'export.ps1')
$idfPy = Join-Path $idfRoot 'tools/idf.py'
$idfArgs = @(
    '-C', $firmware,
    '-B', $BuildDirectory,
    '-D', 'IDF_TARGET=esp32s3',
    '-D', "SDKCONFIG=$(Join-Path $BuildDirectory 'sdkconfig')",
    '-D', "SDKCONFIG_DEFAULTS=$(Join-Path $firmware 'sdkconfig.defaults.esp32s3')",
    '-D', 'ESP_SDR_STREAMING=OFF',
    '-D', 'RING_PROBE=OFF',
    '-D', 'SAMPLE_RATE_PROBE=OFF',
    '-D', 'FILTER_REGISTER_PROBE=OFF',
    '-D', 'S3_RF_PROBE=OFF',
    '-D', "S3_IQS_TELEMETRY=$telemetryOption",
    'reconfigure'
)
& $pythonExe $idfPy @idfArgs
if ($LASTEXITCODE -ne 0) { throw 'Safe RX adaptation reconfigure failed.' }
$sdkconfig = Get-Content -LiteralPath (Join-Path $BuildDirectory 'sdkconfig')
foreach ($required in @(
    'CONFIG_ESPTOOLPY_FLASHSIZE_4MB=y',
    'CONFIG_ESPTOOLPY_FLASHMODE_DIO=y',
    'CONFIG_ESPTOOLPY_FLASHFREQ_80M=y',
    'CONFIG_PARTITION_TABLE_OFFSET=0x8000'
)) {
    if ($sdkconfig -notcontains $required) { throw "Build configuration mismatch: $required" }
}
$idfArgs[-1] = 'build'
& $pythonExe $idfPy @idfArgs
if ($LASTEXITCODE -ne 0) { throw 'Safe RX adaptation build failed.' }
$app = Join-Path $BuildDirectory 'esp_sdr.bin'
if (-not (Test-Path -LiteralPath $app)) { throw "Expected app image missing: $app" }
Copy-Item -LiteralPath $app -Destination $ArtifactPath -Force
$enabledFeatures = @()
if ($EnableIqsTelemetry) { $enabledFeatures += 'S3_IQS_TELEMETRY' }
$record = [ordered]@{
    schema = 's3-rabbit-hole-build/1'
    upstream_commit = $upstream
    source_patch_sha256 = $expectedPatchHash
    esp_dsp_commit = $espDsp
    esp_idf_commit = $idf
    esp_idf_version = '5.5.5 (local compatibility build; upstream profile pins 25fe69f946311abdaf9ad56591f25fedbc20ac98)'
    target = 'esp32s3'
    flash_size = '4MB'
    flash_mode = 'DIO'
    flash_frequency = '80MHz'
    application_offset = '0x10000'
    probes_enabled = $enabledFeatures
    features = $enabledFeatures
    telemetry_profile = $(if ($EnableIqsTelemetry) {
        [ordered]@{ protocol_version = 2; capture_ms = 4500; expected_sample_rate_complex_hz = 125000; max_records = 1200; record_bytes = 12; buffer_bytes = 14536 }
    } else { $null })
    diagnostic_command = $(if ($EnableIqsTelemetry) { 'RX IQSTEL' } else { $null })
    artifact = [System.IO.Path]::GetFileName($ArtifactPath)
    bytes = (Get-Item -LiteralPath $ArtifactPath).Length
    sha256 = (Get-FileHash -Algorithm SHA256 -LiteralPath $ArtifactPath).Hash
}
$record | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $ReceiptPath -Encoding utf8
Write-Output "Built $ArtifactPath ($($record.bytes) bytes, SHA-256 $($record.sha256)). No serial port was opened and no device was flashed."
