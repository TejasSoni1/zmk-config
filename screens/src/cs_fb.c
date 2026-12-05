/*
 * SPDX-License-Identifier: MIT
 */
#include <string.h>

#include "cs_fb.h"

static uint8_t fb[CS_H][CS_W / 8]; /* 512 bytes, MSB = leftmost pixel */

void cs_fb_clear(void) { memset(fb, 0, sizeof(fb)); }

void cs_set(int x, int y, int c) {
    if (x < 0 || x >= CS_W || y < 0 || y >= CS_H) {
        return;
    }
    uint8_t m = 0x80 >> (x & 7);
    uint8_t *b = &fb[y][x >> 3];
    if (c == CS_ON) {
        *b |= m;
    } else if (c == CS_XOR) {
        *b ^= m;
    } else {
        *b &= ~m;
    }
}

bool cs_get(int x, int y) {
    if (x < 0 || x >= CS_W || y < 0 || y >= CS_H) {
        return false;
    }
    return fb[y][x >> 3] & (0x80 >> (x & 7));
}

void cs_fill(int x, int y, int w, int h, int c) {
    for (int yy = y; yy < y + h; yy++) {
        for (int xx = x; xx < x + w; xx++) {
            cs_set(xx, yy, c);
        }
    }
}

void cs_hline(int x, int y, int w, int c, int dash_on, int dash_off) {
    for (int i = 0; i < w; i++) {
        if (dash_on == 0 || (i % (dash_on + dash_off)) < dash_on) {
            cs_set(x + i, y, c);
        }
    }
}

void cs_vline(int x, int y, int h, int c) {
    for (int i = 0; i < h; i++) {
        cs_set(x, y + i, c);
    }
}

void cs_rect(int x, int y, int w, int h, int c, bool round) {
    int r = round ? 1 : 0;
    cs_hline(x + r, y, w - 2 * r, c, 0, 0);
    cs_hline(x + r, y + h - 1, w - 2 * r, c, 0, 0);
    cs_vline(x, y + 1, h - 2, c);
    cs_vline(x + w - 1, y + 1, h - 2, c);
}

void cs_round_fill(int x, int y, int w, int h, int c) {
    int inv = (c == CS_ON) ? CS_OFF : CS_ON;
    cs_fill(x, y, w, h, c);
    cs_set(x, y, inv);
    cs_set(x + w - 1, y, inv);
    cs_set(x, y + h - 1, inv);
    cs_set(x + w - 1, y + h - 1, inv);
}

static void blit_bits(const uint8_t *data, int w, int h, int x, int y, int c) {
    int stride = (w + 7) / 8;
    for (int yy = 0; yy < h; yy++) {
        for (int xx = 0; xx < w; xx++) {
            if (data[yy * stride + (xx >> 3)] & (0x80 >> (xx & 7))) {
                cs_set(x + xx, y + yy, c);
            }
        }
    }
}

void cs_blit(const struct cs_bitmap *bm, int x, int y, int c) {
    blit_bits(bm->data, bm->w, bm->h, x, y, c);
}

static const struct cs_glyph *glyph(const struct cs_font *f, char ch) {
    unsigned char u = (unsigned char)ch;
    if (u < 32 || u > 126) {
        u = ' ';
    }
    return &f->glyphs[u - 32];
}

int cs_text_width(const char *s, const struct cs_font *f) {
    int w = 0;
    for (; *s; s++) {
        w += glyph(f, *s)->adv;
    }
    return w;
}

int cs_text(int x, int y, const char *s, const struct cs_font *f, int c, enum cs_align align,
            int w) {
    int tw = cs_text_width(s, f);
    if (align == CS_RIGHT_ALIGN) {
        x = x + w - tw;
    } else if (align == CS_CENTER_ALIGN) {
        x = x + (w - tw) / 2;
    }
    int pen = x;
    for (; *s; s++) {
        const struct cs_glyph *g = glyph(f, *s);
        int gy = y + (f->line_height - f->base_line) - g->h - g->ofs_y;
        blit_bits(&f->bitmap[g->offset], g->w, g->h, pen + g->ofs_x, gy, c);
        pen += g->adv;
    }
    return tw;
}

void cs_fb_to_landscape(lv_color_t *buf, lv_color_t lit, lv_color_t off) {
    for (int y = 0; y < CS_H; y++) {
        for (int x = 0; x < CS_W; x++) {
            /* landscape column X = 127 - y, row Y = x, buffer is 128 wide */
            buf[x * CS_H + (CS_H - 1 - y)] = cs_get(x, y) ? lit : off;
        }
    }
}
