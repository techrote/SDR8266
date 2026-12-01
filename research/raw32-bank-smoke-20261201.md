# RAW32 bank source-off smoke — executions and parser correction

**Physical disposition:** the first source-off run is **FAIL** at the host
`BANKEND` timing-consistency check; a separate corrected run is **PASS** for
finite bank acquisition and restoration. Both captured payload/metadata and
receipts are retained. Board C exact application-image restoration and final
A/B/C radio-off are **PASS** for both attempts. Neither run establishes sample
semantics, source association, calibrated sample rate, RF timing or RF output.

## Frozen plan and device identities

The one-shot Board C plan is
[`preregistration.json`](../evidence/physical/raw32-bank-smoke-20261201/run-20261201T1607Z/preregistration.json),
SHA-256 `38BA1DA20B75918A6BE97E0B3EF72275C9C429F406C0C6DEDDC08D44AD1E61CC`.
It binds a single 32×64 RAW32 bank, forbids source commands, pins the exact
BANK32 image and C restore image, and requires restoration plus all-board
safe-off after any target flash attempt.

Preflight at 15:59:21 UTC positively fingerprinted A/COM21 as RAWBURST 0.1.3,
B/COM24 as stopped TX 0.1.18, and C/COM12 as RAWBURST 0.1.5; all were centered
and radio-off. The [collection](../evidence/physical/raw32-bank-preflight-20261201T1559Z/collection.json)
records the three profiles. COM28 was unmatched and unopened. The runner then
revalidated the current identities and all three profiles immediately before
flashing. Board B received STATUS and ESTOP only; no `TX START` command was
sent, and no controlled source event occurred. Ambient RF was not measured.

## Attempt and independent gates

The run began at 16:14:37 UTC and completed at 16:16 UTC. Machine receipts are
the [run](../evidence/physical/raw32-bank-smoke-20261201/run-20261201T1607Z/run.json),
[installation checkpoint](../evidence/physical/raw32-bank-smoke-20261201/run-20261201T1607Z/installation.json),
[restoration](../evidence/physical/raw32-bank-smoke-20261201/run-20261201T1607Z/restoration.json),
and [capture sidecar](../evidence/physical/raw32-bank-smoke-20261201/run-20261201T1607Z/capture/bank.bank.json).

- Board C's prior 284,288-byte app readback matched the frozen 0.1.5 restore
  image SHA-256 `85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF`.
- The exact 291,184-byte BANK32 image was installed with esptool verify and
  exact image-length readback. BANK32 INFO passed at 80 MHz / 115200 with
  `heap_free=31864` bytes, no TX path, centered offset and radio off. The
  capture's recovery INFO reported 30,896 bytes free after the bank operation.
- INIT, 2,048-word `5AA` prefill/readback, one-shot prepare/GO and all 32 rows
  completed. The 512-byte metadata and 8,192-byte payload were saved. Their
  host CRC-32 values match the BANKDATA line: metadata `58FCC4B5`, payload
  `8F5D3612`; SHA-256 values are `479F9F3DBE7CFE51507B329CC9D4C33FB8987D103EC367B2921E4FDDF239FDFB`
  and `9D3BEB827385E7DF5D29B7B1E29AB77B1A98C3AE5D5D0C7134B62E86ADF8D56D`.
- All metadata rows passed increasing timestamps, exact success status/count,
  64 changed words and the fixed 1,000 µs metadata-start bound. All payload row
  markers passed. Recomputing the retained metadata gives maximum
  `start_us - expected_start_us = 34 µs` (minimum 10 µs). Observed inter-row
  start intervals are 2,179–2,207 µs, median 2,199 µs, against a 2,200 µs
  schedule. These are one-run local CPU-schedule observations only, not a
  calibrated sample clock or RF timing measurement.
- Host disposition is **FAIL** with exact error
  `BANKEND max_lateness_us differs from the host row-metadata calculation`.
  The BANKEND line was consumed, but the old parser assigned it to the receipt
  only after the equality check, so the wire line and firmware's numeric value
  were not persisted. That value is **UNRECOVERABLE** from the current
  artifacts; do not infer or substitute it.
- The host's error path verified BANK32 `OFF`/`INFO` radio-off. Board C was
  restored to the exact 0.1.5 app image: 284,288-byte readback SHA matched the
  frozen hash. Fresh final safe-off receipts for A, B and C all passed. This is
  app-image restoration, not a full-flash restore.

## Mechanism and correction

The equality requirement compared two different firmware checkpoints.
`raw32BankCaptureRow()` measures its `lateUs` immediately after the scheduled
wait loop, before guard writes and capture-register setup. It later stores
`start_us` from another `micros()` read just before the capture pulse. Therefore
host metadata-start lateness can be a few microseconds larger than the
firmware's wait-release maximum. The strict equality check was invalid; it was
not evidence that the device missed a row deadline.

The versioned host correction records the exact BANKEND wire line and parsed
rows before validation, preserves the metadata-start maximum, and treats the
two values as separate measurements. Both must remain within 1,000 µs; because
the metadata timestamp is later, the firmware wait-release maximum must not
exceed the metadata-start maximum. Focused fake-serial tests accept a lower
firmware value and reject both an impossible reversed ordering and a value
above the fixed bound. The smoke runner's console summary also now derives its
radio-off field from the final all-board/restoration receipt; the old summary
printed `null` even though the machine restoration receipt passed. No threshold
was changed after a signal outcome; this corrects a mismatch between the field
definitions and makes the safe-state summary truthful.

The first plan and its failed outcome remain immutable. The successor execution
must use a new preflight, a new plan binding the corrected host source, and a
new output directory. It is one source-off capture, not a retry or replacement
row within the failed plan. Wait for all hosted checks on that exact successor
head before flashing. Keep the original capture and receipts unchanged.

## Corrected one-shot execution — PASS / restored — 2026-12-01

The separate successor plan
[`run-20261201T1633Z-corrected/preregistration.json`](../evidence/physical/raw32-bank-smoke-20261201/run-20261201T1633Z-corrected/preregistration.json),
SHA-256 `5841DB08449286624E457CDE8BB02C07850570BB2C616E9B7F3D8502D8E9642B`,
passed offline validation, was committed at `56df5b1`, and all 12 push/PR
hosted jobs passed before execution. Its matching 16:33:57 UTC fingerprinted
[A/B/C preflight](../evidence/physical/raw32-bank-preflight-20261201T1633Z/collection.json)
passed identity/profile and source-off/radio-off gates. COM28 was enumerated
but remained unmatched and unopened.

The run completed at 16:47 UTC with **PASS** and restoration **PASS**. The
291,184-byte BANK32-0.1.0 image
(`CC86BCD46125A728815609A67319E5249D3D9B188DAD4028AF3591EDBFDF1D23`)
matched exact flash readback. Board C began at the frozen 0.1.5 image, restored
that exact 284,288-byte app image
(`85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF`), and
passed profile verification.
All A/B/C final safe-off checks passed. No `TX START` command or controlled
source event occurred; ambient RF was not measured.

The receiver saved and delivered 32 rows × 64 RAW32 words: 512 metadata bytes
and 8,192 payload bytes. Independent standard-library recomputation matches
the sidecar SHA-256, CRC-32, row counts/status/markers and schedule values:

- Metadata SHA-256 `9A6A33331B119A1683FA78ABBA74D7B5B5789EF065ECE126FDCA4F5AF6F4DD6B`,
  CRC-32 `61616B81`.
- Payload SHA-256 `5F82C2C110A3621F530146D4EE34689AC5534A4CC959DDDAA6162034DDBE0607`,
  CRC-32 `108F3F9E`.
- Every row reported the exact success status and 64 changed words; no payload
  word equalled its corresponding `5AA` prefill marker. BANKEND reported 2,048
  changed words, zero guard/outside/missed-deadline/prefill mismatches,
  `lease_ok=1`, and receiver off before transfer.
- Firmware wait-release max lateness was 17 µs; later metadata-start max was
  33 µs. Metadata rows ranged from 10–33 µs late. Inter-row starts ranged
  2,178–2,206 µs, median 2,200 µs. Local acquisition duration was 69,592 µs.
  These are CPU-local `micros()`/schedule observations, not RF edges, a shared
  receiver/source clock or calibrated sample rate.
- Free heap was 31,864 bytes before INIT and 30,896 bytes in the receiver-off
  completion INFO. This is a one-run runtime observation, not a memory margin
  qualification across operating conditions.

The standalone independent [verifier](../tools/verify_raw32_bank_smoke.py)
replays the immutable plan, receipts, metadata and payload without importing
the capture parser or runner. It passes 33 checks in the separate
[verification receipt](../evidence/physical/raw32-bank-smoke-20261201/run-20261201T1633Z-corrected/independent-verification.json),
SHA-256 `79D527058B9A4831A583F863405569E27BEE85D1E248E1C7F8673864BCD56E06`.
Its four synthetic fault tests cover payload corruption, invalid checkpoint
ordering, restore/off failure, and the passing path in
[`test_raw32_bank_smoke_verifier.py`](../tests/test_raw32_bank_smoke_verifier.py).
The full repository suite passes **1,013 tests in 80.682 seconds**; compileall
and `git diff --check` pass.

The corrected physical acquisition/integrity/restoration gate is **PASS**.
Source association, sample semantics, source timing, calibrated sample rate,
absolute frequency/power, RF spectrum and compliance remain **NOT-RUN**. The
separate 64-word time-resolved pulse-envelope screen remains the next
scientific direction; its bounded TX timing trace producer and dual-serial
coordinator are not implemented yet.
