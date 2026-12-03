# BANK32-0.1.2 source-off smoke — 2026-12-02

## Question and disposition

Does one finite 32×64 RAW32 bank complete at 100 ms row spacing with exact
acquisition integrity and receiver radio-off while Board B is positively
verified source-off?

**Physical runner: PASS. Independent smoke verification: PASS. Board C
application-image restoration: PASS. Final A/B/C radio-off: PASS. Source
association: NOT-RUN.** The receive-only target contains no custom transmit
command; the run sent Board B status queries only and no ARM or START.

## Frozen plan and preflight

The exact-head source implementation at `807e3d4d5b29b09ad24b2c29851dd34f6e418644`
passed all eight exact-head hosted push/PR checks. Fresh fingerprint-matched
status-only preflight passed at 2026-12-02 08:57:23 UTC:

- Board A / COM21: ESP8266EX, RAWBURST 0.1.3, 80 MHz / 115200, centered,
  radio-off.
- Board B / COM24: ESP8266EX, TX 0.1.18, stopped, centered, radio-off, gate
  off and shutdown checks passed.
- Board C / COM12: ESP8266EX, RAWBURST 0.1.5, 160 MHz / 460800, centered,
  radio-off.

COM28 was the unmatched CH340 and remained unopened. COM16/COM27 were excluded
S3 endpoints and remained unopened. The Pico/ESP8285 was unused.

The single-capture plan is
[`preregistration.json`](../evidence/physical/raw32-longcode-bank-smoke-20261202/run-20261202T0857Z/preregistration.json),
SHA-256 `4E9E805E406B58B9724FFFA58106CB3BFA565829E200581F3B9990693CD6C816`.
It pins the BANK32-0.1.2 image, the exact Board C restore image, identities,
implementation hashes, status-only source handling, a 32×64 bank and the
final all-board safe-off requirement.

## Acquisition result

The one 100 ms-spaced capture completed with:

- 32 rows × 64 words; 640 metadata bytes and 8,192 payload bytes.
- 2,048 changed words, zero outside/guard words, zero prefill mismatches and
  zero missed deadlines.
- Firmware-reported maximum wait-release lateness: 18 µs. Direct independent
  byte decoding of the 20-byte metadata rows gives 10–34 µs start lateness
  against the configured CPU-local schedule and 99,977–100,006 µs between
  starts.
- Firmware-reported acquisition duration: 3,101,394 µs.
- Payload CRC-32 `230D79A1`, SHA-256
  `59D6E47F3F3AABB1C0E021A2B669A279E232A374904A7DD749F87048A69724DE`.
- Metadata CRC-32 `0EFF229E`, SHA-256
  `CF37462034A54B3A995E95768382228E8780066BDC2D9A6D4CD2E9F66B77931A`.

The raw [payload](../evidence/physical/raw32-longcode-bank-smoke-20261202/run-20261202T0857Z/capture/bank.raw32),
[metadata](../evidence/physical/raw32-longcode-bank-smoke-20261202/run-20261202T0857Z/capture/bank.metadata.bin),
[capture sidecar](../evidence/physical/raw32-longcode-bank-smoke-20261202/run-20261202T0857Z/capture/bank.bank.json),
and [run receipt](../evidence/physical/raw32-longcode-bank-smoke-20261202/run-20261202T0857Z/run.json)
are retained without modification. CPU `micros()`/CCOUNT results describe the
firmware scheduler and do not establish an RF edge, RF sample rate, or a shared
clock between boards.

## Restoration and limits

The exact original Board C RAWBURST 0.1.5 application image was restored with
write verification and exact readback: 284,288 bytes, SHA-256
`85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF`. Fresh
final status confirmed A/B/C software-reported radio-off. See the
[installation checkpoint](../evidence/physical/raw32-longcode-bank-smoke-20261202/run-20261202T0857Z/installation.json)
and [restoration receipt](../evidence/physical/raw32-longcode-bank-smoke-20261202/run-20261202T0857Z/restoration.json).
This is application-image restoration, not a full-flash restore. The smoke
does not measure ambient RF, RF output, spectrum, calibrated sample rate or
source attribution.

The separate [independent smoke-verification receipt](../evidence/physical/raw32-longcode-bank-smoke-20261202/run-20261202T0857Z/independent-verification.json)
passes all nine checks. Its standard-library verifier recomputes saved payload
and metadata hashes/CRCs, marker counts, 20-byte row records and CPU-local
timing, then checks the exact C restore readback and final A/B/C radio-off
receipts. The receipt binds source SHA-256
`4C83740C0EAEF1891F3B0532107215A90CF4EFD872557CE6C8E2D461B494488D`.

The campaign score verifier separately replays raw-byte integrity,
metadata/schedule and fixed rows 0–30 q/correlation, and compares its scores
with production metrics. It does not independently revalidate source-event
acknowledgments or restoration; those remain required production-analysis
gates for an overall campaign PASS. The 79 focused bank/pilot/verifier tests,
compileall and diff checks pass locally.

## Next executable action

Commit/push the independent verifiers, tests, workflow coverage and smoke
evidence; require exact-head hosted CI. Then obtain a fresh fingerprint-matched
A/B/C preflight, freeze the 24-bank matched-source plan, and run it once with
the existing threshold and first-failure rules.
