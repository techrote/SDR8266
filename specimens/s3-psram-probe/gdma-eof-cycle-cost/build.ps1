param(
    [string]$IdfRoot = 'C:/cyd-diviner/esp-idf-v5.5.5-gdma-v3.20-rx-pointer',
    [string]$IdfToolsRoot = 'C:/Users/_/.codex/idf-tools-v5.5.5',
    [string]$BuildDirectory = 'C:/cyd-diviner/s3-gdma-eof-cycle-cost-build'
)

$ErrorActionPreference = 'Stop'
$projectRoot = $PSScriptRoot
$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../../..')).Path
$python = Join-Path $IdfToolsRoot 'python_env/idf5.5_py3.12_env/Scripts/python.exe'
$idfPy = Join-Path $IdfRoot 'tools/idf.py'
$expectedCommit = 'b774170ff46c393eeb5e495ea37936038d3f4f4f'
$patch = Join-Path $repoRoot 'specimens/s3-psram-probe/patches/idf-5.5.5-async-memcpy-gdma-transaction-geometry-v3.20-rx-done-pointer-capture-1752.patch'

foreach ($path in @($python, $idfPy, (Join-Path $IdfRoot 'export.ps1'), $patch)) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { throw "Pinned build input is missing: $path" }
}

$commit = (& git -C $IdfRoot rev-parse HEAD).Trim()
if ($LASTEXITCODE -ne 0 -or $commit -ne $expectedCommit) {
    throw "Pinned ESP-IDF base mismatch: expected $expectedCommit, got $commit"
}
$patchCheck = & git -C $IdfRoot apply --reverse --check $patch 2>&1
if ($LASTEXITCODE -ne 0) {
    throw 'The v3.20 GDMA source patch is not applied cleanly to the selected IDF worktree'
}

$env:IDF_SKIP_TOOLS_CHECK = '1'
$env:IDF_TOOLS_PATH = $IdfToolsRoot
$env:Path = (Split-Path -Parent $python) + ';' + $env:Path
. (Join-Path $IdfRoot 'export.ps1')
$idfArgs = @(
    '-C', $projectRoot,
    '-B', $BuildDirectory,
    '-D', 'IDF_TARGET=esp32s3',
    '-D', "SDKCONFIG=$BuildDirectory/sdkconfig",
    'build'
)
& $python $idfPy @idfArgs
if ($LASTEXITCODE -ne 0) { throw 'Pinned GDMA callback-cycle-cost probe build failed' }

$image = Join-Path $BuildDirectory 's3_gdma_eof_cycle_cost_probe.bin'
$artifactDirectory = Join-Path $repoRoot 'specimens/s3-psram-probe/artifacts'
$artifact = Join-Path $artifactDirectory 's3-gdma-eof-cycle-cost-0.1.0.bin'
$sizeReport = Join-Path $artifactDirectory 's3-gdma-eof-cycle-cost-0.1.0.size.txt'
New-Item -ItemType Directory -Force -Path $artifactDirectory | Out-Null
Copy-Item -LiteralPath $image -Destination $artifact -Force
$sizeArgs = @(
    '-C', $projectRoot,
    '-B', $BuildDirectory,
    '-D', 'IDF_TARGET=esp32s3',
    '-D', "SDKCONFIG=$BuildDirectory/sdkconfig",
    'size'
)
$quotedSizeArgs = $sizeArgs | ForEach-Object { '"' + ([string]$_).Replace('"', '\"') + '"' }
$sizeProcessInfo = New-Object System.Diagnostics.ProcessStartInfo
$sizeProcessInfo.FileName = $python
$sizeProcessInfo.Arguments = [string]::Join(' ', @('"' + $idfPy + '"') + $quotedSizeArgs)
$sizeProcessInfo.WorkingDirectory = $projectRoot
$sizeProcessInfo.UseShellExecute = $false
$sizeProcessInfo.CreateNoWindow = $true
$sizeProcessInfo.RedirectStandardOutput = $true
$sizeProcessInfo.RedirectStandardError = $true
$sizeProcess = New-Object System.Diagnostics.Process
$sizeProcess.StartInfo = $sizeProcessInfo
if (-not $sizeProcess.Start()) { throw 'Could not start pinned GDMA callback-cycle-cost size report' }
$sizeStdout = $sizeProcess.StandardOutput.ReadToEndAsync()
$sizeStderr = $sizeProcess.StandardError.ReadToEndAsync()
$sizeProcess.WaitForExit()
$sizeOutput = $sizeStdout.Result + $sizeStderr.Result
[System.IO.File]::WriteAllText($sizeReport, $sizeOutput, (New-Object System.Text.UTF8Encoding($false)))
Write-Output $sizeOutput
if ($sizeProcess.ExitCode -ne 0) { throw 'Pinned GDMA callback-cycle-cost size report failed' }
$receiptScript = Join-Path $projectRoot 'make_build_receipt.py'
$receiptArgs = @('--idf-root', $IdfRoot, '--patch', $patch, '--build-dir', $BuildDirectory,
                 '--image', $artifact, '--size-report', $sizeReport)
& $python $receiptScript @receiptArgs
if ($LASTEXITCODE -ne 0) { throw 'GDMA callback-cycle-cost build receipt generation failed' }
Get-FileHash -LiteralPath $artifact -Algorithm SHA256
