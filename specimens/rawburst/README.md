# ESP8266 finite raw-I/Q burst specimen

This is an isolated ESP8266EX receive experiment informed by the pinned
ESPBoOm8266 raw-burst report. It uses a separate implementation and binary
from the IQ_EST/CIC receiver. It is finite snapshot acquisition, not a
continuous 40 MS/s host stream, wideband SDR claim, calibrated receiver or
general-purpose RF interface.

## Build and memory gate

The pinned target is Arduino ESP8266 core 3.1.2, PlatformIO Espressif 8266
4.2.1, ESP-12E profile, 80 MHz CPU, 40 MHz flash and DOUT. Build and qualify
the linked map from this directory:

```powershell
..\..\.venv\Scripts\pio.exe run
cd ..\..
.\.venv\Scripts\python.exe tools\qualify_rawburst_map.py `
  --elf specimens\rawburst\.pio\build\rawburst\firmware.elf `
  --output evidence\build\rawburst-memory-map.json
```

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
