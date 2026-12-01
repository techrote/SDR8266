# S3 acquisition, memory, transport and DMA: synthesis from retained evidence

**Mission:** SDR-RENAISSANCE-SYNTHESIS-001  
**Disposition:** Research / Draft-HOLD. Cloud analysis only; no hardware or RF operation.  
**Pinned corpus:** SDR8266 commit `c3bc9bcd3965abac5e473c1eeee44645ece54b03`.  
**Evidence language:** OBSERVED denotes retained physical observations; DERIVED denotes new calculations; MODEL/HYPOTHESIS denotes conditional explanations. These classes are not interchangeable.

## Contents

1. **Verdict and evidence boundary** — Separate four S3 products and describe which calculations were independently repeated.
2. **Queue conservation changes the interpretation** — Raw telemetry reveals finite-run service deficit, atomic-frame rejection and an earlier low-backlog baseline.
3. **What PSRAM actually purchased** — Additional capacity and internal-memory relief, with workload-specific cache costs.
4. **Finite capture and sustained acquisition** — Quantify the storage/export tradeoff without calling a finite result continuous streaming.
5. **DMA negative-result archaeology** — Repeated completion failures constrain architecture more strongly than an isolated speed measurement.
6. **RF, DSP and timestamp comparison** — Distinguish acquisition fidelity, matched compute costs and invalid host-timestamp source attribution.
7. **Architecture and discriminating experiments** — Recommend a tiered memory path, CPU copy default and narrow experiments.
8. **Reproduction, sources and limitations** — Preserve exact inputs, executable calculations and explicit validation status.

## 1. Verdict and evidence boundary

The strongest S3 result is a **bounded, indexed, CRC-protected acquisition and export system with substantially more useful storage and host transport than the sparse ESP8266 estimator path**. This is evidence for an architecture. It is not a calibrated receiver-performance ranking.

Four products must remain separate:

| Product | Retained representation | What it supports | What it does not establish |
|---|---|---|---|
| Imported Diviner S3 IQS | Decimated signed 8-bit complex samples with indices/frames | Prior independent receiver/USB experience at nominal 125 kpair/s | Same RF input, board, firmware, clock calibration or performance as the local experiment |
| WiDAC finite snapshot | Up to 16,380 native words; I10, negative-Q10 and metadata | Finite snapshot integrity and deferred USB export | Continuous sampling or delivery; calibrated RF response |
| Local ESP-SDR CAP20/SPEC/IQS | Finite raw snapshots, selected spectrum windows, or FIR-decimated IQS1 frames | Distinct acquisition products, gap accounting and two-core decimation path | A SPEC window stream is not every raw sample; nominal internal rates are not host goodput |
| PSRAM IQTEL/spool/hybrid variants | Same fixed 8-bit/125 kpair/s IQS profile plus retained queue events or whole-frame spool | Working allocation, finite integrity, admission/refusal and queue-service observations | General PSRAM speed, universal queue reliability, or a physical demodulated link |

The [comparative dossier](../docs/COMPARATIVE-INVESTIGATION.md), [S3 source investigation](esp32s3-sdr-prior-art-20261130.md), and [additional-specimen journal](additional-specimens-20261129.md) establish these distinctions.

The new [V8 telemetry receipt](../evidence/derived/sdr-renaissance-001/s3-v8-telemetry.json) independently decoded 31 retained IQTEL2/IQTEL3 binary blocks: three early PSRAM baseline captures, ten internal-queue captures, ten hybrid-queue captures, and eight timing crossover captures. All 31 SHA-256 identities and payload CRCs matched their retained receipts. Counter/event accounting and chronology reconciled. The SHA-256 implementation was checked against the empty-message and `abc` known answers; CRC32 against `123456789`.

The executor became unavailable during the mission. V8 could read the small telemetry blocks through GitHub, but the connector refused large IQS binary content. Therefore the V8 receipt explicitly marks full IQS and gzip-host-trace replay **NOT-RUN in that execution**. The repository-native [Python analysis](../tools/research_s3_architecture.py) and [tests](../tests/test_research_s3_architecture.py) implement complete local/hosted replay. The mission's final CI record, rather than this source review, establishes whether that full replay passed.

## 2. Queue conservation changes the interpretation

### Derivation

An 8-bit complex pair occupies two payload bytes. A full IQS1 frame has 512 pairs and 28 overhead bytes:

\[
B_f=512(2)+28=1052\ {\rm bytes},\qquad
R_{\rm offered}=125000(2+28/512)=256835.9375\ {\rm B/s}.
\]

The latter uses the configured sample rate; it is not independent clock calibration. Partial final frames use retained sample indices rather than rounded nominal duration.

Each IQTEL event records device-relative time, starting sample index, queue occupancy after the enqueue attempt and whether the frame was accepted. Between consecutive events, byte conservation gives

\[
D_i=Q_{i-1}+A_i-Q_i,
\]

where \(A_i\) is the complete frame length if accepted and zero if rejected. This reconstructs the number of bytes removed from the queue between events. It does not locate individual USB transactions or distinguish host-controller, driver, scheduling and firmware delays.

The slope below is ordinary least squares of queue occupancy against **device event time**, restricted by a fixed rule to events at or after one second. The event observations are serially dependent. No independent-frame significance test or confidence interval is claimed. Internal-16KiB occupancy growth is censored by rejected frames, so its fitted slope is not used for a runway forecast; the conditional model uses zero-drop hybrid captures.

### New comparison

| Retained profile | Runs | Drops | Queue high-water, median | Queue slope, median | Removed bytes per device second to last event, median |
|---|---:|---:|---:|---:|---:|
| Early PSRAM IQTEL2, internal 16 KiB | 3 | 0 | 1,292 B | −2.08 B/s | 256,543 B/s |
| Later r5, internal 16 KiB | 10 | 9 in 6 runs | 16,354 B | +3,368.92 B/s | 253,036 B/s |
| Later r6, hybrid 32 KiB | 10 | 0 | 17,096 B | +3,493.84 B/s | 253,009 B/s |
| Timing crossover r6 | 4 | 0 | 16,874 B | +3,279.45 B/s | 253,062 B/s |
| Timing crossover r8 | 4 | 0 | 18,046 B | +3,766.64 B/s | 252,798 B/s |

**DERIVED:** the later 4.5-second captures show accumulating backlog through the measurement window. Describing the hybrid benefit solely as absorption of isolated bursts misses this finite-run drift. Its extra capacity also absorbs an accumulated service deficit.

**INCONCLUSIVE:** the data do not establish that the deficit continues indefinitely, or identify whether firmware additions, USB servicing, host state or an interaction caused it. Whole-stream host goodput includes drain and host scheduling; subtracting it blindly from a nominal production rate is not a reliable steady-state measurement. Event-boundary conservation gives a narrower, stronger statement about the actual captured interval.

**DERIVED:** all nine internal-queue rejections had only 996–1,048 free bytes when a 1,052-byte whole frame arrived. The shortfalls were **4–56 bytes**. A ring need not reach its exact maximum occupancy to reject a frame. CRC-clean surviving frames do not remove these erasures.

**MODEL:** one additional 16 KiB segment buys \(16384/3493.84=4.69\) seconds if the hybrid median slope persists. Extrapolating each hybrid trace from its last occupancy gives saturation times of approximately 7.60–11.24 seconds from start, median 9.02 seconds. These are conditional extrapolations, not executed longer captures. Queue enlargement cannot solve a truly persistent \(R_{\rm production}>R_{\rm service}\) condition.

**OBSERVED/DERIVED:** the early three-run baseline had almost flat occupancy and a high-water below 1.4 KiB. Thus “16 KiB is fundamentally inadequate for S3 IQS” is contradicted by the corpus. A controlled comparison of the early baseline against later spool-capable firmware, on the same host and acquisition profile, is more valuable than indiscriminately increasing capacity.

The [ten-by-ten source receipts](../evidence/physical/auxiliary/s3-txq-sweep-20261130/) support 4/10 zero-drop internal runs versus 10/10 hybrid runs. **DERIVED correction:** hybrid occupancy exceeded **16 KiB = 16,384 B in 7/10 runs**, not the 8/10 stated in historical prose and the mission brief. The [boundary audit](../evidence/derived/sdr-renaissance-001/s3-queue-boundary-audit.json) records all ten raw-validated maxima: 16,892; 17,560; 17,924; 16,728; 13,816; 15,072; 16,170; 17,320; 20,016; 17,300 B. These agree exactly with the original gzip-verified summary's per-run data.

The distinguishing run is `trial-txq32768-hybrid-r6-07`: raw IQTEL header, maximum event occupancy and retained receipt all give **16,170 B**, which is 214 B below 16 KiB but 170 B above 16,000 B. Eight runs exceed 16,000 B, so a decimal-versus-binary boundary error would explain the historical count; the original calculation is not retained, so its cause remains a hypothesis. There is no evidence here for a changed cohort or alternate device-counter value. The original analysis tool and machine-readable summary say “several runs” and do not compute an 8/10 count.

The seven excursions still demonstrate use of capacity unavailable in a 16 KiB queue. This is not a count of all PSRAM accesses: a segmented circular ring can use the PSRAM address segment even when instantaneous occupancy is below 16 KiB. One board, one host and finite repetitions do not establish population reliability. The comparison is not an RF-quality experiment. Original evidence remains unchanged.

## 3. What PSRAM actually purchased

The sequence of failures is architectural evidence:

- A 24,712-byte internal telemetry block prevented Wi-Fi initialization.
- A reduced 14,536-byte block allowed initialization but left the later IQTEL2 candidate failing at FIR setup.
- Explicitly allocating telemetry in verified 2 MiB quad PSRAM, while preserving internal FIR/IQS DMA working memory and the linker layout guards, enabled three bounded captures.
- A 32 KiB all-internal queue later failed the post-Wi-Fi heap admission floor: 16,572 B free versus a required 20,480 B. No receiver samples were acquired.
- The hybrid design retained a 16 KiB internal segment and allocated another 16 KiB in PSRAM, enabling the finite queue comparison.

These facts support **placement and reserve management**, not a claim that any available memory is interchangeable. The [PSRAM continuation](s3-psram-continuation-20261130.md) and [admission refusal](../evidence/physical/auxiliary/s3-txq-sweep-20261130/pilot-txq32768-r5-run01/interpretation.json) preserve the intermediate failures.

The workload-specific measurements are consistent with a cache model:

| Retained CPU workload | Internal SRAM | Quad PSRAM |
|---|---:|---:|
| Warm 1,200 × 12-byte records | 22.0067 cycles/record | 22.0067 cycles/record |
| Same records after explicit cache churn | 22.0067 cycles/record | 194.9533 cycles/record |
| Sequential 64 KiB store loop | 83.226 MiB/s | 9.744 MiB/s |

**DERIVED:** the cold record workload is about 8.86 times the warm PSRAM cost. Warm equality does not imply equal physical-memory bandwidth. These are CPU/cache timings with no explicit final drain proving every dirty cache line reached the external chip inside the measured interval. The 31 individual timing samples are not retained in those memory receipts; the conversion of retained medians into cycles/record and MiB/s can be reproduced, but their medians themselves cannot be independently recomputed.

Espressif documents cache-dependent PSRAM performance, shared flash/data cache effects, restrictions during cache-disabled operations, internal placement of DMA descriptors and limited external-memory DMA bandwidth. That supports keeping descriptors and latency-sensitive working state internal while using PSRAM for capacity. It does not diagnose the observed GDMA failure. [Primary documentation: ESP-IDF 5.5 external RAM](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32s3/api-guides/external-ram.html).

A sensible **MODEL** is therefore:

\[
\text{fixed acquisition/DMA banks}
\rightarrow\text{internal hot working data}
\rightarrow\text{CPU-managed PSRAM queue or finite spool}
\rightarrow\text{USB/host}.
\]

“Spill” here describes added capacity. The tested hybrid implementation is a segmented circular queue; it does not prove an adaptive cache-aware policy or that every PSRAM access occurs only at peak occupancy.

## 4. Finite capture and sustained acquisition

The first [finite spool](../evidence/physical/auxiliary/s3-spool-20261130/first-S3-B/receipt.json) retains **1,099 frames, 562,616 complex pairs, 1,156,004 framed bytes and 4,500,940 device microseconds**, with zero drops/overflows, complete guards, frame/stream integrity and export after receiver teardown. Three subsequent spool captures also passed; one of three corresponding live streams dropped two frames.

The spool reserves 1,262,400 payload bytes. The first record occupies 91.57% of that capacity. At the nominal framed production rate, the reservation spans 4.9152 seconds, leaving about 0.414 seconds of arithmetic headroom beyond the first retained data volume. None of this proves RF bandwidth or oscillator accuracy.

The finite architecture removes USB service from the acquisition deadline. Acquisition still must keep up with the internal RF ring, FIR processing and PSRAM append; it is not immune to device-side overruns. Its scientific advantage is a bounded, inspectable interval with complete loss accounting.

It also imposes dead time. In the first gate, export alone took 4.609 host seconds. Combining 4.50094 device seconds of capture with that export yields an idealized capture duty fraction of about 49.4%, ignoring setup. Using the recorded 5.922-second host capture phase plus export yields about 42.7%. The clocks and boundaries differ, so these are planning estimates, not a calibrated duty-cycle measurement.

Questions about short transfer responses, fixed-source discrimination, modulation observability and estimator calibration often need only finite records. They should prefer complete, source-bound captures over lossy live views. Uninterrupted monitoring, long coherence and untriggered rare-event coverage genuinely need continuous or overlapped acquisition; they require a new design and qualification.

A proposed 250 kpair/s, two-second 8-bit capture requires \(500000(2)+977(28)=1,027,356\) bytes and fits the current storage arithmetic. Its physical acquisition, FIR scheduling and clock behavior remain **NOT-RUN**. The corpus already retains lossy 250 kpair/s live experiments; fitting into PSRAM does not erase that negative result or establish the faster spool.

The fixed-function USB Serial/JTAG peripheral is not reconfigurable into USB Audio Class. A driver change, USB-OTG use or another connector is a separate architecture and board-routing question. Virtual COM baud settings do not by themselves measure native USB capacity. [Primary documentation: ESP-IDF USB Serial/JTAG](https://docs.espressif.com/projects/esp-idf/en/v5.5.1/esp32s3/api-guides/usb-serial-jtag-console.html).

## 5. DMA negative-result archaeology

The latest head contains a substantial radio-disabled copy campaign absent from the original mission brief. It should materially change the next engineering choice.

The source workload is exactly one spool: 1,098 × 1,052-byte full frames plus a 908-byte final frame, totaling 1,156,004 bytes. A frame is 28 modulo 32; eight frames occupy 8,416 bytes, divisible by 32. The batched mode stages eight internal frames then awaits a 32-byte-burst AHB-GDMA copy; its 3,012-byte tail is CPU-copied. All DMA requests are serialized, not overlapped with reception.

The [12+12 CPU/batch trials](../evidence/physical/auxiliary/s3-psram-copybench-20261130-cpu-batch/copy-benchmark.json) passed content, CRC and guards. Recalculated medians are 148,159 µs CPU versus 91,013 µs batched DMA: **1.6279×** elapsed-time improvement for this memory-only workload.

**New DERIVED exposure constraint:** the twelve successful batched spools contain only \(12\times137=1,644\) DMA requests. This is below the 1,742–1,756 cumulative application-callback range at the isolated/permuted per-frame failures. The retained current source's `prepare()` installs one batch handle, `run_trials()` alternates `trial_cpu()` and `trial_dma_batch()` for all twelve trials, and `release()` uninstalls it only after the entire command. Neither CPU nor batched trial reinstalls the handle; the separate reinstall helper is called only in the frame-reinstall mode. This verifies the retained-handle design in the [inspected source](../specimens/s3-psram-probe/main/copy_benchmark.c). The historical 0.2 build receipt, however, pins source SHA-256 `E9267050FCC3A5FD0B6CAE0E3B973E73E98C8B85A31A26C7C9854C2734885C74`, while the retained later source is `6105C43C6BA25BF0CBD098D73A89DDC3DE28A8E8AE107F6ABC62868CC04C0B21`. Exact 0.2 source text is not separately retained in the inspected history. Therefore 1,644 is an independently verified **aggregate request exposure**; attributing all of it to one historical handle also relies on the campaign's recorded 0.2 design. Under that documented design, the passing batch campaign did not reach the operation-age range. A thirteenth complete batched spool would reach 1,781 requests. This does not predict a failure: burst width, alignment, descriptor counts, total bytes and elapsed time differ. It does prevent treating the batch success as evidence against a shared request-lifetime problem. The smallest useful extension is a bounded 13th–16th batch with raw completion/error accounting, before live-RX integration.

This does not make DMA the immediate SDR bottleneck solution. CPU copying the entire spool takes only 3.29% of a 4.5-second acquisition interval in the separate radio-off benchmark; batching saves about 1.27% of that interval. These are workload-placement estimates, not a live-RX CPU profile. The measured CPU copy rate is about 31 times the later ~252 kB/s host framed goodput. More importantly, the per-frame DMA path repeatedly failed to deliver an application completion callback.

| Retained intervention | Result | Constraint on explanation |
|---|---|---|
| Isolated sequential repeat, v0.3 | First 1,099 transfers pass; next copy fails at local operation 657, 1,756 cumulative callbacks | Failure does not require mode switching or a second DMA handle |
| Factor-5 destination permutation, v0.4 | Fails at local 649 / 1,748 callbacks, different destination; previous failing slot had succeeded | A single fixed bad PSRAM address is insufficient |
| Factor-7 permutation, v0.5 | Fails at local 643 / 1,742 callbacks, another destination | Same-address-only explanation further weakened |
| Uninstall/reinstall between spools, v0.6 | Two complete spools pass | Per-handle/channel lifetime is a lead; the unpaired intervention is not causal proof |
| Retained handle with backlog 2, v0.7 | Fails again at local 657 / 1,756 callbacks | A threshold near 1,750 reuses of one transaction object is weakened; each object had only ~878 completions |

Sources and exact image/build identities are retained in the [copy investigation](S3-SPOOL-FOLLOWUP.md#spool-shaped-psram-copy-crossover) and [specimen](../specimens/s3-psram-probe/README.md). The new analysis preserves every error object, including zero semaphore-give failures and sampled heap values.

**OBSERVED:** application completion is missing after an accepted submission. **INCONCLUSIVE:** raw hardware completion/error state. No GDMA hardware defect, fixed transfer-count threshold or allocator bug is proven. Flat sampled heap weakens a simple monotonic leak but cannot exclude transient allocator/descriptor state. Changed destination alignment, handle state and elapsed time remain confounded.

A useful next test must instrument the driver boundary: RX normal/abnormal EOF, descriptor errors, TX events, start return codes and state transitions. A small bounded delay between submissions, paired with the unchanged workload, can distinguish total-transaction dependence from elapsed-time dependence. Changing frame size while controlling total byte count can subsequently distinguish byte-count from operation-count models. Another broad speed benchmark has less information value.

Keep **CPU append as the supported default**. Batched DMA is a conditional research candidate after failure-state accounting and live scheduling qualification. Per-frame async DMA should not enter the receiver merely because a first spool passed.

## 6. RF, DSP and timestamp comparison

The S3 advantage has several distinct causes.

**Acquisition representation:** local ESP-SDR uses a sample-indexed raw-ring/FIR-decimated path. ESP8266 IQ_EST/E4 is a separate internal estimator observation; ESP8266 rawburst is a third representation. Equal-looking arrays do not provide equal observability. The 125 kpair/s output versus sparse estimator cadence is not a matched sensitivity or bandwidth benchmark.

**Compute:** there is a legitimate narrow cross-family benchmark. The same 17-tap scalar FIR batch, eight passes of 256 outputs, produced matching host-oracle CRCs. S3 seven-trial medians recompute to 441,409/353,974 float/Q15 cycles on COM16 and 441,461/355,248 on COM27. Normalizing the retained ESP8266 80 MHz medians against S3's configured 240 MHz yields about 39.75× lower float batch time and 3.99–4.01× lower Q15 time. Q15's advantage over float is about 1.25× on S3 versus 12.38× on ESP8266. This changes the DSP implementation tradeoff for this kernel; it does not rank every demodulator. [Raw S3 cycle arrays](../evidence/physical/auxiliary/s3-dspbench-pair-20261130/results.json); [ESP8266 retained summary](../evidence/physical/compute/board-a-fir-0.1.3.json).

**Transport:** native USB and a larger working-memory envelope permit higher delivered rates than the tested ESP8266 UART path. Host frame-completion time still is not a sample timestamp.

The [cross-family V3 timing audit](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/runs/authorized-pilot-v3-20261130T061238Z/paired-analysis-v3-timing-audit-final.json) found 818 of 1,098 inter-frame host intervals shorter than the next nominal frame duration. Assigning each frame's samples immediately before its host arrival creates overlapping sample intervals; one shared lag cannot repair variable overlap. A second S3 reproduced the timing problem. The preliminary +19.34 dB source effect and p=0.10 remain diagnostic arithmetic under an invalid registered timing model. Post-hoc sample-index alignments retained a large response, but cannot become confirmatory evidence by retrospective selection.

Thus multi-receiver experiments should preserve sample indices and a separately measured common timing relation. Merely attaching two USB receivers and correlating host receipt timestamps cannot establish phase coherence, simultaneous sample times or causal source response. Statistical diversity may still be useful; coherent combining remains unqualified.

## 7. Architecture and discriminating experiments

The most defensible system uses S3 as the principal high-integrity acquisition/buffering/USB device, host computation for expensive inference, and ESP8266 as a separate estimator/rawburst probe. S3 cooperation does not restore information that an ESP8266 acquisition path never exposes. Additional transport wiring or radio networking should follow an observability result, not precede it.

For S3 itself:

1. Reserve internal RF/FIR/DMA banks and descriptor memory explicitly.
2. Use bounded, CRC/index-protected frames and visible loss counters.
3. Keep CPU-managed PSRAM storage as the qualified capacity layer.
4. Prefer finite spool/export for initial RF transfer and calibration studies.
5. Use hybrid streaming when live visibility is useful, with finite-run drift/headroom recorded.
6. Move receiver algorithms on-device only after host analysis identifies stable observables and measured cost warrants it.

The following experiments have unusually high discriminatory value:

| Priority | Smallest useful intervention | Competing explanations | Predicted discriminating result |
|---|---|---|---|
| 1 | Balanced replay of early PSRAM IQTEL2 versus later spool-capable live firmware, identical collector/profile and interleaved runs; retain queue events | Firmware-path service deficit versus host/session effect | A consistently near-flat early trace and positive later slope supports a firmware-related cause; both shifting together supports host/session influence |
| 2 | Radio-off, instrumented per-frame DMA repeat with raw EOF/error/start/FSM accounting; paired bounded submission delay | Lost interrupt/callback versus hardware error versus count/age-dependent state | Raw completion without callback separates software handoff; descriptor/error events separate transport failure; delay changes failure index for an elapsed-time mechanism |
| 3 | Fresh preregistered source-on/off acquisition on a contiguous sample-index timeline with explicit shared-origin uncertainty; optionally a second receiver | Real source response versus invalid host-time alignment/ambient drift | A replicated registered effect survives the valid timeline and matched off controls; failure constrains acquisition/source attribution independently of transport integrity |

These are proposed later physical experiments, not authorization or evidence of execution. The first two can begin with radio-disabled deterministic byte/copy workloads. A more ambitious sample-rate increase comes after this accounting.

## 8. Reproduction, sources and limitations

Run without opening any serial device:

~~~bash
python -m unittest discover -s tests -p test_research_s3_architecture.py
python tools/research_s3_architecture.py --output evidence/derived/sdr-renaissance-001/s3-architecture.json
~~~

The script first requires the pinned Git tree, then verifies every opened source receipt, binary, compressed trace and imported telemetry parser against that tree's Git blob identity. It executes the checked parser bytes rather than re-opening an unchecked copy. Checkouts must include the pinned commit (`actions/checkout` with `fetch-depth: 0` is sufficient). Output uses exclusive creation and refuses an existing destination. It verifies source artifact sizes/hashes, independent IQS framing/CRC/sequence/sample gaps, IQTEL consistency, gzip trace identities, spool envelope/frame/stream CRCs and source count correspondence. It then calculates queue conservation/slopes, memory-unit conversions, copy medians and matched FIR ratios. Tests protect corrupt/truncated framing, sample versus sequence gaps, partial final frames, atomic drops below maximum queue occupancy, conservation, invalid reconstructed service and the independent V8 golden result.

Important limits remain:

- No new silicon operation, calibration or physical performance measurement occurred in this mission.
- The imported Diviner archive is external and is not silently counted as locally revalidated.
- Raw ADC/sample-clock fidelity, analog filtering, sensitivity, image rejection and dynamic range remain uncalibrated.
- Telemetry clocks describe device events. Even internally consistent sample counts and elapsed time do not supply independent RF-clock calibration.
- The original timing instruments perturb execution; the r8 crossover measured that perturbation.
- The memory records preserve summary medians; not every historical median is independently reconstructible.
- The DMA failures are missing application completion events, with raw hardware state still absent.
- All scientific inputs remain immutable; new calculations live only in the derived-evidence directory.

**Research decision:** prioritize restoring and understanding the early low-backlog service behavior, finishing DMA failure observability, and obtaining a valid sample-time source comparison. More queue capacity is useful, but it is not an explanation of the receiver.
