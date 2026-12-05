/*
 * Portrait 32x128 1-bpp framebuffer + drawing primitives.
 * Mirrors tools/screens/engine.py 1:1 (same coordinates, same text placement rule).
 *
 * SPDX-License-Identifier: MIT
 */
#pragma once

#include <stdbool.h>
#include <stdint.h>

#include "../generated/cs_assets.h"

#define CS_W 32
#define CS_H 128

enum cs_color { CS_OFF = 0, CS_ON = 1, CS_XOR = 2 };
enum cs_align { CS_LEFT_ALIGN, CS_RIGHT_ALIGN, CS_CENTER_ALIGN };

void cs_fb_clear(void);
void cs_set(int x, int y, int c);
bool cs_get(int x, int y);
void cs_fill(int x, int y, int w, int h, int c);
/* dash_on == 0 -> solid line */
void cs_hline(int x, int y, int w, int c, int dash_on, int dash_off);
void cs_vline(int x, int y, int h, int c);
void cs_rect(int x, int y, int w, int h, int c, bool round);
void cs_round_fill(int x, int y, int w, int h, int c);
void cs_blit(const struct cs_bitmap *bm, int x, int y, int c);
int cs_text_width(const char *s, const struct cs_font *f);
/* returns the text width; w is the field width used by right / centre alignment */
int cs_text(int x, int y, const char *s, const struct cs_font *f, int c, enum cs_align align, int w);

/* Copy the portrait buffer into a 128x32 landscape buffer of LVGL colours:
 * portrait (x, y) -> landscape (127 - y, x), same mapping as zmk-nice-oled's rotate_canvas. */
#include <lvgl.h>
void cs_fb_to_landscape(lv_color_t *buf, lv_color_t lit, lv_color_t off);
