#pragma once
#include <stdbool.h>
#define NRF_POWER_HAS_USBREG 1
#define NRF_POWER 0
extern bool stub_vbus;
static inline bool nrf_power_usbregstatus_vbusdet_get(int p) { (void)p; return stub_vbus; }
