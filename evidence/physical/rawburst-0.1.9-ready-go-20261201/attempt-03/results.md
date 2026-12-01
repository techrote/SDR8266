# RAW32 0.1.9 READY/GO — Attempt 3 result

**Disposition: FAIL (runner condition gate); scientific schedule NOT-ANALYZED.**

The exact 0.1.9 image was installed on Boards A and C with write verification
and full image-length readback. The runner then executed the first frozen row:
C/B1, bounded-active. Board B TX 0.1.18 emitted one explicitly requested
30 ms channel-1 / nominal 2412 MHz event. READY/prefill readback, token/lease,
host-estimated gate margin, source gate readback and normal source shutdown
passed. The capture delivered exactly 2,048 words; CRC, SHA-256, guard,
outside-buffer, unwritten/overrun and receiver radio-off checks passed.

The runner stopped before accepting the row because its condition check treated
the expected `source_off_control=false` marker on an active capture as a
failure. The `is (not active)` comparison was inside an OR rejection test,
therefore it rejected the expected boolean on both active and control rows.
The frozen run order records **0/16 accepted rows**, no completed pair, and
scientific disposition **NOT-ANALYZED**. This is a host-gate defect, not a
failed acquisition-integrity gate. No further schedule rows were executed.

Strict offline replay of the preserved payload and sidecar passes. Payload
SHA-256 is
`EC080CF29C758D39F9000712D8C74B6A127A6EEDA6BCACF25B42FC8B15EAE3A6`; receipt
SHA-256 is
`9E60F9DAE55A598D7D84BEA30B72FBED94A801F5D9387800CD52243C1B705EE5`. The
decoded lower-20 complex record is constant across these 2,048 samples. The
descriptive Hann report consequently has zero displayed mean-removed AC bins,
zero window-weighted AC RMS, and DC mean `−0.5 + 0.5j` in uncalibrated code
units. This finite code record does not establish RF absence, why the samples
are constant, or any source effect. Its report is
[`capture-01-C-b1-bounded-active.spectrum.json`](run/capture-01-C-b1-bounded-active.spectrum.json),
SHA-256
`8134229915750121C2C3392C55FF7063CF07CC606433A4BCEE9ED7A4D68A3F33`.

The [installation checkpoint](installation.json) is **PASS**, SHA-256
`E10B3EB6CD60944EFD032E0F050F0B3F46093DDAD4E3D218206917FC8A8ED85F`. The
[run order](run/run-order.json) is **FAIL**, SHA-256
`78FA510F4E49713F4A672FED51B435CDD307AC04E7C79A5C072A8237FC97CEC8`. The
[restoration receipt](restoration.json) is **RESTORED-UNVERIFIED**, SHA-256
`3FA29C568456BC3814BAF6A078DF5F362405EFFB991ADEBB96C2A380C076A0B4`, because
the scheduled experiment did not complete. Nevertheless, A/0.1.3 and
C/0.1.5 exact app-image write/readback and restored-profile gates passed;
Board B's ESTOP/status and the final A/B/C checks independently report all
radios off. COM28 remained unopened; no Pico/ESP8285 or S3 endpoint was
accessed.

Attempt 3 is immutable. The corrected runner now checks that the receipt's
source-off marker equals the inverse of the scheduled active flag, with a
regression for both conditions and both mismatches. Any future physical run
must use a separate preregistration bound to that corrected implementation.
