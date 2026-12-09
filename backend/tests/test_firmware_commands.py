"""Verifica o mapeamento série preservado no sketch (sem hardware)."""
from pathlib import Path
import re


def test_serial_command_mapping():
    sketch = (Path(__file__).resolve().parents[2] / 'firmware/GreenTwinESP32/GreenTwinESP32.ino').read_text()
    commands = dict(re.findall(r"case '([10ald])':\s*(.*?)\s*break;", sketch))
    assert 'automaticFan = false; setFan(true);' in commands['1']
    assert 'automaticFan = false; setFan(false);' in commands['0']
    assert 'automaticFan = true;' in commands['a']
    assert 'setLight(true);' in commands['l']
    assert 'setLight(false);' in commands['d']
    assert 'if (automaticFan && dhtOk)' in sketch


def test_fan_startup_gpio_and_independence_from_mqtt():
    sketch = (Path(__file__).resolve().parents[2] / 'firmware/GreenTwinESP32/GreenTwinESP32.ino').read_text()
    assert 'FAN_PIN = 26, LIGHT_PIN = 25' in sketch
    assert 'RELAY_ON = HIGH, RELAY_OFF = LOW' in sketch
    assert 'bool fanOn = false, lightOn = false, automaticFan = true;' in sketch
    assert 'digitalWrite(FAN_PIN, on ? RELAY_ON : RELAY_OFF)' in sketch
    loop = sketch.split('void loop() {', 1)[1]
    assert 'serialCommands();' in loop and 'connectNetwork(now);' in loop and 'sampleAndPublish();' in loop
    sample = sketch.split('void sampleAndPublish() {', 1)[1].split('void setup()', 1)[0]
    assert sample.index('setFan(automaticFanState(') < sample.index('if (!mqtt.connected())')
    assert sample.index('setFan(automaticFanState(') < sample.index('doc["fan_mode"]')
    assert 'if (!dhtOk) Serial.println' in sample
    assert 'doc["fan_mode"] = automaticFan ? "auto" : "manual";' in sample


def test_firmware_diagnostic_identifies_session_without_credentials():
    sketch = (Path(__file__).resolve().parents[2] / 'firmware/GreenTwinESP32/GreenTwinESP32.ino').read_text()
    assert 'GreenTwin-ESP32-diag-v1' in sketch
    diagnostic = sketch.split('  // Não inclui credenciais;', 1)[1].split('  if (!dhtOk)', 1)[0]
    for key in ('firmware=', 'device_id=', 'boot_id=', 'sample_seq=', 'fan_mode=', 'remote_control_ready=', 'mqtt_connected=', 'command_subscribe_request_sent='):
        assert key in diagnostic
    assert 'MQTT_PASSWORD' not in diagnostic and 'WIFI_PASSWORD' not in diagnostic
    assert 'GT_BOOT firmware=%s device_id=%s boot_id=%s' in sketch
    assert 'doc["remote_control_ready"] = commandSubscribed && mqtt.connected();' in sketch


def test_loop_compiles_and_handles_mqtt_disconnect_without_hardware(tmp_path):
    """Compila o loop real com dependências simuladas; não compila o sketch completo."""
    import shutil
    import subprocess
    import pytest

    compiler = shutil.which('c++')
    if compiler is None:
        pytest.skip('Compilador C++ indisponível')
    sketch = (Path(__file__).resolve().parents[2] / 'firmware/GreenTwinESP32/GreenTwinESP32.ino').read_text()
    loop = sketch[sketch.index('void loop() {'):]
    source = r'''
#include <cassert>
#include <cstdint>
unsigned long currentMs = 100;
unsigned long millis() { return currentMs; }
uint64_t esp_timer_get_time() { return static_cast<uint64_t>(currentMs) * 1000; }
struct FakeMqtt { bool online = false; bool connected() { return online; } } mqtt;
bool commandSubscribed = true, remoteManualFan = true, automaticFan = false;
bool haveTemperature = true, fanOn = false;
uint64_t disconnectedSinceMs = 0, lastTemperatureMs = 100;
constexpr uint64_t REMOTE_LINK_TIMEOUT_MS = 30000, TEMPERATURE_MAX_AGE_MS = 10000;
constexpr unsigned long SAMPLE_MS = 3000;
unsigned long lastSample = 100;
float lastTemperature = 20;
void serialCommands() {}
void connectNetwork(unsigned long) {}
void sampleAndPublish() {}
bool remoteSafetyOverride(float, bool, uint64_t) { return false; }
void setFan(bool value) { fanOn = value; }
''' + loop + r'''
int main() {
  loop();
  assert(!commandSubscribed && disconnectedSinceMs == 100 && remoteManualFan && !automaticFan);
  currentMs = 30099; loop();
  assert(remoteManualFan && !automaticFan);
  currentMs = 30100; loop();
  assert(!remoteManualFan && automaticFan && fanOn);
  mqtt.online = true; loop();
  assert(disconnectedSinceMs == 0);
}
'''
    path = tmp_path / 'loop_test.cpp'
    binary = tmp_path / 'loop_test'
    path.write_text(source)
    subprocess.run([compiler, '-std=c++17', str(path), '-o', str(binary)], check=True, capture_output=True, text=True)
    subprocess.run([str(binary)], check=True, capture_output=True, text=True)
