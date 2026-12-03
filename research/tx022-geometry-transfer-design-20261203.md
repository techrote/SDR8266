# TX022 geometry-transfer replication — 2026-12-03

## Question and claim limit

Does the already frozen TX022 per-receiver `q=0.16` source-state rule
reproduce in the operator-confirmed ceiling-line setup, with Board B as the
bounded source and Boards A and C tested sequentially as matched receivers?

TX022 already answered the generic source-state question on its earlier
unrecorded layout. This is a contextual transfer replication. A result cannot
attribute any difference to antenna spacing, the ceiling, curtain rail, USB
leads or the high-current lead, and it cannot establish that radiated RF alone
caused the sample-domain response. ARM-only is PHY-prepared with its gate read
back off; it is not a verified RF-off sham. Host timing and the requested
40 MS/s value do not calibrate RF or sample clocks.

## Frozen station and records

Use the mounted line without moving boards or cables:

- Left/middle/right are A/B/C, respectively.
- Adjacent antenna-trace centers are operator-confirmed at 31 cm; adjacent PCB
  edges are 29 cm apart.
- All boards face down and their PCB antenna traces point the same way.
- The ceiling is artexed gypsum board. The steel-tube curtain rail is about
  20 cm below the row.
- Define the analysis/setup axis as left-to-right; do not infer a compass
  bearing from the photos.
- The operator unplugged and reconnected the boards left-to-right and assigned
  the new aliases by position. The current L/M/R preflight endpoint hashes for
  B and C are opposite their aliases in the consumed 2026-12-01 TX022 plan.
  These hashes identify host USB paths, not unique board hardware. The new
  geometry-transfer plan binds the positional mapping and fresh firmware
  profiles; only this explicit station-observation mode can opt into the
  documented B/C endpoint exchange. Any other fingerprint permutation fails
  closed. All existing non-geometry plans keep the archived identity check.
- The user previously reported a close, parallel lead supplying a couple of
  amps. Its exact route, distance, parallel length, endpoints and live load
  state are not established in prior evidence. Keep it as found and mark
  unmeasured details unknown. Do the same for USB lead routes and lengths.

The setup-observation receipt is hash-bound into the new geometry-transfer
preregistration. At execution, preserve the as-found cable and load conditions
through all rows; keep people and large objects away from the array during
capture. If a board, cable route or load state moves or changes, stop and record
the run as compromised/INCONCLUSIVE. No result from this design assigns
causality to those conditions.

## Protocol

Reuse the TX022 firmware, settings, four balanced paired templates, independent
checks and analysis unchanged. Use a fresh 64-bit seed and fresh unique
per-row nonces. The plan binds the new status-only preflight, endpoint
fingerprints, six exact images, source closure, station-observation file/hash
and a new output directory. Never edit or reuse the consumed TX022 plan.

Each of A and C receives four source-off, four PHY-prepared ARM-only and four
bounded-active captures (24 total). The schedule has four paired blocks, A-first
and C-first two each, and balances each active row before/after each control
within receiver. Board A and C remain separate dispositions; no pooling,
threshold refit or row replacement is allowed.

| Template | First receiver block | Second receiver block |
| --- | --- | --- |
| 1 | A: OFF, ARM, ACTIVE | C: ACTIVE, ARM, OFF |
| 2 | C: ARM, ACTIVE, OFF | A: OFF, ACTIVE, ARM |
| 3 | A: ARM, ACTIVE, OFF | C: OFF, ACTIVE, ARM |
| 4 | C: ARM, OFF, ACTIVE | A: ACTIVE, OFF, ARM |

`OFF` sends no ARM or START and records source radio-off status. `ARM` requires
TX_ARMED, a fresh INFO cross-check, live tone-gate-off readback, no START,
capture within the lease and ESTOP; label it PHY-prepared, not RF-off. `ACTIVE`
allows exactly one operator-started 30 ms channel-1 / requested 2412 MHz event,
with pre-GO gate readback, GO admission, stop and shutdown checks. The eight
events have a maximum total commanded duration of 240 ms.

## Independent gates and fixed analysis

1. **Acquisition integrity:** exact READY/END and framing, 2,048 words,
   payload CRC/hash, `0x5AA` prefill, guard, overrun, unwritten-tail and
   receiver-off checks for every record.
2. **Source control:** source identity/profile, condition-specific ARM or START
   actions, live gate readbacks and stop/off evidence. This is not an RF power
   measurement or a shared capture clock.
3. **Relative code-domain rule:**
   `q = sqrt(mean((A/512)^2 + (B/512)^2))` over the complete 2,048-word
   record, with the already fixed threshold `0.16`.

Each receiver independently passes only if all four OFF and four ARM q values
are `<= 0.16`, all four ACTIVE values are `> 0.16`, and integrity/source gates
pass. A valid threshold counterexample is FAIL. Incomplete/invalid rows without
a valid counterexample are INCONCLUSIVE. Overall PASS requires independent PASS
on both A and C. Do not pool the boards or adjust the threshold after seeing
results.

Stop on the first failed or ambiguous row. Never retry or replace a row. Use
safe-off recovery if needed. Restore every board on which installation was
attempted to the exact preflight app image, verify byte count and readback hash,
then freshly identify A/B/C and verify all radios off. Restoration is an
application-image restore, not a full-flash backup restore.

## Execution status

**PREREGISTRATION / NOT-RUN.** Freeze only after a fresh A/B/C identity/status/
radio-off preflight and the hash-bound setup-observation receipt are present.
No new hardware action is authorized by this design document; bounded activity
remains covered by the user's existing ESP8266 authorization and the explicit
host `--allow-bounded-active` action at execution.
