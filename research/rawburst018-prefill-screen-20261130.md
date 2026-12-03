# RAW32 0.1.8 prefill-selection screen

**Current disposition (2026-11-30 23:37 UTC):** the replacement 0.1.8 screen
completed 32/32 captures with acquisition-integrity **PASS** and the frozen
prefill-follow scientific gate **FAIL**. A separate post-hoc lower-20
code-norm analysis found higher bounded-active values in 16/16 pairs
(median `82.6423×`); it is exploratory and does not revise the registered
result or calibrate RF amplitude. Receivers A/C were exactly restored and
independently verified. A fresh status-only check passed all three boards
radio-off; see the completed run and restoration below.

## Question and reason for this batch

The screen asks whether the opaque upper 12 bits of 32-bit capture words follow
one of two complementary pre-arm buffer fills, and whether their descriptive
histogram changes between a bounded owned-source event and source-off control.
It does not ask what those upper bits physically represent.

The preceding 0.1.7 six-capture run found 0/2,048 upper-bit matches to its sole
`0x5AA` fill in every capture; every upper value was `0x003`. That run omitted
source-off controls, so it neither established source association nor
determined whether another fill pattern would be retained. A repeated fixed
`0x5AA` sweep would add little; this batch adds the complementary `0xA55`
selection, a full pre-arm readback/CRC, and matched source-off pairs.

## Frozen design

The first executed plan is
[`preregistration-20261130T2200Z.json`](../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/preregistration-20261130T2200Z.json),
SHA-256 `89D1F15A62A198A5D5BD722CF2E9A4CA90ADCFD2A7C7EDAE0F15EBB6279CB53A`.
It remains immutable with its **FAIL** result and is not reusable. The original
`preregistration.json` is retained as superseded history after the earlier CI
workflow source change. The replacement plan binds the version-specific uint32
timing-counter contract and fresh post-restoration preflight; its hash and exact
path are recorded in the current disposition above.
It uses four randomized blocks and crosses receivers A/C, selected prefill
`0x5AA`/`0xA55`, and source-off/bounded-active conditions for 32 captures.
Each receiver/prefill pair within a block has adjacent off/on captures, with
pair order counterbalanced. The active arm explicitly starts one fixed Board B
TX 0.1.18 channel-1 event for 30 ms; there are at most sixteen such events.
Source-off controls do not start TX.

Before capture, firmware writes and reads back all 2,048 buffer words. The
host independently checks the sequence-specific marker CRC. Capture payload
count/CRC, guard, unwritten words, overrun, end-of-capture radio-off, source
state, and every stored port/fingerprint are separate integrity gates.

For each capture, the pattern-follow score is the selected-prefill upper-bit
agreement fraction minus agreement with its complement, over all upper bits
and words; it lies in `[-1,+1]`. For each block, receiver and source condition,
the two complementary-prefill scores are averaged. A cell passes only if all
four block scores are `>=0.90`, fails only if all four absolute scores are
`<=0.10`, and otherwise is **INCONCLUSIVE**. The overall pattern gate passes
only if all four receiver/source cells pass and fails only if all four fail.
These are fixed effect gates for a small screen, not power-calibrated
inferential tests.

The paired source-on/off upper-histogram total-variation distances are
descriptive with no inference threshold. Source association, prefill-follow,
and acquisition integrity remain separate dispositions. No RF output,
frequency, sample clock, amplitude, ADC width, or generic complex-I/Q meaning
is inferred.

## Implementation and frozen identities

Source commit
[`efab782`](https://github.com/techrote/SDR8266/commit/efab782f4dd0426c1d8d4bafa7648f3b0a75bf5a)
adds an isolated rawburst 0.1.8 target and host-side install, run, analysis,
restore and independent verification tools. It rejects evidence paths outside
the repository before device operations, binds all implementation files and
the firmware/platform configuration to the target receipt, and checks
identities in each recorded status. Restoration works per board; when the
run-order is absent or incomplete, a fully restored machine is
`RESTORED-UNVERIFIED`, never a full PASS.

The image is 285,472 bytes with SHA-256
`D2CDC9E538B642EFA1B1C656F73BEB8CFE763E126E8391B85FF80BC0F6A533B0`. The
clean-source target receipt is
[`rx-rawburst-raw32-prefill-0.1.8.json`](../evidence/build/rx-rawburst-raw32-prefill-0.1.8.json);
the linked map receipt is
[`rawburst-memory-map-0.1.8-raw32.json`](../evidence/build/rawburst-memory-map-0.1.8-raw32.json).
Both report PASS; the map locates the 8,192-byte capture area at `0x3FFE8000`,
with a 64-byte guard, saved copy and heap placement checks passing.

The 22:00:03 UTC status-only pre-install preflight was
[`preflight-20261130T2200Z`](../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/preflight-20261130T2200Z/):

- Board A / COM21: ESP8266EX / 4 MiB, rawburst 0.1.3, 80 MHz / 115200,
  centered, radio off.
- Board B / COM24: ESP8266EX / 4 MiB, TX 0.1.18, 80 MHz / 115200, centered,
  stop checks passed, radio off.
- Board C / COM12: ESP8266EX / 4 MiB, rawburst 0.1.5, 160 MHz / 460800,
  centered, radio off.

COM28 was enumerated as an unassigned CH340 and not opened. No Pico/ESP8285 or
S3 operation occurred. The 661-test repository suite, `compileall`, diff check,
target build and linked-map qualification passed. This remains host/build
evidence, not target execution.

## Execution sequence and recovery

The immutable plan must be committed and pushed before install or any source
event. Immediately before installation, enumerate only CH340 metadata and
require the three registered fingerprints to remain on the registered ports.
Then run the install, 32-capture runner, fixed analyzer, exact A/C restore, and
independent restoration verifier in
[`specimens/rawburst/README.md`](../specimens/rawburst/README.md#raw32-prefill-selection-screen--018).
The runner stops at the first failed gate and performs all-board safe-off.
Preserve partial captures and its run-order on any failure. Restore A to 0.1.3
and C to 0.1.5 using the exact preregistered images; Board B stays on TX 0.1.18
with source off. End with independently identity-bound all-board radio-off
verification.

## First physical attempt and recovery — 2026-11-30

The preregistered installation passed on A then C. Both complete 285,472-byte
readbacks matched the 0.1.8 image SHA, both receivers reported 0.1.8, and the
installer verified A/B/C radio-off. The frozen run then stopped at its first
row: Board C, sequence 1, bounded-active. The runner returned **FAIL** with
`RAW32 timing counters are out of the expected bounded range`, completed 0/32
captures, and preserved no sample payload. It invoked receiver OFF and source
emergency stop; all-board safe-off passed. No row was retried or replaced.

The restoration receipt is `RESTORED-UNVERIFIED` because the scheduled run did
not complete. It nevertheless verifies the exact A image (284,304 bytes,
SHA-256 `9C34A60DD57009AAA8C948D1094D5523EC91188379C26B9F72530B59F8816FDE`)
and C image (284,288 bytes, SHA-256
`85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF`) by full
readback, and reports both profiles centered/off. An
independent status-only postflight at 22:20 UTC again passed A/COM21 0.1.3 / 80
MHz / 115200, B/COM24 TX 0.1.18 / 80 MHz / 115200, and C/COM12 0.1.5 / 160 MHz
/ 460800, all radio off. COM28 remained unassigned/unopened.

Source inspection explains the parser gate: 0.1.8 captures the command-start
counter after complete line reception and prefill-token validation but before
sample-count parsing; that interval includes its 2,048-word prefill write/readback,
whereas the shared host adapter applied the older `<80,000`-cycle cap designed before that work was
added. The failed receipt does not retain the actual `RAW32DATA` timing value,
so its magnitude is unknown. The host adapter now accepts the 0.1.8 value only
as a positive uint32 diagnostic, keeps the legacy bound for 0.1.7, and records
that the counter is neither an RF sample clock nor a source-overlap measurement.
The scientific prefill score and gates are unchanged. Focused tests pass 54/54;
the full local suite passes 663 tests, compileall and diff checks pass. No
firmware source or image changed in this correction.

The post-restoration status receipt is
[`postflight-20261130T2220Z`](../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/postflight-20261130T2220Z/).
Failed run and recovery receipts remain under
[`run-0.1.8-screen-01`](../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/run-0.1.8-screen-01/),
[`installation.json`](../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/installation.json),
and [`restoration.json`](../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/restoration.json).
Do not analyze those as capture evidence. The next attempt must use a new
committed plan and distinct installation/run/restoration filenames; it is a
new attempt after a host implementation correction, not a continuation of the
failed schedule.

After a complete prefill screen is restored, implement the next acquisition
improvement from observed results. A post-header TX gate query cannot prove
capture overlap: prior RAW32 receipts put the header about 131 ms after the
pre-capture gate reply, beyond the 30 ms TX window. At best it is an
off-state/transport diagnostic, and the pending TX_STOPPED line must be drained
before any query. Do not treat it as source/sample synchronization.

## Resume preflight — 2026-11-30 22:37 UTC

Fresh status-only identification rechecked A/COM21 as the original rawburst
0.1.3 / 80 MHz / 115200 board, B/COM24 as fixed TX 0.1.18 / 80 MHz / 115200,
and C/COM12 as rawburst 0.1.5 / 160 MHz / 460800. All three CH340 fingerprints
match the established A/B/C map; all profiles are centered/stopped and radio
off. COM28 is present but remains unassigned and unopened. The complete
preflight collection is
[`preflight-20261130T2237Z`](../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/preflight-20261130T2237Z/).
No firmware was installed and no source event was issued during this recheck.

The replacement preregistration is
[`preregistration-20261130T2237Z.json`](../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/preregistration-20261130T2237Z.json),
SHA-256 `073320FF3D1B1A7C8411C9937F15ABAEADC3BA1973DB83E19C868CBD71FDFAF7`.
Its direct non-hardware validation passed with all 32 rows and source, artifact,
map, and fresh preflight hashes matching. Commit `427c36b` froze and hosted-
qualified it before installation. Its physical result and distinct receipts
are recorded below; the first failed attempt remains immutable.

## Second physical attempt — acquisition pass, preregistered gate fail — 2026-11-30

The corrected replacement plan was installed on A/C and completed all 32
captures. Installation, image readback, per-capture integrity, and final
safe-off all passed. The original fixed analyzer result is preserved at
[`run-0.1.8-screen-02/analysis.json`](../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/run-0.1.8-screen-02/analysis.json),
SHA-256 `1828364E6E9B5676A7E3956CEC1BEA20FD4E790DEBBA5EBC574C623BA1BB84CC`:
acquisition result **PASS**, preregistered scientific disposition **FAIL**.
Every one of the four receiver × source-state pattern-follow cells scored 0.0.
Every captured word had opaque upper 12 bits `0x003`; the two requested
complementary upper-bit prefills were absent from returned samples. The
upper-bit source-on/off histogram TV distances were also 0.0 because that
descriptive calculation only sees the same upper-bit point mass. This does not
measure the lower 20 bits.

The independently revalidated run-order is
[`run-0.1.8-screen-02/run-order.json`](../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/run-0.1.8-screen-02/run-order.json),
SHA-256 `8C54A26F3712286E3EA32EC25AEE1F66DE2CE1BEACAB134FB965317F10A1822C`.
It binds installation receipt SHA-256
`8C75396F6C8E2F3A328766AA95CBB52252AAD38B22050B1963BBA1CDD3D93FDC`, target
image SHA-256 `D2CDC9E538B642EFA1B1C656F73BEB8CFE763E126E8391B85FF80BC0F6A533B0`,
and the frozen plan. Every payload and sidecar was rechecked by the new
post-hoc analyzer for exact length, SHA-256, CRC-32, capture count, prefill
readback and source gate/stop fields.

The separate
[`low20-exploratory-posthoc.json`](../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/run-0.1.8-screen-02/low20-exploratory-posthoc.json),
SHA-256 `7C0497E636883619A789B0B6D35D91BEAE5F9FD5243777641A60715D0FD214CE`,
uses the repository's signed-10-bit A/B code convention for bits 0–19 and
reports both uncentered and mean-removed dimensionless code-norm RMS. This
analysis was selected after inspection of the same captures and is
**EXPLORATORY / NOT-CONFIRMATORY**. The uncentered paired ratio was higher in
all 16 bounded-active/source-off pairs: median `82.6423×`, range `13.3724×` to
`155.2052×`. Board A had 8/8 higher pairs (median `118.7656×`, range
`47.5723×`–`155.2052×`); Board C had 8/8 higher pairs (median `75.9020×`, range
`13.3724×`–`84.6044×`). Mean-removed ratios were also higher in 16/16 pairs,
with range `5.8256×`–`107.3888×`. The result is a promising commanded-source-
state-associated code response, not a scientific PASS for the original
prefill question, calibrated RF amplitude, ADC voltage, exact RF/sample
overlap, or generic complex-I/Q recovery.

An independent audit found that the first post-hoc analyzer did not cross-check
run-order conditions against the frozen schedule and sidecar echoes. The
analyzer now enforces those bindings, records exact module/CLI source hashes in
the result, and rejects degenerate control RMS values instead of clamping the
ratio denominator. Six focused tests pass, including rehashed condition and
sidecar tamper cases; the registered prefill result is unchanged.
The machine result records analyzer module SHA-256
`15F3F1642D0F2543998F4CFCDFB34956EDA73BB475BD6630BA3077F5A463691A` and CLI
SHA-256 `056EC6BF4B679E4FE41C43A6E8824C779F5BF3333F50662EBC5EA8A416BD8F70`.
Local qualification passes the full **669-test** unittest suite, Python
compileall for `python/`, `tests/`, and `tools/`, CLI help, and
`git diff --check`.

Across active captures, the firmware-reported source gate had a median
`23.6825 ms` conservative lower bound remaining at the host gate-query reply
(range `22.162 ms`–`23.878 ms`). The receiver command-to-capture-start counter
was `918618`–`918896` CPU cycles at its reported 80 MHz profile, about
`11.483`–`11.486 ms` after complete command reception. The roughly `143.6 ms`
command-write-to-RAW32-data-header time is after acquisition and includes the
output/host path; it is not evidence that the 30 ms source missed the capture.
These separate firmware/host observations do not provide a shared RF/sample
clock or an independent measurement of radiated power.

Exact A/C image restoration passed, then the independent
[`restoration-verification-20261130T2237Z.json`](../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/restoration-verification-20261130T2237Z.json)
passed (`40357A297CFA62075B7563FC322DE900FAD8481D922050619C5CF7EE38452A2D`).
During the original-profile probe, Board C's first status attempt at 115200
timed out; the recorded retry at 460800 identified the expected 0.1.5 profile,
and its exact image write/readback then passed. A new status-only collection at
23:12 UTC reidentified all three ESP8266 identities/profiles, centered or
stopped and radio-off; see
[`preflight-20261130T2312Z`](../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/preflight-20261130T2312Z/)
and collection SHA-256
`F9B1F23529E7D36AE578DFCFFB8C54620C547B8F7FAD222E3B5721271A29E4C3`.
COM28 remains unassigned and unopened. No Pico or S3 was accessed.

A subsequent status-only check at 23:36 UTC reidentified A/COM21 rawburst 0.1.3,
B/COM24 fixed TX 0.1.18, and C/COM12 rawburst 0.1.5, all centered/stopped and
radio-off. Its [collection receipt](../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/preflight-20261130T2336Z/collection.json)
has SHA-256 `7A41FC29B22F52200DEFBFC63AAB47F2C0F99B94D3AB6C49981AFFEEE6184EC0`.
COM28 remains unassigned and unopened; Pico and S3 were not accessed.

The offline implementation is
[`analyze_rawburst018_low20_posthoc.py`](../tools/analyze_rawburst018_low20_posthoc.py)
with pure code-domain metrics in
[`rawburst018_low20.py`](../python/sdr8266/rawburst018_low20.py) and synthetic
hash/tamper tests in
[`test_rawburst018_low20_posthoc.py`](../tests/test_rawburst018_low20_posthoc.py).
It leaves `analysis.json` and the failed registered gate unchanged. Next:
freeze an independent, smaller source-state replication with one fixed prefill
and a preregistered lower-20 code metric. Use the observed effect only to
choose that future gate; do not reclassify this post-hoc result as
confirmatory. A PREPARE/READY→GO receiver protocol remains a useful separate
timing improvement, but is not needed to explain the upper-bit zero metric.
