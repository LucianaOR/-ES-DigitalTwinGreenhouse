#include "../GreenTwinESP32/fan_control.h"
#include <cassert>
#include <limits>
int main() {
  assert(automaticFanState(false, 27.0f, true));
  assert(!automaticFanState(true, 25.0f, true));
  assert(automaticFanState(true, 26.0f, true));
  assert(!automaticFanState(false, 26.0f, true));
  assert(automaticFanState(true, std::numeric_limits<float>::quiet_NaN(), false));
  assert(!automaticFanState(false, 40.0f, false));
  assert(remoteOffAllowed(26.9f, true, 10000));
  assert(!remoteOffAllowed(27.0f, true, 0));
  assert(!remoteOffAllowed(20.0f, false, 0));
  assert(!remoteOffAllowed(20.0f, true, 10001));
  assert(remoteSafetyOverride(27.0f, true, 0));
  assert(remoteSafetyOverride(20.0f, false, 0));
  assert(remoteSafetyOverride(20.0f, true, 10001));
  assert(!remoteSafetyOverride(26.0f, true, 10000));
}
