#!/usr/bin/env python3
"""Night-shift operator mission patch, drawn with the standard library only.

A tiny autonomous operator sits at a lit analog console inside the dark
glass of a giant cream-and-orange visor helmet.  The emblem is centred on
a deep-navy circular patch with a stitched border, an orbital ring, bold
banner lettering and a screen-print grain finish.

Everything is rasterised by hand at twice the output size and box-filtered
down to 1024x1024, then encoded as a PNG with zlib.  The output is fully
deterministic: the grain comes from an integer hash, never from a clock
or a random device.
"""

import math
import os
import struct
import sys
import zlib

SIZE = 1024
SS = 2                      # supersampling factor for anti-aliasing
W = SIZE * SS

# --- palette: cream / burnt orange / teal / amber on deep navy -----------
BG        = (7, 18, 38)
FIELD_TOP = (24, 58, 105)
FIELD_BOT = (13, 35, 71)
NAVY      = (11, 29, 58)
CREAM     = (246, 231, 200)
CREAM_DK  = (222, 199, 158)
ORANGE    = (232, 106, 44)
ORANGE_DK = (192, 76, 28)
TEAL      = (46, 196, 182)
TEAL_DK   = (23, 112, 116)
AMBER     = (255, 200, 87)
RED       = (214, 69, 65)
VISOR_TOP = (16, 54, 78)
VISOR_BOT = (5, 20, 40)
PANEL     = (13, 44, 66)
INK       = (8, 24, 48)


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t + 0.5) for i in range(3))


class Canvas:
    """A flat RGB raster with span-based shape fills (coordinates are in
    final 1024-space; the canvas itself is SS times larger)."""

    def __init__(self):
        self.px = bytearray(W * W * 3)

    def _span(self, y, x0, x1, colour):
        if y < 0 or y >= W:
            return
        x0 = max(0, x0)
        x1 = min(W - 1, x1)
        if x1 < x0:
            return
        base = (y * W + x0) * 3
        self.px[base:base + (x1 - x0 + 1) * 3] = bytes(colour) * (x1 - x0 + 1)

    def fill_all(self, colour):
        self.px[:] = bytes(colour) * (W * W)

    def rect(self, x0, y0, x1, y1, colour):
        for y in range(int(y0 * SS), int(y1 * SS) + 1):
            self._span(y, int(x0 * SS), int(x1 * SS), colour)

    def ellipse(self, cx, cy, rx, ry, colour, y_top=None, y_bot=None):
        """Filled ellipse, optionally clipped to a horizontal band and
        optionally with a vertical two-stop gradient (colour may be a
        (top, bottom) pair)."""
        grad = isinstance(colour[0], tuple)
        ya = int((cy - ry) * SS)
        yb = int((cy + ry) * SS)
        if y_top is not None:
            ya = max(ya, int(y_top * SS))
        if y_bot is not None:
            yb = min(yb, int(y_bot * SS))
        for y in range(ya, yb + 1):
            fy = (y / SS - cy) / ry
            if fy < -1.0 or fy > 1.0:
                continue
            dx = rx * math.sqrt(1.0 - fy * fy)
            c = lerp(colour[0], colour[1], (fy + 1.0) / 2.0) if grad else colour
            self._span(y, int((cx - dx) * SS), int((cx + dx) * SS), c)

    def circle(self, cx, cy, r, colour):
        self.ellipse(cx, cy, r, r, colour)

    def ring(self, cx, cy, r, thick, colour):
        """Hollow circle outline of the given thickness."""
        ya = int((cy - r - thick) * SS)
        yb = int((cy + r + thick) * SS)
        ro, ri = r + thick / 2.0, r - thick / 2.0
        for y in range(ya, yb + 1):
            dy = y / SS - cy
            if abs(dy) > ro:
                continue
            dxo = math.sqrt(ro * ro - dy * dy)
            if abs(dy) < ri:
                dxi = math.sqrt(ri * ri - dy * dy)
                self._span(y, int((cx - dxo) * SS), int((cx - dxi) * SS), colour)
                self._span(y, int((cx + dxi) * SS), int((cx + dxo) * SS), colour)
            else:
                self._span(y, int((cx - dxo) * SS), int((cx + dxo) * SS), colour)

    def polygon(self, pts, colour):
        ys = [p[1] for p in pts]
        ya, yb = int(min(ys) * SS), int(max(ys) * SS)
        n = len(pts)
        for y in range(ya, yb + 1):
            fy = y / SS
            nodes = []
            for i in range(n):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % n]
                if (y1 <= fy < y2) or (y2 <= fy < y1):
                    nodes.append(x1 + (fy - y1) * (x2 - x1) / (y2 - y1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self._span(y, int(nodes[i] * SS), int(nodes[i + 1] * SS), colour)

    def thick_line(self, x1, y1, x2, y2, thick, colour):
        """A capsule: distance-to-segment test inside the bounding box."""
        r = thick / 2.0
        xa, xb = int((min(x1, x2) - r) * SS), int((max(x1, x2) + r) * SS)
        ya, yb = int((min(y1, y2) - r) * SS), int((max(y1, y2) + r) * SS)
        vx, vy = x2 - x1, y2 - y1
        vv = vx * vx + vy * vy or 1.0
        for y in range(ya, yb + 1):
            fy = y / SS
            run_start = None
            for x in range(xa, xb + 2):
                inside = False
                if x <= xb:
                    fx = x / SS
                    t = ((fx - x1) * vx + (fy - y1) * vy) / vv
                    t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
                    ddx = fx - (x1 + t * vx)
                    ddy = fy - (y1 + t * vy)
                    inside = ddx * ddx + ddy * ddy <= r * r
                if inside and run_start is None:
                    run_start = x
                elif not inside and run_start is not None:
                    self._span(y, run_start, x - 1, colour)
                    run_start = None

    def arc(self, cx, cy, rx, ry, a0, a1, thick, colour, rot=0.0):
        """Elliptical arc drawn as a chain of small discs."""
        steps = max(24, int(abs(a1 - a0) * max(rx, ry) / 3.0))
        cr, sr = math.cos(rot), math.sin(rot)
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            ex, ey = rx * math.cos(a), ry * math.sin(a)
            self.circle(cx + ex * cr - ey * sr, cy + ex * sr + ey * cr,
                        thick / 2.0, colour)

    def sparkle(self, cx, cy, r, colour):
        """Four-point retro star."""
        k = r * 0.22
        self.polygon([(cx, cy - r), (cx + k, cy - k), (cx + r, cy),
                      (cx + k, cy + k), (cx, cy + r), (cx - k, cy + k),
                      (cx - r, cy), (cx - k, cy - k)], colour)


# --- 5x7 block letterforms, drawn by hand ---------------------------------
FONT = {
    'A': ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    'C': ("01110", "10001", "10000", "10000", "10000", "10001", "01110"),
    'E': ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    'F': ("11111", "10000", "10000", "11110", "10000", "10000", "10000"),
    'G': ("01110", "10001", "10000", "10111", "10001", "10001", "01111"),
    'H': ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
    'I': ("11111", "00100", "00100", "00100", "00100", "00100", "11111"),
    'M': ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
    'N': ("10001", "11001", "10101", "10011", "10001", "10001", "10001"),
    'O': ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    'P': ("11110", "10001", "10001", "11110", "10000", "10000", "10000"),
    'R': ("11110", "10001", "10001", "11110", "10100", "10010", "10001"),
    'S': ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    'T': ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    'U': ("10001", "10001", "10001", "10001", "10001", "10001", "01110"),
    '0': ("01110", "10001", "10011", "10101", "11001", "10001", "01110"),
    '3': ("11110", "00001", "00001", "01110", "00001", "00001", "11110"),
    ':': ("00000", "00110", "00110", "00000", "00110", "00110", "00000"),
    ' ': ("00000",) * 7,
    '*': ("00000", "10101", "01110", "11111", "01110", "10101", "00000"),
}


def text_width(text, unit, tracking):
    return len(text) * (5 * unit + tracking) - tracking


def draw_text(cv, text, cx, top, unit, tracking, colour, shadow=None):
    """Centred block lettering; each glyph cell is a filled square with a
    hair of overlap so strokes read solid at patch size."""
    x = cx - text_width(text, unit, tracking) / 2.0
    for ch in text:
        glyph = FONT[ch]
        for row in range(7):
            for col in range(5):
                if glyph[row][col] == '1':
                    gx = x + col * unit
                    gy = top + row * unit
                    if shadow is not None:
                        cv.rect(gx + unit * 0.32, gy + unit * 0.32,
                                gx + unit * 1.32, gy + unit * 1.32, shadow)
                    cv.rect(gx, gy, gx + unit * 1.02, gy + unit * 1.02, colour)
        x += 5 * unit + tracking


def draw_arc_text(cv, text, cx, cy, radius, unit, colour, shadow):
    """Lettering set along the top arc of the patch, each glyph rotated
    to sit tangent to the circle."""
    step = (5 * unit + unit * 1.7) / radius
    start = -math.pi / 2.0 - step * (len(text) - 1) / 2.0
    for i, ch in enumerate(text):
        a = start + i * step
        ca, sa = math.cos(a), math.sin(a)
        # local axes: u runs tangentially, v points toward the centre
        ux, uy = -sa, ca
        vx, vy = -ca, -sa
        gx = cx + radius * ca
        gy = cy + radius * sa
        glyph = FONT[ch]
        for row in range(7):
            for col in range(5):
                if glyph[row][col] != '1':
                    continue
                lu = (col - 2) * unit
                lv = (row - 3) * unit
                for (ox, oy, c) in ((2.5, 2.5, shadow), (0.0, 0.0, colour)):
                    px = gx + lu * ux + lv * vx + ox
                    py = gy + lu * uy + lv * vy + oy
                    cv.circle(px, py, unit * 0.62, c)


def draw_patch(cv):
    cx = cy = SIZE / 2.0

    # ground outside the patch, with a sparse starfield
    cv.fill_all(BG)
    for i in range(90):
        h = (i * 2654435761) & 0xFFFFFFFF
        sx = (h % 1024)
        sy = ((h >> 11) % 1024)
        if math.hypot(sx - cx, sy - cy) > 486:
            cv.circle(sx, sy, 2.2 if i % 5 else 3.4, CREAM_DK)

    # patch body: cream rim, orange ring, navy field with a vertical wash
    cv.circle(cx, cy, 480, CREAM)
    cv.circle(cx, cy, 464, ORANGE)
    cv.ellipse(cx, cy, 448, 448, (FIELD_TOP, FIELD_BOT))

    # halftone dot screen inside the field, clipped by the field circle
    for gy in range(84, 960, 26):
        offset = 13 if (gy // 26) % 2 else 0
        for gx in range(84 + offset, 960, 26):
            if math.hypot(gx - cx, gy - cy) < 436:
                cv.circle(gx, gy, 3.1, (31, 70, 122))

    # stitched dashed border + a fine teal rule inside it
    for i in range(72):
        a = i * math.tau / 72.0
        x1 = cx + 428 * math.cos(a)
        y1 = cy + 428 * math.sin(a)
        a2 = a + math.tau / 72.0 * 0.55
        cv.thick_line(x1, y1, cx + 428 * math.cos(a2), cy + 428 * math.sin(a2),
                      7, CREAM)
    cv.ring(cx, cy, 406, 3.5, TEAL_DK)

    # field stars, kept clear of the emblem
    for (sx, sy, r) in ((150, 300, 20), (874, 300, 20), (128, 560, 15),
                        (896, 560, 15), (212, 168, 14), (812, 168, 14)):
        cv.sparkle(sx, sy, r, AMBER)
        cv.circle(sx, sy, 3.5, CREAM)

    # orbital ring passing behind the helmet, satellite riding it
    rot = math.radians(-16)
    cv.arc(cx, 452, 442, 158, 0.0, math.tau, 8, TEAL, rot=rot)
    cv.arc(cx, 452, 442, 158, 0.0, math.tau, 2.6, CREAM, rot=rot)
    # satellite at the upper-right of the ring
    sa = math.radians(-38)
    ex, ey = 442 * math.cos(sa), 158 * math.sin(sa)
    sx = cx + ex * math.cos(rot) - ey * math.sin(rot)
    sy = 452 + ex * math.sin(rot) + ey * math.cos(rot)
    cv.rect(sx - 64, sy - 16, sx - 18, sy + 16, TEAL)
    cv.rect(sx + 18, sy - 16, sx + 64, sy + 16, TEAL)
    cv.rect(sx - 44, sy - 16, sx - 38, sy + 16, TEAL_DK)
    cv.rect(sx + 38, sy - 16, sx + 44, sy + 16, TEAL_DK)
    cv.rect(sx - 17, sy - 23, sx + 17, sy + 23, CREAM)
    cv.rect(sx - 17, sy - 23, sx + 17, sy - 7, ORANGE)
    cv.circle(sx, sy + 6, 6, AMBER)
    cv.sparkle(sx + 66, sy - 34, 15, CREAM)

    # ---- the giant visor helmet -------------------------------------------
    # ear cups first so the shell overlaps their inner halves
    for exx in (206, 818):
        cv.circle(exx, 486, 52, ORANGE_DK)
        cv.circle(exx, 486, 40, ORANGE)
        cv.circle(exx, 486, 22, TEAL_DK)
        cv.circle(exx, 486, 10, AMBER)
    # shell: orange underlay, cream dome, burnt-orange crown stripe
    cv.ellipse(cx, 452, 308, 272, ORANGE_DK)
    cv.ellipse(cx, 446, 300, 266, CREAM)
    cv.ellipse(cx, 446, 300, 266, ORANGE, y_bot=268)
    cv.ellipse(cx, 446, 262, 266, CREAM, y_bot=268)
    cv.ellipse(cx, 446, 74, 266, ORANGE, y_bot=286)
    cv.ellipse(cx, 446, 52, 266, ORANGE_DK, y_bot=286)
    cv.ellipse(cx, 446, 30, 266, AMBER, y_bot=286)
    cv.ellipse(cx, 446, 300, 266, CREAM_DK, y_top=656)
    # rivets along the shell rim
    for i in range(13):
        a = math.radians(205 - i * 19.2)
        cv.circle(cx + 284 * math.cos(a), 446 + 250 * math.sin(a), 6, ORANGE_DK)
    # neck ring / collar under the shell

    # visor glass: orange rim, teal gasket, dark glass with a teal wash
    cv.ellipse(cx, 462, 266, 206, ORANGE)
    cv.ellipse(cx, 462, 256, 197, TEAL_DK)
    cv.ellipse(cx, 462, 248, 189, (VISOR_TOP, VISOR_BOT))

    # inside the glass: crescent moon, stars, signal dish
    cv.circle(342, 372, 33, AMBER)
    cv.circle(363, 360, 29, (14, 50, 76))
    cv.sparkle(420, 322, 13, CREAM)
    cv.sparkle(612, 318, 11, CREAM)
    cv.circle(470, 306, 3.5, CREAM)
    cv.circle(560, 336, 3, CREAM)
    # little dish, upper right of the glass
    bowl = [(676 + 46 * math.cos(math.radians(a)),
             372 + 46 * math.sin(math.radians(a))) for a in range(118, 296, 8)]
    cv.polygon(bowl + [(676, 372)], CREAM)
    bowl = [(676 + 36 * math.cos(math.radians(a)),
             372 + 36 * math.sin(math.radians(a))) for a in range(118, 296, 8)]
    cv.polygon(bowl + [(676, 372)], ORANGE)
    bowl = [(676 + 27 * math.cos(math.radians(a)),
             372 + 27 * math.sin(math.radians(a))) for a in range(118, 296, 8)]
    cv.polygon(bowl + [(676, 372)], TEAL_DK)
    cv.thick_line(676, 372, 640, 398, 7, CREAM)
    cv.circle(636, 400, 7, AMBER)
    cv.thick_line(676, 400, 676, 452, 9, TEAL_DK)
    cv.polygon([(652, 452), (700, 452), (688, 428), (664, 428)], TEAL_DK)
    for rr in (26, 46):
        cv.arc(636, 400, rr, rr, math.radians(-128), math.radians(-52), 5, TEAL)

    # analog switchboard panels flanking the operator
    for px0 in (292, 632):
        cv.rect(px0, 412, px0 + 100, 556, PANEL)
        cv.rect(px0, 412, px0 + 100, 424, TEAL_DK)
        for row in range(5):
            for col in range(4):
                dx = px0 + 18 + col * 22
                dy = 446 + row * 24
                pick = (row * 4 + col + (3 if px0 > 512 else 0)) % 5
                colour = (AMBER, TEAL, AMBER, CREAM, RED)[pick]
                cv.circle(dx, dy, 7.5, colour)
                cv.circle(dx - 2, dy - 2, 2.4, CREAM)

    # ---- the tiny operator at the console ----------------------------------
    # suit body and arms reaching to the board
    cv.polygon([(472, 548), (552, 548), (566, 618), (458, 618)], ORANGE)
    cv.polygon([(472, 548), (512, 548), (512, 618), (458, 618)], ORANGE_DK)
    cv.thick_line(482, 558, 428, 592, 26, ORANGE_DK)
    cv.thick_line(542, 558, 596, 592, 26, ORANGE_DK)
    cv.circle(424, 594, 17, CREAM)
    cv.circle(600, 594, 17, CREAM)
    cv.circle(424, 594, 8, ORANGE)
    cv.circle(600, 594, 8, ORANGE)
    # chest pack with three lit buttons
    cv.rect(488, 566, 536, 604, NAVY)
    for i, c in enumerate((AMBER, TEAL, RED)):
        cv.circle(500 + i * 12, 585, 4.6, c)
    # helmet: cream shell, dark face glass, amber lamp, antenna
    cv.thick_line(548, 438, 578, 392, 6, CREAM)
    cv.circle(580, 388, 8, RED)
    cv.circle(cx, 492, 56, ORANGE_DK)
    cv.circle(cx, 488, 52, CREAM)
    cv.ellipse(cx, 494, 38, 34, (VISOR_TOP, VISOR_BOT))
    cv.circle(496, 486, 6.5, AMBER)
    cv.circle(528, 486, 6.5, AMBER)
    cv.arc(cx, 498, 17, 13, math.radians(25), math.radians(155), 5, TEAL)
    cv.circle(cx, 440, 9, AMBER)
    cv.rect(466, 486, 478, 512, TEAL_DK)
    cv.rect(546, 486, 558, 512, TEAL_DK)

    # console desk in front of the operator, rows of lit keys, clock
    cv.polygon([(392, 592), (632, 592), (656, 656), (368, 656)], TEAL_DK)
    cv.polygon([(392, 592), (632, 592), (640, 618), (384, 618)], PANEL)
    for row in range(2):
        for col in range(9):
            dx = 404 + col * 27
            dy = 630 + row * 17
            if 452 < dx < 572 and row == 0:
                continue
            colour = (AMBER, TEAL, CREAM, AMBER)[(col + row * 2) % 4]
            cv.circle(dx, dy, 6.2, colour)
    cv.rect(452, 620, 572, 652, INK)
    cv.rect(452, 620, 572, 625, AMBER)
    draw_text(cv, "03:00", cx, 628, 2.9, 3.4, AMBER)

    # glass highlight sweeping the upper-left of the visor
    cv.arc(cx, 462, 228, 170, math.radians(196), math.radians(238), 10,
           (120, 205, 205))
    cv.arc(cx, 462, 204, 148, math.radians(204), math.radians(236), 6,
           (168, 228, 224))

    # front pass of the orbital ring crossing the lower-left shell
    cv.arc(cx, 452, 442, 158, math.radians(122), math.radians(156), 8,
           TEAL, rot=rot)
    cv.arc(cx, 452, 442, 158, math.radians(122), math.radians(156), 2.6,
           CREAM, rot=rot)

    # arc lettering over the crown
    draw_arc_text(cv, "AUTONOMOUS", cx, cy, 374, 5.4, CREAM, ORANGE_DK)
    cv.sparkle(238, 238, 13, AMBER)
    cv.sparkle(786, 238, 13, AMBER)

    # ---- banner ------------------------------------------------------------
    # folded ribbon ends
    cv.polygon([(96, 748), (176, 724), (176, 884), (96, 852), (128, 800)],
               ORANGE_DK)
    cv.polygon([(928, 748), (848, 724), (848, 884), (928, 852), (896, 800)],
               ORANGE_DK)
    cv.rect(150, 716, 874, 892, ORANGE)
    cv.rect(164, 730, 860, 878, NAVY)
    cv.rect(164, 730, 860, 738, TEAL)
    cv.rect(164, 870, 860, 878, TEAL)
    for rx in (188, 836):
        cv.circle(rx, 756, 8, AMBER)
        cv.circle(rx, 756, 3.5, ORANGE_DK)
    draw_text(cv, "NIGHT SHIFT", cx, 744, 8.6, 11, CREAM, shadow=ORANGE_DK)
    draw_text(cv, "OPERATOR", cx, 812, 8.2, 13, AMBER, shadow=ORANGE_DK)

    # small stars in the field below the banner
    cv.sparkle(300, 936, 13, AMBER)
    cv.sparkle(724, 936, 13, AMBER)
    cv.circle(cx, 940, 5, TEAL)


def finish(cv):
    """Box-filter down to 1024, then add deterministic screen-print grain
    and a soft vignette.  Luminance-only grain keeps the file rich in
    detail without blowing past the size gate."""
    out = bytearray(SIZE * SIZE * 3)
    src = cv.px
    stride = W * 3
    for y in range(SIZE):
        r0 = (2 * y) * stride
        r1 = r0 + stride
        orow = y * SIZE * 3
        dy = (y - 512) / 512.0
        for x in range(SIZE):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            dx = (x - 512) / 512.0
            vig = 1.0 - 0.16 * max(0.0, dx * dx + dy * dy - 0.55)
            h = ((x >> 1) * 374761393 + (y >> 1) * 668265263) & 0xFFFFFFFF
            h = (h ^ (h >> 13)) * 1274126177 & 0xFFFFFFFF
            grain = ((h >> 24) % 9) - 4
            # coarse halftone tooth, two-pixel checker of the print screen
            tooth = 2 if ((x >> 1) + (y >> 1)) & 1 else -2
            o = orow + 3 * x
            for c in range(3):
                v = (src[i0 + c] + src[i0 + 3 + c] +
                     src[i1 + c] + src[i1 + 3 + c]) * 0.25
                v = v * vig + grain + tooth
                out[o + c] = 0 if v < 0 else (255 if v > 255 else int(v))
    return out


def write_png(path, pixels):
    def chunk(kind, data):
        body = kind + data
        return (struct.pack(">I", len(data)) + body +
                struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

    raw = bytearray()
    row_len = SIZE * 3
    for y in range(SIZE):
        raw.append(1)  # Sub filter: grain still compresses honestly
        row = pixels[y * row_len:(y + 1) * row_len]
        prev = bytearray(3)
        for i in range(0, row_len, 3):
            raw += bytes(((row[i] - prev[0]) & 0xFF,
                          (row[i + 1] - prev[1]) & 0xFF,
                          (row[i + 2] - prev[2]) & 0xFF))
            prev = row[i:i + 3]
    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
           chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main(argv):
    out_path = os.environ.get("ENTRY_OUT", "/output/entry.png")
    if len(argv) > 1:
        out_path = argv[1]
    cv = Canvas()
    draw_patch(cv)
    pixels = finish(cv)
    parent = os.path.dirname(os.path.abspath(out_path))
    os.makedirs(parent, exist_ok=True)
    size = write_png(out_path, pixels)
    print("wrote %s (%d bytes, %dx%d)" % (out_path, size, SIZE, SIZE))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
