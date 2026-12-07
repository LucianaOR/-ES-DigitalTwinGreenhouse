"""Referências experimentais informativas; não alteram o controlo do ESP32."""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class WarningLimits:
    temperature_high_c: float = 30.0
    temperature_critical_c: float = 35.0
    humidity_low_pct: float = 50.0
    humidity_high_pct: float = 70.0


LIMITS = WarningLimits()


def environmental_warnings(temperature: float, humidity: float, fresh: bool, limits: WarningLimits = LIMITS) -> list[str]:
    if not fresh or not math.isfinite(temperature) or not -40 <= temperature <= 85 or not math.isfinite(humidity) or not 0 <= humidity <= 100:
        return []
    warnings = []
    if temperature >= limits.temperature_critical_c:
        warnings.append('temperature_critical')
    elif temperature >= limits.temperature_high_c:
        warnings.append('temperature_high')
    if humidity < limits.humidity_low_pct:
        warnings.append('humidity_low')
    elif humidity > limits.humidity_high_pct:
        warnings.append('humidity_high')
    return warnings
