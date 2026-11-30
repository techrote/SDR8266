param(
    [string]$FirmwareRoot = 'C:/cyd-diviner/s3-spool-firmware',
    [string]$IdfRoot = 'C:/Users/_/.codex/esp-idf-v5.5.5',
    [string]$IdfToolsRoot = 'C:/Users/_/.codex/idf-tools-v5.5.5',
    [string]$BuildDirectory = 'C:/cyd-diviner/s3-psram-spool-build'
)
$ErrorActionPreference = 'Stop'
$firmware = (Resolve-Path -LiteralPath $FirmwareRoot).Path
if ((& git -C $IdfRoot rev-parse HEAD).Trim() -ne 'b774170ff46c393eeb5e495ea37936038d3f4f4f') { throw 'Unexpected IDF revision' }
if ((& git -C $firmware rev-parse HEAD).Trim() -ne '3ab3b65bb62f2d9427ee33c2c3b627427e729294') { throw 'Unexpected ESP-SDR revision' }
if ((& git -C "$firmware/components/esp-dsp" rev-parse HEAD).Trim() -ne 'a53a0756833c045311ea1d79a2badf495cdfde4c') { throw 'Unexpected ESP-DSP revision' }
& git -C $firmware diff --check
if ($LASTEXITCODE -ne 0) { throw 'Firmware source has whitespace errors' }
$untracked = (& git -C $firmware status --porcelain --untracked-files=normal | Where-Object { $_ -match '^\?\?' })
if ($untracked) { throw "Unrecorded firmware source file: $untracked" }
$patch = Join-Path $PSScriptRoot '../s3-rabbit-hole/patches/safe-rx-quad-psram-spool-adaptation.patch'
$patch = (Resolve-Path -LiteralPath $patch).Path
$temporary = [System.IO.Path]::GetTempFileName()
try {
    & git -C $firmware diff --binary "--output=$temporary"
    if ($LASTEXITCODE -ne 0) { throw 'Cannot inspect source diff' }
    $actual = (Get-FileHash -Algorithm SHA256 $temporary).Hash
    $normalized = [System.IO.File]::ReadAllText($patch).Replace("`r`n", "`n")
    [System.IO.File]::WriteAllText($temporary, $normalized, [System.Text.UTF8Encoding]::new($false))
    $expected = (Get-FileHash -Algorithm SHA256 $temporary).Hash
    if ($actual -ne $expected) { throw "Candidate source patch mismatch $actual / $expected" }
} finally { Remove-Item -LiteralPath $temporary -Force }
$env:IDF_TOOLS_PATH = $IdfToolsRoot
$env:IDF_COMPONENT_MANAGER = '0'
$env:ESP_SDR_BUILD_TIMESTAMP = '2026-11-30T13:19:01Z'
$python = Join-Path $IdfToolsRoot 'python_env/idf5.5_py3.12_env/Scripts/python.exe'
$env:Path = (Split-Path -Parent $python) + ';' + $env:Path
. (Join-Path $IdfRoot 'export.ps1')
$defaults = "$firmware/sdkconfig.defaults.esp32s3;$PSScriptRoot/../s3-rabbit-hole/sdkconfig.psram.defaults"
& $python "$IdfRoot/tools/idf.py" -C $firmware -B $BuildDirectory `
    -D IDF_TARGET=esp32s3 -D "SDKCONFIG=$BuildDirectory/sdkconfig" `
    -D "SDKCONFIG_DEFAULTS=$defaults" -D ESP_SDR_STREAMING=OFF `
    -D RING_PROBE=OFF -D SAMPLE_RATE_PROBE=OFF -D FILTER_REGISTER_PROBE=OFF `
    -D S3_RF_PROBE=OFF -D S3_IQS_TELEMETRY=ON -D S3_IQS_SPOOL=ON build
if ($LASTEXITCODE -ne 0) { throw 'Quad PSRAM spool build failed; do not flash' }
$config = Get-Content -LiteralPath "$BuildDirectory/sdkconfig"
foreach ($required in @('CONFIG_SPIRAM_MODE_QUAD=y','CONFIG_SPIRAM_SPEED_40M=y',
    'CONFIG_SPIRAM_USE_CAPS_ALLOC=y','# CONFIG_SPIRAM_ALLOW_BSS_SEG_EXTERNAL_MEMORY is not set',
    'CONFIG_ESPTOOLPY_FLASHSIZE_4MB=y','CONFIG_ESPTOOLPY_FLASHMODE_DIO=y','CONFIG_ESPTOOLPY_FLASHFREQ_80M=y')) {
    if ($config -notcontains $required) { throw "Configuration mismatch: $required" }
}
$mapPath = Join-Path $BuildDirectory 'esp_sdr.map'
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
$artifact = Join-Path $PSScriptRoot 'artifacts/esp-sdr-iqs-spool-quad-psram-0.1.0.bin'
New-Item -ItemType Directory -Path (Split-Path -Parent $artifact) -Force | Out-Null
Copy-Item -LiteralPath "$BuildDirectory/esp_sdr.bin" -Destination $artifact -Force
$record = [ordered]@{
    schema = 's3-psram-spool-build/1'
    source_patch_sha256_lf = $expected
    upstream_commit = '3ab3b65bb62f2d9427ee33c2c3b627427e729294'
    esp_dsp_commit = 'a53a0756833c045311ea1d79a2badf495cdfde4c'
    idf_commit = 'b774170ff46c393eeb5e495ea37936038d3f4f4f'
    artifact = (Split-Path -Leaf $artifact)
    bytes = (Get-Item $artifact).Length
    sha256 = (Get-FileHash -Algorithm SHA256 $artifact).Hash
    sdkconfig_sha256 = (Get-FileHash -Algorithm SHA256 "$BuildDirectory/sdkconfig").Hash
    build_timestamp = $env:ESP_SDR_BUILD_TIMESTAMP
    psram_mode = 'quad'
    psram_mhz = 40
    spool_capacity_bytes = 1262400
    spool_guard_bytes_each = 32
    telemetry_reserve_bytes = 14536
    static_layout_guards = 'linker-enforced; unchanged'
    linker_layout = $linkerLayout
    physical_execution = 'NOT-RUN'
}
$record | ConvertTo-Json | Set-Content -LiteralPath "$PSScriptRoot/artifacts/psram-spool-build-receipt.json" -Encoding utf8
Write-Output ($record | ConvertTo-Json -Compress)
