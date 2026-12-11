from __future__ import annotations

import csv
from datetime import UTC, datetime, timedelta
import io
import os
from typing import Any

from flask import Flask, Response, jsonify, request, stream_with_context
from .simulation import simulate_environment
from .commands import create_command, CommandRegistry

from .environment import LIMITS, environmental_warnings
from .mqtt_consumer import MqttConfig, MqttConsumer
from .telemetry import TelemetryRecord
from .storage import SQLiteTelemetryStore, timestamp


def create_app(test_config: dict[str, Any] | None = None) -> Flask:
    """Cria a aplicação web GreenTwin."""
    app = Flask(__name__)
    app.config.from_mapping(
        COMMAND_TEST_ENABLED=os.getenv("COMMAND_TEST_ENABLED", "false").lower() == "true",
        TELEMETRY_DB_PATH=os.getenv("TELEMETRY_DB_PATH", os.path.join(app.instance_path, "telemetry.sqlite3")),
        MQTT_AUTOSTART=os.getenv("MQTT_AUTOSTART", "true").lower() == "true",
        TELEMETRY_STALE_AFTER_SECONDS=int(os.getenv("TELEMETRY_STALE_AFTER_SECONDS", "60")),
    )
    if test_config:
        app.config.update(test_config)

    store = SQLiteTelemetryStore(app.config["TELEMETRY_DB_PATH"])
    app.extensions["telemetry_store"] = store
    command_registry = CommandRegistry()
    app.extensions["command_registry"] = command_registry

    @app.get("/api/v1/health")
    def health() -> tuple[object, int]:
        return jsonify(service="greentwin-backend", status="ok"), 200

    @app.post("/api/v1/simulation")
    def run_simulation():
        data = request.get_json(silent=True)

        try:
            result = simulate_environment(data)
            return jsonify(result), 200

        except ValueError as error:
            return jsonify(
                status="error",
                error=str(error)
            ), 400


    @app.post("/api/v1/commands/test")
    def send_test_command():

        if not app.config["COMMAND_TEST_ENABLED"]:
            return jsonify(
                status="error",
                error="Comandos de teste desativados."
            ), 403

        try:
            command = create_command(
                request.get_json(silent=True)
            )

        except ValueError as error:
            return jsonify(
                status="error",
                error=str(error)
            ), 400

        consumer = app.extensions.get(
            "mqtt_consumer"
        )

        if consumer is None:
            return jsonify(
                status="error",
                error="MQTT indisponível."
            ), 503

        
        command_registry.register(command)

        if not consumer.publish_test_command(command):

            command_registry.mark_failed(
                command["command_id"]
            )

            return jsonify(
                status="failed",
                error="Publicação não confirmada.",
                command=command
            ), 503

        return jsonify(
            status="published",
            command=command
        ), 202



    @app.get("/api/v1/commands/test/<command_id>")
    def get_test_command(command_id):

        if not app.config["COMMAND_TEST_ENABLED"]:
            return jsonify(
                status="error",
                error="Comandos de teste desativados."
            ), 403

        record = command_registry.get(command_id)

        if record is None:
            return jsonify(
                status="error",
                error="Comando não encontrado."
            ), 404

        return jsonify(record), 200



    @app.get("/api/v1/telemetry/latest")
    def latest_telemetry() -> tuple[object, int]:
        record = store.latest()
        if record is None:
            return jsonify(status="no_data", telemetry=None), 200
        return jsonify(_telemetry_response(record, app.config["TELEMETRY_STALE_AFTER_SECONDS"])), 200

    @app.get("/api/v1/telemetry/history")
    def telemetry_history() -> tuple[object, int]:
        try:
            allowed = {"start", "end", "limit", "data_source"}
            if set(request.args) - allowed or any(len(request.args.getlist(key)) != 1 for key in request.args):
                raise ValueError("Parâmetros desconhecidos ou repetidos.")
            now = datetime.now(UTC)
            def parse_time(name: str, default: datetime) -> datetime:
                value = request.args.get(name)
                if value is None:
                    return default
                try:
                    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
                    if parsed.tzinfo is None or parsed.utcoffset() is None:
                        raise ValueError
                    return parsed.astimezone(UTC)
                except (ValueError, OverflowError):
                    raise ValueError(f"{name} deve ser uma data ISO 8601 com fuso horário.") from None
            end = parse_time("end", now)
            start = parse_time("start", end - timedelta(hours=24))
            if start > end:
                raise ValueError("start tem de ser anterior ou igual a end.")
            raw_limit = request.args.get("limit", "500")
            if not raw_limit.isascii() or not raw_limit.isdigit() or len(raw_limit) > 4:
                raise ValueError("limit tem de ser um inteiro entre 1 e 5000.")
            limit = int(raw_limit)
            if not 1 <= limit <= 5000:
                raise ValueError("limit tem de ser um inteiro entre 1 e 5000.")
            source = request.args.get("data_source")
            if source is not None and source not in {"real", "test"}:
                raise ValueError("data_source tem de ser real ou test.")
        except (ValueError, OverflowError) as error:
            return jsonify(status="error", error=str(error)), 400
        records = store.history(start, end, limit, source)
        return jsonify(status="ok", records=[{"received_at": timestamp(r.received_at), "telemetry": r.telemetry.as_dict()} for r in records], limit=limit), 200

    @app.get("/api/v1/telemetry/export.csv")
    def export_telemetry_csv() -> Response | tuple[object, int]:
        try:
            if set(request.args) - {"start", "end"} or any(len(request.args.getlist(key)) != 1 for key in request.args):
                raise ValueError("Parâmetros desconhecidos ou repetidos.")
            def parse_bound(name: str) -> datetime | None:
                value = request.args.get(name)
                if value is None:
                    return None
                try:
                    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
                    if result.tzinfo is None or result.utcoffset() is None:
                        raise ValueError
                    return result.astimezone(UTC)
                except (ValueError, OverflowError):
                    raise ValueError(f"{name} deve ser uma data ISO 8601 com fuso horário.") from None
            start, end = parse_bound("start"), parse_bound("end")
            if start is not None and end is not None and start > end:
                raise ValueError("start tem de ser anterior ou igual a end.")
        except ValueError as error:
            return jsonify(status="error", error=str(error)), 400
        fields = ["received_at", "acquired_at", "acquisition_uptime_ms", "schema_version", "device_id", "boot_id", "sample_seq", "uptime_ms", "data_source", "temperature_c", "air_humidity_pct", "soil_left_pct", "soil_right_pct", "light_lux", "fan_commanded_on", "light_commanded_on"]
        def generate():
            output = io.StringIO(newline="")
            writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
            writer.writeheader()
            yield output.getvalue()
            output.seek(0); output.truncate(0)
            for record in store.iter_real_history(start, end):
                writer.writerow({"received_at": timestamp(record.received_at), **record.telemetry.as_dict()})
                yield output.getvalue()
                output.seek(0); output.truncate(0)
        return Response(stream_with_context(generate()), mimetype="text/csv", headers={"Content-Disposition": "attachment; filename=greentwin-real.csv"})

    if app.config["MQTT_AUTOSTART"]:
        consumer = MqttConsumer(store, MqttConfig.from_environment())

        if app.config["COMMAND_TEST_ENABLED"]:
            consumer.command_registry = command_registry

        consumer.start()
        app.extensions["mqtt_consumer"] = consumer

    return app



def _telemetry_response(record: TelemetryRecord, stale_after_seconds: int) -> dict[str, object]:
    age_seconds = max(0, (datetime.now(UTC) - record.received_at).total_seconds())
    freshness = "stale" if age_seconds > stale_after_seconds else "fresh"
    return {
        "status": "ok",
        "freshness": freshness,
        "age_seconds": round(age_seconds, 1),
        "stale_after_seconds": stale_after_seconds,
        "received_at": record.received_at.isoformat().replace("+00:00", "Z"),
        "telemetry": record.telemetry.as_dict(),
        "environmental_warnings": environmental_warnings(record.telemetry.temperature_c, record.telemetry.air_humidity_pct, freshness == "fresh" and record.telemetry.data_source == "real"),
        "warning_limits": {"temperature_high_c": LIMITS.temperature_high_c, "temperature_critical_c": LIMITS.temperature_critical_c, "humidity_low_pct": LIMITS.humidity_low_pct, "humidity_high_pct": LIMITS.humidity_high_pct},
    }
