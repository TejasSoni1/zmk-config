/*
 * Shared plumbing for the custom status screens: LVGL canvas, redraw work,
 * blinking, idle -> sleep scene -> blank.
 *
 * SPDX-License-Identifier: MIT
 */
#pragma once

#include <stdbool.h>
#include <zephyr/kernel.h>

#include "cs_fb.h"
#include "../generated/cs_layout.h"

/* Implemented by cs_left.c (central) or cs_right.c (peripheral). */
void cs_role_init(void);
/* Draw the whole screen into the cleared framebuffer. Return true if something on
 * screen blinks (then cs_screen keeps a 500 ms blink timer running while awake). */
bool cs_role_draw(bool sleeping, bool blink_on);
/* Called on the display work queue when the half goes idle (true) or wakes (false).
 * Roles must stop all their animation timers while sleeping. */
void cs_role_sleep_changed(bool sleeping);

/* Thread safe: schedule a redraw on the display work queue. */
void cs_request_redraw(void);
bool cs_sleeping(void);
struct k_work_q *cs_work_q(void);

/* shared widgets */
void cs_draw_divider(int y);
void cs_draw_battery(int y, const char *label, int pct, bool usb, bool missing, bool blink_on);
