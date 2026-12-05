/* Host test: draw the right screen for the preview states and dump PBMs. */
#include "../../../screens/src/cs_right.c"

void host_dump(const char *path);

static void scene(const char *name, int b, bool vbus, bool link, uint32_t k, enum luna_mode m, int fr,
                  int shift, int hh, int mm, bool sleep_scene) {
    char path[128];
    stub_batt = b;
    stub_vbus = vbus;
    stub_link = link;
    keys = k;
    mode = m;
    frame = fr;
    ground_shift = shift;
    if (hh >= 0) {
        cs_clock_set(hh * 3600 + mm * 60);
    }
    cs_fb_clear();
    cs_role_draw(sleep_scene, true);
    snprintf(path, sizeof(path), "%s/%s_right.pbm", OUTDIR, name);
    host_dump(path);
}

int main(void) {
    scene("a_idle_base", 79, false, true, 4821, L_SIT, 0, 0, 9, 41, false);
    scene("b_typing_fast", 78, false, true, 5307, L_RUN, 0, 2, 9, 44, false);
    scene("c_nav_locked_ctrl", 79, false, true, 5342, L_SNEAK, 0, 0, 9, 46, false);
    scene("d_usb_charging_rlow", 15, false, true, 6120, L_WALK, 0, 0, 14, 3, false);
    scene("e_link_lost", 76, false, false, 6120, L_SIT, 1, 0, 14, 10, false);
    scene("x_bark", 80, false, true, 6121, L_BARK, 1, 0, 14, 10, false);
    scene("x_sleep", 80, false, true, 6120, L_SIT, 0, 0, 14, 10, true);
    scene("x_charging_12345", 100, true, true, 12345, L_WALK, 1, 0, 21, 7, false);
    return 0;
}
