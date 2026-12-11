# Separately gated receive-only resident candidates

**Disposition: experimental / Draft / HOLD. No physical execution is claimed.**

This directory prepares a separate exact-pin ESP-SDR checkout. It does not
replace the ordinary radio-disabled generated/replay firmware applications,
start a receiver, flash a board, or authorize local RF activation. Both new
CMake options default to `OFF`; the inherited receiver also boots with radio
initialization disabled and retains its existing explicit bounded RX commands.

## Why this is a different execution path

The pinned `main/common/ring_capture.c` explicitly disables interrupts for bank
rotation: no FreeRTOS tick, Wi-Fi ISR, or ordinary USB driver runs in that
critical phase. Its auxiliary core uses a bare-metal IRAM service and core 0
pumps the USB Serial/JTAG FIFO directly. The new generated-source FreeRTOS
instrument cannot be claimed to execute concurrently with that capture loop.

Two useful adaptations are implemented here:

| Gate | Execution phase | Actual processing |
| --- | --- | --- |
| `SRI_RX_COOPERATIVE` | During the fixed IQSTEL capture and a bounded tail drain | IQ8 moments, squared-code energy, peak energy and clipping counts, through a two-slot internal queue and 32-pair IRAM service slices |
| `SRI_RX_POSTSTOP` | After the original spool finalizer has verified capture completion, guards and radio teardown | The production spectrum, selected-channel, event or hybrid graph, fed by the strict production IQS reader directly from immutable PSRAM spool bytes |

Cooperative ingress copies at most 512 original complex IQ8 pairs per offered
frame. A full resident queue refuses that frame and counts the exact samples;
it does not alter the original IQS queue, raw bytes, sequence numbers, radio
ring or USB export. Its statistics distinguish source-index gaps, resident
refusal, and upstream raw-drop flag occurrences. The moments are in signed IQ8
code units, with no calibrated RF interpretation.

Core 0 checks the freshly read hardware index before each resident slice. Its
admission estimate starts at 8,000 cycles with a 25% margin and grows to the
largest observed service cost. This is an engineering starting point, **not a
worst-case execution proof**. Local qualification must compare original ring
status, late-switch counters, raw losses, ingress-copy maximum and service
maximum on identical workloads. The candidate preserves raw export specifically
so the additional cost can be measured. It does not establish compact-only live
operation or sustainable live spectral processing.

## Exact dependencies and preparation

| Source | Required commit |
| --- | --- |
| ESP-SDR | `3ab3b65bb62f2d9427ee33c2c3b627427e729294` |
| ESP-DSP | `a53a0756833c045311ea1d79a2badf495cdfde4c` |
| ESP-IDF 5.5.5 compatibility pin | `b774170ff46c393eeb5e495ea37936038d3f4f4f` |

IDF 5.5.5 is the retained campaign's explicit compatibility deviation from the
upstream `25fe69f946311abdaf9ad56591f25fedbc20ac98` pin. The ESP-SDR GPL-3.0-or-later
and ESP-DSP Apache-2.0 source notices remain in their separate upstream checkout;
the preparation tool applies the repository's retained r6 patch without editing
that patch. Integration with the GPL receiver must retain its license terms.

Use a new clean checkout, never an existing modified receiver worktree:

```sh
git clone https://github.com/ESPARGOS/esp-sdr.git /path/to/isolated-sri-rx
git -C /path/to/isolated-sri-rx checkout --detach 3ab3b65bb62f2d9427ee33c2c3b627427e729294
git -C /path/to/isolated-sri-rx submodule update --init --recursive
python specimens/s3-resident-instrument/receiver/prepare_receiver.py \
  --firmware /path/to/isolated-sri-rx --manifest /path/to/sri-rx-preparation.json
python specimens/s3-resident-instrument/receiver/test_metadata.py /path/to/isolated-sri-rx
```

The script rejects a changed source commit or dirty receiver checkout, checks
every insertion exactly once, retains original linker files byte-for-byte and
records hashes of every modified/copied source. It does not weaken the original
20 KiB internal-free and 4 KiB largest-block post-Wi-Fi admission gates. The
cooperative state is allocated before radio startup, so the original gate sees
its cost. Failure to allocate or pass admission must remain a refusal.

Use the existing quad-PSRAM 40 MHz defaults only on the applicable authenticated
2 MiB specimen. The post-stop wrapper additionally refuses other detected PSRAM
sizes. The required build flags, SDK defaults, binary/image receipts and exact
IRAM placement audit are executable in
`.github/workflows/s3-resident-instrument.yml (receiver job)`. The four matrix entries prove
disabled, cooperative, post-stop and combined linkage independently; none runs
the firmware. `receipt.py` also refuses a default-OFF image containing the
active resident symbols or an enabled hot function/direct callee outside IRAM.

## Radio-off result and replay commands

These commands add no new RF activation surface:

* `SRIRESULT?` returns `NOT_RUN` until an eligible bounded capture completes,
  then returns frozen generation/index/accounting, code moments, internal state
  allocation, cycle totals and cycle maxima. It refuses while radio state is on.
* `SPOOL SPECTRUM <capture-id>` replays a READY spool through SPECTRAL-FAST.
* `SPOOL CHANNEL <capture-id>` runs the selected-channel production graph.
* `SPOOL EVENT <capture-id>` runs bounded detection and raw event retention.
* `SPOOL HYBRID <capture-id>` combines compact spectra and event retention.

The spool command's existing USB-only, radio-off and exact capture-ID checks run
before the new command branch. A new read-only view repeats the original READY,
guard, free-PSRAM and whole-spool CRC checks. Analysis leaves the original spool
READY, so further analysis or the original one-shot raw export remains possible.
An already exported/discarded/failed spool remains unavailable.

Each response begins with an ASCII `SRI_REPLAY_BEGIN` line, followed by ordinary
CRC-framed SRI2 records, then `SRI_REPLAY_END` with completion/accounting. A host
collector must decode frame lengths and CRCs and retain both boundary lines; it
must not search inside arbitrary binary payloads for text delimiters. A partial
final record, missing footer or CRC failure is an incomplete transfer. Accepted
bytes mean bytes accepted by the local driver; only the host's independent
receipt establishes delivered data. A single global 15-second deadline bounds
processing/export. Stalled or partial transport terminates with explicit
incompleteness, frees processing allocations and preserves the original spool.

Input records retain original 64-bit sample indices, IQ8 values, frame sequence,
decimation, gain, shift and independent CRC verification. IQS1 has no timestamp:
the graph uses zero/unknown timestamps, and the nominal 125,000 pair/s setting is
bound to this fixed capture configuration. IQS has no epoch field either; the
reader maps contiguous replay segments to epochs and refuses epoch wrap. The
records explicitly say REPLAY; their begin/end provenance identifies the physical
spool. The processing configuration ID and captured acquisition configuration ID
are separate. The latter is CRC32 of the original spool header's fixed source
configuration bytes 60..77, not a claim of cryptographic uniqueness.

The old r6 exporter populated frequency from the mutable current setting. This
candidate snapshots frequency when capture begins and uses that captured value
in the original spool header. `test_metadata.py` compiles the actual prepared
header function and verifies all 88 bytes and CRC against an independent Python
encoder after 85 later frequency changes. No acquired sample is modified.

## Qualification and local acceptance gates

`test_iqs.c` covers partitioning, CRC corruption, truncation, unsupported sample
formats, sequence wrap, index overlap/reordering, source configuration changes,
explicit gaps, backpressure, mapped epoch retries and epoch overflow.
`test_cooperative.c` compares exact integer moments with an independent oracle,
including full-queue refusal, extreme samples, bounded partial service and
lifecycle/index wrap. `test_replay.c` executes all four production graphs through
the actual post-stop adapter with deterministic SDK policy stand-ins: fragmented
transport, host stall, mid-frame interruption, invalid write counts, each
allocation failure and cleanup. Its virtual clock/heap are **policy tests**, not
target performance or measured target allocation peaks.

After owner approval and current device identification, local evaluation should
first run the ordinary radio-disabled kernel/concurrent benchmarks and preserve
the restoration baseline. Then compare the new gated receiver against the exact
r6 raw-export baseline on the same finite authorized capture. Preserve all
adverse observations and original raw/telemetry files. Compare resident-on and
resident-off heap admission, ring timing/loss, raw CRC/index continuity and host
goodput before selecting the cooperative candidate. For post-stop replay,
compare delivered spectra/channels/events with host replay of the byte-identical
spool and run a finite host-stall test. Record input/ELF/config/image identities,
actual board/memory, restoration receipts and the original source clock/rate
assumptions. No historical COM port assignment is assumed.

Unqualified areas remain active-capture worst-case copy/slice latency, real
SRAM/PSRAM contention, sustained live spectral/channel processing, physical USB
delivery, calibrated RF amplitude/frequency and target execution generally.
