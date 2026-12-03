# ESP8266 finite raw-I/Q burst specimen

This is an isolated ESP8266EX receive experiment informed by the pinned
ESPBoOm8266 raw-burst report. It uses a separate implementation and binary
from the IQ_EST/CIC receiver. It is finite snapshot acquisition, not a
continuous 40 MS/s host stream, wideband SDR claim, calibrated receiver or
general-purpose RF interface.

The newer one-shot RAW32 PREPARE/GO receiver experiment is isolated under
[`specimens/rawburst019`](../rawburst019/README.md). Its READY/GO lease, source
gates and confirmatory matched source-state screen are documented there; the
historical RAW32 0.1.8 prefill failure remains preserved below.

## Build and memory gate

The pinned targets use Arduino ESP8266 core 3.1.2, PlatformIO Espressif 8266
4.2.1, ESP-12E profile, 40 MHz flash and DOUT. The default `rawburst` target is
firmware 0.1.3 at 80 MHz. The `rawburst160` target is firmware 0.1.4 at
160 MHz; its capture path and wire format are held constant for a same-board
finite DONE-cadence comparison. The 160 MHz profile is an experimental timing
variant, not evidence of a higher RF sample rate.

The `rawburst460800` target is firmware 0.1.5 at 160 MHz, using runtime UART
460800 baud, 8N1, while leaving the ROM upload rate at 115200. Existing 0.1.3
and 0.1.4 profiles remain at 115200. INFO identifies the runtime baud and
format; host identity/capture tools reject a selected rate that differs from
the firmware profile. Three physical COM12 captures now pass at this setting
with a controlled COM24 source, but the earlier 115200 comparison used 0.1.4
with no commanded source; the 2.4365× rate ratio is confounded and does not
measure an isolated baud-rate effect. `rawburst015115200` is a matched 0.1.5,
160 MHz profile at 115200 baud for a source-off COM12 transport comparison.

## COM12 physical transport trial — 2026-11-30

COM12 / Board C ran rawburst 0.1.5 at 460800 baud, 8N1, for three 2,048-word
CAP20 snapshots while COM24 supplied one controlled 30 ms channel-1 / 2412 MHz
pulse per capture. Payload CRC/count/guard/off-state gates and COM24 source
stop/shutdown readbacks passed for all three captures. The request-to-payload
completion median was 233.6515 ms (232.8077–233.7085 ms); the effective payload
rate was 175.3038 kbit/s median (175.2611–175.9392 kbit/s). Both measures include
target capture, framing, UART delivery and host scheduling, not pure UART goodput.

The final COM12 [read-only status](../../evidence/physical/auxiliary/esp8266-com12-460800-transport-20261130/postflight-info.json)
reports rawburst 0.1.5 at 460800 baud, 8N1, map-safe and radio off. The final
COM24 [source status](../../evidence/physical/auxiliary/esp8266-com12-460800-transport-20261130/com24-source-postflight.json)
reports TX 0.1.18 radio off with shutdown checks passed.

The [analysis receipt](../../evidence/physical/auxiliary/esp8266-com12-460800-transport-20261130/baud-comparison-analysis.json)
hash-checks the payloads and source/TX shutdown records. Its 2.4365× rate ratio
against the earlier 0.1.4/115200 source-off captures is descriptive only:
firmware and source conditions differ. No IQ content was decoded or interpreted,
and no RF response or transmitter output power was measured. The exact firmware
image and SRAM qualification are in the [build receipt](../../evidence/build/rx-rawburst-460800-0.1.5.json)
and [map receipt](../../evidence/build/rawburst-memory-map-460800baud-20261130.json).

## Matched 0.1.5 source-off baud comparison — PASS, 2026-11-30

COM12 / Board C completed the preregistered three-pair 115200/460800 AB/BA/AB
comparison using the same rawburst 0.1.5 image, 160 MHz CPU, channel 1, 2,048
CAP20 words and 8N1 format at both rates. All six captures passed payload CRC,
exact sample count, guard/outside and receiver radio-off checks. The median
request-to-payload completion times were 569.4525 ms at 115200 baud and
232.9957 ms at 460800 baud; corresponding effective payload rates were
71.9287 and 175.7972 kbit/s. These include target capture, framing, UART
delivery and host scheduling. The 2.4440x ratio is a matched end-to-end
transport result, not a pure UART-goodput ratio. CAP20 content was not decoded
or interpreted, and ambient RF was not characterized.

The [hash-validating analysis](../../evidence/physical/auxiliary/esp8266-com12-matched-0.1.5-source-off-20261130/matched-analysis.json),
[AB/BA/AB receipt](../../evidence/physical/auxiliary/esp8266-com12-matched-0.1.5-source-off-20261130/matched-run-order.json),
[firmware installation receipt](../../evidence/physical/auxiliary/esp8266-com12-matched-0.1.5-source-off-20261130/installation-receipt.json),
and all raw captures/sidecars are in the
[physical evidence directory](../../evidence/physical/auxiliary/esp8266-com12-matched-0.1.5-source-off-20261130/).
COM12 finished on rawburst 0.1.5 at 460800 baud, 8N1, with radio off.

The earlier 2.4365× historical result remains confounded: its low-rate captures
used firmware 0.1.4 with no commanded source, while its high-rate captures
used firmware 0.1.5 with controlled COM24 pulses. The matched comparison
isolates the UART profile more cleanly by keeping COM12 firmware and acquisition
settings fixed; no source port was opened and no RF stimulus was commanded.

The registered order balanced the profile order while leaving the high-rate
profile installed at the end:

1. Pair 1: 115200, then 460800.
2. Pair 2: 460800, then 115200.
3. Pair 3: 115200, then 460800.

Before starting, COM12 was reidentified and the current receiver was verified
radio off. After each profile install, `rawburst_info.py` confirmed firmware
0.1.5, 160 MHz, the requested runtime baud and 8N1. Three 2,048-word channel-1
CAP20 captures were made per rate with no `--source-port` argument and no COM24
access. Every capture passed payload CRC/count/guard and receiver radio-off
checks. The run-order receipt retains the paired sequence and hash links. These
timings include target capture, framing, UART delivery and host scheduling.
Payload IQ was not decoded and no RF response is inferred. The final 460800
profile was installed and verified with radio off. The physical source-off
trial is complete.

Each profile's three `capture-NN.cap20` payloads and matching
`.capture.json` receipts are retained in separate `115200` and `460800`
subdirectories.
The capture receipts record COM port, header/payload CRC-32, received count,
payload hash and receiver end checks. Analyze only those matched source-off
groups with a six-entry `matched-run-order.json`. Use schema
`sdr8266-com12-matched-rawburst-015-source-off-run-order/1`, result `PASS`,
port `COM12`, firmware `0.1.5`, CPU 160 MHz, channel 1, sample count 2,048,
and source mode `source-off`. Each entry records `sequence_index` (1–6),
`pair_index` (1–3), `baud`, `group` (`115200` or `460800`), `capture_file`
(payload filename), and `capture_receipt_sha256` (uppercase SHA-256 of its
matching `.capture.json` sidecar). Entries must follow the AB/BA/AB schedule
above and bind each of the six distinct capture receipts.
Analyze the groups with:

```powershell
.\.venv\Scripts\python.exe tools\analyze_com12_matched_rawburst_015_baud_20261130.py `
  --115200-dir evidence\physical\auxiliary\esp8266-com12-matched-0.1.5-source-off-20261130\115200 `
  --460800-dir evidence\physical\auxiliary\esp8266-com12-matched-0.1.5-source-off-20261130\460800 `
  --run-order evidence\physical\auxiliary\esp8266-com12-matched-0.1.5-source-off-20261130\matched-run-order.json `
  --output evidence\physical\auxiliary\esp8266-com12-matched-0.1.5-source-off-20261130\matched-analysis.json
```

The analyzer requires exactly three matching captures per baud and rejects
the wrong sequence, duplicate slots, receipt hash mismatches, other firmware
versions or any host-commanded source. It hashes, sizes and CRC-checks payload
bytes without unpacking CAP20 words. The earlier 0.1.4 source-off and 0.1.5
controlled-source groups remain separate historical data.

Build and qualify the targets from the repository root:

```powershell
Set-Location specimens\rawburst
..\..\.venv\Scripts\pio.exe run
cd ..\..
.\.venv\Scripts\python.exe tools\qualify_rawburst_map.py `
  --elf specimens\rawburst\.pio\build\rawburst\firmware.elf `
  --output evidence\build\rawburst-memory-map.json
```

Build the 160 MHz variant and check its independently linked map with:

```powershell
Set-Location specimens\rawburst
..\..\.venv\Scripts\pio.exe run -e rawburst160
cd ..\..
.\.venv\Scripts\python.exe tools\qualify_rawburst_map.py `
  --elf specimens\rawburst\.pio\build\rawburst160\firmware.elf `
  --output evidence\build\rawburst-memory-map-160mhz-20261130.json
```

Build the 460800-baud profile and qualify the linked SRAM layout independently:

```powershell
Set-Location specimens\rawburst
..\..\.venv\Scripts\pio.exe run -e rawburst460800
cd ..\..
.\.venv\Scripts\python.exe tools\qualify_rawburst_map.py `
  --elf specimens\rawburst\.pio\build\rawburst460800\firmware.elf `
  --output evidence\build\rawburst-memory-map-460800baud-20261130.json
.\.venv\Scripts\python.exe tools\firmware_receipts.py `
  --output-dir evidence\build `
  --binary-dir dist\rawburst-0.1.5 `
  --environment rawburst460800
```

Build and qualify the matched 0.1.5 / 115200 profile with:

```powershell
Set-Location specimens\rawburst
..\..\.venv\Scripts\pio.exe run -e rawburst015115200
cd ..\..
.\.venv\Scripts\python.exe tools\qualify_rawburst_map.py `
  --elf specimens\rawburst\.pio\build\rawburst015115200\firmware.elf `
  --output evidence\build\rawburst-memory-map-0.1.5-115200baud-20261130.json
.\.venv\Scripts\python.exe tools\firmware_receipts.py `
  --output-dir evidence\build `
  --binary-dir dist\rawburst-0.1.5-115200 `
  --environment rawburst015115200
```

The image may be uploaded through the ESP8266 ROM loader at 115200 baud, but
the running application and host instrument must both use 460800 baud:

```powershell
.\.venv\Scripts\pio.exe run -d specimens\rawburst -e rawburst460800 -t upload --upload-port COM21
.\.venv\Scripts\python.exe tools\rawburst_info.py --board A --port COM21 --baud 460800
```

Only run the upload after re-enumerating ports and positively matching COM21
to Board A. For the next physical pass, the read-only ROM identity checks are:

```powershell
.\.venv\Scripts\python.exe tools\sdr8266.py ports
.\.venv\Scripts\python.exe -m esptool --chip esp8266 --port COM21 --baud 115200 chip_id
.\.venv\Scripts\python.exe -m esptool --chip esp8266 --port COM21 --baud 115200 flash_id
```

Confirm ESP8266EX and the expected 4 MiB flash, query the current firmware with
its matching status utility at its current baud, require radio-off, and verify
the private original backup hash before writing. If recovery is needed,
re-enter the board's established ESP8266 ROM download mode and restore the
verified private image at 115200 baud:

```powershell
.\.venv\Scripts\python.exe -m esptool --chip esp8266 --port COM21 --baud 115200 `
  write_flash --flash_size keep --flash_mode keep 0x000000 `
  C:\cyd-diviner\private-backups\SDR8266\com21-original-4m.bin
```

Verify the write and re-query status before resuming experiments. Do not try
the application-rate baud in ROM mode.

The capture engine writes 2,048 packed words at `0x3FFE8000` and has sixteen
guard words after them. The saved copy remains in `.bss`. Both the target
startup checks and the host ELF-map gate require `_data_start` and the capture
object at the expected base, `.bss` after the 0x2040-byte storage, and the
entire saved copy inside `.bss`. This is tied to the pinned core and toolchain;
requalify it after any build change. A static map PASS does not establish
runtime DMA safety.

## Radio and capture control

Boot selects Wi-Fi off, requests PHY sleep and reports whether the SDK mode
readback is `NULL_MODE`. No tuning or raw capture is started at boot. The
serial command surface is deliberately small:

- `INFO?` reports firmware, chip family, clock, flash size, radio state and
  map gate without a unique chip identifier. Version 0.1.1 also reports the
  requested RX PLL units and explicitly says that the PLL has no hardware
  readback.
- `INIT <channel> [rx-pll-offset-units]` enables station receive on channels
  1–13, disables
  autoconnect, disconnects and applies the minimum fixed RF/VGA receive-gain
  setting. The optional RX offset is limited to −12..+12 nominal PLL units
  and defaults to zero. The firmware acknowledges the requested value, then
  issues a return-to-center call on shutdown; neither is hardware readback. It
  does not associate or scan. The receive session expires after eight seconds.
- `CAP20 <count>` takes one 2–2,048 sample snapshot, checks completion/count,
  unwritten words, overrun region and guards, then disables the radio before
  serial transfer.
- `OFF` explicitly disarms and selects radio-off state.

Firmware 0.1.1 contains no custom transmission routine. Capture is allowed
only with a controlled owner-operated source; do not capture ambient
third-party communications. The host command requires an explicit COM port
and source label, validates the expected ESP8266/radio-off preflight, checks
the CAP20 payload CRC and post-capture guard/radio-off status, and stores the
raw payload and a sanitized receipt. Any nonzero RX PLL setting requires an
explicit peer TX port, so the host cannot use this control for ambient tuning:

```powershell
.\.venv\Scripts\python.exe tools\capture_rawburst.py `
  --port COM21 --source-port COM24 --channel 1 --samples 2048 `
  --sample-rate-hz 40000000 `
  --source-label "board-b-owned-channel-1-fixture" `
  --output evidence\physical\rx\rawburst-board-a-active-04.cap20
```

For an offset experiment, make the receiver LO shift explicit and retain a
separate setting for the controlled source. This example requests Board A RX
offset +12 and Board B TX offset −12; the requested offsets are not calibrated
frequencies:

```powershell
.\.venv\Scripts\python.exe tools\capture_rawburst.py `
  --port COM21 --source-port COM24 --channel 1 --samples 2048 `
  --receiver-pll-offset-units 12 --source-pll-offset-units -12 `
  --sample-rate-hz 40000000 `
  --source-label "board-b-owned-channel-1-fixture" `
  --output evidence\physical\rx\rawburst-rxlo12-txminus12.cap20
```

The `40,000,000` value above is an explicit replay assumption from the
upstream nominal rate, not a local sample-clock measurement. The receipt keeps
it labelled as user-supplied and unmeasured. The firmware reports the
trigger-to-DONE CPU cycle count separately; it is not by itself a calibrated
sample-rate measurement.

Decode an acquired payload using the host-only decoder:

```powershell
.\.venv\Scripts\python.exe tools\decode_rawburst.py `
  --input evidence\physical\rx\rawburst-board-a-active-04.cap20 `
  --encoding cap20 --samples 2048 --sample-rate-hz 40000000 `
  --output evidence\physical\rx\rawburst-board-a-active-04.cf32
```

## Current disposition

The pinned target image builds and its linked SRAM layout passes the static
gate. Host tests cover the layout parser, serial preflight, CRC rejection,
guard failure, radio-off receipt and RAW32/CAP20 equivalence. The target was
flashed to Board A / COM21 after a fresh ESP8266EX / 4 MiB / 80 MHz preflight.
Four bounded 2,048-sample captures were made with Board B / COM24's fixed,
low-power channel-1 toneburst as the controlled source. All four returned
5,120 payload bytes with valid CRC, exact sample count, zero unwritten,
overrun, or guard errors, and Board A radio-off readback. The source controller
reported `TX_STOPPED` with its shutdown checks passing after each capture.

The fourth run's host request-to-payload time was 576.21 ms (71.09 kbit/s
effective payload rate) and its request-to-END time was 581.83 ms. These values
include the target snapshot, protocol framing, UART delivery and host
scheduling; they are not pure UART goodput. The target reported 4,138 CPU
cycles from trigger to DONE. Neither quantity calibrates the internal sample
clock. The decoder uses the explicitly supplied 40 MS/s upstream replay
assumption; it is not a local measurement.

The four replays have a strongest FFT bin at 0 Hz. The fourth has dimensionless
I/Q RMS 0.49474 and a strongest-bin level of −7.48 dBFS under that unmeasured
sample-rate assumption. This is compatible with a centered source, receiver
DC, or their mixture. No source-off raw snapshot was collected because that
could record uncontrolled ambient traffic, and the source firmware does not
provide gate-state readback at the instant of the raw capture. Source-specific
raw-I/Q detection, calibrated spectrum/sensitivity, and receiver bandwidth are
therefore **INCONCLUSIVE / NOT-RUN**. Runtime count, CRC, guard and post-capture
radio-off checks passed on the four bounded captures; they do not prove
continuous DMA safety or capture continuity.

After the experiment, Board A was restored to RX 0.1.16 and independently
identified as ESP8266EX / 4 MiB / 80 MHz with AGC restored and radio off. Board
B remains TX 0.1.16 with radio off and shutdown checks passing. The rawburst
image and evidence remain available for reproduction; the active Board A image
is RX 0.1.16.

## Controlled TX-offset response

Four further CAP20 captures used Board B's fixed channel-1 source with
requested TX PLL offsets of +12 and −12 units, two captures per setting. The
firmware acknowledged each setting; the source controller then stopped the
session, restored offset zero and reported radio off after each capture. Four
earlier centered-source captures provide the zero-offset comparison. The
[portable analysis receipt](../../evidence/physical/rx/rawburst-offset-scan-with-center-portable-20261129T1742Z.analysis.json)
revalidates all eight payload hashes and records a minimum lag-one coherence
of 0.99846. The median +12/−12 phase-slope difference is 0.00061147
cycles/sample. At the explicitly assumed 40 MS/s replay rate this corresponds
to 24.46 kHz, 1.044× the nominal 23.44 kHz difference for the requested PLL
steps. The analysis passes its predeclared relative-response gate: the
sample-domain slope consistently follows the sign and size of the owned
source's requested offset.

This supports source-correlated response in finite raw-I/Q records. The
requested 976.5625 Hz per PLL unit and 40 MS/s replay rate are not calibrated,
and there was no direct TX gate-state readback at the snapshot instant. It does
not establish absolute carrier frequency, RF power, receiver bandwidth,
sensitivity, compliance or continuous capture. Board A was restored to RX
0.1.16 and Board B stayed on TX 0.1.16; fresh probes confirm both radios off
([Board A](../../evidence/physical/rx/board-a-post-rawburst-offset-20261129T1742Z.json),
[Board B](../../evidence/physical/tx/board-b-post-rawburst-offset-20261129T1741Z.json)).

The subsequent preregistered multilevel scan added two captures each at ±3,
±6 and ±9 units, for 20 total records across −12..+12 plus four center
controls. The [hash-linked receipt](../../evidence/physical/rx/rawburst-offset-multilevel-fit-20261129T1752Z.analysis.json)
passes payload/integrity validation but **fails** the full-range monotonicity
and R²≥0.95 criterion (R²=0.8063). The center-to-positive branch is monotonic
(post-hoc R²=0.9723); the negative branch is not (R²=0.3730). At −9 the two
estimates span 0.050–0.925 phase cycles across the 2,048-sample record under
the supplied 40 MS/s assumption. Near-zero IF interacting with mean removal
and the short record is a plausible explanation, not a proven cause. The
independent ±12 contrast gate remains PASS, but the short-record estimator is
not reliable across the full range. Both boards were restored/probed radio-off
([A](../../evidence/physical/rx/board-a-post-rawburst-multilevel-20261129T1754Z.json),
[B](../../evidence/physical/tx/board-b-post-rawburst-multilevel-20261129T1754Z.json)).

## RX PLL offset scan — rawburst 0.1.1

The 0.1.1 image adds `INIT <channel> <rx-pll-offset-units>` with a bounded
−12..+12 request to the private `set_rf_freq_offset` helper. INFO and INIT
state explicitly that this helper has no hardware readback. After a capture,
the firmware issues a center request before radio shutdown; the host records
that software action without claiming synthesizer readback.

The 2026-11-29 preregistered scan used Board A RX +12 and Board B TX −12, −9,
−6, −3, 0, +3 and +6 twice each. All 14 physical CAP20 records passed
framing, hash, target bounds and off-state checks. The [hash-rechecking
analysis](../../evidence/physical/rx/rawburst-rxlo-offset-20261129T1825Z/scan-analysis.json)
passes its sample-domain gate with minimum coherence 0.99397, monotonic group
medians and R² 0.95366. Requested TX and RX PLL settings, and the 40 MS/s
replay rate, are not calibrated. The TX gate was not read at the exact capture
instant; no absolute RF or compliance claim follows.

Reproduce the fixed capture sequence into a new empty directory:

```powershell
.\.venv\Scripts\python.exe tools\run_rawburst_rxlo_scan.py `
  --receiver-port COM21 --source-port COM24 `
  --output-dir evidence\physical\rx\rawburst-rxlo-offset-<new-run-id>
```

Then analyze the hash-checked payloads with:

```powershell
.\.venv\Scripts\python.exe tools\qualify_rawburst_rxlo_scan.py `
  --capture-dir evidence\physical\rx\rawburst-rxlo-offset-<run-id> `
  --sample-rate-hz 40000000 --receiver-pll-offset-units 12 `
  --source-pll-offset-units -12 --source-pll-offset-units -9 `
  --source-pll-offset-units -6 --source-pll-offset-units -3 `
  --source-pll-offset-units 0 --source-pll-offset-units 3 `
  --source-pll-offset-units 6 `
  --output evidence\physical\rx\rawburst-rxlo-offset-<run-id>\scan-analysis.json
```

The scan command never overwrites an existing run directory and continues the
declared sequence after recording an individual capture failure.

The same fixed runner supports the preregistered role-reversed replication:

```powershell
.\.venv\Scripts\python.exe tools\run_rawburst_rxlo_scan.py `
  --receiver-port COM24 --source-port COM21 `
  --output-dir evidence\physical\rx\rawburst-rxlo-role-reversed-<new-run-id>
```

In that run Board B is the rawburst receiver and Board A is the bounded TX
source. Reidentify and verify radio-off state on both ports before flashing;
keep the replication's analysis separate from the first scan.

The 2026-11-29 role-reversed run completed all 14 captures with valid CAP20
counts, CRCs, payload hashes and shutdown checks. Its independent [analysis](../../evidence/physical/rx/rawburst-rxlo-role-reversed-20261129T1840Z/scan-analysis.json)
failed the preregistered phase-slope response gate: minimum coherence 0.99765,
nonmonotonic group medians and R² 0.91944 (required ≥0.95). The original
Board-A-receiver scan remains a separate PASS at R² 0.95366; do not pool the
two runs. The requested PLL offsets and 40 MS/s replay rate remain
uncalibrated, and the TX gate state is unknown at the short snapshot instant.
Both boards were restored to RX/TX 0.1.16 and freshly report radio off; see the
[physical result](../../docs/RX-PHYSICAL-TEST.md#role-reversed-rx-lo-replication-result--2026-11-29-1837-1838-utc).

## Rawburst 0.1.2 counter timing scan

Rawburst 0.1.2 adds one decimal field to the `DATA` line while leaving the
packed CAP20 payload and CRC unchanged:

```text
DATA <count> <crc32> <capture-counter-start-to-DONE-cycles> <command-recognition-to-counter-start-cycles>
```

The first count starts immediately before capture-control, arm and pulse
register writes and ends when `DONE` is first observed. It includes those
control writes and status polling. The second starts when a complete `CAP20`
line is recognized and ends at the shared counter start; it includes count
validation, receiver checks, interrupt masking and initialization of all 2,048
sentinel words. These intervals use the ESP8266 CCOUNT CPU counter. The
firmware-reported 80 MHz clock is not independently calibrated.

The preregistered [24-capture randomized protocol](../../evidence/physical/rx/rawburst-cadence-preregistration-20261129.json)
uses Board A as the finite receiver and Board B as a one-shot 30 ms channel-1
source. Its count sweep measures target capture-counter timing versus requested
capture words; it does not measure the undocumented RF ADC rate or establish a
continuous stream. The live source gate is queried before each CAP20 request.
The host analyzer reports a conditional timing budget but cannot directly read
the RF gate at the acquisition instant or account for unmeasured host/USB queue
delay.

Build and verify the new receiver before flashing:

```powershell
Set-Location specimens\rawburst
..\..\.venv\Scripts\pio.exe run
Set-Location ..\..
.venv\Scripts\python.exe tools\qualify_rawburst_map.py `
  --elf specimens\rawburst\.pio\build\rawburst\firmware.elf `
  --output evidence\build\rawburst-memory-map-0.1.2.json
```

After a fresh COM21/COM24 identity and radio-off preflight, run into a new
empty directory and analyze without modifying the capture set:

```powershell
.venv\Scripts\python.exe tools\run_rawburst_cadence_scan.py `
  --receiver-port COM21 --source-port COM24 `
  --output-dir evidence\physical\rx\rawburst-cadence-<new-run-id>
.venv\Scripts\python.exe tools\analyze_rawburst_cadence_scan.py `
  --capture-dir evidence\physical\rx\rawburst-cadence-<new-run-id> `
  --output evidence\physical\rx\rawburst-cadence-<new-run-id>\scan-analysis.json
```

The acceptance checks, including a 1,000 µs minimum residual in the nominal
80 MHz gate budget, are fixed in the preregistration. Any budget PASS is
conditional and does not prove direct source overlap. Absolute sample rate in
Hz remains **INCONCLUSIVE** without independent CPU and acquisition-clock
calibration.

### First 0.1.2 physical result

The 24-capture randomized Board A / Board B run completed with valid CAP20
framing, CRCs, payload hashes, guards, receiver shutdown, and TX stop checks in
every trial. The preregistered cadence gate **FAILED**: the overall fit was
1.6073 CPU cycles/requested sample with R²=0.96792 (required ≥0.98), the
maximum per-count-median residual was 11.78% of fitted span (allowed ≤10%), and
the 256- and 512-sample medians both measured 2,541 cycles. Four block slopes
were identical, so their CV was 0%. The exact per-count results and conditional
source-gate budgets are in the hash-checked
[analysis receipt](../../evidence/physical/rx/rawburst-cadence-20261130T0013Z/scan-analysis.json).
Keep this FAIL as the first-version result; do not retune its gates.

The nominal 80 MHz budget passed conditionally in all 24 trials, with a
minimum estimated remaining margin of about 22.03 ms through observed DONE.
That estimate uses the reported CPU rate, host timestamps, and ideal UART
wire-time. It does not measure host/USB queue delay or directly observe the RF
gate at acquisition.

## Rawburst 0.1.3 counter boundary and CCOUNT calibration

Rawburst 0.1.3 preserves the CAP20 wire payload and changes the capture-start
counter boundary to the historical location immediately after the `armed`
register read and immediately before the pulse write. The `capture start to
DONE` interval therefore covers the pulse control writes and polling through
the first observed DONE. The `command recognition to capture start` interval
begins after the full `CAP20` line is recognized and includes validation,
receiver checks, sentinel fill, count/arm programming, and the `armed` read.
These are distinct intervals from 0.1.2, whose start was taken before count
and arm programming.

Firmware 0.1.3 also accepts `CCOUNT? <sequence>` only when the receiver is
radio-off. The command reads the ESP8266 processor cycle counter and does not
initialize Wi-Fi, enable the PHY, or capture RF. Reproduce the preregistered
calibration on the identified Board A / COM21 with:

```powershell
.venv\Scripts\python.exe tools\calibrate_rawburst_ccount.py `
  --board A --port COM21 `
  --output evidence\physical\rx\board-a-rawburst-ccount-calibration-<new-run-id>.json
```

The 2026-11-30 Board A calibration passed with 101/101 samples retained,
80.001407 MHz estimated CCOUNT rate, R²=0.9999999990, −7.19 ppm first/second
half difference, and 5.55 ms median request/reply RTT. The hash-linked
[physical receipt](../../evidence/physical/rx/board-a-rawburst-ccount-calibration-20261130T0033Z.json)
records the host QPC timing brackets. This calibrates the CPU counter rate;
the RF acquisition sample clock remains **unmeasured**.

### Focused high-count result — rawburst 0.1.3

The first 0.1.2 scan failed its full-range cadence gate, with a flat 256/512
median. A separate preregistration therefore focused on 1,024–2,048 samples
using rawburst 0.1.3's corrected capture-start boundary. The unchanged gates
were applied prospectively to five randomized blocks and five counts. All
25/25 physical captures passed payload count, CRC, hash, guard and radio-off
checks; the TX source stop checks passed in all 25 trials. The focused cadence
gate **PASS**ed: the least-squares slope was 2.00390625 CPU cycles per requested
CAP20 word (95% normal-approximation interval 1.998929–2.008883), R²=0.999963,
group-median residual fraction 0.263%, and each count's five observed values
were identical. The five block slopes also matched exactly (CV=0%).

At the firmware-reported 80 MHz, this slope corresponds to about 39.92 million
requested CAP20 words/s through the finite capture/DONE path. It is not an RF
ADC/sample-rate measurement or host-delivered rate. Live gate admission passed;
the nominal gate-budget margin through observed DONE was at least 21.82 ms, but
host/USB queue delay was not measured and the exact acquisition gate was not
read back. See the [preregistration](../../evidence/physical/rx/rawburst-cadence-high-count-preregistration-20261130.json),
[run and raw captures](../../evidence/physical/rx/rawburst-cadence-high-count-20261130T0040Z),
the [metadata-correction record](../../evidence/physical/rx/rawburst-cadence-high-count-20261130T0040Z/metadata-correction.json),
and [hash-checked analysis](../../evidence/physical/rx/rawburst-cadence-high-count-20261130T0040Z/scan-analysis.json).

### Same-board temporal repeat

A second independently randomized 25-capture run on Board A / COM21 with Board
B / COM24 as the bounded source exactly repeated the focused cadence result:
2.00390625 CCOUNT cycles/requested word, R²=0.9999631, and zero block-slope
variation. All capture and source-stop checks passed, and the analysis verified
51 run artifacts. This strengthens temporal repeatability on that board pair;
it is not an independent receiver-board replication. The source gate remains
conditionally timed, and the absolute RF acquisition rate remains unmeasured.
See the [repeat run](../../evidence/physical/rx/rawburst-cadence-high-count-repeat-20261130T0116Z),
[preregistration](../../evidence/physical/rx/rawburst-cadence-high-count-repeat-preregistration-20261130.json)
and [analysis](../../evidence/physical/rx/rawburst-cadence-high-count-repeat-20261130T0116Z/scan-analysis.json).

## Matched Board A / Board C follow-up — 2026-11-30

Rawburst 0.1.5 / 160 MHz / 460800 baud was tested on both receivers against
Board B TX 0.1.18 with 56 finite captures, paired source-off controls and a
frozen seven-offset phase-slope gate. Every acquisition-integrity and source
shutdown gate passed. Board C's active phase response passed (R² 0.98923),
Board A's full-range response did not (R² 0.92089); the matched replication is
**INCONCLUSIVE**. This points toward an uncalibrated receiver-specific
near-DC/LO difference, but does not establish its cause. The complete
[preregistration](../../evidence/physical/esp8266-matched-rx-replication-20261130/preregistration.json),
[run/analysis](../../evidence/physical/esp8266-matched-rx-replication-20261130/run-001/analysis.json),
[batch summary](../../evidence/physical/esp8266-matched-rx-replication-20261130/batch-summary.json)
and [final safe-off state](../../evidence/physical/esp8266-matched-rx-replication-20261130/final-safe-off.json)
are retained. Board A was restored to rawburst 0.1.3 / 80 MHz; Board C
remains rawburst 0.1.5 / 160 MHz / 460800 baud. Both receivers finished radio
off. No calibrated RF sample clock or absolute frequency was measured.

## Rawburst 0.1.6 selector telemetry profile

The `rawburst080selector` PlatformIO environment builds the bounded 2,048-sample CAP20 receiver at 80 MHz / 115200 baud with `SDR_REPORT_PHY_XTAL_SELECTOR=1`. INIT reports the PHY selector sampled after channel setup and whether the requested nonzero RX offset branch called `set_rf_freq_offset`. The flag does not report center-restoration calls; OFF receipts cover restoration separately.

The build output is `specimens/rawburst/.pio/build/rawburst080selector/firmware.bin`; the retained image and target/map receipts are indexed under `dist/rawburst-selector-0.1.6/` and `evidence/build/`. The 8,192-byte capture buffer and 64-byte guard pass the same static SRAM placement gate as the prior receiver. Selector telemetry is implementation evidence only; the PHY does not expose requested-offset hardware readback, and the nominal 40 MS/s replay rate remains uncalibrated.

## RAW32 full-word diagnostic profile — 0.1.7

The `rawburst080raw32` environment builds the same bounded capture engine at
80 MHz and 115200 baud. It adds a separate `RAW32` framing path that transports
each captured word as four little-endian bytes and calculates CRC-32 over all
four bytes. The existing CAP20 command and encoding remain available. Only this
profile advertises `raw32_capable=true` and `raw32_encoding=raw32-le-u32`.

The low 20 bits retain the established signed 10-bit A/B code interpretation.
Bits 20–31 are reported as opaque. For this acquisition they begin as the
known upper-bit sentinel `0x5AA`; the diagnostic reports per-capture sentinel
match fractions, upper-bit histograms and bit counts. Those fields do not
identify ADC width, sample extension, source association or calibrated RF
values. The nominal 40 MS/s remains user-supplied metadata.

The linked build receipt is
[`rx-rawburst-raw32-0.1.7.json`](../../evidence/build/rx-rawburst-raw32-0.1.7.json);
the preserved flashable image is
[`sdr8266-rx-rawburst-raw32-0.1.7.bin`](../../dist/rawburst-0.1.7/sdr8266-rx-rawburst-raw32-0.1.7.bin)
with its [SHA256SUMS file](../../dist/rawburst-0.1.7/SHA256SUMS.txt);
the SRAM receipt is
[`rawburst-memory-map-0.1.7-raw32.json`](../../evidence/build/rawburst-memory-map-0.1.7-raw32.json).
The 2,048-word buffer is 8,192 bytes at `0x3FFE8000`, followed by the 64-byte
guard; the saved copy and heap placement pass the linked map checks. The
physical run needs its own successful acquisition and safe-off receipts.

The focused physical screen is prepared by
[`prepare_raw32_preflight.py`](../../tools/prepare_raw32_preflight.py), which
collects fresh status-only Board A/B/C identities and explicit port bindings.
After freezing and committing the resulting preregistration, the ordered
installer flashes Board A first while Board C retains its distinct profile,
then flashes Board C. Both installs use esptool write verification and exact
image-length readback SHA-256. Run the bounded six-capture A/C schedule with
Board B's existing fixed 30 ms source path, analyze the opaque upper bits and
run the independent standard-library verifier. Restore A to 0.1.3 and C to
0.1.5 with readback hashes; the final closure verifier checks all three
software-reported radio-off states.

Preflight also freezes a SHA-256 fingerprint of each CH340 hardware ID without
retaining the raw adapter ID. It requires three unique fingerprints and
performs identity-gated receiver OFF / source ESTOP closure, recording the
initial profile result separately from the final safe-off result. Later install,
capture and restore operations recheck each frozen port-to-fingerprint mapping
before status, flash, capture or stop commands. If enumeration or identity
changes, the operation aborts before proceeding; reidentify all three boards
before resuming.

```powershell
$batch = "evidence\physical\esp8266-raw32-matched-receivers-20261130"
$preflight = "$batch\preflight-<fresh-run-id>"
$plan = "$batch\preregistration.json"
$install = "$batch\installation.json"
$run = "$batch\run-001"
$portA = "<live-Board-A-port>"
$portB = "<live-Board-B-port>"
$portC = "<live-Board-C-port>"

.venv\Scripts\python.exe tools\prepare_raw32_preflight.py `
  --board-a-port $portA --board-b-port $portB --board-c-port $portC `
  --output-dir $preflight
.venv\Scripts\python.exe tools\preregister_raw32_matched_receivers.py `
  --preflight-dir $preflight --output $plan
# Commit and push the frozen preregistration before any install or RF event.
.venv\Scripts\python.exe tools\install_raw32_matched_receivers.py `
  --preregistration $plan --output $install
.venv\Scripts\python.exe tools\run_raw32_matched_receiver_batch.py `
  --preregistration $plan --installation-receipt $install --output-dir $run
.venv\Scripts\python.exe tools\analyze_raw32_matched_receiver_batch.py `
  --preregistration $plan --run-order "$run\run-order.json" `
  --output "$run\analysis.json"
.venv\Scripts\python.exe tools\verify_raw32_matched_receiver_batch.py `
  --preregistration $plan --run-order "$run\run-order.json" `
  --analysis "$run\analysis.json" --output "$run\independent-verification.json"
.venv\Scripts\python.exe tools\restore_raw32_matched_receivers.py `
  --preregistration $plan --installation-receipt $install `
  --run-order "$run\run-order.json" --output "$batch\restoration.json"
.venv\Scripts\python.exe tools\verify_raw32_restoration.py `
  --preregistration $plan --installation-receipt $install `
  --restoration-receipt "$batch\restoration.json" `
  --run-order "$run\run-order.json" --output "$batch\restoration-verification.json"
```

The runner aborts on the first identity, count, CRC, guard, sequence, source
gate, stop or radio-off failure and records a failure run order. Keyboard
interrupt is retained and triggers final receiver OFF and source ESTOP checks.
If preflight is interrupted inside one of those stop calls, the serial context
is closed, the same CH340 identity is rechecked, and the bounded stop is retried
once for that board. Both attempts are retained; an interrupted preflight still
returns **FAIL** even when the retry verifies radio-off.
The separate restoration step is required before declaring session closure.
At the current handover, no ESP8266 CH340 interface was present in Windows
metadata enumeration, so installation and acquisition remain **NOT-RUN**.

## RAW32 prefill-selection screen — 0.1.8

The isolated `specimens/rawburst018` target adds two exact RAW32 prefill tokens,
`5AA` and `A55`, trailer echo, and a full 2,048-word readback/CRC before each
capture is armed. A mismatch requests radio-off and fails the capture before
the source gate. It leaves the committed 0.1.7 image and parser unchanged.

The 32-capture physical design crosses receiver A/C, selected prefill, and
Board B source-off/bounded-active state in four randomized blocks. Each
receiver/prefill pair contains adjacent source-off and one explicit 30 ms
Board B event, with pair order counterbalanced. Four blocks are screening
replicates; words inside a capture are not treated as independent trials.
Integrity, source state, and the opaque upper-word pattern score are separate
gates. Source-on/off histogram distance is descriptive only; this screen does
not qualify source attribution or interpret the upper bits as ADC/IQ data.

Build and qualify the isolated image with:

```powershell
.venv\Scripts\pio.exe run -d specimens\rawburst018
.venv\Scripts\python.exe tools\qualify_rawburst_map.py `
  --elf specimens\rawburst018\.pio\build\rawburst018080raw32\firmware.elf `
  --output evidence\build\rawburst-memory-map-0.1.8-raw32.json
.venv\Scripts\python.exe tools\build_rawburst018_receipt.py
```

The first installed 0.1.8 plan,
[`preregistration-20261130T2200Z.json`](../../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/preregistration-20261130T2200Z.json),
is preserved with its **FAIL** run receipt. Its command-to-capture timing gate
reused the prefill-free 0.1.7 `<80,000`-cycle bound even though 0.1.8 includes
the full prefill write/readback in that counter. The replacement plan is
[`preregistration-20261130T2237Z.json`](../../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/preregistration-20261130T2237Z.json),
which binds the version-scoped host parser and a fresh post-restoration A/B/C
off-state check. Its SHA-256 is
`073320FF3D1B1A7C8411C9937F15ABAEADC3BA1973DB83E19C868CBD71FDFAF7`; direct
source/artifact/map/preflight validation passed. The plan was committed and
hosted-qualified before use. The completed second attempt is recorded below;
this frozen plan and its output paths must not be executed again. The
identity-gated installer flashed A then C and verified complete image
readbacks. The command sequence below preserves the exact invocation; use a
new preflight, plan and receipt paths for any later experiment.

```powershell
$Py = '.\.venv\Scripts\python.exe'
$Batch = 'evidence/physical/rawburst-0.1.8-prefill-screen-20261130'
$Plan = Join-Path $Batch 'preregistration-20261130T2237Z.json'
$Install = Join-Path $Batch 'installation-20261130T2237Z.json'
$RunDir = Join-Path $Batch 'run-0.1.8-screen-02'
$RunOrder = Join-Path $RunDir 'run-order.json'

& $Py tools/install_rawburst018_prefill_receivers.py --preregistration $Plan --output $Install
if ($LASTEXITCODE -ne 0) {
  if (-not (Test-Path $Install)) { throw 'No installation receipt; stop. Do not run the screen.' }
  & $Py tools/restore_rawburst018_prefill_receivers.py --preregistration $Plan --installation-receipt $Install --output (Join-Path $Batch 'restoration-after-install-failure.json')
  throw 'Install did not PASS; inspect recovery receipt, do not run the screen.'
}

& $Py tools/run_rawburst018_prefill_screen.py --preregistration $Plan --installation-receipt $Install --output-dir $RunDir
$RunExit = $LASTEXITCODE

if (Test-Path $RunOrder) {
  $Restore = Join-Path $Batch 'restoration-20261130T2237Z.json'
  & $Py tools/restore_rawburst018_prefill_receivers.py --preregistration $Plan --installation-receipt $Install --run-order $RunOrder --output $Restore
} else {
  $Restore = Join-Path $Batch 'restoration-no-run-order-20261130T2237Z.json'
  & $Py tools/restore_rawburst018_prefill_receivers.py --preregistration $Plan --installation-receipt $Install --output $Restore
}
$RestoreExit = $LASTEXITCODE
if ($RestoreExit -ne 0) { throw 'Restoration did not PASS; keep the boards untouched and resolve recovery before analysis.' }

if ($RunExit -eq 0 -and (Test-Path $RunOrder) -and $RestoreExit -eq 0) {
  & $Py tools/analyze_rawburst018_prefill_screen.py --preregistration $Plan --run-order $RunOrder --output (Join-Path $RunDir 'analysis.json')
  if ($LASTEXITCODE -ne 0) { throw 'Analysis did not PASS; retain restoration evidence and stop claims.' }
  & $Py tools/verify_rawburst018_prefill_restoration.py --preregistration $Plan --installation-receipt $Install --run-order $RunOrder --restoration-receipt $Restore --output (Join-Path $Batch 'restoration-verification-20261130T2237Z.json')
}
```

The runner stops at the first identity, prefill-readback, capture-integrity or
source-stop failure, preserves partial evidence and closes all three boards
radio-off. Restore A to rawburst 0.1.3 / 80 MHz / 115200 and C to rawburst
0.1.5 / 160 MHz / 460800 with exact write/readback hashes. The final
verification binds the run-order, restoration and all three safe-off states.

If the runner exits before creating `run-order.json`, still run restoration but
omit its optional `--run-order` argument. This recovery path restores each
identified receiver and ESTOPs Board B, and must report
`RESTORED-UNVERIFIED`. If a partial `run-order.json` exists, pass it to
restoration; do not retry or replace a failed capture. The independent verifier
reports PASS only after a complete 32-capture run and full restoration.

### Completed run 02 — 2026-11-30

Installation, all 32 capture integrity checks, all-board safe-off, exact A/C
restoration, and independent restoration verification passed. The frozen
prefill-follow analysis remains **FAIL**: all four cells scored 0.0, and all
65,536 returned words had upper bits `0x003`. A separate
[post-hoc lower-20 analysis](../../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/run-0.1.8-screen-02/low20-exploratory-posthoc.json)
found uncentered signed A/B code-norm RMS higher in all 16 matched active/off
pairs (median `82.6423×`, range `13.3724×`–`155.2052×`). This was not
preregistered and remains **EXPLORATORY / NOT-CONFIRMATORY**. The fixed
analysis, payloads, restoration, independent verifier and fresh 23:12 UTC
A/B/C status/off collection are linked in the
[full research report](../../research/rawburst018-prefill-screen-20261130.md).

The newest status-only check found A/COM21 rawburst 0.1.3 / 80 MHz / 115200,
B/COM24 TX 0.1.18 / 80 MHz / 115200, and C/COM12 rawburst 0.1.5 / 160 MHz /
460800, all centered/stopped and radio-off. COM28 remained unassigned and
unopened. No Pico or S3 was accessed.

The subsequent 23:36 UTC status-only collection again passed all three board
identities/profiles, centered/stopped state and radio-off checks. It supersedes
23:12 as the newest status receipt; the current report links its collection
hash. No capture or RF stimulus occurred during that recheck. The hash-validating
post-hoc analysis passes its tamper tests; full local qualification passes
669 tests and Python compileall.

## Offline sub-cycle model review

The existing 24-record CAP20 RX-LO screen can be reanalyzed with the
[sub-cycle fitter](../../python/sdr8266/rawburst_subcycle.py) and
[hash-validating analyzer](../../tools/analyze_rawburst_subcycle.py). It
compares DC-only, linear-trend and signed `±1/N` complex-tone fits, four
contiguous held-out blocks and DC/tone identifiability. The method and
post-hoc result are documented in
[`rawburst-subcycle-model.md`](../../docs/rawburst-subcycle-model.md); the
original registered result remains **INCONCLUSIVE**.
