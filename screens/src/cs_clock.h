/*
 * Local 24 h clock. Unknown (--:--) until something sets it; then it runs on k_uptime.
 *
 * SPDX-License-Identifier: MIT
 */
#pragma once

#include <stdbool.h>
#include <stdint.h>

/* seconds since local midnight, 0..86399 */
void cs_clock_set(uint32_t seconds_of_day);
bool cs_clock_seconds(uint32_t *seconds_of_day);
bool cs_clock_get(int *hours, int *minutes);

/* called after every cs_clock_set (implemented by cs_screen.c) */
void cs_clock_changed(void);
