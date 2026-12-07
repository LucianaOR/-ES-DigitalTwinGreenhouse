import pytest


@pytest.fixture(autouse=True)
def isolated_database(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    monkeypatch.setenv("TELEMETRY_DB_PATH", str(tmp_path / "telemetry.sqlite3"))
