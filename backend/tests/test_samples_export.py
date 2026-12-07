import csv
import io
import json
import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

from backend.app import create_app
from backend.app.mqtt_consumer import MqttConfig, MqttConsumer
from backend.app.storage import SQLiteTelemetryStore, timestamp
from backend.app.telemetry import parse_telemetry
from test_history import payload


def test_consecutive_equal_samples_retransmission_and_restart(tmp_path):
    store = SQLiteTelemetryStore(str(tmp_path / 'samples.sqlite3'))
    consumer = MqttConsumer(store, MqttConfig('localhost', 1883, 'greentwin/v1/telemetry', 'test'))
    first = payload(boot_id='boot-a', sample_seq=1, acquisition_uptime_ms=100)
    assert consumer.handle_payload(first)
    assert consumer.handle_payload(first)  # retransmissão
    assert consumer.handle_payload(payload(boot_id='boot-a', sample_seq=2, acquisition_uptime_ms=100))
    assert consumer.handle_payload(payload(boot_id='boot-b', sample_seq=1, acquisition_uptime_ms=100))
    assert not consumer.handle_payload(payload(boot_id='boot-a', sample_seq=1, temperature_c=24))
    assert consumer.handle_payload(payload())  # sem identidade, não é possível deduplicar
    assert consumer.handle_payload(payload())
    now = datetime.now(UTC)
    rows = SQLiteTelemetryStore(store.path).history(now - timedelta(minutes=1), now + timedelta(minutes=1), 100, 'real')
    assert len(rows) == 5
    assert [r.telemetry.boot_id for r in rows] == ['boot-a', 'boot-a', 'boot-b', None, None]
    assert rows[0].telemetry.acquisition_uptime_ms == 100


def test_upgrade_preserves_existing_database(tmp_path):
    path = str(tmp_path / 'old.sqlite3')
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE telemetry (id INTEGER PRIMARY KEY, received_at TEXT NOT NULL, device_id TEXT NOT NULL, data_source TEXT NOT NULL, payload TEXT NOT NULL)')
        db.execute('INSERT INTO telemetry(received_at,device_id,data_source,payload) VALUES (?,?,?,?)', ('2025-01-01T00:00:00.000000Z', 'esp32', 'real', payload()))
    store = SQLiteTelemetryStore(path)
    assert store.latest().telemetry.device_id == 'esp32'
    store.save(parse_telemetry(payload(boot_id='new-boot', sample_seq=1)))
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT count(*) FROM telemetry').fetchone()[0] == 2


def test_csv_real_only_all_rows_utc_and_missing_fields():
    app = create_app({'MQTT_AUTOSTART': False})
    store = app.extensions['telemetry_store']
    raw = json.loads(payload(boot_id='session', sample_seq=7, acquisition_uptime_ms=123, acquired_at='2025-01-01T12:00:00+01:00'))
    del raw['light_lux']
    del raw['light_commanded_on']
    store.save(parse_telemetry(json.dumps(raw)))
    store.save(parse_telemetry(payload(data_source='test')))
    response = app.test_client().get('/api/v1/telemetry/export.csv')
    assert response.status_code == 200
    assert response.mimetype == 'text/csv'
    rows = list(csv.DictReader(io.StringIO(response.get_data(as_text=True))))
    assert len(rows) == 1
    row = rows[0]
    assert row['data_source'] == 'real'
    assert row['received_at'].endswith('Z')
    assert row['acquired_at'] == '2025-01-01T11:00:00Z'
    assert row['acquisition_uptime_ms'] == '123'
    assert row['boot_id'] == 'session' and row['sample_seq'] == '7'
    assert row['light_lux'] == '' and row['light_commanded_on'] == ''
    assert row['fan_commanded_on'] == 'True'
    assert app.test_client().get('/api/v1/telemetry/export.csv?end=2000-01-01T00:00:00Z').get_data(as_text=True).count('\n') == 1


@pytest.mark.parametrize('query', [
    {'start': 'bad'}, {'end': '2025-01-01'}, {'start': '2026-01-01T00:00:00Z', 'end': '2025-01-01T00:00:00Z'},
    {'data_source': 'test'}, [('start', 'a'), ('start', 'b')],
])
def test_invalid_export_parameters(query):
    app = create_app({'MQTT_AUTOSTART': False})
    assert app.test_client().get('/api/v1/telemetry/export.csv', query_string=query).status_code == 400


@pytest.mark.parametrize('extra', [
    {'boot_id': 'x'}, {'sample_seq': 1}, {'boot_id': '', 'sample_seq': 1},
    {'boot_id': 'x', 'sample_seq': True}, {'boot_id': 'x', 'sample_seq': -1},
    {'acquisition_uptime_ms': None}, {'acquired_at': '2025-01-01'}, {'acquired_at': None},
])
def test_invalid_sample_metadata(extra):
    with pytest.raises(ValueError):
        parse_telemetry(payload(**extra))
