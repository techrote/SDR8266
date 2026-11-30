# COM16 ESP-SDR / COM24 ESP8266 source-off timing gate

**Disposition: ABORTED BEFORE TX.** The single preregistered source-off CAP20
trial passed framing, CRC, and radio-off checks, but the receiver took 59.9897 ms
from the host's `RX CAP20 4096 6` write to `RXACTIVE bounded`. This exceeds the
20 ms admission limit and the source's 30 ms rawburst window. No source-on
capture or paired trial was run.

Overall experiment admission is **FAIL** (`ABORTED_GATE_FAILED`); device recovery
and restoration are **PASS**. The final receipt separates these outcomes.

The receiver was COM16, an ESP32-S3 running the reviewed safe-RX image
`89BB302C13A34E5AE9E382CF5232A20CF1691AF2E3D9CF2458D49311F3D4FBA7`. The
source was COM24, an ESP8266EX running TX 0.1.18. COM24 remained off throughout;
after the timing gate failed, `TX STOP` returned `TX_STOPPED` with shutdown,
gate-off, PBUS, manual-mode and Wi-Fi-off readbacks passing.

The source-off CAP20 capture returned 4,096 pairs in 10,240 bytes. The device
reported 264 us capture elapsed time; CRC32 matched at `C3900647`. Payload SHA-256
is `F376658E2EE127812CD70D492A60149DC764B20277348B5548A7B230F10D3154`.
These are integrity and timing observations only; no absolute RF or sensitivity
claim is made.

COM16 was restored with an app-only write at `0x10000` from the owner-held WiDAC
image. The 584,560-byte app hash `9E1BB61D6FB107BDC756C5140B5EF43FB833DEF62D39EFC3917B736C8442C39D`
passed esptool 4.12.0 `--verify`. Final `metal info` confirms the exact
`s3-metal-snapshot` source/digest, `init_mode=none`, no radio initialization,
RX readiness false, and zero transfer failures. Final COM24 INFO and gate
queries confirm radio off and `TG 0 0 0 0`.

The first runner invocation stopped before any receiver command because its
COM24 line setting was accidentally 2,000,000 baud; the corrected run used
115,200 baud and performed exactly one CAP20 capture. The host setup failure is
retained separately and is not counted as a physical trial.

## Evidence

- `preregistration.json` — preregistered design and admission rules; SHA-256
  `9D377266793EBF1130FC11EA6F0BF6709F1E592CEC9DA9DBB0165A8E40007F58`.
- `read-only-reidentification.json` — sanitized pre-flash identity and idle
  checks; SHA-256 `4128B3EDB9AF11D6E61E874B93CC9A1490DE9FBFC742BCF664D97316A0B1B1DD`.
- `source-off-trial.json` — CAP20 timing, framing, CRC, and safe-idle receipt;
  SHA-256 `169664375457B5B23DE3DB90139F0D093CF68944F0ABE78E9E077C03D840E003`.
- `source-off-cap20.bin` — raw 10,240-byte CAP20 payload; SHA-256
  `F376658E2EE127812CD70D492A60149DC764B20277348B5548A7B230F10D3154`.
- `source-off-host-setup-failure.json` — failed host setup before RX command;
  SHA-256 `C4FEE7B56E60D8A4BDA6EDD942BD804FEA3CE673DC70890D4F1B152E40A1306E`.
- `source-safeoff-before-restore.json` — TX STOP and COM24 off readbacks;
  SHA-256 `0AD0EFB49E620E77E31AD359EE3F66CAF1B9A08A3FBF27F8D44BE2E5C275F90C`.
- `final-disposition.json` — final board states, restore identity, and experiment
  disposition; SHA-256 `7412902958E3DC106F83FF394C967CDFF6DDA96EE8854BBE055F968486BB8F78`.
- `com16-post-restore-metal-status.json` — sanitized read-only METAL status after
  restore; SHA-256 `D02054ED64CDB1D7759AF3FEC3D2E6A41A36518761C105A7650AE75CDE86E1B9`.

The host runner is `specimens/s3-rabbit-hole/tools/cross_family_source_off_trial.py`.
All changes remain uncommitted. New shared receipts omit unique MAC and USB
serial identifiers.
