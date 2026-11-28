// Receive-only ESP8266 IQ_EST specimen. No TX routine is linked or called.
// A capture is finite, bounded and starts only after an explicit operator arm.

#include <Arduino.h>
#include <ESP8266WiFi.h>
#include <user_interface.h>
#include <stdio.h>
#include <string.h>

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
constexpr uint16_t kSamplesPerFrame = 64;
constexpr uint16_t kMaxSamples = 4096;
constexpr uint8_t kE4SampleStride = 4;
constexpr uint16_t kMaxE4Samples =
    (kMaxSamples + kE4SampleStride - 1u) / kE4SampleStride;
constexpr uint32_t kArmWindowMs = 15000;
constexpr uint32_t kMaxPayload = kSamplesPerFrame * 8U;
constexpr uint32_t kIqSumI = 0x600005DCu;
constexpr uint32_t kIqSumQ = 0x600005E0u;
constexpr uint32_t kIqEnergy = 0x600005E4u;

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
#pragma pack(pop)

static_assert(sizeof(FrameHeader) == 16, "wire header must stay 16 bytes");
static_assert(sizeof(IqRecord) == 8, "IQ record must stay 8 bytes");

static IqRecord captureBuffer[kMaxSamples];
static uint32_t energyCaptureBuffer[kMaxE4Samples];
static bool radioActive = false;
static uint8_t radioChannel = 0;
static bool rxArmed = false;
static bool wifiModeCallOk = false;
static bool wifiForceSleepCallOk = false;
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

void printInfo(const char *type) {
  const uint8_t opmode = wifi_get_opmode();
  lastSdkOpmode = opmode;
  const char *radio = radioActive && opmode == STATION_MODE ? "rx-idle"
      : (!radioActive && opmode == NULL_MODE ? "off" : "unknown");
  Serial.printf("{\"type\":\"%s\",\"firmware\":\"sdr8266-rx-iqest\","
                "\"version\":\"%s\",\"protocol\":%u,\"radio\":\"%s\","
                "\"channel\":%u,\"max_samples\":%u,"
                "\"record_format\":\"iq-est-i16-iq-v1+e4-u32-stride4-paired-frame-v1\","
                "\"e4_register\":\"0x600005E4\","
                "\"sdk_opmode\":%u,\"sdk_mode_off_readback\":%s,"
                "\"wifi_mode_call_ok\":%s,\"wifi_force_sleep_call_ok\":%s,"
                "\"chip\":\"ESP8266EX\",\"chip_id\":\"%06lx\","
                "\"cpu_mhz\":%u,\"flash_bytes\":%u,\"heap_free\":%u}\n",
                type, SDR_FIRMWARE_VERSION, kProtocolVersion,
                radio, radioActive ? wifi_get_channel() : 0, kMaxSamples,
                opmode, opmode == NULL_MODE ? "true" : "false",
                wifiModeCallOk ? "true" : "false",
                wifiForceSleepCallOk ? "true" : "false",
                static_cast<unsigned long>(ESP.getChipId()), ESP.getCpuFreqMHz(),
                ESP.getFlashChipSize(), ESP.getFreeHeap());
}

bool radioOff() {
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
  return sdkModeOff;
}

bool radioReceiveOnly(uint8_t channel) {
  WiFi.persistent(false);
  if (!WiFi.mode(WIFI_STA)) return false;
  wifi_station_set_auto_connect(0);
  wifi_station_disconnect();
  if (!wifi_set_sleep_type(NONE_SLEEP_T)) return false;
  delay(50);
  if (!wifi_set_channel(channel)) return false;
  delay(40);
  if (wifi_get_channel() != channel) return false;
  radioActive = true;
  radioChannel = wifi_get_channel();
  return true;
}

bool acquire(uint8_t channel, uint16_t sampleCount, uint8_t windowK) {
  energyMean = 0;
  energyMin = 0;
  energyMax = 0;
  energyCount = 0;
  energySum = 0;
  if ((!radioActive || radioChannel != channel) && !radioReceiveOnly(channel)) {
    const bool off = radioOff();
    Serial.printf("ERR RX_PHY_INIT radio=%s\n", off ? "off" : "unknown");
    return false;
  }
  const uint32_t n = (1UL << windowK) - 1UL;
  for (uint16_t index = 0; index < sampleCount; ++index) {
    iqEstimatorEnable(0, n);
    const int32_t sumI = static_cast<int32_t>(*reinterpret_cast<volatile uint32_t *>(kIqSumI));
    const int32_t sumQ = static_cast<int32_t>(*reinterpret_cast<volatile uint32_t *>(kIqSumQ));
    const uint32_t energy = *reinterpret_cast<volatile uint32_t *>(kIqEnergy);
    const uint32_t cycles = ESP.getCycleCount();
    iqEstimatorDisable();
    captureBuffer[index].cycle_count = cycles;
    // IQ_EST sum registers contain signed sums scaled by 64. Dividing by 2^k
    // yields the reported window mean in x64 estimator codes, not volts/dBm.
    captureBuffer[index].i_estimator_x64 = saturateI16(sumI >> windowK);
    captureBuffer[index].q_estimator_x64 = saturateI16(sumQ >> windowK);
    if ((index % kE4SampleStride) == 0) {
      energyCaptureBuffer[index / kE4SampleStride] = energy;
    }
    if (index == 0) {
      energyMin = energy;
      energyMax = energy;
    } else {
      if (energy < energyMin) energyMin = energy;
      if (energy > energyMax) energyMax = energy;
    }
    energySum += energy;
    if ((index & 255U) == 255U) ESP.wdtFeed();
  }
  energyCount = sampleCount;
  energyMean = static_cast<uint32_t>(energySum / sampleCount);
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

void capture(uint8_t channel, uint16_t sampleCount, uint8_t windowK) {
  rxArmed = false;
  if (!acquire(channel, sampleCount, windowK)) return;

  const uint16_t frameCount = (sampleCount + kSamplesPerFrame - 1U) / kSamplesPerFrame;
  Serial.printf("RX_BEGIN frames=%u sample_count=%u channel=%u k=%u cpu_mhz=%u scale=x64 "
                "e4_count=%lu e4_mean_u32=%lu e4_min_u32=%lu e4_max_u32=%lu "
                "e4_series_count=%u e4_series_stride=%u iq_frames=%u e4_frames=%u\n",
                static_cast<unsigned>(frameCount * 2u), sampleCount, channel,
                windowK, ESP.getCpuFreqMHz(),
                static_cast<unsigned long>(energyCount),
                static_cast<unsigned long>(energyMean),
                static_cast<unsigned long>(energyMin),
                static_cast<unsigned long>(energyMax),
                static_cast<unsigned>((sampleCount + kE4SampleStride - 1u) / kE4SampleStride),
                kE4SampleStride, frameCount, frameCount);
  Serial.flush();
  for (uint16_t frameIndex = 0; frameIndex < frameCount; ++frameIndex) {
    const uint16_t first = frameIndex * kSamplesPerFrame;
    const uint16_t remaining = sampleCount - first;
    const uint16_t records = remaining < kSamplesPerFrame ? remaining : kSamplesPerFrame;
    const uint16_t bytes = records * sizeof(IqRecord);
    const uint32_t timestampUs = captureBuffer[first].cycle_count / ESP.getCpuFreqMHz();
    sendFrame(kIqEstimatorKind, static_cast<uint32_t>(frameIndex) * 2u,
              reinterpret_cast<const uint8_t *>(&captureBuffer[first]),
              bytes, timestampUs);
    const uint16_t energyRecords =
        (records + kE4SampleStride - 1u) / kE4SampleStride;
    const uint16_t energyBytes = energyRecords * sizeof(uint32_t);
    sendFrame(kIqEnergyKind, static_cast<uint32_t>(frameIndex) * 2u + 1u,
              reinterpret_cast<const uint8_t *>(
                  &energyCaptureBuffer[first / kE4SampleStride]),
              energyBytes, timestampUs);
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
    rxArmed = true;
    armDeadlineMs = millis() + kArmWindowMs;
    Serial.printf("RX_ARMED window_ms=%lu fixture_ack=required\n",
                  static_cast<unsigned long>(kArmWindowMs));
    return;
  }
  if (command.startsWith("RX PREPARE ")) {
    unsigned channel = 0;
    if (sscanf(command.c_str() + 11, "%u", &channel) != 1 ||
        channel < 1 || channel > 13) {
      radioOff();
      Serial.println("ERR RX_PREPARE_RANGE channel=1..13");
      return;
    }
    rxArmed = true;
    armDeadlineMs = millis() + kArmWindowMs;
    if (!radioReceiveOnly(static_cast<uint8_t>(channel))) {
      radioOff();
      Serial.println("ERR RX_PREPARE_PHY");
      return;
    }
    Serial.printf("RX_PREPARED channel=%u window_ms=%lu radio=rx-idle\n",
                  radioChannel, static_cast<unsigned long>(kArmWindowMs));
    return;
  }
  if (command == "RX DISARM") {
    const bool off = radioOff();
    Serial.printf("RX_DISARMED radio=%s\n", off ? "off" : "unknown");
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
    const int fields = sscanf(command.c_str() + 11, "%u %u %u", &channel, &samples, &windowK);
    if (fields != 3 || channel < 1 || channel > 13 || samples < 64 ||
        samples > kMaxSamples || windowK < 8 || windowK > 12) {
      radioOff();
      Serial.println("ERR RX_RANGE channel=1..13 samples=64..4096 k=8..12");
      return;
    }
    capture(static_cast<uint8_t>(channel), static_cast<uint16_t>(samples),
            static_cast<uint8_t>(windowK));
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
