# Archived acquisition evidence and execution boundaries

**Evidence class: independent reanalysis of retained physical data. No new target execution or hardware operation.**

## Exact retained population

The audit reads the original Git objects at `c3bc9bcd3965abac5e473c1eeee44645ece54b03` under `evidence/physical/auxiliary/s3-txq-sweep-20261130/`. It independently decodes all retained IQS sample frames and IQTEL2 queue records, decompresses the original host read traces, checks their stored identities, and reconciles frame/sample counts. Its source script is `labs/audit_physical.py`; the retained JSON includes each source path, Git blob, byte length and SHA-256.

Across twenty finite runs it validated **21,971 IQS frames containing 11,247,915 complex samples**. Every retained IQS frame passed the independent CRC check. The audit matched the exact delivered frame indices against device records marked as enqueued; it did not infer uninterrupted acquisition from host byte throughput alone.

| Cohort | Finite runs | Zero-drop runs | Independently recomputed host read-span median |
| --- | ---: | ---: | ---: |
| 16 KiB internal transmit queue | 10 | 4 | 252,354.34 B/s |
| 32 KiB hybrid internal/PSRAM queue | 10 | 10 | 252,359.41 B/s |

The host read-span metric runs from the read containing the first IQS prefix through the read containing the final IQS CRC. It is deliberately distinguished from the retained broader capture-window metric, whose medians were 252,256.85 and 252,248.31 B/s respectively. Both metrics and exact source hashes remain available. These nearly overlapping rates support improved burst tolerance; they do not show increased sustained USB capacity.

**Seven of ten** hybrid queue high-water marks exceeded 16,384 bytes. Eight exceeded the different threshold of 16,000 decimal bytes. This independently reproduces the correction in [the retained PR21 source](https://github.com/techrote/SDR8266/tree/091a2c5d335e352c4fa32676c0b267786b6e235e). The 16,170-byte run is below 16 KiB.

The audit also fits queue occupancy over the explicitly declared 3.0–4.4 s interval. Median fitted slopes are approximately 3,026.78 B/s for the internal cohort and 3,526.45 B/s for the hybrid cohort. These are finite-window regressions, not a new sustained acquisition claim or a replacement for the predecessor's differently defined late-window estimate.

## Admission refusal retained

The all-internal 32 KiB candidate reported only **16,572 bytes free after Wi-Fi startup**, below the original 20,480-byte admission requirement. Its retained refusal record states that no capture data was written and safe idle was verified. The audit preserves this adverse result. No guard was relaxed to admit that candidate.

All observations concern one retained S3-B specimen and finite captures. They establish neither population reliability nor a current device identity. Historical port names in evidence are never used as an instruction to open a present device.

## Receiver integration constraint

The exact pinned upstream receiver at [ESP-SDR `3ab3b65`](https://github.com/ESPARGOS/esp-sdr/tree/3ab3b65bb62f2d9427ee33c2c3b627427e729294) performs capture with interrupts disabled and a bare-metal core-1 service loop. This is incompatible with claiming that the new ordinary FreeRTOS acquisition/processing/export tasks run concurrently inside that receiver's active capture interval.

Two separately compiled, default-off candidates therefore retain the original ring/linker and post-radio admission gates:

- **Cooperative active-capture moments:** internal bounded sample ownership, fixed 32-pair service slices, exact integer I/Q moments and explicit refusal counters. The existing raw export remains enabled. Real callback deadlines and interference still require local timing qualification.
- **Post-stop PSRAM replay:** after a valid finite spool has stopped and radio-off state is established, feed its original IQS frames through the production spectral/channel/event/hybrid graph. Original indices and acquisition identity remain recorded; derived outputs are labelled replay. This extends useful analysis of an existing finite capture and does not claim simultaneous live resident FFT processing.

The new candidate also snapshots capture frequency at capture start, so a later configuration change cannot relabel an older spool. The retained predecessor patch remains unmodified. A native test compiles the actual prepared header function and compares all 88 bytes and CRC against an independent encoder after changing the current frequency.

## Verification and reproduction

[Comparative laboratory CI 48699412813](https://github.com/techrote/SDR8266/actions/runs/48699412813) passed the independent archived-source audit, GCC and Clang sanitizer export models, and a Windows export-model executable at `e37f73e794d763ba2e29e58803d4f52117adad97`. [Receiver build CI 48696687681](https://github.com/techrote/SDR8266/actions/runs/48696687681) built all four gate combinations—baseline, cooperative, post-stop, combined—at `e2bf9abee2c43254f06bbb1a17fd5971701b5837`. Compilation is not physical execution.

Run `python specimens/s3-resident-instrument/labs/audit_physical.py --output <directory> --plot` from a checkout with the retained source objects available. The JSON is the exact detailed audit; the SVG shows original queue occupancy curves. The companion transport report states its separate logical-time model assumptions.
