# Main raw-register recovery — 23 December 2026

**Draft/HOLD. The RXRAWREG-023 one-shot did not run.**
The public [#32 predecessor](https://github.com/techrote/SDR8266/pull/32)
remains at `e769217f11c58ab477e203cc7a86693d7f245f11`.

The supplied Git bundle (SHA-256
`f77db5e9633c9752376c7aaf1c15c70800c5bf5c71379d37a66605c5562cf452`)
verifies against that exact prerequisite and imports **four exact commits**
into the isolated local ref `review/main-rawreg-exact-20261223`:

| Commit | Content |
| --- | --- |
| `8f242b732d76b8d80039c2f28059e32ccb747771` | Normalize live hosted-CI claims before capture admission |
| `fec2fa2d51bbef56843abf21c409d029886ba84a` | Refresh source freeze after the gate fix |
| `b723ac263493d830a7e7d6d047b50a315474bc61` | Record pre-capture closeout |
| `70817e0ff6671204ab05ef863516d70ff73cdc6a` | Immutable resume-path clarification |

That exact donor ref is **local-only**. The donor candidate-flash JSON includes
owner-machine executable paths, so its history is not pushed publicly.
This separate public review branch recovers only the portable
`python/sdr8266/rxrawreg023.py` normalization fix and the matching 71-line
regression addition in `tests/test_rxrawreg023.py`, plus this curated closeout.
No private receipt/log corpus is copied. Exact ancestry remains inspectable
locally without rewriting the four original commits.

## Actual outcome

The donor capture invocation stopped during provenance validation with
`saved hosted-CI receipt differs from the current exact-head workflow state`,
before creating the attempt lock or opening the receiver serial endpoint.
The historical `.2.3` candidate flash/readback was followed by restoration
to `.1.5`; final A/B/C identity/off checks were recorded at
2026-12-05 15:58:47Z. Those are historical donor reports, not current DevRig
observations or a completed capture. The scientific plan remains revision 3,
SHA-256 `3d29154290c8b91e36c9ed84698858333be2f2988c43afc17cf8403193ad27c0`.

Local offline validation on the exact imported donor and on this curated
source recovery: **35/35 RXRAWREG-023 tests PASS**. No ports were opened.
The carried six-job CI receipt qualifies `e769217f` only; it is not new CI
for the four commits or this review branch. No physical qualification follows
from publishing a draft. A new source freeze and exact-head CI/flash receipts
would be required before any separately authorized continuation.

## Related lanes

The [S3 patch review](MAIN-S3-REVIEW-20261223.md) is independent. Main recovered
its exact missing inputs and all four scoped offline suites now pass; it is
retained locally and is not imported as firmware here. The ESP8266 recovery's
broader 74-test raw-register suite also passes after restoring the pinned
294,720-byte candidate binary locally (hash verified by the tests). The first
broader run lacked that ignored binary; no checks were weakened. The binary
is not published, no new source freeze is claimed, and the one-shot remains
NOT-RUN.
USB audio already exists as [USBaudio-ESP32S3 #75](https://github.com/techrote/USBaudio-ESP32S3/pull/75):
**published draft, not merged**. This recovery does not re-upload its work.
