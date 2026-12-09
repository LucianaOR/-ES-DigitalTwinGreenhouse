import json
from datetime import datetime, timezone
from backend.app import create_app
from backend.app.telemetry import parse_telemetry

class FakeMqtt:
    def __init__(self): self.sent = []; self.online = True
    def command_channel_authenticated(self): return True
    def connected(self): return self.online
    def publish_command(self, topic, payload): self.sent.append((topic, json.loads(payload))); return self.online


def test_authenticated_request_and_correlated_ack(monkeypatch, tmp_path):
    monkeypatch.setenv('GREENTWIN_CONTROL_TOKEN', 'x'*40)
    app = create_app({'MQTT_AUTOSTART': False, 'TELEMETRY_DB_PATH': str(tmp_path/'t.db')})
    service = app.extensions['command_service']
    mqtt = FakeMqtt(); service.consumer = mqtt
    data = dict(schema_version=1, device_id='esp', boot_id='boot', sample_seq=1, acquisition_uptime_ms=10000, uptime_ms=10000, temperature_c=20, air_humidity_pct=50, soil_left_pct=20, soil_right_pct=30, fan_commanded_on=False, remote_control_ready=True, data_source='real')
    app.extensions['telemetry_store'].save(parse_telemetry(json.dumps(data)))
    client = app.test_client()
    headers = {'X-GreenTwin-Token': 'x'*40, 'Origin':'http://localhost:5173'}
    body = {'action':'fan_on','command_id':'a'*32,'device_id':'esp'}
    assert client.post('/api/v1/control/commands',json=body).status_code == 403
    assert client.post('/api/v1/control/commands',json=body,headers={**headers,'Origin':'https://evil.example'}).status_code == 403
    assert client.get('/api/v1/control/status',headers=headers).json['ready']
    response = client.post('/api/v1/control/commands',json=body,headers=headers)
    assert response.status_code == 202 and response.json['status'] == 'pending'
    assert mqtt.sent[0][0] == 'greentwin/v1/commands'
    assert mqtt.sent[0][1]['expires_uptime_ms'] == 19000
    assert client.post('/api/v1/control/commands',json={**body,'command_id':'b'*32,'action':'fan_off'},headers=headers).status_code == 409
    ack = {'schema_version':1,'command_id':'a'*32,'device_id':'esp','boot_id':'boot','action':'fan_on','result':'accepted'}
    service.acknowledge(json.dumps({**ack,'boot_id':'other'}))
    assert client.get('/api/v1/control/commands/'+'a'*32,headers=headers).json['status'] == 'pending'
    service.acknowledge(json.dumps(ack))
    assert client.get('/api/v1/control/commands/'+'a'*32,headers=headers).json['status'] == 'accepted'
    assert client.post('/api/v1/control/commands',json=body,headers=headers).status_code == 409
    mqtt.online = False
    assert client.post('/api/v1/control/commands',json={**body,'command_id':'c'*32},headers=headers).status_code == 503
