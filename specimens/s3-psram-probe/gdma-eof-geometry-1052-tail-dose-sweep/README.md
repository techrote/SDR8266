# GDMA fixed-RX TX-tail dose sweep v0.1.0

## Question

With a 1,052-byte RX transfer, a fixed 33/1,019-byte RX split, a shared PSRAM destination at offset 64, and a 32-byte configured burst, how does the exact patterned source-tail span change when the TX descriptor is extended by 0 through 31 bytes?

The source contains a deterministic D0..EF marker beginning at byte 1,052. The primary metric is exact marker visibility at the 31 candidate positions in the second RX segment. The host also retains every raw segment, target PASS/FAIL result, gap bytes, descriptor lengths, and completion state. Marker visibility and logical payload integrity are reported independently.

## Conditions

The 36-condition matrix consists of:

- Shared PSRAM, cut 33/1,019: every TX extension from 0 through 31 bytes, with TX length exactly `1052 + extension`.
- PSRAM single-descriptor control (`g1052`) with no extension.
- Separate-allocation PSRAM cut-33 control with no extension.
- Separate-allocation SRAM cut-33 control with no extension.
- Shared-allocation SRAM cut-33 control with no extension.

RX always totals exactly 1,052 bytes. Extensions are rejected by the firmware outside the shared PSRAM sweep. Each repetition counterbalances ascending, descending, and bit-reversed dose order, with controls interleaved. The firmware does not initialize Wi-Fi/PHY or expose RF operation; this is a finite memory-to-memory DMA experiment only.

## Build

Use the pinned ESP-IDF 5.5.5 and GDMA v3.20 worktree:

```powershell
.\specimens\s3-psram-probe\gdma-eof-geometry-1052-tail-dose-sweep\build.ps1
```

This emits a distinct app-only image, size report, and hash-bound receipt under `specimens/s3-psram-probe/artifacts/`. The candidate is written only to the application partition by the runner.

## Physical campaign

The campaign first read-only preflights both enrolled S3 identities against the IQTEL2 radio-off baseline. It then app-only flashes and verifies the candidate, records the capture matrix, restores the baseline in a `finally` path, and requires final radio-off preflight. Incomplete attempts are preserved and never overwritten.

```powershell
.\specimens\s3-psram-probe\gdma-eof-geometry-1052-tail-dose-sweep\run_physical_campaign.ps1 -Boards @('S3-A') -Repetitions 1 -AttemptName physical-attempt00
.\specimens\s3-psram-probe\gdma-eof-geometry-1052-tail-dose-sweep\run_physical_campaign.ps1 -AttemptName physical-attempt01 -Repetitions 3
```

Evidence is written under `evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-dose-sweep-20261205/`. The enrolled identity map is required; the runner will refuse to write if board identity, current baseline, image hash, capability, or radio-off checks disagree.

## Analysis

After a complete paired campaign, validate the receipts and raw marker positions:

```powershell
python .\specimens\s3-psram-probe\gdma-eof-geometry-1052-tail-dose-sweep\summarize_tail_dose_sweep.py --attempt .\evidence\physical\auxiliary\s3-gdma-eof-geometry-1052-tail-dose-sweep-20261205\physical-attempt01 --output-dir .\evidence\physical\auxiliary\s3-gdma-eof-geometry-1052-tail-dose-sweep-20261205\physical-attempt01\derived-comparison
```

The analysis verifies image/build/flash/capture/restore identities, source backing, condition coverage, per-trial target state, and independent expected marker bytes. A matching marker dose response would support the tested source-offset association for this finite profile; it would not identify a GDMA/cache/PSRAM mechanism, explain the separate timeout, or qualify RF acquisition.



## Physical result — 2026-12-05

The S3-A one-repeat commissioning smoke is preserved in physical-attempt00 and is not pooled. The paired physical-attempt01 campaign completed 36 conditions × 3 repeats on each board: 108 trials on S3-A/COM16 and 108 on S3-B/COM27. The [receipt-checked v2 comparison](../../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-dose-sweep-20261205/physical-attempt01/derived-comparison-v2/dose-sweep-comparison.md) is SHA-256 9A77975FA2013179CD8DB31A4A157252E4CE3B20B6B443F2E56316C09358E55B; the [machine-readable comparison](../../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-dose-sweep-20261205/physical-attempt01/derived-comparison-v2/dose-sweep-comparison.json) is SHA-256 F2D9EFD4A3EECE6EA1694441DAFB44766A456EE3EE92B92D187CB7C3EAA63114.

For each TX extension e from 0 through 31, all six trials across both boards showed exactly e bytes of the D0..EF source marker at the candidate source offset 1,052 / segment offset 988. All dose cases remained target FAIL. Single-descriptor PSRAM and both SRAM controls passed all repeats; the separate-allocation PSRAM cut-33 control failed. Cross-board dispositions and byte-bearing segment hashes matched in all 108 paired conditions.

The raw destination suffix has an additional boundary signature. At extensions 0–3, the marker is followed by zero bytes up to the next four-byte boundary and then 0xA5; at extension 4 (TX=1,056), the marker is followed by 27 bytes of 0xA5. At extension 5 (TX=1,057) and above, the marker prefix is followed by zeros through the end of the 31-byte scored span. Extension 31 fills all scored positions with D0..EE. This is a measured byte pattern; no mechanism is inferred.

Both boards were restored app-only to the IQTEL2 baseline, with final radio-off preflight passing. No RF, Wi-Fi, or PHY path ran. The firmware image is SHA-256 D4ED38D6E7EE00A79E70E155F5B51199CAFB7006FB91842388C2BE1A509979E7; its build receipt is SHA-256 CE6E106F625A51C4558CE02D84EB672D063717A82A8FCADA2D9D40F4167F7670.

### Next discriminator

Run the planned destination-prefill crossover at TX extensions 0, 4, 5, and 31, changing the full-allocation prefill from 0xA5 to 0x5A while holding source, RX geometry, burst, and cache preparation fixed. Counterbalance repetitions across both boards and capture every destination and gap byte. If the suffix follows the new canary it remained untouched; if it stays zero that narrows the investigation to an active-write or cache-visibility path. Preserve target payload disposition independently and make no mechanism claim from the result alone.


### Completed follow-on: destination-prefill crossover

The planned [destination-prefill crossover](../gdma-eof-geometry-1052-tail-prefill-crossover/README.md) completed three repeats of eight conditions on both boards (48 physical trials). It held the 1,052-byte RX geometry, shared PSRAM offset 64, source, burst 32 and synchronization path fixed while crossing TX extensions 0/4/5/31 with full-allocation prefills 0xA5/0x5A. All target trials remained FAIL.

At extension 4 / TX length 1,056, the 27-byte post-marker suffix followed each selected prefill. At extension 5 / TX length 1,057, the 26-byte suffix remained zero under both canaries on both boards. All 24 paired condition/repeat rows matched in the candidate tail and full-allocation hash. See the [derived comparison](../../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-prefill-crossover-20261205/physical-attempt01/derived-comparison/comparison.md) (SHA-256 2FA429A8926A2F24D7D4BBC529A225720471BAE7B1C752E45C0FCDEFCC878555) and [machine-readable report](../../../evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-prefill-crossover-20261205/physical-attempt01/derived-comparison/comparison.json) (SHA-256 6F36831309E07C9D64962462A1AD9C4412E3FA7AD65035A0AE84B68BFAD95125).

The canary result narrows returned-byte behavior but does not distinguish active writes from cache visibility or another memory-path behavior. The next comparison should include no-DMA prefill preservation and a CPU-only zero-write/cache-sync control.
