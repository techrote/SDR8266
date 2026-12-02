# RECEIVER-INFERENCE-002 — measured results and qualification boundary

## Qualified workbench and replay
Source head `aedcbcdebfa8aa964e24fad8ab96f4ef13969ba8`. PR replay [46777435326](https://github.com/techrote/SDR8266/actions/runs/46777435326), both native Windows/Linux Node 22 jobs PASS. The PR workflow uses the GitHub merge-test SHA d4489f4dc79e027efdc9f31f5b8cd459d99f7b26. Windows artifact 15553259880, Linux 15554433137. Windows ZIP was downloaded, CRC checked, and SHA-256 matched the CI log (9d1edfbacad466494d38c6561e12a82cff9779fecd5bf2427503a0332d8a8bc2).

17/17 focused checks on each OS, 96/96 nominal synthetic held-out classifications for RMS and MAD. Median RMSE index-only 0.59709, timestamp nearest 0.25930, timestamp linear 0.20507 (48 synthetic cases). Median period absolute error in synthetic time units: OLS 0.00005652, robust long-baseline median 0.00008026, local median 0.00459014. The robust estimate is not universally superior.

Stress controls, 48 examples each:
| Case | RMS | MAD |
|---|---|---|
| Weak active | 48 false negatives | 48 false negatives |
| Biased null | 48 false positives | 48 correct nulls |
| Impulse null | 48 false positives | 48 correct nulls |
| High-noise active | 48 active classifications | 48 active classifications |

No abstentions occurred. The high-noise active test does not distinguish signal from interference because it has no matched high-noise null. No probability calibration or independent physical reliability claim. The abstention band fails to flag the tested distribution shifts.

## Physical archive retrospective analysis
83/83 recordings SHA-256 and sample counts verified on both OSes; 41 matched physical pairs and one synthetic CF32. The following numbers were extracted from the Windows artifact. Median active/off ratios, and pairs with active > off:
| Group | Pairs | RMS ratio | RMS higher | Scalar AC RMS ratio | MAD ratio |
|---|---:|---:|---:|---:|---:|
| RAW32 | 16 | 82.64227 | 16 | 25.97856 | 9.53203 |
| E4 randomized matrix | 9 | 2.59336 | 8 | 2.10397 | 59.08533 |
| E4 evening failure 0 | 3 | 2.81680 | 3 | 2.37950 | 53.09534 |
| E4 evening failure 1 | 3 | 4.08381 | 3 | 3.43056 | 146.19182 |
| E4 evening failure 2 | 3 | 3.04261 | 3 | 2.48397 | 88.73060 |
| E4 early fixed | 3 | 3.93086 | 3 | 3.24044 | 6.57997 |
| CF32 physical low-IF magnitude | 4 | 1.06711 | 4 | 1.39916 | 1.84697 |

RAW32 historic threshold 0.16 again 32/32 on the same records; MAD greater in only 9/16 pairs. E4 source-state contrast survives evening failure: 9/9 pairs have larger scalar RMS despite original 0/9 recovery. That supports separating scalar response from encoded-information recovery, not changing the historical outcome. The CF32 magnitude ratio is comparatively small; no phase/fidelity conclusion follows. Raw scalar AC RMS here is not the donor's vector-centered norm. Ratios are descriptive and sensitive to small denominators; no significance or sensitivity claim.

Node host microbenchmarks (ms/call, 3613 samples for 32-tap filter, 128 samples for spectrum, 100 calls):
| | Linux | Windows |
|---|---:|---:|
| Direct FIR | 0.23292 | 0.26096 |
| Running mean | 0.12535 | 0.11524 |
| FFT | 0.23322 | 0.19581 |
| Direct DFT | 0.60068 | 1.07113 |

## Native C comparison
Compile and run on Linux:
```
cc -std=c11 -Wall -Wextra -Werror -O3 -shared -fPIC native.c -o native.so
python native_oracle.py native.so native-linux.json
```
Independent Python arithmetic oracle: 43,950 output comparisons; exact Q30 integer sums for Q15 input, maximum box error 2.98e-8; four boundary checks. Local host 4096 samples, 1000 calls: running box 0.00892 ms, Q15 32-tap FIR 0.02710 ms. These are different host experiments and should not be interpreted as MCU speedups. Box kernel uses constant accumulator storage and caller buffers; FIR uses 64-bit accumulator, at most 256 taps. Windows native C and ESP-DSP/MCU cycle qualification not performed. Native C remains a portable candidate, not active firmware.

The browser file:// interaction smoke test was blocked by the container browser administrator policy. CI checked embedded-script identity and parsing but did not perform graphical interaction. Owner browser evaluation is therefore outstanding. Physical holdout, calibration of probability, genuinely new payload recovery and identified analog receiver model are also NOT-RUN. The new lab's findings are descriptive/synthetic.
