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
constexpr char TOPIC[] = "greentwin/v1/telemetry";
DHT dht(DHT_PIN, DHT22);
TwoWire sensorWire(1);
BH1750 lightSensor(0x23);
WiFiClient network;
PubSubClient mqtt(network);
bool fanOn = false, lightOn = false, automaticFan = true;
bool lightReady = false;
char bootId[33];
uint64_t sampleSequence = 0;
unsigned long lastSample = 0, lastWifiAttempt = 0, lastMqttAttempt = 0;

void setFan(bool on) { fanOn = on; digitalWrite(FAN_PIN, on ? RELAY_ON : RELAY_OFF); }
void setLight(bool on) { lightOn = on; digitalWrite(LIGHT_PIN, on ? RELAY_ON : RELAY_OFF); }

void serialCommands() {
  while (Serial.available()) {
    char c = Serial.read();
    switch (c) {
      case '1': automaticFan = false; setFan(true); Serial.println("Ventoinha manual ON"); break;
      case '0': automaticFan = false; setFan(false); Serial.println("Ventoinha manual OFF"); break;
      case 'a': automaticFan = true; Serial.println("Ventoinha automatica"); break;
      case 'l': setLight(true); Serial.println("Luz ON"); break;
      case 'd': setLight(false); Serial.println("Luz OFF"); break;
    }
  }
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
  if (automaticFan && dhtOk) {
    setFan(automaticFanState(fanOn, temperature, dhtOk));
  }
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
  mqtt.setServer(MQTT_HOST, MQTT_PORT);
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
  if (now - lastSample >= SAMPLE_MS) { lastSample = now; sampleAndPublish(); }
}
