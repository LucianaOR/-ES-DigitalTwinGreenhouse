from datetime import datetime, timedelta, timezone
import json
from backend.app import create_app
from backend.app.storage import timestamp


def test_history_view_complete_extrema_and_gaps(tmp_path):
    app = create_app({'MQTT_AUTOSTART': False, 'TELEMETRY_DB_PATH': str(tmp_path / 'test.sqlite3')})
    store = app.extensions['telemetry_store']
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    payload = dict(schema_version=1, device_id='esp', temperature_c=20, air_humidity_pct=50, soil_left_pct=20, soil_right_pct=30, fan_commanded_on=False, uptime_ms=100, data_source='real', light_lux=30)
    rows = []
    for i in range(6001):
        data = dict(payload, temperature_c=80 if i == 23 else -30 if i == 24 else 20)
        rows.append((timestamp(start + timedelta(seconds=i + (100 if i >= 4000 else 0))), 'esp', 'real', json.dumps(data)))
    with store._connect() as db:
        db.executemany('INSERT INTO telemetry(received_at,device_id,data_source,payload) VALUES(?,?,?,?)', rows)
    client = app.test_client()
    params = {'start': timestamp(start), 'end': timestamp(start + timedelta(seconds=6100))}
    response = client.get('/api/v1/telemetry/history-view', query_string=params)
    assert response.status_code == 200
    result = response.json
    assert result['count'] == 6001 and result['aggregated'] and len(result['periods']) == 2
    points = [r for period in result['periods'] for r in period]
    assert datetime.fromisoformat(points[0]['received_at'].replace('Z', '+00:00')) == start
    assert datetime.fromisoformat(points[-1]['received_at'].replace('Z', '+00:00')) == start + timedelta(seconds=6100)
    assert max(r['temperature_c'] for r in points) == 80 and min(r['temperature_c'] for r in points) == -30
    assert len(client.get('/api/v1/telemetry/history', query_string={**params, 'limit': 5000}).json['records']) == 5000
    assert client.get('/api/v1/telemetry/history-view?start=bad').status_code == 400
    assert client.get('/api/v1/telemetry/history-view?start=2026-01-01').status_code == 400
    assert client.get('/api/v1/telemetry/history-view?start=2030-01-01T00:00:00Z&end=2030-01-02T00:00:00Z').json['count'] == 0
    assert client.get('/api/v1/telemetry/experimental').status_code == 404
    assert client.get('/api/v1/telemetry/thermal-model').status_code == 404
