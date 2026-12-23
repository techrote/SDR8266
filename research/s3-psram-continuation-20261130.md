# S3 PSRAM continuation — 2026-11-30

## Ownership and scope

The owner resumed this chat for the ESP32-S3 PSRAM investigation after moving
ESP8266 duties to a fresh chat. This chat owns COM27 and, when available,
COM16. The three ESP8266s and RP2040/ESP8285 hybrid are excluded. No ESP8266
port was opened in this increment. The S3 work uses branch
`campaign/s3-psram` and worktree `C:/cyd-diviner/SDR8266-s3-psram`, based on
`b6ec0780edb52827cd011a4df909d61279054da1`. Keep changes confined to S3
specimens/evidence rather than replacing the principal campaign's active plan.

## Problem and resolved uncertainty

The previous COM27 IQTEL2 image used a 14,536-byte internal telemetry block.
It passed radio initialization but failed at FIR setup (status 1/detail 4),
before acquisition. An earlier octal-PSRAM configuration failed to link because
static sections extended past the RF-ring boundary. Its failure did not
establish working PSRAM hardware configuration.

Fresh ROM identification reconfirmed ESP32-S3 rev0.2, embedded 4 MiB XMC flash
and 2 MiB PSRAM (AP_3v3). Espressif's FH4R2 package listing specifies quad
PSRAM, consistent with that report. A new radio-disabled probe establishes
working quad mode at 40 MHz, reports 2 MiB physical/capability-heap size and
passes zeroing, three-pattern/host-checksum and release checks on three buffer
sizes through 1 MiB. It also exercises an injected allocation failure.
See the [specimen](../specimens/s3-psram-probe/README.md) and
[physical receipt](../evidence/physical/auxiliary/s3-psram-probe-20261130/com27-memory-result.json).

These tests validate the selected working mode and the tested memory blocks.
They do not qualify RF capture, full-address memory stability, PSRAM throughput
or the real receiver's allocation-failure handling.

## Restoration

COM27 was flashed only at application offset `0x10000` with verification, then
restored with verification to WiDAC SHA-256
`9E1BB61D6FB107BDC756C5140B5EF43FB833DEF62D39EFC3917B736C8442C39D`.
The subsequent `metal info` reports radio/driver uninitialized and RX disabled.
See the [session receipt](../evidence/physical/auxiliary/s3-psram-probe-20261130/com27-session.json).
COM16 is absent from this session's enumeration.

## Receiver candidate

The independent `safe-rx-quad-psram-adaptation.patch` retains IQTEL2 framing,
all fixed SRAM/ring linker guards and internal DMA IQS/FIR buffers. The
telemetry allocation moves to `MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT`, without
internal fallback. A first quad/dynamic-telemetry build still failed the BSS
guard by 3,840 bytes (`_bss_end=0x3fcb0f00`); its patch and receipt are preserved.
The revised candidate allocates the same 16 KiB USB output queue from internal
SRAM at runtime instead of static BSS. Both allocations occur before telemetry
radio startup. BSS now ends at `0x3fcacf00`, leaving 12,544 bytes below the
unchanged RF-ring guard. The separate `build-psram.ps1` pins the
upstream/ESP-DSP/IDF revisions, checks the exact normalized source patch and
uses quad 40 MHz capability-only PSRAM with external BSS placement disabled.
The original safe-RX and internal-IQTEL2 images/patch remain separate.

The capture source masks interrupts and contains no flash-write/cache-disable
operation in the inspected ring path. NVS use is disabled in receiver startup.
Direct PSRAM telemetry writes still need bounded target validation for timing
effects after the link-layout gate passes. No inference about RF sample-clock
accuracy or capture-to-host latency follows from transport telemetry.

## First bounded receiver execution

The 671,296-byte candidate SHA-256 is
`E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA`.
On COM27 it passed the fixed 4.5-second 8-bit/125 ksample/s IQTEL2 profile:
562,600 complex samples, 1,099 contiguous frames, zero CRC/index/sequence gaps
or device drops, and 1,099 complete CRC-checked telemetry records. The queue
high-water mark was 1,328/16,384 bytes and it drained completely. Host payload
goodput was 248,782 bytes/s. Two further captures and a separate radio-disabled
memory performance specimen now complete the bounded qualification below.

The target was restored to WiDAC with radio uninitialized afterward. See
[telemetry result](../evidence/physical/auxiliary/s3-psram-probe-20261130/quad-iqtel2-run1/com27-iqs-telemetry-experiment.json)
and [session/restoration receipt](../evidence/physical/auxiliary/s3-psram-probe-20261130/com27-telemetry-session.json).

## Completed bounded qualification

All three 4.5-second captures pass independent raw-frame CRC, sequence/index,
telemetry CRC/event correspondence, artifact-hash and radio-off receipt checks.
Totals are 3,297 contiguous frames and 1,687,813 complex samples. Host payload
goodput is 248,782–248,834 bytes/s. Queue high-water is 1,264–1,328 bytes out
of 16,384, with zero remaining bytes after drain. Every run has zero reported
drops. Producer enqueue intervals have 4,040 µs medians and maxima of
4,243–4,246 µs; they are software timestamps, not RF sample-clock calibration.
The repeated runs include two image installations; runs 2–3 also exercise
reinitialization/teardown on the same running app.

Two radio-disabled memory benchmark sessions each run 31 repetitions per
kernel at configured 240 MHz CPU / 40 MHz quad PSRAM. All data checks pass:

| CPU store kernel | Internal SRAM | Quad PSRAM |
|---|---:|---:|
| 1,200 × 12-byte records, warm | 22.0067 cycles/record | 22.0067 cycles/record |
| Same records, after 128 KiB PSRAM cache churn | 22.0067 cycles/record | 194.9533 cycles/record |
| Sequential 64 KiB stores | 83.226 MiB/s | 9.744 MiB/s |

These are volatile CPU store-loop costs. The cache-churn preparation and
post-store verification are outside the timed region; the elapsed store loop
includes loop/addressing overhead, but excludes the real enqueue's timestamp,
counter and other bookkeeping work. The timing does not drain the cache to
prove every final write reached the physical chip. The 64 KiB workload exceeds
cache capacity but is not a raw bus, DMA, USB or application-bandwidth result.
The warm result depends on cache residency and does not justify moving the
USB queue or DMA working buffers to PSRAM. Benchmark source executes kernels
in a fixed order; these are two short sessions on one board, not thermal,
long-duration or cross-board qualification. 80 MHz PSRAM was not tested.

COM27 was restored app-only to WiDAC again after the repeats and benchmarks.
The final status confirms radio/driver uninitialized and RX disabled. The
ESP8266s, Pico/ESP8285 and absent COM16 were not operated.

- [Independent replay and metrics](../evidence/physical/auxiliary/s3-psram-probe-20261130/qualification.json)
- [Final session, exact image identities and restoration](../evidence/physical/auxiliary/s3-psram-probe-20261130/com27-qualification-session.json)
- [Benchmark session 1](../evidence/physical/auxiliary/s3-psram-probe-20261130/com27-memory-performance-1.json)
- [Benchmark session 2](../evidence/physical/auxiliary/s3-psram-probe-20261130/com27-memory-performance-2.json)

Host read traces are retained losslessly as gzip files; each experiment receipt
records the compressed artifact SHA-256 and the original uncompressed SHA-256.
The replay tool validates both. The 32 focused parser, negative-case, memory
and retained-capture tests pass. Hosted CI is not yet asserted for this branch.

## Disposition and continuation

The quad-PSRAM investigation and bounded receive telemetry implementation are
complete for COM27 at the tested settings. The startup memory probe, exact
source/build artifacts, negative linker result, corrected layout, three
captures, two memory benchmarks and independent replay are retained. No goal
requires further ESP8266 work or an S3 source-pilot run in this increment.

Optional later work: reproduce on COM16 when it becomes available, extend
duration in a separately bounded profile with appropriately sized telemetry,
or investigate host delivery batching using the newly available device events.
The real receiver's forced-allocation-failure path has been reviewed in source
but not physically fault-injected; only the standalone memory probe injection
was executed. RF calibration, generic demodulation and 80 MHz PSRAM performance
remain separate work. None is promoted by this finite transport result.

## Follow-on DMA copy-path R&D

The follow-on branch `campaign/s3-spool-preparation` investigates whether the
receiver's CPU-to-PSRAM append can benefit from AHB GDMA. It is limited to S3-B
on COM27; ESP8266 boards, the Pico/ESP8285 and S3-A remain out of scope. All
copy tests start with radio initialization absent and use USB only.

The v0.8 callback-instrumented and v0.9 raw-status specimens both reproduced a
timeout at zero-based operation 657 of the second sequential spool, after
1,756 application callbacks. In v0.9 the last RX EOF and descriptor-error
interrupt snapshots contained raw bits `RX_DESC_ERROR` (bit 3) and
`RX_SUC_EOF` (bit 1) together. There were 1,537 same-IRQ overlap observations
among 1,756 normal EOF callbacks. The post-timeout pending-status samples had
no enabled interrupt bits; they are race-tolerant task reads and cannot explain
the earlier events or show hardware state coherently. The async-copy FSM was
still `RUN`, while RX/TX starts returned success and semaphore-give failures
remained zero. The complete copy was not verified, so integrity is `NOT-RUN`
and the GDMA cause remains `INCONCLUSIVE`.

Both attempts ended with an app-only restoration of the qualified IQTEL2
baseline and a positive radio-off status. The v0.9 image, hash, timeout,
preflight correction and restore receipts are in the
[physical evidence directory](../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-backlog2-v0.9-gdma-raw-status-retry1/).
The stale flash-helper option discovered before the physical retry is fixed,
with a parser regression test.

The v1.0.1 read-only freeze-frame image is built from pinned ESP-IDF 5.5.5.
SHA-256 is `B0C4995F5A779D71150524DFECC5A485E653E0730F5E6E2DA47A8FC01BC9B74C`;
its [receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-1.0.1-gdma-freeze-frame.json)
records source and patch identities. It also synchronizes the active transaction
pointer around snapshot and completion/idle-pool reuse after R&D identified an
unsynchronized v1.0.0 pointer read. Two post-flash attempts failed only on the
optional `CAPS` query after returning `SAFEINFO` and `VERSION`; the flasher was
aligned with the benchmark runner's real `SAFEINFO` + `INFO` handshake, which
checks exact profile, radio state, and 2 MiB PSRAM. The v1.0.1 physical run then
reached the DMA test and reproduced the failure at operation 657. Its snapshot
shows both mounts and starts successful, RX unparked with a cursor 36 bytes
from the head, and TX parked with cursor zero. The same TX values appeared
after the successful first spool, so they do not discriminate success from
failure. The host result is `FAIL`, copy integrity is `NOT-RUN`, and GDMA
diagnosis is `INCONCLUSIVE`. S3-B was restored to IQTEL2 and verified radio
off. See [CAPS handshake failures](../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-backlog2-v1.0.1-caps-probe1/)
and the [physical freeze-frame run](../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-backlog2-v1.0.1-info-verify1/).

The v1.1.0 aligned-PSRAM screen then completed physically on S3-B/COM27:
2,048 serialized 1,024-byte copies passed byte comparison, guards and CRC
`1193C5A9` in 343,028 us (6,113,646 B/s). The host disposition is
`INCONCLUSIVE` because the driver recorded 2,048 RX descriptor errors separate
from 2,048 normal EOFs; TX EOFs matched and TX descriptor errors were zero.
The [evidence directory](../evidence/physical/auxiliary/s3-psram-copybench-20261130-aligned-psram-v1.1.0-aligned-psram/)
includes image/build/flash/restore receipts and raw measurements. S3-B was
restored app-only to IQTEL2 and verified radio off.

Pinned source shows that the aligned body-only RX mount points to a cleared,
CPU-owned spare descriptor, while the old unaligned split leaves a different
spare-link shape. The v1.1.0 default-link control reproduced the operation 657
timeout after 1,756 completions and again recorded 1,756 RX descriptor errors.
The v1.2.0 RX-null arm changed only final RX-list termination: it again timed
out at operation 657 after 1,756 completions, but RX descriptor errors fell to
zero. RX and TX EOF counts remained 1,756, with 1,757 starts each. This
supports the spare-link explanation for the recurring error events while
showing null termination is not sufficient to resolve the missing completion.
The v1.3.0 live-register arm repeated operation 657's timeout after 1,756
callbacks and 1,757 successful starts per channel. At timeout, the RX/TX EOF
latches still held their pre-start values, not the geometry-derived current
EOF addresses (`0x3FCEBFC0` RX, `0x3FCEBF80` TX). FIFO byte counts were
nonzero at every level (RX 20/16/16; TX 16/16/16). This supports a buffered
data-path stall before normal EOF; it does not establish how many bytes
reached PSRAM or which channel stopped first. A v1.3 aligned screen passed all
2,048 copies with CRC `1193C5A9`, zero descriptor errors and zero final FIFO
counts. See the [v1.3 timeout and aligned evidence](../evidence/physical/auxiliary/)
in the specimen notes, with separate app-only IQTEL2 restore receipts.

Next sample the S3 group-level external-memory-reject raw/status/address
registers at timeout without clearing them; interpret a rejection only when
its channel matches active RX or TX. If none matches, add bounded
sequence-correlated ISR/task logging around start 1,757, dumped only after
timeout. Do not inspect mutable descriptor memory while DMA may own it. See
[S3-SPOOL-FOLLOWUP](S3-SPOOL-FOLLOWUP.md) and the
[specimen notes](../specimens/s3-psram-probe/README.md).

## Continuation update (1 December 2026)

The requested EXTMEM reject capture and destination controls have now run on
S3-B/COM27. Backlog 2 (v1.4) and backlog 1 (v1.5) both reproduce operation 657
after 1,756 callbacks, with no recorded EXTMEM reject. The fixed phase-0 v1.6
and fixed phase-28 v1.8 layouts pass four trials each (4,396 copies per
layout). v1.7's guard failure was a checker overread, corrected in v1.8.

The v1.9 1,084-byte stride leaves 32-byte gaps while preserving the original
phase sequence. It passes trial 0, then times out at operation 657 of trial 1
after 1,756 callbacks; no EXTMEM rejection or descriptor errors are recorded.
This rules out strict destination adjacency as a requirement for the timeout,
but the changed relative target address means phase cycling is not yet proven
causal. The failure is still a missing DMA completion, not evidence of data
integrity for the interrupted trial. The wrapper restored IQTEL2 and verified
radio off after every candidate run. See the updated [follow-up journal](S3-SPOOL-FOLLOWUP.md),
[specimen README](../specimens/s3-psram-probe/README.md), and v1.9 evidence
directory.

The v2.0 rotate-one control passed its sequential trial 0, then timed out in
trial 1 at operation 656, targeting slot 657, allocation-relative offset
712,188, phase 28, pointer 0x3C0DE63C, and source offset 16,832. It had 1,755
callbacks/normal RX EOF/TX EOF, 1,756 starts per channel, zero descriptor/start
errors or EXTMEM rejects, RX unparked and TX parked. Integrity is NOT-RUN and
GDMA cause INCONCLUSIVE; the restore receipt is PASS with SAFEINFO radio-off.
This matches v1.9's destination offset and phase but shifts the failure one
operation earlier, weakening a fixed operation-index threshold. v1.9 did not
record an absolute pointer, so equality of the raw address across runs is
inferred rather than measured. The source offsets differ, and the one-slot
rotation also changes source/destination pairing and phase sequence.

The v2.1 rotate-eight control passed trial 0 (1,099 operations, CRC32
76505282, 6.109 MB/s), then timed out at operation 657 of trial 1, targeting
slot 665, offset 720,860, pointer 0x3C0E081C, phase 28, source offset 17,884.
The pointer is 8,672 bytes above v2.0's, exactly eight strides; both imply the
same allocation base 0x3C030840. The exact slot moved but operation and phase
did not, weakening a fixed relative-slot explanation. Callback/RX EOF/TX EOF
counts are 1,756 against 1,757 starts per channel; descriptor/start errors
and EXTMEM rejects are zero. RX is unparked, TX parked. Integrity is NOT-RUN,
GDMA cause INCONCLUSIVE, and IQTEL2 restore/SAFEINFO radio-off passed. Three
earlier v2.1 setup preflights were rejected before any copy after catching
mode-selector omissions; all restored the same baseline.

The v2.2 source-one/rotate-eight control passed trial 0 with CRC32 76505282
and 6.111 MB/s, then timed out again at trial 1/op657, slot 665, relative
offset 720,860, pointer 0x3C0E081C and phase 28. Source offset changed
17,884→18,936 (source phase 28→24 mod32); counts were 1,756 callbacks/normal
RX EOF/TX EOF against 1,757 starts per channel, with no descriptor/start/
mount errors or EXTMEM rejects. RX remained unparked and TX parked. The exact
v2.1 source offset/phase is not required for the same stall. The
[v2.2 receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261201-phasecycle-gap32-source1-rotate8-v2.2.0/copy-benchmark.json)
records the timeout and the [PASS IQTEL2 restore](../evidence/physical/auxiliary/s3-psram-copybench-20261201-phasecycle-gap32-source1-rotate8-v2.2.0/restore-S3-B-baseline.json).
Image SHA-256: `3B4B1D4B5EBFBA0B7C425DED04C68B3C8A1DACABD0CE24372C114226541A4690`.

The v2.3 origin+4 control retained v2.2's source/destination mapping and
shifted the destination pointer by four bytes. Setup records origin phase 4,
prefix pad 4, immediate prefix guard 32, prefix check 36, and allocation
1,191,208 bytes. Trial 0 passed 1,099 copies, CRC32 76505282 and 6.101 MB/s.
Trial 1 timed out at op642, slot650, offset704,600, pointer 0x3C0DC89C,
phase28, source offset3156. It recorded 1,741 callbacks/normal RX EOF/TX EOF
against 1,742 starts, no descriptor/start/mount errors or EXTMEM reject, RX
unparked and TX parked. The failure moved 15 operations earlier to a different
address and source offset while retaining destination phase28. Fixed phase28
passes, so the current evidence supports a phase-at-operation or phase-history
interaction rather than phase28 alone. Incomplete-trial integrity is NOT-RUN
and GDMA cause INCONCLUSIVE. The [v2.3 receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261201-phasecycle-gap32-source1-rotate8-origin4-v2.3.0/copy-benchmark.json)
and [PASS IQTEL2 restore](../evidence/physical/auxiliary/s3-psram-copybench-20261201-phasecycle-gap32-source1-rotate8-origin4-v2.3.0/restore-S3-B-baseline.json)
record the run; image SHA-256 is `7F1DD2E65F1BC4765FE0F409B3E8BDD1FAE97DC98AE66BD17734438BE9900597`.

The v2.4 origin+8 control retains v2.2's source/destination mapping and shifts
the destination origin to phase 8. Trial 0 passed 1,099 copies with CRC32
76505282 at 6.115 MB/s. Trial 1 timed out at operation 643, slot 651, relative
offset 705,684, pointer 0x3C0DCCDC, phase 28 and source offset 4,208. This is
the predicted next phase-28 event after v2.3's operation 642; operation 657
would have phase 4. The failure therefore moved with that phase event instead
of staying at a fixed operation index. Counts were 1,742 callbacks and RX/TX
EOFs against 1,743 starts per channel, with no descriptor/start/mount errors,
semaphore failures or EXTMEM rejects; RX remained unparked and TX parked.
Integrity is NOT-RUN and GDMA cause INCONCLUSIVE. The result supports a
phase-event interaction, while the passing fixed-phase-28 control means phase
28 alone is not sufficient and accumulated driver state remains a possible
cofactor. The [v2.4 receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261201-phasecycle-gap32-source1-rotate8-origin8-v2.4.0/copy-benchmark.json)
and [PASS IQTEL2 restore](../evidence/physical/auxiliary/s3-psram-copybench-20261201-phasecycle-gap32-source1-rotate8-origin8-v2.4.0/restore-S3-B-baseline.json)
retain the run. Image SHA-256 is
`C8902DE267223DC8B5F59B84458844F4BF5AFF12B50E856BBAC9D3836E49469C`.
The app-only restore verified S3-B/COM27 on IQTEL2 with `SAFEINFO radio=off`.

The origin24 follow-up passed operation 647, a phase-28 event, and timed out at
operation 655, also phase 28. The failing destination was slot 663, relative
offset 718,692, pointer 0x3C0DFFBC; source offset was 16,832. Trial 0 passed
1,099 copies with CRC32 76505282 at 6.115 MB/s. At timeout there were 1,754
callbacks/RX EOF/TX EOF against 1,755 starts per channel, no descriptor/start/
mount/EXTMEM errors, RX unparked and TX parked. Incomplete-trial integrity is
NOT-RUN and GDMA cause INCONCLUSIVE. The two earlier phase-28 events in this
trial passed, so phase 28 alone and the first phase-28 event after a shift are
not sufficient explanations. The result remains compatible with an
address/source pairing or phase-history interaction plus accumulated driver
state. The [v2.5 receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261201-phasecycle-gap32-source1-rotate8-origin24-v2.5.0/copy-benchmark.json)
and [PASS IQTEL2 restore](../evidence/physical/auxiliary/s3-psram-copybench-20261201-phasecycle-gap32-source1-rotate8-origin24-v2.5.0/restore-S3-B-baseline.json)
retain the measurements. The app-only restore verified IQTEL2 and
`SAFEINFO radio=off` on S3-B/COM27.

The v2.6 origin24 reinstall control then passed trial 0 on the original
backlog-2 handle and a full source-one/rotate-eight trial 1 on a newly
installed backlog-2 handle (CRC32 `A712CD20`). Reinstall took 576 us. The
new-handle snapshot restarted at 1,099 starts/EOFs; its last EOF descriptor
addresses were reused from the prior handle (`0x3FCEBFE0` RX,
`0x3FCEBFA0` TX). Trial 2 timed out again at operation 655, slot 663, source
offset 16,832, destination offset 718,692/address `0x3C0DFFBC`, phase 28. The
new handle had 1,755 starts against 1,754 RX/TX EOFs, with no descriptor,
start, semaphore or EXTMEM-reject errors; RX was unparked and TX parked. The
failing copy integrity remains NOT-RUN, so GDMA cause is INCONCLUSIVE.

This indicates that one fresh handle can complete the rotated spool, but the
next identical rotated spool fails at the same operation and tuple as v2.5.
Reinstall delayed the stall by one complete spool; it did not eliminate it.
The repeated 1,755-start failure point supports a per-handle/channel accumulated
state lead, but is not causal proof. Because trial1 and trial2 use the same
mapping, the exact failing operation-655 tuple passed once before it failed on
the next spool. Inferred since-boot totals are 2,854 starts and 2,853
completions (1,099 on the first handle, 1,755 on the reinstalled handle). The
[v2.6 receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261130-phasecycle-gap32-source1-rotate8-1084-v2.6.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-control/copy-benchmark.json)
and [PASS IQTEL2 restore](../evidence/physical/auxiliary/s3-psram-copybench-20261130-phasecycle-gap32-source1-rotate8-1084-v2.6.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-control/restore-S3-B-baseline.json)
are retained. Image SHA-256:
`A91E8D6D2F8BF19EDF2DA08625F1026788A7E6D2CE9DEB19044A2C7F83DA879B`.

The v2.7 reinstall-each control kept the origin24 source-one/rotate-eight
workload and reinstalled backlog 2 after trials 0, 1 and 2. All four 1,099-copy
trials passed integrity and guards: sequential trial 0 CRC32 `76505282`, then
three identical mapped trials CRC32 `A712CD20`. Each trial had 1,099 callbacks,
RX/TX EOFs and starts, zero descriptor/start errors, and zero EXTMEM rejects.
Reinstalls took 571/564/553 us; each left 284,304 internal bytes free with a
229,376-byte largest block. Throughput was 6.114805–6.116132 MB/s (median
6.115597 MB/s); GDMA diagnostics and the host result both PASS. Event order was
trial0/reinstall/trial1/reinstall/trial2/reinstall/trial3.

This is consistent with the v2.6 stall depending on reuse or accumulated state
within a handle: v2.6 passed one mapped spool on the fresh handle then stalled
at the exact operation-655 tuple in the next, whereas v2.7's three mapped
spools each passed on a fresh handle. It is evidence for a handle-lifetime lead,
not a causal diagnosis. All v2.7 handles reused the same last RX/TX EOF
descriptor addresses (`0x3FCEBFE0`/`0x3FCEBFA0`), so descriptor relocation was
not varied. The [v2.7 receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261130-phasecycle-gap32-source1-rotate8-1084-v2.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-control/copy-benchmark.json)
and [PASS IQTEL2 restore](../evidence/physical/auxiliary/s3-psram-copybench-20261130-phasecycle-gap32-source1-rotate8-1084-v2.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-control/restore-S3-B-baseline.json)
retain the full evidence. Image SHA-256 is
`8B2F8F9CB05A93F482BFCB52C359419E584C89BFF6CDEFEDF0C6E57BC1455FE9`; baseline
SHA-256 is `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA`.
The build and run were radio-off and USB-only on S3-B/COM27.

### v2.8–v3.0 backlog-4 controls

The backlog-4 series kept the v2.5 origin24 geometry and mapping. v2.8 passed
trial0, reinstalled once, passed mapped trial1, then stalled at trial2/op655
on slot663, source offset16,832, destination offset718,692/address
`0x3C0DFFBC`, phase28. The fresh handle had 1,755 starts versus 1,754 EOFs.
v2.9 reset the RX/TX channels after trial0 but kept the handle; it failed on
the same tuple at 2,854 lifetime starts/2,853 completions, or 1,755 starts
since reset. v3.0 additionally retained the transaction link-list containers
(four allocations, 2,850 reuses per direction); it failed at the same tuple
and counts despite descriptor-address changes. One `gdma_reset()` and list
retention did not prevent a later stall in a 1,755-start post-reset epoch.
Incomplete-copy integrity is NOT-RUN; each cause remains INCONCLUSIVE.

Receipts: [v2.8](../evidence/physical/auxiliary/s3-psram-copybench-20261201-backlog4-reinstall-v2.8.0/copy-benchmark.json),
[v2.9](../evidence/physical/auxiliary/s3-psram-copybench-20261201-channelreset-backlog4-v2.9.0/copy-benchmark.json),
[v3.0](../evidence/physical/auxiliary/s3-psram-copybench-20261201-retained-linklists-channelreset-backlog4-v3.0.0/copy-benchmark.json).
Each folder contains a PASS IQTEL2 restore receipt.

### v3.1 fresh-handle-per-trial backlog-4 control

v3.1 retained backlog4, origin24 and the same mappings but reinstalled after
each trial. On S3-B/COM27, all four 1,099-copy trials passed, for 4,396 total
copies. Every handle had exactly 1,099 starts and RX/TX EOFs/callbacks; CRCs
were `76505282` then three `A712CD20`, with intact canaries and zero data,
descriptor, start or EXTMEM-reject errors. Reinstalls took 557/555/551 us.
Throughput was 6.120730–6.122027 MB/s (median 6.121508 MB/s).

This rejects a simple run-global 2,854-start threshold: all 4,396 copies
passed. It confirms that the mapped tuple passes when work is divided into
1,099-copy fresh-handle epochs, but does not identify whether the relevant
reset is in the async-memcpy context or the channel/interrupt lifecycle. v2.8
and v2.9/v3.0 all failed after 1,755 starts in their fresh-handle or post-reset
epoch. The
[v3.1 physical receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261201-reinstall-each-backlog4-v3.1.0-attempt04-parserfix/copy-benchmark.json),
[flash identity](../evidence/physical/auxiliary/s3-psram-copybench-20261201-reinstall-each-backlog4-v3.1.0-attempt04-parserfix/flash-copybench-S3-B.json),
[baseline restore](../evidence/physical/auxiliary/s3-psram-copybench-20261201-reinstall-each-backlog4-v3.1.0-attempt04-parserfix/restore-S3-B-baseline.json),
and [build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-3.1.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-backlog4-control.json)
retain exact artifacts. Image SHA-256:
`50B606A0981145625BFAF1986B876AF9D1BFBE51C4A8EB3A50C25B118F80B740`.

The v3.1 image emitted one startup `TRACE command=` line before each USB
command dispatch to diagnose the missing INFO response. It did not trace the
measured copy loop. Two identity-only attempts restored the baseline without
running copies; attempt3 passed trials0–1 before a host collector guard
incorrectly rejected the second expected reinstall. Attempt4 fixed that guard
and completed the full run. S3-B/COM27 is restored app-only to IQTEL2 and
radio-off verified. No RF commands were issued.

Pinned ESP-IDF 5.5.5 review: `gdma_reset()` pulses the per-channel reset; S3
M2M `gdma_connect()` also resets the FSM/FIFO before applying the peripheral
route. Deleting a channel additionally frees its interrupt, disables/clears
interrupt status, and releases channel/pair objects. A GDMA group reset occurs only if
its shared reference count reaches zero. Full uninstall frees the transaction
pool and its link lists/stash buffers; reinstall allocates fresh state. v3.2
preserved one context and transaction pool while recreating only channels and
interrupt registrations at each idle trial barrier, recording pair IDs, M2M
trigger instance/bus IDs, and callback/start/EOF counts. Deleting the pair may
drop the final group reference, deinitialize GDMA and turn off its clock; new
group allocation then resets group registers. Therefore v3.2 preserved
software state but could not exclude a hardware-group reset. It then passed
four trials with the software context and pool retained:
4,396 copies, CRC32 `76505282` then `A712CD20` three times, 6.115129–6.115937
MB/s (median 6.115436 MB/s), zero data/descriptor/start/EXTMEM-reject errors,
and intact guards. Channel generation advanced 1–3 at the inter-trial barriers;
all channel lifecycle/configuration calls returned `ESP_OK`. Group/pair IDs
stayed 0/0 and M2M trigger stayed instance 0 with `SOC_GDMA_BUS_ANY` bus `-1`.
Thus the software context/pool need not be reinstalled for this workload.
Deleting the pair may still drop the last group reference and trigger a
GDMA HAL/clock reset; the v3.3 same-group keeper control below resolves that
confound. The [v3.2 physical receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261201-phasecycle-gap32-source1-rotate8-v3.2.0-channelrecreate-attempt03/copy-benchmark.json),
[PASS IQTEL2 restore](../evidence/physical/auxiliary/s3-psram-copybench-20261201-phasecycle-gap32-source1-rotate8-v3.2.0-channelrecreate-attempt03/restore-S3-B-baseline.json),
[build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-3.2.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-backlog4-control.json)
and [firmware](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-3.2.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-backlog4-control.bin)
retain the result. Image SHA-256:
`4DA333349A553DB30F82DD8BB242941312B6F96B62F98AAA5B55AE2882CEC74F`. The
first two attempts stopped after trial 0 because they rejected the valid
`SOC_GDMA_BUS_ANY == -1` sentinel; both restore receipts remain in their
attempt directories. The final attempt restored S3-B/COM27 app-only to IQTEL2
and verified radio off; no RF commands were sent.

### v3.3 same-group keeper control — PASS

v3.3 kept an unconnected RX keeper channel on pair 1 in GDMA group 0 while
deleting and recreating async-memcpy's copy pair 0 at three idle trial barriers. On
S3-B/COM27 all four 1,099-copy trials passed (4,396 copies total), CRC32
`76505282` then `A712CD20` three times, intact guards, and zero data,
descriptor, start or EXTMEM-reject errors. Throughput was 6.125368–6.133981
MB/s (median 6.133461 MB/s). The group reference count remained 2, init count
1, and deinit count 0 before and after every recreation. This demonstrates
that the exact v3.2 workload passes without GDMA group teardown/reset; it does
not establish behavior for active-transfer teardown, async-memcpy uninstall,
or other GDMA clients. The v3.1/v3.2/v3.3 medians (6.121508/6.115436/6.133461
MB/s) are descriptive short-run results, not a statistical comparison.

The [v3.3 receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261201-phasecycle-gap32-source1-rotate8-v3.3.0-groupkeeper-attempt03/copy-benchmark.json),
[PASS baseline restore](../evidence/physical/auxiliary/s3-psram-copybench-20261201-phasecycle-gap32-source1-rotate8-v3.3.0-groupkeeper-attempt03/restore-S3-B-baseline.json),
[build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-3.3.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-groupkeeper-backlog4-control.json)
and [firmware image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-3.3.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-groupkeeper-backlog4-control.bin)
preserve exact artifacts. Image SHA-256:
`B49EBB0079869C7CCF6240AB9374635CD45083C70040947FE383A986A3D7E7B1`. The board
was restored app-only to IQTEL2 and verified `SAFEINFO radio=off`; no RF
commands were sent.

The pinned IDF base is commit `b774170ff46c393eeb5e495ea37936038d3f4f4f`;
the [patch manifest](../specimens/s3-psram-probe/patches/gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-groupkeeper-backlog4-control-manifest.json)
and [source patch](../specimens/s3-psram-probe/patches/idf-5.5.5-async-memcpy-gdma-channel-recreate-groupkeeper-v3.3.patch)
record patch SHA-256 `E437930853F546332B5FBBF12CA4F58CBBF1488C87FC136E98C03C26731B4C75`.

Two initial attempts stopped at host validation before copying: attempt 1
selected the v3.2 manifest; attempt 2 omitted the origin-24 setup mapping.
Receipts and restore evidence remain in the corresponding attempt 01 and 02
directories. The corrected attempt 03 completed the discriminator.

### v3.4 same-channel reset-each-epoch control — PASS

S3-B/COM27 passed four 1,099-copy trials (4,396 copies) with `gdma_reset()`
applied to the existing RX/TX channels after trials 0, 1, and 2. Channel
allocation, interrupt registration, async-memcpy context/pool, and the exact
origin-24/source-1/rotate-8/backlog-4 mapping remained in place. Content and
guards passed; data, descriptor, start, and EXTMEM-reject errors were all zero.
CRC32 was `76505282` for trial 0 and `A712CD20` for the other three. The
measured rate ranged 6.123486–6.126569 MB/s, median 6.126147 MB/s. The resets
returned zero with idle FSM and aligned cumulative counts at each barrier.

The first run stopped after the first reset because the host interpreted the
intertrial `channel_reset` event as final completion. The parser was corrected
to require a separate validated `done` event; the failed host receipt and the
corrected full run are both preserved. The board was returned app-only to
IQTEL2 and verified `SAFEINFO radio=off`; neither run sent RF commands.

The result shows per-epoch reset is sufficient in this bounded memory-copy
case, not that it is necessary or adequate for live SDR capture. The [v3.4
receipt](../evidence/physical/auxiliary/s3-psram-copybench-20261201-channelreset-each-backlog4-v3.4.0-attempt02/copy-benchmark.json),
[PASS restore](../evidence/physical/auxiliary/s3-psram-copybench-20261201-channelreset-each-backlog4-v3.4.0-attempt02/restore-S3-B-baseline.json),
[firmware image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-3.4.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-each-backlog4-control.bin)
(SHA-256 `25BE65A0B3BFF9D6D5F1F31DA4B7B7D05C7A482E7CDF04871398018C07E015A7`),
and [build receipt](../specimens/s3-psram-probe/artifacts/copybench-build-receipt-3.4.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-each-backlog4-control.json)
retain exact evidence.

### Next discriminator: reset-interval bracket

The ordinary `gdma_disconnect()`/`gdma_connect()` pair cannot isolate route
churn from reset: on ESP32-S3, connect resets the channel FSM/FIFO before
restoring the route. Thus v3.3 channel recreation also reset each new pair.
A true no-reset route toggle would require custom GDMA-internal LL programming
and trigger-use bookkeeping; defer it.

Keep the v3.4 same-channel reset path and exact mapping, varying only copies
between reset barriers. Compare 1,099 (existing reference), 1,754, and 1,755
copies per epoch. The 1,755 arm attempts to reproduce the earlier v2.9 stall,
not assume a threshold. Record starts/EOFs/callbacks, reset codes, pending
raw/masked status, CRC/guards, and exact failure operation. Run 1,754/1,755
separately and repeat or reverse order. Keep radio disabled. If the boundary
repeats, replicate on S3-A, then integrate capture-to-USB with this copy path
retained as the control.

## S3 spool GDMA reset update — 2026-12-02

The v3.6 selective-reset pair and its TX-first/RX-second replication have been
completed on S3-B. RX-only reset crossed global attempt 1,755 and stalled at
2,854 in both run orders; TX-only reset stalled at 1,755 in both. The matched
v3.7 no-reset control was then built from the same v3.6 GDMA instrumentation
patch and run twice. Both radio-off runs passed the 1,099-copy baseline at
about 6.096 MB/s, passed a strict idle checkpoint with zero reset API calls,
then completed 655 mapped operations and stalled at attempt 1,755. Both
restored IQTEL2 and verified radio off.

The [v3.7 image](../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-3.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-no-reset-control.bin)
SHA-256 is `0D0BF5BDBCE35B4C82E5FC7CA7AF40DB03DACB48480E5B8DCAFE4853F4DFA914`.
See the [paired physical summary](../evidence/physical/auxiliary/s3-psram-copybench-20261202-phasecycle-gap32-source1-rotate8-1084-v3.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-no-reset-control/comparison-summary.json),
[updated roadmap](../docs/ROADMAP.md), and [evidence record](../docs/EVIDENCE.md#s3-selective-gdma-channel-reset-arms--2026-12-02).

This pattern associates RX-only reset with one extra mapping cycle, but does
not prove causality. The timeout status is RX/TX raw `0x21`/`0x09`; channel-age
values are derived from application bookkeeping, both channels share the M2M
trigger, and snapshots are not coherent freezes. The next experiment is a
paired idle-only reset at the first boundary: after 655 mapped copies and
before attempt 1,755, reset RX in one arm and TX in the other only after fresh
idle/counter/error checks, then verify unchanged idle counters before
submitting operation 655. Abort before reset if any predicate fails; never
reset after the five-second timeout while DMA may be active. Keep the work on
S3-B, radio-off, and restore the qualified IQTEL2 app-only image after each arm.

## S3 spool GDMA reset update — 2026-12-02 v3.8 result

The planned v3.8 intervention has now been run twice in opposite RX/TX order
on S3-B / COM27 using a 214,160-byte radio-disabled image (SHA-256
`3A4B3F8986838300E81499DFDB8C870B903E72C2C2CB4B06A08C92F8401CA7A4`). The
image uses pinned IDF `b774170ff46c393eeb5e495ea37936038d3f4f4f`, the v3.6
driver patch, and quad PSRAM at 40 MHz.

Each baseline passed 1,099 copies, CRC32 `76505282`, guards, and about
6.095 MB/s. Each selected reset passed the strict software-idle/counter/error
checks at attempt 1,755; the APIs returned 0 and counts remained 1,754. RX-only
reset completed all 1,755 mapped copies twice with CRC32 `76505282` and intact
guards. TX-only reset timed out at operation 655 twice after 655 mapped
completions; copy integrity is **INCONCLUSIVE**. All wrappers restored
app-only IQTEL2 and verified radio off. No RF commands were sent.

Pinned IDF source shows a selected-direction FSM/FIFO-pointer reset. The
observed RX/TX split is repeatable under reversed run order on this one specimen
but does not identify root cause. The next discriminator is v3.9: record
read-only RX/TX descriptor, prefetch, link-parked, interrupt-enable, FIFO, and
EOF-address fields immediately before and after reset; require both hardware
descriptor FSMs parked before reset; then repeat the paired arms. See the
[accepted physical receipts](../docs/EVIDENCE.md#s3-v38-boundary-selective-reset--2026-12-02),
[specimen record](../specimens/s3-psram-probe/README.md#v38-first-boundary-selective-reset--repeated-directional-result),
and [follow-up analysis](S3-SPOOL-FOLLOWUP.md#v38-first-boundary-selective-reset--repeated-directional-result).

## S3 spool GDMA reset update — 2026-12-02 v3.9 result

The v3.9 order-reversed pair ran on S3-B / COM27 with radio initialization
absent. The 215,152-byte image SHA-256 is
`00C20F87FE2B2F1569D145A5D5AA2089EB89A481DAFD9FDEB17EF57CF58D3EBA`.
The RX-only reset arm crossed the first boundary and completed all 1,755
mapped operations (CRC32 `76505282`, zero errors, intact guards). The reversed
TX-only arm's reset API returned success but its mapped operation 655 timed
out after 655 mapped completions; transfer integrity is **INCONCLUSIVE**.

Both gates required idle software state and both hardware links parked. The
sampled register values were identical before and after each reset: parked
bits one, link heads/prefetch zero, interrupt enables `0xe`/`0x6`, FIFO status
`0xf00003a`/`0x780002a`, RX/TX pending raw/masked status `0/0` and `9/0`, and
unchanged sampled EOF and EXTMEM_REJECT fields. This does not show whether
internal reset state changed. Both arms passed the 1,099-copy baseline and
restored app-only IQTEL2 with radio off. No RF command was issued.

The early host runner rejection and later INFO? preflight failure are recorded
as non-benchmark attempts; restoration passed in both. The manual INFO query
summary is explicitly marked reconstructed rather than as a raw transcript.
See the [v3.9 evidence table](../docs/EVIDENCE.md#s3-v39-boundary-reset-hardware-snapshots--2026-12-02),
[specimen record](../specimens/s3-psram-probe/README.md#v39-boundary-reset-hardware-snapshots),
and [research journal](S3-SPOOL-FOLLOWUP.md#v39-boundary-reset-hardware-snapshots).

Next at this point in the chronology was v4.0: perform one verified 1,052-byte
internal-SRAM-to-internal-SRAM GDMA canary after the guarded reset and before
mapped operation 655. The extra canary shifts that mapped start to 1,756, so
host event ordering and attempt accounting need an explicit new profile.
Repeat RX/TX arms in reversed order, keep radio disabled, and do not reset after
an active timeout.

## S3 spool GDMA/PSRAM continuation — 2026-12-02 v4.7 result

The v4.7.0 three-slot post-canary rotation pair completed on S3-B / COM27 in
TX→RX and RX→TX order. Both runs passed the baseline, guarded reset/canary
sequence, and second boundary snapshot, then reached the same preregistered
INCONCLUSIVE timeout at operation 2,410 / slot 215 / source offset 21,040 /
destination offset 233,060 / address `0x3C0696DC` / phase 28. Compared with
v4.6.0, the operation and source age shifted one copy earlier while destination
slot/address/phase stayed fixed. Both restores verified the radio-off IQTEL2
baseline; no RF commands were sent. The first host-admission attempt is
separately recorded and excluded as a measurement.

The [v4.7 comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.7-post-canary-rotate3-base-shift32-attempt02/rotation-comparison.json)
hash-validates both order arms, raw UART, firmware/build receipts, and app-only
restores. Continue with v4.8: keep rotation=3, operation/source mapping, and
reset/canary sequence fixed while changing mapped-trial-1 destination base
shift from +32 to +36 bytes. This preserves alignment but changes both absolute
address and modulo-32 phase. Preregister slot-following at operation 2,410 /
slot 215 / source 21,040 / destination offset 233,060 / address
`0x3C0696E0` / phase 0, versus operation/source age at operation 2,411 / slot
216 / source 22,092 / destination 234,144 / address `0x3C069B1C` / phase 28.
Neither timeout is a copy-integrity pass or root-cause proof.

## S3 spool GDMA/PSRAM continuation — 2026-12-02 v4.8 result

v4.8.0 retained the three-slot post-canary rotation and changed only the
mapped-trial-1 destination base shift from +32 to +36 bytes. Both reset orders
on S3-B / COM27 passed the common baseline, both guarded resets, the internal
canary, and both boundary snapshots. Both then recorded the same unexpected
INCONCLUSIVE timeout at global attempt 3,496 / mapped operation 2,395 / slot
200 / source offset 5,260 / destination offset 216,800 / address `0x3C06575C` /
phase 28. There were 3,495 callbacks and RX/TX EOFs versus 3,496 starts, no
descriptor errors, and no EXTMEM reject. The timeout moved 15 operations and
slots earlier than v4.7, changing the address while retaining phase 28. This
is a useful next hypothesis, not a cause attribution.

The [v4.8 comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.8-post-canary-rotate3-base-shift36-attempt02/destination-base-shift-comparison.json)
hash-validates both reset-order arms and revalidates the v4.7 pair. Both
candidate writes and app-only IQTEL2 restores passed identity checks; restores
verified `SAFEINFO radio=off`. Radio initialization was absent and no RF
commands were sent. The first v4.8 TX→RX run captured the same raw timeout but
had a host-side KeyError during receipt assembly; it is preserved separately
from the error-free pair.

Next, use v4.9 with only a +40-byte mapped-trial-1 base shift. Register before
execution two alternatives: fixed operation/source age at operation 2,395 /
slot 200 / source 5,260 / destination 216,800 / address `0x3C065760` / phase 0;
or a phase-28-following timeout at operation 2,396 / slot 201 / source 6,312 /
destination 217,884 / address `0x3C065B9C` / phase 28. Keep all results
INCONCLUSIVE unless mapped copying completes with integrity checks. Restore
the radio-off IQTEL2 baseline after every physical arm.
## S3 PSRAM v4.9 result — 2026-12-02

The +40-byte profile kept rotation=3 and changed only the mapped-trial-1 base
shift. Both orders on S3-B / COM27 passed the 1,099-copy baseline, two guarded
resets, internal canary, and boundary snapshots, then timed out unexpectedly at
global attempt 3,513 / operation 2,412 / slot 217 / source 23,144 / destination
235,228 / address 0x3C069F5C / phase 28. Both restores verified radio off.
Copy integrity remains **INCONCLUSIVE**; cause is unestablished. The validated
[comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.9-post-canary-rotate3-base-shift40-attempt04/destination-base-shift-comparison.json)
rechecks both arms and the v4.8 pair. Attempts01–03 have individual launch
status receipts and are not substituted for these measurements.

## S3 PSRAM v4.10 result — 2026-12-02

The +44-byte profile retained rotation=3 and changed only the mapped-trial-1
base shift. Corrected-wrapper TX→RX and RX→TX runs on S3-B / COM27 both passed
the common baseline, then timed out unexpectedly at global start 1,751 /
operation 650 / slot 650 / source 10,520 / destination 704,600 / address
0x3C0DC8DC / phase 28. The timeout preceded the first reset at 1,755, so no
reset or reset order was exercised. The expected attempts 3,496 and 3,498
were not reached. Both outcomes and copy integrity remain **INCONCLUSIVE**.
Exact artifacts, firmware identity, raw UART, and radio-off restores are
checked by the [v4.10 comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.10-post-canary-rotate3-base-shift44-attempt05-RX-TX/destination-base-shift-comparison.json).
No RF command was issued.

v4.11 implemented that +48-byte shift. Both reset-order configurations passed
the baseline and reproduced a timeout before reset at attempt 1,752 / operation
651 / slot 651 / source 11,572 / destination 705,684 / address `0x3C0DCD1C` /
phase 28. Restores verified IQTEL2 radio-off; integrity remains
**INCONCLUSIVE**. The pair advances the operation by one relative to v4.10
while preserving phase 28 but does not isolate address, operation or payload.
See the [v4.11 comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v411-retry2/dual-reset-order-RX-TX/destination-base-shift-comparison.json).

The +52-byte follow-up completed in v4.12. Both reset-order configurations
matched the predicted timeout at attempt 1,753 / operation 652 / slot 652 /
source 12,624 / destination 706,768 / address `0x3C0DD15C` / phase 28. Both
passed the baseline and restored IQTEL2 radio-off; neither reset ran and copy
integrity remains **INCONCLUSIVE**. See the [paired comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4120-destination-rotate3-base-shift52-retry2/dual-reset-order-RX-TX/destination-base-shift-comparison.json).

The corrected +84 and +85 arms and the next +86 discriminator are recorded in
the dated [S3 spool follow-up journal](S3-SPOOL-FOLLOWUP.md#v4140-mapped-trial-1-base-shift-85--both-reset-orders-pass).
The +84 pair stopped before reset at operation 652 / address `0x3C0DD17C` /
phase 28 in both configured orders. The +85 pair on S3-B / COM27 passed the
baseline, both reset orders, internal canary and complete 5,920-operation
mapped epoch, then both arms restored the qualified IQTEL2 application and
verified radio off. The one-byte shift comparison remains **INCONCLUSIVE** for
cause; its hash-bound receipt is under
[`v4.14.0-final-host-fix`](../evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.14.0-final-host-fix/dual-reset-order-RX-TX/destination-base-shift-comparison.json).


## 2026-12-03 handoff: v4.34 post-unlock RX FIFO comparison

Completed the pinned ESP-IDF v3.12 build and paired v4.34 radio-off run on S3-A/COM16 and S3-B/COM27. Two setup-only attempts correctly stopped before DMA when both live mapped bases were one 64 KiB page above the v4.33 plan; both restored the IQTEL2 baseline. The v4.34 fixed target was rebased to operation 652 at `0x3c0ee4fc`, preserving phase, split, gap, and allocation geometry across the pair.

Twelve final cells completed: early/late passed 8/8 prefixes with CRC `76C6B656`; head timed out at operation 652 in 4/4 and remains INCONCLUSIVE for copy integrity. Inside-lock stage 2 and post-unlock stage 3 were uniformly 24 bytes/full; after-both stage 4 was 20 bytes/not-full for head and 24 bytes/full for early/late. All candidate flashes and radio-off restores passed; no RF activity occurred. See the [comparison](../evidence/physical/auxiliary/s3-psram-copybench-20261203-v434-runtime-history-tx-unlock-rx-fifo-1752-rebased-target-comparison.md), [v4.34 specimen section](../specimens/s3-psram-probe/README.md#v434-attempt-1752-post-unlock-rx-fifo-sample--2026-12-03), and [patch manifest](../specimens/s3-psram-probe/patches/gdma-transaction-geometry-v3.12-tx-unlock-rx-fifo-1752-manifest.json). The stage-3/4 bracket remains temporal evidence, not causal proof. Next: isolate progress between those observations while keeping the setup radio-off and restoring the baseline after every cell.

## 2026-12-04 continuation — v4.45.0 RX_DONE pointer capture complete

The current work is in `C:\cyd-diviner\SDR8266-s3-psram`. The exact v4.45.0 radio-off image is 272,704 bytes, SHA-256 `49653F14799AAEEED20C8CBC8F325CF4A0D769C50E87F55C53AFA6151F2FAEC0`; build receipt SHA-256 `C011BBDA0BFA7CC9340FDBCACAC0D94F8F0A3674A69724571F398F1C5478DFBE`. It is based on ESP-IDF `b774170ff46c393eeb5e495ea37936038d3f4f4f`, GDMA patch v3.20, quad PSRAM 40 MHz, with radio initialization absent.

S3-A/COM16 and S3-B/COM27 both passed setup-only calibration. The counterbalanced 8-cell pointer-read A/B completed; every cell timed out at RX start attempt 1,752 after 1,751 normal EOF callbacks, returned `INCONCLUSIVE_RESTORED`, and verified IQTEL2 radio-off restoration. The strict-idle reset returned 259 and issued no reset in all eight timeouts. RX_DONE observer count was 3,285 per cell, including one callback at attempt 1,752; no callback-count or completion-outcome difference was detected with pointer reads enabled. No RF receive or transmission occurred.

The four pointer-enabled cells produced identical raw records. At the known successful attempt-1 terminal EOF, event address / `IN_SUC_EOF_DES_ADDR` / `IN_STATE` low18 / BF0 aligned at `0x3FCECA80`, while `IN_DSCR=0` and BF1 was `0x3FCECA74`. At attempt 1,752, event EOF was zero; raw status/masked was `0x21/0x01`; `IN_STATE=0x2ECCA8` (low18 `0x2CCA8`); BF0/BF1 were `0x3FCECCA8/0x3FCECC9C`; and `IN_SUC_EOF_DES_ADDR=0x3FCECBE4` matched the prior last-success address, not the active four-entry list. The successful terminal pattern supports the TRM's special final-descriptor description but does not resolve non-final semantics or timeout cause.

The v4.45 candidate mode was initially absent from `flash_s3_app.py`; setup attempt 01 stopped before write and is preserved as `PREFLIGHT_BLOCKED_NO_WRITE`. Added the mode/profile mapping, exact CAPS validation, and enrollment regression test; setup attempt 02 and the physical campaign then passed their guards. See [comparison](../evidence/offline/s3-psram-copybench-20261204-v4450-rx-done-pointer-capture-ab-comparison.md), [plan](../evidence/offline/s3-psram-copybench-20261204-v4450-rx-done-pointer-capture-ab-plan.md), [specimen notes](../specimens/s3-psram-probe/README.md), and [journal analysis](S3-SPOOL-FOLLOWUP.md).

**Next implementation:** a minimal radio-off GDMA chain that produces known non-final and final EOF events and captures the same raw registers. Keep the attempt-1,752 timeout as separate evidence, retain the strict-idle reset rejection, and restore baseline after each board run. Re-run `tests/test_s3_psram_v4450_rx_done_pointer_capture.py`, `tests/test_s3_v4450_flash_enrollment.py`, and `tests/test_s3_v4450_pointer_capture_comparison.py` after changing the harness.
