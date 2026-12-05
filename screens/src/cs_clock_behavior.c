/*
 * `cs_clock` behavior: param1 = seconds since local midnight, param2 = weekday.
 * Global locality, so when the left half invokes it (cs_raw_hid.c) ZMK runs it on
 * both halves over the existing split link. Not meant for keymap bindings.
 *
 * SPDX-License-Identifier: MIT
 */
#define DT_DRV_COMPAT corne_behavior_clock

#include <zephyr/device.h>
#include <drivers/behavior.h>
#include <zmk/behavior.h>

#include "cs_clock.h"

/* The node lives in config/corne.keymap; its binding in dts/bindings (module dts_root).
 * Without it the right half's clock could never be set, so fail the build instead. */
BUILD_ASSERT(DT_HAS_COMPAT_STATUS_OKAY(DT_DRV_COMPAT),
             "cs_clock behavior node (compatible corne,behavior-clock) missing from the keymap");

#if DT_HAS_COMPAT_STATUS_OKAY(DT_DRV_COMPAT)

static int on_pressed(struct zmk_behavior_binding *binding,
                      struct zmk_behavior_binding_event event) {
    if (binding->param1 < 86400) {
        cs_clock_set(binding->param1);
    }
    return ZMK_BEHAVIOR_OPAQUE;
}

static int on_released(struct zmk_behavior_binding *binding,
                       struct zmk_behavior_binding_event event) {
    return ZMK_BEHAVIOR_OPAQUE;
}

static const struct behavior_driver_api cs_clock_api = {
    .binding_pressed = on_pressed,
    .binding_released = on_released,
    .locality = BEHAVIOR_LOCALITY_GLOBAL,
#if IS_ENABLED(CONFIG_ZMK_BEHAVIOR_METADATA)
    .get_parameter_metadata = zmk_behavior_get_empty_param_metadata,
#endif
};

#define CS_CLOCK_INST(n)                                                                           \
    BEHAVIOR_DT_INST_DEFINE(n, NULL, NULL, NULL, NULL, POST_KERNEL,                                \
                            CONFIG_KERNEL_INIT_PRIORITY_DEFAULT, &cs_clock_api);

DT_INST_FOREACH_STATUS_OKAY(CS_CLOCK_INST)

#endif
