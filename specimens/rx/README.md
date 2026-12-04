# RX IQ_EST specimen (profiles 0.1.16 at 80 MHz, 0.1.17 at 160 MHz)

`platformio.ini` and the matching build receipts identify the current build
profiles. The version-specific notes below preserve historical experiments
and may describe earlier candidate versions; use the exact image and receipt
admitted by each physical plan rather than this narrative as firmware
provenance.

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
- Optional 4:1 or 16:1 box-average decimation before storing finite output samples
- Build receipt: [`evidence/build/rx-iqest-0.1.12.json`](../../evidence/build/rx-iqest-0.1.12.json)
- Image: 285,312 bytes, SHA-256 `392F86DA7E6B07542AD13E6AF99C0FD4D34EEE2A29601D8B4D6D1C7DFBC115FB` ([download](../../dist/sdr8266-rx-iqest-0.1.12.bin)).

RX 0.1.12 selects ROM IQ_EST mode 1 through `rom_iq_est_enable(1, n)` and
reports `iq_estimator_mode=1` in `INFO` and capture metadata. The preceding
0.1.11 specimen used mode 0 and remains available as a comparison image.
Upstream reports a small SNR improvement in one mode but does not establish
what the mode bit selects; this candidate tests that claim on the supplied
boards without treating it as a guaranteed improvement.

Five matched profile-0 ASK captures per mode produced 5/5 E4 frame decodes and
0/5 CF32-magnitude decodes in both modes. Mode 1's post-hoc known-bit statistic
was closer to separation on average, but remained near chance and was not an
independent decode; the comparative result is INCONCLUSIVE for a mode-1
receiver benefit. Board A was returned to the mode-0 RX 0.1.11 build after the
test. See the [RX physical report](../../docs/RX-PHYSICAL-TEST.md).

Build with `pio run` from this directory. This specimen remains independent
from the foundation diagnostic. Flashing/executing its RX command requires the
same identified-board and verified-backup discipline.

## Startup and physical capture gate

Boot disables the Wi-Fi interface and requests PHY sleep. RX 0.1.8 records the
SDK mode and helper results separately; the SDK opmode readback decides whether
the software radio state is off. No RX starts at boot.
There are no TX routines, Wi-Fi association, scans, or packet operations. A
finite receiver capture requires an explicit `RX PREPARE` or
`RX ARM OWNED_FIXTURE` followed by `RX CAPTURE <channel 1..13> <samples
64..4096> <k 8..12> [pll_offset_units -12..12]` within 15 s.
For a longer finite acquisition with the same bounded buffers, use
`RX CAPTURE_DECIMATED <channel 1..13> <output samples 64..4096> <k 8..12>
<4|16> [pll_offset_units -12..12]`.
That mode averages adjacent IQ_EST windows and reports both the decimated
output count and raw acquisition count. It lowers the delivered sample rate
and increases the capture duration by the selected factor; the result is still
a finite IQ_EST stream, not a raw ADC stream.
The optional signed PLL offset is applied only after the Wi-Fi channel has
been selected and the receiver has been prepared. Its integer unit is
1/1024 MHz (976.5625 Hz); this firmware bounds requests to ±12 units. The
`RX_BEGIN` receipt records the requested step. The PLL API has no readback, so
the field is configuration metadata rather than a measured LO frequency. A
nonzero offset is returned to channel center before the receiver is shut down.
The operator must use an authorized owner-controlled RF source. This specimen
must not be used to capture ambient third-party communications.

Each explicit receive preparation temporarily selects fixed gain RF=0/VGA=0 in
PBUS debug mode while keeping RX enabled. It
checks both PBUS gain readbacks before acknowledging preparation, then restores
AGC through `rom_pbus_workmode()` before disabling Wi-Fi. A failed gain or AGC
readback makes preparation or shutdown fail closed. The selected profile is an
experimental fixed setting, not a calibrated gain value or a default ESP8266
radio API. RF=0/VGA=5 was physically tried but saturated the E4 estimator near
6.53 million raw codes during a finite frame and did not expose ASK symbols;
VGA=0 is the minimum-baseband-gain follow-up. The gain-control method is based
on the MIT-licensed upstream SP8ESA receiver code at
commit `a5bc0f3dcf3f2ef9fabe61e0bdf4ad8158166b3e`; our firmware independently
implements only the bounded gain selection and restoration needed here.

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

RX 0.1.11 adds an opt-in fourth frame kind with four raw words read from
`0x60000580..0x6000058C` once per eight output IQ_EST records. The capture
command is `RX CAPTURE_MOMENTS <channel> <samples> <k> [pll_offset_units]`
or its `RX CAPTURE_MOMENTS_DECIMATED ... <4|16>` form. Host tooling requests
this only when explicitly enabled with `--capture-moments`; normal IQ/E4
captures keep their prior wire layout. The raw sidecar is `.rxmom4u32`, has a
SHA-256 receipt and records its alignment with the paired IQ stream. Register
field meaning and units are **not verified** on this board, so these words
must be treated as uninterpreted. They are not calibrated power, voltage or
complex samples. The bounded sidecar buffer supports up to 2,048 IQ_EST output
records to preserve ESP8266 runtime heap; ordinary IQ/E4 captures still allow
4,096 results.

The implementation binds ROM `rom_iq_est_enable/disable` and reads the I/Q sum
registers. It sign-extends and right-shifts each sum by `k`, yielding signed
16-bit estimator codes with the reported x64 window-mean scale. In decimated
mode it averages four or sixteen consecutive window means and E4 readings per output
record. These are relative integer codes, not calibrated volts, dBm or
sensitivity. RX 0.1.8 stores the mean of the selected number of raw E4 register readings every
fourth output result and declares that averaging in the sidecar metadata,
retaining the fixed 4,096-record I/Q buffer. Each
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
