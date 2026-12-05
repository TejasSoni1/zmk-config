/*
 * SPDX-License-Identifier: MIT
 */
#include <zephyr/device.h>
#include <zephyr/devicetree.h>
#include <zephyr/drivers/display.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <lvgl.h>

#include <zmk/display.h>
#include <zmk/event_manager.h>
#include <zmk/events/activity_state_changed.h>
#include <zmk/activity.h>

#include "cs_clock.h"
#include "cs_screen.h"

LOG_MODULE_DECLARE(zmk, CONFIG_ZMK_LOG_LEVEL);

#define LAND_W 128
#define LAND_H 32

static lv_color_t cbuf[LV_CANVAS_BUF_SIZE_TRUE_COLOR(LAND_W, LAND_H)];
static lv_obj_t *canvas;
static const struct device *display = DEVICE_DT_GET(DT_CHOSEN(zephyr_display));

/* ZMK's LVGL tick timer (app/src/display/main.c). It is only stopped by ZMK when
 * CONFIG_ZMK_DISPLAY_BLANK_ON_IDLE=y; we do our own blanking, so we stop and restart it. */
extern struct k_timer display_timer;

static atomic_t sleeping;
static bool blanked;
static bool blink_on = true;

struct k_work_q *cs_work_q(void) { return zmk_display_work_q(); }
bool cs_sleeping(void) { return atomic_get(&sleeping); }

static lv_color_t lit_color(void) {
    return IS_ENABLED(CONFIG_CORNE_SCREENS_INVERT) ? lv_color_white() : lv_color_black();
}
static lv_color_t off_color(void) {
    return IS_ENABLED(CONFIG_CORNE_SCREENS_INVERT) ? lv_color_black() : lv_color_white();
}

/* ---------------------------------------------------------------- redraw + blink */

static void blink_cb(struct k_work *work);
static K_WORK_DELAYABLE_DEFINE(blink_work, blink_cb);

static void redraw(void) {
    if (canvas == NULL) {
        return;
    }
    bool sl = cs_sleeping();
    cs_fb_clear();
    bool needs_blink = cs_role_draw(sl, sl ? true : blink_on);
    cs_fb_to_landscape(cbuf, lit_color(), off_color());
    lv_obj_invalidate(canvas);

    if (needs_blink && !sl) {
        if (!k_work_delayable_is_pending(&blink_work)) {
            k_work_schedule_for_queue(cs_work_q(), &blink_work, K_MSEC(500));
        }
    } else {
        blink_on = true;
        k_work_cancel_delayable(&blink_work);
    }
}

static void blink_cb(struct k_work *work) {
    blink_on = !blink_on;
    redraw();
}

static void redraw_cb(struct k_work *work) { redraw(); }
static K_WORK_DEFINE(redraw_work, redraw_cb);

void cs_request_redraw(void) {
    if (canvas != NULL) {
        k_work_submit_to_queue(cs_work_q(), &redraw_work);
    }
}

/* ---------------------------------------------------------------- clock refresh */

/* Only the right half shows the clock: redraw on each minute while the display is on. */
#define CS_SHOWS_CLOCK (IS_ENABLED(CONFIG_ZMK_SPLIT) && !IS_ENABLED(CONFIG_ZMK_SPLIT_ROLE_CENTRAL))

static void clock_tick_cb(struct k_work *work);
static K_WORK_DELAYABLE_DEFINE(clock_tick_work, clock_tick_cb);

static void schedule_clock_tick(void) {
    uint32_t s;
    if (!CS_SHOWS_CLOCK || blanked || !cs_clock_seconds(&s)) {
        k_work_cancel_delayable(&clock_tick_work);
        return;
    }
    k_work_reschedule_for_queue(cs_work_q(), &clock_tick_work, K_MSEC((60 - s % 60) * 1000 + 50));
}

static void clock_tick_cb(struct k_work *work) {
    redraw();
    schedule_clock_tick();
}

static void clock_changed_cb(struct k_work *work) {
    redraw();
    schedule_clock_tick();
}
static K_WORK_DEFINE(clock_changed_work, clock_changed_cb);

void cs_clock_changed(void) {
    if (CS_SHOWS_CLOCK && canvas != NULL) {
        k_work_submit_to_queue(cs_work_q(), &clock_changed_work);
    }
}

/* ---------------------------------------------------------------- idle / blank */

static void blank_cb(struct k_work *work) {
    if (!cs_sleeping()) {
        return;
    }
    display_blanking_on(display);
    k_timer_stop(&display_timer); /* no LVGL ticks at all while dark */
    blanked = true;
    k_work_cancel_delayable(&clock_tick_work);
}
static K_WORK_DELAYABLE_DEFINE(blank_work, blank_cb);

static void activity_cb(struct k_work *work) {
    enum zmk_activity_state s = zmk_activity_get_state();
    if (s == ZMK_ACTIVITY_ACTIVE) {
        k_work_cancel_delayable(&blank_work);
        if (blanked) {
            blanked = false;
            display_blanking_off(display);
            k_timer_start(&display_timer, K_MSEC(CONFIG_ZMK_DISPLAY_TICK_PERIOD_MS),
                          K_MSEC(CONFIG_ZMK_DISPLAY_TICK_PERIOD_MS));
            schedule_clock_tick();
        }
        if (atomic_set(&sleeping, 0)) {
            cs_role_sleep_changed(false);
        }
        redraw();
    } else if (s == ZMK_ACTIVITY_IDLE) {
        if (!atomic_set(&sleeping, 1)) {
            cs_role_sleep_changed(true);
            redraw(); /* static sleep scene */
            k_work_schedule_for_queue(cs_work_q(), &blank_work,
                                      K_MSEC(CONFIG_CORNE_SCREENS_BLANK_AFTER_IDLE_MS));
        }
    }
    /* ZMK_ACTIVITY_SLEEP: the board powers off; nothing to do */
}
static K_WORK_DEFINE(activity_work, activity_cb);

static int activity_listener(const zmk_event_t *eh) {
    if (canvas != NULL) {
        k_work_submit_to_queue(cs_work_q(), &activity_work);
    }
    return ZMK_EV_EVENT_BUBBLE;
}
ZMK_LISTENER(cs_activity, activity_listener);
ZMK_SUBSCRIPTION(cs_activity, zmk_activity_state_changed);

/* ---------------------------------------------------------------- entry point */

lv_obj_t *zmk_display_status_screen(void) {
    lv_obj_t *screen = lv_obj_create(NULL);

    canvas = lv_canvas_create(screen);
    lv_canvas_set_buffer(canvas, cbuf, LAND_W, LAND_H, LV_IMG_CF_TRUE_COLOR);
    lv_obj_set_pos(canvas, 0, 0);

    cs_role_init();
    redraw();
    schedule_clock_tick();
    return screen;
}
