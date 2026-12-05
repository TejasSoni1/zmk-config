#pragma once
#include <stdbool.h>
#include <stdint.h>
#include <zmk/event_manager.h>
struct zmk_keycode_state_changed { uint16_t usage_page; uint32_t keycode; uint8_t implicit_modifiers, explicit_modifiers; bool state; int64_t timestamp; };
static inline const struct zmk_keycode_state_changed *as_zmk_keycode_state_changed(const zmk_event_t *e) { return (const void *)e; }
