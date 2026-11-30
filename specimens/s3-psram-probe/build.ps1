param(
    [string]$IdfRoot = 'C:/Users/_/.codex/esp-idf-v5.5.5',
    [string]$IdfToolsRoot = 'C:/Users/_/.codex/idf-tools-v5.5.5',
    [string]$BuildDirectory = 'C:/cyd-diviner/s3-psram-quad-probe-build',
    [switch]$Performance,
    [switch]$CopyBenchmark
)
$ErrorActionPreference = 'Stop'
if ($Performance -and $CopyBenchmark) { throw 'Select only one PSRAM diagnostic profile' }
$revision = (& git -C $IdfRoot rev-parse HEAD).Trim()
if ($revision -ne 'b774170ff46c393eeb5e495ea37936038d3f4f4f') { throw "Unexpected IDF revision $revision" }
$env:IDF_TOOLS_PATH = $IdfToolsRoot
$env:IDF_COMPONENT_MANAGER = '0'
$python = Join-Path $IdfToolsRoot 'python_env/idf5.5_py3.12_env/Scripts/python.exe'
$env:Path = (Split-Path -Parent $python) + ';' + $env:Path
. (Join-Path $IdfRoot 'export.ps1')
& $python (Join-Path $IdfRoot 'tools/idf.py') -C $PSScriptRoot -B $BuildDirectory `
    -D IDF_TARGET=esp32s3 -D "SDKCONFIG=$BuildDirectory/sdkconfig" `
    -D "PSRAM_PERF=$(if ($Performance) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH=$(if ($CopyBenchmark) { 'ON' } else { 'OFF' })" build
if ($LASTEXITCODE -ne 0) { throw 'PSRAM probe build failed' }
$config = Get-Content -LiteralPath (Join-Path $BuildDirectory 'sdkconfig')
foreach ($line in @('CONFIG_SPIRAM_MODE_QUAD=y','CONFIG_SPIRAM_SPEED_40M=y',
    'CONFIG_SPIRAM_USE_CAPS_ALLOC=y','CONFIG_ESPTOOLPY_FLASHSIZE_4MB=y',
    '# CONFIG_SPIRAM_ALLOW_BSS_SEG_EXTERNAL_MEMORY is not set')) {
    if ($config -notcontains $line) { throw "Missing required config $line" }
}
$artifactDir = Join-Path $PSScriptRoot 'artifacts'
New-Item -ItemType Directory -Force -Path $artifactDir | Out-Null
$app = Join-Path $BuildDirectory 's3_psram_probe.bin'
$probeSource = if ($CopyBenchmark) { 'copy_benchmark.c' } elseif ($Performance) { 'performance.c' } else { 'probe.c' }
$artifactName = if ($CopyBenchmark) { 's3-psram-spool-copybench-0.7.0.bin' } elseif ($Performance) { 's3-psram-quad-perf-0.1.0.bin' } else { 's3-psram-quad-probe-0.1.0.bin' }
$receiptName = if ($CopyBenchmark) { 'copybench-build-receipt-0.7.0.json' } elseif ($Performance) { 'performance-build-receipt.json' } else { 'build-receipt.json' }
$sourceHashes = [ordered]@{
    'CMakeLists.txt' = (Get-FileHash -Algorithm SHA256 (Join-Path $PSScriptRoot 'CMakeLists.txt')).Hash
    'main/CMakeLists.txt' = (Get-FileHash -Algorithm SHA256 (Join-Path $PSScriptRoot 'main/CMakeLists.txt')).Hash
    'sdkconfig.defaults' = (Get-FileHash -Algorithm SHA256 (Join-Path $PSScriptRoot 'sdkconfig.defaults')).Hash
}
$sourceHashes["main/$probeSource"] = (Get-FileHash -Algorithm SHA256 (Join-Path $PSScriptRoot "main/$probeSource")).Hash
Copy-Item -LiteralPath $app -Destination (Join-Path $artifactDir $artifactName) -Force
$record = [ordered]@{
    schema = 's3-psram-probe-build/1'; idf_commit = $revision
    artifact = $artifactName; bytes = (Get-Item $app).Length
    sha256 = (Get-FileHash -Algorithm SHA256 $app).Hash
    sdkconfig_sha256 = (Get-FileHash -Algorithm SHA256 (Join-Path $BuildDirectory 'sdkconfig')).Hash
    target = 'esp32s3'; flash_size = '4MB'; app_offset = '0x10000'
    psram_mode = 'quad'; psram_clock_mhz = 40; radio_initialization = 'absent'
    source_files_sha256 = $sourceHashes
}
$record | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $artifactDir $receiptName) -Encoding utf8
Write-Output ($record | ConvertTo-Json -Compress)
