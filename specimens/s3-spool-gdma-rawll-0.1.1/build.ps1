param(
    [string]$IdfRoot = 'C:/Users/_/.codex/esp-idf-v5.5.5',
    [string]$IdfToolsRoot = 'C:/Users/_/.codex/idf-tools-v5.5.5',
    [string]$BuildDirectory = 'C:/cyd-diviner/s3-spool-gdma-rawll-0.1.1-build'
)
$ErrorActionPreference = 'Stop'
$project = (Resolve-Path -LiteralPath $PSScriptRoot).Path
$artifactDirectory = Join-Path $project 'artifacts'
$image = Join-Path $artifactDirectory 's3-spool-gdma-rawll-0.1.1.bin'
$receipt = Join-Path $artifactDirectory 'build-receipt-0.1.1.json'
if (Test-Path -LiteralPath $image) { throw "Refusing to overwrite firmware artifact: $image" }
if (Test-Path -LiteralPath $receipt) { throw "Refusing to overwrite build receipt: $receipt" }
$expectedIdfCommit = 'b774170ff46c393eeb5e495ea37936038d3f4f4f'
$actualIdfCommit = (& git -C $IdfRoot rev-parse HEAD).Trim()
if ($LASTEXITCODE -ne 0 -or $actualIdfCommit -ne $expectedIdfCommit) {
    throw "Unexpected ESP-IDF revision: $actualIdfCommit"
}

$env:IDF_TOOLS_PATH = $IdfToolsRoot
$env:IDF_COMPONENT_MANAGER = '0'
$env:SOURCE_DATE_EPOCH = '1796428800'
$python = Join-Path $IdfToolsRoot 'python_env/idf5.5_py3.12_env/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw "Pinned IDF Python is missing: $python" }
$env:Path = (Split-Path -Parent $python) + ';' + $env:Path
. (Join-Path $IdfRoot 'export.ps1')

& $python (Join-Path $IdfRoot 'tools/idf.py') -C $project -B $BuildDirectory `
    -D IDF_TARGET=esp32s3 -D "SDKCONFIG=$BuildDirectory/sdkconfig" `
    -D "SDKCONFIG_DEFAULTS=$project/sdkconfig.defaults" build
if ($LASTEXITCODE -ne 0) { throw 'GDMA raw-LL candidate build failed' }

$config = Get-Content -LiteralPath (Join-Path $BuildDirectory 'sdkconfig')
foreach ($required in @(
    'CONFIG_IDF_TARGET="esp32s3"',
    'CONFIG_ESPTOOLPY_FLASHSIZE_4MB=y',
    'CONFIG_ESPTOOLPY_FLASHMODE_DIO=y',
    'CONFIG_ESPTOOLPY_FLASHFREQ_80M=y',
    'CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG=y',
    'CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ_240=y',
    'CONFIG_SPIRAM_MODE_QUAD=y',
    'CONFIG_SPIRAM_SPEED_40M=y',
    'CONFIG_SPIRAM_USE_CAPS_ALLOC=y',
    '# CONFIG_SPIRAM_ALLOW_BSS_SEG_EXTERNAL_MEMORY is not set'
)) {
    if ($config -notcontains $required) { throw "Configuration mismatch: $required" }
}

New-Item -ItemType Directory -Path $artifactDirectory -Force | Out-Null
$builtImage = Join-Path $BuildDirectory 's3_spool_gdma_rawll.bin'
if (-not (Test-Path -LiteralPath $builtImage)) { throw "App image is missing: $builtImage" }
Copy-Item -LiteralPath $builtImage -Destination $image

& $python (Join-Path $project 'make_build_receipt.py') `
    --repo-root (Resolve-Path -LiteralPath (Join-Path $project '../..')).Path `
    --project-root $project --build-dir $BuildDirectory --sdkconfig (Join-Path $BuildDirectory 'sdkconfig') `
    --idf-root $IdfRoot --image $image --output $receipt
if ($LASTEXITCODE -ne 0) { throw 'Build receipt generation failed' }
