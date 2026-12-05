/*
 * SPDX-License-Identifier: MIT
 */
#include <zephyr/kernel.h>

#include "cs_clock.h"

static struct k_spinlock lock;
static bool valid;
static int64_t base_ms;
static uint32_t base_s;

void cs_clock_set(uint32_t seconds_of_day) {
    k_spinlock_key_t k = k_spin_lock(&lock);
    base_ms = k_uptime_get();
    base_s = seconds_of_day % 86400;
    valid = true;
    k_spin_unlock(&lock, k);
    cs_clock_changed();
}

bool cs_clock_seconds(uint32_t *seconds_of_day) {
    k_spinlock_key_t k = k_spin_lock(&lock);
    bool ok = valid;
    uint32_t s = (base_s + (uint32_t)((k_uptime_get() - base_ms) / 1000)) % 86400;
    k_spin_unlock(&lock, k);
    if (ok) {
        *seconds_of_day = s;
    }
    return ok;
}

bool cs_clock_get(int *hours, int *minutes) {
    uint32_t s;
    if (!cs_clock_seconds(&s)) {
        return false;
    }
    *hours = s / 3600;
    *minutes = (s / 60) % 60;
    return true;
}
