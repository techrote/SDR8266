#include <stdint.h>

static_assert(static_cast<int32_t>(UINT32_C(0xFFFFFFFF)) == -1,
              "uint32 to int32 uses two's-complement sign mapping");
static_assert(static_cast<int32_t>(UINT32_C(0x80000000)) == (-2147483647 - 1),
              "uint32 maps to the int32 minimum");
static_assert((static_cast<int32_t>(UINT32_C(0xFFFFFF00)) >> 8) == -1,
              "negative int32 right shift is arithmetic");
static_assert((static_cast<int32_t>(UINT32_C(0xFFFFFEFF)) >> 8) == -2,
              "negative int32 right shift rounds down");
static_assert((-1 / 4) == 0,
              "negative signed division truncates toward zero");
static_assert((-5 / 4) == -1,
              "negative signed division truncates toward zero");
