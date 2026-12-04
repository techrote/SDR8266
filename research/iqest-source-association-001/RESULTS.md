# IQ_EST bounded-source association — results

**Physical result: NOT-RUN.** No source-on, source-off sham, or receiver
capture has been collected for this method. This record must be updated only
from a preserved session and independent finalizer output.

The active frozen method is revision 5: [`METHOD.md`](METHOD.md), plan
[`plan.json`](plan.json), SHA-256
`D26516991C0DE3B00BAC24B56E708F18439A8333D4F9607AD474DD38ACB8EADD`.
The pre-execution revision 4 is preserved byte-for-byte at
[`plan-revision-4-before-transfer-deadline.json`](plan-revision-4-before-transfer-deadline.json),
SHA-256 `E5396611F5FDDB746D57428FE39053D8EFE382E8A4A9521966C15E4A225A8971`.
Revisions 1–3 and their hashes remain recorded in `METHOD.md`.

Revision 5 was frozen before physical association data after an independent
wire-rate audit showed that revision 4's 1.0 s capture-return limit was
impossible at 115200 baud: 12,864 payload bytes alone require 1.117 s at 8N1.
The new 2.0 s bound is an operational transfer deadline. The 600/100/200 ms
source-frame and acquisition-completion gates, CCOUNT checks, and scientific
threshold are unchanged. Revision 4 has no physical data and is retained as
the superseded plan.

## Current device evidence

| Gate | Status | Evidence |
|---|---|---|
| Passive port inventory | PASS | [`host-port-inventory-20261204T175203Z.json`](../../evidence/physical/receiver-inference-002/host-port-inventory-20261204T175203Z.json): CH340 COM12/21/24 plus unmatched COM28; S3-class COM16/27 excluded and unopened |
| Latest baseline A/B/C INFO and radio-off | PASS | [`device-state-refresh-20261204T1753Z.json`](../../evidence/physical/receiver-inference-002/device-state-refresh-20261204T1753Z.json): A=.13, B=.18, C=rawburst .15; all ESP8266EX/4 MiB and radio-off |
| Candidate-role preflight for A=.13, B=.18, C=rawreg .2.1 | NOT-RUN | The 17:52Z attempt was INCONCLUSIVE because C was still rawburst .15; no flash, capture, arm, or TX occurred |
| Source-bound `.2.1` build receipt | PASS | [`rx-iqest-raw-register-0.2.1-160mhz.json`](../../evidence/build/rx-iqest-raw-register-0.2.1-160mhz.json), SHA-256 `8E9BAC2F1B99C4D6927F94C99A09A834B1F2F11A2C9F81073E20557A753F9DFA`, source commit `0ad3f4e0cb25e7de1465d818804857468f434d0b`; target execution remains NOT-RUN |
| Focused local implementation suites | PASS | 83/83 tests across raw-register build/replay, source-association orchestration, TX flash, and restoration gates |
| Full local unittest discovery | PASS | 945 tests in 918.846 s; 3 skipped by host/environment conditions |
| Exact-head hosted workflows | NOT-RUN | Branch has not yet been pushed for qualification |
| Pinned Board B TX .19 install and exact readback | NOT-RUN | No install receipt |
| 72-capture acquisition and independent replay | NOT-RUN | No association session |
| Per-row source-state gate | NOT-RUN | No association session |
| Frozen code-power scientific score | NOT-RUN | No finalizer receipt |
| Board B .18 / Board C rawburst .15 restoration | NOT-RUN | Candidate images have not been installed |
| Final A/B/C radio-off | NOT-RUN | Must be verified after any physical session |

Board B's available shutdown predicates pass, but its TX-clock readback is not
available and is not an independent RF-output measurement. The current
baseline receipt is a read-only identity/status check; it is not the
candidate-role preflight required to install or run the experiment.

## Offline method and implementation gates

The fixed method compares 12 randomized active `off/on/off` blocks with 12
source-off center-slot shams, for 72 finite Board C captures. The scientific
gate remains at least 10/12 positive active contrasts and median active
contrast at least three times the maximum of median bracket drift, median
absolute sham contrast, and 1 code². No p-value is computed and no threshold
may change after physical data.

The firmware profile is `rxrawreg160timing` 0.2.1-rawreg, 160 MHz, 115200
baud, 64 outputs. It reports command-accept and first-IQ CCOUNT values; the
independent saved-wire replay verifies those values and all 63 output
intervals. Those checks are CPU-local application timing only, not RF aperture
timing or a calibrated sample clock. No absolute RF-output measurement exists.

## Physical session

No association-session artifacts exist. On execution, record the session
directory, fresh candidate-role preflight, exact receiver and source build
provenance, all 72 capture/replay pairs, independent finalizer output, exact
restoration readbacks, and final A/B/C identity/off receipt. Abort on the
first failed row, preserve partial evidence, stop the source safely, and do
not replace or retry a frozen row.
The finalizer's `result` covers acquisition, source-state and scientific gates
only. Keep `experiment_closeout` pending until both exact restoration receipts
and a separate final all-board radio-off preflight pass.

## Claim boundary

Only a complete PASS at acquisition integrity, source-state integrity,
scientific response, restoration, and final radio-off gates can support a
bounded source-associated IQ_EST estimator-code response at this combined
receiver/station setup. The experiment does not distinguish radiated from
conducted coupling, establish payload recovery or ROM IQ_EST physical meaning,
or calibrate ADC interpretation, sample rate, PLL scale, RF amplitude, EIRP,
spectral mask, or regulatory compliance.
