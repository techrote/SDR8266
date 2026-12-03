# Matched Board A/C RAW32 0.1.9 diagnostic — completed 2026-12-01

## Frozen design and execution

The frozen [preregistration](../evidence/physical/rawburst-0.1.9-acqdiag-v2-20261201/run-20261201T061813Z-A0F0EC92CB/preregistration.json)
is preserved as **NOT-RUN**, SHA-256
`DC6E05794B18708EDEA7EBD7271C190C46FAA756A0417BE7F5B89DE1E0F7B12C`. The
status-only [preflight](../evidence/physical/rawburst-0.1.9-acqdiag-v2-20261201/preflight-20261201T0618Z/collection.json)
matched Boards A/B/C to their saved USB fingerprints and reported all three
radios off. COM28 was unassigned and unopened. The run used A and C as matched
RAW32 receivers at 0.1.9 / 80 MHz / 115200 and B as the fixed source at TX
0.1.18. Its eight rows were A-P1, C-P1, C-P2, A-P2, with one source-off and
one bounded-active observation per pair and no more than four commanded 30 ms
channel-1 pulses. The separate 100 ms SDK timer callback is only a software
fallback, not a hardware duration guarantee or RF measurement.

Installation passed full target-image readback on A/C. The target image SHA-256
was `286BE1F0B2B2C865514E197F9D57E08699F5DAEA68B14DEE5FB4E1A645D1F39C`.
The [installation receipt](../evidence/physical/rawburst-0.1.9-acqdiag-v2-20261201/run-20261201T061813Z-A0F0EC92CB/installation.json)
is SHA-256
`937BD8E6556FE22540642F8A3ADE47BE99AD4A039FCE72ED6D16BF2EB87AF8BB`.

The [run order](../evidence/physical/rawburst-0.1.9-acqdiag-v2-20261201/run-20261201T061813Z-A0F0EC92CB/run/run-order.json)
completed 8/8 without retries; its SHA-256 is
`95D890F10D1BA5BB39F59CED6166291D26497B167D2C52A4061456CF199DB5FA`. All
eight 8,192-byte RAW32 payloads and sidecars are retained beside it. Capture
count, payload SHA/CRC, PREPARE fill/readback, one-shot READY/GO/END token,
guard/outside/unwritten/overrun, receiver radio-off, source state, GO admission,
normal source stop, and protocol rejection probes all passed. Exactly four
bounded active events were acknowledged; this is firmware/control evidence,
not independent RF-output measurement.

## Scientific result

The fixed per-pair gate required source-off mean-removed RMS above 0.001 and
active/off RMS ratio at least 3, evaluated separately for each pair and
receiver. Primary [analysis](../evidence/physical/rawburst-0.1.9-acqdiag-v2-20261201/run-20261201T061813Z-A0F0EC92CB/run/analysis.json)
is internally valid (**analysis execution PASS**) and has overall scientific
disposition **FAIL**:

| Pair | Active/off RMS ratio | Result |
|---|---:|---|
| A-P1 | 3.67523 | PASS |
| C-P1 | 21.15882 | PASS |
| C-P2 | 0.00000 | FAIL |
| A-P2 | 104.89826 | PASS |

Board A passes both pairs; Board C fails because C-P2 active mean-removed RMS
was exactly zero while its source-off control was `0.00478317`. The acquisition
and source-state gates remain separate **PASS** results. No pooling or threshold
change was made after seeing the captures. A zero code-domain RMS does not
establish RF absence and does not identify its cause.

## Independent replay and verifier correction

The corrected [independent-verification receipt](../evidence/physical/rawburst-0.1.9-acqdiag-v2-20261201/run-20261201T061813Z-A0F0EC92CB/run/independent-verification.json)
is **PASS**, SHA-256
`96EEED9B4F428137F2D64A2CFC9D9FC5D32728942821681694C8D5ADA4BE9168`. It
independently checked every raw payload/sidecar binding, signed lower-20 A/B
replay, CRC, fixed analysis and restoration chain. Maximum primary-vs-independent
capture RMS difference is `0.0`; the independently reproduced scientific
disposition remains **FAIL**. It is not an independent RF detector or
calibration.

The frozen plan pins verifier source SHA-256
`7B41BF1CF31299913172279EF5AB24B1478E8EC07F92BA7B3A79ECF90FEC87DD`; the
post-run corrected verifier source used for the passing receipt is
`4EBA91343560CE0E4FB057DDBB814ED2FF5857405774002601123ECD33747308`. The
plan and original captures were not rewritten. The verifier-only correction
distinguishes global schedule rows 1–8 from RAW32's boot-local protocol token
sequence. The serial helper opens the receiver for every capture and notes
that opening the CH340 can reset an ESP8266; all eight captured protocol
sequences are 1, with distinct nonces. The verifier now takes the protocol
sequence from the receipt and checks READY, END, trailer and an independent
prefill CRC against it. It also rejects nonce reuse.

The first verifier runs exposed these exact schema mismatches; none changed
hardware or raw evidence:

1. `Board A receiver profile board_alias differs: observed=None, expected='A'`
   — the frozen receiver profile map is keyed by A/C and omits this optional
   field. The verifier now checks it if present.
2. `run final status Board B host baud differs: observed=None, expected=115200`
   — the TX status receipt schema omits host baud; the preflight/profile and
   pinned status helper bind its 115200 setting. This omission is recorded in
   the verifier notes.
3. `capture 2 sidecar sequence differs: observed=1, expected=2` — a global row
   label was incorrectly compared to the device token sequence. They are now
   checked separately.
4. `capture 2 source-off row contains active-source control` — the sidecar's
   dictionary contains receiver preparation/source-off query metadata, not a
   TX start. The verifier now rejects only active-source control fields for an
   off row.

Regression coverage accepts a global row 2 with protocol sequence 1 and rejects
nested sequence/CRC mismatch and repeated nonces.

## Restoration and current state

The [restoration receipt](../evidence/physical/rawburst-0.1.9-acqdiag-v2-20261201/run-20261201T061813Z-A0F0EC92CB/restoration.json)
passes exact A 0.1.3 and C 0.1.5 application-image readback and final A/B/C
radio-off checks. Its SHA-256 is
`E3CABF3161B82C934C938A02951AA62A23C094E607A0530F5B0FAECAECD5CC3E`.
Restored profiles are A/0.1.3 / 80 MHz / 115200, B/TX 0.1.18 stopped, and
C/0.1.5 / 160 MHz / 460800. The source-off and receiver-off state was verified
after the physical session. Restoration was application-image readback, not a
full-flash restore. No S3 or Pico/ESP8285 device was accessed.

## Strict four-window persistence follow-up

The separate [persistence receipt](../evidence/physical/rawburst-0.1.9-acqdiag-v2-20261201/run-20261201T061813Z-A0F0EC92CB/run/persistence-analysis.json)
is **PASS** for analysis completion, SHA-256
`28F65B5B8A26706D78F8BAC1B5FBBF520443B898C387D871B3237C52D167E8C8`. It
binds the unchanged preregistration, run-order, primary analysis and every
payload/sidecar hash, then strictly replays the eight RAW32 records. Each record
is divided into four fixed contiguous 512-sample segments. The analyzer reports
per-segment mean-removed complex RMS, distinct signed A/B codes and component
transitions; it uses no new threshold and does not pool pairs or receivers.

C-P2 active capture 5 is constant in lower-20 code throughout all four
segments: RMS `[0, 0, 0, 0]`, one distinct signed code in each component and
zero component transitions. Its paired source-off capture 6 varies in all four
windows, with RMS `[0.00539096, 0.00467952, 0.00436928, 0.00455671]`. The other
active records show within-record variation; A-P1 and A-P2 each also have one
constant segment, which illustrates why the analyzer reports segments
descriptively rather than applying a new pass/fail gate. The frozen primary
scientific disposition remains **FAIL**. These lower-20 codes alone do not
establish RF absence, clipping, a receiver defect, or calibrated sample/RF
behavior.

The physical and analysis dispositions are final for this frozen batch. A
focused Board C repeat with the same matched settings and a counterbalanced
source-off/active schedule is now the next physical candidate; the specific
schedule and unchanged pair gate require a fresh plan and hosted qualification.
No new RF activity has started. See the [active continuation](continuation-handover-20261130.md)
for the next executable action.
