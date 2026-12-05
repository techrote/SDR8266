// Receive-only ESP8266 IQ_EST latency-diagnostic specimen. No TX routine is linked or called.
// A capture is finite, bounded and starts only after an explicit operator arm.

#include <Arduino.h>
#include <ESP8266WiFi.h>
#include <user_interface.h>
#include <stdio.h>
#include <string.h>

extern "C" void set_rf_freq_offset(int xtal, int mhz, int off);
extern "C" uint8_t chip6_phy_init_ctrl[];

#ifndef SDR_SERIAL_BAUD
#define SDR_SERIAL_BAUD 115200
#endif
#ifndef SDR_FIRMWARE_VERSION
#define SDR_FIRMWARE_VERSION "dev"
#endif
#ifndef SDR_RX_RAW_REGISTER_CAPTURE
#define SDR_RX_RAW_REGISTER_CAPTURE 0
#endif
#ifndef SDR_RX_RAWREG_ACCEPT_CCOUNT
#define SDR_RX_RAWREG_ACCEPT_CCOUNT 0
#endif
#ifndef SDR_RX_RAWREG_ACCEPT_ACK
#define SDR_RX_RAWREG_ACCEPT_ACK 0
#endif
#ifndef SDR_RX_RAWREG_LATENCY_DIAGNOSTICS
#define SDR_RX_RAWREG_LATENCY_DIAGNOSTICS 0
#endif
#if SDR_RX_RAWREG_ACCEPT_ACK && !SDR_RX_RAWREG_ACCEPT_CCOUNT
#error "raw-register early acknowledgment requires command-accept CCOUNT support"
#endif
#if SDR_RX_RAWREG_LATENCY_DIAGNOSTICS && \
    (!SDR_RX_RAW_REGISTER_CAPTURE || !SDR_RX_RAWREG_ACCEPT_CCOUNT || \
     !SDR_RX_RAWREG_ACCEPT_ACK || SDR_SERIAL_BAUD != 460800)
#error "v0.2.3 timing diagnostics require raw capture, early CCOUNT/ACK, and 460800 baud"
#endif
#if SDR_RX_RAWREG_ACCEPT_ACK
#define RAWREG_EARLY_ACCEPT_INFO_FIELD "\"rawreg_accept_ack_supported\":true,"
#else
#define RAWREG_EARLY_ACCEPT_INFO_FIELD ""
#endif
#if SDR_RX_RAWREG_LATENCY_DIAGNOSTICS
#define RAWREG_LATENCY_INFO_FIELD "\"rawreg_latency_diagnostics_supported\":true,"
#else
#define RAWREG_LATENCY_INFO_FIELD ""
#endif

constexpr uint16_t kRawRegisterOutputLimit = 64;
constexpr uint8_t kRawRegisterMaxDecimation = 16;

#pragma pack(push, 1)
struct RawRegisterRecord {
  uint32_t i_word;
  uint32_t q_word;
  uint32_t e4_word;
};
#pragma pack(pop)

static_assert(sizeof(RawRegisterRecord) == 12, "raw register wire records must be 12 bytes");

#if SDR_RX_RAW_REGISTER_CAPTURE
extern "C" RawRegisterRecord sdr8266_rx_raw_register_capture[
    kRawRegisterOutputLimit * kRawRegisterMaxDecimation];
RawRegisterRecord sdr8266_rx_raw_register_capture[
    kRawRegisterOutputLimit * kRawRegisterMaxDecimation] __attribute__((aligned(4)));
#endif

namespace {
constexpr uint8_t kProtocolVersion = 1;
constexpr uint8_t kIqEstimatorKind = 2;
constexpr uint8_t kIqEnergyKind = 3;
constexpr uint8_t kRxIqMomentKind = 4;
constexpr uint8_t kRawRegisterKind = 5;
constexpr uint16_t kSamplesPerFrame = 64;
#if SDR_RX_RAW_REGISTER_CAPTURE
// The raw-register candidate is a dedicated 64-result diagnostic image. Keep
// its unrelated legacy capture buffers at that same hard output bound.
constexpr uint16_t kMaxSamples = kRawRegisterOutputLimit;
constexpr uint16_t kMaxRxIqMomentOutputSamples = kRawRegisterOutputLimit;
#else
constexpr uint16_t kMaxSamples = 4096;
constexpr uint16_t kMaxRxIqMomentOutputSamples = 2048;
#endif
constexpr uint8_t kMaxDecimation = 16;
// Experimental second ROM IQ_EST mode from the upstream two-mode API.
constexpr uint8_t kIqEstimatorMode = 1;
constexpr int32_t kMaxPllOffsetUnits = 12;
constexpr int32_t kMaxLowIfPllOffsetUnits = 410;
constexpr uint8_t kE4SampleStride = 4;
constexpr uint8_t kRxIqMomentSampleStride = 8;
constexpr uint16_t kMaxE4Samples =
    (kMaxSamples + kE4SampleStride - 1u) / kE4SampleStride;
constexpr uint16_t kMaxRxIqMomentSamples =
    (kMaxRxIqMomentOutputSamples + kRxIqMomentSampleStride - 1u) /
    kRxIqMomentSampleStride;
constexpr uint32_t kArmWindowMs = 15000;
constexpr uint32_t kMaxPayload = kSamplesPerFrame * 8U;
constexpr uint32_t kRawRegistersPerFrame = kMaxPayload / sizeof(RawRegisterRecord);
constexpr uint32_t kRawRegisterMinFreeHeap = 12U * 1024U;
constexpr uint32_t kIqSumI = 0x600005DCu;
constexpr uint32_t kIqSumQ = 0x600005E0u;
constexpr uint32_t kIqEnergy = 0x600005E4u;
constexpr uint32_t kIqControl = 0x6000057Cu;
constexpr uint32_t kIqControlMask = 0xFFFA0001u;
constexpr uint32_t kRxIqMoment0 = 0x60000580u;
constexpr uint32_t kRxIqMoment1 = 0x60000584u;
constexpr uint32_t kRxIqMoment2 = 0x60000588u;
constexpr uint32_t kRxIqMoment3 = 0x6000058Cu;
constexpr uint32_t kPbusCommand = 0x60000594u;
constexpr uint8_t kRxRfGain = 0;
constexpr uint8_t kRxVgaGain = 0;
constexpr char kRxGainProfile[] = "sp8esa-rf0-vga0";
constexpr char kRxGainProfileAgc[] = "agc";

using IqEnableFn = void (*)(uint32_t mode, uint32_t n);
using IqDisableFn = void (*)(void);
static IqEnableFn iqEstimatorEnable = reinterpret_cast<IqEnableFn>(0x40006430u);
static IqDisableFn iqEstimatorDisable = reinterpret_cast<IqDisableFn>(0x40006400u);
static int16_t lowIfSineQuarter[257];

#pragma pack(push, 1)
struct FrameHeader {
  char magic[4];
  uint8_t version;
  uint8_t kind;
  uint32_t sequence;
  uint32_t device_us;
  uint16_t payload_len;
};

struct IqRecord {
  uint32_t cycle_count;
  int16_t i_estimator_x64;
  int16_t q_estimator_x64;
};

struct RxIqMomentRecord {
  uint32_t word[4];
};
#pragma pack(pop)

static_assert(sizeof(FrameHeader) == 16, "wire header must stay 16 bytes");
static_assert(sizeof(IqRecord) == 8, "IQ record must stay 8 bytes");

static IqRecord captureBuffer[kMaxSamples];
static uint32_t energyCaptureBuffer[kMaxE4Samples];
static RxIqMomentRecord rxIqMomentCaptureBuffer[kMaxRxIqMomentSamples];
static bool radioActive = false;
static uint8_t radioChannel = 0;
static int32_t rxPllOffsetUnits = 0;
static bool rxArmed = false;
static bool wifiModeCallOk = false;
static bool wifiForceSleepCallOk = false;
static bool rxGainStateKnown = true;
static bool rxGainFixed = false;
static bool rxGainRestoreOk = true;
static const char *rxCaptureGainProfile = kRxGainProfile;
static uint8_t lastSdkOpmode = 0xff;
static uint32_t armDeadlineMs = 0;
static uint32_t energyMean = 0;
static uint32_t energyMin = 0;
static uint32_t energyMax = 0;
static uint32_t energyCount = 0;
static uint64_t energySum = 0;
static uint32_t rawRegisterAdmissionHeap = 0;
#if SDR_RX_RAWREG_LATENCY_DIAGNOSTICS
static uint32_t rawregLastIqCcount = 0;
static uint32_t rawregRadioOffEntryCcount = 0;
static uint32_t rawregRadioOffReturnCcount = 0;
static uint32_t rawregPreHeaderCcount = 0;
static bool rawregLatencyDiagnosticValid = false;
#endif

uint32_t crc32Update(uint32_t crc, const uint8_t *data, size_t size) {
  for (size_t i = 0; i < size; ++i) {
    crc ^= data[i];
    for (uint8_t bit = 0; bit < 8; ++bit) {
      const uint32_t mask = 0U - (crc & 1U);
      crc = (crc >> 1U) ^ (0xEDB88320U & mask);
    }
  }
  return crc;
}

uint32_t crc32(const FrameHeader &header, const uint8_t *payload, size_t size) {
  uint32_t crc = crc32Update(0xFFFFFFFFU,
      reinterpret_cast<const uint8_t *>(&header), sizeof(header));
  crc = crc32Update(crc, payload, size);
  return ~crc;
}

int16_t saturateI16(int32_t value) {
  if (value > 32767) return 32767;
  if (value < -32768) return -32768;
  return static_cast<int16_t>(value);
}

bool restoreRxAgc() {
  using PbusWorkModeFn = void (*)(void);
  if (*reinterpret_cast<volatile uint32_t *>(kPbusCommand) & 1U) {
    reinterpret_cast<PbusWorkModeFn>(0x40007648u)();
  }
  rxGainRestoreOk =
      (*reinterpret_cast<volatile uint32_t *>(kPbusCommand) & 1U) == 0;
  rxGainFixed = false;
  rxGainStateKnown = rxGainRestoreOk;
  return rxGainRestoreOk;
}

int channelCenterMHz(uint8_t channel) {
  return static_cast<int>(2412u + 5u * (channel - 1u));
}

bool applyRxPllOffset(uint8_t channel, int32_t offsetUnits,
                      int32_t maximumUnits = kMaxPllOffsetUnits) {
  if (offsetUnits < -maximumUnits || offsetUnits > maximumUnits) {
    return false;
  }
  if (offsetUnits == rxPllOffsetUnits) return true;
  if (chip6_phy_init_ctrl[1] > 2u) return false;
  set_rf_freq_offset(chip6_phy_init_ctrl[1], channelCenterMHz(channel),
                     static_cast<int>(offsetUnits));
  delay(20);
  rxPllOffsetUnits = offsetUnits;
  return true;
}

bool setFixedRxGain() {
  using PbusDebugModeFn = void (*)(void);
  using PbusReadFn = uint32_t (*)(uint32_t, uint32_t);
  using PbusForceFn = void (*)(uint32_t, uint32_t, uint32_t);
  const PbusReadFn pbusRead = reinterpret_cast<PbusReadFn>(0x400074D8u);
  const PbusForceFn pbusForce = reinterpret_cast<PbusForceFn>(0x4000747Cu);
  // The upstream receiver method uses PBUS debug mode while RX remains enabled.
  reinterpret_cast<PbusDebugModeFn>(0x4000737Cu)();
  pbusForce(3, 1, 0x00u);  // minimum RF gain stage
  const uint32_t baseband = pbusRead(3, 2);
  pbusForce(3, 2, (baseband & 0x1C7u) | (static_cast<uint32_t>(kRxVgaGain) << 3));
  delay(1);
  const bool debugMode =
      (*reinterpret_cast<volatile uint32_t *>(kPbusCommand) & 1U) != 0;
  const bool rfReadback = (pbusRead(3, 1) & 0x7Fu) == 0x00u;
  const bool vgaReadback = ((pbusRead(3, 2) >> 3) & 0x07u) == kRxVgaGain;
  rxGainStateKnown = debugMode && rfReadback && vgaReadback;
  rxGainFixed = rxGainStateKnown;
  rxGainRestoreOk = true;
  return rxGainStateKnown;
}

void printInfo(const char *type) {
  const uint8_t opmode = wifi_get_opmode();
  lastSdkOpmode = opmode;
  const char *radio = radioActive && opmode == STATION_MODE && rxGainStateKnown ? "rx-idle"
      : (!radioActive && opmode == NULL_MODE && rxGainStateKnown ? "off" : "unknown");
  Serial.printf("{\"type\":\"%s\",\"firmware\":\"sdr8266-rx-iqest\","
                "\"version\":\"%s\",\"protocol\":%u,\"radio\":\"%s\","
                "\"channel\":%u,\"max_samples\":%u,\"max_decimation\":%u,"
                "\"max_rx_iq_moment_samples\":%u,"
                "\"rx_gain_capture_profile\":\"%s\","
                "\"rx_gain_supported_profiles\":[\"%s\",\"%s\"],"
                "\"rx_gain_capture_rf\":%u,\"rx_gain_capture_vga\":%u,"
                "\"rx_pll_offset_supported\":true,\"rx_pll_offset_max_units\":%ld,"
                "\"rx_pll_offset_unit_hz\":976.5625,\"rx_pll_offset_units\":%ld,"
                "\"low_if_capture_supported\":true,\"low_if_window_k\":5,"
                "\"low_if_offset_max_units\":%ld,\"low_if_decimation_range\":[4,512],"
                "\"rx_gain_state\":\"%s\",\"rx_gain_restore_ok\":%s,"
                "\"iq_estimator_mode\":%u,"
                "\"low_if_estimator_mode\":0,"
                "\"record_format\":\"iq-est-i16-iq-v1+e4-u32-stride4-paired-frame-v1\","
                "\"rx_iq_moment_registers_supported\":true,"
                "\"rx_iq_moment_register_semantics_verified\":false,"
                "\"rx_iq_moment_registers\":[\"0x60000580\",\"0x60000584\",\"0x60000588\",\"0x6000058C\"],"
                "\"e4_register\":\"0x600005E4\","
                "\"raw_register_capture_supported\":%s,"
                "\"rawreg_accept_ccount_supported\":%s,"
                RAWREG_EARLY_ACCEPT_INFO_FIELD
                RAWREG_LATENCY_INFO_FIELD
                "\"raw_register_output_limit\":%u,\"raw_register_record_bytes\":%u,"
                "\"raw_register_min_free_heap\":%u,"
                "\"sdk_opmode\":%u,\"sdk_mode_off_readback\":%s,"
                "\"wifi_mode_call_ok\":%s,\"wifi_force_sleep_call_ok\":%s,"
                "\"serial_baud\":%u,"
                "\"chip\":\"ESP8266EX\",\"chip_id\":\"%06lx\","
                "\"cpu_mhz\":%u,\"flash_bytes\":%u,\"heap_free\":%u}\n",
                type, SDR_FIRMWARE_VERSION, kProtocolVersion,
                radio, radioActive ? wifi_get_channel() : 0, kMaxSamples,
                kMaxDecimation, kMaxRxIqMomentOutputSamples,
                kRxGainProfile, kRxGainProfileAgc, kRxGainProfile,
                kRxRfGain, kRxVgaGain,
                static_cast<long>(kMaxPllOffsetUnits), static_cast<long>(rxPllOffsetUnits),
                static_cast<long>(kMaxLowIfPllOffsetUnits),
                rxGainFixed ? "fixed" : (rxGainStateKnown ? "agc" : "unknown"),
                rxGainRestoreOk ? "true" : "false",
                kIqEstimatorMode,
                SDR_RX_RAW_REGISTER_CAPTURE ? "true" : "false",
                SDR_RX_RAWREG_ACCEPT_CCOUNT ? "true" : "false",
                SDR_RX_RAW_REGISTER_CAPTURE ? kRawRegisterOutputLimit : 0u,
                SDR_RX_RAW_REGISTER_CAPTURE ? sizeof(RawRegisterRecord) : 0u,
                SDR_RX_RAW_REGISTER_CAPTURE ? kRawRegisterMinFreeHeap : 0u,
                opmode, opmode == NULL_MODE ? "true" : "false",
                wifiModeCallOk ? "true" : "false",
                wifiForceSleepCallOk ? "true" : "false",
                static_cast<unsigned>(SDR_SERIAL_BAUD),
                static_cast<unsigned long>(ESP.getChipId()), ESP.getCpuFreqMHz(),
                ESP.getFlashChipSize(), ESP.getFreeHeap());
}

bool radioOff() {
  if (radioActive && rxPllOffsetUnits != 0 && radioChannel >= 1 && radioChannel <= 13 &&
      chip6_phy_init_ctrl[1] <= 2u) {
    set_rf_freq_offset(chip6_phy_init_ctrl[1], channelCenterMHz(radioChannel), 0);
    delay(20);
    rxPllOffsetUnits = 0;
  }
  const bool gainRestored = restoreRxAgc();
  wifiModeCallOk = WiFi.mode(WIFI_OFF);
  wifiForceSleepCallOk = WiFi.forceSleepBegin();
  delay(3);
  lastSdkOpmode = wifi_get_opmode();
  const bool sdkModeOff = lastSdkOpmode == NULL_MODE;
  rxArmed = false;
  radioActive = !sdkModeOff;
  radioChannel = sdkModeOff ? 0 : wifi_get_channel();
  // `forceSleepBegin()` may fail after WIFI_OFF has already been selected.
  // Gate radio state on the SDK opmode readback; report helper results apart.
  return sdkModeOff && gainRestored;
}

bool radioReceiveOnly(uint8_t channel, const char *gainProfile) {
  WiFi.persistent(false);
  if (!WiFi.mode(WIFI_STA)) return false;
  wifi_station_set_auto_connect(0);
  wifi_station_disconnect();
  if (!wifi_set_sleep_type(NONE_SLEEP_T)) return false;
  delay(50);
  if (!wifi_set_channel(channel)) return false;
  delay(40);
  if (wifi_get_channel() != channel) return false;
  rxPllOffsetUnits = 0;
  radioActive = true;
  radioChannel = wifi_get_channel();
  if (strcmp(gainProfile, kRxGainProfileAgc) == 0) {
    return restoreRxAgc();
  }
  if (strcmp(gainProfile, kRxGainProfile) == 0) {
    return setFixedRxGain();
  }
  return false;
}

bool acquire(uint8_t channel, uint16_t sampleCount, uint8_t windowK,
             uint8_t decimation, const char *gainProfile, bool includeMoments,
             int32_t pllOffsetUnits, bool includeRawRegisters = false) {
  energyMean = 0;
  energyMin = 0;
  energyMax = 0;
  energyCount = 0;
  energySum = 0;
#if SDR_RX_RAWREG_LATENCY_DIAGNOSTICS
  rawregLatencyDiagnosticValid = false;
#endif
#if SDR_RX_RAW_REGISTER_CAPTURE
  rawRegisterAdmissionHeap = ESP.getFreeHeap();
  if (includeRawRegisters &&
      (sampleCount == 0 || sampleCount > kRawRegisterOutputLimit ||
       (decimation != 1 && decimation != 4 && decimation != kRawRegisterMaxDecimation) ||
       rawRegisterAdmissionHeap < kRawRegisterMinFreeHeap)) {
    const bool off = radioOff();
    Serial.printf("ERR RX_RAWREG_ADMISSION heap_free=%lu minimum=%lu radio=%s\n",
                  static_cast<unsigned long>(rawRegisterAdmissionHeap),
                  static_cast<unsigned long>(kRawRegisterMinFreeHeap),
                  off ? "off" : "unknown");
    return false;
  }
#else
  if (includeRawRegisters) {
    const bool off = radioOff();
    Serial.printf("ERR RX_RAWREG_UNAVAILABLE radio=%s\n", off ? "off" : "unknown");
    return false;
  }
#endif
  if ((!radioActive || radioChannel != channel) &&
      !radioReceiveOnly(channel, gainProfile)) {
    const bool off = radioOff();
    Serial.printf("ERR RX_PHY_INIT radio=%s\n", off ? "off" : "unknown");
    return false;
  }
  if (!applyRxPllOffset(channel, pllOffsetUnits)) {
    const bool off = radioOff();
    Serial.printf("ERR RX_PLL_OFFSET radio=%s\n", off ? "off" : "unknown");
    return false;
  }
  const uint32_t n = (1UL << windowK) - 1UL;
  uint32_t rawIndex = 0;
  for (uint16_t index = 0; index < sampleCount; ++index) {
    int64_t sumI = 0;
    int64_t sumQ = 0;
    uint64_t energyGroup = 0;
    uint32_t cycles = 0;
    for (uint8_t d = 0; d < decimation; ++d, ++rawIndex) {
      iqEstimatorEnable(kIqEstimatorMode, n);
      const uint32_t rawIWord = *reinterpret_cast<volatile uint32_t *>(kIqSumI);
      const uint32_t rawQWord = *reinterpret_cast<volatile uint32_t *>(kIqSumQ);
      const int32_t rawI = static_cast<int32_t>(rawIWord);
      const int32_t rawQ = static_cast<int32_t>(rawQWord);
      const uint32_t energy = *reinterpret_cast<volatile uint32_t *>(kIqEnergy);
#if SDR_RX_RAW_REGISTER_CAPTURE
      if (includeRawRegisters) {
        sdr8266_rx_raw_register_capture[rawIndex] = {rawIWord, rawQWord, energy};
      }
#endif
      if (includeMoments && d + 1u == decimation &&
          (index % kRxIqMomentSampleStride) == 0) {
        RxIqMomentRecord &record =
            rxIqMomentCaptureBuffer[index / kRxIqMomentSampleStride];
        record.word[0] = *reinterpret_cast<volatile uint32_t *>(kRxIqMoment0);
        record.word[1] = *reinterpret_cast<volatile uint32_t *>(kRxIqMoment1);
        record.word[2] = *reinterpret_cast<volatile uint32_t *>(kRxIqMoment2);
        record.word[3] = *reinterpret_cast<volatile uint32_t *>(kRxIqMoment3);
      }
      cycles = ESP.getCycleCount();
      iqEstimatorDisable();
      // IQ_EST sums are signed. Each window mean is in x64 estimator codes;
      // averaging those means preserves units while reducing the output rate.
      sumI += rawI >> windowK;
      sumQ += rawQ >> windowK;
      energyGroup += energy;
      if (energyCount == 0) {
        energyMin = energy;
        energyMax = energy;
      } else {
        if (energy < energyMin) energyMin = energy;
        if (energy > energyMax) energyMax = energy;
      }
      energySum += energy;
      ++energyCount;
      if ((rawIndex & 255U) == 255U) ESP.wdtFeed();
    }
    const uint32_t energy = static_cast<uint32_t>(energyGroup / decimation);
    captureBuffer[index].cycle_count = cycles;
    captureBuffer[index].i_estimator_x64 = saturateI16(static_cast<int32_t>(sumI / decimation));
    captureBuffer[index].q_estimator_x64 = saturateI16(static_cast<int32_t>(sumQ / decimation));
    if ((index % kE4SampleStride) == 0) {
      energyCaptureBuffer[index / kE4SampleStride] = energy;
    }
  }
  energyMean = static_cast<uint32_t>(energySum / energyCount);
#if SDR_RX_RAWREG_LATENCY_DIAGNOSTICS
  if (includeRawRegisters) {
    rawregLastIqCcount = captureBuffer[sampleCount - 1U].cycle_count;
    rawregRadioOffEntryCcount = ESP.getCycleCount();
  }
#endif
  const bool off = radioOff();
#if SDR_RX_RAWREG_LATENCY_DIAGNOSTICS
  if (includeRawRegisters) {
    rawregRadioOffReturnCcount = ESP.getCycleCount();
    rawregLatencyDiagnosticValid = off;
  }
#endif
  if (!off) Serial.println("ERR RX_SHUTDOWN radio=unknown");
  return off;
}

void sendFrame(uint8_t kind, uint32_t sequence, const uint8_t *payload,
               uint16_t payloadLength, uint32_t timestampUs) {
  FrameHeader header{{'S', '2', '6', 'B'}, kProtocolVersion, kind,
                     sequence, timestampUs, payloadLength};
  const uint32_t checksum = crc32(header, payload, payloadLength);
  Serial.write(reinterpret_cast<const uint8_t *>(&header), sizeof(header));
  Serial.write(payload, payloadLength);
  Serial.write(reinterpret_cast<const uint8_t *>(&checksum), sizeof(checksum));
}

void initializeLowIfTable() {
  if (lowIfSineQuarter[256] != 0) return;
  for (uint16_t index = 0; index <= 256; ++index) {
    lowIfSineQuarter[index] = static_cast<int16_t>(
        lroundf(16383.0f * sinf(index * 1.5707963268f / 256.0f)));
  }
}

int16_t lowIfSineAt(uint32_t phase) {
  phase &= 1023U;
  const uint32_t quadrant = phase >> 8;
  const uint32_t offset = phase & 255U;
  if (quadrant == 0) return lowIfSineQuarter[offset];
  if (quadrant == 1) return lowIfSineQuarter[256U - offset];
  if (quadrant == 2) return static_cast<int16_t>(-lowIfSineQuarter[offset]);
  return static_cast<int16_t>(-lowIfSineQuarter[256U - offset]);
}

// Independent low-IF receiver reconstruction. A 32-conversion IQ_EST window
// is started directly through its control register; the preceding result is
// DC-corrected, mixed using cycle-counter phase and passed through a two-stage
// CIC decimator while the next hardware window is running. Samples and E4 are
// held in the same bounded buffers as finite IQ_EST capture, then radio-off is
// verified before serial transfer.
void acquireLowIf(uint8_t channel, uint16_t sampleCount, uint16_t decimation,
                 uint32_t requestedIfHz, int32_t pllOffsetUnits) {
  initializeLowIfTable();
  energyMean = 0;
  energyMin = 0;
  energyMax = 0;
  energyCount = 0;
  energySum = 0;

  const uint8_t cpuMHz = ESP.getCpuFreqMHz();
  const uint32_t cpuHz = static_cast<uint32_t>(cpuMHz) * 1000000UL;
  const uint64_t ncoNumerator =
      static_cast<uint64_t>(-static_cast<int64_t>(pllOffsetUnits)) * 1000000ULL;
  const uint32_t phaseStep = static_cast<uint32_t>(
      (ncoNumerator << 32) / (1024ULL * cpuHz));
  const int64_t cicNormalization = static_cast<int64_t>(decimation) * decimation;
  constexpr uint32_t windowN = 31;  // 32 ADC conversions, k=5

  int32_t dcI = 0;
  int32_t dcQ = 0;
  uint32_t i1 = 0, i2 = 0, q1 = 0, q2 = 0;
  uint32_t previousI2 = 0, previousQ2 = 0;
  uint32_t previousCi = 0, previousCq = 0;
  int32_t previousI = 0, previousQ = 0;
  uint32_t previousEnergy = 0;
  uint32_t previousCycle = 0;
  uint32_t decimationCount = 0;
  uint32_t outputs = 0;
  bool havePrevious = false;

  const uint32_t savedPs = xt_rsil(15);
  *reinterpret_cast<volatile uint32_t *>(kIqControl) =
      *reinterpret_cast<volatile uint32_t *>(kIqControl) | 1U;

  for (uint32_t loop = 0; outputs < sampleCount; ++loop) {
    const uint32_t cycle = ESP.getCycleCount();
    *reinterpret_cast<volatile uint32_t *>(kIqControl) =
        (*reinterpret_cast<volatile uint32_t *>(kIqControl) & kIqControlMask) |
        (windowN << 2) | 2U;

    if (havePrevious) {
      dcI += ((previousI << 8) - dcI) >> 11;
      dcQ += ((previousQ << 8) - dcQ) >> 11;
      const int32_t correctedI = previousI - (dcI >> 8);
      const int32_t correctedQ = previousQ - (dcQ >> 8);
      const uint32_t phase = (previousCycle * phaseStep) >> 22;
      const int32_t sine = lowIfSineAt(phase);
      const int32_t cosine = lowIfSineAt(phase + 256U);
      // Preserve the upstream path's approximately 32x relative sample scale,
      // while constraining CIC input so its second difference stays in signed
      // 32-bit range for every advertised D through 512. Any input outside this
      // clamp would saturate the final signed-i16 output at the selected gain.
      const int32_t boundedI = saturateI16(correctedI);
      const int32_t boundedQ = saturateI16(correctedQ);
      i1 += static_cast<uint32_t>(
          (boundedI * cosine + boundedQ * sine) >> 18);
      q1 += static_cast<uint32_t>(
          (boundedQ * cosine - boundedI * sine) >> 18);
      i2 += i1;
      q2 += q1;

      if (++decimationCount == decimation) {
        decimationCount = 0;
        const uint32_t ci = i2 - previousI2;
        const uint32_t cq = q2 - previousQ2;
        previousI2 = i2;
        previousQ2 = q2;
        // The Q14 LUT times the >>18 mixer is approximately input/16. CIC
        // modulo arithmetic is exact here because the bounded two-comb output
        // is at most 4096 * D^2 <= 2^30. Normalize by actual D^2 (not rounded
        // powers of two) and restore the relative output scale of about 32x.
        const int32_t cicI = static_cast<int32_t>(ci - previousCi);
        const int32_t cicQ = static_cast<int32_t>(cq - previousCq);
        const int32_t filteredI = saturateI16(static_cast<int32_t>(
            (static_cast<int64_t>(cicI) * 512) / cicNormalization));
        const int32_t filteredQ = saturateI16(static_cast<int32_t>(
            (static_cast<int64_t>(cicQ) * 512) / cicNormalization));
        previousCi = ci;
        previousCq = cq;
        captureBuffer[outputs].cycle_count = previousCycle;
        captureBuffer[outputs].i_estimator_x64 = saturateI16(filteredI);
        captureBuffer[outputs].q_estimator_x64 = saturateI16(filteredQ);
        if ((outputs % kE4SampleStride) == 0) {
          energyCaptureBuffer[outputs / kE4SampleStride] = previousEnergy;
        }
        if (energyCount == 0) {
          energyMin = previousEnergy;
          energyMax = previousEnergy;
        } else {
          if (previousEnergy < energyMin) energyMin = previousEnergy;
          if (previousEnergy > energyMax) energyMax = previousEnergy;
        }
        energySum += previousEnergy;
        ++energyCount;
        ++outputs;
      }
    }

    while (!(*reinterpret_cast<volatile uint32_t *>(kIqControl) & 0x80000000U)) {}
    previousI = static_cast<int32_t>(
        *reinterpret_cast<volatile uint32_t *>(kIqSumI)) >> 8;
    previousQ = static_cast<int32_t>(
        *reinterpret_cast<volatile uint32_t *>(kIqSumQ)) >> 8;
    previousEnergy = *reinterpret_cast<volatile uint32_t *>(kIqEnergy);
    *reinterpret_cast<volatile uint32_t *>(kIqControl) =
        (*reinterpret_cast<volatile uint32_t *>(kIqControl) & kIqControlMask) |
        (windowN << 2);
    previousCycle = cycle;
    havePrevious = true;
    if ((loop & 4095U) == 0) ESP.wdtFeed();
  }

  *reinterpret_cast<volatile uint32_t *>(kIqControl) =
      (*reinterpret_cast<volatile uint32_t *>(kIqControl) & kIqControlMask & ~1U) |
      0x1000U;
  xt_wsr_ps(savedPs);
  energyMean = energyCount ? static_cast<uint32_t>(energySum / energyCount) : 0;
}

void transmitLowIfCapture(uint8_t channel, uint16_t sampleCount,
                          uint16_t decimation, uint32_t requestedIfHz,
                          int32_t pllOffsetUnits) {
  const uint16_t frameCount =
      (sampleCount + kSamplesPerFrame - 1U) / kSamplesPerFrame;
  const uint16_t frames = static_cast<uint16_t>(frameCount * 2U);
  const uint16_t e4Count =
      (sampleCount + kE4SampleStride - 1U) / kE4SampleStride;
  const int32_t realizedIfHz = static_cast<int32_t>(
      (static_cast<int64_t>(-pllOffsetUnits) * 1000000LL) / 1024LL);
  Serial.printf("RX_BEGIN_LOWIF frames=%u sample_count=%u channel=%u if_requested_hz=%lu "
                "if_realized_hz=%ld pll_offset_units=%ld decimation=%u cpu_mhz=%u "
                "scale=relative-i16 e4_count=%lu e4_mean_u32=%lu e4_min_u32=%lu "
                "e4_max_u32=%lu e4_series_count=%u e4_series_stride=%u "
                "iq_frames=%u e4_frames=%u\n",
                frames, sampleCount, channel,
                static_cast<unsigned long>(requestedIfHz),
                static_cast<long>(realizedIfHz), static_cast<long>(pllOffsetUnits),
                decimation, ESP.getCpuFreqMHz(),
                static_cast<unsigned long>(energyCount),
                static_cast<unsigned long>(energyMean),
                static_cast<unsigned long>(energyMin),
                static_cast<unsigned long>(energyMax), e4Count,
                kE4SampleStride, frameCount, frameCount);
  Serial.flush();
  for (uint16_t frameIndex = 0; frameIndex < frameCount; ++frameIndex) {
    const uint16_t first = frameIndex * kSamplesPerFrame;
    const uint16_t remaining = sampleCount - first;
    const uint16_t records = remaining < kSamplesPerFrame ? remaining : kSamplesPerFrame;
    const uint16_t iqBytes = records * sizeof(IqRecord);
    const uint16_t energyRecords =
        (records + kE4SampleStride - 1U) / kE4SampleStride;
    const uint32_t sequence = static_cast<uint32_t>(frameIndex) * 2U;
    const uint32_t timestampUs =
        captureBuffer[first].cycle_count / ESP.getCpuFreqMHz();
    sendFrame(kIqEstimatorKind, sequence,
              reinterpret_cast<const uint8_t *>(&captureBuffer[first]),
              iqBytes, timestampUs);
    sendFrame(kIqEnergyKind, sequence + 1U,
              reinterpret_cast<const uint8_t *>(
                  &energyCaptureBuffer[first / kE4SampleStride]),
              energyRecords * sizeof(uint32_t), timestampUs);
    if ((frameIndex & 7U) == 7U) yield();
  }
  Serial.flush();
  Serial.println("RX_END radio=off");
}

void capture(uint8_t channel, uint16_t sampleCount, uint8_t windowK,
             uint8_t decimation, const char *gainProfile, bool includeMoments,
             int32_t pllOffsetUnits, bool includeRawRegisters = false,
             uint32_t commandAcceptCcount = 0) {
  rxArmed = false;
  if (!acquire(channel, sampleCount, windowK, decimation, gainProfile,
               includeMoments, pllOffsetUnits, includeRawRegisters)) return;

  const uint16_t frameCount = (sampleCount + kSamplesPerFrame - 1U) / kSamplesPerFrame;
  const uint16_t framesPerOutputBlock = includeMoments ? 3U : 2U;
  const uint16_t rawRegisterCount = includeRawRegisters
      ? static_cast<uint16_t>(sampleCount * decimation) : 0U;
  const uint16_t rawRegisterFrameCount = includeRawRegisters
      ? static_cast<uint16_t>((rawRegisterCount + kRawRegistersPerFrame - 1U) /
                              kRawRegistersPerFrame)
      : 0U;
  const uint16_t totalFrameCount =
      frameCount * framesPerOutputBlock + rawRegisterFrameCount;
  const uint16_t momentSeriesCount =
      (sampleCount + kRxIqMomentSampleStride - 1U) / kRxIqMomentSampleStride;
  const uint16_t e4SeriesCount =
      (sampleCount + kE4SampleStride - 1U) / kE4SampleStride;
#if SDR_RX_RAWREG_LATENCY_DIAGNOSTICS
  if (includeRawRegisters && rawregLatencyDiagnosticValid) {
    rawregPreHeaderCcount = ESP.getCycleCount();
  }
#endif
  if (includeRawRegisters) {
#if SDR_RX_RAWREG_ACCEPT_CCOUNT
    Serial.printf("RX_BEGIN_RAWREG frames=%u sample_count=%u channel=%u k=%u cpu_mhz=%u scale=x64 "
                  "decimation=%u raw_sample_count=%u "
                  "e4_count=%lu e4_mean_u32=%lu e4_min_u32=%lu e4_max_u32=%lu "
                  "e4_series_count=%u e4_series_stride=%u iq_frames=%u e4_frames=%u "
                  "rawreg_count=%u rawreg_frames=%u rawreg_record_bytes=%u "
                  "rawreg_records_per_frame=%u rawreg_command_accept_ccount=%lu "
                  "rawreg_first_iq_ccount=%lu rawreg_accept_to_first_iq_cycles=%lu "
                  "rawreg_admission_heap=%lu pll_offset_units=%ld\n",
                  static_cast<unsigned>(totalFrameCount), sampleCount, channel,
                  windowK, ESP.getCpuFreqMHz(), decimation,
                  static_cast<unsigned>(rawRegisterCount),
                  static_cast<unsigned long>(energyCount),
                  static_cast<unsigned long>(energyMean),
                  static_cast<unsigned long>(energyMin),
                  static_cast<unsigned long>(energyMax),
                  static_cast<unsigned>(e4SeriesCount), kE4SampleStride,
                  static_cast<unsigned>(frameCount), static_cast<unsigned>(frameCount),
                  static_cast<unsigned>(rawRegisterCount),
                  static_cast<unsigned>(rawRegisterFrameCount),
                  static_cast<unsigned>(sizeof(RawRegisterRecord)),
                  static_cast<unsigned>(kRawRegistersPerFrame),
                  static_cast<unsigned long>(commandAcceptCcount),
                  static_cast<unsigned long>(captureBuffer[0].cycle_count),
                  static_cast<unsigned long>(static_cast<uint32_t>(
                      captureBuffer[0].cycle_count - commandAcceptCcount)),
                  static_cast<unsigned long>(rawRegisterAdmissionHeap),
                  static_cast<long>(pllOffsetUnits));
#else
    Serial.printf("RX_BEGIN_RAWREG frames=%u sample_count=%u channel=%u k=%u cpu_mhz=%u scale=x64 "
                  "decimation=%u raw_sample_count=%u "
                  "e4_count=%lu e4_mean_u32=%lu e4_min_u32=%lu e4_max_u32=%lu "
                  "e4_series_count=%u e4_series_stride=%u iq_frames=%u e4_frames=%u "
                  "rawreg_count=%u rawreg_frames=%u rawreg_record_bytes=%u "
                  "rawreg_records_per_frame=%u rawreg_admission_heap=%lu "
                  "pll_offset_units=%ld\n",
                  static_cast<unsigned>(totalFrameCount), sampleCount, channel,
                  windowK, ESP.getCpuFreqMHz(), decimation,
                  static_cast<unsigned>(rawRegisterCount),
                  static_cast<unsigned long>(energyCount),
                  static_cast<unsigned long>(energyMean),
                  static_cast<unsigned long>(energyMin),
                  static_cast<unsigned long>(energyMax),
                  static_cast<unsigned>(e4SeriesCount), kE4SampleStride,
                  static_cast<unsigned>(frameCount), static_cast<unsigned>(frameCount),
                  static_cast<unsigned>(rawRegisterCount),
                  static_cast<unsigned>(rawRegisterFrameCount),
                  static_cast<unsigned>(sizeof(RawRegisterRecord)),
                  static_cast<unsigned>(kRawRegistersPerFrame),
                  static_cast<unsigned long>(rawRegisterAdmissionHeap),
                  static_cast<long>(pllOffsetUnits));
#endif
  } else if (includeMoments && decimation == 1) {
    Serial.printf("RX_BEGIN frames=%u sample_count=%u channel=%u k=%u cpu_mhz=%u scale=x64 "
                  "e4_count=%lu e4_mean_u32=%lu e4_min_u32=%lu e4_max_u32=%lu "
                  "e4_series_count=%u e4_series_stride=%u iq_frames=%u e4_frames=%u "
                  "moment_series_count=%u moment_series_stride=%u moment_frames=%u "
                  "pll_offset_units=%ld\n",
                  static_cast<unsigned>(totalFrameCount), sampleCount, channel,
                  windowK, ESP.getCpuFreqMHz(),
                  static_cast<unsigned long>(energyCount),
                  static_cast<unsigned long>(energyMean),
                  static_cast<unsigned long>(energyMin),
                  static_cast<unsigned long>(energyMax),
                  static_cast<unsigned>(e4SeriesCount), kE4SampleStride,
                  frameCount, frameCount, momentSeriesCount,
                  kRxIqMomentSampleStride, frameCount,
                  static_cast<long>(pllOffsetUnits));
  } else if (includeMoments) {
    Serial.printf("RX_BEGIN frames=%u sample_count=%u channel=%u k=%u cpu_mhz=%u scale=x64 "
                  "decimation=%u raw_sample_count=%lu "
                  "e4_count=%lu e4_mean_u32=%lu e4_min_u32=%lu e4_max_u32=%lu "
                  "e4_series_count=%u e4_series_stride=%u iq_frames=%u e4_frames=%u "
                  "moment_series_count=%u moment_series_stride=%u moment_frames=%u "
                  "pll_offset_units=%ld\n",
                  static_cast<unsigned>(totalFrameCount), sampleCount, channel,
                  windowK, ESP.getCpuFreqMHz(), decimation,
                  static_cast<unsigned long>(sampleCount * decimation),
                  static_cast<unsigned long>(energyCount),
                  static_cast<unsigned long>(energyMean),
                  static_cast<unsigned long>(energyMin),
                  static_cast<unsigned long>(energyMax),
                  e4SeriesCount, kE4SampleStride, frameCount, frameCount,
                  momentSeriesCount, kRxIqMomentSampleStride, frameCount,
                  static_cast<long>(pllOffsetUnits));
  } else if (decimation == 1) {
    Serial.printf("RX_BEGIN frames=%u sample_count=%u channel=%u k=%u cpu_mhz=%u scale=x64 "
                  "e4_count=%lu e4_mean_u32=%lu e4_min_u32=%lu e4_max_u32=%lu "
                  "e4_series_count=%u e4_series_stride=%u iq_frames=%u e4_frames=%u "
                  "pll_offset_units=%ld\n",
                  static_cast<unsigned>(totalFrameCount), sampleCount, channel,
                  windowK, ESP.getCpuFreqMHz(),
                  static_cast<unsigned long>(energyCount),
                  static_cast<unsigned long>(energyMean),
                  static_cast<unsigned long>(energyMin),
                  static_cast<unsigned long>(energyMax),
                  static_cast<unsigned>((sampleCount + kE4SampleStride - 1u) / kE4SampleStride),
                  kE4SampleStride, frameCount, frameCount,
                  static_cast<long>(pllOffsetUnits));
  } else {
    Serial.printf("RX_BEGIN frames=%u sample_count=%u channel=%u k=%u cpu_mhz=%u scale=x64 "
                  "decimation=%u raw_sample_count=%lu "
                  "e4_count=%lu e4_mean_u32=%lu e4_min_u32=%lu e4_max_u32=%lu "
                  "e4_series_count=%u e4_series_stride=%u iq_frames=%u e4_frames=%u "
                  "pll_offset_units=%ld\n",
                  static_cast<unsigned>(totalFrameCount), sampleCount, channel,
                  windowK, ESP.getCpuFreqMHz(), decimation,
                  static_cast<unsigned long>(sampleCount * decimation),
                  static_cast<unsigned long>(energyCount),
                  static_cast<unsigned long>(energyMean),
                  static_cast<unsigned long>(energyMin),
                  static_cast<unsigned long>(energyMax),
                  static_cast<unsigned>((sampleCount + kE4SampleStride - 1u) / kE4SampleStride),
                  kE4SampleStride, frameCount, frameCount,
                  static_cast<long>(pllOffsetUnits));
  }
  Serial.flush();
  for (uint16_t frameIndex = 0; frameIndex < frameCount; ++frameIndex) {
    const uint16_t first = frameIndex * kSamplesPerFrame;
    const uint16_t remaining = sampleCount - first;
    const uint16_t records = remaining < kSamplesPerFrame ? remaining : kSamplesPerFrame;
    const uint16_t bytes = records * sizeof(IqRecord);
    const uint32_t framesPerBlock = includeMoments ? 3u : 2u;
    const uint32_t sequence = static_cast<uint32_t>(frameIndex) * framesPerBlock;
    const uint32_t timestampUs = captureBuffer[first].cycle_count / ESP.getCpuFreqMHz();
    sendFrame(kIqEstimatorKind, sequence,
              reinterpret_cast<const uint8_t *>(&captureBuffer[first]),
              bytes, timestampUs);
    const uint16_t energyRecords =
        (records + kE4SampleStride - 1u) / kE4SampleStride;
    const uint16_t energyBytes = energyRecords * sizeof(uint32_t);
    sendFrame(kIqEnergyKind, sequence + 1u,
              reinterpret_cast<const uint8_t *>(
                  &energyCaptureBuffer[first / kE4SampleStride]),
              energyBytes, timestampUs);
    if (includeMoments) {
      const uint16_t momentRecords =
          (records + kRxIqMomentSampleStride - 1U) / kRxIqMomentSampleStride;
      const uint16_t momentBytes = momentRecords * sizeof(RxIqMomentRecord);
      sendFrame(kRxIqMomentKind, sequence + 2u,
                reinterpret_cast<const uint8_t *>(
                    &rxIqMomentCaptureBuffer[first / kRxIqMomentSampleStride]),
                momentBytes, timestampUs);
    }
    if ((frameIndex & 7U) == 7U) yield();
  }
#if SDR_RX_RAW_REGISTER_CAPTURE
  if (includeRawRegisters) {
    for (uint16_t frameIndex = 0; frameIndex < rawRegisterFrameCount; ++frameIndex) {
      const uint16_t first = frameIndex * kRawRegistersPerFrame;
      const uint16_t remaining = rawRegisterCount - first;
      const uint16_t records = remaining < kRawRegistersPerFrame
          ? remaining : kRawRegistersPerFrame;
      const uint16_t bytes = records * sizeof(RawRegisterRecord);
      const uint32_t sequence = static_cast<uint32_t>(frameCount) *
                                    framesPerOutputBlock + frameIndex;
      const uint32_t timestampUs =
          captureBuffer[0].cycle_count / ESP.getCpuFreqMHz();
      sendFrame(kRawRegisterKind, sequence,
                reinterpret_cast<const uint8_t *>(
                    &sdr8266_rx_raw_register_capture[first]),
                bytes, timestampUs);
      if ((frameIndex & 7U) == 7U) yield();
    }
  }
#endif
  Serial.flush();
  const bool sdkOff = wifi_get_opmode() == NULL_MODE;
#if SDR_RX_RAWREG_LATENCY_DIAGNOSTICS
  if (includeRawRegisters && rawregLatencyDiagnosticValid) {
    Serial.printf("RX_END radio=%s timing=ccount-v1 cpu_mhz=%u last_iq_ccount=%lu "
                  "off_entry_ccount=%lu off_return_ccount=%lu pre_header_ccount=%lu\n",
                  sdkOff ? "off" : "unknown",
                  static_cast<unsigned>(ESP.getCpuFreqMHz()),
                  static_cast<unsigned long>(rawregLastIqCcount),
                  static_cast<unsigned long>(rawregRadioOffEntryCcount),
                  static_cast<unsigned long>(rawregRadioOffReturnCcount),
                  static_cast<unsigned long>(rawregPreHeaderCcount));
    return;
  }
#endif
  Serial.printf("RX_END radio=%s\n", sdkOff ? "off" : "unknown");
}

bool captureLowIf(uint8_t channel, uint16_t sampleCount, uint32_t requestedIfHz,
                  uint16_t decimation) {
  const int32_t offsetUnits = -static_cast<int32_t>(
      (static_cast<uint64_t>(requestedIfHz) * 1024ULL + 500000ULL) / 1000000ULL);
  if ((!radioActive || radioChannel != channel) &&
      !radioReceiveOnly(channel, rxCaptureGainProfile)) {
    const bool off = radioOff();
    Serial.printf("ERR RX_LOWIF_PHY_INIT radio=%s\n", off ? "off" : "unknown");
    return false;
  }
  if (!applyRxPllOffset(channel, offsetUnits, kMaxLowIfPllOffsetUnits)) {
    const bool off = radioOff();
    Serial.printf("ERR RX_LOWIF_PLL_OFFSET radio=%s\n", off ? "off" : "unknown");
    return false;
  }
  acquireLowIf(channel, sampleCount, decimation, requestedIfHz, offsetUnits);
  if (!radioOff()) {
    Serial.println("ERR RX_LOWIF_SHUTDOWN radio=unknown");
    return false;
  }
  transmitLowIfCapture(channel, sampleCount, decimation, requestedIfHz, offsetUnits);
  return true;
}

void handleCommand(String command) {
  command.trim();
  if (command == "INFO") {
    printInfo("info");
    return;
  }
  if (command == "RX ARM OWNED_FIXTURE") {
    rxCaptureGainProfile = kRxGainProfile;
    rxArmed = true;
    armDeadlineMs = millis() + kArmWindowMs;
    Serial.printf("RX_ARMED window_ms=%lu fixture_ack=required\n",
                  static_cast<unsigned long>(kArmWindowMs));
    return;
  }
  if (command.startsWith("RX PREPARE ")) {
    unsigned channel = 0;
    char requestedProfile[32] = "";
    int pllOffsetUnits = 0;
    char extra = '\0';
    const int fields = sscanf(command.c_str() + 11, "%u %31s %d %c",
                              &channel, requestedProfile, &pllOffsetUnits, &extra);
    if (fields < 1 || fields > 3 || channel < 1 || channel > 13 ||
        (fields == 3 && (pllOffsetUnits < -kMaxPllOffsetUnits ||
                         pllOffsetUnits > kMaxPllOffsetUnits))) {
      radioOff();
      Serial.println("ERR RX_PREPARE_RANGE channel=1..13 pll_offset_units=-12..12");
      return;
    }
    if (fields == 1 || strcmp(requestedProfile, kRxGainProfile) == 0) {
      rxCaptureGainProfile = kRxGainProfile;
    } else if (strcmp(requestedProfile, kRxGainProfileAgc) == 0) {
      rxCaptureGainProfile = kRxGainProfileAgc;
    } else {
      radioOff();
      Serial.println("ERR RX_PREPARE_GAIN_PROFILE");
      return;
    }
#if SDR_RX_RAW_REGISTER_CAPTURE
    // Admit the diagnostic's 12 KiB raw-register allocation before enabling
    // the PHY, then recheck in acquire() immediately before collection.
    const uint32_t prepareHeap = ESP.getFreeHeap();
    if (prepareHeap < kRawRegisterMinFreeHeap) {
      radioOff();
      Serial.printf("ERR RX_PREPARE_RAWREG_HEAP heap_free=%lu minimum=%lu radio=off\n",
                    static_cast<unsigned long>(prepareHeap),
                    static_cast<unsigned long>(kRawRegisterMinFreeHeap));
      return;
    }
#endif
    rxArmed = true;
    armDeadlineMs = millis() + kArmWindowMs;
    if (!radioReceiveOnly(static_cast<uint8_t>(channel), rxCaptureGainProfile)) {
      radioOff();
      Serial.println("ERR RX_PREPARE_PHY");
      return;
    }
    if (!applyRxPllOffset(static_cast<uint8_t>(channel), pllOffsetUnits)) {
      radioOff();
      Serial.println("ERR RX_PREPARE_PLL_OFFSET");
      return;
    }
    if (strcmp(rxCaptureGainProfile, kRxGainProfileAgc) == 0) {
      Serial.printf("RX_PREPARED channel=%u window_ms=%lu radio=rx-idle "
                    "gain_profile=agc gain_state=agc readback=1 pll_offset_units=%ld\n",
                    radioChannel, static_cast<unsigned long>(kArmWindowMs),
                    static_cast<long>(rxPllOffsetUnits));
    } else {
      Serial.printf("RX_PREPARED channel=%u window_ms=%lu radio=rx-idle "
                    "gain_profile=%s rf=%u vga=%u readback=1 pll_offset_units=%ld\n",
                    radioChannel, static_cast<unsigned long>(kArmWindowMs),
                    kRxGainProfile, kRxRfGain, kRxVgaGain,
                    static_cast<long>(rxPllOffsetUnits));
    }
    return;
  }
  if (command == "RX DISARM") {
    const bool off = radioOff();
    Serial.printf("RX_DISARMED radio=%s\n", off ? "off" : "unknown");
    return;
  }
  if (command.startsWith("RX CAPTURE_LOWIF ")) {
    if (!rxArmed || static_cast<int32_t>(millis() - armDeadlineMs) >= 0) {
      radioOff();
      Serial.println("ERR RX_NOT_ARMED");
      return;
    }
    unsigned channel = 0;
    unsigned samples = 0;
    unsigned ifHz = 0;
    unsigned decimation = 0;
    char extra = '\0';
    const int fields = sscanf(command.c_str() + 17, "%u %u %u %u %c",
                              &channel, &samples, &ifHz, &decimation, &extra);
    if (fields != 4 || channel < 1 || channel > 13 || samples < 64 ||
        samples > kMaxSamples || ifHz < 20000 || ifHz > 400000 ||
        decimation < 4 || decimation > 512) {
      radioOff();
      Serial.println("ERR RX_LOWIF_RANGE channel=1..13 samples=64..4096 if_hz=20000..400000 decimation=4..512");
      return;
    }
    rxArmed = false;
    captureLowIf(static_cast<uint8_t>(channel), static_cast<uint16_t>(samples),
                 ifHz, static_cast<uint16_t>(decimation));
    return;
  }
  if (command.startsWith("RX CAPTURE_MOMENTS_DECIMATED ")) {
    if (!rxArmed || static_cast<int32_t>(millis() - armDeadlineMs) >= 0) {
      radioOff();
      Serial.println("ERR RX_NOT_ARMED");
      return;
    }
    constexpr char prefix[] = "RX CAPTURE_MOMENTS_DECIMATED ";
    unsigned channel = 0;
    unsigned samples = 0;
    unsigned windowK = 0;
    unsigned decimation = 0;
    int pllOffsetUnits = 0;
    char extra = '\0';
    const int fields = sscanf(command.c_str() + sizeof(prefix) - 1u,
                              "%u %u %u %u %d %c", &channel, &samples,
                              &windowK, &decimation, &pllOffsetUnits, &extra);
    if ((fields != 4 && fields != 5) || channel < 1 || channel > 13 || samples < 64 ||
        samples > kMaxRxIqMomentOutputSamples || windowK < 8 || windowK > 12 ||
        (decimation != 4 && decimation != kMaxDecimation) ||
        pllOffsetUnits < -kMaxPllOffsetUnits || pllOffsetUnits > kMaxPllOffsetUnits) {
      radioOff();
      Serial.println("ERR RX_RANGE channel=1..13 samples=64..2048 k=8..12 decimation=4|16 pll_offset_units=-12..12");
      return;
    }
    capture(static_cast<uint8_t>(channel), static_cast<uint16_t>(samples),
            static_cast<uint8_t>(windowK), static_cast<uint8_t>(decimation),
            rxCaptureGainProfile, true, pllOffsetUnits);
    return;
  }
  if (command.startsWith("RX CAPTURE_MOMENTS ")) {
    if (!rxArmed || static_cast<int32_t>(millis() - armDeadlineMs) >= 0) {
      radioOff();
      Serial.println("ERR RX_NOT_ARMED");
      return;
    }
    constexpr char prefix[] = "RX CAPTURE_MOMENTS ";
    unsigned channel = 0;
    unsigned samples = 0;
    unsigned windowK = 0;
    int pllOffsetUnits = 0;
    char extra = '\0';
    const int fields = sscanf(command.c_str() + sizeof(prefix) - 1u,
                              "%u %u %u %d %c", &channel, &samples,
                              &windowK, &pllOffsetUnits, &extra);
    if ((fields != 3 && fields != 4) || channel < 1 || channel > 13 || samples < 64 ||
        samples > kMaxRxIqMomentOutputSamples || windowK < 8 || windowK > 12 ||
        pllOffsetUnits < -kMaxPllOffsetUnits || pllOffsetUnits > kMaxPllOffsetUnits) {
      radioOff();
      Serial.println("ERR RX_RANGE channel=1..13 samples=64..2048 k=8..12 pll_offset_units=-12..12");
      return;
    }
    capture(static_cast<uint8_t>(channel), static_cast<uint16_t>(samples),
            static_cast<uint8_t>(windowK), 1, rxCaptureGainProfile, true,
            pllOffsetUnits);
    return;
  }
  if (command.startsWith("RX CAPTURE ")) {
    if (!rxArmed || static_cast<int32_t>(millis() - armDeadlineMs) >= 0) {
      radioOff();
      Serial.println("ERR RX_NOT_ARMED");
      return;
    }
    unsigned channel = 0;
    unsigned samples = 0;
    unsigned windowK = 0;
    int pllOffsetUnits = 0;
    char extra = '\0';
    const int fields = sscanf(command.c_str() + 11, "%u %u %u %d %c",
                              &channel, &samples, &windowK, &pllOffsetUnits, &extra);
    if ((fields != 3 && fields != 4) || channel < 1 || channel > 13 || samples < 64 ||
        samples > kMaxSamples || windowK < 8 || windowK > 12 ||
        pllOffsetUnits < -kMaxPllOffsetUnits || pllOffsetUnits > kMaxPllOffsetUnits) {
      radioOff();
      Serial.println("ERR RX_RANGE channel=1..13 samples=64..4096 k=8..12 pll_offset_units=-12..12");
      return;
    }
    capture(static_cast<uint8_t>(channel), static_cast<uint16_t>(samples),
            static_cast<uint8_t>(windowK), 1, rxCaptureGainProfile, false,
            pllOffsetUnits);
    return;
  }
#if SDR_RX_RAW_REGISTER_CAPTURE
  if (command.startsWith("RX CAPTURE_RAWREG ")) {
    if (!rxArmed || static_cast<int32_t>(millis() - armDeadlineMs) >= 0) {
      radioOff();
      Serial.println("ERR RX_NOT_ARMED");
      return;
    }
    constexpr char prefix[] = "RX CAPTURE_RAWREG ";
    unsigned channel = 0;
    unsigned samples = 0;
    unsigned windowK = 0;
    unsigned decimation = 0;
    int pllOffsetUnits = 0;
    char extra = '\0';
    const int fields = sscanf(command.c_str() + sizeof(prefix) - 1U,
                              "%u %u %u %u %d %c", &channel, &samples,
                              &windowK, &decimation, &pllOffsetUnits, &extra);
    if ((fields != 4 && fields != 5) || channel < 1 || channel > 13 ||
        samples < 2 || samples > kRawRegisterOutputLimit ||
        windowK < 8 || windowK > 12 ||
        (decimation != 1 && decimation != 4 &&
         decimation != kRawRegisterMaxDecimation) ||
        pllOffsetUnits < -kMaxPllOffsetUnits ||
        pllOffsetUnits > kMaxPllOffsetUnits) {
      radioOff();
      Serial.println("ERR RX_RAWREG_RANGE channel=1..13 outputs=2..64 k=8..12 decimation=1|4|16 pll_offset_units=-12..12");
      return;
    }
#if SDR_RX_RAWREG_ACCEPT_CCOUNT
    const uint32_t commandAcceptCcount = ESP.getCycleCount();
#else
    constexpr uint32_t commandAcceptCcount = 0;
#endif
#if SDR_RX_RAWREG_ACCEPT_ACK
    Serial.printf("RX_ACCEPT_RAWREG ccount=%lu\n",
                  static_cast<unsigned long>(commandAcceptCcount));
    Serial.flush();
#endif
    capture(static_cast<uint8_t>(channel), static_cast<uint16_t>(samples),
            static_cast<uint8_t>(windowK), static_cast<uint8_t>(decimation),
            rxCaptureGainProfile, false, pllOffsetUnits, true,
            commandAcceptCcount);
    return;
  }
#endif
  if (command.startsWith("RX CAPTURE_DECIMATED ")) {
    if (!rxArmed || static_cast<int32_t>(millis() - armDeadlineMs) >= 0) {
      radioOff();
      Serial.println("ERR RX_NOT_ARMED");
      return;
    }
    unsigned channel = 0;
    unsigned samples = 0;
    unsigned windowK = 0;
    unsigned decimation = 0;
    int pllOffsetUnits = 0;
    char extra = '\0';
    const int fields = sscanf(command.c_str() + 21, "%u %u %u %u %d %c",
                              &channel, &samples, &windowK, &decimation,
                              &pllOffsetUnits, &extra);
    if ((fields != 4 && fields != 5) || channel < 1 || channel > 13 || samples < 64 ||
        samples > kMaxSamples || windowK < 8 || windowK > 12 ||
        (decimation != 4 && decimation != kMaxDecimation) ||
        pllOffsetUnits < -kMaxPllOffsetUnits || pllOffsetUnits > kMaxPllOffsetUnits) {
      radioOff();
      Serial.println("ERR RX_RANGE channel=1..13 samples=64..4096 k=8..12 decimation=4|16 pll_offset_units=-12..12");
      return;
    }
    capture(static_cast<uint8_t>(channel), static_cast<uint16_t>(samples),
            static_cast<uint8_t>(windowK), static_cast<uint8_t>(decimation),
            rxCaptureGainProfile, false, pllOffsetUnits);
    return;
  }
  Serial.println("ERR UNKNOWN_COMMAND");
}
}  // namespace

void setup() {
  Serial.begin(SDR_SERIAL_BAUD, SERIAL_8N1);
  Serial.setDebugOutput(false);
  Serial.setTimeout(25);
  WiFi.persistent(false);
  radioOff();
  printInfo("hello");
}

void loop() {
  if (rxArmed && static_cast<int32_t>(millis() - armDeadlineMs) >= 0) {
    radioOff();
    Serial.println("RX_ARM_EXPIRED radio=off");
  }
  if (Serial.available() > 0) {
    handleCommand(Serial.readStringUntil('\n'));
  }
  delay(1);
}
