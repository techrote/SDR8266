// Receive-only ESP8266 IQ_EST specimen. No TX routine is linked or called.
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

namespace {
constexpr uint8_t kProtocolVersion = 1;
constexpr uint8_t kIqEstimatorKind = 2;
constexpr uint8_t kIqEnergyKind = 3;
constexpr uint8_t kRxIqMomentKind = 4;
constexpr uint16_t kSamplesPerFrame = 64;
constexpr uint16_t kMaxSamples = 4096;
constexpr uint16_t kMaxRxIqMomentOutputSamples = 2048;
constexpr uint8_t kMaxDecimation = 16;
// Experimental second ROM IQ_EST mode from the upstream two-mode API.
constexpr uint8_t kIqEstimatorMode = 1;
constexpr int32_t kMaxPllOffsetUnits = 12;
constexpr uint8_t kE4SampleStride = 4;
constexpr uint8_t kRxIqMomentSampleStride = 8;
constexpr uint16_t kMaxE4Samples =
    (kMaxSamples + kE4SampleStride - 1u) / kE4SampleStride;
constexpr uint16_t kMaxRxIqMomentSamples =
    (kMaxRxIqMomentOutputSamples + kRxIqMomentSampleStride - 1u) /
    kRxIqMomentSampleStride;
constexpr uint32_t kArmWindowMs = 15000;
constexpr uint32_t kMaxPayload = kSamplesPerFrame * 8U;
constexpr uint32_t kIqSumI = 0x600005DCu;
constexpr uint32_t kIqSumQ = 0x600005E0u;
constexpr uint32_t kIqEnergy = 0x600005E4u;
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

bool applyRxPllOffset(uint8_t channel, int32_t offsetUnits) {
  if (offsetUnits < -kMaxPllOffsetUnits || offsetUnits > kMaxPllOffsetUnits) {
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
                "\"rx_gain_state\":\"%s\",\"rx_gain_restore_ok\":%s,"
                "\"iq_estimator_mode\":%u,"
                "\"record_format\":\"iq-est-i16-iq-v1+e4-u32-stride4-paired-frame-v1\","
                "\"rx_iq_moment_registers_supported\":true,"
                "\"rx_iq_moment_register_semantics_verified\":false,"
                "\"rx_iq_moment_registers\":[\"0x60000580\",\"0x60000584\",\"0x60000588\",\"0x6000058C\"],"
                "\"e4_register\":\"0x600005E4\","
                "\"sdk_opmode\":%u,\"sdk_mode_off_readback\":%s,"
                "\"wifi_mode_call_ok\":%s,\"wifi_force_sleep_call_ok\":%s,"
                "\"chip\":\"ESP8266EX\",\"chip_id\":\"%06lx\","
                "\"cpu_mhz\":%u,\"flash_bytes\":%u,\"heap_free\":%u}\n",
                type, SDR_FIRMWARE_VERSION, kProtocolVersion,
                radio, radioActive ? wifi_get_channel() : 0, kMaxSamples,
                kMaxDecimation, kMaxRxIqMomentOutputSamples,
                kRxGainProfile, kRxGainProfileAgc, kRxGainProfile,
                kRxRfGain, kRxVgaGain,
                static_cast<long>(kMaxPllOffsetUnits), static_cast<long>(rxPllOffsetUnits),
                rxGainFixed ? "fixed" : (rxGainStateKnown ? "agc" : "unknown"),
                rxGainRestoreOk ? "true" : "false",
                kIqEstimatorMode,
                opmode, opmode == NULL_MODE ? "true" : "false",
                wifiModeCallOk ? "true" : "false",
                wifiForceSleepCallOk ? "true" : "false",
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
             int32_t pllOffsetUnits) {
  energyMean = 0;
  energyMin = 0;
  energyMax = 0;
  energyCount = 0;
  energySum = 0;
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
      const int32_t rawI = static_cast<int32_t>(*reinterpret_cast<volatile uint32_t *>(kIqSumI));
      const int32_t rawQ = static_cast<int32_t>(*reinterpret_cast<volatile uint32_t *>(kIqSumQ));
      const uint32_t energy = *reinterpret_cast<volatile uint32_t *>(kIqEnergy);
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
  const bool off = radioOff();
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

void capture(uint8_t channel, uint16_t sampleCount, uint8_t windowK,
             uint8_t decimation, const char *gainProfile, bool includeMoments,
             int32_t pllOffsetUnits) {
  rxArmed = false;
  if (!acquire(channel, sampleCount, windowK, decimation, gainProfile,
               includeMoments, pllOffsetUnits)) return;

  const uint16_t frameCount = (sampleCount + kSamplesPerFrame - 1U) / kSamplesPerFrame;
  const uint16_t totalFrameCount = frameCount * (includeMoments ? 3U : 2U);
  const uint16_t momentSeriesCount =
      (sampleCount + kRxIqMomentSampleStride - 1U) / kRxIqMomentSampleStride;
  const uint16_t e4SeriesCount =
      (sampleCount + kE4SampleStride - 1U) / kE4SampleStride;
  if (includeMoments && decimation == 1) {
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
  Serial.flush();
  const bool sdkOff = wifi_get_opmode() == NULL_MODE;
  Serial.printf("RX_END radio=%s\n", sdkOff ? "off" : "unknown");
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
