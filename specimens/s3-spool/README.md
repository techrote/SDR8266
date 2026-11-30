# S3 finite PSRAM spool — prepared experiment

**Experiment:** `S3-PSRAM-SPOOL-001`. Compare acquisition with live USB delivery
against finite PSRAM storage followed by export after verified radio-off. The
existing quad-PSRAM IQTEL2 receiver is the qualified baseline. The proposed
`RX IQSSPOOL` command and `RX_IQS_SPOOL_V1` capability are design reservations:
**spool firmware is NOT-BUILT and physical spool capture is NOT-RUN**.

This chat owns the two enrolled S3s only. ESP8266 boards and the RP2040/ESP8285
hybrid belong to the other chat. Port labels are transient; the public
[board manifest](../../evidence/physical/auxiliary/s3-luna-ready-20261130/boards.json)
records deployment state and last-known locators. Physical preflight must also
match the selected board's enrolled private USB identity before opening a port.

## First step — ready to run

From `C:/cyd-diviner/SDR8266-s3-psram`, with the project's Python environment:

```powershell
python specimens/s3-spool/prepare.py --output-dir evidence/offline/s3-spool-preparation-new
```

This performs no hardware access. It checks the pinned plan, baseline image and
source-patch hashes, replays all three retained physical IQS/IQTEL2 records,
and runs those exact frames through a host-only whole-frame spool oracle. The
model checks premature export, atomic overflow, allocation failure and guard
corruption. Unit tests additionally exercise verified-stop and frame-count
limits. The new output directory contains `preparation.json`; existing evidence
is never overwritten.

Optional read-only preflight of the baseline left loaded for Luna:

```powershell
python specimens/s3-spool/prepare.py --output-dir evidence/offline/s3-spool-preflight-new --probe-board S3-B --board-manifest evidence/physical/auxiliary/s3-luna-ready-20261130/boards.json --identity-map C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/luna-ready-20261130/identities.json
```

Use `S3-A` for the other enrolled board. The helper locates its enrolled USB
serial in current enumeration, requires VID/PID `303A:1001`, and can follow a
port relocation. An absent, ambiguous or incorrect endpoint returns BLOCKED
before opening any port. An arbitrary COM number or matching VID/PID alone is
never sufficient. Private identity values are not copied into the receipt.

The only permitted writes are the read-only queries `SAFEINFO?`, `VERSION?`
and `CAPS`. Exact qualified responses must match the public manifest. Attempted
and completed command writes remain recorded if a response fails. DTR and RTS
are held low. There is no flash, reset, RX or TX command path in this tool.
The qualified baseline remains installed and radio-off after this preflight;
this helper does not restore WiDAC or load a candidate.

Preparation PASS means the offline arithmetic/model/replay passed. Hardware
preflight has its own PASS/BLOCKED/FAIL/NOT-RUN status. Neither is a claim that
the candidate is implemented or physically qualified. A requested BLOCKED
preflight exits nonzero while preserving the successful offline preparation.

## Fixed first-candidate budget

| Item | Bytes |
|---|---:|
| 1,200 frames × 1,052 maximum IQS1 bytes | 1,262,400 |
| Two 32-byte guards | 64 |
| Separate telemetry reserve | 14,536 |
| Total planned external allocation | **1,277,000** |
| Remaining from reported 2 MiB capacity | 820,152 |
| Required unallocated reserve | 262,144 |

The first profile is fixed at 4.5 seconds, nominal 125 kcomplex pairs/s,
8 bits per component, decimation128, rate code6 and 40 MHz quad PSRAM.
Nominally it needs 562,500 pairs in 1,099 framed records / 1,155,772 bytes.
The extra capped space accommodates the final frame and finite-run overshoot;
it does not allow an unbounded capture. The actual firmware must establish
free PSRAM, the largest allocatable block, external-only placement, full-buffer
write/read/CRC and guards before radio startup. Reported chip capacity is not
a substitute for that runtime admission.

Each append must either store one complete IQS1 frame or fail without modifying
the prior spool. Byte-capacity, frame-capacity or guard failure makes the
capture invalid; it cannot be exported as a passing capture. Keep DMA/FIR
working buffers and the USB output queue internal. All fixed RF-ring linker
guards stay enforced. IQS payload bytes may be exported only after successful
receiver shutdown and verified radio-off.

Give the new profile a distinct bounded export envelope with exact length,
frame/sample counts and integrity information, while preserving IQS1 frames.
Use separate spool counters; IQTEL2 `accepted_bytes` describes peripheral
acceptance and must not be repurposed as PSRAM bytes stored.

## Luna and one specialist

1. **Luna:** inspect the pinned plan and run preparation; verify both loaded
   baseline identities through the enrolled map. Implement a separately named
   spool profile and its bounded export protocol, build with the original
   layout guards, and perform allocation/guard admission before one physical
   125 kpair/s spool capture. Own all hardware, flashing and final deployment.
2. **Specialist:** independently implement/review the spool export decoder and
   fault fixtures, audit atomic append/counters/teardown, and replay the same
   saved inputs. Own no ports. Return a bounded review before physical admission.
3. **After the first gate passes:** requalify streaming on the same candidate
   image, then run the balanced `stream/spool`, `spool/stream`, `stream/spool`
   comparison frozen in `plan.json`. Report acquisition time, later export
   time, drops/overruns and memory separately. Ambient raw codes are not an
   identical controlled RF stimulus.
4. **Only after this comparison:** consider a separate 2-second/250 kpair/s
   finite profile. A spool result can establish useful burst acquisition; it
   does not prove continuous USB throughput or a calibrated RF sample clock.

The saved timing data motivate the experiment: producer enqueue gaps stay
below 4.246 ms while host CRC-read completion gaps reach 17.6–19.9 ms. The
preparation receipt recomputes each distribution on its own clock; no affine
host/device time alignment or absolute latency is inferred. The counters do
not independently locate USB endpoint versus Windows/Python buffering.

Run `python -m unittest tests.test_s3_spool_preparation -v` for the focused
negative-case and enrollment tests. See [S3-NEXT](../../research/S3-NEXT.md) for
the active handover and deployment state.
