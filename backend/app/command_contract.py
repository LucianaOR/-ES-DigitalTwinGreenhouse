"""Validação para ensaios isolados. Não envia comandos ao equipamento real."""
from dataclasses import dataclass, field
import re
import math
from threading import Lock

ACTIONS = {'fan_auto', 'fan_on', 'fan_off', 'light_on', 'light_off'}
COMMAND_TOPIC = 'greentwin/v1/commands'
ACK_TOPIC = 'greentwin/v1/ack'
MAX_LIFETIME_MS = 15000


def validate_command(message: object, *, device_id: str, boot_id: str, uptime_ms: int) -> dict:
    if not isinstance(message, dict) or set(message) != {'schema_version', 'command_id', 'device_id', 'boot_id', 'action', 'expires_uptime_ms'}:
        raise ValueError('Estrutura inválida')
    if type(message['schema_version']) is not int or message['schema_version'] != 1:
        raise ValueError('Versão inválida')
    if not isinstance(message['command_id'], str) or not re.fullmatch(r'[0-9a-f]{32}', message['command_id']):
        raise ValueError('ID inválido')
    if message['device_id'] != device_id or message['boot_id'] != boot_id:
        raise ValueError('Dispositivo ou sessão incorretos')
    if not isinstance(message['action'], str) or message['action'] not in ACTIONS:
        raise ValueError('Ação inválida')
    expires = message['expires_uptime_ms']
    if type(expires) is not int or not uptime_ms < expires <= uptime_ms + MAX_LIFETIME_MS:
        raise ValueError('Prazo inválido ou expirado')
    return message


@dataclass
class SimulatedDevice:
    """Simulador em memória; nunca publica nem aciona relés."""
    device_id: str
    boot_id: str
    seen: set[str] = field(default_factory=set)
    fan_mode: str = 'auto'
    fan_on: bool = False
    light_on: bool = False
    temperature_c: float | None = None
    temperature_at_ms: int | None = None
    _lock: Lock = field(default_factory=Lock, repr=False)

    def sample(self, temperature_c: float | None, uptime_ms: int) -> None:
        # Política de teste, não instalada no ESP32. O limiar 27 °C coincide
        # com o limiar automático existente, sem introduzir um limite superior.
        with self._lock:
            self.temperature_c = temperature_c if temperature_c is not None and math.isfinite(temperature_c) and -40 <= temperature_c <= 85 else None
            self.temperature_at_ms = uptime_ms
            if self.temperature_c is None:
                if self.fan_mode == 'manual' and not self.fan_on:
                    self.fan_mode, self.fan_on = 'auto', True
            elif self.temperature_c >= 27:
                self.fan_on = True
                if self.fan_mode == 'manual':
                    self.fan_mode = 'auto'
            elif self.fan_mode == 'auto' and self.temperature_c <= 25:
                self.fan_on = False

    def process(self, message: object, uptime_ms: int) -> dict:
        with self._lock:
            try:
                command = validate_command(message, device_id=self.device_id, boot_id=self.boot_id, uptime_ms=uptime_ms)
                if command['command_id'] in self.seen:
                    raise ValueError('Comando repetido')
                self.seen.add(command['command_id'])
                action = command['action']
                if action == 'fan_off':
                    age = uptime_ms - self.temperature_at_ms if self.temperature_at_ms is not None else -1
                    if self.temperature_c is None or not 0 <= age <= 10000 or self.temperature_c >= 27:
                        raise ValueError('Temperatura indisponível, desatualizada ou elevada')
                    self.fan_mode, self.fan_on = 'manual', False
                elif action == 'fan_auto':
                    self.fan_mode = 'auto'
                    if self.temperature_c is not None and self.temperature_c >= 27:
                        self.fan_on = True
                    elif self.temperature_c is not None and self.temperature_c <= 25:
                        self.fan_on = False
                elif action == 'fan_on': self.fan_mode, self.fan_on = 'manual', True
                elif action == 'light_on': self.light_on = True
                elif action == 'light_off': self.light_on = False
                return {'command_id': command['command_id'], 'result': 'accepted'}
            except ValueError as error:
                return {'command_id': message.get('command_id') if isinstance(message, dict) else None, 'result': 'rejected', 'reason': str(error)}
