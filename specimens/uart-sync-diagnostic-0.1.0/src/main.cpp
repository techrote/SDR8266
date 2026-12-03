#include <Arduino.h>

#include <stdint.h>
#include <string.h>

#ifndef SDR_FIRMWARE_VERSION
#define SDR_FIRMWARE_VERSION "0.1.0"
#endif

#ifndef SDR_SYNC_DIAG_BOOT_BAUD
#define SDR_SYNC_DIAG_BOOT_BAUD 115200
#endif

namespace {

constexpr size_t kMinimumReplyBytes = 9u;
constexpr size_t kMaximumReplyBytes = 73u;
constexpr size_t kSyncReplyLengths[] = {9u, 41u, 73u};
constexpr size_t kCommandCapacity = 32u;

constexpr uint32_t kBootBaud = SDR_SYNC_DIAG_BOOT_BAUD;
size_t syncReplyBytes = kMinimumReplyBytes;
char commandLine[kCommandCapacity] = {};
size_t commandLength = 0u;
bool commandOverflow = false;

bool isAllowedReplyLength(size_t length) {
  for (size_t allowed : kSyncReplyLengths) {
    if (length == allowed) return true;
  }
  return false;
}

void printInfo() {
  Serial.printf("INFO SYNC-DIAG-%s baud=%lu reply_bytes=%u "
                "radio=framework-boot-off-no-readback\n",
                SDR_FIRMWARE_VERSION, static_cast<unsigned long>(kBootBaud),
                static_cast<unsigned>(syncReplyBytes));
}

bool parseDecimal(const char *text, uint32_t &value) {
  if (text == nullptr || *text == '\0') return false;
  uint32_t parsed = 0u;
  for (const char *cursor = text; *cursor != '\0'; ++cursor) {
    if (*cursor < '0' || *cursor > '9') return false;
    const uint32_t digit = static_cast<uint32_t>(*cursor - '0');
    if (parsed > (UINT32_MAX - digit) / 10u) return false;
    parsed = parsed * 10u + digit;
  }
  value = parsed;
  return true;
}

void sendSyncReply(uint32_t commandReceivedUs) {
  uint8_t reply[kMaximumReplyBytes] = {};
  reply[0] = static_cast<uint8_t>('R');
  memcpy(reply + 1u, &commandReceivedUs, sizeof(commandReceivedUs));
  for (size_t index = kMinimumReplyBytes; index < syncReplyBytes; ++index) {
    reply[index] = static_cast<uint8_t>(0xA0u | ((index - kMinimumReplyBytes) & 0x1Fu));
  }
  const uint32_t responseStartedUs = micros();
  memcpy(reply + 5u, &responseStartedUs, sizeof(responseStartedUs));
  Serial.write(reply, syncReplyBytes);
  Serial.flush();
}

void handleCommand(char *line) {
  const uint32_t commandReceivedUs = micros();
  if (strcmp(line, "INFO?") == 0) {
    printInfo();
    return;
  }
  if (strcmp(line, "SYNC") == 0) {
    sendSyncReply(commandReceivedUs);
    return;
  }
  if (strncmp(line, "LEN ", 4u) == 0) {
    uint32_t requested = 0u;
    if (!parseDecimal(line + 4u, requested) ||
        !isAllowedReplyLength(static_cast<size_t>(requested))) {
      Serial.println("ERR LEN must be 9, 41, or 73");
      return;
    }
    syncReplyBytes = static_cast<size_t>(requested);
    Serial.printf("LEN %u\n", static_cast<unsigned>(syncReplyBytes));
    return;
  }
  Serial.println("ERR COMMAND");
}

void receiveSerial() {
  while (Serial.available() > 0) {
    const int input = Serial.read();
    if (input < 0) return;
    const char byte = static_cast<char>(input);
    if (byte == '\r') continue;
    if (byte == '\n') {
      if (commandOverflow) {
        Serial.println("ERR LINE_TOO_LONG");
      } else {
        commandLine[commandLength] = '\0';
        if (commandLength != 0u) handleCommand(commandLine);
      }
      commandLength = 0u;
      commandOverflow = false;
      continue;
    }
    if (commandLength + 1u >= sizeof(commandLine)) {
      commandOverflow = true;
      continue;
    }
    if (!commandOverflow) commandLine[commandLength++] = byte;
  }
}

}  // namespace

void setup() {
  Serial.begin(kBootBaud);
  Serial.setDebugOutput(false);
  delay(20);
  Serial.printf("READY SYNC-DIAG-%s baud=%lu\n", SDR_FIRMWARE_VERSION,
                static_cast<unsigned long>(kBootBaud));
  Serial.flush();
}

void loop() {
  receiveSerial();
  yield();
}
