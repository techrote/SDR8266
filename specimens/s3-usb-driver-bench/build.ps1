param(
    [string]$IdfRoot = 'C:/Users/_/.codex/esp-idf-v5.5.5',
    [string]$IdfToolsRoot = 'C:/Users/_/.codex/idf-tools-v5.5.5',
    [switch]$FullClean
)
$ErrorActionPreference = 'Stop'
$specimen = $PSScriptRoot
$build = Join-Path $specimen 'build'
$artifactDir = Join-Path $specimen 'artifacts'
$repo = (Resolve-Path (Join-Path $specimen '..\..')).Path
$idfCommitExpected = 'b774170ff46c393eeb5e495ea37936038d3f4f4f'

foreach ($p in @($IdfRoot, (Join-Path $IdfRoot 'export.ps1'), $IdfToolsRoot)) {
    if (-not (Test-Path -LiteralPath $p)) { throw "Pinned ESP-IDF input is missing: $p" }
}
$idfCommit = (& git -C $IdfRoot rev-parse HEAD).Trim()
if ($LASTEXITCODE -ne 0 -or $idfCommit -ne $idfCommitExpected) {
    throw "Expected ESP-IDF $idfCommitExpected, found $idfCommit"
}

$env:IDF_TOOLS_PATH = $IdfToolsRoot
$env:IDF_COMPONENT_MANAGER = '0'
$python = Join-Path $IdfToolsRoot 'python_env/idf5.5_py3.12_env/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw 'Pinned ESP-IDF Python environment is missing' }
$env:Path = (Split-Path -Parent $python) + ';' + $env:Path
. (Join-Path $IdfRoot 'export.ps1')

if ($FullClean) {
    & $python (Join-Path $IdfRoot 'tools/idf.py') -C $specimen -B $build fullclean
    if ($LASTEXITCODE -ne 0) { throw 'Isolated specimen build-directory cleanup failed' }
}

& $python (Join-Path $IdfRoot 'tools/idf.py') -C $specimen -B $build `
    -D IDF_TARGET=esp32s3 -D "SDKCONFIG=$build/sdkconfig" `
    -D "SDKCONFIG_DEFAULTS=$specimen/sdkconfig.defaults" build
if ($LASTEXITCODE -ne 0) { throw 'Isolated S3 USB driver benchmark build failed' }

New-Item -ItemType Directory -Path $artifactDir -Force | Out-Null
$image = Join-Path $build 's3_usb_driver_txbench.bin'
if (-not (Test-Path -LiteralPath $image -PathType Leaf)) { throw 'Expected app image is missing' }
$configLines = Get-Content -LiteralPath (Join-Path $build 'sdkconfig')
foreach ($required in @('CONFIG_ESP_CONSOLE_NONE=y','CONFIG_ESPTOOLPY_FLASHSIZE_4MB=y',
    'CONFIG_ESPTOOLPY_FLASHMODE_DIO=y','CONFIG_ESPTOOLPY_FLASHFREQ_80M=y')) {
    if ($configLines -notcontains $required) { throw "Target configuration mismatch: $required" }
}
Copy-Item -LiteralPath $image -Destination (Join-Path $artifactDir 's3-usb-driver-txbench-0.1.0.bin') -Force
$imageOut = Join-Path $artifactDir 's3-usb-driver-txbench-0.1.0.bin'
$config = Join-Path $build 'sdkconfig'
$sourceFiles = @(
    'CMakeLists.txt',
    'main/CMakeLists.txt',
    'main/main.c',
    'sdkconfig.defaults',
    'build.ps1',
    'host/protocol.py',
    'host/run.py',
    'tests/test_protocol.py'
)
$sourceHashes = [ordered]@{}
foreach ($relative in $sourceFiles) {
    $path = Join-Path $specimen $relative
    $sourceHashes[$relative.Replace([char]92, '/')] = (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToUpperInvariant()
}
$driverSource = Join-Path $IdfRoot 'components/esp_driver_usb_serial_jtag/src/usb_serial_jtag.c'
$driverHeader = Join-Path $IdfRoot 'components/esp_driver_usb_serial_jtag/include/driver/usb_serial_jtag.h'
$spoolReceipt = Join-Path $repo 'specimens/s3-spool/artifacts/psram-spool-build-receipt-250k2s.json'
$spoolPatch = Join-Path $repo 'specimens/s3-spool/artifacts/s3-spool-250k2s-full-source.patch'
$spoolImage = Join-Path $repo 'specimens/s3-spool/artifacts/esp-sdr-iqs-spool-quad-psram-250k2s-0.1.0.bin'
$gcc = (Get-Command xtensa-esp32s3-elf-gcc.exe -ErrorAction Stop).Source
$idfToolsPython = Join-Path $IdfToolsRoot 'python_env/idf5.5_py3.12_env/Scripts/python.exe'
$receipt = [ordered]@{
    schema = 's3-usb-jtag-txbench-build/1'
    specimen = 's3-usb-driver-bench'
    firmware_version = '0.1.0'
    target = 'esp32s3'
    source_files_sha256 = $sourceHashes
    sdkconfig_sha256 = (Get-FileHash -LiteralPath $config -Algorithm SHA256).Hash.ToUpperInvariant()
    idf_commit = $idfCommit
    idf_version = '5.5.5'
    usb_serial_jtag_driver_source_sha256 = (Get-FileHash -LiteralPath $driverSource -Algorithm SHA256).Hash.ToUpperInvariant()
    usb_serial_jtag_public_header_sha256 = (Get-FileHash -LiteralPath $driverHeader -Algorithm SHA256).Hash.ToUpperInvariant()
    build_python_version = (& $idfToolsPython --version 2>&1 | Out-String).Trim()
    xtensa_compiler_version = ((& $gcc --version 2>&1 | Select-Object -First 1).ToString().Trim())
    reference_spool_build_receipt_sha256 = (Get-FileHash -LiteralPath $spoolReceipt -Algorithm SHA256).Hash.ToUpperInvariant()
    reference_spool_source_patch_sha256 = (Get-FileHash -LiteralPath $spoolPatch -Algorithm SHA256).Hash.ToUpperInvariant()
    reference_spool_firmware_sha256 = (Get-FileHash -LiteralPath $spoolImage -Algorithm SHA256).Hash.ToUpperInvariant()
    app_image = $imageOut.Substring($repo.Length + 1).Replace([char]92, '/')
    app_bytes = (Get-Item -LiteralPath $imageOut).Length
    app_sha256 = (Get-FileHash -LiteralPath $imageOut -Algorithm SHA256).Hash.ToUpperInvariant()
    physical_execution = 'NOT-RUN'
    flash_or_reset = $false
    rf_activity = 'none; app does not initialize Wi-Fi, PHY, receive, or transmit'
}
$receipt | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $artifactDir 'build-receipt.json') -Encoding UTF8
Write-Output "Built app: $imageOut"
Write-Output "Image SHA-256: $($receipt.app_sha256)"
