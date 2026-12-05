"""Layout spec for both screens (portrait 32 x 128, origin top-left, as seen by the user).

All numbers are meant to be copied 1:1 into a C header in phase 2.

Fonts:
  t5  custom 3x5 (M/W 5, N 4 wide), adv = w+1, draw y == ink top, ink 5 rows
  s7  custom 5x7 monospace adv 6,   draw y == ink top, ink 7 rows
  f16 pixel_operator_mono_16 (from zmk-nice-oled, native size): adv 8, digit ink x+1..x+5,
      ink rows y+2..y+10 (9 rows)
Text 'right' alignment: the field [x, x+w) contains whole advances, so for
t5/s7 the last ink column is x+w-2; for f16 it is x+w-3.
"""

LAYER_NAMES = ["BASE", "NAV", "SYM", "NUM", "FUN"]  # keymap display-name, uppercased
PROFILE_NAMES = ["PC", "MAC", "TPAD"]  # BT profiles 0/1/2 (user: PC / Mac / ThinkPad)

DIVIDER_DASH = (1, 1)  # dotted 1-on/1-off thin divider

# shared battery-row component (t5): label | 11x5 body + 1x3 nub | bolt | pct
BATT_ROW = {
    "label_x": 0,          # 'L' / 'R' (t5, ink 3x5 at x 0..2)
    "body_x": 4, "body_w": 10, "body_h": 5,   # outline x 4..13, rows y..y+4
    "nub_x": 14, "nub_dy": 1, "nub_h": 3,     # x 14, rows y+1..y+3
    "fill_x": 5, "fill_dy": 1, "fill_w": 8, "fill_h": 3,  # inner fill x 5..12, 8 px = 100 %
    "bolt_x": 16,          # 3x5 bolt when USB power present (x 16..18)
    "pct_x": 0, "pct_w": 33,  # right aligned -> last ink column x = 31 ('100' = x 21..31)
    "low_pct": 20,         # below: fill + number blink 1 Hz
}

LEFT = {
    # ---- header ------------------------------------------------------------
    # BT rune / USB plug icon 5x7 at (0,0); profile name s7 at x=7 (ink rows 0..6)
    # BT profile not connected -> icon blinks 2 Hz;  USB -> plug + 'USB'
    "conn": {"y": 0, "icon_x": 0, "text_x": 7},
    "batt": {"rows": [{"y": 8, "label": "L"}, {"y": 14, "label": "R"}]},  # ink rows 8..12, 14..18
    "div1": {"y": 20},
    # ---- layers: 5 rows, pitch 9, s7 text ink y+1..y+7 at x=3 ----------------
    # active row = inverted 32x9 box (corner pixels cleared); lock 5x6 at x=26, rows y+2..y+7
    "layers": {"y": 22, "pitch": 9, "text_x": 3, "lock_x": 26, "lock_dy": 2},  # rows 22..66
    # ---- modifiers: 4 cells 5x7, t5 letter at +1,+1; held = inverted cell --------
    "mods": {"y": 69, "cells_x": [0, 9, 18, 27], "cell_w": 5, "cell_h": 7,
             "labels": ["C", "S", "A", "G"]},                                 # rows 69..75
    # ---- WPM: live f16 (ink rows 79..87) right-aligned so the last ink column is x=31;
    # 'WPM' t5 bottom-aligned (ink 83..87), hidden at >= 100 WPM; AVG / TOP rows t5 --------
    "wpm": {"live_y": 77, "live_x": 0, "live_w": 34, "label": "WPM", "label_y": 83,
            "rows": [{"y": 90, "label": "AVG", "key": "avg"},
                     {"y": 96, "label": "TOP", "key": "best"}]},              # ink 90..94, 96..100
    # ---- bongo cat: stock 26x50 art rotated to the user's view (50x26) ---------
    # drawn at x=-9 -> art columns 9..40 visible (same crop nice_oled shows today);
    # art rows 1..24 land on y 104..127
    "bongo": {"x": -9, "y": 103},
}

RIGHT = {
    # link to the left half: chain 9x5 at (1,2) + 'LINK' t5 at (13,2) (ink rows 2..6);
    # lost = inverted 32x9 band (rows 0..8) with broken chain + 'LOST', blinking 1 Hz
    "link": {"y": 0, "icon_x": 1, "icon_dy": 2, "text_x": 13, "text_dy": 2, "h": 9},
    "batt": {"rows": [{"y": 11, "label": "R"}]},                              # ink rows 11..15
    "div1": {"y": 18},
    # ---- stage: rows 20..88 -------------------------------------------------
    # speech bubble (bark, 23x9 at (1,53) + tail to y 64) / zzz (sleep) above Luna's head
    "bubble": {"y": 53},
    # Luna 32x22 frames at y 66..87 (feet on the ground line); jump lifts 4 px
    "luna": {"x": 0, "y": 66, "jump_px": 4},
    "ground": {"y": 88, "dash": (3, 2)},  # dashed; scrolls left while walking / running
    # ---- stats --------------------------------------------------------------
    # right-hand key presses this session: label t5 + value f16 (ink 102..110), s7 if > 4 digits
    "keys": {"label_y": 95, "label": "KEYS", "value_y": 100, "value_w": 34},
    # 24 h clock HH:MM in s7, centred in [x, x+w) -> ink x 1..29, rows 114..120; '--:--' until synced
    "clock": {"y": 114, "x": 1, "w": 30},
}
