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
}
