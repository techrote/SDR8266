# RAWBURST 0.1.9 target transport canary

This isolated specimen checks that the compiled ESP8266 RAW32 serializer emits
five known 32-bit words, in little-endian byte order, with count and CRC
framing. All words share low 20 bits `0x54321`; their upper 12-bit values are
`0x000`, `0x003`, `0x5AA`, `0xA55`, and `0xFFF`. Firmware reasserts and verifies
radio-off before synthesizing the vector, then confirms radio-off after the
stream. The copied `sendRaw32()` body is checked byte-for-byte against the
historical `specimens/rawburst019/src/main.cpp` function.

**Qualification boundary:** a pass qualifies target-side serialization,
little-endian transport, count/CRC framing, and the observed radio-off state.
It does not qualify the meaning of physical sample fields. The canary does not
initialize a receiver, capture samples, issue a TX command, or apply RF
stimulus. Historical physical captures that retained upper word `0x003` do not
change this boundary.

## Build and bind

Keep the code inputs committed and clean before building. The receipt records
the source commit, source/config/tool/test hashes, pinned PlatformIO packages
and compiler hashes, firmware image and ELF hashes, ESP image validation, and
the linked memory-map gate.

```powershell
..\.venv\Scripts\python.exe tools\build_rawburst019canary_receipt.py --force
```

Require `result: PASS`, `source_worktree_clean: true`, and
`linked_map_result: PASS` in
`specimens/rawburst019canary/qualification-build-receipt.json`. The successful
image is copied to
`dist/rawburst019canary/sdr8266-rx-rawburst-0.1.9-canary.1.bin` with a
`.sha256` sidecar, so it remains available after PlatformIO's local build
directory is removed. Commit that image, checksum, receipt, and
`qualification-map.json`, then run the repository's exact-head hosted
qualification. The physical runner requires
the build-source commit to be an ancestor of the preflight commit and checks
that every receipt-pinned input, the build receipt, map receipt, durable image,
and checksum are committed unchanged at the current preflight HEAD.

## One-shot Board A run

First collect and commit a new status-only A/B/C preflight. The collection and
all three child receipts must pass, bind distinct USB identity fingerprints,
and report radio-off. The runner rejects a collection or child status receipt
older than 30 minutes, uncommitted or changed bytes, an unexpected board
profile, reused preflight collection, or a changed USB-to-port mapping. Keep
Boards B and C on their preflight firmware; only Board A is flashed.

Pass a new output directory under `specimens/rawburst019canary/runs` and the
explicit confirmation token:

```powershell
..\.venv\Scripts\python.exe tools\run_rawburst019canary.py `
  --preflight-collection evidence\physical\<fresh-batch>\collection.json `
  --output-dir specimens\rawburst019canary\runs\<unique-run-name> `
  --operator-confirmation RUN-RAWBURST019-TARGET-CANARY
```

The runner rechecks all A/B/C identities and radio-off profiles, installs the
receipt-bound image on Board A with full image write/readback verification,
drains startup output and waits up to three seconds for the boot-triggered
`READY` banner. If no banner appears, it waits through that bounded window
before relying on the single `INFO?` identity/status query. Only after the
centered, radio-off RAW32 profile is confirmed does it send one explicit
`CANARY` command. A timeout follows the normal restoration path; target commands
are not retried. The runner retains the exact host TX bytes, target RX bytes,
payload, JSONL transcript, count, CRC, and hashes, then restores A to the pinned
RAWBURST 0.1.3 image. Startup bytes are preserved so a lost first command stays
diagnosable.
It verifies the restored image readback and profile, and performs final
radio-off checks on A/B/C. There is no capture, TX-start, TX-arm, or RF-stimulus
command in this path. The run directory contains `run-state.json` throughout
the attempt so an interrupted restore remains visible.

If the run reports `restore_required: true`, resume only the exact restore
from the saved run directory; this does not repeat the canary or target
install:

```powershell
..\.venv\Scripts\python.exe tools\run_rawburst019canary.py `
  --restore-only specimens\rawburst019canary\runs\<unique-run-name>
```

The specimen's direct host tool is available for parser/transport development
with an explicitly supplied port, but the physical qualification sequence is
the identity-bound one-shot runner above.
