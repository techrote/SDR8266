# Bounded ESP8266 fixed-waveform specimen 0.1.8

This independent ESP8266 candidate keeps its radio off at reset. Physical
operation requires an explicit arm command and one explicit start command. It
supports a fixed four-pulse 2412 MHz toneburst (`TX START`) and one fixed
gated OOK frame (`TX START ASK_FRAME`). Neither mode accepts an
arbitrary frequency, tone code, ASK level, payload, or waveform.

The OOK frame is `55 d3 01 a5 f5`: an alternating preamble, sync byte, fixed
sequence, fixed payload byte, and CRC-8/ATM over the sync, sequence, and payload.
It sends 40 bits at 33.33 bit/s for 1.2 s, with each symbol held for 30 ms.
Logic 1 opens the tone gate at digital ASK code 127 (the maximum documented
attenuation setting); logic 0 closes the gate. This lowers the active digital
scale relative to the earlier ASK70 profile and makes the symbol states fully
on/off. These register inputs are experimental settings, not calibrated RF
power or dBm.

Both modes use channel 1, tone code 0, and fixed APWR input code 127. The tone
burst uses ASK code 63; the frame uses ASK127 on and tone-gate off for spaces. The APWR and
ASK values are undocumented or empirical firmware inputs here, not calibrated
output-power values. APWR 127 was used in the earlier empirical setup after both
APWR 0 and 127 attempts at 500 bit/s failed to show a decoded symbol envelope
on the peer IQ_EST capture. The upstream 100 bit/s raw-data result used three
bits per ASK symbol held for 30 ms. This binary test sends one bit per 30 ms
symbol, or about 33.33 raw bit/s; the earlier ASK attempts are retained.

The transmitter changes the digital scale field or tone gate in tone slot
`0x600005B8` at each 30 ms symbol boundary and verifies the readback. A main-loop
symbol update more than 500 us late aborts the frame. A 1,400 ms ESP8266 SDK timer
callback independently clears the tone gate if the loop stalls. The callback is
not a separately verified hardware timer. Frame completion turns the radio off
automatically. The five-second arm expires, and `TX STOP` / `TX ESTOP` request
the same early shutdown sequence.

The four-pulse toneburst retains its separate 100 ms hard stop.

The host decoder searches a bounded symbol-clock range, requires the fixed
preamble and sync, and validates the fixed payload and CRC. Run deterministic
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
