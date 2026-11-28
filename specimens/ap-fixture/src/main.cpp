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
constexpr uint8_t kMaxSessionsPerBoot = 16;
constexpr uint32_t kMaxAccumulatedActiveMs = 60000;
constexpr float kOutputPowerLimitDbm = 0.0f;
constexpr char kSsid[] = "SDR8266-RX-TEST";
constexpr uint8_t kMaxClients = 0;
constexpr uint16_t kBeaconIntervalMs = 100;

bool apActive = false;
bool radioOffConfirmed = false;
bool shutdownRetryPending = false;
bool sessionAccountingActive = false;
bool apDisableCallOk = false;
bool wifiModeCallOk = false;
bool wifiForceSleepCallOk = false;
uint8_t lastSdkOpmode = 0xff;
uint8_t sessionCount = 0;
uint32_t sessionStartedMs = 0;
uint32_t apDeadlineMs = 0;
uint32_t accumulatedActiveMs = 0;

bool radioOff() {
  apDisableCallOk = (wifi_get_opmode() & SOFTAP_MODE) == 0
      || WiFi.softAPdisconnect(true);
  wifiModeCallOk = WiFi.mode(WIFI_OFF);
  wifiForceSleepCallOk = WiFi.forceSleepBegin();
  delay(3);
  lastSdkOpmode = wifi_get_opmode();
  const bool sdkModeOff = lastSdkOpmode == NULL_MODE;
  if (sessionAccountingActive) {
    accumulatedActiveMs += millis() - sessionStartedMs;
    sessionStartedMs = millis();
    if (sdkModeOff) sessionAccountingActive = false;
  }
  apActive = (lastSdkOpmode & SOFTAP_MODE) != 0;
  // The helper calls may return false when already off or when modem sleep is
  // unsupported. The SDK mode readback is the decisive control-state check;
  // preserve helper returns separately for diagnostics.
  radioOffConfirmed = sdkModeOff;
  shutdownRetryPending = !radioOffConfirmed;
  if (radioOffConfirmed) {
    apActive = false;
    apDeadlineMs = 0;
  }
  return radioOffConfirmed;
}

void printInfo(const char* type) {
  const uint8_t opmode = wifi_get_opmode();
  lastSdkOpmode = opmode;
  const char* radio = apActive && opmode == SOFTAP_MODE ? "ap"
      : (radioOffConfirmed && opmode == NULL_MODE ? "off" : "unknown");
  const uint32_t remainingActiveMs = accumulatedActiveMs >= kMaxAccumulatedActiveMs
      ? 0 : kMaxAccumulatedActiveMs - accumulatedActiveMs;
  Serial.printf("{\"type\":\"%s\",\"firmware\":\"sdr8266-ap-fixture\","
                "\"version\":\"%s\",\"protocol\":1,\"chip\":\"ESP8266EX\","
                "\"cpu_mhz\":%u,\"flash_bytes\":%u,\"heap_free\":%u,"
                "\"radio\":\"%s\",\"channel\":%u,\"tx_window_ms\":%u,"
                "\"tx_power_limit_setting_dbm\":0,\"session_count\":%u,"
                "\"session_limit\":%u,\"accumulated_active_ms\":%lu,"
                "\"active_budget_remaining_ms\":%lu,\"shutdown_confirmed\":%s,"
                "\"sdk_opmode\":%u,\"sdk_mode_off_readback\":%s,"
                "\"ap_disable_call_ok\":%s,\"wifi_mode_call_ok\":%s,"
                "\"wifi_force_sleep_call_ok\":%s}\n",
                type, SDR_FIRMWARE_VERSION, ESP.getCpuFreqMHz(), ESP.getFlashChipSize(),
                ESP.getFreeHeap(), radio,
                apActive ? wifi_get_channel() : 0, apActive ? kWindowMs : 0,
                sessionCount, kMaxSessionsPerBoot,
                static_cast<unsigned long>(accumulatedActiveMs),
                static_cast<unsigned long>(remainingActiveMs),
                radioOffConfirmed ? "true" : "false", opmode,
                opmode == NULL_MODE ? "true" : "false",
                apDisableCallOk ? "true" : "false",
                wifiModeCallOk ? "true" : "false",
                wifiForceSleepCallOk ? "true" : "false");
}

void startAp() {
  if (apActive || !radioOffConfirmed || wifi_get_opmode() != NULL_MODE) {
    Serial.println("ERR AP_NOT_CONFIRMED_OFF");
    return;
  }
  if (sessionCount >= kMaxSessionsPerBoot ||
      accumulatedActiveMs >= kMaxAccumulatedActiveMs) {
    Serial.println("ERR AP_SESSION_BUDGET_EXHAUSTED");
    return;
  }
  ++sessionCount;
  sessionStartedMs = millis();
  apDeadlineMs = sessionStartedMs + kWindowMs;
  sessionAccountingActive = true;
  WiFi.persistent(false);
  WiFi.setOutputPower(kOutputPowerLimitDbm);
  if (!WiFi.mode(WIFI_AP)) {
    const bool off = radioOff();
    Serial.printf("ERR AP_MODE radio=%s\n", off ? "off" : "unknown");
    return;
  }
  WiFi.setOutputPower(kOutputPowerLimitDbm);
  const bool started = WiFi.softAP(kSsid, nullptr, kChannel,
                                   true, kMaxClients, kBeaconIntervalMs);
  if (!started || wifi_get_opmode() != SOFTAP_MODE || wifi_get_channel() != kChannel) {
    const bool off = radioOff();
    Serial.printf("ERR AP_START radio=%s\n", off ? "off" : "unknown");
    return;
  }
  // Reapply the lowest core-supported output-power limit after AP setup.
  WiFi.setOutputPower(kOutputPowerLimitDbm);
  apActive = true;
  radioOffConfirmed = false;
  shutdownRetryPending = false;
  if (static_cast<int32_t>(millis() - apDeadlineMs) >= 0) {
    const bool off = radioOff();
    Serial.printf("ERR AP_INIT_EXCEEDED_WINDOW radio=%s\n", off ? "off" : "unknown");
    return;
  }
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
    const bool off = radioOff();
    Serial.printf("AP_STOPPED reason=operator radio=%s\n", off ? "off" : "unknown");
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
  radioOff();
  printInfo("hello");
}

void loop() {
  if (sessionAccountingActive && static_cast<int32_t>(millis() - apDeadlineMs) >= 0) {
    const bool off = radioOff();
    Serial.printf("AP_STOPPED reason=timeout radio=%s\n", off ? "off" : "unknown");
  } else if (shutdownRetryPending) {
    const bool off = radioOff();
    if (off) Serial.println("AP_STOPPED reason=shutdown-retry radio=off");
  }
  if (Serial.available() > 0) {
    handleCommand(Serial.readStringUntil('\n'));
  }
  delay(1);
}
