#pragma once
#include <stdint.h>
extern uint8_t stub_batt;
static inline uint8_t zmk_battery_state_of_charge(void) { return stub_batt; }
