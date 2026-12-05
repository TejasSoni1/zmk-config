#pragma once
#include <stddef.h>
typedef struct { int unused; } zmk_event_t;
#define ZMK_EV_EVENT_BUBBLE 0
#define ZMK_LISTENER(mod, cb) extern int stub_listener_##mod
#define ZMK_SUBSCRIPTION(mod, ev) extern int stub_sub_##mod##ev
