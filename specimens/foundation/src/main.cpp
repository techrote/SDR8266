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
