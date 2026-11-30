# ESP32-S3 ESP-SDR rabbit-hole results — 2026-11-30

## Outcome

COM16 and COM27 were independently identified as ESP32-S3 revision 0.2 boards
with 4 MiB embedded flash, 40 MHz crystal, and native USB Serial/JTAG. Both were
temporarily given the receive-only ESP-SDR adaptation, exercised without TX,
and restored to the known WiDAC `s3-metal-snapshot` app. Final read-only status
reports show both radios uninitialized, with direct RX and continuous capture
off. Restore receipts are
[`COM16`](../evidence/physical/auxiliary/s3-rabbit-hole-20261130/com16-post-restoration-status.json)
and
[`COM27`](../evidence/physical/auxiliary/s3-rabbit-hole-20261130/com27-post-restoration-status.json).

This reproduces three distinct ESP-SDR products on actual hardware: finite raw
capture, continuous acquisition with sparse spectra, and decimated IQS output.
It also establishes an end-to-end USB IQ ceiling on both specimens. All RF data
are uncalibrated native receiver codes; no known RF stimulus, sensitivity,
absolute power, or calibrated frequency result is claimed. No custom TX was
built into the command surface or used.

## Safe receive adaptation

The specimen adapts ESPARGOS/esp-sdr commit
`3ab3b65bb62f2d9427ee33c2c3b627427e729294` and ESP-DSP submodule commit
`a53a0756833c045311ea1d79a2badf495cdfde4c`. Upstream licensing is retained in
[`licenses/`](../specimens/s3-rabbit-hole/licenses/), and the adaptation is
[`safe-rx-adaptation.patch`](../specimens/s3-rabbit-hole/patches/safe-rx-adaptation.patch).

Boot initializes USB, the event loop, and DSP support but does not initialize
NVS, Wi-Fi, or the PHY. CAP, SPEC, and IQS operations require an explicit `RX`
prefix and are bounded to finite sample counts or 1–5,000 ms. The parser offers
no TX or GPIO command. The RX-only build disables Wi-Fi config NVS with
`wifi_init_config_t.nvs_enable = 0`; it does not call NVS init or erase. Receiver
teardown disables promiscuous mode, stops Wi-Fi, disables the test tone/TX power,
and deinitializes the driver; uncertain teardown resets into radio-off startup.
Each test session's `SAFEINFO?` check passed after the operation.

The first adaptation attempted normal Wi-Fi initialization without its default
NVS dependency. On COM16, `esp_wifi_init()` returned decimal `4353` (`0x1101`,
`ESP_ERR_NVS_NOT_INITIALIZED`) at init stage 1; no Wi-Fi state was entered and
SAFEINFO remained radio-off. A lazy NVS-init attempt was rejected at build time:
its linked static data extended to `0x3fcb00e0`, tripping the existing
`sram_guard.ld` limit at `0x3fcb0000` and overlapping the protected three-bank
capture ring. The `nvs_enable=0` configuration passed the same linker guard and
then captured successfully on both boards. Successful RX proves the receive
path started and produced samples; there is no separate calibration-valid flag
in this command surface, so PHY calibration state was not independently
reported. The initial error, lazy-NVS linker failure, and final build logs are
in the physical evidence directory.

## Build and images

The artifact was built for the confirmed 4 MiB flash as DIO/80 MHz, with the
application at `0x10000`, using local ESP-IDF 5.5.5 commit
`b774170ff46c393eeb5e495ea37936038d3f4f4f`. Upstream's S3 profile pins
`25fe69f946311abdaf9ad56591f25fedbc20ac98`; this is an explicit toolchain
deviation. The build and image checks passed, with diagnostic probes disabled.

| Artifact | Size | SHA-256 | Result |
|---|---:|---|---|
| [`esp-sdr-s3-safe-rx-0.1.0.bin`](../specimens/s3-rabbit-hole/artifacts/esp-sdr-s3-safe-rx-0.1.0.bin) | 661,968 B | `89BB302C13A34E5AE9E382CF5232A20CF1691AF2E3D9CF2458D49311F3D4FBA7` | image checksum and validation hash pass; physically installed app-only on both boards |
| Owner-held WiDAC restore app (not included in Git) | 584,560 B | `9E1BB61D6FB107BDC756C5140B5EF43FB833DEF62D39EFC3917B736C8442C39D` | exact known app; restored app-only to both boards, esptool hash verified |

The build receipt is
[`build-receipt.json`](../specimens/s3-rabbit-hole/artifacts/build-receipt.json).
`build.ps1` checks the exact source and ESP-DSP revisions, ESP-IDF commit, and
that the applied source diff matches the patch hash before building. See the
[build and host instructions](../specimens/s3-rabbit-hole/README.md). The
packaged build script was rerun with a fresh build directory and passed; its
661,968-byte output had SHA-256
`B7FCB9B68214E0E41E69642AE2CEB435EB9FFD73FCDAF87F53C579FA6D023E38`. That
rebuild was not flashed. Its embedded build timestamp (`02:32:26Z`) differs
from the physical test image's (`02:15:45Z`), explaining the binary hash
difference; retain the artifact above as the exact image installed during
physical tests.

## Physical results

| Board | Mode | Observation | Disposition |
|---|---|---|---|
| COM16 | CAP20, 4,096 pairs, rate code 6 | Nominal 16 MS/s horizon 256 µs; device reported 263 µs; 10,240-byte packed-IQ payload CRC matched | PASS; finite capture is distinct from continuous delivery |
| COM16 | SPEC, 1.0005 s, 16 MS/s, 2,048 FFT, stride 64 | 16,007,941 receiver pairs; 4,079 FFTs; 52 spectral frames; 108,160 bytes; zero output CRC/index/sequence/frame-drop events; 3,732 processing windows abandoned | PASS for sparse output continuity; work was skipped and no IQ stream is exported |
| COM16 | IQS, 8-bit, 250 ksample/s, 1 s | 131,338 samples delivered; about 244 kB/s payload; 222 sample-index/drop-flag events; device report 232 frame drops | FAIL continuity; only about half the nominal output samples reached the host |
| COM16 | IQS, 16-bit, 125 ksample/s, 1 s | 65,670 samples; about 244 kB/s payload; 222 sample-index/drop-flag events; device report 232 frame drops | FAIL continuity |
| COM16 | IQS, 16-bit, 250 ksample/s, 0.5 s stress | 34,816 samples; about 243 kB/s payload; 116 gap/drop-flag events | FAIL continuity |
| COM16 | IQS, 8-bit, 125 ksample/s, 1.5 s | 187,595 samples; zero CRC, sequence, sample-index, gap-flag, or device-drop events; 243.8 kB/s payload / 250.5 kB/s framed | PASS continuity |
| COM27 | IQS, 8-bit, 125 ksample/s, 1.5 s | 187,594 samples; zero CRC, sequence, sample-index, gap-flag, or device-drop events; 244.2 kB/s payload / 250.9 kB/s framed | PASS independent replication |

The IQS baud sweep set the Windows virtual COM line rate to 2, 4, and 8
Mbaud. Framed goodput remained about 251–252 kB/s and the nominal 250 ksample/s
8-bit mode continued to drop roughly 215–222 frames per second. These line-rate
settings did not improve end-to-end USB Serial/JTAG delivery; the measured
usable point is 8-bit complex IQ at 125 ksample/s on these boards. This is an
observed host-to-firmware path limit, not a claim about the USB bus's theoretical
maximum.

The bounded suite's complete parsed receipts, IQS/SPC frames, CAP20 data,
throughput sweeps, and flash logs are in
[`evidence/physical/auxiliary/s3-rabbit-hole-20261130/`](../evidence/physical/auxiliary/s3-rabbit-hole-20261130/).
The COM16 finite/spectrum/high-rate suite receipt is
[`com16-experiment.json`](../evidence/physical/auxiliary/s3-rabbit-hole-20261130/com16/com16-experiment.json);
its gap-free 8-bit/125-ksample/s receipt is
[`com16-iqs-baud2000000-experiment.json`](../evidence/physical/auxiliary/s3-rabbit-hole-20261130/rate-sweep/com16-iqs-baud2000000-experiment.json).
The COM27 independent replication is
[`com27-iqs-baud2000000-experiment.json`](../evidence/physical/auxiliary/s3-rabbit-hole-20261130/com27/com27-iqs-baud2000000-experiment.json).

## Interpretation and next lead

The internal capture engine can sample continuously at the tested nominal 16
MS/s while the ESP-SDR S3 DSP path reduces the stream to sparse spectra or
indexed IQS. The source provides a direct second-core worker, but the receipt
does not expose a CPU-1-live flag, so runtime use of that worker remains
code-inferred rather than a directly reported measurement. This input cadence
is not a host IQ rate. At 125 ksample/s,
8-bit complex frames were gap-free on both boards; increasing the output rate to
250 ksample/s exceeded this configuration's measured host delivery rate.
CAP20's 16 MS/s finite burst and SPEC's gapless input-pair count are evidence of
different products, not evidence that every sample was transported or
analysed. No matched external stimulus was available to compare absolute
spectral levels or IQ codes with WiDAC captures.

The next high-value software lead is to instrument the existing S3 output path
(`ring_capture.c`'s bounded TX queue and 64-byte USB Serial/JTAG pumping) and
determine whether the ceiling follows firmware service scheduling or the
Windows device path. A longer 8-bit/125 ksample/s soak and replay/DSP feed should
follow. Native USB Audio Class and peripheral GDMA remain exploratory only:
the board's accessible connector is currently used as USB Serial/JTAG, and no
USB-OTG coexistence or DMA path into the undocumented capture engine was
established. ESP32-S3 has no RP2040-style PIO; the separate I2S/GDMA/RMT
peripherals do not establish a generic DMA tap into the Wi-Fi receiver.

## COM16 cross-family source-off IQS validation

A follow-up receiver-only check validated the full 2.5 s IQS duration proposed
for a cross-family experiment. COM16 delivered 611 frames / 312,561 complex
pairs with zero CRC, sequence, sample-index, gap/drop, device-drop, or abandoned
work events; the stream rate was about 245.0 kB/s payload. The S3 returned to
radio-off, and COM24's fixed-profile ESP8266 source was verified radio/gate-off
before and after. COM16 was temporarily installed with the safe-RX image app-only
and restored to its original WiDAC app with verification. No source-on event or
RF comparison occurred, and the receiver samples remain uncalibrated. See the
[source-off receipt](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/source-off-2500ms/source-off-iqs-2500ms-receipt.json),
[raw stream](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/source-off-2500ms/com16-iqs-8b_125ksps_baud2000000.iqs), and
[run report](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/source-off-2500ms/com16-iqs-baud2000000-experiment.json).
The exact pilot runner's COM16 receiver-only mode also passed a physical 2.5 s
smoke, preserving per-frame host timestamps and the full parsed frame metadata.
Its first invocation rejected late boot-console text before RX; a bounded
startup drain fixed framing, and the following run passed with 611 frames,
312,560 pairs, zero loss, and restored COM16/COM24 safe-off states. This was a
historical runner smoke; the later V3 source-on outcome and its formal
INCONCLUSIVE timing disposition are recorded below.
See the [runner-smoke receipt](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/source-off-runner-smoke-2/receiver-only-smoke-receipt.json).

## Cross-family source pilot and timing-model failure — 2026-11-30

The 4.5 s source-off admission capture passed first. The one authorized V3
source-on run then completed five 30 ms COM24 source windows while COM16
captured 1,099 IQS frames / 562,591 complex pairs. IQS CRC, sequence, index,
flags, gaps, and device-drop checks passed, as did each source stop/gate
readback. COM16 was restored app-only to the known WiDAC image and verified
radio-uninitialized/off; COM24 finished with radio/gate off.

V3 is **INCONCLUSIVE for source attribution** because its preregistered host
completion-time mapping is physically invalid: 818/1,098 COM16 host receipt
gaps are shorter than a nominal 4.096 ms frame. A separate source-off capture
on COM27 independently found 815/1,098 such gaps with a continuous sample-index
timeline. The host times mark USB/Windows delivery and cannot be used as
per-frame sample timestamps; a constant lag cannot resolve inferred interval
overlap. The preliminary +19.34 dB arithmetic and two distinct post-hoc
sample-index sensitivities are non-confirmatory only. These findings do not
locate the buffering stage and do not establish a source-attribution effect.

- [V3 disposition and origin sensitivities](cross-family-iqs-source-on-20261130.md)
- [V3 timing audit](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/runs/authorized-pilot-v3-20261130T061238Z/paired-analysis-v3-timing-audit-final.json)
- [COM27 timing receipt](../evidence/physical/auxiliary/s3-rabbit-hole-20261130/com27-iqs-timestamp-replication/com27-timing-receipt.json)
- [COM27 reproduction note](../evidence/physical/auxiliary/s3-rabbit-hole-20261130/com27-iqs-timestamp-replication/COM27-TIMING-NOTE.md)
- [V4 sample-index preregistration draft](../evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/preregistration-v4-draft.json)

The V4 draft switches to a contiguous sample-index timeline and one fixed
capture-origin uncertainty grid. It is offline only and remains Draft/HOLD;
the V3 authorization permits no further source starts.

The separate [IQS host-timing source audit](s3-iqs-host-timing-path-20261130.md)
explains why the host completion clock cannot be used as a frame sample clock,
how the 16 KiB whole-frame queue and native USB Serial/JTAG pump behave in the
pinned source, and which receive-only telemetry would distinguish queue service
from downstream delivery stalls. The separate [telemetry design](s3-iqs-transport-telemetry-design-20261130.md)
fixes a bounded 16-byte event format and defines the checks needed before a
receive-only run; none of that instrumentation has been built or measured. This
does not change V3's INCONCLUSIVE result.
