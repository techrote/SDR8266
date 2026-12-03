# RAWBURST 0.1.9 Board C session crossover — 2026-12-01

## Question and frozen design

The preregistered question was whether fresh-open-per-capture versus one
persistent receiver connection changes the occurrence of constant lower-20
RAW32 records under paired bounded-active/source-off states, and whether each
active complex-code mean magnitude exceeds its paired source-off control.
Constant-record counts were descriptive with no significance test. The mean
gate required the active magnitude to exceed the paired off magnitude in all
four pairs. No samples were pooled.

The frozen plan used Board C as the receiver and Board B as the bounded source.
It scheduled two adjacent pairs in each connection mode, one active-first and
one off-first pair per mode, with randomized block order. It allowed four
30 ms commanded channel-1 tone-gate events. The firmware's separate 100 ms
ESP8266 SDK callback is a software fallback, not a hardware duration bound.

## Identity and execution

Status-only checks matched the saved ESP8266 bridge fingerprints to A/COM21,
B/COM24 and C/COM12. COM28 was an unmatched CH340 and stayed unopened. The
status-only collection passed for A rawburst 0.1.3 / 80 MHz / 115200, B TX
0.1.18 stopped, and C rawburst 0.1.5 / 160 MHz / 460800. All radios were
verified off. S3 USB metadata was not opened as a serial endpoint; no S3 or
Pico/ESP8285 was operated. The Pico remains unused and its cable is available.

The frozen plan is
[`preregistration.json`](../evidence/physical/rawburst-0.1.9-bootmode-crossover/run-20261201T082159Z-A1CE0E3AAE/preregistration.json),
SHA-256 `EB59787B703F5B1061A19582FA1D0A1AE18A1FB8147504AC4A73F0B99A962EF6`.
It binds the fresh
[preflight](../evidence/physical/rawburst-0.1.9-acqdiag-v2-20261201/preflight-20261201T0821Z/collection.json)
and implementation hashes. Board C alone was installed with RAW32 0.1.9. All
eight planned captures completed with payload count, CRC/SHA, token, prefill,
guard, overrun and receiver radio-off checks passing. Source gate/admission/
normal-stop checks passed for all four active rows; independent Board B
radio-off checks passed for all four controls. No row was retried or replaced.

The receiver-open manipulation check passed: fresh-open captures had four
distinct session IDs and firmware protocol sequence `[1,1,1,1]`; the persistent
block had one session and sequence `[1,2,3,4]`. This demonstrates the planned
boot/session distinction. It does not establish a particular DTR edge.

## Fixed results

| Pair | Receiver mode | Order | Active mean magnitude | Source-off mean magnitude | Gate |
|---|---|---|---:|---:|---|
| FRESH-P1 | Fresh open per capture | Active first | 0.557181 | 0.006354 | PASS |
| FRESH-P2 | Fresh open per capture | Off first | 0.561824 | 0.006313 | PASS |
| PERSISTENT-P1 | Persistent session | Active first | 0.705707 | 0.006253 | PASS |
| PERSISTENT-P2 | Persistent session | Off first | 0.574322 | 0.006703 | PASS |

All four preregistered active/off complex-code mean comparisons passed. These
are normalized code statistics under the commanded states. They are not
calibrated amplitude or proof of exact RF/capture overlap.

No exact constant lower-20 record occurred: both source states had 0/4
constant records in each connection mode. The previous flat-record observation
was therefore **NOT-REPRODUCED** in this screen. One persistent-session active
capture was still unusual: eight distinct lower-20 words and a longest
identical-word run of 1,300 of 2,048 samples. The other active captures had
194, 198 and 194 distinct words with longest runs of 5, 4 and 5. With two
pairs per mode and no significance test, the connection-mode effect remains
**INCONCLUSIVE**; these counts do not establish equivalence or identify the
cause of earlier constant records.

## Independent verification and correction record

Board C was restored to the exact 284,288-byte 0.1.5 application image; image
readback SHA-256 matched
`85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF`. The
restoration receipt and final A/B/C checks report all boards radio-off. This is
an application-image restore, not a full-flash restore.

The plan-pinned independent verifier initially exposed three metadata-check
defects, preserved in its
[verification receipt](../evidence/physical/rawburst-0.1.9-bootmode-crossover/run-20261201T082159Z-A1CE0E3AAE/run/independent-verification.json):
it compared an absolute payload path with a basename, compared the cumulative
run open count with the persistent block-local count, and required an exact
summary dictionary that differed in field names from the runner's summary.
The supplemental wrapper kept the pinned verifier source unchanged, resolved
each absolute sidecar path to its repository-confined payload, reconstructed
the two open-count scopes separately and compared manipulation results from
the eight capture rows. Acquisition integrity, source-state validation and
restoration then all independently passed.

The plan-pinned primary analyzer raised `KeyError: 'pair_order'` because its
capture summary omitted a preregistered metadata field used by the pair report.
The supplemental analyzer propagated that frozen schedule label into the
summary. It did not change pair membership, sample statistics or the gate. Its
[analysis receipt](../evidence/physical/rawburst-0.1.9-bootmode-crossover/run-20261201T082159Z-A1CE0E3AAE/run/analysis.json)
records the correction source hash and the original error. Raw captures and
the frozen plan remain unchanged.

Hashes: run order
`14B48772973100ADB50D5E0446E58008D937D97481F42B39B88B1984EABC3ED4`,
independent verification
`3A12B360ED6DEC0EC267064EA347443E1C8D3676252AD02BB25A095DABCEE518`,
analysis
`A62E9FBDFC435F93944A5B66C3BA0F826DB2A112DBFA8928B568124B948B46A1`, and
restoration
`1C85FB4B56C235CC3474FD430F595835BB89DC875A31C867A95CC02988CDA2DA`.

## Interpretation and next action

Separate gates: acquisition integrity **PASS**; source-state checks **PASS**;
open/session manipulation **PASS**; paired active/off mean-magnitude screen
**PASS**; recurrence of exact constant records **NOT-REPRODUCED**; effect of
connection mode on those records **INCONCLUSIVE**; calibrated RF output and
sample-rate interpretation **NOT-RUN**. Source-off describes Board B firmware
state; ambient RF was not characterized. The nominal sample-rate scale remains
uncalibrated.

Before any future plan, retain this plan-pinned runner and verifier unchanged
for replay. A read-only code audit found the runner's fresh-session
`open_count_for_block` field would use a run-wide count if a future randomized
plan places the persistent block first. This plan's frozen order was fresh
first, so its recorded counters are correct. Fix that bookkeeping in a new
runner version and add regression coverage before freezing another session
plan.

The next high-value physical candidate is a separately preregistered
Board B **armed-but-never-started** control. The TX ARM path issues the ROM
`rom_set_txclk_en(0)` call, programs the tone gate off, and enters the
firmware's `armed` state; it does not issue custom TX START. The gate is
readable during the arm lease, but the ROM clock API has no independent
readback. Record the clock-disable call as issued, the live gate readback
separately, and make no claim that firmware independently verified TX-clock
state. A matched source-off/arm-only/bounded-active screen can test whether the
code-domain mean tracks PHY preparation or the gated tone, while treating any
incidental SDK/PHY behavior during `WIFI_STA` preparation as part of the
arm-only condition. Implement explicit armed-state checks, ensure no START
command exists on the arm-only path, keep short enforced durations for active
rows, and recheck source-off/restoration behavior. Do not combine it with this
closed run.

The separate Welch PSD host tool is available at
[`analyze_capture_welch.py`](../tools/analyze_capture_welch.py) with its
[method notes](../docs/WELCH-PSD.md). It requires an explicit sample rate and
keeps nominal/assumed rate provenance visible; it does not calibrate the
ESP8266 sample clock.
