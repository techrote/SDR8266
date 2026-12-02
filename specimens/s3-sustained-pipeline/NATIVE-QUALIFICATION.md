# Native qualification receipt — 2026-12-02

**Source under test:** `5022efc1f9d185e0edbd900fdc39588d07ad740e`. The packaging-only follow-up does not alter the following six tested files. Local copies were reconstructed from the committed source and their Git blob SHA-1 values independently matched the connector's returned blob identities before recording the results.

| File | Git blob |
|---|---|
| pipeline.h | eb8a5e3c1527a2c5fa90af08d5310af26d2e11dd |
| pipeline.c | d68343ce32b36883a2f1061c980d40b43d44b634 |
| native_test.c | 611b44ed84d089ab5f1a80b1b7933b18c0fd306f |
| tools/s3_sustained_model.py | 48f43820e4a23c8f5fd79980cd1e99a590f50b30 |
| tools/s3_sustained_evaluator.py | bc212696fa12b0eab91d6bfab41eeacb26a31782 |
| tests/test_s3_sustained_pipeline.py | 20104ac3d05966178d57743842cb8ff44ddf4b28 |

## Executed

- Local Linux GCC Debian 14.2.0-19: C11, -O2, -Wall -Wextra -Werror, ASan + UBSan, native queue / numerical / trigger assertions **PASS**.
- Maximum absolute normalized power difference versus direct double-precision DFT across 128/256/512-point generated fixtures: **6.68131661e-08**, tolerance 1e-5.
- Maximum fixed versus float quantized code difference: **1**. Worst tested alias power ratio was zero at the selected 0.40 cycles/input sample tone after output IQ8 quantization; this is not a general stopband specification or analog rejection measurement.
- Local Python unittest: 6 test methods **PASS** (0.328 seconds). Includes 160,000 simulated block offers in the eight-mode accounting test plus additional cases.
- Hosted first-head [native Linux and Windows qualification](https://github.com/techrote/SDR8266/actions/runs/46777643864): both completed successfully at inspection. Linux includes sanitized native C. Windows includes Python model and evaluator, not a native C build. First-head target jobs were still installing tools or queued; the follow-up must requalify packaging.

## Model sample

Approximately ten nominal seconds, 2442 offered blocks, 2441 processed, one processing-pending at stop. Processing assumption 200 us/block, service 253009 B/s, 32 KiB export capacity. Device service is represented at block boundaries, not a measured USB trace.

| Mode | Offered export bytes | Sent | Remaining | Rejected records |
|---|---:|---:|---:|---:|
| raw / batch | 2567932 | 2528632 | 31936 | 7 |
| decim2 | 1318140 | 1317600 | 540 | 0 |
| decim4 | 693244 | 692960 | 284 | 0 |
| spectral128 | 95160 | 95160 | 0 | 0 |
| spectral512 | 329400 | 329400 | 0 | 0 |
| stats | 9728 | 9728 | 0 | 0 |
| trigger | 542 | 542 | 0 | 0 |

300 ms interrupted service: 57 rejected raw records, with either 2 or 8 processing slots (the byte export queue is unchanged). Processing overload (5 ms/block plus 20 ms delayed job): 184 acquisition-block rejections with 2 slots versus 178 with 8; both complete 814. Buffering does not repair long-term service-rate imbalance.

**NOT-RUN:** target execution, actual DMA, RF acquisition, sustained physical transport, target resource comparison, calibrated RF. No image is deemed qualified by these tests.
