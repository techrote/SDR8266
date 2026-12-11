# S3 Resident Signal Processing Renaissance 002

**Experimental research / Draft / HOLD.** This independently buildable specimen
extends PR #25 at `5c583e74bfbd2381949a2be40b580195bcdc2028`. The ordinary
application has no Wi-Fi or RF initialization. No physical execution, flashing,
radio operation, mainline merge, or release promotion is part of this campaign.

## Implementation contract

Acquisition source → bounded ownership → resident processing → compact
observations and retained events → independently bounded export lanes → offline
interactive workbench. Generated, archived replay and physical provenance remain
distinct throughout sample metadata and records. Gaps, export refusal and
lifecycle changes have explicit accounting.

The production kernels live in `common/`; the embedded task adapter in `idf/`;
the ESP-IDF entry point and selectable profiles in `main/`. The host driver uses
the same C processing graph. Existing `s3-sustained-pipeline` numerical references
are preserved. The ESP8266 IQ_EST investigations are unchanged.

## Source and evidence intake

See `INTAKE.json` for refreshed source identities and `RECOVERY-INDEX.json` for
resumable progress. The intake re-executed the predecessor native queue, FFT,
direct DFT, FIR, trigger and resident partition checks and its nine Python tests.
The shared executor does not support LeakSanitizer's ptrace requirements; native
checks used AddressSanitizer and UndefinedBehaviorSanitizer with leak detection
disabled. This is not a target-runtime result.

PR #21's later synthesis corrects the historical hybrid queue crossing count:
**7/10**, rather than 8/10, exceeded **16,384 bytes**. The finite 10/10 zero-drop
result remains a single-board burst-tolerance observation; later queue growth
does not support indefinitely sustainable raw USB delivery.

## Implemented selectable applications

| Profile | Default resident workload at nominal 125,000 complex pairs/s |
| --- | --- |
| RAW-REFERENCE | Original IQ8 framed export, identity and loss accounting |
| SPECTRAL-FAST | 128-point Hann FFT, hop128, 16-window average; 976.5625Hz bin spacing |
| SPECTRAL-HIRES | 1,024-point Hann FFT, hop1024, 8-window average; 122.0703125Hz bin spacing |
| CHANNEL | One NCO-selected D16 cascade (4×4), 33/65-tap filters, IQ16 output |
| MULTICHANNEL | Three independently selected D32 cascades (4×8), 33/129-tap filters |
| EVENT | Adaptive code-domain energy detection and bounded pre/post-trigger original IQ8 |
| HYBRID | 256-point Hann FFT, hop128, 16-window average, concurrent event retention |
| DIAGNOSTIC | Independent numerical witness; portable/ESP-DSP kernels and five-rate finite service sweeps |

FFT sizes64,128,256,512,1024,2048, rectangular/Hann windows, overlap, averaging,
frequency regions and reporting interval are selectable. Channel profiles offer
float/Q15 and symmetric coefficient-pairing kernels, single FIR or multistage
decimation, IQ16 or rich float envelope/FM output. Rich records mark FM validity
per output sample. Compact statistics include16 shifted occupancy regions,
active peak tracks, selected-band power/centroid/spread and bin-resolved occupied
intervals. These describe the windowed observation, not calibrated RF bandwidth.

Every ordinary target image runs the same finite generated population first
sequentially and then through acquisition, processing and export tasks on the
two cores. Each mode has a separate generation and report. The diagnostic image
also sweeps 32,64,125,250 and500 thousand pairs/s. These are offered generated
workloads: delayed generation and queue loss remain visible, and a nominal rate
does not prove that the board sustained it. Duration is explicitly bounded and
configurable from100 to60,000ms per run.

The generated source now offers a default integer lookup implementation and a
retained analytic alternative. Its cached thresholds preserve the same IQ8
population; a target numerical preflight refuses a mismatched source. Diagnostic
images compare both generators with alternating timing order. Source generation
cost is reported separately from graph processing. Native exhaustive comparisons
do not replace the target preflight or measured target throughput.

The existing qualified recovery checkpoint is `8216a5c1d771`, whose complete
workflow built 16 actual ordinary target configurations and four receiver gate
combinations, and tested Linux/Windows native
code, Chromium/Firefox interaction and clean extraction of the standalone
Windows evaluator. Subsequent source must qualify independently; consult
`RECOVERY-INDEX.json` and live CI rather than applying old results to a new head.
No target throughput is inferred from desktop timing.

The matrix includes a separate ordinary image for explicitly selected threshold
power compression. The reference `log10` compressor remains default.
The experimental immutable table changes no FFT powers and can differ by one
8-bit logarithmic code near a rounding boundary; its own numerical and timing
rows remain separate from the Q15 amplitude-error comparisons.

## Run and build

The portable Windows delivery contains an embedded interpreter. Extract all
files and double-click `START-RESIDENT-SDR.cmd`. For a source checkout with a
C11 compiler and Python3.10+:

```sh
python tools/s3_resident_native.py --output build/sri-native
python tools/s3_resident_workbench.py --engine build/sri-native/sri_host
```

On Windows use the matching `sri_host.exe` in a Visual Studio developer prompt.
The web workbench runs the shared production C graph through a loopback service;
it is useful offline and does not open hardware. `WORKBENCH.md` describes controls,
original IQS replay, exact indices, generated fixtures and saved SRI2 records.
Two bundled original IQS examples include a contiguous hybrid-queue capture and
an internal-queue capture with two sample gaps. Their Git blob and SHA-256
identities are checked before native replay. The default remains generated;
recorded examples are conspicuously labelled replay of archived physical input.

For actual target builds, activate the exact ESP-IDF checkout and use:

```sh
python tools/s3_resident_targets.py --group baseline --idf /path/to/pinned-idf --dsp /path/to/pinned-dsp
python tools/s3_resident_targets.py --group memory --idf /path/to/pinned-idf --dsp /path/to/pinned-dsp
```

These require a clean committed source. Each independent configuration retains
its ELF/bin/map, SDK configuration, compiler commands/version/response flags, disassembly,
compiled Xtensa type sizes, upstream notices and SHA-256 receipt. SRAM-only is
the default; explicit quad-PSRAM and hybrid configurations retain runtime memory
admission. `compiled-types.json` is actual compiled ABI evidence, not a dynamic
heap measurement. Do not sum `.dram0.dummy` into data/BSS usage: that reserved
alias is separately represented by IRAM usage; the IDF size report is retained.

`tools/s3_resident_firmware_bundle.py` verifies already-built image receipts and
packages the complete matrix from a clean matching source. It checks every
declared file, actual Xtensa ELF headers and relative application/bootloader/
partition image maps before writing the delivery index and archive. It never
opens a device. The Windows evaluator has a separate clean-extraction gate that
executes the packaged launcher, all eight workloads, both authenticated archived
examples and saved-record round trips.

The separately default-OFF `receiver/` candidate adapts the original guarded
ESP-SDR source for bounded cooperative moments and post-stop spool processing.
It is independently built in four gate combinations. Its interrupt-disabled
capture environment is distinct from the generated-source FreeRTOS applications.
See `receiver/README.md` and the root `CODEX-HANDOVER.md` for finite local steps.

## Evidence and retained alternatives

`reports/DSP-DESIGN.md` records the selected multistage filters, independent
oracles and alternatives. The single-stage D16/129-tap filter is retained with
its limited stopband; it is not silently described as the stronger cascade.
Symmetric FIR backends remain selectable until target timing demonstrates their
benefit. `reports/COMPILED-DSP-F926.md` is explicitly bound to its historical ELF;
fresh compiled type/disassembly receipts supersede it for changed source.
`reports/COMPILED-DSP-F34.md` records the later actual S3 instruction and memory
inspection. `reports/COMPILED-DSP-8216.md` verifies the later 16-image matrix,
linked symbol changes and exact object/owner sizes. `reports/acquisition/REPORT.md` independently reconciles twenty
archived physical runs; `reports/transport/REPORT.md` is a source-bound logical
service experiment. Each report names its tested source rather than silently
applying an older result to current code.

`reports/filter-response-f15/report.html` provides the independent dense filter
response figures and exact coefficient identities. Reproduce it with
`tools/s3_resident_filter_report.py`; its optional NumPy/Matplotlib requirements
are separate from the ordinary evaluator. Native qualification also runs the
unchanged production task adapter through actual Linux/Windows worker threads,
including stalled output, refused allocation/task creation, restart and a held
callback. Sanitizers test host lifecycle correctness; they do not measure
FreeRTOS scheduling or target stack margins.

The native laboratory separates release host timing from sanitizer correctness.
It retains per-case processing latency, framed export bytes, refusal accounting,
source identities and memory requirements. The detector lab separates locked
development/holdout populations and retains missed detections. Logical transport
service is not measured USB throughput. Hardware execution, sustained RF DSP,
heap/cache/concurrency behavior and calibrated RF performance remain unqualified
until the authorized finite local sequence is performed.

## Dependencies

Pinned ESP-IDF `b774170ff46c393eeb5e495ea37936038d3f4f4f` (5.5.5) and
ESP-DSP `a53a0756833c045311ea1d79a2badf495cdfde4c` match the predecessor.
The retained receiver's ESP-SDR pin is
`3ab3b65bb62f2d9427ee33c2c3b627427e729294`; it is not linked into the ordinary
radio-disabled applications. Notices and exact build/source/configuration
receipts accompany produced firmware artifacts.
