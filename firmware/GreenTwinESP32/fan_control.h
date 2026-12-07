#pragma once

// Limites locais do firmware, em °C. Alterações exigem recompilar e carregar.
constexpr float FAN_ON_C = 27.0f;
constexpr float FAN_OFF_C = 25.0f;

inline bool automaticFanState(bool previous, float temperature, bool valid) {
  if (!valid) return previous;
  if (temperature >= FAN_ON_C) return true;
  if (temperature <= FAN_OFF_C) return false;
  return previous;
}
