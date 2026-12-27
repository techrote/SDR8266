# ESP32-S3 Main research source recovery

This branch is a source-custody checkpoint, not a release or a hardware qualification.
It descends from the published S3 spool-preparation base
`c3bc9bcd3965abac5e473c1eeee44645ece54b03`; the separate ESP8266 raw-register PR #35 has not been changed.

- `9cf097db381ac984648bba687ea9eb6e7ac6213b` retains the original 26 tracked paths.
- `024d5693624eb241d1c267570f9d560a4b0566d9` retains the isolated GDMA snapshot compatibility repair.
- This follow-up brings back the S3 PSRAM/GDMA experiment source and analysis, spool build/overlay and candidate source patches, r10 timing source patch, clock-bracket tool and tests. Historical firmware images, SDK source snapshots and original raw hardware receipts are not in this Git branch.

The earlier [isolated evidence review](https://github.com/techrote/SDR8266/blob/a772602d17a4c270df16bc292052cddc794b17c7/docs/MAIN-S3-REVIEW-20261223.md)
includes exact SDK/overlay pins, a bounded retention manifest, sanitized build receipts, and the historical spool comparison. The base SDK reference is ESP-IDF
`b774170ff46c393eeb5e495ea37936038d3f4f4f`. The v3.5/v3.6/v3.7 cumulative overlays retain their original bytes. Use isolated output directories and configure the SDK paths for the machine; some historical experiment scripts retain lab-layout defaults.

Current focused offline tests: clock-bracket 6/6, IQS telemetry 37/37, PSRAM copy-benchmark 90/90, spool envelope 13/13. The earlier two reproduced ESP32-S3 builds remain historical evidence, not new build claims. In particular the PSRAM 4.29 isolated build required the compatibility repair and did not reproduce the earlier image. Do not interpret the r10 software-event timing interval as a calibrated RF aperture. No device was flashed or exercised for this recovery.
