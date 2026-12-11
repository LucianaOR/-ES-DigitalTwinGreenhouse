import json
import random
import time
import uuid

from backend.app import create_app
from backend.app.telemetry import parse_telemetry


app = create_app({"MQTT_AUTOSTART": False})
store = app.extensions["telemetry_store"]

boot_id = str(uuid.uuid4())
start_time = time.monotonic()
sample_seq = 0


def generate_telemetry():
    temperature = round(random.uniform(23, 29), 1)

    return {
        "schema_version": 1,
        "device_id": "esp32-simulator",
        "temperature_c": temperature,
        "air_humidity_pct": round(
            random.uniform(55, 70), 1
        ),
        "soil_left_pct": round(
            random.uniform(40, 55), 1
        ),
        "soil_right_pct": round(
            random.uniform(45, 60), 1
        ),
        "light_lux": round(
            random.uniform(400, 1500), 1
        ),
        "fan_commanded_on": temperature >= 27,
        "light_commanded_on": True,
        "uptime_ms": int(
            (time.monotonic() - start_time) * 1000
        ),
        "data_source": "test",
        "boot_id": boot_id,
        "sample_seq": sample_seq
    }


print("GreenTwin - Gerador de dados de teste")
print("Pressiona Ctrl+C para terminar.\n")

try:
    while True:
        sample_seq += 1

        data = generate_telemetry()
        telemetry = parse_telemetry(json.dumps(data))

        store.save(telemetry)

        print(
            f"Amostra {sample_seq} | "
            f"Temperatura: {data['temperature_c']} °C | "
            f"Humidade: {data['air_humidity_pct']} % | "
            f"Luz: {data['light_lux']} lux"
        )

        time.sleep(3)

except KeyboardInterrupt:
    print("\nSimulador terminado.")
