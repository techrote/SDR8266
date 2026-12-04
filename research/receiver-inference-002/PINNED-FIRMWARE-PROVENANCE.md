# RECEIVER-INFERENCE-002 pinned firmware provenance

**Status: local clean rebuild PASS; exact-head hosted rebuild pending.** This
is a software build qualification only. It did not access a board, open a
serial port, draw a seed, flash, capture or transmit.

## Fixed criterion

For each of the five firmware images used by the Board C v2 plan, build the
PlatformIO project from its exact historical Git commit in a newly extracted
temporary project. The `.pio` build directory must start absent. Require a
valid ESP8266 image checksum and byte-for-byte SHA-256 equality with the
tracked image. A commit containing both a source file and a binary is not, by
itself, accepted as build provenance.

The pinned inputs and full commit/tree IDs are in
[`pinned_firmware_provenance_candidates.json`](../../tools/pinned_firmware_provenance_candidates.json).
The machine receipt is
[`pinned-firmware-provenance.json`](../../evidence/build/pinned-firmware-provenance.json);
the reproducible builder is
[`qualify_pinned_firmware_provenance.py`](../../tools/qualify_pinned_firmware_provenance.py).
The older per-image build receipts predate source-commit fields. The new
qualification pins their historical receipt hashes and verifies their
settings before rebuilding.

## Local result

All five clean historical builds passed the image-checksum and exact-image
parity gates using PlatformIO Core 6.2.0, esptool 4.14.0, ESP8266 platform
4.2.1, Arduino framework 3.30102.0, and Xtensa toolchain 2.100300.220621.
The recorded run used Windows 11 / Python 3.13.16 and a reused PlatformIO
package cache; source archives and each project's build directory were fresh.
The hosted firmware job repeats the qualification in Ubuntu 24.04 / Python
3.12.10 with a temporary isolated package home and checks the source/image
identity against the committed receipt.

| Image | Historical source commit | Rebuilt SHA-256 |
| --- | --- | --- |
| rawburst 0.1.3 | `b4ee35a02623f8df353af1c91264a20be7aec798` | `9c34a60dd57009aaa8c948d1094d5523ec91188379c26b9f72530b59f8816fde` |
| TX 0.1.16 | `1f3d0385b001c4ca8f94d339dec1140329bf2390` | `5ec14e3c03b3745c8fff81f26b3efcbf390b3797caa23899c06c82df83c69b34` |
| TX 0.1.18 | `950ade37d992d943d8e8b8e66c29164a57739e96` | `b09cf8ea83371d79746ee87e174fbe67f44f33d3c161a09ebb7f877424f93a2c` |
| RX IQ_EST 0.1.10 | `eadfcbfe652a4939699e505fc0f00941d4509d1a` | `981086e380bd114d418414f664a13cd4823f0eb6e4da7291969aff467bfa7359` |
| rawburst 0.1.5 / 460800 baud | `c07e4baca1cb194b1f5dcec84aaed6b9f6b8a307` | `85c2ce0f63ef987f166d15f0ad54d064a0338f2d3078bea87aeb579a9af59cbf` |

New firmware receipts also bind the clean Git commit/tree, tracked specimen
inputs, the build command and exact input hashes. Both historical requirements
files are pinned and checked across candidate commits and the current checkout.
Receipt creation fails on a dirty worktree. Input hashes come from Git blobs,
so they remain stable across Windows checkout line-ending settings.

## Pre-seed gate

The Board C v2 freezer rehashes the entire registered review inventory before
calling the seed drawer. The inventory includes this qualification method,
candidate manifest, builder, receipt, firmware receipts, CI workflow, build
requirements and generic TX safety tests. Stale operational or image-provenance
hashes fail before any seed bytes are requested. Exact-head hosted checks are
still required before the planned physical run.

After hosted qualification, the next authorized operation is a fresh selected
ESP8266 identity/radio-off preflight, then a new reviewed-source receipt and
separate host CSPRNG seed receipt for the already-frozen 36-capture Board
C/right replication. Keep the fixed setup at **31 cm antenna-centre to
antenna-centre and 29 cm PCB edge gap**, with traces aligned and boards facing
down. Do not alter the geometry or interpret build parity as physical RF
evidence.
