#pragma once
enum zmk_transport { ZMK_TRANSPORT_USB, ZMK_TRANSPORT_BLE };
struct zmk_endpoint_instance { enum zmk_transport transport; union { struct { int x; } usb; struct { int profile_index; } ble; }; };
extern struct zmk_endpoint_instance stub_ep;
static inline struct zmk_endpoint_instance zmk_endpoints_selected(void) { return stub_ep; }
