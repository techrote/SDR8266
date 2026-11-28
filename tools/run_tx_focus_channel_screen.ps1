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
$beforeTag = if ($PreflightOnly) { "preflight-only" } else { "before-focused-channel-screen" }
$beforeA = "evidence/physical/rx/board-a-$beforeTag-$timestamp.json"
$beforeB = "evidence/physical/tx/board-b-$beforeTag-$timestamp.json"
$afterA = "evidence/physical/rx/board-a-after-focused-channel-screen-$timestamp.json"
$afterB = "evidence/physical/tx/board-b-after-focused-channel-screen-$timestamp.json"
$analysis15 = "evidence/physical/tx/board-a-rx014-board-b-toneburst-focus-ch1-vs5-$timestamp.analysis.json"
$analysis111 = "evidence/physical/tx/board-a-rx014-board-b-toneburst-focus-ch1-vs11-$timestamp.analysis.json"
$abortPath = "evidence/physical/tx/board-b-focused-screen-abort-estop-$timestamp.json"
$abortStatusPath = "evidence/physical/tx/board-b-focused-screen-abort-status-$timestamp.json"
$comparisonStem = "board-a-rx014-board-b-toneburst-focus-$timestamp-"

foreach ($path in @($beforeA, $beforeB, $afterA, $afterB, $analysis15, $analysis111, $abortPath, $abortStatusPath)) {
    if (Test-Path -LiteralPath $path) {
        throw "Refusing to overwrite existing evidence: $path"
    }
}
if (Get-ChildItem -LiteralPath (Join-Path $repositoryRoot "evidence/physical/tx") -Filter "$comparisonStem*") {
    throw "Refusing to overwrite a comparison or capture from this run timestamp."
}

function Invoke-JsonCommand([string[]]$Arguments) {
    $lines = & $Python @Arguments
    $exitCode = $LASTEXITCODE
    if ($exitCode -ne 0) {
        throw "Command failed ($exitCode): $($Arguments -join ' ')"
    }
    return (($lines -join [Environment]::NewLine) | ConvertFrom-Json)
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

    $channels = @(1, 5, 11, 11, 5, 1)
    $labels = @("01-ch1-forward", "02-ch5-forward", "03-ch11-forward",
                "04-ch11-reverse", "05-ch5-reverse", "06-ch1-reverse")
    $comparisonReceipts = [System.Collections.Generic.List[string]]::new()

    for ($index = 0; $index -lt $channels.Count; $index++) {
        $channel = $channels[$index]
        $outputPrefix = "evidence/physical/tx/$comparisonStem$($labels[$index])"
        $comparisonPath = "$outputPrefix.comparison.json"
        $exitCode = Invoke-QuietCommand @(
            "tools/sdr8266.py", "tx-toneburst-test",
            "--board", "A", "--port", $BoardAPort,
            "--source-board", "B", "--source-port", $BoardBPort,
            "--repeats", "2", "--samples", "4096", "--channel", "$channel",
            "--window-k", "10", "--output", $outputPrefix
        )
        if (-not (Test-Path -LiteralPath $comparisonPath)) {
            throw "Comparison receipt was not written for receiver channel $channel (exit $exitCode)."
        }
        $comparison = Read-Receipt $comparisonPath
        if ($comparison.receiver_channel -ne $channel -or
            $comparison.receiver_sample_count -ne 4096 -or
            $comparison.receiver_window_k -ne 10 -or
            $comparison.receiver_capture_integrity -ne "PASS" -or
            $comparison.source_stops_verified -ne $true -or
            $comparison.result -notin @("PASS", "INCONCLUSIVE")) {
            throw "Capture, configuration, or transmitter-stop verification failed at receiver channel $channel."
        }
        $expectedExitCode = if ($comparison.result -eq "PASS") { 0 } else { 1 }
        if ($exitCode -ne $expectedExitCode) {
            throw "The comparison exit code does not match its result at receiver channel $channel."
        }
        $comparisonReceipts.Add($comparisonPath)
        Write-Output ("{0} channel={1} ratio={2:N3} result={3} captures=PASS stops=PASS" -f
            $labels[$index], $channel, $comparison.minimum_active_to_max_baseline_ratio,
            $comparison.result)
    }

    $null = Invoke-JsonCommand @("tools/sdr8266.py", "rx-info", "--board", "A",
                                "--port", $BoardAPort, "--output", $afterA)
    Assert-RxOff $afterA
    $null = Invoke-JsonCommand @("tools/sdr8266.py", "tx-fixture", "--board", "B",
                                "--port", $BoardBPort, "--action", "status", "--output", $afterB)
    Assert-TxOff $afterB

    $group15 = @("tools/analyze_tx_channel_screen.py") +
        @($comparisonReceipts[0], $comparisonReceipts[1], $comparisonReceipts[4], $comparisonReceipts[5]) +
        @("--on-channel", "1", "--off-channel", "5", "--output", $analysis15)
    $null = Invoke-JsonCommand $group15

    $group111 = @("tools/analyze_tx_channel_screen.py") +
        @($comparisonReceipts[0], $comparisonReceipts[2], $comparisonReceipts[3], $comparisonReceipts[5]) +
        @("--on-channel", "1", "--off-channel", "11", "--output", $analysis111)
    $null = Invoke-JsonCommand $group111

    $screenCompleted = $true
    $summary15 = Read-Receipt $analysis15
    $summary111 = Read-Receipt $analysis111
    Write-Output ("Analysis PASS: 12 paired comparisons, 24 captures, 12 verified source stops; " +
                  "channel 1/5 relative ratio={0:N3}, channel 1/11 relative ratio={1:N3}; " +
                  "selectivity remains INCONCLUSIVE. Receipts: {2}, {3}" -f
                  $summary15.relative_on_to_off_channel_ratio,
                  $summary111.relative_on_to_off_channel_ratio,
                  $analysis15, $analysis111)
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
        Write-Warning "Focused channel screen did not complete; an ESTOP was attempted. Inspect Board B status before another radio test."
    }
}
