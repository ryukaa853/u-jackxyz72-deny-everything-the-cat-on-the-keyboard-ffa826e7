#!/usr/bin/env python3
"""Deny Everything: The Cat on the Keyboard.

One deterministic 1024x1024 PNG, drawn with the standard library only:
a fat orange cat caught sitting on a keyboard, one paw still planted on
the keys, the other raised in denial, gibberish glowing on the monitor.
Rendered at 2x and box-downscaled for anti-aliasing.
"""
import math
import os
import struct
import sys
import zlib

S = 2                 # supersampling factor
W = H = 1024 * S
buf = bytearray(W * H * 3)


def C(hexs):
    return (int(hexs[0:2], 16), int(hexs[2:4], 16), int(hexs[4:6], 16))


def blend(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


def px_row(y, x0, x1, col):
    if y < 0 or y >= H:
        return
    x0 = max(0, x0)
    x1 = min(W - 1, x1)
    if x1 < x0:
        return
    i = (y * W + x0) * 3
    buf[i:i + (x1 - x0 + 1) * 3] = bytes(col) * (x1 - x0 + 1)


def rect(x0, y0, x1, y1, col):
    for y in range(int(y0 * S), int(y1 * S) + 1):
        px_row(y, int(x0 * S), int(x1 * S), col)


def vgrad(x0, y0, x1, y1, top, bot):
    ya, yb = int(y0 * S), int(y1 * S)
    for y in range(ya, yb + 1):
        t = (y - ya) / max(1, yb - ya)
        px_row(y, int(x0 * S), int(x1 * S), blend(top, bot, t))


def ellipse(cx, cy, rx, ry, col):
    ya, yb = int((cy - ry) * S), int((cy + ry) * S)
    for y in range(ya, yb + 1):
        dy = (y / S - cy) / ry
        if abs(dy) > 1:
            continue
        dx = rx * math.sqrt(1 - dy * dy)
        px_row(y, int((cx - dx) * S), int((cx + dx) * S), col)


def ring(cx, cy, rx, ry, thick, col):
    ya, yb = int((cy - ry) * S), int((cy + ry) * S)
    irx, iry = rx - thick, ry - thick
    for y in range(ya, yb + 1):
        dy = (y / S - cy) / ry
        if abs(dy) > 1:
            continue
        dx = rx * math.sqrt(1 - dy * dy)
        idy = (y / S - cy) / iry if iry > 0 else 2
        if abs(idy) < 1:
            idx = irx * math.sqrt(1 - idy * idy)
            px_row(y, int((cx - dx) * S), int((cx - idx) * S), col)
            px_row(y, int((cx + idx) * S), int((cx + dx) * S), col)
        else:
            px_row(y, int((cx - dx) * S), int((cx + dx) * S), col)


def poly(points, col):
    ys = [p[1] for p in points]
    ya, yb = int(min(ys) * S), int(max(ys) * S)
    n = len(points)
    for y in range(ya, yb + 1):
        yy = y / S
        xs = []
        for i in range(n):
            x0, y0 = points[i]
            x1, y1 = points[(i + 1) % n]
            if (y0 <= yy < y1) or (y1 <= yy < y0):
                xs.append(x0 + (yy - y0) * (x1 - x0) / (y1 - y0))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            px_row(y, int(xs[i] * S), int(xs[i + 1] * S), col)


def rrect(x0, y0, x1, y1, r, col):
    ya, yb = int(y0 * S), int(y1 * S)
    for y in range(ya, yb + 1):
        yy = y / S
        inset = 0.0
        if yy < y0 + r:
            d = (y0 + r) - yy
            inset = r - math.sqrt(max(0.0, r * r - d * d))
        elif yy > y1 - r:
            d = yy - (y1 - r)
            inset = r - math.sqrt(max(0.0, r * r - d * d))
        px_row(y, int((x0 + inset) * S), int((x1 - inset) * S), col)


def line(x0, y0, x1, y1, thick, col):
    dist = math.hypot(x1 - x0, y1 - y0)
    steps = max(1, int(dist / max(1.0, thick * 0.35)))
    for i in range(steps + 1):
        t = i / steps
        ellipse(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t,
                thick / 2, thick / 2, col)


def pline(points, thick, col):
    for i in range(len(points) - 1):
        line(points[i][0], points[i][1], points[i + 1][0],
             points[i + 1][1], thick, col)


def arc(cx, cy, rx, ry, a0, a1, thick, col):
    steps = max(8, int(abs(a1 - a0) * 24))
    prev = None
    for i in range(steps + 1):
        a = a0 + (a1 - a0) * i / steps
        p = (cx + rx * math.cos(a), cy + ry * math.sin(a))
        if prev:
            line(prev[0], prev[1], p[0], p[1], thick, col)
        prev = p


# ---- tiny stroke font (unit box, y down) ---------------------------------
def _circ(cx, cy, rx, ry):
    return [(cx + rx * math.cos(t), cy + ry * math.sin(t))
            for t in [i * math.pi / 7 for i in range(15)]]


GLYPH = {
    'a': [_circ(.36, .68, .30, .30), [(.66, .38), (.66, .98)]],
    'b': [[(.22, .05), (.22, .98)], _circ(.48, .68, .28, .30)],
    'c': [[(.72, .48), (.5, .36), (.26, .46), (.2, .68), (.28, .9),
           (.52, .98), (.74, .88)]],
    'd': [_circ(.36, .68, .30, .30), [(.66, .05), (.66, .98)]],
    'e': [[(.76, .64), (.2, .64), (.22, .48), (.44, .36), (.68, .42),
           (.76, .58)],
          [(.2, .64), (.22, .84), (.44, .97), (.7, .9)]],
    'f': [[(.62, .14), (.42, .06), (.3, .22), (.3, .98)],
          [(.12, .42), (.52, .42)]],
    'g': [_circ(.38, .62, .30, .30),
          [(.68, .38), (.68, .92), (.52, 1.12), (.26, 1.1), (.16, .96)]],
    'h': [[(.2, .05), (.2, .98)],
          [(.2, .62), (.34, .4), (.58, .38), (.74, .56), (.74, .98)]],
    'i': [[(.42, .4), (.42, .98)], [(.42, .14), (.43, .15)]],
    'j': [[(.62, .4), (.62, .94), (.44, 1.12), (.2, 1.08)],
          [(.62, .14), (.63, .15)]],
    'k': [[(.22, .05), (.22, .98)], [(.68, .4), (.26, .72)],
          [(.38, .64), (.7, .98)]],
    'l': [[(.4, .05), (.4, .98)]],
    'm': [[(.14, .98), (.14, .4), (.3, .4), (.44, .62), (.58, .4),
           (.78, .4), (.78, .98)]],
    'n': [[(.18, .98), (.18, .4), (.42, .38), (.68, .52), (.7, .98)]],
    'o': [_circ(.46, .68, .32, .30)],
    'p': [[(.24, 1.14), (.24, .4)], _circ(.5, .64, .28, .26)],
    'q': [_circ(.38, .66, .30, .30), [(.68, .38), (.68, 1.14)]],
    'r': [[(.22, .98), (.22, .4)], [(.22, .56), (.44, .38), (.68, .44)]],
    's': [[(.7, .48), (.46, .36), (.24, .48), (.3, .66), (.62, .74),
           (.7, .88), (.46, .99), (.2, .9)]],
    't': [[(.44, .12), (.44, .84), (.58, .97), (.72, .92)],
          [(.18, .4), (.7, .4)]],
    'u': [[(.2, .4), (.2, .82), (.4, .98), (.64, .9), (.72, .72),
           (.72, .4)], [(.72, .98), (.73, .99)]],
    'v': [[(.14, .4), (.44, .98), (.76, .4)]],
    'w': [[(.06, .4), (.24, .98), (.44, .52), (.62, .98), (.82, .4)]],
    'x': [[(.18, .4), (.72, .98)], [(.72, .4), (.18, .98)]],
    'y': [[(.14, .4), (.44, .72), (.76, .4)],
          [(.44, .72), (.36, 1.12), (.16, 1.14)]],
    'z': [[(.18, .4), (.72, .4), (.2, .98), (.74, .98)]],
    ';': [[(.42, .5), (.43, .51)], [(.46, .8), (.34, 1.0)]],
    ',': [[(.44, .86), (.32, 1.04)]],
    '.': [[(.42, .94), (.43, .95)]],
    '!': [[(.42, .1), (.42, .7)], [(.42, .92), (.43, .93)]],
    '?': [[(.24, .3), (.42, .12), (.66, .2), (.68, .42), (.44, .58),
           (.44, .72)], [(.44, .94), (.45, .95)]],
    "'": [[(.44, .08), (.36, .3)]],
    '-': [[(.16, .62), (.7, .62)]],
    ' ': [],
}


def text(s, x, y, size, col, thick=None, spacing=0.78):
    thick = thick or max(3.0, size * 0.13)
    cx = x
    for ch in s.lower():
        for stroke in GLYPH.get(ch, []):
            pts = [(cx + px * size, y + py * size) for px, py in stroke]
            if len(pts) == 1:
                ellipse(pts[0][0], pts[0][1], thick / 2, thick / 2, col)
            else:
                pline(pts, thick, col)
        cx += size * spacing
    return cx


def text_w(s, size, spacing=0.78):
    return len(s) * size * spacing


# ---- palette --------------------------------------------------------------
INK = C('23202e')
ORANGE = C('f59a3c')
ORANGE_D = C('dd7c22')
ORANGE_L = C('ffb45e')
CREAM = C('fff3df')
PINK = C('ff8fa8')
PINK_D = C('f06a8a')


def draw():
    # room: dark wall, floor glow
    vgrad(0, 0, 1024, 1024, C('1d2440'), C('12172b'))
    for rx, ry, col in ((580, 350, '202a4c'), (520, 310, '243158'),
                        (470, 275, '283763')):        # soft screen glow
        ellipse(512, 300, rx, ry, C(col))
    ellipse(512, 985, 620, 150, C('0d1120'))          # floor shadow

    # monitor
    rrect(66, 36, 958, 486, 26, C('141926'))
    vgrad(96, 66, 928, 456, C('bfeef2'), C('7fd4de'))
    rect(96, 66, 928, 118, C('e8fbff'))               # title bar
    for i, col in enumerate((C('ff6b6b'), C('ffd166'), C('5fd68a'))):
        ellipse(128 + i * 42, 92, 13, 13, col)
    text('untitled - definitely not the cat', 252, 70, 27, C('33566b'),
         thick=4, spacing=0.68)
    # gibberish flooding the screen
    gib = C('14424f')
    text('asdfghjkl;;;;', 122, 128, 62, gib, thick=8)
    text('qwertyuiop[]', 122, 202, 62, gib, thick=8)
    text('zxcvbnm,,,,.', 122, 276, 62, gib, thick=8)
    text('hjklhjkl', 122, 352, 54, gib, thick=7)
    text('aaaaaaaa', 566, 352, 56, C('c0392b'), thick=8)

    # tail curling up on the right, striped, tip flicking
    arc(790, 760, 150, 210, -0.4, 2.5, 74, ORANGE)
    arc(790, 760, 150, 210, -0.4, 2.5, 74, ORANGE)
    for a in (0.25, 0.85, 1.45, 2.05):
        x = 790 + 150 * math.cos(a)
        y = 760 + 210 * math.sin(a)
        ellipse(x, y, 30, 20, ORANGE_D)
    ellipse(928, 676, 42, 52, ORANGE_L)               # tail tip
    for ty in (724, 788, 852):                        # tail bands
        ellipse(922, ty, 34, 15, ORANGE_D)

    # keyboard slab (perspective trapezoid) under the cat
    poly([(120, 748), (904, 748), (986, 1024), (38, 1024)], C('2b3350'))
    poly([(120, 748), (904, 748), (920, 792), (104, 792)], C('39466e'))
    # key rows
    rows = [(806, 44, 15), (862, 50, 14), (924, 56, 13), (990, 40, 12)]
    key_cols = [C('e9edf7'), C('d7deef'), C('e9edf7'), C('cdd7ee')]
    for ri, (ky, kh, n) in enumerate(rows):
        kw = 880 / n
        for i in range(n):
            kx = 72 + i * kw + (ri % 2) * 14
            pressed = (ri == 1 and i in (10, 11)) or (ri == 2 and i == 10)
            col = C('ffd166') if pressed else key_cols[(i + ri) % 4]
            dy = 7 if pressed else 0
            rrect(kx + 4, ky + dy, kx + kw - 6, ky + kh + dy, 9, col)
            rrect(kx + 4, ky + kh + dy - 8, kx + kw - 6, ky + kh + dy, 4,
                  blend(col, INK, 0.18))
    # letters on the keys that peek out from under the cat
    for ch, kx, ky in (('a', 96, 930), ('s', 164, 930), ('d', 232, 930),
                       ('j', 792, 930), ('k', 862, 930), ('l', 930, 930),
                       ('q', 92, 866), ('w', 158, 866), ('p', 884, 866)):
        text(ch, kx, ky, 30, C('5a6a94'), thick=4.5)

    # cat body: a loaf squashing the middle keys
    ellipse(452, 800, 330, 252, ORANGE)
    ellipse(452, 838, 250, 196, ORANGE_L)
    ellipse(452, 906, 138, 102, CREAM)                # belly

    # raised "wasn't me" paw (left, pad to camera)
    line(268, 742, 176, 598, 104, ORANGE)
    ellipse(162, 566, 76, 88, ORANGE)
    ellipse(162, 574, 52, 62, CREAM)
    ellipse(162, 596, 30, 26, PINK)                   # main pad
    for dx, dy in ((-38, -34), (-13, -48), (14, -48), (38, -32)):
        ellipse(162 + dx, 574 + dy, 13, 17, PINK)     # toe beans

    # planted paw (right) still pressing the keys
    line(626, 790, 724, 884, 112, ORANGE)
    for ax, ay in ((648, 812), (678, 842)):           # arm stripes
        line(ax - 34, ay - 26, ax + 30, ay + 30, 14, ORANGE_D)
    ellipse(738, 902, 92, 62, ORANGE)
    ellipse(738, 916, 70, 44, ORANGE_L)
    for dx in (-46, -16, 16, 46):                     # toe separations
        line(738 + dx, 884, 738 + dx, 922, 7, ORANGE_D)
    # popped keycap flying off with motion lines
    for mx, my in ((812, 726), (848, 714), (884, 726)):
        line(mx, my, mx - 12, my - 32, 8, C('ffd166'))
    poly([(816, 756), (884, 736), (900, 792), (832, 814)], C('e9edf7'))
    poly([(832, 814), (900, 792), (900, 808), (832, 830)], C('b9c4de'))
    text('a', 846, 752, 44, C('c0392b'), thick=6)

    # head
    # ears (right one folded flat = guilty)
    poly([(252, 452), (238, 268), (408, 356)], ORANGE)
    poly([(276, 424), (272, 316), (374, 366)], PINK)
    poly([(520, 348), (690, 300), (664, 452)], ORANGE)
    poly([(556, 362), (648, 330), (636, 426)], PINK)
    ellipse(452, 528, 252, 218, ORANGE)
    ellipse(452, 566, 216, 178, ORANGE_L)
    ellipse(452, 640, 150, 104, CREAM)                # muzzle/chin
    # forehead stripes
    for dx, dy in ((-92, 0), (-34, -16), (34, -16), (92, 0)):
        line(452 + dx, 348 + dy, 452 + dx * 0.82, 404 + dy, 17, ORANGE_D)
    # cheek stripes
    for sx in (-1, 1):
        for i in range(3):
            line(452 + sx * 220, 540 + i * 42, 452 + sx * 170,
                 556 + i * 42, 13, ORANGE_D)

    # huge innocent eyes, pupils slid sideways toward the screen
    for ex in (356, 548):
        ellipse(ex, 516, 66, 78, C('ffffff'))
        ring(ex, 516, 66, 78, 7, INK)
        ellipse(ex + 26, 500, 27, 34, INK)           # pupil up-right
        ellipse(ex + 36, 484, 10, 13, C('ffffff'))    # highlight
        ellipse(ex + 12, 522, 5, 7, C('ffffff'))
    # raised worried brows
    arc(356, 428, 62, 30, 3.5, 5.9, 13, INK)
    arc(548, 428, 62, 30, 3.5, 5.9, 13, INK)

    # nose + tiny nervous "o" mouth + one fang
    poly([(428, 606), (476, 606), (452, 632)], PINK_D)
    ring(452, 668, 21, 25, 9, INK)
    poly([(414, 644), (436, 644), (425, 678)], C('ffffff'))
    # whiskers
    for sx in (-1, 1):
        for dy in (-12, 16):
            line(452 + sx * 96, 620 + dy // 2, 452 + sx * 238,
                 606 + dy * 2, 5, C('fff3df'))
    # blush + sweat drop flying off
    ellipse(292, 622, 40, 22, blend(PINK, ORANGE_L, 0.35))
    ellipse(612, 622, 40, 22, blend(PINK, ORANGE_L, 0.35))
    poly([(764, 248), (792, 316), (736, 316)], C('7fd4de'))
    ellipse(764, 320, 28, 26, C('7fd4de'))
    ellipse(754, 311, 8, 11, C('e8fbff'))

    # speech bubble: the denial itself
    ellipse(792, 562, 188, 88, C('ffffff'))
    poly([(688, 614), (628, 666), (728, 642)], C('ffffff'))
    ring(792, 562, 188, 88, 6, INK)
    s = 'who, me?'
    text(s, 792 - text_w(s, 52) / 2, 528, 52, INK, thick=7.5)


def downscale():
    out = bytearray(1024 * 1024 * 3)
    for y in range(1024):
        r0 = (2 * y) * W * 3
        r1 = r0 + W * 3
        o = y * 1024 * 3
        for x in range(1024):
            i0 = r0 + x * 6
            i1 = r1 + x * 6
            j = o + x * 3
            out[j] = (buf[i0] + buf[i0 + 3] + buf[i1] + buf[i1 + 3]) >> 2
            out[j + 1] = (buf[i0 + 1] + buf[i0 + 4] + buf[i1 + 1]
                          + buf[i1 + 4]) >> 2
            out[j + 2] = (buf[i0 + 2] + buf[i0 + 5] + buf[i1 + 2]
                          + buf[i1 + 5]) >> 2
    return out


def write_png(path, pixels):
    raw = b''.join(b'\x00' + bytes(pixels[y * 3072:(y + 1) * 3072])
                   for y in range(1024))

    def chunk(tag, data):
        c = struct.pack('>I', len(data)) + tag + data
        return c + struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff)

    png = (b'\x89PNG\r\n\x1a\n'
           + chunk(b'IHDR', struct.pack('>IIBBBBB', 1024, 1024, 8, 2, 0, 0, 0))
           + chunk(b'IDAT', zlib.compress(raw, 9))
           + chunk(b'IEND', b''))
    with open(path, 'wb') as f:
        f.write(png)


def main():
    out = os.environ.get('ENTRY_OUT') or (
        sys.argv[1] if len(sys.argv) > 1 else '/output/entry.png')
    draw()
    pixels = downscale()
    d = os.path.dirname(out)
    if d:
        os.makedirs(d, exist_ok=True)
    write_png(out, pixels)


if __name__ == '__main__':
    main()
