param(
    [string]$ReceiverPort = "COM21",
    [string]$SourcePort = "COM24",
    [string]$OutputRoot = "evidence/physical/link",
    [ValidateSet("fixed", "agc")]
    [string]$StartingProfile = "fixed",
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
    $rxPrePath = Join-Path $OutputRoot "board-a-mirrored-gain-preflight-$stamp.json"
    $txPrePath = Join-Path $OutputRoot "board-b-mirrored-gain-preflight-$stamp.json"

    $rxRaw = & $python tools/sdr8266.py rx-info --board A --port $ReceiverPort --output $rxPrePath
    if ($LASTEXITCODE -ne 0) { throw "Board A RX identity or radio-off preflight failed" }
    $rx = $rxRaw | ConvertFrom-Json
    if ($rx.firmware.chip -ne "ESP8266EX" -or
        $rx.firmware.version -notin @("0.1.10", "0.1.11") -or
        $rx.firmware.flash_bytes -ne 4194304 -or
        $rx.firmware.cpu_mhz -ne 80 -or
        $rx.firmware.radio -ne "off" -or
        $rx.firmware.rx_gain_restore_ok -ne $true -or
        $rx.firmware.rx_pll_offset_units -ne 0 -or
        $rx.firmware.rx_gain_supported_profiles -notcontains "agc" -or
        $rx.firmware.rx_gain_supported_profiles -notcontains "sp8esa-rf0-vga0") {
        throw "Receiver identity, center tuning, radio-off state, or gain capability did not match RX 0.1.10/0.1.11"
    }

    $txRaw = & $python tools/sdr8266.py tx-fixture --board B --port $SourcePort `
        --action status --output $txPrePath
    if ($LASTEXITCODE -ne 0) { throw "Board B TX identity or radio-off preflight failed" }
    $tx = $txRaw | ConvertFrom-Json
    if ($tx.firmware.chip -ne "ESP8266EX" -or
        $tx.firmware.version -ne "0.1.16" -or
        $tx.firmware.flash_bytes -ne 4194304 -or
        $tx.firmware.cpu_mhz -ne 80 -or
        $tx.firmware.radio -ne "off" -or
        $tx.firmware.tx_pll_offset_units -ne 0 -or
        $tx.radio_off_verified -ne $true -or
        $tx.shutdown_checks_passed -ne $true -or
        $tx.firmware.capabilities -notmatch "fixed-ask-frame-profiles-0-1-2") {
        throw "Source identity, center tuning, radio-off state, or fixed frame capability did not match TX 0.1.16"
    }

    if ($PreflightOnly) {
        [pscustomobject]@{
            result = "PASS"
            preflight_only = $true
            rf_started = $false
            receiver = "ESP8266EX RX $($rx.firmware.version), radio=$($rx.firmware.radio), PLL=$($rx.firmware.rx_pll_offset_units)"
            source = "ESP8266EX TX $($tx.firmware.version), radio=$($tx.firmware.radio), PLL=$($tx.firmware.tx_pll_offset_units)"
            receiver_status_receipt = $rxPrePath
            source_status_receipt = $txPrePath
            starting_profile = $StartingProfile
        } | ConvertTo-Json -Depth 5
        return
    }

    if ($StartingProfile -eq "fixed") {
        $plan = @(
            @{ Profile = "sp8esa-rf0-vga0"; Label = "fixed-01" },
            @{ Profile = "agc"; Label = "agc-02" },
            @{ Profile = "agc"; Label = "agc-03" },
            @{ Profile = "sp8esa-rf0-vga0"; Label = "fixed-04" }
        )
    } else {
        $plan = @(
            @{ Profile = "agc"; Label = "agc-01" },
            @{ Profile = "sp8esa-rf0-vga0"; Label = "fixed-02" },
            @{ Profile = "sp8esa-rf0-vga0"; Label = "fixed-03" },
            @{ Profile = "agc"; Label = "agc-04" }
        )
    }

    $comparisons = [System.Collections.Generic.List[object]]::new()
    $failure = $null
    try {
        foreach ($step in $plan) {
            $prefix = Join-Path $OutputRoot "board-b-profile-0-to-board-a-mirrored-$($step.Label)-k11-$stamp"
            $arguments = @(
                "tools/sdr8266.py", "tx-ask-link",
                "--board", "A", "--port", $ReceiverPort,
                "--source-board", "B", "--source-port", $SourcePort,
                "--repeats", "1", "--samples", "4096", "--window-k", "11",
                "--decimation", "16", "--gain-profile", $step.Profile,
                "--frame-id", "0", "--output", $prefix
            )
            $raw = & $python @arguments
            $cliExit = $LASTEXITCODE
            if ($cliExit -notin @(0, 2)) {
                throw "Screen step $($step.Label) exited unexpectedly with code $cliExit"
            }
            $comparison = $raw | ConvertFrom-Json
            if ($comparison.receiver_gain_profile -ne $step.Profile -or
                $comparison.receiver_window_k -ne 11 -or
                $comparison.receiver_sample_decimation -ne 16 -or
                $comparison.frame_profile_id -ne 0 -or
                $comparison.result -notin @("PASS", "INCONCLUSIVE") -or
                $comparison.receiver_capture_integrity -ne "PASS" -or
                $comparison.automatic_frame_completion -ne "PASS" -or
                $comparison.source_shutdown_checks -ne "PASS") {
                throw "Step $($step.Label) failed capture integrity, settings, TX completion, or shutdown checks"
            }
            foreach ($sourceControl in $comparison.source_controls) {
                if (-not $sourceControl.stop_verified -or
                    -not $sourceControl.final_info.shutdown_checks_passed -or
                    $sourceControl.final_info.radio -ne "off" -or
                    $sourceControl.final_info.tx_pll_offset_units -ne 0) {
                    throw "Step $($step.Label) did not verify TX radio-off and center restoration"
                }
            }
            $comparisons.Add([pscustomobject]@{
                label = $step.Label
                gain_profile = $comparison.receiver_gain_profile
                result = $comparison.result
                e4_decode = $comparison.active_decoder_results[0].e4_raw_register
                cf32_magnitude_decode = $comparison.active_decoder_results[0].complex_iq_magnitude
                baseline_result = $comparison.baseline_results[0]
                relative_iq_estimator_ratio = $comparison.active_to_max_baseline_iq_estimator_rms_ratio
                capture_integrity = $comparison.receiver_capture_integrity
                tx_completion = $comparison.automatic_frame_completion
                tx_shutdown = $comparison.source_shutdown_checks
                receipt_file = $comparison.receipt_file
            })
        }
    } catch {
        $failure = $_.Exception.Message
        $stopPath = Join-Path $OutputRoot "board-b-mirrored-gain-failsafe-estop-$stamp.json"
        & $python tools/sdr8266.py tx-fixture --board B --port $SourcePort `
            --action estop --output $stopPath | Out-Null
    } finally {
        $postStamp = [DateTime]::UtcNow.ToString("yyyyMMddTHHmmssZ")
        $rxPostPath = Join-Path $OutputRoot "board-a-mirrored-gain-postflight-$postStamp.json"
        $txPostPath = Join-Path $OutputRoot "board-b-mirrored-gain-postflight-$postStamp.json"
        $rxPostRaw = & $python tools/sdr8266.py rx-info --board A --port $ReceiverPort --output $rxPostPath
        $rxPostExit = $LASTEXITCODE
        $txPostRaw = & $python tools/sdr8266.py tx-fixture --board B --port $SourcePort `
            --action status --output $txPostPath
        $txPostExit = $LASTEXITCODE
        if ($rxPostExit -eq 0) { $rxPost = $rxPostRaw | ConvertFrom-Json }
        if ($txPostExit -eq 0) { $txPost = $txPostRaw | ConvertFrom-Json }
    }

    $postflightPass = ($rxPostExit -eq 0 -and $txPostExit -eq 0 -and
        $rxPost.firmware.chip -eq "ESP8266EX" -and
        $rxPost.firmware.radio -eq "off" -and
        $rxPost.firmware.rx_gain_restore_ok -eq $true -and
        $rxPost.firmware.rx_pll_offset_units -eq 0 -and
        $txPost.firmware.chip -eq "ESP8266EX" -and
        $txPost.radio_off_verified -eq $true -and
        $txPost.firmware.tx_pll_offset_units -eq 0 -and
        $txPost.shutdown_checks_passed -eq $true)
    if (-not $postflightPass -and -not $failure) { $failure = "Postflight did not verify both ESP8266 boards radio-off and centered" }

    $receiptPath = Join-Path $OutputRoot "board-b-profile-0-to-board-a-mirrored-gain-k11-$stamp.json"
    $receipt = [pscustomobject]@{
        mission = "SDR8266-RX-001"
        created_utc = [DateTime]::UtcNow.ToString("o")
        result = if ($failure) { "FAIL" } else { "PASS" }
        claim_class = "PHYSICAL"
        rf_scope = "Owner-authorized low-power 2.4 GHz ISM; fixed channel 1 / 2412 MHz frame and profiles"
        configuration = "Profile 0 55d301a5f5, k=11, 4096 IQ_EST results, decimation 16, 0 PLL offsets"
        starting_profile = $StartingProfile
        order = @($plan | ForEach-Object { $_.Profile })
        comparisons = $comparisons
        receiver_preflight = $rxPrePath
        source_preflight = $txPrePath
        receiver_postflight = $rxPostPath
        source_postflight = $txPostPath
        postflight = if ($postflightPass) { "PASS" } else { "FAIL" }
        failure = $failure
        scope_limits = @(
            "One fixed 40-bit ASK profile only; not arbitrary payload or continuous link qualification.",
            "E4, IQ_EST and ASK/APWR controls are uncalibrated; no absolute RF frequency or power claim."
        )
    }
    $receipt | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $receiptPath -Encoding utf8
    $receipt | Add-Member -NotePropertyName receipt_file -NotePropertyValue $receiptPath
    $receipt | ConvertTo-Json -Depth 8
    if ($failure) { throw $failure }
} finally {
    Pop-Location
}
