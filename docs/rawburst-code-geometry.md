# CAP20 code-geometry diagnostics

`tools/analyze_rawburst_code_geometry.py` describes the geometry of a complete
matched rawburst capture set after `read_cap20` has validated each payload and
adjacent capture receipt. The batch analyzer also checks run-order hashes,
source-status receipt hashes, completed-run safe-off status, capture integrity
and recovery flags, and the original registered analysis. It rejects any run
whose registered matched-receiver result is not `INCONCLUSIVE`.

The calculations use the repository's decoded convention, `I=A/512` and
`Q=-B/512`. For `z=I+jQ`, the analyzer reports population covariance
(`CII`, `CIQ`, `CQQ`), the complex pseudocovariance
`E[(z-mean(z))^2]`, and circularity
`abs(E[(z-mean(z))^2]) / E[abs(z-mean(z))^2]`. It also reports covariance
eigenvalues, the major/minor eigenvalue ratio, and the major-axis orientation
modulo π. Circularity is undefined for zero centered variance. A rank-one
ellipse has an infinite ratio, represented as a null numeric value plus an
explicit status so the JSON stays standards-compliant. Orientation is
undefined for zero or isotropic covariance.

Encoded A and B signed-code occupancy includes distinct-code counts, minima,
maxima, and counts at the digital endpoints −512 and +511. These endpoint
counts do not show clipping or physical saturation. All quantities describe
finite code values; they do not establish the physical ADC/RF meaning of the
words, source attribution, calibrated amplitude, sample clock, bandwidth,
sensitivity, power, or compliance. The report applies no detection threshold
and does not change the parent experiment's result.

## Matched Board A / C records — 2026-11-30

The post-hoc report rechecks all 56 payloads, adjacent receipts, run-order
hashes and source status receipts, then pairs the 28 source-on/source-off
records by receiver, replicate, and TX-offset label. The independent standard-
library [verifier](../tools/verify_rawburst_code_geometry.py) manually unpacks
the CAP20 words and reproduces every per-capture geometry field; its
[verification receipt](../evidence/offline/esp8266-matched-rx-replication-20261130-code-geometry-verification.json)
records the report hash and zero numeric difference.

| Receiver | Source-on median circularity | Defined active records | Source-off median | Active pairs with higher circularity |
|---|---:|---:|---:|---:|
| Board A | 0.858574 | 13/14 | 0.045766 | 12/14 |
| Board C | 0.458086 | 14/14 | 0.034314 | 12/14 |

One Board A active capture (sequence 31) has zero centered variance, so its
circularity is undefined and is omitted from the defined-value median. Neither
receiver had an encoded endpoint hit. These are descriptive code-domain
differences from the same physical session; they do not overturn the
registered **INCONCLUSIVE** phase-slope disposition or independently identify
an RF cause.

The machine report is
[`esp8266-matched-rx-replication-20261130-code-geometry.json`](../evidence/offline/esp8266-matched-rx-replication-20261130-code-geometry.json).
