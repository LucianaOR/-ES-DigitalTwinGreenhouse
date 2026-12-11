import math


def simulate_environment(data):
    """
    Simulação térmica simplificada da miniestufa.

    Os coeficientes são provisórios e deverão ser
    calibrados através de medições experimentais.

    Esta função não comunica com equipamentos físicos.
    """

    if not isinstance(data, dict):
        raise ValueError("Configuração inválida.")

    def number(name, minimum, maximum):
        value = data.get(name)

        if isinstance(value, bool) or not isinstance(
            value, (int, float)
        ):
            raise ValueError(f"{name}: valor numérico obrigatório.")

        if not minimum <= value <= maximum:
            raise ValueError(f"{name}: valor fora dos limites.")

        return float(value)

    def boolean(name):
        value = data.get(name)

        if not isinstance(value, bool):
            raise ValueError(f"{name}: valor booleano obrigatório.")

        return value

    initial_temperature = number(
        "initial_temperature", 5, 50
    )

    outside_temperature = number(
        "outside_temperature", 5, 40
    )

    duration = data.get("duration_minutes")

    if type(duration) is not int or not 1 <= duration <= 120:
        raise ValueError(
            "A duração deve ser um inteiro entre 1 e 120 minutos."
        )

    fan_on = boolean("fan_on")
    light_on = boolean("light_on")
    heater_on = boolean("heater_on")

    temperature = initial_temperature

    # Trocas térmicas com o exterior
    heat_loss = 0.025

    # A ventilação aumenta as trocas térmicas
    if fan_on:
        heat_loss += 0.040

    # Contribuições térmicas virtuais
    light_heat = 0.12 if light_on else 0.0
    heater_heat = 0.45 if heater_on else 0.0

    equilibrium = (
        outside_temperature
        + (light_heat + heater_heat) / heat_loss
    )

    results = []

    for minute in range(duration + 1):
        temperature = (
            equilibrium
            + (initial_temperature - equilibrium)
            * math.exp(-heat_loss * minute)
        )

        results.append({
            "minute": minute,
            "temperature_c": round(temperature, 2)
        })

    return {
        "status": "ok",
        "data_source": "simulation",
        "calibrated": False,
        "duration_minutes": duration,
        "initial_temperature": initial_temperature,
        "final_temperature": results[-1]["temperature_c"],
        "minimum_temperature": min(
            item["temperature_c"] for item in results
        ),
        "maximum_temperature": max(
            item["temperature_c"] for item in results
        ),
        "fan_on": fan_on,
        "light_on": light_on,
        "heater_on": heater_on,
        "results": results
    }
