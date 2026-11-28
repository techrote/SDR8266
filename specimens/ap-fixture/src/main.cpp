// Bounded standard-Wi-Fi source for controlled ESP8266 RX experiments.
// Startup is radio-off; one operator command starts a hidden, clientless AP
// beacon for 30 seconds at a 0 dBm SDK output-power limit on channel 13.

#include <Arduino.h>
#include <ESP8266WiFi.h>
#include <user_interface.h>

#ifndef SDR_FIRMWARE_VERSION
#define SDR_FIRMWARE_VERSION "dev"
#endif

namespace {
constexpr uint8_t kChannel = 13;
constexpr uint32_t kWindowMs = 30000;
constexpr float kOutputPowerLimitDbm = 0.0f;
constexpr char kSsid[] = "SDR8266-RX-TEST";
constexpr uint8_t kMaxClients = 0;
constexpr uint16_t kBeaconIntervalMs = 100;

bool apActive = false;
bool apStartedOnce = false;
uint32_t apDeadlineMs = 0;

void radioOff() {
  apActive = false;
  WiFi.softAPdisconnect(true);
  WiFi.mode(WIFI_OFF);
  WiFi.forceSleepBegin();
  delay(3);
}

void printInfo(const char* type) {
  Serial.printf("{\"type\":\"%s\",\"firmware\":\"sdr8266-ap-fixture\","
                "\"version\":\"%s\",\"protocol\":1,\"chip\":\"ESP8266EX\","
                "\"cpu_mhz\":%u,\"flash_bytes\":%u,\"heap_free\":%u,"
                "\"radio\":\"%s\",\"channel\":%u,\"tx_window_ms\":%u,"
                "\"tx_power_limit_setting_dbm\":0}\n",
                type, SDR_FIRMWARE_VERSION, ESP.getCpuFreqMHz(), ESP.getFlashChipSize(),
                ESP.getFreeHeap(), apActive ? "ap" : "off",
                apActive ? kChannel : 0, apActive ? kWindowMs : 0);
}

void startAp() {
  if (apActive || apStartedOnce) {
    Serial.println("ERR AP_ALREADY_USED_REBOOT_REQUIRED");
    return;
  }
  apStartedOnce = true;
  WiFi.persistent(false);
  WiFi.setOutputPower(kOutputPowerLimitDbm);
  if (!WiFi.mode(WIFI_AP)) {
    radioOff();
    Serial.println("ERR AP_MODE");
    return;
  }
  WiFi.setOutputPower(kOutputPowerLimitDbm);
  const bool started = WiFi.softAP(kSsid, nullptr, kChannel,
                                   true, kMaxClients, kBeaconIntervalMs);
  if (!started || WiFi.channel() != kChannel) {
    radioOff();
    Serial.println("ERR AP_START");
    return;
  }
  // Reapply the lowest core-supported output-power limit after AP setup.
  WiFi.setOutputPower(kOutputPowerLimitDbm);
  apActive = true;
  apDeadlineMs = millis() + kWindowMs;
  Serial.printf("AP_STARTED window_ms=%lu channel=%u center_mhz=2472 "
                "tx_power_limit_setting_dbm=0 ssid=%s clients=0\n",
                static_cast<unsigned long>(kWindowMs), kChannel, kSsid);
}

void handleCommand(String command) {
  command.trim();
  if (command == "INFO") {
    printInfo("info");
  } else if (command == "AP START") {
    startAp();
  } else if (command == "AP STOP") {
    radioOff();
    Serial.println("AP_STOPPED reason=operator radio=off");
  } else {
    Serial.println("ERR UNKNOWN_COMMAND");
  }
}
}  // namespace

void setup() {
  Serial.begin(115200, SERIAL_8N1);
  Serial.setDebugOutput(false);
  Serial.setTimeout(25);
  WiFi.persistent(false);
  WiFi.mode(WIFI_OFF);
  WiFi.forceSleepBegin();
  delay(5);
  printInfo("hello");
}

void loop() {
  if (apActive && static_cast<int32_t>(millis() - apDeadlineMs) >= 0) {
    radioOff();
    Serial.println("AP_STOPPED reason=timeout radio=off");
  }
  if (Serial.available() > 0) {
    handleCommand(Serial.readStringUntil('\n'));
  }
  delay(1);
}
