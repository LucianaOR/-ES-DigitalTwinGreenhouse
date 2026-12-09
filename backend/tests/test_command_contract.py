import pytest
from backend.app.command_contract import SimulatedDevice, validate_command


def command(**changes):
    return dict(schema_version=1, command_id='a'*32, device_id='esp', boot_id='boot', action='fan_off', expires_uptime_ms=12000, **changes)


def test_simulated_command_duplicate_and_session():
    device = SimulatedDevice('esp', 'boot')
    device.sample(24, 9000)
    assert device.process(command(), 10000)['result'] == 'accepted'
    assert device.process(command(), 10001)['result'] == 'rejected'
    assert SimulatedDevice('esp', 'new-boot').process(command(), 1)['result'] == 'rejected'
    assert device.fan_mode == 'manual' and not device.fan_on


@pytest.mark.parametrize('change', [dict(schema_version=True), dict(action='pump_on'), dict(expires_uptime_ms=9999), dict(expires_uptime_ms=30000), dict(command_id='bad'), dict(device_id='other')])
def test_invalid_commands(change):
    data = command()
    data.update(change)
    with pytest.raises(ValueError):
        validate_command(data, device_id='esp', boot_id='boot', uptime_ms=10000)


def test_manual_off_requires_fresh_safe_temperature_and_override():
    device = SimulatedDevice('esp', 'boot')
    assert device.process(command(), 10000)['result'] == 'rejected'
    device.sample(24, 10000)
    different = command(); different['command_id'] = 'b' * 32
    assert device.process(different, 10001)['result'] == 'accepted'
    device.sample(27, 10002)
    assert device.fan_on and device.fan_mode == 'auto'
    hot = command(); hot['command_id'] = 'c' * 32
    assert device.process(hot, 10003)['result'] == 'rejected'
    device.sample(None, 10004)
    missing = command(); missing['command_id'] = 'd' * 32
    assert device.process(missing, 10005)['result'] == 'rejected'


def test_stale_temperature_and_rejected_command_cannot_be_replayed():
    device = SimulatedDevice('esp', 'boot')
    device.sample(24, 0)
    assert device.process(command(), 10001)['result'] == 'rejected'
    device.sample(24, 10002)
    assert device.process(command(), 10003)['result'] == 'rejected'


def test_concurrent_duplicate_command():
    from concurrent.futures import ThreadPoolExecutor
    device = SimulatedDevice('esp', 'boot')
    device.sample(24, 9999)
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: device.process(command(), 10000)['result'], range(8)))
    assert results.count('accepted') == 1
    assert results.count('rejected') == 7
