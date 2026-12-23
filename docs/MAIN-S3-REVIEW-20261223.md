# Main tracked S3 patch — separate review

**Disposition: HOLD; incomplete donor package.** No S3 source is promoted by
this review. It is independent of the four ESP8266 raw-register commits and
does not change #32 or authorize any physical operation.

The tracked patch SHA-256 is
`aa59dd2faf3fb7230d46d46b4396db5d80504e80e61730d33c07da280e4f8718`.
It applies cleanly, with `git diff --check` passing, to manifest base
`c3bc9bcd3965abac5e473c1eeee44645ece54b03`. The application is retained only
in isolated local worktree/ref `review/main-s3-tracked-20261223`.
Its 26 tracked paths contain 29,240 additions and 307 deletions; the large
untracked source/evidence corpus remains on Main.

## Reproducible findings

| Offline check | Result |
| --- | --- |
| PSRAM copy-benchmark unit suite | 90 run: 85 PASS, 5 errors due to three absent pinned patch manifests |
| S3 IQS telemetry unit suite | Import blocked: `clock_brackets` module absent |
| S3 spool envelope unit suite | 13/13 PASS |
| Real S3 target build, capture, transfer, restore or timing | NOT-RUN |

The patch's README and journals report many historical hardware campaigns,
but the corresponding raw evidence/buildable additions were not carried.
Those narratives alone cannot qualify this tracked-only patch as a complete
or reproducible implementation. Missing imports and manifest-bound tests
are concrete integration blockers, not a reason to weaken their checks.

## Exact missing inputs on Main

- `specimens/s3-rabbit-hole/tools/clock_brackets.py`
- `specimens/s3-psram-probe/patches/gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-interval-backlog4-control-manifest.json`
- `specimens/s3-psram-probe/patches/gdma-selective-channel-reset-v3.6-manifest.json`
- `specimens/s3-psram-probe/patches/gdma-transaction-geometry-v3.7-manifest.json`
- Every actual source patch/file named and hashed by those three manifests.
- For the new spool claim, the complete `specimens/s3-spool-gdma-rx/` source
  and its exact candidate manifest, plus
  `evidence/physical/auxiliary/s3-spool-gdma-rx-20261205/repeatability-comparison01/comparison.md`
  and its bounded receipts. Neither directory is added by the tracked patch.

Do not bulk import the untracked outputs to fill these gaps. Request a bounded,
hash-pinned package of these exact inputs, review it, and rerun offline checks.
Historical COM16/COM27 reports do not establish current board state or new
authority. No physical ports, flashing, firmware merge or new hardware claims
were involved in this review.

See the independent [raw-register recovery](MAIN-RAWREG-RECOVERY-20261223.md)
and the existing [USB audio #75 draft](https://github.com/techrote/USBaudio-ESP32S3/pull/75).
