"""Data-only parsers for the zmk-nice-oled C sources (LVGL fonts + 1-bit images).

Nothing from the module is executed: the C files are read as text, a tiny
preprocessor resolves #if/#ifdef/#else/#endif against an explicit macro table,
and hex bytes are extracted.  Pixel convention used everywhere here: 1 = lit
OLED pixel (LVGL "black"/palette idx 1 on SSD1306 under Zephyr MONO10), 0 = off.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path

# ---------------------------------------------------------------- preprocessor


def preprocess(text: str, macros: dict[str, int]) -> str:
    """Resolve conditional blocks.  Unknown macros evaluate to 0."""
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
    text = re.sub(r"//[^\n]*", "", text)
    out, stack = [], []  # stack of (parent_active, this_branch_taken, active)

    def active():
        return all(s[2] for s in stack)

    def evaluate(expr: str) -> bool:
        expr = expr.strip()
        expr = re.sub(r"IS_ENABLED\((\w+)\)", r"\1", expr)
        expr = re.sub(r"defined\s*\(?\s*(\w+)\s*\)?", lambda m: "1" if m.group(1) in macros else "0", expr)
        toks = re.findall(r"\w+|&&|\|\||!|\(|\)|==|!=", expr)
        py = []
        for t in toks:
            if t == "&&":
                py.append(" and ")
            elif t == "||":
                py.append(" or ")
            elif t == "!":
                py.append(" not ")
            elif t in ("(", ")", "==", "!="):
                py.append(t)
            elif t.isdigit():
                py.append(t)
            else:
                py.append(str(int(macros.get(t, 0))))
        return bool(eval("".join(py), {"__builtins__": {}}, {}))  # only digits/ops

    for line in text.splitlines():
        s = line.strip()
        m = re.match(r"#\s*(ifdef|ifndef|if|elif|else|endif)\b(.*)", s)
        if not m:
            if active():
                out.append(line)
            continue
        kw, rest = m.group(1), m.group(2)
        if kw in ("if", "ifdef", "ifndef"):
            if kw == "ifdef":
                cond = rest.strip() in macros
            elif kw == "ifndef":
                cond = rest.strip() not in macros
            else:
                cond = evaluate(rest)
            stack.append([active(), cond, cond])
        elif kw == "elif":
            top = stack[-1]
            cond = (not top[1]) and evaluate(rest)
            top[2] = cond
            top[1] = top[1] or cond
        elif kw == "else":
            top = stack[-1]
            top[2] = not top[1]
            top[1] = True
        elif kw == "endif":
            stack.pop()
    return "\n".join(out)


# ---------------------------------------------------------------- images


@dataclass
class Bitmap:
    name: str
    w: int
    h: int
    px: list  # list of rows, each a list of 0/1 (1 = lit)

    def rotated_ccw(self) -> "Bitmap":
        # new[r][c] = old[c][w-1-r]
        px = [[self.px[c][self.w - 1 - r] for c in range(self.h)] for r in range(self.w)]
        return Bitmap(self.name + "_ccw", self.h, self.w, px)

    def rotated_cw(self) -> "Bitmap":
        px = [[self.px[self.h - 1 - c][r] for c in range(self.h)] for r in range(self.w)]
        return Bitmap(self.name + "_cw", self.h, self.w, px)

    def crop(self, x0, y0, w, h, name=None) -> "Bitmap":
        px = [[self.px[y][x] if 0 <= y < self.h and 0 <= x < self.w else 0
               for x in range(x0, x0 + w)] for y in range(y0, y0 + h)]
        return Bitmap(name or self.name, w, h, px)

    def bbox(self):
        ys = [y for y in range(self.h) if any(self.px[y])]
        xs = [x for x in range(self.w) if any(self.px[y][x] for y in range(self.h))]
        return (min(xs), min(ys), max(xs), max(ys)) if xs else None


ARR_RE = re.compile(r"uint8_t\s+(\w+)\s*\[\s*\]\s*=\s*\{(.*?)\};", re.S)
DSC_RE = re.compile(r"lv_img_dsc_t\s+(\w+)\s*=\s*\{(.*?)\};", re.S)


def _hex(body):
    return [int(h, 16) for h in re.findall(r"0x([0-9a-fA-F]{1,2})\b", body)]


def decode_indexed_1bit(name, w, h, data) -> Bitmap:
    """LV_IMG_CF_INDEXED_1BIT: 2x4-byte palette, then rows padded to whole bytes, MSB first."""
    pal, pix = data[:8], data[8:]
    # palette entry is B,G,R,A.  Lit (on SSD1306) == black entry.
    idx1_black = pal[4:7] == [0, 0, 0]
    stride = math.ceil(w / 8)
    rows = []
    for y in range(h):
        row = []
        for x in range(w):
            i = y * stride + x // 8
            bit = 1 if i < len(pix) and pix[i] & (0x80 >> (x % 8)) else 0
            row.append(bit if idx1_black else 1 - bit)
        rows.append(row)
    return Bitmap(name, w, h, rows)


def decode_qmk_pages(name, w, h, data) -> Bitmap:
    """QMK oled_write_raw page format: h/8 pages, each w column bytes, LSB = top pixel."""
    rows = [[0] * w for _ in range(h)]
    for p in range(h // 8):
        for x in range(w):
            b = data[p * w + x]
            for bit in range(8):
                if b >> bit & 1:
                    rows[p * 8 + bit][x] = 1
    return Bitmap(name, w, h, rows)


def load_images(path: Path, macros=None) -> dict[str, Bitmap]:
    macros = dict(macros or {})
    text = preprocess(path.read_text(errors="replace"), macros)
    arrays = {n: _hex(b) for n, b in ARR_RE.findall(text)}
    out = {}
    for name, body in DSC_RE.findall(text):
        if "INDEXED_1BIT" not in body:
            continue
        w = int(re.search(r"header\.w\s*=\s*(\d+)", body).group(1))
        h = int(re.search(r"header\.h\s*=\s*(\d+)", body).group(1))
        sym = re.search(r"\.data\s*=\s*\(?[^\w]*(\w+)", body).group(1)
        data = arrays.get(sym)
        if not data or len(data) <= 8:
            continue
        out[name] = decode_indexed_1bit(name, w, h, data)
    return out


def load_raw_arrays(path: Path, macros=None) -> dict[str, list]:
    text = preprocess(path.read_text(errors="replace"), dict(macros or {}))
    return {n: _hex(b) for n, b in ARR_RE.findall(text)}


# ---------------------------------------------------------------- fonts


@dataclass
class Glyph:
    adv: int  # px (rounded like lv_font_get_glyph_dsc_fmt_txt)
    box_w: int
    box_h: int
    ofs_x: int
    ofs_y: int
    px: list  # rows of 0/1


@dataclass
class Font:
    name: str
    line_height: int
    base_line: int
    glyphs: dict  # codepoint -> Glyph

    def glyph(self, ch):
        return self.glyphs.get(ord(ch)) or self.glyphs[ord(" ")]

    def text_width(self, s, letter_space=0):
        if not s:
            return 0
        return sum(self.glyph(c).adv for c in s) + letter_space * (len(s) - 1)

    def ink_rows(self, s="0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"):
        """(top, bottom) of the ink relative to the draw y, for layout tuning."""
        tops, bots = [], []
        for c in s:
            g = self.glyph(c)
            if not g.box_h:
                continue
            top = (self.line_height - self.base_line) - g.box_h - g.ofs_y
            tops.append(top)
            bots.append(top + g.box_h - 1)
        return min(tops), max(bots)


def load_font(path: Path) -> Font:
    text = re.sub(r"/\*.*?\*/", " ", path.read_text(errors="replace"), flags=re.S)
    bm = re.search(r"uint8_t\s+glyph_bitmap\w*\s*\[\s*\]\s*=\s*\{(.*?)\};", text, re.S)
    bitmap = _hex(bm.group(1))
    ds = re.search(r"glyph_dsc\w*\s*\[\s*\]\s*=\s*\{(.*?)\};", text, re.S).group(1)
    dscs = []
    for e in re.finditer(r"\{([^{}]*)\}", ds):
        f = dict(re.findall(r"\.(\w+)\s*=\s*(-?\d+)", e.group(1)))
        dscs.append({k: int(v) for k, v in f.items()})
    cm = re.search(r"\.range_start\s*=\s*(\d+).*?\.range_length\s*=\s*(\d+).*?\.glyph_id_start\s*=\s*(\d+)",
                   text, re.S)
    start, length, gid0 = map(int, cm.groups())
    lh = int(re.search(r"\.line_height\s*=\s*(\d+)", text).group(1))
    bl = int(re.search(r"\.base_line\s*=\s*(-?\d+)", text).group(1))
    glyphs = {}
    for i in range(length):
        d = dscs[gid0 + i]
        bw, bh = d.get("box_w", 0), d.get("box_h", 0)
        bits = []
        idx = d.get("bitmap_index", 0)
        for k in range(bw * bh):  # bpp=1, rows packed continuously, MSB first
            byte = bitmap[idx + k // 8] if idx + k // 8 < len(bitmap) else 0
            bits.append(byte >> (7 - k % 8) & 1)
        px = [bits[r * bw:(r + 1) * bw] for r in range(bh)]
        adv = (d.get("adv_w", 0) + 8) >> 4
        glyphs[start + i] = Glyph(adv, bw, bh, d.get("ofs_x", 0), d.get("ofs_y", 0), px)
    return Font(path.stem, lh, bl, glyphs)
