// Bounded ESP8266 internal test-tone experiments, off at reset.
// Method provenance: upstream SP8ESA/ESP8266_2.4GHz_SSB_TRX at a5bc0f3
// describes the internal test-tone register and ROM TX controls; its PHY
// sequence is based on kaboom748/esp8266_WLAN_PHY at 33fd145 (MIT). This
// specimen independently implements a fixed toneburst, finite gated OOK frame,
// and finite two-level ASK frame using the tone slot's digital scale field.

#include <Arduino.h>
#include <ESP8266WiFi.h>
#include <Ticker.h>
#include <user_interface.h>

extern "C" void set_rf_freq_offset(int xtal, int mhz, int off);
extern "C" uint8_t chip6_phy_init_ctrl[];

#ifndef SDR_FIRMWARE_VERSION
#define SDR_FIRMWARE_VERSION "dev"
#endif
#ifndef SDR_REPORT_PHY_XTAL_SELECTOR
#define SDR_REPORT_PHY_XTAL_SELECTOR 0
#endif
#ifndef SDR_REPORT_ARM_READBACK
#define SDR_REPORT_ARM_READBACK 0
#endif
#ifndef SDR_REPORT_TONEBURST_TIMING
#define SDR_REPORT_TONEBURST_TIMING 0
#endif

namespace {
constexpr uint8_t kChannel = 1;
constexpr uint16_t kCenterMHz = 2412;
constexpr uint16_t kToneCode = 0;
constexpr uint8_t kAsk = 63;
constexpr int32_t kMaxPllOffsetUnits = 12;
// Raw starting controls from the upstream fixed-tone bench example. These
// codes are not calibrated RF power; any output-level claim needs an RF meter.
constexpr uint8_t kAnalogScaleCode = 32;
constexpr uint8_t kPulseCount = 4;
constexpr uint16_t kPulseMs = 10;
constexpr uint32_t kPulseUs = static_cast<uint32_t>(kPulseMs) * 1000u;
constexpr uint16_t kGapMs = 10;
constexpr uint16_t kRawburstWindowMs = 30;
constexpr uint32_t kRawburstWindowUs = static_cast<uint32_t>(kRawburstWindowMs) * 1000u;
constexpr uint16_t kToneburstHardDeadlineMs = 100;
#if SDR_REPORT_TONEBURST_TIMING
constexpr uint8_t kToneburstExpectedEdgeCount = kPulseCount * 2u;
constexpr uint32_t kToneburstPulsePeriodUs =
    kPulseUs + static_cast<uint32_t>(kGapMs) * 1000u;
constexpr uint32_t kToneburstMaxScheduleLatenessUs = 2000u;
constexpr uint32_t kToneburstExpectedEdgeOffsetsUs[kToneburstExpectedEdgeCount] = {
    0u, kPulseUs, kToneburstPulsePeriodUs,
    kToneburstPulsePeriodUs + kPulseUs,
    2u * kToneburstPulsePeriodUs,
    2u * kToneburstPulsePeriodUs + kPulseUs,
    3u * kToneburstPulsePeriodUs,
    3u * kToneburstPulsePeriodUs + kPulseUs,
};
constexpr bool kToneburstExpectedGateStates[kToneburstExpectedEdgeCount] = {
    true, false, true, false, true, false, true, false,
};
static_assert(kToneburstExpectedEdgeCount == 8u,
              "four-pulse toneburst trace requires eight gate edges");
#endif
constexpr uint16_t kAskFrameHardDeadlineMs = 1400;
constexpr uint16_t kAskSymbolMs = 30;
constexpr uint32_t kAskSymbolUs = static_cast<uint32_t>(kAskSymbolMs) * 1000u;
constexpr uint32_t kAskFrameDurationUs = 1200000u;
constexpr uint32_t kMaxAskSymbolLatenessUs = 500u;
constexpr uint8_t kAskFrameProfiles[][5] = {
    {0x55, 0xD3, 0x01, 0xA5, 0xF5},
    {0x55, 0xD3, 0x02, 0x3C, 0x0C},
    {0x55, 0xD3, 0x03, 0x96, 0x46},
};
constexpr uint8_t kAskFrameProfileCount = sizeof(kAskFrameProfiles) / sizeof(kAskFrameProfiles[0]);
constexpr uint8_t kAskFrameByteCount = sizeof(kAskFrameProfiles[0]);
constexpr uint8_t kAskFrameBitCount = kAskFrameByteCount * 8u;
constexpr uint8_t kAskMark = kAsk;
constexpr uint8_t kAskSpace = 128;  // sentinel: tone gate off
constexpr uint8_t kAskFrameLevelMark = 32;
constexpr uint8_t kAskFrameLevelSpace = 63;
constexpr uint16_t kPilotSymbolMs = 200;
constexpr uint32_t kPilotSymbolUs = static_cast<uint32_t>(kPilotSymbolMs) * 1000u;
constexpr uint8_t kPilotPattern10101010[] = {1, 0, 1, 0, 1, 0, 1, 0};
constexpr uint8_t kPilotPattern11001100[] = {1, 1, 0, 0, 1, 1, 0, 0};
constexpr uint8_t kPilotSymbolCount = sizeof(kPilotPattern10101010) / sizeof(kPilotPattern10101010[0]);
static_assert(sizeof(kPilotPattern11001100) / sizeof(kPilotPattern11001100[0]) == kPilotSymbolCount,
              "fixed pilot patterns must have equal lengths");
constexpr uint8_t kPilotAskMark = 32;
constexpr uint8_t kPilotAskSpace = 63;
constexpr uint32_t kPilotDurationUs = kPilotSymbolUs * kPilotSymbolCount;
constexpr uint16_t kPilotHardDeadlineMs = 1800;
constexpr uint32_t kMaxPilotSymbolLatenessUs = 5000u;
constexpr uint16_t kLongCodePilotSymbolMs = 100;
constexpr uint32_t kLongCodePilotSymbolUs = static_cast<uint32_t>(kLongCodePilotSymbolMs) * 1000u;
constexpr uint8_t kLongCodePilotPattern[] = {
    1, 0, 0, 0, 1, 1, 0, 1, 1, 1, 0, 1, 0, 1, 0, 0,
    0, 0, 1, 0, 0, 1, 0, 1, 1, 0, 0, 1, 1, 1, 1,
};
constexpr uint8_t kLongCodePilotSymbolCount = sizeof(kLongCodePilotPattern) / sizeof(kLongCodePilotPattern[0]);
constexpr char kLongCodePilotBits[] = "1000110111010100001001011001111";
static_assert(sizeof(kLongCodePilotBits) - 1u == kLongCodePilotSymbolCount,
              "long-code pilot bit string and symbol count must match");
constexpr uint32_t kLongCodePilotDurationUs = kLongCodePilotSymbolUs * kLongCodePilotSymbolCount;
constexpr uint16_t kLongCodePilotHardDeadlineMs = 3300;
constexpr uint32_t kMaxLongCodePilotSymbolLatenessUs = 5000u;
constexpr uint32_t kArmWindowMs = 5000;
constexpr uint32_t kGateMask = 0x00040000u;
constexpr uint32_t kKMask = 0x000003FFu;
constexpr uint32_t kScaleMask = 0x0003FC00u;
constexpr uint32_t kScaleShift = 10u;
constexpr uint32_t kTone1 = 0x600005B8u;
constexpr uint32_t kPbusCommand = 0x60000594u;
constexpr uint32_t kPbusStatus = 0x600005A0u;
constexpr uint32_t kRxControl = 0x60009B08u;
constexpr uint32_t kRxStopMask = 0x08000000u;
constexpr uint32_t kRomSetTxClock = 0x4000650Cu;
constexpr uint32_t kRomSetAnalogScale = 0x4000678Cu;

using SetTxClockFn = void (*)(int);
using SetAnalogScaleFn = uint8_t (*)(uint8_t);
SetTxClockFn setTxClock = reinterpret_cast<SetTxClockFn>(kRomSetTxClock);
SetAnalogScaleFn setAnalogScale = reinterpret_cast<SetAnalogScaleFn>(kRomSetAnalogScale);

Ticker sdkTimerGate;
volatile bool sdkTimerGateFired = false;
bool phyReady = false;
bool manualMode = false;
bool txPathActive = false;
bool txArmed = false;
bool txActive = false;
bool gateActive = false;
bool shutdownChecksPassed = false;
bool toneGateOffReadback = false;
bool pbusTeardownOk = true;
bool manualModeOffReadback = true;
bool wifiOffReadback = false;
bool wifiForceSleepCallOk = false;
bool txClockDisableIssued = false;
#if SDR_REPORT_ARM_READBACK
bool lastArmToneRegisterReadbackValid = false;
uint32_t lastArmToneRegisterReadback = 0;
bool lastArmToneGateOffReadback = false;
#endif
bool pulseOn = false;
uint8_t pulseIndex = 0;
uint8_t analogScaleReturnCode = 0;
uint32_t armDeadlineMs = 0;
uint32_t pulseDeadlineMs = 0;
uint32_t pulseStartedUs = 0;
uint32_t txStartedMs = 0;
#if SDR_REPORT_TONEBURST_TIMING
struct ToneburstEdge {
  uint32_t requestOffsetUs;
  uint32_t readbackOffsetUs;
  bool gateOn;
};
ToneburstEdge toneburstEdges[kToneburstExpectedEdgeCount] = {};
uint32_t toneburstEpochUs = 0;
uint32_t toneburstMaxLatenessUs = 0;
uint8_t toneburstEdgeCount = 0;
bool toneburstTraceOverflow = false;
#endif
int32_t txPllOffsetUnits = 0;
bool txPllOffsetRestoreIssued = false;
#if SDR_REPORT_PHY_XTAL_SELECTOR
uint8_t txPllXtalSelector = 0;
bool txPllXtalSelectorKnown = false;
#endif
enum class TxMode : uint8_t {
  kNone, kToneburst, kRawburstWindow, kOokFrame, kAskLevelFrame,
  kEnvelopePilot, kLongCodePilot
};
TxMode txMode = TxMode::kNone;
uint32_t askFrameStartedUs = 0;
uint32_t askFrameSymbolUpdates = 0;
uint32_t askFrameMaxSymbolLatenessUs = 0;
uint8_t askFrameBitIndex = 0;
uint8_t askFrameBitsStarted = 0;
uint8_t activeAskFrameProfileId = 0;
const uint8_t *activePilotPattern = kPilotPattern10101010;
const char *activePilotPatternBits = "10101010";

inline void memw() { __asm__ volatile("memw" ::: "memory"); }
inline uint32_t readRegister(uint32_t address) {
  return *reinterpret_cast<volatile uint32_t *>(address);
}
inline void writeRegister(uint32_t address, uint32_t value) {
  *reinterpret_cast<volatile uint32_t *>(address) = value;
}

bool applyTxPllOffset(int32_t offsetUnits) {
  const uint8_t xtalSelector = chip6_phy_init_ctrl[1];
  if (offsetUnits < -kMaxPllOffsetUnits || offsetUnits > kMaxPllOffsetUnits ||
      xtalSelector > 2u) {
    return false;
  }
#if SDR_REPORT_PHY_XTAL_SELECTOR
  txPllXtalSelector = xtalSelector;
  txPllXtalSelectorKnown = true;
#endif
  if (offsetUnits != 0) {
    set_rf_freq_offset(xtalSelector, kCenterMHz, static_cast<int>(offsetUnits));
    delay(20);
  }
  txPllOffsetUnits = offsetUnits;
  txPllOffsetRestoreIssued = false;
  return true;
}

inline uint8_t askCode(uint8_t ask) {
  return static_cast<uint8_t>(0u - ask);
}

inline bool askFrameBit(uint8_t index) {
  return ((kAskFrameProfiles[activeAskFrameProfileId][index / 8u]
           >> (7u - (index % 8u))) & 1u) != 0;
}

bool setGate(bool enabled) {
  if (!phyReady && enabled) return false;
  uint32_t value = readRegister(kTone1);
  value = (value & ~kGateMask) | (enabled ? kGateMask : 0u);
  writeRegister(kTone1, value);
  memw();
  gateActive = (readRegister(kTone1) & kGateMask) != 0;
  return gateActive == enabled;
}

#if SDR_REPORT_TONEBURST_TIMING
bool setToneburstGate(bool enabled, uint32_t &requestUs,
                      uint32_t &readbackUs) {
  requestUs = micros();
  if (!phyReady && enabled) {
    readbackUs = micros();
    return false;
  }
  uint32_t value = readRegister(kTone1);
  value = (value & ~kGateMask) | (enabled ? kGateMask : 0u);
  writeRegister(kTone1, value);
  memw();
  gateActive = (readRegister(kTone1) & kGateMask) != 0;
  readbackUs = micros();
  return gateActive == enabled;
}
#endif

#if SDR_REPORT_TONEBURST_TIMING
void resetToneburstTiming() {
  toneburstEpochUs = 0;
  toneburstMaxLatenessUs = 0;
  toneburstEdgeCount = 0;
  toneburstTraceOverflow = false;
  for (uint8_t i = 0; i < kToneburstExpectedEdgeCount; ++i) {
    toneburstEdges[i] = {};
  }
}

bool recordToneburstEdge(bool gateOn, uint32_t requestUs,
                         uint32_t readbackUs) {
  if (txMode != TxMode::kToneburst) return false;
  if (toneburstEdgeCount >= kToneburstExpectedEdgeCount) {
    toneburstTraceOverflow = true;
    return false;
  }
  const uint8_t edgeIndex = toneburstEdgeCount;
  const uint32_t requestOffsetUs = requestUs - toneburstEpochUs;
  const uint32_t readbackOffsetUs = readbackUs - toneburstEpochUs;
  const int32_t scheduleErrorUs =
      static_cast<int32_t>(readbackOffsetUs) -
      static_cast<int32_t>(kToneburstExpectedEdgeOffsetsUs[edgeIndex]);
  if (scheduleErrorUs > 0 &&
      static_cast<uint32_t>(scheduleErrorUs) > toneburstMaxLatenessUs) {
    toneburstMaxLatenessUs = static_cast<uint32_t>(scheduleErrorUs);
  }
  toneburstEdges[edgeIndex] = {
      requestOffsetUs, readbackOffsetUs, gateOn};
  ++toneburstEdgeCount;
  return scheduleErrorUs <= static_cast<int32_t>(kToneburstMaxScheduleLatenessUs);
}

bool toneburstTraceComplete() {
  if (toneburstTraceOverflow ||
      toneburstEdgeCount != kToneburstExpectedEdgeCount) return false;
  for (uint8_t i = 0; i < kToneburstExpectedEdgeCount; ++i) {
    if (toneburstEdges[i].gateOn != kToneburstExpectedGateStates[i]) return false;
  }
  return true;
}

void printToneburstTiming(bool radioOffOk) {
  Serial.printf("TX_BURST_TIMING clock=micros_gate_readback epoch_us=%08lX radio_off=%u "
                "trace_complete=%u edge_count=%u expected_count=%u overflow=%u "
                "max_lateness_us=%lu edges_us=",
                static_cast<unsigned long>(toneburstEpochUs),
                radioOffOk ? 1u : 0u, toneburstTraceComplete() ? 1u : 0u,
                toneburstEdgeCount, kToneburstExpectedEdgeCount,
                toneburstTraceOverflow ? 1u : 0u,
                static_cast<unsigned long>(toneburstMaxLatenessUs));
  if (toneburstEdgeCount == 0u) {
    Serial.print("none");
  } else {
    for (uint8_t i = 0; i < toneburstEdgeCount; ++i) {
      if (i != 0u) Serial.write(',');
      Serial.printf("%u:%lu:%lu", toneburstEdges[i].gateOn ? 1u : 0u,
                    static_cast<unsigned long>(toneburstEdges[i].requestOffsetUs),
                    static_cast<unsigned long>(toneburstEdges[i].readbackOffsetUs));
    }
  }
  Serial.println();
}
#endif

bool setAskLevel(uint8_t ask) {
  if (!phyReady) return false;
  uint32_t value = readRegister(kTone1);
  value = (value & ~(kScaleMask | kGateMask)) |
          (static_cast<uint32_t>(askCode(ask)) << kScaleShift) |
          kGateMask;
  writeRegister(kTone1, value);
  memw();
  const uint32_t actual = readRegister(kTone1);
  gateActive = (actual & kGateMask) != 0;
  const uint32_t expected = (static_cast<uint32_t>(askCode(ask)) << kScaleShift) | kGateMask;
  return (actual & (kScaleMask | kGateMask)) == expected;
}

bool setAskFrameBit(uint8_t index) {
  return askFrameBit(index) ? setAskLevel(kAskMark) : setGate(false);
}

bool setAskLevelFrameBit(uint8_t index) {
  return setAskLevel(askFrameBit(index) ? kAskFrameLevelMark : kAskFrameLevelSpace);
}

bool setEnvelopePilotSymbol(uint8_t index) {
  if (index >= kPilotSymbolCount) return false;
  // Keep the tone gate enabled and use supported digital ASK levels for both
  // states. The physical level difference remains uncalibrated.
  return setAskLevel(activePilotPattern[index] ? kPilotAskMark : kPilotAskSpace);
}

bool setLongCodePilotSymbol(uint8_t index) {
  if (index >= kLongCodePilotSymbolCount) return false;
  return setAskLevel(kLongCodePilotPattern[index] ? kPilotAskMark : kPilotAskSpace);
}

bool clearToneGate() {
  uint32_t value = readRegister(kTone1) & ~kGateMask;
  writeRegister(kTone1, value);
  memw();
  toneGateOffReadback = (readRegister(kTone1) & kGateMask) == 0;
  gateActive = !toneGateOffReadback;
  return toneGateOffReadback;
}

// Ticker runs in the ESP8266 system callback context. This callback only
// clears the hardware tone gate; the main loop then completes PHY teardown.
void hardGateOff() {
  clearToneGate();
  sdkTimerGateFired = true;
}

bool pbusWrite(uint8_t select, uint8_t bank, uint16_t value) {
  uint32_t command = readRegister(kPbusCommand);
  command &= 0xFFFF0001u;
  command |= static_cast<uint32_t>(bank & 3u) << 14;
  command |= static_cast<uint32_t>(value & 0x1FFu) << 5;
  command |= static_cast<uint32_t>(select & 7u) << 2;
  command |= 2u;
  writeRegister(kPbusCommand, command);
  memw();

  const uint32_t start = micros();
  while (readRegister(kPbusStatus) & 0x80000000u) {
    if (static_cast<uint32_t>(micros() - start) > 2500u) {
      command = readRegister(kPbusCommand) & ~2u;
      writeRegister(kPbusCommand, command);
      memw();
      return false;
    }
    delay(0);
  }
  command = readRegister(kPbusCommand) & ~2u;
  writeRegister(kPbusCommand, command);
  memw();
  return true;
}

bool enterManualMode() {
  uint32_t value = readRegister(kRxControl) | kRxStopMask;
  writeRegister(kRxControl, value);
  memw();
  value = readRegister(kPbusCommand) | 1u;
  writeRegister(kPbusCommand, value);
  memw();
  manualMode = true;
  return (readRegister(kRxControl) & kRxStopMask) != 0 &&
         (readRegister(kPbusCommand) & 1u) != 0;
}

bool leaveManualMode() {
  uint32_t value = readRegister(kPbusCommand) & ~1u;
  writeRegister(kPbusCommand, value);
  memw();
  value = readRegister(kRxControl) & ~kRxStopMask;
  writeRegister(kRxControl, value);
  memw();
  manualModeOffReadback = (readRegister(kPbusCommand) & 1u) == 0 &&
                          (readRegister(kRxControl) & kRxStopMask) == 0;
  manualMode = !manualModeOffReadback;
  return manualModeOffReadback;
}

bool txPathOn() {
  if (!pbusWrite(2, 1, 1)) return false;
  txPathActive = true;
  if (!pbusWrite(7, 1, 95)) return false;
  if (!pbusWrite(1, 1, 127)) return false;
  return pbusWrite(6, 1, 127);
}

bool txPathOff() {
  const bool a = pbusWrite(6, 1, 0);
  const bool b = pbusWrite(1, 1, 12);
  const bool c = pbusWrite(2, 1, 0);
  txPathActive = !(a && b && c);
  return !txPathActive;
}

bool programToneOff() {
  uint32_t value = readRegister(kTone1);
  value &= ~(kKMask | kScaleMask | kGateMask);
  value |= static_cast<uint32_t>(kToneCode) & kKMask;
  value |= static_cast<uint32_t>(askCode(kAsk)) << kScaleShift;
  writeRegister(kTone1, value);
  memw();
  gateActive = false;
  return (readRegister(kTone1) & (kKMask | kScaleMask | kGateMask)) ==
         (static_cast<uint32_t>(kToneCode) | (static_cast<uint32_t>(askCode(kAsk)) << kScaleShift));
}

bool phyStart() {
  if (phyReady) return true;
  WiFi.persistent(false);
  if (!WiFi.mode(WIFI_STA)) return false;
  wifi_station_set_auto_connect(0);
  wifi_station_disconnect();
  if (!wifi_set_sleep_type(NONE_SLEEP_T)) return false;
  delay(100);
  if (!wifi_set_channel(kChannel)) return false;
  delay(40);
  if (wifi_get_channel() != kChannel) return false;
  wifiOffReadback = false;
  shutdownChecksPassed = false;
  phyReady = true;
  setGate(false);
  return true;
}

bool radioOff() {
  txArmed = false;
  armDeadlineMs = 0;
  bool ok = clearToneGate();
  pbusTeardownOk = true;
  manualModeOffReadback = !manualMode;
  setTxClock(0);
  txClockDisableIssued = true;
  if (phyReady) {
    ok = clearToneGate() && ok;
  }
  if (phyReady && (manualMode || txPathActive)) {
    pbusTeardownOk = txPathOff();
    ok = pbusTeardownOk && ok;
  }
  if (manualMode) {
    manualModeOffReadback = leaveManualMode();
    ok = manualModeOffReadback && ok;
  } else {
    manualModeOffReadback = (readRegister(kPbusCommand) & 1u) == 0 &&
                            (readRegister(kRxControl) & kRxStopMask) == 0;
    ok = manualModeOffReadback && ok;
  }
#if SDR_REPORT_PHY_XTAL_SELECTOR
  if (phyReady && txPllOffsetUnits != 0) {
    if (!txPllXtalSelectorKnown || txPllXtalSelector > 2u) {
      ok = false;
    } else {
      set_rf_freq_offset(txPllXtalSelector, kCenterMHz, 0);
      delay(20);
      txPllOffsetUnits = 0;
      txPllOffsetRestoreIssued = true;
    }
  }
#else
  if (phyReady && txPllOffsetUnits != 0 && chip6_phy_init_ctrl[1] <= 2u) {
    set_rf_freq_offset(chip6_phy_init_ctrl[1], kCenterMHz, 0);
    delay(20);
    txPllOffsetUnits = 0;
    txPllOffsetRestoreIssued = true;
  }
#endif
  txActive = false;
  txMode = TxMode::kNone;
  pulseOn = false;
  sdkTimerGate.detach();
  sdkTimerGateFired = false;
  WiFi.disconnect(true);
  const bool modeCallOk = WiFi.mode(WIFI_OFF);
  wifiForceSleepCallOk = WiFi.forceSleepBegin();
  delay(3);
  wifiOffReadback = modeCallOk && WiFi.getMode() == WIFI_OFF;
  toneGateOffReadback = (readRegister(kTone1) & kGateMask) == 0;
  gateActive = !toneGateOffReadback;
  ok = wifiOffReadback && toneGateOffReadback && pbusTeardownOk &&
       manualModeOffReadback && ok;
  shutdownChecksPassed = ok;
  if (ok) phyReady = false;
  return ok;
}

bool stopTx(const char *reason) {
  const bool wasActive = txActive;
  const bool previousGateActive = gateActive;
#if SDR_REPORT_TONEBURST_TIMING
  const bool toneburstMode = txMode == TxMode::kToneburst;
#endif
  const int32_t previousPllOffsetUnits = txPllOffsetUnits;
  const char *mode = txMode == TxMode::kOokFrame ? "fixed-ook-frame" :
                     txMode == TxMode::kAskLevelFrame ? "fixed-ask-frame" :
                     txMode == TxMode::kEnvelopePilot ? "fixed-envelope-pilot" :
                     txMode == TxMode::kLongCodePilot ? "fixed-long-code-pilot" :
                     txMode == TxMode::kRawburstWindow ? "rawburst-window" :
                     txMode == TxMode::kToneburst ? "toneburst" : "none";
  const uint8_t frameBitsStarted = askFrameBitsStarted;
  const uint8_t longCodePilotSymbols = txMode == TxMode::kLongCodePilot ? kLongCodePilotSymbolCount : 0u;
  const uint32_t frameSymbolUpdates = askFrameSymbolUpdates;
  const uint32_t frameMaxSymbolLatenessUs = askFrameMaxSymbolLatenessUs;
  const char *pilotPatternBits = txMode == TxMode::kEnvelopePilot ? activePilotPatternBits : "none";
  const char *longCodePilotBits = txMode == TxMode::kLongCodePilot ? kLongCodePilotBits : "none";
  const bool offOk = radioOff();
  Serial.printf("TX_STOPPED reason=%s radio=%s shutdown_checks_passed=%u gate_off_readback=%u "
                "pbus_teardown_ok=%u manual_mode_off_readback=%u wifi_off_readback=%u "
                "tx_clock_disable_issued=%u tx_clock_readback=false previous_active=%u "
                "previous_gate_active=%u tx_mode=%s frame_profile_id=%u "
                "frame_bits_started=%u frame_symbol_updates=%lu "
                "frame_max_symbol_lateness_us=%lu pilot_pattern_bits=%s "
                "long_code_pilot_bits=%s long_code_pilot_symbols=%u "
                "previous_pll_offset_units=%ld pll_offset_center_restore_issued=%u\n",
                reason, offOk ? "off" : "fault", offOk ? 1u : 0u,
                toneGateOffReadback ? 1u : 0u, pbusTeardownOk ? 1u : 0u,
                manualModeOffReadback ? 1u : 0u, wifiOffReadback ? 1u : 0u,
                txClockDisableIssued ? 1u : 0u, wasActive ? 1u : 0u,
                previousGateActive ? 1u : 0u, mode, activeAskFrameProfileId, frameBitsStarted,
                static_cast<unsigned long>(frameSymbolUpdates),
                static_cast<unsigned long>(frameMaxSymbolLatenessUs), pilotPatternBits,
                longCodePilotBits, longCodePilotSymbols,
                static_cast<long>(previousPllOffsetUnits),
                txPllOffsetRestoreIssued ? 1u : 0u);
#if SDR_REPORT_TONEBURST_TIMING
  if (toneburstMode && wasActive) printToneburstTiming(offOk);
#endif
  return offOk;
}

void printInfo(const char *type) {
  const char *state = txActive ? "tx" : txArmed ? "armed" : shutdownChecksPassed ? "off" : "fault";
  Serial.printf("{\"type\":\"%s\",\"firmware\":\"sdr8266-tx-fixed-2412\","
                "\"version\":\"%s\",\"protocol\":1,\"chip\":\"ESP8266EX\","
                "\"capabilities\":\"fixed-toneburst,rawburst-window,fixed-ook-frame,fixed-ask-frame,fixed-ask-frame-profiles-0-1-2,fixed-envelope-pilot,fixed-envelope-pilot-10101010,fixed-envelope-pilot-11001100,fixed-long-code-pilot\","
                "\"tx_pll_offset_supported\":true,\"tx_pll_offset_max_units\":%ld,"
                "\"tx_pll_offset_units\":%ld,\"tx_pll_offset_unit_hz\":976.5625,"
                "\"tx_pll_offset_center_restore_issued\":%s,"
#if SDR_REPORT_PHY_XTAL_SELECTOR
                "\"phy_xtal_selector\":%d,\"phy_xtal_selector_known\":%s,"
#endif
                "\"cpu_mhz\":%u,\"flash_bytes\":%u,\"heap_free\":%u,"
                "\"radio\":\"%s\",\"channel\":%u,\"center_mhz\":%u,"
                "\"tx_window_ms\":%u,\"ask\":%u,\"apwr_code\":%u,"
                "\"shutdown_checks_passed\":%s,\"tone_gate_off_readback\":%s,"
                "\"pbus_teardown_ok\":%s,\"manual_mode_off_readback\":%s,"
                "\"wifi_off_readback\":%s,\"wifi_force_sleep_call_ok\":%s,"
                "\"tx_clock_disable_issued\":%s,"
#if SDR_REPORT_ARM_READBACK
                "\"tx_clock_readback_available\":false,"
                "\"last_arm_tone_register_readback_valid\":%s,"
                "\"last_arm_tone_register_readback\":\"0x%08lX\","
                "\"last_arm_tone_gate_off_readback\":%s,"
#endif
                "\"tx_clock_readback\":false}\n",
                type, SDR_FIRMWARE_VERSION,
                static_cast<long>(kMaxPllOffsetUnits), static_cast<long>(txPllOffsetUnits),
                txPllOffsetRestoreIssued ? "true" : "false",
#if SDR_REPORT_PHY_XTAL_SELECTOR
                txPllXtalSelectorKnown ? static_cast<int>(txPllXtalSelector) : -1,
                txPllXtalSelectorKnown ? "true" : "false",
#endif
                ESP.getCpuFreqMHz(), ESP.getFlashChipSize(),
                ESP.getFreeHeap(), state, txActive || txArmed ? kChannel : 0,
                txActive || txArmed ? kCenterMHz : 0,
                txActive ? ((txMode == TxMode::kOokFrame || txMode == TxMode::kAskLevelFrame)
                            ? kAskFrameHardDeadlineMs :
                            txMode == TxMode::kEnvelopePilot ? kPilotHardDeadlineMs :
                            txMode == TxMode::kLongCodePilot ? kLongCodePilotHardDeadlineMs :
                            txMode == TxMode::kRawburstWindow ? kRawburstWindowMs :
                            kToneburstHardDeadlineMs) : 0,
                kAsk, kAnalogScaleCode,
                shutdownChecksPassed ? "true" : "false",
                toneGateOffReadback ? "true" : "false",
                pbusTeardownOk ? "true" : "false",
                manualModeOffReadback ? "true" : "false",
                wifiOffReadback ? "true" : "false",
                wifiForceSleepCallOk ? "true" : "false",
                txClockDisableIssued ? "true" : "false"
#if SDR_REPORT_ARM_READBACK
                , lastArmToneRegisterReadbackValid ? "true" : "false",
                static_cast<unsigned long>(lastArmToneRegisterReadback),
                lastArmToneGateOffReadback ? "true" : "false"
#endif
                );
}

void armTx(int32_t pllOffsetUnits = 0) {
  if (txActive || txArmed) {
    Serial.println("ERR TX_BUSY");
    return;
  }
  if (pllOffsetUnits < -kMaxPllOffsetUnits || pllOffsetUnits > kMaxPllOffsetUnits) {
    Serial.println("ERR TX_PLL_OFFSET_RANGE units=-12..12");
    return;
  }
#if SDR_REPORT_ARM_READBACK
  lastArmToneRegisterReadbackValid = false;
  lastArmToneRegisterReadback = 0;
  lastArmToneGateOffReadback = false;
#endif
  if (!radioOff()) {
    Serial.println("ERR TX_PREPARE_SHUTDOWN_UNVERIFIED radio=fault");
    return;
  }
  if (!phyStart()) {
    const bool offOk = radioOff();
    (void)offOk;
    Serial.println("ERR TX_PHY_INIT");
    return;
  }
  if (!applyTxPllOffset(pllOffsetUnits)) {
    const bool offOk = radioOff();
    (void)offOk;
    Serial.println("ERR TX_PLL_OFFSET_INIT");
    return;
  }
  // A single fixed-frequency setup: no user-settable channel, K, ASK or APWR.
  if (!programToneOff()) {
    const bool offOk = radioOff();
    (void)offOk;
    Serial.println("ERR TX_TONE_GATE_UNVERIFIED");
    return;
  }
  setTxClock(0);
#if SDR_REPORT_ARM_READBACK
  txClockDisableIssued = true;
  lastArmToneRegisterReadback = readRegister(kTone1);
  lastArmToneRegisterReadbackValid = true;
  lastArmToneGateOffReadback =
      (lastArmToneRegisterReadback & kGateMask) == 0u;
  if (!lastArmToneGateOffReadback) {
    const bool offOk = radioOff();
    (void)offOk;
    Serial.println("ERR TX_ARM_GATE_READBACK");
    return;
  }
#endif
  txArmed = true;
  armDeadlineMs = millis() + kArmWindowMs;
#if SDR_REPORT_ARM_READBACK
  Serial.printf("TX_ARMED channel=%u center_mhz=%u tone_k=%u ask=%u apwr_code=%u "
                "arm_ms=%lu radio=armed tx_clock_disable_issued=%u "
                "tx_clock_readback_available=false "
                "arm_tone_register_readback=0x%08lX "
                "arm_tone_gate_off_readback=%u",
                kChannel, kCenterMHz, kToneCode, kAsk, kAnalogScaleCode,
                static_cast<unsigned long>(kArmWindowMs),
                txClockDisableIssued ? 1u : 0u,
                static_cast<unsigned long>(lastArmToneRegisterReadback),
                lastArmToneGateOffReadback ? 1u : 0u);
#else
  Serial.printf("TX_ARMED channel=%u center_mhz=%u tone_k=%u ask=%u apwr_code=%u "
                "arm_ms=%lu radio=armed",
                kChannel, kCenterMHz, kToneCode, kAsk, kAnalogScaleCode,
                static_cast<unsigned long>(kArmWindowMs));
#endif
#if SDR_REPORT_PHY_XTAL_SELECTOR
  Serial.printf(" phy_xtal_selector_sampled=%d requested_offset_helper_called=%s",
                txPllXtalSelectorKnown ? static_cast<int>(txPllXtalSelector) : -1,
                txPllOffsetUnits != 0 ? "true" : "false");
#endif
  if (txPllOffsetUnits != 0) {
    Serial.printf(" pll_offset_units=%ld", static_cast<long>(txPllOffsetUnits));
  }
  Serial.println();
}

void startTx(TxMode requestedMode, bool orthogonalPilot = false, uint8_t frameProfileId = 0) {
  const bool fixedFrame = requestedMode == TxMode::kOokFrame ||
                          requestedMode == TxMode::kAskLevelFrame;
  const bool amplitudeFrame = requestedMode == TxMode::kAskLevelFrame;
  const bool rawburstWindow = requestedMode == TxMode::kRawburstWindow;
  const bool envelopePilot = requestedMode == TxMode::kEnvelopePilot;
  const bool longCodePilot = requestedMode == TxMode::kLongCodePilot;
  if (fixedFrame && (frameProfileId >= kAskFrameProfileCount ||
                     (requestedMode == TxMode::kOokFrame && frameProfileId != 0))) {
    Serial.println("ERR TX_FRAME_PROFILE");
    return;
  }
  if (envelopePilot) {
    activePilotPattern = orthogonalPilot ? kPilotPattern11001100 : kPilotPattern10101010;
    activePilotPatternBits = orthogonalPilot ? "11001100" : "10101010";
  }
  if (!txArmed || static_cast<int32_t>(millis() - armDeadlineMs) >= 0) {
    const bool offOk = radioOff();
    (void)offOk;
    Serial.println("ERR TX_NOT_ARMED");
    return;
  }
  txArmed = false;
  armDeadlineMs = 0;
  if (!setGate(false) || !enterManualMode()) {
    const bool offOk = stopTx("manual-mode-init-failure");
    (void)offOk;
    Serial.println("ERR TX_MANUAL_MODE_INIT");
    return;
  }
  if (!txPathOn()) {
    const bool offOk = stopTx("pbus-init-failure");
    (void)offOk;
    Serial.println("ERR TX_PATH_INIT");
    return;
  }
  analogScaleReturnCode = setAnalogScale(kAnalogScaleCode);
  setTxClock(1);
  txClockDisableIssued = false;
  if (!programToneOff()) {
    const bool offOk = stopTx("tone-setup-readback-failure");
    (void)offOk;
    Serial.println("ERR TX_TONE_SETUP_READBACK");
    return;
  }

  txActive = true;
  txMode = requestedMode;
#if SDR_REPORT_TONEBURST_TIMING
  resetToneburstTiming();
#endif
  activeAskFrameProfileId = fixedFrame ? frameProfileId : 0;
  pulseIndex = 0;
  pulseOn = false;
  sdkTimerGateFired = false;
  pulseDeadlineMs = millis();
  askFrameSymbolUpdates = 0;
  askFrameMaxSymbolLatenessUs = 0;
  askFrameBitIndex = 0;
  askFrameBitsStarted = 0;
  if (fixedFrame) {
    const uint8_t *frame = kAskFrameProfiles[activeAskFrameProfileId];
    if (amplitudeFrame) {
      Serial.printf("TX_STARTING mode=fixed-ask-frame frame_profile_id=%u "
                    "frame_hex=%02x%02x%02x%02x%02x bits=%u "
                    "symbol_ms=%u ask_mark=%u ask_space=%u space_gate=on gate=ASK "
                    "max_symbol_lateness_us=%lu sdk_timer_gate_deadline_ms=%u "
                    "channel=%u center_mhz=%u tone_k=%u apwr_code=%u",
                    activeAskFrameProfileId, frame[0], frame[1], frame[2], frame[3], frame[4],
                    kAskFrameBitCount, kAskSymbolMs, kAskFrameLevelMark, kAskFrameLevelSpace,
                    static_cast<unsigned long>(kMaxAskSymbolLatenessUs),
                    kAskFrameHardDeadlineMs, kChannel, kCenterMHz, kToneCode,
                    kAnalogScaleCode);
    } else {
      Serial.printf("TX_STARTING mode=fixed-ook-frame frame_profile_id=%u "
                    "frame_hex=%02x%02x%02x%02x%02x bits=%u "
                    "symbol_ms=%u ask_mark=%u ask_space=%u space_gate=off gate=OOK "
                    "max_symbol_lateness_us=%lu sdk_timer_gate_deadline_ms=%u "
                    "channel=%u center_mhz=%u tone_k=%u apwr_code=%u",
                    activeAskFrameProfileId, frame[0], frame[1], frame[2], frame[3], frame[4],
                    kAskFrameBitCount, kAskSymbolMs, kAskMark, kAskSpace,
                    static_cast<unsigned long>(kMaxAskSymbolLatenessUs),
                    kAskFrameHardDeadlineMs, kChannel, kCenterMHz, kToneCode,
                    kAnalogScaleCode);
    }
    if (txPllOffsetUnits != 0) {
      Serial.printf(" pll_offset_units=%ld", static_cast<long>(txPllOffsetUnits));
    }
    Serial.printf(" analog_scale_return_code=%u measured_rf_power=false\n", analogScaleReturnCode);
  } else if (envelopePilot) {
    Serial.printf("TX_STARTING mode=fixed-envelope-pilot pattern_bits=%s symbols=%u "
                  "symbol_ms=%u total_ms=%lu ask_mark=%u ask_space=%u space_gate=on gate=ASK "
                  "max_symbol_lateness_us=%lu sdk_timer_gate_deadline_ms=%u "
                  "channel=%u center_mhz=%u tone_k=%u apwr_code=%u",
                  activePilotPatternBits, kPilotSymbolCount, kPilotSymbolMs,
                  static_cast<unsigned long>(kPilotDurationUs / 1000u),
                  kPilotAskMark, kPilotAskSpace,
                  static_cast<unsigned long>(kMaxPilotSymbolLatenessUs),
                  kPilotHardDeadlineMs, kChannel, kCenterMHz, kToneCode,
                  kAnalogScaleCode);
    if (txPllOffsetUnits != 0) {
      Serial.printf(" pll_offset_units=%ld", static_cast<long>(txPllOffsetUnits));
    }
    Serial.printf(" analog_scale_return_code=%u measured_rf_power=false\n", analogScaleReturnCode);
  } else if (longCodePilot) {
    Serial.printf("TX_STARTING mode=fixed-long-code-pilot code_bits=%s symbols=%u "
                  "symbol_ms=%u total_ms=%lu ask_mark=%u ask_space=%u space_gate=on gate=ASK "
                  "max_symbol_lateness_us=%lu sdk_timer_gate_deadline_ms=%u "
                  "channel=%u center_mhz=%u tone_k=%u apwr_code=%u",
                  kLongCodePilotBits, kLongCodePilotSymbolCount, kLongCodePilotSymbolMs,
                  static_cast<unsigned long>(kLongCodePilotDurationUs / 1000u),
                  kPilotAskMark, kPilotAskSpace,
                  static_cast<unsigned long>(kMaxLongCodePilotSymbolLatenessUs),
                  kLongCodePilotHardDeadlineMs, kChannel, kCenterMHz, kToneCode,
                  kAnalogScaleCode);
    if (txPllOffsetUnits != 0) {
      Serial.printf(" pll_offset_units=%ld", static_cast<long>(txPllOffsetUnits));
    }
    Serial.printf(" analog_scale_return_code=%u measured_rf_power=false\n", analogScaleReturnCode);
  } else if (rawburstWindow) {
    Serial.printf("TX_STARTING mode=rawburst-window pulse_ms=%u "
                  "sdk_timer_gate_deadline_ms=%u channel=%u center_mhz=%u "
                  "tone_k=%u ask=%u apwr_code=%u",
                  kRawburstWindowMs, kToneburstHardDeadlineMs, kChannel,
                  kCenterMHz, kToneCode, kAsk, kAnalogScaleCode);
    if (txPllOffsetUnits != 0) {
      Serial.printf(" pll_offset_units=%ld", static_cast<long>(txPllOffsetUnits));
    }
    Serial.printf(" analog_scale_return_code=%u measured_rf_power=false\n", analogScaleReturnCode);
  } else {
#if SDR_REPORT_TONEBURST_TIMING
    Serial.println("TX_BURST_ACK profile=4x10ms gate=off");
#else
    Serial.printf("TX_STARTING pattern=4x10ms-on/10ms-off sdk_timer_gate_deadline_ms=%u "
                  "channel=%u center_mhz=%u tone_k=%u ask=%u apwr_code=%u",
                  kToneburstHardDeadlineMs, kChannel, kCenterMHz, kToneCode, kAsk,
                  kAnalogScaleCode);
    if (txPllOffsetUnits != 0) {
      Serial.printf(" pll_offset_units=%ld", static_cast<long>(txPllOffsetUnits));
    }
    Serial.printf(" analog_scale_return_code=%u measured_rf_power=false\n", analogScaleReturnCode);
#endif
  }
  Serial.flush();
  // Start both software and SDK hard-stop intervals after the host ACK is
  // physically drained, so each bounded waveform keeps its hard-stop margin.
  if (fixedFrame || envelopePilot || longCodePilot) {
    const bool initialLevelOk = fixedFrame
                                    ? (amplitudeFrame ? setAskLevelFrameBit(0) : setAskFrameBit(0)) :
                                envelopePilot ? setEnvelopePilotSymbol(0) :
                                setLongCodePilotSymbol(0);
    if (!initialLevelOk) {
      const bool offOk = stopTx(fixedFrame ? "frame-initial-level-readback-failure"
                                           : envelopePilot ? "pilot-initial-level-readback-failure"
                                                           : "long-code-pilot-initial-level-readback-failure");
      (void)offOk;
      return;
    }
    askFrameStartedUs = micros();
    askFrameBitsStarted = 1;
    txStartedMs = millis();
    sdkTimerGate.once_ms(fixedFrame ? kAskFrameHardDeadlineMs :
                         envelopePilot ? kPilotHardDeadlineMs : kLongCodePilotHardDeadlineMs,
                         hardGateOff);
    return;
  }
  txStartedMs = millis();
  sdkTimerGate.once_ms(kToneburstHardDeadlineMs, hardGateOff);
  pulseOn = true;
  pulseDeadlineMs = millis() + (rawburstWindow ? kRawburstWindowMs : kPulseMs);
  // Timestamp before opening the gate so the host-visible remaining time is
  // conservative rather than including the register write/readback delay.
  pulseStartedUs = micros();
#if SDR_REPORT_TONEBURST_TIMING
  uint32_t firstGateRequestUs = 0;
  uint32_t firstGateReadbackUs = 0;
  const bool firstGateOk = txMode == TxMode::kToneburst
      ? setToneburstGate(true, firstGateRequestUs, firstGateReadbackUs)
      : setGate(true);
#else
  const bool firstGateOk = setGate(true);
#endif
  if (!firstGateOk) {
    const bool offOk = stopTx("tone-gate-on-readback-failure");
    (void)offOk;
  } else {
#if SDR_REPORT_TONEBURST_TIMING
    if (txMode == TxMode::kToneburst) {
      toneburstEpochUs = firstGateRequestUs;
      if (!recordToneburstEdge(true, firstGateRequestUs,
                               firstGateReadbackUs)) {
        const bool offOk = stopTx("toneburst-timing-overrun");
        (void)offOk;
      } else {
        // This compact post-gate line is emitted only after setGate(true)
        // verified the gate register. It is software readback, not an RF edge.
        Serial.println("TX_BURST_STARTED profile=4x10ms gate_on_readback=1");
      }
    }
#endif
  }
}

void printToneburstGate() {
  const bool burstMode = txActive &&
                         (txMode == TxMode::kToneburst || txMode == TxMode::kRawburstWindow);
  const bool askFrameMode = txActive &&
                            (txMode == TxMode::kOokFrame || txMode == TxMode::kAskLevelFrame);
  const bool active = burstMode || askFrameMode;
  const bool gate = (readRegister(kTone1) & kGateMask) != 0u;
  uint32_t remainingUs = 0;
  uint8_t activeIndex = pulseIndex;
  if (burstMode && pulseOn && gate) {
    const uint32_t elapsedUs = static_cast<uint32_t>(micros() - pulseStartedUs);
    const uint32_t pulseDurationUs = txMode == TxMode::kRawburstWindow
                                         ? kRawburstWindowUs : kPulseUs;
    remainingUs = elapsedUs < pulseDurationUs ? pulseDurationUs - elapsedUs : 0u;
  } else if (askFrameMode) {
    const uint32_t elapsedUs = static_cast<uint32_t>(micros() - askFrameStartedUs);
    activeIndex = askFrameBitIndex;
    if (elapsedUs < kAskFrameDurationUs) {
      remainingUs = kAskSymbolUs - (elapsedUs % kAskSymbolUs);
    }
  }
  const uint8_t scale = static_cast<uint8_t>(
      (readRegister(kTone1) & kScaleMask) >> kScaleShift);
  const uint8_t askCodeReadback = static_cast<uint8_t>(0u - scale);
  Serial.printf("TG %u %u %u %lu %u\n", active ? 1u : 0u, gate ? 1u : 0u,
                activeIndex, static_cast<unsigned long>(remainingUs), askCodeReadback);
}

void updateBurst() {
  if (!txActive || txMode != TxMode::kToneburst) return;
  if (sdkTimerGateFired || static_cast<uint32_t>(millis() - txStartedMs) >= kToneburstHardDeadlineMs) {
    stopTx("hard-timeout");
    return;
  }
#if SDR_REPORT_TONEBURST_TIMING
  if (toneburstEdgeCount >= kToneburstExpectedEdgeCount) {
    stopTx("pattern-complete");
    return;
  }

  const uint8_t nextEdge = toneburstEdgeCount;
  const bool nextGateOn = kToneburstExpectedGateStates[nextEdge];
  const uint32_t scheduledOffsetUs = kToneburstExpectedEdgeOffsetsUs[nextEdge];
  const uint32_t scheduledUs = toneburstEpochUs + scheduledOffsetUs;
  const int32_t signedDispatchLateness =
      static_cast<int32_t>(micros() - scheduledUs);
  if (signedDispatchLateness < 0) return;
  const uint32_t dispatchLatenessUs =
      static_cast<uint32_t>(signedDispatchLateness);
  if (dispatchLatenessUs > kToneburstMaxScheduleLatenessUs && nextGateOn) {
    // Never open a later pulse after its registered timing window expires.
    // The incomplete trace remains a prefix and stopTx() closes the source.
    stopTx("toneburst-timing-overrun");
    return;
  }

  if (nextGateOn) pulseStartedUs = micros();
#if SDR_REPORT_TONEBURST_TIMING
  uint32_t gateRequestUs = 0;
  uint32_t gateReadbackUs = 0;
  if (!setToneburstGate(nextGateOn, gateRequestUs, gateReadbackUs)) {
#else
  if (!setGate(nextGateOn)) {
#endif
    const bool offOk = stopTx(nextGateOn ? "tone-gate-on-readback-failure"
                                         : "tone-gate-off-readback-failure");
    (void)offOk;
    return;
  }
#if SDR_REPORT_TONEBURST_TIMING
  const bool withinTimingBound =
      recordToneburstEdge(nextGateOn, gateRequestUs, gateReadbackUs);
#else
  const uint32_t actualGateReadbackUs = micros();
  (void)actualGateReadbackUs;
  const bool withinTimingBound = true;
#endif
  if (nextGateOn) {
    pulseIndex = static_cast<uint8_t>(nextEdge / 2u);
    pulseOn = true;
  } else {
    pulseOn = false;
  }
  if (!withinTimingBound ||
      dispatchLatenessUs > kToneburstMaxScheduleLatenessUs) {
    // A late OFF edge has already closed the tone gate. A late ON edge is
    // immediately shut down by stopTx(); neither case continues the pattern.
    stopTx("toneburst-timing-overrun");
    return;
  }
  if (toneburstEdgeCount == kToneburstExpectedEdgeCount) {
    stopTx("pattern-complete");
  }
  return;
#else
  if (static_cast<int32_t>(millis() - pulseDeadlineMs) < 0) return;
  if (pulseOn) {
    if (!setGate(false)) {
      const bool offOk = stopTx("tone-gate-off-readback-failure");
      (void)offOk;
      return;
    }
    pulseOn = false;
    if (pulseIndex + 1u >= kPulseCount) {
#if SDR_REPORT_TONEBURST_TIMING
      recordToneburstEdge(false, micros());
#endif
      stopTx("pattern-complete");
      return;
    }
    pulseDeadlineMs = millis() + kGapMs;
#if SDR_REPORT_TONEBURST_TIMING
    recordToneburstEdge(false, micros());
#endif
  } else {
    ++pulseIndex;
    pulseOn = true;
    pulseDeadlineMs = millis() + kPulseMs;
    pulseStartedUs = micros();
    if (!setGate(true)) {
      const bool offOk = stopTx("tone-gate-on-readback-failure");
      (void)offOk;
      return;
    }
#if SDR_REPORT_TONEBURST_TIMING
    recordToneburstEdge(true, micros());
#endif
  }
#endif
}

void updateRawburstWindow() {
  if (!txActive || txMode != TxMode::kRawburstWindow) return;
  if (sdkTimerGateFired ||
      static_cast<uint32_t>(millis() - txStartedMs) >= kToneburstHardDeadlineMs) {
    stopTx("hard-timeout");
    return;
  }
  if (static_cast<int32_t>(millis() - pulseDeadlineMs) >= 0) {
    stopTx("rawburst-window-complete");
  }
}

void updateAskFrame() {
  if (!txActive || (txMode != TxMode::kOokFrame && txMode != TxMode::kAskLevelFrame)) return;
  const uint32_t elapsedUs = static_cast<uint32_t>(micros() - askFrameStartedUs);
  if (elapsedUs >= kAskFrameDurationUs) {
    if (elapsedUs - kAskFrameDurationUs > kMaxAskSymbolLatenessUs) {
      stopTx("frame-timing-overrun");
    } else {
      stopTx("frame-complete");
    }
    return;
  }
  if (sdkTimerGateFired || static_cast<uint32_t>(millis() - txStartedMs) >= kAskFrameHardDeadlineMs) {
    stopTx("hard-timeout");
    return;
  }
  const uint8_t bitIndex = static_cast<uint8_t>(elapsedUs / kAskSymbolUs);
  if (bitIndex == askFrameBitIndex) return;
  const uint32_t symbolLatenessUs = elapsedUs % kAskSymbolUs;
  if (symbolLatenessUs > kMaxAskSymbolLatenessUs) {
    stopTx("frame-timing-overrun");
    return;
  }
  const bool levelOk = txMode == TxMode::kAskLevelFrame
                           ? setAskLevelFrameBit(bitIndex)
                           : setAskFrameBit(bitIndex);
  if (!levelOk) {
    stopTx("frame-level-readback-failure");
    return;
  }
  askFrameBitIndex = bitIndex;
  ++askFrameSymbolUpdates;
  ++askFrameBitsStarted;
  if (symbolLatenessUs > askFrameMaxSymbolLatenessUs) {
    askFrameMaxSymbolLatenessUs = symbolLatenessUs;
  }
}

void updateEnvelopePilot() {
  if (!txActive || txMode != TxMode::kEnvelopePilot) return;
  const uint32_t elapsedUs = static_cast<uint32_t>(micros() - askFrameStartedUs);
  if (elapsedUs >= kPilotDurationUs) {
    stopTx("envelope-pilot-complete");
    return;
  }
  if (sdkTimerGateFired || static_cast<uint32_t>(millis() - txStartedMs) >= kPilotHardDeadlineMs) {
    stopTx("hard-timeout");
    return;
  }
  const uint8_t symbolIndex = static_cast<uint8_t>(elapsedUs / kPilotSymbolUs);
  if (symbolIndex == askFrameBitIndex) return;
  const uint32_t symbolLatenessUs = elapsedUs % kPilotSymbolUs;
  if (symbolLatenessUs > kMaxPilotSymbolLatenessUs) {
    stopTx("envelope-pilot-timing-overrun");
    return;
  }
  if (!setEnvelopePilotSymbol(symbolIndex)) {
    stopTx("envelope-pilot-level-readback-failure");
    return;
  }
  askFrameBitIndex = symbolIndex;
  ++askFrameSymbolUpdates;
  ++askFrameBitsStarted;
  if (symbolLatenessUs > askFrameMaxSymbolLatenessUs) {
    askFrameMaxSymbolLatenessUs = symbolLatenessUs;
  }
}

void updateLongCodePilot() {
  if (!txActive || txMode != TxMode::kLongCodePilot) return;
  const uint32_t elapsedUs = static_cast<uint32_t>(micros() - askFrameStartedUs);
  if (elapsedUs >= kLongCodePilotDurationUs) {
    stopTx("long-code-pilot-complete");
    return;
  }
  if (sdkTimerGateFired || static_cast<uint32_t>(millis() - txStartedMs) >= kLongCodePilotHardDeadlineMs) {
    stopTx("long-code-pilot-hard-timeout");
    return;
  }
  const uint8_t symbolIndex = static_cast<uint8_t>(elapsedUs / kLongCodePilotSymbolUs);
  if (symbolIndex == askFrameBitIndex) return;
  const uint32_t symbolLatenessUs = elapsedUs % kLongCodePilotSymbolUs;
  if (symbolLatenessUs > kMaxLongCodePilotSymbolLatenessUs) {
    stopTx("long-code-pilot-timing-overrun");
    return;
  }
  if (!setLongCodePilotSymbol(symbolIndex)) {
    stopTx("long-code-pilot-level-readback-failure");
    return;
  }
  askFrameBitIndex = symbolIndex;
  ++askFrameSymbolUpdates;
  ++askFrameBitsStarted;
  if (symbolLatenessUs > askFrameMaxSymbolLatenessUs) {
    askFrameMaxSymbolLatenessUs = symbolLatenessUs;
  }
}

void handleCommand(String command) {
  const uint32_t commandReceivedUs = micros();
  command.trim();
  if (command == "TX SYNC") {
    if (txActive || txArmed || gateActive) {
      Serial.println("ERR TX_SYNC requires source off");
      return;
    }
    uint8_t response[9] = {'T'};
    memcpy(response + 1, &commandReceivedUs, sizeof(commandReceivedUs));
    const uint32_t responseStartedUs = micros();
    memcpy(response + 5, &responseStartedUs, sizeof(responseStartedUs));
    Serial.write(response, sizeof(response));
    Serial.flush();
  } else if (command == "INFO") {
    printInfo("info");
  } else if (command == "TX GATE?") {
    printToneburstGate();
  } else if (command == "TX ARM LOW_POWER_ISM_2412") {
    armTx(0);
  } else if (command.startsWith("TX ARM LOW_POWER_ISM_2412 OFFSET ")) {
    long offsetUnits = 0;
    char extra = '\0';
    constexpr char kOffsetArmPrefix[] = "TX ARM LOW_POWER_ISM_2412 OFFSET ";
    const int fields = sscanf(command.c_str() + sizeof(kOffsetArmPrefix) - 1,
                              "%ld %c", &offsetUnits, &extra);
    if (fields != 1 || offsetUnits < -kMaxPllOffsetUnits ||
        offsetUnits > kMaxPllOffsetUnits) {
      Serial.println("ERR TX_PLL_OFFSET_RANGE units=-12..12");
    } else {
      armTx(static_cast<int32_t>(offsetUnits));
    }
  } else if (command == "TX START") {
    startTx(TxMode::kToneburst);
  } else if (command == "TX START RAWBURST_WINDOW") {
    startTx(TxMode::kRawburstWindow);
  } else if (command == "TX START ASK_FRAME") {
    startTx(TxMode::kOokFrame);
  } else if (command == "TX START ASK_LEVEL_FRAME") {
    startTx(TxMode::kAskLevelFrame);
  } else if (command == "TX START ASK_LEVEL_FRAME PROFILE 1") {
    startTx(TxMode::kAskLevelFrame, false, 1);
  } else if (command == "TX START ASK_LEVEL_FRAME PROFILE 2") {
    startTx(TxMode::kAskLevelFrame, false, 2);
  } else if (command == "TX START ENVELOPE_PILOT") {
    startTx(TxMode::kEnvelopePilot);
  } else if (command == "TX START ENVELOPE_PILOT_11001100") {
    startTx(TxMode::kEnvelopePilot, true);
  } else if (command == "TX START LONG_CODE_PILOT") {
    startTx(TxMode::kLongCodePilot);
  } else if (command == "TX STOP" || command == "TX ESTOP") {
    const bool offOk = stopTx(command == "TX ESTOP" ? "emergency-stop" : "operator-stop");
    if (!offOk) Serial.println("ERR TX_SHUTDOWN_UNVERIFIED radio=fault");
  } else {
    Serial.println("ERR UNKNOWN_COMMAND");
  }
}
}  // namespace

void setup() {
  Serial.begin(115200, SERIAL_8N1);
  Serial.setDebugOutput(false);
  Serial.setTimeout(25);
  clearToneGate();
  setTxClock(0);
  txClockDisableIssued = true;
  WiFi.persistent(false);
  const bool modeOk = WiFi.mode(WIFI_OFF);
  wifiForceSleepCallOk = WiFi.forceSleepBegin();
  delay(5);
  wifiOffReadback = modeOk && WiFi.getMode() == WIFI_OFF;
  toneGateOffReadback = (readRegister(kTone1) & kGateMask) == 0;
  manualModeOffReadback = (readRegister(kPbusCommand) & 1u) == 0 &&
                          (readRegister(kRxControl) & kRxStopMask) == 0;
  shutdownChecksPassed = wifiOffReadback && toneGateOffReadback && manualModeOffReadback;
  Serial.printf("TX_BOOT radio=%s mode=one-shot shutdown_checks_passed=%u gate_off_readback=%u wifi_off_readback=%u\n",
                shutdownChecksPassed ? "off" : "fault", shutdownChecksPassed ? 1u : 0u,
                toneGateOffReadback ? 1u : 0u, wifiOffReadback ? 1u : 0u);
  printInfo("hello");
}

void loop() {
  if (txArmed && static_cast<int32_t>(millis() - armDeadlineMs) >= 0) {
    const bool offOk = radioOff();
    Serial.printf("TX_ARM_EXPIRED radio=%s shutdown_checks_passed=%u\n",
                  offOk ? "off" : "fault", offOk ? 1u : 0u);
  }
  updateBurst();
  updateRawburstWindow();
  if (Serial.available() > 0) {
    handleCommand(Serial.readStringUntil('\n'));
  }
  updateBurst();
  updateRawburstWindow();
  updateAskFrame();
  updateEnvelopePilot();
  updateLongCodePilot();
  if (txActive && (txMode == TxMode::kOokFrame || txMode == TxMode::kAskLevelFrame ||
                   txMode == TxMode::kEnvelopePilot ||
                   txMode == TxMode::kLongCodePilot)) {
    yield();
  } else {
    delay(1);
  }
}
