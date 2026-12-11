# SDR8266 resident instrument: finite local qualification

**Experimental research / Draft / HOLD. No merge, release promotion or physical
qualification is implied by this handoff.** The principal source is PR #33,
`renaissance/s3-resident-signal-processing-002`, based on authenticated PR #25
`5c583e74bfbd2381949a2be40b580195bcdc2028`. Always resolve the live branch and its
exact-head receipts before selecting an image. `RECOVERY-INDEX.json` under
`specimens/s3-resident-instrument` records the last completed delivery and work
still awaiting cumulative qualification.

## What the owner can use immediately

Extract the complete Windows evaluator archive and run
`START-RESIDENT-SDR.cmd`. The packaged interpreter and native C executable need
no Python installation or pip dependencies. Keep the launcher console open;
Ctrl+C stops its local server. The default generated HYBRID demonstration is
useful without connected hardware. It has spectrum/waterfall, original raw
windows, I/Q and channel envelope/FM plots, event retention, comparative FFT
views, exact sample identities and export diagnostics. See the included
`WORKBENCH.md` for controls and replay formats.

Generated fixtures remain labelled generated; imported IQ8 and IQS are labelled
archived replay. IQS imports retain their original bytes, indices, sequence,
gain/shift/decimation metadata and explicit discontinuities. Saved SRI2 records
use the same decoder and presentation path as future instrument output.
Frequency and power are nominal sample-rate/code-domain observations, not RF
calibration. Desktop timing is not an ESP32-S3 performance result.

## Local authorization and board admission

This cloud mission did not flash, open a serial port or activate a radio. The
local operator must establish the owner's current authorization and scope
before physical actions. Do not launch a local Codex/Work session automatically
from this handoff. Do not reuse historical COM16, COM27 or any other port number.

Identify connected devices by current USB VID/PID, serial identity, board
markings and port association. Record exclusions for the active ESP8266 IQ_EST
investigations and other connected experiments. Select exactly one authorized
ESP32-S3. Preserve its existing firmware/configuration restoration baseline,
hashes and applicable restore procedure before changing it. If that baseline or
device identity is uncertain, complete read-only intake and resolve the missing
authorization/identity before flashing.

Record flash capacity, silicon revision and memory wiring. The default SRAM
build does not require PSRAM. The PSRAM/hybrid candidates specifically configure
quad PSRAM at 40 MHz and require the applicable detected **2 MiB** configuration;
they must refuse a different memory population rather than silently substitute
it. Do not apply a historical board profile to every ESP32-S3 module.

## Stage A: radio-disabled finite benchmarks

Select an ordinary generated-source image using its `receipt.json`, source/tree,
profile, memory, FFT backend, source generator, power-compression backend, ELF and image hashes. These images contain no Wi-Fi or
radio initialization. The receipts verify the absence of the relevant linked
initializers. Build evidence alone does not prove runtime success.

Start with SRAM DIAGNOSTIC. Its finite kernel programme compares selected
ESP-DSP and portable FFT implementations on identical generated populations and
an independent DFT reference, then measures single/cascade channel kernels and
selected-band observation costs. It also compares byte-identical analytic/lookup IQ8 generation and the optional bounded power-compression experiment. Generator order and compression timing order alternate; inspect the numerical rows before treating timings as qualified. The service programme runs nominal workloads
at 32, 64, 125, 250 and 500 thousand complex pairs/second, first sequentially and
then with the actual FreeRTOS acquisition/processing/export tasks. These rates
are processing demands, not established RF acquisition rates. Default finite
service windows are two seconds. The application returns after its bounded
programme; a stuck callback retains its storage until reset and reports that
condition rather than freeing live state.

Capture the entire USB stream as binary. Preserve target JSON lines and SRI2
frames, including failures and partial tails. Driver-enqueued bytes require
independent host CRC/sequence confirmation before being called delivered. Match
every result to exact source, image, SDK configuration, board, test settings and
input generation. Record failures without rerunning until a pass hides them.

Compare kernel latency distributions, throughput, service lateness, queue
residence/high-water distributions, exact refused/lost counts and final pending
state. Histogram quantiles are explicitly upper bounds, with maxima retained
separately. Separate processing time from fixture generation and export time.
`processed_samples` counts fully successful graph feeds. `discarded_samples`
classifies whole blocks that were not fully completed; a stage may already have
emitted observations before a later backend failed. Preserve those outputs and
their failure status. Conservation does not make a partial graph failure a pass.
Report task stack minima, admitted SRAM/largest block, per-domain allocations,
ESP-DSP initialization cost and minimum free heap since boot. Minimum-since-boot
is cumulative: reset or establish a baseline before comparing candidates.

## Stage B: profile and memory comparisons

Run RAW-REFERENCE, SPECTRAL-FAST, SPECTRAL-HIRES, CHANNEL, MULTICHANNEL, EVENT and
HYBRID on the same generated inputs and nominal sample rate. Change one setting
at a time and retain at least three finite repetitions for useful variability.
After the short radio-disabled trials pass their declared admission and
accounting gates, extend selected ordinary workloads to 30 and then 60 seconds
using the validated `SRI_DURATION_MS` CMake setting. Preserve new build/config
receipts for those images. The delivered matrix uses two-second windows; longer
experiments are a local follow-up, not an already observed sustained result.
Compare early and late latency/queue observations and retain accounted losses.
Every ordinary profile also performs the matched sequential/concurrent pair with separate generations. For timing comparisons select one production FFT backend; the diagnostic image
deliberately runs additional reference work and is not the fast production path.

Use the ordinary SRAM profile first. On the authenticated 2 MiB quad specimen,
compare explicit PSRAM and hybrid images, particularly event retention and
HYBRID. Hot FFT/channel working storage stays internal. The task adapter admits
its complete bounded pool/queues/stacks before releasing its start gate. Failed
allocation or insufficient residual heap must remain a refusal. Use the
provided allocation-failure injection only in a deliberate finite diagnostic
build; retain cleanup and restart outcomes.

Observe export at normal host service, reduced service and bounded stalls.
Independent event, summary and raw lanes reserve capacity; a busy raw lane must
not consume event retention. Account for refused spectra/channels and missed
events explicitly. A finite run can correctly complete with accounted loss;
`PASS` and `ACCOUNTED_LOSS` are different outcomes. Confirm original bytes and
indices for accepted raw/event records, and that FM validity masks suppress
undefined phase through zero-amplitude intervals.

The default power compressor remains `log10`. A separate `threshold` image and workbench option use a 1,020-byte immutable mathematical table with at most eight comparisons. Its power values remain identical, while compressed codes can differ by one near a rounding boundary. Compare identical saved inputs and use the backend named in the configuration and build receipts; do not select a winner from desktop timing.

For a saved mixed binary console stream, run `python tools/s3_resident_target_report.py capture.bin --output parsed-target --receipt path/to/receipt.json`. Preserve the original file. The parser reports byte offsets, CRC-valid SRI records, explicit service/2 conservation and receiver replay BEGIN/END envelopes. An external image receipt is a comparison input, not proof that a board actually executed the image. Legacy or incomplete counters remain unprovable, and driver enqueue remains distinct from host delivery.

## Stage C: separately approved receive-only candidates

Only proceed after the applicable local receive authorization. The original
receiver disables interrupts during its capture loop, so normal FreeRTOS
concurrency established in Stage A does **not** transfer to live acquisition.

The separate `receiver/` preparation script reconstructs exact ESP-SDR
`3ab3b65bb62f2d9427ee33c2c3b627427e729294`, its pinned ESP-DSP submodule and the
retained ESP-IDF 5.5.5 compatibility baseline. It applies the existing r6 patch
without changing that historical patch, preserves linker apertures and
post-Wi-Fi heap admission gates, and defaults both new feature gates to OFF.
Use an isolated checkout, not an active receiver worktree.

First compare the baseline gate-OFF image with the cooperative moments candidate
on identical authorized finite captures. The new code offers a two-slot IQ8
queue and bounded IRAM service slices at the existing safe service point. It
retains original raw export and measures its additional cost. Compare ingress
copy cost, service maxima, original late-switch/ring counters, CRC/index/sequence
gaps and exact resident refusals. Its initial cycle margin is an engineering
admission estimate, not a worst-case execution proof. No compact-only sustained
RF service claim follows from a successful finite run.

Separately test post-stop SPOOL SPECTRUM, CHANNEL, EVENT and HYBRID commands after
capture completion, guard verification and radio teardown. The shared production
graph reads the immutable READY spool through the strict IQS reader; original
sample indices remain and timestamps are marked unknown. The replay has a
15-second deadline, explicit allocation/transport refusal and a retained spool
for retry. Verify capture-time configuration identity even if controls changed
after the original capture. Then compare the combined feature-gate image if
the isolated candidates warrant it.

No RF transmission is needed. Do not weaken receiver guards to force admission
or silently replace original raw samples with processed data.

## Restoration and return evidence

At each boundary, stop the finite test, save raw logs/images/configuration and
record the restore decision. Restore the authenticated owner baseline when the
authorized session ends or an adverse condition requires it; retain the
restoration receipt and fresh device identity. Do not alter excluded boards.

Return a machine-readable index containing exact source/tree, image/ELF/config
hashes, board identity, memory, backend/profile/settings, binary captures and
their SHA-256, original-index checks, numerical differences, timing/memory/queue
results, adverse observations and restoration outcome. Use explicit
`NOT_RUN`, `REFUSED`, `FAILED`, `ACCOUNTED_LOSS` and `PASS` states. Preserve all
negative alternatives. Mainline admission remains an owner decision after
physical comparison; this handoff grants no merge authority.
