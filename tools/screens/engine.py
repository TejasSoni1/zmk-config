"""Minimal 1-bpp portrait framebuffer that mirrors what the firmware will do.

Coordinates are portrait (x: 0..31 left->right, y: 0..127 top->bottom), exactly
what the user sees.  Every primitive here maps to one small C helper in phase 2
(draw into a 32x128 bit buffer, then copy rotated into the 128x32 LVGL canvas).
Text follows LVGL 8.3 lv_draw_label/lv_draw_letter placement rules:
  glyph_x = pen_x + ofs_x
  glyph_y = y + (line_height - base_line) - box_h - ofs_y
  pen_x  += adv_w (rounded) + letter_space
"""
from __future__ import annotations

from oled_assets import Bitmap, Font

W, H = 32, 128


class Canvas:
    def __init__(self, w=W, h=H):
        self.w, self.h = w, h
        self.px = [bytearray(w) for _ in range(h)]

    # -- pixels
    def set(self, x, y, c=1):
        if 0 <= x < self.w and 0 <= y < self.h:
            self.px[y][x] = 1 if c == 1 else (self.px[y][x] ^ 1 if c == 2 else 0)

    def get(self, x, y):
        return self.px[y][x] if 0 <= x < self.w and 0 <= y < self.h else 0

    # -- shapes (c: 1 = lit, 0 = off, 2 = xor)
    def fill(self, x, y, w, h, c=1):
        for yy in range(y, y + h):
            for xx in range(x, x + w):
                self.set(xx, yy, c)

    def hline(self, x, y, w, c=1, dash=None):
        """dash=(on, off) for dotted dividers."""
        for i in range(w):
            if dash is None or (i % (dash[0] + dash[1])) < dash[0]:
                self.set(x + i, y, c)

    def vline(self, x, y, h, c=1):
        for i in range(h):
            self.set(x, y + i, c)

    def rect(self, x, y, w, h, c=1, round_=False):
        self.hline(x + (1 if round_ else 0), y, w - (2 if round_ else 0), c)
        self.hline(x + (1 if round_ else 0), y + h - 1, w - (2 if round_ else 0), c)
        self.vline(x, y + 1, h - 2, c)
        self.vline(x + w - 1, y + 1, h - 2, c)

    def round_fill(self, x, y, w, h, c=1):
        """filled box with the 4 corner pixels knocked out (pill look)."""
        self.fill(x, y, w, h, c)
        for cx, cy in ((x, y), (x + w - 1, y), (x, y + h - 1), (x + w - 1, y + h - 1)):
            self.set(cx, cy, 0 if c == 1 else 1)

    # -- bitmaps
    def blit(self, bm, x, y, c=1, opaque=False):
        """bm: Bitmap or list-of-rows.  Lit source pixels are painted with c."""
        rows = bm.px if isinstance(bm, Bitmap) else bm
        for yy, row in enumerate(rows):
            for xx, v in enumerate(row):
                if v:
                    self.set(x + xx, y + yy, c)
                elif opaque:
                    self.set(x + xx, y + yy, 0 if c == 1 else 1)

    # -- text
    def text(self, x, y, s, font: Font, c=1, align="left", w=None, letter_space=0):
        tw = font.text_width(s, letter_space)
        if align == "right":
            x = x + w - tw
        elif align == "center":
            x = x + (w - tw) // 2
        pen = x
        for ch in s:
            g = font.glyph(ch)
            gy = y + (font.line_height - font.base_line) - g.box_h - g.ofs_y
            for yy in range(g.box_h):
                for xx in range(g.box_w):
                    if g.px[yy][xx]:
                        self.set(pen + g.ofs_x + xx, gy + yy, c)
            pen += g.adv + letter_space
        return tw

    def to_landscape(self):
        """The 128x32 buffer that goes to the SSD1306 via LVGL:
        portrait (x, y) -> landscape (127 - y, x)  (same as nice_oled rotate_canvas)."""
        out = [bytearray(self.h) for _ in range(self.w)]
        for y in range(self.h):
            for x in range(self.w):
                out[x][self.h - 1 - y] = self.px[y][x]
        return out
