# RX IQ_EST specimen (candidate, 0.1.4)

This independent, receive-only candidate reconstructs the documented ESP8266
IQ estimator path. It is not a raw ADC FIFO. The capture represents a windowed
complex mean near the selected Wi-Fi channel's LO. It does not claim wideband
40 MS/s output, calibrated amplitude, continuous acquisition or physical RX
qualification.

## Pinned build

- PlatformIO Espressif 8266 `4.2.1`
- Arduino ESP8266 core `3.1.2` (`framework-arduinoespressif8266@3.30102.0`)
- `esp12e` 4 MiB board profile, 80 MHz CPU, 40 MHz flash clock, DOUT
- Serial `115200 8N1`, protocol v1, maximum finite capture 4096 samples
- Sample window `2^k` internal ADC conversions, with `k=8..12`
- Build receipt: [`evidence/build/rx-iqest-0.1.4.json`](../../evidence/build/rx-iqest-0.1.4.json)

Build with `pio run` from this directory. This specimen remains independent
from the foundation diagnostic. Flashing/executing its RX command requires the
same identified-board and verified-backup discipline.

## Startup and physical capture gate

Boot disables the Wi-Fi interface and requests PHY sleep. RX 0.1.4 records the
SDK mode and helper results separately; the SDK opmode readback decides whether
the software radio state is off. No RX starts at boot.
There are no TX routines, Wi-Fi association, scans, or packet operations. A
finite receiver capture requires the explicit commands `RX ARM OWNED_FIXTURE`
then `RX CAPTURE <channel 1..13> <samples 64..4096> <k 8..12>` within 15 s.
The operator must use an authorized owner-controlled RF source. This specimen
must not be used to capture ambient third-party communications.

The ARM text is an operator checkpoint, not a technical proof of source identity.
The host tool requires a nonempty source label and keeps exact identity/source
metadata in the capture receipt. Earlier RX 0.1.1 finite captures using the
bounded owner-controlled standard-Wi-Fi fixture passed on both campaign boards
at 9,439.528 IQ_EST results/s for `k=12`; see
[`RX-PHYSICAL-TEST.md`](../../docs/RX-PHYSICAL-TEST.md). This result qualifies
finite acquisition and framing only. Source attribution, calibrated sensitivity,
absolute RF level, wideband performance and continuous streaming remain
unqualified.

RX 0.1.3 was physically exercised in a two-board response screen using the
campaign's own bounded channel-13 beacon fixture. Both boards delivered all
planned finite frames at 9,365.488 results/s for `k=12` with no CRC errors or
sequence gaps. Signal-specific channel response remains inconclusive; see the
pair receipts and limitations in [`RX-PHYSICAL-TEST.md`](../../docs/RX-PHYSICAL-TEST.md).

## Sample meaning and wire format

The implementation binds ROM `rom_iq_est_enable/disable` and reads the I/Q sum
registers. It sign-extends and right-shifts each sum by `k`, yielding signed
16-bit estimator codes with the reported x64 window-mean scale. These are
relative integer codes, not calibrated volts, dBm or sensitivity. RX 0.1.4 also
records the raw 32-bit E4 value every fourth estimator result, limiting the new
static buffer to 4 KiB while preserving 4,096 I/Q results per capture. Each
64-result block is sent as a paired kind-2 I/Q frame and kind-3 E4 frame, with
adjacent sequence numbers and the same first-sample header timestamp. Host
tooling validates pairing and stride, then writes the E4 vector to a
little-endian `e4u32` file with its own hash and sidecar. The series cadence is
derived from the paired I/Q cycle counters; E4 remains an uncalibrated register
statistic, not a power measurement.

The two-board physical captures observed exactly 8,475 CPU cycles per IQ_EST
result and 9,439.528 results/s at `k=12` on both boards; the 8,512-byte framed
block arrived at approximately 92.13 kbit/s with no observed gaps or CRC
errors. These finite owned-source captures do not qualify calibrated noise,
DC, image response, frequency stability, source-specific detection, continuous
acquisition or continuous host goodput. The reported upstream 40 MS/s internal
ADC rate and approximate 35.7 k complex results/s at `k=10` remain EXTERNAL
findings and must not be conflated with the measured IQ_EST output cadence.
