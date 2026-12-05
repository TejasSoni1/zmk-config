#pragma once
#include <stdbool.h>
extern bool stub_bt_connected;
static inline bool zmk_ble_active_profile_is_connected(void) { return stub_bt_connected; }
