#include <WiFi.h>
#include <Wire.h>
#include <DHT.h>
#include <BH1750.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include <esp_system.h>
#include <esp_timer.h>
#include "config.h"
#include "fan_control.h"

constexpr int DHT_PIN = 4, SOIL_LEFT_PIN = 34, SOIL_RIGHT_PIN = 35;
constexpr int FAN_PIN = 26, LIGHT_PIN = 25, SDA_PIN = 18, SCL_PIN = 19;
constexpr int RELAY_ON = HIGH, RELAY_OFF = LOW; // polaridade testada anteriormente
constexpr unsigned long SAMPLE_MS = 3000, RETRY_MS = 5000;
constexpr char FIRMWARE_DIAGNOSTIC_ID[] = "GreenTwin-ESP32-diag-v1";
constexpr char TOPIC[] = "greentwin/v1/telemetry";
constexpr char COMMAND_TOPIC[] = "greentwin/v1/commands";
constexpr char ACK_TOPIC[] = "greentwin/v1/ack";
constexpr uint64_t TEMPERATURE_MAX_AGE_MS = 10000, REMOTE_LINK_TIMEOUT_MS = 30000;
char processedIds[64][33];
unsigned int processedCount = 0;
bool remoteManualFan = false, haveTemperature = false;
float lastTemperature = 0;
uint64_t lastTemperatureMs = 0, disconnectedSinceMs = 0;
void sampleAndPublish();
DHT dht(DHT_PIN, DHT22);
TwoWire sensorWire(1);
BH1750 lightSensor(0x23);
WiFiClient network;
PubSubClient mqtt(network);
bool fanOn = false, lightOn = false, automaticFan = true;
bool lightReady = false, commandSubscribed = false;
char bootId[33];
uint64_t sampleSequence = 0;
unsigned long lastSample = 0, lastWifiAttempt = 0, lastMqttAttempt = 0;

void setFan(bool on) { fanOn = on; digitalWrite(FAN_PIN, on ? RELAY_ON : RELAY_OFF); }
void setLight(bool on) { lightOn = on; digitalWrite(LIGHT_PIN, on ? RELAY_ON : RELAY_OFF); }

void serialCommands() {
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '1' || c == '0' || c == 'a') remoteManualFan = false;
    switch (c) {
      case '1': automaticFan = false; setFan(true); Serial.println("Ventoinha manual ON"); break;
      case '0': automaticFan = false; setFan(false); Serial.println("Ventoinha manual OFF"); break;
      case 'a': automaticFan = true; Serial.println("Ventoinha automatica"); break;
      case 'l': setLight(true); Serial.println("Luz ON"); break;
      case 'd': setLight(false); Serial.println("Luz OFF"); break;
    }
  }
}

bool hexId(const char* id) {
  if (!id || strlen(id) != 32) return false;
  for (int i=0; i<32; ++i) if (!((id[i] >= '0' && id[i] <= '9') || (id[i] >= 'a' && id[i] <= 'f'))) return false;
  return true;
}
void onCommand(char* topic, byte* payload, unsigned int length) {
  if (strcmp(topic, COMMAND_TOPIC) || length > 512) return;
  JsonDocument cmd;
  if (deserializeJson(cmd, payload, length) || !cmd.is<JsonObject>() || cmd.size() != 6) return;
  const char* id = cmd["command_id"] | "";
  const char* device = cmd["device_id"] | "";
  const char* boot = cmd["boot_id"] | "";
  const char* action = cmd["action"] | "";
  if (!cmd["schema_version"].is<int>() || cmd["schema_version"].as<int>() != 1 || !hexId(id) || strcmp(device, DEVICE_ID) || strcmp(boot, bootId) || !cmd["expires_uptime_ms"].is<uint64_t>()) return;
  uint64_t now = esp_timer_get_time() / 1000ULL, expiry = cmd["expires_uptime_ms"].as<uint64_t>();
  bool permitted = !strcmp(action,"fan_auto") || !strcmp(action,"fan_on") || !strcmp(action,"fan_off") || !strcmp(action,"light_on") || !strcmp(action,"light_off");
  bool validExpiry = expiry > now && expiry - now <= 15000;
  bool duplicate = false;
  for (unsigned int i=0; i<processedCount; i++) if (!strcmp(processedIds[i], id)) duplicate = true;
  bool accepted = permitted && validExpiry && !duplicate && processedCount < 64;
  if (accepted) {
    strcpy(processedIds[processedCount++], id);
    if (!strcmp(action,"fan_off")) {
      if (!remoteOffAllowed(lastTemperature, haveTemperature, now - lastTemperatureMs)) accepted = false;
      else { remoteManualFan = true; automaticFan = false; setFan(false); }
    } else if (!strcmp(action,"fan_on")) { remoteManualFan = true; automaticFan = false; setFan(true); }
    else if (!strcmp(action,"fan_auto")) { remoteManualFan = false; automaticFan = true; if (haveTemperature && now-lastTemperatureMs <= TEMPERATURE_MAX_AGE_MS) setFan(automaticFanState(fanOn,lastTemperature,true)); else setFan(true); }
    else if (!strcmp(action,"light_on")) setLight(true);
    else if (!strcmp(action,"light_off")) setLight(false);
  }
  JsonDocument ack;
  ack["schema_version"] = 1; ack["command_id"] = id; ack["device_id"] = DEVICE_ID; ack["boot_id"] = bootId; ack["action"] = action; ack["result"] = accepted ? "accepted" : "rejected";
  char response[400]; size_t size = serializeJson(ack,response,sizeof(response));
  if (size && size < sizeof(response)) mqtt.publish(ACK_TOPIC,response,size);
  if (accepted) sampleAndPublish();
}

void connectNetwork(unsigned long now) {
  if (WiFi.status() != WL_CONNECTED) {
    if (now - lastWifiAttempt >= RETRY_MS) {
      lastWifiAttempt = now;
      Serial.println("A ligar ao Wi-Fi...");
      WiFi.disconnect();
      WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
    }
    return;
  }
  if (!mqtt.connected() && now - lastMqttAttempt >= RETRY_MS) {
    lastMqttAttempt = now;
    Serial.println("A ligar ao MQTT...");
    bool connected = MQTT_USERNAME[0]
      ? mqtt.connect(DEVICE_ID, MQTT_USERNAME, MQTT_PASSWORD)
      : mqtt.connect(DEVICE_ID);
    if (connected) commandSubscribed = mqtt.subscribe(COMMAND_TOPIC);
    if (!connected) { Serial.print("Erro MQTT: "); Serial.println(mqtt.state()); }
  }
  if (mqtt.connected()) mqtt.loop();
}

float soilPercentage(int raw, int dry, int wet) {
  return constrain((dry - raw) * 100.0f / (dry - wet), 0.0f, 100.0f);
}

void sampleAndPublish() {
  const uint64_t sampleSeq = sampleSequence++;
  const uint64_t acquisitionUptimeMs = esp_timer_get_time() / 1000ULL;
  float temperature = dht.readTemperature();
  float humidity = dht.readHumidity();
  int leftRaw = analogRead(SOIL_LEFT_PIN), rightRaw = analogRead(SOIL_RIGHT_PIN);
  if (!lightReady) lightReady = lightSensor.begin(BH1750::CONTINUOUS_HIGH_RES_MODE, 0x23, &sensorWire);
  float lux = lightReady ? lightSensor.readLightLevel() : -1;
  if (lux < 0 || !isfinite(lux)) lightReady = false;
  bool dhtOk = isfinite(temperature) && temperature >= -40 && temperature <= 85 &&
               isfinite(humidity) && humidity >= 0 && humidity <= 100;
  uint64_t currentMs = esp_timer_get_time() / 1000ULL;
  haveTemperature = dhtOk;
  if (dhtOk) { lastTemperature = temperature; lastTemperatureMs = currentMs; }
  if (remoteManualFan && remoteSafetyOverride(temperature, dhtOk, 0)) {
    remoteManualFan = false; automaticFan = true; setFan(true);
  }
  if (automaticFan && dhtOk) {
    setFan(automaticFanState(fanOn, temperature, dhtOk));
  }
  // Não inclui credenciais; apresenta também tentativas sem publicação MQTT.
  const bool mqttConnected = mqtt.connected();
  Serial.printf("GT_DIAG firmware=%s device_id=%s boot_id=%s sample_seq=%llu fan_mode=%s remote_control_ready=%s mqtt_connected=%s command_subscribe_request_sent=%s\n",
                FIRMWARE_DIAGNOSTIC_ID, DEVICE_ID, bootId, (unsigned long long)sampleSeq,
                automaticFan ? "auto" : "manual", (commandSubscribed && mqttConnected) ? "true" : "false",
                mqttConnected ? "true" : "false", commandSubscribed ? "true" : "false");
  if (!dhtOk) Serial.println("ERRO DHT22: leitura invalida; estado da ventoinha mantido");
  if (!lightReady) Serial.println("ERRO BH1750: leitura indisponivel");
  // O ADC não permite distinguir um sensor desligado de todas as leituras válidas.
  if (!dhtOk || !lightReady) { Serial.println("Telemetria nao publicada por erro de sensor"); return; }
  if (!mqtt.connected()) { Serial.println("Telemetria nao publicada: MQTT desligado"); return; }

  JsonDocument doc;
  doc["schema_version"] = 1;
  doc["device_id"] = DEVICE_ID;
  doc["boot_id"] = bootId;
  doc["sample_seq"] = sampleSeq;
  doc["acquisition_uptime_ms"] = acquisitionUptimeMs;
  doc["temperature_c"] = temperature;
  doc["air_humidity_pct"] = humidity;
  doc["soil_left_pct"] = soilPercentage(leftRaw, 3106, 885);
  doc["soil_right_pct"] = soilPercentage(rightRaw, 3270, 1092);
  doc["fan_commanded_on"] = fanOn;
  doc["fan_mode"] = automaticFan ? "auto" : "manual";
  doc["remote_control_ready"] = commandSubscribed && mqtt.connected();
  doc["light_lux"] = lux;
  doc["light_commanded_on"] = lightOn;
  doc["uptime_ms"] = millis();
  doc["data_source"] = "real";
  char payload[512];
  size_t length = serializeJson(doc, payload, sizeof(payload));
  if (length == 0 || length >= sizeof(payload) - 1 || !mqtt.publish(TOPIC, payload, length))
    Serial.println("ERRO: telemetria nao publicada");
  else Serial.println(payload);
}

void setup() {
  Serial.begin(115200);
  pinMode(FAN_PIN, OUTPUT); pinMode(LIGHT_PIN, OUTPUT);
  setFan(false); setLight(false);
  analogReadResolution(12);
  dht.begin();
  sensorWire.begin(SDA_PIN, SCL_PIN);
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  // Com Wi-Fi iniciado, o gerador de hardware fornece aleatoriedade para a sessão.
  uint8_t randomId[16];
  esp_fill_random(randomId, sizeof(randomId));
  for (size_t i = 0; i < sizeof(randomId); ++i) snprintf(bootId + 2 * i, 3, "%02x", randomId[i]);
  Serial.printf("GT_BOOT firmware=%s device_id=%s boot_id=%s\n", FIRMWARE_DIAGNOSTIC_ID, DEVICE_ID, bootId);
  mqtt.setServer(MQTT_HOST, MQTT_PORT);
  mqtt.setCallback(onCommand);
  mqtt.setBufferSize(768);
  mqtt.setSocketTimeout(1);
  lastWifiAttempt = millis();
  lastMqttAttempt = millis() - RETRY_MS;
  lastSample = millis() - SAMPLE_MS;
}

void loop() {
  unsigned long now = millis();
  serialCommands();
  connectNetwork(now);
  uint64_t clockMs = esp_timer_get_time() / 1000ULL;
  if (mqtt.connected()) {
    disconnectedSinceMs = 0;
  } else {
    commandSubscribed = false;
    if (!disconnectedSinceMs) disconnectedSinceMs = clockMs;
    else if (remoteManualFan && clockMs - disconnectedSinceMs >= REMOTE_LINK_TIMEOUT_MS) { remoteManualFan = false; automaticFan = true; if (!haveTemperature || clockMs-lastTemperatureMs > TEMPERATURE_MAX_AGE_MS) setFan(true); }
  }
  if (remoteManualFan && !fanOn && remoteSafetyOverride(lastTemperature, haveTemperature, clockMs-lastTemperatureMs)) { remoteManualFan = false; automaticFan = true; setFan(true); }
  if (now - lastSample >= SAMPLE_MS) { lastSample = now; sampleAndPublish(); }
}
