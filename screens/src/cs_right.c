/*
 * Right half (peripheral): link to the left half, own battery, Luna the dog,
 * right-hand key counter and a 24 h clock (shows --:-- until the time is known).
 *
 * The peripheral only knows its own key positions, battery, USB power and link;
 * everything here is computed locally.
 *
 * SPDX-License-Identifier: MIT
 */
#include <stdio.h>

#include <zephyr/kernel.h>

#include <zmk/battery.h>
#include <zmk/event_manager.h>
#include <zmk/events/battery_state_changed.h>
#include <zmk/events/position_state_changed.h>
#include <zmk/events/split_peripheral_status_changed.h>
#include <zmk/split/bluetooth/peripheral.h>

#if defined(CONFIG_SOC_SERIES_NRF52X)
#include <hal/nrf_power.h>
#endif

#include "cs_clock.h"
#include "cs_screen.h"

#define RATE_WINDOW_MS 2000 /* key presses counted for walk / run */
#define JUMP_IDLE_MS 3000   /* first key after this much quiet makes Luna hop */
#define JUMP_MS 300
#define BARK_MS 1200
#define N_TIMES 16

enum luna_mode { L_SIT, L_WALK, L_RUN, L_BARK, L_SNEAK };
static const uint16_t mode_period_ms[] = {600, 200, 120, 150, 250};
static const struct cs_bitmap *const mode_frames[][2] = {
    {&cs_luna_sit1, &cs_luna_sit2},   {&cs_luna_walk1, &cs_luna_walk2},
    {&cs_luna_run1, &cs_luna_run2},   {&cs_luna_bark1, &cs_luna_bark2},
    {&cs_luna_sneak1, &cs_luna_sneak2},
};

static struct k_spinlock lock;
static uint32_t keys;
static int64_t press_times[N_TIMES];
static uint8_t press_i;
static int64_t last_press = -100000;
static bool enter_down, enter_other, sneak;
static int64_t enter_down_at, bark_until, jump_until;

/* animation state, display work queue only */
static enum luna_mode mode = L_SIT;
static uint8_t frame;
static uint8_t ground_shift;

static bool vbus_present(void) {
#if defined(NRF_POWER_HAS_USBREG) && NRF_POWER_HAS_USBREG
    return nrf_power_usbregstatus_vbusdet_get(NRF_POWER);
#else
    return false;
#endif
}

/* ---------------------------------------------------------------- animation */

static enum luna_mode pick_mode(int64_t now) {
    k_spinlock_key_t k = k_spin_lock(&lock);
    enum luna_mode m = L_SIT;
    if (now < bark_until) {
        m = L_BARK;
    } else if (sneak) {
        m = L_SNEAK;
    } else {
        int n = 0;
        for (int i = 0; i < N_TIMES; i++) {
            if (press_times[i] && now - press_times[i] < RATE_WINDOW_MS) {
                n++;
            }
        }
        m = n == 0 ? L_SIT : (n < CONFIG_CORNE_SCREENS_RUN_KEYS ? L_WALK : L_RUN);
    }
    k_spin_unlock(&lock, k);
    return m;
}

static void luna_cb(struct k_work *work);
static K_WORK_DELAYABLE_DEFINE(luna_work, luna_cb);

static void luna_cb(struct k_work *work) {
    if (cs_sleeping()) {
        return;
    }
    enum luna_mode m = pick_mode(k_uptime_get());
    if (m != mode) {
        mode = m;
        frame = 0;
    } else {
        frame ^= 1;
    }
    if (mode == L_WALK) {
        ground_shift += 1;
    } else if (mode == L_RUN) {
        ground_shift += 2;
    }
    cs_request_redraw();
    k_work_reschedule_for_queue(cs_work_q(), &luna_work, K_MSEC(mode_period_ms[mode]));
}

static void kick_luna(void) {
    if (!cs_sleeping()) {
        k_work_reschedule_for_queue(cs_work_q(), &luna_work, K_NO_WAIT);
    }
}

static void sneak_check_cb(struct k_work *work) {
    k_spinlock_key_t k = k_spin_lock(&lock);
    bool start = enter_down;
    if (start) {
        sneak = true;
    }
    k_spin_unlock(&lock, k);
    if (start) {
        kick_luna();
    }
}
static K_WORK_DELAYABLE_DEFINE(sneak_check_work, sneak_check_cb);

/* ---------------------------------------------------------------- listeners */

static int position_listener(const zmk_event_t *eh) {
    const struct zmk_position_state_changed *ev = as_zmk_position_state_changed(eh);
    if (ev == NULL) {
        return ZMK_EV_EVENT_BUBBLE;
    }
    int64_t now = ev->timestamp ? ev->timestamp : k_uptime_get();
    bool is_enter = ev->position == CONFIG_CORNE_SCREENS_BARK_POSITION;

    k_spinlock_key_t k = k_spin_lock(&lock);
    if (ev->state) {
        keys++;
        if (now - last_press >= JUMP_IDLE_MS) {
            jump_until = now + JUMP_MS;
        }
        last_press = now;
        press_times[press_i] = now;
        press_i = (press_i + 1) % N_TIMES;
        if (is_enter) {
            enter_down = true;
            enter_other = false;
            enter_down_at = now;
        } else if (enter_down) {
            enter_other = true; /* Enter is being used as the SYM layer key */
        }
    } else if (is_enter) {
        if (!sneak && !enter_other && now - enter_down_at < CONFIG_CORNE_SCREENS_TAP_MS) {
            bark_until = now + BARK_MS;
        }
        enter_down = false;
        sneak = false;
    }
    k_spin_unlock(&lock, k);

    if (ev->state && is_enter) {
        k_work_reschedule_for_queue(cs_work_q(), &sneak_check_work,
                                    K_MSEC(CONFIG_CORNE_SCREENS_TAP_MS));
    }
    kick_luna();
    return ZMK_EV_EVENT_BUBBLE;
}
ZMK_LISTENER(cs_right_pos, position_listener);
ZMK_SUBSCRIPTION(cs_right_pos, zmk_position_state_changed);

static int redraw_listener(const zmk_event_t *eh) {
    cs_request_redraw();
    return ZMK_EV_EVENT_BUBBLE;
}
ZMK_LISTENER(cs_right_misc, redraw_listener);
ZMK_SUBSCRIPTION(cs_right_misc, zmk_battery_state_changed);
ZMK_SUBSCRIPTION(cs_right_misc, zmk_split_peripheral_status_changed);

/* ---------------------------------------------------------------- drawing */

static void draw_link(bool connected, bool blink) {
    int y = CS_RIGHT_LINK_Y;
    if (connected) {
        cs_blit(&cs_icon_link, CS_RIGHT_LINK_ICON_X, y + CS_RIGHT_LINK_ICON_DY, CS_ON);
        cs_text(CS_RIGHT_LINK_TEXT_X, y + CS_RIGHT_LINK_TEXT_DY, "LINK", &cs_font_t5, CS_ON,
                CS_LEFT_ALIGN, 0);
        return;
    }
    if (blink) {
        cs_round_fill(0, y, CS_W, CS_RIGHT_LINK_H, CS_ON);
    }
    int fg = blink ? CS_OFF : CS_ON;
    cs_blit(&cs_icon_unlink, CS_RIGHT_LINK_ICON_X, y + CS_RIGHT_LINK_ICON_DY, fg);
    cs_text(CS_RIGHT_LINK_TEXT_X, y + CS_RIGHT_LINK_TEXT_DY, "LOST", &cs_font_t5, fg, CS_LEFT_ALIGN,
            0);
}

static void draw_bubble_woof(void) {
    int y = CS_RIGHT_BUBBLE_Y;
    cs_rect(1, y, 23, 9, CS_ON, true);
    cs_text(3, y + 2, "WOOF", &cs_font_t5, CS_ON, CS_LEFT_ALIGN, 0);
    cs_set(18, y + 9, CS_ON);
    cs_set(19, y + 9, CS_ON);
    cs_set(19, y + 10, CS_ON);
    cs_set(20, y + 11, CS_ON);
    cs_set(18, y + 8, CS_OFF);
}

static void draw_zzz(void) {
    int y = CS_RIGHT_BUBBLE_Y;
    cs_text(21, y + 5, "z", &cs_font_t5, CS_ON, CS_LEFT_ALIGN, 0);
    cs_text(25, y - 1, "Z", &cs_font_t5, CS_ON, CS_LEFT_ALIGN, 0);
    cs_text(29, y - 8, "Z", &cs_font_t5, CS_ON, CS_LEFT_ALIGN, 0);
}

static void draw_ground(int shift) {
    int period = CS_RIGHT_GROUND_DASH_0 + CS_RIGHT_GROUND_DASH_1;
    for (int x = 0; x < CS_W; x++) {
        if (((x + shift) % period) < CS_RIGHT_GROUND_DASH_0) {
            cs_set(x, CS_RIGHT_GROUND_Y, CS_ON);
        }
    }
}

bool cs_role_draw(bool sleeping, bool blink) {
    bool needs_blink = false;
    int64_t now = k_uptime_get();

    k_spinlock_key_t k = k_spin_lock(&lock);
    uint32_t n_keys = keys;
    bool jumping = now < jump_until;
    k_spin_unlock(&lock, k);

    bool connected = zmk_split_bt_peripheral_is_connected();
    draw_link(connected, blink);
    needs_blink |= !connected;

    int batt = zmk_battery_state_of_charge();
    cs_draw_battery(CS_RIGHT_BATT_ROWS_0_Y, CS_RIGHT_BATT_ROWS_0_LABEL, batt, vbus_present(),
                    false, blink);
    needs_blink |= batt < CS_BATT_ROW_LOW_PCT;
    cs_draw_divider(CS_RIGHT_DIV1_Y);

    /* stage */
    enum luna_mode m = sleeping ? L_SIT : mode;
    const struct cs_bitmap *bm = mode_frames[m][sleeping ? 0 : frame];
    if (sleeping) {
        draw_zzz();
    } else if (m == L_BARK) {
        draw_bubble_woof();
    }
    int ly = CS_RIGHT_LUNA_Y - ((jumping && !sleeping) ? CS_RIGHT_LUNA_JUMP_PX : 0);
    cs_blit(bm, CS_RIGHT_LUNA_X, ly, CS_ON);
    draw_ground(sleeping ? 0 : ground_shift);

    /* stats */
    char t[12];
    cs_text(0, CS_RIGHT_KEYS_LABEL_Y, CS_RIGHT_KEYS_LABEL, &cs_font_t5, CS_ON, CS_LEFT_ALIGN, 0);
    snprintf(t, sizeof(t), "%u", n_keys);
    if (cs_text_width(t, &cs_font_f16) <= CS_W) {
        cs_text(0, CS_RIGHT_KEYS_VALUE_Y, t, &cs_font_f16, CS_ON, CS_RIGHT_ALIGN,
                CS_RIGHT_KEYS_VALUE_W);
    } else {
        cs_text(0, CS_RIGHT_KEYS_VALUE_Y + 2, t, &cs_font_s7, CS_ON, CS_RIGHT_ALIGN, 33);
    }

    int hh, mm;
    if (cs_clock_get(&hh, &mm)) {
        snprintf(t, sizeof(t), "%02d:%02d", hh, mm);
    } else {
        snprintf(t, sizeof(t), "--:--");
    }
    cs_text(CS_RIGHT_CLOCK_X, CS_RIGHT_CLOCK_Y, t, &cs_font_s7, CS_ON, CS_CENTER_ALIGN,
            CS_RIGHT_CLOCK_W);
    return needs_blink;
}

void cs_role_sleep_changed(bool sleeping) {
    if (sleeping) {
        k_work_cancel_delayable(&luna_work);
        k_work_cancel_delayable(&sneak_check_work);
        mode = L_SIT;
        frame = 0;
    } else {
        kick_luna();
    }
}

void cs_role_init(void) { kick_luna(); }
