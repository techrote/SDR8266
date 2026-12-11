# Resident instrument candidate selection

**Experimental research / Draft / HOLD. Target execution remains NOT_RUN.**

This is an implementation and evidence decision. Compiling an image establishes
an actual target application; it does not establish its sustained rate, runtime
heap admission, stack margin, radio fidelity or performance on another board.
Use the source/tree named in each delivery manifest and target receipt. The
current PR contains further source than some historical reports; those reports
keep their own exact identities.

## Selected architecture

Keep one bounded processing graph with eight distinct workloads, a borrowed
sample pool, explicit acquisition identity, and independently bounded event,
summary and raw/channel export lanes. The graph accepts generated data or strict
archived IQS replay. The ordinary target applications remain radio-disabled.
Each profile performs matched finite sequential and concurrent experiments;
DIAGNOSTIC additionally covers five nominal workload rates and independent
kernel comparisons.

The default memory profile is SRAM-only. Explicit PSRAM and hybrid images
require the applicable authenticated 2 MiB quad configuration and retain
allocation/refusal gates. Placement changes do not silently increase sample
capacity: the ordinary pool has 4,096 complex-pair slots in all three layouts.
At 125,000 pairs/s that is 32.768 ms of nominal pool capacity, not an observed burst
tolerance or deadline. The historical 16/32 KiB transmit-queue experiment is a
different queue and must not be substituted for this pool measurement.

The hybrid pool alternates eight internal and eight external slots, so ordinary
acquisition regularly accesses PSRAM. It is not an overflow-only spill tier.
Hot graph workspaces remain internal; bounded event retention can use external
memory. The actual compiled `run_state` is 15,136 bytes at source `8216a5c1d771`
and already contains the 8,064-byte graph, task adapter state and report. Count
that owner once when combining allocation requests; do not add its fields again.

## Processing choices

| Component | Selected ordinary behavior | Retained alternative and reason |
|---|---|---|
| FFT | One selected portable or pinned ESP-DSP backend; reusable coefficients and bounded workspace | DIAGNOSTIC runs independent references; production does not duplicate both FFT computations |
| Fast spectrum |128-point Hann, hop128,16-window average |64..2048 points, overlap and averaging remain selectable; actual resolution and observation spans are exported |
| High-resolution spectrum |1024-point Hann, hop1024,8-window average |Portable backend provides an independently buildable reference; target service cost decides practical rate |
| Single selected channel |D16 cascade4×4,33/65-tap stages, direct float FIR |Single FIR, Q15, symmetric float and symmetric Q15 remain selectable |
| Multiple channels |Three independently translated D32 channels,4×8 cascade,33/129-tap stages |Other supported centers, decimation stages and one-to-four channel states can be configured; no unmeasured S3 channel-count capacity claim |
| Channel export |Compact IQ16 by default |Rich float I/Q, envelope and FM with a per-output validity mask; undefined zero-envelope phase remains explicitly invalid |
| Event retention |Bounded original IQ8 pre/post windows, immutable event identity and retry position |Retrigger extension, holdoff, capture slots and detector settings remain explicit controls |
| Power compression |Existing `log10` compressor |Opt-in `threshold` table removes per-bin logarithms; maximum comparison difference is one code near quantization boundaries |
| Generated source |Byte-identical bounded lookup source with target preflight |Analytic source retained and independently built; generator timing is separate from processing timing |

The multistage filters are selected for numerical fidelity and bounded work,
not a measured target-speed ranking. The independent response calculation gives
approximately-46.3dB worst stopband for the D16 cascade and-47.1dB for D32 in the
declared response sweep. The retained single-stage D16/129-tap alternative has
approximately-17.5dB at its tested alias edge. These are discrete filter results;
they do not imply RF rejection, receiver calibration or universal input fidelity.
See[the DSP design](reports/DSP-DESIGN.md) for populations, group delay,
quantization, finite transient treatment and independent oracles.

The actual S3 compiled inspection found that cached FM scaling removes a
per-output double-division call. Symmetric float filtering exchanges some
multiplications for additions, while the fully widened Q15 symmetric loop does
not reduce its compiled integer multiply count in the inspected129-tap case.
Keep the direct float default until observed target timings justify a change.
The optimized ESP-DSP FFT has its S3-specific symbol and inspected implementation;
linking that library does not make every processing function SIMD-accelerated.
See[the source-bound compiled report](reports/COMPILED-DSP-F34.md).

The later `8216a5c1d771` linked ELF reduces `sri_band_measure` from 1,295 to
1,062 text bytes and its object entry frame from 192 to 144 bytes, with both
per-bin `fmaxf` calls removed. The spectrum callback shrinks from 490 to 402
linked bytes; it uses cached band geometry and no longer calls the region
constructor or double division. These are inspection findings, not runtime
speed measurements. The optional threshold compressor's representation transfer
has a subsequent small C fix; its fresh target disassembly and numerical gate
must qualify independently.

## What compact observations buy

The clean[a04e4bef host run](https://github.com/techrote/SDR8266/actions/runs/48702059032)
exercised the production graph and exporter in47 thirty-second logical-time
cases. It assumes252000 framed bytes/s of service and zero DSP/acquisition
duration. The table below uses its125000-pair/s,256-pair block population and
includes actual record framing, configuration and periodic statistics.

| Workload | Offered framed bytes/s | Raw IQ8 payload / output | Refused record attempts |
|---|---:|---:|---:|
|RAW-REFERENCE|282261.9|0.886×|1519|
|SPECTRAL-FAST|14285.7|17.50×|0|
|SPECTRAL-HIRES|19184.9|13.03×|0|
|CHANNEL|42508.8|5.88×|0|
|MULTICHANNEL|63257.1|3.95×|0|
|EVENT|3235.1|77.28×|0|
|HYBRID|24349.4|10.27×|0|

The denominator is250000B/s of unframed IQ8 payload. Refused raw records are
loss, not compression. The event population contains a20ms burst once per
nominal second; the default event window retains1024 pairs, about8.192ms at
the nominal rate. Its large reduction does not preserve every burst sample or
guarantee detection of arbitrary signals. Statistical interval retention adds
useful transient visibility and also consumes more bytes than the earlier
snapshot-only report; historical source-bound traffic tables remain distinct.

The historical physical acquisition audit independently rechecked21971 frames
and11247915 complex samples across20 finite runs. It reproduces4/10 zero-drop
internal-queue runs and10/10 hybrid-queue runs at nearly identical framed
delivery rates. Seven hybrid runs exceeded16384 bytes. This supports burst
absorption on that specimen, not improved long-term USB capacity or population
reliability. See[the independent archived audit](reports/acquisition/REPORT.md).

## Detection and useful observation

Keep detector settings selectable. The independently generated candidate lab
fixes development and holdout populations before evaluation and preserves all
misses and outside-truth events. The selected rapid operating point improves
brief-pulse trigger timing in that population, but it does not solve weak
signals beside a stronger continuous signal. Earlier triggering also shortens
the amount of a long burst retained by a fixed post-trigger window. Do not
replace the ordinary defaults with a universal-best claim.

[The detector report](DETECTOR-CANDIDATES.md) distinguishes strict trigger-index
matches from secondary original-byte retention coverage. The workbench exposes
the underlying window, warmup, attack, release, floor, holdoff and capture
settings. Spectrum interval reports preserve mean and maximum occupancy when
the latest row is quiet, and count an interval lost at an unexported gap.
Selected-band power, centroid, spread and occupied intervals are numerical
descriptions of windowed samples, not calibrated RF bandwidth or sensitivity.

## Receiver candidates and hardware decision

The pinned receiver's active capture loop disables interrupts. Its separately
gated cooperative adapter therefore uses bounded internal ownership and small
integer-moment service slices. It retains original raw export. The post-stop
adapter feeds an immutable completed spool through the production graph after
radio-off state. The generated FreeRTOS experiment does not prove concurrent
FFT processing inside the live receiver loop.

All four receiver gate combinations compile independently. They are candidates
for a finite local sequence, not authorization to activate a board. Keep the
original RF-ring/linker and post-radio heap guards, capture frequency identity,
receiver restoration baseline and ESP8266 exclusions.

The next decisive evidence is observed target execution: source preflight,
portable/optimized FFT comparison, compression and channel kernels, actual
stack/heap margins, sequential versus concurrent service, queue residence,
loss, and host-verified CRC delivery. The target application emits these
measurements; saved mixed logs can be parsed without opening any device.
Use[CODEX-HANDOVER.md](../../CODEX-HANDOVER.md) for the finite staged sequence.
No desktop timing extrapolation can close that qualification.

## Original archived processing comparison

The independently retained clean a04 campaign feeds all twenty original IQS
captures through all eight production workloads: 160 cases pass source, epoch,
index, CRC and original-byte checks. It covers 21,971 input frames and
11,247,915 complex pairs, preserving nine original sample gaps representing
4,608 absent pairs. Repeating the campaign reproduces all 160 output SHA-256
identities. The cumulative 8216 workflow repeats this campaign on both Linux
and Windows and passes 7,680 direct-DFT compressed-bin comparisons.

Across these recorded samples, output reductions against raw IQ8 payload are
16.97× for fast spectrum, 12.69× for high-resolution spectrum, 5.83× for one
channel, 3.93× for three channels, 20.81× for event retention, 7.53× for hybrid
and 2.97× for diagnostic. These are observed encoded byte counts for these
finite recordings, not transport throughput or equivalent information content.
The event-capable graphs retain 414 windows and 439,040 pairs per profile;
window totals can overlap and are not unique coverage. These captures have no
independent RF-event truth labels, so their events do not establish detection
accuracy. See [the complete replay report](reports/archive-replay/REPORT.md).
