/*
 * Left half (central): connection, both batteries, layers (+ lock), modifiers,
 * WPM (live / 30 s active average / session best) and the bongo cat.
 *
 * SPDX-License-Identifier: MIT
 */
#include <ctype.h>
#include <stdio.h>
#include <string.h>

#include <zephyr/kernel.h>
#include <zephyr/sys/atomic.h>

#include <dt-bindings/zmk/modifiers.h>
#include <zmk/ble.h>
#include <zmk/battery.h>
#include <zmk/endpoints.h>
#include <zmk/event_manager.h>
#include <zmk/events/battery_state_changed.h>
#include <zmk/events/ble_active_profile_changed.h>
#include <zmk/events/endpoint_changed.h>
#include <zmk/events/keycode_state_changed.h>
#include <zmk/events/layer_state_changed.h>
#include <zmk/events/position_state_changed.h>
#include <zmk/hid.h>
#include <zmk/keymap.h>
#include <zmk/keys.h>
#include <zmk/split/central.h>
#if IS_ENABLED(CONFIG_ZMK_USB)
#include <zmk/events/usb_conn_state_changed.h>
#include <zmk/usb.h>
#endif

#include "cs_screen.h"

#define N_LAYERS CS_LAYER_NAMES_COUNT
#define WPM_WINDOW 30   /* s, for AVG */
#define WPM_LIVE 5      /* s, for the live number and TOP */
#define CAT_REST_MS 1500
#define LOCK_CHECK_MS 40
#define MAX_POSITIONS 64

static const char *const layer_fallback[N_LAYERS] = {CS_LAYER_NAMES_0, CS_LAYER_NAMES_1,
                                                     CS_LAYER_NAMES_2, CS_LAYER_NAMES_3,
                                                     CS_LAYER_NAMES_4};
static const char *const profile_names[CS_PROFILE_NAMES_COUNT] = {
    CS_PROFILE_NAMES_0, CS_PROFILE_NAMES_1, CS_PROFILE_NAMES_2};
static const int mod_x[4] = CS_LEFT_MODS_CELLS_X;
static const char *const mod_labels[4] = {CS_LEFT_MODS_LABELS_0, CS_LEFT_MODS_LABELS_1,
                                          CS_LEFT_MODS_LABELS_2, CS_LEFT_MODS_LABELS_3};
static const uint8_t mod_masks[4] = {MOD_LCTL | MOD_RCTL, MOD_LSFT | MOD_RSFT, MOD_LALT | MOD_RALT,
                                     MOD_LGUI | MOD_RGUI};

enum cat_frame { CAT_REST, CAT_READY, CAT_SLAP_L, CAT_SLAP_R };

static struct k_spinlock lock;
static uint32_t held[MAX_POSITIONS / 32]; /* positions currently down, both halves */
static uint8_t locked;                   /* by layer index */
static enum cat_frame cat = CAT_REST;
static bool next_paw_right;
static atomic_t keys_this_second;
static uint8_t buckets[WPM_WINDOW]; /* key presses per completed second, newest at bucket_i-1 */
static uint8_t bucket_i;
static uint16_t wpm_live, wpm_avg, wpm_best;

/* ---------------------------------------------------------------- helpers */

static bool any_held(void) {
    for (int i = 0; i < ARRAY_SIZE(held); i++) {
        if (held[i]) {
            return true;
        }
    }
    return false;
}

static bool layer_index_active(int idx) {
    zmk_keymap_layer_id_t id = zmk_keymap_layer_index_to_id(idx);
    return id != ZMK_KEYMAP_LAYER_ID_INVAL && zmk_keymap_layer_active(id);
}

/* A layer that is still on while no key is held was toggled (locked), not held. */
static void lock_check_cb(struct k_work *work) {
    k_spinlock_key_t k = k_spin_lock(&lock);
    for (int i = 0; i < N_LAYERS; i++) {
        if (!layer_index_active(i)) {
            locked &= ~BIT(i);
        } else if (i > 0 && !any_held()) {
            locked |= BIT(i);
        }
    }
    k_spin_unlock(&lock, k);
    cs_request_redraw();
}
static K_WORK_DELAYABLE_DEFINE(lock_check_work, lock_check_cb);

static void cat_rest_cb(struct k_work *work) {
    cat = CAT_REST;
    cs_request_redraw();
}
static K_WORK_DELAYABLE_DEFINE(cat_rest_work, cat_rest_cb);

/* 1 Hz while there is anything in the window; stops by itself when idle. */
static void wpm_tick_cb(struct k_work *work);
static K_WORK_DELAYABLE_DEFINE(wpm_tick_work, wpm_tick_cb);

static void wpm_tick_cb(struct k_work *work) {
    buckets[bucket_i] = MIN(atomic_set(&keys_this_second, 0), 255);
    bucket_i = (bucket_i + 1) % WPM_WINDOW;

    uint32_t live = 0, sum = 0, active = 0;
    for (int i = 0; i < WPM_WINDOW; i++) {
        uint8_t v = buckets[(bucket_i + WPM_WINDOW - 1 - i) % WPM_WINDOW];
        if (i < WPM_LIVE) {
            live += v;
        }
        if (v) {
            sum += v;
            active++;
        }
    }
    /* 1 word = 5 keys: keys in 5 s * 12 / 5 = WPM; one active second = keys * 12 WPM */
    wpm_live = live * 12 / WPM_LIVE;
    if (active) {
        wpm_avg = sum * 12 / active; /* keeps its value once the window is empty */
    }
    wpm_best = MAX(wpm_best, wpm_live);
    cs_request_redraw();

    if (sum || atomic_get(&keys_this_second)) {
        k_work_schedule_for_queue(cs_work_q(), &wpm_tick_work, K_SECONDS(1));
    }
}

/* ---------------------------------------------------------------- listeners */

static int position_listener(const zmk_event_t *eh) {
    const struct zmk_position_state_changed *ev = as_zmk_position_state_changed(eh);
    if (ev == NULL || ev->position >= MAX_POSITIONS) {
        return ZMK_EV_EVENT_BUBBLE;
    }
    k_spinlock_key_t k = k_spin_lock(&lock);
    if (ev->state) {
        held[ev->position / 32] |= BIT(ev->position % 32);
        cat = next_paw_right ? CAT_SLAP_R : CAT_SLAP_L;
        next_paw_right = !next_paw_right;
    } else {
        held[ev->position / 32] &= ~BIT(ev->position % 32);
        if (!any_held()) {
            cat = CAT_READY;
        }
    }
    bool none = !any_held();
    k_spin_unlock(&lock, k);

    if (ev->state) {
        k_work_cancel_delayable(&cat_rest_work);
    } else if (none) {
        k_work_reschedule_for_queue(cs_work_q(), &cat_rest_work, K_MSEC(CAT_REST_MS));
        k_work_reschedule_for_queue(cs_work_q(), &lock_check_work, K_MSEC(LOCK_CHECK_MS));
    }
    cs_request_redraw();
    return ZMK_EV_EVENT_BUBBLE;
}
ZMK_LISTENER(cs_left_pos, position_listener);
ZMK_SUBSCRIPTION(cs_left_pos, zmk_position_state_changed);

static int keycode_listener(const zmk_event_t *eh) {
    const struct zmk_keycode_state_changed *ev = as_zmk_keycode_state_changed(eh);
    if (ev && ev->state && ev->usage_page == HID_USAGE_KEY && !is_mod(ev->usage_page, ev->keycode) &&
        !(ev->keycode >= HID_USAGE_KEY_KEYBOARD_F13 && ev->keycode <= HID_USAGE_KEY_KEYBOARD_F24)) {
        atomic_inc(&keys_this_second);
        k_work_schedule_for_queue(cs_work_q(), &wpm_tick_work, K_SECONDS(1)); /* no-op if pending */
    }
    cs_request_redraw(); /* modifiers are read at draw time */
    return ZMK_EV_EVENT_BUBBLE;
}
ZMK_LISTENER(cs_left_key, keycode_listener);
ZMK_SUBSCRIPTION(cs_left_key, zmk_keycode_state_changed);

static int layer_listener(const zmk_event_t *eh) {
    k_work_reschedule_for_queue(cs_work_q(), &lock_check_work, K_MSEC(LOCK_CHECK_MS));
    cs_request_redraw();
    return ZMK_EV_EVENT_BUBBLE;
}
ZMK_LISTENER(cs_left_layer, layer_listener);
ZMK_SUBSCRIPTION(cs_left_layer, zmk_layer_state_changed);

/* everything else is read at draw time; these only trigger a redraw */
static int redraw_listener(const zmk_event_t *eh) {
    cs_request_redraw();
    return ZMK_EV_EVENT_BUBBLE;
}
ZMK_LISTENER(cs_left_misc, redraw_listener);
ZMK_SUBSCRIPTION(cs_left_misc, zmk_battery_state_changed);
#if IS_ENABLED(CONFIG_ZMK_SPLIT_BLE_CENTRAL_BATTERY_LEVEL_FETCHING)
ZMK_SUBSCRIPTION(cs_left_misc, zmk_peripheral_battery_state_changed);
#endif
ZMK_SUBSCRIPTION(cs_left_misc, zmk_endpoint_changed);
#if IS_ENABLED(CONFIG_ZMK_BLE)
ZMK_SUBSCRIPTION(cs_left_misc, zmk_ble_active_profile_changed);
#endif
#if IS_ENABLED(CONFIG_ZMK_USB)
ZMK_SUBSCRIPTION(cs_left_misc, zmk_usb_conn_state_changed);
#endif

/* ---------------------------------------------------------------- drawing */

static void draw_conn(bool blink) {
    struct zmk_endpoint_instance ep = zmk_endpoints_selected();
    if (ep.transport == ZMK_TRANSPORT_USB) {
        cs_blit(&cs_icon_usb, CS_LEFT_CONN_ICON_X, CS_LEFT_CONN_Y, CS_ON);
        cs_text(CS_LEFT_CONN_TEXT_X, CS_LEFT_CONN_Y, "USB", &cs_font_s7, CS_ON, CS_LEFT_ALIGN, 0);
        return;
    }
    bool connected = false;
#if IS_ENABLED(CONFIG_ZMK_BLE)
    connected = zmk_ble_active_profile_is_connected();
#endif
    if (connected || blink) {
        cs_blit(&cs_icon_bt, CS_LEFT_CONN_ICON_X, CS_LEFT_CONN_Y, CS_ON);
    }
    int p = ep.ble.profile_index;
    char num[4] = "BT?";
    const char *name = num;
    if (p >= 0 && p < CS_PROFILE_NAMES_COUNT) {
        name = profile_names[p];
    } else if (p >= 0 && p < 9) {
        num[2] = '1' + p;
    }
    cs_text(CS_LEFT_CONN_TEXT_X, CS_LEFT_CONN_Y, name, &cs_font_s7, CS_ON, CS_LEFT_ALIGN, 0);
}

static void layer_label(int idx, char out[5]) {
    const char *n = zmk_keymap_layer_name(zmk_keymap_layer_index_to_id(idx));
    if (n == NULL || n[0] == '\0') {
        n = layer_fallback[idx];
    }
    int i = 0;
    for (; i < 4 && n[i]; i++) {
        out[i] = toupper((unsigned char)n[i]);
    }
    out[i] = '\0';
}

static void draw_layers(uint8_t locked_now) {
    int active = zmk_keymap_highest_layer_active();
    for (int i = 0; i < N_LAYERS; i++) {
        int y = CS_LEFT_LAYERS_Y + i * CS_LEFT_LAYERS_PITCH;
        bool on = i == active;
        int fg = on ? CS_OFF : CS_ON;
        char name[5];
        layer_label(i, name);
        if (on) {
            cs_round_fill(0, y, CS_W, CS_LEFT_LAYERS_PITCH, CS_ON);
        }
        cs_text(CS_LEFT_LAYERS_TEXT_X, y + 1, name, &cs_font_s7, fg, CS_LEFT_ALIGN, 0);
        if (locked_now & BIT(i)) {
            cs_blit(&cs_icon_lock, CS_LEFT_LAYERS_LOCK_X, y + CS_LEFT_LAYERS_LOCK_DY, fg);
        }
    }
}

static void draw_mods(void) {
    uint8_t mods = zmk_hid_get_explicit_mods();
    for (int i = 0; i < 4; i++) {
        bool on = mods & mod_masks[i];
        if (on) {
            cs_fill(mod_x[i], CS_LEFT_MODS_Y, CS_LEFT_MODS_CELL_W, CS_LEFT_MODS_CELL_H, CS_ON);
        }
        cs_text(mod_x[i] + 1, CS_LEFT_MODS_Y + 1, mod_labels[i], &cs_font_t5, on ? CS_OFF : CS_ON,
                CS_LEFT_ALIGN, 0);
    }
}

static void draw_wpm(uint16_t live, uint16_t avg, uint16_t best) {
    char t[8];
    snprintf(t, sizeof(t), "%u", live);
    int tw = cs_text(CS_LEFT_WPM_LIVE_X, CS_LEFT_WPM_LIVE_Y, t, &cs_font_f16, CS_ON, CS_RIGHT_ALIGN,
                     CS_LEFT_WPM_LIVE_W);
    int ink_left = CS_LEFT_WPM_LIVE_X + CS_LEFT_WPM_LIVE_W - tw + 1;
    if (ink_left - cs_text_width(CS_LEFT_WPM_LABEL, &cs_font_t5) >= 1) { /* hides at >= 100 */
        cs_text(0, CS_LEFT_WPM_LABEL_Y, CS_LEFT_WPM_LABEL, &cs_font_t5, CS_ON, CS_LEFT_ALIGN, 0);
    }
    cs_text(0, CS_LEFT_WPM_ROWS_0_Y, CS_LEFT_WPM_ROWS_0_LABEL, &cs_font_t5, CS_ON, CS_LEFT_ALIGN, 0);
    snprintf(t, sizeof(t), "%u", avg);
    cs_text(0, CS_LEFT_WPM_ROWS_0_Y, t, &cs_font_t5, CS_ON, CS_RIGHT_ALIGN, 33);
    cs_text(0, CS_LEFT_WPM_ROWS_1_Y, CS_LEFT_WPM_ROWS_1_LABEL, &cs_font_t5, CS_ON, CS_LEFT_ALIGN, 0);
    snprintf(t, sizeof(t), "%u", best);
    cs_text(0, CS_LEFT_WPM_ROWS_1_Y, t, &cs_font_t5, CS_ON, CS_RIGHT_ALIGN, 33);
}

bool cs_role_draw(bool sleeping, bool blink) {
    bool needs_blink = false;

    k_spinlock_key_t k = k_spin_lock(&lock);
    uint8_t locked_now = locked;
    enum cat_frame frame = sleeping ? CAT_REST : cat;
    uint16_t live = wpm_live, avg = wpm_avg, best = wpm_best;
    k_spin_unlock(&lock, k);

    draw_conn(blink);
    struct zmk_endpoint_instance ep = zmk_endpoints_selected();
#if IS_ENABLED(CONFIG_ZMK_BLE)
    if (ep.transport == ZMK_TRANSPORT_BLE && !zmk_ble_active_profile_is_connected()) {
        needs_blink = true;
    }
#endif

    int batt_l = zmk_battery_state_of_charge();
    bool usb_l = false;
#if IS_ENABLED(CONFIG_ZMK_USB)
    usb_l = zmk_usb_is_powered();
#endif
    cs_draw_battery(CS_LEFT_BATT_ROWS_0_Y, CS_LEFT_BATT_ROWS_0_LABEL, batt_l, usb_l, false, blink);
    needs_blink |= batt_l < CS_BATT_ROW_LOW_PCT;

    uint8_t batt_r = 0;
#if IS_ENABLED(CONFIG_ZMK_SPLIT_BLE_CENTRAL_BATTERY_LEVEL_FETCHING)
    zmk_split_central_get_peripheral_battery_level(0, &batt_r);
#endif
    /* ZMK v0.3 reports level 0 for a peripheral that disconnected (or never connected) */
    bool r_lost = batt_r == 0;
    cs_draw_battery(CS_LEFT_BATT_ROWS_1_Y, CS_LEFT_BATT_ROWS_1_LABEL, batt_r, false, r_lost, blink);
    needs_blink |= r_lost || batt_r < CS_BATT_ROW_LOW_PCT;

    cs_draw_divider(CS_LEFT_DIV1_Y);
    draw_layers(locked_now);
    draw_mods();
    draw_wpm(sleeping ? 0 : live, avg, best);

    static const struct cs_bitmap *const frames[] = {&cs_bongo_rest, &cs_bongo_ready,
                                                     &cs_bongo_slap_l, &cs_bongo_slap_r};
    cs_blit(frames[frame], CS_LEFT_BONGO_X, CS_LEFT_BONGO_Y, CS_ON);
    return needs_blink;
}

void cs_role_sleep_changed(bool sleeping) {
    if (sleeping) {
        k_work_cancel_delayable(&cat_rest_work);
        k_work_cancel_delayable(&wpm_tick_work);
        atomic_set(&keys_this_second, 0);
        memset(buckets, 0, sizeof(buckets));
        wpm_live = 0;
        cat = CAT_REST;
    }
}

void cs_role_init(void) {}
