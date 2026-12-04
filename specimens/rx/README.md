# RX IQ_EST specimen (profiles 0.1.16 at 80 MHz, 0.1.17 at 160 MHz)

`platformio.ini` and the matching build receipts identify the current build
profiles. The version-specific notes below preserve historical experiments
and may describe earlier candidate versions; use the exact image and receipt
admitted by each physical plan rather than this narrative as firmware
provenance.

This independent, receive-only candidate reconstructs the documented ESP8266
IQ estimator path. It is not a raw ADC FIFO. The capture represents a windowed
complex mean near the selected Wi-Fi channel's LO. It does not claim wideband
40 MS/s output, calibrated amplitude, continuous acquisition or physical RX
qualification.

## Bounded raw-register transform candidate — 0.2.0-rawreg

The separate `rxrawreg` and `rxrawreg160` PlatformIO environments compile an
opt-in diagnostic command, `RX CAPTURE_RAWREG`. This image is deliberately
limited to 64 output records and 1,024 raw IQ_EST calls at D=16. Host INFO
admission checks at least 12 KiB free heap before receiver preparation, the
firmware checks again before enabling RX and immediately before acquisition.
Its 12,288-byte raw register buffer is placed and size-checked by
[`qualify_iqest_raw_register_map.py`](../../tools/qualify_iqest_raw_register_map.py);
the candidate does not retain the full 4,096-output buffers from the ordinary
RX images. The normal `rx` and `rx160` environments remain their own profiles.

Each kind-5 S26B record stores the raw uint32 words read from
`0x600005DC`, `0x600005E0`, and `0x600005E4`, in little-endian order. At 42
records per 504-byte payload, groups of 16 cross some frame boundaries; the
host reassembles the sequenced raw stream before checking output alignment.
The capture includes normal IQ/E4 frames and raw words, verifies the exact
I/Q result, E4 stride-four series and RX_BEGIN E4 summary against the
independent application model, and stores the receiver-off acknowledgment.

One-output requests are rejected before arming because the existing
cycle-derived cadence decoder needs at least two records. The fixed physical
entry point also requires a clean source-bound build receipt and a Board C
flash/readback receipt. The capture checks live INFO against the pinned
firmware version, clock, chip and flash size, then embeds the flash receipt
identity in each result.

The physical capture command requires the tracked source-bound build receipt
and a same-session flash/readback receipt. Run it only after exact-head hosted
qualification and fresh three-board identity/off checks. The example uses a
new prefix in the established evidence directory:

```powershell
$stamp = (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssZ")
$prefix = "evidence\physical\receiver-inference-002\rawreg-capture-1-$stamp"
python tools\capture_iqest_raw_registers.py --port COM24 --output-prefix $prefix `
  --build-receipt evidence\build\rx-iqest-raw-register-0.2.0-160mhz.json `
  --flash-receipt "evidence\physical\receiver-inference-002\rawreg-flash-$stamp.json"
python tools\replay_iqest_raw_register_capture.py `
  "$($prefix).json" --output "$($prefix)-independent-replay.json"
```

The fixed capture profile performs explicit receiver preparation before
capture. Use a new prefix for each of the three predeclared repeats. A complete,
integrity-valid transform mismatch produces a durable `FAIL` receipt and
remains independently replayable. A framing, shutdown or identity problem
produces an `INCONCLUSIVE` attempt receipt with its partial wire and
preparation context. After the captures, or immediately after a post-flash
failure, restore Board C with
[`restore_iqest_raw_candidate.py`](../../tools/restore_iqest_raw_candidate.py).
That helper verifies the exact pinned 284,288-byte restoration image, performs
write verification and full-length readback, then records a status-only
rawburst 0.1.5 / 160 MHz / radio-off check in a durable receipt.
It now also requires a fresh candidate-role all-board radio-off preflight
captured immediately before the restore, with Board B back on TX 0.1.18 and
Board C still on the exact candidate profile. Save the preflight receipt and
pass it with `--candidate-role-preflight`; run a separate all-board preflight
after restoration to establish final state.

This is an application-transform conformance check. It does not reveal what
the ROM produced, establish E4 meaning or ADC sample interpretation, or
calibrate RF amplitude, sample rate or PLL offset. Use the frozen physical
method in
[`research/iqest-raw-register-replay-001/PLAN.md`](../../research/iqest-raw-register-replay-001/PLAN.md);
the first physical capture remains NOT-RUN until exact-head qualification and
fresh device identity/off-state gates pass.

## Pinned build

- PlatformIO Espressif 8266 `4.2.1`
- Arduino ESP8266 core `3.1.2` (`framework-arduinoespressif8266@3.30102.0`)
- `esp12e` 4 MiB board profile, 80 MHz CPU, 40 MHz flash clock, DOUT
- Serial `115200 8N1`, protocol v1, maximum finite capture 4096 samples
- Sample window `2^k` internal ADC conversions, with `k=8..12`
- Optional 4:1 or 16:1 box-average decimation before storing finite output samples
- Build receipt: [`evidence/build/rx-iqest-0.1.12.json`](../../evidence/build/rx-iqest-0.1.12.json)
- Image: 285,312 bytes, SHA-256 `392F86DA7E6B07542AD13E6AF99C0FD4D34EEE2A29601D8B4D6D1C7DFBC115FB` ([download](../../dist/sdr8266-rx-iqest-0.1.12.bin)).

RX 0.1.12 selects ROM IQ_EST mode 1 through `rom_iq_est_enable(1, n)` and
reports `iq_estimator_mode=1` in `INFO` and capture metadata. The preceding
0.1.11 specimen used mode 0 and remains available as a comparison image.
Upstream reports a small SNR improvement in one mode but does not establish
what the mode bit selects; this candidate tests that claim on the supplied
boards without treating it as a guaranteed improvement.

Five matched profile-0 ASK captures per mode produced 5/5 E4 frame decodes and
0/5 CF32-magnitude decodes in both modes. Mode 1's post-hoc known-bit statistic
was closer to separation on average, but remained near chance and was not an
independent decode; the comparative result is INCONCLUSIVE for a mode-1
receiver benefit. Board A was returned to the mode-0 RX 0.1.11 build after the
test. See the [RX physical report](../../docs/RX-PHYSICAL-TEST.md).

Build with `pio run` from this directory. This specimen remains independent
from the foundation diagnostic. Flashing/executing its RX command requires the
same identified-board and verified-backup discipline.

## Startup and physical capture gate

Boot disables the Wi-Fi interface and requests PHY sleep. RX 0.1.8 records the
SDK mode and helper results separately; the SDK opmode readback decides whether
the software radio state is off. No RX starts at boot.
There are no TX routines, Wi-Fi association, scans, or packet operations. A
finite receiver capture requires an explicit `RX PREPARE` or
`RX ARM OWNED_FIXTURE` followed by `RX CAPTURE <channel 1..13> <samples
64..4096> <k 8..12> [pll_offset_units -12..12]` within 15 s.
For a longer finite acquisition with the same bounded buffers, use
`RX CAPTURE_DECIMATED <channel 1..13> <output samples 64..4096> <k 8..12>
<4|16> [pll_offset_units -12..12]`.
That mode averages adjacent IQ_EST windows and reports both the decimated
output count and raw acquisition count. It lowers the delivered sample rate
and increases the capture duration by the selected factor; the result is still
a finite IQ_EST stream, not a raw ADC stream.
The optional signed PLL offset is applied only after the Wi-Fi channel has
been selected and the receiver has been prepared. Its integer unit is
1/1024 MHz (976.5625 Hz); this firmware bounds requests to ±12 units. The
`RX_BEGIN` receipt records the requested step. The PLL API has no readback, so
the field is configuration metadata rather than a measured LO frequency. A
nonzero offset is returned to channel center before the receiver is shut down.
The operator must use an authorized owner-controlled RF source. This specimen
must not be used to capture ambient third-party communications.

Each explicit receive preparation temporarily selects fixed gain RF=0/VGA=0 in
PBUS debug mode while keeping RX enabled. It
checks both PBUS gain readbacks before acknowledging preparation, then restores
AGC through `rom_pbus_workmode()` before disabling Wi-Fi. A failed gain or AGC
readback makes preparation or shutdown fail closed. The selected profile is an
experimental fixed setting, not a calibrated gain value or a default ESP8266
radio API. RF=0/VGA=5 was physically tried but saturated the E4 estimator near
6.53 million raw codes during a finite frame and did not expose ASK symbols;
VGA=0 is the minimum-baseband-gain follow-up. The gain-control method is based
on the MIT-licensed upstream SP8ESA receiver code at
commit `a5bc0f3dcf3f2ef9fabe61e0bdf4ad8158166b3e`; our firmware independently
implements only the bounded gain selection and restoration needed here.

The ARM text is an operator checkpoint, not a technical proof of source identity.
The host tool requires a nonempty source label and keeps exact identity/source
metadata in the capture receipt. Earlier RX 0.1.1 finite captures using the
bounded owner-controlled standard-Wi-Fi fixture passed on both campaign boards
at 9,439.528 IQ_EST results/s for `k=12`; see
[`RX-PHYSICAL-TEST.md`](../../docs/RX-PHYSICAL-TEST.md). This result qualifies
finite acquisition and framing only. Source attribution, calibrated sensitivity,
absolute RF level, wideband performance and continuous streaming remain
unqualified.

RX 0.1.3 was physically exercised in a two-board response screen using the
campaign's own bounded channel-13 beacon fixture. Both boards delivered all
planned finite frames at 9,365.488 results/s for `k=12` with no CRC errors or
sequence gaps. Signal-specific channel response remains inconclusive; see the
pair receipts and limitations in [`RX-PHYSICAL-TEST.md`](../../docs/RX-PHYSICAL-TEST.md).

## Sample meaning and wire format

RX 0.1.11 adds an opt-in fourth frame kind with four raw words read from
`0x60000580..0x6000058C` once per eight output IQ_EST records. The capture
command is `RX CAPTURE_MOMENTS <channel> <samples> <k> [pll_offset_units]`
or its `RX CAPTURE_MOMENTS_DECIMATED ... <4|16>` form. Host tooling requests
this only when explicitly enabled with `--capture-moments`; normal IQ/E4
captures keep their prior wire layout. The raw sidecar is `.rxmom4u32`, has a
SHA-256 receipt and records its alignment with the paired IQ stream. Register
field meaning and units are **not verified** on this board, so these words
must be treated as uninterpreted. They are not calibrated power, voltage or
complex samples. The bounded sidecar buffer supports up to 2,048 IQ_EST output
records to preserve ESP8266 runtime heap; ordinary IQ/E4 captures still allow
4,096 results.

The implementation binds ROM `rom_iq_est_enable/disable` and reads the I/Q sum
registers. It sign-extends and right-shifts each sum by `k`, yielding signed
16-bit estimator codes with the reported x64 window-mean scale. In decimated
mode it averages four or sixteen consecutive window means and E4 readings per output
record. These are relative integer codes, not calibrated volts, dBm or
sensitivity. RX 0.1.8 stores the mean of the selected number of raw E4 register readings every
fourth output result and declares that averaging in the sidecar metadata,
retaining the fixed 4,096-record I/Q buffer. Each
64-result block is sent as a paired kind-2 I/Q frame and kind-3 E4 frame, with
adjacent sequence numbers and the same first-sample header timestamp. Host
tooling validates pairing and stride, then writes the E4 vector to a
little-endian `e4u32` file with its own hash and sidecar. The series cadence is
derived from the paired I/Q cycle counters; E4 remains an uncalibrated register
statistic, not a power measurement.

The two-board physical captures observed exactly 8,475 CPU cycles per IQ_EST
result and 9,439.528 results/s at `k=12` on both boards; the 8,512-byte framed
block arrived at approximately 92.13 kbit/s with no observed gaps or CRC
errors. These finite owned-source captures do not qualify calibrated noise,
DC, image response, frequency stability, source-specific detection, continuous
acquisition or continuous host goodput. The reported upstream 40 MS/s internal
ADC rate and approximate 35.7 k complex results/s at `k=10` remain EXTERNAL
findings and must not be conflated with the measured IQ_EST output cadence.

## Raw-register timing profile 0.2.1

The `rxrawreg160timing` PlatformIO environment builds the bounded 160 MHz
raw-register candidate at 115200 baud. It is version `0.2.1-rawreg` and adds
`rawreg_accept_ccount_supported=true` to INFO. The opt-in host capture tool
`tools/capture_iqest_raw_registers.py` requires both the clean source-bound
build receipt and the exact Board C flash/readback receipt; persisted raw wire
can be checked independently with `tools/replay_iqest_raw_register_capture.py`.

For the 64-output profile, the firmware collects 1,024 IQ_EST calls at D=16
and emits 64 signed IQ_EST codes, the E4 summary/series, and 1,024 uninterpreted
raw-register triplets. The timed `RX_BEGIN_RAWREG` includes the ESP8266 CCOUNT
at valid command acceptance, the first IQ output CCOUNT, and their modular
uint32 difference. The host parser checks these fields, while saved-wire
replay independently matches them against raw IQ record zero and derives all
63 intervals across the returned IQ outputs. Interval bounds and the local
160 MHz clock setting are execution-integrity evidence only; they do not
timestamp the RF aperture or calibrate the IQ_EST output rate, ADC sampling,
RF frequency, or PLL scale. A 115200-baud 64-output transfer contains at
least 12,864 payload bytes, so serialized payload alone takes about 1.117 s
at 8N1; use an explicitly bounded host transfer deadline consistent with this
wire-rate floor. IQ_EST source-association revision 5 enforces a 2.0 s
capture-return deadline from source start acknowledgment for this transfer;
the deadline does not contribute to the RF acquisition-overlap claim.
