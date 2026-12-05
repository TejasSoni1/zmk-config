#pragma once
#include <stdint.h>
extern uint8_t stub_batt_r;
static inline int zmk_split_central_get_peripheral_battery_level(uint8_t s, uint8_t *l) { (void)s; *l = stub_batt_r; return 0; }
