# Bounded ESP8266 internal test-tone specimen 0.1.1

This independent candidate uses the ESP8266 internal test-tone path for one
fixed, gated burst pattern. It is radio-off at reset and does not transmit
unless an operator sends both `TX ARM LOW_POWER_ISM_2412` and `TX START`.
There is no arbitrary frequency, tone-code, amplitude or waveform interface.

The candidate fixes channel 1 / 2412 MHz, tone code 0, APWR input code 0 and
ASK 63 (the maximum digital attenuation code in the reconstructed API). It
emits four 10 ms tone gates separated by three 10 ms gaps. The normal loop
ends the pattern in about 70–80 ms. A 100 ms ESP8266 SDK timer callback clears
the tone-gate register if the loop is delayed; this is not a separately
verified hardware timer or a guaranteed deadline if interrupts/system work
are blocked. The main loop then requests TX-clock, PBUS-path and Wi-Fi
shutdown. The arm expires after 5 seconds. Reset starts with the tone gate
cleared, the TX-clock disable call issued, and Wi-Fi mode checked as off.
`TX STOP` and `TX ESTOP` run the same shutdown sequence early.

Firmware reports `radio=off` only when gate-clear readback, completed PBUS
teardown commands, manual-mode readback and Wi-Fi mode-off readback pass. It
also reports that the ROM TX-clock disable call was issued, while explicitly
reporting that TX-clock readback is unavailable. These are firmware shutdown
checks, not an external measurement of RF output.

These controls provide a bounded fail-closed software path, not a calibrated
power control. APWR
and ASK codes are undocumented hardware settings, not dBm. The SP8ESA project
reports a nominal ASK attenuation step, while the current upstream PHY notes
warn that APWR is not a simple monotonic output-power control. No EIRP,
occupied-bandwidth, spectral-mask or regulatory-compliance result is claimed.
The physical test uses one owner-controlled receiver board only for functional
and relative signal comparison.

The implementation reconstructs the limited internal tone method described
by [SP8ESA at commit a5bc0f3](https://github.com/SP8ESA/ESP8266_2.4GHz_SSB_TRX/tree/a5bc0f3dcf3f2ef9fabe61e0bdf4ad8158166b3e),
which credits [kaboom748/esp8266_WLAN_PHY at commit 33fd145](https://github.com/kaboom748/esp8266_WLAN_PHY/tree/33fd145925a4af96e07f564f547e9b05fd23a26f).
No upstream firmware, binary or audio is copied into this specimen.

Build using the pinned ESP8266 platform/core with `pio run` from this
directory. The fixed configuration is only intended for brief, supervised
functional tests within the owner's low-power 2.4 GHz ISM scope. The host
`tx-active-estop` command queues ESTOP immediately after the fixed START and
records whether firmware observed both active TX state and an asserted tone
gate before the shutdown checks completed.
