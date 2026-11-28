param(
    [string]$ReceiverPort = "COM21",
    [string]$SourcePort = "COM24",
    [string]$OutputRoot = "evidence/physical/link",
    [switch]$PreflightOnly
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
$python = Join-Path $repoRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $python)) {
    throw "Repository virtual-environment Python was not found at $python"
}

Push-Location $repoRoot
try {
    $stamp = [DateTime]::UtcNow.ToString("yyyyMMddTHHmmssZ")
    $receiverRaw = & $python tools/sdr8266.py rx-info --board A --port $ReceiverPort
    if ($LASTEXITCODE -ne 0) { throw "Board A RX identity or radio-off preflight failed" }
    $receiver = $receiverRaw | ConvertFrom-Json
    if ($receiver.firmware.chip -ne "ESP8266EX" -or
        $receiver.firmware.version -ne "0.1.9" -or
        $receiver.firmware.radio -ne "off" -or
        $receiver.firmware.rx_gain_restore_ok -ne $true -or
        $receiver.firmware.rx_gain_supported_profiles -notcontains "agc" -or
        $receiver.firmware.rx_gain_supported_profiles -notcontains "sp8esa-rf0-vga0") {
        throw "Receiver identity, radio-off state, or gain-profile capabilities did not match RX 0.1.9"
    }

    $txPreflight = Join-Path $OutputRoot "board-b-gain-screen-preflight-$stamp.json"
    $sourceRaw = & $python tools/sdr8266.py tx-fixture --board B --port $SourcePort `
        --action status --output $txPreflight
    if ($LASTEXITCODE -ne 0) { throw "Board B TX status preflight failed" }
    $source = $sourceRaw | ConvertFrom-Json
    if ($source.firmware.chip -ne "ESP8266EX" -or
        $source.firmware.version -ne "0.1.8" -or
        $source.radio_off_verified -ne $true) {
        throw "Source identity or radio-off state did not match the fixed TX 0.1.8 specimen"
    }

    if ($PreflightOnly) {
        [pscustomobject]@{
            result = "PASS"
            preflight_only = $true
            receiver = "ESP8266EX RX $($receiver.firmware.version) radio=$($receiver.firmware.radio)"
            source = "ESP8266EX TX $($source.firmware.version) radio_off_verified=$($source.radio_off_verified)"
            source_status_receipt = $source.receipt_file
            rf_started = $false
        } | ConvertTo-Json -Depth 5
        return
    }

    $plan = @(
        @{ Profile = "agc"; Label = "agc-01" },
        @{ Profile = "sp8esa-rf0-vga0"; Label = "fixed-02" },
        @{ Profile = "sp8esa-rf0-vga0"; Label = "fixed-03" },
        @{ Profile = "agc"; Label = "agc-04" }
    )
    $comparisons = [System.Collections.Generic.List[object]]::new()
    foreach ($step in $plan) {
        $prefix = Join-Path $OutputRoot "board-b-to-board-a-rx019-gain-balanced-$($step.Label)-$stamp"
        $arguments = @(
            "tools/sdr8266.py", "tx-ask-link",
            "--board", "A", "--port", $ReceiverPort,
            "--source-board", "B", "--source-port", $SourcePort,
            "--repeats", "1", "--samples", "4096", "--window-k", "10",
            "--gain-profile", $step.Profile, "--output", $prefix
        )
        $raw = & $python @arguments
        $cliExit = $LASTEXITCODE
        if ($cliExit -notin @(0, 2)) {
            throw "Gain screen step $($step.Label) exited unexpectedly with code $cliExit"
        }
        $comparison = $raw | ConvertFrom-Json
        if ($comparison.receiver_gain_profile -ne $step.Profile -or
            $comparison.result -notin @("PASS", "INCONCLUSIVE") -or
            $comparison.receiver_capture_integrity -ne "PASS" -or
            $comparison.automatic_frame_completion -ne "PASS" -or
            $comparison.source_shutdown_checks -ne "PASS") {
            throw "Gain screen step $($step.Label) did not pass capture-integrity and TX-shutdown checks; inspect its receipt and stop state"
        }
        $comparisons.Add([pscustomobject]@{
            label = $step.Label
            gain_profile = $comparison.receiver_gain_profile
            result = $comparison.result
            relative_iq_estimator_ratio = $comparison.active_to_max_baseline_iq_estimator_rms_ratio
            capture_integrity = $comparison.receiver_capture_integrity
            tx_completion = $comparison.automatic_frame_completion
            tx_shutdown = $comparison.source_shutdown_checks
            receipt_file = $comparison.receipt_file
        })
    }

    $postStamp = [DateTime]::UtcNow.ToString("yyyyMMddTHHmmssZ")
    $rxPost = Join-Path $OutputRoot "board-a-gain-screen-postflight-$postStamp.json"
    $rxPostRaw = & $python tools/sdr8266.py rx-info --board A --port $ReceiverPort --output $rxPost
    if ($LASTEXITCODE -ne 0) { throw "Board A postflight radio-off probe failed" }
    $rxPostInfo = $rxPostRaw | ConvertFrom-Json
    $txPost = Join-Path $OutputRoot "board-b-gain-screen-postflight-$postStamp.json"
    $txPostRaw = & $python tools/sdr8266.py tx-fixture --board B --port $SourcePort `
        --action status --output $txPost
    if ($LASTEXITCODE -ne 0) { throw "Board B postflight radio-off probe failed" }
    $txPostInfo = $txPostRaw | ConvertFrom-Json
    if ($rxPostInfo.firmware.radio -ne "off" -or
        $rxPostInfo.firmware.rx_gain_restore_ok -ne $true -or
        $txPostInfo.radio_off_verified -ne $true) {
        throw "Gain-screen postflight did not verify both boards radio-off"
    }

    [pscustomobject]@{
        result = "PASS"
        preflight_only = $false
        rf_scope = "owner-authorized low-power 2.4 GHz ISM; fixed channel 1 / 2412 MHz OOK"
        receiver_firmware = "RX 0.1.9"
        source_firmware = "fixed TX 0.1.8"
        profile_order = @($plan | ForEach-Object { $_.Profile })
        comparisons = $comparisons
        board_a_postflight = $rxPost
        board_b_postflight = $txPost
    } | ConvertTo-Json -Depth 8
}
finally {
    Pop-Location
}
