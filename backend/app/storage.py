"""Persistência SQLite e consultas de telemetria validada."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import UTC, datetime
from collections.abc import Iterator
import json
from pathlib import Path
import sqlite3

from .telemetry import Telemetry, TelemetryRecord, parse_telemetry


def timestamp(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


class SampleIdentityConflict(ValueError):
    """A mesma identidade foi usada para conteúdos diferentes."""


class SQLiteTelemetryStore:
    def __init__(self, path: str) -> None:
        self.path = path
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS telemetry (
                id INTEGER PRIMARY KEY, received_at TEXT NOT NULL,
                device_id TEXT NOT NULL, data_source TEXT NOT NULL, payload TEXT NOT NULL
            )""")
            db.execute("CREATE INDEX IF NOT EXISTS telemetry_time ON telemetry(received_at, id)")
            db.execute("""CREATE TABLE IF NOT EXISTS sample_identity (
                device_id TEXT NOT NULL, data_source TEXT NOT NULL, boot_id TEXT NOT NULL,
                sample_seq TEXT NOT NULL, telemetry_id INTEGER NOT NULL REFERENCES telemetry(id),
                PRIMARY KEY (device_id, data_source, boot_id, sample_seq)
            )""")

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, timeout=10)
        try:
            with db:
                yield db
        finally:
            db.close()

    def save(self, telemetry: Telemetry) -> TelemetryRecord:
        now = datetime.now(UTC)
        payload = json.dumps(telemetry.as_dict(), sort_keys=True, separators=(",", ":"), allow_nan=False)
        # Transação serializa a verificação e a inserção entre processos/threads.
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if telemetry.boot_id is not None:
                duplicate = db.execute(
                    "SELECT t.received_at, t.payload FROM sample_identity i JOIN telemetry t ON t.id=i.telemetry_id WHERE i.device_id=? AND i.data_source=? AND i.boot_id=? AND i.sample_seq=?",
                    (telemetry.device_id, telemetry.data_source, telemetry.boot_id, str(telemetry.sample_seq)),
                ).fetchone()
                if duplicate:
                    if duplicate[1] != payload:
                        raise SampleIdentityConflict("Identificador de amostra repetido com conteúdo diferente")
                    return self._record(duplicate)
            cursor = db.execute("INSERT INTO telemetry(received_at, device_id, data_source, payload) VALUES (?, ?, ?, ?)",
                       (timestamp(now), telemetry.device_id, telemetry.data_source, payload))
            if telemetry.boot_id is not None:
                db.execute("INSERT INTO sample_identity VALUES (?, ?, ?, ?, ?)",
                           (telemetry.device_id, telemetry.data_source, telemetry.boot_id, str(telemetry.sample_seq), cursor.lastrowid))
        return TelemetryRecord(telemetry, now)

    @staticmethod
    def _record(row: tuple[str, str]) -> TelemetryRecord:
        return TelemetryRecord(parse_telemetry(row[1]), datetime.fromisoformat(row[0].replace("Z", "+00:00")))

    def latest(self) -> TelemetryRecord | None:
        with self._connect() as db:
            row = db.execute("SELECT received_at, payload FROM telemetry ORDER BY id DESC LIMIT 1").fetchone()
        return self._record(row) if row else None

    def history(self, start: datetime, end: datetime, limit: int, source: str | None) -> list[TelemetryRecord]:
        sql = "SELECT received_at, payload FROM telemetry WHERE received_at>=? AND received_at<=?"
        params: list[object] = [timestamp(start), timestamp(end)]
        if source:
            sql += " AND data_source=?"
            params.append(source)
        sql += " ORDER BY received_at DESC, id DESC LIMIT ?"
        params.append(limit)
        with self._connect() as db:
            rows = db.execute(sql, params).fetchall()
        return [self._record(row) for row in reversed(rows)]

    def iter_real_history(self, start: datetime | None, end: datetime | None) -> Iterator[TelemetryRecord]:
        sql = "SELECT received_at, payload FROM telemetry WHERE data_source='real'"
        params: list[str] = []
        if start is not None:
            sql += " AND received_at>=?"
            params.append(timestamp(start))
        if end is not None:
            sql += " AND received_at<=?"
            params.append(timestamp(end))
        sql += " ORDER BY received_at ASC, id ASC"
        with self._connect() as db:
            cursor = db.execute(sql, params)
            for row in cursor:
                yield self._record(row)
