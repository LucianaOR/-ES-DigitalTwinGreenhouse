import json
from datetime import UTC, datetime

import paho.mqtt.client as mqtt


COMMAND_TOPIC = "greentwin/v1/test/commands"
ACK_TOPIC = "greentwin/v1/test/ack"
DEVICE_ID = "esp32-command-test"


states = {
    "fan": "auto",
    "light": "off",
}

processed_commands = {}


def on_connect(
    client, userdata, flags, reason_code, properties
):
    if reason_code.is_failure:
        print("Ligação MQTT recusada:", reason_code)
        return

    client.subscribe(COMMAND_TOPIC, qos=1)

    print("ESP32 fictício ligado ao MQTT.")
    print("A aguardar comandos...")


def on_message(client, userdata, message):

    if message.retain:
        return

    try:
        command = json.loads(message.payload)

        if not isinstance(command, dict):
            return

        if command.get("schema_version") != 1:
            return

        if command["device_id"] != DEVICE_ID:
            return

        if command["data_source"] != "test":
            return

        expires = datetime.fromisoformat(
            command["expires_at"]
        )

        if datetime.now(UTC) >= expires:
            print("Comando expirado.")
            return

        actuator = command["actuator"]
        action = command["action"]
        command_id = command["command_id"]

        if not isinstance(command_id, str):
            return

        if actuator not in states:
            return

        if action not in ("on", "off", "auto"):
            return

        if actuator == "light" and action == "auto":
            return

        if command_id in processed_commands:

            client.publish(
                ACK_TOPIC,
                json.dumps(
                    processed_commands[command_id]
                ),
                qos=1,
                retain=False,
            )

            return

        states[actuator] = action

        ack = {
            "schema_version": 1,
            "command_id": command_id,
            "device_id": DEVICE_ID,
            "actuator": actuator,
            "applied": True,
            "state": states[actuator],
        }

        processed_commands[command_id] = ack

        client.publish(
            ACK_TOPIC,
            json.dumps(ack),
            qos=1,
            retain=False,
        )

        print("\nComando recebido:", command)
        print("Confirmação enviada:", ack)
        print("Estados atuais:", states)

    except (ValueError, KeyError, TypeError) as error:
        print("Comando inválido:", error)


client = mqtt.Client(
    mqtt.CallbackAPIVersion.VERSION2,
    client_id="greentwin-command-simulator",
    protocol=mqtt.MQTTv5,
)

client.on_connect = on_connect
client.on_message = on_message

client.connect("127.0.0.1", 1883, 60)

try:
    client.loop_forever()

except KeyboardInterrupt:
    client.disconnect()
    print("\nSimulador terminado.")
