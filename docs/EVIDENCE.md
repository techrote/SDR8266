# Evidence and qualification contract

## Claim classes

- EXTERNAL: reported by upstream; cite pinned source and assumptions.
- DERIVED/SIMULATED: calculation or synthetic channel model; record inputs, units, seed and independent checks.
- NATIVE-EXECUTED: host implementation/tests; not target measurements.
- TARGET-BUILD: pinned firmware compiled/linked; not execution.
- PHYSICAL: executed identified board with exact firmware and controlled stimulus/fixture; raw data and limits required.

Per gate: PASS / FAIL / INCONCLUSIVE / BLOCKED / NOT-RUN. Do not promote a narrower evidence class to a broader physical claim.

BYTEBANG-TV-001 uses the following more specific names. JSON uses underscores
where convenient; these are aliases for the same classes, not extra evidence.

| BYTEBANG class | Existing contract mapping | Required meaning |
|---|---|---|
| MODELLED | DERIVED/SIMULATED | Declared mathematical/software model with independent checks |
| NATIVE PASS | NATIVE-EXECUTED | Implementation executed on the host; not MCU performance |
| COMPILED | TARGET-BUILD | Exact target source compiled/linked, with image hash |
| DEVICE PASS | PHYSICAL, device scope | Identified firmware/device executed the declared procedure |
| DIGITAL OUTPUT QUALIFIED | PHYSICAL, digital scope | Independent physical waveform observation |
| ANALOGUE QUALIFIED | PHYSICAL, electrical scope | Reconstructed analogue levels/loading/timing independently measured |
| RF QUALIFIED | PHYSICAL, declared RF scope | Authorized signal measured with suitable independent instrumentation |
| RECEIVER QUALIFIED | PHYSICAL, reception scope | Identified real equipment decoded within the declared setup |

`DEVICE_TELEMETRY` is a receipt category, not automatic DIGITAL OUTPUT QUALIFIED.
An unknown physical underrun count is null, not zero. `ACQUIRED` in a colour
model means coefficients were recovered, not that colour quality passed.

## Minimum receipt
Mission and specimen ID; UTC time; source commit/tree and dirty-state; toolchain/SDK and dependency pins; build flags/board settings; image size and SHA-256; host OS/tool version; safe board alias and verified chip/flash/bridge (no public unnecessary unique identifiers); authorized fixture and conditions; sample format/rate, scaling, timestamps, requested vs observed duration; sent/received sample or byte counts; lost/corrupt frames and denominators; calibration limitations; raw artifact path/digest; test commands, expected vs observed outcomes and uncertainties. Record every failed attempt that bears on claims, not only best runs.

## Specific tests
For serial: deterministic bytes and checksum, throughput, drops, reconnect and framing corruption. For I/Q: synthetic known tone and sign/order test, sample cadence and gap evidence, PSD/noise/DC/image estimates, distinguish calibrated from relative values. For DSP: independent analytic/oracle fixtures, frequency/phase conventions, error/quality/latency metrics and negative cases. For audio: WAV rate/format, waveform alignment, fidelity, duration, gaps and conservative playback levels. For links: independent frame identity and conditional-vs-whole-stream error semantics. For physical custom RF, require the independent TX gate in #5 and actual measured fixture evidence; if unavailable, no physical custom emission and BLOCKED status.

## Candidate catalogue

The bootstrap row is superseded by executable BYTEBANG candidates. Exact source,
run and artifact links are maintained in [Draft PR #11](https://github.com/techrote/SDR8266/pull/11),
with source/image identities inside every downloadable receipt. The original
native-radio campaign remains separately recorded in [Draft PR #9](https://github.com/techrote/SDR8266/pull/9).

| Specimen | Mission | Source / artifact | Native | Target build | Physical | Notes |
|---|---|---|---|---|---|---|
| Portable BYTEBANG/PAL/TAL/Visions | #10 | `specimens/bytebang-tv-001/common/`, `python/bytebang/` | PASS | Shared by candidates below | NOT RUN | Independent producer/decoder; 90-case integration campaign |
| ESP8266 I2S/SLC internal | #10 | `specimens/bytebang-tv-001/esp8266/` | Core/parser PASS | CI gate | NOT RUN | GPIO routes remain disabled; no bridge contention introduced |
| S3 I2S / SPI / radio-disabled | #10 | `specimens/bytebang-tv-001/esp32s3/` | Core/parser PASS | CI gates | NOT RUN | I2S continuity unobserved; SPI gaps; radio start unavailable |
| Colour/audio/radio experiments | #10 | `research/bytebang/`, `python/bytebang/` | PASS execution | Not a target signal claim | NOT RUN | Failed burst and conditional-delivery outcomes retained |

The required 90-case television campaign comprises 18 host profile/resolution
cases, 36 actual C++ exports decoded independently and 36 animation frames.
Audio/chroma/radio model counts and unit-test totals are separate denominators.
The independent reviews identify their exact scope and any provisional dirty
development artifact; final clean-source CI must supply delivery identity.

See [adverse-development.json](../evidence/bytebang/adverse-development.json) for
significant failed attempts, corrected defects and retained model limits.
Package creation rejects dirty source. Extracted packages carry declared source
provenance and do not claim unverified extracted-file integrity.

Do not store private board backups, credentials, third-party intercepted content, or machine-specific secrets in public Git. Use hashes/metadata and authorized private storage. Keep large public synthetic/authorized research data in versioned artifacts with manifests.
