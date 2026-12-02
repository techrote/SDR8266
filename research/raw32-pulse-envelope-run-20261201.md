# RAW32 pulse-envelope physical attempt — 2026-12-01

## Disposition

The frozen schema-v3 24-bank plan at
[`run-20261201T2109Z/preregistration.json`](../evidence/physical/raw32-pulse-envelope-20261201/run-20261201T2109Z/preregistration.json)
remains immutable with `result: NOT-RUN`. Its separate one-shot execution at
21:10:41–21:16:22 UTC ended **STOPPED_FIRST_FAILURE** after bank 1. No retry or
replacement occurred.

The first scheduled cell was Board C / source-off. The source control receipt
records `start_command_sent: false`, `arm_command_sent: false`, and radio-off
readback. No `TX START` or controlled RF stimulus occurred. The bank capture
completed with 32 rows × 64 words, 2,048 changed words, firmware end gates,
row status/count, metadata CRC, payload CRC and schedule-lateness gates all
passing. The maximum CPU-local row-start lateness was 39 µs; this is not an RF
sample-clock or radiated-edge measurement.

The registered timing gate then failed because empirical device-to-host clock
uncertainty exceeded the frozen limits. Six SYNC exchanges were recorded for
each device. `DeviceClockMap` reports:

| Clock | Max half non-device RTT | Max fit residual | Map uncertainty | Limit |
| --- | ---: | ---: | ---: | ---: |
| Board B source | 1,603,800 ns | 126,127 ns | 1,729,928 ns | 1,250,000 ns |
| Board C receiver | 1,779,150 ns | 231,154 ns | 2,010,305 ns | 1,250,000 ns |
| Combined | — | — | 3,740,233 ns | 2,500,000 ns |

The envelope is `ceil(max(half non-device RTT) + max absolute fit residual)`.
The max half RTT alone exceeds the 1.25 ms single-device limit on both clocks;
the residuals are much smaller. This points to host/device path latency as the
dominant measured component. The receipt cannot separate UART wire time,
USB/driver delay, host scheduling, or path asymmetry, so the next diagnostic
must compare baud profiles rather than assume UART wire time is the cause.

## Raw evidence and independent verification

The capture files are preserved in
[`execution/`](../evidence/physical/raw32-pulse-envelope-20261201/run-20261201T2109Z/execution/).
The separate
[independent verification receipt](../evidence/physical/raw32-pulse-envelope-20261201/run-20261201T2109Z/execution/independent-verification.json)
recomputed file lengths, SHA-256 and CRC-32 using the Python standard library:

| File | Bytes | SHA-256 | CRC-32 |
| --- | ---: | --- | --- |
| `bank-01.raw32` | 8,192 | `96B443D352B3E5E0D3D8E5C03EE28C177EAE996A93602354330579606E6C7A7C` | `7872E624` |
| `bank-01.metadata.bin` | 640 | `3F33C35E656A7C3525B5F0813714256B70C3DDC16C048959C9C8A323D5CD8689` | `9587B9B9` |

Both hashes and CRCs match the capture sidecar. The bank's acquisition
integrity is **PASS**; its timing alignment is **FAIL**. The full 24-bank
source-association analysis is **NOT-RUN**, and sample-clock/RF calibration is
**NOT-ESTABLISHED**.

The machine run receipt is
[`run.json`](../evidence/physical/raw32-pulse-envelope-20261201/run-20261201T2109Z/execution/run.json)
(SHA-256 `A7F4E9EAD5E44DC73AA581D157D2F92E975A09B857FFF321B1A6F21DA7829C2C`).
The frozen plan hash is
`BF37194F038B5D93C4F57BCC6EC0781762E1005F16D2A66B4B26C8B7C02A34CF`.

## Restoration and device closeout

Restoration returned exact application images and verified each readback:

| Board | Restored application | Bytes | Image SHA-256 | Final radio state |
| --- | --- | ---: | --- | --- |
| A | RAWBURST 0.1.3 | 284,304 | `9C34A60DD57009AAA8C948D1094D5523EC91188379C26B9F72530B59F8816FDE` | off |
| B | TX 0.1.18 | 289,728 | `B09CF8EA83371D79746EE87E174FBE67F44F33D3C161A09EBB7F877424F93A2C` | off |
| C | RAWBURST 0.1.5 | 284,288 | `85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF` | off |

Run and restoration summaries report `all_restored: true`,
`all_restored_radios_off: true`, `all_target_radios_off: true`, and final
Board A/B/C safe-off **PASS**. Board B's final TX 0.1.18 readback also reports
gate off, TX clock disabled, PBUS teardown and radio-off checks passed.

The linked
[21:06:57 status-only preflight](../evidence/physical/raw32-pulse-envelope-preflight-20261201T2106Z/collection.json)
matched saved fingerprints to A/COM21, B/COM24 and C/COM12. It enumerated
COM12/COM21/COM24/COM28; COM28 was unmatched and unopened. No S3 or Pico device
was opened or operated.

A later status-only check at 21:33:45 UTC again matched the saved fingerprints
to A/COM21 RAWBURST 0.1.3, B/COM24 TX 0.1.18 stopped/off, and C/COM12 RAWBURST
0.1.5 centered/off. All three safe-off receipts passed; the check performed no
capture or RF stimulus. Its [collection](../evidence/physical/raw32-pulse-envelope-preflight-20261201T2133Z/collection.json)
is retained as the latest current-state receipt. COM28 remained unmatched and
unopened; no S3 or Pico device was operated.

## Offline bank-wide q cross-check — 2026-12-01 22:12 UTC

The retained source-off `BANK32-0.1.1` payload was reanalyzed with the fixed
TX021 full-bank metric after an independent audit found an earlier summary
value was wrong. The correct whole-bank value is **q = 0.01070014355197763**,
at or below the unchanged 0.16 threshold. The analyzer executes
`tx021_reference.analyze_raw32_bytes` on the same exact payload and records
reference agreement **PASS**. The derived
[machine receipt](../evidence/derived/raw32-pulse-envelope-bank-q-recheck-20261201.json)
is SHA-256 `9B114A62AF2BB5E2DA4D012F0DDA99DCE71E8D5E9B0DD377D5F7321122F2F728`.
Its input payload SHA-256 is
`96B443D352B3E5E0D3D8E5C03EE28C177EAE996A93602354330579606E6C7A7C`,
CRC-32 `7872E624`.

This one post-hoc source-off bank is a descriptive baseline only; it is neither
a replicated control nor source-association evidence. Its 32 64-word q values
are descriptive and are not compared against 0.16.

## Follow-up timing diagnostic — first execution stopped, restored — updated 2026-12-01 23:43 UTC

The dedicated ESP8266 serial-only SYNC diagnostic and host tooling are now
implemented; the firmware has no Wi-Fi, PHY, capture, or transmitter APIs.
Matched compile-time 115200 and 460800 baud targets are built from one source.
`SYNC\n` remains identical across trials; an untimed `LEN 9|41|73` command
selects the exact reply length. The first nine reply bytes are the device
marker and two little-endian `micros()` timestamps; additional bytes are
deterministic padding. This keeps command airtime fixed and varies response
airtime only.

Test all six baud/length cells on Boards A/B/C in three randomized blocks,
collecting six exchanges for each board/cell/block (18 per board/cell). Fit
the existing `DeviceClockMap` separately within each board/cell. For each
board/baud/block, compute the slope of median non-device RTT against reply
length. The 8N1 prediction is 10/baud seconds per additional byte: 86.8056 µs
per byte at 115200 and 21.7014 µs per byte at 460800, corresponding to +2.778
ms and +0.694 ms respectively for each 32-byte increase. Preregister a fixed
±20% slope tolerance and require monotonic median RTT for the three reply
lengths in every block. Failure of that gate is **INCONCLUSIVE** for the
serialization contribution; do not tune the tolerance after observing data.

For this diagnostic image only, each 9-byte/460800 per-device map is checked
against ≤1.25 ms, with B+A and B+C combined uncertainty each ≤2.5 ms. A passing
map is not transferable to a later source/RX firmware session because image
restoration resets the device timebase; any later timing screen must map clocks
in its own instrumented session. The diagnostic uses no capture, RF stimulus,
ARM, or TX command. Its aggregate timing still includes USB/driver delay, host
scheduling, and path asymmetry; the response-length slope tests whether
incremental delay matches nominal UART serialization. Installation temporarily
replaces all three app images, followed by exact A/B/C app restoration and a
fresh all-board radio-off postflight.

This is motivated by, but not proven by, the prior COM12 source-off payload
comparison: median end-to-end delivery was approximately 71.929 kbit/s at
115200 and 175.797 kbit/s at 460800 (2.444×). That measurement includes the
finite host/capture path and does not calibrate RF sample rate or clock-map
uncertainty. Commit `5fc9cd3` canonicalizes UTF-8 text hashes to LF after the
hosted Windows run for `4f13699` exposed CRLF-sensitive receipt hashing. The
corrected head passed **1,104 local tests in 113.093 s**, 19/19 focused
preregistration/analysis/runner tests, and all 12 push/PR hosted jobs. Both
target images remain bound to their validated build receipts.

The immutable 54-cell plan
[`run-20261201T2312Z/preregistration.json`](../evidence/physical/uart-sync-diagnostic-20261201/run-20261201T2312Z/preregistration.json)
has SHA-256 `29DDC9586EA49D6336C316EDDBDF3AB4A42A094BE579E00A0D7FDE44E97439C1`
and seed `1108897813`. Its separate physical execution began at 23:27:48 UTC and
stopped at the first handshake on Board A / 115200 before any schedule cell.
The target image flashed and read back at the planned SHA-256, but the host
timed out waiting for `INFO` while skipping garbled non-ASCII serial output.
The exact run receipt records zero cells, no capture, no target TX command and
no RF stimulus. Its independent analysis is `INCOMPLETE`; acquisition
integrity is `INCONCLUSIVE`; serialization and diagnostic clock-map gates are
`NOT-RUN`.

The [installation receipt](../evidence/physical/uart-sync-diagnostic-20261201/run-20261201T2312Z/installation.json),
[run receipt](../evidence/physical/uart-sync-diagnostic-20261201/run-20261201T2312Z/run.json),
[offline analysis](../evidence/physical/uart-sync-diagnostic-20261201/run-20261201T2312Z/analysis.json),
[restoration](../evidence/physical/uart-sync-diagnostic-20261201/run-20261201T2312Z/restoration.json),
and [postflight](../evidence/physical/uart-sync-diagnostic-20261201/run-20261201T2312Z/postflight/collection.json)
are retained under the same evidence directory. Restoration passed at
23:29:44 UTC: Board A's exact RAWBURST 0.1.3 image was reflashed and read back
at `9C34A60DD57009AAA8C948D1094D5523EC91188379C26B9F72530B59F8816FDE`; B/C
were never flashed and their exact original images were read back at
`B09CF8EA83371D79746EE87E174FBE67F44F33D3C161A09EBB7F877424F93A2C` and
`85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF`. All
three final original-profile radio-off checks and fresh postflight passed.

The board identities and target image/build receipt agree with the frozen
preflight and artifact records. Source and PlatformIO settings use 115200 baud
for Board A's target image. The observed skipped text is garbled at the
application baud and is consistent with ESP8266 ROM boot output, but raw bytes
were not retained, so a port-open reset is a hypothesis rather than a finding.
The concrete host defect is that `_query_info`'s three-attempt loop does not
catch the `TimeoutError` raised by its first `_read_line`; therefore a missed
first probe stops before retry. A read-only audit found the existing
`serialbench._read_info` already handles CH340 startup delay with bounded
retries, though the SYNC command protocol needs its own regression. The
host-only retry repair is implemented: `_query_info` now records timeout and
protocol outcomes, retries at most three times with a fixed 100 ms backoff,
and fails after the attempt bound. Fake-serial regressions cover boot noise
and a lost first command followed by success, plus permanent timeout; the
focused runner suite passes 6/6; the post-fix full suite passes **1,106 tests
in 122.430 s**, and compileall and diff checks pass. This fix does not prove
the reset hypothesis.
Do not mutate or rerun this plan. A separate successor plan is now frozen
and executed at
[`uart-sync-diagnostic/run-20261201T2350Z/preregistration.json`](../evidence/physical/uart-sync-diagnostic-20261201/run-20261201T2350Z/preregistration.json),
SHA-256 `2BB5863005249601295E0F8EA1B4E44A35031A792088B10B7991F9A2F1A05C61`,
seed `3820491170`, bound to implementation head `54ac900`. Plan/preflight
evidence commit `9555d8f` passed all six exact-head push/PR workflows. Its
23:49:55 UTC status-only preflight matched A/COM21, B/COM24, and C/COM12 to
their expected profiles and verified each radio-off; COM28 was unmatched and
unopened. The preflight was 22.7 seconds old at freeze and 15m38s old when the
run began at 00:05:32 UTC, within the 30-minute limit.

The distinct run completed 54/54 cells / 324/324 `SYNC` exchanges. Acquisition
integrity, all 18 monotonic/±20% 8N1 serialization checks, the diagnostic
clock-map gate, and restoration passed. Replaying the independent analyzer
returned the same analysis object as the saved receipt. Median observed slopes
for A/B/C were 84,988 / 86,776 / 87,070 ns/byte at 115200 baud (expected
86,806) and 22,652 / 21,361 / 21,476 ns/byte at 460800 (expected 21,701).
Clock-map uncertainties were A 1.187 ms, B 0.973 ms, C 0.964 ms; combined B+A
was 2.160 ms and B+C was 1.936 ms. Those qualify only diagnostic-image CPU
clock mapping and host-visible serial transport; no RF/sample-clock
calibration follows.

Receipts: [run](../evidence/physical/uart-sync-diagnostic-20261201/run-20261201T2350Z/run.json),
[analysis](../evidence/physical/uart-sync-diagnostic-20261201/run-20261201T2350Z/analysis.json),
[restoration](../evidence/physical/uart-sync-diagnostic-20261201/run-20261201T2350Z/restoration.json),
and [postflight](../evidence/physical/uart-sync-diagnostic-20261201/run-20261201T2350Z/postflight/collection.json).
Every cell passed; no TX command, capture, or RF stimulus occurred. All three
original app images were read back at the frozen hashes, and postflight
confirmed the original centered/stopped profiles and radio-off state. No Pico
or S3 endpoint was used; the Pico cable remains free.

Source SHA-256 is
`5653BA027F60E86AE0FC4F4D525CD2647B4FFAC4866D8E4F799A78F3FF3CBA9D`. The
115200 image SHA-256 is
`21BF6FAADB272CD6838D01573F0E48990F4715ACA6FA3822FCF43F9447D3632E`; the
460800 image SHA-256 is
`C42DA8A58CC492191B918E6533B665C59C14C18F170958978F56DCD43FF1755C`. The
freeze and analyzer bind the exact image/build receipts, implementation source
closure, frozen 54-cell schedule, plan hash, and A/B/C USB fingerprints. An
untouched board lacking an exact original-app readback is restored to the
pinned image before any original-firmware safe-off command is attempted. The
restoration path keeps attempting other boards if one restore or receipt
checkpoint fails; a failed or missing restoration receipt makes the overall
result not-pass. Recovery uses `--restore-only` with the frozen plan and
installation checkpoint.

## Plan-freeze precheck failure — 2026-12-01 22:39 UTC

The first preregistration attempt used a fresh status-only A/B/C preflight,
but stopped in build-receipt validation before creating a frozen plan or
opening any serial port. The exact failure was
`ValueError: 115200 baud target settings differ from the frozen profile`:
the receipt stores the PlatformIO CPU setting as the string `"80000000L"`,
while the validator compared it to integer `80000000`. No diagnostic image was
flashed; no capture or RF stimulus occurred. The
[attempt receipt](../evidence/physical/uart-sync-diagnostic-preflight-20261201T2236Z/plan-freeze-attempt.json)
binds the failure to source commit `bc54d313ea4fb688ee748e70c6ac8d1a9517e571`
and the preflight collection hash. A successor validator now checks the exact
serialized CPU/flash/build settings plus source, configuration and environment
identity, with regression tests for both valid receipts and mismatched fields.
Commit `5fc9cd3` subsequently passed the 1,104-test local suite, focused
19-test suite, and all 12 hosted push/PR jobs. Commit `a445bf3` later recorded
the fresh status-only preflight and frozen successor plan; its first execution
is described in the current section above.

## Hosted Windows hash failure — 2026-12-01 22:56 UTC

Commit `4f13699` passed its ESP8266 firmware build but the hosted Windows host
job failed three tests in 1,103. The target build receipts and Git blobs agree;
the source/config SHA check failed after Windows converted unannotated LF text
files to CRLF. An independent read-only audit confirmed the local Git
`core.autocrlf` setting and reproduced both raw-hash changes. The
[machine receipt](../evidence/offline/uart-sync-diagnostic-hosted-failure-20261201.json)
preserves the runs and exact error. The current source fix hashes UTF-8 text
after universal-newline normalization in the builder and executor, with an
LF/CRLF regression test. Nineteen focused tests and the 1,104-test full local
suite pass (113.093 s). No device was accessed or flashed and no RF activity
occurred for this CI repair.
