from backend.app import create_app


def test_local_session_authentication_csrf_and_single_use(monkeypatch, tmp_path):
    monkeypatch.setenv('GREENTWIN_BOOTSTRAP_TOKEN', 'b' * 40)
    monkeypatch.delenv('GREENTWIN_CONTROL_TOKEN', raising=False)
    app = create_app({'MQTT_AUTOSTART': False, 'TELEMETRY_DB_PATH': str(tmp_path / 'db.sqlite')})
    client = app.test_client()
    origin = {'Origin': 'http://localhost:5173'}
    payload = {'bootstrap': 'b' * 40}
    assert client.post('/api/v1/control/session', json=payload, headers={'Origin': 'http://evil.example'}).status_code == 403
    assert client.post('/api/v1/control/session', json=payload, headers=origin, environ_overrides={'REMOTE_ADDR': '192.0.2.10'}).status_code == 403
    assert client.post('/api/v1/control/session', json=payload, headers={**origin, 'Host':'evil.example'}).status_code == 403
    response = client.post('/api/v1/control/session', json=payload, headers=origin)
    assert response.status_code == 200
    cookie = response.headers['Set-Cookie']
    assert 'HttpOnly' in cookie and 'SameSite=Strict' in cookie
    csrf = response.json['csrf']
    assert client.post('/api/v1/control/session', json=payload, headers=origin).status_code == 403
    assert client.post('/api/v1/control/commands', json={}, headers=origin).status_code == 403
    assert client.post('/api/v1/control/commands', json={}, headers={**origin,'X-GreenTwin-CSRF':'bad'}).status_code == 403
    assert client.post('/api/v1/control/commands', json={}, headers={'Origin':'http://evil.example','X-GreenTwin-CSRF':csrf}).status_code == 403
    assert client.post('/api/v1/control/commands', json={}, headers={**origin,'X-GreenTwin-CSRF':csrf}).status_code == 409
    assert client.get('/api/v1/control/session', headers=origin).json['csrf'] == csrf
