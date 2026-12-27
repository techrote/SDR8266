# GDMA destination-prefill crossover

This radio-off specimen follows the paired 1,052-byte TX-extension dose sweep. It changes the entire shared PSRAM destination prefill between `0xA5` and `0x5A` while holding the RX geometry, source fixture, TX extension, burst and synchronization path fixed. It asks whether bytes after the visible source-tail marker follow the new prefill or remain zero.

## Fixed geometry and condition matrix

- RX logical transfer: 1,052 bytes, descriptors `33/1019`.
- Shared PSRAM destination: second descriptor at offset 64 in a 1,152-byte allocation.
- Configured GDMA burst: 32 bytes; source and destination phases: zero.
- TX extensions: 0, 4, 5 and 31 bytes; descriptor lengths: 1,052, 1,056, 1,057 and 1,083 bytes.
- Full-allocation prefill: `0xA5` and `0x5A`.
- Three counterbalanced repetitions per condition on each enrolled board.
- The complete allocation, both raw RX segments and the gap are retained per trial.

This is finite memory-to-memory GDMA evidence. It does not initialize Wi-Fi/PHY, perform RF reception or transmit. The target transfer disposition remains independent from the host's marker measurements.

## Build and software checks

Build with the pinned ESP-IDF 5.5.5 environment:

```powershell
.\specimens\s3-psram-probe\gdma-eof-geometry-1052-tail-prefill-crossover\build.ps1
```

The app-only image is [s3-gdma-eof-geometry-1052-tail-prefill-crossover-0.1.0.bin](../artifacts/s3-gdma-eof-geometry-1052-tail-prefill-crossover-0.1.0.bin); its build receipt binds the IDF patch, source hashes, matrix and image hash.

Focused tests (the local global pytest plugin set requires plugin autoload disabled):

```powershell
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'
pytest -q tests/test_s3_gdma_tail_prefill_crossover.py tests/test_s3_gdma_tail_prefill_comparison.py
pytest -q tests/test_s3_gdma_tail_dose_sweep.py tests/test_s3_copybench_flash_cli.py
pytest -q tests/test_s3_gdma_tail_continuation.py
```

## Paired physical run

The runner first preflights both enrolled board identities against the radio-off IQTEL2 baseline. It then writes only the candidate application at `0x10000`, captures each board, restores the baseline application, and verifies a final radio-off preflight. It stops before candidate writes if either identity or baseline check fails.

```powershell
.\specimens\s3-psram-probe\gdma-eof-geometry-1052-tail-prefill-crossover\run_physical_campaign.ps1 -AttemptName physical-attempt01 -Repetitions 3
```

The host capture and comparison can be run independently:

```powershell
python .\specimens\s3-psram-probe\gdma-eof-geometry-1052-tail-prefill-crossover\capture_prefill_crossover.py --board-id S3-A --identity-map C:\Users\_\.codex\hardware-private\SDR8266-S3-pair\luna-ready-20261130\identities.json --flash-receipt .\evidence\physical\auxiliary\s3-gdma-eof-geometry-1052-tail-prefill-crossover-20261205\physical-attempt01\S3-A\candidate-flash-S3-A.json --output .\evidence\physical\auxiliary\s3-gdma-eof-geometry-1052-tail-prefill-crossover-20261205\physical-attempt01\S3-A\capture-S3-A.json --repetitions 3
python .\specimens\s3-psram-probe\gdma-eof-geometry-1052-tail-prefill-crossover\compare_prefill_crossover.py .\evidence\physical\auxiliary\s3-gdma-eof-geometry-1052-tail-prefill-crossover-20261205\physical-attempt01
```

The comparator verifies the complete eight-by-three condition matrix, target dispositions, raw full-allocation captures, paired S3 results, candidate identity, baseline restoration and final preflight. It refuses to overwrite an existing derived report.

## Physical result — 2026-12-05

S3-A/COM16 and S3-B/COM27 each completed 24 trials: eight extension/prefill conditions repeated three times. All 48 target transfer dispositions remained `FAIL`. For every extension `e`, all six trials across the two boards showed exactly `e` marker bytes at destination offset 1,052; every host validation passed. Across all 24 paired board/condition/repetition rows, both the 31-byte tail and the SHA-256 of the entire 1,152-byte allocation matched.

The suffix after the marker depends on the selected full-allocation prefill at TX length 1,056: extension 4 leaves 27 bytes matching either `0xA5` or `0x5A`. At TX length 1,057, extension 5 leaves 26 zero bytes under both prefill patterns on both boards. Extension 0 shows four zero bytes followed by 27 prefill bytes; extension 31 fills the 31-byte scored span with the marker. Thus the zero suffix persists across a changed canary at the 1,056-to-1,057-byte boundary. This narrows the returned-byte observation but does not distinguish active zero writes from cache visibility or another memory-path behavior.

The [paired comparison](../../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-prefill-crossover-20261205/physical-attempt01/derived-comparison/comparison.md) is SHA-256 `2FA429A8926A2F24D7D4BBC529A225720471BAE7B1C752E45C0FCDEFCC878555`; the [machine-readable comparison](../../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-prefill-crossover-20261205/physical-attempt01/derived-comparison/comparison.json) is SHA-256 `6F36831309E07C9D64962462A1AD9C4412E3FA7AD65035A0AE84B68BFAD95125`. Candidate image SHA-256 is `B8843FDCE3BA15F45706BD01E30155F0E87A6A2609BB642743D21D2509B87792`. Both baseline restores and final radio-off preflights passed. No RF or Wi-Fi/PHY code ran.

The next useful discriminator is a matched CPU-only zero-write/cache-sync control over the same candidate span, paired with a no-DMA prefill readback and the DMA trial. Keep full-allocation captures and target `FAIL` independent. Do not claim a hardware mechanism unless the control separates the candidate explanations.
