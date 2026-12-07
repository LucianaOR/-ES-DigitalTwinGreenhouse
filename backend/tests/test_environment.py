from datetime import UTC, datetime, timedelta
from dataclasses import replace
import json
import math
import pytest

from backend.app import _telemetry_response
from backend.app.environment import environmental_warnings, WarningLimits
from backend.app.telemetry import TelemetryRecord, parse_telemetry


@pytest.mark.parametrize('temperature,humidity,expected', [
    (29.9, 50, []), (30, 70, ['temperature_high']),
    (35, 49.9, ['temperature_critical', 'humidity_low']),
    (34.9, 70.1, ['temperature_high', 'humidity_high']),
])
def test_boundaries(temperature, humidity, expected):
    assert environmental_warnings(temperature, humidity, True) == expected


def test_invalid_stale_and_configurable():
    assert environmental_warnings(35, 40, False) == []
    assert environmental_warnings(math.nan, 40, True) == []
    assert environmental_warnings(35, 101, True) == []
    assert environmental_warnings(29, 60, True, WarningLimits(temperature_high_c=29)) == ['temperature_high']


def test_latest_response_does_not_warn_for_old_or_test_samples():
    payload = dict(schema_version=1, device_id='esp', temperature_c=35, air_humidity_pct=40,
                   soil_left_pct=50, soil_right_pct=50, fan_commanded_on=False,
                   uptime_ms=1, data_source='real')
    telemetry = parse_telemetry(json.dumps(payload))
    now = datetime.now(UTC)
    assert _telemetry_response(TelemetryRecord(telemetry, now), 60)['environmental_warnings'] == ['temperature_critical', 'humidity_low']
    assert _telemetry_response(TelemetryRecord(telemetry, now - timedelta(seconds=61)), 60)['environmental_warnings'] == []
    assert _telemetry_response(TelemetryRecord(replace(telemetry, data_source='test'), now), 60)['environmental_warnings'] == []
