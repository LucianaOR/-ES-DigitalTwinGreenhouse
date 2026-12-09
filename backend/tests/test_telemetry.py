from backend.app import create_app
from backend.app.mqtt_consumer import MqttConfig, MqttConsumer
from backend.app.telemetry import TelemetryStore, parse_telemetry
import pytest


VALID_PAYLOAD = b"""{
  "schema_version": 1,
  "device_id": "esp32-miniestufa-01",
  "temperature_c": 22.4,
  "air_humidity_pct": 61.5,
  "soil_left_pct": 48.0,
  "soil_right_pct": 51.2,
  "fan_commanded_on": false,
  "uptime_ms": 123456,
  "data_source": "real"
}"""


def test_parse_telemetry_accepts_valid_contract() -> None:
    telemetry = parse_telemetry(VALID_PAYLOAD)

    assert telemetry.device_id == "esp32-miniestufa-01"
    assert telemetry.soil_right_pct == 51.2


@pytest.mark.parametrize(
    ("replacement", "replacement_value", "expected_fragment"),
    [
        (b'"temperature_c": 22.4', b'"temperature_c": 90', "temperature_c"),
        (b'"fan_commanded_on": false', b'"fan_commanded_on": "false"', "fan_commanded_on"),
        (b'"schema_version": 1', b'"schema_version": 1.0', "schema_version"),
    ],
)
def test_parse_telemetry_rejects_out_of_range_or_wrong_type(
    replacement: bytes, replacement_value: bytes, expected_fragment: str
) -> None:
    invalid_payload = VALID_PAYLOAD.replace(replacement, replacement_value)

    with pytest.raises(ValueError, match=expected_fragment):
        parse_telemetry(invalid_payload)


def test_consumer_rejects_invalid_message_without_replacing_last_value() -> None:
    store = TelemetryStore()
    consumer = MqttConsumer(store, MqttConfig("127.0.0.1", 1883, "greentwin/v1/telemetry", "test-client"))

    assert consumer.handle_payload(VALID_PAYLOAD) is True
    first_record = store.latest()
    assert consumer.handle_payload(b'{"temperature_c": 500}') is False

    assert store.latest() == first_record


def test_latest_endpoint_explicitly_reports_absence_of_data() -> None:
    app = create_app({"MQTT_AUTOSTART": False})
    response = app.test_client().get("/api/v1/telemetry/latest")

    assert response.status_code == 200
    assert response.get_json() == {"status": "no_data", "telemetry": None}


def test_latest_endpoint_returns_source_and_freshness_for_valid_message() -> None:
    app = create_app({"MQTT_AUTOSTART": False})
    store = app.extensions["telemetry_store"]
    store.save(parse_telemetry(VALID_PAYLOAD))

    response = app.test_client().get("/api/v1/telemetry/latest")
    body = response.get_json()

    assert response.status_code == 200
    assert body["status"] == "ok"
    assert body["freshness"] == "fresh"
    assert body["telemetry"]["data_source"] == "real"


def test_optional_light_fields_reach_api_and_old_messages_remain_unchanged() -> None:
    import json

    old = json.loads(VALID_PAYLOAD)
    assert parse_telemetry(VALID_PAYLOAD).as_dict() == old
    old.update(light_lux=123.5, light_commanded_on=True)
    app = create_app({"MQTT_AUTOSTART": False})
    consumer = MqttConsumer(app.extensions["telemetry_store"], MqttConfig("127.0.0.1", 1883, "greentwin/v1/telemetry", "test-client"))
    assert consumer.handle_payload(json.dumps(old))
    body = app.test_client().get("/api/v1/telemetry/latest").get_json()
    assert body["telemetry"]["light_lux"] == 123.5
    assert body["telemetry"]["light_commanded_on"] is True


@pytest.mark.parametrize("field,value", [
    ("light_lux", -1), ("light_lux", True), ("light_lux", None),
    ("light_lux", float("inf")), ("light_lux", float("nan")),
    ("light_commanded_on", 1), ("light_commanded_on", None),
    ("light_commanded_on", "false"),
])
def test_invalid_optional_light_fields_rejected(field: str, value: object) -> None:
    import json
    data = json.loads(VALID_PAYLOAD)
    data[field] = value
    with pytest.raises(ValueError, match=field):
        parse_telemetry(json.dumps(data))


def test_optional_fan_mode_backwards_compatible():
    import json
    data = json.loads(VALID_PAYLOAD)
    assert 'fan_mode' not in parse_telemetry(VALID_PAYLOAD).as_dict()
    data['fan_mode'] = 'auto'
    assert parse_telemetry(json.dumps(data)).fan_mode == 'auto'
    data['fan_mode'] = 'unknown'
    with pytest.raises(ValueError, match='fan_mode'):
        parse_telemetry(json.dumps(data))


def test_fan_mode_and_command_survive_mqtt_storage_and_api():
    import json
    app = create_app({'MQTT_AUTOSTART': False})
    consumer = MqttConsumer(app.extensions['telemetry_store'], MqttConfig('localhost', 1883, 'greentwin/v1/telemetry', 'test'))
    data = json.loads(VALID_PAYLOAD)
    data.update(fan_mode='manual', fan_commanded_on=True)
    assert consumer.handle_payload(json.dumps(data))
    result = app.test_client().get('/api/v1/telemetry/latest').get_json()['telemetry']
    assert result['fan_mode'] == 'manual' and result['fan_commanded_on'] is True
    data.pop('fan_mode')
    data['fan_commanded_on'] = False
    assert consumer.handle_payload(json.dumps(data))
    result = app.test_client().get('/api/v1/telemetry/latest').get_json()['telemetry']
    assert 'fan_mode' not in result and result['fan_commanded_on'] is False
