// Finite, receive-only ESP8266 raw-I/Q snapshot experiment.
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
#ifndef SDR_RAWBURST_BANK_LAYOUT_CANDIDATE
#define SDR_RAWBURST_BANK_LAYOUT_CANDIDATE 0
#endif
#ifndef SDR_RAWBURST_BANK32_LAYOUT_CANDIDATE
#define SDR_RAWBURST_BANK32_LAYOUT_CANDIDATE 0
#endif
#ifndef SDR_RAWBURST_ENABLE_RAW32_BANK
#define SDR_RAWBURST_ENABLE_RAW32_BANK 0
#endif
#ifndef SDR_RAWBURST_ENABLE_RAW32_TIME_SYNC
#define SDR_RAWBURST_ENABLE_RAW32_TIME_SYNC 0
#endif
#ifndef SDR_RAWBURST_ENABLE_RAW32_LONGCODE
#define SDR_RAWBURST_ENABLE_RAW32_LONGCODE 0
#endif
#ifndef SDR_RAWBURST_ENABLE_RAW32_GAIN_STEPS
#define SDR_RAWBURST_ENABLE_RAW32_GAIN_STEPS 0
#endif
#ifndef SDR_RAWBURST_BANK_PERIOD_US
#define SDR_RAWBURST_BANK_PERIOD_US 2200u
#endif

#if SDR_RAWBURST_BANK32_LAYOUT_CANDIDATE && !SDR_RAWBURST_BANK_LAYOUT_CANDIDATE
#error "32-row bank layout requires the candidate build mode"
#endif

#if SDR_RAWBURST_BANK_LAYOUT_CANDIDATE
#if SDR_RAWBURST_BANK32_LAYOUT_CANDIDATE
#define SDR_RAWBURST_REPORTED_VERSION "B32x4"
#else
#define SDR_RAWBURST_REPORTED_VERSION "B31x4"
#endif
#else
#define SDR_RAWBURST_REPORTED_VERSION SDR_FIRMWARE_VERSION
#endif

#if SDR_RAWBURST_ENABLE_RAW32_BANK && \
    (!SDR_RAWBURST_ENABLE_RAW32 || !SDR_RAWBURST_BANK_LAYOUT_CANDIDATE || \
     !SDR_RAWBURST_BANK32_LAYOUT_CANDIDATE)
#error "RAW32 bank runtime requires the isolated 32x64 bank candidate"
#endif

#if SDR_RAWBURST_ENABLE_RAW32_BANK
#undef SDR_RAWBURST_REPORTED_VERSION
#if SDR_RAWBURST_ENABLE_RAW32_GAIN_STEPS
#define SDR_RAWBURST_REPORTED_VERSION "BANK32-GAIN-0.1.0"
#elif SDR_RAWBURST_ENABLE_RAW32_LONGCODE
#define SDR_RAWBURST_REPORTED_VERSION "BANK32-0.1.2"
#elif SDR_RAWBURST_ENABLE_RAW32_TIME_SYNC
#define SDR_RAWBURST_REPORTED_VERSION "BANK32-0.1.1"
#else
#define SDR_RAWBURST_REPORTED_VERSION "BANK32-0.1.0"
#endif
#endif

#if SDR_RAWBURST_ENABLE_RAW32_LONGCODE && \
    (!SDR_RAWBURST_ENABLE_RAW32_TIME_SYNC || SDR_RAWBURST_BANK_PERIOD_US != 100000u)
#error "long-code BANK32 profile requires binary timing metadata and 100 ms row spacing"
#endif

#if SDR_RAWBURST_ENABLE_RAW32_GAIN_STEPS && \
    (!SDR_RAWBURST_ENABLE_RAW32_BANK || !SDR_RAWBURST_ENABLE_RAW32_TIME_SYNC || \
     !SDR_RAWBURST_ENABLE_RAW32_LONGCODE || SDR_RAWBURST_BANK_PERIOD_US != 100000u)
#error "gain-step candidate requires the 100 ms BANK32 long-code runtime"
#endif

#if SDR_RAWBURST_ENABLE_RAW32_GAIN_STEPS
struct GainProfileReadback {
  uint32_t pbusBank2Address1;
  uint32_t pbusBank3Address1;
  uint32_t pbusBank3Address2;
  uint32_t layout;
  uint8_t selectedIndex;
  bool verified;
};
#endif

#if SDR_RAWBURST_ENABLE_RAW32_TIME_SYNC && !SDR_RAWBURST_ENABLE_RAW32_BANK
#error "RAW32 CPU clock sync requires the bank runtime"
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
constexpr uint32_t kBankRows = 32u;
constexpr uint32_t kBankSamplesPerRow = 64u;
constexpr uint32_t kBankFirstUs = 1000u;
constexpr uint32_t kBankPeriodUs = SDR_RAWBURST_BANK_PERIOD_US;
constexpr uint32_t kBankMaximumLatenessUs = 1000u;
constexpr uint16_t kBankPreparedPrefill = 0x0b32u;
constexpr int32_t kMaxRxPllOffsetUnits = 12;

#if SDR_RAWBURST_BANK_LAYOUT_CANDIDATE
#if SDR_RAWBURST_BANK32_LAYOUT_CANDIDATE
constexpr uint32_t kBankCandidateRecords = 32u;
constexpr uint32_t kBankCandidateScratchSamples = 0u;
#else
constexpr uint32_t kBankCandidateRecords = 31u;
constexpr uint32_t kBankCandidateScratchSamples = 64u;
#endif
constexpr uint32_t kBankCandidateSamplesPerRecord = 64u;
constexpr uint32_t kBankCandidatePayloadWords =
    kBankCandidateRecords * kBankCandidateSamplesPerRecord;
constexpr uint32_t kBankCandidateUsedWords =
    kBankCandidateScratchSamples + kBankCandidatePayloadWords;

struct BankCandidateMetadata {
  uint32_t start_us;
#if SDR_RAWBURST_ENABLE_RAW32_TIME_SYNC
  uint32_t capture_end_us;
#endif
  uint32_t elapsed_cycles;
  uint32_t status_word;
  uint32_t changed;
};

#if SDR_RAWBURST_ENABLE_RAW32_TIME_SYNC
static_assert(sizeof(BankCandidateMetadata) == 20u,
              "time-synchronized bank metadata must be 20 bytes per record");
#else
static_assert(sizeof(BankCandidateMetadata) == 16u,
              "legacy bank candidate metadata must remain 16 bytes per record");
#endif
#if SDR_RAWBURST_BANK32_LAYOUT_CANDIDATE
static_assert(kBankCandidatePayloadWords == 2048u,
              "32x64 direct-destination payload geometry changed");
#else
static_assert(kBankCandidatePayloadWords == 1984u,
              "31x64 bank payload geometry changed");
#endif
static_assert(kBankCandidateUsedWords == kMaxSamples,
              "bank plus scratch must exactly fit the existing saved buffer");
static_assert(kGuardWords == 16u && kGuardBytes == 64u,
              "bank candidate must preserve the 64-byte hardware guard");
#endif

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
#if SDR_RAWBURST_BANK_LAYOUT_CANDIDATE
__attribute__((used, aligned(4)))
BankCandidateMetadata
    sdr8266_zz_bank_candidate_metadata[kBankCandidateRecords] = {};
static_assert(sizeof(sdr8266_raw_saved_words) == kMaxSamples * sizeof(uint32_t),
              "bank candidate must reuse the existing saved-word allocation");
#endif
#if SDR_RAWBURST_ENABLE_RAW32_GAIN_STEPS
__attribute__((used, aligned(4)))
GainProfileReadback sdr8266_gain_profile_readback = {};
#endif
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
  Cadence,
  Cancelled,
  Lease,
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
  const bool baseLayoutSafe =
      reinterpret_cast<uintptr_t>(&_data_start) == kCaptureBase &&
      reinterpret_cast<uintptr_t>(&sdr8266_raw_capture_storage) == kCaptureBase &&
      reinterpret_cast<uintptr_t>(&sdr8266_raw_capture_storage.guard[0]) ==
          kCaptureBase + kMaxSamples * sizeof(uint32_t) &&
      bssStart >= kCaptureBase + kStorageBytes &&
      savedStart >= bssStart && savedEnd <= bssEnd;
#if SDR_RAWBURST_BANK_LAYOUT_CANDIDATE
  const uintptr_t metadataStart = reinterpret_cast<uintptr_t>(
      sdr8266_zz_bank_candidate_metadata);
  const uintptr_t metadataEnd = metadataStart +
      sizeof(sdr8266_zz_bank_candidate_metadata);
  const bool storageDisjoint = metadataEnd <= savedStart || savedEnd <= metadataStart;
  return baseLayoutSafe && metadataStart >= bssStart && metadataEnd <= bssEnd &&
         storageDisjoint;
#else
  return baseLayoutSafe;
#endif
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

bool initializeReceiver(uint8_t channel, int32_t pllOffsetUnits
#if SDR_RAWBURST_ENABLE_RAW32_GAIN_STEPS
                        , uint8_t gainIndex
#endif
) {
#if SDR_RAWBURST_ENABLE_RAW32_GAIN_STEPS
  if (gainIndex > 2u) return false;
  sdr8266_gain_profile_readback.verified = false;
#endif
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
#if SDR_RAWBURST_ENABLE_RAW32_GAIN_STEPS
  const uint32_t gainPbusBank3Address1 = 0u;
  const uint32_t gainPbusBank3Address2 =
      6u + 8u * static_cast<uint32_t>(gainIndex);
  rom_pbus_force_test(3u, 1u, gainPbusBank3Address1);
  rom_pbus_force_test(3u, 2u, gainPbusBank3Address2);
#else
  rom_pbus_force_test(3u, 1u, 0u);
  rom_pbus_force_test(3u, 2u, 6u);
#endif
  writeReg(kLayout, kExpectedLayout);
  writeReg(kControl, readReg(kControl) & ~kArm);
  delay(2);
#if SDR_RAWBURST_ENABLE_RAW32_GAIN_STEPS
  const uint32_t pbusBank2Address1 = rom_pbus_rd(2u, 1u);
  const uint32_t pbusBank3Address1 = rom_pbus_rd(3u, 1u);
  const uint32_t pbusBank3Address2 = rom_pbus_rd(3u, 2u);
  const uint32_t layoutReadback = readReg(kLayout);
  sdr8266_gain_profile_readback.pbusBank2Address1 = pbusBank2Address1;
  sdr8266_gain_profile_readback.pbusBank3Address1 = pbusBank3Address1;
  sdr8266_gain_profile_readback.pbusBank3Address2 = pbusBank3Address2;
  sdr8266_gain_profile_readback.layout = layoutReadback;
  const bool initialized =
      (readReg(kPbusCommand) & 1u) != 0u &&
      pbusBank2Address1 == 0x1c6u &&
      pbusBank3Address1 == gainPbusBank3Address1 &&
      pbusBank3Address2 == gainPbusBank3Address2 &&
      layoutReadback == kExpectedLayout &&
      (readReg(kControl) & kArm) == 0u;
#else
  const bool initialized =
      (readReg(kPbusCommand) & 1u) != 0u &&
      rom_pbus_rd(2u, 1u) == 0x1c6u &&
      rom_pbus_rd(3u, 1u) == 0u &&
      rom_pbus_rd(3u, 2u) == 6u &&
      readReg(kLayout) == kExpectedLayout &&
      (readReg(kControl) & kArm) == 0u;
#endif
  if (!initialized) {
    radioOff();
    return false;
  }
#if SDR_RAWBURST_ENABLE_RAW32_GAIN_STEPS
  sdr8266_gain_profile_readback.selectedIndex = gainIndex;
  sdr8266_gain_profile_readback.verified = true;
#endif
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

  lastCapture.radioOff = radioOff() ? 1u : 0u;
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
    case CaptureError::Cadence: return "cadence";
    case CaptureError::Cancelled: return "cancelled";
    case CaptureError::Lease: return "lease";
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
#if SDR_RAWBURST_ENABLE_RAW32_GAIN_STEPS
      "\"raw32_gain_steps\":true,\"gain_profile_index\":%u,"
      "\"gain_profile_readback_verified\":%s,"
      "\"gain_pbus_b2_a1\":%lu,\"gain_pbus_b3_a1\":%lu,"
      "\"gain_pbus_b3_a2\":%lu,\"gain_layout\":%lu,"
#endif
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
#if SDR_RAWBURST_ENABLE_RAW32_BANK
      "\"raw32_bank_capable\":true,\"raw32_bank_rows\":32,"
      "\"raw32_bank_samples_per_row\":64,\"raw32_bank_first_us\":1000,"
      "\"raw32_bank_period_us\":%lu,\"raw32_bank_metadata_bytes\":%lu,"
#if SDR_RAWBURST_ENABLE_RAW32_TIME_SYNC
      "\"raw32_bank_time_sync\":true,"
#endif
#if SDR_RAWBURST_ENABLE_RAW32_LONGCODE
      "\"raw32_bank_longcode_profile\":true,"
#endif
#endif
#endif
      "\"data_start\":\"0x%08lx\",\"capture_storage\":\"0x%08lx\","
      "\"saved_words\":\"0x%08lx\",\"bss_end\":\"0x%08lx\","
      "\"map_safe\":%s,\"heap_free\":%u}\n",
      SDR_RAWBURST_REPORTED_VERSION, ESP.getCpuFreqMHz(),
      static_cast<unsigned>(SDR_SERIAL_BAUD), ESP.getFlashChipSize(),
      rxReady ? "rx-idle" : "off",
      rxChannel, static_cast<long>(rxPllOffsetUnits),
#if SDR_RAWBURST_ENABLE_RAW32_GAIN_STEPS
      static_cast<unsigned>(sdr8266_gain_profile_readback.selectedIndex),
      sdr8266_gain_profile_readback.verified ? "true" : "false",
      static_cast<unsigned long>(sdr8266_gain_profile_readback.pbusBank2Address1),
      static_cast<unsigned long>(sdr8266_gain_profile_readback.pbusBank3Address1),
      static_cast<unsigned long>(sdr8266_gain_profile_readback.pbusBank3Address2),
      static_cast<unsigned long>(sdr8266_gain_profile_readback.layout),
#endif
#if SDR_REPORT_PHY_XTAL_SELECTOR
      rxPllXtalSelectorKnown ? static_cast<int>(rxPllXtalSelector) : -1,
      rxPllXtalSelectorKnown ? "true" : "false",
#endif
      rxPllCenterRestoreIssued ? "true" : "false",
      static_cast<unsigned long>(kMaxSamples),
#if SDR_RAWBURST_ENABLE_RAW32_PREPARE_GO
      static_cast<unsigned long>(kRaw32ReadyLeaseMs),
#endif
#if SDR_RAWBURST_ENABLE_RAW32_BANK
      static_cast<unsigned long>(kBankPeriodUs),
      static_cast<unsigned long>(sizeof(sdr8266_zz_bank_candidate_metadata)),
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

#if SDR_RAWBURST_ENABLE_RAW32_GAIN_STEPS
bool parseGainIndex(const char *s, uint8_t &gainIndex) {
  uint32_t parsed = 0;
  if (!parseUnsigned(s, parsed) || parsed > 2u) return false;
  gainIndex = static_cast<uint8_t>(parsed);
  return true;
}
#endif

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
                  "prefill_mismatches=%lu prefill_crc32=%08lX\n",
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
    return;
  }
  const bool off = radioOff();
  Serial.printf("ERR RAW32 verb radio_off=%u\n", off ? 1u : 0u);
}

#if SDR_RAWBURST_ENABLE_RAW32_BANK
uint32_t raw32BankMarker(uint32_t sequence) {
  return (0x5aau << 20) | (0x00050000u ^ ((sequence & 0xfffu) << 4));
}

uint32_t nextCaptureSequence(uint32_t sequence) {
  ++sequence;
  return sequence == 0u ? 1u : sequence;
}

bool raw32BankPrepare(uint32_t nonce) {
  if (operationBusy || !rxReady || preparedCapture.valid ||
      static_cast<int32_t>(millis() - rxDeadline) >= 0 ||
      ESP.getFreeHeap() < kMinHeapBytes || !memoryMapSafe()) return false;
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

  const uint32_t sequence = nextCaptureSequence(captureSequence);
  const uint32_t marker = raw32BankMarker(sequence);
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

  for (uint32_t i = 0; i < kGuardWords; ++i) {
    sdr8266_raw_capture_storage.guard[i] = 0xcafe0000u ^ sequence ^ i;
  }
  captureSequence = sequence;
  preparedCapture.valid = true;
  preparedCapture.sequence = sequence;
  preparedCapture.nonce = nonce;
  preparedCapture.count = static_cast<uint16_t>(kBankSamplesPerRow);
  preparedCapture.prefill = kBankPreparedPrefill;
  preparedCapture.prefillCrc32 = crc;
  preparedCapture.prefillReadbackWords = kMaxSamples;
  preparedCapture.prefillReadbackMismatches = mismatches;
  preparedCapture.expiresAtMs = millis() + kRaw32ReadyLeaseMs;
  return true;
}

enum class BankPoll : uint8_t { None, Abort, Unexpected };

BankPoll pollRaw32BankInput(char *line, size_t &length, bool &overflow) {
  while (Serial.available() > 0) {
    const int byte = Serial.read();
    if (byte < 0) break;
    const char ch = static_cast<char>(byte);
    if (ch == '\r') continue;
    if (ch == '\n') {
      line[length] = '\0';
      const bool abort = !overflow && strcmp(line, "BANK ABORT") == 0;
      length = 0;
      overflow = false;
      line[0] = '\0';
      return abort ? BankPoll::Abort : BankPoll::Unexpected;
    }
    if (length + 1u < 16u) line[length++] = ch;
    else overflow = true;
  }
  return BankPoll::None;
}

bool waitForBankRow(uint32_t epochUs, uint32_t scheduledOffsetUs,
                    uint32_t rxLeaseDeadline, char *abortLine,
                    size_t &abortLength, bool &abortOverflow,
                    CaptureError &error, bool &cancelled) {
  const uint32_t scheduledAt = epochUs + scheduledOffsetUs;
  while (static_cast<int32_t>(micros() - scheduledAt) < 0) {
    const BankPoll input = pollRaw32BankInput(abortLine, abortLength,
                                              abortOverflow);
    if (input != BankPoll::None) {
      error = CaptureError::Cancelled;
      cancelled = input == BankPoll::Abort;
      return false;
    }
    if (static_cast<int32_t>(millis() - rxLeaseDeadline) >= 0) {
      error = CaptureError::Lease;
      return false;
    }
  }
  const BankPoll input = pollRaw32BankInput(abortLine, abortLength,
                                            abortOverflow);
  if (input != BankPoll::None) {
    error = CaptureError::Cancelled;
    cancelled = input == BankPoll::Abort;
    return false;
  }
  if (static_cast<int32_t>(millis() - rxLeaseDeadline) >= 0) {
    error = CaptureError::Lease;
    return false;
  }
  return true;
}

bool raw32BankCaptureRow(uint32_t row, uint32_t sequence,
                         uint32_t marker, uint32_t epochUs,
                         uint32_t rxLeaseDeadline,
                         char *abortLine, size_t &abortLength,
                         bool &abortOverflow, CaptureError &error,
                         bool &cancelled, uint32_t &lateUs) {
  const uint32_t slot = row * kBankSamplesPerRow;
  if (row != 0u) {
    for (uint32_t i = 0; i < kBankSamplesPerRow; ++i) {
      writeReg(kCaptureBase + i * sizeof(uint32_t), marker ^ i);
    }
    for (uint32_t i = 0; i < kBankSamplesPerRow; ++i) {
      if (readReg(kCaptureBase + i * sizeof(uint32_t)) != (marker ^ i)) {
        error = CaptureError::Prefill;
        return false;
      }
    }
  }

  const uint32_t scheduledOffsetUs = kBankFirstUs + row * kBankPeriodUs;
  if (!waitForBankRow(epochUs, scheduledOffsetUs, rxLeaseDeadline,
                      abortLine, abortLength, abortOverflow,
                      error, cancelled)) return false;
  const uint32_t nowUs = micros();
  const int32_t signedLateness = static_cast<int32_t>(
      nowUs - (epochUs + scheduledOffsetUs));
  lateUs = signedLateness > 0 ? static_cast<uint32_t>(signedLateness) : 0u;
  if (lateUs > kBankMaximumLatenessUs) {
    error = CaptureError::Cadence;
    return false;
  }

  for (uint32_t i = 0; i < kGuardWords; ++i) {
    sdr8266_raw_capture_storage.guard[i] = 0xcafe0000u ^ sequence ^ i;
  }
  uint32_t previousStatus;
  __asm__ volatile("rsil %0, 15\n\trsync" : "=a"(previousStatus) :: "memory");
  writeReg(kControl, (kBankSamplesPerRow + 1u) | 0x8000u);
  writeReg(kControl, readReg(kControl) | kArm);
  const uint32_t armed = readReg(kControl);
  const uint32_t startUs = micros() - epochUs;
  const uint32_t started = cycleCounter();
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
#if SDR_RAWBURST_ENABLE_RAW32_TIME_SYNC
  const uint32_t captureEndUs = micros() - epochUs;
#endif
  const uint32_t statusWord = readReg(kStatus);
  writeReg(kControl, readReg(kControl) & ~kArm);
  const uint32_t stopped = readReg(kControl);
  uint32_t changed = 0;
  uint32_t guardDamage = 0;
  for (uint32_t i = 0; i < kBankSamplesPerRow; ++i) {
    const uint32_t word = readReg(kCaptureBase + i * sizeof(uint32_t));
    sdr8266_raw_saved_words[slot + i] = word;
    changed += word != (marker ^ i);
  }
  for (uint32_t i = 0; i < kGuardWords; ++i) {
    guardDamage += sdr8266_raw_capture_storage.guard[i] !=
                   (0xcafe0000u ^ sequence ^ i);
  }
  __asm__ volatile("wsr.ps %0\n\trsync" :: "a"(previousStatus) : "memory");

  if ((stopped & kArm) != 0u) error = CaptureError::Disarm;
  else if ((completed & kDone) == 0u) error = CaptureError::Timeout;
  else if (!observedLow) error = CaptureError::StaleDone;
  else if (((statusWord >> 16) & 0x3fffu) != kBankSamplesPerRow + 1u ||
           (statusWord & 0x3fffu) != kBankSamplesPerRow) {
    error = CaptureError::Count;
  } else if (guardDamage != 0u) error = CaptureError::Overrun;
  else if (changed != kBankSamplesPerRow) error = CaptureError::Unwritten;
  else error = CaptureError::None;

  sdr8266_zz_bank_candidate_metadata[row].start_us = startUs;
#if SDR_RAWBURST_ENABLE_RAW32_TIME_SYNC
  sdr8266_zz_bank_candidate_metadata[row].capture_end_us = captureEndUs;
#endif
  sdr8266_zz_bank_candidate_metadata[row].elapsed_cycles = elapsedCycles;
  sdr8266_zz_bank_candidate_metadata[row].status_word = statusWord;
  sdr8266_zz_bank_candidate_metadata[row].changed = changed;
  return error == CaptureError::None;
}

uint32_t raw32BankMetadataCrc() {
  uint32_t crc = 0xffffffffu;
  const uint32_t words = kBankRows * sizeof(BankCandidateMetadata) /
                         sizeof(uint32_t);
  const uint32_t *metadataWords = reinterpret_cast<const uint32_t *>(
      sdr8266_zz_bank_candidate_metadata);
  for (uint32_t i = 0; i < words; ++i) {
    const uint32_t word = metadataWords[i];
    crc = crc32Byte(crc, static_cast<uint8_t>(word));
    crc = crc32Byte(crc, static_cast<uint8_t>(word >> 8));
    crc = crc32Byte(crc, static_cast<uint8_t>(word >> 16));
    crc = crc32Byte(crc, static_cast<uint8_t>(word >> 24));
  }
  return crc ^ 0xffffffffu;
}

uint32_t raw32BankPayloadCrc() {
  uint32_t crc = 0xffffffffu;
  for (uint32_t i = 0; i < kBankRows * kBankSamplesPerRow; ++i) {
    const uint32_t word = sdr8266_raw_saved_words[i];
    crc = crc32Byte(crc, static_cast<uint8_t>(word));
    crc = crc32Byte(crc, static_cast<uint8_t>(word >> 8));
    crc = crc32Byte(crc, static_cast<uint8_t>(word >> 16));
    crc = crc32Byte(crc, static_cast<uint8_t>(word >> 24));
  }
  return crc ^ 0xffffffffu;
}

bool sendRaw32Bank(uint32_t firstSequence, uint32_t prefillCrc,
                   uint32_t acquisitionUs, uint32_t epochUs, uint32_t changed,
                   uint32_t outside, uint32_t guardDamage,
                   uint32_t maxLatenessUs, bool leaseOk) {
  const uint32_t metadataCrc = raw32BankMetadataCrc();
  const uint32_t payloadCrc = raw32BankPayloadCrc();
  Serial.printf("BANKDATA rows=%lu samples=%lu metadata_bytes=%lu "
                "payload_bytes=%lu metadata_crc32=%08lX "
                "payload_crc32=%08lX first_seq=%lu prefill=5AA\n",
                static_cast<unsigned long>(kBankRows),
                static_cast<unsigned long>(kBankSamplesPerRow),
                static_cast<unsigned long>(sizeof(sdr8266_zz_bank_candidate_metadata)),
                static_cast<unsigned long>(kBankRows * kBankSamplesPerRow * 4u),
                static_cast<unsigned long>(metadataCrc),
                static_cast<unsigned long>(payloadCrc),
                static_cast<unsigned long>(firstSequence));
  Serial.flush();
  const uint8_t *metadataBytes = reinterpret_cast<const uint8_t *>(
      sdr8266_zz_bank_candidate_metadata);
  const size_t metadataSize = sizeof(sdr8266_zz_bank_candidate_metadata);
  if (Serial.write(metadataBytes, metadataSize) != metadataSize) return false;

  uint8_t block[64];
  size_t used = 0;
  for (uint32_t i = 0; i < kBankRows * kBankSamplesPerRow; ++i) {
    const uint32_t word = sdr8266_raw_saved_words[i];
    block[used++] = static_cast<uint8_t>(word);
    block[used++] = static_cast<uint8_t>(word >> 8);
    block[used++] = static_cast<uint8_t>(word >> 16);
    block[used++] = static_cast<uint8_t>(word >> 24);
    if (used == sizeof(block)) {
      if (Serial.write(block, used) != used) return false;
      Serial.flush();
      used = 0;
    }
  }
  if (used != 0u && Serial.write(block, used) != used) return false;
  Serial.flush();
  Serial.printf("BANKEND rows=%lu changed=%lu outside=%lu guard=%lu "
                "radio_off=1 prefill_words=%lu prefill_mismatches=0 "
                "prefill_crc32=%08lX acquisition_us=%lu "
                "max_lateness_us=%lu missed_deadlines=0 lease_ok=%u"
#if SDR_RAWBURST_ENABLE_RAW32_TIME_SYNC
                " epoch_us=%08lX\n",
#else
                "\n",
#endif
                static_cast<unsigned long>(kBankRows),
                static_cast<unsigned long>(changed),
                static_cast<unsigned long>(outside),
                static_cast<unsigned long>(guardDamage),
                static_cast<unsigned long>(kMaxSamples),
                static_cast<unsigned long>(prefillCrc),
                static_cast<unsigned long>(acquisitionUs),
                static_cast<unsigned long>(maxLatenessUs),
                leaseOk ? 1u : 0u
#if SDR_RAWBURST_ENABLE_RAW32_TIME_SYNC
                , static_cast<unsigned long>(epochUs)
#endif
                );
  return true;
}

void executeRaw32Bank(uint32_t nonce) {
  if (!preparedCapture.valid || preparedCapture.prefill != kBankPreparedPrefill ||
      preparedCapture.count != kBankSamplesPerRow ||
      preparedCapture.nonce != nonce ||
      static_cast<int32_t>(millis() - preparedCapture.expiresAtMs) >= 0 ||
      static_cast<int32_t>(millis() - rxDeadline) >= 0 || !rxReady) {
    const bool off = radioOff();
    Serial.printf("ERR BANK token-or-lease radio_off=%u\n", off ? 1u : 0u);
    return;
  }
  const uint32_t firstSequence = preparedCapture.sequence;
  const uint32_t prefillCrc = preparedCapture.prefillCrc32;
  const uint32_t selectedRxDeadline = rxDeadline;
  preparedCapture.valid = false;
  if (operationBusy || ESP.getFreeHeap() < kMinHeapBytes || !memoryMapSafe()) {
    const bool off = radioOff();
    Serial.printf("ERR BANK preflight radio_off=%u\n", off ? 1u : 0u);
    return;
  }
#if SDR_RAWBURST_CPU_MHZ == 160
  if (ESP.getCpuFreqMHz() != kExpectedCpuMHz ||
      (readReg(kCpuClock) & 1u) == 0u) {
#else
  if ((readReg(kCpuClock) & 1u) != 0u) {
#endif
    const bool off = radioOff();
    Serial.printf("ERR BANK clock radio_off=%u\n", off ? 1u : 0u);
    return;
  }
  if ((readReg(kControl) & kArm) != 0u) {
    writeReg(kControl, readReg(kControl) & ~kArm);
    if ((readReg(kControl) & kArm) != 0u) {
      const bool off = radioOff();
      Serial.printf("ERR BANK disarm radio_off=%u\n", off ? 1u : 0u);
      return;
    }
  }

  operationBusy = true;
  memset(sdr8266_zz_bank_candidate_metadata, 0,
         sizeof(sdr8266_zz_bank_candidate_metadata));
  Serial.printf("BANKSTART nonce=%08lX first_seq=%lu rows=%lu samples=%lu "
                "first_us=%lu period_us=%lu\n",
                static_cast<unsigned long>(nonce),
                static_cast<unsigned long>(firstSequence),
                static_cast<unsigned long>(kBankRows),
                static_cast<unsigned long>(kBankSamplesPerRow),
                static_cast<unsigned long>(kBankFirstUs),
                static_cast<unsigned long>(kBankPeriodUs));
  Serial.flush();
  const uint32_t epochUs = micros();
  char abortLine[16] = {};
  size_t abortLength = 0;
  bool abortOverflow = false;
  uint32_t changed = 0;
  uint32_t outside = 0;
  uint32_t guardDamage = 0;
  uint32_t maxLatenessUs = 0;
  uint32_t failedRow = 0xffffffffu;
  CaptureError error = CaptureError::None;
  bool cancelled = false;
  const uint32_t baseMarker = raw32BankMarker(firstSequence);

  for (uint32_t row = 0; row < kBankRows; ++row) {
    const uint32_t sequence = row == 0u
                                  ? firstSequence
                                  : nextCaptureSequence(captureSequence);
    const uint32_t marker = raw32BankMarker(sequence);
    uint32_t rowLatenessUs = 0;
    if (!raw32BankCaptureRow(row, sequence, marker, epochUs,
                             selectedRxDeadline, abortLine, abortLength,
                             abortOverflow, error, cancelled,
                             rowLatenessUs)) {
      failedRow = row;
      break;
    }
    if (rowLatenessUs > maxLatenessUs) maxLatenessUs = rowLatenessUs;
    captureSequence = sequence;
    changed += sdr8266_zz_bank_candidate_metadata[row].changed;
    if (static_cast<int32_t>(millis() - selectedRxDeadline) >= 0) {
      error = CaptureError::Lease;
      failedRow = row;
      break;
    }
  }

  if (error == CaptureError::None) {
    for (uint32_t i = kBankSamplesPerRow; i < kMaxSamples; ++i) {
      outside += readReg(kCaptureBase + i * sizeof(uint32_t)) !=
                 (baseMarker ^ i);
    }
    const uint32_t lastSequence = captureSequence;
    for (uint32_t i = 0; i < kGuardWords; ++i) {
      guardDamage += sdr8266_raw_capture_storage.guard[i] !=
                     (0xcafe0000u ^ lastSequence ^ i);
    }
    if (outside != 0u || guardDamage != 0u) error = CaptureError::Overrun;
    else if (changed != kBankRows * kBankSamplesPerRow)
      error = CaptureError::Unwritten;
  }

  const uint32_t acquisitionUs = micros() - epochUs;
  const bool leaseOk = static_cast<int32_t>(millis() - selectedRxDeadline) < 0;
  if (!leaseOk && error == CaptureError::None) error = CaptureError::Lease;
  if (error != CaptureError::None) {
    const bool off = radioOff();
    operationBusy = false;
    if (cancelled) {
      Serial.printf("ERR BANK aborted row=%lu radio_off=%u\n",
                    static_cast<unsigned long>(failedRow), off ? 1u : 0u);
    } else {
      Serial.printf("ERR BANK row=%lu capture=%s radio_off=%u\n",
                    static_cast<unsigned long>(failedRow), errorName(error),
                    off ? 1u : 0u);
    }
    return;
  }

  const bool off = radioOff();
  operationBusy = false;
  if (!off) {
    Serial.print("ERR BANK final-radio-off radio_off=0\n");
    return;
  }
  if (!sendRaw32Bank(firstSequence, prefillCrc, acquisitionUs, epochUs,
                     changed, outside, guardDamage, maxLatenessUs, leaseOk)) {
    radioOff();
  }
}

void handleRaw32Bank(char *arguments) {
  if (!arguments || !*arguments) {
    const bool off = radioOff();
    Serial.printf("ERR BANK requires PREPARE, GO or ABORT radio_off=%u\n",
                  off ? 1u : 0u);
    return;
  }
  char *separator = strchr(arguments, ' ');
  if (!separator) {
    const bool off = radioOff();
    Serial.printf("ERR BANK syntax radio_off=%u\n", off ? 1u : 0u);
    return;
  }
  *separator++ = '\0';
  const char *verb = arguments;
  char *fields[1] = {};
  if (strcmp(verb, "PREPARE") == 0) {
    uint32_t nonce = 0;
    if (!splitRaw32Fields(separator, fields, 1u) ||
        !parseUpperHex32(fields[0], nonce)) {
      const bool off = radioOff();
      Serial.printf("ERR BANK PREPARE arguments radio_off=%u\n", off ? 1u : 0u);
      return;
    }
    if (!raw32BankPrepare(nonce)) {
      const bool off = radioOff();
      Serial.printf("ERR BANK PREPARE failed radio_off=%u\n", off ? 1u : 0u);
      return;
    }
    Serial.printf("BANKREADY nonce=%08lX first_seq=%lu rows=%lu samples=%lu "
                  "prefill=5AA prefill_words=%lu prefill_mismatches=%lu "
                  "prefill_crc32=%08lX lease_ms=%lu\n",
                  static_cast<unsigned long>(preparedCapture.nonce),
                  static_cast<unsigned long>(preparedCapture.sequence),
                  static_cast<unsigned long>(kBankRows),
                  static_cast<unsigned long>(kBankSamplesPerRow),
                  static_cast<unsigned long>(preparedCapture.prefillReadbackWords),
                  static_cast<unsigned long>(preparedCapture.prefillReadbackMismatches),
                  static_cast<unsigned long>(preparedCapture.prefillCrc32),
                  static_cast<unsigned long>(kRaw32ReadyLeaseMs));
    return;
  }
  if (strcmp(verb, "GO") == 0) {
    uint32_t nonce = 0;
    if (!splitRaw32Fields(separator, fields, 1u) ||
        !parseUpperHex32(fields[0], nonce)) {
      const bool off = radioOff();
      Serial.printf("ERR BANK GO arguments radio_off=%u\n", off ? 1u : 0u);
      return;
    }
    executeRaw32Bank(nonce);
    return;
  }
  if (strcmp(verb, "ABORT") == 0 && !*separator) {
    const bool off = radioOff();
    Serial.printf("ERR BANK no-active-bank radio_off=%u\n", off ? 1u : 0u);
    return;
  }
  const bool off = radioOff();
  Serial.printf("ERR BANK verb radio_off=%u\n", off ? 1u : 0u);
}
#endif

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
  const uint32_t commandReceivedUs = micros();
  char *space = strchr(line, ' ');
  if (space) *space++ = '\0';
#if SDR_RAWBURST_ENABLE_RAW32_TIME_SYNC
  if (strcmp(line, "SYNC") == 0 && !space) {
    if (operationBusy || rxReady) {
      Serial.print("ERR SYNC requires receiver radio off\n");
      return;
    }
    uint8_t response[9] = {'R'};
    memcpy(response + 1, &commandReceivedUs, sizeof(commandReceivedUs));
    const uint32_t responseStartedUs = micros();
    memcpy(response + 5, &responseStartedUs, sizeof(responseStartedUs));
    Serial.write(response, sizeof(response));
    Serial.flush();
    return;
  }
#endif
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
#if SDR_RAWBURST_ENABLE_RAW32_GAIN_STEPS
    char *gainText = nullptr;
    if (offsetText) {
      *offsetText++ = '\0';
      gainText = strchr(offsetText, ' ');
      if (gainText) {
        *gainText++ = '\0';
        if (strchr(gainText, ' ')) {
          const bool off = radioOff();
          Serial.printf("ERR INIT syntax: channel [offset [-12..12] [gain 0..2]] radio_off=%u\n",
                        off ? 1u : 0u);
          return;
        }
      }
    }
#else
    if (offsetText) {
      *offsetText++ = '\0';
      if (strchr(offsetText, ' ')) {
        Serial.print("ERR INIT syntax\n");
        return;
      }
    }
#endif
    uint32_t channel = 0;
    int32_t pllOffsetUnits = 0;
#if SDR_RAWBURST_ENABLE_RAW32_GAIN_STEPS
    uint8_t gainIndex = sdr8266_gain_profile_readback.selectedIndex;
    const bool gainSyntaxOk = !gainText || parseGainIndex(gainText, gainIndex);
    const bool initSyntaxOk =
        parseUnsigned(space, channel) && channel >= 1u && channel <= 13u &&
        (!offsetText || parsePllOffset(offsetText, pllOffsetUnits)) && gainSyntaxOk;
    if (!initSyntaxOk) {
      const bool off = radioOff();
      Serial.printf("ERR INIT channel 1..13 offset -12..12 gain 0..2 radio_off=%u\n",
                    off ? 1u : 0u);
      return;
    }
    // A third positional field explicitly selects the profile. Later INITs
    // without that field reuse the last successfully readback-verified index;
    // zero is the boot default. Profile changes happen only inside INIT.
    const bool ok = initializeReceiver(static_cast<uint8_t>(channel),
                                       pllOffsetUnits, gainIndex);
    if (!ok) radioOff();
    Serial.printf("INIT %s channel=%u lease_ms=%lu gain_profile_index=%u "
                  "gain_profile_readback_verified=%s gain_pbus_b2_a1=%lu "
                  "gain_pbus_b3_a1=%lu gain_pbus_b3_a2=%lu gain_layout=%lu "
                  "rx_pll_offset_units=%ld "
                  "pll_offset_readback=false\n",
                  ok ? "ok" : "failed", wifi_get_channel(),
                  static_cast<unsigned long>(kRxLeaseMs),
                  static_cast<unsigned>(gainIndex),
                  sdr8266_gain_profile_readback.verified ? "true" : "false",
                  static_cast<unsigned long>(sdr8266_gain_profile_readback.pbusBank2Address1),
                  static_cast<unsigned long>(sdr8266_gain_profile_readback.pbusBank3Address1),
                  static_cast<unsigned long>(sdr8266_gain_profile_readback.pbusBank3Address2),
                  static_cast<unsigned long>(sdr8266_gain_profile_readback.layout),
                  static_cast<long>(ok ? rxPllOffsetUnits : 0));
#else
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
#endif
    return;
  }
#if SDR_RAWBURST_ENABLE_RAW32_BANK
  if (strcmp(line, "BANK") == 0) {
    handleRaw32Bank(space);
    return;
  }
#endif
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
      Serial.printf("RAW32END seq=%lu changed=%lu outside=%lu guard=%lu radio_off=%lu prefill=%03X prefill_words=%lu prefill_mismatches=%lu prefill_crc32=%08lX\n",
                    static_cast<unsigned long>(lastCapture.sequence),
                    static_cast<unsigned long>(lastCapture.changed),
                    static_cast<unsigned long>(lastCapture.outside),
                    static_cast<unsigned long>(lastCapture.guardDamage),
                    static_cast<unsigned long>(lastCapture.radioOff),
                    static_cast<unsigned>(raw32Prefill),
                    static_cast<unsigned long>(lastCapture.prefillReadbackWords),
                    static_cast<unsigned long>(lastCapture.prefillReadbackMismatches),
                    static_cast<unsigned long>(lastCapture.prefillReadbackCrc32));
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
                SDR_RAWBURST_REPORTED_VERSION, off ? 1u : 0u, memoryMapSafe() ? 1u : 0u,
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
