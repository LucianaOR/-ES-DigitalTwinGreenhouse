from __future__ import annotations

import csv
from datetime import UTC, datetime, timedelta
import io
import hmac
import ipaddress
import secrets
import threading
import time
from urllib.parse import urlsplit
import os
from typing import Any

from flask import Flask, Response, jsonify, request, stream_with_context

from .environment import LIMITS, environmental_warnings
from .mqtt_consumer import MqttConfig, MqttConsumer
from .telemetry import TelemetryRecord
from .storage import SQLiteTelemetryStore, timestamp


def create_app(test_config: dict[str, Any] | None = None) -> Flask:
    """Cria a aplicação web GreenTwin."""
    app = Flask(__name__)
    app.config.from_mapping(
        TELEMETRY_DB_PATH=os.getenv("TELEMETRY_DB_PATH", os.path.join(app.instance_path, "telemetry.sqlite3")),
        MQTT_AUTOSTART=os.getenv("MQTT_AUTOSTART", "true").lower() == "true",
        TELEMETRY_STALE_AFTER_SECONDS=int(os.getenv("TELEMETRY_STALE_AFTER_SECONDS", "60")),
    )
    if test_config:
        app.config.update(test_config)

    store = SQLiteTelemetryStore(app.config["TELEMETRY_DB_PATH"])
    app.extensions["telemetry_store"] = store

    from .remote_control import CommandService
    service = CommandService(store, None)
    app.extensions["command_service"] = service

    # Sessões e credenciais são efémeras, locais a um único processo Flask.
    bootstrap = os.getenv("GREENTWIN_BOOTSTRAP_TOKEN", "")
    bootstrap_deadline = time.monotonic() + 120
    sessions: dict[str, tuple[str, float]] = {}
    session_lock = threading.Lock()

    def local_origin():
        origin = request.headers.get("Origin") or request.headers.get("X-GreenTwin-Origin", "")
        allowed = os.getenv("GREENTWIN_CONTROL_ORIGIN", "http://localhost:5173")
        parsed = urlsplit(allowed)
        try:
            local = ipaddress.ip_address(request.remote_addr or "").is_loopback
        except ValueError:
            local = False
        # Host impede DNS rebinding; configurações remotas da origem são recusadas.
        valid_origin = parsed.scheme == "http" and parsed.hostname in ("localhost", "127.0.0.1") and parsed.username is None and parsed.password is None and not parsed.path and not parsed.query and not parsed.fragment
        return local and request.host in ("127.0.0.1:5001", "localhost:5001", "localhost") and valid_origin and origin == allowed

    def control_auth():
        if not local_origin():
            return False
        session_id = request.cookies.get("greentwin_session", "")
        csrf = request.headers.get("X-GreenTwin-CSRF", "")
        with session_lock:
            entry = sessions.get(session_id)
            if entry and time.monotonic() < entry[1] and hmac.compare_digest(entry[0], csrf):
                return True
        # Compatibilidade com o cliente local anterior, apenas se configurado.
        secret = os.getenv("GREENTWIN_CONTROL_TOKEN", "")
        provided = request.headers.get("X-GreenTwin-Token", "")
        return len(secret) >= 32 and hmac.compare_digest(secret.encode("utf-8"), provided.encode("utf-8"))

    @app.post("/api/v1/control/session")
    def create_control_session():
        nonlocal bootstrap
        body = request.get_json(silent=True)
        if not local_origin() or not isinstance(body, dict) or set(body) != {"bootstrap"} or not isinstance(body["bootstrap"], str):
            return jsonify(error="Não autorizado"), 403
        with session_lock:
            if time.monotonic() >= bootstrap_deadline or len(bootstrap) < 32 or not hmac.compare_digest(bootstrap.encode(), body["bootstrap"].encode()):
                return jsonify(error="Não autorizado"), 403
            bootstrap = ""  # uso único, inclusive entre pedidos concorrentes
            sessions.clear()
            session_id = secrets.token_urlsafe(32)
            csrf = secrets.token_urlsafe(32)
            sessions[session_id] = (csrf, time.monotonic() + 12 * 60 * 60)
        response = jsonify(csrf=csrf)
        response.set_cookie("greentwin_session", session_id, httponly=True, samesite="Strict", path="/api/v1/control", max_age=12 * 60 * 60)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/api/v1/control/session")
    def get_control_session():
        if not local_origin():
            return jsonify(error="Não autorizado"), 403
        with session_lock:
            entry = sessions.get(request.cookies.get("greentwin_session", ""))
            if not entry or time.monotonic() >= entry[1]:
                return jsonify(error="Sessão indisponível"), 403
            response = jsonify(csrf=entry[0])
            response.headers["Cache-Control"] = "no-store"
            return response

    @app.get("/api/v1/control/status")
    def control_status():
        if not control_auth():
            return jsonify(error="Não autorizado"), 403
        return jsonify(ready=service.ready())

    @app.post("/api/v1/control/commands")
    def create_command():
        if not control_auth():
            return jsonify(error="Não autorizado"), 403
        try:
            return jsonify(service.submit(request.get_json(silent=True))), 202
        except ValueError as error:
            return jsonify(error=str(error)), 409
        except ConnectionError as error:
            return jsonify(error=str(error)), 503

    @app.get("/api/v1/control/commands/<command_id>")
    def get_command(command_id):
        if not control_auth():
            return jsonify(error="Não autorizado"), 403
        result = service.get(command_id)
        return (jsonify(result), 200) if result else (jsonify(error="Não encontrado"), 404)

    @app.get("/api/v1/health")
    def health() -> tuple[object, int]:
        return jsonify(service="greentwin-backend", status="ok"), 200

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

    @app.get("/api/v1/telemetry/history-view")
    def telemetry_history_view() -> tuple[object, int]:
        from .history_view import history_view
        try:
            if set(request.args) - {"start", "end"} or any(len(request.args.getlist(k)) != 1 for k in request.args):
                raise ValueError("Parâmetros desconhecidos ou repetidos.")
            def bound(name: str, default: datetime) -> datetime:
                raw = request.args.get(name)
                if raw is None:
                    return default
                value = datetime.fromisoformat(raw.replace("Z", "+00:00"))
                if value.tzinfo is None or value.utcoffset() is None:
                    raise ValueError("As datas devem incluir fuso horário.")
                return value.astimezone(UTC)
            end = bound("end", datetime.now(UTC))
            start = bound("start", end - timedelta(hours=24))
            if start > end:
                raise ValueError("start tem de ser anterior ou igual a end.")
        except (ValueError, OverflowError) as error:
            return jsonify(status="error", error=str(error)), 400
        return jsonify(status="ok", **history_view(store.iter_real_history(start, end))), 200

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
        fields = ["received_at", "acquired_at", "acquisition_uptime_ms", "schema_version", "device_id", "boot_id", "sample_seq", "uptime_ms", "data_source", "temperature_c", "air_humidity_pct", "soil_left_pct", "soil_right_pct", "light_lux", "fan_commanded_on", "light_commanded_on", "fan_mode", "remote_control_ready"]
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
        service.consumer = consumer
        consumer.ack_handler = service.acknowledge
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
