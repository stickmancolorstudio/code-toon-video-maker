#!/usr/bin/env python3
"""
Code Toon Video Maker
=====================
Render chibi cartoon story videos (school gym set, expressive characters,
camera zooms, props, captions, generated background music) entirely with
code. No AI video generation, no GPU, no weekly generation limit.

You describe a story in a small JSON file: scenes, where each character
stands, which pose/expression they use, and which props fly where.
The tool renders every frame with Pillow and encodes an MP4 with ffmpeg.

Usage:
    python toon_video_maker.py examples/basketball_timer.json -o out.mp4
    python toon_video_maker.py story.json -o reel.mp4 --width 720 --height 1280
    python toon_video_maker.py story.json --preview-frame 12 --preview-out frame.png
    python toon_video_maker.py story.json -o out.mp4 --audio narration.mp3
"""

import argparse
import json
import math
import os
import subprocess
import sys
import tempfile
import wave
import struct

from PIL import Image, ImageDraw, ImageFont

# --------------------------------------------------------------------------
# Stage geometry. Stories are authored on a 1280x720 stage; the renderer
# draws at SS times that size and crops/scales to the requested output,
# which gives clean anti-aliased edges and smooth camera zooms.
# --------------------------------------------------------------------------
STAGE_W, STAGE_H = 1280, 720
SS = 1.5
CW, CH = int(STAGE_W * SS), int(STAGE_H * SS)

INK = (43, 38, 92)          # dark navy outline used everywhere
WHITE = (255, 255, 255)

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
]
_font_cache = {}


def font(size):
    size = max(8, int(size * SS))
    if size not in _font_cache:
        loaded = None
        for path in FONT_CANDIDATES:
            if os.path.exists(path):
                loaded = ImageFont.truetype(path, size)
                break
        _font_cache[size] = loaded or ImageFont.load_default()
    return _font_cache[size]


def X(v):
    return v * SS


def box(x0, y0, x1, y1):
    return [X(min(x0, x1)), X(min(y0, y1)), X(max(x0, x1)), X(max(y0, y1))]


def lerp(a, b, t):
    return a + (b - a) * t


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def smooth(t):
    t = clamp(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


def ease_out(t):
    t = clamp(t, 0.0, 1.0)
    return 1 - (1 - t) ** 3


# --------------------------------------------------------------------------
# Background: school gym
# --------------------------------------------------------------------------

def draw_star(d, cx, cy, r, fill):
    pts = []
    for i in range(10):
        ang = -math.pi / 2 + i * math.pi / 5
        rad = r if i % 2 == 0 else r * 0.45
        pts.append((X(cx + rad * math.cos(ang)), X(cy + rad * math.sin(ang))))
    d.polygon(pts, fill=fill)


def draw_banner(d, cx, cy, color):
    w, h = 78, 104
    pts = [(X(cx - w / 2), X(cy - h / 2)), (X(cx + w / 2), X(cy - h / 2)),
           (X(cx + w / 2), X(cy + h / 4)), (X(cx), X(cy + h / 2)),
           (X(cx - w / 2), X(cy + h / 4))]
    shadow = [(px + X(5), py + X(6)) for px, py in pts]
    d.polygon(shadow, fill=(214, 196, 170))
    d.polygon(pts, fill=color)
    draw_star(d, cx, cy - 8, 24, WHITE)


def draw_background(school):
    img = Image.new("RGB", (CW, CH), (250, 238, 214))
    d = ImageDraw.Draw(img, "RGBA")

    # Wall with a soft vertical gradient
    for i in range(60):
        t = i / 60
        c = (int(lerp(253, 243, t)), int(lerp(243, 222, t)), int(lerp(222, 190, t)))
        d.rectangle([0, CH * 0.62 * i / 60, CW, CH * 0.62 * (i + 1) / 60 + 2], fill=c)

    # Windows
    for i in range(7):
        wx = 70 + i * 168
        d.rounded_rectangle(box(wx, 18, wx + 128, 86), radius=X(6),
                            fill=(196, 226, 243), outline=WHITE, width=int(X(5)))
        d.line([X(wx + 64), X(18), X(wx + 64), X(86)], fill=WHITE, width=int(X(4)))
        d.line([X(wx), X(52), X(wx + 128), X(52)], fill=WHITE, width=int(X(4)))

    # School sign
    sign_w = max(430, len(school) * 34 + 70)
    sx0, sx1 = 640 - sign_w / 2, 640 + sign_w / 2
    d.rounded_rectangle(box(sx0 + 6, 104, sx1 + 6, 168), radius=X(10), fill=(205, 188, 160))
    d.rounded_rectangle(box(sx0, 96, sx1, 160), radius=X(10), fill=(24, 58, 138))
    d.text((X(640), X(128)), school, font=font(44), fill=WHITE, anchor="mm")

    # Banners
    draw_banner(d, 120, 210, (232, 64, 44))
    draw_banner(d, 262, 210, (245, 183, 28))
    draw_banner(d, 1018, 210, (232, 64, 44))
    draw_banner(d, 1160, 210, (245, 183, 28))

    # Bleachers (left and right) with a blue stair gap in the middle
    for side in (-1, 1):
        for i in range(5):
            y = 292 + i * 44
            inset = i * 26
            if side < 0:
                x0, x1 = -10, 520 - inset
            else:
                x0, x1 = 760 + inset, 1290
            d.rectangle(box(x0, y, x1, y + 16), fill=(240, 150, 52))          # seat
            for px in range(int(x0) + 18, int(x1), 46):                        # seat planks
                d.line([X(px), X(y), X(px), X(y + 16)], fill=(214, 122, 38), width=int(X(3)))
            d.rectangle(box(x0, y + 16, x1, y + 42), fill=(112, 116, 128))     # riser
            d.rectangle(box(x0, y + 38, x1, y + 44), fill=(30, 90, 200))       # blue trim
    # Centre stairs
    d.polygon([(X(540), X(292)), (X(740), X(292)), (X(695), X(512)), (X(585), X(512))],
              fill=(22, 96, 216))
    for i in range(5):
        sy = 322 + i * 42
        sx0 = 540 + (585 - 540) * (sy - 292) / 220
        sx1 = 740 - (740 - 695) * (sy - 292) / 220
        d.line([X(sx0), X(sy), X(sx1), X(sy)], fill=(16, 72, 170), width=int(X(5)))

    # Basketball hoop
    d.rounded_rectangle(box(578, 168, 702, 252), radius=X(6), fill=WHITE,
                        outline=(210, 205, 195), width=int(X(3)))
    d.rectangle(box(616, 198, 664, 236), outline=(232, 84, 44), width=int(X(5)))
    d.ellipse(box(618, 240, 662, 254), outline=(232, 84, 44), width=int(X(5)))
    for i in range(5):  # net
        nx = 622 + i * 9
        d.line([X(nx), X(250), X(640 + (nx - 640) * 0.45), X(288)],
               fill=(240, 240, 240), width=int(X(2.5)))
    d.line([X(624), X(268), X(656), X(268)], fill=(240, 240, 240), width=int(X(2)))

    # Wooden floor
    floor_top = 500
    for i in range(40):
        t = i / 40
        c = (int(lerp(238, 224, t)), int(lerp(178, 150, t)), int(lerp(104, 78, t)))
        y0 = floor_top + (STAGE_H - floor_top) * i / 40
        y1 = floor_top + (STAGE_H - floor_top) * (i + 1) / 40
        d.rectangle(box(0, y0, STAGE_W, y1 + 2), fill=c)
    for i in range(9):  # plank rows, spacing grows toward the viewer
        y = floor_top + 8 + (i ** 1.55) * 4.6
        if y < STAGE_H:
            d.line([0, X(y), CW, X(y)], fill=(196, 128, 66), width=int(X(2.5)))
    for i in range(-8, 9):  # converging plank seams
        d.line([X(640 + i * 74), X(floor_top), X(640 + i * 190), X(STAGE_H)],
               fill=(205, 140, 76), width=int(X(2)))
    # Court markings
    d.ellipse(box(370, 612, 910, 792), fill=(22, 96, 216))
    d.ellipse(box(370, 612, 910, 792), outline=WHITE, width=int(X(6)))
    d.line([X(640), X(560), X(640), X(720)], fill=WHITE, width=int(X(6)))
    d.line([X(0), X(560), X(1280), X(560)], fill=WHITE, width=int(X(5)))
    return img


# --------------------------------------------------------------------------
# Characters
# --------------------------------------------------------------------------

OUTFITS = {
    "hero":  dict(torso=(243, 116, 32), sleeves=(253, 240, 214), pants=(38, 48, 84),
                  trim=(255, 255, 255), star=(255, 196, 32), kind="varsity"),
    "girl":  dict(torso=(128, 62, 168), sleeves=(128, 62, 168), pants=(40, 40, 56),
                  trim=(255, 196, 32), star=(255, 196, 32), kind="jacket"),
    "rival": dict(torso=(28, 158, 92), sleeves=(255, 255, 255), pants=(28, 158, 92),
                  trim=(255, 255, 255), star=None, kind="jersey"),
    "coach": dict(torso=(34, 58, 112), sleeves=(34, 58, 112), pants=(34, 58, 112),
                  trim=(232, 64, 44), star=None, kind="tracksuit"),
    "kid1":  dict(torso=(64, 150, 220), sleeves=(64, 150, 220), pants=(60, 60, 80),
                  trim=(255, 255, 255), star=None, kind="jacket"),
    "kid2":  dict(torso=(240, 90, 120), sleeves=(240, 90, 120), pants=(60, 60, 80),
                  trim=(255, 255, 255), star=None, kind="jacket"),
    "kid3":  dict(torso=(250, 180, 40), sleeves=(250, 180, 40), pants=(60, 60, 80),
                  trim=(255, 255, 255), star=None, kind="jacket"),
}

# Hand targets per pose: (left hand, right hand) in character-local units.
# Origin = ground under the character, character is ~255 units tall.
POSES = {
    "idle":       ((-58, -78), (58, -78)),
    "hip":        ((-52, -86), (52, -86)),
    "wave":       ((-58, -78), (66, -212)),
    "celebrate":  ((-72, -216), (72, -216)),
    "think":      ((-52, -86), (26, -158)),
    "point":      ((-58, -78), (96, -132)),
    "crossed":    ((36, -92), (-36, -106)),
    "clap":       ((-16, -122), (16, -122)),
    "whisper":    ((-52, -86), (30, -166)),
    "surprised":  ((-84, -168), (84, -168)),
    "shrug":      ((-88, -118), (88, -118)),
    "shoot":      ((-58, -84), (58, -232)),
    "hold":       ((-58, -78), (74, -138)),
    "salute":     ((-58, -78), (44, -204)),
    "run":        ((-30, -96), (66, -140)),
    "cover_mouth": ((-52, -86), (24, -162)),
    "kneel":      ((-24, -26), (24, -26)),
}


def thick_line(d, p0, p1, width, fill, outline=False):
    if outline:
        thick_line(d, p0, p1, width + 7, INK)
    d.line([X(p0[0]), X(p0[1]), X(p1[0]), X(p1[1])], fill=fill, width=int(X(width)))
    for p in (p0, p1):
        r = width / 2
        d.ellipse(box(p[0] - r, p[1] - r, p[0] + r, p[1] + r), fill=fill)


def draw_face(d, cx, cy, r, expression, girl=False, coach=False):
    eye_y = cy + r * 0.08
    eye_dx = r * 0.38
    if expression == "cool":
        for s in (-1, 1):
            ex = cx + s * eye_dx
            d.pieslice(box(ex - r * 0.24, eye_y - r * 0.20, ex + r * 0.24, eye_y + r * 0.26),
                       start=0, end=180, fill=INK)
            d.line([X(ex - r * 0.28), X(eye_y - r * 0.06), X(ex + r * 0.28), X(eye_y - r * 0.06)],
                   fill=INK, width=int(X(4)))
            if girl:
                d.line([X(ex + s * r * 0.26), X(eye_y - r * 0.04),
                        X(ex + s * r * 0.40), X(eye_y - r * 0.16)], fill=INK, width=int(X(3.5)))
        # confident smirk
        d.arc(box(cx - r * 0.22, cy + r * 0.30, cx + r * 0.30, cy + r * 0.66),
              start=15, end=130, fill=INK, width=int(X(4.5)))
    elif expression in ("happy", "surprised"):
        for s in (-1, 1):
            ex = cx + s * eye_dx
            d.ellipse(box(ex - r * 0.17, eye_y - r * 0.26, ex + r * 0.17, eye_y + r * 0.26), fill=INK)
            d.ellipse(box(ex - r * 0.05, eye_y - r * 0.20, ex + r * 0.09, eye_y - r * 0.02), fill=WHITE)
            if girl:
                d.line([X(ex + s * r * 0.16), X(eye_y - r * 0.20),
                        X(ex + s * r * 0.32), X(eye_y - r * 0.34)], fill=INK, width=int(X(3.5)))
        # brows up
        for s in (-1, 1):
            ex = cx + s * eye_dx
            d.arc(box(ex - r * 0.24, eye_y - r * 0.62, ex + r * 0.24, eye_y - r * 0.28),
                  start=200, end=340, fill=INK, width=int(X(4)))
        if expression == "happy":
            d.pieslice(box(cx - r * 0.26, cy + r * 0.28, cx + r * 0.26, cy + r * 0.78),
                       start=0, end=180, fill=(146, 52, 44))
            d.pieslice(box(cx - r * 0.16, cy + r * 0.52, cx + r * 0.16, cy + r * 0.78),
                       start=0, end=180, fill=(240, 120, 120))
        else:
            d.ellipse(box(cx - r * 0.13, cy + r * 0.40, cx + r * 0.13, cy + r * 0.68), fill=(146, 52, 44))
        # blush
        for s in (-1, 1):
            bx = cx + s * r * 0.62
            d.ellipse(box(bx - r * 0.16, cy + r * 0.34, bx + r * 0.16, cy + r * 0.52),
                      fill=(255, 190, 180, 160))
    elif expression == "sad":
        for s in (-1, 1):
            ex = cx + s * eye_dx
            d.arc(box(ex - r * 0.22, eye_y - r * 0.10, ex + r * 0.22, eye_y + r * 0.26),
                  start=200, end=340, fill=INK, width=int(X(4.5)))
            d.line([X(ex - r * 0.24), X(eye_y - r * 0.30), X(ex + r * 0.20), X(eye_y - r * 0.16)],
                   fill=INK, width=int(X(4)))
        d.arc(box(cx - r * 0.20, cy + r * 0.52, cx + r * 0.20, cy + r * 0.84),
              start=200, end=340, fill=INK, width=int(X(4.5)))
    else:  # determined
        for s in (-1, 1):
            ex = cx + s * eye_dx
            d.ellipse(box(ex - r * 0.15, eye_y - r * 0.18, ex + r * 0.15, eye_y + r * 0.20), fill=INK)
            d.line([X(ex - r * 0.28), X(eye_y - r * 0.34 - (r * 0.08 if s < 0 else 0)),
                    X(ex + r * 0.28), X(eye_y - r * 0.34 - (0 if s < 0 else r * 0.08))],
                   fill=INK, width=int(X(5)))
        d.line([X(cx - r * 0.16), X(cy + r * 0.52), X(cx + r * 0.16), X(cy + r * 0.52)],
               fill=INK, width=int(X(4.5)))
    if coach:  # moustache
        d.pieslice(box(cx - r * 0.42, cy + r * 0.34, cx + r * 0.42, cy + r * 0.72),
                   start=0, end=180, fill=(70, 48, 36))


def draw_hair(d, cx, cy, r, style):
    if style == "cap":
        d.pieslice(box(cx - r * 1.02, cy - r * 1.18, cx + r * 1.02, cy + r * 0.30),
                   start=180, end=360, fill=(232, 64, 44))
        d.rounded_rectangle(box(cx - r * 1.06, cy - r * 0.52, cx + r * 1.06, cy - r * 0.30),
                            radius=X(8), fill=(255, 255, 255))
        return
    if style == "buns":
        d.ellipse(box(cx - r * 1.22, cy - r * 1.34, cx - r * 0.38, cy - r * 0.50),
                  fill=(34, 30, 44), outline=INK, width=max(1, int(X(3))))
        d.ellipse(box(cx + r * 0.38, cy - r * 1.34, cx + r * 1.22, cy - r * 0.50),
                  fill=(244, 114, 150), outline=INK, width=max(1, int(X(3))))
        d.pieslice(box(cx - r * 1.0, cy - r * 1.16, cx + r * 1.0, cy + r * 0.1),
                   start=180, end=360, fill=(34, 30, 44))
        # teal earring
        d.polygon([(X(cx - r * 0.98), X(cy + r * 0.28)), (X(cx - r * 0.80), X(cy + r * 0.28)),
                   (X(cx - r * 0.89), X(cy + r * 0.52))], fill=(30, 190, 170))
        return
    color = (84, 54, 38) if style == "curly_brown" else (34, 30, 52)
    # cluster of curls along the top of the head
    for i in range(9):
        ang = math.pi * (0.08 + 0.84 * i / 8)
        hx = cx - math.cos(ang) * r * 0.82
        hy = cy - math.sin(ang) * r * 0.86
        hr = r * (0.30 + 0.07 * math.sin(i * 2.3))
        d.ellipse(box(hx - hr, hy - hr, hx + hr, hy + hr), fill=color,
                  outline=INK, width=max(1, int(X(2.5))))
    for i in range(6):
        ang = math.pi * (0.16 + 0.68 * i / 5)
        hx = cx - math.cos(ang) * r * 0.55
        hy = cy - math.sin(ang) * r * 0.92
        hr = r * 0.30
        d.ellipse(box(hx - hr, hy - hr, hx + hr, hy + hr), fill=color,
                  outline=INK, width=max(1, int(X(2.5))))


def draw_character(d, x, y, scale, outfit_name, hair, pose, expression,
                   flip=False, phase=0.0, airborne=False):
    """Draw one chibi character with feet at (x, y) on the stage."""
    o = OUTFITS.get(outfit_name, OUTFITS["hero"])
    s = scale
    f = -1 if flip else 1

    def P(lx, ly):
        return (x + lx * s * f, y + ly * s)

    # Ground shadow (shrinks when airborne)
    sh = 62 * s * (0.72 if airborne else 1.0)
    d.ellipse(box(x - sh, y - 10 * s, x + sh, y + 12 * s), fill=(120, 70, 30, 90))

    kneel = pose == "kneel"
    body_dy = 34 if kneel else 0
    run_swing = math.sin(phase * 14) if pose == "run" else 0

    # Legs
    if kneel:
        d.rounded_rectangle(box(*P(-40, -34), *P(6, -4)), radius=X(12 * s), fill=o["pants"])
        d.rounded_rectangle(box(*P(-4, -30), *P(44, -2)), radius=X(12 * s), fill=o["pants"])
        for sx in (-38, 30):
            d.rounded_rectangle(box(*P(sx, -14), *P(sx + 34, 0)), radius=X(7 * s),
                                fill=WHITE, outline=INK, width=max(1, int(X(2.5 * s))))
    else:
        for side in (-1, 1):
            hip = P(side * 22, -58 + body_dy)
            if pose == "run":
                foot = P(side * 22 + run_swing * side * 34, -6 - abs(run_swing) * 16)
            elif airborne:
                foot = P(side * 26, -34 + (10 if side > 0 else -4))
                knee = P(side * 40, -66)
                thick_line(d, hip, knee, 30 * s, o["pants"])
                thick_line(d, knee, foot, 26 * s, o["pants"])
            else:
                foot = P(side * 24, -6)
                thick_line(d, hip, foot, 30 * s, o["pants"])
            if pose == "run":
                knee = P(side * 22 + run_swing * side * 20, -44)
                thick_line(d, hip, knee, 30 * s, o["pants"])
                thick_line(d, knee, foot, 26 * s, o["pants"])
            # shoe
            d.rounded_rectangle(box(foot[0] - 20 * s, foot[1] - 12 * s,
                                    foot[0] + 24 * s, foot[1] + 2 * s),
                                radius=X(8 * s), fill=WHITE, outline=INK,
                                width=max(1, int(X(2.5 * s))))
            d.line([X(foot[0] - 20 * s), X(foot[1] - 2 * s), X(foot[0] + 24 * s), X(foot[1] - 2 * s)],
                   fill=(240, 150, 52), width=max(1, int(X(3 * s))))
        if o["kind"] == "jersey":  # shorts over upper legs
            d.rounded_rectangle(box(*P(-46, -84), *P(46, -44)), radius=X(10 * s), fill=o["pants"])
            d.rectangle(box(*P(-46, -52), *P(46, -44)), fill=WHITE)

    # Torso
    torso_top, torso_bot = -140 + body_dy, -52 + body_dy
    d.rounded_rectangle(box(*P(-50, torso_top), *P(50, torso_bot)), radius=X(20 * s),
                        fill=o["torso"], outline=INK, width=max(1, int(X(3 * s))))
    if o["kind"] == "varsity":
        d.line([X(x), X(y + torso_top * s), X(x), X(y + torso_bot * s)],
               fill=WHITE, width=max(1, int(X(4 * s))))
        for i in range(3):
            by = y + (torso_top + 26 + i * 26) * s
            d.ellipse(box(x - 5 * s, by - 5 * s, x + 5 * s, by + 5 * s), fill=WHITE)
        d.rectangle(box(*P(-50, torso_bot - 12), *P(50, torso_bot)), fill=(253, 240, 214))
    elif o["kind"] == "jacket" and outfit_name == "girl":
        d.polygon([(X(x - 16 * s), X(y + torso_top * s)), (X(x + 16 * s), X(y + torso_top * s)),
                   (X(x + 13 * s), X(y + torso_bot * s)), (X(x - 13 * s), X(y + torso_bot * s))],
                  fill=(255, 196, 32))
    elif o["kind"] == "jersey":
        d.text((X(x), X(y + (torso_top + 44) * s)), "23", font=font(44 * s),
               fill=WHITE, anchor="mm")
        d.rectangle(box(*P(-50, torso_top), *P(50, torso_top + 10)), fill=WHITE)
    elif o["kind"] == "tracksuit":
        d.line([X(x), X(y + torso_top * s), X(x), X(y + torso_bot * s)],
               fill=WHITE, width=max(1, int(X(4 * s))))
        d.rounded_rectangle(box(*P(-30, torso_top - 16), *P(30, torso_top + 14)),
                            radius=X(12 * s), fill=(232, 64, 44))
    if o.get("star"):
        draw_star(d, x + 30 * s * f, y + (torso_top + 34) * s, 13 * s, o["star"])

    # Arms (drawn after torso so crossed/whisper poses read clearly)
    left_hand, right_hand = POSES.get(pose, POSES["idle"])
    if pose == "wave":
        right_hand = (66 + math.sin(phase * 10) * 12, -212)
    if pose == "run":
        left_hand = (-30 - run_swing * 26, -96)
        right_hand = (66 + run_swing * 20, -140)
    if pose == "clap":
        gap = 10 + abs(math.sin(phase * 9)) * 16
        left_hand, right_hand = (-gap, -122), (gap, -122)
    for side, hand in ((-1, left_hand), (1, right_hand)):
        shoulder = P(side * 46, torso_top + 16)
        hp = P(hand[0], hand[1] + body_dy)
        elbow = ((shoulder[0] + hp[0]) / 2 + side * 14 * s * f,
                 (shoulder[1] + hp[1]) / 2 + 12 * s)
        thick_line(d, shoulder, elbow, 27 * s, o["sleeves"], outline=True)
        thick_line(d, elbow, hp, 24 * s, o["sleeves"], outline=True)
        # cuff + hand
        d.ellipse(box(hp[0] - 15 * s, hp[1] - 15 * s, hp[0] + 15 * s, hp[1] + 15 * s),
                  fill=WHITE, outline=INK, width=max(1, int(X(2.5 * s))))

    # Head
    head_r = 60 * s
    head_cy = y + (-196 + body_dy) * s
    d.ellipse(box(x - head_r, head_cy - head_r, x + head_r, head_cy + head_r),
              fill=WHITE, outline=INK, width=max(1, int(X(3.5 * s))))
    draw_face(d, x, head_cy, head_r, expression,
              girl=(outfit_name == "girl"), coach=(outfit_name == "coach"))
    draw_hair(d, x, head_cy, head_r, hair)
    return P(right_hand[0], right_hand[1] + body_dy)  # right hand pos (for props)


# --------------------------------------------------------------------------
# Props
# --------------------------------------------------------------------------

def draw_ball(d, x, y, r=26, spin=0.0):
    d.ellipse(box(x - r, y - r, x + r, y + r), fill=(243, 130, 40), outline=INK,
              width=max(1, int(X(3))))
    d.line([X(x - r), X(y), X(x + r), X(y)], fill=INK, width=max(1, int(X(2.5))))
    d.line([X(x), X(y - r), X(x), X(y + r)], fill=INK, width=max(1, int(X(2.5))))
    d.arc(box(x - r * 1.5, y - r, x - r * 0.2, y + r), start=300, end=60, fill=INK,
          width=max(1, int(X(2.5))))
    d.arc(box(x + r * 0.2, y - r, x + r * 1.5, y + r), start=120, end=240, fill=INK,
          width=max(1, int(X(2.5))))


def draw_paper(d, x, y, r=15):
    pts = []
    for i in range(9):
        ang = i * math.pi * 2 / 9
        rad = r * (0.75 + 0.3 * math.sin(i * 3.7))
        pts.append((X(x + rad * math.cos(ang)), X(y + rad * math.sin(ang))))
    d.polygon(pts, fill=(252, 250, 244), outline=(190, 185, 175))


def draw_bin(d, x, y):
    d.polygon([(X(x - 40), X(y - 108)), (X(x + 40), X(y - 108)),
               (X(x + 32), X(y)), (X(x - 32), X(y))], fill=(28, 110, 220), outline=INK)
    d.rounded_rectangle(box(x - 46, y - 124, x + 46, y - 100), radius=X(10),
                        fill=(22, 96, 216), outline=INK, width=max(1, int(X(3))))
    d.rounded_rectangle(box(x - 18, y - 66, x + 18, y - 52), radius=X(4), fill=WHITE)


def draw_timer(d, x, y, text="10:00", pulse=0.0):
    # glowing orb
    for r, alpha in ((34, 60), (26, 110), (19, 255)):
        rr = r + pulse * 4
        d.ellipse(box(x - rr, y - rr, x + rr, y + rr), fill=(64, 220, 245, alpha))
    d.ellipse(box(x - 9, y - 12, x + 4, y + 1), fill=(220, 252, 255, 230))
    # hologram label
    tw = 108
    d.rounded_rectangle(box(x - tw / 2, y - 96, x + tw / 2, y - 44), radius=X(10),
                        fill=(10, 34, 52, 235))
    d.text((X(x), X(y - 70)), text, font=font(34), fill=(84, 232, 250), anchor="mm")


def draw_speed_lines(d, x, y, direction=-1, phase=0.0):
    for i in range(6):
        ly = y - 190 + i * 34
        off = (phase * 260 + i * 47) % 120
        x0 = x + direction * (70 + off)
        x1 = x0 + direction * (90 - i * 8)
        color = (64, 200, 240) if i % 2 else (255, 210, 80)
        d.line([X(x0), X(ly), X(x1), X(ly)], fill=color, width=int(X(5)))


def draw_sparkles(d, x, y, phase):
    for i in range(7):
        ang = i * math.pi * 2 / 7 + phase * 0.7
        sx, sy = x + math.cos(ang) * 120, y + math.sin(ang) * 70
        r = 9 + 5 * math.sin(phase * 6 + i)
        draw_star(d, sx, sy, r, (255, 214, 64))


def draw_crowd(d, phase):
    outfits = ["kid1", "kid2", "kid3", "hero", "girl", "rival", "kid2", "kid1"]
    hairs = ["curly_black", "buns", "curly_brown", "curly_brown",
             "buns", "curly_black", "buns", "curly_black"]
    for i, (outfit, hair) in enumerate(zip(outfits, hairs)):
        cx = 230 + i * 117
        bob = abs(math.sin(phase * 5 + i * 1.3)) * 12
        draw_character(d, cx, 528 - bob, 0.55, outfit, hair,
                       "celebrate" if i % 3 == 0 else "wave", "happy", phase=phase + i)


# --------------------------------------------------------------------------
# Frame rendering from a story dict
# --------------------------------------------------------------------------

class Renderer:
    def __init__(self, story):
        self.story = story
        self.bg = draw_background(story.get("school", "SUNRISE HIGH"))
        self.characters = story.get("characters", {})

    def scene_at(self, t):
        scenes = self.story["scenes"]
        for sc in scenes:
            if sc["start"] <= t < sc["end"]:
                return sc
        return scenes[-1]

    def frame(self, t, out_w, out_h):
        sc = self.scene_at(t)
        dur = max(0.01, sc["end"] - sc["start"])
        p = clamp((t - sc["start"]) / dur, 0, 1)
        img = self.bg.copy()
        d = ImageDraw.Draw(img, "RGBA")

        if sc.get("crowd"):
            draw_crowd(d, t)

        # Static props first (bin etc.)
        hand_positions = {}
        actors = sc.get("actors", {})
        # Draw back-to-front by ground y
        ordered = sorted(actors.items(), key=lambda kv: kv[1].get("to", kv[1].get("from", [0, 0]))[1])
        for name, act in ordered:
            spec = self.characters.get(name, {})
            frm = act.get("from", act.get("to", [640, 640]))
            to = act.get("to", frm)
            mp = smooth(p) if act.get("move", True) else 0
            x = lerp(frm[0], to[0], mp)
            y = lerp(frm[1], to[1], mp)
            jump = act.get("jump", 0)
            airborne = False
            if jump:
                y -= math.sin(math.pi * clamp(p, 0, 1)) * jump
                airborne = 0.08 < p < 0.92
            bob = math.sin(t * 3.2 + hash(name) % 7) * act.get("bob", 3)
            if act.get("pose") in ("celebrate", "wave") and not airborne:
                bob = -abs(math.sin(t * 6 + hash(name) % 5)) * 10
            if act.get("speed_lines"):
                draw_speed_lines(d, x, y, direction=act.get("speed_dir", -1), phase=t)
            hand = draw_character(
                d, x, y + bob, act.get("scale", 1.0),
                spec.get("outfit", name), spec.get("hair", "curly_brown"),
                act.get("pose", "idle"), act.get("expression", "cool"),
                flip=act.get("flip", False), phase=t, airborne=airborne)
            hand_positions[name] = hand
            if act.get("sparkles"):
                draw_sparkles(d, x, y - 170, t)

        # Animated props
        for prop in sc.get("props", []):
            p0 = prop.get("start", sc["start"])
            p1 = prop.get("end", sc["end"])
            if t < p0:
                continue
            pp = clamp((t - p0) / max(0.01, p1 - p0), 0, 1)
            kind = prop["type"]
            if kind == "bin":
                draw_bin(d, prop["at"][0], prop["at"][1])
            elif kind in ("ball", "paper"):
                frm, to = prop["from"], prop["to"]
                x = lerp(frm[0], to[0], pp)
                y = lerp(frm[1], to[1], pp) - math.sin(math.pi * pp) * prop.get("arc", 120)
                if pp >= 1 and prop.get("bounce"):
                    y -= abs(math.sin((t - p1) * 9)) * 26 * max(0.0, 1 - (t - p1))
                if kind == "ball":
                    draw_ball(d, x, y, prop.get("r", 26))
                else:
                    draw_paper(d, x, y)
            elif kind == "timer":
                anchor = prop.get("anchor")
                if anchor and anchor in hand_positions:
                    hx, hy = hand_positions[anchor]
                else:
                    hx, hy = prop.get("at", [640, 400])
                draw_timer(d, hx, hy, prop.get("text", "10:00"),
                           pulse=math.sin(t * 5) * 0.5 + 0.5)
            elif kind == "ball_at":
                draw_ball(d, prop["at"][0], prop["at"][1], prop.get("r", 26))

        # Caption pill
        caption = sc.get("caption", "")
        if caption:
            fnt = font(34)
            tw = d.textlength(caption, font=fnt) / SS
            cx = 640
            d.rounded_rectangle(box(cx - tw / 2 - 26, 636, cx + tw / 2 + 26, 692),
                                radius=X(28), fill=(16, 20, 44, 225))
            d.text((X(cx), X(664)), caption, font=fnt, fill=WHITE, anchor="mm")

        # Camera crop
        cam = sc.get("camera", {})
        zoom = lerp(cam.get("zoom_from", cam.get("zoom", 1.0)),
                    cam.get("zoom_to", cam.get("zoom", 1.0)), smooth(p))
        cx = cam.get("x", 640)
        cy = cam.get("y", 360)
        aspect = out_w / out_h
        crop_h = CH / zoom
        crop_w = crop_h * aspect
        if crop_w > CW:
            crop_w = CW
            crop_h = crop_w / aspect
        x0 = clamp(X(cx) - crop_w / 2, 0, CW - crop_w)
        y0 = clamp(X(cy) - crop_h / 2, 0, CH - crop_h)
        cropped = img.crop((int(x0), int(y0), int(x0 + crop_w), int(y0 + crop_h)))
        return cropped.resize((out_w, out_h), Image.LANCZOS)


# --------------------------------------------------------------------------
# Generated background music (simple cheerful arpeggio, no audio files needed)
# --------------------------------------------------------------------------

def synth_music(path, duration):
    sr = 44100
    chords = [  # Am, F, C, G  (root, notes)
        (110.0, [220.0, 261.63, 329.63, 440.0]),
        (87.31, [174.61, 220.0, 261.63, 349.23]),
        (130.81, [261.63, 329.63, 392.0, 523.25]),
        (98.0, [196.0, 246.94, 293.66, 392.0]),
    ]
    beat = 0.42
    total = int(duration * sr)
    samples = [0.0] * total

    def add_tone(freq, start, length, vol):
        s0 = int(start * sr)
        n = int(length * sr)
        for i in range(n):
            idx = s0 + i
            if idx >= total:
                break
            env = math.exp(-3.2 * i / n)
            samples[idx] += vol * env * (math.sin(2 * math.pi * freq * i / sr)
                                          + 0.35 * math.sin(4 * math.pi * freq * i / sr))

    t = 0.0
    step = 0
    while t < duration:
        root, notes = chords[(step // 8) % 4]
        if step % 8 == 0:
            add_tone(root, t, beat * 7, 0.20)
        add_tone(notes[step % 4] * (2 if step % 16 >= 12 else 1), t, beat * 1.6, 0.16)
        t += beat / 2
        step += 1

    peak = max(0.01, max(abs(s) for s in samples))
    gain = 0.85 / peak
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        frames = b"".join(struct.pack("<h", int(clamp(s * gain, -1, 1) * 32767))
                           for s in samples)
        w.writeframes(frames)


# --------------------------------------------------------------------------
# Main render pipeline
# --------------------------------------------------------------------------

def render(story, out_path, out_w, out_h, fps, audio=None, music=True):
    duration = story.get("duration") or max(sc["end"] for sc in story["scenes"])
    renderer = Renderer(story)
    n_frames = int(duration * fps)

    with tempfile.TemporaryDirectory() as tmp:
        music_path = None
        if music:
            music_path = os.path.join(tmp, "music.wav")
            synth_music(music_path, duration)

        cmd = ["ffmpeg", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-s", f"{out_w}x{out_h}", "-r", str(fps), "-i", "-"]
        inputs = []
        if audio:
            cmd += ["-i", audio]
            inputs.append("audio")
        if music_path:
            cmd += ["-i", music_path]
            inputs.append("music")
        if inputs:
            if len(inputs) == 2:
                cmd += ["-filter_complex",
                        "[1:a]volume=1.0[a1];[2:a]volume=0.35[a2];"
                        "[a1][a2]amix=inputs=2:duration=first[aout]",
                        "-map", "0:v", "-map", "[aout]"]
            else:
                cmd += ["-map", "0:v", "-map", "1:a"]
            cmd += ["-c:a", "aac", "-b:a", "160k", "-shortest"]
        cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "19",
                "-preset", "medium", "-movflags", "+faststart", out_path]

        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE,
                                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        try:
            for i in range(n_frames):
                frame = renderer.frame(i / fps, out_w, out_h)
                proc.stdin.write(frame.tobytes())
                if i % (fps * 5) == 0:
                    print(f"  rendered {i // fps}s / {int(duration)}s", flush=True)
        finally:
            proc.stdin.close()
        err = proc.stderr.read().decode("utf-8", "ignore")
        proc.wait()
        if proc.returncode != 0:
            raise RuntimeError(f"ffmpeg failed:\n{err[-2000:]}")
    print(f"Done: {out_path} ({duration:.1f}s, {out_w}x{out_h}, {fps}fps)")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Render a code-made cartoon story video from a JSON story file.")
    ap.add_argument("story", help="Path to the story JSON file")
    ap.add_argument("-o", "--output", default="toon-video.mp4", help="Output MP4 path")
    ap.add_argument("--width", type=int, default=1280)
    ap.add_argument("--height", type=int, default=720)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--audio", help="Optional narration audio file to mix in")
    ap.add_argument("--no-music", action="store_true", help="Skip generated background music")
    ap.add_argument("--preview-frame", type=float, help="Render one frame at this second and exit")
    ap.add_argument("--preview-out", default="preview.png")
    args = ap.parse_args(argv)

    with open(args.story, encoding="utf-8") as fh:
        story = json.load(fh)

    if args.preview_frame is not None:
        frame = Renderer(story).frame(args.preview_frame, args.width, args.height)
        frame.save(args.preview_out)
        print(f"Preview frame saved: {args.preview_out}")
        return 0

    render(story, args.output, args.width, args.height, args.fps,
           audio=args.audio, music=not args.no_music)
    return 0


if __name__ == "__main__":
    sys.exit(main())
