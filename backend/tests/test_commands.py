import pytest

from backend.app import create_app
from backend.app.commands import create_command


def test_create_fan_command():
    command = create_command({
        "actuator": "fan",
        "action": "on",
    })

    assert command["actuator"] == "fan"
    assert command["action"] == "on"
    assert command["data_source"] == "test"
    assert command["command_id"]


def test_unique_command_ids():
    data = {
        "actuator": "fan",
        "action": "off",
    }

    first = create_command(data)
    second = create_command(data)

    assert first["command_id"] != second["command_id"]


def test_automatic_fan_command():
    command = create_command({
        "actuator": "fan",
        "action": "auto",
    })

    assert command["action"] == "auto"


@pytest.mark.parametrize("data", [
    None,
    {},
    {"actuator": "pump", "action": "on"},
    {"actuator": "fan", "action": "invalid"},
    {"actuator": "light", "action": "auto"},
    {"actuator": [], "action": "on"},
    {"actuator": "fan", "action": []},
    {
        "actuator": "fan",
        "action": "on",
        "extra": True,
    },
])
def test_invalid_command(data):
    with pytest.raises(ValueError):
        create_command(data)


def test_commands_disabled():
    app = create_app({
        "MQTT_AUTOSTART": False,
        "COMMAND_TEST_ENABLED": False,
    })

    response = app.test_client().post(
        "/api/v1/commands/test",
        json={
            "actuator": "fan",
            "action": "on",
        },
    )

    assert response.status_code == 403


def test_mqtt_unavailable():
    app = create_app({
        "MQTT_AUTOSTART": False,
        "COMMAND_TEST_ENABLED": True,
    })

    response = app.test_client().post(
        "/api/v1/commands/test",
        json={
            "actuator": "fan",
            "action": "on",
        },
    )

    assert response.status_code == 503


def test_publish_command(monkeypatch):
    app = create_app({
        "MQTT_AUTOSTART": False,
        "COMMAND_TEST_ENABLED": True,
    })

    published = []

    class FakeConsumer:
        def publish_test_command(self, command):
            published.append(command)
            return True

    app.extensions["mqtt_consumer"] = FakeConsumer()

    response = app.test_client().post(
        "/api/v1/commands/test",
        json={
            "actuator": "light",
            "action": "on",
        },
    )

    assert response.status_code == 202
    assert response.json["status"] == "published"
    assert len(published) == 1
    assert published[0]["actuator"] == "light"



def test_command_confirmation():
    from backend.app.commands import CommandRegistry

    registry = CommandRegistry()

    command = create_command({
        "actuator": "fan",
        "action": "on",
    })

    registry.register(command)

    command_id = command["command_id"]

    assert registry.get(command_id)["status"] == "pending"

    ack = {
        "schema_version": 1,
        "command_id": command_id,
        "device_id": command["device_id"],
        "actuator": "fan",
        "applied": True,
        "state": "on",
    }

    assert registry.acknowledge(ack)

    assert registry.get(
        command_id
    )["status"] == "confirmed"

    assert not registry.acknowledge(ack)


def test_wrong_device_confirmation():
    from backend.app.commands import CommandRegistry

    registry = CommandRegistry()

    command = create_command({
        "actuator": "fan",
        "action": "on",
    })

    registry.register(command)

    assert not registry.acknowledge({
        "schema_version": 1,
        "command_id": command["command_id"],
        "device_id": "wrong-device",
        "actuator": "fan",
        "applied": True,
        "state": "on",
    })

    assert registry.get(
        command["command_id"]
    )["status"] == "pending"


def test_command_timeout(monkeypatch):
    from backend.app.commands import CommandRegistry

    monkeypatch.setattr(
        "backend.app.commands.monotonic",
        lambda: 100.0,
    )

    registry = CommandRegistry()

    command = create_command({
        "actuator": "light",
        "action": "off",
    })

    registry.register(command)

    monkeypatch.setattr(
        "backend.app.commands.monotonic",
        lambda: 106.0,
    )

    assert registry.get(
        command["command_id"]
    )["status"] == "timeout"


def test_rejected_command():
    from backend.app.commands import CommandRegistry

    registry = CommandRegistry()

    command = create_command({
        "actuator": "fan",
        "action": "on",
    })

    registry.register(command)

    assert registry.acknowledge({
        "schema_version": 1,
        "command_id": command["command_id"],
        "device_id": command["device_id"],
        "actuator": "fan",
        "applied": False,
        "state": "off",
    })

    assert registry.get(
        command["command_id"]
    )["status"] == "rejected"


def test_late_confirmation(monkeypatch):
    from backend.app.commands import CommandRegistry

    monkeypatch.setattr(
        "backend.app.commands.monotonic",
        lambda: 100.0,
    )

    registry = CommandRegistry()

    command = create_command({
        "actuator": "fan",
        "action": "on",
    })

    registry.register(command)

    monkeypatch.setattr(
        "backend.app.commands.monotonic",
        lambda: 106.0,
    )

    assert not registry.acknowledge({
        "schema_version": 1,
        "command_id": command["command_id"],
        "device_id": command["device_id"],
        "actuator": "fan",
        "applied": True,
        "state": "on",
    })

    assert registry.get(
        command["command_id"]
    )["status"] == "timeout"
