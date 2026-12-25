#!/usr/bin/env python3
"""Grandpa napping through his own birthday surprise.

A single 1024x1024 PNG drawn entirely by hand-written stdlib code:
own supersampling rasterizer + own PNG encoder (zlib/struct only).
Deterministic: confetti uses a fixed-seed LCG, no wall clock, no network.
"""
import math
import os
import struct
import zlib

S = 2                      # supersample factor (render 2048, box-downsample)
W = H = 1024
IW = W * S
buf = bytearray(IW * IW * 3)


def _blend(x, y, rgb, a):
    if 0 <= x < IW and 0 <= y < IW:
        i = (y * IW + x) * 3
        if a >= 255:
            buf[i] = rgb[0]; buf[i + 1] = rgb[1]; buf[i + 2] = rgb[2]
        else:
            ia = 255 - a
            buf[i] = (rgb[0] * a + buf[i] * ia) // 255
            buf[i + 1] = (rgb[1] * a + buf[i + 1] * ia) // 255
            buf[i + 2] = (rgb[2] * a + buf[i + 2] * ia) // 255


def rect(x0, y0, x1, y1, rgb, a=255):
    x0, y0, x1, y1 = int(x0 * S), int(y0 * S), int(x1 * S), int(y1 * S)
    x0 = max(0, x0); y0 = max(0, y0); x1 = min(IW, x1); y1 = min(IW, y1)
    if x1 <= x0 or y1 <= y0:
        return
    if a >= 255:
        row = bytes(rgb) * (x1 - x0)
        for y in range(y0, y1):
            i = (y * IW + x0) * 3
            buf[i:i + len(row)] = row
    else:
        for y in range(y0, y1):
            for x in range(x0, x1):
                _blend(x, y, rgb, a)


def vgrad(x0, y0, x1, y1, top, bot):
    for yy in range(int(y0), int(y1)):
        t = (yy - y0) / max(1.0, (y1 - y0))
        c = tuple(int(top[k] + (bot[k] - top[k]) * t) for k in range(3))
        rect(x0, yy, x1, yy + 1, c)


def ellipse(cx, cy, rx, ry, rgb, a=255):
    y0 = max(0, int((cy - ry) * S)); y1 = min(IW, int((cy + ry) * S) + 1)
    for y in range(y0, y1):
        dy = (y / S - cy) / ry
        if abs(dy) >= 1:
            continue
        dx = rx * math.sqrt(1 - dy * dy)
        xa = max(0, int((cx - dx) * S)); xb = min(IW, int((cx + dx) * S))
        if xb <= xa:
            continue
        if a >= 255:
            row = bytes(rgb) * (xb - xa)
            i = (y * IW + xa) * 3
            buf[i:i + len(row)] = row
        else:
            for x in range(xa, xb):
                _blend(x, y, rgb, a)


def circle(cx, cy, r, rgb, a=255):
    ellipse(cx, cy, r, r, rgb, a)


def ring(cx, cy, r, wdt, rgb, a=255):
    y0 = max(0, int((cy - r - wdt) * S)); y1 = min(IW, int((cy + r + wdt) * S) + 1)
    x0 = max(0, int((cx - r - wdt) * S)); x1 = min(IW, int((cx + r + wdt) * S) + 1)
    for y in range(y0, y1):
        for x in range(x0, x1):
            d = math.hypot(x / S - cx, y / S - cy)
            if abs(d - r) <= wdt / 2:
                _blend(x, y, rgb, a)


def poly(pts, rgb, a=255):
    ys = [p[1] for p in pts]
    y0 = max(0, int(min(ys) * S)); y1 = min(IW, int(max(ys) * S) + 1)
    n = len(pts)
    for y in range(y0, y1):
        fy = y / S
        xs = []
        for i in range(n):
            xa, ya = pts[i]; xb, yb = pts[(i + 1) % n]
            if (ya <= fy < yb) or (yb <= fy < ya):
                xs.append(xa + (fy - ya) * (xb - xa) / (yb - ya))
        xs.sort()
        for k in range(0, len(xs) - 1, 2):
            xa = max(0, int(xs[k] * S)); xb = min(IW, int(xs[k + 1] * S))
            if xb <= xa:
                continue
            if a >= 255:
                row = bytes(rgb) * (xb - xa)
                i = (y * IW + xa) * 3
                buf[i:i + len(row)] = row
            else:
                for x in range(xa, xb):
                    _blend(x, y, rgb, a)


def rrect(x0, y0, x1, y1, r, rgb, a=255):
    rect(x0 + r, y0, x1 - r, y1, rgb, a)
    rect(x0, y0 + r, x1, y1 - r, rgb, a)
    for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r), (x0 + r, y1 - r), (x1 - r, y1 - r)):
        circle(cx, cy, r, rgb, a)


def line(x0, y0, x1, y1, wdt, rgb, a=255):
    dist = math.hypot(x1 - x0, y1 - y0)
    steps = max(2, int(dist * S))
    for i in range(steps + 1):
        t = i / steps
        circle(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, wdt / 2, rgb, a)


def polyline(pts, wdt, rgb, a=255):
    for i in range(len(pts) - 1):
        line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], wdt, rgb, a)


def arc(cx, cy, r, a0, a1, wdt, rgb, a=255):
    steps = max(8, int(abs(a1 - a0) * r * S / 6))
    prev = None
    for i in range(steps + 1):
        t = a0 + (a1 - a0) * i / steps
        p = (cx + r * math.cos(t), cy + r * math.sin(t))
        if prev:
            line(prev[0], prev[1], p[0], p[1], wdt, rgb, a)
        prev = p


# palette
INK = (74, 44, 38)
CREAM = (255, 243, 219)
WALL_T = (255, 231, 196); WALL_B = (250, 205, 160)
FLOOR_T = (176, 116, 72); FLOOR_B = (138, 84, 50)
TEAL = (24, 116, 116); TEAL_D = (16, 88, 92); TEAL_L = (52, 148, 146)
RED = (222, 74, 74); PINK = (244, 130, 160); GOLD = (246, 183, 49)
PURPLE = (128, 90, 190); BLUE = (66, 135, 215); GREEN = (84, 176, 106)
WHITE = (255, 252, 246); HAIR_W = (240, 238, 232); HAIR_WD = (203, 200, 192)


def balloon(cx, cy, r, rgb):
    ellipse(cx, cy, r * 0.82, r, rgb)
    ellipse(cx - r * 0.3, cy - r * 0.38, r * 0.2, r * 0.34, WHITE, 120)
    poly([(cx - 6, cy + r), (cx + 6, cy + r), (cx, cy + r + 12)], rgb)
    pts = [(cx + 10 * math.sin(t / 22.0), cy + r + 12 + t) for t in range(0, 90, 10)]
    polyline(pts, 2.5, (120, 90, 80), 200)


def party_hat(cx, cy, wdt, hgt, rgb, stripe):
    poly([(cx - wdt / 2, cy), (cx + wdt / 2, cy), (cx, cy - hgt)], rgb)
    for t in (0.32, 0.58, 0.82):
        y = cy - hgt * t
        half = wdt / 2 * (1 - t)
        line(cx - half, y, cx + half, y, 7, stripe)
    circle(cx, cy - hgt, 11, GOLD)
    circle(cx - 3, cy - hgt - 3, 4, WHITE, 160)


def face(cx, cy, r, skin, hair, style="bun"):
    circle(cx, cy, r, skin)
    # ears
    circle(cx - r, cy + 4, r * 0.18, skin)
    circle(cx + r, cy + 4, r * 0.18, skin)
    if style == "bun":
        arc(cx, cy - r * 0.08, r * 0.98, math.pi * 1.02, math.pi * 1.98, r * 0.42, hair)
        circle(cx, cy - r * 1.02, r * 0.34, hair)
    elif style == "short":
        arc(cx, cy - r * 0.14, r * 0.96, math.pi * 1.05, math.pi * 1.95, r * 0.36, hair)
    elif style == "curly":
        for k in range(7):
            ang = math.pi * (1.05 + 0.9 * k / 6)
            circle(cx + r * 0.88 * math.cos(ang), cy + r * 0.88 * math.sin(ang), r * 0.3, hair)
    elif style == "long":
        ellipse(cx - r * 0.92, cy + r * 0.35, r * 0.3, r * 0.85, hair)
        ellipse(cx + r * 0.92, cy + r * 0.35, r * 0.3, r * 0.85, hair)
        arc(cx, cy - r * 0.1, r * 0.98, math.pi * 1.02, math.pi * 1.98, r * 0.4, hair)
    # wide surprised eyes looking toward grandpa (toward centre)
    look = 4 if cx < 512 else -4
    for sgn in (-1, 1):
        ex = cx + sgn * r * 0.36
        ellipse(ex, cy - r * 0.05, r * 0.15, r * 0.18, WHITE)
        circle(ex + look, cy - r * 0.02, r * 0.075, (40, 30, 28))
        circle(ex + look + 2, cy - r * 0.08, r * 0.025, WHITE)
        arc(ex, cy - r * 0.34, r * 0.17, math.pi * 1.15, math.pi * 1.85, 4, INK)
    # nose + cheeks
    arc(cx, cy + r * 0.16, r * 0.12, math.pi * 0.1, math.pi * 0.9, 3.5, (190, 130, 100))
    ellipse(cx - r * 0.58, cy + r * 0.34, r * 0.2, r * 0.12, PINK, 110)
    ellipse(cx + r * 0.58, cy + r * 0.34, r * 0.2, r * 0.12, PINK, 110)


def shush_mouth(cx, cy, r, skin):
    ellipse(cx, cy + r * 0.48, r * 0.16, r * 0.2, (150, 70, 64))
    # finger pressed to lips
    line(cx, cy + r * 0.95, cx, cy + r * 0.42, r * 0.2, skin)
    line(cx, cy + r * 0.95, cx, cy + r * 0.42, r * 0.09, (0, 0, 0), 0)


def room():
    vgrad(0, 0, 1024, 800, WALL_T, WALL_B)
    vgrad(0, 790, 1024, 1024, FLOOR_T, FLOOR_B)
    rect(0, 782, 1024, 796, (214, 164, 116))
    for x in range(60, 1024, 128):          # floor boards
        line(x, 800, x - 46, 1024, 3, (120, 72, 42), 90)
    # window with evening glow, left
    rrect(52, 150, 252, 430, 14, (120, 82, 58))
    vgrad(66, 164, 238, 416, (255, 205, 140), (244, 150, 110))
    circle(190, 226, 30, (255, 236, 170))
    rect(146, 164, 158, 416, (120, 82, 58))
    rect(66, 282, 238, 294, (120, 82, 58))
    poly([(52, 150), (104, 150), (88, 430), (52, 430)], (196, 84, 84))
    poly([(252, 150), (200, 150), (216, 430), (252, 430)], (196, 84, 84))
    # picture frame right
    rrect(796, 168, 962, 330, 10, (120, 82, 58))
    rect(810, 182, 948, 316, (214, 235, 225))
    circle(872, 238, 26, GOLD)
    poly([(810, 316), (884, 252), (948, 316)], GREEN)
    # rug
    ellipse(512, 946, 430, 86, (196, 84, 84))
    ellipse(512, 946, 386, 72, (226, 130, 104))
    ellipse(512, 946, 320, 56, (244, 196, 150))
    # bunting across the top, two swags
    cols = [RED, GOLD, TEAL_L, PINK, PURPLE, BLUE, GREEN]
    for (x0, x1, sag) in ((30, 512, 96), (512, 994, 96)):
        pts = []
        for i in range(41):
            t = i / 40
            pts.append((x0 + (x1 - x0) * t, 36 + sag * 4 * t * (1 - t)))
        polyline(pts, 4, (140, 96, 70))
        for k in range(9):
            t = (k + 0.5) / 9
            bx = x0 + (x1 - x0) * t
            by = 36 + sag * 4 * t * (1 - t)
            poly([(bx - 27, by), (bx + 27, by), (bx, by + 62)], cols[k % len(cols)])
    # balloon clusters in both top corners
    balloon(88, 210, 52, RED); balloon(160, 158, 46, GOLD); balloon(66, 318, 42, PURPLE)
    balloon(936, 206, 52, BLUE); balloon(862, 152, 46, PINK); balloon(958, 316, 42, GREEN)


def armchair():
    ellipse(512, 952, 300, 44, (90, 50, 30), 110)          # soft shadow
    rrect(322, 372, 702, 880, 70, TEAL_D)                  # back outer
    rrect(348, 398, 676, 852, 58, TEAL)
    for x in (420, 512, 604):                              # tuft buttons
        for y in (470, 580, 690):
            circle(x, y, 7, TEAL_D, 160)
    rrect(286, 620, 412, 902, 52, TEAL_D)                  # arms
    rrect(612, 620, 738, 902, 52, TEAL_D)
    rrect(300, 634, 398, 888, 44, TEAL_L)
    rrect(626, 634, 724, 888, 44, TEAL_L)
    rrect(372, 742, 652, 896, 40, TEAL)                    # seat cushion
    line(392, 790, 632, 790, 5, TEAL_D, 140)
    rect(356, 896, 386, 946, (96, 62, 40))                 # legs
    rect(638, 896, 668, 946, (96, 62, 40))


def grandpa():
    # torso in a mustard cardigan, settled deep into the chair
    poly([(424, 560), (600, 560), (632, 800), (392, 800)], (214, 150, 52))
    poly([(486, 560), (538, 560), (512, 660)], (250, 240, 220))   # shirt V
    for y in (676, 716, 756):
        circle(512, y, 7, (140, 92, 40))
    # arms resting on the armrests, hands limp
    line(438, 596, 362, 716, 52, (214, 150, 52))
    line(586, 596, 662, 716, 52, (214, 150, 52))
    circle(356, 728, 27, (242, 194, 152))
    circle(668, 728, 27, (242, 194, 152))
    for sgn, hx in ((-1, 356), (1, 668)):                          # relaxed fingers
        for k in range(3):
            line(hx + sgn * (6 + k * 9), 744, hx + sgn * (10 + k * 10), 770, 9, (242, 194, 152))
    # plaid blanket over his lap
    poly([(398, 764), (626, 764), (652, 902), (372, 902)], (178, 62, 66))
    for x in range(420, 640, 44):
        line(x, 770, x - 8, 898, 9, (240, 200, 140), 150)
    for y in (800, 840, 878):
        line(386, y, 640, y, 9, (240, 200, 140), 150)
    line(398, 764, 626, 764, 10, (140, 44, 50))
    # trouser legs + slippers poking out under the blanket
    rect(430, 886, 492, 946, (96, 104, 130))
    rect(532, 886, 594, 946, (96, 104, 130))
    ellipse(452, 956, 48, 20, (120, 74, 52))
    ellipse(578, 956, 48, 20, (120, 74, 52))
    ellipse(440, 948, 30, 12, (160, 104, 72))
    ellipse(566, 948, 30, 12, (160, 104, 72))
    # head, tilted in sleep
    cx, cy, r = 500, 468, 82
    circle(cx - r, cy + 6, 17, (242, 194, 152))
    circle(cx + r, cy + 6, 17, (242, 194, 152))
    circle(cx, cy, r, (246, 201, 160))
    # white hair only at the sides + a wisp on top
    arc(cx, cy - 6, r * 0.97, math.pi * 1.12, math.pi * 1.52, 30, HAIR_W)
    arc(cx, cy - 6, r * 0.97, math.pi * 1.48, math.pi * 1.88, 30, HAIR_W)
    arc(cx + 6, cy - r * 0.72, 34, math.pi * 1.15, math.pi * 1.75, 9, HAIR_W)
    ellipse(cx - r * 0.92, cy + 26, 15, 34, HAIR_W)
    ellipse(cx + r * 0.92, cy + 26, 15, 34, HAIR_W)
    # big soft beard
    ellipse(cx, cy + 62, 66, 58, HAIR_W)
    ellipse(cx - 40, cy + 44, 30, 40, HAIR_W)
    ellipse(cx + 40, cy + 44, 30, 40, HAIR_W)
    for dx in (-34, -12, 12, 34):
        arc(cx + dx, cy + 66, 17, math.pi * 0.15, math.pi * 0.85, 4, HAIR_WD)
    # bushy white eyebrows, peacefully closed eyes
    arc(cx - 34, cy - 26, 24, math.pi * 1.1, math.pi * 1.9, 11, HAIR_W)
    arc(cx + 34, cy - 26, 24, math.pi * 1.1, math.pi * 1.9, 11, HAIR_W)
    arc(cx - 34, cy - 4, 20, math.pi * 0.12, math.pi * 0.88, 6, INK)
    arc(cx + 34, cy - 4, 20, math.pi * 0.12, math.pi * 0.88, 6, INK)
    # round glasses slipped down his nose
    ring(cx - 34, cy + 2, 27, 5, (90, 60, 50))
    ring(cx + 34, cy + 2, 27, 5, (90, 60, 50))
    line(cx - 7, cy - 2, cx + 7, cy - 2, 5, (90, 60, 50))
    line(cx - 61, cy - 2, cx - 80, cy - 12, 4, (90, 60, 50))
    line(cx + 61, cy - 2, cx + 80, cy - 12, 4, (90, 60, 50))
    # nose, rosy cheeks, small open snoring mouth in the beard
    ellipse(cx, cy + 26, 15, 19, (238, 178, 132))
    ellipse(cx - 56, cy + 30, 17, 11, PINK, 120)
    ellipse(cx + 56, cy + 30, 17, 11, PINK, 120)
    ellipse(cx, cy + 58, 13, 16, (150, 74, 66))
    ellipse(cx, cy + 66, 8, 7, (196, 110, 104))
    # party hat slipped sideways on his head, pom-pom drooping
    poly([(cx - 58, cy - 62), (cx + 4, cy - 88), (cx - 96, cy - 138)], PURPLE)
    line(cx - 70, cy - 92, cx - 30, cy - 76, 8, GOLD)
    circle(cx - 98, cy - 140, 13, GOLD)


def back_family():
    # grandma peeking over the chair back, right
    poly([(686, 470), (786, 470), (800, 640), (672, 640)], (150, 96, 170))
    face(736, 402, 52, (238, 186, 146), HAIR_W, "bun")
    shush_mouth(736, 402, 52, (238, 186, 146))
    party_hat(736, 356, 62, 78, PINK, WHITE)
    line(694, 520, 650, 446, 34, (150, 96, 170))          # raised frozen arm
    circle(646, 438, 18, (238, 186, 146))
    # teen peeking over the chair back, left, confetti popper in hand
    poly([(232, 478), (326, 478), (338, 640), (220, 640)], (84, 160, 120))
    face(279, 408, 50, (198, 138, 96), (52, 36, 30), "curly")
    shush_mouth(279, 408, 50, (198, 138, 96))
    party_hat(279, 364, 60, 76, GOLD, RED)
    line(350, 524, 404, 452, 32, (84, 160, 120))
    circle(408, 446, 17, (198, 138, 96))
    poly([(398, 446), (436, 408), (452, 424), (416, 460)], RED)   # popper cone


def daughter_with_cake():
    # dress + body, left foreground
    poly([(168, 580), (262, 580), (300, 920), (128, 920)], (206, 70, 92))
    poly([(196, 580), (234, 580), (215, 646)], (250, 226, 210))
    for x, y in ((180, 700), (238, 742), (196, 812), (252, 858), (168, 872)):
        circle(x, y, 9, (250, 200, 190), 170)
    face(215, 512, 56, (246, 201, 160), (96, 58, 36), "long")
    ellipse(215, 512 + 30, 10, 13, (150, 70, 64))          # frozen mid-"surprise!" O
    party_hat(215, 462, 68, 88, TEAL_L, GOLD)
    # both arms stretched out carrying the cake toward grandpa
    line(252, 630, 338, 682, 36, (206, 70, 92))
    line(190, 656, 300, 716, 34, (206, 70, 92))
    circle(344, 684, 17, (246, 201, 160))
    circle(304, 718, 17, (246, 201, 160))
    cake(368, 668)


def cake(cx, cy):
    ellipse(cx, cy + 66, 118, 20, (210, 214, 220))        # tray
    ellipse(cx, cy + 60, 118, 20, (238, 240, 244))
    rrect(cx - 92, cy - 6, cx + 92, cy + 62, 12, (140, 84, 58))      # chocolate tier
    rrect(cx - 92, cy - 6, cx + 92, cy + 18, 12, (255, 244, 230))    # icing
    for x in range(cx - 78, cx + 84, 26):
        circle(x, cy + 18, 11, (255, 244, 230))
    rrect(cx - 66, cy - 58, cx + 66, cy - 2, 12, PINK)               # pink tier
    rrect(cx - 66, cy - 58, cx + 66, cy - 36, 12, WHITE)
    for x in range(cx - 52, cx + 58, 26):
        circle(x, cy - 36, 10, WHITE)
    for x in range(cx - 52, cx + 58, 26):                             # cherries
        circle(x, cy - 62, 8, RED)
        circle(x - 2, cy - 65, 3, WHITE, 170)
    for i, x in enumerate(range(cx - 44, cx + 50, 22)):               # candles
        col = [BLUE, GOLD, GREEN, PURPLE, RED][i % 5]
        rect(x - 4, cy - 104, x + 4, cy - 64, col)
        ellipse(x, cy - 116, 17, 24, GOLD, 70)                        # glow
        ellipse(x, cy - 114, 7, 13, (255, 170, 60))
        ellipse(x, cy - 110, 3.5, 7, (255, 232, 150))


def son_shushing():
    poly([(766, 592), (866, 592), (884, 920), (748, 920)], (66, 110, 190))
    rect(800, 592, 832, 920, (240, 244, 248))              # shirt stripe
    face(816, 522, 56, (222, 168, 122), (44, 32, 28), "short")
    shush_mouth(816, 522, 56, (222, 168, 122))
    party_hat(816, 472, 68, 88, RED, GOLD)
    line(782, 640, 800, 576, 36, (66, 110, 190))           # arm up to his lips
    circle(802, 566, 17, (222, 168, 122))
    line(858, 640, 928, 556, 36, (66, 110, 190))           # other arm frozen mid-wave
    circle(934, 548, 18, (222, 168, 122))
    for k in range(3):
        line(934 + (k - 1) * 11, 534, 934 + (k - 1) * 15, 508, 8, (222, 168, 122))


def kids():
    # little boy front-left, hands on cheeks, party blower drooping
    poly([(104, 828), (196, 828), (210, 980), (90, 980)], GREEN)
    face(150, 764, 50, (246, 201, 160), (70, 46, 32), "short")
    ellipse(150, 764 + 26, 9, 12, (150, 70, 64))
    party_hat(150, 720, 62, 80, BLUE, WHITE)
    line(116, 862, 104, 796, 30, GREEN)
    line(184, 862, 196, 796, 30, GREEN)
    circle(102, 790, 16, (246, 201, 160))
    circle(198, 790, 16, (246, 201, 160))
    line(158, 792, 206, 824, 9, GOLD)                      # blower tube
    poly([(206, 824), (238, 812), (240, 838)], PINK)      # blower paper
    # little girl front-right clutching a gift, whispering
    poly([(838, 832), (932, 832), (950, 980), (820, 980)], PURPLE)
    face(885, 768, 50, (198, 138, 96), (40, 28, 24), "curly")
    shush_mouth(885, 768, 50, (198, 138, 96))
    party_hat(885, 724, 62, 80, PINK, GOLD)
    line(852, 884, 812, 922, 30, PURPLE)
    line(920, 884, 952, 918, 30, PURPLE)
    gift(848, 918, 92, 72, TEAL_L, GOLD)
    gift(150, 946, 84, 62, RED, GOLD)
    gift(700, 952, 76, 56, BLUE, PINK)


def gift(x, y, wdt, hgt, rgb, ribbon):
    ellipse(x + wdt / 2, y + hgt + 4, wdt * 0.55, 10, (90, 50, 30), 90)
    rect(x, y, x + wdt, y + hgt, rgb)
    rect(x - 5, y - 12, x + wdt + 5, y + 4, rgb)
    rect(x + wdt / 2 - 7, y - 12, x + wdt / 2 + 7, y + hgt, ribbon)
    ellipse(x + wdt / 2 - 16, y - 22, 17, 10, ribbon)
    ellipse(x + wdt / 2 + 16, y - 22, 17, 10, ribbon)
    circle(x + wdt / 2, y - 16, 8, ribbon)


def confetti_and_zzz():
    cols = [RED, GOLD, TEAL_L, PINK, PURPLE, BLUE, GREEN]
    seed = 20261224
    for _ in range(150):
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
        x = 30 + seed % 964
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
        y = 120 + seed % 760
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
        ang = (seed % 180) * math.pi / 180
        ln, wd = 13, 6
        dx, dy = math.cos(ang) * ln / 2, math.sin(ang) * ln / 2
        px, py = -math.sin(ang) * wd / 2, math.cos(ang) * wd / 2
        poly([(x - dx - px, y - dy - py), (x + dx - px, y + dy - py),
              (x + dx + px, y + dy + py), (x - dx + px, y - dy + py)],
             cols[seed % len(cols)], 225)
    # Zzz drifting up from grandpa, growing as they float away
    for (zx, zy, sz, col) in ((596, 420, 26, (110, 140, 220)),
                              (640, 362, 38, (96, 120, 210)),
                              (700, 288, 54, (128, 90, 190))):
        polyline([(zx, zy), (zx + sz, zy), (zx, zy + sz), (zx + sz, zy + sz)],
                 max(6, sz // 5), col)


def draw():
    room()
    back_family()
    armchair()
    grandpa()
    daughter_with_cake()
    son_shushing()
    kids()
    confetti_and_zzz()


def write_png(path):
    # box-downsample the supersampled buffer to 1024x1024
    raw = bytearray()
    for y in range(H):
        raw.append(0)
        r0 = (2 * y) * IW * 3
        r1 = (2 * y + 1) * IW * 3
        for x in range(W):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            raw.append((buf[i0] + buf[i0 + 3] + buf[i1] + buf[i1 + 3]) >> 2)
            raw.append((buf[i0 + 1] + buf[i0 + 4] + buf[i1 + 1] + buf[i1 + 4]) >> 2)
            raw.append((buf[i0 + 2] + buf[i0 + 5] + buf[i1 + 2] + buf[i1 + 5]) >> 2)

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)
    os.chmod(path, 0o644)
    return len(png)


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    os.makedirs(out_dir, exist_ok=True)
    draw()
    path = os.path.join(out_dir, "image.png")
    size = write_png(path)
    print(f"wrote {path} ({W}x{H}, {size} bytes): grandpa napping through his surprise party")


if __name__ == "__main__":
    main()
