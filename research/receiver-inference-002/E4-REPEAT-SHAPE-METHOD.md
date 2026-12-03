# E4 randomized-matrix repeated-shape diagnostic — frozen method

**Status:** RETROSPECTIVE_DESCRIPTIVE_ONLY. This offline analysis uses a
previously captured, source-pinned ESP8266 statistic. It performs no physical
operation, RF measurement or new capture.

## Question

Do the three repeated captures for a known E4 frame profile share payload-shape
information after scalar offset/gain normalization, beyond the active/off
scalar contrast? Compare held-out active records against templates from the
same profile, matched source-off controls, and templates from the other two
profiles. A positive result remains descriptive for this small archive.

## Fixed records and preprocessing

- Use only the `randomized_matrix` E4 group: nine active/off pairs, arranged as
  profiles 0, 1 and 2 in blocks 1, 2 and 3. Verify every raw file's archived
  SHA-256 and sample count and every capture sidecar's pinned SHA-256 before
  analysis. Stop the batch on any mismatch or missing/duplicate cell.
- Decode each 1,024-value unsigned E4 record using the pinned archive path.
  For each active and off record, run the pinned `preambleReceiver` once with
  its archived reported cadence, 61 periods across ±3% of cadence × 30 ms,
  integer sample starts, the central 60% aperture and known 16-bit `55 D3`
  header. Retain the single best header-only fit's 40 aperture means, header
  midpoint threshold and mark-minus-space span. Header acceptance is reported
  but does not gate inclusion; a complete frame window and finite, non-zero
  header span are required.
- For symbols 16–39 only, form each record's 24-value tail vector as
  `(aperture_mean - header_threshold) / header_mark_minus_space`. This uses
  only the known header for per-record offset, scale and timing. Do not use the
  expected profile tail, CRC, decoded output or source labels during fitting.

## Held-out scoring

For each of the nine held-out `(block, profile)` cells, leave the entire block
out. For each profile, form its template by pointwise averaging the normalized
24-value active tails from the two other blocks. Compute Pearson correlation
between the held-out active tail and (a) its own-profile template, (b) each of
the two wrong-profile templates, and compute correlation between its paired
same-block/profile off tail and its own-profile template. No tail alignment,
search, refitting, thresholding or model selection is allowed.

Report all nine fold rows and profile-specific descriptive medians for own
profile, matched off and wrong-profile correlations. Do not pool profiles,
calculate p-values, add a binary pass/fail threshold, retune or stop early based
on observed scores. Retain each record's header-fit score, header errors and
acceptance, selected start/period, threshold and mark-minus-space span beside
the fold scores; off records also receive the same best-header search, which is
part of the control. Stop after these nine folds. An integrity or
invalid-input failure invalidates the batch; do not report a partial result as
a completed comparison.

## Interpretation limits

This is a sample-index-domain comparison after an uncalibrated, header-only
alignment. It cannot establish physical sample cadence, RF frequency, receiver
transfer function, coherent I/Q, calibrated amplitude, generic decoding or
prospective reliability. Three blocks per profile provide only a descriptive
cross-block check. Consistently higher own-profile than matched-off and
wrong-profile scores would justify a prospective held-out experiment; absent
separation would leave the existing scalar response intact without evidence of
repeatable message shape.
