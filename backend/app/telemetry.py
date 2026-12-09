"""Validação e armazenamento em memória da telemetria MQTT."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import UTC, datetime
import json
from threading import Lock
from typing import Any

SCHEMA_VERSION = 1
DATA_SOURCES = {"real", "test"}


class TelemetryValidationError(ValueError):
    """Indica que uma mensagem não cumpre o contrato de telemetria."""


@dataclass(frozen=True)
class Telemetry:
    schema_version: int
    device_id: str
    temperature_c: float
    air_humidity_pct: float
    soil_left_pct: float
    soil_right_pct: float
    fan_commanded_on: bool
    uptime_ms: int
    data_source: str
    light_lux: float | None = None
    light_commanded_on: bool | None = None
    fan_mode: str | None = None
    remote_control_ready: bool | None = None
    boot_id: str | None = None
    sample_seq: int | None = None
    acquisition_uptime_ms: int | None = None
    acquired_at: str | None = None

    def as_dict(self) -> dict[str, object]:
        return {key: value for key, value in asdict(self).items() if value is not None}


@dataclass(frozen=True)
class TelemetryRecord:
    telemetry: Telemetry
    received_at: datetime


def parse_telemetry(payload: bytes | str) -> Telemetry:
    """Converte e valida uma mensagem JSON de telemetria versão 1."""
    try:
        decoded = payload.decode("utf-8") if isinstance(payload, bytes) else payload
        data: Any = json.loads(decoded)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise TelemetryValidationError("A mensagem não é JSON UTF-8 válido.") from error

    if not isinstance(data, dict):
        raise TelemetryValidationError("A mensagem deve ser um objecto JSON.")

    required = {
        "schema_version",
        "device_id",
        "temperature_c",
        "air_humidity_pct",
        "soil_left_pct",
        "soil_right_pct",
        "fan_commanded_on",
        "uptime_ms",
        "data_source",
    }
    missing = required - data.keys()
    if missing:
        raise TelemetryValidationError(f"Campos obrigatórios em falta: {', '.join(sorted(missing))}.")

    if (
        isinstance(data["schema_version"], bool)
        or not isinstance(data["schema_version"], int)
        or data["schema_version"] != SCHEMA_VERSION
    ):
        raise TelemetryValidationError(f"schema_version tem de ser {SCHEMA_VERSION}.")

    device_id = data["device_id"]
    if not isinstance(device_id, str) or not device_id.strip() or len(device_id) > 64:
        raise TelemetryValidationError("device_id tem de ser um texto não vazio até 64 caracteres.")

    def percentage(name: str) -> float:
        value = number(name)
        if not 0 <= value <= 100:
            raise TelemetryValidationError(f"{name} tem de estar entre 0 e 100.")
        return value

    def number(name: str) -> float:
        value = data[name]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise TelemetryValidationError(f"{name} tem de ser numérico.")
        try:
            numeric_value = float(value)
        except OverflowError:
            raise TelemetryValidationError(f"{name} tem de ser finito.") from None
        if numeric_value != numeric_value or numeric_value in (float("inf"), float("-inf")):
            raise TelemetryValidationError(f"{name} tem de ser finito.")
        return numeric_value

    temperature_c = number("temperature_c")
    if not -40 <= temperature_c <= 85:
        raise TelemetryValidationError("temperature_c tem de estar entre -40 e 85.")

    fan_commanded_on = data["fan_commanded_on"]
    if not isinstance(fan_commanded_on, bool):
        raise TelemetryValidationError("fan_commanded_on tem de ser booleano.")

    uptime_ms = data["uptime_ms"]
    if isinstance(uptime_ms, bool) or not isinstance(uptime_ms, int) or not 0 <= uptime_ms <= (2**64 - 1):
        raise TelemetryValidationError("uptime_ms tem de ser um inteiro entre 0 e 2^64 - 1.")

    data_source = data["data_source"]
    if not isinstance(data_source, str) or data_source not in DATA_SOURCES:
        raise TelemetryValidationError("data_source tem de ser 'real' ou 'test'.")

    light_lux = number("light_lux") if "light_lux" in data else None
    if light_lux is not None and light_lux < 0:
        raise TelemetryValidationError("light_lux tem de ser não negativo.")
    light_commanded_on = data.get("light_commanded_on")
    if "light_commanded_on" in data and not isinstance(light_commanded_on, bool):
        raise TelemetryValidationError("light_commanded_on tem de ser booleano.")

    fan_mode = data.get("fan_mode")
    if "fan_mode" in data and fan_mode not in ("auto", "manual"):
        raise TelemetryValidationError("fan_mode tem de ser auto ou manual.")

    remote_control_ready = data.get("remote_control_ready")
    if "remote_control_ready" in data and not isinstance(remote_control_ready, bool):
        raise TelemetryValidationError("remote_control_ready tem de ser booleano.")

    boot_id = data.get("boot_id")
    sample_seq = data.get("sample_seq")
    if ("boot_id" in data) != ("sample_seq" in data):
        raise TelemetryValidationError("boot_id e sample_seq devem ser enviados em conjunto.")
    if "boot_id" in data:
        if not isinstance(boot_id, str) or not boot_id.strip() or len(boot_id) > 64:
            raise TelemetryValidationError("boot_id tem de ser texto não vazio até 64 caracteres.")
        if isinstance(sample_seq, bool) or not isinstance(sample_seq, int) or not 0 <= sample_seq <= 2**64 - 1:
            raise TelemetryValidationError("sample_seq tem de ser um inteiro entre 0 e 2^64 - 1.")
    acquisition_uptime_ms = data.get("acquisition_uptime_ms")
    if "acquisition_uptime_ms" in data and (isinstance(acquisition_uptime_ms, bool) or not isinstance(acquisition_uptime_ms, int) or not 0 <= acquisition_uptime_ms <= 2**64 - 1):
        raise TelemetryValidationError("acquisition_uptime_ms tem de ser um inteiro entre 0 e 2^64 - 1.")
    acquired_at = data.get("acquired_at")
    if "acquired_at" in data:
        if not isinstance(acquired_at, str):
            raise TelemetryValidationError("acquired_at tem de ser ISO 8601 com fuso horário.")
        try:
            acquired_time = datetime.fromisoformat(acquired_at.replace("Z", "+00:00"))
            if acquired_time.tzinfo is None or acquired_time.utcoffset() is None:
                raise ValueError
            acquired_at = acquired_time.astimezone(UTC).isoformat().replace("+00:00", "Z")
        except (ValueError, OverflowError):
            raise TelemetryValidationError("acquired_at tem de ser ISO 8601 com fuso horário.") from None

    return Telemetry(
        schema_version=SCHEMA_VERSION,
        device_id=device_id.strip(),
        temperature_c=temperature_c,
        air_humidity_pct=percentage("air_humidity_pct"),
        soil_left_pct=percentage("soil_left_pct"),
        soil_right_pct=percentage("soil_right_pct"),
        fan_commanded_on=fan_commanded_on,
        uptime_ms=uptime_ms,
        data_source=data_source,
        light_lux=light_lux,
        light_commanded_on=light_commanded_on,
        fan_mode=fan_mode,
        remote_control_ready=remote_control_ready,
        boot_id=boot_id.strip() if boot_id is not None else None,
        sample_seq=sample_seq,
        acquisition_uptime_ms=acquisition_uptime_ms,
        acquired_at=acquired_at,
    )


class TelemetryStore:
    """Mantém atomically apenas a última mensagem validada."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._record: TelemetryRecord | None = None

    def save(self, telemetry: Telemetry) -> TelemetryRecord:
        record = TelemetryRecord(telemetry=telemetry, received_at=datetime.now(UTC))
        with self._lock:
            self._record = record
        return record

    def latest(self) -> TelemetryRecord | None:
        with self._lock:
            return self._record
