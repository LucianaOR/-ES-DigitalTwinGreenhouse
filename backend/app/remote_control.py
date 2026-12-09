"""Serviço de comandos locais; não inicia MQTT nem altera o armazenamento."""
from datetime import datetime, timezone
import json
import re
import threading
import time
import uuid
from .command_contract import ACTIONS, COMMAND_TOPIC


class CommandService:
    def __init__(self, store, consumer):
        self.store, self.consumer = store, consumer
        self.lock = threading.Lock()
        self.commands = {}

    def ready(self):
        if not self.consumer or not self.consumer.connected() or not self.consumer.command_channel_authenticated():
            return False
        record = self.store.latest()
        if not record:
            return False
        t = record.telemetry
        age = (datetime.now(timezone.utc) - record.received_at).total_seconds()
        return bool(t.data_source == 'real' and t.remote_control_ready is True and t.boot_id and t.acquisition_uptime_ms is not None and 0 <= age < 5)

    def submit(self, body):
        if not isinstance(body, dict) or set(body) != {'action', 'device_id', 'command_id'} or not isinstance(body.get('action'), str) or body.get('action') not in ACTIONS or not isinstance(body.get('command_id'), str) or not re.fullmatch('[a-f0-9]{32}', body['command_id']) or not isinstance(body.get('device_id'), str):
            raise ValueError('Pedido inválido')
        with self.lock:
            now = time.monotonic()
            self._expire(now)
            if body['command_id'] in self.commands:
                raise ValueError('Identificador repetido')
            if any(c['status'] == 'pending' for c in self.commands.values()):
                raise ValueError('Existe um comando pendente')
            if not self.ready():
                raise ConnectionError('Dispositivo offline ou MQTT indisponível')
            record = self.store.latest()
            t = record.telemetry
            if t.device_id != body['device_id']:
                raise ValueError('Dispositivo incorreto')
            message = {'schema_version': 1, 'command_id': body['command_id'], 'device_id': t.device_id, 'boot_id': t.boot_id, 'action': body['action'], 'expires_uptime_ms': t.acquisition_uptime_ms + 9000}
            c = {'command_id': body['command_id'], 'device_id': t.device_id, 'boot_id': t.boot_id, 'action': body['action'], 'status': 'pending', 'deadline': now + 10}
            self.commands[body['command_id']] = c
            if not self.consumer.publish_command(COMMAND_TOPIC, json.dumps(message)):
                c['status'] = 'send_failed'
                raise ConnectionError('Falha ao publicar comando')
            return self.public(c)

    def _expire(self, now):
        for c in self.commands.values():
            if c['status'] == 'pending' and now >= c['deadline']:
                c['status'] = 'timeout'

    @staticmethod
    def public(c):
        return {k: v for k, v in c.items() if k != 'deadline'}

    def get(self, command_id):
        with self.lock:
            self._expire(time.monotonic())
            item = self.commands.get(command_id)
            return self.public(item) if item else None

    def acknowledge(self, payload):
        try:
            ack = json.loads(payload)
        except (ValueError, UnicodeDecodeError, TypeError):
            return
        if not isinstance(ack, dict) or set(ack) != {'schema_version', 'command_id', 'device_id', 'boot_id', 'action', 'result'} or ack['schema_version'] != 1 or ack['result'] not in ('accepted', 'rejected'):
            return
        with self.lock:
            self._expire(time.monotonic())
            c = self.commands.get(ack['command_id']) if isinstance(ack['command_id'], str) else None
            if c and c['status'] == 'pending' and all(ack[k] == c[k] for k in ('device_id', 'boot_id', 'action')):
                c['status'] = ack['result']
