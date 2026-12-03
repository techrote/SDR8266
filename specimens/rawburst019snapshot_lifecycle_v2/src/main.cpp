// Finite, receive-only ESP8266 RAW32 snapshot lifecycle experiment.
// Lifecycle .2 schedules the 10 ms read first and preserves full scans while
// removing redundant per-word memory fences from completed-buffer reads.
// Radio setup and capture require explicit serial commands; startup is radio-off.

#include <Arduino.h>
#include <ESP8266WiFi.h>
#include <user_interface.h>
#include <string.h>

#ifndef SDR_FIRMWARE_VERSION
#define SDR_FIRMWARE_VERSION "dev"
#endif
#ifndef SDR_SERIAL_BAUD
#define SDR_SERIAL_BAUD 115200
#endif
#ifndef SDR_REPORT_PHY_XTAL_SELECTOR
#define SDR_REPORT_PHY_XTAL_SELECTOR 0
#endif
#ifndef SDR_RAWBURST_CPU_MHZ
#define SDR_RAWBURST_CPU_MHZ 80
#endif
#ifndef SDR_RAWBURST_ENABLE_RAW32
#define SDR_RAWBURST_ENABLE_RAW32 0
#endif
#ifndef SDR_RAWBURST_ENABLE_RAW32_PREFILL_SELECTOR
#define SDR_RAWBURST_ENABLE_RAW32_PREFILL_SELECTOR 0
#endif
#ifndef SDR_RAWBURST_ENABLE_RAW32_PREPARE_GO
#define SDR_RAWBURST_ENABLE_RAW32_PREPARE_GO 0
#endif

extern "C" {
extern char _data_start;
extern char _bss_start;
extern char _bss_end;
extern uint8_t chip6_phy_init_ctrl[];
void set_rf_freq_offset(int xtal, int mhz, int off);
void ram_pbus_debugmode(void);
void rom_pbus_force_test(uint32_t bank, uint32_t address, uint32_t value);
uint32_t rom_pbus_rd(uint32_t bank, uint32_t address);
}

namespace {
constexpr uintptr_t kCaptureBase = 0x3ffe8000u;
constexpr uintptr_t kControl = 0x3ff20e20u;
constexpr uintptr_t kStatus = 0x3ff20e24u;
constexpr uintptr_t kLayout = 0x3ff20e4cu;
constexpr uintptr_t kCpuClock = 0x3ff00014u;
constexpr uint32_t kExpectedCpuMHz = SDR_RAWBURST_CPU_MHZ;
constexpr uint32_t kArm = 1u << 31;
constexpr uint32_t kDone = 1u << 18;
constexpr uint32_t kPulse = 1u << 19;
constexpr uint32_t kCaptureTimeoutCycles = 80000u;
constexpr uint32_t kMaxSamples = 2048u;
constexpr uint32_t kGuardWords = 16u;
constexpr uint32_t kGuardBytes = kGuardWords * sizeof(uint32_t);
constexpr uint32_t kStorageBytes = kMaxSamples * sizeof(uint32_t) + kGuardBytes;
constexpr uint32_t kRxLeaseMs = 8000u;
constexpr uint32_t kRaw32ReadyLeaseMs = 1500u;
constexpr uint32_t kMinHeapBytes = 2500u;
constexpr int32_t kMaxRxPllOffsetUnits = 12;
constexpr uint32_t kLifecyclePoint10Us = 10000u;
constexpr uint32_t kLifecyclePoint100Us = 100000u;
constexpr uint32_t kLifecycleStartLatenessMaxUs = 2500u;
constexpr uint32_t kLifecyclePointDurationMaxUs = 10000u;
constexpr uint32_t kLifecycleScanDurationMaxUs = 5000u;

struct CaptureStorage {
  volatile uint32_t samples[kMaxSamples];
  volatile uint32_t guard[kGuardWords];
};
static_assert(sizeof(CaptureStorage) == 0x2040u, "capture storage size changed");
static_assert(kExpectedCpuMHz == 80u || kExpectedCpuMHz == 160u,
              "rawburst CPU clock must be 80 or 160 MHz");
static_assert(SDR_SERIAL_BAUD == 115200 || SDR_SERIAL_BAUD == 460800,
              "rawburst serial baud must be one of the pinned 115200/460800 profiles");

// The core linker script begins .data at 0x3FFE8000. Keep this initialized
// object first in this translation unit; the map gate rejects any other layout.
}  // namespace

extern "C" {
__attribute__((used, section(".data"), aligned(4)))
CaptureStorage sdr8266_raw_capture_storage = {{0x52584951u}, {0x47554152u}};
__attribute__((used, aligned(4)))
uint32_t sdr8266_raw_saved_words[kMaxSamples];
}

namespace {
using PbusWorkModeFn = void (*)(void);
constexpr uint32_t kPbusCommand = 0x60000594u;
constexpr uint32_t kExpectedLayout = 0x03020100u;

enum class CaptureError : uint8_t {
  None = 0,
  Layout,
  Clock,
  Radio,
  Gain,
  Busy,
  Size,
  Timeout,
  StaleDone,
  Count,
  Unwritten,
  Overrun,
  Disarm,
  Heap,
  Prefill,
};

struct MemoryScan {
  uint32_t words;
  uint32_t mismatches;
  uint32_t firstMismatch;
  uint32_t crc32;
};

struct TimedMemoryScan {
  MemoryScan scan;
  uint32_t startOffsetUs;
  uint32_t endOffsetUs;
};

struct LifecyclePoint {
  uint32_t targetOffsetUs;
  uint32_t startOffsetUs;
  uint32_t endOffsetUs;
  TimedMemoryScan sourcePrefix;
  TimedMemoryScan sourceTail;
  TimedMemoryScan guard;
  uint32_t gatePass;
};

struct LifecycleDiagnostics {
  uint32_t radioOffReturnMicros;
  LifecyclePoint at10ms;
  LifecyclePoint at100ms;
  uint32_t gatePass;
};

struct CaptureResult {
  CaptureError error;
  uint32_t requested;
  uint32_t sequence;
  uint32_t commandRecognitionToCaptureStartCycles;
  uint32_t captureCounterStartToDoneCycles;
  uint32_t statusWord;
  uint32_t changed;
  uint32_t outside;
  uint32_t guardDamage;
  uint32_t prefillReadbackWords;
  uint32_t prefillReadbackMismatches;
  uint32_t prefillReadbackCrc32;
  uint32_t radioOff;
  MemoryScan sourcePreOff;
  MemoryScan sourcePostOff;
  MemoryScan tailPostOff;
  MemoryScan guardPostOff;
  uint32_t savedCrcBeforeOff;
  uint32_t savedCrcAfterOff;
  uint32_t savedCrcStable;
  LifecycleDiagnostics lifecycle;
};

struct PreparedCapture {
  bool valid;
  uint32_t sequence;
  uint32_t nonce;
  uint32_t expiresAtMs;
  uint32_t prefillCrc32;
  uint32_t prefillReadbackWords;
  uint32_t prefillReadbackMismatches;
  uint16_t count;
  uint16_t prefill;
};

const char *errorName(CaptureError error);
uint32_t crc32Byte(uint32_t crc, uint8_t byte);
uint32_t crc32Word(uint32_t crc, uint32_t word);
uint32_t savedWordsCrc32(uint16_t count);
MemoryScan compareSourcePrefix(uint16_t count);
MemoryScan compareSourceTail(uint16_t count, uint32_t marker);
MemoryScan compareCaptureGuard(uint32_t sequence);
void captureLifecyclePoint(LifecyclePoint &point,
                           uint32_t radioOffReturnMicros,
                           uint32_t targetOffsetUs,
                           uint16_t count, uint32_t marker,
                           uint32_t sequence,
                           uint32_t expectedPrefixCrc);

CaptureResult lastCapture = {};
PreparedCapture preparedCapture = {};
uint32_t captureSequence = 0;
uint32_t rxDeadline = 0;
uint8_t rxChannel = 0;
int32_t rxPllOffsetUnits = 0;
bool rxPllCenterRestoreIssued = false;
#if SDR_REPORT_PHY_XTAL_SELECTOR
uint8_t rxPllXtalSelector = 0;
bool rxPllXtalSelectorKnown = false;
#endif
bool rxReady = false;
bool operationBusy = false;

inline volatile uint32_t &reg(uintptr_t address) {
  return *reinterpret_cast<volatile uint32_t *>(address);
}

inline uint32_t readReg(uintptr_t address) {
  __asm__ volatile("memw" ::: "memory");
  return reg(address);
}

inline __attribute__((always_inline)) uint32_t readCaptureWord(uint32_t index) {
  const uintptr_t address = kCaptureBase +
      static_cast<uintptr_t>(index) * sizeof(uint32_t);
  uint32_t value;
  // Called only after capture completion. The scan-level memw orders the
  // completed PHY writes before the full read; this compiler memory clobber
  // keeps each explicit load in place without a hardware fence per word.
  __asm__ volatile("l32i %0, %1, 0" : "=r"(value) : "r"(address) : "memory");
  return value;
}

inline void fenceCaptureScan() {
  __asm__ volatile("memw" ::: "memory");
}

inline void writeReg(uintptr_t address, uint32_t value) {
  reg(address) = value;
  __asm__ volatile("memw" ::: "memory");
}

inline uint32_t cycleCounter() {
  uint32_t count;
  __asm__ volatile("rsr.ccount %0" : "=a"(count));
  return count;
}

bool memoryMapSafe() {
  const uintptr_t bssStart = reinterpret_cast<uintptr_t>(&_bss_start);
  const uintptr_t bssEnd = reinterpret_cast<uintptr_t>(&_bss_end);
  const uintptr_t savedStart = reinterpret_cast<uintptr_t>(sdr8266_raw_saved_words);
  const uintptr_t savedEnd = savedStart + sizeof(sdr8266_raw_saved_words);
  return reinterpret_cast<uintptr_t>(&_data_start) == kCaptureBase &&
         reinterpret_cast<uintptr_t>(&sdr8266_raw_capture_storage) == kCaptureBase &&
         reinterpret_cast<uintptr_t>(&sdr8266_raw_capture_storage.guard[0]) ==
             kCaptureBase + kMaxSamples * sizeof(uint32_t) &&
         bssStart >= kCaptureBase + kStorageBytes &&
         savedStart >= bssStart && savedEnd <= bssEnd;
}

bool radioOff() {
  preparedCapture.valid = false;
  writeReg(kControl, readReg(kControl) & ~kArm);
  if ((readReg(kControl) & kArm) != 0) return false;
  bool pllRestored = true;
  if (rxReady && rxPllOffsetUnits != 0) {
#if SDR_REPORT_PHY_XTAL_SELECTOR
    if (!rxPllXtalSelectorKnown || rxChannel < 1u || rxChannel > 13u ||
        rxPllXtalSelector > 2u) {
      pllRestored = false;
    } else {
      set_rf_freq_offset(rxPllXtalSelector,
                         static_cast<int>(2412u + 5u * (rxChannel - 1u)), 0);
      delay(20);
      rxPllOffsetUnits = 0;
      rxPllCenterRestoreIssued = true;
    }
#else
    if (rxChannel < 1u || rxChannel > 13u || chip6_phy_init_ctrl[1] > 2u) {
      pllRestored = false;
    } else {
      set_rf_freq_offset(chip6_phy_init_ctrl[1],
                         static_cast<int>(2412u + 5u * (rxChannel - 1u)), 0);
      delay(20);
      rxPllOffsetUnits = 0;
      rxPllCenterRestoreIssued = true;
    }
#endif
  }
  if ((readReg(kPbusCommand) & 1u) != 0) {
    reinterpret_cast<PbusWorkModeFn>(0x40007648u)();
  }
  const bool wifiCall = WiFi.mode(WIFI_OFF);
  const bool sleepCall = WiFi.forceSleepBegin();
  delay(3);
  rxReady = false;
  rxChannel = 0;
  rxDeadline = 0;
  const bool offReadback = wifi_get_opmode() == NULL_MODE;
  // SDK helpers can report a failed request even when opmode is already NULL.
  (void)wifiCall;
  (void)sleepCall;
  return offReadback && pllRestored && (readReg(kControl) & kArm) == 0 &&
         (readReg(kPbusCommand) & 1u) == 0;
}

bool initializeReceiver(uint8_t channel, int32_t pllOffsetUnits) {
  if (channel < 1u || channel > 13u ||
      pllOffsetUnits < -kMaxRxPllOffsetUnits ||
      pllOffsetUnits > kMaxRxPllOffsetUnits || !memoryMapSafe()) return false;
  if (rxReady || wifi_get_opmode() != NULL_MODE) {
    if (!radioOff()) return false;
  }
#if SDR_REPORT_PHY_XTAL_SELECTOR
  rxPllXtalSelectorKnown = false;
#endif
#if SDR_RAWBURST_CPU_MHZ == 160
  if (ESP.getCpuFreqMHz() != kExpectedCpuMHz) {
    system_update_cpu_freq(static_cast<uint8_t>(kExpectedCpuMHz));
  }
  if (ESP.getCpuFreqMHz() != kExpectedCpuMHz ||
      (readReg(kCpuClock) & 1u) == 0u || chip6_phy_init_ctrl[1] > 2u) return false;
#else
  if ((readReg(kCpuClock) & 1u) != 0u) system_update_cpu_freq(80u);
  if ((readReg(kCpuClock) & 1u) != 0u || chip6_phy_init_ctrl[1] > 2u) return false;
#endif

  WiFi.persistent(false);
  wifi_station_set_auto_connect(0);
  if (!WiFi.mode(WIFI_STA)) return false;
  wifi_station_disconnect();
  if (!wifi_set_sleep_type(NONE_SLEEP_T)) return false;
  delay(50);
  if (!wifi_set_channel(channel) || wifi_get_channel() != channel) return false;
#if SDR_REPORT_PHY_XTAL_SELECTOR
  rxPllXtalSelector = chip6_phy_init_ctrl[1];
  if (rxPllXtalSelector > 2u) return false;
  rxPllXtalSelectorKnown = true;
#endif

  // Configure the private receive estimator path and fixed minimum-gain profile.
  ram_pbus_debugmode();
  rom_pbus_force_test(2u, 1u, 0x1c6u);
  rom_pbus_force_test(3u, 1u, 0u);
  rom_pbus_force_test(3u, 2u, 6u);
  writeReg(kLayout, kExpectedLayout);
  writeReg(kControl, readReg(kControl) & ~kArm);
  delay(2);
  const bool initialized =
      (readReg(kPbusCommand) & 1u) != 0u &&
      rom_pbus_rd(2u, 1u) == 0x1c6u &&
      rom_pbus_rd(3u, 1u) == 0u &&
      rom_pbus_rd(3u, 2u) == 6u &&
      readReg(kLayout) == kExpectedLayout &&
      (readReg(kControl) & kArm) == 0u;
  if (!initialized) {
    radioOff();
    return false;
  }
  if (pllOffsetUnits != 0) {
#if SDR_REPORT_PHY_XTAL_SELECTOR
    set_rf_freq_offset(rxPllXtalSelector,
                       static_cast<int>(2412u + 5u * (channel - 1u)),
                       static_cast<int>(pllOffsetUnits));
#else
    set_rf_freq_offset(chip6_phy_init_ctrl[1],
                       static_cast<int>(2412u + 5u * (channel - 1u)),
                       static_cast<int>(pllOffsetUnits));
#endif
    delay(20);
    rxPllOffsetUnits = pllOffsetUnits;
    rxPllCenterRestoreIssued = false;
  }
  rxReady = true;
  rxChannel = channel;
  rxDeadline = millis() + kRxLeaseMs;
  return true;
}

bool capture(uint16_t count, uint32_t commandReceivedCycles,
             uint16_t raw32Prefill = 0x5aau,
             const PreparedCapture *prepared = nullptr) {
  lastCapture = {};
  lastCapture.sourcePreOff.firstMismatch = UINT32_MAX;
  lastCapture.sourcePostOff.firstMismatch = UINT32_MAX;
  lastCapture.tailPostOff.firstMismatch = UINT32_MAX;
  lastCapture.guardPostOff.firstMismatch = UINT32_MAX;
  lastCapture.lifecycle.at10ms.sourcePrefix.scan.firstMismatch = UINT32_MAX;
  lastCapture.lifecycle.at10ms.sourceTail.scan.firstMismatch = UINT32_MAX;
  lastCapture.lifecycle.at10ms.guard.scan.firstMismatch = UINT32_MAX;
  lastCapture.lifecycle.at100ms.sourcePrefix.scan.firstMismatch = UINT32_MAX;
  lastCapture.lifecycle.at100ms.sourceTail.scan.firstMismatch = UINT32_MAX;
  lastCapture.lifecycle.at100ms.guard.scan.firstMismatch = UINT32_MAX;
  lastCapture.requested = count;
  if (operationBusy) {
    lastCapture.error = CaptureError::Busy;
    return false;
  }
  operationBusy = true;
  if (!rxReady || count < 2u || count > kMaxSamples) {
    lastCapture.error = count < 2u || count > kMaxSamples
                            ? CaptureError::Size : CaptureError::Radio;
    operationBusy = false;
    return false;
  }
  if (ESP.getFreeHeap() < kMinHeapBytes) {
    lastCapture.error = CaptureError::Heap;
    operationBusy = false;
    radioOff();
    return false;
  }
  if (!memoryMapSafe()) {
    lastCapture.error = CaptureError::Layout;
    operationBusy = false;
    radioOff();
    return false;
  }
#if SDR_RAWBURST_CPU_MHZ == 160
  if (ESP.getCpuFreqMHz() != kExpectedCpuMHz ||
      (readReg(kCpuClock) & 1u) == 0u) {
#else
  if ((readReg(kCpuClock) & 1u) != 0u) {
#endif
    lastCapture.error = CaptureError::Clock;
    operationBusy = false;
    radioOff();
    return false;
  }

  if ((readReg(kControl) & kArm) != 0u) {
    writeReg(kControl, readReg(kControl) & ~kArm);
    if ((readReg(kControl) & kArm) != 0u) {
      lastCapture.error = CaptureError::Disarm;
      operationBusy = false;
      radioOff();
      return false;
    }
  }

  const uint32_t sequence = prepared ? prepared->sequence : ++captureSequence;
  const uint32_t marker =
      (static_cast<uint32_t>(raw32Prefill & 0x0fffu) << 20) |
      (0x00050000u ^ ((sequence & 0xfffu) << 4));
  if (prepared) {
    if (!prepared->valid || prepared->count != count ||
        prepared->prefill != raw32Prefill ||
        prepared->sequence != captureSequence ||
        prepared->prefillReadbackWords != kMaxSamples ||
        prepared->prefillReadbackMismatches != 0u) {
      lastCapture.error = CaptureError::Prefill;
      lastCapture.radioOff = radioOff() ? 1u : 0u;
      operationBusy = false;
      return false;
    }
    lastCapture.prefillReadbackWords = prepared->prefillReadbackWords;
    lastCapture.prefillReadbackMismatches = prepared->prefillReadbackMismatches;
    lastCapture.prefillReadbackCrc32 = prepared->prefillCrc32;
  } else {
    for (uint32_t i = 0; i < kMaxSamples; ++i) {
      writeReg(kCaptureBase + i * sizeof(uint32_t), marker ^ i);
    }
    uint32_t prefillCrc = 0xffffffffu;
    for (uint32_t i = 0; i < kMaxSamples; ++i) {
      const uint32_t observed = readReg(kCaptureBase + i * sizeof(uint32_t));
      const uint32_t expected = marker ^ i;
      ++lastCapture.prefillReadbackWords;
      if (observed != expected) ++lastCapture.prefillReadbackMismatches;
      for (unsigned shift = 0; shift < 32; shift += 8) {
        prefillCrc = crc32Byte(prefillCrc,
                               static_cast<uint8_t>(observed >> shift));
      }
    }
    lastCapture.prefillReadbackCrc32 = prefillCrc ^ 0xffffffffu;
    if (lastCapture.prefillReadbackMismatches != 0u) {
      lastCapture.error = CaptureError::Prefill;
      lastCapture.radioOff = radioOff() ? 1u : 0u;
      operationBusy = false;
      return false;
    }
  }
  for (uint32_t i = 0; i < kGuardWords; ++i) {
    sdr8266_raw_capture_storage.guard[i] = 0xcafe0000u ^ sequence ^ i;
  }

  uint32_t previousStatus;
  __asm__ volatile("rsil %0, 15\n\trsync" : "=a"(previousStatus) :: "memory");
  writeReg(kControl, (uint32_t(count) + 1u) | 0x8000u);
  writeReg(kControl, readReg(kControl) | kArm);
  const uint32_t armed = readReg(kControl);
  const uint32_t started = cycleCounter();
  lastCapture.commandRecognitionToCaptureStartCycles =
      started - commandReceivedCycles;
  writeReg(kControl, readReg(kControl) | kPulse);
  writeReg(kControl, readReg(kControl) & ~kPulse);
  uint32_t completed = readReg(kControl);
  bool observedLow = (armed & kDone) == 0u || (completed & kDone) == 0u;
  while ((completed & kDone) == 0u &&
         uint32_t(cycleCounter() - started) < kCaptureTimeoutCycles) {
    observedLow = true;
    completed = readReg(kControl);
  }
  const uint32_t elapsedCycles = cycleCounter() - started;
  const uint32_t statusWord = readReg(kStatus);
  writeReg(kControl, readReg(kControl) & ~kArm);
  const uint32_t stopped = readReg(kControl);
  for (uint32_t i = 0; i < count; ++i) {
    sdr8266_raw_saved_words[i] =
        readReg(kCaptureBase + i * sizeof(uint32_t));
  }
  __asm__ volatile("wsr.ps %0\n\trsync" :: "a"(previousStatus) : "memory");

  lastCapture.sequence = sequence;
  lastCapture.captureCounterStartToDoneCycles = elapsedCycles;
  lastCapture.statusWord = statusWord;
  for (uint32_t i = 0; i < count; ++i) {
    lastCapture.changed += sdr8266_raw_saved_words[i] != (marker ^ i);
  }
  for (uint32_t i = count; i < kMaxSamples; ++i) {
    lastCapture.outside +=
        readReg(kCaptureBase + i * sizeof(uint32_t)) != (marker ^ i);
  }
  for (uint32_t i = 0; i < kGuardWords; ++i) {
    lastCapture.guardDamage += sdr8266_raw_capture_storage.guard[i] !=
                               (0xcafe0000u ^ sequence ^ i);
  }

  if ((stopped & kArm) != 0u) lastCapture.error = CaptureError::Disarm;
  else if ((completed & kDone) == 0u) lastCapture.error = CaptureError::Timeout;
  else if (!observedLow) lastCapture.error = CaptureError::StaleDone;
  else if (((statusWord >> 16) & 0x3fffu) != uint32_t(count) + 1u ||
           (statusWord & 0x3fffu) != uint32_t(count)) {
    lastCapture.error = CaptureError::Count;
  } else if (lastCapture.outside != 0u || lastCapture.guardDamage != 0u) {
    lastCapture.error = CaptureError::Overrun;
  } else if (lastCapture.changed != count) {
    lastCapture.error = CaptureError::Unwritten;
  }

  // Compare the completed source window with its saved snapshot before SDK/PHY
  // shutdown. This is descriptive evidence and never suppresses the payload.
  lastCapture.sourcePreOff = compareSourcePrefix(count);
  lastCapture.savedCrcBeforeOff = savedWordsCrc32(count);
  lastCapture.radioOff = radioOff() ? 1u : 0u;
  if (lastCapture.radioOff == 1u) {
    lastCapture.lifecycle.radioOffReturnMicros = micros();
    // Observe the full capture prefix, prefill tail, and guard before the
    // slower, redundant baseline post-off scans below. The 10 ms checkpoint
    // is therefore scheduled relative to radioOff() with no prior memory walk.
    captureLifecyclePoint(lastCapture.lifecycle.at10ms,
                          lastCapture.lifecycle.radioOffReturnMicros,
                          kLifecyclePoint10Us, count, marker, sequence,
                          lastCapture.savedCrcBeforeOff);

    lastCapture.savedCrcAfterOff = savedWordsCrc32(count);
    lastCapture.savedCrcStable =
        lastCapture.savedCrcBeforeOff == lastCapture.savedCrcAfterOff ? 1u : 0u;
    lastCapture.sourcePostOff = compareSourcePrefix(count);
    lastCapture.tailPostOff = compareSourceTail(count, marker);
    lastCapture.guardPostOff = compareCaptureGuard(sequence);

    captureLifecyclePoint(lastCapture.lifecycle.at100ms,
                          lastCapture.lifecycle.radioOffReturnMicros,
                          kLifecyclePoint100Us, count, marker, sequence,
                          lastCapture.savedCrcAfterOff);
    lastCapture.lifecycle.gatePass =
        lastCapture.lifecycle.at10ms.gatePass == 1u &&
                lastCapture.lifecycle.at100ms.gatePass == 1u &&
                lastCapture.savedCrcStable == 1u
            ? 1u
            : 0u;
  }
  operationBusy = false;
  return lastCapture.error == CaptureError::None && lastCapture.radioOff == 1u;
}

uint32_t crc32Byte(uint32_t crc, uint8_t byte) {
  crc ^= byte;
  for (unsigned i = 0; i < 8; ++i) {
    crc = (crc >> 1) ^ (0xedb88320u & (0u - (crc & 1u)));
  }
  return crc;
}

uint32_t crc32Word(uint32_t crc, uint32_t word) {
  for (unsigned shift = 0; shift < 32; shift += 8) {
    crc = crc32Byte(crc, static_cast<uint8_t>(word >> shift));
  }
  return crc;
}

constexpr uint32_t kCrc32NibbleTable[16] = {
    0x00000000u, 0x1db71064u, 0x3b6e20c8u, 0x26d930acu,
    0x76dc4190u, 0x6b6b51f4u, 0x4db26158u, 0x5005713cu,
    0xedb88320u, 0xf00f9344u, 0xd6d6a3e8u, 0xcb61b38cu,
    0x9b64c2b0u, 0x86d3d2d4u, 0xa00ae278u, 0xbdbdf21cu,
};

inline __attribute__((always_inline)) uint32_t crc32WordForScan(
    uint32_t crc, uint32_t word) {
  // Reflected CRC-32 over the four little-endian word bytes, expressed as
  // eight nibble steps. This is bit-identical to crc32Word but avoids the
  // nested per-byte function calls in the earlier diagnostic loop.
  crc ^= word;
  crc = (crc >> 4) ^ kCrc32NibbleTable[crc & 0x0fu];
  crc = (crc >> 4) ^ kCrc32NibbleTable[crc & 0x0fu];
  crc = (crc >> 4) ^ kCrc32NibbleTable[crc & 0x0fu];
  crc = (crc >> 4) ^ kCrc32NibbleTable[crc & 0x0fu];
  crc = (crc >> 4) ^ kCrc32NibbleTable[crc & 0x0fu];
  crc = (crc >> 4) ^ kCrc32NibbleTable[crc & 0x0fu];
  crc = (crc >> 4) ^ kCrc32NibbleTable[crc & 0x0fu];
  crc = (crc >> 4) ^ kCrc32NibbleTable[crc & 0x0fu];
  return crc;
}

uint32_t savedWordsCrc32(uint16_t count) {
  uint32_t crc = 0xffffffffu;
  for (uint16_t i = 0; i < count; ++i) {
    crc = crc32Word(crc, sdr8266_raw_saved_words[i]);
  }
  return crc ^ 0xffffffffu;
}

MemoryScan compareSourcePrefix(uint16_t count) {
  MemoryScan scan = {};
  scan.firstMismatch = UINT32_MAX;
  uint32_t crc = 0xffffffffu;
  fenceCaptureScan();
  for (uint16_t i = 0; i < count; ++i) {
    const uint32_t observed = readCaptureWord(i);
    ++scan.words;
    if (observed != sdr8266_raw_saved_words[i]) {
      if (scan.mismatches == 0u) scan.firstMismatch = i;
      ++scan.mismatches;
    }
    crc = crc32WordForScan(crc, observed);
  }
  scan.crc32 = crc ^ 0xffffffffu;
  return scan;
}

MemoryScan compareSourceTail(uint16_t count, uint32_t marker) {
  MemoryScan scan = {};
  scan.firstMismatch = UINT32_MAX;
  uint32_t crc = 0xffffffffu;
  fenceCaptureScan();
  for (uint32_t i = count; i < kMaxSamples; ++i) {
    const uint32_t observed = readCaptureWord(i);
    ++scan.words;
    if (observed != (marker ^ i)) {
      if (scan.mismatches == 0u) scan.firstMismatch = i;
      ++scan.mismatches;
    }
    crc = crc32WordForScan(crc, observed);
  }
  scan.crc32 = crc ^ 0xffffffffu;
  return scan;
}

MemoryScan compareCaptureGuard(uint32_t sequence) {
  MemoryScan scan = {};
  scan.firstMismatch = UINT32_MAX;
  uint32_t crc = 0xffffffffu;
  fenceCaptureScan();
  for (uint32_t i = 0; i < kGuardWords; ++i) {
    const uint32_t observed = readCaptureWord(kMaxSamples + i);
    const uint32_t expected = 0xcafe0000u ^ sequence ^ i;
    ++scan.words;
    if (observed != expected) {
      if (scan.mismatches == 0u) scan.firstMismatch = i;
      ++scan.mismatches;
    }
    crc = crc32WordForScan(crc, observed);
  }
  scan.crc32 = crc ^ 0xffffffffu;
  return scan;
}

uint32_t expectedSourceTailCrc(uint16_t count, uint32_t marker) {
  uint32_t crc = 0xffffffffu;
  for (uint32_t i = count; i < kMaxSamples; ++i) {
    crc = crc32Word(crc, marker ^ i);
  }
  return crc ^ 0xffffffffu;
}

uint32_t expectedCaptureGuardCrc(uint32_t sequence) {
  uint32_t crc = 0xffffffffu;
  for (uint32_t i = 0; i < kGuardWords; ++i) {
    crc = crc32Word(crc, 0xcafe0000u ^ sequence ^ i);
  }
  return crc ^ 0xffffffffu;
}

void waitUntilLifecycleOffset(uint32_t radioOffReturnMicros,
                              uint32_t targetOffsetUs) {
  const uint32_t deadline = radioOffReturnMicros + targetOffsetUs;
  while (static_cast<int32_t>(micros() - deadline) < 0) {
    const uint32_t remaining = deadline - micros();
    if (remaining > 1000u) delay(1);
    else delayMicroseconds(remaining);
  }
}

void captureLifecyclePoint(LifecyclePoint &point,
                           uint32_t radioOffReturnMicros,
                           uint32_t targetOffsetUs,
                           uint16_t count, uint32_t marker,
                           uint32_t sequence,
                           uint32_t expectedPrefixCrc) {
  point.targetOffsetUs = targetOffsetUs;
  waitUntilLifecycleOffset(radioOffReturnMicros, targetOffsetUs);
  point.startOffsetUs = micros() - radioOffReturnMicros;

  point.sourcePrefix.startOffsetUs = micros() - radioOffReturnMicros;
  point.sourcePrefix.scan = compareSourcePrefix(count);
  point.sourcePrefix.endOffsetUs = micros() - radioOffReturnMicros;

  point.sourceTail.startOffsetUs = micros() - radioOffReturnMicros;
  point.sourceTail.scan = compareSourceTail(count, marker);
  point.sourceTail.endOffsetUs = micros() - radioOffReturnMicros;

  point.guard.startOffsetUs = micros() - radioOffReturnMicros;
  point.guard.scan = compareCaptureGuard(sequence);
  point.guard.endOffsetUs = micros() - radioOffReturnMicros;

  point.endOffsetUs = micros() - radioOffReturnMicros;
  const bool onTime = point.startOffsetUs >= targetOffsetUs &&
      point.startOffsetUs - targetOffsetUs <= kLifecycleStartLatenessMaxUs &&
      point.endOffsetUs > point.startOffsetUs &&
      point.endOffsetUs - targetOffsetUs <= kLifecyclePointDurationMaxUs;
  const bool prefixPass =
      point.sourcePrefix.scan.words == count &&
      point.sourcePrefix.scan.mismatches == 0u &&
      point.sourcePrefix.scan.firstMismatch == UINT32_MAX &&
      point.sourcePrefix.scan.crc32 == expectedPrefixCrc;
  const bool tailPass =
      point.sourceTail.scan.words == kMaxSamples - count &&
      point.sourceTail.scan.mismatches == 0u &&
      point.sourceTail.scan.firstMismatch == UINT32_MAX &&
      point.sourceTail.scan.crc32 == expectedSourceTailCrc(count, marker);
  const bool guardPass =
      point.guard.scan.words == kGuardWords &&
      point.guard.scan.mismatches == 0u &&
      point.guard.scan.firstMismatch == UINT32_MAX &&
      point.guard.scan.crc32 == expectedCaptureGuardCrc(sequence);
  const auto scanTimingPass = [](const TimedMemoryScan &scan,
                                 uint32_t pointStart, uint32_t pointEnd) {
    return scan.startOffsetUs >= pointStart &&
           scan.endOffsetUs > scan.startOffsetUs &&
           scan.endOffsetUs <= pointEnd &&
           scan.endOffsetUs - scan.startOffsetUs <= kLifecycleScanDurationMaxUs;
  };
  const bool timingsPass =
      scanTimingPass(point.sourcePrefix, point.startOffsetUs, point.endOffsetUs) &&
      scanTimingPass(point.sourceTail, point.startOffsetUs, point.endOffsetUs) &&
      scanTimingPass(point.guard, point.startOffsetUs, point.endOffsetUs) &&
      point.sourcePrefix.endOffsetUs <= point.sourceTail.startOffsetUs &&
      point.sourceTail.endOffsetUs <= point.guard.startOffsetUs;
  point.gatePass = onTime && prefixPass && tailPass && guardPass && timingsPass
                       ? 1u
                       : 0u;
}

uint32_t cap20Crc(uint16_t count) {
  uint8_t block[128];
  uint32_t crc = 0xffffffffu;
  uint16_t first = 0;
  // Small bounded staging blocks preserve the payload stream's exact packing.
  while (first < count) {
    const uint16_t remaining = static_cast<uint16_t>(count - first);
    const uint16_t portion = remaining > 48u ? 48u : remaining;
    uint32_t accumulator = 0;
    unsigned held = 0;
    size_t used = 0;
    for (uint16_t i = 0; i < portion; ++i) {
      accumulator |= (sdr8266_raw_saved_words[first + i] & 0xfffffu) << held;
      held += 20u;
      while (held >= 8u) {
        block[used++] = static_cast<uint8_t>(accumulator);
        accumulator >>= 8;
        held -= 8u;
      }
    }
    if (held != 0u) block[used++] = static_cast<uint8_t>(accumulator);
    // A 48-sample boundary is byte aligned, so each block is independent.
    for (size_t i = 0; i < used; ++i) crc = crc32Byte(crc, block[i]);
    first = static_cast<uint16_t>(first + portion);
  }
  return crc ^ 0xffffffffu;
}

bool sendCap20(uint16_t count) {
  uint8_t block[64];
  Serial.printf("DATA %u %08lx %lu %lu\n", count,
                static_cast<unsigned long>(cap20Crc(count)),
                static_cast<unsigned long>(lastCapture.captureCounterStartToDoneCycles),
                static_cast<unsigned long>(lastCapture.commandRecognitionToCaptureStartCycles));
  Serial.flush();
  uint32_t accumulator = 0;
  unsigned held = 0;
  size_t used = 0;
  for (uint16_t i = 0; i < count; ++i) {
    accumulator |= (sdr8266_raw_saved_words[i] & 0xfffffu) << held;
    held += 20u;
    while (held >= 8u) {
      block[used++] = static_cast<uint8_t>(accumulator);
      accumulator >>= 8;
      held -= 8u;
      if (used == sizeof(block)) {
        if (Serial.write(block, used) != used) return false;
        Serial.flush();
        used = 0;
        yield();
      }
    }
  }
  if (held != 0u) block[used++] = static_cast<uint8_t>(accumulator);
  if (used != 0u && Serial.write(block, used) != used) return false;
  Serial.flush();
  return true;
}

#if SDR_RAWBURST_ENABLE_RAW32
uint32_t raw32Crc(uint16_t count) {
  uint32_t crc = 0xffffffffu;
  for (uint16_t i = 0; i < count; ++i) {
    const uint32_t word = sdr8266_raw_saved_words[i];
    crc = crc32Byte(crc, static_cast<uint8_t>(word));
    crc = crc32Byte(crc, static_cast<uint8_t>(word >> 8));
    crc = crc32Byte(crc, static_cast<uint8_t>(word >> 16));
    crc = crc32Byte(crc, static_cast<uint8_t>(word >> 24));
  }
  return crc ^ 0xffffffffu;
}

bool sendRaw32(uint16_t count) {
  uint8_t block[64];
  Serial.printf("RAW32DATA %u %08lx %lu %lu\n", count,
                static_cast<unsigned long>(raw32Crc(count)),
                static_cast<unsigned long>(lastCapture.captureCounterStartToDoneCycles),
                static_cast<unsigned long>(lastCapture.commandRecognitionToCaptureStartCycles));
  Serial.flush();
  size_t used = 0;
  for (uint16_t i = 0; i < count; ++i) {
    const uint32_t word = sdr8266_raw_saved_words[i];
    block[used++] = static_cast<uint8_t>(word);
    block[used++] = static_cast<uint8_t>(word >> 8);
    block[used++] = static_cast<uint8_t>(word >> 16);
    block[used++] = static_cast<uint8_t>(word >> 24);
    if (used == sizeof(block)) {
      if (Serial.write(block, used) != used) return false;
      Serial.flush();
      used = 0;
      yield();
    }
  }
  if (used != 0u && Serial.write(block, used) != used) return false;
  Serial.flush();
  return true;
}

void printSnapshotDiagnostics() {
  Serial.printf(
      " source_pre_words=%lu source_pre_mismatches=%lu source_pre_first=%08lX "
      "source_pre_crc32=%08lX source_post_words=%lu source_post_mismatches=%lu "
      "source_post_first=%08lX source_post_crc32=%08lX "
      "saved_crc_before_off=%08lX saved_crc_after_off=%08lX saved_crc_stable=%lu "
      "tail_post_words=%lu tail_post_mismatches=%lu tail_post_first=%08lX "
      "tail_post_crc32=%08lX guard_post_words=%lu guard_post_mismatches=%lu "
      "guard_post_first=%08lX guard_post_crc32=%08lX",
      static_cast<unsigned long>(lastCapture.sourcePreOff.words),
      static_cast<unsigned long>(lastCapture.sourcePreOff.mismatches),
      static_cast<unsigned long>(lastCapture.sourcePreOff.firstMismatch),
      static_cast<unsigned long>(lastCapture.sourcePreOff.crc32),
      static_cast<unsigned long>(lastCapture.sourcePostOff.words),
      static_cast<unsigned long>(lastCapture.sourcePostOff.mismatches),
      static_cast<unsigned long>(lastCapture.sourcePostOff.firstMismatch),
      static_cast<unsigned long>(lastCapture.sourcePostOff.crc32),
      static_cast<unsigned long>(lastCapture.savedCrcBeforeOff),
      static_cast<unsigned long>(lastCapture.savedCrcAfterOff),
      static_cast<unsigned long>(lastCapture.savedCrcStable),
      static_cast<unsigned long>(lastCapture.tailPostOff.words),
      static_cast<unsigned long>(lastCapture.tailPostOff.mismatches),
      static_cast<unsigned long>(lastCapture.tailPostOff.firstMismatch),
      static_cast<unsigned long>(lastCapture.tailPostOff.crc32),
      static_cast<unsigned long>(lastCapture.guardPostOff.words),
      static_cast<unsigned long>(lastCapture.guardPostOff.mismatches),
      static_cast<unsigned long>(lastCapture.guardPostOff.firstMismatch),
      static_cast<unsigned long>(lastCapture.guardPostOff.crc32));
}

void printTimedMemoryScan(const char *prefix, const TimedMemoryScan &timed) {
  Serial.printf(
      " %s_start_us=%lu %s_end_us=%lu %s_words=%lu %s_mismatches=%lu "
      "%s_first=%08lX %s_crc32=%08lX",
      prefix, static_cast<unsigned long>(timed.startOffsetUs),
      prefix, static_cast<unsigned long>(timed.endOffsetUs),
      prefix, static_cast<unsigned long>(timed.scan.words),
      prefix, static_cast<unsigned long>(timed.scan.mismatches),
      prefix, static_cast<unsigned long>(timed.scan.firstMismatch),
      prefix, static_cast<unsigned long>(timed.scan.crc32));
}

void printLifecyclePoint(const char *name, const LifecyclePoint &point) {
  Serial.printf(" %s_target_us=%lu %s_start_us=%lu %s_end_us=%lu %s_gate=%lu",
                name, static_cast<unsigned long>(point.targetOffsetUs),
                name, static_cast<unsigned long>(point.startOffsetUs),
                name, static_cast<unsigned long>(point.endOffsetUs),
                name, static_cast<unsigned long>(point.gatePass));
  char prefix[20];
  snprintf(prefix, sizeof(prefix), "%s_prefix", name);
  printTimedMemoryScan(prefix, point.sourcePrefix);
  snprintf(prefix, sizeof(prefix), "%s_tail", name);
  printTimedMemoryScan(prefix, point.sourceTail);
  snprintf(prefix, sizeof(prefix), "%s_guard", name);
  printTimedMemoryScan(prefix, point.guard);
}

void printLifecycleDiagnostics() {
  Serial.printf(" lifecycle_off_return_uptime_us=%lu",
                static_cast<unsigned long>(
                    lastCapture.lifecycle.radioOffReturnMicros));
  printLifecyclePoint("life10", lastCapture.lifecycle.at10ms);
  printLifecyclePoint("life100", lastCapture.lifecycle.at100ms);
  Serial.printf(" lifecycle_gate=%lu",
                static_cast<unsigned long>(lastCapture.lifecycle.gatePass));
}
#endif

const char *errorName(CaptureError error) {
  switch (error) {
    case CaptureError::None: return "ok";
    case CaptureError::Layout: return "layout";
    case CaptureError::Clock: return "clock";
    case CaptureError::Radio: return "radio";
    case CaptureError::Gain: return "gain";
    case CaptureError::Busy: return "busy";
    case CaptureError::Size: return "size";
    case CaptureError::Timeout: return "timeout";
    case CaptureError::StaleDone: return "stale-done";
    case CaptureError::Count: return "count";
    case CaptureError::Unwritten: return "unwritten";
    case CaptureError::Overrun: return "overrun";
    case CaptureError::Disarm: return "disarm";
    case CaptureError::Heap: return "heap";
    case CaptureError::Prefill: return "prefill-readback";
  }
  return "unknown";
}

void reportIdentity() {
  Serial.printf(
      "INFO {\"firmware\":\"sdr8266-rawburst\",\"version\":\"%s\","
      "\"chip\":\"ESP8266EX\",\"cpu_mhz\":%u,"
      "\"serial_baud\":%u,\"serial_format\":\"8N1\","
      "\"flash_bytes\":%u,\"radio\":\"%s\",\"channel\":%u,"
      "\"rx_pll_offset_units\":%ld,\"rx_pll_offset_unit_hz_nominal\":976.5625,"
      "\"rx_pll_offset_readback_available\":false,"
#if SDR_REPORT_PHY_XTAL_SELECTOR
      "\"phy_xtal_selector\":%d,\"phy_xtal_selector_known\":%s,"
#endif
      "\"rx_pll_center_restore_issued\":%s,"
      "\"max_samples\":%lu,\"encoding\":\"CAP20-LSB20-S10\","
#if SDR_RAWBURST_ENABLE_RAW32
      "\"raw32_capable\":true,\"raw32_encoding\":\"raw32-le-u32\","
#if SDR_RAWBURST_ENABLE_RAW32_PREFILL_SELECTOR
      "\"raw32_prefill_patterns\":\"5AA,A55\",\"raw32_prefill_echo\":true,"
      "\"raw32_prefill_readback\":true,"
#endif
#if SDR_RAWBURST_ENABLE_RAW32_PREPARE_GO
      "\"raw32_prepare_go\":true,\"raw32_ready_lease_ms\":%lu,"
#endif
#endif
      "\"data_start\":\"0x%08lx\",\"capture_storage\":\"0x%08lx\","
      "\"saved_words\":\"0x%08lx\",\"bss_end\":\"0x%08lx\","
      "\"map_safe\":%s,\"heap_free\":%u}\n",
      SDR_FIRMWARE_VERSION, ESP.getCpuFreqMHz(),
      static_cast<unsigned>(SDR_SERIAL_BAUD), ESP.getFlashChipSize(),
      rxReady ? "rx-idle" : "off",
      rxChannel, static_cast<long>(rxPllOffsetUnits),
#if SDR_REPORT_PHY_XTAL_SELECTOR
      rxPllXtalSelectorKnown ? static_cast<int>(rxPllXtalSelector) : -1,
      rxPllXtalSelectorKnown ? "true" : "false",
#endif
      rxPllCenterRestoreIssued ? "true" : "false",
      static_cast<unsigned long>(kMaxSamples),
#if SDR_RAWBURST_ENABLE_RAW32_PREPARE_GO
      static_cast<unsigned long>(kRaw32ReadyLeaseMs),
#endif
      static_cast<unsigned long>(reinterpret_cast<uintptr_t>(&_data_start)),
      static_cast<unsigned long>(reinterpret_cast<uintptr_t>(&sdr8266_raw_capture_storage)),
      static_cast<unsigned long>(reinterpret_cast<uintptr_t>(sdr8266_raw_saved_words)),
      static_cast<unsigned long>(reinterpret_cast<uintptr_t>(&_bss_end)),
      memoryMapSafe() ? "true" : "false", ESP.getFreeHeap());
}

bool parseUnsigned(const char *s, uint32_t &value) {
  if (!s || !*s) return false;
  uint32_t parsed = 0;
  for (; *s; ++s) {
    if (*s < '0' || *s > '9') return false;
    const uint32_t digit = static_cast<uint32_t>(*s - '0');
    if (parsed > (0xffffffffu - digit) / 10u) return false;
    parsed = parsed * 10u + digit;
  }
  value = parsed;
  return true;
}

bool parseRaw32Prefill(const char *s, uint16_t &value) {
  if (strcmp(s, "5AA") == 0) {
    value = 0x5aau;
    return true;
  }
  if (strcmp(s, "A55") == 0) {
    value = 0xa55u;
    return true;
  }
  return false;
}

bool parseUpperHex32(const char *s, uint32_t &value) {
  if (!s || strlen(s) != 8u) return false;
  uint32_t parsed = 0;
  for (unsigned i = 0; i < 8u; ++i) {
    const char c = s[i];
    uint32_t digit;
    if (c >= '0' && c <= '9') digit = static_cast<uint32_t>(c - '0');
    else if (c >= 'A' && c <= 'F') digit = 10u + static_cast<uint32_t>(c - 'A');
    else return false;
    parsed = (parsed << 4) | digit;
  }
  value = parsed;
  return true;
}

bool prepareRaw32(uint16_t count, uint16_t prefill, uint32_t nonce) {
  if (operationBusy || !rxReady || count < 2u || count > kMaxSamples ||
      preparedCapture.valid ||
      static_cast<int32_t>(millis() - rxDeadline) >= 0 ||
      ESP.getFreeHeap() < kMinHeapBytes || !memoryMapSafe()) {
    return false;
  }
#if SDR_RAWBURST_CPU_MHZ == 160
  if (ESP.getCpuFreqMHz() != kExpectedCpuMHz ||
      (readReg(kCpuClock) & 1u) == 0u) return false;
#else
  if ((readReg(kCpuClock) & 1u) != 0u) return false;
#endif
  if ((readReg(kControl) & kArm) != 0u) {
    writeReg(kControl, readReg(kControl) & ~kArm);
    if ((readReg(kControl) & kArm) != 0u) return false;
  }

  uint32_t sequence = captureSequence + 1u;
  if (sequence == 0u) sequence = 1u;
  const uint32_t marker =
      (static_cast<uint32_t>(prefill & 0x0fffu) << 20) |
      (0x00050000u ^ ((sequence & 0xfffu) << 4));
  for (uint32_t i = 0; i < kMaxSamples; ++i) {
    writeReg(kCaptureBase + i * sizeof(uint32_t), marker ^ i);
  }
  uint32_t crc = 0xffffffffu;
  uint32_t mismatches = 0;
  for (uint32_t i = 0; i < kMaxSamples; ++i) {
    const uint32_t observed = readReg(kCaptureBase + i * sizeof(uint32_t));
    mismatches += observed != (marker ^ i);
    for (unsigned shift = 0; shift < 32; shift += 8) {
      crc = crc32Byte(crc, static_cast<uint8_t>(observed >> shift));
    }
  }
  crc ^= 0xffffffffu;
  if (mismatches != 0u) return false;

  captureSequence = sequence;
  preparedCapture.valid = true;
  preparedCapture.sequence = sequence;
  preparedCapture.nonce = nonce;
  preparedCapture.count = count;
  preparedCapture.prefill = prefill;
  preparedCapture.prefillCrc32 = crc;
  preparedCapture.prefillReadbackWords = kMaxSamples;
  preparedCapture.prefillReadbackMismatches = mismatches;
  // Start the short GO lease only after the prefill and complete readback.
  preparedCapture.expiresAtMs = millis() + kRaw32ReadyLeaseMs;
  return true;
}

bool splitRaw32Fields(char *text, char *fields[], size_t expected) {
  if (!text || !*text) return false;
  size_t count = 0;
  char *cursor = text;
  while (cursor && *cursor) {
    if (count >= expected || *cursor == ' ') return false;
    fields[count++] = cursor;
    char *separator = strchr(cursor, ' ');
    if (!separator) break;
    *separator = '\0';
    cursor = separator + 1;
    if (!*cursor) return false;
  }
  return count == expected;
}

void handleRaw32PrepareGo(char *arguments) {
  char *fields[4] = {};
  if (!arguments || !*arguments) {
    const bool off = radioOff();
    Serial.printf("ERR RAW32 requires PREPARE or GO radio_off=%u\n", off ? 1u : 0u);
    return;
  }
  char *separator = strchr(arguments, ' ');
  if (!separator) {
    const bool off = radioOff();
    Serial.printf("ERR RAW32 syntax radio_off=%u\n", off ? 1u : 0u);
    return;
  }
  *separator++ = '\0';
  const char *verb = arguments;
  if (strcmp(verb, "PREPARE") == 0) {
    if (!splitRaw32Fields(separator, fields, 3u)) {
      const bool off = radioOff();
      Serial.printf("ERR RAW32 PREPARE syntax radio_off=%u\n", off ? 1u : 0u);
      return;
    }
    uint32_t count = 0;
    uint32_t nonce = 0;
    uint16_t prefill = 0;
    if (!parseUnsigned(fields[0], count) || count < 2u || count > kMaxSamples ||
        !parseRaw32Prefill(fields[1], prefill) ||
        !parseUpperHex32(fields[2], nonce)) {
      const bool off = radioOff();
      Serial.printf("ERR RAW32 PREPARE arguments radio_off=%u\n", off ? 1u : 0u);
      return;
    }
    if (!prepareRaw32(static_cast<uint16_t>(count), prefill, nonce)) {
      const bool off = radioOff();
      Serial.printf("ERR RAW32 PREPARE failed radio_off=%u\n", off ? 1u : 0u);
      return;
    }
    Serial.printf("RAW32READY seq=%lu nonce=%08lX count=%lu prefill=%03X "
                  "crc32=%08lX lease_ms=%lu prefill_words=%lu prefill_mismatches=%lu\n",
                  static_cast<unsigned long>(preparedCapture.sequence),
                  static_cast<unsigned long>(preparedCapture.nonce),
                  static_cast<unsigned long>(preparedCapture.count),
                  static_cast<unsigned>(preparedCapture.prefill),
                  static_cast<unsigned long>(preparedCapture.prefillCrc32),
                  static_cast<unsigned long>(kRaw32ReadyLeaseMs),
                  static_cast<unsigned long>(preparedCapture.prefillReadbackWords),
                  static_cast<unsigned long>(preparedCapture.prefillReadbackMismatches));
    return;
  }
  if (strcmp(verb, "GO") == 0) {
    if (!splitRaw32Fields(separator, fields, 2u)) {
      const bool off = radioOff();
      Serial.printf("ERR RAW32 GO syntax radio_off=%u\n", off ? 1u : 0u);
      return;
    }
    uint32_t sequence = 0;
    uint32_t nonce = 0;
    if (!parseUnsigned(fields[0], sequence) || !parseUpperHex32(fields[1], nonce) ||
        !preparedCapture.valid ||
        static_cast<int32_t>(millis() - rxDeadline) >= 0 ||
        static_cast<int32_t>(millis() - preparedCapture.expiresAtMs) >= 0 ||
        sequence != preparedCapture.sequence || nonce != preparedCapture.nonce) {
      const bool off = radioOff();
      Serial.printf("ERR RAW32 GO token-or-lease radio_off=%u\n", off ? 1u : 0u);
      return;
    }
    // Consume readiness before touching capture hardware: GO is never repeatable.
    const PreparedCapture selected = preparedCapture;
    preparedCapture.valid = false;
    const uint32_t commandReceivedCycles = cycleCounter();
    if (!capture(selected.count, commandReceivedCycles, selected.prefill, &selected)) {
      Serial.printf("ERR RAW32 GO capture=%s radio_off=%lu\n",
                    errorName(lastCapture.error),
                    static_cast<unsigned long>(lastCapture.radioOff));
      return;
    }
    if (!sendRaw32(selected.count)) {
      radioOff();
      return;
    }
    Serial.printf("RAW32END seq=%lu nonce=%08lX changed=%lu outside=%lu guard=%lu "
                  "radio_off=%lu prefill=%03X prefill_words=%lu "
                  "prefill_mismatches=%lu prefill_crc32=%08lX",
                  static_cast<unsigned long>(lastCapture.sequence),
                  static_cast<unsigned long>(selected.nonce),
                  static_cast<unsigned long>(lastCapture.changed),
                  static_cast<unsigned long>(lastCapture.outside),
                  static_cast<unsigned long>(lastCapture.guardDamage),
                  static_cast<unsigned long>(lastCapture.radioOff),
                  static_cast<unsigned>(selected.prefill),
                  static_cast<unsigned long>(lastCapture.prefillReadbackWords),
                  static_cast<unsigned long>(lastCapture.prefillReadbackMismatches),
                  static_cast<unsigned long>(lastCapture.prefillReadbackCrc32));
    printSnapshotDiagnostics();
    printLifecycleDiagnostics();
    Serial.println();
    return;
  }
  const bool off = radioOff();
  Serial.printf("ERR RAW32 verb radio_off=%u\n", off ? 1u : 0u);
}

bool parsePllOffset(const char *s, int32_t &value) {
  if (!s || !*s) return false;
  int32_t sign = 1;
  if (*s == '-') {
    sign = -1;
    ++s;
  }
  if (!*s) return false;
  uint32_t parsed = 0;
  for (; *s; ++s) {
    if (*s < '0' || *s > '9') return false;
    const uint32_t digit = static_cast<uint32_t>(*s - '0');
    if (parsed > (static_cast<uint32_t>(kMaxRxPllOffsetUnits) - digit) / 10u) return false;
    parsed = parsed * 10u + digit;
  }
  value = sign * static_cast<int32_t>(parsed);
  return true;
}

void handleCommand(char *line) {
  char *space = strchr(line, ' ');
  if (space) *space++ = '\0';
  if (strcmp(line, "INFO?") == 0 && !space) {
    reportIdentity();
    return;
  }
  if (strcmp(line, "CCOUNT?") == 0 && space && !strchr(space, ' ')) {
    if (operationBusy || rxReady) {
      Serial.print("ERR CCOUNT requires radio off\n");
      return;
    }
    uint32_t sequence = 0;
    if (!parseUnsigned(space, sequence)) {
      Serial.print("ERR CCOUNT sequence\n");
      return;
    }
    Serial.printf("CCOUNT %lu %lu\n",
                  static_cast<unsigned long>(sequence),
                  static_cast<unsigned long>(cycleCounter()));
    return;
  }
  if (strcmp(line, "OFF") == 0 && !space) {
    Serial.printf("OFF %s\n", radioOff() ? "ok" : "failed");
    return;
  }
  if (strcmp(line, "INIT") == 0 && space) {
    char *offsetText = strchr(space, ' ');
    if (offsetText) {
      *offsetText++ = '\0';
      if (strchr(offsetText, ' ')) {
        Serial.print("ERR INIT syntax\n");
        return;
      }
    }
    uint32_t channel = 0;
    int32_t pllOffsetUnits = 0;
    if (!parseUnsigned(space, channel) || channel < 1u || channel > 13u ||
        (offsetText && !parsePllOffset(offsetText, pllOffsetUnits))) {
      Serial.print("ERR INIT channel 1..13 offset -12..12\n");
      return;
    }
    const bool ok = initializeReceiver(static_cast<uint8_t>(channel), pllOffsetUnits);
    if (!ok) radioOff();
    Serial.printf("INIT %s channel=%u lease_ms=%lu gain=RF0/VGA0 "
                  "rx_pll_offset_units=%ld pll_offset_readback=false"
#if SDR_REPORT_PHY_XTAL_SELECTOR
                  " phy_xtal_selector_sampled=%d requested_offset_helper_called=%s"
#endif
                  "\n",
                  ok ? "ok" : "failed", wifi_get_channel(),
                  static_cast<unsigned long>(kRxLeaseMs),
                  static_cast<long>(ok ? rxPllOffsetUnits : 0)
#if SDR_REPORT_PHY_XTAL_SELECTOR
                  , ok && rxPllXtalSelectorKnown
                        ? static_cast<int>(rxPllXtalSelector) : -1,
                  ok && rxPllOffsetUnits != 0 ? "true" : "false"
#endif
                  );
    return;
  }
  const bool cap20Command = strcmp(line, "CAP20") == 0;
#if SDR_RAWBURST_ENABLE_RAW32
  const bool raw32Command = strcmp(line, "RAW32") == 0;
#else
  const bool raw32Command = false;
#endif
#if SDR_RAWBURST_ENABLE_RAW32_PREPARE_GO
  if (raw32Command) {
    handleRaw32PrepareGo(space);
    return;
  }
#endif
  if ((cap20Command || raw32Command) && space) {
#if SDR_RAWBURST_ENABLE_RAW32_PREFILL_SELECTOR
    char *prefillText = nullptr;
    if (raw32Command) {
      char *separator = strchr(space, ' ');
      if (!separator || strchr(separator + 1, ' ')) {
        radioOff();
        Serial.print("ERR RAW32 syntax: count and prefill 5AA|A55 required\n");
        return;
      }
      *separator++ = '\0';
      prefillText = separator;
    } else if (strchr(space, ' ')) {
      radioOff();
      Serial.print("ERR CAP20 syntax: count required\n");
      return;
    }
    uint16_t raw32Prefill = 0x5aau;
    if (raw32Command && !parseRaw32Prefill(prefillText, raw32Prefill)) {
      const bool off = radioOff();
      Serial.printf("ERR RAW32 prefill must be 5AA or A55 radio_off=%u\n",
                    off ? 1u : 0u);
      return;
    }
#else
    if (strchr(space, ' ')) return;
    uint16_t raw32Prefill = 0x5aau;
#endif
    const uint32_t commandReceivedCycles = cycleCounter();
    uint32_t count = 0;
    if (!parseUnsigned(space, count) || count < 2u || count > kMaxSamples) {
      const bool off = radioOff();
      Serial.printf("ERR %s samples 2..2048 radio_off=%u\n",
                    raw32Command ? "RAW32" : "CAP20", off ? 1u : 0u);
      return;
    }
    if (!capture(static_cast<uint16_t>(count), commandReceivedCycles,
                 raw32Prefill)) {
      Serial.printf("ERR capture=%s radio_off=%lu\n", errorName(lastCapture.error),
                    static_cast<unsigned long>(lastCapture.radioOff));
      return;
    }
#if SDR_RAWBURST_ENABLE_RAW32
    const bool sent = raw32Command
                          ? sendRaw32(static_cast<uint16_t>(count))
                          : sendCap20(static_cast<uint16_t>(count));
#else
    const bool sent = sendCap20(static_cast<uint16_t>(count));
#endif
    if (!sent) {
      radioOff();
      return;
    }
#if SDR_RAWBURST_ENABLE_RAW32_PREFILL_SELECTOR
    if (raw32Command) {
      Serial.printf("RAW32END seq=%lu changed=%lu outside=%lu guard=%lu radio_off=%lu prefill=%03X prefill_words=%lu prefill_mismatches=%lu prefill_crc32=%08lX",
                    static_cast<unsigned long>(lastCapture.sequence),
                    static_cast<unsigned long>(lastCapture.changed),
                    static_cast<unsigned long>(lastCapture.outside),
                    static_cast<unsigned long>(lastCapture.guardDamage),
                    static_cast<unsigned long>(lastCapture.radioOff),
                    static_cast<unsigned>(raw32Prefill),
                    static_cast<unsigned long>(lastCapture.prefillReadbackWords),
                    static_cast<unsigned long>(lastCapture.prefillReadbackMismatches),
                    static_cast<unsigned long>(lastCapture.prefillReadbackCrc32));
      printSnapshotDiagnostics();
      printLifecycleDiagnostics();
      Serial.println();
    } else {
      Serial.printf("END seq=%lu changed=%lu outside=%lu guard=%lu radio_off=%lu\n",
                    static_cast<unsigned long>(lastCapture.sequence),
                    static_cast<unsigned long>(lastCapture.changed),
                    static_cast<unsigned long>(lastCapture.outside),
                    static_cast<unsigned long>(lastCapture.guardDamage),
                    static_cast<unsigned long>(lastCapture.radioOff));
    }
#else
#if SDR_RAWBURST_ENABLE_RAW32
    Serial.printf("%s seq=%lu changed=%lu outside=%lu guard=%lu radio_off=%lu\n",
                  raw32Command ? "RAW32END" : "END",
#else
    Serial.printf("END seq=%lu changed=%lu outside=%lu guard=%lu radio_off=%lu\n",
#endif
                  static_cast<unsigned long>(lastCapture.sequence),
                  static_cast<unsigned long>(lastCapture.changed),
                  static_cast<unsigned long>(lastCapture.outside),
                  static_cast<unsigned long>(lastCapture.guardDamage),
                  static_cast<unsigned long>(lastCapture.radioOff));
#endif
    return;
  }
  Serial.print("ERR command\n");
}

}  // namespace

void setup() {
  Serial.begin(SDR_SERIAL_BAUD, SERIAL_8N1);
  Serial.setDebugOutput(false);
  delay(100);
  const bool off = radioOff();
  Serial.printf("READY sdr8266-rawburst %s radio_off=%u map_safe=%u cpu=%u flash=%u\n",
                SDR_FIRMWARE_VERSION, off ? 1u : 0u, memoryMapSafe() ? 1u : 0u,
                ESP.getCpuFreqMHz(), ESP.getFlashChipSize());
}

void loop() {
  static char line[48];
  static uint8_t used = 0;
  while (Serial.available()) {
    const int c = Serial.read();
    if (c == '\n') {
      line[used] = '\0';
      while (used > 0u && line[used - 1u] == '\r') line[--used] = '\0';
      if (used != 0u) handleCommand(line);
      used = 0;
      yield();
    } else if (c >= 32 && c <= 126) {
      if (used + 1u < sizeof(line)) line[used++] = static_cast<char>(c);
      else used = 0;
    } else if (c != '\r') {
      used = 0;
    }
  }
  if (rxReady && static_cast<int32_t>(millis() - rxDeadline) >= 0) radioOff();
  if (preparedCapture.valid &&
      (static_cast<int32_t>(millis() - preparedCapture.expiresAtMs) >= 0 ||
       static_cast<int32_t>(millis() - rxDeadline) >= 0)) {
    radioOff();
  }
  delay(1);
}
