# TX022 matched A/C receiver screen — completed 2026-12-01

## Question and frozen design

TX022 asked whether the unchanged `q=0.16` detector transfers from the
prospective Board C evidence to Board A, while reproducing on Board C, when
both receivers use the same RAWBURST image/settings and one Board B source.
Each receiver was scored separately. The paired A/C comparison was
supplemental and did not pool receivers or change the threshold.

The frozen schedule contains 24 captures: 12 per receiver, with four rows
each for source-off, PHY-prepared ARM-only, and bounded-active. Board B emitted
eight operator-started 30 ms windows on channel 1 (2.412 GHz), for 240 ms total
commanded active duration. The runner stopped after any failed row and allowed
no retries or replacements. Each capture retained 2,048 RAW32 words. `q` is
`sqrt(mean((A/512)^2 + (B/512)^2))` over that whole record; the user-supplied
40 MS/s scale is not physically calibrated.

## Qualification and frozen identities

The physical run used source revision
[`248645645a1e62e79554c26d3d83e7a4392c15c4`](https://github.com/techrote/SDR8266/commit/248645645a1e62e79554c26d3d83e7a4392c15c4).
All six hosted workflows passed on that exact revision: [full push](https://github.com/techrote/SDR8266/actions/runs/46653987387),
[RAWBURST 0.1.8 push](https://github.com/techrote/SDR8266/actions/runs/46653987522),
[RAWBURST 0.1.9 push](https://github.com/techrote/SDR8266/actions/runs/46653987382),
[full PR](https://github.com/techrote/SDR8266/actions/runs/46654002508),
[RAWBURST 0.1.8 PR](https://github.com/techrote/SDR8266/actions/runs/46654002659),
and [RAWBURST 0.1.9 PR](https://github.com/techrote/SDR8266/actions/runs/46654002631).

The fresh status-only preflight at 13:17:52.461 UTC mapped boards using saved
CH340 hardware fingerprints: A/COM21, B/COM24, C/COM12. All expected firmware
profiles and radio-off checks passed. COM28 was unmatched and left unopened.
The [preflight collection](../evidence/physical/tx022-matched-receivers-20261201/preflight-20261201131742Z/collection.json)
and its three board receipts are retained. The plan was frozen 27.7 seconds
later with seed `1C0D9C4D483F6CBE`; its SHA-256 is
`F39319F88AA351F6CED395411E9E63D987A46CF7601AE15B5F76C4F29FC380B0`.

Pinned target images were RAWBURST 0.1.9 SHA-256
`286BE1F0B2B2C865514E197F9D57E08699F5DAEA68B14DEE5FB4E1A645D1F39C` on A/C
and TX 0.1.21 SHA-256
`21C74452627063A7196C37582053A726B266EC0D7051A0D337C2CAAFC0302E6B` on B.
The restore targets were A RAWBURST 0.1.3 (`9C34A60DD57009AAA8C948D1094D5523EC91188379C26B9F72530B59F8816FDE`),
B TX 0.1.18 (`B09CF8EA83371D79746EE87E174FBE67F44F33D3C161A09EBB7F877424F93A2C`),
and C RAWBURST 0.1.5 (`85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF`).

## Physical result

The run completed **24/24 rows**, zero capture retries, no failed sequence,
installation PASS, and restoration PASS. Acquisition integrity and source-state
validation passed on both receivers. The exact fixed threshold classified all
four active rows above `0.16` and all eight controls at or below `0.16` on each
receiver.

| Receiver | Source-off q (n=4) | ARM-only q (n=4) | Bounded-active q (n=4) | Receiver gate |
|---|---:|---:|---:|---|
| A | 0.004398–0.010523 | 0.004173–0.005000 | 0.620215–0.688600 | PASS |
| C | 0.007845–0.008515 | 0.008389–0.009376 | 0.606956–0.635039 | PASS |

The per-condition medians are preserved in `analysis.json`. Across the 12
matched A/C condition rows, classifications agreed 12/12 times, with zero
mismatches. This remains descriptive evidence; there was no board-specific
threshold fit, receiver pooling, or inference about general carryover.

The peer RAW32 response supports a repeatable, relative code-domain association
with the controlled source under these settings. It does not measure absolute
RF output, carrier accuracy, spectrum, radiated power, compliance, ambient-RF
absence, or a calibrated sample clock. ARM-only enters `WIFI_STA` with the TX
gate off; it is not a verified RF-off sham. No generic complex-I/Q
interpretation follows from this `q` result.

## Independent verification and verifier wiring defect

The primary analysis passed. The first invocation of the frozen independent
verifier failed before writing its planned receipt with:

> `AttributeError: module 'analyze_tx021_source_attribution' has no attribute '_validate_campaign_binding'`

The frozen verifier looked for `_validate_campaign_binding` and
`_failed_capture_attempt` on the TX021 CLI analyzer module. Their pinned
implementations are in `python/sdr8266/tx021analysis.py`. Editing either the
frozen verifier or plan would have invalidated the source closure, so both were
left unchanged. The plan's implementation hashes normalize source line
endings; the context receipt records those normalized closure hashes and the
raw worktree-byte hashes. The new postrun driver
[`verify_tx022_matched_receivers_postrun.py`](../tools/verify_tx022_matched_receivers_postrun.py)
bridges those two helper names in memory, then runs the unchanged verifier.
Its [context receipt](../evidence/physical/tx022-matched-receivers-20261201/run-20261201T131820Z-1C0D9C4D483F6CBE/verification-context.json)
records the original failure, bridge, and hashes. The supplemental verification
passes all 24 rows; its standard-library signed-10 RAW32 hash/CRC/`q` reference
is independent, while source-state, identity, campaign-binding, and restoration
semantics reuse pinned TX021 validators.

The durable evidence set is the
[frozen plan](../evidence/physical/tx022-matched-receivers-20261201/run-20261201T131820Z-1C0D9C4D483F6CBE/preregistration.json),
[installation](../evidence/physical/tx022-matched-receivers-20261201/run-20261201T131820Z-1C0D9C4D483F6CBE/installation.json),
[24-row run order](../evidence/physical/tx022-matched-receivers-20261201/run-20261201T131820Z-1C0D9C4D483F6CBE/run-order.json),
[raw captures and sidecars](../evidence/physical/tx022-matched-receivers-20261201/run-20261201T131820Z-1C0D9C4D483F6CBE/captures/),
[restoration](../evidence/physical/tx022-matched-receivers-20261201/run-20261201T131820Z-1C0D9C4D483F6CBE/restoration.json),
[analysis](../evidence/physical/tx022-matched-receivers-20261201/run-20261201T131820Z-1C0D9C4D483F6CBE/analysis.json),
[independent verification](../evidence/physical/tx022-matched-receivers-20261201/run-20261201T131820Z-1C0D9C4D483F6CBE/independent-verification.json),
and [verifier context](../evidence/physical/tx022-matched-receivers-20261201/run-20261201T131820Z-1C0D9C4D483F6CBE/verification-context.json).
Run-order SHA-256 is
`B1B5627A5AC7FDFD451D9732012D10469D350C43D774E58F4C25C784F25E2894`;
analysis SHA-256 is
`0C711073247DCCBBDA9E3DA6C1A39623F4027407BA44E73E293C10FA2B247043`;
independent verification SHA-256 is
`DAD3881E5EB830400EAB02BDCD120509EDDCFE558759511DA15C15F507E90CF4`.

Restoration verified exact application-image readbacks for A/B/C and final
radio-off status for every board. This was not a full-flash restore. No S3 or
Pico/ESP8285 device was opened or operated; the ESP8266 results do not extend
to the hybrid specimen.

## Next acquisition batch

The next valuable path is a RAWBURST bank of sparse snapshots for TX 0.1.21's
fixed 31-chip long-code pilot. A single 2,048-word record is far too short to
cover its 3.1-second schedule, so first reanalyze retained TX021 RAW32 payloads
in fixed 32/64/128/256-word windows to select a viable snapshot size. Keep the
original `q=0.16` rule unchanged and do not apply it to shorter windows. Then
build a compile-only 31×64-word bank candidate and qualify its SRAM/map and
guard placement before adding a runtime command or physical transmission.
This follow-on is not yet preregistered or run.
