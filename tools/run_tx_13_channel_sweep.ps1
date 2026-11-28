[CmdletBinding()]
param(
    [string]$BoardAPort = "COM21",
    [string]$BoardBPort = "COM24",
    [string]$Python = "",
    [switch]$PreflightOnly
)

$ErrorActionPreference = "Stop"
$repositoryRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location -LiteralPath $repositoryRoot

if ([string]::IsNullOrWhiteSpace($Python)) {
    $venvPython = Join-Path $repositoryRoot ".venv\Scripts\python.exe"
    $Python = if (Test-Path -LiteralPath $venvPython) { $venvPython } else { "python" }
}
if ($BoardAPort -eq $BoardBPort) {
    throw "Board A and Board B must use different serial ports."
}

$timestamp = [DateTime]::UtcNow.ToString("yyyyMMddTHHmmssZ")
$comparisonPrefix = "evidence/physical/tx/board-a-rx014-board-b-toneburst-channel-sweep-$timestamp"
$preflightMode = if ($PreflightOnly) { "preflight-only" } else { "before-channel-screen" }
$beforeA = "evidence/physical/rx/board-a-$preflightMode-$timestamp.json"
$beforeB = "evidence/physical/tx/board-b-$preflightMode-$timestamp.json"
$afterA = "evidence/physical/rx/board-a-after-channel-screen-$timestamp.json"
$afterB = "evidence/physical/tx/board-b-after-channel-screen-$timestamp.json"
$analysisPath = "evidence/physical/tx/board-a-rx014-board-b-toneburst-13-channel-sweep-$timestamp.analysis.json"
$abortPath = "evidence/physical/tx/board-b-channel-screen-abort-estop-$timestamp.json"
$abortStatusPath = "evidence/physical/tx/board-b-channel-screen-abort-status-$timestamp.json"

foreach ($path in @($beforeA, $beforeB, $afterA, $afterB, $analysisPath, $abortPath, $abortStatusPath)) {
    if (Test-Path -LiteralPath $path) {
        throw "Refusing to overwrite existing evidence: $path"
    }
}
if (Get-ChildItem -LiteralPath (Join-Path $repositoryRoot "evidence/physical/tx") -Filter "board-a-rx014-board-b-toneburst-channel-sweep-$timestamp-*") {
    throw "Refusing to overwrite a comparison or capture from this run timestamp."
}

function Invoke-JsonCommand([string[]]$Arguments) {
    $lines = & $Python @Arguments
    $exitCode = $LASTEXITCODE
    if ($exitCode -ne 0) {
        throw "Command failed ($exitCode): $($Arguments -join ' ')"
    }
    return (($lines -join "`n") | ConvertFrom-Json)
}

function Invoke-QuietCommand([string[]]$Arguments) {
    & $Python @Arguments > $null
    return $LASTEXITCODE
}

function Read-Receipt([string]$Path) {
    return Get-Content -LiteralPath $Path -Raw | ConvertFrom-Json
}

function Assert-RxOff([string]$Path) {
    $receipt = Read-Receipt $Path
    if ($receipt.result -ne "PASS" -or $receipt.device_alias -ne "Board A" -or
        $receipt.firmware.chip -ne "ESP8266EX" -or
        $receipt.firmware.firmware -ne "sdr8266-rx-iqest" -or
        $receipt.firmware.version -ne "0.1.4" -or
        $receipt.firmware.radio -ne "off" -or
        $receipt.firmware.sdk_mode_off_readback -ne $true) {
        throw "Board A identity/startup radio-off verification failed."
    }
}

function Assert-TxOff([string]$Path) {
    $receipt = Read-Receipt $Path
    if ($receipt.result -ne "PASS" -or $receipt.device_alias -ne "Board B" -or
        $receipt.firmware.chip -ne "ESP8266EX" -or
        $receipt.firmware.firmware -ne "sdr8266-tx-toneburst" -or
        $receipt.firmware.version -ne "0.1.1" -or
        $receipt.firmware.radio -ne "off" -or
        $receipt.radio_off_verified -ne $true -or
        $receipt.shutdown_checks_passed -ne $true) {
        throw "Board B identity/startup radio-off verification failed."
    }
}

$screenCompleted = $false
try {
    $ports = Invoke-JsonCommand @("tools/sdr8266.py", "ports")
    $availablePorts = @($ports.ports | ForEach-Object { $_.port })
    if ($availablePorts -notcontains $BoardAPort -or $availablePorts -notcontains $BoardBPort) {
        throw "The specified COM ports are not both enumerated as CH340 candidates."
    }

    $null = Invoke-JsonCommand @("tools/sdr8266.py", "rx-info", "--board", "A",
                                "--port", $BoardAPort, "--output", $beforeA)
    Assert-RxOff $beforeA
    $null = Invoke-JsonCommand @("tools/sdr8266.py", "tx-fixture", "--board", "B",
                                "--port", $BoardBPort, "--action", "status", "--output", $beforeB)
    Assert-TxOff $beforeB

    if ($PreflightOnly) {
        $screenCompleted = $true
        Write-Output "Preflight PASS: Board A RX 0.1.4 and Board B TX 0.1.1 are identified and radio-off. No RF test was started."
        return
    }

    $firstOrder = @(1, 13, 2, 12, 3, 11, 4, 10, 5, 9, 6, 8, 7)
    $secondOrder = @($firstOrder[($firstOrder.Count - 1)..0])
    $comparisonReceipts = [System.Collections.Generic.List[string]]::new()
    $rounds = @(@{ Name = "A"; Channels = $firstOrder },
                @{ Name = "B"; Channels = $secondOrder })

    foreach ($round in $rounds) {
        foreach ($channel in $round.Channels) {
            $channelText = "{0:D2}" -f $channel
            $outputPrefix = "$comparisonPrefix-$($round.Name)-ch$channelText"
            $comparisonPath = "$outputPrefix.comparison.json"
            $exitCode = Invoke-QuietCommand @(
                "tools/sdr8266.py", "tx-toneburst-test",
                "--board", "A", "--port", $BoardAPort,
                "--source-board", "B", "--source-port", $BoardBPort,
                "--repeats", "1", "--samples", "2560", "--channel", "$channel",
                "--window-k", "10", "--output", $outputPrefix
            )
            if (-not (Test-Path -LiteralPath $comparisonPath)) {
                throw "Comparison receipt was not written for receiver channel $channel (exit $exitCode)."
            }
            $comparison = Read-Receipt $comparisonPath
            if ($comparison.receiver_capture_integrity -ne "PASS" -or
                $comparison.source_stops_verified -ne $true) {
                throw "Capture or transmitter-stop verification failed at receiver channel $channel."
            }
            $comparisonReceipts.Add($comparisonPath)
            Write-Output ("round={0} channel={1} ratio={2:N3} result={3} stop=PASS" -f
                $round.Name, $channel, $comparison.minimum_active_to_max_baseline_ratio,
                $comparison.result)
        }
    }

    $null = Invoke-JsonCommand @("tools/sdr8266.py", "rx-info", "--board", "A",
                                "--port", $BoardAPort, "--output", $afterA)
    Assert-RxOff $afterA
    $null = Invoke-JsonCommand @("tools/sdr8266.py", "tx-fixture", "--board", "B",
                                "--port", $BoardBPort, "--action", "status", "--output", $afterB)
    Assert-TxOff $afterB

    $analysisArgs = @("tools/analyze_tx_13_channel_sweep.py") + $comparisonReceipts.ToArray() + @(
        "--board-a-status", $afterA,
        "--board-b-status", $afterB,
        "--output", $analysisPath
    )
    $null = Invoke-JsonCommand $analysisArgs
    $summary = Read-Receipt $analysisPath
    $screenCompleted = $true
    Write-Output ("Analysis PASS: 26 comparisons, 52 captures, 26 verified stops; " +
                  "relative channel selectivity remains {0}. Receipt: {1}" -f
                  $summary.selectivity_disposition, $analysisPath)
}
catch {
    try {
        $estopCode = Invoke-QuietCommand @("tools/sdr8266.py", "tx-fixture", "--board", "B",
                                          "--port", $BoardBPort, "--action", "estop", "--output", $abortPath)
        if ($estopCode -ne 0) {
            Write-Warning "Board B ESTOP returned exit code $estopCode."
        }
        $statusCode = Invoke-QuietCommand @("tools/sdr8266.py", "tx-fixture", "--board", "B",
                                           "--port", $BoardBPort, "--action", "status", "--output", $abortStatusPath)
        if ($statusCode -eq 0) {
            Assert-TxOff $abortStatusPath
        } else {
            Write-Warning "Board B status verification after abort returned exit code $statusCode."
        }
    }
    catch {
        Write-Warning "Emergency-stop or post-abort status handling failed: $_"
    }
    throw
}
finally {
    if (-not $screenCompleted) {
        Write-Warning "Channel screen did not complete; an ESTOP was attempted. Inspect Board B status before any further test."
    }
}
