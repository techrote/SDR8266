# Bounded ESP8266 fixed-waveform specimen — latest build 0.1.21

This independent ESP8266 candidate keeps its radio off at reset. Physical
operation requires an explicit arm command and one explicit start command. It
supports a fixed four-pulse 2412 MHz toneburst (`TX START`), one fixed
gated OOK frame (`TX START ASK_FRAME`), and a two-level amplitude-keyed frame
(`TX START ASK_LEVEL_FRAME`) using previously characterized ASK scale codes 32
and 63. The ASK mode has three named, immutable frame profiles. Profiles 1
and 2 use explicit commands `TX START ASK_LEVEL_FRAME PROFILE 1` and
`TX START ASK_LEVEL_FRAME PROFILE 2`. No command accepts arbitrary bytes,
frequency, tone code, ASK level, or waveform.

The fixed frame profiles are:

| Profile ID | Command | Bytes | Sequence | Payload |
|---:|---|---|---:|---:|
| 0 | `TX START ASK_LEVEL_FRAME` | `55 d3 01 a5 f5` | `01` | `a5` |
| 1 | `TX START ASK_LEVEL_FRAME PROFILE 1` | `55 d3 02 3c 0c` | `02` | `3c` |
| 2 | `TX START ASK_LEVEL_FRAME PROFILE 2` | `55 d3 03 96 46` | `03` | `96` |

Each contains an alternating preamble, sync byte, fixed sequence and payload,
and CRC-8/ATM over the sync, sequence and payload. All send 40 bits at
33.33 bit/s for 1.2 s, with each symbol held for 30 ms. The fixed OOK frame
remains profile 0 only.
Logic 1 opens the tone gate at digital ASK code 63; logic 0 closes the gate.
These register inputs are experimental settings, not calibrated RF power or
dBm.

All modes use channel 1, tone code 0, and fixed APWR input code 32. The tone
burst uses ASK code 63; the gated frame uses ASK63 on and tone-gate off for
spaces; the amplitude-keyed frame uses ASK32 for marks and ASK63 for spaces,
with the gate enabled in both states. APWR and ASK remain uncalibrated controls,
not power values.

For controlled PLL research the operator may arm with
`TX ARM LOW_POWER_ISM_2412 OFFSET <units>`, where the signed value is bounded
to -12..12 steps of 1/1024 MHz (976.5625 Hz). The default arm command keeps the
channel-center LO. The offset is applied only after channel 1 is selected and
before the explicit start; TX remains disabled at boot and while armed. On
stop or timeout the firmware issues a return to channel center before Wi-Fi
shutdown. The PHY function has no frequency readback, so this offset is a
requested setting, not a measured carrier frequency.

The transmitter changes the digital scale field or tone gate in tone slot
`0x600005B8` at each 30 ms symbol boundary and verifies the readback. A main-loop
symbol update more than 500 us late aborts the frame. A 1,400 ms ESP8266 SDK timer
callback independently clears the tone gate if the loop stalls. The callback is
not a separately verified hardware timer. Frame completion turns the radio off
automatically. The five-second arm expires, and `TX STOP` / `TX ESTOP` request
the same early shutdown sequence.

The four-pulse toneburst retains its separate 100 ms hard stop.

TX 0.1.17 added the read-only `TX GATE?` query. TX 0.1.18 adds the explicit
`TX START RAWBURST_WINDOW` command for finite raw-I/Q receiver experiments.
It opens one 30 ms tone-gate pulse with an independent 100 ms SDK gate deadline;
startup remains radio-off and the command requires the ordinary explicit arm.
The compact `TG <tx-active> <gate-readback> <pulse-index> <remaining-us>`
response reads the tone-gate register and reports the remaining pulse time.
The host requires an active gate and at least 2.5 ms of conservative remaining
margin after the status response before requesting CAP20. A failed check sends
the existing source emergency stop. This reports the measured register state
at the query moment and host event timing; it does not timestamp the receiver's
exact internal sample trigger.

## TX 0.1.19 one-symbol OOK source telemetry

TX 0.1.19 extends `TX GATE?` for an active fixed OOK frame. The `TG` response
reports transmitter-active state, tone-gate readback, current frame-symbol
index, remaining symbol time and ASK-scale readback. Firmware also includes
frame bits started, symbol-update count, maximum symbol lateness, previous gate
state, and shutdown/readback outcomes in the stop response. Symbol updates more
than 500 microseconds late abort the frame; this is firmware control logic, not
a physical timing qualification.

The rawburst [Python host API](../../python/sdr8266/rawburst_capture.py) uses
this telemetry to check only profile 0's first off/on symbol before requesting
CAP20. It sends `TX STOP` after the receiver's `DATA` header and before reading
the binary capture payload, then checks source stop, capture integrity and
shutdown/restore states. The 2026-11-29 preregistered scan completed 96/96
captures and 48 paired observations with capture, gate, source-stop and
recovery checks passing. Its primary centered-RMS metric found 6/12 positive
pairs at each requested +6 setting versus 10/12 required, so source correlation
is **NOT ESTABLISHED / INCONCLUSIVE**. See the [preregistration](../../evidence/physical/rx/rawburst-ook-source-correlation-preregistration-20261129T2033Z.json),
[run](../../evidence/physical/rx/rawburst-ook-source-correlation-20261129T2034Z/scan-run.json),
[corrected analysis](../../evidence/physical/rx/rawburst-ook-source-correlation-20261129T2034Z/scan-analysis-corrected.json),
and [RX report](../../docs/RX-PHYSICAL-TEST.md#tx-0119-one-symbol-ook-source-correlation-scan--2026-11-29-2033-2040-utc).

The [0.1.19 build receipt](../../evidence/build/tx-fixed-2412-0.1.19.json)
identifies the 289,824-byte image with SHA-256
`D71C33AE23C87911C0C84B47AEC922581558D70259508557EF1AD00F26AAD101`; the
tracked [image](../../dist/tx-0.1.19/sdr8266-tx-fixed-2412-0.1.19.bin) and
[image checksum manifest](../../dist/tx-0.1.19/SHA256SUMS.txt) are available.
Board A's [post-scan status](../../evidence/physical/tx/board-a-post-ook-scan-20261129T2040Z.json)
reports radio off with shutdown checks passing. The [distribution checksum
manifest](../../dist/SHA256SUMS.txt) lists the packaged images.

The host decoder searches a bounded symbol-clock range, requires the fixed
preamble, allows at most one measured sync-bit error, and then validates the
selected profile's sequence, payload and CRC before reporting a frame pass.
The `tx-ask-link --frame-id {0,1,2}` option selects only those fixed
profiles; nonzero IDs require firmware 0.1.16. Run deterministic
synthetic qualification with `python tools/qualify_ask_frame.py`; it uses no
radio hardware. The physical experiment is available through
`python tools/sdr8266.py tx-ask-link` and captures finite IQ_EST data from the
other ESP8266 after receiver preparation. It records transport integrity,
source stop checks, raw CF32 capture, and the frame decode separately. A
successful decode qualifies only that short two-board setup and frame; it does
not establish general-purpose digital communication or continuous streaming.

Firmware reports `radio=off` only when tone-gate readback, PBUS teardown,
manual-mode readback, and Wi-Fi mode-off readback pass. It reports that the ROM
TX-clock disable call was issued, while explicitly stating that TX-clock
readback is unavailable. These are firmware shutdown checks, not an independent
measurement of RF output. No EIRP, occupied-bandwidth, spectral-mask, or
regulatory-compliance result is claimed.

The implementation reconstructs the limited internal tone method described
by [SP8ESA at commit a5bc0f3](https://github.com/SP8ESA/ESP8266_2.4GHz_SSB_TRX/tree/a5bc0f3dcf3f2ef9fabe61e0bdf4ad8158166b3e),
which credits [kaboom748/esp8266_WLAN_PHY at commit 33fd145](https://github.com/kaboom748/esp8266_WLAN_PHY/tree/33fd145925a4af96e07f564f547e9b05fd23a26f).
The upstream code modulates the digital scale field with the gate enabled. Its
ASK reference includes bench-tested register sets; those measurements do not
transfer to these boards and are not used as RF power values here. No upstream
firmware, binary, or audio is copied into this specimen.

Build with the pinned ESP8266 platform and core using `pio run` from this
directory. The fixed configuration is intended only for brief, supervised
functional tests in the authorized 2.4 GHz ISM scope. No custom RF mode runs at
startup.

## TX 0.1.21 ARM-state telemetry

Build this profile with `pio run -e fixed2412armreadback`. It retains the
selector reporting from 0.1.20 and adds an ARM-state receipt. Immediately after
the ARM path calls `rom_set_txclk_en(0)`, it records the disable call as issued,
reads the tone register `0x600005B8`, and reports the full register value plus
the gate-off bit in the `TX_ARMED` acknowledgement. `INFO` carries the most
recent ARM-time register snapshot and marks whether a snapshot exists.

The target explicitly reports `tx_clock_readback_available=false`. The existing
`tx_clock_readback=false` field remains a compatibility placeholder for
unavailable readback; it is not a measured clock state. Gate-register readback
is independent and does not establish that the ROM TX clock is disabled or
measure RF output.

The pinned target build is recorded in
[`evidence/build/tx-fixed-2412-armreadback-0.1.21.json`](../../evidence/build/tx-fixed-2412-armreadback-0.1.21.json).
The image is
[`sdr8266-tx-fixed-2412-armreadback-0.1.21.bin`](../../dist/tx-armreadback-0.1.21/sdr8266-tx-fixed-2412-armreadback-0.1.21.bin),
SHA-256 `21C74452627063A7196C37582053A726B266EC0D7051A0D337C2CAAFC0302E6B`.
It is a built, image-validated artifact and has not been flashed or run on a
board.
