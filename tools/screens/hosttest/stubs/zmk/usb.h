#pragma once
#include <stdbool.h>
extern bool stub_usb;
static inline bool zmk_usb_is_powered(void) { return stub_usb; }
