"""Compile the firmware's screen drawing code on the PC and compare it pixel for pixel
with the Python previews.

    uv run --no-project --with pillow --with ziglang python -I tools/screens/hosttest/run_hosttest.py

Needs no Zephyr: tools/screens/hosttest/stubs stands in for the ZMK/Zephyr APIs, and the
role files (screens/src/cs_left.c, cs_right.c) are compiled as they are.
"""
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).parent
REPO = HERE.parent.parent.parent
SRC = REPO / "screens" / "src"
GEN = REPO / "screens" / "generated"
TMP = Path(tempfile.mkdtemp(prefix="cs_hosttest_"))

sys.argv = [sys.argv[0], str(TMP / "py")]
sys.path.insert(0, str(HERE.parent))
import render_screens as R  # noqa: E402

DEFINES = ["-DCONFIG_ZMK_BLE=1", "-DCONFIG_ZMK_USB=1", "-DCONFIG_ZMK_SPLIT_BLE_CENTRAL_BATTERY_LEVEL_FETCHING=1",
           "-DCONFIG_SOC_SERIES_NRF52X=1", "-DCONFIG_CORNE_SCREENS_BARK_POSITION=39",
           "-DCONFIG_CORNE_SCREENS_TAP_MS=200", "-DCONFIG_CORNE_SCREENS_RUN_KEYS=6", "-DCONFIG_ZMK_SPLIT=1"]
COMMON = [SRC / "cs_fb.c", SRC / "cs_widgets.c", SRC / "cs_clock.c", GEN / "cs_assets.c", HERE / "host_common.c"]


def build_and_run(main):
    exe = TMP / (main.stem + ".exe")
    cmd = [sys.executable, "-m", "ziglang", "cc", "-std=gnu11", "-Wall", "-Wno-unused-function",
           "-Wno-unused-variable", "-I", str(HERE / "stubs"), "-I", str(SRC), "-I", str(GEN),
           f'-DOUTDIR="{TMP.as_posix()}"', *DEFINES, "-o", str(exe), str(main), *map(str, COMMON)]
    subprocess.run(cmd, check=True)
    subprocess.run([str(exe)], check=True)


def read_pbm(p):
    lines = p.read_text().split()
    w, h = int(lines[1]), int(lines[2])
    rows = lines[3:3 + h]
    return [[int(ch) for ch in r] for r in rows]


def main():
    build_and_run(HERE / "host_left.c")
    build_and_run(HERE / "host_right.c")
    LS, RS = R.LeftState, R.RightState
    py = {k: (R.render_left(ls), R.render_right(rs)) for k, (_, ls, rs) in R.STATES.items()}
    extra_left = {
        "x_bt_blink_off": LS(profile=2, bt_connected=False, blink_on=False, batt_l=80, batt_r=80, wpm_best=98),
        "x_104_all_mods": LS(layer=4, mods={"C", "S", "A", "G"}, profile=1, wpm=104, wpm_avg=88, wpm_best=112,
                             cat="slap_r", batt_l=100, batt_r=100),
    }
    extra_right = {
        "x_bark": RS(batt=80, keys=6121, luna="bark2", bubble="woof", clock=(14, 10)),
        "x_sleep": RS(batt=80, keys=6120, luna="sit1", bubble="zzz", zzz=3, clock=(14, 10)),
        "x_charging_12345": RS(batt=100, usb=True, keys=12345, luna="walk2", clock=(21, 7)),
    }
    cases = [(f"{k}_left", v[0]) for k, v in py.items()] + [(f"{k}_right", v[1]) for k, v in py.items()]
    cases += [(f"{k}_left", R.render_left(s)) for k, s in extra_left.items()]
    cases += [(f"{k}_right", R.render_right(s)) for k, s in extra_right.items()]
    bad = 0
    for name, canvas in cases:
        c = read_pbm(TMP / f"{name}.pbm")
        diff = [(x, y) for y in range(128) for x in range(32) if c[y][x] != canvas.px[y][x]]
        print(f"{name:32s} {'OK' if not diff else f'{len(diff)} px differ, first {diff[:6]}'}")
        bad += bool(diff)
    print("ALL MATCH" if not bad else f"{bad} MISMATCHES")
    sys.exit(1 if bad else 0)


main()
