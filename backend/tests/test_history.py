from datetime import UTC, datetime, timedelta
import json

import pytest

from backend.app import create_app
from backend.app.mqtt_consumer import MqttConfig, MqttConsumer
from backend.app.storage import SQLiteTelemetryStore, timestamp
from backend.app.telemetry import parse_telemetry


def payload(**changes):
    data = dict(schema_version=1, device_id="esp32", temperature_c=23, air_humidity_pct=50,
                soil_left_pct=20, soil_right_pct=30, fan_commanded_on=True,
                uptime_ms=100, data_source="real", light_lux=45, light_commanded_on=False)
    data.update(changes)
    return json.dumps(data)


def test_persists_restarts_and_deduplicates(tmp_path):
    path = str(tmp_path / "readings.sqlite3")
    store = SQLiteTelemetryStore(path)
    record = store.save(parse_telemetry(payload(boot_id="boot-a", sample_seq=1)))
    assert store.save(parse_telemetry(payload(boot_id="boot-a", sample_seq=1))) == record
    store.save(parse_telemetry(payload(uptime_ms=200)))
    store.save(parse_telemetry(payload(uptime_ms=100, data_source="test")))
    reopened = SQLiteTelemetryStore(path)
    assert reopened.latest().telemetry.data_source == "test"
    history = reopened.history(datetime.now(UTC) - timedelta(days=1), datetime.now(UTC) + timedelta(days=1), 10, "real")
    assert len(history) == 2
    assert history[0].telemetry.light_lux == 45
    assert history[0].telemetry.light_commanded_on is False
    assert history[0].received_at.utcoffset() == timedelta(0)


def test_invalid_mqtt_does_not_persist_and_absent_fields_stay_absent(tmp_path):
    store = SQLiteTelemetryStore(str(tmp_path / "readings.sqlite3"))
    consumer = MqttConsumer(store, MqttConfig("localhost", 1883, "greentwin/v1/telemetry", "test"))
    assert not consumer.handle_payload(payload(temperature_c=999))
    assert not consumer.handle_payload(payload(data_source=[]))
    data = json.loads(payload())
    del data['light_lux']
    del data['light_commanded_on']
    assert consumer.handle_payload(json.dumps(data))
    assert store.latest().telemetry.as_dict() == data


def test_history_filter_period_limit_and_latest_compatibility():
    app = create_app({"MQTT_AUTOSTART": False})
    store = app.extensions['telemetry_store']
    for uptime, source in [(1, 'real'), (2, 'test'), (3, 'real')]:
        store.save(parse_telemetry(payload(uptime_ms=uptime, data_source=source)))
    client = app.test_client()
    now = datetime.now(UTC)
    response = client.get('/api/v1/telemetry/history', query_string={
        'start': timestamp(now - timedelta(minutes=1)), 'end': timestamp(now + timedelta(minutes=1)),
        'limit': 1, 'data_source': 'real'})
    assert response.status_code == 200
    assert [r['telemetry']['uptime_ms'] for r in response.json['records']] == [3]
    assert client.get('/api/v1/telemetry/latest').json['telemetry']['uptime_ms'] == 3
    assert client.get('/api/v1/telemetry/history', query_string={'start': '2000-01-01T00:00:00Z', 'end': '2000-01-02T00:00:00Z'}).json['records'] == []


@pytest.mark.parametrize('query', [
    {'limit': '0'}, {'limit': '5001'}, {'limit': '1.5'}, {'limit': '-1'},
    {'start': 'bad'}, {'end': '2025-01-01'}, {'start': '2026-01-01T00:00:00Z', 'end': '2025-01-01T00:00:00Z'},
    {'data_source': 'fake'}, {'other': 'x'}, [('limit', '1'), ('limit', '2')],
])
def test_invalid_history_parameters(query):
    app = create_app({'MQTT_AUTOSTART': False})
    response = app.test_client().get('/api/v1/telemetry/history', query_string=query)
    assert response.status_code == 400
    assert response.json['status'] == 'error'
