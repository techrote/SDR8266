# IQ_EST raw-register transform replay — preregistered plan

**Status: FROZEN BEFORE PHYSICAL CAPTURE.** This is a receive-only application
conformance experiment. It is not a source-association test, RF calibration,
sample-clock measurement, or investigation of the ceiling geometry.

## Question

For each `rom_iq_est_enable` call, do the firmware's emitted signed I/Q
records, stride-four E4 series, and `RX_BEGIN` E4 summary exactly equal the
declared application transform of the three uint32 words read from
`0x600005DC`, `0x600005E0`, and `0x600005E4`?

The experiment compares the candidate firmware against the independently
implemented `python/sdr8266/iqest_register_model.py`. The retained historical
captures contain only processed outputs and cannot answer this question.

## Fixed method

- Specimen: Board C / right Wemos D1 mini; fresh MCU identity and radio-off
  status must be read from the positively matched COM24 locator immediately
  before flashing/capture. COM28 is unmatched and remains unopened. COM16 and
  COM27 remain scope-excluded and unopened.
- Candidate image: `rxrawreg160`, firmware version `0.2.0-rawreg`, 160 MHz,
  115200 baud, receive-only build. The exact image hash and map receipt are
  recorded in the build receipt before flashing.
- Capture: channel 1, fixed gain `sp8esa-rf0-vga0` (RF 0 / VGA 0), centered
  RX PLL, `k=11`, decimation 16, 64 output records per capture. This is exactly
  1,024 underlying IQ_EST calls / register triplets. The firmware stores the
  12-byte raw triplets, requires at least 12 KiB free heap before RX setup,
  shuts the radio down before serial transfer, and caps all output to 64.
- Repeats: exactly three captures with the same image, settings, board and
  fixture. No parameter, threshold, retry rule or decoder changes after the
  first capture. A failed capture is retained and classified; it is not
  silently replaced.
- Receiver preparation: use the explicit `RX PREPARE` path with fixed gain
  before each finite capture. The host receipt must preserve its preparation
  acknowledgment and gain readback; do not rely on an implicit gain setting
  during receiver startup.
- Source condition: no controlled TX source is used. Board B must verify
  radio-off; all other owned transmit-capable specimens remain off. Ambient
  RF is uncontrolled and is not decoded or attributed.
- Fixture: three boards remain at the owner-confirmed 31 cm antenna-centre
  spacing and face-down orientation. The steel rail, ceiling and nearby
  current-carrying cable are unchanged covariates. No causal geometry claim is
  part of this experiment.

Each raw frame contains at most 42 records (504 bytes). At 64×16 this gives
25 raw-register frames, plus one IQ frame and one E4 frame: 27 frames total.
The raw stream has 24 full frames followed by one 16-record frame. Groups of
16 cross frame boundaries; the host reassembles by sequence before applying
the model. No group-alignment assumption is made about transport frame edges.

## Gates and fixed dispositions

Each capture is **PASS** only if all of these hold:

1. Fresh device identity says ESP8266EX / 4 MiB flash and matches Board C's
   firmware/configuration restoration record; all three expected profiles
   report radio-off. The receipt comes from
   `tools/e4_board_c_v2_identity.py` using only the explicit COM21/COM12/COM24
   selections. COM28/16/27 are not opened.
2. The candidate image passes `esptool image_info`; after flashing, exact-length
   `read_flash` SHA-256 and candidate INFO match the clean build receipt. The
   linked map passes, and INFO reports at least the configured 12 KiB heap
   admission threshold.
3. RX_BEGIN reports exactly 64 outputs, 1,024 raw reads, the fixed settings,
   expected E4 counts, and 27 frames.
4. All 27 CRC-protected frames arrive in order, with no missing or extra bytes;
   raw records total exactly 12,288 bytes; IQ/E4 records and RX_BEGIN summary
   exactly match independent model replay.
5. Firmware sends `RX_END radio=off`; the separate saved-wire replay tool also
   passes the raw wire and model checks. A final INFO/DISARM readback confirms
   Board C off.

A valid, complete capture with any I/Q, E4-series, or E4-summary mismatch is
**FAIL** for application-transform conformance. Identity, firmware, heap,
framing, count, reset/recovery, shutdown, or restoration failure makes that
capture **INCONCLUSIVE** and stops the session. The overall three-capture batch
is PASS only when all three captures pass and Board C is restored to its
verified original rawburst 0.1.5 / 160 MHz / 460800-baud image and radio-off
state. Any partial wire and failed attempt remain evidence.

## Stop, recovery and restoration

Before flashing, locally rebuild the frozen restoration image and confirm its
exact identity:

```powershell
Push-Location specimens\rawburst
pio run -e rawburst460800
Pop-Location
Get-FileHash specimens\rawburst\.pio\build\rawburst460800\firmware.bin -Algorithm SHA256
```

Require 284,288 bytes and SHA-256
`85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF`.
The committed build receipt is
`evidence/build/rx-rawburst-460800-0.1.5.json`. Require standalone esptool
4.14.0. Run local `image_info` on both images before connecting to a board.

The candidate source, capture/replay tools and restoration path must be
committed before generating the clean source-bound candidate build receipt.
Copy it to `evidence/build/rx-iqest-raw-register-0.2.0-160mhz.json` and commit
that receipt without changing any hash-bound source. Require exact-head hosted
qualification before opening any ESP8266 port.

After hosted CI passes, re-enumerate and positively map only the known A/B/C
CH340 endpoints. Leave COM28/16/27 unopened. Do not disconnect or move the
boards during the session; if the mapping changes, stop and identify the new
Board C locator before proceeding. The identity-only command below is the
first active serial step, and its receipt must be PASS.

The identity-only command is:

```powershell
$stamp = (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssZ")
$preflight = "evidence\physical\receiver-inference-002\rawreg-preflight-$stamp.json"
python tools\e4_board_c_v2_identity.py `
  --port-a COM21 --port-b COM12 --port-c COM24 `
  --output $preflight
```

It checks the original A/rawburst 0.1.3, B/TX fixed 0.1.18 and C/rawburst
0.1.5 profiles, 4 MiB ESP8266 flash, and available off predicates. Opening a
selected CH340 may reset that target. Do not proceed unless the receipt is
PASS.

Flash Board C only with the exact local candidate and its tracked build
receipt:

```powershell
$candidate = "specimens\rx\.pio\build\rxrawreg160\firmware.bin"
$buildReceipt = "evidence\build\rx-iqest-raw-register-0.2.0-160mhz.json"
$flash = "evidence\physical\receiver-inference-002\rawreg-flash-$stamp.json"
python tools\flash_iqest_raw_candidate.py --port COM24 --image $candidate `
  --build-receipt $buildReceipt --identity-preflight $preflight --output $flash
if ($LASTEXITCODE -ne 0) { throw "candidate flash/readback failed; preserve its receipt and restore Board C" }
```

The helper runs local candidate `image_info`, `write_flash --verify`, and
exact-length full-image readback SHA-256 with esptool 4.14.0. It refuses stale
identity, role, profile, build-source or image receipts. The capture tool also
checks live INFO, the 12 KiB INFO heap gate, and then firmware rechecks heap
before both receiver preparation and acquisition. Candidate INFO must report
radio-off before RX PREPARE.

For each frozen repeat 1, 2 and 3, use a new output prefix and independently
replay its saved wire:

```powershell
$prefix = "evidence\physical\receiver-inference-002\rawreg-capture-1-$stamp"
python tools\capture_iqest_raw_registers.py --port COM24 --output-prefix $prefix `
  --build-receipt $buildReceipt --flash-receipt $flash
$capture = Get-Content "$($prefix).capture.json" -Raw | ConvertFrom-Json
if ($capture.acquisition_integrity -ne "PASS" -or
    $capture.terminal_acknowledgment_received -ne $true -or
    $capture.radio_off_before_serial_transfer -ne $true) {
  throw "capture incomplete or shutdown unverified; stop and restore Board C"
}
python tools\replay_iqest_raw_register_capture.py "$($prefix).capture.json" `
  --output "$($prefix)-independent-replay.json"
```

Repeat with `rawreg-capture-2-$stamp` and `rawreg-capture-3-$stamp` only if
the preceding capture is complete and radio-off. A complete model mismatch is
a scientific FAIL; retain the fixed remaining repeats to check reproducibility
without changing settings or the gate. An incomplete capture or failed
shutdown stops acquisition. A replay exit code of 2 with a saved FAIL receipt
is the planned scientific disposition, not authorization to tune the method.

After the repeats, or immediately after any post-flash operational failure,
use the executable restoration path:

```powershell
$restore = "evidence\physical\receiver-inference-002\rawreg-restore-$stamp.json"
python tools\restore_iqest_raw_candidate.py --port COM24 `
  --image specimens\rawburst\.pio\build\rawburst460800\firmware.bin `
  --restore-build-receipt evidence\build\rx-rawburst-460800-0.1.5.json `
  --candidate-build-receipt $buildReceipt `
  --identity-preflight $preflight --flash-receipt $flash --output $restore
```

The helper verifies the pinned image, writes and verifies it, reads back
exactly 284,288 bytes, records the readback hash, then performs status-only
Board C INFO at 460800 baud. Its durable receipt is PASS only if the exact
hash, rawburst 0.1.5 / 160 MHz / 4 MiB identity, map gate and radio-off state
all pass. Finish with a new three-board identity/off receipt on the same
verified A/B/C locators. Run the final status-only identity command and require
its receipt to be PASS:

```powershell
$finalStamp = (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssZ")
$finalIdentity = "evidence\physical\receiver-inference-002\rawreg-final-identity-$finalStamp.json"
python tools\e4_board_c_v2_identity.py `
  --port-a COM21 --port-b COM12 --port-c COM24 `
  --output $finalIdentity
if ($LASTEXITCODE -ne 0) { throw "final identity/off check failed; retain receipt and resolve state" }
$final = Get-Content $finalIdentity -Raw | ConvertFrom-Json
if ($final.result -ne "PASS") { throw "final identity/off receipt is not PASS" }
```

If any locator changed during the session, do not reuse this command until a
new passive map and positive role identification establish the replacement
locators. Overall PASS requires all three captures and independent replays,
the Board C restoration receipt, and this final three-board identity/off
receipt. A complete model mismatch is FAIL; any operational or restoration
failure is INCONCLUSIVE. Preserve every partial or failed artifact and do not
leave an unverified candidate running.

## Interpretation limits

An overall PASS validates that the receive application transforms the
captured register words according to the independent source-level arithmetic
model under these fixed settings. It does not establish what the ROM generated,
whether each result represents ADC samples, E4 physical meaning, RF amplitude,
signal attribution, calibrated sample or PLL frequency, sensitivity, or
regulatory behavior.
