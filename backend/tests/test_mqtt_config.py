from unittest.mock import MagicMock, patch

import pytest

from backend.app import create_app
from backend.app.mqtt_consumer import MqttConfig, MqttConsumer
from backend.app.telemetry import TelemetryStore


def test_without_credentials_preserves_anonymous_connection(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MQTT_USERNAME", raising=False)
    monkeypatch.delenv("MQTT_PASSWORD", raising=False)
    config = MqttConfig.from_environment()
    with patch("backend.app.mqtt_consumer.mqtt.Client") as client_factory:
        consumer = MqttConsumer(TelemetryStore(), config)
        consumer.start()
    client = client_factory.return_value
    client.username_pw_set.assert_not_called()
    client.connect_async.assert_called_once_with(config.host, config.port, keepalive=60)
    client.loop_start.assert_called_once_with()


def test_app_configures_credentials_before_connecting(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MQTT_HOST", "broker.example")
    monkeypatch.setenv("MQTT_PORT", "1883")
    monkeypatch.setenv("MQTT_USERNAME", "greentwin")
    monkeypatch.setenv("MQTT_PASSWORD", "example-secret")
    monkeypatch.delenv("MQTT_AUTOSTART", raising=False)
    with patch("backend.app.mqtt_consumer.mqtt.Client") as client_factory:
        app = create_app()
    client = client_factory.return_value
    client.username_pw_set.assert_called_once_with("greentwin", "example-secret")
    client.connect_async.assert_called_once_with("broker.example", 1883, keepalive=60)
    assert client.method_calls.index(next(c for c in client.method_calls if c[0] == "username_pw_set")) < client.method_calls.index(next(c for c in client.method_calls if c[0] == "connect_async"))
    client.loop_start.assert_called_once_with()
    assert "example-secret" not in repr(app.extensions["mqtt_consumer"]._config)


def test_password_without_username_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MQTT_USERNAME", raising=False)
    monkeypatch.setenv("MQTT_PASSWORD", "example-secret")
    with pytest.raises(ValueError, match="MQTT_USERNAME"):
        MqttConfig.from_environment()


def test_authentication_refusal_is_logged_without_subscribing(caplog: pytest.LogCaptureFixture) -> None:
    config = MqttConfig("broker", 1883, "greentwin/v1/telemetry", "test", "user", "example-secret")
    consumer = MqttConsumer(TelemetryStore(), config)
    client = MagicMock()
    reason = MagicMock(is_failure=True)
    reason.__str__.return_value = "Bad user name or password"
    consumer._on_connect(client, None, MagicMock(), reason, None)
    client.subscribe.assert_not_called()
    assert "Bad user name or password" in caplog.text
    assert "MQTT_USERNAME" in caplog.text
    assert "example-secret" not in caplog.text
