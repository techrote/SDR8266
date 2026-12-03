# Evidence and qualification contract

## Claim classes

- EXTERNAL: reported by upstream; cite pinned source and assumptions.
- DERIVED/SIMULATED: calculation or synthetic channel model; record inputs, units, seed and independent checks.
- NATIVE-EXECUTED: host implementation/tests; not target measurements.
- TARGET-BUILD: pinned firmware compiled/linked; not execution.
- PHYSICAL: executed identified board with exact firmware and controlled stimulus/fixture; raw data and limits required.

Per gate: PASS / FAIL / INCONCLUSIVE / BLOCKED / NOT-RUN. Do not promote a narrower evidence class to a broader physical claim.

## ESP8266 ceiling-line position map — identity/off PASS; crossover geometry incomplete — 2026-12-02

The operator reconnected the mounted boards from left to right. Live firmware
profiles identify **L=A** (RAWBURST 0.1.3), **M=B** (TX 0.1.18), and **R=C**
(RAWBURST 0.1.5). All three passed fresh status/off checks at
[`replug-preflight-20261202T203938Z`](../evidence/physical/esp8266-ceiling-line-20261202/replug-preflight-20261202T203938Z/collection.json),
SHA-256 `7BC957EAC081C764CE122C569FB4991D45B9CE3CFC18D2993A4EF0EDB530FAA6`.
No capture, flash write, source start, or RF stimulus occurred. The position
and setup limits are recorded in the
[position map](../evidence/physical/esp8266-ceiling-line-20261202/position-map-20261202T2039Z.json)
and [rig note](../research/esp8266-crossover-rig-20261202.md). The 48-bank
receiver-by-position crossover remains **NOT-RUN** until antenna-reference
geometry and the station environment are recorded. The current Windows CH340
hardware IDs include USB `LOCATION` but no `SERIAL`; their hashes identify host
paths, not boards. COM28 is still unmatched and was not opened.

## RAWBURST 0.1.9 target serializer canary — build PASS / first physical attempt FAIL, restored; corrected retry NOT-RUN — 2026-12-02

The isolated
[`rawburst019canary` specimen](../specimens/rawburst019canary/README.md)
builds an ESP8266 image that adds an explicit, radio-off `CANARY` serial
command. The command synthesizes five fixed words and calls the production
`sendRaw32()` implementation. The canary test values hold low bits at
`0x54321` and vary upper 12-bit values across `0x000`, `0x003`, `0x5AA`,
`0xA55`, and `0xFFF`; the host verifies exact little-endian payload, count,
CRC, trailer and radio-off report. The builder checks that the copied target
serializer body matches the historical RAWBURST 0.1.9 source byte-for-byte.

The target image and linked map gate pass locally. Source is committed at
[`5af5b04`](https://github.com/techrote/SDR8266/commit/5af5b045d11b81afb61ec239bc1dc433d1a5f38c)
and the clean-source build artifacts at
[`4f53f7e`](https://github.com/techrote/SDR8266/commit/4f53f7e3da5d341387ed0e527376088a9747d53c).
The 287,616-byte durable image is SHA-256
`5D24832244400CCE9C15665C880E0F372FA794C9442DE0B7D06A5B21FB98B1A0`; the
build receipt SHA-256 is
`B03D5DDF6BEA9D9B726CD7D0CE5F70CCA14EB8F696D8B34522B6024343AFF23A`, and the
linked-map receipt SHA-256 is
`3E580AC0F17A8C78A5F69C34382061CF52AC65368C6C9560AC28FFD2AA9C5057`.
The runner's pre-install safeguard reads Board A's current 284,304-byte app
region and requires exact match to the pinned 0.1.3 restore image SHA-256
`9C34A60DD57009AAA8C948D1094D5523EC91188379C26B9F72530B59F8816FDE`; a
mismatch fails before writing or restoring that board.

The first physical attempt followed a committed status-only
[A/B/C preflight](../evidence/physical/rawburst019canary/preflight-20261202T1908Z/collection.json).
Board A's app image matched the pinned 0.1.3 restore image before installation;
the canary image was written and read back exactly. The attempt then **FAILED**
waiting for target response. The byte-preserved
[run receipt](../specimens/rawburst019canary/runs/board-a-target-20261202T1916Z/run-state.json)
and serial transcript show that the only host command was `INFO?\n` and the
target's centered/off READY banner arrived after it. No CANARY command,
capture, custom TX or RF stimulus occurred. The failure is attributed to the
Windows pySerial open path applying default DTR/RTS control-line states and
resetting Board A before INFO could be parsed.

Restoration **PASS**: the exact Board A 0.1.3 app image was written and fully
read back, and final identity/status checks recorded A/COM21, B/COM24 and
C/COM12 radio-off at 19:18:04 UTC. This is last-run state; a later user-led
layout change requires fresh identity/off checks before another physical run.

The host correction sets DTR/RTS false before opening the serial port, retains
startup bytes, waits for READY, and gates CANARY on a valid centered/off INFO
response without retry. The delayed-start and pre-READY command-loss cases are
covered by tests. The target image and linked map still pass; the latest
exact-head RAWBURST 0.1.9 hosted workflow passes on commit
`67c60aed5be641cf39046a5a5aa937007dc78518`. The corrected physical retry is
**NOT-RUN**. The full local suite passed 1,506 tests before the last
path-normalization change; 30 root canary/build/runner tests pass at the
current head.

The user reports the current boards hang on wires and the latest photo gives
about 35 cm between boards; the distance endpoints and method remain
unspecified. The photo appears to show different heights/orientations and a
nearby metal curtain rail and eyelets. A very close, parallel power cable
carrying roughly a couple of amps was also reported; cable type (AC/DC),
voltage, exact current, switching content and measured route/distance remain
unknown. Treat these as possible station confounds, not established causes of
interference. The operator may reroute the existing cable and boards or fit a
longer USB cable; wait for confirmation that movement/reconnection is complete
before re-enumerating. The design-only
[fixture note](../research/esp8266-crossover-rig-20261202.md) now corresponds
to geometry schema `/2` and crossover plan `/4`, which bind Board B height,
orientation, cable route, nearby conductors and fixation. Measure the actual
layout before freezing the 48-bank receiver-by-position plan. Treat P1/P2 as
station-bundle comparisons. The active physical scope remains Boards A/B/C;
extra boards require positive identity and a successor plan.

## RAW32 word-domain inspector — implemented; retrospective run PASS / descriptive only — 2026-12-02

The new [`tools/inspect_raw32_words.py`](../tools/inspect_raw32_words.py)
requires each RAW32 payload to pass the existing receipt, length, CRC, hash,
capture-count and radio-off checks. It then reports exact 32-bit word
histograms, bit-plane occupancy and transitions, repeated-word runs, and
pairwise empirical word-distribution contrasts without assigning word or
sample meaning. See the
[method and retrospective analysis](../research/raw32-word-inspector-20261202.md).
Pairwise outputs also mark firmware-profile and limited source-control-flag
matches. The tool compares all selected pairs mechanically and does not
qualify a pair as fully matched.

The tool processed the eight existing acquisition-diagnostic v2 captures.
The resulting
[machine report](../evidence/derived/raw32-word-inspection-acqdiag-v2-20261201.json)
has SHA-256 `E9F45C88A93AFC25BB29FD6823E8DF1B092B693A8CA7628D6F5129B4DA395059`;
it reproduces an upper-word pattern of `0x003` across that run and identifies one
Board C active record containing a single repeated word across all 2,048
positions. This agrees with the existing persistence diagnostic and does not
alter the original source-attribution **FAIL**. The report is descriptive
replay, not a new physical observation or an independent RF/sample
interpretation.

At 16:26:56 UTC, after the user's reconnect, the fresh status-only
[A/B/C preflight](../evidence/physical/raw32-gain-step-20261202/preflight-user-reconnect-20261202T162646Z/collection.json)
passed for RAWBURST 0.1.3 on A/COM21, stopped TX 0.1.18 on B/COM24 and
RAWBURST 0.1.5 on C/COM12; all three reported radio off. No capture, flash,
source start, or RF stimulus occurred. COM28 was unmatched and unopened, and
no S3 or Pico endpoint was operated.

Seven focused inspector tests and the full 1,455-test repository suite pass.
Python `compileall` passes. The Windows CLI help check and explicit attempts to
write a report over either the payload or receipt were also checked; both
collisions were refused and both source files remained byte-identical.

Exact-head hosted push CI passed all six jobs on
[`7f5c686`](https://github.com/techrote/SDR8266/commit/7f5c6866a2de52a81278dc4d15ab96dda044a676):
[broad qualification](https://github.com/techrote/SDR8266/actions/runs/46928393015),
[RAWBURST 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46928393013),
and [RAWBURST 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46928392938).
The PR check page shows all six host/firmware contexts passing. The
long-code-bank workflow was path-filtered and did not run for this change. The
[issue #1 update](https://github.com/techrote/SDR8266/issues/1#issuecomment-7352534729)
and [PR #16 update](https://github.com/techrote/SDR8266/pull/16#issuecomment-7352535228)
record the same batch outcome. PR #16 remains open Draft/HOLD and unmerged.

## Windows Workbench RAW32 exact-word viewer — implemented / NATIVE-EXECUTED — 2026-12-02

Commit [`1f7e3ad`](https://github.com/techrote/SDR8266/commit/1f7e3add5c806fb66efc1cb65bcba6fa17bcc536)
adds a **Words…** action for validated `.raw32` input. Its modeless, hideable
window pages 20 exact little-endian 32-bit transport words at a time, with
zero-based file indices, hex values and opaque bit context. It does not infer
ADC, I/Q lane or sample meaning. The view retains payload and capture-receipt
SHA-256 values, revalidates before display, rejects changed inputs, resets when
a different valid RAW32 file is opened, and clears for successful CAP20/CF32 or
synthetic input. It neither opens serial ports nor controls a radio.

The [reader](../python/sdr8266/raw32_word_view.py),
[Workbench](../tools/workbench.py), and
[tests](../tests/test_workbench_raw32_words.py) cover exact word order,
payload/receipt changes, source switching, page navigation, hide/reopen,
no-modal behavior, on-screen geometry, and unchanged main-plot bounds at both
standard and minimum window sizes. The full local suite passed **1,460 tests**
on the UI commit, and the combined suite passes **1,464 tests** after the
crossover metadata update. The standalone CAP20 layout qualifier also passed
at 1180×760 and 900×580. Exact-head hosted qualification passed all six
applicable jobs: [broad Windows/firmware](https://github.com/techrote/SDR8266/actions/runs/46932487431),
[RAWBURST 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46932487363),
and [RAWBURST 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46932487472).
Screenshot-level inspection was not captured because both Windows
computer-use kernels failed initialization; Tk geometry and widget behavior
were exercised programmatically.

## RAW32 word-lag and upper-word canary qualification — offline / 2026-12-02

The new [`raw32_lag_structure.py`](../python/sdr8266/raw32_lag_structure.py)
and [`analyze_raw32_lag_structure.py`](../tools/analyze_raw32_lag_structure.py)
report exact-word recurrence, Hamming-distance distributions and per-bit XOR
counts for word-index lags 1–64. They receipt-validate and hash-bind every
input and apply no thresholds or time/frequency conversion. The
[eight-capture acqdiag-v2 report](../evidence/derived/raw32-lag-structure-acqdiag-v2-20261202.json)
has SHA-256
`14ADCDCE23BB80F9AC965AC25A0AB072D2C11FD937E47D6F450296A19D5DDF17`.
It found lag-1 exact-word fractions of 0.765 and 0.663 in the two A active
receipts, 0.162 and 1.000 in the two C active receipts, and 0.006/0.096 (A)
and 0.122/0.029 (C) in the source-off receipts. C's constant active capture
confirms the earlier persistence result; the unequal active captures remain
descriptive and do not change the source-association **FAIL**. Six focused
lag tests and two word-transport canary tests pass.

The canary test binds exact RAWBURST 0.1.9 source SHA-256
`21322F5E3D8EA9BA1E36B378981650F8010DCF50A585F50D766E0593FFFB8D8D`, the
source recorded in the acqdiag-v2 plan. It checks unchanged capture-buffer
copying, full four-byte RAW32 CRC and serialization, and the contrast with
CAP20's low-20-bit mask. Synthetic high-word values `0x000`, `0x003`, `0x5AA`,
`0xA55` and `0xFFF` pass through full-word CRC, capture/replay and inspection;
the chosen decoder output depends on the low 20 bits. The existing fake-serial
capture test also carries all five canaries, including CR/LF bytes, unchanged
through the host capture writer. This is a source and synthetic host-path
qualification, not an execution of the firmware on the target.

The full repository suite passes **1,472 tests** in 133.815 seconds;
`compileall` and CLI `--help` pass. A repeat run over the same eight captures
reproduced the report byte-for-byte at the same SHA-256.
Exact-head hosted push qualification passed all six jobs on
[`1e8068f`](https://github.com/techrote/SDR8266/commit/1e8068fbf92741df5c22bf328e8aafab5a83b717):
[broad host/ESP8266](https://github.com/techrote/SDR8266/actions/runs/46934632793),
[RAWBURST 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46934632747),
and [RAWBURST 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46934632737).
The long-code-bank workflow was path-filtered and did not trigger.

Across the eight retained acquisition-diagnostic captures, the previous
[word-inspection report](../evidence/derived/raw32-word-inspection-acqdiag-v2-20261201.json)
found upper word value `0x003` in all 16,384 words, while the bound capture
prefill was `0x5AA`. The source/transport audit therefore places `0x003` in the
captured payload before host replay; its origin is the capture-buffer producer
or output fields and its physical meaning remains unknown. This does not
establish ADC provenance, I/Q semantics, clipping, RF level or sample rate. See
the [research note](../research/raw32-lag-structure-20261202.md) and
[representation audit](../research/raw32-word-representation-audit-20261202.md).

### Cross-version prefill audit — repeat sweep not selected — 2026-12-02

The completed 32-capture RAWBURST 0.1.8 experiment crossed receivers A/C,
source-off/bounded-active and prefill values `0x5AA`/`0xA55`. All 65,536
payload words had upper value `0x003`. Acquisition integrity **PASS** and the
registered prefill-follow gate **FAIL**. The exact 0.1.8/0.1.9 source audit
found identical capture-word copy, four-byte CRC and RAW32 serialization; the
0.1.9 difference is PREPARE/GO lifecycle. Another two-prefill sweep would
repeat the same discriminator and is **NOT-RUN / NOT-NEEDED**. The producer and
physical meaning remain unknown. The later 0.1.9 single-prefill acqdiag-v2
result is supporting path confirmation, not a new prefill comparison. Methods,
source/build hashes and immutable receipt links are in the
[cross-version audit](../research/raw32-prefill-cross-version-audit-20261202.md).

## Gain-step upper-word histograms — implemented / physical campaign NOT-RUN — 2026-12-02

The `/2` gain-step analysis report now includes sparse histograms of opaque
bits 20..31 for each 2,048-word capture and for each four-capture
gain-by-source-state cell. Both summaries include row 31, describe full
transport words, and remain separate from the fixed signed-lane and
source-association gates. The primary analyzer computes the histograms from
hash-validated payload bytes; the independent reference verifier recomputes
them and rejects altered bins. The preregistration remains `/2` because no
assignment or decision rule changed; plans frozen against older implementation
hashes must be regenerated. Eighty-five focused tests pass, and comparison
across 7 primary and 8 independent synthetic cases found the existing gate
outputs unchanged. The physical 36-bank gain-step campaign remains
**NOT-RUN** pending operator-measured layout. See the existing
[gain-step protocol and disposition](ROADMAP.md#separate-candidate--isolated-bank32-gain-step-experiment--selector-smoke-pass--36-bank-capture-not-run).

## A/C crossover measured-layout contract — implemented / NOT-RUN — 2026-12-02

The existing receiver-by-position experiment now requires a versioned
`sdr8266-raw32-longcode-position-geometry/1` object. The frozen plan schema is
`/3`; position record and placement confirmation schemas are `/2`. The exact
normalized geometry and digest pass through the preregistration, runner,
per-block position receipts, analysis path and independent verifier. Required
inputs include shared source/receiver reference points, bearing zero and
convention, a height datum, receiver orientation convention, measured distance
and method, cable route, nearby-conductor status plus description, and position
fixation. `NONE_OBSERVED` requires an explicit description. This is placement
metadata, not RF calibration. **No plan is frozen and no physical capture was
made.** The old `/2` plan is rejected by design; no historical receipt was
modified. Thirty-eight focused tests and the **1,464-test** full suite pass
locally. Exact-head hosted qualification passed all six applicable jobs on
[`02af7a2`](https://github.com/techrote/SDR8266/commit/02af7a2de45107ebb20b7fc8df41839767c4aa9f):
[broad host/ESP8266](https://github.com/techrote/SDR8266/actions/runs/46933161042),
[RAWBURST 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46933160982),
and [RAWBURST 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46933160993).
The long-code-bank workflow was path-filtered and did not run for these plan
files. The authorized [issue #1 update](https://github.com/techrote/SDR8266/issues/1#issuecomment-7353350000)
and [PR #16 update](https://github.com/techrote/SDR8266/pull/16#issuecomment-7353351493)
record the current priority and pending physical geometry. A fresh
identity/status/off-only preflight on 2026-12-02 17:31:55 UTC reidentified all
three boards and confirmed their expected firmware profiles and radio-off
state; see the [collection receipt](../evidence/physical/raw32-gain-step-20261202/preflight-resume-20261202T1731Z/collection.json).
COM28 remained unmatched and unopened, and no capture, flash or RF stimulus was
used.

## BANK32 gain selector smoke — PASS / restored; 36-bank capture NOT-RUN — 2026-12-02

After exact-head hosted qualification passed on `e6f3542`, a fresh
identity-bound status/off preflight at 15:18:30 UTC positively matched Board A
to RAWBURST 0.1.3, Board B to stopped TX 0.1.18, and Board C to RAWBURST 0.1.5.
All three were centered/stopped and verified radio-off. COM28 was an unmatched
CH340 and was not opened. No S3 or Pico endpoint was used. The preflight is
[here](../evidence/physical/raw32-gain-step-selector-smoke-20261202/preflight-20261202T151820Z/collection.json).

The source-off firmware runtime smoke is **PASS** at repository head
`e6f35425bf49c53f31b9a214774b796a6720bb89`. Board A's initial application
readback matched the exact 284,304-byte RAWBURST 0.1.3 restore image
(`9C34A60D…F8816FDE`). Only A was flashed with the 292,224-byte
BANK32-GAIN-0.1.0 image (`34E9A48A…1741E24F6`). Explicit INIT profile 0, 1,
and 2 each passed PBUS/layout readback verification. `gain_pbus_b2_a1=454`,
`gain_pbus_b3_a1=0`, and `gain_layout=50462976` remained fixed; the reported
`gain_pbus_b3_a2` values were 6, 14, and 22. Each profile ended with receiver
OFF. Board B remained status-only TX 0.1.18; no capture, TX ARM/START, or RF
stimulus occurred.

The runner restored A and read back the exact 0.1.3 application image; final
identity-bound source/receiver OFF checks passed on A/B/C. The result is
limited to firmware profile selection and reported PBUS/layout values. It does
not show that profiles change captured samples, establish ADC/sample
provenance, calibrate gain, or measure RF output. The independent
[batch manifest](../evidence/physical/raw32-gain-step-selector-smoke-20261202/selector-smoke-20261202T151905Z/batch-manifest.json)
records hashes for the smoke, restoration, preflight, and build inputs; raw
[smoke](../evidence/physical/raw32-gain-step-selector-smoke-20261202/selector-smoke-20261202T151905Z/selector-smoke.json)
and [restoration](../evidence/physical/raw32-gain-step-selector-smoke-20261202/selector-smoke-20261202T151905Z/restoration.json)
receipts are preserved alongside it. The 36-bank receiver/source comparison
remains **NOT-RUN** until measured fixed-layout geometry is supplied.

A later reconnect check on 2026-12-02 at 15:45:05 UTC again matched A/COM21,
B/COM24, and C/COM12 to the expected ESP8266 firmware profiles and verified
all three radios off. It made no capture, flash, or RF stimulus; COM28 was
unmatched and unopened. See the [status-only receipt](../evidence/physical/raw32-gain-step-20261202/preflight-resume-20261202T154455Z/collection.json).

The independent [offline verification result](../evidence/offline/raw32-gain-step-selector-smoke-verification-20261202.json)
is PASS. The verifier pins the receipt's 14 prerequisite source hashes to its
recorded Git head, checks all eight manifest file hashes, independently
enforces the 30-minute preflight age, checks candidate identity/radio-off
before INIT, exact profile readbacks, no-capture/no-TX scope, exact restore,
and final all-off. Fifteen focused mutation/receipt tests and all 1,448
repository unittest tests pass; Python `compileall` and `git diff --check`
pass. The seven exact-head hosted workflow runs (14 jobs) pass on commit
[`0b42219`](https://github.com/techrote/SDR8266/commit/0b422192b56ecd1de584419ee0cf695b4f7f6b3b):
[push broad](https://github.com/techrote/SDR8266/actions/runs/46921671115),
[PR broad](https://github.com/techrote/SDR8266/actions/runs/46921712390),
[push rawburst 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46921671097),
[PR rawburst 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46921712329),
[push rawburst 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46921670980),
[PR rawburst 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46921712358), and
[PR long-code bank](https://github.com/techrote/SDR8266/actions/runs/46921712353).
The source smoke receipt's initial/final per-action OFF wrappers omit their own
port and USB-fingerprint fields; the verifier reports that limitation and
cross-checks their A/B/C aliases through the detailed preflight and pinned
runner source.

Post-smoke local verification passes all **1,433 unittest tests**, Python
`compileall`, `git diff --check`, the focused 13-test selector suite, and an
8-file receipt/build hash cross-check. Exact-head hosted qualification had
already passed all eight push/PR workflows on `e6f3542`: [push 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46911398799),
[PR 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46911428102),
[push 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46911398969),
[PR 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46911428180),
[push long-code bank](https://github.com/techrote/SDR8266/actions/runs/46911398837),
[PR long-code bank](https://github.com/techrote/SDR8266/actions/runs/46911428145),
[push broad qualification](https://github.com/techrote/SDR8266/actions/runs/46911398986),
and [PR broad qualification](https://github.com/techrote/SDR8266/actions/runs/46911427993).

## PHY RX gain config bit-16 gate — archive trace PASS / runtime INCONCLUSIVE — 2026-12-02

A read-only relocation and call-order audit of the pinned ESP8266
`NONOSDK22x_190703/libphy.a` refines the `chip6_sleep_params` bit-16 gate
analysis. Its only direct first-word writers found set/clear bit 18 or bit 27;
both preserve bit 16. An apparent channel-offset writer was corrected to a
different relocated object, `phy_freq_offset`. `app_main.o` clears BSS before
the conditional path into `register_chipv6_phy`; on that post-clear path, the
static archive therefore predicts bit 16 remains clear at RX-gain setup,
assuming no ROM/non-archive mutation. This is a conditional static prediction,
not runtime evidence. Ordinary-startup reachability and RAWBURST sample
provenance remain **INCONCLUSIVE / NOT-ESTABLISHED**, and the callback remains
prohibited from direct firmware invocation. See the
[audit note](../research/ram-rxiq-get-mis-audit.md#bss-config-bit-16-writer-and-startup-trace--2026-12-02)
and [machine summary](../evidence/offline/rx-iq-config-bit16-static-trace-20261202.json).

## BANK32 gain-step candidate — TARGET-BUILD history through 2c42461 — 2026-12-02

The isolated BANK32-GAIN-0.1.0 receiver candidate is built and passes its
symbol-level map gate. Source inspection shows radio-off startup, default
relative profile 0, profile 0/1/2 PBUS readback verification, and no TX path.
Its 292,224-byte
image SHA-256 is
34E9A48AF9775C2921A40073F4C7BE5E847E55C0EE2AB10B5565B231741E24F6. Build and
map details are in
[the build receipt](../evidence/build/rawburst-bank32-gain-0.1.0-20261202.json)
and
[map receipt](../evidence/build/rawburst-bank32-gain-0.1.0-20261202-map.json).

The fixed 36-bank plan, raw capture bridge, independent signed-9 endpoint
analysis, fixed zero-lag source-association gate, restoration verifier, and
current geometry gate are linked from the
[method note](../research/raw32-gain-step-method-20261202.md) and
[active continuation](../research/active-continuation-20261130.md). At head
`2c42461`, no target had been flashed and no source event had occurred; that
status is superseded by the selector smoke recorded above. The earlier
reconnect preflight is
[here](../evidence/physical/raw32-gain-step-20261202/preflight-reconnect-20261202T123927Z/collection.json);
it is a status/off snapshot, not a plan preflight.

Pushed commit 15d5773 initially modified the historical BANK32 long-code source
and configuration to host the new candidate. Hosted jobs exposed regressions
in frozen source-hash checks and exact synthetic-receipt replay. The working
tree restores those historical files to commit 77b20d1 and builds the candidate
from a separate specimen. Corrective implementation commit `d767328` restores
the pinned source and isolates the gain target. The candidate build/map, 50
focused gain-step tests, and full 1,399-test local suite pass. All eight exact
push/PR workflows (16 jobs) pass on evidence commit `d67f3dc`: [push broad](https://github.com/techrote/SDR8266/actions/runs/46893241140), [PR broad](https://github.com/techrote/SDR8266/actions/runs/46893254843), [push 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46893240671), [PR 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46893254979), [push 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46893241143), [PR 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46893254787), [push BANK32](https://github.com/techrote/SDR8266/actions/runs/46893241471), and [PR BANK32](https://github.com/techrote/SDR8266/actions/runs/46893254882). The initial failing CI result remains part of the history and is not reported as passing.

**Continuation update — 2026-12-02, exact head `2c42461`:** commit
[`d0cd338`](https://github.com/techrote/SDR8266/commit/d0cd338a0409392668ee1d443d59a8c4452e6e65)
upgrades the preregistration to schema /2 and requires a structured
`--layout-json` record using schema `sdr8266-raw32-fixed-layout/1`. The record
binds Board B and A antenna reference points, measured distance and method,
bearing convention, shared height datum, each board's orientation, both cable
routes, nearby-conductor inventory, and placement/fixation procedure. It is
stored unchanged in the frozen plan and validated by both runner and
independent verifier. The measured geometry has not yet been supplied, so no
plan is frozen.

Commit
[`f3482aa`](https://github.com/techrote/SDR8266/commit/f3482aa)
extends the fixture-backed static audit of the pinned ESP8266 PHY archive.
The static loop/call path conditionally maps to 20 `ram_rfcal_rxiq` calls and
up to 40 slot-18 callback calls if the dynamic entry gate passes. The earlier
eight-call estimate is superseded. The result remains **INCONCLUSIVE** about
runtime argument values, gate state, and ordinary-startup reachability;
firmware invocation is **PROHIBITED**, and RAWBURST sample provenance is
**NOT-ESTABLISHED**. The audit receipt is
[`rx-iq-get-mis-abi-audit-20261201.json`](../evidence/offline/rx-iq-get-mis-abi-audit-20261201.json),
with interpretation in the [audit note](../research/ram-rxiq-get-mis-audit.md).

Local verification on the code at `2c42461` passes **1,408 tests**, including
50 focused gain-step tests and 9 ABI-audit tests. All seven triggered
exact-head workflows pass: [push broad](https://github.com/techrote/SDR8266/actions/runs/46901769092),
[PR broad](https://github.com/techrote/SDR8266/actions/runs/46901785695),
[push 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46901769040),
[PR 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46901785452),
[push 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46901769156),
[PR 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46901785652), and
[PR long-code bank](https://github.com/techrote/SDR8266/actions/runs/46901785853).
The earlier 12:39:37 UTC A/B/C receipt is retained as history. The newer
14:31:54 UTC [identity-bound status/off preflight](../evidence/physical/raw32-gain-step-20261202/preflight-resume-20261202T1431Z/collection.json)
matches A/COM21 RAWBURST 0.1.3, B/COM24 TX 0.1.18, and C/COM12 RAWBURST
0.1.5; all expected preflight profiles pass, all radios are verified off, and
the receipt records no failures or interruptions. Its scope is status/off only:
no capture, flash, or TX occurred. It is not a frozen-plan preflight; after
geometry is measured, refresh it if older than 30 minutes at eventual plan
freeze. See the [active continuation](../research/active-continuation-20261130.md)
for the next executable step.

The exact candidate map receipt is a `sdr8266-rawburst-bank-runtime-map/1`
target-layout receipt with `elf_sha256`; the paired gain build receipt records
the same ELF as `target_elf_sha256`. The freezer and independent verifier now
normalize the two field names, require valid non-conflicting hashes and a
passing schema/claim/geometry contract, and bind the map to the exact built
ELF. The runner rechecks the contract before a physical flash. An end-to-end
freezer regression uses the committed candidate image/build/map receipts.

The [selector smoke runner](../tools/run_raw32_gain_step_selector_smoke.py)
and [13 focused tests](../tests/test_raw32_gain_step_selector_smoke.py) add a
geometry-free, no-capture/no-TX Board A firmware readback check. It verifies the
original A 0.1.3 application image, flashes only A, reads back gain profiles
0/1/2 while checking B's existing TX 0.1.18 source-off status, then restores
exact A 0.1.3 and verifies A/B/C source/receiver off. Tests cover partial-flash
restoration, A-only recovery, failed receipt checkpoints, restore readback,
pre-flash off rejection, and final-off failure. The [five map-binding tests](../tests/test_raw32_gain_step_map_elf_binding.py)
exercise the actual receipt pair plus malformed and adversarial cases. The
At head `2c42461`, the physical selector smoke was **NOT-RUN** pending exact-
head hosted qualification and a fresh live preflight. The current result is
recorded above. The then-current worktree passed all 13 selector-smoke tests,
all 5 map-binding tests, the 1,433-test local unittest suite, Python
`compileall`, and `git diff --check`; those software checks did not operate
hardware.

## BANK32 long-code A/C attribution pilot — **scientific FAIL / restored** — 2026-12-02

The one-shot frozen 24-bank run passed acquisition integrity, source-event
eligibility, exact restoration and final radio-off checks. Its fixed zero-lag
`|r| >= 0.80` scientific gate failed: A passed 4/4 active records with 8/8
controls below threshold; C passed 0/4 active records with 8/8 controls below
threshold. Eight source starts used 24.8 s of commanded duration under the
frozen aggregate cap; RF gate time was not independently measured.

The independent V2 replay reports `verifier_result=PASS` and
`campaign_result=FAIL`, verifying all 24 raw payloads, metadata, schedules,
fixed scores and production classifications. It does not verify source-event
acknowledgments or restoration. The preserved V1 replay failure is a
schema mismatch: the production metrics omit V1's required 32-row q array. A
separate descriptive-only report finds lower active code contrast on C than A
and no threshold recovery in the fixed ±2-row diagnostic set; neither the
threshold nor campaign classification changes. These are sample-code
statistics, not RF power or timing calibration.

- [Frozen plan, all raw captures, analysis, V1/V2 replay, diagnostics, installation, and restoration](../evidence/physical/raw32-longcode-pilot-20261202/run-20261202T0957Z/)
- [Fresh 10:18 UTC A/B/C identity and radio-off preflight](../evidence/physical/raw32-longcode-pilot-20261202/preflight-reconnect-20261202T1018Z/collection.json)
- [Fresh 10:57 UTC A/B/C identity and radio-off preflight](../evidence/physical/raw32-longcode-pilot-20261202/preflight-reconnect-20261202T1056Z/collection.json)
- [Fresh 11:36 UTC A/B/C identity and radio-off preflight](../evidence/physical/raw32-longcode-crossover-20261202/preflight-reconnect-20261202T113632Z/collection.json)
- [Fresh 12:28 UTC post-CI A/B/C identity and radio-off preflight](../evidence/physical/raw32-longcode-crossover-20261202/preflight-postci-20261202T122848Z/collection.json); [preflight wrapper attempt that failed before PnP/serial I/O](../evidence/physical/raw32-longcode-crossover-20261202/preflight-attempts/preflight-python-path-shadow-20261202T1228Z.json)
- Exact-head hosted qualification for commit [`44a1dfd`](https://github.com/techrote/SDR8266/commit/44a1dfdbcf5388a29806362639cf38aa698ec0e7): **14/14 jobs PASS** across [push host](https://github.com/techrote/SDR8266/actions/runs/46863818835), [push 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46863818800), [push 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46863818842), [PR host](https://github.com/techrote/SDR8266/actions/runs/46863829065), [PR 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46863829073), [PR 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46863828999), and [PR long-code bank](https://github.com/techrote/SDR8266/actions/runs/46863828992).
- Qualification-record documentation commit [`2d3bfbc`](https://github.com/techrote/SDR8266/commit/2d3bfbc908274688f2b0a186abf93e1e931038b8) also passed **14/14 jobs** across [push host](https://github.com/techrote/SDR8266/actions/runs/46865924516), [push 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46865924797), [push 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46865924522), [PR host](https://github.com/techrote/SDR8266/actions/runs/46865934081), [PR 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46865934056), [PR 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46865934061), and [PR long-code bank](https://github.com/techrote/SDR8266/actions/runs/46865934166).
- Endpoint-replay and crossover-schedule commit [`dd66363`](https://github.com/techrote/SDR8266/commit/dd6636319c0d202e9d941884e9c8df77ff5ede3b) passed **14/14 jobs** across [push host](https://github.com/techrote/SDR8266/actions/runs/46868840839), [push 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46868840884), [push 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46868840975), [PR host](https://github.com/techrote/SDR8266/actions/runs/46868852902), [PR 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46868852987), [PR 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46868853031), and [PR long-code bank](https://github.com/techrote/SDR8266/actions/runs/46868852959).
- [Independent V2 score verifier](../tools/verify_raw32_longcode_pilot_scores_v2.py) and [focused tests](../tests/test_verify_raw32_longcode_pilot_scores_v2.py)
- [Post-hoc contrast/lag diagnostics](../tools/analyze_raw32_longcode_score_diagnostics.py), [tests](../tests/test_analyze_raw32_longcode_score_diagnostics.py), and [derived receipt](../evidence/physical/raw32-longcode-pilot-20261202/run-20261202T0957Z/score-diagnostics.json)
- [Independent signed-9-range boundary-code analyzer](../tools/analyze_raw32_longcode_endpoint_occupancy.py), [focused tests](../tests/test_analyze_raw32_longcode_endpoint_occupancy.py), and [current V2 descriptive receipt](../evidence/physical/raw32-longcode-pilot-20261202/run-20261202T0957Z/endpoint-occupancy-descriptive-v2.json); the [V1 receipt](../evidence/physical/raw32-longcode-pilot-20261202/run-20261202T0957Z/endpoint-occupancy-descriptive.json) is preserved with superseded interpretation
- [RAW32 word-representation source audit](../research/raw32-word-representation-audit-20261202.md): local word-copy path, pinned upstream S10 decoder convention, SDK boundary and gain-step discriminator
- [Crossover schedule and placement gate](../python/sdr8266/raw32_longcode_crossover.py), [schedule preview CLI](../tools/preview_raw32_longcode_crossover.py), [plan freezer](../tools/preregister_raw32_longcode_crossover.py), [one-shot runner](../tools/run_raw32_longcode_crossover.py), [analysis](../tools/analyze_raw32_longcode_crossover.py), and [independent verifier](../tools/verify_raw32_longcode_crossover.py). Commit `f03c5e9` passes 46 focused crossover/endpoint/ARM tests and the 1,349-test repository suite; all 14 exact-head push/PR hosted jobs pass. The physical plan remains NOT-RUN until P1/P2 geometry is recorded.
- [Design and next receiver-by-position crossover candidate](../research/raw32-longcode-pilot-design-20261202.md)

## BANK32-0.1.2 source-off long-code smoke — **PASS / restored** — 2026-12-02

The frozen Board C smoke completed one 32×64 RAW32 acquisition on the
receive-only BANK32-0.1.2 image while Board B remained source-off. Payload and
metadata integrity, guard/outside, row timing, receiver safe-off, exact C
0.1.5 application-image readback and final A/B/C software-reported radio-off
all pass. See the
[frozen plan](../evidence/physical/raw32-longcode-bank-smoke-20261202/run-20261202T0857Z/preregistration.json),
[run and capture](../evidence/physical/raw32-longcode-bank-smoke-20261202/run-20261202T0857Z/run.json),
[restoration](../evidence/physical/raw32-longcode-bank-smoke-20261202/run-20261202T0857Z/restoration.json),
[independent smoke verification](../evidence/physical/raw32-longcode-bank-smoke-20261202/run-20261202T0857Z/independent-verification.json),
and [A/B/C preflight](../evidence/physical/raw32-longcode-bank-preflight-20261202T0856Z/collection.json).
The independent smoke verifier passes all nine gates. The separate campaign
reference replays raw-byte integrity, metadata/schedule and fixed rows 0–30
scores. It does not independently validate source-event acknowledgments or
restoration; those remain mandatory production-analysis gates. No RF output,
RF timing, sample-clock calibration or source-association claim follows from
this smoke.

## Minimum receipt
Mission and specimen ID; UTC time; source commit/tree and dirty-state; toolchain/SDK and dependency pins; build flags/board settings; image size and SHA-256; host OS/tool version; safe board alias and verified chip/flash/bridge (no public unnecessary unique identifiers); authorized fixture and conditions; sample format/rate, scaling, timestamps, requested vs observed duration; sent/received sample or byte counts; lost/corrupt frames and denominators; calibration limitations; raw artifact path/digest; test commands, expected vs observed outcomes and uncertainties. Record every failed attempt that bears on claims, not only best runs.

## Board B ARM serial diagnostic — first attempt **FAIL before ARM / restored** — 2026-12-02

The first one-event diagnostic did not capture a complete TX 0.1.24 safe-off
INFO response: 21 startup bytes, 354 bytes ending in a complete `TX_BOOT` line,
and a 44-byte partial startup HELLO were recorded with one-byte reads before
the 2 s deadline. Only `INFO + LF` was written; ARM intent/count and START
count were zero. The complete-run analyzer correctly failed the procedure; its
missing no-START gate is not evidence of a START write. The original run and
analysis remain unchanged; the
[supplemental context receipt](../evidence/physical/raw32-tx-arm-probe/run-20261202T033422Z/attempt-context.json)
hash-binds the exact run, analysis and restoration. Exact TX 0.1.18 readback
and fresh A/B/C radio-off postflight passed. See the
[dated report](../research/raw32-tx-arm-probe-20261202.md).

The immutable successor plan
[`run-20261202T045030Z`](../evidence/physical/raw32-tx-arm-probe/run-20261202T045030Z/preregistration.json),
SHA-256 `C9F63FA6255D4727D6599BDCD22BE0B2976DA076D5CEE6FC54C25A48038FA05A`,
ran on the exact CI-qualified head `0f0a49b`. The [run](../evidence/physical/raw32-tx-arm-probe/run-20261202T045030Z/run.json),
[analysis](../evidence/physical/raw32-tx-arm-probe/run-20261202T045030Z/analysis.json),
installation, exact TX 0.1.18 restoration, and fresh A/B/C radio-off postflight
all pass. The bounded sequence contains one ARM, zero START, then ESTOP and
fresh INFO; the complete ARM acknowledgment is 281-byte CRLF with
`center_mhz=2412`. The first read waited 246.195 ms (below the former 250 ms
per-read timeout); full line completion took 279.781 ms from write completion.
The first-chunk elapsed flag includes a 9.734 ms delay before the read began.
This makes the old q-transfer partial-line timeout a plausible mechanism, not
a proven cause because that run has no retained raw UART bytes. The
[independent v3 verification](../evidence/physical/raw32-tx-arm-probe/run-20261202T045030Z/independent-verification-v3.json)
replays the raw timing and safe-off fields. ARM gate-off readback is not a
measured RF-zero result; no RF output, spectrum, or sample-clock calibration
was made. See the [dated report](../research/raw32-tx-arm-probe-20261202.md).

## BANK32 q-transfer reader and sparse-bank screens — **HOST FIX PASS / PHYSICAL PASS, restored** — 2026-12-02

The q-transfer ARM reader now uses a 3 s absolute deadline, one-byte reads,
512-byte and 4,096-read per-line bounds, and an 8-line startup bound. Each
read call must fit its requested timeout plus a fixed 25 ms Windows scheduling
tolerance, while the absolute deadline remains hard. It
retains exact raw bytes, CRLF framing, and host read brackets, then requires the
complete 13-field TX 0.1.24 acknowledgment before START. Partial, timeout,
late, wrong-terminator, or misprofiled responses fail closed into the existing
ESTOP/recovery path. The independent analyzer replays the `/2` source-control
receipt bytes and timing rather than accepting a decoded-text fallback. The
new ARM protocol cases, failure-path safe-stop case, analyzer tamper cases, and
preregistration tests pass. The initial reader commit passed **1,236 tests in
114.274 s**. A follow-up skips redundant PySerial timeout assignments; the
full suite on that source passes **1,236 tests in 127.520 s**, with compileall
and `git diff --check`. Independent review confirmed a deadline-edge late read
still fails closed, although Windows timeout granularity can delay that
failure. This host-only implementation did not change or flash a target image.
Commit `61ed41f` passed all six push jobs; the PR firmware and two specialized
workflow pairs also passed. Its PR host suite exposed a flaky fake-serial test
whose 30 ms response delay began at object construction rather than ARM write.
The test now starts that delay from the command; all eight focused ARM reader
tests pass locally. The full local suite then passed **1,236 tests in
112.285 s**; compileall and diff checks pass. Commit `2a4c245` passed all 12
exact-head hosted jobs: push [main](https://github.com/techrote/SDR8266/actions/runs/46826974005),
[RAWBURST 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46826974215),
[RAWBURST 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46826973999),
and PR [main](https://github.com/techrote/SDR8266/actions/runs/46826981875),
[RAWBURST 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46826981902),
[RAWBURST 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46826981849).
No target or physical procedure changed in this fix.

The 06:50:58 UTC status-only preflight reidentified A/COM21 as RAWBURST 0.1.3
/ 80 MHz / 115200, B/COM24 as stopped TX 0.1.18, and C/COM12 as RAWBURST 0.1.5
/ 160 MHz / 460800. All positively identify as ESP8266EX, centered and
radio-off. COM28 was enumerated but unopened; COM16/27 remained unopened. See
the [fresh collection](../evidence/physical/raw32-q-transfer-20261202/preflight-20261202T0650Z-timeoutfix-2a4c245/collection.json).
The successor is frozen with 24 banks, seed `1013669533`, and `q=0.16` at
[`preregistration.json`](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0650Z-timeoutfix-2a4c245/preregistration.json),
SHA-256 `AAEA7EF7D811013E0E14F0AA9D8A023552AD353ABF6B5E89C1EE348D997167CB`.
Its plan/evidence commit `84b6a93` passed all 12 exact-head hosted jobs and the
plan audit passed. The one-shot run completed **PASS**; independent analysis
reports all gates PASS. The
[run](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0650Z-timeoutfix-2a4c245/run.json),
[analysis](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0650Z-timeoutfix-2a4c245/analysis.json),
[exact restoration](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0650Z-timeoutfix-2a4c245/restoration.json),
and [postflight](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0650Z-timeoutfix-2a4c245/postflight/collection.json)
are retained.

Each A/C receiver passed all four active banks above `q=0.16` and all eight
controls at or below it: A active `0.2951–0.4416`, source-off
`0.0051–0.0211`, ARM-only `0.0046–0.0183`; C active `0.4535–0.5342`,
source-off `0.0213–0.0451`, ARM-only `0.0078–0.0300`. All 24 banks passed
independent integrity replay and all 24 source-control records passed. The 8
exact 281-byte `center_mhz=2412` ARM lines arrived in 282.393–283.487 ms
(median 283.003 ms). Eight active starts retain a 320 ms aggregate commanded
gate-on upper bound. The q result is a full-bank sample-domain classifier
transfer; it does not calibrate sample rate, RF output or RF timing. ARM-only
gate-off status is not an independent RF-zero measurement. Earlier stopped
plans remain immutable and must not be resumed or pooled.

## TX021 fixed-window replay — **PASS / descriptive only** — 2026-12-02

The offline [study report](../research/tx021-fixed-window-study-20261202.md)
replays all 18 retained Board C TX021 RAW32 captures in fixed non-overlapping
32/64/128/256-word signed-10 q windows. It validates the frozen schedule,
run-order, payloads, sidecars, source-state receipts and restoration before
computing. All window values agree with the independent TX021 microblock
reference (maximum absolute difference `0.0`); the saved
[derived receipt](../evidence/derived/tx021-fixed-window-study-20261202.json)
binds all 18 captures and five source files.

Across all sizes, bounded-active capture-median and nested-window envelopes
are disjoint from both source-off and ARM-only controls, with all six matched
block contrasts positive. The 64-word window's lowest active nested q is
`0.498415`, versus a maximum control nested q of `0.010994`. Nested windows are
not independent samples; the result is one Board C session with six captures
per condition, and its active source used a 30 ms tone, not the 31-chip ASK
pilot. Use 64 words as a practical preregistration candidate, not an optimum
or a time/symbol interpretation. The next experiment needs a held-out exact
chip/CRC gate; q alone does not establish long-code recovery.

Commit `8abd841` passes all 12 exact-head hosted push/PR jobs: push
[repository](https://github.com/techrote/SDR8266/actions/runs/46820398273),
[RAW32 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46820398247),
[RAW32 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46820398169), and
PR [repository](https://github.com/techrote/SDR8266/actions/runs/46820405753),
[RAW32 0.1.8](https://github.com/techrote/SDR8266/actions/runs/46820405832),
[RAW32 0.1.9](https://github.com/techrote/SDR8266/actions/runs/46820405744).
A fresh
status-only preflight at 06:00:02 UTC positively identified Board A / COM21 as
RAWBURST 0.1.3 / 80 MHz / 115200, Board B / COM24 as stopped TX 0.1.18, and
Board C / COM12 as RAWBURST 0.1.5 / 160 MHz / 460800. All are centered and
radio-off; COM28 was enumerated but left unopened. The
[preflight collection](../evidence/physical/raw32-q-transfer-20261202/preflight-20261202T0600Z-reader-8abd841/collection.json)
passed with distinct device identities.

The immutable 24-bank plan was frozen at
[`run-20261202T0600Z-reader-8abd841`](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0600Z-reader-8abd841/preregistration.json),
SHA-256 `0706350CAD29EF58806C6B078FD30489F07675D1682173675EEAF80B15A51B40`,
seed `60373811`, fixed threshold `q=0.16`. It binds the corrected reader and
its regressions plus the fresh A/B/C status receipts. The plan/evidence commit
`8c65a3f` passed all 12 exact-head push/PR jobs before execution. The run is
[`run.json`](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0600Z-reader-8abd841/run.json),
with its [independent analysis](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0600Z-reader-8abd841/analysis.json),
[restoration](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0600Z-reader-8abd841/restoration.json),
and [postflight](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0600Z-reader-8abd841/postflight/collection.json).

The runner stopped at sequence 2, Board A bounded-active, after sequence 1
source-off passed. Sequence 2 received BANKREADY, sent one ARM, and captured
the full 281-byte exact TX 0.1.24 ACK. The single-byte host reader took
1,660.36 ms; the complete READY-to-GO hook was 1,660.55 ms, over the fixed
500 ms host bound and 1,500 ms receiver lease. The runner withheld GO, sent
ESTOP, and sent no TX START. Aggregate commanded gate-on remained 0 ms. The
one q-eligible bank had `q=0.01603727`, below `0.16`. Acquisition integrity
and source control are **FAIL** for the stopped attempt; whole-bank q transfer
and first-failure execution are **INCOMPLETE**. Exact original A/B/C image
restoration and fresh all-board radio-off postflight **PASS**. The ARM gate-off
readback is not an independent RF-zero measurement.

The retained ACK receipt has 285 one-byte read calls (281 nonempty, four
empty). Read-call durations sum to 244.973 ms, while inter-call gaps sum to
1,407.055 ms, median 4.977 ms. Local PySerial 3.5's
[timeout setter](https://github.com/pyserial/pyserial/blob/v3.5/serial/serialutil.py)
reconfigures an open port on assignment; its
[Windows backend](https://github.com/pyserial/pyserial/blob/v3.5/serial/serialwin32.py)
reapplies COM state. The reader now skips redundant assignments, retaining
one-byte framing, raw receipts, the hard deadline, timeout restoration, and
the 500 ms stop gate. The separate deadline audit confirmed late responses
still fail closed. The plan is closed; do not retry sequence 2 or replace/pool
any cell. The consumed 01:38 plan and sequence 18 remain unchanged. Any
successor requires exact-head CI, fresh preflight and a separately frozen
plan. Keep `q=0.16`, separate A/C gates, the 320 ms aggregate gate-on cap, and
the first-failure stop.

## BANK32 source-off row spectrum and q-transfer preflight — **PLAN FROZEN / NOT-RUN** — 2026-12-02

Commit `1ef9db5` adds a descriptive analyzer that integrity-validates a BANK32
capture and transforms its 32 rows separately with a 64-point symmetric Hann
FFT. Its direct-DFT reference test passes. The retained corrected Board C
source-off bank is BANK32-0.1.0, with receiver radio-off verified. Its
[derived report](../evidence/derived/raw32-bank-source-off-spectrum-20261202.json)
has median Hann-weighted AC RMS 0.003255 normalized code and median row-maximum
power `1.58e-6` normalized-code-squared. Zero-based row index 6 is the main
outlier: AC RMS 0.221935 and a largest bin at −5/64 cycles/sample, power
0.008427. Row index 27's +5/64 maximum has power 0.000377. The firmware reports
a 2,200 µs row period for this BANK32-0.1.0 capture; this does not calibrate
the within-row sample clock. This high across-row variation makes the
average descriptive spectrum sensitive to a few rows. It cannot distinguish
ambient RF, receiver behavior, or an acquisition artifact, and establishes no
persistent tone, source attribution, generic I/Q meaning, or calibrated RF
frequency/power. The analyzer does not join rows across their acquisition gaps
and reports frequency only in cycles/sample.

The exact implementation commit passed 12 hosted jobs across six push/PR
workflows; local host verification passed 1,153 tests plus compileall. Fresh
status-only preflight at 01:38:38 UTC positively matched the three saved USB
fingerprints to A/COM21, B/COM24, C/COM12. A is RAWBURST 0.1.3 / 80 MHz / 115200,
B is stopped TX 0.1.18 / 80 MHz / 115200, and C is RAWBURST 0.1.5 / 160 MHz /
460800. All were centered and radio-off; B also passed ESTOP and shutdown
checks. The
[preflight collection](../evidence/physical/raw32-q-transfer-20261202/preflight-20261202T0138Z/collection.json)
records the evidence. COM28 remained unmatched and unopened; COM16/27 were not
opened.

The preregistered q-transfer experiment asks whether full-bank TX021 q=0.16
separates four bounded-active banks from four source-off and four ARM-only
controls per receiver, independently for A and C. The 24-cell immutable plan
uses eight bounded starts with at most 320 ms aggregate commanded gate-on; it
requires the complete TX 0.1.24 CPU/register readback trace and pattern-complete
stop. The
[frozen plan](../evidence/physical/raw32-q-transfer-20261202/run-20261202T0138Z/preregistration.json)
has SHA-256 `623083BF8F1BD7D3319ED5CA8507F6A0761A77E60FDEC29DF6644D3AC5CB48F5`,
seed `1118428927`. It remains **NOT-RUN** while its evidence commit awaits
exact-head hosted qualification. Gate/register telemetry does not measure RF
output or an RF edge. Restoration will read back the three exact original
application images and require fresh all-board radio-off postflight.

## RAW32 pulse-envelope attempt — **STOPPED_FIRST_FAILURE / restored** — 2026-12-01

The frozen 24-bank A/C plan was not modified or rerun. Its separate physical
execution stopped after the first Board C source-off bank because the
predeclared software clock-map uncertainty exceeded its limits. That 32×64
bank passed acquisition count, status, CRC/hash, marker, guard and final
receiver-off gates. No TX ARM/START or RF stimulus was sent; source association
is **NOT-RUN**. Exact A/B/C application-image restoration and final all-board
radio-off checks passed. See the [dated result](../research/raw32-pulse-envelope-run-20261201.md),
[frozen plan](../evidence/physical/raw32-pulse-envelope-20261201/run-20261201T2109Z/preregistration.json),
[run receipt](../evidence/physical/raw32-pulse-envelope-20261201/run-20261201T2109Z/execution/run.json),
and [restoration receipt](../evidence/physical/raw32-pulse-envelope-20261201/run-20261201T2109Z/execution/restoration.json).

The retained source-off bank's fixed full-bank TX021 q was corrected and
independently cross-checked at **0.01070014355197763**, at or below 0.16. The
[derived receipt](../evidence/derived/raw32-pulse-envelope-bank-q-recheck-20261201.json)
records runtime agreement with `tx021_reference.analyze_raw32_bytes`. This is
one post-hoc descriptive bank, not source-association evidence. Its row q values
remain descriptive and are not thresholded.

The first UART SYNC plan-freeze precheck failed before plan creation or serial
access because the validator expected integer `cpu_hz=80000000`, while the
build receipt stores the PlatformIO literal `"80000000L"`. The exact error,
attempt head and preflight digest are preserved in the
[freeze-attempt receipt](../evidence/physical/uart-sync-diagnostic-preflight-20261201T2236Z/plan-freeze-attempt.json).
Commit `4f13699` then passed the firmware build but its hosted Windows test job
failed three source/config hash checks after checkout line endings changed the
raw text hashes. The
[failure receipt](../evidence/offline/uart-sync-diagnostic-hosted-failure-20261201.json)
records the run and confirmed mechanism. Commit `5fc9cd3` normalizes UTF-8 text
hashes to LF in the builder, preregistration and runner; 19 focused tests and
the 1,104-test local suite pass, and all 12 push/PR hosted jobs passed.

## UART SYNC diagnostic — **54/54 cells PASS / restored** — 2026-12-02

Two matched 80 MHz serial-only ESP8266 images build and pass image validation:
[115200 receipt](../evidence/build/uart-sync-diagnostic-0.1.0-115200.json) and
[460800 receipt](../evidence/build/uart-sync-diagnostic-0.1.0-460800.json).
The target has no Wi-Fi, PHY, receiver, or transmitter APIs. The balanced
54-cell/324-exchange host run, frozen plan builder, source hash checks, and
exact-image recovery path are implemented. The expected 8N1 response slopes,
±20% tolerance, and per-board and combined software-clock budgets are fixed in
the [active continuation](../research/active-continuation-20261130.md). Its
diagnostic-image clock maps do not qualify another firmware session after a
reset. The full post-fix local suite passes 1,106 tests; both target builds and
focused diagnostic, receipt-provenance and runner tests passed. Exact-head commit
`5fc9cd3` passed all 12 push/PR hosted jobs. A fresh status-only preflight
passed at 23:12:10 UTC: fingerprint-matched A/COM21 RAWBURST 0.1.3, B/COM24
stopped TX 0.1.18, and C/COM12 RAWBURST 0.1.5 were centered/stopped and radio-
off; COM28 was unmatched and unopened. The first immutable plan SHA-256 is
`29DDC9586EA49D6336C316EDDBDF3AB4A42A094BE579E00A0D7FDE44E97439C1`, seed
`1108897813`; its exact-head evidence commit
`a445bf3` passed all six push/PR workflow runs (12 jobs).

The first execution stopped at Board A / 115200 before any scheduled exchange.
Its serial-only image flash/readback passed, then the host timed out waiting
for `INFO` while skipping garbled non-ASCII boot output. The
[run receipt](../evidence/physical/uart-sync-diagnostic-20261201/run-20261201T2312Z/run.json)
records zero cells, `capture_started=false`, `target_tx_commands_sent=false`,
and `rf_stimulus_used=false`. Independent analysis is
[`INCOMPLETE`](../evidence/physical/uart-sync-diagnostic-20261201/run-20261201T2312Z/analysis.json);
acquisition integrity is `INCONCLUSIVE`, and serialization and clock-map gates
are `NOT-RUN`. A host retry gap is the leading defect: `_query_info` has a
three-probe loop, but the first `_read_line` timeout escapes. The boot-output
interpretation is plausible but not proven because raw bytes were not retained.

Restoration is **PASS**: Board A's exact RAWBURST 0.1.3 image was reflashed and
read back at its pinned SHA-256; Boards B and C were not flashed and their
original image readbacks passed. All three final original-profile radio-off
checks and the fresh postflight passed. See the
[installation](../evidence/physical/uart-sync-diagnostic-20261201/run-20261201T2312Z/installation.json),
[restoration](../evidence/physical/uart-sync-diagnostic-20261201/run-20261201T2312Z/restoration.json),
and [postflight](../evidence/physical/uart-sync-diagnostic-20261201/run-20261201T2312Z/postflight/collection.json).
The bounded host INFO retry and fake-serial regressions are implemented and
qualified on `54ac900`: three probes maximum with fixed 100 ms backoff, and
per-attempt timeout/identity outcomes are retained. Focused runner tests pass
6/6; the full post-fix suite passes **1,106 tests in 122.430 s**, and compileall
and diff checks pass. All six exact-head push/PR workflows passed (12 jobs).
The separate successor plan
[`run-20261201T2350Z/preregistration.json`](../evidence/physical/uart-sync-diagnostic-20261201/run-20261201T2350Z/preregistration.json)
was frozen at SHA-256
`2BB5863005249601295E0F8EA1B4E44A35031A792088B10B7991F9A2F1A05C61`, seed
`3820491170`, against implementation head `54ac900`. Its fresh 23:49:55 UTC
status-only preflight fingerprint-matched A/COM21, B/COM24, and C/COM12 to the
expected original profiles and verified each radio-off; COM28 was unmatched
and unopened ([preflight collection](../evidence/physical/uart-sync-diagnostic-preflight-20261201T2349Z/collection.json)).
It was 22.7 seconds old at freeze and 15m38s old at execution start, within the
1,800-second run limit. Plan/preflight evidence commit `9555d8f` passed all six
exact-head push/PR workflows. The physical run passed **54/54 cells and 324/324
SYNC exchanges**; acquisition integrity, all 18 monotonic/±20% 8N1 serialization
checks, the diagnostic clock-map budget, and exact restoration passed. The
independent `analyze_run` replay exactly matched the committed analysis receipt.
Source association is `NOT-RUN`; the diagnostic itself sent no TX command,
started no capture, and used no RF stimulus.

Across three randomized blocks, median observed slopes were A/B/C 84,988 /
86,776 / 87,070 ns/byte at 115200 baud (expected 86,806), and 22,652 / 21,361 /
21,476 ns/byte at 460800 baud (expected 21,701). For 9-byte/460800 diagnostic
clock maps, uncertainties were A 1.187 ms, B 0.973 ms, and C 0.964 ms; combined
B+A was 2.160 ms and B+C 1.936 ms, all within their fixed budgets. These are
host-visible serial and diagnostic-image software-clock results, not RF/sample
clock calibration; firmware restoration resets the clock mapping.

The [run receipt](../evidence/physical/uart-sync-diagnostic-20261201/run-20261201T2350Z/run.json)
SHA-256 is `D8379F61099C1D3BF8FCFD60505715116F258377F33922FDCE1B916569A8C2C0`;
the [analysis](../evidence/physical/uart-sync-diagnostic-20261201/run-20261201T2350Z/analysis.json)
is `867CC40ED831EE66B17F0BCA290E11950DF0BE6F438EE714E093045F28708DD3`;
the [restoration](../evidence/physical/uart-sync-diagnostic-20261201/run-20261201T2350Z/restoration.json)
is `1FF921DFCB24886313D068FFC2FABA41B4A619F9C7562DEC054F5565E398C086`;
and the [postflight](../evidence/physical/uart-sync-diagnostic-20261201/run-20261201T2350Z/postflight/collection.json)
is `000D14ACA595BFFCCDC40AD37B04CBCC1FBF838B15C4FDBCE5B9323F5E36B98B`. All
three exact original application images read back at their frozen hashes and
fresh postflight verified all three radio-off. The Pico is unused and its cable
is free; no S3 endpoint is in scope.

## RAW32 bank source-off smoke — first **FAIL**, corrected **PASS**, restored — 2026-12-01

The [16:07 frozen pre-run snapshot](../evidence/physical/raw32-bank-smoke-20261201/run-20261201T1607Z/preregistration.json)
was executed once at 16:14–16:16 UTC. It is immutable and must not be rerun.
The [run receipt](../evidence/physical/raw32-bank-smoke-20261201/run-20261201T1607Z/run.json)
is **FAIL** at the host's strict `BANKEND max_lateness_us` equality check,
after the target delivered its 32×64 bank. The prior app-image readback,
installation, payload/metadata integrity, row markers, and all-board final
radio-off receipts are recorded in the linked
[installation](../evidence/physical/raw32-bank-smoke-20261201/run-20261201T1607Z/installation.json),
[capture sidecar](../evidence/physical/raw32-bank-smoke-20261201/run-20261201T1607Z/capture/bank.bank.json),
and [restoration](../evidence/physical/raw32-bank-smoke-20261201/run-20261201T1607Z/restoration.json).
The exact Board C application image was restored and read back. No `TX START`
command or controlled source event was sent; ambient RF was not measured.

The [dated report](../research/raw32-bank-smoke-20261201.md) explains that
firmware wait-release lateness and the later metadata-start timestamp are
distinct CPU-local checkpoints. The old parser did not preserve the consumed
`BANKEND` line, so its numeric firmware value is unrecoverable. A host-side
correction now retains the raw line and rows before validating, applies fixed
1,000 µs bounds and the checkpoint ordering, and reports final radio-off from
the restoration receipt. Fresh status-only A/B/C identification and safe-off
passed at 16:33:57 UTC; the collection is
[here](../evidence/physical/raw32-bank-preflight-20261201T1633Z/collection.json).
The distinct successor plan and its physical outcome are recorded below. No
sample-clock, RF-timing, source-association or calibration claim follows from
the first run.

## Corrected RAW32 bank source-off smoke — **PASS / restored** — 2026-12-01 16:47 UTC

The new [one-shot plan](../evidence/physical/raw32-bank-smoke-20261201/run-20261201T1633Z-corrected/preregistration.json),
SHA-256 `5841DB08449286624E457CDE8BB02C07850570BB2C616E9B7F3D8502D8E9642B`,
was executed only after its source commit `56df5b1` passed all 12 hosted
push/PR jobs. The [run](../evidence/physical/raw32-bank-smoke-20261201/run-20261201T1633Z-corrected/run.json),
[capture sidecar](../evidence/physical/raw32-bank-smoke-20261201/run-20261201T1633Z-corrected/capture/bank.bank.json),
[installation](../evidence/physical/raw32-bank-smoke-20261201/run-20261201T1633Z-corrected/installation.json),
and [restoration](../evidence/physical/raw32-bank-smoke-20261201/run-20261201T1633Z-corrected/restoration.json)
receipts all pass. All 32×64 rows pass status/count, prefill-marker, metadata
and payload CRC, guard/outside, lease and receiver-off gates. The firmware
wait-release lateness maximum is 17 µs; the later metadata-start maximum is
33 µs. Row starts are 10–33 µs late; inter-row intervals are 2,178–2,206 µs,
median 2,200 µs. These describe one CPU-local schedule, not RF edges or a
calibrated sample clock.

The exact Board C 0.1.5 app image read back after restoration; fresh A/B/C
radio-off checks passed. No `TX START` command or controlled source event was
sent; ambient RF was not measured. The raw payload, metadata, full hashes, heap
figures and independent recomputation are in the
[dated report](../research/raw32-bank-smoke-20261201.md). The experiment
establishes finite bank execution and acquisition integrity only; source
association and sample semantics remain **NOT-RUN**.

The independent standard-library [verifier](../tools/verify_raw32_bank_smoke.py)
passed 33 checks on the saved plan, receipts and binary data. Its separate
[receipt](../evidence/physical/raw32-bank-smoke-20261201/run-20261201T1633Z-corrected/independent-verification.json)
hashes to `79D527058B9A4831A583F863405569E27BEE85D1E248E1C7F8673864BCD56E06`.
The four synthetic verifier tests pass, and the full suite passes 1,013 tests;
compileall and diff checks pass.

## TX 0.1.21 source-state screen — 2026-12-01

The frozen 18-row Board C RAW32 screen completed with runner execution,
source-state controls, corrected acquisition integrity, fixed q detector and
exact app-image restoration all **PASS**. The primary `q=0.16` rule separates
all six source-off and six ARM-only gate-off rows from all six bounded-active
rows. The first analyzer output remains preserved as a precision-related
acquisition-integrity **FAIL** / sample-domain **INCONCLUSIVE**; the explicitly
versioned post-run float64 correction leaves the metric, threshold and raw
evidence unchanged. See the [dated result](../research/tx021-source-state-results-20261201.md),
[corrected analysis](../evidence/physical/tx021-source-state-20261201/run-20261201T112958Z-AE1BF552D4F254B4/analysis.json),
[initial analysis](../evidence/physical/tx021-source-state-20261201/run-20261201T112958Z-AE1BF552D4F254B4/analysis-initial-float32-precision-failure.json),
[run order](../evidence/physical/tx021-source-state-20261201/run-20261201T112958Z-AE1BF552D4F254B4/run-order.json),
and [restoration](../evidence/physical/tx021-source-state-20261201/run-20261201T112958Z-AE1BF552D4F254B4/restoration.json).
ARM-only is PHY-prepared gate-off, not verified RF-off. No RF calibration,
absolute output or generic complex-I/Q claim follows.

## TX021 RAW32 microblock reanalysis — 2026-12-01

The offline integrity-bound reanalysis verified the frozen TX021 plan,
completed run-order, final original analysis, and all 18 RAW32 payload/sidecar
hashes and row bindings before computing signed-10 `q` in contiguous,
non-overlapping windows of 32, 64, 128, and 256 samples. The six complete
scheduled captures per condition remain the replication units. Integrity is
**PASS**; scientific disposition is **DESCRIPTIVE_ONLY**. No `q=0.16`
short-window classifications, threshold fit, individual-window source claim,
chip recovery, or sample-rate conversion was made. The ARM-only condition is
still PHY-prepared gate-off, not an RF-off sham.

The capture-level medians of within-capture window medians remain similar for
the tested sizes. At 32 samples, source-off / ARM-only / bounded-active are
0.007695 / 0.006911 / 0.622176; at 64 they are 0.007776 / 0.006915 / 0.622925.
The result retains 64 samples only as a candidate for compile-only geometry
and memory study. It does not qualify a sparse bank or physical code recovery.
See the [dated result](../research/tx021-raw32-microblock-reanalysis-20261201.md)
and [hash-linked derived receipt](../evidence/derived/raw32-microblocks-tx021-20261201.json),
SHA-256 `EBD9A5455F1FCE9B1332A32E629DEBB2DD65F67D545F558D08855395CA19C1E4`.
Independent reproduction matched the receipt hash exactly; the focused suite
passes 7/7 and full local suite passes 936 tests. No hardware or serial port was
used.

## RAW32 finite snapshot bank — target build — 2026-12-01

The isolated `BANK32-0.1.0` target implements a fixed 32×64-word bank at 80 MHz
/ 115200 baud. It writes each capture directly into its final slot in the
existing 2,048-word saved array, using 512 bytes of metadata. `BANK PREPARE`
performs full hardware-buffer prefill/readback and starts a 1.5 s lease;
`BANK GO` consumes a nonce once. Row status, 64 changed words, guard, outside
region, 1,000 µs device-schedule lateness, the 8 s receiver lease, explicit
abort and full final/error `radioOff()` are enforced. RX is off before binary
delivery.

Target compilation, image-header validation and static map checks pass. The
runtime's `.bss` grows by exactly 512 bytes; protocol `.rodata` adds 1,260
bytes and is reported separately. Runtime heap, row cadence, target execution
and physical behavior remain **NOT-RUN**. The host tool adds strict binary
checks and final INFO radio-off verification; 13 fake-serial cases pass. The
exact [runtime build receipt](../evidence/build/rawburst-bank-runtime-0.1.0-20261201.json),
[map receipt](../evidence/build/rawburst-bank-runtime-0.1.0-map-20261201.json),
[specimen](../specimens/rawburst019bankruntime/README.md) and
[experiment status](../research/rawburst-snapshot-bank-design-20261201.md)
retain the limits and next gates. First physical operation after hosted
qualification and fresh device identification is a source-off bank smoke;
active source comparison is not frozen.

The 32×64 geometry ends at +69.2 ms under the local CPU schedule. The q64
template score `r ≥ 0.65` remains exploratory: no TX021 capture labels the four
toneburst pulses and the conditional synthetic null contains counterexamples.
Neither `micros()` nor host command times establish RF timing or a shared
sample clock. Do not apply the old 2,048-word `q=0.16` threshold to short rows.

## Training-only complex ASK replay — exploratory — 2026-12-01

The offline decoder fits period, complex mark/space direction, threshold and
phase drift from a fixed 0x55 preamble and 0xD3 sync; the remaining sequence,
payload and CRC are held out from those choices. Synthetic tests cover phase,
DC, CFO/drift, fractional start, symbol-rate error, noise, no-frame and CRC
corruption. On nine retained active/control pairs, the final source selected a
training candidate in all 18 captures but produced **0/9 active and 0/9 control
CRC-valid frames**. Candidate ordering was changed after the first replay and
the initial source hash was not captured, so this is **EXPLORATORY**, not a
held-out result. The fixed-profile E4 comparator remains a separate 9/9 active,
0/9 control result; generic complex-I/Q decoding was not established. See the
[replay chronology and exact hashes](../research/complex-ask-training-decoder-20261201.md)
and [implementation](../python/sdr8266/askiq_train.py).

## RAW32 bank smoke — superseded frozen pre-run snapshot — 2026-12-01 16:07 UTC

The new executor is locally qualified and the one-shot Board C smoke plan is
**NOT-RUN**. The frozen plan
[`preregistration.json`](../evidence/physical/raw32-bank-smoke-20261201/run-20261201T1607Z/preregistration.json)
hashes to `38BA1DA20B75918A6BE97E0B3EF72275C9C429F406C0C6DEDDC08D44AD1E61CC`.
It pins a single 32×64 bank capture, makes no transmitter/source commands, and
requires exact Board C app restore plus all-board final safe-off after any
target flash attempt.

Fresh status-only identity and safe-off preflight passed at 15:59:21 UTC for
Board A/COM21, Board B/COM24 and Board C/COM12. A and C reported their expected
centered RAWBURST profiles; B reported stopped TX 0.1.18 with shutdown checks
passing. Unmatched COM28 was not opened. See the
[collection](../evidence/physical/raw32-bank-preflight-20261201T1559Z/collection.json).
The host suite passes 1,004 tests, including 12 focused smoke-runner fault
tests. The target rebuild/map, compileall, CLI help and diff checks pass.
Hosted checks are pending a commit containing the cross-platform esptool fix,
executor, plan, preflight and refreshed build receipts. No target flash or
capture had started at this pre-run snapshot.

## RAW32 bank source-off smoke — first target execution — 2026-12-01 16:16 UTC

The frozen plan ran once on Board C. BANK32 install/profile, dynamic heap,
one-shot 32-row capture, metadata/payload length and CRCs, row status/count,
marker and 1,000 µs metadata-start bounds all passed. The host then failed the
run at `BANKEND max_lateness_us differs from the host row-metadata calculation`.
The payload and metadata are retained with SHA-256
`9D3BEB827385E7DF5D29B7B1E29AB77B1A98C3AE5D5D0C7134B62E86ADF8D56D` and
`479F9F3DBE7CFE51507B329CC9D4C33FB8987D103EC367B2921E4FDDF239FDFB`.
Restoration to the exact Board C 0.1.5 app image and final A/B/C radio-off
checks passed. No `TX START` command or controlled source event was sent;
ambient RF was not measured.

The mismatch was a host definition error: firmware measures schedule-release
lateness before guard/register setup, while metadata records a later timestamp
just before the capture pulse. The BANKEND wire line was consumed but not saved
before the old parser raised; its numeric field cannot be reconstructed. The
host now records wire line/rows first and validates the two local timing
measurements independently within the same fixed 1,000 µs limit. The first
plan/capture remain immutable and **FAIL**; a new preflight and successor plan
are required. See the [attempt and correction record](../research/raw32-bank-smoke-20261201.md).

## RAW32 bank target preflight — status-only — 2026-12-01 15:29 UTC

Fresh enumeration fingerprint-mapped A/B/C to their recorded ESP8266 bridge
identities. Board A reports RAWBURST 0.1.3 / 80 MHz / 115200, B reports TX
0.1.18 stopped, and C reports RAWBURST 0.1.5 / 160 MHz / 460800. Status and
safe-off checks passed for all three. The unmatched CH340 candidate COM28 was
not opened. No capture or RF stimulus occurred; this is not a bank execution
result. See the [collection receipt](../evidence/physical/raw32-bank-preflight-20261201T1529Z/collection.json)
and individual Board A/B/C receipts in that directory.

## TX022 matched A/C screen — completed 2026-12-01

The frozen 24-capture matched A/C experiment passed the fixed q=0.16 screen on
each receiver: four bounded-active rows above threshold and all eight controls
at or below threshold per board. Acquisition integrity, source-state checks,
installation, exact A/B/C application-image readback, and final radio-off
checks passed. The 12 paired A/C condition classifications agreed with no
mismatches. Eight 30 ms channel-1 source windows were operator-started (240 ms
maximum commanded active time). ARM-only is PHY-prepared gate-off, not verified
RF-off; sample clock and absolute RF interpretation remain uncalibrated.

The frozen standalone independent verifier first failed because it looked up
TX021 row helpers on the wrong module. The plan and pinned verifier source text
stayed unchanged; plan source hashes normalize line endings. A postrun
compatibility driver binds the helpers from `python/sdr8266/tx021analysis.py`
in memory and then runs the unchanged
verifier. The [context receipt](../evidence/physical/tx022-matched-receivers-20261201/run-20261201T131820Z-1C0D9C4D483F6CBE/verification-context.json)
preserves the original `AttributeError` and hashes. The supplemental
standard-library RAW32 hash/CRC/q check passes all 24 captures; source-state,
identity, campaign-binding and restoration checks reuse pinned TX021
validators. See the [dated result](../research/tx022-matched-receivers-results-20261201.md),
[plan](../evidence/physical/tx022-matched-receivers-20261201/run-20261201T131820Z-1C0D9C4D483F6CBE/preregistration.json),
[run order](../evidence/physical/tx022-matched-receivers-20261201/run-20261201T131820Z-1C0D9C4D483F6CBE/run-order.json),
[restoration](../evidence/physical/tx022-matched-receivers-20261201/run-20261201T131820Z-1C0D9C4D483F6CBE/restoration.json),
[analysis](../evidence/physical/tx022-matched-receivers-20261201/run-20261201T131820Z-1C0D9C4D483F6CBE/analysis.json),
and [independent verification](../evidence/physical/tx022-matched-receivers-20261201/run-20261201T131820Z-1C0D9C4D483F6CBE/independent-verification.json).

The postrun bridge adds one focused unit test. The full local suite passes
**929 tests in 69.0 seconds**; `compileall` and `git diff --check` pass.

The offline fixed-window reanalysis is complete. The next direction is a
source/lifecycle review and, if its memory and timing design remains viable, a
compile-only sparse RAWBURST geometry candidate. Existing capture is one-shot
and turns the receiver off before payload transfer; no runtime bank or
physical code capture is qualified yet. The original `q=0.16` threshold is not
qualified for shorter windows.

## TX022 matched A/C screen — implementation review and earlier preflight (superseded)

TX022 carries the fixed q=0.16 screen from the completed Board C result to a
prospective Board A receiver and same-session Board C replication. Its
preregistered design uses 24 captures and eight bounded 30 ms channel-1
windows, with per-receiver dispositions and no pooling. The paired comparison
is supplemental. The independent verifier recomputes signed-10-bit RAW32
hash/CRC/q with standard-library arithmetic; source-state and restoration
validation reuse the pinned TX021 validators. A persistent exclusive claim
blocks concurrent or replayed use of one frozen plan before any device
operation. The full local suite passes **928 tests**; 22 focused campaign/TX022
tests, compileall, whitespace checks and CLI help pass. This revision still
needs full hosted qualification. TX022 remains **NOT-FROZEN / NOT-RUN**.

The 12:12:38 UTC status-only preflight found A/COM21 on RAWBURST 0.1.3 at
80 MHz / 115200, B/COM24 on stopped TX 0.1.18, and C/COM12 on RAWBURST 0.1.5
at 160 MHz / 460800; all were radio-off. This receipt is for identification
history only and is too old to freeze a TX022 plan. Collect a fresh
fingerprinted preflight after hosted checks pass. See the
[design](../research/tx022-matched-receivers-design-20261201.md),
[prior-art metastudy](../research/tx022-prior-art-metastudy-20261201.md), and
[status receipt](../evidence/physical/tx022-matched-receivers-20261201/preflight-20261201T1213Z/collection.json).

## Pinned `ram_rxiq_get_mis` ABI audit — 2026-12-01

The host-only audit passes against the exact default `NONOSDK22x_190703`
`libphy.a` hash. It verifies static callback, table-slot and conditional caller
shape, plus the absence of a named direct callback invocation in the RX source.
The source meanings of arguments/output and ordinary-path reachability remain
**INCONCLUSIVE**; this is not a linked-image call-graph proof and the callback
was not invoked. See the [machine receipt](../evidence/offline/rx-iq-get-mis-abi-audit-20261201.json),
[pinned audit tool](../tools/audit_ram_rxiq_get_mis_abi.py), and
[focused tests](../tests/test_ram_rxiq_get_mis_abi_audit.py).

## Current ESP8266 RAW32 batch — 2026-11-30

The six-capture A/C matched-receiver RAW32 experiment passed capture integrity,
source-stop and radio-off gates. It found 0/2,048 matches to the prefilled
`0x5AA` upper-12-bit sentinel per capture; all upper-12 values were `0x003`.
No source-off sham was run, so source attribution is **NOT-QUALIFIED**. The
frozen restoration runner's Board A result **FAIL** is retained; a separate
recovery restored the exact image, recorded the host INFO probe baud honestly,
and passed independent verification. The detailed
[batch report](../research/raw32-matched-receiver-batch-20261130.md) links the
preregistration, six raw captures, analysis, independent integrity check,
failed restoration and verified recovery. All boards ended radio off.

## RAW32 0.1.9 continuation — 2026-12-01

Attempt 3 of the earlier READY/GO workflow remains **FAIL / NOT-ANALYZED** as
a schedule: one C/B1 bounded-active record passed strict replay and source-stop
gates, then a host predicate rejected its valid active marker and accepted
0/16 rows. Exact A/C image restoration and final A/B/C radio-off checks passed.
Its constant lower-20 code record does not establish RF absence. Preserve the
[immutable result](../evidence/physical/rawburst-0.1.9-ready-go-20261201/attempt-03/results.md)
and [spectrum report](../evidence/physical/rawburst-0.1.9-ready-go-20261201/attempt-03/run/capture-01-C-b1-bounded-active.spectrum.json).

The corrected single-Board-C acquisition diagnostic later completed 8/8 on
the separate `rawburst-0.1.9-acqdiag-20261201/attempt-03/` path. Acquisition
integrity, four bounded 30 ms source windows, protocol rejection probes, exact
C 0.1.5 app-image restoration and final A/B/C radio-off checks passed. Its two
centered active/off ratios were 8.1108 and 52.6146; exploratory RX +12 ratios
were 102.7373 and 152.0727. Independent standard-library replay reproduced
all metrics exactly. This remains one-receiver, two-pair code-domain evidence;
it does not establish calibrated RF output, sample rate, exact overlap or
generic complex-I/Q semantics. See the
[physical report](RX-PHYSICAL-TEST.md#rawburst-019-board-c-acquisition-diagnostic--completed-2026-12-01),
[dated research record](../research/rawburst019-ready-go-20261201.md), and
[specimen workflow](../specimens/rawburst019/README.md).

The matched Board A/C RAW32 0.1.9 v2 run completed 8/8 captures with four
bounded 30 ms commanded source events. Acquisition integrity, source start/gate/
stop, negative protocol probes, exact C restoration, and final A/B/C radio-off
gates passed. Its fixed per-pair code-RMS screen is **FAIL**: A-P1, C-P1 and
A-P2 passed; C-P2 was exactly constant, giving zero mean-removed RMS against a
0.00478317 source-off control. This scientific failure remains unchanged. The
[run-order receipt](../evidence/physical/rawburst-0.1.9-acqdiag-v2-20261201/run-20261201T061813Z-A0F0EC92CB/run/run-order.json),
[analysis](../evidence/physical/rawburst-0.1.9-acqdiag-v2-20261201/run-20261201T061813Z-A0F0EC92CB/run/analysis.json),
[independent verification](../evidence/physical/rawburst-0.1.9-acqdiag-v2-20261201/run-20261201T061813Z-A0F0EC92CB/run/independent-verification.json),
and [restoration](../evidence/physical/rawburst-0.1.9-acqdiag-v2-20261201/run-20261201T061813Z-A0F0EC92CB/restoration.json)
preserve the raw payloads and exact image readback. Independent replay matched
all primary metrics with maximum difference `0.0`.

The separate four-window persistence replay found five constant lower-20 words
in every 512-sample segment of C-P2 active capture, while the paired source-off
record varied in all four. A new hash-checked post-hoc corpus audit replays 122
RAW32/CAP20 captures across six ledgers. All decoded signed-10 component codes
lie within `[-256,255]`; 8/8 accepted RAW32 active captures and 28/28 matched
CAP20 source-on rows contain at least one component at `-256` or `+255`, versus
0/8 and 0/28 fully stopped controls. Two valid-but-unaccepted partial records
also hit the inner boundary. Historical ASK32/ASK63 rows hit it 12/12 each;
OOK gate-off symbols hit it 23/24, but those are symbols within an active frame,
not continuous no-tone shams. The origin of the code boundary remains unknown;
this does not establish clipping, calibrated RF output or I/Q semantics. See
the [corpus audit](../research/rawburst019-endpoint-corpus-20261201.md) and
[machine receipt](../evidence/derived/rawburst019-endpoint-corpus-20261201T0826Z.json).

The Board C fresh-open/persistent-open comparison is complete, with the result
and limits above. Its source-attribution and acquisition-integrity gates remain
separate from calibrated interpretation. The next physical candidate is a
separately preregistered Board B armed-but-never-started condition; it is not
part of the completed crossover. A new TX 0.1.21 target build now records its
ARM-time tone-register snapshot and clock-disable call, but has not been flashed
or used on hardware. The clock API has no independent readback. See the
[active continuation](../research/active-continuation-20261130.md) for current
qualification and device state. S3 and Pico/ESP8285 endpoints remain outside
this continuation.

## Specific tests
For serial: deterministic bytes and checksum, throughput, drops, reconnect and framing corruption. For I/Q: synthetic known tone and sign/order test, sample cadence and gap evidence, PSD/noise/DC/image estimates, distinguish calibrated from relative values. For DSP: independent analytic/oracle fixtures, frequency/phase conventions, error/quality/latency metrics and negative cases. For audio: WAV rate/format, waveform alignment, fidelity, duration, gaps and conservative playback levels. For links: independent frame identity and conditional-vs-whole-stream error semantics. Owner authorization permits bounded custom experiments only at low power in the 2.4 GHz ISM band; use a tested fail-closed controller. A peer ESP8266 may provide functional detection/relative comparison for those tests. Calibrated EIRP, spectral-mask or regulatory-compliance claims require independent calibrated RF measurement and remain NOT-RUN until supplied.

## Initial catalogue

The first campaign implementation is in Draft/HOLD. Qualification is deliberately split by evidence class.

| Specimen | Mission | Source / artifact | Native | Target build | Physical | Notes |
|---|---|---|---|---|---|---|
| Foundation diagnostic 0.1.1 | #2 | [firmware](../specimens/foundation), [build receipt](../evidence/build/foundation-0.1.1.json) | PASS | PASS | PASS on A and B before experimental installs | CH340 framing/goodput measured through 460800 on both; Board B also passes 921600 8N2; higher-rate failures retained |
| Foundation diagnostic 0.1.3 DSPBENCH | #2/#4/#8 | [firmware](../specimens/foundation), [build receipt](../evidence/build/foundation-0.1.3.json), [physical report](COMPUTE-PHYSICAL-TEST.md), [A/B receipts](../evidence/physical/compute) | PASS for host result validation and target bounds check | PASS, 80 MHz ESP8266 target | PASS on A and B; firmware declares radio off | Same 17-tap, 256-output scalar FIR: 12.378× median cycle ratio for Q15 vs float; 0.354 LSB RMS / 0.963 LSB peak difference. Not a whole-modem benchmark |
| IQ_EST receiver candidate 0.1.1 | #3 | [firmware](../specimens/rx), [build receipt](../evidence/build/rx-iqest-0.1.1.json), [earlier A/B replication](RX-PHYSICAL-TEST.md) | PASS for decoder/replay tests | PASS | PASS for finite owned AP captures; source-specific response remains INCONCLUSIVE | Superseded by the longer 0.1.3 response screen below; not a raw ADC stream |
| IQ_EST receiver candidate 0.1.3 | #3 | [firmware](../specimens/rx), [build receipt](../evidence/build/rx-iqest-0.1.3.json), [Board A screen](../evidence/physical/rx/board-a-ap-channel-response-20261128T0926Z.response.json), [Board B role reversal](../evidence/physical/rx/board-b-ap-channel-response-20261128T0931Z.response.json), [test report](RX-PHYSICAL-TEST.md) | PASS for framing, parser and replay fixtures | PASS | PASS for all 32 bounded captures and 2,048 total valid 64-record frames; INCONCLUSIVE for source-specific response | Each 4,096-result `k=12` capture: 64/64 frames; zero CRC/gaps; 8,542 cycles/result (9,365.488 results/s). E4 and I/Q relative indices do not show consistent on-channel response; no calibrated sensitivity, bandwidth or absolute amplitude claim |
| IQ_EST receiver candidate 0.1.4 | #3 | [firmware](../specimens/rx), [build receipt](../evidence/build/rx-iqest-0.1.4.json), [Board A paired E4 screen](../evidence/physical/rx/board-a-rx014-e4-response-20261128T1029Z.response.json), [periodicity analysis](../evidence/physical/rx/board-a-rx014-e4-response-20261128T1029Z.e4-periodicity.json), [test report](RX-PHYSICAL-TEST.md) | PASS for paired-frame parser, E4 sidecar and replay tests | PASS | PASS for 16 bounded physical captures and 2,048 valid paired IQ/E4 frames; INCONCLUSIVE for source-specific response | Each 4,096-result capture: 64 IQ + 64 E4 frames, 1,024 E4 words at stride 4, 9,380.863 IQ results/s and 2,345.216 E4 readings/s; zero CRC/gaps; 8/8 source stops. E4 register values are raw and uncalibrated |
| Owned standard-Wi-Fi AP fixture 0.1.1 | #3 | [firmware](../specimens/ap-fixture), [build receipt](../evidence/build/ap-fixture-0.1.1.json), [source status receipts](../evidence/physical/rx-source) | PASS for host controller tests | PASS | PASS on Board B for acknowledged start/stop and startup/post-session radio-off | Hidden open channel 13 SoftAP beacon only; 10-second bound; 0 dBm SDK setting, not calibrated EIRP; no user payload |
| Owned standard-Wi-Fi AP fixture 0.1.2 | #3/#7 | [firmware](../specimens/ap-fixture), [build receipt](../evidence/build/ap-fixture-0.1.2.json), [physical session and timeout receipts](../evidence/physical/rx-source) | PASS for host controller tests | PASS | PASS for startup-off, AP start, UART-held 24 s session, explicit stop, and 30 s firmware timeout/readback | Hidden open channel 13 SoftAP beacon only; 30-second firmware bound; 0 dBm SDK setting, not calibrated EIRP; no user payload |
| Owned standard-Wi-Fi AP fixture 0.1.4 | #3 | [firmware](../specimens/ap-fixture), [build receipt](../evidence/build/ap-fixture-0.1.4.json), [one-second session receipt](../evidence/physical/rx-source/board-b-ap-fixture-0.1.4-one-second-session-20261128T0919Z.json), [A/B response screens](RX-PHYSICAL-TEST.md) | PASS | PASS | PASS for startup-off, 1.023 s bounded session, explicit stop/readback, and use in 32 captures | 16-session/60-second aggregate per-boot budget; 30-second session timeout; 0 dBm SDK setting is not calibrated EIRP |
| Offline DSP laboratory | #4 | [Python implementation](../python/sdr8266/dsp.py), [independent impairment runner](../tools/qualify_dsp_impairments.py), [independent receipt](../evidence/dsp/impairment-qualification.json), [quality report](DSP-QUALIFICATION.md), [CF32/WAV fixtures](../research/fixtures/dsp-independent), [ESP8266 FIR comparison](COMPUTE-PHYSICAL-TEST.md) | PASS for 23 independent analytic recovery gates and deterministic host fixtures | N/A | PASS for embedded FIR timing/equivalence; physical RF quality and full embedded demodulation NOT-RUN | DC mean correction is measurement-only for zero-IF AM/NFM; clipping, phase-jump and gap cases remain measurement-only. No RF or board used by the offline qualification |
| Fixed native test-tone TX 0.1.1 | #5 | [firmware](../specimens/tx), [build receipt](../evidence/build/tx-toneburst-0.1.1.json), [Board A and reversed Board B comparisons](TX-PHYSICAL-TEST.md), [timed capture and E4 analyses](../evidence/physical/tx/board-a-rx014-board-b-toneburst-window-ch1-20261128T1125Z.comparison.json), [balanced 50 MHz channel analysis](../evidence/physical/tx/board-a-rx014-board-b-toneburst-balanced-farchannel-20261128T1206Z.analysis.json), [channel-1 spectrum receipt](../evidence/physical/tx/board-a-rx014-board-b-toneburst-balanced-farchannel-20261128T1206Z-01-ch1-active-01.cf32.analysis.json), [channel-11 spectrum receipt](../evidence/physical/tx/board-a-rx014-board-b-toneburst-balanced-farchannel-20261128T1206Z-02-ch11-active-01.cf32.analysis.json), [prior balanced 25 MHz channel analysis](../evidence/physical/tx/board-a-rx014-board-b-toneburst-alternating-order-20261128T1151Z.analysis.json), [active-gate stop](../evidence/physical/tx/board-b-active-estop-followup-20261128T1005Z.json) | PASS for host interlock, sample/channel controls, E4-analysis and stratified-channel-analysis tests | PASS | PASS for bounded relative peer-estimator response on both receiver boards and six shutdown checks in the latest screen; source-correlated complex baseband feature observed on channel 1, while receiver selectivity remains INCONCLUSIVE | Balanced 1/11/11/1/1/11 screen: channel-1 pooled worst-case ratio 16.071×, channel-11 0.665×; pairwise far-channel results varied 0.954×–2.480×. Channel-1 active spectra show peaks at 7.18–7.48 kHz (302 Hz span); matched off baselines and channel-11 active spectra peak at/near DC. The 1 ms E4 analysis found one 65.0–66.0 ms above-baseline segment per channel-1 active capture and no 5 ms-or-longer segment in channel-11 captures; this does not resolve the four gates. IQ_EST/E4 are uncalibrated; no independent absolute RF frequency, power, spectrum, occupied-bandwidth or compliance measurement |
| Fixed native long-code TX 0.1.14 | #5 | [firmware](../specimens/tx), [build receipt](../evidence/build/tx-fixed-2412-0.1.14.json), [image](../dist/tx-0.1.14/sdr8266-tx-fixed-2412-0.1.14.bin), [physical report](TX-PHYSICAL-TEST.md#fixed-31-chip-long-code-ask-pilot--2026-11-29), [`k=11` repeatability replays](../evidence/physical/link) | PASS for fail-closed controller, parameterized replay/hash validation, timing-tolerance controls and 191 host tests | PASS, pinned ESP8266 build | PASS for bounded schedule and shutdown 8/8; PASS for known-code relative E4 detection 3/3 at `k=11`; complex-I/Q 0/3 | 31-chip ASK at channel 1 / 2412 MHz, 3.1 s active schedule / 3.3 s gate deadline; `k=12` E4 detection 2/5, `k=11` 3/3; ASK/APWR raw controls uncalibrated; RF calibration NOT-RUN |
| Fixed two-level ASK profile set TX 0.1.16 | #5/#6 | [firmware](../specimens/tx), [build receipt](../evidence/build/tx-fixed-2412-0.1.16.json), [image](../dist/tx-0.1.16/sdr8266-tx-fixed-2412-0.1.16.bin), [physical report](TX-PHYSICAL-TEST.md#fixed-40-bit-ask-frame--2026-11-29), [role-reversed `k=10` comparison](../evidence/physical/link/board-a-profile-0-to-board-b-reversed-k10-20261129T0345Z.ask-link.json), [profile replays](../evidence/physical/link) | PASS for guarded fixed-profile controller, exact profile/CRC replay and one-sync-error qualified recovery; 200 host tests | PASS, pinned ESP8266 build; image SHA-256 `5EC14E3C03B3745C8FFF81F26B3EFCBF390B3797CAA23899C06C82DF83C69B34` | PASS for 24 bounded schedules and capture integrity; 22/24 active profile/CRC decodes, 0/24 radio-off baseline CRC passes, IQ magnitude 0/24; normal roles restored and radio-off | Three immutable five-byte profiles; only 40-bit, 33.33 bit/s, 1.2 s frames at channel 1 / 2412 MHz; no arbitrary payload, rate-margin or continuous-link claim; ASK/APWR and estimator scale uncalibrated |
| RX gain-mode comparison on fixed ASK profile 0 | #3/#5/#6 | [AGC physical receipt](../evidence/physical/link/board-b-profile-0-to-board-a-agc-k11-20261129T0416Z.ask-link.json), [fixed-gain repeat](../evidence/physical/link/board-b-profile-0-to-board-a-fixed-k11-20261129T042121Z.ask-link.json), [hash-checked replays](../evidence/physical/link), [report](TX-PHYSICAL-TEST.md#fixed-gain-versus-agc-profile-0-repeat--2026-11-29-04160422-utc) | PASS for six offline hash-checked capture replays | N/A | PASS for six bounded schedules and all 12 captures' integrity; fixed-gain E4 3/3, AGC E4 0/3, IQ magnitude 0/6; no radio-off CRC passes; final radio-off probes passed | Ordered three-pair same-profile comparison at `k=11`; AGC setting is a small setting-specific observation, not an AGC transfer or sensitivity qualification; ASK/APWR and estimator scale uncalibrated |
| Synthetic BPSK link | #6 | [offline qualification](../evidence/offline/transmission-link.json), [canonical CF32](../evidence/offline/transmission-link.cf32), [replay sidecar](../evidence/offline/transmission-link.cf32.json), [short-frame simulation](../evidence/offline/bpsk-sync-cfo-replay-20261128T131130Z.simulation.json), [short-frame replay](../evidence/offline/bpsk-sync-cfo-replay-20261128T131130Z.replay.json) | PASS for generated/replayed CRC-valid frames and explicit error accounting | N/A | NOT-RUN for physical BPSK | Synthetic CF32 only. BER uses CRC-valid compared payload bits; missing/CRC-failed frames count as frame errors and payload-bit erasures. A separate fixed ASK frame is physically decoded as documented below; this does not qualify physical BPSK |
| Windows workbench | #7 | [workbench](../tools/workbench.py), [CAP20 replay validator](../python/sdr8266/rawburst_replay.py), [receiver-only capture helper](../python/sdr8266/workbench_capture.py), [UI-state tests](../tests/test_workbench_ui_state.py), [CAP20 tests](../tests/test_rawburst_replay.py), [layout runner](../tools/qualify_workbench_layout.py), [hosted layout receipt](../evidence/ui/workbench-cap20-replay-ci-46315252565.json), [local layout receipt](../evidence/ui/workbench-cap20-replay-4d6e567.json), [physical GUI capture](../evidence/physical/rx/workbench-board-a-owned-ap-from-b-ch13-k12-20261128T072414878488Z.capture.json) | PASS for replay/DSP/finite GUI capture, direct CAP20 receipt/hash validation, 10 UI-state tests, 337 hosted tests and hosted geometry/replay-state qualification at 960×700 / 900×580; local geometry also passes at 1180×760 / 900×580 | N/A | PASS for finite receiver capture and replay integration; source active during capture is time-scoped by the external UART-held session receipt; signal-specific detection INCONCLUSIVE; continuous streaming NOT-RUN | Sample rate is marked assumed; unknown gaps/drop counts remain unknown; screenshot-level visual QA NOT-RUN |
| ESP8266 / ESP32-S3 comparison | #8 | [dossier](COMPARATIVE-INVESTIGATION.md), [comparison receipt](../evidence/comparison/esp8266-vs-esp32s3-20261128.json), [ESP8266 A/B FIR report](COMPUTE-PHYSICAL-TEST.md), [S3 FIR receipt](../evidence/physical/auxiliary/s3-dspbench-pair-20261130/results.json), [S3 receive journal](../research/esp32s3-sdr-rabbit-holes-20261130.md) | PASS for clean external I/Q conversion/replay and matched 17-tap FIR oracle checks | PASS for imported CF32 analysis; radio-off S3 FIR target run passed | PARTIAL: same-kernel cross-family compute is measured for one batch; calibrated same-stimulus RF and directly comparable memory remain NOT-RUN | ESP8266 estimator windows and S3 decimated IQ have different meanings; the FIR result is workload-specific, not general DSP throughput |
| Direct low-IF receiver candidate RX 0.1.15 | #3/#5/#6 | [firmware](../specimens/rx), [build](../evidence/build/rx-iqest-0.1.15.json), [image](../dist/sdr8266-rx-iqest-0.1.15.bin), [physical report](RX-PHYSICAL-TEST.md#direct-low-if-reconstruction-candidate--rx-0113-0115--2026-11-29), [arithmetic oracle](../tests/test_rx_lowif_math.py) | PASS for bounded CIC arithmetic/reference checks | PASS; pinned ESP8266 target image | INCONCLUSIVE for physical low-IF ASK reception: RX 0.1.15 decoded 0/2 fixed-gain and 0/2 AGC active frames at 100 kHz / D=256; captures and bounded source shutdown passed | RX 0.1.13's first 1/1 result was invalidated by a later-discovered CIC overflow; RX 0.1.15 cadence was about 983 output records/s. Separate legacy IQ_EST/E4 control decoded 2/2. Absolute RF sensitivity/bandwidth NOT-RUN |
| Synthetic RX low-IF reference model | #3/#4/#6 | [model](../research/lowif_model.py), [fixture tool](../tools/simulate_lowif.py), [CF32 fixture](../evidence/offline/lowif-model-profile0-100k-d256.cf32), [simulation receipt](../evidence/offline/lowif-model-profile0-100k-d256.simulation.json) | PASS: modeled fixed-frame CRC decode and 40 kHz residual-IF negative control | N/A | NOT-RUN; no hardware accessed or RF emitted | DERIVED/SIMULATED only; 1,464 CF32 outputs at 976.5625/s. Model verifies DSP path interoperation, not the analog radio or physical low-IF reception |
| Synthetic-versus-physical low-IF spectral comparison | #3/#4 | [analysis tool](../tools/compare_lowif_model_spectra.py), [hash-linked receipt](../evidence/offline/lowif-model-vs-physical-spectra-20261129.json) | PASS: model, analysis, capture, CF32 and sidecar hashes verified; spectral summaries computed | N/A | Re-analysis only; no hardware access or RF emission | DESCRIPTIVE_ONLY: synthetic magnitude energy is 92.3% below 1× symbol rate; RX 0.1.15 active median 10.9% and paired radio-off median 13.6%. Four physical pairs only; no cause or physical gate inferred |
| SP8ESA IQLIF arithmetic model and RX 0.1.16 D=15 physical screen | #3/#5/#6 | [independent arithmetic model](../research/sp8esa_iqlif_reference.py), [qualification receipt](../evidence/offline/sp8esa-iqlif-reference-20261129.json), [RX image](../dist/rx-0.1.16/sdr8266-rx-iqest-0.1.16.bin), [1,024-sample screen](../evidence/physical/link/board-b-to-board-a-lowif-d15-toneburst-20261129T161117Z.comparison.json), [512-sample repeat](../evidence/physical/link/board-b-to-board-a-lowif-d15-short-window-20261129T161249Z.comparison.json), [physical report](RX-PHYSICAL-TEST.md#d15-low-if-peer-contrast-and-cadence--2026-11-29-1611-1613-utc) | PASS for independent host arithmetic oracle and deterministic synthetic tests | PASS; pinned ESP8266 image built and write-verified on Board A | PASS for finite I/Q/E4 framing and repeated relative contrast; no low-IF frame decode | D=15 cadence 13.8–14.4k records/s; conservative active/source-off RMS contrast 7.70× across six pairs; all 144 IQ and 144 E4 frames valid. Source stop arrived after the fixed burst, so active-gate ESTOP NOT-RUN. ASK/APWR uncalibrated; RF power, frequency, spectrum, sensitivity, EIRP and compliance NOT-RUN |
| RX 0.1.16/0.1.17 matched D=15 clock comparison | #2/#3/#5/#8 | [RX 0.1.17 image](../dist/rx-0.1.17/sdr8266-rx-iqest-0.1.17.bin), [build receipt](../evidence/build/rx-iqest-0.1.17.json), [aggregate](../evidence/physical/link/board-b-to-board-a-lowif-d15-rx160-20261129T1636Z.comparison.json), [RX report](RX-PHYSICAL-TEST.md#matched-d15-80160-mhz-screen--2026-11-29-1635-1637-utc) | PASS for matched target configuration and capture integrity checks | PASS; separate 160 MHz ESP8266 target built, image validated, then Board A restored to 80 MHz | PASS for finite transport/cadence contrast; NOT-DEMONSTRATED low-IF frame decode | 1,024-output active median cadence 13.93k/s at 80 MHz and 25.32k/s at 160 MHz (1.82×). Each screen had 3 interleaved pairs, zero CRC/gaps/drops. Contrast increased from 21.00 to 35.47 dB in sequential tests; not causally attributed. Both radios off after restore |
| Raw-burst receiver target and SRAM layout gate | #2/#3/#8 | [firmware image](../dist/rawburst-0.1.0/sdr8266-rx-rawburst-0.1.0.bin), [build receipt](../evidence/build/rx-rawburst-0.1.0.json), [ELF layout receipt](../evidence/build/rawburst-memory-map.json), [independent repeated layout receipt](../evidence/build/rawburst-memory-map-repeat-20261129T1745Z.json), [fourth physical capture](../evidence/physical/rx/rawburst-board-a-active-04.cap20.capture.json), [±12 analysis](../evidence/physical/rx/rawburst-offset-scan-with-center-portable-20261129T1742Z.analysis.json), [multilevel analysis](../evidence/physical/rx/rawburst-offset-multilevel-fit-20261129T1752Z.analysis.json), [specimen instructions](../specimens/rawburst/README.md) | PASS for pinned ESP8266 target build, repeated static linked SRAM placement, CAP20 host decode and exact payload/integrity checks | PASS for 20 bounded 2,048-sample captures on Board A against Board B's controlled channel-1 toneburst; all CRC/count/guard/post-capture radio-off checks passed | PASS for finite snapshot integrity and the repeated ±12 sample-domain contrast; FAIL for the preregistered nine-level monotonicity/R² gate (R²=0.8063). Absolute sample rate/frequency/power, continuous DMA safety, sensitivity and bandwidth NOT-RUN | Fourth center payload took 576.21 ms request-to-payload (71.09 kbit/s effective payload including target capture/framing/host scheduling); trigger-to-DONE was 4,138 CPU cycles. ±12 delta 0.00061147 cycles/sample; post-hoc center-to-positive fit R²=0.9723, negative-and-center fit R²=0.3730. 40 MS/s is a replay assumption. Both boards restored to RX/TX firmware with radio off |
| ESP8266 rawburst 0.1.2/0.1.3 timing characterization | #3 | [0.1.3 firmware](../dist/rawburst-0.1.3/sdr8266-rx-rawburst-0.1.3.bin), [build receipt](../evidence/build/rx-rawburst-0.1.3.json), [full-range 0.1.2 analysis](../evidence/physical/rx/rawburst-cadence-20261130T0013Z/scan-analysis.json), [focused 0.1.3 plan/run/analysis](../evidence/physical/rx/rawburst-cadence-high-count-preregistration-20261130.json), [receipt-scope correction](../evidence/physical/rx/rawburst-cadence-high-count-20261130T0040Z/metadata-correction.json), [CCOUNT calibration](../evidence/physical/rx/board-a-rawburst-ccount-calibration-20261130T0033Z.json), [specimen instructions](../specimens/rawburst/README.md) | PASS for host framing, hash and cadence analysis; prior full-range gate remains FAIL | PASS for linked SRAM layout, image validation and hash-verified Board A 0.1.3 image | PASS for 24/24 full-range CAP20 integrity checks (0.1.2), with cadence FAIL; PASS for 25/25 focused high-count captures and its finite cadence gate (0.1.3) | High-count regression: 2.00390625 CCOUNT cycles/word, R²=0.9999631; CPU CCOUNT calibration 80.001407 MHz. Both are separate from RF sample-rate calibration; physical RF acquisition clock remains unmeasured. Conditional source gate budget only; exact capture-time gate and USB queue delay unavailable |
| ESPBoOm8266 RAW32/CAP20 host decoder and fixture | #3/#7 | [independent decoder](../python/sdr8266/rawburst.py), [conversion CLI](../tools/decode_rawburst.py), [fixture generator](../tools/generate_rawburst_fixture.py), [synthetic artifacts](../evidence/offline/rawburst-tone-256/fixture.json), [investigation note](ESPBOOM8266-RAWIQ.md) | PASS for signed-10-bit boundaries, encoding parity, byte counts and padding validation | N/A; source-clean host tools only | NOT-RUN for physical capture; no board accessed | The 256-sample synthetic 128 kHz tone is serialized in both formats; both decode to identical 2,048-byte CF32 (SHA-256 `5BA63A40A4F01AFDD536D9467BAB7F20D38B8D657175893B4DB9969D8E3328F3`). Rate is user supplied and continuity outside the payload is unknown |
| Auxiliary COM12-to-dual-S3 finite snapshot experiment | #6/#8 | [capture and analyzer](../tools/capture_aux_s3_pair.py), [counter-order receipt](../evidence/physical/auxiliary/s3-pair-counterbalanced-summary-20261129.json), [session 1](../evidence/physical/auxiliary/s3-pair-com12-com16-com27-20261129T2259Z/receipt.json), [session 2](../evidence/physical/auxiliary/s3-pair-com12-com16-com27-20261129T2312Z-reverse-order/receipt.json), [specimen journal](../research/additional-specimens-20261129.md) | PASS for exact snapshot framing/CRC, signed I/Q summary and fail-closed TX preflight tests | PASS for pinned WiDAC finite-snapshot image on COM16 and COM27; exact flash region hashes recorded | PASS for eight finite snapshots, COM12 frame-complete shutdown, and S3 idle postflight; INCONCLUSIVE for source attribution | Active/baseline native-code RMS ratios: COM16 3.618× and 87.939×; COM27 1.845× and 75.568×. Baselines changed 8.76×/10.68× between sessions. Native codes are uncalibrated; no continuous stream, RF level, spectrum, sensitivity, bandwidth or compliance claim |

| ESP32-S3 SDR prior-art survey | #8 | [source-linked survey](../research/esp32s3-sdr-prior-art-20261130.md), [additional-specimen record](../research/additional-specimens-20261129.md) | PASS for fixed-revision, license, toolchain and architecture review | N/A; source-only survey | NOT-RUN by the survey; separate local target tests are listed below | ESPARGOS ESP-SDR is a useful onboard raw-IQ/decimated USB reference; CSI, finite raw IQ, sparse-spectrum processing, USB IQ streaming and external-FPGA export are distinct paths. Upstream performance reports are not transferred to these boards |
| ESP-SDR S3 safe receive adaptation 0.1.0 | #8 | [specimen and build](../specimens/s3-rabbit-hole/README.md), [build receipt](../specimens/s3-rabbit-hole/artifacts/build-receipt.json), [image](../specimens/s3-rabbit-hole/artifacts/esp-sdr-s3-safe-rx-0.1.0.bin), [physical journal](../research/esp32s3-sdr-rabbit-holes-20261130.md), [physical evidence](../evidence/physical/auxiliary/s3-rabbit-hole-20261130) | PASS for host framing/CRC/gap validation and tool compile | PASS; pinned ESP-IDF 5.5.5 safe-off compatibility build | PASS for finite CAP20 and sparse SPEC; gap-free IQS at 8-bit/125 ksample/s for 1.5 s on both S3s; FAIL continuity at 250 ksample/s; both restored to WiDAC radio-off startup | No calibrated stimulus; absolute RF level/frequency/sensitivity NOT-RUN. 52 SPEC frames are sparse-window outputs, not host IQ delivery. IQS worker-core status is code-inferred |
| COM16/COM27 IQS host-timing replication | #7/#8 | [timing audit](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/runs/authorized-pilot-v3-20261130T061238Z/paired-analysis-v3-timing-audit-final.json), [COM27 receipt](../evidence/physical/auxiliary/s3-rabbit-hole-20261130/com27-iqs-timestamp-replication/com27-timing-receipt.json), [journal](../research/cross-family-iqs-source-on-20261130.md) | PASS for independent raw-frame reparse and reproducible timing audit | Existing pinned receive-only image built and app-only executed; both S3s restored to WiDAC idle | PASS for continuous sample-index/CRC integrity on both; formal V3 source attribution INCONCLUSIVE because host frame receipt times are bursty | 818/1,098 COM16 and 815/1,098 COM27 adjacent receipt intervals are shorter than nominal frame span. Host completion is not a per-frame sample clock; neither buffering stage nor source response is identified |
| COM12 initial read-only ESP8266 identity snapshot | #2/#3 | [receipt](../evidence/physical/auxiliary/esp8266-com12-20261130/identity-receipt.json), [specimen note](../research/auxiliary-esp8266-com12-20261130.md), [archived cadence analysis](../research/esp8266-rx-cadence-analysis-20261130.md) | PASS for read-only identity parsing and offline archived CCOUNT analysis | At the initial snapshot the reported 0.1.4 identity matched the pinned artifact; installed bytes were not read/hash-verified then | PASS for the initial read-only status: ESP8266EX, 4 MiB, reported 160 MHz and radio off | This is historical pre-install evidence, superseded by the later matched 0.1.5 transport trial. Archived Board A IQ_EST cadence is a finite estimator result, not a calibrated ADC rate |
| COM12 matched rawburst 0.1.5 source-off baud comparison | #2/#3/#8 | [hash-validating analysis](../evidence/physical/auxiliary/esp8266-com12-matched-0.1.5-source-off-20261130/matched-analysis.json), [AB/BA/AB order](../evidence/physical/auxiliary/esp8266-com12-matched-0.1.5-source-off-20261130/matched-run-order.json), [captures and status receipts](../evidence/physical/auxiliary/esp8266-com12-matched-0.1.5-source-off-20261130), [specimen instructions](../specimens/rawburst/README.md) | PASS for 9 analyzer tests including run-order and capture-receipt hash gates | PASS; rawburst 0.1.5 at 160 MHz built and flashed in both 115200 and 460800 profiles; final high-rate image write verification passed | PASS for all six source-off captures: 2,048 words, CRC/count/guard checks and radio-off teardown | Median request-to-payload times were 569.4525 ms / 232.9957 ms; effective payload rates 71.9287 / 175.7972 kbit/s; 2.4440× end-to-end ratio. Same firmware, CPU, channel, count and source-off condition. Not pure UART goodput; 40 MHz is user-supplied, CAP20 samples were not interpreted, and ambient RF was not characterized |
| ESP8266-to-S3 source association V3 / V4 | #5/#8 | [V3 timing audit](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/runs/authorized-pilot-v3-20261130T061238Z/paired-analysis-v3-timing-audit-final.json), [research note](../research/cross-family-iqs-source-on-20261130.md), [V4 frozen preregistration](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/preregistration-v4.json), [V4 mock receipt](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/offline-mock-rehearsal-v4.json) | PASS for exact V3 schedule/recovery receipt validation, V4 source-off admission and schema-v3 mock rehearsal | Receive-only target build; COM16 restored to WiDAC app and COM24 remained fixed source firmware | V3 physical source attribution INCONCLUSIVE; V4 source-on NOT-RUN and gated | V3 post-hoc origin sensitivities are non-confirmatory and V3 permits no retry. No calibrated RF amplitude, waveform, spectrum, sensitivity or compliance result |
| ESP8266 versus ESP32-S3 scalar FIR comparison | #4/#8 | [S3 firmware](../specimens/s3-dspbench), [build receipt](../evidence/build/s3-dspbench-0.1.0.json), [physical results](../evidence/physical/auxiliary/s3-dspbench-pair-20261130/results.json), [restore verification](../evidence/physical/auxiliary/s3-dspbench-pair-20261130/restore-verification.json), [specimen journal](../research/additional-specimens-20261129.md) | PASS for deterministic host oracle, CRCs and float-to-Q15 numeric error | PASS, pinned ESP-IDF 5.5.5 S3 image; existing WiDAC partition table matched | PASS for identical radio-off workload on COM16/COM27; both restored to original WiDAC app bytes and safe idle startup | For 8×256 outputs × 17 taps, S3 float/Q15 medians were 441,409/353,974 cycles on COM16 and 441,461/355,248 on COM27; Q15 error 0.354208 RMS / 0.962891 peak LSB. This specific batch is not a general modem benchmark; whole-runtime ESP8266/S3 heap figures are not directly comparable |

## Initial matched-duration receive-estimator screen — 2026-11-28 12:33 UTC

This physical screen used Board A and Board B, both identified as ESP8266EX with 4 MiB flash. Board A ran RX IQ_EST 0.1.4 and Board B ran the fixed TX toneburst 0.1.1 specimen; no S3 board or receiver was involved. A balanced `k=8,12,10,10,12,8` sequence used sample counts of 3,792 / 375 / 1,338 results to keep each capture near 40 ms. All 12 IQ/E4 captures had valid framing with zero CRC errors, sequence gaps or estimated drops; all 6 active-source shutdown checks passed. The observed rates were 94,786.730, 9,380.863 and 33,458.804 IQ_EST results/s at k=8,12,10 respectively. The two active/off IQ_EST RMS ratios at those settings were 17.245×/17.950×, 15.680×/10.077× and 26.246×/31.552×. The small number of pairs does not identify an optimal setting or calibrated receiver response.

The [hash-checked derived summary](../evidence/physical/tx/board-a-rx014-board-b-toneburst-matched-40ms-window-k-screen-20261128T123043Z.json) links all six pair receipts and twelve raw I/Q, E4 and wire captures. The input comparisons remain [pair 1](../evidence/physical/tx/board-a-rx014-board-b-toneburst-matched-40ms-k-20261128T123043Z-01-k8-n3792.comparison.json), [pair 2](../evidence/physical/tx/board-a-rx014-board-b-toneburst-matched-40ms-k-20261128T123043Z-02-k12-n375.comparison.json), [pair 3](../evidence/physical/tx/board-a-rx014-board-b-toneburst-matched-40ms-k-20261128T123043Z-03-k10-n1338.comparison.json), [pair 4](../evidence/physical/tx/board-a-rx014-board-b-toneburst-matched-40ms-k-20261128T123043Z-04-k10-n1338.comparison.json), [pair 5](../evidence/physical/tx/board-a-rx014-board-b-toneburst-matched-40ms-k-20261128T123043Z-05-k12-n375.comparison.json) and [pair 6](../evidence/physical/tx/board-a-rx014-board-b-toneburst-matched-40ms-k-20261128T123043Z-06-k8-n3792.comparison.json). Post-run identity probes report Board A RX and Board B TX with radio off: [A](../evidence/physical/rx/board-a-after-matched-k-screen-20261128T123043Z.json), [B](../evidence/physical/tx/board-b-after-matched-k-screen-20261128T123043Z.json). The source remains fixed in the owner-authorized 2.4 GHz ISM test scope; absolute RF power, sensitivity and physical gate timing remain unqualified.

## Reverse-balanced window-k continuation — 2026-11-28 12:49 UTC

A second screen used complementary order 12/10/8/8/10/12. Together the two balanced screens provide four active/off pairs at each k. The combined median relative IQ_EST RMS contrasts are 20.788× at k=8 (range 17.245–23.806×), 30.324× at k=10 (26.246–31.552×), and 7.583× at k=12 (4.176–15.680×). All 24 IQ/E4 captures passed framing and all 12 source shutdown checks passed. Summed cycle-counter spans were 39.929–40.183 ms; N/median-rate duration estimates were 39.975–40.006 ms. The k=10 median is the highest in this dataset, but AGC/gain and unrelated channel changes remain uncontrolled, so no optimum-k or calibrated receiver claim is made.

The [combined hash-checked summary](../evidence/physical/tx/board-a-rx014-board-b-toneburst-matched-40ms-window-k-two-screen-20261128T123043Z.json) links both six-comparison groups and their 24 capture sets. Board A / COM21 RX 0.1.4 and Board B / COM24 TX 0.1.1 both passed their [final radio-off probes](../evidence/physical/tx/board-b-after-reverse-window-k-screen-20261128T124928Z.json); Board A's [RX identity receipt](../evidence/physical/rx/board-a-after-reverse-window-k-screen-20261128T124928Z.json) is also retained. No calibrated sensitivity, output power, spectrum, bandwidth or physical gate-timing result follows from these relative estimator values.

The RX replication used only the campaign's owned AP source; no 802.11 payload or third-party communication was decoded. Both receiver boards ran RX 0.1.1 with the same AP fixture 0.1.1 at 2,472 MHz, k=12 and 1,024 results. Each produced 16/16 valid IQ_EST frames, zero CRC errors or sequence gaps, and 8,475 cycles/result (9,439.528 results/s). The boards exchanged source/receiver roles, so estimator level is not a matched gain or sensitivity comparison. The later custom-tone comparison used TX firmware 0.1.0 and the Board A receiver after receive preparation. It produced three baselines and three active captures with 64/64 valid IQ_EST frames per capture, zero CRC errors or sequence gaps, and a minimum active-to-highest-baseline RMS ratio of 19.61 (25.85 dB). The contrast was not interleaved and receiver gain/AGC or unrelated channel changes were not excluded. Firmware 0.1.1 then passed one back-to-back START/ESTOP run where the target reported `previous_active=1`, `previous_gate_active=1`, gate-clear readback and other shutdown checks. TX-clock state has no readback. These results do not measure absolute RF power, spectral occupancy, EIRP, receiver sensitivity or compliance. The false-fail first 0.1.1 status check, two earlier RX startup attempts and terminal-marker parser defect are retained as negative/inconclusive receipts.

Do not store private board backups, credentials, third-party intercepted content, or machine-specific secrets in public Git. Use hashes/metadata and authorized private storage. Keep large public synthetic/authorized research data in versioned artifacts with manifests.

## Earlier physical continuation — 2026-11-28 10:52 UTC

The 09:26 Board A and 09:31 Board B RX 0.1.3 screens each passed all eight 4,096-result `k=12` source-off/on pairs; together they delivered 2,048/2,048 valid 64-record frames (131,072 IQ_EST results) with zero CRC/gap errors and 16/16 owned-source stops verified. Observed cadence was 8,542 cycles/result (9,365.488 results/s). Their source-specific response disposition is INCONCLUSIVE, not a receiver-selectivity pass. See [RX report](RX-PHYSICAL-TEST.md) and [machine receipts](../evidence/physical/rx).

The corrected 09:40 Board A RX 0.1.3 / Board B TX 0.1.1 repeat passed all six capture-integrity checks and 3/3 source stops. Minimum active / maximum radio-off estimator RMS was 19.702× (25.890 dB relative). The fixed carrier profile was 2412 MHz in the owner-authorized 2.4 GHz ISM scope. There is no calibrated RF power, spectrum, EIRP, occupied-bandwidth or compliance result; the separate firmware-reported active-gate ESTOP remains the only active-gate stop evidence. The dotted-prefix output-collision attempt remains INCONCLUSIVE and is linked from the [TX physical report](TX-PHYSICAL-TEST.md).

The post-hoc [1 ms envelope analysis](../evidence/physical/tx/board-a-rx-v013-board-b-fixed-tone-ch1-20261128T0940Z-envelope.json) finds one 67 ms above-threshold IQ_EST segment in each active capture and none in the baseline captures. The receiver does not resolve the programmed 10 ms off gaps, so physical burst timing is INCONCLUSIVE despite software gate-bit readback.

At 10:05 UTC Board B then completed an additional fixed-profile, immediately stopped TX check. The target reported active TX with the tone gate asserted when ESTOP was handled, then passed gate-off, PBUS, manual-mode and Wi-Fi-off readbacks. A separate status probe at 10:05:56 again confirmed radio off. The campaign has 2/2 firmware-observed active-gate ESTOP passes; this remains shutdown-state evidence rather than an RF waveform or power measurement. See the [active-gate receipt](../evidence/physical/tx/board-b-active-estop-followup-20261128T1005Z.json) and [radio-off status receipt](../evidence/physical/tx/board-b-post-estop-status-20261128T1006Z.json).

At that point the latest read-only status probes passed: [Board A RX 0.1.3 radio-off](../evidence/physical/rx/board-a-final-radio-off-20261128T0949Z.json), [Board B TX 0.1.1 radio-off after the 10:05 ESTOP retest](../evidence/physical/tx/board-b-post-estop-status-20261128T1006Z.json). The rebuilt RX and AP fixture binaries matched their pinned receipt hashes; the last full local suite passed 66 tests and compileall passed. Hosted Windows host and ESP8266 firmware qualification passed for commit `f2d7b33`.

RX 0.1.4 then added a 4 KiB static E4-series buffer, carrying one raw `0x600005E4` value per four IQ_EST results in sequence/timestamp-paired frames. Board A / COM21 physically completed 16 captures (8 source-off/on pairs, receiver channels 13 and 1) from the owned Board B / COM24 SoftAP beacon. All 2,048 IQ/E4 frames validated with zero CRC errors, gaps or estimated drops; all 8 source sessions stopped with radio-off readback. Cadence was 8,528 cycles/result (9,380.863 IQ results/s) and a derived 2,345.216 E4 readings/s. Median on/off IQ RMS ratios were 1.155 on channel 13 and 1.021 on channel 1; E4 mean ratios were 0.704 and 0.940 respectively. Reproducible 90–110 ms autocorrelation analysis found active peaks higher than baseline in only 2/4 pairs per channel, with median peak correlations lower on active captures; no stable beacon-associated feature was isolated. Source-specific response is **INCONCLUSIVE**. The register values are not calibrated RSSI, energy, power or amplitude, and this is not evidence of receiver bandwidth or sensitivity. See [RX report](RX-PHYSICAL-TEST.md), [aggregate response receipt](../evidence/physical/rx/board-a-rx014-e4-response-20261128T1029Z.response.json), [periodicity analysis](../evidence/physical/rx/board-a-rx014-e4-response-20261128T1029Z.e4-periodicity.json), [analysis tool](../tools/analyze_rx_e4_periodicity.py), and [build receipt](../evidence/build/rx-iqest-0.1.4.json).

An additional fixed 2,412 MHz comparison used RX 0.1.4 on Board A and TX 0.1.1 on Board B, so the new E4 stream could be compared during the bounded four-burst pattern. All six captures and 3/3 source-stop checks passed. The minimum active / maximum baseline IQ_EST RMS ratio was 15.370× (23.734 dB relative). E4 median raw-u32 active/off ratios were 179.223×, 138.105× and 77.972× across the three pairs. A reproducible 1 ms analysis found one 65.0–66.9 ms segment per active trace at the pooled baseline p99 threshold, and no active windows above a 3×-p99 conservative threshold. The sparse E4 stream did not resolve the four 10 ms gates and gaps; physical burst timing remains **INCONCLUSIVE**. These E4 values are not calibrated RF power or amplitude. See [TX report](TX-PHYSICAL-TEST.md), [comparison receipt](../evidence/physical/tx/board-a-rx-board-b-toneburst-ch1-20261128T104821Z.comparison.json), [E4 analysis receipt](../evidence/physical/tx/board-a-rx-board-b-toneburst-ch1-20261128T104821Z.comparison.e4-envelope.json), and [analysis tool](../tools/analyze_tx_e4_envelope.py).

At that point, read-only probes reported Board A RX 0.1.4 and Board B TX toneburst 0.1.1 radio-off after the TX repeat: [Board A](../evidence/physical/rx/board-a-after-tx-e4-repeat-20261128T1052Z.json), [Board B](../evidence/physical/tx/board-b-after-rx014-tx-repeat-20261128T1052Z.json). Board B remained on the checksum-verified TX image. Original full-flash backups remain private. The RX build image is 281,088 bytes with SHA-256 `FE4D4119218644D3E0084E9030B21C8A175F91B90C2D0F436F7CB02350FEBDC2`. The local suite passed 77 tests; compileall, RX target build, firmware image validation and diff checks passed. Hosted Windows and ESP8266 firmware qualification passed on commit [`b41c0e0`](https://github.com/techrote/SDR8266/actions/runs/46137513431).

## Latest physical continuation — 2026-11-28 11:11 UTC

The RX 0.1.4 / TX 0.1.1 fixed-profile comparison was repeated with receiver roles reversed, using only Board A and Board B ESP8266EX devices. Board A / COM21 ran the fixed toneburst source; Board B / COM24 received. Two independent interleaved sets each contained three radio-off/active pairs at channel 1 / 2412 MHz. Across 12 captures, IQ and sparse E4 framing passed with zero CRC errors, sequence gaps or estimated drops; all six explicit source stops/readbacks passed. The minimum active/max-baseline IQ_EST RMS ratios were 9.597× and 10.750×. Combined with the previous Board A receiver result (15.370×), this is **PASS for relative peer-estimator response on both receiver specimens**, while calibration, signal classification, gain/AGC attribution, sensitivity and selectivity remain **INCONCLUSIVE**.

E4 timing was inconsistent: one of three active records in the first set resolved four unequal segments (6.69, 11.48, 16.26 and 9.56 ms); the other two showed one long segment. All three active records in the repeat showed one 66.0–66.9 ms segment. Physical resolution of the commanded four 10 ms gates and gaps remains **INCONCLUSIVE**. The E4 register is undocumented and uncalibrated. No RF power, spectrum, occupied bandwidth, EIRP or compliance result exists. See the [Board B receiver comparison](../evidence/physical/tx/board-b-rx-board-a-toneburst-ch1-20261128T110809Z.comparison.json), [repeat](../evidence/physical/tx/board-b-rx-board-a-toneburst-ch1-20261128T110942Z.comparison.json), and their linked raw capture/metadata/wire files and E4 analyses.

After the role-reversal test, checksum-verified image readbacks and final probes show Board A restored to RX 0.1.4 radio-off and Board B to TX 0.1.1 radio-off: [Board A](../evidence/physical/rx/board-a-restored-after-role-reversal-20261128T111109Z.json), [Board B](../evidence/physical/tx/board-b-restored-after-role-reversal-20261128T111128Z.json). Private original flash backups remain outside the repository. Native host tests pass 79; hosted Windows tests and all four ESP8266 target builds, image receipt validation and artifact upload passed for commit `27ce9db` on [run 46138355854](https://github.com/techrote/SDR8266/actions/runs/46138355854).

## Latest capture-timing continuation — 2026-11-28 11:26 UTC

The TX comparison controller now accepts `--samples` in 64–4,096 result bounds, with the prior 4,096 default preserved. A 768-result pilot measured only 22.954 ms, so the timing-focused repeat used 2,560 results. Board A RX 0.1.4 and Board B TX 0.1.1 produced three interleaved baseline/active pairs at 2412 MHz. The derived IQ_EST cadence was 33,458.804 results/s; each capture lasted 76.512 ms. All six captures passed IQ/E4 framing with zero CRC errors, gaps or estimated drops; source stop/readback passed 3/3. Minimum active/max-baseline estimator RMS was 22.100× (26.888 dB relative).

The 1 ms checksum-validated E4 analysis found one 65.992, 66.948 and 65.992 ms segment per active capture above pooled baseline p99, with no windows above a 3× threshold. This spans the programmed pattern duration but does not resolve its four individual gates and three gaps. Physical waveform timing stays **INCONCLUSIVE**. Afterward both firmware status probes passed radio-off: [Board A](../evidence/physical/rx/board-a-after-toneburst-window-20261128T112543Z.json), [Board B](../evidence/physical/tx/board-b-tx-toneburst-status-20261128T112543Z.json). Full receipts and reproduction steps are in the [TX report](TX-PHYSICAL-TEST.md#short-receiver-window-inside-the-tx-timer-interval) and [RX report](RX-PHYSICAL-TEST.md). Local host tests pass 80; timed-capture code at [3102047](https://github.com/techrote/SDR8266/commit/3102047) passed hosted run [46140111738](https://github.com/techrote/SDR8266/actions/runs/46140111738).

## Latest receiver-tuning continuation — 2026-11-28 11:42 UTC

The fixed 2412 MHz source was compared with Board A / RX 0.1.4 tuned first to channel 1 and then channel 6, 25 MHz higher. Each sequential screen used three interleaved baseline/active pairs, 4,096 results per capture, and passed all 12 capture-integrity and six source-stop checks. Minimum active/max-baseline IQ_EST RMS ratios were 20.288× on channel 1 and 3.785× on channel 6. This is a preliminary relative tuning-response observation; both screens retain active contrast, their order was not alternated, and gain/AGC plus the undocumented estimator response are not calibrated. Receiver selectivity and bandwidth remain **INCONCLUSIVE**. Afterward, Board A RX 0.1.4 and Board B TX 0.1.1 both passed radio-off status probes: [Board A](../evidence/physical/rx/board-a-after-selectivity-screen-20261128T1142Z.json), [Board B](../evidence/physical/tx/board-b-after-selectivity-screen-20261128T1142Z.json). The [TX physical report](TX-PHYSICAL-TEST.md#receiver-tuning-screen-against-the-fixed-2412-mhz-source) links both comparisons and all raw files.

The E4 analysis tool's method label now describes the requested window rounded to whole E4 readings. Offline reruns at one and two readings per window still find one approximately 66 ms active segment and do not resolve the gate pattern; see the [0.12 ms request](../evidence/physical/tx/board-a-rx014-board-b-toneburst-window-ch1-20261128T1125Z.comparison.e4-envelope-0p12ms.json) and [0.25 ms request](../evidence/physical/tx/board-a-rx014-board-b-toneburst-window-ch1-20261128T1125Z.comparison.e4-envelope-0p25ms.json). These are derived analyses of existing data, not new RF measurements.

Commit [`df9189d`](https://github.com/techrote/SDR8266/commit/df9189d) adds the tested receiver-channel option and preserves the channel-screen capture/analysis artifacts. The local suite passes 82 tests, compileall and diff checks pass, and hosted Windows host/offline qualification plus all four ESP8266 firmware builds, image validation and artifact upload passed on [run 46141397286](https://github.com/techrote/SDR8266/actions/runs/46141397286). PR #9 remains open Draft/HOLD.

## Latest balanced receiver-channel continuation — 2026-11-28 11:53 UTC

Board A / RX 0.1.4 and Board B / fixed TX 0.1.1 ran six one-pair comparisons in receiver-channel order 1, 6, 6, 1, 1, 6. Each source was fixed at 2412 MHz; each receiver capture used 4,096 results at `k=10`. All 12 captures passed framing, and all six source stops passed shutdown readbacks. Per-pair active/baseline IQ_EST ratios were 19.331×, 2.810×, 2.733×, 20.169×, 12.329×, and 2.233× in acquisition order.

The hash-linked [stratified analysis](../evidence/physical/tx/board-a-rx014-board-b-toneburst-alternating-order-20261128T1151Z.analysis.json) keeps channel baselines separate. Across each channel's three comparisons, minimum-active/maximum-baseline was 12.303× for receiver channel 1 and 1.993× for channel 6, a 6.173× (15.810 dB relative) difference between those conservative contrasts. The off-channel combined ratio is just below the controller's 2× screen threshold despite each individual channel-6 pair exceeding 2×. This is **PRELIMINARY_ON_CHANNEL_EXCESS** for the relative estimator response, but the pooled off-channel screen and receiver selectivity remain **INCONCLUSIVE**. No RF tone classification, calibrated power or spectrum measurement is available.

Both boards passed final radio-off probes: [Board A](../evidence/physical/rx/board-a-after-alternating-channel-screen-20261128T1153Z.json), [Board B](../evidence/physical/tx/board-b-after-alternating-channel-screen-20261128T1153Z.json). The [TX report](TX-PHYSICAL-TEST.md#balanced-receiver-channel-continuation) links reproduction commands and the raw comparison series. The stratified analyzer validates capture result/state/profile fields and computes a within-channel min-active/max-baseline ratio; it does not claim receiver selectivity from those relative values.

The analysis code and 87-test host suite on commit [`579ae93`](https://github.com/techrote/SDR8266/commit/579ae93) passed locally with `compileall` and `git diff --check`. Hosted Windows host/offline qualification and all four ESP8266 builds, image receipt validation, and artifact upload passed on [push run 46142398036](https://github.com/techrote/SDR8266/actions/runs/46142398036) and [PR run 46142404882](https://github.com/techrote/SDR8266/actions/runs/46142404882). The implementation PR remains open Draft/HOLD.


## Balanced physical receiver-channel screen — 2026-11-28 13:30 UTC

The source was the fixed Board B / COM24 toneburst specimen on 2412 MHz; Board A / COM21 RX IQ_EST 0.1.4 was tuned through channels 1–13 twice in forward and exact reverse order. The [analysis receipt](../evidence/physical/tx/board-a-rx014-board-b-toneburst-13-channel-sweep-20261128T1330Z.analysis.json) verifies 26 comparison receipts, all 52 capture receipts and raw artifact hashes, fixed source-profile and final radio-off status. All capture/framing checks passed and all 26 source-stop checks were verified.

| Receiver channel | Conservative active/off IQ_EST RMS ratio | Screen disposition |
|---:|---:|---|
| 1 | 27.549× | PASS for relative estimator contrast |
| 2 | 0.890× | INCONCLUSIVE |
| 3 | 0.949× | INCONCLUSIVE |
| 4 | 0.949× | INCONCLUSIVE |
| 5 | 4.081× | PASS for relative estimator contrast |
| 6 | 1.332× | INCONCLUSIVE |
| 7 | 1.032× | INCONCLUSIVE |
| 8 | 1.155× | INCONCLUSIVE |
| 9 | 1.365× | INCONCLUSIVE |
| 10 | 1.444× | INCONCLUSIVE |
| 11 | 1.845× | INCONCLUSIVE |
| 12 | 1.036× | INCONCLUSIVE |
| 13 | 1.976× | INCONCLUSIVE |

This supports only PRELIMINARY_ON_CHANNEL_EXCESS in this uncalibrated IQ_EST response. The channel-1 conservative response is 6.751× the largest off-channel conservative response (channel 5). Receiver selectivity and bandwidth remain INCONCLUSIVE because channel 5 and channel 11 varied substantially between passes, receiver gain/AGC and ambient activity were not controlled, and there is no calibrated RF reference. ASK 63 and APWR code 0 are undocumented inputs, not measured power. See the [physical method and limitations](TX-PHYSICAL-TEST.md#balanced-13-channel-receiver-screen), the [reproduction runner](../tools/run_tx_13_channel_sweep.ps1), and the [post-test Board A](../evidence/physical/rx/board-a-after-13-channel-screen-20261128T1336Z.json) and [Board B](../evidence/physical/tx/board-b-after-13-channel-screen-20261128T1336Z.json) radio-off probes.

The CRC-valid full-frame BPSK CFO estimator refinement is documented in the [offline link report](INITIAL-IMPLEMENTATION.md#bounded-13-channel-esp8266-screen-and-latest-handover). Synthetic estimates are 0.401100349 Hz for a 0.4 Hz injection and 359.999223 Hz for a 360 Hz injection, with valid CRC and zero compared-bit errors. No physical framed link is qualified.

## Focused physical channel repeat — 2026-11-28 13:55 UTC

A repeat on receiver channels 1, 5 and 11 used four radio-off/active pairs per channel, ordered 1,5,11,11,5,1. Board A / COM21 ran RX IQ_EST 0.1.4 and Board B / COM24 ran the fixed 2412 MHz TX toneburst. All 24 IQ/E4 captures passed framing, all 12 source stops passed, and both final radio-off probes passed.

| Receiver channel | Conservative relative IQ_EST ratio | Pair count | Screen |
|---:|---:|---:|---|
| 1 | 14.813× | 4 | PASS for relative estimator contrast |
| 5 | 2.925× | 4 | PASS for relative estimator contrast |
| 11 | 1.295× | 4 | INCONCLUSIVE |

Channel 5 again exceeded the 2× contrast threshold in all four pairs; channel 11 varied, and its conservative aggregate remained below 2×. The independent [1-versus-5 analysis](../evidence/physical/tx/board-a-rx014-board-b-toneburst-focus-ch1-vs5-20261128T1355Z.analysis.json) gives a 5.064× ratio between the conservative channel groups. The [1-versus-11 analysis](../evidence/physical/tx/board-a-rx014-board-b-toneburst-focus-ch1-vs11-20261128T1355Z.analysis.json) gives 11.439×. These are relative uncalibrated estimator responses, not selective passbands. Receiver selectivity, bandwidth, sensitivity and RF level remain INCONCLUSIVE.

The [physical procedure](TX-PHYSICAL-TEST.md#focused-repeat-of-receiver-channels-1-5-and-11), [runner](../tools/run_tx_focus_channel_screen.ps1), six comparison receipts and 24 capture sets are retained in evidence/physical/tx. The [Board A](../evidence/physical/rx/board-a-after-focused-channel-screen-20261128T1400Z.json) and [Board B](../evidence/physical/tx/board-b-after-focused-channel-screen-20261128T1400Z.json) post-test probes report radio off.
Commit 95b7e79 passed the Windows 112-test host suite and offline qualification, then built all four ESP8266 specimens, validated image receipts and uploaded artifacts. Both hosted runs passed: [push 46153100929](https://github.com/techrote/SDR8266/actions/runs/46153100929) and [PR 46153106282](https://github.com/techrote/SDR8266/actions/runs/46153106282). PR #9 remains Draft/HOLD.

## ESP8266 peer-tone repeat — 2026-11-28 14:51–14:53 UTC

Board A / COM21 ran RX IQ_EST 0.1.4 and Board B / COM24 ran fixed toneburst 0.1.1 at channel 1 / 2412 MHz. The three interleaved active/off contrasts were 23.855×, 20.225× and 24.407×; conservative minimum-active / maximum-baseline was 20.225× (26.118 dB relative). All six 4,096-result captures passed framing and checksum validation with zero CRC errors, sequence gaps or estimated drops; all three TX shutdown checks passed. This is PASS for repeatable relative response in the fixed setup only. The [comparison receipt](../evidence/physical/tx/board-a-rx014-board-b-toneburst-repeat-radio-test-20261128T145235Z.comparison.json) and [offline spectra](../evidence/physical/tx) retain the raw data and derived analysis. The active traces' 7.548–7.621 kHz strongest bins are a source-correlated estimator feature, not an independently measured RF frequency; no calibrated RF output or spectrum claim is made.

## Independent DSP impairment qualification — 2026-11-28 15:06 UTC

The [analytic oracle](../tools/qualify_dsp_impairments.py) and [machine receipt](../evidence/dsp/impairment-qualification.json) report 23/23 applicable recovery gates passed across AM, NFM, USB, LSB and CW inputs. All 40 mode/scenario records are preserved with CF32/WAV outputs under [independent fixtures](../research/fixtures/dsp-independent). Whole-record mean subtraction remains measurement-only for zero-IF AM/NFM because it removes wanted carrier energy. These are host-side synthetic results, not physical RF measurements.

## Latest identity-only preflight — 2026-11-28 15:23 UTC

COM21 and COM24 re-enumerated as CH340 ports and passed live SDR8266 protocol identification. Board A reports ESP8266EX / RX IQ_EST 0.1.4, 4 MiB flash, 80 MHz and radio off; Board B reports ESP8266EX / fixed TX toneburst 0.1.1, 4 MiB, 80 MHz and radio/gate off with shutdown checks passing. The exact [Board A receipt](../evidence/physical/rx/board-a-preflight-only-20261128T152343Z.json) and [Board B receipt](../evidence/physical/tx/board-b-preflight-only-20261128T152343Z.json) record the check. COM23's separate native-USB Espressif device was left untouched. No firmware write, receive capture or RF stimulus was started.

## Workbench state and geometry qualification — 2026-11-28 15:42–15:50 UTC

Six UI-state tests cover stale capture results, Verify ID races and receiver-port exclusion; the four receiver capture-helper tests and full 123-test host suite pass. The [layout runner](../tools/qualify_workbench_layout.py) executes the real Tk workbench on its deterministic 48,000-sample / 24 kHz synthetic fixture and measures the standard 1180×760 and minimum 900×580 layouts. It reports a PASS: header/device/tuning rows fit both sizes, with 1164×544 and 884×364 plot viewports. The [receipt](../evidence/ui/workbench-layout-20261128T155058Z.json) confirms no serial ports were opened and no audio played. Screenshot-level visual review remains NOT-RUN because the desktop automation helper failed to initialize; continuous live streaming also remains NOT-RUN.

## Authorized ESP8266 radio recheck — 2026-11-28 15:54–15:55 UTC

After a fresh radio-off identity preflight, Board A / COM21 RX IQ_EST 0.1.4 and Board B / COM24 fixed toneburst 0.1.1 ran three interleaved baseline/active pairs on channel 1 / 2412 MHz. Each finite receiver block contained 1,338 IQ_EST results at a cycle-counter-derived 33,458.804 results/s (39.989 ms); the TX firmware used its fixed four 10 ms gated bursts, ASK code 63 and APWR input code 0. The conservative minimum-active / maximum-baseline estimator-RMS contrast was 28.636× (29.138 dB relative). All six captures had 42/42 valid IQ/E4 frames, zero CRC errors, gaps or estimated drops; source stops and firmware shutdown checks passed 3/3. The exact [comparison receipt](../evidence/physical/tx/board-a-rx014-board-b-toneburst-authorized-recheck-20261128T155450Z.comparison.json) links the wire streams, CF32 files and E4 series.

Offline 4,096-point spectra for all six CF32 files are retained beside each capture. The three active records' strongest bins were 6,926.82, 6,951.83 and 7,677.02 Hz; the three radio-off baselines peaked at 0, +50.01 and −25.01 Hz. The active feature was source-correlated in this test but moved by about 750 Hz, so it is not treated as a stable RF-frequency measurement. CF32 dBFS and the estimator RMS remain uncalibrated. The preflight and postflight receipts ([Board A before](../evidence/physical/rx/board-a-preflight-only-20261128T155427Z.json), [Board B before](../evidence/physical/tx/board-b-preflight-only-20261128T155427Z.json), [Board A after](../evidence/physical/rx/board-a-after-authorized-radio-recheck-20261128T155528Z.json), [Board B after](../evidence/physical/tx/board-b-after-authorized-radio-recheck-20261128T155528Z.json)) verify both boards as ESP8266EX / 4 MiB / 80 MHz and radio off after the test. No absolute RF power, EIRP, occupied bandwidth, spectral mask or compliance claim follows from this relative peer-estimator observation.

## Final host and geometry rerun — 2026-11-28 16:00 UTC

After the stale failed-capture result path was covered, the complete Windows host suite passed 124 tests, Python compileall passed for the modified workbench and geometry runner, and `git diff --check` passed. The latest [Tk geometry receipt](../evidence/ui/workbench-layout-20261128T160048Z.json) records a PASS at 1180×760 and 900×580 using the final workbench source hash, with no serial ports opened and no audio played. This is geometry qualification only; screenshot-level visual inspection remains NOT-RUN.



## Latest ESP8266 identity and fixed OOK receiver result — 2026-11-28 18:11–18:29 UTC

A live serial recheck found COM21 and COM24 as CH340 ports. Firmware protocol identity confirmed ESP8266EX devices with 4 MiB flash and 80 MHz CPUs: Board A runs RX IQ_EST 0.1.8, Board B runs fixed TX 0.1.8. Both reported radio off; RX gain had returned to AGC and the transmitter shutdown checks passed. The exact [Board A](../evidence/physical/rx/board-a-recheck-20261128.json) and [Board B](../evidence/physical/tx/board-b-recheck-20261128.json) receipts are retained.

A bounded channel-1 / 2412 MHz 40-bit OOK frame was emitted under the owner's custom-transmission authorization, exclusively in the 2.4 GHz ISM setup. The 1.2 s source frame completed with all 39 symbol updates, 22 microseconds maximum observed lateness, and passing shutdown checks. All finite capture transport integrity checks passed. Relative IQ_EST RMS contrast was 3.246×, but no sync or CRC-valid payload was recovered; individual OOK symbols were not resolved in the raw E4 series. The result is **INCONCLUSIVE** for physical framed reception. The shorter k=8 acquisition covered only about 24 of 40 symbols and provides no full-frame CRC disposition.

The fixed-gain RF0/VGA5 and RF0/VGA0 ASK trials were also INCONCLUSIVE for data reception. VGA5 drove the E4 estimator near its upper range; VGA0 produced partial preamble/sync evidence but no CRC-valid frame. The reports preserve that failure separately from passing transport, firmware timing, and radio-off checks. See the [TX physical report](TX-PHYSICAL-TEST.md#fixed-gain-receiver-and-bounded-ook-frame--2026-11-28-18111825-utc) and the four hash-linked [physical comparison receipts](../evidence/physical/link).

At the end of this 18:11–18:29 UTC check, the executable images were [RX 0.1.8](../dist/sdr8266-rx-iqest-0.1.8.bin) with [build receipt](../evidence/build/rx-iqest-0.1.8.json) and [TX 0.1.8](../dist/sdr8266-tx-fixed-2412-0.1.8.bin) with [build receipt](../evidence/build/tx-fixed-2412-0.1.8.json). Output power and spectrum are uncalibrated; no EIRP or compliance claim is supported.

## RX gain-profile comparison and latest live identity — 2026-11-28 19:11–19:23 UTC

RX 0.1.9 adds a verified runtime choice between AGC and fixed RF0/VGA0. The [build receipt](../evidence/build/rx-iqest-0.1.9.json) identifies the ESP8266 image; its [distributable binary](../dist/rx-0.1.9/sdr8266-rx-iqest-0.1.9.bin) has SHA-256 `C988C43C6B26619BBA39C86F3645BA96224DE8858D49176DC18193BF22CC4D26`. Board A / COM21 was flashed after reidentification and verification of its private full-flash backup; Board B / COM24 remained on the [TX 0.1.8 image](../dist/sdr8266-tx-fixed-2412-0.1.8.bin), SHA-256 `DC9559C8D0940E7EDF206A0A03D5F02DF310D903C4DBA84DF5CEB23881831711`.

An owner-authorized channel-1 / 2412 MHz fixed OOK source comparison used the mirrored receiver-profile order AGC, fixed, fixed, AGC. Conservative baseline/active IQ_EST RMS ratios were 2.224×, 3.759×, 3.351× and 2.044×. All eight finite I/Q and E4 captures passed framing and profile readback; all four source schedules completed and passed firmware shutdown checks. No active capture produced a CRC-valid frame. The balanced comparison is therefore INCONCLUSIVE for framed reception; the profile contrast is preliminary and uncalibrated. Individual [trial receipts](../evidence/physical/link) retain paired raw serial, CF32 and E4 records. Both boards reported radio off at screen completion ([Board A](../evidence/physical/rx/board-a-post-balanced-gain-screen-20261128T191331Z.json), [Board B](../evidence/physical/tx/board-b-post-balanced-gain-screen-20261128T191331Z.json)).

A further read-only check at 19:23 UTC re-enumerated both CH340 bridges and queried the firmware protocols. COM21 again identified as Board A / ESP8266EX / 4 MiB / RX IQ_EST 0.1.9, with radio off and AGC restored; COM24 identified as Board B / ESP8266EX / 4 MiB / TX fixed 0.1.8, with radio off and shutdown checks passing. The fresh [Board A](../evidence/physical/rx/board-a-recheck-20261128T192347Z.json) and [Board B](../evidence/physical/tx/board-b-recheck-20261128T192347Z.json) receipts record identity/status only; no capture or RF stimulus was started.

## ESP8266 ASK amplitude-pilot result and current board state — 2026-11-28 20:15–20:20 UTC

Re-enumeration found the two CH340 bridges on COM21 and COM24. Firmware-level status then passed on Board A / COM21 (ESP8266EX, 4 MiB, 80 MHz, RX IQ_EST 0.1.9, radio off, AGC restored) and Board B / COM24 (ESP8266EX, 4 MiB, 80 MHz, fixed TX 0.1.11, radio off, shutdown checks passing). These read-only receipts report no capture or RF stimulus: [Board A](../evidence/physical/rx/board-a-final-recheck-20261128.json), [Board B](../evidence/physical/tx/board-b-final-recheck-20261128.json).

The latest TX 0.1.11 firmware image is 280,496 bytes, SHA-256 E522BACE399B6F083ED357AF13010DD7873D79EDF54FDEA46E48818A2E69F3C0; see its [build receipt](../evidence/build/tx-fixed-2412-0.1.11.json). It was exercised on Board B against Board A RX 0.1.9 with three paired fixed-gain captures at channel 1 / 2412 MHz. ASK codes 32 and 63 alternated with the tone gate held on. E4 detector correlations were 0.984761, 0.962949 and 0.858365 with active-over-baseline margins 0.344692, 0.506607 and 0.508534, passing both preset thresholds in 3/3 pairs. CF32 magnitude correlations 0.677596, 0.627908 and 0.792547 remained below the 0.80 threshold. The [physical pilot receipt](../evidence/physical/tx/ask-amplitude-pilot-board-b-to-a-apwr32-ask32-63-fixedgain-20261128T2015Z.pilot-link.json) records all raw captures, framing checks, source completion and shutdown responses. This is PASS for E4 envelope-pattern detection only; I/Q magnitude detection and framed payload decoding remain INCONCLUSIVE. No power, spectrum, EIRP or compliance measurement exists.

The earlier gate-only pilots with TX 0.1.9 and 0.1.10 failed to reveal the commanded symbol pattern. Those negative results remain in evidence/physical/tx; the 0.1.11 ASK-level response narrows the next experiment but does not yet demonstrate demodulation.

## Hosted qualification for commit 0186483 — 2026-11-28

Both jobs of the hosted qualification workflow completed successfully: [Windows host/offline qualification](https://github.com/techrote/SDR8266/actions/runs/46186631141) and the firmware build/image-validation job for foundation, RX IQ_EST, owned-source fixture and fixed TX specimens. The [firmware bundle](https://github.com/techrote/SDR8266/actions/runs/46186631141/artifacts/15279509218) and [host replay bundle](https://github.com/techrote/SDR8266/actions/runs/46186631141/artifacts/15280210093) are available through 2026-12-28. The TX 0.1.11 distributable and per-version SHA-256 file are also committed under dist/tx-0.1.11.

## Receiver-window pilot follow-up and controller failure evidence — 2026-11-28 20:35–20:42 UTC

At k=8, the 4,096-result Board A radio-off capture lasted 0.7381 s (5,581.5 IQ_EST results/s; E4 series 1,395.4/s), less than the fixed 1.6 s pilot. The controller stopped before TX ARM/START and retained the baseline data plus the explicit analysis failure after the evidence fix. The [failure receipt](../evidence/physical/tx/ask-amplitude-pilot-board-b-to-a-apwr32-ask32-63-rf0vga0-k8-no-tx-20261128T2042Z.pilot-link.json) shows source_control null and transmitter verified off; therefore no custom RF stimulus was emitted in that k=8 attempt.

At k=12, all six 4,096-result captures lasted about 7.03 s and passed framing/checksum validation. TX 0.1.11 completed the eight 200 ms ASK states in each of three active schedules and passed gate/PBUS/manual/Wi-Fi shutdown checks. E4 active pattern correlations were 0.991062, 0.995217 and 0.984986; the matched radio-off baseline correlations were 0.844331, 0.688356 and 0.680160. Thus the fixed 0.20 active-over-baseline gate failed pair 1 and passed pairs 2 and 3. CF32 active correlations were 0.124229, 0.508983 and 0.557793, all below the 0.80 threshold. The [k=12 receipt](../evidence/physical/tx/ask-amplitude-pilot-board-b-to-a-apwr32-ask32-63-rf0vga0-k12-20261128T2040Z.pilot-link.json) records the overall **INCONCLUSIVE** pattern result and links all raw samples.

Final status-only checks passed on both devices: Board A RX 0.1.9 radio off with AGC restored ([receipt](../evidence/physical/rx/board-a-final-radio-recheck-20261128.json)); Board B TX 0.1.11 radio off with firmware shutdown checks passing ([receipt](../evidence/physical/tx/board-b-final-radio-recheck-20261128.json)). The host controller now retains the short baseline receipt before failing analysis; its added regression test verifies that the transmitter was not armed. The complete documented native host suite passes 148 tests.

## TX 0.1.12 two-pattern receiver discriminator — 2026-11-28 21:03–21:07 UTC

Board B / COM24 was reidentified as ESP8266EX / 4 MiB / TX 0.1.11 / radio-off before flashing. Its original private 4 MiB backup still matched its private SHA-256 record. The pinned ESP8266 build produced a validated 280,736-byte TX 0.1.12 image with SHA-256 `63D7F6DF1DCF996744F5E5E666E87BF58FCFEAB3E123AA78027FA12CA653792C`; PlatformIO verified the flash write. A post-flash read-only probe confirmed the two fixed pilot capabilities and radio-off state. Board A stayed on RX 0.1.9.

The 11001100 and 10101010 screens each used three k=12 radio-off / active pairs at 4,096 IQ_EST results per capture. All 12 RX captures passed integrity checks; all six bounded schedules and firmware shutdown checks passed. The 10101010 screen passed pattern-specific E4 criteria in 3/3 pairs. The orthogonal 11001100 screen met the active threshold and alternative-pattern separation in all three pairs, but only 2/3 pairs met the strict active-over-baseline margin because baseline 3 correlated at 0.860. Both CF32-magnitude screens remained below the pattern gate. See the full [physical report](TX-PHYSICAL-TEST.md#two-pattern-discriminator-follow-up--2026-11-28-21032107-utc), [10101010 receipt](../evidence/physical/tx/ask-amplitude-pilot-board-b-to-a-apwr32-ask32-63-rf0vga0-k12-pattern10101010-20261128T2105Z.pilot-link.json) and [11001100 receipt](../evidence/physical/tx/ask-amplitude-pilot-board-b-to-a-apwr32-ask32-63-rf0vga0-k12-pattern11001100-20261128T2103Z.pilot-link.json).

Final status-only probes report Board A RX 0.1.9 radio-off with AGC restored and Board B TX 0.1.12 radio-off with shutdown checks passing: [Board A](../evidence/physical/rx/board-a-post-pattern10101010-20261128.json), [Board B](../evidence/physical/tx/board-b-post-pattern10101010-20261128.json). Board A was not reflashed. The raw estimator and ASK/APWR controls remain uncalibrated; no power, spectrum, bandwidth, EIRP or compliance measurement was made.

## ESP8266 live recheck and ASK-pilot replication — 2026-11-28 21:14–21:19 UTC

COM21 and COM24 re-enumerated as the target CH340 bridges and protocol probes again identified two ESP8266EX boards with 4 MiB flash at 80 MHz. Board A / RX 0.1.9 and Board B / TX 0.1.12 both reported radio off before the experiment. Three additional receive-only idle captures passed framing and offline sidecar-hash verification. Their pilot-template fits included a CF32-magnitude false match up to 0.807 while both boards were idle, so CF32 correlation alone is not a reliable detector in this capture setup. The [baseline analysis](../evidence/physical/rx/pilot-radio-off-baseline-screen-20261128T21.analysis.json) links all raw records.

Board B then sent the fixed 10101010 envelope pilot on channel 1 / 2412 MHz in three explicitly started, 1.6 s bounded schedules. Board A's E4 correlations were 0.990826, 0.989303 and 0.998934, with baseline margins 0.656684, 0.488267 and 0.404500 and expected-versus-alternative margins 0.835984, 0.874927 and 0.964600. All three pairs passed the E4 pattern-specific gate; CF32 magnitude failed all three. Every capture and shutdown check passed. The [pilot receipt](../evidence/physical/tx/ask-amplitude-pilot-recheck-board-b-to-a-apwr32-ask32-63-rf0vga0-k12-pattern10101010-20261128T2118Z.pilot-link.json) includes the capture checks and raw-file links. Post-test [Board A](../evidence/physical/rx/board-a-post-pilot-recheck-20261128T2118Z.json) and [Board B](../evidence/physical/tx/board-b-post-pilot-recheck-20261128T2118Z.json) status receipts confirm radio off, AGC restoration and TX shutdown checks.

Disposition: repeated E4 detector-register envelope response only. Complex-I/Q symbol recovery, framed payload, calibrated output power, spectrum, bandwidth, EIRP and compliance remain unqualified or NOT-RUN.

## Complex-I/Q vector recheck — 2026-11-28 21:42–21:48 UTC

Fresh protocol identity and post-test radio-off receipts are [Board A before](../evidence/physical/rx/board-a-recheck-user-request-20261128.json), [Board B before](../evidence/physical/tx/board-b-recheck-user-request-20261128.json), [Board A after](../evidence/physical/rx/board-a-post-complex-vector-recheck-20261128T2148Z.json) and [Board B after](../evidence/physical/tx/board-b-post-complex-vector-recheck-20261128T2148Z.json). The 3-pair Board B TX 0.1.12 → Board A RX 0.1.9 physical run is the [pilot comparison](../evidence/physical/tx/ask-complex-vector-recheck-board-b-to-a-rf0vga0-k12-pattern10101010-20261128T2143Z.pilot-link.json), with [per-capture replay](../evidence/physical/tx/ask-complex-vector-recheck-board-b-to-a-rf0vga0-k12-pattern10101010-20261128T2143Z.analysis.json) and [metric-consistent reassessment](../evidence/physical/tx/ask-complex-vector-recheck-board-b-to-a-rf0vga0-k12-pattern10101010-20261128T2143Z.metric-consistent-reassessment.json). Capture integrity and TX shutdown pass; the revised pattern disposition is **INCONCLUSIVE** because E4 passes 2/3 pairs and CF32 magnitude passes 1/3. Exploratory complex-vector scores remain unqualified.

## k=10 decimation-1 complex response — 2026-11-28 21:51–21:59 UTC

The fixed TX 0.1.12 toneburst / RX 0.1.9 k=10 decimation-1 comparison passed framing and source shutdown checks. It measured a 38.794× minimum-active / maximum-baseline IQ_EST RMS ratio (31.78 dB relative). Active captures showed strongest relative DFT bins at +8,540 to +8,687 Hz while the baselines peaked at DC. The exact peak shifted with measured cadence and is not a calibrated carrier frequency. See the [physical comparison](../evidence/physical/tx/k10-decim1-toneburst-board-b-to-a-2412-20261128T2151Z.comparison.json), its six [spectrum receipts](../evidence/physical/tx/k10-decim1-toneburst-board-b-to-a-2412-20261128T2151Z-active-01.analysis.json), and [post-test Board A](../evidence/physical/rx/board-a-after-k10-decim1-test-20261128T2157Z.json)/[Board B](../evidence/physical/tx/board-b-after-k10-decim1-test-20261128T2157Z.json) radio-off checks. This passes for relative IQ_EST contrast; fractional-PLL offset testing, calibrated RF power and spectrum remain NOT-RUN. The 153–165 ms receiver captures outlasted the source's 100 ms timeout, so STOP readbacks reported `previous_active=0`/`previous_gate_active=0`: shutdown passed, but active-gate interruption was not tested. The archived active-capture labels say APWR 127; fixed firmware identity and raw start responses say `apwr_code=32`. The stale descriptive metadata is preserved and the controller label corrected.

## TX 0.1.13 active-gate ESTOP — 2026-11-28 23:04–23:05 UTC

The current TX specimen was reidentified on Board B / COM24 and a single fixed-profile burst was started with ESTOP queued immediately afterward. The firmware reported `previous_active=1` and `previous_gate_active=1`; gate-off, PBUS, manual-mode and Wi-Fi shutdown checks passed. A separate status-only query then confirmed radio off. See the [pre-test identity/status](../evidence/physical/tx/board-b-tx-toneburst-status-20261128T230444Z.json), [active-ESTOP receipt](../evidence/physical/tx/board-b-active-estop-20261128T230453Z.json), [post-test status](../evidence/physical/tx/board-b-tx-toneburst-status-20261128T230503Z.json), and full [TX physical report](TX-PHYSICAL-TEST.md#tx-0113-active-gate-estop--2026-11-28-2304-utc). This is firmware-observed shutdown-state evidence, not calibrated RF measurement or proof of radiated RF blanking time.

## TX 0.1.13 +4 active-gate ESTOP and PLL restore — 2026-11-28 23:13 UTC

Board B / COM24 was queried radio-off at TX PLL offset zero, then armed at +4 and sent START followed immediately by ESTOP. Firmware observed `previous_active=1` and `previous_gate_active=1`, reported prior offset 4 and center-restore issuance, and finished with INFO offset zero. Shutdown and independent post-test radio-off status passed. See [preflight](../evidence/physical/tx/board-b-tx-toneburst-status-20261128T231345Z.json), [active stop](../evidence/physical/tx/board-b-active-estop-20261128T231351Z.json), [post-test status](../evidence/physical/tx/board-b-tx-toneburst-status-20261128T231355Z.json), and [detailed method and limits](TX-PHYSICAL-TEST.md#tx-0113-active-gate-estop-at-offset-4--2026-11-28-2313-utc). This is firmware-observed control-state evidence, not a calibrated RF measurement.

## Short-window current-firmware RX/TX comparison — 2026-11-28 23:27 UTC

The six 2,048-result RX 0.1.10 captures and the three-pair comparison are linked from the [comparison receipt](../evidence/physical/tx/short-window-board-a-rx1010-board-b-tx0113-k10-2048-20261128T2327Z.comparison.json); each capture links its `.s26wire`, CF32, E4 and metadata. The IQ [envelope receipt](../evidence/physical/tx/short-window-board-a-rx1010-board-b-tx0113-k10-2048-20261128T2327Z.envelope.json) uses each capture's own cadence estimate. All captures pass framing; conservative relative IQ_EST contrast is 33.069×. Neither the IQ estimator nor paired E4 envelope resolves the source's four 10 ms pulses and gaps: both are **INCONCLUSIVE** for pulse timing. The rate-corrected active segments are 63.687–64.667 ms for IQ and 62.707–63.687 ms for E4. The E4 analysis used a 4,054,780 raw-code pooled radio-off p99 threshold; one baseline had 0.929 ms and 1.859 ms excursions. Raw E4 values are not calibrated RF power. The replay receipt is [here](../evidence/physical/tx/short-window-board-a-rx1010-board-b-tx0113-k10-2048-20261128T2327Z.envelope-e4-v2.json). The source had timed out before host STOP in all pairs. Board A radio-off/AGC-restored status and Board B radio-off/shutdown status are in [RX](../evidence/physical/rx/board-a-after-short-window-20261128T2335Z.json) and [TX](../evidence/physical/tx/board-b-tx-toneburst-status-20261128T233514Z.json) receipts. Full method, table and reproduction command: [TX physical report](TX-PHYSICAL-TEST.md#short-window-current-firmware-rxtx-comparison--2026-11-28-2327-utc).

## RX PLL +8 and fixed ASK pilots — 2026-11-29

The 4,096-result, `k=10` toneburst screen delivered 19.354× conservative IQ_EST contrast; the active strongest bins moved to +83.7–282.6 Hz. Its IQ and sparse E4 envelopes did not recover four 10 ms gates. At `k=12`, TX 0.1.13's fixed `11001100` pattern produced E4 correlations of 0.960–0.990 and passed the paired E4 correlation/margin gates in all three fixed-gain pairs. The same RX +8 setup with `10101010` passed 2/3, while `11001100` with AGC passed 0/3. I/Q magnitude pattern detection passed 0/3 on each run; the complex-vector fit remains exploratory. Every pilot schedule completed with TX shutdown checks passing. See the [full report and limitations](TX-PHYSICAL-TEST.md), [fixed-gain receipt](../evidence/physical/link/board-b-to-board-a-pilot-11001100-rx-plus8-k12-20261129T002228Z.pilot-link.json), [AGC receipt](../evidence/physical/link/board-b-to-board-a-pilot-11001100-rx-plus8-agc-k12-20261129T002457Z.pilot-link.json), [toneburst comparison](../evidence/physical/tx/rx-plus8-window-k10-board-a-rx0110-board-b-tx0113-20261129T001451Z.comparison.json), and final [Board A](../evidence/physical/rx/board-a-after-plus8-pilot-20261129T002853Z.json) / [Board B](../evidence/physical/tx/board-b-tx-toneburst-status-20261129T002629Z.json) radio-off status receipts.

The current exploratory complex-I/Q vector pilot fit now has seeded synthetic negative controls. Across 500 matched pairs per class, its unchanged margins falsely selected one of the two reviewed patterns in 16/500 white-noise, 4/500 slow-drift and 25/500 tone-plus-noise pairs; a non-reviewed eight-state ASK source produced 0/500 hits. Shrinking the symbol-period search to ±0.5% changed these counts to 16, 4, 24 and 0. The exact receipts and command are in the [TX report](TX-PHYSICAL-TEST.md#synthetic-complex-vector-detector-screen--2026-11-29). This is synthetic-only evidence, and the physical vector result remains exploratory.


## Fixed 31-chip ESP8266 ASK source and replay — 2026-11-29 01:13–01:48 UTC

Board B / COM24 was built and flashed with TX 0.1.14; the distributable image is 288,256 bytes with SHA-256 8D8B32B459C216B11BECE5C1E3B7E09E55FD2EB5A62A2650ECD85643EB630320. Board A / COM21 remains RX IQ_EST 0.1.10. The source is fixed to 2.4 GHz ISM channel 1 / 2412 MHz, explicitly armed/started, radio-off at boot, 31 symbols at 100 ms (3.1 s active), with a 3.3 s hard gate deadline and fixed ASK/APWR raw codes. Firmware completion, timing and shutdown checks passed in all five physical schedules.

The [E4 synthetic qualification](../evidence/offline/long-code-e4-pilot-start500ms-gate080-seed8266-500trials.json) reports 499/500 positive passes and zero false hits in each of six 500-trial synthetic null classes using a 0.80 signed-correlation and 0.20 paired-margin gate. This does not model calibrated board noise. The new [offline replay tool](../tools/replay_long_code_pilot.py) hash-verifies the saved CF32, E4, serial and metadata files, then reanalyzes them with the current 500 ms timing search and detector thresholds.

Across five matched physical pairs, all ten finite captures passed integrity and all five source schedules passed shutdown. The E4 fixed-code score passed only 2/5 pairs and complex-I/Q passed 0/5, so physical code reception is **INCONCLUSIVE**. The current-code [01:18 replay](../evidence/physical/link/board-b-to-board-a-long-code-rx-plus8-k12-20261129T0118Z.long-code-pilot.replay-20261129T0206Z.json), [01:33 three-pair replay](../evidence/physical/link/board-b-to-board-a-long-code-markhigh-rx-plus8-k12-20261129T0133Z.long-code-pilot.replay-20261129T0206Z.json), and [01:43 replay](../evidence/physical/link/board-b-to-board-a-long-code-markhigh-rx-plus8-k12-gate080-20261129T0143Z.long-code-pilot.replay-20261129T0206Z.json) preserve every capture reference and reanalysis score; each reports input integrity PASS and `hardware_accessed=false`. The [full TX report](TX-PHYSICAL-TEST.md#fixed-31-chip-long-code-ask-pilot--2026-11-29) documents exact controls, cadence, negative results and reproduction commands. Final status-only probes confirm both ESP8266 radios off: [Board A](../evidence/physical/rx/board-a-post-long-code-realigned-20261129T0144Z.json), [Board B](../evidence/physical/tx/board-b-post-long-code-realigned-20261129T0144Z.json).

The `k=12` set demonstrates fixed-source scheduling/shutdown and intermittent E4 response but does not qualify reception. The separate `k=11` result below passes the fixed known-code E4 gate in 3/3 pairs. Neither result recovers payload or establishes calibrated RF amplitude/frequency, sensitivity, spectrum, EIRP or compliance.

## `k=11` fixed-code response and timing-search sensitivity — 2026-11-29 02:22–02:25 UTC

The new controller `--window-k` setting enabled a one-variable receive comparison. At `k=11`, the three 4,096-result blocks spanned 3.681 s at about 1,112.8 IQ_EST results/s and 278.2 paired E4 readings/s. The same fixed 31-chip TX, channel, gain profile and RX PLL +8 setting were retained. All three bounded source schedules passed completion and shutdown checks; all captures passed framing and hash validation.

The fixed mark-high code passed the 0.80 active and 0.20 active-minus-baseline E4 gates in 3/3 pairs. Complex-I/Q remained 0/3. See the [one-pair comparison](../evidence/physical/link/board-b-to-board-a-long-code-markhigh-rx-k11-plus8-20261129T0222Z.long-code-pilot.json), [two-pair repeat comparison](../evidence/physical/link/board-b-to-board-a-long-code-markhigh-rx-k11-plus8-repeat-20261129T0223Z.long-code-pilot.json), [first replay](../evidence/physical/link/board-b-to-board-a-long-code-markhigh-rx-k11-plus8-20261129T0222Z.long-code-pilot.replay-20261129T0225Z.json), and [repeat replay](../evidence/physical/link/board-b-to-board-a-long-code-markhigh-rx-k11-plus8-repeat-20261129T0223Z.long-code-pilot.replay-20261129T0225Z.json). This is known-code detection through a relative, undocumented E4 estimator only; payload reception remains INCONCLUSIVE.

The offline replay and synthetic-screen tools now accept an explicit E4 period tolerance while preserving the previous ±0.5% default. At ±2%, the seeded screen retained 499/500 positive controls and had zero false hits in six 500-trial null classes: [screen receipt](../evidence/offline/long-code-e4-pilot-start500ms-period002-gate080-seed8266-500trials.json). Reanalysis of the five earlier `k=12` physical pairs at this wider tolerance still detected only 2/5 and increased several radio-off baseline scores: [01:18](../evidence/physical/link/board-b-to-board-a-long-code-rx-plus8-k12-20261129T0118Z.long-code-pilot.replay-period002-20261129T0218Z.json), [01:33](../evidence/physical/link/board-b-to-board-a-long-code-markhigh-rx-plus8-k12-20261129T0133Z.long-code-pilot.replay-period002-20261129T0218Z.json), [01:43](../evidence/physical/link/board-b-to-board-a-long-code-markhigh-rx-plus8-k12-gate080-20261129T0143Z.long-code-pilot.replay-period002-20261129T0218Z.json). Therefore the default search remains ±0.5%; this does not establish a general receiver timing tolerance.

Final status-only probes after the long-code test identified Board A / COM21 as RX 0.1.10 radio-off with AGC restored and Board B / COM24 as TX 0.1.14 radio-off with shutdown checks passed: [Board A](../evidence/physical/rx/board-a-post-k11-long-code-20261129T0223Z.json), [Board B](../evidence/physical/tx/board-b-post-k11-long-code-20261129T0223Z.json). That long-code test decoded no payload. A separate fixed ASK frame was subsequently decoded through E4; calibrated RF amplitude, spectrum, EIRP and compliance remain NOT-RUN.

## Fixed ASK frame TX 0.1.15 — 2026-11-29

Board B / COM24 was reflashed to TX 0.1.15 after reidentification and validating the [288,672-byte image](../dist/tx-0.1.15/sdr8266-tx-fixed-2412-0.1.15.bin) and its [build receipt](../evidence/build/tx-fixed-2412-0.1.15.json). SHA-256 is `CF92AE7E1FF5BDE16EB39A63DAD09D9E5731D04B6B448C7E162B80AD27F6680A`. The image supports a fixed `55 d3 01 a5 f5` two-level ASK frame at 33.33 bit/s, channel 1 / 2412 MHz, with explicit arm/start, radio-off startup and 1.4 s hard gate.

Across three matched Board B TX / Board A RX pairs at `k=11`, RF0/VGA0, 4,096 IQ_EST results and 16x E4 stride, the frame decoder recovered sync, sequence `01`, payload `a5` and CRC `f5` in 3/3 active captures; all three radio-off baselines had no frame decode. Capture transport and three TX completion/shutdown checks passed. The CF32/IQ-magnitude path did not decode. See the [one-pair receipt](../evidence/physical/link/board-b-to-board-a-ask-level-k11-20261129T0249Z.ask-link.json), [two-pair repeat receipt](../evidence/physical/link/board-b-to-board-a-ask-level-k11-repeats-20261129T024932Z.ask-link.json), [three hash-checked offline replays](../evidence/physical/link), and [physical report](TX-PHYSICAL-TEST.md#fixed-40-bit-ask-frame--2026-11-29). Earlier TX 0.1.14 gated-OOK attempts are also retained and failed to resolve the frame sync/CRC: [initial](../evidence/physical/link/board-b-to-board-a-ask-k11-20261129T0233Z.ask-link.json) and [RX-first](../evidence/physical/link/board-b-to-board-a-ask-k11-rxfirst-20261129T0238Z.ask-link.json).

The host reanalysis suite passes 191 tests, Python compileall passes, and `git diff --check` passes. A later `k=10` repeat passed 3/3 in each board direction, again with 0/3 baseline decodes: [Board B TX → Board A RX comparison](../evidence/physical/link/board-b-to-board-a-ask-level-k10-20261129T030558Z.ask-link.json) and [Board A TX → Board B RX role-reversed comparison](../evidence/physical/link/board-a-to-board-b-ask-level-k10-20261129030944.ask-link.json). Each of the six captures passed a separate [hash-checked offline replay](../evidence/physical/link). Board roles were restored afterward; current status-only probes identify Board A RX 0.1.10 and Board B TX 0.1.15 as ESP8266EX / 4 MiB devices with radios off: [Board A](../evidence/physical/rx/board-a-final-restored-20261129031200.json), [Board B](../evidence/physical/tx/board-b-final-restored-20261129031200.json). This remains one fixed-frame functional demonstration. Arbitrary frames, broader timing or power margin, continuous communication, calibrated RF output and compliance remain unqualified.

## ASK PLL offset and cadence screen — 2026-11-29

The [TX physical report](TX-PHYSICAL-TEST.md#ask-frame-cadence-and-independent-pll-offset-screen--2026-11-29-0436-0500-utc) catalogs eight three-pair aggregate receipts and adjacent raw capture/replay sidecars. All 48 full captures passed physical transport integrity and hash-checked offline replay integrity. All 24 complete source schedules passed completion/shutdown; the 12 noncenter TX offset schedules also verified center restore. One superseded host parser attempt is retained separately and records a bounded 18-symbol start followed by verified ESTOP/center restoration.

Evidence disposition: fixed E4 frame decode **PASS** for centered and TX +8 at `k=11`/16× (3/3 each), **INCONCLUSIVE** for TX −8 at the same settings (2/3), and **INCONCLUSIVE** across centered/RX ±8/TX ±8 at `k=12`/4×. Complex-I/Q exact frame decode is **NOT-DEMONSTRATED** in all 24 active captures. No absolute carrier, power, sensitivity, spectrum, EIRP or compliance measurement was made. Status-only receipts confirm Board A radio-off/AGC-restored and Board B radio-off/PLL-centered after the screen.

## Mirrored receiver gain order — 2026-11-29

The fixed/AGC/AGC/fixed `k=11` follow-up is preserved by the [physical aggregate](../evidence/physical/link/board-b-profile-0-to-board-a-mirrored-gain-k11-20261129T051614Z.json), four per-pair ASK receipts and raw IQ/E4 captures, eight [hash-checked offline replay receipts](../evidence/physical/link/board-b-profile-0-to-board-a-mirrored-gain-k11-replay-20261129T051912Z.json), and preflight/postflight status probes. All eight transport captures and replays passed integrity checks; all four bounded TX schedules completed and shut down. E4 decoded fixed-gain profile 0 in 2/2 captures and AGC in 0/2; two AGC baselines and one active AGC capture contain partial candidates and remain INCONCLUSIVE. CF32/IQ-magnitude yielded no CRC-valid frame. This is a small matched-order result, not a calibrated receiver or causal AGC measurement. The reusable [physical runner](../tools/run_ask_gain_mirrored_screen.ps1) enforces ESP8266 identity, radio-off preflight/postflight and per-frame shutdown checks.

The paired-stream timing/DC/quantization comparison is the [offline analysis receipt](../evidence/offline/board-b-profile-0-to-board-a-mirrored-gain-k11-iq-e4-phase-vector-20261129T1110Z.json). It verifies the physical UART and sidecar hashes, exact 4:1 CF32/E4 rate/index relation, and independent replay. At E4-derived timing, the two fixed-gain frame captures show strong E4 in-sample mark/space separation; CF32 magnitude is inconsistent and paired-off mean/median DC subtraction recovers no CRC-valid frame. An exploratory in-sample complex-vector fit gives 55% and 62.5% accuracy on the two fixed captures, while both matched radio-off projections give 50%; their fitted directions differ by 125.34°. These known-bit measurements are not a decoder or calibrated RF result. Reproduce with [analyze_ask_iq_e4.py](../tools/analyze_ask_iq_e4.py).

## RX_IQ raw-register experiment — 2026-11-29 11:36–11:53 UTC

RX 0.1.11 adds an opt-in sparse raw sidecar for candidate registers `0x60000580..0x6000058C`, captured at one snapshot per eight output IQ_EST records and capped at 2,048 IQ_EST outputs. Two Board B TX 0.1.16 / Board A RX 0.1.11 profile-0 pairs on channel 1 / 2412 MHz produced four 2,048-result captures; all IQ/E4/moment wire frames passed integrity. Active E4 replay decoded the fixed frame 2/2, radio-off controls decoded 0/2, and CF32 magnitude decoded 0/2. Every raw register word was exactly zero in all active and off snapshots. The analysis reports no correlations for constant input and explicitly leaves field semantics unverified.

This is only a direct MMIO-read result. The pinned SP8ESA receiver note describes these locations as second-order statistics based on `ram_rxiq_get_mis`, but the local RX path does not call that routine. The installed core's `libphy.a` contains the nontrivial symbol, while its usable prototype and call preconditions remain unresolved. Do not present the zeros as verified second-order statistics or as evidence against the upstream report. See the [physical RX report](RX-PHYSICAL-TEST.md#sparse-rx_iq-register-observation--2026-11-29-1136-1141-utc), [analysis receipt](../evidence/offline/board-b-profile0-rxmom-rx0111-analysis.json), [link receipt](../evidence/physical/link/board-b-profile0-rxmom-rx0111-20261129T1136Z.ask-link.json), and the independently hash-checked [active/off replay receipts](../evidence/physical/link). Board A / COM21 was then reflashed with the same RX 0.1.11 image using esptool 4.14.0; write-hash verification passed, and the next identity probe reported 8,128 free heap, AGC restored and radio off ([flash](../evidence/physical/rx/board-a-flash-rx0111-verified-20261129T1153Z.json), [status](../evidence/physical/rx/board-a-post-verified-rx0111-flash.json)). Board B / COM24 TX 0.1.16 independently passed its radio-off/shutdown probe ([status](../evidence/physical/tx/board-b-final-after-rx0111-write.json)).

## RX second-order routine SDK and ROM inspection — 2026-11-29 12:09–12:40 UTC

The pinned Arduino ESP8266 core selects `NONOSDK22x_190703` by default for RX; the `libphy.a` hash and `nm`/`objdump` evidence are recorded in the [audit receipt](../evidence/offline/rx-iq-get-mis-sdk-audit.json). `ram_rxiq_get_mis` is defined in `phy_chip_v6_cal.o`, referenced by `phy_chip_v6.o`, and installed by `register_chipv6_phy` at PHY table slot 18. The function reads the four candidate words, shifts them based on `a2`, performs multiword arithmetic and writes two output bytes through `a7`. The SDK RAM helper `ram_rxiq_cover_mg_mp` at object offset `0x1f30` calls slot 18 at `0x1ff6` with a two-byte output buffer.

A read-only 64 KiB ROM capture from Board A / COM21 (ESP8266EX) confirms that the parallel `rom_rxiq_cover_mg_mp` helper also loads and calls slot 18 at ROM addresses `0x40008c0f` and `0x40008c15`. The caller supplies a two-byte output buffer. The exact argument meanings and the application operation that reaches either cover helper remain unresolved; no direct call was made and no callback result was captured. Board A returned to RX 0.1.11, AGC restored, radio off; Board B reports TX 0.1.16 and radio off. This evidence does not change the direct raw-read finding: the all-zero snapshots are not callback output and neither validate nor refute the upstream second-order-statistics claim. The raw ROM dump remains in a private temporary location and is not committed. See the [audit note](../research/ram-rxiq-get-mis-audit.md) and [RX physical report](RX-PHYSICAL-TEST.md#sdk-ram_rxiq_get_mis-and-board-a-rom-caller-audit--2026-11-29).

The follow-up [CF32/E4 spectral receipt](../evidence/offline/board-b-profile0-rxmom-rx0111-spectrum-analysis.json) hash-checks and replays both direct active/off pairs. The output cadence is 1,112.935 CF32 records/s and about 278.234 E4 values/s; their common bin spacing is 0.543 Hz. E4 decodes the owned profile-0 frame in 2/2 active captures, while CF32 magnitude and baseline-mean-corrected magnitude both yield 0/2 CRC-valid frames. The periodograms are labelled in estimator-output sequence coordinates, not RF frequency or bandwidth. Most CF32 complex AC-periodogram power is above four times the symbol rate, whereas almost all separate E4 statistic power is below one symbol rate. The result documents a CF32/E4 path divergence and does not identify its cause.

RX IQ_EST mode 1 was built as ESP8266 firmware 0.1.12, physically written and hash-verified on Board A, then compared with mode 0 on the same bounded 2412 MHz ASK source and capture settings. Each mode has five active/off pairs: E4 decodes 5/5 for both modes, CF32 magnitude decodes 0/5 for both, and radio-off controls remain negative. Mode 1's post-hoc E4-timed CF32 known-bit statistic averages 50.5% in-sample accuracy versus 42.5% for mode 0, but remains near chance and never produces a CRC-valid CF32 frame. The comparison is **INCONCLUSIVE** for any mode-1 benefit; its periodogram ratios are sequence-domain measurements, not RF SNR. The [comparison receipt](../evidence/offline/board-b-profile0-rxmode0-vs-mode1-5pairs.json) links all four analysis files and their physical source receipts. Board A was restored to RX 0.1.11, AGC and radio-off; Board B remains TX 0.1.16 radio-off. The tested [0.1.12 image](../dist/sdr8266-rx-iqest-0.1.12.bin) and [build receipt](../evidence/build/rx-iqest-0.1.12.json) are retained.

## RX clock comparison and expanded prior art — 2026-11-29

RX 0.1.17 at 160 MHz was matched against RX 0.1.16 at 80 MHz on Board A using the same 1,024-output D=15 / 100 kHz low-IF capture and fixed Board B 2412 MHz source. Active output cadence increased from 13.93k/s to 25.32k/s (1.82×); all 384 IQ/E4 transport frames passed, but no low-IF frame decoded. The experiments were sequential, so source-on/off contrast does not isolate the clock effect. See the [matched clock report](RX-PHYSICAL-TEST.md#matched-d15-80160-mhz-screen--2026-11-29-1635-1637-utc) and [RX 0.1.17 build receipt](../evidence/build/rx-iqest-0.1.17.json).

The additional prior-art search identified [ESPBoOm8266](https://github.com/kaboom748/ESPBoOm8266/tree/6f50a340946980ca5411afb172490515c110f8dd), a separate GPL-3.0 finite raw-I/Q burst path, and [ESPBoOm8266TX](https://github.com/kaboom748/ESPBoOm8266TX/tree/e165a46e6718a07abdcfaf2ca53cdb687dd75e07), a gated-carrier/web controller. They remain read-only references; no source was copied or firmware executed. An independently written local raw-burst target has since been flashed and exercised with a controlled owned source. See the [reconstruction note](ESPBOOM8266-RAWIQ.md), [physical RX report](RX-PHYSICAL-TEST.md#finite-raw-iq-capture-reconstruction--2026-11-29-1711-1722-utc) and [specimen instructions](../specimens/rawburst/README.md) for the result and limits.

## ESPBoOm8266 raw-I/Q host reconstruction — 2026-11-29

A source-clean host path now decodes the pinned reference's 32-bit word and little-endian 20-bit compact formats into dimensionless CF32, with explicit `A − jB` ordering, `/512` normalization, a user-supplied unmeasured sample rate, and unknown continuity outside the finite payload. The deterministic [fixture](../evidence/offline/rawburst-tone-256/fixture.json) contains both representations of one 256-sample 128 kHz synthetic tone. The two decoded CF32 files have the same SHA-256; the [conversion receipts](../evidence/offline/rawburst-tone-256) preserve input/output hashes and metadata. No ESP8266 or RF path was used for that host reconstruction. The independent target passes its linked map gate and has since completed 20 bounded physical CAP20 captures; the ±12 response passed while the preregistered multilevel linearity gate failed. Details and the candidate near-DC limitation appear below.

## ESP8266 raw-burst physical qualification — 2026-11-29 17:11–17:22 UTC

Board A / COM21 ran the source-clean rawburst 0.1.0 target for four controlled 2,048-sample captures against Board B / COM24's fixed channel-1 / 2412 MHz low-power toneburst. Every CAP20 payload was 5,120 bytes and passed CRC, exact sample count, unwritten/overrun/guard checks and Board A's post-capture radio-off readback. All four source sessions returned TX_STOPPED with their shutdown checks passing. The pinned target image and static SRAM placement receipt are linked in the catalogue row above.

The fourth capture's request-to-payload interval was 576.21 ms (71.09 kbit/s effective payload), and request-to-END was 581.83 ms. These include snapshot time, protocol header/end and host scheduling; they are not pure UART goodput. Trigger-to-DONE was 4,138 CPU cycles at the target's 80 MHz clock setting. The 40 MS/s decode value is a user-supplied replay assumption, not a measured sample clock. The fourth replay has 0 Hz strongest bin, −7.48 dBFS strongest-bin level and dimensionless RMS 0.49474. A centered source and receiver DC cannot be distinguished with this active-only test. Raw source-off capture was not taken to avoid uncontrolled ambient RF.

Thus finite acquisition, transfer integrity and radio-off recovery are **PASS**. Source-specific raw-I/Q detection is **INCONCLUSIVE**; calibrated sample rate, RF power/frequency/spectrum, sensitivity, bandwidth, continuous DMA safety and third-party frame reception are **NOT-RUN**. Board A was restored to RX 0.1.16 / 80 MHz with AGC and radio off; Board B remains TX 0.1.16 with shutdown checks passing and radio off ([Board A](../evidence/physical/rx/board-a-post-rawburst-repeat-restore-20261129T1722Z.json), [Board B](../evidence/physical/tx/board-b-post-rawburst-repeat-20261129T1722Z.json)).

## Controlled raw-burst TX-offset response — 2026-11-29 17:36–17:42 UTC

Four additional Board A / COM21 rawburst captures used Board B / COM24's fixed low-power channel-1 source, two at requested TX PLL +12 units and two at −12. Four previously collected center captures were analyzed as controls. All eight CAP20 payload hashes and exact sample counts passed; each offset trial acknowledged its requested setting and verified TX stop, center-offset restoration and post-capture radio-off state. The [analysis receipt](../evidence/physical/rx/rawburst-offset-scan-with-center-portable-20261129T1742Z.analysis.json) reports minimum offset-capture lag-one coherence 0.99846 and a median plus-minus phase-slope difference 0.00061147 cycles/sample. This exceeds the predeclared 0.0001 cycles/sample response threshold and passes as a repeated response to the controlled TX offset.

At the supplied 40 MS/s replay assumption, that delta is 24.46 kHz versus the nominal requested 23.44 kHz. Neither the replay sample rate nor TX PLL step is calibrated, and firmware has no TX gate-state readback exactly at the raw snapshot instant. Therefore this result supports a relative source-correlated sample-domain response; it does not establish absolute frequency, RF output level, sensitivity, receiver bandwidth, continuous acquisition or compliance. The follow-up ends with fresh radio-off probes: [Board A RX 0.1.16, AGC restored](../evidence/physical/rx/board-a-post-rawburst-offset-20261129T1742Z.json) and [Board B TX 0.1.16, center PLL offset and shutdown checks](../evidence/physical/tx/board-b-post-rawburst-offset-20261129T1741Z.json). Original private flash backups remain unchanged.

## Raw-burst multilevel offset characterization — 2026-11-29 17:47–17:54 UTC

The follow-up preregistered two captures at every TX PLL setting in −12, −9, −6, −3, 0, +3, +6, +9 and +12 units, with four existing center captures retained. All 20 sample payloads passed hash/count/CAP20 and firmware integrity checks; all 16 nonzero-offset source schedules acknowledged the setting and verified stop, center restoration and post-capture radio-off. The [multilevel analysis receipt](../evidence/physical/rx/rawburst-offset-multilevel-fit-20261129T1752Z.analysis.json) records every capture and the fitted group medians.

The predeclared whole-range result is **FAIL**: group medians are nonmonotonic and linear-fit R² is 0.8063 versus the required 0.95. Minimum measured lag-one coherence is 0.9911. The negative-and-center branch has R² 0.3730; the post-hoc center-to-positive branch is monotonic with R² 0.9723. The two −9 estimates span 0.050–0.925 phase cycles across 2,048 samples, conditional on the supplied 40 MS/s rate. Near-zero IF combined with mean removal and short capture length is a candidate explanation, not a verified cause. The earlier ±12 contrast gate remains PASS but does not qualify full-range tuning or calibrated frequency.

After the scan, Board A was restored to RX 0.1.16 / 80 MHz with AGC and radio off ([verified flash](../evidence/physical/rx/board-a-restore-rx0116-after-multilevel-20261129T1753Z.log), [identity](../evidence/physical/rx/board-a-post-rawburst-multilevel-20261129T1754Z.json)). Board B remains TX 0.1.16, offset zero, shutdown checks passing and radio off ([status](../evidence/physical/tx/board-b-post-rawburst-multilevel-20261129T1754Z.json)).

## Rawburst fixed-RX-LO scan — 2026-11-29 18:20–18:24 UTC

Rawburst 0.1.1 added bounded RX PLL requests ±12 units with explicit disclosure that the private SDK helper has no hardware readback. Board A / COM21 ran +12 while Board B / COM24 emitted the existing fixed low-power four-pulse toneburst on channel 1; its requested TX offsets were interleaved across −12, −9, −6, −3, 0, +3 and +6, twice each. The [run receipt](../evidence/physical/rx/rawburst-rxlo-offset-20261129T1825Z/scan-run.json) links 14 CAP20 payloads and their capture sidecars. The independent [analysis receipt](../evidence/physical/rx/rawburst-rxlo-offset-20261129T1825Z/scan-analysis.json) rechecks every payload hash. All 14 captures passed count/CRC/map/guard/overrun/unwritten and receiver radio-off checks; all source stops, TX center restores and shutdown checks passed.

The predeclared response gate **PASS**es with two captures per setting, minimum lag-one coherence 0.99397, monotonic group medians and R²=0.95366 (threshold 0.95). Under the uncalibrated 40 MS/s replay assumption the fitted response is 915.0 Hz per requested TX PLL unit; the nominal setting is 976.56 Hz/unit. The receiver has no PLL readback, and TX gate status was not exposed at the exact capture instant. This supports a repeatable setting-correlated sample-domain response, not calibrated RF frequency, power, bandwidth, sensitivity or compliance. Board A was restored to hash-verified RX 0.1.16 / 80 MHz, AGC restored and radio off ([flash](../evidence/physical/rx/board-a-restore-rx0116-after-rxlo-scan-20261129T1824Z.log), [identity](../evidence/physical/rx/board-a-post-rxlo-scan-20261129T1824Z.json)); Board B remains TX 0.1.16, centered and radio off ([status](../evidence/physical/tx/board-b-post-rxlo-scan-20261129T1824Z.json)).

## Role-reversed RX-LO replication — 2026-11-29 18:37–18:38 UTC

The receiver and source roles were reversed: Board B / COM24 ran rawburst 0.1.1 RX +12 and Board A / COM21 ran the fixed TX 0.1.16 source. The [run receipt](../evidence/physical/rx/rawburst-rxlo-role-reversed-20261129T1840Z/scan-run.json) and [hash-rechecking analysis](../evidence/physical/rx/rawburst-rxlo-role-reversed-20261129T1840Z/scan-analysis.json) preserve all 14 captures. Every CAP20 count/CRC/hash/integrity and off-state check passed; every bounded source stop and center restore check passed. The preregistered response gate is **FAIL**: minimum coherence 0.99765, group medians nonmonotonic and R²=0.91944 (threshold ≥0.95). This scan was analyzed separately from the first pairing (R²=0.95366); the response did not replicate across receivers. PLL controls and sample rate remain uncalibrated, and source gate state at capture is unobserved. No absolute RF or compliance claim follows.

Both boards were restored with verified images and fresh status-only probes: [Board A RX 0.1.16, AGC restored and radio off](../evidence/physical/rx/board-a-post-rxlo-reversed-20261129T1841Z.json); [Board B TX 0.1.16, centered with shutdown checks passing and radio off](../evidence/physical/tx/board-b-post-rxlo-reversed-20261129T1841Z.json). The original private full-flash backups remain outside the repository.

## TX 0.1.18 gate-window and rawburst RX-LO qualification — 2026-11-29 19:05–19:25 UTC

The TX 0.1.17 admission check failed before CAP20. Its read-only gate query took 4,461 µs; firmware readback reported 6,700 µs remaining, leaving a conservative 2,239 µs at the host reply against the required 2,500 µs. No CAP20 request or payload was produced. The [admission receipt](../evidence/physical/rx/rawburst-rxlo-livegate-probe-20261129T1905Z/admission-failure.json) classifies this as a source-gate admission failure, not an RX failure. Recovery confirmed Board B / COM24 radio off with RX PLL center restore issued and verified; Board A / COM21 reported source completion, shutdown checks and TX PLL center restoration.

TX 0.1.18 adds an explicit one-shot `RAWBURST_WINDOW`: a 30 ms tone-gate pulse with an independent 100 ms SDK gate deadline and a read-only `TX GATE?` query. Startup remains radio-off and the pulse requires explicit operator arm/start. The [target build receipt](../evidence/build/tx-fixed-2412-0.1.18.json) records the 289,728-byte image and SHA-256 `B09CF8EA83371D79746EE87E174FBE67F44F33D3C161A09EBB7F877424F93A2C`; the exact image is [dist/tx-0.1.18/sdr8266-tx-fixed-2412-0.1.18.bin](../dist/tx-0.1.18/sdr8266-tx-fixed-2412-0.1.18.bin).

The one-shot physical CAP20 probe is **PASS** for finite acquisition, transport integrity and bounded-source shutdown. It captured 2,048 signed complex samples (5,120 bytes; SHA-256 `8B1F4CB50B04588551CC522FEC64EA33D36E024707DA2AF4030DB69AF90EB76A`). Gate readback was active with 27,332 µs at firmware readback and a 23,307 µs conservative lower bound at host reply; query RTT was 4.025 ms, and the CAP20 write followed the reply by 0.0303 ms. Payload transfer completed 596.483 ms after the host request (68.669 kbit/s effective, including capture, framing and host scheduling). The firmware reported the 30 ms window complete, radio off and TX PLL center restoration verified; the receiver ended radio-off with RX center restoration issued. See the [payload sidecar](../evidence/physical/rx/rawburst-rxlo-window-probe-20261129T1914Z/probe.cap20.capture.json) and [payload](../evidence/physical/rx/rawburst-rxlo-window-probe-20261129T1914Z/probe.cap20). The nominal 40 MS/s is user-supplied, not measured; requested PLL offsets are uncalibrated, and the gate query does not timestamp the internal sample trigger. No absolute RF, sensitivity, bandwidth or compliance claim follows.

The separate 14-capture TX 0.1.18 scan has **PASS** for all CAP20/count/hash/CRC/guard checks, live-gate readback admission, source shutdown, RX off and PLL-center restoration. Its independent [analysis receipt](../evidence/physical/rx/rawburst-rxlo-window-20261129T1915Z/scan-analysis.json) is **FAIL** only on the preregistered R² criterion: minimum coherence 0.998695 and all seven group medians are monotonic, but R²=0.9490436 is below 0.95. This is a narrow failure of the requested-setting phase-slope fit, not evidence that the bounded source or capture transport failed. Keep this scan separate from earlier pairings: TX/RX PLL requests and the 40 MS/s replay rate remain uncalibrated, so there is no absolute frequency or RF-output result.

A subsequent independent 14-capture run is preserved in [rawburst-rxlo-window-repeat-20261129T1917Z](../evidence/physical/rx/rawburst-rxlo-window-repeat-20261129T1917Z/scan-run.json) and its separate [analysis](../evidence/physical/rx/rawburst-rxlo-window-repeat-20261129T1917Z/scan-analysis.json). It is **PASS** against the same requested-setting response gate: two captures per each of seven offsets, minimum coherence 0.9991074, monotonic increasing group medians and R²=0.9874818. This is an independent run result and is not pooled with or used to change the 19:15 **FAIL** (R²=0.9490436). The pass establishes only the preregistered relative sample-domain response in that run; requested PLL units and 40 MS/s replay rate are uncalibrated, and it does not supersede the earlier role-reversed replication failure.

The third independent sweep, [run receipt](../evidence/physical/rx/rawburst-rxlo-window-third-20261129T1921Z/scan-run.json) and [hash-rechecking analysis](../evidence/physical/rx/rawburst-rxlo-window-third-20261129T1921Z/scan-analysis.json), also passed 14/14 CAP20 transport and recovery checks but **FAILS** the response gate. Its group medians remain strictly monotonic increasing; one TX +6 capture has a sign-inconsistent slope (+0.0006923 cycles/sample versus −0.0003095 in its paired capture), producing R²=0.7417775 despite minimum coherence 0.9940574. The 19:15, 19:17 and 19:21 outcomes remain separate: **FAIL / PASS / FAIL**.

A fourth, opposite-sideband sweep used requested RX −12 with TX −6..+12. Its [preregistration](../evidence/physical/rx/rawburst-rxlo-opposite-sideband-preregistration-20261129T1923Z.json), [run receipt](../evidence/physical/rx/rawburst-rxlo-opposite-sideband-20261129T1923Z/scan-run.json) and [analysis](../evidence/physical/rx/rawburst-rxlo-opposite-sideband-20261129T1923Z/scan-analysis.json) preserve 14/14 capture/recovery PASS and response-gate **FAIL**: minimum coherence 0.7800703, nonmonotonic group medians and R²=0.3639067. The near-DC relative +6 group produces a large unstable phase slope in the supplied-rate analysis.

A fifth scan held requested RX +12 and excluded TX +6 so all six TX groups (−12..+3) remained at least nine requested units apart from the receiver setting. The [preregistration](../evidence/physical/rx/rawburst-rxlo12-away-from-dc-preregistration-20261129T1925Z.json), [run receipt](../evidence/physical/rx/rawburst-rxlo12-away-from-dc-20261129T1925Z/scan-run.json) and [analysis](../evidence/physical/rx/rawburst-rxlo12-away-from-dc-20261129T1925Z/scan-analysis.json) report 12/12 CAP20 and recovery checks **PASS**, but response-gate **FAIL**: minimum coherence 0.9995202, one inversion between the −9 and −6 group medians, and R²=0.9266436. Excluding the earlier near-DC relative endpoint did not clear the full gate. Across all five scans, results are **FAIL / PASS / FAIL / FAIL / FAIL**. Repeatable controlled-setting source attribution/tuning response remains **INCONCLUSIVE**, although the rawburst acquisition and recovery path pass. Keep all scans separate; do not pool captures or generalize the single passing scan.

## Fixed-TX receiver-offset near-DC spread screen — 2026-11-29 19:35–19:42 UTC

This was a separate receiver comparison, not another source-offset scan. Board A / COM21 held TX 0.1.18 at requested +6 on channel 1; Board B / COM24 ran rawburst 0.1.1 at requested RX +12, 0 and −12, in 12 balanced blocks (12 captures per setting), 2,048 samples each. All 36 CAP20 payloads passed count/hash/integrity and recovery checks; source shutdown and TX-center restoration passed. Each receiver sidecar reports radio-off after capture and the center-restore command state; at RX offset 0, the firmware records no restore command because it was already centered. The RX PLL helper has no hardware readback, so these are command/software checks, not measured physical LO offsets. See the [preregistration](../evidence/physical/rx/rawburst-fixedtx-rxlo-preregistration-20261129T1935Z.json), [run accounting](../evidence/physical/rx/rawburst-fixedtx-rxlo-20261129T1942Z/scan-run.json), [independent analysis](../evidence/physical/rx/rawburst-fixedtx-rxlo-20261129T1942Z/scan-analysis.json) and [per-capture sidecars/raw payloads](../evidence/physical/rx/rawburst-fixedtx-rxlo-20261129T1942Z).

The preregistered symmetric near-DC spread hypothesis is **INCONCLUSIVE**. The far requested relative +18 control (RX −12) had dominant slope sign in 12/12, MAD 1.8181e−5 cycles/sample and minimum group coherence 0.9942. At relative −6 (RX +12), MAD was 7.6109e−6 (0.4186× far), with zero reversals and greater absolute deviation in 2/12 blocks. At relative +6 (RX 0), MAD was 3.9305e−4 (21.618× far), with four sign reversals and greater deviation in 11/12 blocks. This is an observed one-sided +6 asymmetry in these short, user-rate-conditioned sample records, not symmetric support for a near-DC effect. The 40 MS/s replay rate is supplied, not measured; requested PLL settings are uncalibrated. No frequency calibration, bandwidth, sensitivity, continuous-capture or general receiver qualification follows, and these captures are not pooled with the five prior RX-LO scans.

## Cross-common-mode requested +6 phase-spread screen — 2026-11-29 20:05–20:07 UTC

This preregistered follow-up tested whether the relative +6 phase-slope spread followed the requested relative setting across common-mode RX/TX requests. Board A / COM21 supplied TX 0.1.18 single 30 ms `RAWBURST_WINDOW` pulses; Board B / COM24 ran rawburst RX 0.1.1. On channel 1 / nominal 2412 MHz, it captured five conditions in 12 balanced blocks (12 captures per condition; 60 total), each 2,048 samples. The [preregistration](../evidence/physical/rx/rawburst-plus6-commonmode-preregistration-20261129T2005Z.json), [run receipt](../evidence/physical/rx/rawburst-plus6-commonmode-20261129T2007Z/scan-run.json), [independent analysis](../evidence/physical/rx/rawburst-plus6-commonmode-20261129T2007Z/scan-analysis.json) and [capture sidecars and payloads](../evidence/physical/rx/rawburst-plus6-commonmode-20261129T2007Z) retain the ordered data.

All 60 captures passed CAP20 payload/count/hash/recovery checks, source gate admission, and TX shutdown/offset-center restoration; receiver radio-off checks passed. Conservative gate-margin lower bounds at host reply ranged from 22.656 to 23.581 ms, above the required 2.5 ms. RX PLL settings have no hardware readback; capture metadata records requested configuration, not a measured receiver LO. The 40 MS/s replay rate is user-supplied, not measured.

The analysis is **INCONCLUSIVE** for general relative-offset attribution. The preregistered dominant-sign threshold is 11/12. One +18 far control, TX +12 / RX −6, had a positive dominant sign in only 9/12 captures (75%), so the far-control sign screen failed; the other +18 control, TX +6 / RX −12, met it at 11/12. Both requested +6 conditions showed elevated phase-slope MAD against their matched +18 controls: TX +6 / RX 0 was 49.50× with greater absolute deviation in 11/12 blocks; TX +12 / RX +6 was 13.01× with greater deviation in 9/12. The requested −6 condition (TX +6 / RX +12) was ambiguous at 1.11× its matched far control and 6/12 blocks. Minimum lag-one coherence was 0.8885, above the 0.8 eligibility threshold, but it does not override the failed far-control criterion.

Both +6 groups also had median centered relative code RMS around 0.026, compared with about 0.22 for the −6 and +18 groups. This is relative code-domain evidence consistent with weak-record phase-slope instability as a possible confound; it does not establish the cause, RF level, or a receiver capability. PLL units and the supplied sample rate remain uncalibrated, so no frequency-in-Hz or stable receiver-performance claim follows. Keep this experiment separate from the prior five source-offset scans and the 36-capture fixed-TX/RX-offset screen; do not pool their results.

### Post-hoc estimator/spectrum cross-check — 2026-11-29 20:16 UTC — DERIVED-DESCRIPTIVE

The offline [quality analyzer](../tools/analyze_rawburst_commonmode_quality.py), [quality module](../python/sdr8266/rawburst_quality.py) and associated [test module](../tests/test_rawburst_quality.py) revalidated all 60 CAP20 payloads against the capture hash chain and emitted a separate [quality receipt](../evidence/physical/rx/rawburst-plus6-commonmode-20261129T2007Z/quality-reanalysis.json), `DERIVED-DESCRIPTIVE` / `DESCRIPTIVE_ONLY`, chain SHA-256 `A396580513A93E6EBE191B48EF958B1BC9B59C438CB8D8CDF8F262E435536CC0`. It compares lag estimates at 1, 2, 4, 8, 16, 32, 64 and 128 samples plus full-record and four-segment Hann spectra from the same finite records; these are alternate analyses of the same samples, not independent physical measurements.

At lag one, the two requested +6 groups have slope MADs of 3.20e−4 and 4.51e−4 cycles/sample. Their longer-lag median slope estimates collapse toward zero and vary in sign; coherence also degrades at longer lags. By contrast, both +18 controls and the −6 group retain much tighter estimates from lag 8 onward, with median slopes near their lag-one values. The full 2,048-point FFT spacing is 1/2,048 = 0.0004883 cycles/sample, too coarse to resolve the nominal requested +6 offset under the supplied sample-rate/PLL assumptions. Both +6 groups' median non-DC peak is the −1 bin, the same as the −6 group, so the spectrum does not validate phase direction.

A deterministic signed-10-bit clean +6 tone at matched centered RMS 0.02566 has median lag-one absolute error 2.99e−6 cycles/sample and minimum coherence 0.99991. Low code RMS alone therefore does not explain the physical spread under this clean tone-plus-DC model. The fixture isolates estimator/quantizer behavior only; it is not an RF-path model. All physical sample and PLL rates remain uncalibrated, and the scan's receiver attribution remains **INCONCLUSIVE**.

## TX 0.1.19 OOK source-correlation scan — 2026-11-29 20:21–20:40 UTC

The TX 0.1.19 ESP8266 target build passed image-header/checksum validation: 289,824 bytes, SHA-256 `D71C33AE23C87911C0C84B47AEC922581558D70259508557EF1AD00F26AAD101`. It uses the pinned ESP8266 platform 4.2.1 / core 3.30102.0, 80 MHz CPU and 4 MiB ESP-12E profile. The [build receipt](../evidence/build/tx-fixed-2412-0.1.19.json), tracked [exact image](../dist/tx-0.1.19/sdr8266-tx-fixed-2412-0.1.19.bin), [per-image checksum manifest](../dist/tx-0.1.19/SHA256SUMS.txt) and [distribution checksum manifest](../dist/SHA256SUMS.txt) are retained.

Board A / COM21 passed status-only probes before and after the update, reporting TX 0.1.18/radio off then TX 0.1.19/radio off with shutdown checks passing. The post-scan Board A status also reports TX 0.1.19, radio off and shutdown checks passing. See the [pre-update status](../evidence/physical/tx/board-a-pre-tx0119-20261129T2023Z.json), [post-update status](../evidence/physical/tx/board-a-post-tx0119-20261129T2025Z.json) and [post-scan status](../evidence/physical/tx/board-a-post-ook-scan-20261129T2040Z.json). These status receipts contain no unique chip identifiers; the status probes themselves do not start custom transmission.

TX 0.1.19 implements `TX GATE?` telemetry for active state, gate readback, current fixed-frame symbol index, remaining symbol time and ASK scale code. The [host capture API](../python/sdr8266/rawburst_capture.py) selects only profile 0's first off/on symbols, checks the expected gate/symbol/ASK code and at least 2.5 ms conservative remaining time after serial-query RTT before CAP20. It issues TX STOP after the receiver's `DATA` header and before UART payload drain, then validates the stop response, capture CRC/END and shutdown/restoration checks. In this scan the stop acknowledgements recorded 5–7 frame bits started. This validates control and bounded acquisition/recovery behavior; it does not timestamp RF cessation.

The preregistered [plan](../evidence/physical/rx/rawburst-ook-source-correlation-preregistration-20261129T2033Z.json) and [run receipt](../evidence/physical/rx/rawburst-ook-source-correlation-20261129T2034Z/scan-run.json) describe 96 CAP20 captures / 48 pairs: 12 paired off/on observations at each of four requested settings (relative +6 twice, −6 control, and +18 far control). All 96 payload framing/hash checks and source gate/symbol/ASK63 telemetry checks passed; source stops, receiver radio-off state and requested receiver center-restore command checks also passed. RX PLL offset has no hardware readback, so restore evidence is command/firmware-side only; at requested RX offset 0 the receiver was already centered and no restore command was issued. The capture/recovery gate is **PASS** for this bounded finite protocol.

The corrected [analysis receipt](../evidence/physical/rx/rawburst-ook-source-correlation-20261129T2034Z/scan-analysis-corrected.json) is **INCONCLUSIVE** for the preregistered source-correlation claim. Its primary paired centered-RMS metric required at least 10/12 positive deltas and a positive median at both requested +6 settings. Each +6 setting had only 6/12 positive pairs; the TX +6 / RX 0 median was +0.018392 relative code units, while TX +12 / RX +6 was −0.057946. No +6 source correlation is established. Secondary measures are mixed: the far +18 control had positive DC-magnitude deltas in 10/12 pairs (median +0.039270 relative code units), while −6 had 7/12, TX +12/RX +6 had 6/12 and TX +6/RX 0 had 4/12. That post hoc far-control DC result is not evidence for a +6 response; raw-power deltas are also mixed.

The run supplied 40,000,000 samples/s but did not measure the physical sample rate; requested PLL units are uncalibrated and RX PLL has no hardware readback. Each capture reports 4,472 trigger-to-DONE CPU cycles (55.9 μs at the configured 80 MHz), which is CPU-cycle accounting and not a measured acquisition duration or sample cadence. The recorded mean DATA-header-to-source-finish-callback completion was 259.206 ms (range 257.956–260.238 ms); this includes the full stop/status completion path and is not an RF-off timestamp. Emission may continue during receiver shutdown. The captured acknowledgements only show that 5–7 frame bits had started. Host instrumentation added later now records separate DATA-header-to-STOP-write, TX_STOPPED-ack and full callback-completion times for future runs; it does not retroactively add those event times to these 96-capture receipts.

Accordingly, disposition is **PASS** for the bounded CAP20/capture-integrity/source-stop/recovery protocol, but **INCONCLUSIVE / NOT ESTABLISHED** for source-correlated receiver response. No calibrated RF frequency, amplitude, sensitivity, bandwidth, compliance, or continuous receiver capability is claimed.

## TX 0.1.19 ASK-level rawburst attempt 001 — INCOMPLETE

The [preregistration](../evidence/physical/rx/rawburst-asklevel-preregistration-20261129T2057Z.json) scheduled two read-back ASK levels and two receiver-only controls. Its [physical run receipt](../evidence/physical/rx/rawburst-asklevel-20261129T2105Z/scan-run.json) records all 24 ASK source captures passing, but all 24 controls timed out before receiver `INFO`; no CAP20 payload was produced for those controls. This is a host control-path failure and an **INCOMPLETE** run, not evidence for or against reception. The source board's initial/final status remained radio-off. No receiver-only ambient sample capture was made.

## TX 0.1.19 ASK-level versus OOK gate-off correlation — 2026-11-29 21:04–21:07 UTC

The corrected [preregistration](../evidence/physical/rx/rawburst-asklevel-controlled-preregistration-20261129T2104Z.json) uses 12 randomized blocks of ASK32, ASK63, and two controlled OOK gate-off states. All 48 finite CAP20 captures passed payload/hash/source-readback/stop/recovery checks. The [run receipt](../evidence/physical/rx/rawburst-asklevel-controlled-20261129T2105Z/scan-run.json) and its per-capture payloads/sidecars retain the sequence. The independent [analysis](../evidence/physical/rx/rawburst-asklevel-controlled-20261129T2105Z/scan-analysis.json) is **INCONCLUSIVE**: 9 positive, 2 negative and 1 zero ASK32-minus-ASK63 raw-energy deltas; median absolute ASK delta 0.006656 versus 0.046578 for paired OOK gate-off controls (ratio 0.143; required ratio 3.0). No ASK-level association is established. Fresh [post-scan board status](../evidence/physical/rx/board-a-board-b-post-asklevel-20261129T2106Z.json) reports both ESP8266EX radios off; Board A TX 0.1.19 shutdown checks pass and Board B RX 0.1.1 is centered. PLL and sample-rate calibration, RF output level, sensitivity and bandwidth remain NOT-RUN/INCONCLUSIVE.

## E4 fixed-frame repeatability follow-up — 2026-11-29

Three current three-pair E4 checks all passed finite capture integrity and TX completion/shutdown controls, but each yielded 0/3 active CRC-valid frames. The last trial restored the exact RX 0.1.10 / TX 0.1.16 versions that had passed 3/3 earlier that day, so the result is **INCONCLUSIVE** for repeatability and cannot be attributed to firmware from this non-contemporaneous comparison. See the [comparison summary](../evidence/physical/link/rx-e4-tx-revision-comparison-summary-20261129T212729Z.json), [three run receipts and capture artifacts](../evidence/physical/link), [historical 3/3 reference](../evidence/physical/link/board-b-profile-0-to-board-a-fixed-k11-20261129T042121Z.ask-link.json), and final [Board A / Board B radio-off status](../evidence/physical/link/board-pair-e4-txrev-control-postrun-20261129T212650Z.json). No calibrated RF property is inferred.

## Direct rawburst CAP20 workbench replay — 2026-11-29

The Windows workbench now opens a finite .cap20 capture directly when the adjacent .cap20.capture.json receipt validates. The reader checks result=PASS, the signed-10-bit A/B encoding and complex convention, normalization, sample count, exact payload length, SHA-256, radio-off post-state, and the explicitly unmeasured sample-rate flag before decoding CAP20. It preserves the original capture receipt for the measurement receipt and diagnostics. A damaged or mismatched capture is rejected before replacing the current replay input.

The workbench labels the supplied 40 MS/s as **assumed** in the spectrum title, frequency axis, and status line. It leaves capture gaps and dropped samples as unknown in the visible status and as null in the machine measurement receipt. CAP20 components remain dimensionless signed-code values (I=A/512, Q=-B/512), not calibrated RF amplitude. The test uses the recorded [Board A CAP20 capture](../evidence/physical/rx/rawburst-board-a-active-01.cap20) and its adjacent receipt; it opens no serial port, plays no audio, and causes no radio activity.

The first layout check exposed a genuine 900×580 footer overflow (909 requested pixels for a 900-pixel window); the redundant filename and longer status text were removed from the footer while the plot title retains the filename and the footer keeps rate basis, sample count, gaps, and drops. See the [initial failure receipt](../evidence/ui/workbench-cap20-replay-20261129T214151Z.json). The corrected [local committed-tree qualification](../evidence/ui/workbench-cap20-replay-committed.json) passes at 1180×760 with a 1164×544 plot and at 900×580 with an 884×364 plot. The initial hosted attempt at commit `adef6ac` failed because the 1024×768 runner clipped the requested 1180×760 window. Commit [`4d6e567`](https://github.com/techrote/SDR8266/commit/4d6e567) made the standard case screen-aware while retaining the 900×580 minimum; the hosted [receipt](../evidence/ui/workbench-cap20-replay-ci-46315252565.json) passes at 960×700 (944×484 plot) and 900×580 (884×364 plot). Both [push](https://github.com/techrote/SDR8266/actions/runs/46315252565) and [PR](https://github.com/techrote/SDR8266/actions/runs/46315261196) workflow runs pass, including all 337 Windows host tests and ESP8266 firmware builds. The desktop automation helper could not initialize, so screenshot-level visual inspection remains **NOT-RUN**; no screenshot, serial I/O, audio playback, or radio operation was used for these qualifications.

## Randomized three-profile ASK/E4 matrix — 2026-11-29 22:10–22:18 UTC

The preregistered [plan](../evidence/physical/link/ask-profile-matrix-preregistration-20261129T2210Z.json) randomized three immutable fixed-frame ASK profiles over three blocks. It retained nine matched source-active/radio-off CAP20 pairs (18 captures total), each 4,096 IQ_EST results with RX fixed RF0/VGA0, `k=11` and E4 decimation 16. All 18 hashes/framing/replays and all nine TX shutdown receipts passed.

Scalar E4 recovered the expected full profile/sequence/payload/CRC on all 9/9 active captures (3/3 per profile); radio-off baselines returned 0/9 exact frames. CF32 magnitude also returned 0/9 exact frames. The independent [hash-rechecking analyzer](../evidence/physical/link/ask-profile-matrix-20261129T2210Z.analysis.json) records PASS for this matrix, while cross-session repetition remains **INCONCLUSIVE** because the preceding same-firmware profile-0 session recorded 0/3. Capture integrity, within-session E4 recovery and across-session repeatability are distinct gates. This does not establish generic complex-I/Q decoding, arbitrary payloads, continuous communication, calibrated carrier/power, sensitivity, spectrum, bandwidth or compliance. Final [Board A](../evidence/physical/rx/board-a-post-profile-matrix-20261129221847Z.json) and [Board B](../evidence/physical/tx/board-b-post-profile-matrix-20261129221847Z.json) receipts show both radios off.

## Auxiliary COM12-to-dual-S3 finite snapshot experiment — 2026-11-29 22:59–23:12 UTC

Two counter-ordered sessions used the owner-confirmed extra ESP8266 COM12 as a bounded fixed-frame source and the matching WiDAC snapshot images on COM16 and COM27. Each session produced four 16,380-word snapshots (one source-off baseline and one source-active window on each S3); all eight 65,520-byte payloads passed CRC, tail-canary, register-restore and transfer checks. Both explicit COM12 profile-0 frames ended with frame-complete shutdown readbacks, and later read-only probes confirmed both S3s returned to radio-uninitialized startup. See the [first receipt](../evidence/physical/auxiliary/s3-pair-com12-com16-com27-20261129T2259Z/receipt.json), [reverse-order receipt](../evidence/physical/auxiliary/s3-pair-com12-com16-com27-20261129T2312Z-reverse-order/receipt.json) and hash-checking [counter-order analysis](../evidence/physical/auxiliary/s3-pair-counterbalanced-summary-20261129.json).

All four active/baseline code-RMS ratios were positive: 3.618× and 87.939× on COM16, 1.845× and 75.568× on COM27. Source-off baseline RMS moved 8.76× and 10.68× across sessions. With only one snapshot per condition per session, this is **INCONCLUSIVE** for source attribution and no frame decode was attempted. Native code magnitude is uncalibrated; the 16 MS/s setting is nominal and the capture is a finite snapshot, not a continuous stream. No calibrated frequency, power, spectrum, sensitivity, bandwidth, EIRP or compliance claim is made. The capture implementation and concise hardware record are in the [additional-specimen journal](../research/additional-specimens-20261129.md).

## Independent rawburst high-count cadence repeat — 2026-11-30 01:16 UTC

The preregistered repeat used a new randomized schedule seed and preserved the
same receiver, source, firmware, settings and thresholds as the initial
0.1.3 high-count run. All 25 captures and 25 TX_STOPPED checks passed. The
hash-verifying analyzer passed over 51 run artifacts and reproduced the exact
same 2.00390625 CCOUNT cycles/requested-word slope, R²=0.9999631, and per-count
medians. The conditional nominal source margin through observed DONE was at
least 21.664 ms, but direct gate readback at the acquisition instant and
host/USB queue delay are unavailable. Absolute RF acquisition sample rate is
still **INCONCLUSIVE**. See the [preregistration](../evidence/physical/rx/rawburst-cadence-high-count-repeat-preregistration-20261130.json),
[run and captures](../evidence/physical/rx/rawburst-cadence-high-count-repeat-20261130T0116Z),
[analysis](../evidence/physical/rx/rawburst-cadence-high-count-repeat-20261130T0116Z/scan-analysis.json)
and [postflight status](../evidence/physical/rx/board-a-post-highcount-repeat-20261130T0117Z.json).

## Independent ESP8266 receiver-unit cadence replication — 2026-11-30

The third ESP8266, Board C / COM12, independently reproduced the focused
rawburst 0.1.3 finite CAP20 counter slope against the same Board B / COM24 TX
0.1.18 source. All 25 captures and all 25 TX stop checks passed. The analyzer
verified 51 run artifacts and reports slope 2.00390625 CCOUNT cycles/requested
word, R² 0.9999631, and zero variation in per-block slopes. A radio-off
101-query calibration measured Board C CCOUNT at 80.001892 MHz, about 6 ppm
above Board A. These results strengthen board-to-board reproducibility of the
finite control/capture path; they still do not measure RF sample cadence.

- [Preregistered Board C method](../evidence/physical/rx/rawburst-cadence-board-c-independent-preregistration-20261130.json)
- [Raw captures and hash manifest](../evidence/physical/rx/rawburst-cadence-board-c-independent-20261130T0145Z)
- [Analysis](../evidence/physical/rx/rawburst-cadence-board-c-independent-20261130T0145Z/scan-analysis.json)
- [Board C CCOUNT calibration](../evidence/physical/rx/board-c-rawburst-ccount-calibration-20261130T0144Z.json)
- [Board C restoration/postflight](../evidence/physical/rx/board-c-post-independent-cadence-20261130T0145Z.json)

## Matched rawburst 80/160 MHz clock scaling — 2026-11-30

Board A and Board C each repeated the same randomized finite CAP20 scan at
160 MHz against Board B's bounded 30 ms source. Both 25-capture runs passed
all integrity/radio-off checks and all 25 source stop checks. Their slope was
4.0078125 CCOUNT cycles/requested word, twice the same-board 80 MHz slope of
2.00390625. Separate radio-off CCOUNT calibrations put both 160/80 normalized
wall-time ratios at approximately 1.0000; the preregistered wall-clock cadence
gate passed on both units. This measures finite first-observed-DONE timing,
not the undocumented RF ADC/sample clock. Absolute RF sample rate remains
**INCONCLUSIVE**.

- [Board A preregistration](../evidence/physical/rx/rawburst-cadence-board-a-160mhz-preregistration-20261130.json)
- [Board A captures and analyzer](../evidence/physical/rx/rawburst-cadence-board-a-160mhz-20261130T0225Z)
- [Board A normalized comparison](../evidence/physical/rx/rawburst-cadence-board-a-160mhz-20261130T0225Z/clock-scaling-comparison.json)
- [Board C preregistration](../evidence/physical/rx/rawburst-cadence-board-c-160mhz-preregistration-20261130.json)
- [Board C captures and analyzer](../evidence/physical/rx/rawburst-cadence-board-c-160mhz-20261130T0219Z)
- [Board C normalized comparison](../evidence/physical/rx/rawburst-cadence-board-c-160mhz-20261130T0219Z/clock-scaling-comparison.json)
- [160 MHz firmware image and build receipt](../dist/rawburst-0.1.4/sdr8266-rx-rawburst-160-0.1.4.bin)
- [Board A restored / Board C retained status](../evidence/physical/rx/board-a-post-restore-rawburst013-20261130T0227Z.json), [Board C status](../evidence/physical/rx/board-c-rawburst160-postflight-20261130T0221Z.json)

## Auxiliary ESP32-S3 receive and transport exploration — 2026-11-30

COM16 and COM27 independently ran the bounded receive-only ESP-SDR adaptation.
Both were returned to the known WiDAC app and verified radio-uninitialized.
Finite CAP20 and sparse-spectrum acquisition worked; gap-free host IQS was
measured at 8-bit complex / 125 ksample/s on both boards (~244 kB/s payload).
At 250 ksample/s the stream had sample-index gaps, and 2–8 Mbaud virtual-COM
settings did not raise the framed throughput ceiling. No calibrated stimulus
was available; absolute RF response remains NOT-RUN.

- [Specimen research journal](../research/esp32s3-sdr-rabbit-holes-20261130.md)
- [Safe receive specimen, pinned source patch and reproduction instructions](../specimens/s3-rabbit-hole/README.md)
- [COM16 capture and stream receipt](../evidence/physical/auxiliary/s3-rabbit-hole-20261130/com16/com16-experiment.json)
- [COM16 gap-free 8-bit / 125 ksample/s receipt](../evidence/physical/auxiliary/s3-rabbit-hole-20261130/rate-sweep/com16-iqs-baud2000000-experiment.json)
- [COM27 independent stream receipt](../evidence/physical/auxiliary/s3-rabbit-hole-20261130/com27/com27-iqs-baud2000000-experiment.json)
- [COM16 restored status](../evidence/physical/auxiliary/s3-rabbit-hole-20261130/com16-post-restoration-status.json) · [COM27 restored status](../evidence/physical/auxiliary/s3-rabbit-hole-20261130/com27-post-restoration-status.json)

## Cross-family S3 CAP20 admission attempt — 2026-11-30

The preregistered COM16 receiver / COM24 ESP8266-source experiment was
**ABORTED BEFORE TX**. Its single source-off CAP20 passed framing and CRC for
4,096 complex pairs (10,240 bytes; device-reported capture time 264 µs), but
host command-to-`RXACTIVE` latency was 59.9897 ms against the 20 ms admission
limit. This exceeded the fixed source's 30 ms window, so there were zero
source-on transmissions and zero paired trials. This is not an RF comparison;
source correlation, sensitivity, and relative RF response remain **NOT-RUN**.

Recovery passed: COM24 reports radio off and `TG 0 0 0 0`; COM16 was restored
app-only to the owner-held WiDAC image and reports radio uninitialized/off.
One earlier host setup attempt exited before sending a receiver command and is
not counted as a physical trial. The [final disposition](../evidence/physical/auxiliary/cross-family-com16-com24-20261130/final-disposition.json),
[source-off trial receipt](../evidence/physical/auxiliary/cross-family-com16-com24-20261130/source-off-trial.json),
[raw CAP20 payload](../evidence/physical/auxiliary/cross-family-com16-com24-20261130/source-off-cap20.bin),
and [operator summary](../evidence/physical/auxiliary/cross-family-com16-com24-20261130/result.md)
preserve the gate failure and safe-off checks. Next work is a no-RF latency
investigation of receiver initialization/admission; retain the 20 ms gate and
do not interpret a source-on result until a new preregistered plan can satisfy it.

## Cross-family S3 IQS source-off duration validation — 2026-11-30

The new continuous-IQS candidate passed its required 2.5 s source-off physical
check on COM16. The S3 returned 611 valid IQS1 frames containing 312,561
complex pairs over 2,500,496 device-reported microseconds; CRC, sequence,
sample-index, gap/drop flags, device drops, and abandoned work were all zero.
The host received 625,122 payload bytes at about 245.0 kB/s and 642,230 framed
bytes at about 251.7 kB/s. Radio-off teardown passed. COM24 was positively
identified as the existing ESP8266EX TX 0.1.18 unit and read back radio/gate
off before and after the receiver run; no TX occurred.

COM16 was temporarily flashed with the reviewed safe-RX application only at
`0x10000`, then restored app-only to the owner WiDAC image. Both esptool
`--verify` operations passed; final read-only METAL status reports the recorded
WiDAC source/SDK and an uninitialized, radio-off state. This closes only the
source-off duration/continuity prerequisite. It does not establish a source
response, calibrated RF level, receiver sensitivity, frequency accuracy,
bandwidth, or compliance. The five-pair source-on pilot remains **NOT-RUN**.
At the time of this source-off validation, the pilot had not run. The later
V3 source-on attempt and its INCONCLUSIVE timing analysis are recorded in the
dedicated section below; this historical paragraph is not the current state.
The exact pilot runner has now passed a second receiver-only physical smoke
(611 frames, 312,560 pairs, zero loss) after its first invocation safely
rejected a boot-console prefix before RX; the bounded startup drain fixes that
framing case. See the
[runner-smoke receipt](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/source-off-runner-smoke-2/receiver-only-smoke-receipt.json)
and preserved
[preflight failure](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/source-off-runner-smoke/run-receipt.json).

- [Source-off receipt](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/source-off-2500ms/source-off-iqs-2500ms-receipt.json)
- [Raw IQS stream](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/source-off-2500ms/com16-iqs-8b_125ksps_baud2000000.iqs)
- [Parsed run result](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/source-off-2500ms/com16-iqs-baud2000000-experiment.json)
- [Pilot design and remaining gates](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/design.md)

## Cross-family S3 IQS bounded source pilot — 2026-11-30

After the 4.5 s source-off gate and full mock rehearsal passed, COM16 completed
one preregistered five-pair capture alongside five bounded 30 ms source events
from COM24's fixed low-power channel-1 profile. Every start, automatic stop,
operator stop, gate-off readback, and final radio-off check passed. The
concurrent 4.5 s IQS stream contained 1,099 frames and 562,591 complex pairs,
with zero CRC/sequence/index/flag/drop errors. COM16 was restored app-only to
the owner WiDAC image; COM24 ended radio/gate off.

The experiment's formal source-attribution result is **INCONCLUSIVE**. The
registered per-frame host-time mapping assigned intervals that overlap: 818 of
1,098 COM16 host completion gaps were shorter than a nominal next-frame sample
span, and six of ten selected condition windows contained 32.768 ms of nominal
samples inside 30 ms. A constant lag cannot fix that. The +19.34 dB host-time
arithmetic is retained as diagnostic only. Two post-hoc contiguous
sample-index origin mappings give different, non-confirmatory sensitivities;
neither changes the disposition or authorizes a V3 retry.

- [V3 result, both timing sensitivities, and next-design rationale](../research/cross-family-iqs-source-on-20261130.md)
- [Authoritative V3 timing audit](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/runs/authorized-pilot-v3-20261130T061238Z/paired-analysis-v3-timing-audit-final.json)
- [Corrected canonical V3 analysis](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/runs/authorized-pilot-v3-20261130T061238Z/paired-analysis-v3.json)
- [V3 preregistration and final disposition](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/preregistration-v3.json)
- [V4 sample-index preregistration draft](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/preregistration-v4-draft.json) · [origin rationale](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/preregistration-v4-rationale.md)
- [COM27 independent receive-only timing replication](../evidence/physical/auxiliary/s3-rabbit-hole-20261130/com27-iqs-timestamp-replication/COM27-TIMING-NOTE.md)

## ESP8266 archived IQ_EST cadence follow-up — 2026-11-30

An offline parser applied CCOUNT-unwrapped interval analysis to a preserved
Board A receive capture. It validated 4,096 records over 64 frames with no CRC
or sequence errors. Median cadence was 8,541 CCOUNT cycles (9,366.585
estimator results/s at the firmware-reported 80 MHz CPU clock); 4,063 of 4,095
intervals equaled that median, while two exceeded the ±10% screen. One occurs
after record 255, coinciding with the 256-record watchdog service point. That
is a plausible timing cause, not a proven mechanism or an RF-sample-loss
finding. The physical receiver result remains a finite estimator cadence, not
a calibrated ADC rate.

- [Analysis note](../research/esp8266-rx-cadence-analysis-20261130.md)
- [Hash-linked offline receipt](../evidence/offline/esp8266-rx-cadence-board-a-archive-20261128.json)
- [Analyzer and parser](../tools/analyze_rx_cadence.py) · [library implementation](../python/sdr8266/rxcadence.py)

## Hybrid RP2040/ESP8285 and COM12 specimen — 2026-11-30

Read-only discovery positively matched the counterfeit Pico W RP2040 to the
private FNR-002 Board A identity. The owner then performed the runbook's
dual-button USB reconnect. A guarded RAM-only UART bridge identified the live
ESP8285N08 ROM as the matching private specimen and read its 1 MiB flash ID;
it issued no flash-read/write or RF command. The RP2040 was subsequently
returned to BOOTSEL and the bridge unloaded; no RP flash write occurred. The
ESP8285 ROM was positively confirmed immediately before the RP-only return to
BOOTSEL, but its state after that endpoint disappeared is unverified. See the
[specimen journal](../research/hybrid-rp2040-esp8285n08-20261130.md), the
[sanitized receipt](../evidence/physical/auxiliary/hybrid-rp2040-esp8285n08-com12-readonly-20261130.json).

## S3 IQS host-timing source audit — 2026-11-30

Pinned ESP-SDR source inspection explains why `host_complete_ns` cannot serve
as the frame sample clock, distinguishes whole-frame software queueing from
peripheral FIFO acceptance, and scopes the next receive-only instrumentation
needed to localize delivery stalls. This is source-derived analysis, not a new
physical measurement; it does not change the cross-family V3 INCONCLUSIVE
disposition. See the [audit and source references](../research/s3-iqs-host-timing-path-20261130.md)
and the separate [bounded receive-only telemetry design](../research/s3-iqs-transport-telemetry-design-20261130.md).

## S3 IQS telemetry build and frozen V4 mock rehearsal — 2026-11-30

The opt-in `S3_IQS_TELEMETRY` diagnostic image was built against the pinned
ESP-SDR/ESP-DSP sources and local ESP-IDF 5.5.5 compatibility toolchain. The
image is 664,000 bytes, SHA-256
`257EABD409540C3EEF2340121D897899517C1410A1E15BCF12157ED887434416`; 13
parser/receipt tests pass. The telemetry-enabled image was then run on COM27
but failed before IQS acquisition: `ERR rx_init stage=2 code=257`, mapped to
`esp_wifi_init` / `ESP_ERR_NO_MEM` (`0x101`) by the pinned local ESP-IDF
headers. No IQS frame or telemetry block was sent. A fresh SAFEINFO probe
reported radio off, and a separate telemetry-disabled run on COM27 then
captured 4.5 s of 8-bit complex IQS at nominal 125 ksample/s: 1,099 frames,
562,593 complex pairs, zero CRC/sequence/sample-index gaps or drop flags,
zero device drops, and 248.8 kB/s host payload goodput. Its [experiment
receipt](../evidence/physical/auxiliary/s3-iqs-telemetry/disabled-baseline-20261130T102526Z/com27-iqs-baud2000000-experiment.json)
and [raw IQS](../evidence/physical/auxiliary/s3-iqs-telemetry/disabled-baseline-20261130T102526Z/com27-iqs-8b_125ksps_baud2000000.iqs)
are retained. The [telemetry failure receipt](../evidence/physical/auxiliary/s3-iqs-telemetry/run-20261130T102157Z/com27-telemetry-init-failure.json)
records the error; added telemetry memory pressure is implicated but the
exact allocator failure was not instrumented. The probes-disabled candidate is
662,000 bytes (SHA-256
`F0F7605CD1BD533C31F2A6E684C526DDDA891C60C31BF1EF26E6CD7CECE926C2`) and is
not byte-identical to the frozen safe-RX image at 661,968 bytes (first
differing offset 113). The 32-byte length difference does not mean only 32
bytes differ. The original safe-RX artifact and build receipt pinned by V4
remain unchanged. See the [diagnostic build receipt](../specimens/s3-rabbit-hole/artifacts/iqs-telemetry-build-receipt.json),
[image](../specimens/s3-rabbit-hole/artifacts/esp-sdr-s3-iqs-telemetry-0.1.0.bin),
[disabled-candidate receipt](../specimens/s3-rabbit-hole/artifacts/safe-rx-disabled-candidate-build-receipt.json),
and [parser/receipt tests](../tests/test_s3_iqs_telemetry.py).

The V4 plan is frozen, not executed, and remains source-on gated. Its
preregistration SHA-256 is
`DB84D0A73B655AFDB55897E572BBA6A3B6C00B7E43E4E7B5058453FF07445A77`; its
schema-v3 offline mock rehearsal passed with SHA-256
`DFEA54B0D8D599A079C5E925BB2953E376624CD217CA780864D8395B39C0117E`.
Forty focused tests pass. The active-disconnect deadline, reconnect and
verified-off path is source-backed but simulated in the mock. A physical V4
attempt was **BLOCKED before opening either port** because COM16 was absent.
No randomization or run lock was created, and the runner wrote zero source
START commands. A later read-only COM24 TX status probe verified its radio off.
See the [execution gate failure](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/runs/authorized-v4-20261130T101613Z/execution-gate-failure.json),
[COM24 status recheck](../evidence/physical/auxiliary/esp8266-com12-matched-rawburst-015-source-off-20261130/preflight-recheck-com24.json),
[frozen plan](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/preregistration-v4.json)
and [mock rehearsal](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/offline-mock-rehearsal-v4.json).
The plan remains source-on gated until COM16 is present; these results do not
change V3's **INCONCLUSIVE** disposition or authorize a V3 retry.

## COM27 reduced-buffer telemetry retry — 2026-11-30 10:50 UTC

The app-only 1,200-record telemetry image (SHA-256
`3DF43E3195E7DA02A5C24BB5447FF00A833D8E2771D511744CE92B11F72999EC`)
passed COM27 Wi-Fi initialization: the bounded command received
`RXACTIVE bounded`. It then returned an IQSEND terminal before any IQS frame;
the raw `.iqs` artifact is zero bytes. The host error contained a six-byte
`IQTELE` prefix and following `RR` line. Together these match the firmware's
`IQTELERR` fallback, but the terminal bytes were not retained as a raw
transcript and the parsed IQSEND status/detail was not saved. The physical
attempt therefore **FAILS** to produce I/Q or telemetry, while the precise
post-initialization failure remains unknown. Low internal memory during IQS
buffer/FIR setup is a source-informed hypothesis, not a measured cause.

The [attempt receipt](../evidence/physical/auxiliary/s3-iqs-telemetry/run-20261130T1050Z-1200/com27-1200-record-telemetry-attempt.json)
links the candidate image, empty capture, 1,620-byte host read trace and a
post-failure SAFEINFO result showing radio off, Wi-Fi uninitialized and RX not
ready. COM27 was restored with a verified app-only write to the known WiDAC
image; its subsequent [metal status](../evidence/physical/auxiliary/s3-iqs-telemetry/com27-post-restore-metal-status-20261130T1051Z.json)
confirms the expected image and radio-off state. The command was receive-only;
no transmission occurred.

The host runner now records a device failure report and verifies the idle
reply before exiting on this protocol error. The IQTEL2 candidate removes the
per-record sequence field, reconstructing sequence from accepted enqueue
counts and reducing the 1,200-record block from 19,336 to 14,536 bytes. It
built against ESP-IDF 5.5.5 as a 663,968-byte image, SHA-256
`4444BD0F9136B5EF912DFA135AB1E9073193EAD896627DFF5A84BE49D5E2683D`; see
the [build receipt](../specimens/s3-rabbit-hole/artifacts/iqs-telemetry-v2-build-receipt.json)
and [app image](../specimens/s3-rabbit-hole/artifacts/esp-sdr-s3-iqs-telemetry-v2-0.1.0.bin).
On COM27 this v2 image passed radio initialization, then failed before capture
at `ring_capture_run` FIR setup: device status 1 / detail 4, zero units/pairs,
zero elapsed time, and no I/Q or telemetry block. This maps to the explicit
`fir_setup(d)` failure branch in the pinned source. The host preserved the
device report, exact `IQTELERR\n` bytes, `RXIDLE` teardown and SAFEINFO radio-off
check in the [host failure receipt](../evidence/physical/auxiliary/s3-iqs-telemetry/run-20261130T1116Z-iqtel2/com27-iqs-telemetry-host-failure.json).
The [attempt receipt](../evidence/physical/auxiliary/s3-iqs-telemetry/run-20261130T1116Z-iqtel2/com27-iqtel2-fir-setup-failure-attempt.json)
links its build, flash, capture, trace and recovery evidence. COM27 was restored
app-only to the known WiDAC image and its radio-off state was reverified
([restore status](../evidence/physical/auxiliary/s3-iqs-telemetry/com27-v2-post-restore-metal-status-20261130T1118Z.json)).
The earlier 1,536-record `ESP_ERR_NO_MEM` result, v1 early IQS failure, v2 FIR
setup failure, and telemetry-disabled 4.5-second capture remain separate
observations.

## COM12 ESP8266 source-off CAP20 transport check — 2026-11-30

COM12 / Board C passed identity and radio-off preflight as ESP8266EX rawburst
0.1.4, 4 MiB, 160 MHz, map-safe. Three channel-1, 2,048-word source-off
captures at 115,200 baud passed payload CRC, exact changed-word count,
outside/guard checks, and firmware plus post-capture radio-off status. Median
request-to-payload effective goodput was 71.949 kbit/s, including receiver
capture, framing, UART delivery, and host scheduling; it is not pure UART
goodput. No source/RF stimulus was commanded and captured sample content was
not analyzed. See the [run summary](../evidence/physical/auxiliary/esp8266-com12-transport-20261130/run-summary.json),
[preflight](../evidence/physical/auxiliary/esp8266-com12-transport-20261130/preflight.json),
[postflight](../evidence/physical/auxiliary/esp8266-com12-transport-20261130/postflight.json),
[three payloads and capture receipts](../evidence/physical/auxiliary/esp8266-com12-transport-20261130/),
and [specimen note](../research/auxiliary-esp8266-com12-20261130.md).

## COM12 rawburst 0.1.5 / 460800-baud controlled-source transport — 2026-11-30

COM12 / Board C ran rawburst 0.1.5 at 460800 baud, 8N1, for three sequential
2,048-word CAP20 captures. COM24 supplied the controlled 30 ms channel-1 /
2412 MHz TX pulse for each capture. All payload CRC/count/guard/radio-off gates
passed, and all three per-capture TX-stop receipts report the COM24 transmitter
radio off with gate, PBUS, manual mode, Wi-Fi and TX-clock shutdown checks
passing. The COM24 preflight and postflight status receipts also pass. The
requested analog TX setting is firmware state, not a measured RF power.

The [analysis receipt](../evidence/physical/auxiliary/esp8266-com12-460800-transport-20261130/baud-comparison-analysis.json)
revalidates all three 5,120-byte payload SHA-256 values and reports 232.8077–
233.7085 ms request-to-payload completion (median 233.6515 ms) and 175.2611–
175.9392 kbit/s effective payload rate (median 175.3038 kbit/s). These timing
values include target capture, framing, UART transfer and host scheduling;
they are not pure UART goodput. Compared with the earlier 0.1.4/115200
source-off group's 71.9491 kbit/s median, the 2.4365× ratio is descriptive
only because firmware and source conditions differ. The raw payloads were
hash-checked only; no IQ decoding, signal-content interpretation or RF-response
inference was performed. The [firmware build receipt](../evidence/build/rx-rawburst-460800-0.1.5.json)
records a 284,288-byte image, SHA-256
`85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF`; its
[linked SRAM map qualification](../evidence/build/rawburst-memory-map-460800baud-20261130.json)
passes. See the [full COM12 specimen note](../research/auxiliary-esp8266-com12-20261130.md)
and [capture/source evidence folder](../evidence/physical/auxiliary/esp8266-com12-460800-transport-20261130/).

## COM12 matched rawburst 0.1.5 source-off baud comparison — 2026-11-30

The positively reidentified COM12 / Board C (ESP8266EX, CH340, 4 MiB flash,
26 MHz crystal) completed six 2,048-word CAP20 captures on channel 1 in the
preregistered 115200→460800 / 460800→115200 / 115200→460800 order. Both
profiles used rawburst 0.1.5, 160 MHz CPU, 8N1 and no host-controlled source;
all payload CRC/count/guard checks and post-capture radio-off checks passed.

At 115200 baud, request-to-payload completion was 569.3094–569.6020 ms
(median 569.4525 ms) and effective payload delivery was 71.9099–71.9468 kbit/s
(median 71.9287 kbit/s). At 460800 baud, completion was 232.8751–232.9961 ms
(median 232.9957 ms) and effective payload delivery was 175.7969–175.8883
kbit/s (median 175.7972 kbit/s). The matched median ratio is 2.4440×. Timing
includes target capture, framing, UART delivery and host scheduling, not only
UART transfer. The 40 MHz sample-rate field is supplied metadata, not a
measurement. CAP20 payloads were hash/CRC checked but not unpacked or
interpreted; ambient RF was not characterized.

The two exact firmware image hashes, upload verification and final COM12 state
are recorded in the [installation receipt](../evidence/physical/auxiliary/esp8266-com12-matched-0.1.5-source-off-20261130/installation-receipt.json).
The six capture receipt hashes are bound by the [run-order receipt](../evidence/physical/auxiliary/esp8266-com12-matched-0.1.5-source-off-20261130/matched-run-order.json)
and revalidated by the [analysis](../evidence/physical/auxiliary/esp8266-com12-matched-0.1.5-source-off-20261130/matched-analysis.json).
COM12 finished on the 460800-baud rawburst 0.1.5 profile with radio off.

## COM12 rawburst sample-content phase-slope screen — 2026-11-30

Board C / COM12 was identified as ESP8266EX / 4 MiB, rawburst 0.1.5,
160 MHz, 460800 baud 8N1, radio off. Board B / COM24 was TX 0.1.18,
centered, radio off. Board A / COM21 was not opened. The frozen
[preregistration](../evidence/physical/auxiliary/esp8266-com12-rawburst-content-replication-20261130/preregistration-com12-phase-slope-20261130T1039Z.json)
specified receiver PLL request +12 and the same seven TX offsets, two repeats
per setting, and analysis thresholds as the earlier COM21 screen. The
historical comparator is identified more precisely in the separate
[preregistration erratum](../evidence/physical/auxiliary/esp8266-com12-rawburst-content-replication-20261130/preregistration-erratum-20261130T1048Z.json):
it used RX 0.1.1 / 80 MHz and TX 0.1.16, while this run used RX 0.1.5 /
160 MHz / 460800 baud and TX 0.1.18. The plans and source profiles are not
fully matched.

All fourteen 2,048-sample CAP20 captures passed count, CRC, SHA-256, guard,
overrun/unwritten and receiver radio-off checks. Every 30 ms source pulse
passed the live gate query, stop, TX center-restore and shutdown checks. The
predeclared phase-slope gate **PASSes**: minimum lag-one coherence 0.99636,
strictly increasing group medians and R² 0.95485 against a 0.95 threshold.
This is one independent Board C pairing result, not calibrated RF frequency
or a cross-session repeatability claim.

The [capture run](../evidence/physical/auxiliary/esp8266-com12-rawburst-content-replication-20261130/runs/com12-vs-com24-20261130T1039Z/scan-run.json),
[hash-validating analysis](../evidence/physical/auxiliary/esp8266-com12-rawburst-content-replication-20261130/runs/com12-vs-com24-20261130T1039Z/scan-analysis.json),
[COM12 postflight](../evidence/physical/auxiliary/esp8266-com12-rawburst-content-replication-20261130/postflight-com12.json)
and [COM24 postflight](../evidence/physical/auxiliary/esp8266-com12-rawburst-content-replication-20261130/postflight-com24.json)
are retained with all raw records. The first analysis invocation rejected
version 0.1.5 before reading sample data; the
[pre-analysis amendment](../evidence/physical/auxiliary/esp8266-com12-rawburst-content-replication-20261130/analysis-compatibility-amendment-20261130T104216Z.json)
records the identity-allowlist-only change. The decoder, numeric estimator
and gates were unchanged. Requested PLL values and 40 MS/s remain uncalibrated;
the result says nothing about absolute RF frequency, power, sensitivity,
bandwidth or compliance. See the [COM12 research journal](../research/auxiliary-esp8266-com12-20261130.md)
and [RX physical report](RX-PHYSICAL-TEST.md).

## Continuation close and PSRAM gate — 2026-11-30

The repository's offline `unittest` suite completed **470/470 PASS** on
Windows/Python 3.13.16. The targeted compile check and `git diff --check` also
passed. `pytest` is not installed in the active environment; it was not added.
The v2 app image SHA-256 matches its build receipt. The machine-readable check
is [host-suite-handover-20261130.json](../evidence/offline/host-suite-handover-20261130.json).

The specimen inventory is three ESP8266 boards, two ESP32-S3 boards and one
RP2040/Pico clone with an ESP8285N08. The COM27 IQTEL2 receiver experiment ended
at FIR setup with status 1/detail 4 before acquisition; the exact response and
successful radio-off restoration are recorded above. A dynamic PSRAM-only
telemetry allocation remains unbuilt. The prior octal-mode PSRAM candidate
failed the fixed linker guard, and the supplied S3's PSRAM bus mode and usable
capacity have not been established. Do not treat this candidate as qualified;
the staged next steps and stop point are in the
[campaign handover](../research/continuation-handover-20261130.md).

## Matched Board A / Board C rawburst source-attribution batch — 2026-11-30

The [frozen preregistration](../evidence/physical/esp8266-matched-rx-replication-20261130/preregistration.json)
and exact host/firmware/source hashes bind the matched receiver batch. Board A
was verified as ESP8266EX / 4 MiB, installed with rawburst 0.1.5 / 160 MHz /
460800 baud for the run, then restored to rawburst 0.1.3 / 80 MHz. Board C
remained on rawburst 0.1.5 / 160 MHz / 460800 baud; Board B remained TX 0.1.18.

All 56 CAP20 payloads passed hash/CRC/count/guard/outside/radio-off gates.
All 28 bounded 30 ms source events passed gate, stop and shutdown checks; 28
source-off controls carried explicit off metadata and had verified source-off
status before and after capture. The scientific gate is **INCONCLUSIVE**:
Board C passed the seven-offset active phase-slope gate (minimum coherence
0.99565, R² 0.98923); Board A failed (one low-coherence record, nonmonotonic
full-range medians, R² 0.92089). The source-off sham gate did not pass on either
receiver. Paired phase subtraction failed because the sham estimates were
mostly low-coherence. Exploratory coherence contrasts and the post-hoc
four-offset Board A branch are reported separately and did not alter the
frozen result. Absolute PLL/sample-rate and RF calibration remain **NOT-RUN**.

The [batch summary](../evidence/physical/esp8266-matched-rx-replication-20261130/batch-summary.json)
links the hash-validating [run order](../evidence/physical/esp8266-matched-rx-replication-20261130/run-001/run-order.json),
[analysis](../evidence/physical/esp8266-matched-rx-replication-20261130/run-001/analysis.json),
[installation and restoration receipts](../evidence/physical/esp8266-matched-rx-replication-20261130/),
and [final source/receiver safe-off check](../evidence/physical/esp8266-matched-rx-replication-20261130/final-safe-off.json).
Board A, Board C and Board B all finished radio off.

## ESP8266 continuation software additions — 2026-11-30

The independent rawburst phase verifier re-decodes the 56 retained CAP20
records and recomputes lag-one phase/coherence without importing the primary
analysis routine. Its checker disposition is **PASS**: all per-capture metrics
and the frozen Board A **FAIL** / Board C **PASS** gates matched; the physical
experiment remains **INCONCLUSIVE**. See the [machine report](../evidence/offline/independent-matched-rawburst-phase-20261130.json),
[verifier](../tools/verify_matched_rawburst_phase.py) and [focused tests](../tests/test_verify_matched_rawburst_phase.py).

The replay workbench now supports pointer-centered frequency zoom, shared
spectrum/waterfall panning and full-band reset. The frequency view is bounded
by the displayed sample-rate metadata and keeps its assumed/measured status;
this is a host navigation feature, not RF calibration. Controls and limits are
in the [workbench note](workbench-plot-navigation.md) and [implementation](../tools/workbench.py).

The offline 2-FSK path passes four deterministic synthetic dispositions. Both
positive noisy cases recover the exact expected frame under opposite CFO
signs; a CRC-valid unexpected frame and noise-only input remain
**INCONCLUSIVE**. The noise-only case produced a preamble-like candidate
without CRC and is not a false-alarm-rate estimate. See the [qualification
receipt](../evidence/offline/2fsk-synthetic-20261130.json), [method note](2FSK-REPLAY.md)
and [tests](../tests/test_fsk.py). No physical FSK source or capture was run.

The Board A near-DC RX-LO method, fixed-profile runner and separate analyzer
are implemented for a hash-pinned 24-capture experiment with 12 bounded source
events and 12 source-off controls. A new rawburst 0.1.3 loader path is covered
by the offline phase-analysis tests. Fresh Board A/B/C radio-off profiles were
recorded at 14:06 UTC in the
[preflight receipts](../evidence/physical/esp8266-rx-offset-bracket-20261130/preflight-resumed/).
The complete host suite passed 516 tests in 66.748 seconds; Python compileall
and `git diff --check` passed. Independent peer review recommended GO, and the
screen completed its registered release gates. The frozen 24-capture
[preregistration](../evidence/physical/esp8266-rx-offset-bracket-20261130/preregistration.json)
has SHA-256 `7739D150B4FD3D32D5CBE1C5F102E7236E57AAA722E5BB8EA235DD12ECE1C533`;
its schedule and all 17 implementation inputs validate. It binds 12 active
events, 12 source-off controls and the fresh A/B preflight hashes. The
[completed run order](../evidence/physical/esp8266-rx-offset-bracket-20261130/run-001/run-order.json)
records 24/24 captures; acquisition integrity, bounded TX shutdown, gate
admission timing, explicit source-off controls and final Board A/B safe-off all
passed. The [registered analysis](../evidence/physical/esp8266-rx-offset-bracket-20261130/run-001/analysis.json)
is **INCONCLUSIVE** for near-DC phase-slope spread. Paired source association
passed: active coherence exceeded its source-off pair in 12/12 pairs with
median contrast 0.5082. All sham coherence values were below the 0.8 phase
subtraction floor, so no paired phase delta is reported.

Active phase slope was asymmetric by requested relative setting: the +6 group
(RX −6) had median `0.0002546` cycles/sample and MAD `8.25e−6`; the −6 group
(RX +6) and −12 far control (RX +12) each had median and MAD zero. Thus the
paired source association is supported by this screen, while symmetric
near-offset spread is not. Requested PLL units and the supplied 40 MS/s replay
rate remain uncalibrated. Final Board A/B safe-off passed in the run, and
parked Board C was freshly verified radio off in its
[postflight receipt](../evidence/physical/esp8266-rx-offset-bracket-20261130/postflight/board-c-status.json).
The experiment did not measure absolute RF output, power, spectrum, sensitivity,
bandwidth or compliance.

The independent standard-library verifier in
[`tools/verify_rawburst_rxlo_controlled_scan.py`](../tools/verify_rawburst_rxlo_controlled_scan.py)
recomputed the CAP20 integrity chain and compared all 24 per-capture metric
rows. The retained [verification receipt](../evidence/physical/esp8266-rx-offset-bracket-20261130/run-001/independent-verification.json)
preserves the registered **INCONCLUSIVE** disposition.

The Windows layout qualifier also passed locally at 1180×760 and 900×580. Its
[receipt](../evidence/ui/workbench-layout-20261130.json) records validated
CAP20 replay-state and plot geometry; it opened no serial ports or audio and
captured no screenshot.

## ESP8266 instrumentation and independent tone-fit review — 2026-11-30

The Windows-side [CAP20 CSV exporter](rawburst-csv-export.md) validates the payload and adjacent receipt, then writes signed component codes, normalized I/Q, and a sanitized provenance companion. Values remain dimensionless; sample-rate metadata remains uncalibrated.

The [single-tone fitter](rawburst-tonefit.md) passes synthetic qualification (3/3 deterministic cases) and eight focused tests. The hash-linked [paired batch report](../evidence/offline/rawburst-tonefit-rxlo-boundary-review-20261130.json) rechecks all 24 prior RX-LO payloads, receipts, source status hashes and run summaries. Explained fit fraction is higher in all 12 active/sham pairs (medians 0.35464 vs 0.02175; median paired difference 0.33342), with 3/3 positive pairs in each of four blocks. This is descriptive post-hoc sample-domain output; strongest-frequency selection is not a detection test.

Eleven of 12 source-on frequency fits land exactly at the search boundary, ±1/2048 cycles/sample. Those estimates are edge-limited and may hide a closer-to-DC optimum. None of the 12 source-off fits hit that boundary. The registered near-DC screen remains **INCONCLUSIVE**; this batch does not establish RF attribution or calibrated frequency. Method and limits are in [rawburst-tonefit-batch.md](rawburst-tonefit-batch.md).

The offline 2-FSK replay now accepts normal, inverted, or automatic I/Q sense. Automatic mode preserves a PASS frame recovery when both senses match but marks the orientation ambiguous; CFO sign is reported in the original input convention. This remains synthetic/replay modem work, not a physical 2-FSK link qualification.

A new Board A/B offset-placement screen is implemented and build-qualified, but **NOT-RUN** at this update. Every active capture must pass a live TX/gate readback and retain at least 2,500 µs of conservative source-window margin at the CAP20 host write, calculated from the host-reply lower bound minus the measured reply-to-write delay. After the software commit, fresh Windows port enumeration found no ESP8266 CH340 endpoints, so no firmware was installed and no RF stimulus was issued; see the sanitized [availability receipt](../evidence/physical/esp8266-offset-placement-20261130/preflight-unavailable-1617z.json). Hosted qualification for the updated commit passed both `host-windows` and `firmware` jobs on [Actions run 46460641401](https://github.com/techrote/SDR8266/actions/runs/46460641401). The four-cell attribution gates, firmware images, current status and later physical disposition are linked from the [continuation handover](../research/continuation-handover-20261130.md) and [RX report](RX-PHYSICAL-TEST.md).

## Matched Board A/C CAP20 code geometry — post-hoc

The [code-geometry analysis](../evidence/offline/esp8266-matched-rx-replication-20261130-code-geometry.json)
validates all 56 CAP20 payloads, capture receipts, run-order hashes and 112
source-status references from the matched Board A/C physical run. An independent
[scalar verifier](../tools/verify_rawburst_code_geometry.py) reproduces all
reported per-capture metrics and the 28 on/off pairs with zero numeric
difference ([receipt](../evidence/offline/esp8266-matched-rx-replication-20261130-code-geometry-verification.json)).
The descriptive medians are circularity 0.858574 for Board A source-on (13/14
defined records) vs 0.045766 source-off, and 0.458086 vs 0.034314 for Board C
(14/14 active records defined). The registered source-attribution result
remains **INCONCLUSIVE**; see the [method note](rawburst-code-geometry.md).

Hosted Windows host/offline qualification and all ESP8266 firmware builds
passed for commit [`fa91590`](https://github.com/techrote/SDR8266/commit/fa915904f21d2b166471d26464f4317f9ff5515b): [push run 46466964492](https://github.com/techrote/SDR8266/actions/runs/46466964492) and [PR run 46466985225](https://github.com/techrote/SDR8266/actions/runs/46466985225).

## RAW32 transport build and physical batch readiness — 2026-11-30

The opt-in rawburst 0.1.7 RAW32 image build passes at 284,752 bytes. Its
[build receipt](../evidence/build/rx-rawburst-raw32-0.1.7.json) records SHA-256
`B579104F60A5313AF76B18C4BE9662209272DCC9D02E7D3B4FF2087147A8F022`; the
[flashable image](../dist/rawburst-0.1.7/sdr8266-rx-rawburst-raw32-0.1.7.bin)
and [SHA256SUMS](../dist/rawburst-0.1.7/SHA256SUMS.txt) are preserved; the
[linked map receipt](../evidence/build/rawburst-memory-map-0.1.7-raw32.json)
passes the capture/guard/saved-copy/heap placement checks. This establishes a
target build and static map only.

The host tools include fresh status-only A/B/C preflight collection, ordered
image installation with write verification and exact readback hash, a balanced
six-capture Board A/C runner, port/settings-bound analysis, independent metric
verification, interrupt safe-off, and separate restoration/closure checks.
The opaque upper-12-bit sentinel summaries have no decision threshold. Physical
source association and calibrated RF/sample timing are outside this diagnostic.

Fresh metadata enumeration at 17:35 UTC found no ESP8266 CH340 port and only
the two excluded S3 serial interfaces. Neither S3 endpoint was opened; no
serial status query, flash, receiver capture or transmission occurred. The
physical batch is **NOT-RUN** and the current live ESP8266 firmware state is
**UNVERIFIED** while those boards are absent. The metadata-only record is
[here](../evidence/physical/esp8266-raw32-matched-receivers-20261130/preflight/availability-unavailable-20261130T1735Z.json).
The code and run sequence are documented in the [specimen guide](../specimens/rawburst/README.md#raw32-full-word-diagnostic-profile--017).

The host tools freeze distinct SHA-256 fingerprints of CH340 hardware IDs
without retaining raw adapter IDs. Status-only preflight performs and records
receiver OFF / source ESTOP closure for each positively identified board. An
initial profile failure remains **FAIL** even if safe-off succeeds. Frozen
port/fingerprint identity is rechecked before every physical operation; a
mapping change aborts the workflow. The independent batch verifier also checks
the registered 1-based capture sequence and recomputes sidecar payload
SHA-256/length against the actual bytes. These are software gates only; the
physical batch remains **NOT-RUN** pending fresh ESP8266 identities and
acquisition receipts.

## Sub-cycle complex model comparison — 2026-11-30

The [sub-cycle analyzer](../tools/analyze_rawburst_subcycle.py) validates all
24 retained CAP20 payloads, sidecars, run-order entries and the original
registered analysis before comparing DC-only, complex linear-trend and
profiled signed-tone models. Its [machine artifact](../evidence/offline/rawburst-subcycle-model-review-20261130.json)
includes per-record fits, contiguous held-out residuals and DC/tone
identifiability diagnostics. Artifact SHA-256:
`F81C6F9644C93F612E9CD68BD89BA123F2AD3C227828D321C2A9478461A9BCC8`. A
separate standard-library scalar profile reproduces selected vectorized grid
points within `6.49e-15` normalized RSS; six synthetic tests pass.

At requested RX `-6` (four source-on records), the tone model's median
full-record residual fraction is `0.0989`, versus `0.4025` for a trend, and
its held-out error is `0.116×` the trend error. At requested RX `+6` and `+12`,
the tone fit is strongly confounded with DC (median Gram condition about
`318,729`) and held-out performance matches the trend. Across all 12 active
records the median tone/trend held-out error ratio is `1.00002`. The registered
RX-LO result remains **INCONCLUSIVE**; no sample-clock, RF-frequency, source
attribution or amplitude interpretation follows. See the
[method and next-candidate note](rawburst-subcycle-model.md).

The same note records a separate RAW32 0.1.8 two-pattern prefill experiment as
the next candidate after the fixed-sentinel 0.1.7 batch is physically
completed and restored. It is not implemented or preregistered. The current
RAW32 physical batch remains **NOT-RUN**: the 18:48 UTC metadata receipt lists
only excluded COM16/COM27 S3 interfaces and no ESP8266 CH340 bridge; neither
port was opened. See the sanitized
[availability receipt](../evidence/physical/esp8266-raw32-matched-receivers-20261130/preflight/availability-unavailable-20261130T1848Z.json).

Hosted qualification for implementation commit
[`66f93ec`](https://github.com/techrote/SDR8266/commit/66f93ec12db76609c18bf66e0326d63599c35993)
passed both `host-windows` and `firmware` on
[Actions run 46490016075](https://github.com/techrote/SDR8266/actions/runs/46490016075).
The result was recorded on [mission issue #1](https://github.com/techrote/SDR8266/issues/1#issuecomment-7288743329)
and [Draft/HOLD PR #16](https://github.com/techrote/SDR8266/pull/16#issuecomment-7288743822).

## RAW32 CSV inspection and current device availability — 2026-11-30

The new [single-capture exporter](../tools/export_rawburst_raw32_csv.py) uses
[the validated RAW32 reader/exporter](../python/sdr8266/rawburst_raw32_csv.py)
and has four focused synthetic tests. It exports full words, signed A/B,
normalized I/Q and opaque upper-word/sentinel fields, with a SHA-256-bound
provenance companion and explicit overwrite protection. It does not open
hardware. The companion marks sample rate unmeasured and omits chip IDs and
serial transcripts. Usage and field conventions are in
[the Windows CSV guide](rawburst-csv-export.md).

The full local suite passes **616 tests**; compileall, CLI help and diff checks
pass. This remains host implementation evidence, not physical execution.

The latest Windows availability record is the sanitized
[19:11 UTC metadata receipt](../evidence/physical/esp8266-raw32-matched-receivers-20261130/preflight/availability-unavailable-20261130T1911Z.json):
only excluded COM16/COM27 S3 USB interfaces appeared and neither was opened.
No ESP8266 CH340 candidate was present. RAW32 0.1.7 remains **NOT-FROZEN** and
**NOT-RUN**, with current live A/B/C firmware **UNVERIFIED**. No Pico access
occurred; its cable is available.

## RAW32 replay in the Windows Workbench — 2026-11-30

Commit bda1536 adds a .raw32 file filter and sends captures through read_raw32(). The Workbench preserves the source capture receipt, labels RAW32 CAPTURE REPLAY distinctly, and displays the nominal sample rate as assumed. Failure tests confirm malformed RAW32 opens leave the prior sample set, metadata, rate, generation, origin and receipt intact. No Workbench serial or radio command is involved in replay.

The full suite passes **618 tests**. Focused Workbench state/input checks pass 12/12 and layout-policy tests pass 3/3. Real Tk geometry and CAP20 replay qualification passes at standard 1180x760 and minimum 900x580 sizes; the plot area and controls meet their bounds. The [layout receipt](../evidence/ui/workbench-layout-20261130T193629Z.json) records offline serial state, no audio and assumed 40 MS/s metadata. This is geometry qualification, not screenshot review.

The 19:11 UTC [availability receipt](../evidence/physical/esp8266-raw32-matched-receivers-20261130/preflight/availability-unavailable-20261130T1911Z.json) remains the latest device inventory: only excluded COM16/COM27 S3 interfaces, neither opened; no CH340 candidate. The RAW32 physical batch remains **NOT-RUN** and current A/B/C live firmware **UNVERIFIED**. The Pico remains unused; its cable is available.

## RAW32 0.1.8 prefill-selection screen — frozen, **NOT-RUN** — 2026-11-30 22:04 UTC

Source commit [`efab782`](https://github.com/techrote/SDR8266/commit/efab782f4dd0426c1d8d4bafa7648f3b0a75bf5a) adds an isolated two-prefill RAW32 receiver and identity-gated run/install/restore/analyze workflow. The target image is 285,472 bytes, SHA-256 `D2CDC9E538B642EFA1B1C656F73BEB8CFE763E126E8391B85FF80BC0F6A533B0`; its clean-source build receipt is [`rx-rawburst-raw32-prefill-0.1.8.json`](../evidence/build/rx-rawburst-raw32-prefill-0.1.8.json), and the linked map gate passes in [`rawburst-memory-map-0.1.8-raw32.json`](../evidence/build/rawburst-memory-map-0.1.8-raw32.json).

Fresh status-only A/B/C identity/profile/off receipts are in [`preflight-20261130T2200Z`](../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/preflight-20261130T2200Z/); COM28 remains unassigned and unopened. The current frozen 32-capture plan is [`preregistration-20261130T2200Z.json`](../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/preregistration-20261130T2200Z.json), SHA-256 `89D1F15A62A198A5D5BD722CF2E9A4CA90ADCFD2A7C7EDAE0F15EBB6279CB53A`. The older `preregistration.json` is retained as superseded history after the workflow source-hash change. The current plan remains **NOT-RUN** until committed/pushed. Commit `3474d94` passes both hosted workflows: [prefill qualification](https://github.com/techrote/SDR8266/actions/runs/46522740443) and [full repository qualification](https://github.com/techrote/SDR8266/actions/runs/46522740659). Details and the later physical outcome belong in the [batch report](../research/rawburst018-prefill-screen-20261130.md).

## RAW32 0.1.8 first physical attempt — **FAIL / RESTORED-UNVERIFIED** — 2026-11-30

The committed 32-row plan [`preregistration-20261130T2200Z.json`](../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/preregistration-20261130T2200Z.json) was installed on A/C with full image readback PASS, then stopped at sequence 1 (Board C, bounded-active) on the host's `RAW32 timing counters are out of the expected bounded range` gate. Zero of 32 captures were accepted; no sample payload was saved; all boards reached radio-off. The run-order receipt is [`run-0.1.8-screen-01/run-order.json`](../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/run-0.1.8-screen-01/run-order.json), SHA-256 `29C8EE4B38B08CE9B8F9D767A448575C38A1F394DB210C7278709EA6E4B50AFD`.

The implementation mismatch is that 0.1.8's command-to-capture counter includes the bounded 2,048-word prefill write/readback, but the shared host parser applied a `<80,000`-cycle bound intended for prefill-free firmware. The failed receipt did not retain the actual header value. A/C exact restoration readbacks pass; the restore status is `RESTORED-UNVERIFIED` because the scheduled run is incomplete. See [`restoration.json`](../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/restoration.json), SHA-256 `C284FC355043A69650B78081AED6D5D9E35CBC1961EB6EBAE2232B7D34A3E9D6`, and independent [22:20 postflight](../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/postflight-20261130T2220Z/). The host fix treats that 0.1.8 counter as positive uint32 diagnostic data, leaves the legacy 0.1.7 bound unchanged, and does not change the registered pattern gates. The updated local suite passes 663 tests. The next plan must be separately frozen and committed; the failed plan and receipts remain unchanged. See the [full batch report](../research/rawburst018-prefill-screen-20261130.md).

After the intentional pause, status-only reidentification at 22:37:52 UTC
again matched the established A/B/C CH340 fingerprints, firmware profiles,
centered/stopped settings and radio-off states. COM28 was present but remained
unassigned and unopened. The retained collection is
[`preflight-20261130T2237Z`](../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/preflight-20261130T2237Z/).
This is a fresh identity/state check, not a new source or capture experiment.
## RAW32 0.1.8 parser correction and replacement plan — 2026-11-30 22:50 UTC

Commit `0b6629a` fixes the version-specific timing-counter contract. The full
local suite passes 663 tests; compileall and diff checks pass. Hosted focused
qualification passes on [run 46530201694](https://github.com/techrote/SDR8266/actions/runs/46530201694)
and full repository qualification passes on
[run 46530201754](https://github.com/techrote/SDR8266/actions/runs/46530201754).
The replacement plan is frozen **NOT-RUN** at
[`preregistration-20261130T2237Z.json`](../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/preregistration-20261130T2237Z.json),
SHA-256 `073320FF3D1B1A7C8411C9937F15ABAEADC3BA1973DB83E19C868CBD71FDFAF7`.
Its 32 rows and current source, firmware, linked map and 22:37 preflight hashes
validate without hardware. Commit and host-qualify this plan before the second
installation; recheck live identities immediately before any flash.

## RAW32 0.1.8 completed run and post-hoc lower-word analysis — 2026-11-30

The corrected plan completed 32/32 captures with acquisition-integrity PASS,
all-board radio-off, exact receiver restoration and independent restoration
verification PASS. Its frozen pattern-follow analysis remains **FAIL**: every
receiver/source cell scored 0.0, and all 65,536 words had upper bits `0x003`.
The paired upper-bit histogram distances are zero because that metric only
uses this constant field.

The separate
[post-hoc low-20 artifact](../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/run-0.1.8-screen-02/low20-exploratory-posthoc.json)
revalidates all payloads/sidecars and reports the repository's signed A/B
code-norm RMS. Active/off ratios are greater than 1 in 16/16 pairs, with
median `82.6423×` and range `13.3724×`–`155.2052×` (A 8/8, C 8/8). This is
**DERIVED-POSTHOC / EXPLORATORY_NOT_CONFIRMATORY**: it cannot upgrade the
preregistered FAIL or establish calibrated RF amplitude, ADC voltage, exact
RF/sample overlap, or generic I/Q recovery. The timing receipts show at least
`22.162 ms` conservative TX-gate remainder at the host reply and a receiver
command-to-capture-start count of `918618`–`918896` CPU cycles. The `143.6 ms`
header-delivery time is post-acquisition.

The reusable [hash-validating analyzer](../tools/analyze_rawburst018_low20_posthoc.py)
and [code metrics](../python/sdr8266/rawburst018_low20.py) have focused
synthetic/tamper tests. The [full batch report](../research/rawburst018-prefill-screen-20261130.md)
links preregistration, installation, raw captures, both analyses, restoration,
independent verification and the fresh 23:12 UTC all-board off-state check.
The full local suite passes **669 tests**; Python compileall, analyzer CLI help
and `git diff --check` pass.

A later 23:36 UTC status-only identity/profile check again passed A/COM21,
B/COM24 and C/COM12, with all radios off and receiver/source settings
centered/stopped. Its [collection receipt](../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/preflight-20261130T2336Z/collection.json)
has SHA-256 `7A41FC29B22F52200DEFBFC63AAB47F2C0F99B94D3AB6C49981AFFEEE6184EC0`.
COM28 remained unopened; no Pico or S3 operation occurred.

## RAW32 0.1.9 READY/GO matched source-state screen — Attempt 1 preflight **FAIL**, restored — 2026-12-01

Commit [`ef39fec`](https://github.com/techrote/SDR8266/commit/ef39fece3686b384d70e4b46f69f719255d535b4)
adds an isolated one-shot PREPARE/READY/GO receiver, strict host protocol and
replay checks, crash-safe receiver installation/restoration, paired analysis,
and an independent raw-byte verifier. The clean-source 80 MHz / 115200 baud
image is 287,216 bytes (SHA-256
`286BE1F0B2B2C865514E197F9D57E08699F5DAEA68B14DEE5FB4E1A645D1F39C`); the
linked RAM layout gate passes. The exact binary and build/map receipts are in
[`evidence/build`](../evidence/build) and
[`dist/rawburst-0.1.9`](../dist/rawburst-0.1.9/).

The 00:47 UTC [status-only preflight](../evidence/physical/rawburst-0.1.9-ready-go-20261201/preflight-20261201T0047Z/collection.json)
positively identified A/COM21 rawburst 0.1.3, B/COM24 TX 0.1.18 and C/COM12
rawburst 0.1.5. All three passed centered/stopped radio-off checks. COM28 was
left unopened; no S3 or Pico operation occurred. The frozen
[preregistration](../evidence/physical/rawburst-0.1.9-ready-go-20261201/preregistration.json)
has SHA-256 `CA3FAFA63485FE6993321536571B76CCD737291DDC11C43B1D551A076F56262D`.
It registers 16 captures as eight adjacent source-off / bounded-active pairs
across A and C, with at most eight explicit 30 ms Board B source events.

Attempt 1 installed and read back the exact image on A/C, then failed before
any capture on `ERR RAW32 PREPARE failed radio_off=1`. The run-order is
**FAIL**, SHA-256
`C8B5D0219693521D4DD24AF75AEDBEFF66F9895181AEB17211C20E00A0849E28`, with 0/16
captures, zero completed safety probes and no source event. All three boards
reached verified radio-off. The [restoration](../evidence/physical/rawburst-0.1.9-ready-go-20261201/restoration.json)
is **RESTORED-UNVERIFIED** due to incomplete acquisition; exact A 0.1.3 and C
0.1.5 app-image write/readback and restored-profile gates passed.

The probe omission was traced to missing `INIT 1 0` before PREPARE. The
firmware requires RX-idle; boot/off leaves `rxReady` false. The local correction
initializes and verifies RX-idle before both negative PREPARE probes, with an
added regression test. A fresh 01:55 UTC status-only check passed the restored
A/B/C profiles and safe-off state; COM28 was enumerated but not opened. The
updated [batch report](../research/rawburst019-ready-go-20261201.md) records
source diagnosis, hashes and next steps. The correction passes 713 local
unittest tests, compileall and diff checks. Commits `04a2791` and `959a9b9`
contain the code, evidence and stricter transition-order test. The separate
Attempt 2 [plan](../evidence/physical/rawburst-0.1.9-ready-go-20261201/attempt-02/preregistration.json)
is **NOT-RUN**, SHA-256 `CF2A394076BD1A0DAC8040F2075BBC025C035102B8E8BD3F7CE23349C08A9CBA`;
its 16 rows and unchanged metric/stop rules pass offline install/runner
validation. Hosted checks for the current head are queued. Attempt 2 has not
been installed or run.

The registered endpoint is a dimensionless mean-removed signed-lower20
code-norm RMS ratio, with separate acquisition, source-command and scientific
gates. The 0.1.8 upper-word gate remains **FAIL** and its lower20 observation
remains post-hoc exploratory. The intended screen can only test a same-hardware
commanded-source-state association; it cannot establish RF calibration, exact
sample overlap, sample rate, or generic I/Q meaning. Attempt 1 was a host/firmware
protocol setup failure and contributes no scientific observation.
See [`specimens/rawburst019/README.md`](../specimens/rawburst019/README.md)
for the executable continuation and recovery commands.

## RAW32 0.1.9 Attempt 2 and replacement Attempt 3 — 2026-12-01

Attempt 2's exact target images passed A/C write verification and full readback.
One C/B1 active capture passed the capture-level CRC/count/hash/guard/overrun/
unwritten/radio-off gates, and the bounded source reported normal stop and
shutdown. The frozen run stopped at sequence 1 because the host's per-capture
device identity omitted `raw32_prepare_go` and `raw32_ready_lease_ms`; the
registered paired analysis is **NOT-ANALYZED**. The
[run-order](../evidence/physical/rawburst-0.1.9-ready-go-20261201/attempt-02/run/run-order.json)
and raw capture/sidecar remain unchanged. The original A/C apps passed exact
write/readback restoration; the restoration is tagged
**RESTORED-UNVERIFIED** for incomplete acquisition, while its profile/off
checks and the independent [A/B/C postflight](../evidence/physical/rawburst-0.1.9-ready-go-20261201/attempt-02/postflight/)
all passed.

The host serializer now records the advertised lease capability fields, and
the end-to-end synthetic capture test validates strict replay. All 713 local
tests, Python compileall and `git diff --check` pass. The distinct Attempt 3
[preregistration](../evidence/physical/rawburst-0.1.9-ready-go-20261201/attempt-03/preregistration.json)
is **NOT-RUN**, SHA-256
`950FCFA7D104C655CF9F6952E9AC9E958A1A983178C7C3BB06628F4F22378092`; its
02:26 UTC status-only A/B/C preflight passed with unchanged identities and all
boards radio-off. COM28 is unassigned and unopened. Do not reuse either earlier
run; qualify this separate plan before installation.

Attempt 3's A/C target-image install and full image-length readbacks passed.
One scheduled C/B1 bounded-active record was captured before a host condition
gate stopped the schedule. The 2,048-sample record passed strict replay,
CRC/hash/count, prefill/token, guard/outside, unwritten/overrun, receiver-off,
source-gate, and source-stop checks. The runner incorrectly treated the
expected `source_off_control=false` active marker as a failure; it accepted
0/16 rows and completed no pair, so the registered analysis is
**NOT-ANALYZED**. The immutable [result](../evidence/physical/rawburst-0.1.9-ready-go-20261201/attempt-03/results.md),
[run order](../evidence/physical/rawburst-0.1.9-ready-go-20261201/attempt-03/run/run-order.json),
and [restoration](../evidence/physical/rawburst-0.1.9-ready-go-20261201/attempt-03/restoration.json)
record the failure and recovery.

The [strict replay spectrum report](../evidence/physical/rawburst-0.1.9-ready-go-20261201/attempt-03/run/capture-01-C-b1-bounded-active.spectrum.json)
describes a constant decoded lower-20 complex record: default mean removal
leaves zero windowed AC content, while its DC mean is `−0.5 + 0.5j` in
uncalibrated normalized code. This single row does not establish RF absence or
source association. The reusable implementation and interpretation limits
are in [`docs/raw32-spectrum.md`](raw32-spectrum.md).

The runner now checks the source-off boolean against the scheduled condition,
with an active/control regression. Exact A/C original-image write/readback and
profile restoration passed; final A/B/C checks report radios off. Current
profiles are A/COM21 rawburst 0.1.3, B/COM24 TX 0.1.18 and C/COM12 rawburst
0.1.5. COM28 remained unopened; this continuation did not operate S3/Pico/
ESP8285 endpoints. Any further capture needs a new preregistration after the
corrected source is committed and qualified.

## RAW32 0.1.9 acquisition diagnostic — replacement plan — 2026-12-01 03:50 UTC

The status-only [A/B/C preflight](../evidence/physical/rawburst-0.1.9-acqdiag-20261201/preflight-20261201T034606Z/collection.json)
passed at 03:46 UTC and binds the receiver diagnostic; all three ESP8266 radios
were off. COM28 was unassigned and unopened. No capture or RF stimulus occurred.
The original uncommitted [attempt-01 plan](../evidence/physical/rawburst-0.1.9-acqdiag-20261201/attempt-01/preregistration.json)
is retained as **SUPERSEDED / NOT-RUN** after review found that +12 was treated
as an unvalidated positive control. [Attempt 02](../evidence/physical/rawburst-0.1.9-acqdiag-20261201/attempt-02/preregistration.json)
is also superseded before commit: its corrected label still allowed an
inconclusive +12 control floor to mask a centered PASS. Final
[attempt-03 plan](../evidence/physical/rawburst-0.1.9-acqdiag-20261201/attempt-03/preregistration.json),
SHA-256 `D4047CB72A4C2DC7FCAA304B9688AF8E661FBD500E8C92DFB4EAFC0E7E3FB7E2`,
keeps +12 exploratory and assigns each offset its own paired result. A low
source-off RMS makes that offset's pairing **INCONCLUSIVE** while leaving the
other offset's outcome intact. The preceding 03:50 paragraph is a pre-run
snapshot and is superseded by the completed closeout below.

## RAW32 0.1.9 Board C acquisition diagnostic — completed 2026-12-01

The executed preregistration is immutable attempt-03
([plan](../evidence/physical/rawburst-0.1.9-acqdiag-20261201/attempt-03/preregistration.json),
SHA-256 `D4047CB72A4C2DC7FCAA304B9688AF8E661FBD500E8C92DFB4EAFC0E7E3FB7E2`).
It records `NOT-RUN` as its pre-execution state; the run-order, analysis and
restoration files record subsequent physical and derived outcomes.

- [Installation](../evidence/physical/rawburst-0.1.9-acqdiag-20261201/attempt-03/installation.json): PASS; exact 287,216-byte 0.1.9 image readback on Board C, A/B/C identities and off checks valid. Receipt SHA-256 `D60D2B52883DA2CC07C0AB5C4B4DF10F5C3FC343BF9AEEF47794EC92910C4782`.
- [Run order](../evidence/physical/rawburst-0.1.9-acqdiag-20261201/attempt-03/run/run-order.json): PASS, 8/8 rows; four bounded 30 ms source windows, source gate/admission/stop checks, wrong-nonce/expired-lease/duplicate-token probes, and per-capture acquisition integrity gates passed. SHA-256 `4E1FBEAB9AF9BCC28CC00A1632F65CA38F8F80438005DE21A156281B1F412AC1`.
- [Primary analysis](../evidence/physical/rawburst-0.1.9-acqdiag-20261201/attempt-03/run/analysis.json): PASS for the two-pair code-domain active/off RMS screens at requested offsets 0 and exploratory +12. Ratios: 8.1108, 52.6146, 102.7373, 152.0727. SHA-256 `79E8411C0C3EB2B9823F9B1B1185073D2B28725EFAF7362F186389BCFFD1A111`.
- [Independent replay](../evidence/physical/rawburst-0.1.9-acqdiag-20261201/attempt-03/run/independent-verification-final.json): PASS for plan/source provenance, artifact hashes, identities/profiles, confined payload/sidecar paths, CRC/SHA, lower-20 signed A/B metrics, registered pair screens, analysis summaries, restoration and final off. Maximum primary-versus-independent metric difference `0.0`.
- The final independent replay SHA-256 is `49706E8661D7226F095CFC9EE40A75CDF80587D0F01EE15141F299AE42A1B3AE`. Post-audit hardening rejects JSON non-finite and exponent-overflow values and validates the integer 10,000 us admission margin; all recorded values passed and the physical disposition is unchanged.
- [Restoration](../evidence/physical/rawburst-0.1.9-acqdiag-20261201/attempt-03/restoration.json): PASS, exact Board C 0.1.5 app-image readback hash `85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF`; all three ESP8266 radios verified off. Receipt SHA-256 `D2B2EBA342BBD171C6CE9E4323658C55272D78E80808C4C0A1B63580F4447F78`.

The scope is one Board C, one 0.1.9 image and two pairs per offset. The +12
condition is exploratory, not a validated positive control. Source-off status
does not characterize ambient RF; host GO timing does not calibrate RF/sample
overlap; no absolute RF output, sample-rate calibration, generic complex-I/Q
claim or second-receiver replication follows. App-image restoration is not a
full-flash restore. No S3, Pico/ESP8285 or unassigned endpoint was operated.
The immutable one-shot paths must not be rerun; replication needs a new plan
and output directory.

## Matched Board A/C v2 — fresh status and frozen NOT-RUN plan — 2026-12-01

The status-only [preflight collection](../evidence/physical/rawburst-0.1.9-acqdiag-v2-20261201/preflight-20261201T0618Z/collection.json)
passed at 06:18:13 UTC. Saved USB hardware fingerprints identified A/COM21,
B/COM24 and C/COM12; COM28 remains unassigned and unopened. A is rawburst
0.1.3 / 80 MHz / 115200, B is stopped TX 0.1.18, and C is rawburst 0.1.5 /
160 MHz / 460800. All three radios were verified off; no capture or source
event occurred.

The fixed [v2 preregistration](../evidence/physical/rawburst-0.1.9-acqdiag-v2-20261201/run-20261201T061813Z-A0F0EC92CB/preregistration.json)
is **NOT-RUN**, locally validates against that receipt and hashes to
`DC6E05794B18708EDEA7EBD7271C190C46FAA756A0417BE7F5B89DE1E0F7B12C`. Its
eight-row balanced schedule contains four adjacent pairs, two per receiver,
with at most four commanded 30 ms source events. Interpretation remains
limited to commanded-source-state code-domain comparison. The implementation
and regression tests for plan validation require a coherent commit and hosted
checks before flashing or transmission.

## Matched Board A/C v2 — completed 2026-12-01

The fixed [v2 batch report](../research/rawburst019-acqdiag-v2-20261201.md)
links the immutable plan, preflight, full installation/run/restoration receipts
and independent verifier replay. All eight acquisitions and shutdown/recovery
gates passed; all three boards ended radio-off. The preregistered code-domain
screen is **FAIL**: A-P1 3.67523, C-P1 21.15882, C-P2 0.0, and A-P2 104.89826
active/off RMS ratios. Board C fails its two-pair result because C-P2's active
mean-removed RMS is zero against a nonzero source-off control. The separate
standard-library verifier is **PASS**, maximum primary-vs-independent RMS
difference `0.0`; it preserves the scientific **FAIL**. The post-run verifier
schema correction and its exact failed assumptions are documented, and the
frozen plan and raw evidence remain unchanged. This remains code-domain,
commanded-source-state evidence, not calibrated RF output or generic I/Q
interpretation.

The separate [four-window persistence receipt](../evidence/physical/rawburst-0.1.9-acqdiag-v2-20261201/run-20261201T061813Z-A0F0EC92CB/run/persistence-analysis.json)
strictly replays and summarizes all eight records with four fixed 512-sample
segments per capture. It reports C-P2 active capture 5 constant across all four
segments (A/B distinct counts 1, transitions 0) while its paired source-off
record varies across all four. Computation is **PASS**; the frozen scientific
**FAIL** remains unchanged. Receipt SHA-256:
`28F65B5B8A26706D78F8BAC1B5FBBF520443B898C387D871B3237C52D167E8C8`.

## Duration-aware Windows audio replay — 2026-12-01

The offline Workbench resamples finite demodulated captures to mono PCM16
at 48 kHz while preserving their represented duration. The minimum playback
duration is configurable from 1 to 60,000 ms (default 250 ms), with a fixed 1 ms
floor, and both playback and WAV export enforce the selected value. Windowed-sinc resampling rejects
kernels over 16,385 taps before allocation. Synthetic analytic qualification
passes; the 40 MS/s fixture preserves a 25 ms duration and rejects a 30 kHz
tone that would alias to 18 kHz at a ratio of `2.15e-6`. No RF, serial or audio
hardware was used. See the
[qualification report](AUDIO-REPLAY-QUALIFICATION.md),
[original receipt](../evidence/audio/duration-aware-replay-qualification.json),
[1 ms boundary receipt](../evidence/audio/duration-aware-replay-1ms-floor-qualification.json),
and [updated Workbench geometry receipt](../evidence/ui/workbench-audio-1ms-floor-layout.json)
and [Workbench layout geometry receipt](../evidence/ui/workbench-layout-20261201T070049Z.json).

## Workbench capture-time waterfall — 2026-12-01

The finite I/Q waterfall now displays each frame's center time relative to the
start of the complete capture. It keeps at most the latest 100 rows for bounded
rendering while retaining the original frame timestamps. A 40 MS/s value marked
assumed produces assumed time and frequency axes; this does not calibrate the
sample clock. The feature is covered by synthetic tone-transition and bounded
frame tests plus a no-serial/no-audio geometry qualification at the standard
and minimum Workbench sizes. See the
[plot interaction and time-axis note](workbench-plot-navigation.md),
[spectrogram implementation](../python/sdr8266/spectrogram.py),
[tests](../tests/test_spectrogram.py), and
[layout/replay receipt](../evidence/ui/workbench-waterfall-time-axis-qualification.json).

## Board C serial-session crossover — 2026-12-01

The fresh-open/persistent-open experiment completed 8/8 captures under the
[frozen plan](../evidence/physical/rawburst-0.1.9-bootmode-crossover/run-20261201T082159Z-A1CE0E3AAE/preregistration.json).
Acquisition integrity, source-state validation, session manipulation and exact
C 0.1.5 app-image restoration passed; A/B/C ended radio-off. Active mean
magnitude exceeded its paired source-off control in all four pairs. Exact
constant lower-20 records were 0/4 in each connection mode, so the prior flat
record was **NOT-REPRODUCED**. One persistent active row still had only 8
unique words and a 1,300-sample identical run; with two pairs per mode and no
significance test, the mode effect is **INCONCLUSIVE**. The independent verifier
and analysis receipts preserve their exact schema/path errors and the
source-hash-linked supplementary corrections. See the [research note](../research/rawburst019-bootmode-crossover-20261201.md),
[run order](../evidence/physical/rawburst-0.1.9-bootmode-crossover/run-20261201T082159Z-A1CE0E3AAE/run/run-order.json),
[analysis](../evidence/physical/rawburst-0.1.9-bootmode-crossover/run-20261201T082159Z-A1CE0E3AAE/run/analysis.json),
[verification](../evidence/physical/rawburst-0.1.9-bootmode-crossover/run-20261201T082159Z-A1CE0E3AAE/run/independent-verification.json)
and [restoration](../evidence/physical/rawburst-0.1.9-bootmode-crossover/run-20261201T082159Z-A1CE0E3AAE/restoration.json).

## TX 0.1.21 ARM telemetry target build — 2026-12-01

The new fixed-2412 image records `rom_set_txclk_en(0)` as issued after the
ARM-path call and captures the tone register `0x600005B8` at that point. The
target fails closed if the tone-gate bit reads high and returns the register
snapshot with the gate result. `INFO` preserves the last ARM-time snapshot.
Both paths explicitly mark TX-clock readback unavailable; the compatibility
field `tx_clock_readback=false` is not a measured state. See the
[build receipt](../evidence/build/tx-fixed-2412-armreadback-0.1.21.json) and
[specimen notes](../specimens/tx/README.md#tx-0121-arm-state-telemetry).

The 290,608-byte target image hash is
`21C74452627063A7196C37582053A726B266EC0D7051A0D337C2CAAFC0302E6B`. Native
source/readback tests pass. This is **TARGET-BUILD / NOT-RUN**: it has not been
flashed, and no arm-only physical measurement was made. An arm-only state enters
`WIFI_STA`; it is not a verified RF-off sham.

## Row-timed four-pulse source-association batch — implementation / NOT-RUN

The current implementation binds target images to exact source/config hashes,
records receiver transaction start/end timestamps, fits separate CPU clocks
through bracketing binary SYNC exchanges, and aligns source-off/ARM-only
pseudo-schedules to the realized active TX START write delay in the matched
receiver/block. The timing classifier reports empirical-envelope membership
conditional on affine clock maps; no RF edge, sample aperture, carrier, power,
or sample rate is calibrated.

- [Method, frozen analysis gates and current status](../research/raw32-rowtimed-pulse-envelope-20261201.md)
- [BANK32-0.1.1 target build](../evidence/build/rawburst-bank-runtime-0.1.1-20261201.json) · [SRAM-map qualification](../evidence/build/rawburst-bank-runtime-0.1.1-map-20261201.json)
- [TX 0.1.24 target build](../evidence/build/tx-fixed-2412-timing-0.1.24.json)
- [Independent host timing-map implementation](../python/sdr8266/duplex_clock_alignment.py) · [row-timed replay analysis](../python/sdr8266/raw32_pulse_envelope_analysis.py)

The 17:53 UTC A/B/C status-only preflight has expired and is not eligible for
plan freeze. No board has received either target image and no active source row
has been sent.

## BANK32 long-code receiver and matched pilot — implementation / NOT-RUN — 2026-12-02

The receive-only BANK32-0.1.2 target, fixed scorer, source-state validator,
source-off Board C smoke runner, and plan-bound 24-bank A/C pilot runner are
implemented. Exact target image and SRAM map pass. The fixed scorer uses
rows 0–30 of the signed-10 q series against a fixed 31-chip code, excludes the
post-code row 31, performs no alignment search, and keeps the frozen 0.80
absolute-correlation threshold. Its seven synthetic classes pass the declared
method gates, including the complete 20–67.5 ms modeled phase, ±5,000 ppm
timing-skew positives and 0–5 ms source transition lateness. No physical
long-code bank or source association is claimed.

| Artifact | Result | Use |
| --- | --- | --- |
| [BANK32-0.1.2 build receipt](../evidence/build/rawburst-bank-runtime-0.1.2-20261202.json) · [preserved image](../dist/rawburst-bank32-0.1.2/sdr8266-rawburst-bank32-0.1.2.bin) · [checksums](../dist/rawburst-bank32-0.1.2/SHA256SUMS.txt) | PASS | 291,488-byte receive-only target; source/artifact hashes, build settings and target execution status |
| [SRAM map receipt](../evidence/build/rawburst-bank-runtime-0.1.2-map-20261202.json) | PASS | Symbol-level bounded metadata allocation; no physical heap/cadence claim |
| [Synthetic matcher receipt](../evidence/derived/raw32-longcode-bank-synthetic-qualification-20261202.json) | PASS / synthetic only | 5,000 vectors per class; selected null hit rate 0/5,000 each; physical detection NOT-RUN |
| [Pilot design/status](../research/raw32-longcode-pilot-design-20261202.md) | IMPLEMENTED / NOT-RUN | Frozen 24-bank schedule, controls, timing gates, source stop and restore criteria |

Local verification: 1,281 repository tests pass, along with focused test suite,
Python compileall, CLI help checks and the target build. Fresh PnP/fingerprint
matching mapped A/B/C to COM21/COM24/COM12; COM28 remains unmatched. COM16 and
COM27 are excluded S3 devices. Application profiles/radio-off state have not
yet been re-read in this batch. The next physical step is exact-head hosted CI,
then a fresh status-only preflight and one source-off Board C smoke with exact
restoration before any matched-pilot run.

## RAWBURST 0.1.9 snapshot smoke attempt 1 — FAIL / no target action — 2026-12-02

All eight exact-head push/PR workflows passed on
[`7108bc7`](https://github.com/techrote/SDR8266/commit/7108bc7367d98cfafa37230aa6b20e8f0dfe3b2d).
The full local suite passed 1,545 tests. The fresh
[21:58 UTC status/off preflight](../evidence/physical/esp8266-ceiling-line-20261202/preflight-20261202T2158Z/collection.json)
identified A/COM21 RAWBURST 0.1.3, B/COM12 stopped TX 0.1.18 and C/COM24
RAWBURST 0.1.5, all off.

The [22:02 attempt receipt](../evidence/physical/esp8266-ceiling-line-20261202/rawburst019snapshot-smoke-20261202T2202Z/run-receipt.json)
is **FAIL / NO-TARGET-ACTION**. It stopped during the Board A profile gate
because RAWBURST 0.1.3 omits `serial_baud` from INFO while the runner required
it. No application readback or write, capture, GO or source-start occurred.
The runner's final A OFF check also refused that invalid profile, so its
all-device-off gate is not a pass. The separate
[22:02:04 recovery preflight](../evidence/physical/esp8266-ceiling-line-20261202/preflight-recovery-20261202T2202Z/collection.json)
then verified A/B/C identity, centering and radio-off state, with no source
event. The issue is a host-profile compatibility error; it does not establish
an RF or receiver failure. The narrowly scoped legacy-baud fix and four new
regression tests are in local commit `1ac1641`. Its clean-source
[build receipt](../specimens/rawburst019snapshot/qualification-build-receipt.json)
records 37 focused tests and a passing map, SHA-256
`282718E3B9F47EF259992541330F0DF7F55E68DC3BEE0C512C1C1CD992387795`. The
smoke runner has been repinned and passes its artifact gate; that pin batch is
not yet committed or qualified. No second source attempt is eligible until
the pin commit passes exact-head hosted checks and a fresh status/off preflight.

## RAWBURST 0.1.9 snapshot smoke — PASS / restored / radio-off — 2026-12-02

After the profile fix and artifact pin, commit `96cab9726c55728d8b79fcc787dccb6ecd69a3ae`
passed all seven triggered hosted workflows. The [post-CI status/off preflight](../evidence/physical/esp8266-ceiling-line-20261202/preflight-postci-20261202T2216Z/collection.json)
completed at 22:17:09 UTC and identified A/COM21 as RAWBURST 0.1.3 at
80 MHz, B/COM12 as stopped TX 0.1.18, and C/COM24 as RAWBURST 0.1.5 at
160 MHz; all three were radio-off. COM28 remained unmatched and unopened.
The earlier 22:14:55 status/off preflight is also preserved, but the post-CI
collection is the one immediately associated with this physical run.

The [one-shot run receipt and raw frame](../evidence/physical/esp8266-ceiling-line-20261202/rawburst019snapshot-smoke-20261202T2217Z/run-receipt.json)
record completion at 22:17:32 UTC. Board B supplied one fixed 30 ms
channel-1, nominal 2412 MHz `RAWBURST_WINDOW`; Board A performed one GO and
received 1,024 RAW32 words. There was exactly one start attempt, one start
acknowledgement and one capture GO. The 386.4937 ms READY-to-GO interval
passed the predeclared 500 ms limit.

| Independent gate | Result | Evidence and limits |
| --- | --- | --- |
| Acquisition integrity | **PASS** | Exact 4,747-byte frame; 1,024-word / 4,096-byte payload; header/trailer identity and CRC32 `5E24D678`; no target count, overrun, guard or prefill failures. |
| Snapshot stability | **PASS at recorded read points** | Prefix read before/after radio-off and saved-copy CRCs agree; tail/guard sentinel mismatches are zero. Transient changes that revert between reads remain possible. |
| Source control | **PASS** | One bounded source start; firmware gate readback and host timing admission passed. These checks do not prove exact RF/sample overlap or independently measured RF output. |
| Restoration and closeout | **PASS** | Board A's prior 284,304-byte RAWBURST 0.1.3 image was restored and read back exactly (SHA-256 `9C34A60DD57009AAA8C948D1094D5523EC91188379C26B9F72530B59F8816FDE`); final status entries for A/B/C all report off; `restore_required=false`. |

The opaque payload SHA-256 is
`438F07CAC7530FB8C64094F076DAA4EC8B09F73181F6848105B36EC7BB12B932`; the
whole-frame SHA-256 is
`6B496C002A1CB5BBD5F49621A6F0BAE20E3D933230185CACA051D68ED521FA60`.
A separate read-only byte-level audit independently matched the framed and
saved payload bytes and recomputed CRC32/SHA-256 without unpacking sample
values. Its durable [audit receipt](../evidence/physical/esp8266-ceiling-line-20261202/rawburst019snapshot-smoke-20261202T2217Z/independent-byte-audit.json)
was generated by the standard-library [independent verifier](../tools/verify_rawburst019snapshot_bytes.py),
which also checks negative mutations using synthetic tests. This does not
assign ADC/IQ semantics or calibrate sample rate, PLL
scale, carrier or RF power. The failed 22:02 attempt remains **FAIL before
target action**; its recovery preflight is preserved separately and is not
overwritten by this successful retry.

The next implementation candidate adds fixed 10 ms and 100 ms post-radio-off
read points for the same prefix/tail/guard and records their times, while
retaining the current acquisition and snapshot gates. The A/C 48-bank
receiver-by-position crossover remains **NOT-RUN** pending a frozen station
record. The operator has confirmed 29 cm PCB edge gaps, 31 cm antenna-center
spacing and common trace direction; retain these values without re-estimating
them from photos. Rail clearance, cable routes/clearances and repeatable
fixation are still needed.

## Delayed-readout lifecycle v1 — historical pre-run build record — 2026-12-02

This entry preserves the target-build status before the 2026-12-03 physical
run. Its current disposition is recorded in the physical result below.

The isolated [`rawburst019snapshot_lifecycle`](../specimens/rawburst019snapshot_lifecycle/)
candidate adds fixed read-only inspections of the captured source prefix, unused
tail and guard at 10 ms and 100 ms after `radioOff()` returns. It records each
point and scan start/end offset, while preserving the existing acquisition and
snapshot.1 gates as separate unchanged checks. Offsets come from the target's
`micros()` clock relative to `radioOff()` return; they are target-local timing
observations, not an independently calibrated clock. The payload remains opaque.

| Artifact | Result | Identity |
| --- | --- | --- |
| [Clean-input build receipt](../specimens/rawburst019snapshot_lifecycle/qualification-build-receipt.json) | **PASS** | SHA-256 `2F9D9BE125A843FDC1F2CABC82AF5877F40151FE9B3687BA98E34CE87B35F9B0`; focused tests 7/7; `source_worktree_clean=true` |
| Firmware image | **TARGET-BUILD / NOT-RUN** | 289,936 bytes; SHA-256 `FC4B056965DC9D07BCA51F9159B51CC287377A8BB9121AF8A3140061D9DB9B81` |
| [Linked SRAM map](../specimens/rawburst019snapshot_lifecycle/qualification-map.json) | **PASS** | SHA-256 `73757452DE21FE752BCF1AA93B6CEF3E0CDC8B4EA0436927434359188CE37E67` |
| [Host lifecycle gate](../specimens/rawburst019snapshot_lifecycle/lifecycle_gate.py) | **PASS / synthetic only** | Independent 10/100 ms point timing, shape, CRC and gate mutation checks; seven focused tests |

No device has received this image. The one-shot runner now exposes the
candidate through explicit `--profile lifecycle`, while `snapshot` remains its
default. This path pins image/build/map/gate/source inputs, accepts only the
qualified extended-trailer field order, reports the lifecycle gate separately,
recognizes the version for safe-off, and binds restore-only recovery to the
receipt profile. A real candidate image-pin mismatch is tested before device
I/O. Focused results are 8 lifecycle-runner tests, 28 existing snapshot
parser/host/runner tests, and 7 target lifecycle-gate tests; the full repository
suite passes 1,569 tests. Physical use remains **NOT-RUN** pending push,
exact-head CI, and a fresh A/B/C identity/status/off preflight.

## Delayed-readout lifecycle v1 — physical timing FAIL; restored — 2026-12-03

The single exact-head run is preserved at
[`rawburst019snapshot-lifecycle-20261203T012634Z`](../evidence/physical/esp8266-ceiling-line-20261203/rawburst019snapshot-lifecycle-20261203T012634Z/).
Board B made one acknowledged fixed 30 ms channel-1 / nominal 2412 MHz
source-window start; Board A made one 1,024-word capture request. The run was
not retried. Acquisition integrity **PASS**, snapshot.1 stability **PASS**,
independent frame/payload byte verification **PASS**, and lifecycle value
integrity **PASS**. The lifecycle timing gate **FAIL** under its original fixed
limits: 2,500 µs maximum start lateness, 10,000 µs maximum duration from
target, and 5,000 µs maximum per scan.

| Observation | 10 ms point | 100 ms point |
| --- | ---: | ---: |
| Start / lateness | 15,405 µs / 5,405 µs late | 100,002 µs / 2 µs late |
| End / duration from target | 25,833 µs / 15,833 µs | 110,428 µs / 10,428 µs |
| Prefix scan | 5,215 µs; zero mismatches; CRC `AA1CAC49` | 5,211 µs; zero mismatches; CRC `AA1CAC49` |
| Tail scan | 5,125 µs; zero mismatches; CRC `731E31E7` | 5,133 µs; zero mismatches; CRC `731E31E7` |
| Guard scan | 85 µs; zero mismatches; CRC `D3D9B78E` | 81 µs; zero mismatches; CRC `D3D9B78E` |

The independently generated [byte and lifecycle audit](../evidence/physical/esp8266-ceiling-line-20261203/rawburst019snapshot-lifecycle-20261203T012634Z/independent-byte-audit.json)
checks frame/payload equality, CRC, SHA, snapshot and extended lifecycle
fields. Payload is 4,096 opaque bytes, CRC32 `AA1CAC49`, SHA-256
`5D6230932183A62779BC75EC247F2A7CCBC4D07A11287EA878FB9F1D2ABB21E7`; the
5,948-byte frame SHA-256 is
`D6EBDACF0B229C7F76F1C0F11AD7A85BFD4ACBEAF9A50FE187FE6B977868350E`.
The audit does not unpack sample words or calibrate any rate or RF quantity.

Board A was restored and read back to the exact prior 284,304-byte RAWBURST
0.1.3 image (SHA-256
`9C34A60DD57009AAA8C948D1094D5523EC91188379C26B9F72530B59F8816FDE`). The
runner restoration/final-off gate passed with `restore_required=false`; a
fresh [01:47 UTC status/off preflight](../evidence/physical/esp8266-ceiling-line-20261203/preflight-postaudit-20261203T0147Z/collection.json)
again identified L=A/COM21, M=B/COM12 and R=C/COM24 and passed all three
radio-off checks. COM28 remained unopened and S3/Pico hardware was not used.

## Delayed-readout lifecycle v2 — build/map and one physical run PASS — 2026-12-03

The isolated candidate is in
[`rawburst019snapshot_lifecycle_v2`](../specimens/rawburst019snapshot_lifecycle_v2/).
It keeps all v1 value checks and fixed timing limits and moves the 10 ms point
ahead of the baseline scans. V1/v2 source and ELF review shows v2 removed
per-sample memory fences and an out-of-line CRC call from the scan loops in
favor of one scan-entry fence and inline CRC. This is static implementation
evidence; physical timing remains **NOT-RUN**. After candidate source commit
`3345ca381de76231f5a19c0905b3163c51eb13c9`, the clean-source qualifier passed
11 focused tests, the PlatformIO target build and linked SRAM map;
`source_worktree_clean=true`. The clean build receipt SHA-256 is
`E54A5AE50A8235C15BD027BA5EC9E5069FE25C1CB617618D1A26DAE9CA2E35F0`, map
SHA-256 `5456A786646ABC86727A3BB5D4E0A71D96B7C1E5DE14C4D46DBC0FB110EC477F`,
and image SHA-256
`DFB331E3FD66B225CE7ADD019C8338CC2B2CA516B518A33B56C003C1F1599982` (290,256
bytes). The initial untracked-source receipt is superseded. Commit
`133402ef8bea2b6fd85aa0f5079146546c1b75d6` integrates it as the explicit
`lifecycle-v2` profile with separate artifact, gate and recovery pins; the
snapshot default and lifecycle v1 remain unchanged. The lifecycle runner suite
passes 13/13 and the full suite passes 1,575 tests. All eight push/PR hosted
checks passed on exact head `70db1698542843d0ff528a65de238950057a6941` before
physical use.

After the 02:28 UTC identity/status/off preflight, one run used the v2 image,
one fixed 30 ms Board B channel-1/nominal 2412 MHz source window and one 1,024-
word Board A RAW32 capture. Acquisition integrity, snapshot stability,
source-control shutdown, and independent byte/lifecycle replay **PASS**. The
v2 lifecycle gate **PASS** with the unchanged v1 limits:

| Point | Start / lateness | End / duration from target | Prefix / tail / guard scan duration |
| --- | ---: | ---: | ---: |
| 10 ms | 10,006 µs / 6 µs | 11,719 µs / 1,719 µs | 838 / 829 / 39 µs |
| 100 ms | 100,002 µs / 2 µs | 101,633 µs / 1,633 µs | 820 / 794 / 13 µs |

Every prefix, unused-tail and guard comparison had zero mismatches and matching
CRC. The [run receipt, raw frame, payload and independent audit](../evidence/physical/esp8266-ceiling-line-20261203/rawburst019snapshot-lifecycle-v2-20261203T0229Z/)
preserve the result. The 4,096-byte opaque payload CRC32 is `02CEDA5E`, SHA-256
`7A06309BA7311F40D9249C8D849C8CB5F6DD9496F71192573FC739013ADB9C9E`; the
5,948-byte frame SHA-256 is
`5E78998CE2DD23BADA78A4A809593BBDF9CF41ADB0F14B7CEB2C5D951C2A9D16`. No
payload words were unpacked.

Board A was restored and read back to its exact previous 284,304-byte RAWBURST
0.1.3 image, SHA-256
`9C34A60DD57009AAA8C948D1094D5523EC91188379C26B9F72530B59F8816FDE`;
`restore_required=false` and all three runner final radio-off checks passed.
The independent [02:31 UTC post-run preflight](../evidence/physical/esp8266-ceiling-line-20261203/preflight-postrun-20261203T0231Z/collection.json)
reidentified A/B/C, verified the expected restored/stopped profiles, and
passed radio-off checks for all three. This establishes a successful bounded
run under the tested setup, not calibrated RF output, exact RF/sample overlap,
generic RAW32 sample semantics or a causal active/off source-attribution
result.

## TX022 ceiling geometry transfer — completed 2026-12-03

The preregistered 24-capture transfer replicated the fixed `q=0.16`
sample-domain commanded-source-state rule independently on receivers A and C
in the recorded ceiling layout. All 24 captures passed integrity and source-
state validation; there were zero retries, failed rows, or classification
mismatches. The fixed per-board gate and independent raw-data verification
passed. Exact application-image restoration and final radio-off readback
passed on A/B/C. This transfers the earlier TX022 result to this setup; it
does not show that board spacing, the steel rail, or a cable caused the
response.

| Receiver | Source-off q | ARM-only q | Bounded-active q | Gate |
| --- | ---: | ---: | ---: | --- |
| A / left | 0.00408–0.01014 | 0.00413–0.01949 | 0.50949–0.51390 | PASS |
| C / right | 0.00710–0.00863 | 0.00726–0.00905 | 0.60040–0.60812 | PASS |

The fixed `q` threshold stayed 0.16, with four rows per condition per
receiver. The source made eight 30 ms channel-1 windows; ARM-only was a gate-
off control, not a verified RF-off sham. The user's recorded station has
31 cm antenna-centre spacing, 29 cm PCB edge gap, common antenna direction,
face-down boards, artexed gypsum and a steel rail about 20 cm below. Cable
routes and load details remain unknown and were held as found. Calibrated
interpretation is **NOT-CALIBRATED**: this does not measure RF output, exact
RF/sample overlap, carrier frequency or sample rate, and upper RAW32 word bits
remain opaque.

See the [dated result report](../research/tx022-geometry-transfer-results-20261203.md),
[fresh status-only preflight](../evidence/physical/esp8266-ceiling-line-20261203/preflight-postci-20261203T0320Z/collection.json),
[frozen plan](../evidence/physical/tx022-geometry-transfer-20261203/run-20261203T032053Z-6707EBEBC0A0CFC1/preregistration.json),
[24-row run order and captures](../evidence/physical/tx022-geometry-transfer-20261203/run-20261203T032053Z-6707EBEBC0A0CFC1/run-order.json),
[installation](../evidence/physical/tx022-geometry-transfer-20261203/run-20261203T032053Z-6707EBEBC0A0CFC1/installation.json),
[restoration](../evidence/physical/tx022-geometry-transfer-20261203/run-20261203T032053Z-6707EBEBC0A0CFC1/restoration.json),
[analysis](../evidence/physical/tx022-geometry-transfer-20261203/run-20261203T032053Z-6707EBEBC0A0CFC1/analysis.json),
and [independent verification](../evidence/physical/tx022-geometry-transfer-20261203/run-20261203T032053Z-6707EBEBC0A0CFC1/independent-verification.json).

## TX022 RAW32 shape analysis — descriptive-only — 2026-12-03

A separate post-run tool reran the frozen TX022 plan, row, integrity,
source-state, receiver and restoration checks before analyzing any sample
shape. All 24 records passed those existing checks. The new machine-readable
[shape report](../evidence/physical/tx022-geometry-transfer-20261203/run-20261203T032053Z-6707EBEBC0A0CFC1/shape-analysis.json)
has SHA-256 `53BEED24E560CA37F98D049E68C90AB41F85AC96DF9BF5F246E14B15E6EB5396`
and includes source hashes, every row metric and receiver/condition medians.

All eight bounded-active records had a mean-removed Hann-spectrum maximum at
bin +1 on A or -1 on C. The exploratory power share in bins -2..+2 had medians
of 0.9283 on A and 0.9888 on C, versus 0.0193/0.0212 for A source-off/ARM-only
and 0.0127/0.0116 for C. Active median mean-removed phase slopes were
`+0.0000938` and `-0.0002144` cycles/sample. Mean-removed lag-one coherence
medians were 0.999513 on A and 0.999909 on C; retaining DC instead gave
0.999908/0.999943 and also raised C source-off coherence to 0.9135. Both
definitions are reported separately because DC handling materially changes
the statistic.

This is a post-hoc **DESCRIPTIVE ONLY** shape result from the same captures as
the fixed-q test. The +/-2-bin region was selected after seeing the active
peaks; it is not a new gate. Cycles/sample remain uncalibrated, upper RAW32
bits stay opaque, and this does not establish RF output, exact RF/sample
overlap or generic complex-I/Q semantics. See the [analysis report](../research/tx022-raw32-shape-20261203.md)
and [`analyze_tx022_raw32_shape.py`](../tools/analyze_tx022_raw32_shape.py).
