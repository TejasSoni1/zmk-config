#pragma once
#include <stdint.h>
extern uint8_t stub_mods;
static inline uint8_t zmk_hid_get_explicit_mods(void) { return stub_mods; }
