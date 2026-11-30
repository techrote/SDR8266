# SDR theorycraft: next high-information experiments — 2026-11-30

## Evidence boundary

The preregistered cold-start cross-family trial produced one valid source-off
S3 CAP20 block: 4,096 pairs, 10,240 bytes, matching device/host CRC32, and a
264 µs device capture report. But host command-to-`RXACTIVE` was **59.9897 ms**
against the 20 ms admission limit. COM24 remained radio/gate-off; **no TX
occurred**. The current source-on preregistration is therefore closed. See
[`source-off-trial.json`](../evidence/physical/auxiliary/cross-family-com16-com24-20261130/source-off-trial.json).
COM16's app-only restore to the owner WiDAC image and the subsequent METAL
radio-off status both passed; see the [final disposition](../evidence/physical/auxiliary/cross-family-com16-com24-20261130/final-disposition.json)
and [COM16 post-restore status](../evidence/physical/auxiliary/cross-family-com16-com24-20261130/com16-post-restore-metal-status.json).

This is a measured cold-start delay, not a measured RF or ADC sample interval.
The ESP-SDR adaptation initializes Wi-Fi/PHY and then always tears it down at
the end of one operation; its current `RXACTIVE` therefore includes startup
work. The command path and teardown are visible in the local
[`safe-rx-adaptation.patch`](../specimens/s3-rabbit-hole/patches/safe-rx-adaptation.patch).
The S3 pair already demonstrated gap-free 8-bit complex IQS at 125 ksample/s
for 1.5 s (about 244 kB/s payload), while 250 ksample/s had gaps. These facts
point to a stream-resident source experiment before a more invasive capture
firmware change. ESP-SDR documents its indexed, CRC-protected IQS frames and
decimator in the [pinned IQS description](https://github.com/ESPARGOS/esp-sdr/blob/3ab3b65bb62f2d9427ee33c2c3b627427e729294/docs/iq-stream.md).

**Current disposition:** V3 completed but remains **INCONCLUSIVE** because
host frame-completion times do not define non-overlapping sample intervals;
V3 permits no retry. The separate V4 plan is frozen (SHA-256
`DB84D0A73B655AFDB55897E572BBA6A3B6C00B7E43E4E7B5058453FF07445A77`). Its
source-off admission and full schema-v3 mock rehearsal passed (mock SHA-256
`DFEA54B0D8D599A079C5E925BB2953E376624CD217CA780864D8395B39C0117E`), and 40
focused tests pass. Active-disconnect recovery is source-backed but simulated.
Physical V4 was attempted but BLOCKED before COM16 opened because the port was
absent; COM24 was not opened, no source START was written, and the hash-bound
run lock was not created. It remains source-on gated. The opt-in S3 IQS
telemetry image is built (SHA-256
`257EABD409540C3EEF2340121D897899517C1410A1E15BCF12157ED887434416`) and 13
parser/receipt tests pass; on COM27 it failed before capture at `esp_wifi_init`
with `ESP_ERR_NO_MEM`. The telemetry-disabled image delivered 562,593 complex
pairs over 4.5 s with zero observed framing/index gaps or device drops. This
implicates added telemetry memory pressure, with the exact allocation still
unlocalized. The
probes-disabled candidate is not byte-identical to the frozen safe-RX image;
the original image and receipt pinned by V4 remain unchanged. See the current
[evidence record](../docs/EVIDENCE.md#s3-iqs-telemetry-build-and-frozen-v4-mock-rehearsal--2026-11-30).

The ranked outline below predates frozen V4 and is retained as design history.
Its six-pair / 1.5 s sketch is superseded; do not execute it. Any source-on
run must follow the exact [frozen V4 preregistration](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/preregistration-v4.json)
and its remaining admission gate.

## Ranked experiments

| Rank | Experiment | Information gain / cost | Gate and kill criterion |
|---|---|---|---|
| 1 | Observe bounded ESP8266 pulses inside a ready S3 IQS stream | High / low-medium; uses the existing receive-only image and avoids per-pulse cold start | Offline timing/control-overhead preflight, then new preregistration and parent review before any source-on pulse; stop on stream gap, failed TX off/readback, or unresolved sample-index mapping |
| 2 | Add a leased, warm-prepared S3 RX state for repeated CAP20 | High / medium; keeps finite raw codes while paying PHY startup once | First build and validate source-off only; must prove automatic idle timeout, `RX STOP`, and radio-off recovery before planning RF |
| 3 | Raise ESP8266 rawburst UART rate with integrity checks | Medium-high / low-medium; can improve host delivery independently of RF interpretation | RX-only captures, fixed counts, CRC/sequence checks; reject any baud with one framing or recovery failure |
| 4 | Feed verified S3 IQS into the matched DSP/workbench path | Medium / medium; establishes practical S3/PC processing split | Replay identical captured blocks and report gaps, filter delay, cycles and memory; no RF claim from synthetic fixtures |
| 5 | S3 CSI or USB Audio Class branch | Low for general SDR / medium-high; useful only for packet sensing or audio endpoint work | Keep separate from raw-IQ qualification; establish USB-controller/connector compatibility before UAC work |

### 1. Cross-family IQS observation without a longer RF pulse

First preflight the two-port command schedule and capture/parse throughput
offline against the existing receipts and code; do not touch a board until the
schedule fits inside the bounded receive session with explicit stop/readback
time reserved. If that preflight passes and a new plan is preregistered and
reviewed, run one bounded `RX IQS 1500 128 8 6` session on COM16: this is the
already replicated 16 MS/s internal ring, decimated to the empirically gap-free
125 ksample/s, 8-bit-complex host stream. Do not start the ESP8266 source until
the S3 reports the IQS configuration and several CRC-valid, consecutive
sample-index frames; this moves the roughly 60 ms cold start before the source
window. Keep IQS open while COM24 performs six randomized, paired source-off
and existing fixed-profile 30 ms `RAWBURST_WINDOW` conditions. This is a pilot
that should fit a single 1.5 s IQS session; if control overhead prevents the
predeclared blocks from fitting, stop the run and design a new bounded session
instead of extending the current one ad hoc. Do not alter frequency, power
codes, pulse length, or firmware during this first run.

Timestamp every COM24 command and `TX GATE?` reply with host monotonic time;
timestamp each complete IQS frame and retain its sequence/sample index, flags
and CRC. IQS averages about 511 pairs per frame in the COM16 1.5 s receipt
(roughly 4.1 ms at 125 ksample/s), so a 30 ms pulse spans several frames. But
the IQS frame index has no shared-clock timestamp, and USB delivery latency may
shift host receipt times. Do not claim that host-arrival time alone marks the
exact RF sample window. Preregister a bounded, common lag search that maps the
randomized source event sequence onto indexed IQS power windows; use a
permutation or equivalent null that accounts for that lag search. Discard
edge-ambiguous frames from the primary statistic but retain them in raw
evidence. Report pair deltas, tested lag, frame coverage, continuity counters,
and every source-stop/off check. No amplitude, sensitivity, frequency, or
compliance calibration follows from this setup.

**Important limitation:** this keeps the existing COM16 application initialized
for a bounded stream, whereas the cold CAP20 trial stopped/deinitialized after
one capture. It does not establish that the S3 sees the source at a calibrated
level or that its RF chain is free of DC/LO artifacts. If the relative result is
inconclusive, stop and diagnose the receive tuning/offset path before increasing
source power or changing pulse duration.

### 2. Warm-prepared CAP20, if raw snapshots remain useful

The current adaptation's `rx_radio_start()` rejects an already initialized
receiver, and `handle_receive_operation()` unconditionally tears the radio down
after each operation. A future receive-only specimen could add explicit
`RX PREP <bounded-lease>` and `RX STOP` commands: `PREP` runs the existing
initialization once and reports `rx_ready=1`; bounded CAP20 commands reuse that
state; `STOP`, lease expiry, parser/error exit, USB disconnect detection (if
available), and watchdog reset all return to radio-off. Boot remains off, and
the parser still exposes no TX/GPIO control. A short idle lease (for example
5 s, refreshed only by accepted receive commands) prevents a forgotten
prepared receiver from remaining active indefinitely. The existing adaptation's
`SAFEINFO?` reply currently hardcodes `radio=off`; the warm-state fork must
report a truthful state such as `radio=rx` while prepared and `radio=off` only
after verified teardown.

Before any RF, measure at least 20 source-off warmed CAP20 start latencies,
count/CRC checks, and teardown paths. The acceptance threshold should be set in
a new preregistration with enough margin for the source-gate query RTT; each
later source-on pulse must still independently meet the existing conservative
remaining-time check. If warm startup does not reliably beat the pulse budget,
do not use this path. Espressif documents `esp_wifi_init()` as allocating the
driver and starting its task, and `esp_wifi_deinit()` as freeing that resource;
avoiding repeated driver lifecycle transitions is therefore a plausible
latency hypothesis, not a guarantee ([ESP-IDF 5.5.5 Wi-Fi API](https://docs.espressif.com/projects/esp-idf/en/v5.5.5/esp32s3/api-reference/network/esp_wifi.html)).

### 3. ESP8266 work that does not depend on RF attribution

The matched Board A/Board C 80/160 MHz result shows the finite request-to-DONE
wall time is invariant: normalized 160/80 ratios were 0.999990 and 1.000000.
The higher clock doubled counted cycles per word but did **not** increase this
measured finite cadence. Keep 80 MHz as the default rawburst specimen until a
different end-to-end benefit is measured; the [clock comparison](../evidence/physical/rx/rawburst-cadence-board-a-160mhz-20261130T0225Z/clock-scaling-comparison.json)
does not measure RF sample rate.

Next test the CH340/Windows path at the current 115,200 baud and a small fixed
ladder such as 230,400 / 460,800 / 921,600 baud, on Board A and Board C with
the same bounded CAP20 sizes and deterministic CRC verification. Measure full
command-to-payload time, useful bytes/s, timeouts, count/CRC failures and
recovery; retain the fastest repeatably clean setting per board. This answers
whether host-delivered raw IQ can improve without changing the undocumented
receiver. It does not alter the already-established finite cadence result.

### 4. Put the S3 where it helps most

At current measured IQS throughput, use the S3 as a receive/decimation/USB
front end and the Windows host for general demodulation, spectrum history and
audio reconstruction. The measured S3 FIR specimen is only one 17-tap,
256-sample workload; expand the radio-off benchmark to the actual streaming
filter, NCO, AGC and audio-decimation chain before making broad DSP claims
([matched target result](../evidence/physical/auxiliary/s3-dspbench-pair-20261130/results.json)).
Keep ESP-DSP fixed-point and float paths against the same host oracle, report
steady-state cycles per input sample and buffers/heap, and do not infer RF
quality from synthetic inputs.

USB Audio Class could later carry demodulated audio, but it will not raise the
measured IQS bandwidth. CSI is a packet-linked channel estimate, not a
free-running complex baseband path. Defer both until a concrete audio/sensing
use case justifies the USB-controller or Wi-Fi-driver work.

## Trigger limit and safety boundary

USB/UART supplies command/response timing, not a shared sample clock or trigger
wire. Host monotonic timestamps, source gate readbacks, and IQS sample indices
can bound and correlate events; they cannot prove which internal RF sample edge
coincided with the transmitter gate. Sub-millisecond alignment would require a
hardware trigger path that is outside the current no-wiring setup. Therefore
use a preregistered shared-lag analysis for the stream pilot and keep all
comparisons relative and frame-window based.

The current cold-start preregistration failed its own gate and is closed. Any
new source-on experiment needs a new preregistration and parent review, starts
only after an already-running receiver is verified ready, and retains the
existing bounded 2412 MHz low-power pulse and TX STOP/readback recovery. The
30 ms pulse and 100 ms SDK deadline are software-timer bounds, not an
independent hardware interlock. The S3 remains receive-only.
