# Main tracked S3 patch â€” separate review

**Disposition: offline checks and two isolated ESP32-S3 builds pass. S3 remains local for package review.** No S3 source is promoted by
this review. It is independent of the four ESP8266 raw-register commits and
does not change #32 or authorize any physical operation.

The tracked patch SHA-256 is
`aa59dd2faf3fb7230d46d46b4396db5d80504e80e61730d33c07da280e4f8718`.
It applies cleanly, with `git diff --check` passing, to manifest base
`c3bc9bcd3965abac5e473c1eeee44645ece54b03`. The application is retained only
in the isolated Main review.
Its 26 tracked paths contain 29,240 additions and 307 deletions; the large
untracked source/evidence corpus remains on Main.

## Reproducible findings

| Offline check | Result |
| --- | --- |
| PSRAM copy-benchmark unit suite | **90/90 PASS** after original Main inputs recovered |
| S3 IQS telemetry unit suite | **37/37 PASS**, original `clock_brackets.py` recovered |
| S3 spool envelope unit suite | 13/13 PASS |
| Clock-bracket unit suite | **6/6 PASS** |
| Three cumulative GDMA patches on pinned IDF base | **PASS**, base and post-image hashes match original manifests |
| ESP32-S3 spool 0.1.3 and PSRAM 4.29 profile on IDF 5.5.5 | **2/2 builds PASS** |
| Fresh capture, transfer, restore or timing | NOT-RUN |

The previous DevRig attempt had 85/90 PSRAM checks and an import failure.
Main's original S3 thread `01a2205b-b041-7cc3-91e1-fd5bf2008dce` and its
5 December reboot handover led back to the retained sources and finite-spool
evidence. Fresh replay uses isolated `reconcile-main-20261223/s3-review`
at the manifest base, leaving the original dirty checkout intact.

## Exact inputs recovered from Main

- `specimens/s3-rabbit-hole/tools/clock_brackets.py`
- `specimens/s3-psram-probe/patches/gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-interval-backlog4-control-manifest.json`
- `specimens/s3-psram-probe/patches/gdma-selective-channel-reset-v3.6-manifest.json`
- `specimens/s3-psram-probe/patches/gdma-transaction-geometry-v3.7-manifest.json`
- Every actual source patch/file named and hashed by those three manifests.
- For the new spool claim, the complete `specimens/s3-spool-gdma-rx/` source
  and its exact candidate manifest, plus
  `evidence/physical/auxiliary/s3-spool-gdma-rx-20261205/repeatability-comparison01/comparison.md`
  and its bounded receipts. Neither directory is added by the tracked patch.

All listed inputs are now present locally. The [bounded retention manifest](main-s3-originals/manifest.json)
records 128 recovered paths, sizes and hashes, separate from the ESP8266
branch. The three manifest-referenced GDMA patches and parent patches match
their recorded hashes. Fresh clean-base application against ESP-IDF
`b774170ff46c393eeb5e495ea37936038d3f4f4f` passes, including every recorded
base and patched-file hash. The phase-cycle manifest names the v3.5 cumulative
patch; v3.6 and v3.7 remain separate cumulative variants. `clock_brackets.py`
has a new custody hash; no unavailable earlier hash is claimed for it.

The complete spool specimen scripts, four versioned build receipts, source
patches and binaries were recovered locally. The 0.1.3 candidate binary
`ea8865f2d0e3a99f45bbc72513eb3674803f5e66b5afe2f195f524367ec68ced`,
full-source patch and all four variant source files match the candidate
receipt. Its candidate checkout remains local. The [original repeatability
comparison](main-s3-originals/historical-repeatability.md) is shareable;
all 12 physical/capture/analysis hashes cited for its four historical attempts
resolve to retained originals. Two repeats per board are not a statistical
reliability result, calibrated RF measurement or continuous-stream qualification.

Original source, firmware, raw captures and private receipts remain in the
unchanged donor and isolated Main review; no network share is needed. Public
evidence contains relative paths and hashes, with no private host paths.
The manifest pins the freshly recovered tracked patch; it need not have the
same byte encoding as DevRig's carried patch, whose hash is preserved above.

## Isolated target builds on Main

The [target receipts](main-s3-originals/target-builds.json) pin the fresh apps,
original apps, SDK configurations, source hashes and build scripts. Apply the
tracked patch above to a clean worktree at the stated base. Use fresh output
directories and keep historical artifacts outside them. Both builds target
ESP32-S3 with the same SDK configurations as their respective original receipts.

- **Spool GDMA RX 0.1.3** produced 682,800 bytes. Run the recovered
  `specimens/s3-spool-gdma-rx/build-0.1.3.ps1` against the pinned ESP-SDR,
  ESP-DSP and unmodified IDF revisions. Main also supplied the required
  `specimens/s3-spool/patches/s3-spool-250k2s-profile.patch`. All three
  overlay hashes, the combined source patch and four variant files match.
  The GDMA service is in IRAM with no direct calls. Linker margins are
  94,720 bytes IRAM, 77,184 data and 10,288 BSS. All six load segments match
  the historical candidate by address and content after excluding the app
  descriptor date, time and ELF digest. The complete binary hashes differ.
- **PSRAM copy benchmark** used the 4.29 runtime history window profile on
  the recovered tracked source plus one local compatibility fix. The original
  probe names a later register snapshot type absent from v3.7. In
  `main/copy_benchmark.c`, the pre-start loop now derives its pointer type
  from `stats.pre_start_snapshots[0]`. Local branch
  `review/main-s3-build-20261223` records this change at `024d569`.
  All 146 scoped tests passed again with the fix. Apply only the cumulative v3.7 patch on
  the pinned IDF base, with intent-to-add for the new debug header. Use
  `specimens/s3-psram-probe/build.ps1` with `-CopyBenchmark`,
  `-DriverInstrumentation`, `-Op651RuntimeHistoryWindowCrossoverControl` and
  that separate `-IdfRoot`. The original `IDF_SKIP_CHECK_SUBMODULES=1` setting
  avoids auto-initializing unused modules. Populated IDF submodules were
  checked against gitlinks before copying. The retained experimental IDF
  checkout failed the v3.7 source check. An earlier build without explicit
  driver validation was excluded. The clean rebuild verifies the manifest,
  all six patched IDF files and transaction geometry compile definition.
  The recovered tracked probe source has advanced since the historical
  4.29 receipt. The fresh 257,984-byte image differs from the earlier
  257,968-byte image beyond metadata. This qualifies the current profile only.

Both fresh and historical apps pass segment checksum and appended SHA-256
verification. Separate S3 source packaging and review remain open. No S3
firmware enters #35. Historical board reports do not establish current board
state. Physical execution and the ESP8266 one-shot remain **NOT-RUN**.

See the independent [raw-register recovery](MAIN-RAWREG-RECOVERY-20261223.md)
and the existing [USB audio #75 draft](https://github.com/techrote/USBaudio-ESP32S3/pull/75).
