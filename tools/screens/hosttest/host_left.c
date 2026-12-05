/* Host test: draw the left screen for the preview states and dump PBMs. */
#include "../../../screens/src/cs_left.c"

void host_dump(const char *path);

static void scene(const char *name, int layer, uint8_t lock_mask, uint8_t mods, bool usb_transport,
                  int profile, bool bt_conn, int bl, bool usb_l, int br, int live, int avg, int best,
                  enum cat_frame c, bool blink) {
    char path[128];
    stub_layers = layer ? (1u << layer) : 0;
    locked = lock_mask;
    stub_mods = mods;
    stub_ep.transport = usb_transport ? ZMK_TRANSPORT_USB : ZMK_TRANSPORT_BLE;
    stub_ep.ble.profile_index = profile;
    stub_bt_connected = bt_conn;
    stub_batt = bl;
    stub_usb = usb_l;
    stub_batt_r = br;
    wpm_live = live; wpm_avg = avg; wpm_best = best;
    cat = c;
    cs_fb_clear();
    cs_role_draw(false, blink);
    snprintf(path, sizeof(path), "%s/%s_left.pbm", OUTDIR, name);
    host_dump(path);
}

int main(void) {
    scene("a_idle_base", 0, 0, 0, false, 0, true, 82, false, 79, 0, 0, 98, CAT_REST, true);
    scene("b_typing_fast", 0, 0, 0, false, 0, true, 81, false, 78, 85, 70, 98, CAT_SLAP_L, true);
    scene("c_nav_locked_ctrl", 1, BIT(1), MOD_LCTL, false, 0, true, 80, false, 79, 12, 31, 98, CAT_READY, true);
    scene("d_usb_charging_rlow", 0, 0, 0, true, 0, true, 64, true, 15, 42, 38, 98, CAT_SLAP_R, true);
    scene("e_link_lost", 0, 0, 0, false, 0, true, 77, false, 0, 0, 0, 98, CAT_REST, true);
    scene("x_bt_blink_off", 0, 0, 0, false, 2, false, 80, false, 80, 0, 0, 98, CAT_REST, false);
    scene("x_104_all_mods", 4, 0, MOD_LCTL | MOD_LSFT | MOD_LALT | MOD_LGUI, false, 1, true, 100, false, 100, 104, 88, 112, CAT_SLAP_R, true);
    return 0;
}
