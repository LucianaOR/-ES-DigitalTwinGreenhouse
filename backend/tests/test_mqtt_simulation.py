"""Integração isolada: broker temporário e simulador, sem cargas físicas."""
import json
import shutil
import socket
import subprocess
import threading
import time
import uuid
import pytest
import paho.mqtt.client as mqtt
from backend.app.command_contract import SimulatedDevice


def test_local_mqtt_simulated_device():
    executable = shutil.which('mosquitto')
    if not executable:
        pytest.skip('Mosquitto não instalado')
    try:
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
    except PermissionError:
        pytest.skip('Sockets locais bloqueados pelo ambiente')
    broker = subprocess.Popen([executable, '-p', str(port)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id='test-' + uuid.uuid4().hex)
    ready, finished = threading.Event(), threading.Event()
    results = []
    device = SimulatedDevice('simulated', 'test-boot')
    topic = 'greentwin/test/' + uuid.uuid4().hex
    def connected(c, userdata, flags, reason, properties):
        if not reason.is_failure:
            c.subscribe(topic, qos=0)
    def subscribed(c, userdata, mid, reason_codes, properties):
        ready.set()
    def received(c, userdata, msg):
        results.append((device.process(json.loads(msg.payload), 10000), msg.retain))
        finished.set()
    client.on_connect, client.on_subscribe, client.on_message = connected, subscribed, received
    try:
        for attempt in range(50):
            try:
                client.connect('127.0.0.1', port, 10)
                break
            except ConnectionRefusedError:
                time.sleep(.02)
        else:
            pytest.fail('Broker temporário indisponível')
        client.loop_start()
        assert ready.wait(3)
        payload = {'schema_version': 1, 'command_id': 'a'*32, 'device_id': 'simulated', 'boot_id': 'test-boot', 'action': 'fan_on', 'expires_uptime_ms': 12000}
        info = client.publish(topic, json.dumps(payload), qos=0, retain=False)
        info.wait_for_publish(timeout=3)
        assert finished.wait(3)
        assert results == [({'command_id': 'a'*32, 'result': 'accepted'}, False)]
        assert device.fan_on
    finally:
        client.loop_stop()
        client.disconnect()
        broker.terminate()
        broker.wait(timeout=3)


def test_http_mqtt_device_ack_round_trip(monkeypatch, tmp_path):
    from backend.app import create_app
    from backend.app.mqtt_consumer import MqttConfig, MqttConsumer
    from backend.app.telemetry import parse_telemetry
    from backend.app.command_contract import COMMAND_TOPIC, ACK_TOPIC
    executable = shutil.which('mosquitto')
    if not executable: pytest.skip('Mosquitto não instalado')
    try:
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0)); port = sock.getsockname()[1]
    except PermissionError: pytest.skip('Sockets locais bloqueados pelo ambiente')
    broker = subprocess.Popen([executable, '-p', str(port)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    monkeypatch.setenv('GREENTWIN_BOOTSTRAP_TOKEN', 't'*40)
    monkeypatch.delenv('GREENTWIN_CONTROL_TOKEN', raising=False)
    app = create_app({'MQTT_AUTOSTART': False, 'TELEMETRY_DB_PATH': str(tmp_path/'t.db')})
    store = app.extensions['telemetry_store']; service = app.extensions['command_service']
    device = SimulatedDevice('simulated', 'test-boot')
    consumer = MqttConsumer(store, MqttConfig('127.0.0.1',port,'greentwin/v1/telemetry','backend-'+uuid.uuid4().hex, 'synthetic-user', 'synthetic-password'))
    service.consumer = consumer; consumer.ack_handler = service.acknowledge
    sim = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id='sim-'+uuid.uuid4().hex)
    subscribed = threading.Event()
    def conn(c, userdata, flags, reason, properties): c.subscribe(COMMAND_TOPIC)
    def sub(c, userdata, mid, reasons, properties): subscribed.set()
    def message(c, userdata, msg):
        command = json.loads(msg.payload)
        result = device.process(command, 10001)
        ack = {'schema_version':1, 'device_id':command['device_id'], 'boot_id':command['boot_id'], 'action':command['action'], **result}
        c.publish(ACK_TOPIC, json.dumps(ack), retain=False)
    sim.on_connect, sim.on_subscribe, sim.on_message = conn, sub, message
    try:
        for attempt in range(100):
            try: sim.connect('127.0.0.1', port, 10); break
            except ConnectionRefusedError: time.sleep(.02)
        else: pytest.fail('Broker temporário indisponível')
        sim.loop_start(); consumer.start()
        assert subscribed.wait(3)
        for _ in range(100):
            if consumer.connected(): break
            time.sleep(.02)
        assert consumer.connected()
        data = dict(schema_version=1, device_id='simulated', boot_id='test-boot', sample_seq=1, acquisition_uptime_ms=10000, uptime_ms=10000, temperature_c=20, air_humidity_pct=50, soil_left_pct=20, soil_right_pct=30, fan_commanded_on=False, remote_control_ready=True, data_source='real')
        store.save(parse_telemetry(json.dumps(data)))
        headers={'Origin':'http://localhost:5173'}
        client=app.test_client(); identifier='f'*32
        session=client.post('/api/v1/control/session', json={'bootstrap':'t'*40}, headers=headers)
        assert session.status_code == 200
        headers['X-GreenTwin-CSRF']=session.json['csrf']
        assert client.post('/api/v1/control/commands',json={'action':'fan_on','device_id':'simulated','command_id':identifier},headers={**headers, 'Origin':'http://evil.example'}).status_code == 403
        response=client.post('/api/v1/control/commands',json={'action':'fan_on','device_id':'simulated','command_id':identifier},headers=headers)
        assert response.status_code == 202
        for _ in range(150):
            result=client.get('/api/v1/control/commands/'+identifier,headers=headers).json
            if result['status'] != 'pending': break
            time.sleep(.02)
        assert result['status'] == 'accepted' and device.fan_on
    finally:
        sim.loop_stop(); sim.disconnect(); consumer.stop(); broker.terminate(); broker.wait(timeout=3)
