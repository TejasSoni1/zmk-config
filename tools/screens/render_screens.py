"""Render pixel-exact previews of the custom Corne OLED screens.

usage: python -I tools/screens/render_screens.py [out_dir]   (default: docs/screens)

The firmware draws the same thing: tools/screens/gen_screens.py turns layout_spec.py,
pixel_fonts.py, icons.py and the vendored art into screens/generated/*.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass, field, replace
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).parent))
import layout_spec as L  # noqa: E402
from engine import Canvas  # noqa: E402
from icons import icon  # noqa: E402
from oled_assets import load_font, load_images  # noqa: E402
from pixel_fonts import S7_FONT, T5_FONT  # noqa: E402

HERE = Path(__file__).parent
ROOT = HERE / "vendor_nice_oled"
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parent.parent / "docs" / "screens"
OUT.mkdir(parents=True, exist_ok=True)

FONTS = {"f16": load_font(ROOT / "pixel_operator_mono_16.c")}
FONTS["t5"], FONTS["s7"] = T5_FONT, S7_FONT
T5, S7, F16 = FONTS["t5"], FONTS["s7"], FONTS["f16"]

_bc = load_images(ROOT / "bongo_cat_images.c", {})
BONGO = {  # stock art rotated into the user's view (50 x 26)
    "rest": _bc["bongo_cat_double_tap1_01"].rotated_ccw(),  # both paws on the desk
    "ready": _bc["bongo_cat_double_tap2_01"].rotated_ccw(),  # both paws up
    "slap_l": _bc["bongo_cat_tap1_02"].rotated_ccw(),  # left paw slaps, right up
    "slap_r": _bc["bongo_cat_tap2_02"].rotated_ccw(),  # right paw slaps, left up
}
_luna = load_images(ROOT / "luna_images.c", {})  # ZMK horizontal 32x22 frames
LUNA = {k: _luna[f"dog_{k}"] for k in
        ("sit1", "sit2", "walk1", "walk2", "run1", "run2", "bark1", "bark2", "sneak1", "sneak2")}


def divider(c: Canvas, y):
    c.hline(0, y, 32, 1, dash=L.DIVIDER_DASH)


# ------------------------------------------------------------------ widgets

def draw_battery(c: Canvas, row, pct, usb=False, missing=False, blink_on=True):
    s = L.BATT_ROW
    y = row["y"]
    c.text(s["label_x"], y, row["label"], T5)
    if missing:
        # no link to that half: no battery body, blinking 'LOST' + '--'
        if blink_on:
            c.text(s["body_x"] + 3, y, "LOST", T5)
        c.text(s["pct_x"], y, "--", T5, align="right", w=s["pct_w"])
        return
    c.rect(s["body_x"], y, s["body_w"], s["body_h"])
    c.fill(s["nub_x"], y + s["nub_dy"], 1, s["nub_h"])
    fill = 0 if pct <= 0 else max(1, round(pct * s["fill_w"] / 100))
    if not (pct < s["low_pct"] and not blink_on):
        c.fill(s["fill_x"], y + s["fill_dy"], fill, s["fill_h"])
    if usb:
        c.blit(icon("bolt"), s["bolt_x"], y)
    if not (pct < s["low_pct"] and not blink_on):
        c.text(s["pct_x"], y, f"{pct}", T5, align="right", w=s["pct_w"])


def draw_conn(c: Canvas, spec, st):
    y = spec["y"]
    if st.transport == "usb":
        c.blit(icon("usb"), spec["icon_x"], y)
        c.text(spec["text_x"], y, "USB", S7)
        return
    if st.bt_connected or st.blink_on:
        c.blit(icon("bt"), spec["icon_x"], y)
    c.text(spec["text_x"], y, L.PROFILE_NAMES[st.profile], S7)


def draw_layers(c: Canvas, spec, st):
    for i, name in enumerate(L.LAYER_NAMES):
        y = spec["y"] + i * spec["pitch"]
        active = i == st.layer
        fg = 0 if active else 1
        if active:
            c.round_fill(0, y, 32, spec["pitch"], 1)
        c.text(spec["text_x"], y + 1, name, S7, c=fg)
        if i in st.locked:
            c.blit(icon("lock"), spec["lock_x"], y + spec["lock_dy"], c=fg)


def draw_mods(c: Canvas, spec, st):
    y = spec["y"]
    for x, lab in zip(spec["cells_x"], spec["labels"]):
        held = lab in st.mods
        if held:
            c.fill(x, y, spec["cell_w"], spec["cell_h"], 1)
        c.text(x + 1, y + 1, lab, T5, c=0 if held else 1)


def draw_wpm(c: Canvas, spec, st):
    live = f"{st.wpm}"
    tw = F16.text_width(live)
    c.text(spec["live_x"], spec["live_y"], live, F16, align="right", w=spec["live_w"])
    ink_left = spec["live_x"] + spec["live_w"] - tw + 1
    if ink_left - T5.text_width(spec["label"]) >= 1:  # hide label at >= 100 WPM
        c.text(0, spec["label_y"], spec["label"], T5)
    for row in spec["rows"]:
        c.text(0, row["y"], row["label"], T5)
        c.text(0, row["y"], f"{getattr(st, 'wpm_' + row['key'])}", T5, align="right", w=33)


def draw_bongo(c: Canvas, spec, frame):
    c.blit(BONGO[frame], spec["x"], spec["y"])


def draw_link(c: Canvas, spec, st):
    y = spec["y"]
    if st.link:
        c.blit(icon("link"), spec["icon_x"], y + spec["icon_dy"])
        c.text(spec["text_x"], y + spec["text_dy"], "LINK", T5)
        return
    inv = st.blink_on
    if inv:
        c.round_fill(0, y, 32, spec["h"], 1)
    fg = 0 if inv else 1
    c.blit(icon("unlink"), spec["icon_x"], y + spec["icon_dy"], c=fg)
    c.text(spec["text_x"], y + spec["text_dy"], "LOST", T5, c=fg)


def draw_keys(c: Canvas, spec, st):
    c.text(0, spec["label_y"], spec["label"], T5)
    v = f"{st.keys}"
    if F16.text_width(v) <= 32:
        c.text(0, spec["value_y"], v, F16, align="right", w=spec["value_w"])
    else:
        c.text(0, spec["value_y"] + 2, v, S7, align="right", w=33)


def draw_clock(c: Canvas, spec, st):
    """24 h HH:MM in s7, centred; '--:--' until the PC has sent the time."""
    txt = "--:--" if st.clock is None else f"{st.clock[0]:02d}:{st.clock[1]:02d}"
    c.text(spec["x"], spec["y"], txt, S7, align="center", w=spec["w"])


def draw_luna(c: Canvas, spec, st):
    y = spec["y"] - (spec["jump_px"] if st.jump else 0)
    c.blit(LUNA[st.luna], spec["x"], y)


def draw_ground(c: Canvas, spec, st):
    on, off = spec["dash"]
    period = on + off
    for x in range(32):
        if ((x + st.ground_shift) % period) < on:
            c.set(x, spec["y"])


def draw_bubble(c: Canvas, spec, st):
    y = spec["y"]
    if st.bubble == "woof":
        # rounded bubble 23x9, text t5 at (3, y+2); tail at the dog's mouth (right side)
        c.rect(1, y, 23, 9, round_=True)
        c.text(3, y + 2, "WOOF", T5)
        for dx, dy in ((18, 9), (19, 9), (19, 10), (20, 11)):
            c.set(dx, y + dy)
        c.set(18, y + 8, 0)
    elif st.bubble == "zzz":
        # z's drift up-right from the head; st.zzz = how many are shown (1..3, cycles)
        for i, (zx, zy, ch) in enumerate(((21, y + 5, "z"), (25, y - 1, "Z"), (29, y - 8, "Z"))):
            if i < st.zzz:
                c.text(zx, zy, ch, T5)


# ------------------------------------------------------------------ states

@dataclass
class LeftState:
    layer: int = 0
    locked: set = field(default_factory=set)
    mods: set = field(default_factory=set)
    transport: str = "ble"
    profile: int = 0
    bt_connected: bool = True
    batt_l: int = 80
    batt_r: int | None = 80
    usb_l: bool = False
    wpm: int = 0
    wpm_avg: int = 0
    wpm_best: int = 0
    cat: str = "rest"
    blink_on: bool = True


@dataclass
class RightState:
    batt: int = 80
    usb: bool = False
    link: bool = True
    keys: int = 0
    clock: tuple | None = None
    luna: str = "sit1"
    jump: bool = False
    ground_shift: int = 0
    bubble: str | None = None
    zzz: int = 3
    blink_on: bool = True


def render_left(st: LeftState) -> Canvas:
    S = L.LEFT
    c = Canvas()
    draw_conn(c, S["conn"], st)
    rows = S["batt"]["rows"]
    draw_battery(c, rows[0], st.batt_l, usb=st.usb_l, blink_on=st.blink_on)
    draw_battery(c, rows[1], st.batt_r if st.batt_r is not None else 0,
                 missing=st.batt_r is None, blink_on=st.blink_on)
    for k in ("div1", "div2", "div3"):
        if k in S:
            divider(c, S[k]["y"])
    draw_layers(c, S["layers"], st)
    draw_mods(c, S["mods"], st)
    draw_wpm(c, S["wpm"], st)
    draw_bongo(c, S["bongo"], st.cat)
    return c


def render_right(st: RightState) -> Canvas:
    S = L.RIGHT
    c = Canvas()
    draw_battery(c, S["batt"]["rows"][0], st.batt, usb=st.usb, blink_on=st.blink_on)
    draw_link(c, S["link"], st)
    for k in ("div1", "div2", "div3"):
        if k in S:
            divider(c, S[k]["y"])
    draw_keys(c, S["keys"], st)
    draw_clock(c, S["clock"], st)
    draw_bubble(c, S["bubble"], st)
    draw_luna(c, S["luna"], st)
    draw_ground(c, S["ground"], st)
    return c


# ------------------------------------------------------------------ preview output

SCALE, GAP = 4, 1
LIT = (236, 242, 255)
OFF = (16, 18, 22)
GLASS = (6, 7, 9)
BEZEL = (34, 36, 42)
BG = (58, 62, 70)
LABEL = (205, 210, 220)
SUB = (150, 156, 168)


def _font(size):
    for name in ("segoeui.ttf", "arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default()


def panel(c: Canvas, grid=True):
    s = SCALE
    g = GAP if grid else 0
    pad = 6  # black glass border around the active area
    im = Image.new("RGB", (c.w * s + 2 * pad, c.h * s + 2 * pad), GLASS)
    d = ImageDraw.Draw(im)
    for y in range(c.h):
        for x in range(c.w):
            col = LIT if c.px[y][x] else OFF
            d.rectangle([pad + x * s, pad + y * s, pad + x * s + s - 1 - g, pad + y * s + s - 1 - g], fill=col)
    return im


def bezel(img, title):
    b = 14
    out = Image.new("RGB", (img.width + 2 * b, img.height + 2 * b + 22), BG)
    d = ImageDraw.Draw(out)
    d.rounded_rectangle([0, 22, out.width - 1, out.height - 1], radius=10, fill=BEZEL)
    out.paste(img, (b, 22 + b))
    d.text((out.width // 2, 10), title, fill=LABEL, font=_font(13), anchor="mm")
    return out


def side_by_side(left: Canvas, right: Canvas, caption: str, grid=True):
    a = bezel(panel(left, grid), "LEFT  (central)")
    b = bezel(panel(right, grid), "RIGHT  (peripheral)")
    gap, m = 28, 18
    W = a.width + b.width + gap + 2 * m
    Hh = max(a.height, b.height) + 2 * m + 34
    im = Image.new("RGB", (W, Hh), BG)
    d = ImageDraw.Draw(im)
    d.text((m, m - 4), caption, fill=LABEL, font=_font(15))
    im.paste(a, (m, m + 26))
    im.paste(b, (m + a.width + gap, m + 26))
    return im


def save_raw(c: Canvas, path):
    """1:1 pixel PNG (32x128, white = lit) for exact inspection / C round-trip tests."""
    im = Image.new("1", (c.w, c.h))
    im.putdata([c.px[y][x] for y in range(c.h) for x in range(c.w)])
    im.save(path)


# ------------------------------------------------------------------ scenarios

STATES = {
    "a_idle_base": ("(a) idle on BASE, BT profile PC, both batteries ~80%",
                    LeftState(batt_l=82, batt_r=79, wpm=0, wpm_avg=0, wpm_best=98, cat="rest"),
                    RightState(batt=79, keys=4821, luna="sit1", clock=(9, 41))),
    "b_typing_fast": ("(b) typing fast on BASE: 85 WPM, avg 70, best 98, paw mid-slap",
                      LeftState(batt_l=81, batt_r=78, wpm=85, wpm_avg=70, wpm_best=98, cat="slap_l"),
                      RightState(batt=78, keys=5307, luna="run1", ground_shift=2, clock=(9, 44))),
    "c_nav_locked_ctrl": ("(c) NAV locked + Ctrl held",
                          LeftState(layer=1, locked={1}, mods={"C"}, batt_l=80, batt_r=79, wpm=12,
                                    wpm_avg=31, wpm_best=98, cat="ready"),
                          RightState(batt=79, keys=5342, luna="sneak1", clock=(9, 46))),
    "d_usb_charging_rlow": ("(d) USB connected / charging, right battery low (15%)",
                            LeftState(transport="usb", usb_l=True, batt_l=64, batt_r=15, wpm=42,
                                      wpm_avg=38, wpm_best=98, cat="slap_r"),
                            RightState(batt=15, keys=6120, luna="walk1", clock=(14, 3))),
    "e_link_lost": ("(e) right half link lost",
                    LeftState(batt_l=77, batt_r=None, wpm=0, wpm_avg=0, wpm_best=98, cat="rest"),
                    RightState(batt=76, link=False, keys=6120, luna="sit2", clock=(14, 10))),
}


def main():
    for key, (cap, ls, rs) in STATES.items():
        lc, rc = render_left(ls), render_right(rs)
        side_by_side(lc, rc, cap).save(OUT / f"{key}.png")
        print("wrote", key)
    overview()
    edge_cases()
    make_gifs()


def strip(pairs, title):
    """Row of (caption, canvas) panels in one image."""
    panels = [bezel(panel(c), cap) for cap, c in pairs]
    m, gap = 16, 12
    W = sum(p.width for p in panels) + gap * (len(panels) - 1) + 2 * m
    Hh = max(p.height for p in panels) + 2 * m + 30
    im = Image.new("RGB", (W, Hh), BG)
    ImageDraw.Draw(im).text((m, m - 4), title, fill=LABEL, font=_font(15))
    x = m
    for p in panels:
        im.paste(p, (x, m + 26))
        x += p.width + gap
    return im


def overview():
    pairs = []
    for key, (cap, ls, rs) in STATES.items():
        tag = key[0]
        pairs += [(f"({tag}) L", render_left(ls)), (f"({tag}) R", render_right(rs))]
    strip(pairs, "All five states, left / right pairs (4x, 1 px pixel gap)").save(OUT / "all_states.png")
    print("wrote all_states")


def edge_cases():
    pairs = [
        ("BT not connected", render_left(LeftState(profile=2, bt_connected=False, blink_on=True,
                                                   wpm=0, wpm_avg=0, wpm_best=98))),
        ("blink off phase", render_left(LeftState(profile=2, bt_connected=False, blink_on=False,
                                                  wpm=0, wpm_avg=0, wpm_best=98))),
        ("104 WPM, FUN held, all mods", render_left(LeftState(layer=4, mods={"C", "S", "A", "G"}, profile=1,
                                                              wpm=104, wpm_avg=88, wpm_best=112,
                                                              cat="slap_r", batt_l=100, batt_r=100))),
        ("NUM locked", render_left(LeftState(layer=3, locked={3}, wpm=0, wpm_avg=0, wpm_best=98, cat="rest"))),
        ("5-digit keys", render_right(RightState(keys=12345, clock=(21, 7), luna="walk2"))),
        ("sleep (idle)", render_right(RightState(keys=6120, luna="sit1", bubble="zzz", zzz=3))),
        ("bark", render_right(RightState(keys=6121, luna="bark2", bubble="woof"))),
        ("charging 100", render_right(RightState(batt=100, usb=True, keys=6121, luna="sit2"))),
    ]
    strip(pairs, "Edge cases: blink phases, >=100 WPM (label hides), long names, 5-digit counter, "
                 "sleep / bark, charging").save(OUT / "f_edge_cases.png")
    print("wrote edge cases")


def make_gifs():
    # ---- left: bongo slaps per key press -----------------------------------
    # timeline (ms): idle rest -> 8 key presses at ~110 ms (alternate paws, 60 ms
    # slap then 'ready' until next key) -> pause -> ready -> rest after 1.5 s.
    frames, durs = [], []
    base = LeftState(batt_l=82, batt_r=79, wpm=0, wpm_avg=0, wpm_best=98)

    def addl(st, ms):
        frames.append(panel_only(render_left(st)))
        durs.append(ms)

    addl(replace(base, cat="rest"), 900)
    wpm_seq = [0, 0, 18, 34, 48, 61, 72, 80, 85, 88, 90, 91]
    paw = "slap_l"
    for i in range(12):
        w = wpm_seq[i]
        st = replace(base, cat=paw, wpm=w, wpm_avg=max(0, w - 12), wpm_best=98)
        addl(st, 70)
        addl(replace(st, cat="ready"), 50)
        paw = "slap_r" if paw == "slap_l" else "slap_l"
    addl(replace(base, cat="ready", wpm=91, wpm_avg=79), 1500)
    addl(replace(base, cat="rest", wpm=60, wpm_avg=76), 1200)
    save_gif(frames, durs, OUT / "left_bongo.gif")

    # ---- right: Luna sit -> walk -> run -> bark ------------------------------
    frames, durs = [], []
    rb = RightState(batt=79, keys=4821)

    def addr(st, ms):
        frames.append(panel_only(render_right(st)))
        durs.append(ms)

    k = 4821
    for i in range(4):  # sit (idle), slow breathing 2 frames
        addr(replace(rb, luna=f"sit{i % 2 + 1}", keys=k), 500)
    shift = 0
    for i in range(8):  # walk (typing slowly)
        k += 1
        shift += 1
        addr(replace(rb, luna=f"walk{i % 2 + 1}", keys=k, ground_shift=shift), 200)
    for i in range(12):  # run (typing fast)
        k += 2
        shift += 2
        addr(replace(rb, luna=f"run{i % 2 + 1}", keys=k, ground_shift=shift), 120)
    addr(replace(rb, luna="sit1", keys=k), 300)
    for i in range(4):  # Enter tapped -> bark
        addr(replace(rb, luna=f"bark{i % 2 + 1}", keys=k + 1, bubble="woof"), 180)
    addr(replace(rb, luna="sit1", keys=k + 1), 500)
    for i in range(4):  # Enter held (FUN layer) -> sneak
        addr(replace(rb, luna=f"sneak{i % 2 + 1}", keys=k + 1), 250)
    addr(replace(rb, luna="sit1", keys=k + 1), 300)
    addr(replace(rb, luna="walk1", keys=k + 2, jump=True), 160)  # jump on a key after idle
    addr(replace(rb, luna="sit1", keys=k + 2), 600)
    for i in range(6):  # long idle (ZMK activity IDLE) -> sleep: sit + z's appearing one by one
        addr(replace(rb, luna="sit1", keys=k + 2, bubble="zzz", zzz=i % 3 + 1), 700)
    save_gif(frames, durs, OUT / "right_luna.gif")


def panel_only(c: Canvas):
    return bezel(panel(c), "")


def save_gif(frames, durs, path):
    frames[0].save(path, save_all=True, append_images=frames[1:], duration=durs, loop=0, optimize=False,
                   disposal=1)
    print("wrote", path.name, len(frames), "frames")


if __name__ == "__main__":
    main()
