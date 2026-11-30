# Luna entry point — finite PSRAM I/Q spool

## Scope and first action

Continue only the S3 work in `C:/cyd-diviner/SDR8266-s3-psram`, branch
`campaign/s3-spool-preparation`. The three ESP8266 boards and RP2040/ESP8285
belong to the other chat. Do not execute the older cross-family source pilot
or borrow its ESP8266 source. This experiment requires no RF transmitter.

The completed quad-PSRAM implementation is in Draft/HOLD PR #19 and the
[completed investigation](s3-psram-continuation-20261130.md). Its matched-image
capture/transport evidence is the starting point, not a task to repeat from
scratch. The new work has not implemented a spool command yet.

Read the [spool specimen](../specimens/s3-spool/README.md) and run its prepared
admission tool first. It replays archived captures, checks the proposed budget
and exercises host-only whole-frame spool fault cases. Its optional hardware
preflight is read-only. Physical spool capture remains NOT-RUN until the new
firmware/protocol gates below pass.

The exact first command, from this worktree, is:

```powershell
C:/Users/_/.codex/idf-tools-v5.5.5/python_env/idf5.5_py3.12_env/Scripts/python.exe specimens/s3-spool/prepare.py --output-dir evidence/offline/luna-spool-start-new --probe-board S3-B --board-manifest evidence/physical/auxiliary/s3-luna-ready-20261130/boards.json --identity-map C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/luna-ready-20261130/identities.json
```

Choose a new output directory on each invocation. This command performs no
flashing, reset or RF acquisition; the preflight sends only `SAFEINFO?`,
`VERSION?` and `CAPS`. Use `--probe-board S3-A` to check the other board.

The owner asked for the S3s to be freshly flashed for this handover. Current
per-board identities, ports, installed image and radio-off checks are recorded
in [boards.json](../evidence/physical/auxiliary/s3-luna-ready-20261130/boards.json).
Use the private identity map named in the specimen instructions to match USB
identity when ports change. Do not treat a new COM number or identical board
model as ownership evidence. Leave unallocated endpoints alone.

### Boards left ready for Luna

| Logical identity | Last verified port | Installed app | Final status |
|---|---|---|---|
| S3-A | COM16 | qualified quad-PSRAM IQTEL2 | write/identity/capabilities verified; radio and Wi-Fi uninitialized, RX disabled |
| S3-B | COM27 | qualified quad-PSRAM IQTEL2 | write/identity/capabilities verified; radio and Wi-Fi uninitialized, RX disabled |

Both app-only writes used offset `0x10000`, DIO/4 MiB/80 MHz and pinned esptool
4.12.0 from the ESP-IDF environment. The image is 671,296 bytes, SHA-256
`E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA`.
Bootloader, partition and NVS regions were not written. No capture or TX was
requested during this preparation. ROM chip identity and independent private
USB identities were established before these writes; enrollment values and
raw logs are kept outside Git.

The initial COM16 hard-reset startup did not answer its status query despite
a verified write. A watchdog reset recovered it, followed by a pinned-tool
reflash and verified application status. The final successful manifest and the
separate [first-attempt receipt](../evidence/physical/auxiliary/s3-luna-ready-20261130/first-attempt.json)
preserve both outcomes. Watchdog reset may disconnect native USB and cause a
frontend serial-close error; re-enumerate by enrolled identity and require the
application replies before calling recovery successful. Avoid the shared host
virtual environment for flashing: it was found to have esptool 4.14.0 after
the previous round. The pinned IDF environment retains 4.12.0.

The offline preparation and enrolled read-only preflight have already passed
on both boards. Receipts: [offline](../evidence/offline/s3-spool-preparation-20261130/preparation.json),
[S3-A](../evidence/physical/auxiliary/s3-luna-ready-20261130/preflight-S3-A/preparation.json)
and [S3-B](../evidence/physical/auxiliary/s3-luna-ready-20261130/preflight-S3-B/preparation.json).
They are preparation/startup checks, not new receive qualification for S3-A or
a physical spool test. The new spool firmware remains NOT-BUILT.

## Chosen experiment

**Can the S3 complete and retain a bounded finite I/Q capture in quad PSRAM,
then deliver it after the radio is off, independently of live USB service?**

Keep the first profile fixed: 4.5 seconds, nominal 125,000 complex pairs/s,
8 bits per component, decimation 128 from the rate-code-6 receiver, no known
RF stimulus and no signal decoding. Retain IQS1 frame headers/payload/CRC.
Cap the spool at 1,200 complete frames and 1,262,400 bytes. Add 32-byte guards
on each side and reserve 14,536 bytes for separate spool telemetry. The total
planned external allocation is 1,277,000 bytes, leaving 820,152 of the reported
2,097,152 bytes before other allocations. Require at least 256 KiB unallocated
PSRAM after admission. This arithmetic is not a substitute for actual free,
largest-block, full-size allocation and write/read/CRC checks before RX.

The proposed fixed command/capability names are `RX IQSSPOOL` /
`RX_IQS_SPOOL_V1`. They are reserved design names and are deliberately absent
from the installed qualified baseline. Do not send them to the current image
as if a spool implementation already existed.

The first physical primary outcome is complete finite acquisition, intact
whole-frame storage and safe deferred export. A later comparison can measure
whether removing live USB service changes acquisition failures, occupancy or
effective finite capture behavior. It cannot establish continuous USB sample
rate or calibrated RF bandwidth/sensitivity.

## Why this experiment

Saved IQTEL2 data already separates indexed sample continuity from bursty
host delivery. In the three 1,099-frame runs, device enqueue gaps max out at
4.243–4.246 ms while host CRC-read completion gaps reach 17.610–19.913 ms.
Device queue high-water is only 1,264–1,328/16,384 bytes. The preparatory tool
recomputes these descriptive intervals from the hash-checked artifacts.
No host/device clock alignment is used. The data does not identify which of
FIFO/USB/Windows/Python buffering causes the host batching.

A reader A/B would mainly test host call overhead at the current fixed offered
rate. A finite spool instead gives a useful new capture mode and isolates
acquisition/DSP work from concurrent USB payload service. Keep any subsequent
host-reader optimization conditional on its own measurements.

## Roadmap and ownership

| Step | Luna, primary owner | One specialist subagent | Exit gate |
|---|---|---|---|
| 0: prepared admission | Read board manifest; run offline/model preparation and identity-guarded read-only preflight | Independently audit budget, archived timing and fault semantics | Correct baseline/hash/identity, offline PASS, current board radio off; new capture explicitly NOT-RUN |
| 1: candidate implementation | Separate bounded spool profile and reproducible build on the pinned S3 source; hardware remains owned by Luna | Freeze a small separate spool envelope/parser, independent frame/CRC oracle and deterministic fault fixtures | Target build and unchanged SRAM guards; native allocation/overflow/stop/export/reset cases; protocol identity and image hash recorded |
| 2: first physical gate | Allocate and test the complete PSRAM block before RX; execute one 125 kpair/s spool capture, export while radio off, restore/verify a known image | Independently replay exported data and reconcile all counters; no serial access | Count/CRC/index/guards pass; no overflow/overwrite; stop and deferred export verified |
| 3: matched comparison | Same candidate image offers both live and spool modes; run six captures in AB / BA / AB order, rechecking safe state between captures | Analyze acquisition, export and host timings separately against frozen criteria | Preserve every pair; report PASS/FAIL/INCONCLUSIVE independently of framing; no threshold changes after observing results |
| 4: higher-rate finite burst | Only after step 2–3 pass, define a separate bounded 2 s / 250 kpair/s / 8-bit profile | Assess DSP load, frame budget and dropped/gapped fixtures independently | New budget/build/admission gate; result remains finite acquisition, regardless of successful later export |

Use one specialist by default. It owns offline parser/tests/analysis files,
not hardware, flashing or the firmware patch. Explicitly assign file ownership
and exchange an envelope specification before either side writes against it.
Do not keep a documentation agent running. Record one completed batch before
starting another; preserve failed approaches and exact receipts.

### Firmware requirements for step 1

- Keep IQS/FIR/DMA buffers and the live USB queue in internal SRAM. The queue
  stays dynamically allocated as in the qualified image. PSRAM is CPU-only.
- Check actual free and largest PSRAM blocks; allocate/test the full guarded
  spool before enabling the radio. No internal fallback, partial allocation,
  static RF-ring relocation or weakened linker guard.
- Append a whole IQS1 frame atomically. Stop with an explicit failure on byte
  or frame-capacity exhaustion. Do not overwrite or silently omit frames.
- Bypass USB IQS payload output during spool acquisition. Retain host-stop
  polling and the fixed acquisition deadline. A control acknowledgment may be
  sent before acquisition; it is not payload delivery.
- Require successful receiver teardown and an explicit verified-off state
  before readiness/export. No automatic RX/TX at startup.
- Give the spool a distinct versioned envelope with frame/sample/byte counts,
  capture status, overflow/drop counters, guard result, elapsed capture time,
  whole-spool CRC and a capture identifier. Do not reinterpret IQTEL2's USB
  accepted-byte counters as bytes copied to PSRAM.
- An explicit export command may deliver the retained IQS1 frames only after
  radio-off readiness. Bound export time (proposed 15 seconds), support discard,
  and mark incomplete exports invalid. Reset invalidates retained capture state.
  The subagent should freeze the exact envelope and command grammar before the
  firmware implementation is built; current names are design reservations.
- The same candidate must support a requalified live mode for step 3. Reserve
  the same PSRAM allocation in both modes so changing free heap is not an
  unintended comparison variable. Historical baseline captures are controls,
  not matched observations from the new candidate.
- If a gate fails, preserve data, stop/verify radio state, investigate that
  failure, and restore a known image. Do not progress to the balanced matrix
  or higher-rate profile on a failed first gate.

### Suggested specialist task

Read the frozen plan and implemented firmware interfaces. With no hardware
access, implement the independent versioned spool-envelope decoder and fault
fixtures for partial frames, bad CRC, gaps, overflow, truncated export, wrong
capture ID and missing verified-off readiness. Verify raw IQS1 output against
the existing retained frame oracle. Review which metrics support finite
acquisition conclusions and which remain unmeasured. Own only the agreed host
parser/test/analysis files; send actionable findings to Luna, then finish.

## State discipline

Update this entry point when the active step changes. Keep exact sources,
configuration, artifacts and measured results in linked specimen receipts.
The current preparatory host model is not a compiled embedded spool, a PSRAM
stress measurement, a controller-interlock qualification or an RF experiment.
Leave both the implementation PR and this preparation Draft/HOLD for owner
review. Do not merge automatically or edit adjacent repositories.
