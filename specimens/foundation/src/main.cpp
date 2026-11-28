// Radio-disabled foundation diagnostic for the two identified ESP8266 boards.
// No receive, transmit, association, scan, packet injection, or auto-TX path exists.

#include <Arduino.h>
#include <ESP8266WiFi.h>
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
constexpr uint8_t kTransportKind = 1;
constexpr size_t kPayloadBytes = 240;
constexpr uint32_t kMaxBenchBytes = 16U * 1024U * 1024U;
constexpr uint32_t kAllowedBauds[] = {115200, 230400, 460800, 921600, 1500000, 2000000};

// Matched scalar FIR kernels for an on-target float versus Q15 cost comparison.
// Both use the same deterministic Q15 input and a 17-tap Hamming-windowed LPF.
constexpr size_t kDspSamples = 256;
constexpr size_t kDspTaps = 17;
constexpr size_t kDspPadding = kDspTaps - 1;
constexpr uint8_t kDspRepetitions = 8;
constexpr uint8_t kDspDefaultTrials = 7;
constexpr float kFloatTaps[kDspTaps] = {
  0.00311301068f, 0.00356453967f, -0.00282061287f, -0.0219401094f,
  -0.03296522f, 0.0094802757f, 0.124059175f, 0.258210342f,
  0.318597199f, 0.258210342f, 0.124059175f, 0.0094802757f,
  -0.03296522f, -0.0219401094f, -0.00282061287f, 0.00356453967f,
  0.00311301068f,
};
constexpr int16_t kQ15Taps[kDspTaps] = {
  102, 117, -92, -719, -1080, 311, 4065, 8461, 10440,
  8461, 4065, 311, -1080, -719, -92, 117, 102,
};

int16_t gDspInputQ15[kDspSamples + kDspPadding];
float gDspInputFloat[kDspSamples + kDspPadding];
int16_t gDspOutputQ15[kDspSamples];
float gDspOutputFloat[kDspSamples];

#pragma pack(push, 1)
struct FrameHeader {
  char magic[4];
  uint8_t version;
  uint8_t kind;
  uint32_t sequence;
  uint32_t device_us;
  uint16_t payload_len;
};
#pragma pack(pop)

static_assert(sizeof(FrameHeader) == 16, "wire header must stay 16 bytes");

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

void printInfo(const char *type) {
  Serial.printf("{\"type\":\"%s\",\"firmware\":\"sdr8266-foundation\","
                "\"version\":\"%s\",\"protocol\":%u,\"radio\":\"off\","
                "\"chip\":\"ESP8266EX\",\"chip_id\":\"%06lx\","
                "\"cpu_mhz\":%u,\"flash_bytes\":%u,\"flash_chip_id\":\"%06lx\","
                "\"flash_hz\":%u,\"flash_mode\":%u,\"heap_free\":%u,"
                "\"reset_reason\":\"%s\"}\n",
                type, SDR_FIRMWARE_VERSION, kProtocolVersion,
                static_cast<unsigned long>(ESP.getChipId()), ESP.getCpuFreqMHz(),
                ESP.getFlashChipSize(), static_cast<unsigned long>(ESP.getFlashChipId()),
                ESP.getFlashChipSpeed(), static_cast<unsigned>(ESP.getFlashChipMode()),
                ESP.getFreeHeap(), ESP.getResetReason().c_str());
}

bool isAllowedBaud(uint32_t baud) {
  for (uint32_t known : kAllowedBauds) {
    if (known == baud) return true;
  }
  return false;
}

void sendFrame(uint32_t sequence, uint32_t &rng, uint32_t remaining) {
  uint8_t payload[kPayloadBytes];
  const uint16_t length = static_cast<uint16_t>(remaining < kPayloadBytes ? remaining : kPayloadBytes);
  for (uint16_t i = 0; i < length; ++i) {
    rng = rng * 1664525U + 1013904223U;
    payload[i] = static_cast<uint8_t>(rng >> 24U);
  }
  FrameHeader header{{'S', '2', '6', 'B'}, kProtocolVersion, kTransportKind,
                     sequence, micros(), length};
  const uint32_t checksum = crc32(header, payload, length);
  Serial.write(reinterpret_cast<const uint8_t *>(&header), sizeof(header));
  Serial.write(payload, length);
  Serial.write(reinterpret_cast<const uint8_t *>(&checksum), sizeof(checksum));
}

void runBench(uint32_t byteCount, uint32_t seed) {
  if (byteCount == 0 || byteCount > kMaxBenchBytes) {
    Serial.println("ERR BENCH_SIZE 1..16777216");
    return;
  }
  const uint32_t frameCount = (byteCount + kPayloadBytes - 1U) / kPayloadBytes;
  Serial.printf("BENCH_BEGIN frames=%lu payload=%lu\n",
                static_cast<unsigned long>(frameCount),
                static_cast<unsigned long>(byteCount));
  Serial.flush();
  uint32_t rng = seed ^ 0x9E3779B9U;
  uint32_t remaining = byteCount;
  for (uint32_t sequence = 0; remaining > 0; ++sequence) {
    const uint32_t count = remaining < kPayloadBytes ? remaining : kPayloadBytes;
    sendFrame(sequence, rng, remaining);
    remaining -= count;
    if ((sequence & 31U) == 31U) yield();
  }
  Serial.flush();
  Serial.println("BENCH_DONE");
}

void prepareDspInput() {
  memset(gDspInputQ15, 0, sizeof(gDspInputQ15));
  memset(gDspInputFloat, 0, sizeof(gDspInputFloat));
  uint32_t state = 0x8266U;
  for (size_t i = 0; i < kDspSamples; ++i) {
    state = state * 1664525U + 1013904223U;
    const int16_t raw = static_cast<int16_t>(state >> 16U);
    const int16_t sample = static_cast<int16_t>((static_cast<int32_t>(raw) * 3) / 8);
    gDspInputQ15[kDspPadding + i] = sample;
    gDspInputFloat[kDspPadding + i] = static_cast<float>(sample) / 32768.0f;
  }
}

__attribute__((noinline)) void runFloatFir(uint8_t repetitions) {
  for (uint8_t repeat = 0; repeat < repetitions; ++repeat) {
    for (size_t i = 0; i < kDspSamples; ++i) {
      float accumulator = 0.0f;
      for (size_t tap = 0; tap < kDspTaps; ++tap) {
        accumulator += gDspInputFloat[kDspPadding + i - tap] * kFloatTaps[tap];
      }
      gDspOutputFloat[i] = accumulator;
    }
  }
}

__attribute__((noinline)) void runQ15Fir(uint8_t repetitions) {
  for (uint8_t repeat = 0; repeat < repetitions; ++repeat) {
    for (size_t i = 0; i < kDspSamples; ++i) {
      int32_t accumulator = 0;
      for (size_t tap = 0; tap < kDspTaps; ++tap) {
        accumulator += static_cast<int32_t>(gDspInputQ15[kDspPadding + i - tap]) *
                       static_cast<int32_t>(kQ15Taps[tap]);
      }
      const int32_t rounded = accumulator >= 0 ? accumulator + 16384 : accumulator - 16384;
      gDspOutputQ15[i] = static_cast<int16_t>(rounded / 32768);
    }
  }
}

uint32_t medianCycles(uint32_t *values, uint8_t count) {
  for (uint8_t i = 1; i < count; ++i) {
    const uint32_t value = values[i];
    uint8_t j = i;
    while (j > 0 && values[j - 1] > value) {
      values[j] = values[j - 1];
      --j;
    }
    values[j] = value;
  }
  if ((count & 1U) != 0U) return values[count / 2U];
  return static_cast<uint32_t>((static_cast<uint64_t>(values[count / 2U - 1U]) +
                                values[count / 2U]) / 2U);
}

void runDspBench(uint8_t trials) {
  if (trials < 3 || trials > 15) {
    Serial.println("ERR DSPBENCH_TRIALS 3..15");
    return;
  }

  prepareDspInput();
  const uint32_t heapStart = ESP.getFreeHeap();
  uint32_t floatCycles[15];
  uint32_t q15Cycles[15];
  // Warm both implementations once, then alternate order to reduce fixed ordering bias.
  runFloatFir(1);
  runQ15Fir(1);
  yield();
  for (uint8_t trial = 0; trial < trials; ++trial) {
    if ((trial & 1U) == 0U) {
      uint32_t start = ESP.getCycleCount();
      runFloatFir(kDspRepetitions);
      floatCycles[trial] = ESP.getCycleCount() - start;
      yield();
      start = ESP.getCycleCount();
      runQ15Fir(kDspRepetitions);
      q15Cycles[trial] = ESP.getCycleCount() - start;
    } else {
      uint32_t start = ESP.getCycleCount();
      runQ15Fir(kDspRepetitions);
      q15Cycles[trial] = ESP.getCycleCount() - start;
      yield();
      start = ESP.getCycleCount();
      runFloatFir(kDspRepetitions);
      floatCycles[trial] = ESP.getCycleCount() - start;
    }
    yield();
  }

  uint32_t floatMin = 0xFFFFFFFFU;
  uint32_t floatMax = 0;
  uint32_t q15Min = 0xFFFFFFFFU;
  uint32_t q15Max = 0;
  for (uint8_t i = 0; i < trials; ++i) {
    if (floatCycles[i] < floatMin) floatMin = floatCycles[i];
    if (floatCycles[i] > floatMax) floatMax = floatCycles[i];
    if (q15Cycles[i] < q15Min) q15Min = q15Cycles[i];
    if (q15Cycles[i] > q15Max) q15Max = q15Cycles[i];
  }
  const uint32_t floatMedian = medianCycles(floatCycles, trials);
  const uint32_t q15Median = medianCycles(q15Cycles, trials);

  float squaredError = 0.0f;
  float peakError = 0.0f;
  for (size_t i = 0; i < kDspSamples; ++i) {
    const float error = gDspOutputFloat[i] -
                        (static_cast<float>(gDspOutputQ15[i]) / 32768.0f);
    squaredError += error * error;
    if (fabsf(error) > peakError) peakError = fabsf(error);
  }
  const float rmsErrorLsb = sqrtf(squaredError / static_cast<float>(kDspSamples)) * 32768.0f;
  const float peakErrorLsb = peakError * 32768.0f;
  const uint32_t rmsErrorMicroLsb = static_cast<uint32_t>(rmsErrorLsb * 1000000.0f + 0.5f);
  const uint32_t peakErrorMicroLsb = static_cast<uint32_t>(peakErrorLsb * 1000000.0f + 0.5f);
  const bool numericMatch = rmsErrorMicroLsb <= 2000000U && peakErrorMicroLsb <= 4000000U;
  const uint32_t heapEnd = ESP.getFreeHeap();
  const uint32_t floatScratchBytes = sizeof(gDspInputFloat) + sizeof(gDspOutputFloat);
  const uint32_t q15ScratchBytes = sizeof(gDspInputQ15) + sizeof(gDspOutputQ15);

  Serial.printf("{\"type\":\"dspbench\",\"firmware\":\"sdr8266-foundation\","
                "\"version\":\"%s\",\"radio\":\"off\",\"cpu_mhz\":%u,"
                "\"trials\":%u,\"repetitions\":%u,\"samples\":%u,\"taps\":%u,"
                "\"float_cycles_min\":%lu,\"float_cycles_median\":%lu,\"float_cycles_max\":%lu,"
                "\"q15_cycles_min\":%lu,\"q15_cycles_median\":%lu,\"q15_cycles_max\":%lu,"
                "\"error_rms_micro_lsb\":%lu,\"error_peak_micro_lsb\":%lu,"
                "\"numeric_match\":%s,\"float_scratch_bytes\":%lu,\"q15_scratch_bytes\":%lu,"
                "\"heap_free_start\":%lu,\"heap_free_end\":%lu}\n",
                SDR_FIRMWARE_VERSION, ESP.getCpuFreqMHz(), trials, kDspRepetitions,
                static_cast<unsigned>(kDspSamples), static_cast<unsigned>(kDspTaps),
                static_cast<unsigned long>(floatMin),
                static_cast<unsigned long>(floatMedian), static_cast<unsigned long>(floatMax),
                static_cast<unsigned long>(q15Min),
                static_cast<unsigned long>(q15Median), static_cast<unsigned long>(q15Max),
                static_cast<unsigned long>(rmsErrorMicroLsb), static_cast<unsigned long>(peakErrorMicroLsb),
                numericMatch ? "true" : "false",
                static_cast<unsigned long>(floatScratchBytes), static_cast<unsigned long>(q15ScratchBytes),
                static_cast<unsigned long>(heapStart), static_cast<unsigned long>(heapEnd));
}

void handleCommand(String command) {
  command.trim();
  if (command == "INFO") {
    printInfo("info");
  } else if (command == "PING") {
    Serial.printf("PONG micros=%lu\n", static_cast<unsigned long>(micros()));
  } else if (command.startsWith("BENCH ")) {
    unsigned long byteCount = 0;
    unsigned long seed = 8266;
    const int fields = sscanf(command.c_str() + 6, "%lu %lu", &byteCount, &seed);
    if (fields < 1 || byteCount > 0xFFFFFFFFUL) {
      Serial.println("ERR BENCH_SYNTAX BENCH <bytes> [seed]");
      return;
    }
    runBench(static_cast<uint32_t>(byteCount), static_cast<uint32_t>(seed));
  } else if (command == "DSPBENCH" || command.startsWith("DSPBENCH ")) {
    unsigned long trials = kDspDefaultTrials;
    if (command.length() > 8) {
      if (sscanf(command.c_str() + 9, "%lu", &trials) != 1) {
        Serial.println("ERR DSPBENCH_SYNTAX DSPBENCH [trials=7]");
        return;
      }
      if (trials < 3 || trials > 15) {
        Serial.println("ERR DSPBENCH_TRIALS 3..15");
        return;
      }
    }
    runDspBench(static_cast<uint8_t>(trials));
  } else if (command.startsWith("SETBAUD ")) {
    const uint32_t baud = static_cast<uint32_t>(command.substring(8).toInt());
    if (!isAllowedBaud(baud)) {
      Serial.println("ERR BAUD_UNSUPPORTED");
      return;
    }
    Serial.printf("BAUD_CHANGE %lu\n", static_cast<unsigned long>(baud));
    Serial.flush();
    delay(20);
    Serial.end();
    Serial.begin(baud, baud >= 921600 ? SERIAL_8N2 : SERIAL_8N1);
    Serial.setDebugOutput(false);
  } else {
    Serial.println("ERR UNKNOWN_COMMAND");
  }
}
}  // namespace

void setup() {
  Serial.begin(SDR_SERIAL_BAUD, SERIAL_8N1);
  Serial.setDebugOutput(false);
  Serial.setTimeout(25);

  // Explicitly turn the Wi-Fi interface off and request PHY sleep. This firmware
  // contains no RF receive or transmit code. SDK startup/calibration emissions
  // still require independent RF instrumentation to characterize.
  WiFi.persistent(false);
  WiFi.mode(WIFI_OFF);
  WiFi.forceSleepBegin();
  delay(5);

  printInfo("hello");
}

void loop() {
  if (Serial.available() > 0) {
    String command = Serial.readStringUntil('\n');
    handleCommand(command);
  }
  delay(1);
}
