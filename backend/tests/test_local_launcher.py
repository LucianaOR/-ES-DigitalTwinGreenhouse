import errno
from types import SimpleNamespace
import pytest
from scripts import start_local


def test_existing_mqtt_credentials_remain_private(monkeypatch, capsys):
    env = {'MQTT_USERNAME': 'existing-user', 'MQTT_PASSWORD': 'private-example'}
    monkeypatch.setattr(start_local.getpass, 'getpass', lambda *_: pytest.fail('Não deve pedir password'))
    start_local.configure_mqtt(env)
    assert env['MQTT_USERNAME'] == 'existing-user' and env['MQTT_PASSWORD'] == 'private-example'
    assert 'private-example' not in capsys.readouterr().out


def test_missing_credentials_prompt_securely(monkeypatch, capsys):
    monkeypatch.setattr(start_local.sys.stdin, 'isatty', lambda: True)
    monkeypatch.setattr(start_local.sys.stderr, 'isatty', lambda: True)
    monkeypatch.setattr('builtins.input', lambda _: 'existing-user')
    monkeypatch.setattr(start_local.getpass, 'getpass', lambda _: 'private-example')
    env = {}
    start_local.configure_mqtt(env)
    assert env == {'MQTT_USERNAME': 'existing-user', 'MQTT_PASSWORD': 'private-example'}
    assert 'private-example' not in capsys.readouterr().out


def test_noninteractive_failure_without_secret(capsys, monkeypatch):
    monkeypatch.setattr(start_local.sys.stdin, 'isatty', lambda: False)
    with pytest.raises(SystemExit, match='MQTT_PASSWORD') as error:
        start_local.configure_mqtt({'MQTT_USERNAME': 'existing-user'})
    assert 'private-example' not in str(error.value)


def test_port_conflict_reports_only_executable_and_pid(monkeypatch):
    class FakeSocket:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def bind(self, address): raise OSError(errno.EADDRINUSE, 'ocupada')
    monkeypatch.setattr(start_local.socket, 'socket', FakeSocket)
    monkeypatch.setattr(start_local.subprocess, 'run', lambda *args, **kwargs: SimpleNamespace(stdout='p123\ncPython\n'))
    with pytest.raises(SystemExit, match=r'Python \(PID 123\)'):
        start_local.require_free(5001)


def test_non_conflict_socket_error_is_not_reported_as_occupied(monkeypatch):
    class FakeSocket:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def bind(self, address): raise OSError(errno.EPERM, 'permissão recusada')
    monkeypatch.setattr(start_local.socket, 'socket', FakeSocket)
    with pytest.raises(SystemExit, match='Não foi possível verificar'):
        start_local.require_free(5001)


def test_mqtt_disabled_does_not_prompt(monkeypatch):
    monkeypatch.setattr(start_local.getpass, 'getpass', lambda *_: pytest.fail('Não deve pedir password'))
    start_local.configure_mqtt({'MQTT_AUTOSTART': 'false'})
