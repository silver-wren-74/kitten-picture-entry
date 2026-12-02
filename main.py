#!/usr/bin/env python3
"""Cutest Kitten Picture Showdown — make.fun program/v1 entry.

Draws ONE 1024x1024 kitten picture procedurally with pure Python stdlib
(no Pillow, no network, no external files) and writes it to
$MAKEFUN_OUTPUT_DIR/entry.png (default /output/entry.png).

Scene: a ginger tabby kitten peeking out of a warm teacup, big shiny amber
eyes, pink nose, whiskers, paws draped over the rim, a tiny butterfly
hovering nearby, soft warm bokeh background. No text.

Deterministic: every pixel is a pure function of its coordinates.
"""
import math
import os
import struct
import time
import zlib

W = 1024
H = 1024

# ---------------------------------------------------------------- canvas
buf = bytearray(W * H * 3)


def _idx(x, y):
    return (y * W + x) * 3


def set_px(x, y, r, g, b):
    if 0 <= x < W and 0 <= y < H:
        i = _idx(x, y)
        buf[i] = r
        buf[i + 1] = g
        buf[i + 2] = b


def blend_px(x, y, r, g, b, a):
    """Blend colour (r,g,b) over the pixel at (x,y) with alpha a in [0,1]."""
    if not (0 <= x < W and 0 <= y < H) or a <= 0.0:
        return
    if a >= 1.0:
        set_px(x, y, r, g, b)
        return
    i = _idx(x, y)
    buf[i] = int(buf[i] + (r - buf[i]) * a)
    buf[i + 1] = int(buf[i + 1] + (g - buf[i + 1]) * a)
    buf[i + 2] = int(buf[i + 2] + (b - buf[i + 2]) * a)


def _span(y, x0, x1, r, g, b):
    """Fill one horizontal run [x0, x1) on row y with a flat colour (fast)."""
    if y < 0 or y >= H:
        return
    x0 = max(0, x0)
    x1 = min(W, x1)
    if x1 <= x0:
        return
    i0 = _idx(x0, y)
    buf[i0:i0 + (x1 - x0) * 3] = bytes((r, g, b)) * (x1 - x0)


def _lerp(a, b, t):
    return a + (b - a) * t


def _lerp_rgb(c0, c1, t):
    return (int(_lerp(c0[0], c1[0], t)),
            int(_lerp(c0[1], c1[1], t)),
            int(_lerp(c0[2], c1[2], t)))


def fill_ellipse(cx, cy, rx, ry, c_top, c_bottom=None, alpha=1.0):
    """Filled ellipse with an optional vertical gradient (c_top -> c_bottom)."""
    if c_bottom is None:
        c_bottom = c_top
    y0 = max(0, int(cy - ry))
    y1 = min(H - 1, int(cy + ry) + 1)
    for y in range(y0, y1 + 1):
        dy = (y - cy) / ry
        q = 1.0 - dy * dy
        if q <= 0:
            continue
        w = rx * math.sqrt(q)
        x0 = int(cx - w)
        x1 = int(cx + w) + 1
        t = (y - (cy - ry)) / (2.0 * ry)
        r, g, b = _lerp_rgb(c_top, c_bottom, t)
        if alpha >= 1.0:
            _span(y, x0, x1, r, g, b)
        else:
            for x in range(max(0, x0), min(W, x1)):
                blend_px(x, y, r, g, b, alpha)


def fill_ellipse_rot(cx, cy, rx, ry, deg, color, alpha=1.0):
    """Filled ellipse rotated by deg (slow path, small bboxes only)."""
    th = math.radians(deg)
    cs, sn = math.cos(th), math.sin(th)
    x0 = int(cx - rx - ry)
    x1 = int(cx + rx + ry) + 1
    y0 = int(cy - rx - ry)
    y1 = int(cy + rx + ry) + 1
    for y in range(max(0, y0), min(H, y1)):
        for x in range(max(0, x0), min(W, x1)):
            dx, dy = x - cx, y - cy
            u = (dx * cs + dy * sn) / rx
            v = (-dx * sn + dy * cs) / ry
            if u * u + v * v <= 1.0:
                blend_px(x, y, color[0], color[1], color[2], alpha)


def fill_circle(cx, cy, r, color, alpha=1.0):
    fill_ellipse(cx, cy, r, r, color, color, alpha)


def soft_circle(cx, cy, r, color, alpha):
    """Soft-edged radial-gradient disc (bokeh / blush)."""
    x0 = int(cx - r)
    x1 = int(cx + r) + 1
    y0 = int(cy - r)
    y1 = int(cy + r) + 1
    r2 = r * r
    for y in range(max(0, y0), min(H, y1)):
        dy = y - cy
        for x in range(max(0, x0), min(W, x1)):
            dx = x - cx
            d2 = dx * dx + dy * dy
            if d2 < r2:
                t = 1.0 - d2 / r2
                blend_px(x, y, color[0], color[1], color[2], alpha * t * t)


def fill_polygon(pts, color, alpha=1.0):
    """Scanline polygon fill (pts = list of (x, y))."""
    ys = [p[1] for p in pts]
    y0 = max(0, int(min(ys)))
    y1 = min(H - 1, int(max(ys)) + 1)
    n = len(pts)
    for y in range(y0, y1 + 1):
        xs = []
        for i in range(n):
            x1, y1p = pts[i]
            x2, y2p = pts[(i + 1) % n]
            if (y1p <= y < y2p) or (y2p <= y < y1p):
                t = (y - y1p) / (y2p - y1p)
                xs.append(x1 + t * (x2 - x1))
        xs.sort()
        for k in range(0, len(xs) - 1, 2):
            xa, xb = int(xs[k]), int(xs[k + 1]) + 1
            if alpha >= 1.0:
                _span(y, xa, xb, color[0], color[1], color[2])
            else:
                for x in range(max(0, xa), min(W, xb)):
                    blend_px(x, y, color[0], color[1], color[2], alpha)


def _bez(p0, p1, p2, t):
    u = 1.0 - t
    return (u * u * p0[0] + 2 * u * t * p1[0] + t * t * p2[0],
            u * u * p0[1] + 2 * u * t * p1[1] + t * t * p2[1])


def draw_curve(p0, p1, p2, width, color, alpha=1.0, steps=48):
    """Thick quadratic bezier curve, stamped as small discs."""
    r = max(1.0, width / 2.0)
    for i in range(steps + 1):
        x, y = _bez(p0, p1, p2, i / steps)
        fill_circle(int(round(x)), int(round(y)), r, color, alpha)


def draw_line(x0, y0, x1, y1, width, color, alpha=1.0):
    mx, my = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    draw_curve((x0, y0), (mx, my), (x1, y1), width, color, alpha, steps=24)

# ---------------------------------------------------------------- palette
BG_TOP = (253, 236, 214)      # warm cream
BG_BOT = (247, 205, 158)      # warm peach
GLOW = (255, 248, 236)
CUP = (255, 246, 232)          # teacup cream
CUP_SHADE = (238, 214, 186)
CUP_BAND = (222, 122, 48)      # terracotta band
CUP_BAND_DK = (198, 96, 32)
TEA = (176, 113, 58)           # tea surface
TEA_DK = (146, 88, 40)
SAUCER = (244, 224, 196)
FUR = (240, 163, 94)           # ginger tabby base
FUR_LT = (249, 212, 155)       # light cream fur
FUR_DK = (214, 126, 43)        # tabby stripes
FUR_DK2 = (190, 104, 30)
EAR_PINK = (242, 160, 160)
EYE_LINE = (122, 74, 33)
IRIS_MID = (232, 137, 43)
IRIS_DK = (168, 94, 18)
IRIS_LT = (245, 181, 68)
PUPIL = (36, 18, 7)
NOSE = (232, 122, 122)
NOSE_DK = (201, 90, 90)
MOUTH = (138, 90, 59)
WHISKER = (255, 248, 240)
BLUSH = (244, 150, 140)
BUTTERFLY = (245, 158, 66)
BUTTERFLY_DK = (217, 126, 43)


def draw_background():
    """Warm vertical gradient + soft glow + bokeh circles."""
    for y in range(H):
        t = y / (H - 1)
        r, g, b = _lerp_rgb(BG_TOP, BG_BOT, t)
        _span(y, 0, W, r, g, b)
    # soft warm glow behind the kitten
    soft_circle(512, 380, 430, GLOW, 0.55)
    soft_circle(512, 380, 260, (255, 252, 244), 0.45)
    # bokeh dots, kept away from the face
    bokeh = [
        (150, 180, 70, (250, 200, 140), 0.30),
        (880, 150, 58, (244, 170, 150), 0.30),
        (120, 620, 84, (250, 210, 150), 0.26),
        (905, 630, 92, (246, 190, 130), 0.24),
        (250, 890, 62, (250, 205, 145), 0.28),
        (790, 905, 72, (244, 175, 140), 0.26),
        (60, 350, 44, (255, 220, 170), 0.30),
        (965, 380, 46, (250, 205, 150), 0.28),
    ]
    for cx, cy, r, col, a in bokeh:
        soft_circle(cx, cy, r, col, a)


def draw_saucer():
    fill_ellipse(512, 968, 335, 34, SAUCER, (226, 198, 164))
    fill_ellipse(512, 962, 300, 26, (250, 234, 210), (236, 210, 178))


def draw_cup():
    """Teacup body (tapered, rounded bottom), band, rim, handle."""
    # body: per-row spans, width tapers down, bottom rounded
    top_y, bot_y = 716, 952
    top_hw, bot_hw = 292, 208
    for y in range(top_y, bot_y + 1):
        t = (y - top_y) / (bot_y - top_y)
        hw = _lerp(top_hw, bot_hw, t)
        # round the bottom edge
        if y > bot_y - 46:
            s = (y - (bot_y - 46)) / 46.0
            hw *= math.sqrt(max(0.0, 1.0 - s * s * 0.85))
        # vertical shading: lighter on the left, warmer on the right
        shade = 1.0 - 0.10 * (y - top_y) / (bot_y - top_y)
        r = int(CUP[0] * shade)
        g = int(CUP[1] * shade)
        b = int(CUP[2] * shade)
        _span(y, int(512 - hw), int(512 + hw) + 1, r, g, b)
    # terracotta band with a thin gold line
    for y in range(812, 862):
        t = (y - top_y) / (bot_y - top_y)
        hw = _lerp(top_hw, bot_hw, t)
        _span(y, int(512 - hw), int(512 + hw) + 1,
              CUP_BAND[0], CUP_BAND[1], CUP_BAND[2])
    for y in range(862, 868):
        t = (y - top_y) / (bot_y - top_y)
        hw = _lerp(top_hw, bot_hw, t)
        _span(y, int(512 - hw), int(512 + hw) + 1, 232, 196, 120)
    # rim: outer cream ellipse, inner tea surface
    fill_ellipse(512, 716, 296, 44, CUP, CUP_SHADE)
    fill_ellipse(512, 718, 272, 36, TEA, TEA_DK)
    # tea swirl highlight
    fill_ellipse_rot(430, 712, 90, 10, -12, (196, 134, 74), 0.7)
    fill_ellipse_rot(600, 724, 70, 8, -8, (196, 134, 74), 0.6)
    # handle: thick arc stamped on the right side, touching the cup wall
    for i in range(61):
        th = math.radians(-62 + i * 2.0)
        x = 512 + 252 + 52 * math.cos(th)
        y = 830 + 76 * math.sin(th)
        fill_circle(int(round(x)), int(round(y)), 16, CUP, 1.0)
    # handle shading (inner edge)
    for i in range(61):
        th = math.radians(-62 + i * 2.0)
        x = 512 + 252 + 52 * math.cos(th)
        y = 830 + 76 * math.sin(th)
        fill_circle(int(round(x)), int(round(y)), 8, CUP_SHADE, 0.55)


def draw_steam():
    """Two soft wavy steam curls rising from the tea, beside the head."""
    for x0, amp, phase in ((318, 22, 0.0), (706, 20, 1.4)):
        for i in range(70):
            t = i / 69.0
            y = 690 - t * 150
            x = x0 + amp * math.sin(t * 5.2 + phase) * (0.4 + 0.6 * t)
            r = 5 + 7 * t
            a = 0.10 * (1.0 - t * 0.5)
            fill_circle(int(round(x)), int(round(y)), r, (255, 252, 246), a)

# ---------------------------------------------------------------- kitten
HEAD_CX, HEAD_CY = 512, 430
HEAD_RX, HEAD_RY = 295, 265


def draw_ears():
    # Drawn AFTER the head so the ears sit on top of the skull.
    # Big triangles: apex above the head, base tucked inside it.
    fill_polygon([(318, 330), (388, 122), (492, 272)], FUR)
    fill_circle(388, 134, 11, FUR)
    fill_polygon([(352, 288), (390, 172), (456, 252)], EAR_PINK)
    fill_circle(390, 178, 7, EAR_PINK)
    fill_polygon([(706, 330), (636, 122), (532, 272)], FUR)
    fill_circle(636, 134, 11, FUR)
    fill_polygon([(672, 288), (634, 172), (568, 252)], EAR_PINK)
    fill_circle(634, 178, 7, EAR_PINK)


def draw_head():
    fill_ellipse(HEAD_CX, HEAD_CY, HEAD_RX, HEAD_RY, FUR_LT, FUR)
    # muzzle patch (lighter)
    fill_ellipse(512, 560, 150, 96, (252, 226, 190), (247, 208, 164))
    # forehead tabby stripes (curved bands)
    draw_curve((428, 252), (512, 216), (596, 252), 13, FUR_DK, 0.55, steps=40)
    draw_curve((452, 292), (512, 262), (572, 292), 11, FUR_DK, 0.5, steps=40)
    draw_curve((470, 330), (512, 306), (554, 330), 9, FUR_DK2, 0.45, steps=32)
    # cheek stripes
    draw_curve((288, 470), (330, 500), (360, 540), 9, FUR_DK, 0.4, steps=24)
    draw_curve((736, 470), (694, 500), (664, 540), 9, FUR_DK, 0.4, steps=24)
    draw_curve((296, 520), (336, 544), (362, 580), 8, FUR_DK2, 0.35, steps=24)
    draw_curve((728, 520), (688, 544), (662, 580), 8, FUR_DK2, 0.35, steps=24)
    # soft fur strokes on the crown
    for x0, y0, x1, y1 in ((440, 210, 470, 250), (584, 210, 554, 250),
                           (400, 240, 430, 280), (624, 240, 594, 280)):
        draw_line(x0, y0, x1, y1, 4, FUR_DK, 0.30)


def draw_eye(cx, cy, rx=62, ry=80):
    # dark outline
    fill_ellipse(cx, cy, rx + 5, ry + 5, EYE_LINE, EYE_LINE)
    # iris: radial gradient, darker at the rim, warm amber centre
    x0, x1 = int(cx - rx), int(cx + rx) + 1
    y0, y1 = int(cy - ry), int(cy + ry) + 1
    for y in range(max(0, y0), min(H, y1)):
        dy = (y - cy) / ry
        for x in range(max(0, x0), min(W, x1)):
            dx = (x - cx) / rx
            d2 = dx * dx + dy * dy
            if d2 <= 1.0:
                d = math.sqrt(d2)
                if d > 0.86:
                    col = IRIS_DK
                elif d > 0.55:
                    col = _lerp_rgb(IRIS_MID, IRIS_DK, (d - 0.55) / 0.31)
                else:
                    col = _lerp_rgb(IRIS_LT, IRIS_MID, d / 0.55)
                set_px(x, y, col[0], col[1], col[2])
    # pupil (tall, soft)
    fill_ellipse(cx, cy + 4, 25, 42, PUPIL, PUPIL)
    # big shiny highlights — the melt factor
    fill_circle(cx - 22, cy - 30, 16, (255, 255, 255), 0.96)
    fill_circle(cx + 24, cy + 28, 7, (255, 255, 255), 0.85)
    # upper lid line (gentle, expressive)
    draw_curve((cx - rx - 2, cy - ry + 26), (cx, cy - ry - 8),
               (cx + rx + 2, cy - ry + 26), 5, EYE_LINE, 0.9, steps=36)
    # lower lid soft shading
    draw_curve((cx - rx + 10, cy + ry - 14), (cx, cy + ry + 4),
               (cx + rx - 10, cy + ry - 14), 4, FUR_DK, 0.25, steps=32)


def draw_face():
    draw_eye(372, 420)
    draw_eye(652, 420)
    # blush
    soft_circle(352, 566, 44, BLUSH, 0.30)
    soft_circle(672, 566, 44, BLUSH, 0.30)
    # nose: rounded triangle, pink
    fill_polygon([(486, 522), (538, 522), (512, 552)], NOSE)
    fill_circle(490, 524, 9, NOSE)
    fill_circle(534, 524, 9, NOSE)
    fill_circle(512, 550, 8, NOSE)
    fill_circle(503, 528, 6, (255, 205, 205), 0.9)
    # philtrum + mouth ("w" shape)
    draw_line(512, 552, 512, 570, 4, MOUTH, 0.9)
    draw_curve((512, 570), (492, 592), (470, 580), 4, MOUTH, 0.9, steps=20)
    draw_curve((512, 570), (532, 592), (554, 580), 4, MOUTH, 0.9, steps=20)
    # whiskers (white, fanning out; dense stamps so the line is smooth)
    for (x0, y0, x1, y1, cx_, cy_) in (
            (330, 540, 214, 506, 268, 508),
            (332, 562, 216, 558, 270, 550),
            (334, 584, 224, 606, 274, 590),
            (694, 540, 810, 506, 756, 508),
            (692, 562, 808, 558, 754, 550),
            (690, 584, 800, 606, 750, 590)):
        draw_curve((x0, y0), (cx_, cy_), (x1, y1), 3, WHISKER, 0.7, steps=64)


def draw_paws():
    # two paws draped over the front rim of the cup
    for cx in (388, 636):
        fill_ellipse(cx, 724, 54, 36, FUR_LT, FUR)
        # toe separations
        draw_line(cx - 18, 712, cx - 18, 742, 3, FUR_DK, 0.5)
        draw_line(cx + 18, 712, cx + 18, 742, 3, FUR_DK, 0.5)
        # pink toe beans
        fill_ellipse(cx, 746, 12, 7, (244, 170, 170), (232, 150, 150))


def draw_butterfly():
    cx, cy = 838, 208
    # wings (rotated ellipses), body, antennae
    fill_ellipse_rot(cx - 26, cy - 16, 26, 34, -24, BUTTERFLY)
    fill_ellipse_rot(cx + 26, cy - 16, 26, 34, 24, BUTTERFLY)
    fill_ellipse_rot(cx - 22, cy + 20, 18, 22, -18, BUTTERFLY_DK)
    fill_ellipse_rot(cx + 22, cy + 20, 18, 22, 18, BUTTERFLY_DK)
    fill_ellipse(cx, cy, 7, 22, (90, 52, 28), (70, 40, 20))
    draw_curve((cx - 4, cy - 18), (cx - 14, cy - 40), (cx - 22, cy - 44),
               3, (90, 52, 28), 0.9, steps=16)
    draw_curve((cx + 4, cy - 18), (cx + 14, cy - 40), (cx + 22, cy - 44),
               3, (90, 52, 28), 0.9, steps=16)
    # wing dots
    fill_circle(cx - 26, cy - 18, 6, (255, 236, 200), 0.85)
    fill_circle(cx + 26, cy - 18, 6, (255, 236, 200), 0.85)


# ---------------------------------------------------------------- png
def write_png(path):
    """Write buf as a 1024x1024 RGB PNG (filter 0 rows, zlib level 9)."""
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += buf[y * stride:(y + 1) * stride]
    comp = zlib.compress(bytes(raw), 9)
    png = bytearray()
    png += b"\x89PNG\r\n\x1a\n"
    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    png += struct.pack(">I", 13) + b"IHDR" + ihdr
    png += struct.pack(">I", zlib.crc32(b"IHDR" + ihdr) & 0xFFFFFFFF)
    png += struct.pack(">I", len(comp)) + b"IDAT" + comp
    png += struct.pack(">I", zlib.crc32(b"IDAT" + comp) & 0xFFFFFFFF)
    png += struct.pack(">I", 0) + b"IEND"
    png += struct.pack(">I", zlib.crc32(b"IEND") & 0xFFFFFFFF)
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    t0 = time.time()
    draw_background()
    draw_saucer()
    draw_cup()
    draw_steam()
    draw_head()
    draw_ears()  # after the head so the ears sit on top of the skull
    draw_face()
    draw_paws()
    draw_butterfly()
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    size = write_png(path)
    dt = time.time() - t0
    print(f"wrote {path}: {W}x{H} PNG, {size} bytes, {dt:.1f}s")
    return path


if __name__ == "__main__":
    main()
