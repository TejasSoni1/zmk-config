/*
 * Widgets shared by both halves.
 *
 * SPDX-License-Identifier: MIT
 */
#include <stdio.h>

#include <zephyr/kernel.h>

#include "cs_screen.h"

void cs_draw_divider(int y) { cs_hline(0, y, CS_W, CS_ON, CS_DIVIDER_DASH_0, CS_DIVIDER_DASH_1); }

void cs_draw_battery(int y, const char *label, int pct, bool usb, bool missing, bool blink) {
    char txt[6];
    cs_text(CS_BATT_ROW_LABEL_X, y, label, &cs_font_t5, CS_ON, CS_LEFT_ALIGN, 0);
    if (missing) {
        /* no link to that half: no battery body, blinking 'LOST' + '--' */
        if (blink) {
            cs_text(CS_BATT_ROW_BODY_X + 3, y, "LOST", &cs_font_t5, CS_ON, CS_LEFT_ALIGN, 0);
        }
        cs_text(CS_BATT_ROW_PCT_X, y, "--", &cs_font_t5, CS_ON, CS_RIGHT_ALIGN, CS_BATT_ROW_PCT_W);
        return;
    }
    cs_rect(CS_BATT_ROW_BODY_X, y, CS_BATT_ROW_BODY_W, CS_BATT_ROW_BODY_H, CS_ON, false);
    cs_fill(CS_BATT_ROW_NUB_X, y + CS_BATT_ROW_NUB_DY, 1, CS_BATT_ROW_NUB_H, CS_ON);
    pct = CLAMP(pct, 0, 100);
    /* round(pct * fill_w / 100), at least 1 px when > 0 (Python round() is half-even;
     * fill_w = 8 makes ties land on x.5 only for pct = 6.25 * odd, never an integer) */
    int fill = pct <= 0 ? 0 : MAX(1, (pct * CS_BATT_ROW_FILL_W + 50) / 100);
    bool low = pct < CS_BATT_ROW_LOW_PCT;
    if (!(low && !blink)) {
        cs_fill(CS_BATT_ROW_FILL_X, y + CS_BATT_ROW_FILL_DY, fill, CS_BATT_ROW_FILL_H, CS_ON);
    }
    if (usb) {
        cs_blit(&cs_icon_bolt, CS_BATT_ROW_BOLT_X, y, CS_ON);
    }
    if (!(low && !blink)) {
        snprintf(txt, sizeof(txt), "%d", pct);
        cs_text(CS_BATT_ROW_PCT_X, y, txt, &cs_font_t5, CS_ON, CS_RIGHT_ALIGN, CS_BATT_ROW_PCT_W);
    }
}

