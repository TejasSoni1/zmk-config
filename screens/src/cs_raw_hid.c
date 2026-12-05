/*
 * Raw HID channel PC -> left half (USB and BLE), used to set the screens' clock.
 *
 * Vendor usage page 0xFF60 / usage 0x61, 32-byte reports without report ID
 * (the same shape QMK/VIA and zmk-nice-oled use).  Adapted from zmk-nice-oled's
 * src/raw_hid (MIT, Copyright (c) 2024 Marcos Chow Castro); only the host -> keyboard
 * direction is used.
 *
 * Message (output report, 32 bytes, unused bytes 0):
 *   [0] 'T' (0x54)   command: set time
 *   [1] 1            message version
 *   [2..5]           seconds since local midnight, uint32 little endian (0..86399)
 *   [6]              weekday, 0 = Monday .. 6 = Sunday (kept for later, not shown)
 *
 * The left half then invokes the global behavior `cs_clock` (cs_clock_behavior.c),
 * which ZMK runs locally and on the right half over the split link.
 *
 * SPDX-License-Identifier: MIT
 */
#include <string.h>

#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/sys/byteorder.h>

#include <zmk/behavior.h>
#include <zmk/event_manager.h>
#include <zmk/events/position_state_changed.h>
#if IS_ENABLED(CONFIG_ZMK_SPLIT_BLE_CENTRAL_BATTERY_LEVEL_FETCHING)
#include <zmk/events/battery_state_changed.h>
#endif

#include "cs_clock.h"

LOG_MODULE_DECLARE(zmk, CONFIG_ZMK_LOG_LEVEL);

#define REPORT_SIZE CONFIG_CORNE_RAW_HID_REPORT_SIZE
#define CMD_TIME 'T'
#define MSG_VERSION 1

static const uint8_t raw_hid_report_desc[] = {
    0x06, CONFIG_CORNE_RAW_HID_USAGE_PAGE & 0xFF, (CONFIG_CORNE_RAW_HID_USAGE_PAGE >> 8) & 0xFF,
    0x09, CONFIG_CORNE_RAW_HID_USAGE, /* Usage */
    0xA1, 0x01,                       /* Collection (Application) */
    0x15, 0x00,                       /*   Logical Minimum 0 */
    0x26, 0xFF, 0x00,                 /*   Logical Maximum 255 */
    0x75, 0x08,                       /*   Report Size 8 */
    0x95, REPORT_SIZE,                /*   Report Count */
    0x09, 0x01,                       /*   Usage 1 */
    0x81, 0x02,                       /*   Input (Data, Var, Abs) */
    0x09, 0x02,                       /*   Usage 2 */
    0x91, 0x82,                       /*   Output (Data, Var, Abs, Non-volatile) */
    0xC0,                             /* End Collection */
};

/* ---------------------------------------------------------------- relay to both halves */

static uint32_t relay_seconds;
static uint8_t relay_weekday;

static void relay_cb(struct k_work *work) {
    struct zmk_behavior_binding binding = {
        .behavior_dev = "cs_clock",
        .param1 = relay_seconds,
        .param2 = relay_weekday,
    };
    struct zmk_behavior_binding_event event = {
        .layer = 0,
        .position = 0,
        .timestamp = k_uptime_get(),
#if IS_ENABLED(CONFIG_ZMK_SPLIT)
        .source = ZMK_POSITION_STATE_CHANGE_SOURCE_LOCAL,
#endif
    };
    /* global locality: runs here and on every connected peripheral */
    int err = zmk_behavior_invoke_binding(&binding, event, true);
    if (err) {
        LOG_WRN("cs_clock relay failed: %d", err);
    }
}
static K_WORK_DELAYABLE_DEFINE(relay_work, relay_cb);

static void handle_report(const uint8_t *data, size_t len) {
    if (len < 7 || data[0] != CMD_TIME || data[1] != MSG_VERSION) {
        return;
    }
    uint32_t secs = sys_get_le32(&data[2]);
    if (secs >= 86400 || data[6] > 6) {
        return;
    }
    cs_clock_set(secs); /* right away on this half */
    relay_seconds = secs;
    relay_weekday = data[6];
    k_work_reschedule(&relay_work, K_NO_WAIT);
}

/* Resend to the right half a few seconds after it (re)connects: v0.3 reports its battery
 * as 0 when the link drops and the real level once it is back. */
#if IS_ENABLED(CONFIG_ZMK_SPLIT_BLE_CENTRAL_BATTERY_LEVEL_FETCHING)
static int periph_batt_listener(const zmk_event_t *eh) {
    static bool was_connected;
    const struct zmk_peripheral_battery_state_changed *ev =
        as_zmk_peripheral_battery_state_changed(eh);
    if (ev == NULL) {
        return ZMK_EV_EVENT_BUBBLE;
    }
    bool connected = ev->state_of_charge > 0;
    uint32_t secs;
    if (connected && !was_connected && cs_clock_seconds(&secs)) {
        relay_seconds = secs;
        k_work_reschedule(&relay_work, K_SECONDS(3));
    }
    was_connected = connected;
    return ZMK_EV_EVENT_BUBBLE;
}
ZMK_LISTENER(cs_raw_hid_periph, periph_batt_listener);
ZMK_SUBSCRIPTION(cs_raw_hid_periph, zmk_peripheral_battery_state_changed);
#endif

/* ---------------------------------------------------------------- USB */

#if IS_ENABLED(CONFIG_USB_DEVICE_HID)
#include <zephyr/device.h>
#include <zephyr/init.h>
#include <zephyr/usb/usb_device.h>
#include <zephyr/usb/class/usb_hid.h>

#define REPORT_TYPE_MASK 0xff00
#define REPORT_TYPE_OUTPUT 0x200
#define REPORT_TYPE_FEATURE 0x300

static int usb_get_report_cb(const struct device *dev, struct usb_setup_packet *setup,
                             int32_t *len, uint8_t **data) {
    return -ENOTSUP;
}

static int usb_set_report_cb(const struct device *dev, struct usb_setup_packet *setup,
                             int32_t *len, uint8_t **data) {
    uint16_t type = setup->wValue & REPORT_TYPE_MASK;
    if (type != REPORT_TYPE_OUTPUT && type != REPORT_TYPE_FEATURE) {
        return -ENOTSUP;
    }
    handle_report(*data, *len);
    return 0;
}

static const struct hid_ops usb_ops = {
    .get_report = usb_get_report_cb,
    .set_report = usb_set_report_cb,
};

static int cs_raw_hid_usb_init(void) {
    const struct device *dev = device_get_binding(CONFIG_CORNE_RAW_HID_USB_DEVICE);
    if (dev == NULL) {
        LOG_ERR("Raw HID: no %s (set CONFIG_USB_HID_DEVICE_COUNT=2)",
                CONFIG_CORNE_RAW_HID_USB_DEVICE);
        return -ENODEV;
    }
    usb_hid_register_device(dev, raw_hid_report_desc, sizeof(raw_hid_report_desc), &usb_ops);
    return usb_hid_init(dev);
}
SYS_INIT(cs_raw_hid_usb_init, APPLICATION, CONFIG_APPLICATION_INIT_PRIORITY);
#endif /* CONFIG_USB_DEVICE_HID */

/* ---------------------------------------------------------------- BLE (second HID service) */

#if IS_ENABLED(CONFIG_ZMK_BLE)
#include <zephyr/bluetooth/gatt.h>
#include <zephyr/bluetooth/uuid.h>

struct hids_info {
    uint16_t version;
    uint8_t code;
    uint8_t flags;
} __packed;

struct hids_report {
    uint8_t id;
    uint8_t type;
} __packed;

static const struct hids_info info = {.version = 0x0000, .code = 0x00, .flags = 0x03};
static const struct hids_report report_input = {.id = 0x00, .type = 0x01};
static const struct hids_report report_output = {.id = 0x00, .type = 0x02};
static uint8_t ctrl_point;

static ssize_t read_info(struct bt_conn *conn, const struct bt_gatt_attr *attr, void *buf,
                         uint16_t len, uint16_t offset) {
    return bt_gatt_attr_read(conn, attr, buf, len, offset, attr->user_data,
                             sizeof(struct hids_info));
}

static ssize_t read_report_ref(struct bt_conn *conn, const struct bt_gatt_attr *attr, void *buf,
                               uint16_t len, uint16_t offset) {
    return bt_gatt_attr_read(conn, attr, buf, len, offset, attr->user_data,
                             sizeof(struct hids_report));
}

static ssize_t read_report_map(struct bt_conn *conn, const struct bt_gatt_attr *attr, void *buf,
                               uint16_t len, uint16_t offset) {
    return bt_gatt_attr_read(conn, attr, buf, len, offset, raw_hid_report_desc,
                             sizeof(raw_hid_report_desc));
}

static ssize_t read_input(struct bt_conn *conn, const struct bt_gatt_attr *attr, void *buf,
                          uint16_t len, uint16_t offset) {
    static const uint8_t zeros[REPORT_SIZE];
    return bt_gatt_attr_read(conn, attr, buf, len, offset, zeros, sizeof(zeros));
}

static ssize_t write_output(struct bt_conn *conn, const struct bt_gatt_attr *attr,
                            const void *buf, uint16_t len, uint16_t offset, uint8_t flags) {
    if (offset != 0) {
        return BT_GATT_ERR(BT_ATT_ERR_INVALID_OFFSET);
    }
    handle_report(buf, len);
    return len;
}

static ssize_t write_ctrl_point(struct bt_conn *conn, const struct bt_gatt_attr *attr,
                                const void *buf, uint16_t len, uint16_t offset, uint8_t flags) {
    if (offset + len > sizeof(ctrl_point)) {
        return BT_GATT_ERR(BT_ATT_ERR_INVALID_OFFSET);
    }
    memcpy(&ctrl_point + offset, buf, len);
    return len;
}

BT_GATT_SERVICE_DEFINE(
    cs_raw_hog_svc, BT_GATT_PRIMARY_SERVICE(BT_UUID_HIDS),
    BT_GATT_CHARACTERISTIC(BT_UUID_HIDS_INFO, BT_GATT_CHRC_READ, BT_GATT_PERM_READ, read_info, NULL,
                           (void *)&info),
    BT_GATT_CHARACTERISTIC(BT_UUID_HIDS_REPORT_MAP, BT_GATT_CHRC_READ, BT_GATT_PERM_READ_ENCRYPT,
                           read_report_map, NULL, NULL),
    /* keyboard -> host (declared for HOGP, never sent) */
    BT_GATT_CHARACTERISTIC(BT_UUID_HIDS_REPORT, BT_GATT_CHRC_READ | BT_GATT_CHRC_NOTIFY,
                           BT_GATT_PERM_READ_ENCRYPT, read_input, NULL, NULL),
    BT_GATT_CCC(NULL, BT_GATT_PERM_READ_ENCRYPT | BT_GATT_PERM_WRITE_ENCRYPT),
    BT_GATT_DESCRIPTOR(BT_UUID_HIDS_REPORT_REF, BT_GATT_PERM_READ_ENCRYPT, read_report_ref, NULL,
                       (void *)&report_input),
    /* host -> keyboard */
    BT_GATT_CHARACTERISTIC(BT_UUID_HIDS_REPORT,
                           BT_GATT_CHRC_READ | BT_GATT_CHRC_WRITE | BT_GATT_CHRC_WRITE_WITHOUT_RESP,
                           BT_GATT_PERM_READ_ENCRYPT | BT_GATT_PERM_WRITE_ENCRYPT, read_input,
                           write_output, NULL),
    BT_GATT_DESCRIPTOR(BT_UUID_HIDS_REPORT_REF, BT_GATT_PERM_READ_ENCRYPT, read_report_ref, NULL,
                       (void *)&report_output),
    BT_GATT_CHARACTERISTIC(BT_UUID_HIDS_CTRL_POINT, BT_GATT_CHRC_WRITE_WITHOUT_RESP,
                           BT_GATT_PERM_WRITE, NULL, write_ctrl_point, &ctrl_point));
#endif /* CONFIG_ZMK_BLE */
