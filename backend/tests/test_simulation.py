
import pytest

from backend.app import create_app
from backend.app.simulation import simulate_environment


def configuration(**changes):
    data = {
        "initial_temperature": 24,
        "outside_temperature": 20,
        "duration_minutes": 30,
        "fan_on": False,
        "light_on": True,
        "heater_on": False
    }

    data.update(changes)

    return data


def test_simulation_duration():
    result = simulate_environment(configuration())

    assert len(result["results"]) == 31
    assert result["results"][0]["minute"] == 0
    assert result["results"][-1]["minute"] == 30


def test_initial_temperature():
    result = simulate_environment(configuration())

    assert result["results"][0]["temperature_c"] == 24


def test_heater_increases_temperature():
    without_heater = simulate_environment(
        configuration(heater_on=False)
    )

    with_heater = simulate_environment(
        configuration(heater_on=True)
    )

    assert (
        with_heater["final_temperature"]
        > without_heater["final_temperature"]
    )


def test_fan_with_colder_exterior():
    without_fan = simulate_environment(
        configuration(fan_on=False)
    )

    with_fan = simulate_environment(
        configuration(fan_on=True)
    )

    assert (
        with_fan["final_temperature"]
        < without_fan["final_temperature"]
    )


def test_lighting_contribution():
    without_light = simulate_environment(
        configuration(light_on=False)
    )

    with_light = simulate_environment(
        configuration(light_on=True)
    )

    assert (
        with_light["final_temperature"]
        > without_light["final_temperature"]
    )


@pytest.mark.parametrize("changes", [
    {"duration_minutes": -10},
    {"duration_minutes": 200},
    {"initial_temperature": "invalid"},
    {"outside_temperature": 100},
    {"fan_on": "true"},
    {"heater_on": 1}
])
def test_invalid_configuration(changes):
    with pytest.raises(ValueError):
        simulate_environment(configuration(**changes))


def test_simulation_endpoint():
    app = create_app({"MQTT_AUTOSTART": False})
    client = app.test_client()

    response = client.post(
        "/api/v1/simulation",
        json=configuration()
    )

    assert response.status_code == 200
    assert response.json["data_source"] == "simulation"
    assert response.json["calibrated"] is False


def test_invalid_simulation_endpoint():
    app = create_app({"MQTT_AUTOSTART": False})
    client = app.test_client()

    response = client.post(
        "/api/v1/simulation",
        json={}
    )

    assert response.status_code == 400


def test_simulation_does_not_store_telemetry():
    app = create_app({"MQTT_AUTOSTART": False})
    client = app.test_client()

    before = client.get(
        "/api/v1/telemetry/latest"
    ).json

    response = client.post(
        "/api/v1/simulation",
        json=configuration()
    )

    after = client.get(
        "/api/v1/telemetry/latest"
    ).json

    assert response.status_code == 200
    assert before == after
