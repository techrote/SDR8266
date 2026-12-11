# Authenticated quad-PSRAM, telemetry and finite spool foundation

**Classification: archived physical-data reanalysis. No new physical operation or target execution.**

The source-bound audit independently reconciles ten original IQS files, four complete spool envelopes, six device telemetry populations, their host read traces, the retained PSRAM probe and memory-kernel arithmetic, and two restoration receipts. It checks **10,988 original IQS frames / 5,625,130 complex samples** separately from the later twenty-run transmit-queue campaign.

All source objects come from [`c3bc9bcd3965abac5e473c1eeee44645ece54b03`](https://github.com/techrote/SDR8266/commit/c3bc9bcd3965abac5e473c1eeee44645ece54b03). The reproducible implementation is `labs/audit_foundation.py`; `foundation-audit.json` records each original path, Git blob, byte count and SHA-256, plus the audit and independent parser hashes. Historical port names are retained only within source paths and original receipts; they are not current device assignments.

## Applicable memory specimen

The retained radio-disabled probe reports **2,097,152 physical bytes of quad PSRAM at 40 MHz** on the applicable S3-B specimen, with the expected initialization and capability-allocation fields. Nine retained pattern checks cover three passes each at 14,536 bytes, 65,536 bytes and 1,048,576 bytes. All reported external-memory checks have zero zero-fill/pattern errors. Each allocation's recorded free-memory count returns to its prior value after release, and an injected allocation refusal is explicitly retained.

This audit authenticates and reconciles those reported physical results. It does not recreate the hardware memory contents or establish that other ESP32-S3 boards contain PSRAM. Ordinary internal-only profiles remain independently selectable; external-memory task profiles still require the exact applicable 2-MiB runtime admission contract.

The two retained finite CPU-memory benchmark runs each report 31 repetitions per kernel. Independent recomputation confirms their timing arithmetic from the recorded cycle counts and configured 240-MHz CPU setting:

| Retained kernel | Median cycles | Derived microseconds at configured CPU |
|---|---:|---:|
| 1,200 internal 12-byte record writes, warm | 26,408 | 110.03 |
| 1,200 PSRAM 12-byte record writes, warm | 26,408 | 110.03 |
| 1,200 PSRAM 12-byte record writes, cache evicted | 233,944 | 974.77 |
| 65,536-byte internal store loop | 180,233 | 750.97 |
| 65,536-byte PSRAM store loop | 1,539,469 | 6,414.45 |

The difference between warm and evicted PSRAM observations is a concrete reason to retain hot processing state internally. These are cache-backed CPU-store kernels from the earlier specimen campaign, not current concurrent graph costs, DMA bandwidth, USB throughput, or calibrated CPU-clock measurements.

## Three bounded telemetry captures

Independent IQS parsing validates every frame CRC, sequence and sample index. Independent IQTEL2 decoding checks accepted frame identities against the actual IQS files, including device counts, queue high-water marks, accepted byte totals and zero remaining bytes. Original compressed host read traces are SHA-checked before decompression and independently reconciled with the IQS byte count.

| Run | Complex samples | Device capture microseconds | Original capture-window payload B/s | Queue high-water bytes |
|---|---:|---:|---:|---:|
| quad-iqtel2-run1 | 562,600 | 4,500,811 | 248,782.43 | 1,328 |
| quad-iqtel2-run2 | 562,602 | 4,500,826 | 248,793.24 | 1,264 |
| quad-iqtel2-run3 | 562,611 | 4,500,896 | 248,833.69 | 1,292 |

The aggregate is **1,687,813 complex samples in 3,297 frames**, with no observed CRC, sequence or sample-index gaps in these three retained finite captures. The median original capture-window payload delivery is **248,793.24 B/s**, supporting the approximately 249-kB/s predecessor description. The native USB host line setting is not treated as a UART payload-rate measurement.

The audit also computes an explicitly different first-prefix-to-final-CRC host read-span metric and retains it separately. No timing-span substitution silently changes the original throughput claim. Three finite observations on one specimen do not establish population reliability or indefinite uninterrupted delivery.

## Finite PSRAM spool

Each preserved spool file contains an 88-byte SPH1 header, original concatenated IQS frames and a 52-byte SPF1 footer. The audit independently verifies header/footer CRCs, capture IDs, count fields, status/guard bits, acquisition configuration, stream CRC, finite duration, and exact body identity against the separately archived IQS file. Recorded SAFEINFO and READY lines retain the radio-off and zero-overflow/drop distinctions.

| Original run | Complex samples | Device capture microseconds | Deferred export host seconds | Complete envelope B/s |
|---|---:|---:|---:|---:|
| first-S3-B | 562,616 | 4,500,940 | 4.609 | 250,844.87 |
| comparison-02-spool | 562,614 | 4,500,923 | 4.594 | 251,663.04 |
| comparison-03-spool | 562,618 | 4,500,951 | 4.594 | 251,664.78 |
| comparison-06-spool | 562,618 | 4,500,950 | 4.594 | 251,664.78 |

The first retained spool independently reproduces **562,616 complex samples over 4,500,940 device microseconds**, with no recorded sample gaps, drops or overflows. All four audited spool files preserve contiguous original input and exact capture identities. Their subsequent transfer rates describe export after capture and radio shutdown; they do not establish sustained simultaneous acquisition and export.

CRC values are transfer-integrity checks, not unique data identities. In particular, two differently hashed captures with the same frame layout can have the same whole-IQS CRC because the individual frames already include CRC trailers. Full SHA-256 and Git blob identities remain the authoritative identities in this audit. The original recorded frequency fields are retained as recorded; the new receiver candidate's capture-time frequency snapshot correction is a separate implementation change.

## Paired pilot and adverse observation

The three paired streaming runs remain distinct from the later twenty-run queue sweep. Independent device and IQS parsing confirms **two zero-drop runs out of three** and **two dropped frames in the remaining run**, with 1,024 absent complex samples preserved as two index gaps. The failed run reached the original 16,384-byte queue limit. The three paired spools had zero drops.

The original comparative disposition remains **INCONCLUSIVE**. Ambient RF was not an identical controlled source between modes, and three repetitions per mode do not establish a statistically reliable improvement. These records demonstrate working finite deferred spooling and a particular live-queue failure mode without turning them into a general receiver-reliability result.

## Restoration and reproduction

Both original post-spool restoration receipts identify baseline image SHA-256 `e8af2a277e2a02588d61f408b1f7c1a8fbcf6913c144a2ecdec36173888c46ea`, the same retained image identity used for the three bounded telemetry captures. They report verified app writes and safe radio-off state, with no bootloader, partition, NVS or OTP writes. The current hardware state is not inferred from these historical records. The mission did not invoke their flash procedures.

Run from a checkout containing the authenticated historical Git objects:

```sh
python specimens/s3-resident-instrument/labs/audit_foundation.py \
  --output build/archived-foundation-audit
```

The audit requires normal Python assertion checking because its shared independent IQS/IQTEL2 parser uses assertions as qualification gates. It fails on changed identities, CRCs, counts, configuration fields, mismatched envelope bodies or contradictory retained safety/restoration fields. Existing source evidence is never rewritten.
