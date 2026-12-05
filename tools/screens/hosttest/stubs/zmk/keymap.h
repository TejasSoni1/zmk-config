#pragma once
#include <stdbool.h>
#include <stdint.h>
typedef uint8_t zmk_keymap_layer_id_t;
typedef uint8_t zmk_keymap_layer_index_t;
#define ZMK_KEYMAP_LAYER_ID_INVAL UINT8_MAX
extern uint32_t stub_layers;
static inline zmk_keymap_layer_id_t zmk_keymap_layer_index_to_id(zmk_keymap_layer_index_t i) { return i; }
static inline bool zmk_keymap_layer_active(zmk_keymap_layer_id_t id) { return id == 0 || (stub_layers & (1u << id)); }
static inline zmk_keymap_layer_index_t zmk_keymap_highest_layer_active(void) { for (int i = 31; i > 0; i--) if (stub_layers & (1u << i)) return i; return 0; }
static inline const char *zmk_keymap_layer_name(zmk_keymap_layer_id_t id) { static const char *n[] = {"Base", "Nav", "Sym", "Num", "Fun"}; return id < 5 ? n[id] : 0; }
