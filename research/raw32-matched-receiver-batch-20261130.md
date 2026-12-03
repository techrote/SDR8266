# RAW32 matched receiver batch — 2026-11-30

## Question and frozen protocol

The batch checked whether the fixed upper-12-bit `0x5AA` prefill sentinel
survived controlled rawburst acquisition on two ESP8266 receivers running the
same `0.1.7` image and profile. The preregistration is
[`preregistration.json`](../evidence/physical/esp8266-raw32-matched-receivers-20261130/preregistration.json)
(SHA-256 `1FA1E16D4D4E455B1C4D177708871D87D41A5BD867E4777F6520F15596F803CC`).
It was committed before installation or RF stimulus.

Fresh status probes and USB bridge fingerprints bound Board A to COM21, Board
B to COM24, and Board C to COM12. A was rawburst 0.1.3 / 80 MHz / 115200 baud;
B was TX 0.1.18 / 80 MHz; C was rawburst 0.1.5 / 160 MHz / 460800 baud. All
reported radio off. A and C were then installed with the same `0.1.7` RAW32
image at 80 MHz / 115200 baud. The six fixed captures followed the balanced
receiver order `A,C,C,A,A,C`, with 2,048 words per capture and one explicit
30 ms fixed-profile source window from B per capture. COM28 appeared as an
additional CH340 interface but was not opened or assigned. The optional Pico
was not accessed.

The schedule did not include a source-off sham. Therefore the captures can test
the sentinel's survival and describe receiver consistency, but cannot estimate
source-on versus source-off association. The plan kept acquisition integrity,
source association and calibrated interpretation as separate gates.

## Results

All six acquisitions passed the registered transport and memory checks:
2,048 words received, 2,048 changed words, zero samples outside the window,
zero guard corruption, no reported overrun, radio-off after acquisition, and
verified source stop. The run-order and capture sidecars are in
[`run-001`](../evidence/physical/esp8266-raw32-matched-receivers-20261130/run-001/).
The independent standard-library verifier
[`independent-verification.json`](../evidence/physical/esp8266-raw32-matched-receivers-20261130/run-001/independent-verification.json)
recomputed the six payload hashes, CRCs, counts and upper-bit summaries without
using the primary analyzer.

In every capture, the 12 upper bits matched the sentinel `0x5AA` in 0/2,048
words; all 2,048 upper-bit values were `0x003`. This establishes that the
prefill sentinel was not preserved in these acquisitions. It does not establish
what the upper bits represent, why they became `0x003`, or whether that value
was caused by the source. Each receiver had three captures and the same
descriptive summary. The machine analysis is
[`analysis.json`](../evidence/physical/esp8266-raw32-matched-receivers-20261130/run-001/analysis.json).

Disposition: **PASS** for finite acquisition integrity and descriptive analysis;
**NOT-QUALIFIED** for controlled source attribution because no source-off sham
was acquired; **NOT-RUN** for absolute sample-rate, RF-frequency or amplitude
calibration. The nominal sample rate remains an assumption. Firmware status and
relative peer reception do not measure RF output.

## Installation, restoration and recovery

The identity-gated install receipt
[`installation.json`](../evidence/physical/esp8266-raw32-matched-receivers-20261130/installation.json)
records ordered A/C writes, image readbacks and radio-off checkpoints. The
original frozen restore runner returned **FAIL** for A and **PASS** for C in
[`restoration.json`](../evidence/physical/esp8266-raw32-matched-receivers-20261130/restoration.json).
The A image write verification and exact temporary readback completed before
the gate rejected the status profile: rawburst 0.1.3 does not report a
`serial_baud` field, but the frozen runner required one. The preflight and final
status receipts show the same legacy field omission. That failure is retained
unchanged; it is not relabeled as a pass.

To close the session, the separate recovery tool
[`recover_raw32_legacy_baud.py`](../tools/recover_raw32_legacy_baud.py) restored
Board A again without changing the frozen plan or scripts. Its receipt records
the exact 284,304-byte image readback SHA-256
`9C34A60DD57009AAA8C948D1094D5523EC91188379C26B9F72530B59F8816FDE` and a
successful 115200-baud host INFO probe. The probe rate is explicitly labeled
host-side evidence because 0.1.3 omits a firmware baud field. Board C's
284,288-byte restoration hash is retained from the original PASS step. The
independent recovery verifier passed exact artifact, readback, identity,
profile and final radio-off checks:

- [Recovery receipt](../evidence/physical/esp8266-raw32-matched-receivers-20261130/recovery-20261130T200659Z.json)
- [Independent recovery verification](../evidence/physical/esp8266-raw32-matched-receivers-20261130/recovery-verification-v4.json)

The earlier `recovery-verification*.json` files in the batch directory are
retained from verification-tool hardening; `recovery-verification-v4.json` is
the authoritative report. It also checks the six-entry run order against the
frozen device identities and the full A/B/C restored profiles.

Final status confirms Board A rawburst 0.1.3 / 80 MHz / radio off, Board C
rawburst 0.1.5 / 160 MHz / radio off, and Board B TX 0.1.18 / radio off with
the stop and gate readbacks passing. No further source event occurred during
recovery.

## Next experiment

The 0.1.7 result makes a repeated fixed-sentinel sweep low value. The next
candidate is a separate rawburst profile with only two allowlisted upper-word
prefills (`0x5AA` and `0xA55`), a trailer echo, and a balanced pattern ×
source-state schedule including source-off controls. It should ask whether the
upper word follows the selected prefill, changes with acquisition, or differs
between source-on and source-off captures. Each question remains descriptive
until its own preregistered gates pass. No source-on attribution is inferred
from today's data.
