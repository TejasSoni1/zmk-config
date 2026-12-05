/* Shared stand-ins for host tests: stub state + cs_screen.c entry points. */
#include <stdio.h>
#include <zephyr/kernel.h>
#include <zmk/endpoints.h>
#include "cs_fb.h"

int64_t stub_now = 1000000;
bool stub_bt_connected = true, stub_usb, stub_link = true, stub_vbus;
uint8_t stub_batt = 80, stub_batt_r = 80, stub_mods;
uint32_t stub_layers;
struct zmk_endpoint_instance stub_ep = {.transport = ZMK_TRANSPORT_BLE};

static struct k_work_q q;
static bool sleeping_flag;
struct k_work_q *cs_work_q(void) { return &q; }
bool cs_sleeping(void) { return sleeping_flag; }
void cs_request_redraw(void) {}
void cs_clock_changed(void) {}

/* write the framebuffer as a plain PBM (1 = lit) */
void host_dump(const char *path) {
    FILE *f = fopen(path, "w");
    fprintf(f, "P1\n%d %d\n", CS_W, CS_H);
    for (int y = 0; y < CS_H; y++) {
        for (int x = 0; x < CS_W; x++) {
            fputc(cs_get(x, y) ? '1' : '0', f);
        }
        fputc('\n', f);
    }
    fclose(f);
}
