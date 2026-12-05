/* Host-test stand-ins for the few Zephyr APIs the screen code uses. */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define BIT(n) (1UL << (n))
#define MIN(a, b) ((a) < (b) ? (a) : (b))
#define MAX(a, b) ((a) > (b) ? (a) : (b))
#define CLAMP(v, lo, hi) MIN(MAX(v, lo), hi)
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))

#define _XXXX1 _YYYY,
#define IS_ENABLED(config_macro) Z_IS_ENABLED1(config_macro)
#define Z_IS_ENABLED1(config_macro) Z_IS_ENABLED2(_XXXX##config_macro)
#define Z_IS_ENABLED2(one_or_two_args) Z_IS_ENABLED3(one_or_two_args 1, 0)
#define Z_IS_ENABLED3(ignore_this, val, ...) val

struct k_spinlock { int unused; };
typedef int k_spinlock_key_t;
static inline k_spinlock_key_t k_spin_lock(struct k_spinlock *l) { (void)l; return 0; }
static inline void k_spin_unlock(struct k_spinlock *l, k_spinlock_key_t k) { (void)l; (void)k; }

typedef long atomic_t;
static inline long atomic_set(atomic_t *a, long v) { long o = *a; *a = v; return o; }
static inline long atomic_get(const atomic_t *a) { return *a; }
static inline long atomic_inc(atomic_t *a) { return (*a)++; }

typedef int k_timeout_t;
#define K_MSEC(ms) ((int)(ms))
#define K_SECONDS(s) ((int)(s) * 1000)
#define K_NO_WAIT 0
struct k_work;
typedef void (*k_work_handler_t)(struct k_work *);
struct k_work { k_work_handler_t fn; };
struct k_work_delayable { struct k_work work; };
struct k_work_q { int unused; };
#define K_WORK_DEFINE(name, f) struct k_work name = {f}
#define K_WORK_DELAYABLE_DEFINE(name, f) struct k_work_delayable name = {{f}}
static inline int k_work_submit_to_queue(struct k_work_q *q, struct k_work *w) { (void)q; (void)w; return 0; }
static inline int k_work_schedule_for_queue(struct k_work_q *q, struct k_work_delayable *w, k_timeout_t t) { (void)q; (void)w; (void)t; return 0; }
static inline int k_work_reschedule_for_queue(struct k_work_q *q, struct k_work_delayable *w, k_timeout_t t) { (void)q; (void)w; (void)t; return 0; }
static inline int k_work_cancel_delayable(struct k_work_delayable *w) { (void)w; return 0; }
static inline bool k_work_delayable_is_pending(const struct k_work_delayable *w) { (void)w; return false; }

extern int64_t stub_now;
static inline int64_t k_uptime_get(void) { return stub_now; }
