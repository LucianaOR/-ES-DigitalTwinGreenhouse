
"""Validação, criação e gestão de comandos GreenTwin."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4
from threading import Lock
from time import monotonic


TEST_COMMAND_TOPIC = "greentwin/v1/test/commands"
TEST_ACK_TOPIC = "greentwin/v1/test/ack"

ALLOWED_ACTUATORS = {"fan", "light"}
ALLOWED_ACTIONS = {"on", "off", "auto"}

COMMAND_TIMEOUT_SECONDS = 5


def create_command(data):
    """Valida os parâmetros e cria um comando único."""

    if not isinstance(data, dict):
        raise ValueError("O comando deve ser um objeto JSON.")

    if set(data) != {"actuator", "action"}:
        raise ValueError(
            "O comando deve conter actuator e action."
        )

    actuator = data.get("actuator")
    action = data.get("action")

    if (
        not isinstance(actuator, str)
        or actuator not in ALLOWED_ACTUATORS
    ):
        raise ValueError("Equipamento inválido.")

    if (
        not isinstance(action, str)
        or action not in ALLOWED_ACTIONS
    ):
        raise ValueError("Ação inválida.")

    if action == "auto" and actuator != "fan":
        raise ValueError(
            "O modo automático só está disponível "
            "para a ventoinha."
        )

    now = datetime.now(UTC)

    return {
        "schema_version": 1,
        "command_id": str(uuid4()),
        "device_id": "esp32-command-test",
        "actuator": actuator,
        "action": action,
        "created_at": now.isoformat(),
        "expires_at": (
            now + timedelta(
                seconds=COMMAND_TIMEOUT_SECONDS
            )
        ).isoformat(),
        "data_source": "test",
    }


class CommandRegistry:
    """Registo temporário de comandos e confirmações."""

    def __init__(self):
        self._commands = {}
        self._lock = Lock()

    def register(self, command):
        with self._lock:
            self._commands[command["command_id"]] = {
                "command": command.copy(),
                "status": "pending",
                "deadline": (
                    monotonic()
                    + COMMAND_TIMEOUT_SECONDS
                ),
                "ack": None,
            }

    def _expire(self, record):
        if (
            record["status"] == "pending"
            and monotonic() >= record["deadline"]
        ):
            record["status"] = "timeout"

    def mark_failed(self, command_id):
        with self._lock:
            record = self._commands.get(command_id)

            if record:
                self._expire(record)

                if record["status"] == "pending":
                    record["status"] = "failed"

    def get(self, command_id):
        with self._lock:
            record = self._commands.get(command_id)

            if record is None:
                return None

            self._expire(record)

            return {
                "command": record["command"].copy(),
                "status": record["status"],
                "ack": (
                    record["ack"].copy()
                    if record["ack"] is not None
                    else None
                ),
            }

    def acknowledge(self, data):
        if not isinstance(data, dict):
            return False

        if (
            type(data.get("schema_version")) is not int
            or data["schema_version"] != 1
        ):
            return False

        command_id = data.get("command_id")

        if not isinstance(command_id, str):
            return False

        with self._lock:
            record = self._commands.get(command_id)

            if record is None:
                return False

            self._expire(record)

            if record["status"] != "pending":
                return False

            command = record["command"]

            if data.get("device_id") != command["device_id"]:
                return False

            if data.get("actuator") != command["actuator"]:
                return False

            applied = data.get("applied")
            state = data.get("state")

            if type(applied) is not bool:
                return False

            if state not in ("on", "off", "auto"):
                return False

            if (
                command["actuator"] == "light"
                and state == "auto"
            ):
                return False

            if applied and state != command["action"]:
                return False

            record["ack"] = data.copy()

            record["status"] = (
                "confirmed" if applied else "rejected"
            )

            return True
