"""Cliente MQTT de receção; não publica comandos nem controla actuadores."""

from __future__ import annotations

from dataclasses import dataclass, field
import logging
import os
import sqlite3

import paho.mqtt.client as mqtt

from .telemetry import TelemetryStore, TelemetryValidationError, parse_telemetry
from .storage import SampleIdentityConflict
from .command_contract import ACK_TOPIC

TELEMETRY_TOPIC = "greentwin/v1/telemetry"
LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class MqttConfig:
    host: str
    port: int
    topic: str
    client_id: str
    username: str | None = None
    password: str | None = field(default=None, repr=False)

    @classmethod
    def from_environment(cls) -> "MqttConfig":
        host = os.getenv("MQTT_HOST", "127.0.0.1")
        port_text = os.getenv("MQTT_PORT", "1883")
        try:
            port = int(port_text)
        except ValueError as error:
            raise ValueError("MQTT_PORT tem de ser um inteiro.") from error
        if not 1 <= port <= 65535:
            raise ValueError("MQTT_PORT tem de estar entre 1 e 65535.")

        topic = os.getenv("MQTT_TELEMETRY_TOPIC", TELEMETRY_TOPIC)
        if topic != TELEMETRY_TOPIC:
            raise ValueError(f"MQTT_TELEMETRY_TOPIC tem de ser {TELEMETRY_TOPIC} nesta fase.")

        username = os.getenv("MQTT_USERNAME") or None
        password = os.getenv("MQTT_PASSWORD")
        if password and not username:
            raise ValueError("MQTT_USERNAME tem de ser configurado quando MQTT_PASSWORD é definido.")

        return cls(
            host=host,
            port=port,
            topic=topic,
            client_id=os.getenv("MQTT_CLIENT_ID", "greentwin-backend"),
            username=username,
            password=password,
        )


class MqttConsumer:
    def __init__(self, store: TelemetryStore, config: MqttConfig) -> None:
        self._store = store
        self._config = config
        self._client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id=config.client_id,
            protocol=mqtt.MQTTv5,
        )
        if config.username is not None:
            self._client.username_pw_set(config.username, config.password)
        self.ack_handler = None
        self._client.on_connect = self._on_connect
        self._client.on_message = self._on_message

    def command_channel_authenticated(self) -> bool:
        return bool(self._config.username and self._config.password)

    def connected(self) -> bool:
        return self._client.is_connected()

    def publish_command(self, topic: str, payload: str) -> bool:
        if not self.connected():
            return False
        return self._client.publish(topic, payload, qos=0, retain=False).rc == mqtt.MQTT_ERR_SUCCESS

    def start(self) -> None:
        """Inicia reconexão em segundo plano; falhas do broker não derrubam a API."""
        self._client.connect_async(self._config.host, self._config.port, keepalive=60)
        self._client.loop_start()

    def stop(self) -> None:
        self._client.loop_stop()
        self._client.disconnect()

    def handle_payload(self, payload: bytes | str) -> bool:
        """Valida e armazena uma carga MQTT. Devolve False para mensagens rejeitadas."""
        try:
            telemetry = parse_telemetry(payload)
        except TelemetryValidationError as error:
            LOGGER.warning("Mensagem MQTT rejeitada: %s", error)
            return False

        try:
            self._store.save(telemetry)
        except SampleIdentityConflict as error:
            LOGGER.warning("Mensagem MQTT rejeitada: %s", error)
            return False
        except sqlite3.Error:
            LOGGER.exception("Erro ao guardar telemetria em SQLite")
            return False
        return True

    def _on_connect(
        self,
        client: mqtt.Client,
        userdata: object,
        connect_flags: mqtt.ConnectFlags,
        reason_code: mqtt.ReasonCode,
        properties: mqtt.Properties | None,
    ) -> None:
        if reason_code.is_failure:
            LOGGER.warning(
                "Ligação MQTT recusada por %s:%s: %s. Verifique MQTT_USERNAME, "
                "MQTT_PASSWORD e as permissões no broker; será tentada nova ligação.",
                self._config.host, self._config.port, reason_code,
            )
            return
        client.subscribe(self._config.topic, qos=0)
        client.subscribe(ACK_TOPIC, qos=0)
        LOGGER.info("Subscrito no tópico MQTT %s", self._config.topic)

    def _on_message(self, client: mqtt.Client, userdata: object, message: mqtt.MQTTMessage) -> None:
        if message.topic == ACK_TOPIC:
            if self.ack_handler and not message.retain:
                self.ack_handler(message.payload)
        elif message.topic == self._config.topic:
            self.handle_payload(message.payload)
