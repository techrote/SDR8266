# RX 0.2.3 radio-off call: source audit

**Status: source inspection and disassembly, not a physical timing result.**

The pinned RX 0.2.3 firmware was built with ESP8266 Arduino core 3.1.2 and
platform 4.2.1. Its build receipt records image SHA-256
`E6B5AA74F455CA9056CB10F7FA791D1764F308C01B623780255752094C487E88` and
`target_execution: NOT_RUN`.

In [`rawreg023_main.cpp`](../../specimens/rx023/src/rawreg023_main.cpp),
`radioOff()` conditionally applies the configured PLL offset and waits 20 ms
only when the offset is nonzero. The frozen capture profile uses offset zero,
so that branch should be skipped. The function then restores receiver AGC,
calls `WiFi.mode(WIFI_OFF)`, calls `WiFi.forceSleepBegin()`, delays 3 ms, and
reads the SDK opmode. The firmware records CCOUNT immediately before and after
the full call. The measurement therefore includes AGC restoration, the Wi-Fi
mode transition, forced modem sleep, the explicit delays, and the final read.

The linked ELF disassembly in the local build output resolves the call path to
`radioOff()` at `0x40201180`, with calls to `restoreRxAgc()` at `0x40201068`,
`WiFi.mode()` at `0x40202b8c`, and `WiFi.forceSleepBegin()` at `0x40202cb4`.
These are build-local addresses, not stable SDK ABI values.

The matching upstream 3.1.2 implementation shows that `WiFi.mode()` waits for
the opmode change asynchronously when yielding is allowed, polling at 100 ms
intervals with a 1 s timeout. `forceSleepBegin()` calls `mode(WIFI_OFF)`,
configures forced modem sleep, yields around the FPM calls, then waits 10 ms.
The upstream low-power example also documents a 10 ms delay for reliable modem
sleep entry. These source details make a substantial `radioOff()` interval
plausible, but they do not predict the timing of this specimen or identify the
time spent in each nested call.

The one-shot plan measures the complete `radioOff()` interval against the
receiver-local CCOUNT span from the timestamped final IQ sample through
firmware cleanup to the pre-header marker. The final IQ timestamp is copied
from the last decimation sample before estimator disable and averaging;
`pre_header` follows `radioOff()` and frame-count calculations, immediately
before `RX_BEGIN_RAWREG`. The ratio is therefore a share of post-final-sample
firmware cleanup, not the fraction of host command-to-`RX_BEGIN` latency.
It cannot isolate nested software calls, prove that this path caused the
earlier 0.2.2 host-gate failure, synchronize with host time, or calibrate
RF/sample timing. Because the source already contains explicit local delays,
the majority category may have low discriminatory value; report the three
subintervals and keep the result descriptive for this one receiver/session.

## Sources

- Local firmware: [`specimens/rx023/src/rawreg023_main.cpp`](../../specimens/rx023/src/rawreg023_main.cpp).
- Local clean-source build: [`rx-iqest-raw-register-0.2.3 build receipt`](../../evidence/build/rx-iqest-raw-register-0.2.3-160mhz-diagnostic.json).
- Upstream 3.1.2 asynchronous mode change: [ESP8266WiFiGeneric.cpp, `mode()`](https://github.com/esp8266/Arduino/blob/3.1.2/libraries/ESP8266WiFi/src/ESP8266WiFiGeneric.cpp#L2611-L2684).
- Upstream 3.1.2 forced modem sleep: [ESP8266WiFiGeneric.cpp, `forceSleepBegin()`](https://github.com/esp8266/Arduino/blob/3.1.2/libraries/ESP8266WiFi/src/ESP8266WiFiGeneric.cpp#L2784-L2828).
- Upstream 3.1.2 example: [LowPowerDemo, forced modem sleep](https://github.com/esp8266/Arduino/blob/3.1.2/libraries/esp8266/examples/LowPowerDemo/README.md#L258-L272).
