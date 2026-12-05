#!/usr/bin/env python3
"""
Generate the pixel art animation (.anim) and menu icons for Hagemi Eyes (Gemini-chan).

By default the frames come from `tools/hagemi_frames.py`: 12 cleaned 72x16 key frames
(`tools/art/hagemi_keys.png`, from Codex concept sheets) animated by moving their own pixels,
plus a `<name>_out` / `<name>_in` blink-through transition per expression. The encoder and the
icons live here. `--legacy` renders the earlier procedural art below instead:

Composition of the legacy art (72x16 front display):
  - Center 36x16 face band (x=18..53): exact moe anime pixel-art proportions (11x12 tall jewel eyes,
    9x11 heterochromia irises, minimal shaded sclera, swooping warm-edged eyelashes, delicate eyelid
    crease, asymmetric sweeping lavender bangs, subtle cheek blush, and cute 2px nose dot).
  - Left & right 18px wings (x=0..17, x=54..71): flowing layered periwinkle->lavender->lilac anime
    hair locks, Hagemi's iridescent 4-point Gemini star hairpin on the right temple, and soft dark
    starlight outer padding that blends seamlessly into the BUSY Bar's black bezel.

Produces:
  - src/animations/hagemi_eyes.anim  (72x16 RGB888 BUSY Bar bicycle1 animation with 12 named sections)
  - src/appmeta/icon_front_8x8.png   (8x8 RGBA front menu icon)
  - src/appmeta/icon_back_11x11.png  (11x11 RGBA grayscale back menu icon)
"""

from __future__ import annotations

import argparse
import math
import struct
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Callable, Tuple

from PIL import Image

W = 72
H = 16
FPS = 10

RGBA = Tuple[int, int, int, int]
RGB = Tuple[int, int, int]


def hx(code: str) -> RGB:
    code = code.lstrip("#")
    return (int(code[0:2], 16), int(code[2:4], 16), int(code[4:6], 16))


def lerp_rgb(a: RGB, b: RGB, t: float) -> RGB:
    t = max(0.0, min(1.0, t))
    return (
        int(round(a[0] + (b[0] - a[0]) * t)),
        int(round(a[1] + (b[1] - a[1]) * t)),
        int(round(a[2] + (b[2] - a[2]) * t)),
    )


# ---------------------------------------------------------------------------
# Authentic Anime Pixel-Art Palette (Hagemi / Gemini-chan)
# ---------------------------------------------------------------------------
PAL = {
    # Outer bezel-blending midnight cosmos background
    "bg_void": hx("#0B0918"),
    "bg_glow": hx("#161230"),
    # Hair: dark violet-indigo lineart -> periwinkle blue -> lavender -> pastel lilac tips
    "hair_line": hx("#231C4A"),
    "hair_deep": hx("#38367C"),
    "hair_dark": hx("#5158B8"),
    "hair_mid": hx("#7482F8"),
    "hair_light": hx("#9F8EFF"),
    "hair_tip": hx("#D292FF"),
    "hair_shine": hx("#DCE8FF"),
    # Skin: crisp bright anime porcelain peach with soft rose-lavender shadows
    "skin": hx("#FFE8E0"),
    "skin_warm": hx("#FAD2C8"),
    "skin_shadow": hx("#E6B4AE"),
    "skin_hair_sh": hx("#D4A2B8"),
    "nose_dot": hx("#E2A4A2"),
    "blush_soft": hx("#FFA2BA"),
    "blush_strong": hx("#FF6C96"),
    "blush_hot": hx("#FF4274"),
    # Eyelashes & crease: deep plum-espresso core with warm crimson-berry anti-aliased edges
    "lash_core": hx("#1A0D1E"),
    "lash_dark": hx("#361838"),
    "lash_warm": hx("#782C4A"),
    "lash_soft": hx("#B86B82"),
    "crease": hx("#C08A98"),
    "brow_dark": hx("#3B2D74"),
    "brow": hx("#6256AC"),
    # Sclera: luminous white with cool periwinkle-lavender cast shadow under upper lash
    "sclera": hx("#FFFFFF"),
    "sclera_mid": hx("#EAE2F2"),
    "sclera_sh": hx("#BFB6D4"),
    # Left Eye (Viewer's Left): Jewel Magenta-Orchid Heterochromia
    "mag_rim": hx("#440B52"),
    "mag_sh": hx("#5A0E66"),
    "mag_pup": hx("#2A0436"),
    "mag_deep": hx("#8E1674"),
    "mag_mid": hx("#DC2692"),
    "mag_brt": hx("#FF66C2"),
    "mag_glw": hx("#FFB8EC"),
    "mag_core": hx("#FFE4F8"),
    # Right Eye (Viewer's Right): Jewel Golden-Amber Heterochromia
    "gld_rim": hx("#542406"),
    "gld_sh": hx("#703208"),
    "gld_pup": hx("#361402"),
    "gld_deep": hx("#A8540A"),
    "gld_mid": hx("#EA9414"),
    "gld_brt": hx("#FFD838"),
    "gld_glw": hx("#FFF29A"),
    "gld_core": hx("#FFFCE2"),
    # Catchlights & Iridescent Gemini Star Hairpin
    "white": hx("#FFFFFF"),
    "star_cyan": hx("#64EEFF"),
    "star_blue": hx("#789EFF"),
    "star_lilac": hx("#E28EFF"),
    "star_gold": hx("#FFE66A"),
    # Emotion FX
    "heart_pink": hx("#FF4B8E"),
    "heart_light": hx("#FFAED2"),
    "sweat_cyan": hx("#80EEFF"),
    "sweat_blue": hx("#3C92E8"),
    "anger_red": hx("#FF2D55"),
    "sleep_blue": hx("#74B6FF"),
    "code_cyan": hx("#54F4FF"),
    "code_amber": hx("#FFD454"),
}


class Canvas:
    def __init__(self, w: int = W, h: int = H, bg: RGB = PAL["bg_void"]):
        self.w = w
        self.h = h
        self.px = [[bg for _ in range(w)] for _ in range(h)]

    def put(self, x: int, y: int, color: RGB) -> None:
        if 0 <= x < self.w and 0 <= y < self.h:
            self.px[y][x] = color

    def blend(self, x: int, y: int, color: RGB, alpha: float) -> None:
        if 0 <= x < self.w and 0 <= y < self.h:
            self.px[y][x] = lerp_rgb(self.px[y][x], color, alpha)

    def to_image(self) -> Image.Image:
        img = Image.new("RGBA", (self.w, self.h))
        img.putdata([(r, g, b, 255) for row in self.px for (r, g, b) in row])
        return img


# ---------------------------------------------------------------------------
# Hand-Crafted 9x11 Anime Jewel Iris Matrix (Modelled directly on EYES TUTORIAL!)
#
# Legend:
#   . = transparent (sclera shows through)
#   R = colored outer iris rim (deep saturated, never black)
#   S = deep upper lash cast shadow inside iris
#   D = dark mid-iris wrap
#   M = rich midtone iris
#   P = crisp dark central pupil
#   W = pure white top-center glossy catchlight
#   C = bright jewel highlight tint right below top white catchlight
#   B = vivid bright lower-mid iris
#   G = luminous glowing U-crescent pastel bloom
#   K = radiant core highlight at bottom center of U-crescent
#   L = soft colored bottom edge
#   h = secondary twinkling highlight dot (animated brightness!)
# ---------------------------------------------------------------------------
IRIS_NORMAL = [
    ".RSSSSSR.",  # row 0: heavy lash shadow across top
    "RSSWWWSDR",  # row 1: crisp 2-3px upper white highlight overlapping lash shadow
    "RSDCCCSDR",  # row 2: jewel glint halo directly under highlight
    "RDMMPPMDR",  # row 3: pupil upper half
    "RDMMPPMDR",  # row 4: pupil core
    "RDBPPPBDR",  # row 5: pupil lower rim + bright sides
    "RDBBBhBDR",  # row 6: vibrant jewel body + twinkling micro-spark
    "RDBGGBBDR",  # row 7: luminous U-crescent starts!
    "RBGKKKGBR",  # row 8: radiant pastel bottom-center glow!
    ".LGKKKGL.",  # row 9: soft glowing bottom curve
    "..LMGML..",  # row 10: delicate colored bottom edge
]

# Contracted iris for surprised expression (7x9)
IRIS_SMALL = [
    ".RSSSR.",
    "RSWWSDR",
    "RDCPCDR",
    "RMPPPDR",
    "RDBPBDR",
    "RBGGGBR",
    "RGKKKGR",
    ".LGGGL.",
    "..LML..",
]

# Starry Gemini 4-point star jewel iris (9x11)
IRIS_STAR_A = [
    ".RSSSSSR.",
    "RSSWSWSDR",
    "RSDWWWSDR",
    "RDMmWmMDR",
    "RMWWWWWMR",
    "RDBWWWBDR",
    "RDBmWmBDR",
    "RDBGWGGBR",
    "RBGKKKGBR",
    ".LGKKKGL.",
    "..LMGML..",
]

IRIS_STAR_B = [
    ".RSSSSSR.",
    "RSSSSWSDR",
    "RSDmWmSDR",
    "RDMmWmMDR",
    "RMmWWWmMR",
    "RDBWWWmDR",
    "RDBmWmBDR",
    "RDBGGBBDR",
    "RBGKKKGBR",
    ".LGKKKGL.",
    "..LMGML..",
]


def get_iris_palette(is_left: bool) -> dict[str, RGB]:
    if is_left:
        return {
            "R": PAL["mag_rim"],
            "S": PAL["mag_sh"],
            "P": PAL["mag_pup"],
            "D": PAL["mag_deep"],
            "M": PAL["mag_mid"],
            "B": PAL["mag_brt"],
            "G": PAL["mag_glw"],
            "K": PAL["mag_core"],
            "C": PAL["mag_brt"],
            "L": PAL["mag_mid"],
            "m": PAL["mag_glw"],
            "W": PAL["white"],
        }
    return {
        "R": PAL["gld_rim"],
        "S": PAL["gld_sh"],
        "P": PAL["gld_pup"],
        "D": PAL["gld_deep"],
        "M": PAL["gld_mid"],
        "B": PAL["gld_brt"],
        "G": PAL["gld_glw"],
        "K": PAL["gld_core"],
        "C": PAL["gld_brt"],
        "L": PAL["gld_mid"],
        "m": PAL["gld_glw"],
        "W": PAL["white"],
    }


# ---------------------------------------------------------------------------
# Background Cosmos, Soft Anime Face Base, Blush & Nose Dot
# ---------------------------------------------------------------------------
def draw_backdrop_and_face(
    c: Canvas,
    bob_y: int = 0,
    blush_level: float = 0.55,
    blush_lines: bool = False,
    red_flush: float = 0.0,
    star_phase: float = 0.0,
) -> None:
    """
    Fill outer margins with dark midnight cosmos (blends into BUSY Bar bezel) and draw
    the 36px-wide anime face (x=18..53) with rounded cheeks, blush, and cute 2px nose dot.
    """
    # Subtle dark cosmic aura near the hair edges, pure deep void at far left/right
    for y in range(H):
        for x in range(W):
            dist_center = abs(x - 35.5)
            if dist_center > 30:
                c.put(x, y, PAL["bg_void"])
            elif dist_center > 24:
                t = (30.0 - dist_center) / 6.0
                c.put(x, y, lerp_rgb(PAL["bg_void"], PAL["bg_glow"], t))
            else:
                c.put(x, y, PAL["bg_glow"])

    # Faint dreamy starlight motes in the dark outer padding (x=1..7, x=64..70)
    motes = [(2, 3, 0.0, PAL["star_cyan"]), (4, 12, 0.4, PAL["star_lilac"]), (68, 12, 0.7, PAL["star_gold"]), (69, 3, 0.25, PAL["star_cyan"])]
    for mx, my, ph, mcol in motes:
        tw = 0.2 + 0.8 * (0.5 + 0.5 * math.sin((star_phase + ph) * 2.0 * math.pi))
        c.blend(mx, my, mcol, tw * 0.65)

    # Anime face oval (x=17..54, curving softly inward at the lower cheeks!)
    face_inset = [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 2, 3]
    for y in range(H):
        ins = face_inset[y]
        fx0 = 17 + ins
        fx1 = 54 - ins
        for x in range(fx0, fx1 + 1):
            col = PAL["skin"]
            if y <= 1:
                col = lerp_rgb(PAL["skin"], PAL["skin_warm"], 0.65)
            elif y >= 14:
                col = lerp_rgb(PAL["skin"], PAL["skin_warm"], 0.35)
            if red_flush > 0.0 and y >= 9:
                col = lerp_rgb(col, PAL["blush_hot"], red_flush * ((y - 8) / 7.0) * 0.42)
            c.put(x, y, col)

    # Warm anime oval cheek blush under outer corners of both eyes (x=19..24 and x=47..52)
    if blush_level > 0.0:
        bcol = PAL["blush_strong"] if blush_level > 0.78 else PAL["blush_soft"]
        for cx in (20, 51):
            for dy in (-1, 0, 1):
                for dx in range(-3, 4):
                    d = (dx / 3.4) ** 2 + (dy / 1.45) ** 2
                    if d <= 1.0:
                        c.blend(cx + dx, 14 + dy + bob_y, bcol, (1.0 - d) * min(1.0, blush_level) * 0.85)
        if blush_lines:
            for bx in (18, 21, 49, 52):
                c.blend(bx, 15 + bob_y, PAL["blush_hot"], 0.82)
                c.blend(bx + 1, 14 + bob_y, PAL["blush_hot"], 0.78)

    # Cute anime 2x1 rose nose shadow dot right at bottom center (matching EYES TUTORIAL!)
    ny = min(14, 14 + bob_y)
    c.put(35, ny, PAL["nose_dot"])
    c.put(36, ny, PAL["nose_dot"])
    c.blend(35, ny + 1, PAL["skin_warm"], 0.45)
    c.blend(36, ny + 1, PAL["skin_warm"], 0.45)


# ---------------------------------------------------------------------------
# Hand-Crafted Anime Pixel-Art Open Eye (11px wide x 12px tall)
# ---------------------------------------------------------------------------
def draw_anime_eye(
    c: Canvas,
    side: str,  # "left" (magenta) or "right" (gold)
    gaze_x: int = 0,
    gaze_y: int = 0,
    lid_top: int = 0,          # 0 = full moe open, 1..4 = half-lid/sleepy
    lid_bottom: int = 0,       # 0 = normal, 1 = slight squint
    small_iris: bool = False,  # True for surprised contracted iris
    sparkle_phase: float = 0.0,
    star_iris: bool = False,
    spiral_iris: bool = False,
    spiral_angle: float = 0.0,
    code_glint: float = 0.0,
    bob_y: int = 0,
    brow_style: str = "normal",
) -> None:
    is_left = side == "left"
    # True anime moe eye sockets inside 36px face (x=18..53):
    #   Left eye : x = 19..29 (11 px wide), center = 24
    #   Bridge   : x = 30..41 (12 px wide)
    #   Right eye: x = 42..52 (11 px wide), center = 47
    ex0, ex1 = (19, 29) if is_left else (42, 52)
    emid = 24 if is_left else 47

    ey_top = 3 + bob_y
    ey_bot = 14 + bob_y
    open_top = max(2, ey_top + lid_top)
    open_bot = min(14, ey_bot - lid_bottom)

    # 1. Minimal shaded anime sclera (1px outer & inner corners, cool upper lash shadow)
    for y in range(open_top, open_bot + 1):
        for x in range(ex0, ex1 + 1):
            dx = abs(x - emid)
            # Soft rounded almond silhouette
            if y == open_top and dx >= 4:
                continue
            if y == open_bot and dx >= 4:
                continue
            if y == open_bot - 1 and dx >= 5:
                continue
            if y <= open_top + 1:
                col = PAL["sclera_sh"]
            elif y == open_top + 2:
                col = PAL["sclera_mid"]
            else:
                col = PAL["sclera"]
            c.put(x, y, col)

    # 2. Hand-crafted Jewel Heterochromia Iris!
    ipal = get_iris_palette(is_left)
    shimmer = 0.5 + 0.5 * math.sin(sparkle_phase * 2.0 * math.pi)

    if spiral_iris:
        icx = emid + gaze_x
        icy = 8.5 + bob_y + gaze_y
        for y in range(open_top, open_bot + 1):
            for x in range(ex0, ex1 + 1):
                dx = (x - icx) / 4.4
                dy = (y - icy) / 5.1
                r2 = dx * dx + dy * dy
                if r2 > 1.0:
                    continue
                r = math.sqrt(r2)
                ang = math.atan2(dy, dx) + spiral_angle * (1.0 if is_left else -1.0)
                wave = math.sin(r * 13.0 - ang * 2.0)
                if r < 0.24:
                    col = ipal["P"]
                elif wave > 0.2:
                    col = ipal["B"] if r > 0.5 else ipal["M"]
                elif wave > -0.25:
                    col = PAL["white"] if r < 0.78 else ipal["G"]
                else:
                    col = ipal["S"]
                c.put(x, y, col)
    else:
        if small_iris:
            grid = IRIS_SMALL
        elif star_iris:
            grid = IRIS_STAR_A if (int(sparkle_phase * 4) % 2 == 0) else IRIS_STAR_B
        else:
            grid = IRIS_NORMAL

        gh = len(grid)
        gw = len(grid[0])
        ox = emid - (gw // 2) + gaze_x
        oy = (4 if not small_iris else 5) + bob_y + gaze_y

        for ry, row in enumerate(grid):
            py = oy + ry
            if py < open_top or py > open_bot:
                continue
            for rx, ch in enumerate(row):
                if ch == ".":
                    continue
                # Mirror horizontally for right eye so inner/outer micro-sparkles are symmetric!
                px = ox + (rx if is_left else (gw - 1 - rx))
                if px < ex0 or px > ex1:
                    continue
                # Respect rounded eye corners
                if (py == open_top or py == open_bot) and abs(px - emid) >= 4:
                    continue
                if ch == "h":
                    # Twinkling jewel micro-sparkle (pulses softly between bright iris & pure white!)
                    c.put(px, py, lerp_rgb(ipal["B"], PAL["white"], 0.45 + 0.55 * shimmer))
                else:
                    c.put(px, py, ipal[ch])

        # Extra upper-side catchlight twinkle dot on the iris rim
        if not small_iris:
            sx = emid + (3 if is_left else -3) + gaze_x
            sy = 6 + bob_y + gaze_y
            if ex0 < sx < ex1 and open_top < sy <= open_bot:
                c.blend(sx, sy, PAL["white"], 0.55 + 0.45 * shimmer)

        # Optional monitor/code glow reflection at bottom of iris during working mode
        if code_glint > 0.0:
            gy = min(open_bot - 1, 12 + bob_y + gaze_y)
            gx = emid + gaze_x
            if open_top < gy <= open_bot:
                gcol = PAL["code_cyan"] if is_left else PAL["code_amber"]
                c.blend(gx, gy, gcol, code_glint * 0.55)
                c.blend(gx + (1 if is_left else -1), gy, gcol, code_glint * 0.35)

    # 3. Upper eyelid skin cover when half-lidded / sleepy
    if lid_top > 0:
        for y in range(max(1, ey_top - 1), open_top):
            for x in range(ex0 - 1, ex1 + 2):
                c.put(x, y, PAL["skin"])

    # 4. Swooping Hand-Crafted Anime Upper Eyelash (warm crimson-plum anti-aliased edges + outer wing!)
    # Offsets from emid (-6 .. +5 for left eye, mirrored for right eye):
    #   outer corner (-6, -5) swoops down gracefully with warm berry accents
    #   upper dome (-3..+3) is thick 2px crisp dark plum
    #   inner corner (+4, +5) tapers cleanly to 1px with soft rose AA
    ly = max(1, open_top - 1)
    if lid_top >= 2:
        # Heavy sleepy straight-ish lash
        lash_profile = [
            (-6, 1, "warm"), (-5, 0, "core"), (-4, 0, "core"), (-3, 0, "core"),
            (-2, 0, "core"), (-1, 0, "core"), (0, 0, "core"), (1, 0, "core"),
            (2, 0, "core"), (3, 0, "core"), (4, 0, "dark"), (5, 1, "soft"),
        ]
        thick_range = range(-4, 4)
    else:
        lash_profile = [
            (-6, 2, "dark"), (-5, 1, "core"), (-4, 1, "core"), (-3, 0, "core"),
            (-2, 0, "core"), (-1, 0, "core"), (0, 0, "core"), (1, 0, "core"),
            (2, 0, "core"), (3, 1, "core"), (4, 1, "dark"), (5, 2, "soft"),
        ]
        thick_range = range(-3, 3)

    for rel_x, dy, tone in lash_profile:
        px = emid + (rel_x if is_left else -rel_x)
        py = ly + dy
        if tone == "core":
            c.put(px, py, PAL["lash_core"])
        elif tone == "dark":
            c.put(px, py, PAL["lash_dark"])
        elif tone == "warm":
            c.put(px, py, PAL["lash_warm"])
        else:
            c.blend(px, py, PAL["lash_soft"], 0.65)

        # Rich 2px thickness along dome + soft warm upper edge AA
        if rel_x in thick_range:
            c.put(px, py + 1, PAL["lash_core"] if abs(rel_x) <= 2 else PAL["lash_dark"])
            if py - 1 >= 1 and lid_top < 2:
                c.blend(px, py - 1, PAL["lash_warm"], 0.42)

    # Dramatic anime outer lash wing accents (just like EYES TUTORIAL #1 & #3!)
    wing_x = emid + (-6 if is_left else 6)
    wing_in = emid + (-5 if is_left else 5)
    c.blend(wing_x, ly + (1 if lid_top < 2 else 0), PAL["lash_warm"], 0.72)
    c.put(wing_in, ly + (2 if lid_top < 2 else 1), PAL["lash_warm"])
    c.blend(wing_in, ly + (3 if lid_top < 2 else 2), PAL["lash_soft"], 0.55)

    # Delicate 3-5px warm tinted lower lash right under the iris (never a harsh dark box!)
    low_y = min(H - 1, open_bot + 1)
    for dx in (-2, -1, 0, 1, 2):
        c.blend(emid + dx, low_y, PAL["lash_warm"] if abs(dx) <= 1 else PAL["lash_soft"], 0.52)

    # 5. Delicate eyelid crease (futae) & expressive anime brow
    draw_anime_brow(c, is_left, brow_style, bob_y, ly)


def draw_anime_brow(c: Canvas, is_left: bool, style: str, bob_y: int, lash_y: int) -> None:
    x0, x1 = (20, 28) if is_left else (43, 51)
    crease_y = max(1, lash_y - 2)

    if style == "angry":
        for i, x in enumerate(range(x0, x1 + 1)):
            t = i / float(x1 - x0)
            y = int(round((1.2 + 2.3 * t) if is_left else (3.5 - 2.3 * t))) + bob_y
            c.put(x, max(1, y), PAL["brow_dark"])
    elif style == "focused":
        for i, x in enumerate(range(x0, x1 + 1)):
            t = i / float(x1 - x0)
            y = int(round((1.4 + 1.2 * t) if is_left else (2.6 - 1.2 * t))) + bob_y
            c.put(x, max(1, y), PAL["brow"])
    elif style == "worried":
        for i, x in enumerate(range(x0, x1 + 1)):
            t = i / float(x1 - x0)
            y = int(round((3.0 - 1.6 * t) if is_left else (1.4 + 1.6 * t))) + bob_y
            c.put(x, max(1, y), PAL["brow"])
    elif style == "raised":
        for i, x in enumerate(range(x0 + 1, x1)):
            t = (i / float(x1 - x0 - 2)) * 2.0 - 1.0
            y = int(round(1.0 + 0.6 * t * t)) + bob_y
            c.blend(x, max(1, y), PAL["brow"], 0.82)
    elif style == "think_l" and is_left:
        for x in range(x0 + 1, x1):
            c.blend(x, max(1, 2 + bob_y), PAL["brow"], 0.85)
    elif style == "think_r" and not is_left:
        for i, x in enumerate(range(x0 + 1, x1)):
            t = (i / float(x1 - x0 - 2)) * 2.0 - 1.0
            y = int(round(1.0 + 0.6 * t * t)) + bob_y
            c.blend(x, max(1, y), PAL["brow"], 0.85)
    elif style == "sleepy":
        for i, x in enumerate(range(x0 + 1, x1)):
            t = i / float(x1 - x0 - 2)
            y = int(round((2.8 - 1.0 * t) if is_left else (1.8 + 1.0 * t))) + bob_y
            c.blend(x, max(1, y), PAL["crease"], 0.85)
    else:
        # Delicate anime double-eyelid crease floating softly above upper lash!
        for i, x in enumerate(range(x0 + 1, x1)):
            t = (i / float(max(1, x1 - x0 - 2))) * 2.0 - 1.0
            y = int(round(crease_y + 0.5 * t * t))
            c.blend(x, max(1, y), PAL["crease"], 0.72)


def draw_closed_eye(
    c: Canvas,
    side: str,
    curve: str = "happy",  # "happy", "pat", "wink", "blink", "sleep"
    bob_y: int = 0,
    brow_style: str = "normal",
) -> None:
    is_left = side == "left"
    ex0, ex1 = (19, 29) if is_left else (42, 52)
    mid_x = (ex0 + ex1) * 0.5
    half_w = (ex1 - ex0) * 0.5

    if curve in ("happy", "pat"):
        base_y = (10.2 if curve == "pat" else 9.8) + bob_y
        amp = 3.1 if curve == "happy" else 2.6
        for x in range(ex0, ex1 + 1):
            nx = (x - mid_x) / half_w
            y = int(round(base_y - amp * (1.0 - nx * nx)))
            c.put(x, y, PAL["lash_core"])
            if abs(nx) < 0.72:
                c.put(x, y + 1, PAL["lash_dark"])
            if abs(nx) < 0.50:
                c.blend(x, y - 1, PAL["lash_warm"], 0.45)
        flick_x = ex0 - 1 if is_left else ex1 + 1
        c.put(flick_x, int(round(base_y)) - 1, PAL["lash_dark"])
        c.blend(flick_x, int(round(base_y)), PAL["lash_soft"], 0.6)
        draw_anime_brow(c, is_left, "raised" if curve == "happy" else "normal", bob_y, 5)

    elif curve == "wink":
        cy = 9.6 + bob_y
        for x in range(ex0, ex1 + 1):
            t = (x - ex0) / float(ex1 - ex0)
            y = int(round(cy - 2.4 * math.sin(t * math.pi)))
            c.put(x, y, PAL["lash_core"])
            if 0.15 <= t <= 0.85:
                c.put(x, y + 1, PAL["lash_dark"])
            if 0.25 <= t <= 0.75:
                c.blend(x, y - 1, PAL["lash_warm"], 0.45)
        flick_x = ex1 + 1 if not is_left else ex0 - 1
        c.put(flick_x, int(round(cy)) - 1, PAL["lash_dark"])
        c.blend(flick_x, int(round(cy)), PAL["lash_soft"], 0.6)
        draw_anime_brow(c, is_left, "raised", bob_y, 5)

    elif curve == "blink":
        cy = 10.6 + bob_y
        for x in range(ex0, ex1 + 1):
            nx = (x - mid_x) / half_w
            y = int(round(cy + 0.75 * (1.0 - nx * nx)))
            c.put(x, y, PAL["lash_core"])
            if abs(nx) < 0.68:
                c.put(x, y - 1, PAL["lash_dark"])
        flick_x = ex0 - 1 if is_left else ex1 + 1
        c.put(flick_x, int(round(cy)), PAL["lash_dark"])
        draw_anime_brow(c, is_left, brow_style, bob_y, 5)

    elif curve == "sleep":
        cy = 10.0 + bob_y
        for x in range(ex0, ex1 + 1):
            nx = (x - mid_x) / half_w
            y = int(round(cy + 1.6 * (1.0 - nx * nx)))
            c.put(x, y, PAL["lash_core"])
            if abs(nx) < 0.60:
                c.blend(x, y - 1, PAL["lash_warm"], 0.55)
        draw_anime_brow(c, is_left, "sleepy", bob_y, 6)


# ---------------------------------------------------------------------------
# Flowing Layered Anime Hair Locks, Diagonal Bangs & Gemini Star Hairpin
# ---------------------------------------------------------------------------
def draw_anime_hair_and_star(
    c: Canvas,
    bob_y: int = 0,
    hair_sway: int = 0,
    star_phase: float = 0.0,
) -> None:
    """
    Draw Hagemi's rich layered periwinkle->lavender->lilac wavy hair extending horizontally
    to frame the 36px face naturally across the 72x16 bar, plus sweeping asymmetric bangs
    and her iridescent 4-point Gemini star hairpin.
    """
    # Left flowing wavy hair locks (x = outer_left .. inner_face_edge)
    # Extends gracefully from x=5..17 so outer x=0..4 shows dark starry bezel padding!
    left_outer = [8, 7, 7, 6, 6, 5, 5, 5, 6, 6, 5, 5, 6, 6, 7, 8]
    left_inner = [18, 17, 17, 16, 16, 16, 15, 15, 15, 15, 15, 16, 16, 17, 18, 19]

    for y in range(H):
        sw = hair_sway if y >= 8 else 0
        x0 = left_outer[y] + sw
        x1 = left_inner[y] + (sw if y >= 10 else 0)
        # Soft hair shadow cast onto face cheek
        c.blend(x1 + 1, y, PAL["skin_hair_sh"], 0.52)
        for x in range(x0, x1 + 1):
            if x == x0:
                col = PAL["hair_line"]
            elif x == x1:
                col = PAL["hair_dark"] if y < 11 else PAL["hair_mid"]
            elif x == x0 + 1:
                col = PAL["hair_deep"]
            elif x == x0 + 2:
                col = PAL["hair_dark"] if (y % 4 != 1) else PAL["hair_mid"]
            elif y in (2, 3, 4) and x in (x1 - 2, x1 - 3):
                # Silky anime hair ribbon sheen!
                col = PAL["hair_shine"]
            elif y in (3, 4) and x == x0 + 4:
                col = PAL["hair_shine"]
            elif y >= 11:
                # Hagemi's signature pastel lilac-pink hair tips!
                col = PAL["hair_tip"] if x >= x0 + 4 else PAL["hair_light"]
            elif x in (x1 - 4, x1 - 5) and y >= 6:
                # Subtle layered hair lock parting shadow
                col = PAL["hair_dark"] if y in (7, 8, 9) else PAL["hair_mid"]
            elif x >= x1 - 3:
                col = PAL["hair_light"]
            else:
                col = PAL["hair_mid"]
            c.put(x, y, col)

    # Right flowing wavy hair locks (mirror, x = inner_face_edge .. outer_right)
    right_inner = [53, 54, 54, 55, 55, 55, 56, 56, 56, 56, 56, 55, 55, 54, 53, 52]
    right_outer = [63, 64, 64, 65, 65, 66, 66, 66, 65, 65, 66, 66, 65, 65, 64, 63]

    for y in range(H):
        sw = hair_sway if y >= 8 else 0
        x0 = right_inner[y] + (sw if y >= 10 else 0)
        x1 = right_outer[y] + sw
        c.blend(x0 - 1, y, PAL["skin_hair_sh"], 0.52)
        for x in range(x0, x1 + 1):
            if x == x1:
                col = PAL["hair_line"]
            elif x == x0:
                col = PAL["hair_dark"] if y < 11 else PAL["hair_mid"]
            elif x == x1 - 1:
                col = PAL["hair_deep"]
            elif x == x1 - 2:
                col = PAL["hair_dark"] if (y % 4 != 1) else PAL["hair_mid"]
            elif y in (2, 3, 4) and x in (x0 + 2, x0 + 3):
                col = PAL["hair_shine"]
            elif y >= 11:
                col = PAL["hair_tip"] if x <= x1 - 4 else PAL["hair_light"]
            elif x in (x0 + 4, x0 + 5) and y >= 6:
                col = PAL["hair_dark"] if y in (7, 8, 9) else PAL["hair_mid"]
            elif x <= x0 + 3:
                col = PAL["hair_light"]
            else:
                col = PAL["hair_mid"]
            c.put(x, y, col)

    # Top forehead hairline across row 0 (always anchored to y=0 even when bob_y=+1!)
    for x in range(16, 56):
        if x < 23 or x > 48:
            c.put(x, 0, PAL["hair_mid"])
            c.put(x, 1, PAL["hair_light"] if (x % 3 != 0) else PAL["hair_shine"])
        else:
            c.put(x, 0, PAL["hair_light"] if (x % 4 != 0) else PAL["hair_shine"])

    # Sweeping Asymmetric Layered Anime Center Bangs (inspired directly by EYES TUTORIAL #2, #3, #4!)
    # Sweeps gracefully from upper-left toward center-right with wispy curved tip + side strand!
    # Always starts at y=0 so hair never detaches from the top edge during vertical bob!
    bang_rows = [
        (0, 27, 45),
        (1, 28, 44),
        (2, 30, 42),
        (3, 31, 41),
        (4, 32, 39),
        (5, 33, 38),
        (6, 34, 37),
        (7, 36, 37),
    ]
    for idx, x0, x1 in bang_rows:
        yy = idx + (0 if idx == 0 else max(0, bob_y))
        if idx > 0 and bob_y < 0:
            yy = max(0, idx + bob_y)
        sh = hair_sway if idx >= 4 else 0
        # Soft cast shadow beneath bangs onto forehead
        if idx >= 2:
            for sx in range(x0 + sh, x1 + sh + 1):
                c.blend(sx, yy + 1, PAL["skin_hair_sh"], 0.45)
        for xx in range(x0 + sh, x1 + sh + 1):
            if idx in (1, 2) and xx in (33, 34, 38, 39):
                col = PAL["hair_shine"]
            elif idx >= 6:
                col = PAL["hair_tip"]
            elif xx == x0 + sh or xx == x1 + sh:
                # Soft colored anime outline (periwinkle-violet, never harsh black!)
                col = PAL["hair_dark"] if idx <= 4 else PAL["hair_mid"]
            elif idx <= 2:
                col = PAL["hair_mid"]
            else:
                col = PAL["hair_light"]
            c.put(xx, yy, col)

    # Delicate wispy side strands dipping organically over the inner brows (just like reference #1 & #3!)
    wisps = [
        (29, 2, PAL["hair_light"]), (30, 3, PAL["hair_tip"]),
        (42, 2, PAL["hair_light"]), (41, 3, PAL["hair_light"]), (40, 4, PAL["hair_tip"]),
        (18, 2, PAL["hair_light"]), (18, 3, PAL["hair_tip"]),
        (53, 2, PAL["hair_light"]), (53, 3, PAL["hair_tip"]),
    ]
    for wx, wy, wcol in wisps:
        sx = wx + (hair_sway if wy >= 3 else 0)
        sy = max(0, wy + bob_y)
        c.put(sx, sy, wcol)
        c.blend(sx, sy + 1, PAL["skin_hair_sh"], 0.38)

    # Iconic Gemini 4-point iridescent star hairpin nestled on right side hair (centered at 61, 5)
    draw_gemini_hairpin(c, 61, 5 + bob_y, star_phase)

    # Subtle glowing star glint in left side hair for aesthetic balance
    glint = 0.5 + 0.5 * math.sin(star_phase * 2.0 * math.pi + 1.3)
    if glint > 0.35:
        c.blend(10, 5 + bob_y, PAL["star_cyan"], glint * 0.85)
        if glint > 0.65:
            c.blend(10, 4 + bob_y, PAL["white"], (glint - 0.45) * 0.9)
            c.blend(10, 6 + bob_y, PAL["star_lilac"], (glint - 0.45) * 0.85)
            c.blend(9, 5 + bob_y, PAL["star_cyan"], (glint - 0.45) * 0.75)
            c.blend(11, 5 + bob_y, PAL["star_gold"], (glint - 0.45) * 0.75)


def draw_gemini_hairpin(c: Canvas, cx: int, cy: int, phase: float) -> None:
    """Hagemi's iconic iridescent 4-point Gemini star hairpin with gently pulsing facets."""
    pulse = 0.5 + 0.5 * math.sin(phase * 2.0 * math.pi)
    cyan = lerp_rgb(PAL["star_cyan"], PAL["white"], pulse * 0.35)
    lilac = lerp_rgb(PAL["star_lilac"], PAL["white"], (1.0 - pulse) * 0.35)
    gold = lerp_rgb(PAL["star_gold"], PAL["white"], pulse * 0.45)
    blue = lerp_rgb(PAL["star_blue"], PAL["star_cyan"], pulse * 0.4)

    for dx, dy in [(-2, -1), (2, -1), (-2, 1), (2, 1), (-1, -2), (1, -2), (-1, 2), (1, 2)]:
        c.blend(cx + dx, cy + dy, PAL["hair_line"], 0.65)

    c.put(cx, cy - 3, gold)
    c.put(cx, cy + 3, gold)
    c.put(cx - 3, cy, gold)
    c.put(cx + 3, cy, gold)

    c.put(cx, cy - 2, cyan)
    c.put(cx - 2, cy, cyan)
    c.put(cx, cy + 2, lilac)
    c.put(cx + 2, cy, lilac)

    c.put(cx - 1, cy - 1, cyan)
    c.put(cx + 1, cy - 1, blue)
    c.put(cx - 1, cy + 1, blue)
    c.put(cx + 1, cy + 1, lilac)

    c.put(cx, cy - 1, PAL["white"])
    c.put(cx, cy + 1, PAL["white"])
    c.put(cx - 1, cy, PAL["white"])
    c.put(cx + 1, cy, PAL["white"])
    c.put(cx, cy, PAL["white"])

    # Dangling mini diamond pendant below the main hairpin
    c.put(cx - 1, cy + 5, lerp_rgb(PAL["star_lilac"], PAL["white"], pulse * 0.5))
    c.blend(cx - 1, cy + 4, PAL["star_gold"], 0.75)
    c.blend(cx - 1, cy + 6, PAL["star_cyan"], 0.75)


# ---------------------------------------------------------------------------
# Decorative Micro-FX Overlays (Placed cleanly in the hair/outer margin!)
# ---------------------------------------------------------------------------
def draw_mini_sparkle(c: Canvas, cx: int, cy: int, color: RGB, size: int = 1) -> None:
    c.put(cx, cy, PAL["white"])
    if size >= 1:
        for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
            c.put(cx + dx, cy + dy, color)
    if size >= 2:
        for dx, dy in [(-2, 0), (2, 0), (0, -2), (0, 2)]:
            c.blend(cx + dx, cy + dy, color, 0.72)


def draw_mini_heart(c: Canvas, cx: int, cy: int, bright: bool = False) -> None:
    col = PAL["heart_light"] if bright else PAL["heart_pink"]
    for dx, dy in [(-1, -1), (1, -1), (-1, 0), (0, 0), (1, 0), (0, 1)]:
        c.put(cx + dx, cy + dy, col)
    c.put(cx - 1, cy - 1, PAL["white"] if bright else PAL["heart_light"])


def draw_anger_mark(c: Canvas, cx: int, cy: int, pulse: bool) -> None:
    col = PAL["anger_red"] if pulse else lerp_rgb(PAL["anger_red"], PAL["blush_strong"], 0.4)
    for dx, dy in [
        (-2, -1), (-1, -1), (-1, -2),
        (1, -2), (1, -1), (2, -1),
        (-2, 1), (-1, 1), (-1, 2),
        (1, 2), (1, 1), (2, 1),
    ]:
        c.put(cx + dx, cy + dy, col)


def draw_tiny_z(c: Canvas, x: int, y: int, color: RGB, alpha: float = 1.0) -> None:
    for dx, dy in [(0, 0), (1, 0), (2, 0), (1, 1), (0, 2), (1, 2), (2, 2)]:
        c.blend(x + dx, y + dy, color, alpha)


def draw_sweatdrop(c: Canvas, cx: int, cy: int) -> None:
    c.put(cx, cy - 1, PAL["sweat_cyan"])
    c.put(cx - 1, cy, PAL["sweat_cyan"])
    c.put(cx, cy, PAL["white"])
    c.put(cx + 1, cy, PAL["sweat_blue"])
    c.put(cx - 1, cy + 1, PAL["sweat_blue"])
    c.put(cx, cy + 1, PAL["sweat_cyan"])
    c.put(cx + 1, cy + 1, PAL["sweat_blue"])


# ---------------------------------------------------------------------------
# 12 Vivid Continuously Animated Emotion Sections
# ---------------------------------------------------------------------------
def gen_idle(n: int = 48) -> list[Image.Image]:
    """Calm, living idle: gentle pupil micro-glances, jewel catchlight shimmer, hair sway, natural blink."""
    frames: list[Image.Image] = []
    for i in range(n):
        t = i / n
        sway = 1 if (12 <= i < 24 or 36 <= i < 42) else 0
        gx = 1 if (12 <= i < 18) else (-1 if (28 <= i < 34) else 0)
        gy = 0

        c = Canvas()
        draw_backdrop_and_face(c, blush_level=0.55, star_phase=t)
        if i == 41 or i == 45:
            draw_anime_eye(c, "left", gaze_x=gx, gaze_y=gy, lid_top=3, sparkle_phase=t * 2.0)
            draw_anime_eye(c, "right", gaze_x=gx, gaze_y=gy, lid_top=3, sparkle_phase=t * 2.0)
        elif i in (42, 43, 44):
            draw_closed_eye(c, "left", curve="blink")
            draw_closed_eye(c, "right", curve="blink")
        else:
            draw_anime_eye(c, "left", gaze_x=gx, gaze_y=gy, sparkle_phase=t * 2.0)
            draw_anime_eye(c, "right", gaze_x=gx, gaze_y=gy, sparkle_phase=t * 2.0)
        draw_anime_hair_and_star(c, hair_sway=sway, star_phase=t)
        frames.append(c.to_image())
    return frames


def gen_happy(n: int = 24) -> list[Image.Image]:
    """Joyful smiling eyes (^ ^) with bouncy cheer bob, rosy blush lines, and floating Gemini sparkles."""
    frames: list[Image.Image] = []
    for i in range(n):
        t = i / n
        bob = -1 if (i % 12) in (2, 3, 4, 5) else 0
        sway = 1 if (i % 12) in (3, 4, 5, 6) else 0
        c = Canvas()
        draw_backdrop_and_face(c, bob_y=bob, blush_level=0.92, blush_lines=True, star_phase=t * 2.0)
        draw_closed_eye(c, "left", curve="happy", bob_y=bob)
        draw_closed_eye(c, "right", curve="happy", bob_y=bob)
        draw_anime_hair_and_star(c, bob_y=bob, hair_sway=sway, star_phase=t * 2.0)
        sp_size = 2 if (i % 8) < 4 else 1
        draw_mini_sparkle(c, 10, 11 + bob, PAL["star_cyan"], size=sp_size)
        draw_mini_sparkle(c, 67, 10 + bob, PAL["star_gold"], size=1 if sp_size == 2 else 2)
        frames.append(c.to_image())
    return frames


def gen_thinking(n: int = 32) -> list[Image.Image]:
    """Deep pondering: jewel irises drift upward-right & upward-left, asymmetric brows, thought dots."""
    frames: list[Image.Image] = []
    for i in range(n):
        t = i / n
        gx = 1 if i < 16 else -1
        gy = -1
        sway = 1 if 8 <= i < 20 else 0
        c = Canvas()
        draw_backdrop_and_face(c, blush_level=0.45, star_phase=t)
        draw_anime_eye(c, "left", gaze_x=gx, gaze_y=gy, lid_top=1, sparkle_phase=t * 2.0, brow_style="think_l")
        draw_anime_eye(c, "right", gaze_x=gx, gaze_y=gy, lid_top=0, sparkle_phase=t * 2.0, brow_style="think_r")
        draw_anime_hair_and_star(c, hair_sway=sway, star_phase=t)
        active = (i // 4) % 4
        for idx in range(3):
            dx = 2 + idx * 2
            dy = 12 - (1 if idx == active else 0)
            c.put(dx, dy, PAL["white"] if idx == active else PAL["star_cyan"])
        frames.append(c.to_image())
    return frames


def gen_working(n: int = 28) -> list[Image.Image]:
    """Focused coding/reading: determined narrowed eyes scanning left->right across code lines."""
    frames: list[Image.Image] = []
    for i in range(n):
        t = i / n
        phase_in_line = i % 14
        gx = -1 if phase_in_line < 4 else (0 if phase_in_line < 8 else (1 if phase_in_line < 12 else -1))
        gy = 0 if i < 14 else 1
        glint = 0.55 + 0.45 * math.sin(t * 6.0 * math.pi)
        c = Canvas()
        draw_backdrop_and_face(c, blush_level=0.38, star_phase=t * 2.0)
        if i == 26:
            draw_closed_eye(c, "left", curve="blink")
            draw_closed_eye(c, "right", curve="blink")
        else:
            draw_anime_eye(
                c, "left", gaze_x=gx, gaze_y=gy, lid_top=1,
                sparkle_phase=t * 3.0, code_glint=glint, brow_style="focused",
            )
            draw_anime_eye(
                c, "right", gaze_x=gx, gaze_y=gy, lid_top=1,
                sparkle_phase=t * 3.0, code_glint=glint, brow_style="focused",
            )
        draw_anime_hair_and_star(c, star_phase=t * 2.0)
        # Subtle cyan code activity bar on far left padding
        c.put(2 + (i % 4), 12, PAL["code_cyan"])
        c.blend(2 + ((i - 1) % 4), 12, PAL["star_blue"], 0.6)
        frames.append(c.to_image())
    return frames


def gen_searching(n: int = 32) -> list[Image.Image]:
    """Curious searching: wide-eyed left/right scan pauses with clue glints."""
    frames: list[Image.Image] = []
    for i in range(n):
        t = i / n
        if i < 13:
            gx, lid = -1, (1 if 7 <= i <= 11 else 0)
        elif i < 17:
            gx, lid = 0, 0
        elif i < 29:
            gx, lid = 1, (1 if 22 <= i <= 26 else 0)
        else:
            gx, lid = 0, 0
        c = Canvas()
        draw_backdrop_and_face(c, blush_level=0.45, star_phase=t * 2.0)
        draw_anime_eye(c, "left", gaze_x=gx, gaze_y=0, lid_top=lid, sparkle_phase=t * 2.0, brow_style="raised")
        draw_anime_eye(c, "right", gaze_x=gx, gaze_y=0, lid_top=lid, sparkle_phase=t * 2.0, brow_style="raised")
        draw_anime_hair_and_star(c, hair_sway=1 if gx > 0 else 0, star_phase=t * 2.0)
        if i in (8, 9, 10):
            draw_mini_sparkle(c, 4, 9, PAL["star_gold"], size=1)
        elif i in (23, 24, 25):
            draw_mini_sparkle(c, 67, 9, PAL["star_cyan"], size=1)
        frames.append(c.to_image())
    return frames


def gen_wink(n: int = 28) -> list[Image.Image]:
    """Playful smug wink (proud.webp): sparkling magenta jewel left eye + cheeky golden wink + star burst."""
    frames: list[Image.Image] = []
    for i in range(n):
        t = i / n
        bob = -1 if i in (4, 5, 6, 7) else 0
        c = Canvas()
        draw_backdrop_and_face(c, bob_y=bob, blush_level=0.72, star_phase=t * 2.0)
        draw_anime_eye(c, "left", gaze_x=0, gaze_y=0, sparkle_phase=t * 3.0, bob_y=bob, brow_style="raised")
        if i in (0, 1):
            draw_anime_eye(c, "right", lid_top=3, sparkle_phase=t * 2.0, bob_y=bob)
        else:
            draw_closed_eye(c, "right", curve="wink", bob_y=bob)
        draw_anime_hair_and_star(c, bob_y=bob, hair_sway=1 if bob < 0 else 0, star_phase=t * 2.0)
        if (i % 14) in (4, 5, 6, 7, 8):
            draw_mini_sparkle(c, 67, 11 + bob, PAL["star_gold"], size=2 if (i % 14) in (5, 6) else 1)
        frames.append(c.to_image())
    return frames


def gen_surprised(n: int = 24) -> list[Image.Image]:
    """Startled / needs attention: big wide eyes, contracted trembling irises, popping '!' spark."""
    frames: list[Image.Image] = []
    for i in range(n):
        t = i / n
        jitter_x = 1 if (i % 8) == 0 else (-1 if (i % 8) == 4 else 0)
        bob = -1 if i in (0, 1, 2, 12, 13) else 0
        c = Canvas()
        draw_backdrop_and_face(c, bob_y=bob, blush_level=0.60, star_phase=t * 3.0)
        draw_anime_eye(
            c, "left", gaze_x=jitter_x, gaze_y=0, small_iris=True,
            sparkle_phase=t * 4.0, bob_y=bob, brow_style="raised",
        )
        draw_anime_eye(
            c, "right", gaze_x=jitter_x, gaze_y=0, small_iris=True,
            sparkle_phase=t * 4.0, bob_y=bob, brow_style="raised",
        )
        draw_anime_hair_and_star(c, bob_y=bob, star_phase=t * 3.0)
        if (i % 6) < 4:
            c.put(4, 7 + bob, PAL["star_gold"])
            c.put(4, 8 + bob, PAL["star_gold"])
            c.put(4, 9 + bob, PAL["star_gold"])
            c.put(4, 11 + bob, PAL["white"])
        frames.append(c.to_image())
    return frames


def gen_starry(n: int = 24) -> list[Image.Image]:
    """Amazed / excited / quota refilled: glowing 4-point Gemini stars shining inside huge jewel irises!"""
    frames: list[Image.Image] = []
    for i in range(n):
        t = i / n
        bob = -1 if (i % 12) in (3, 4, 5) else 0
        c = Canvas()
        draw_backdrop_and_face(c, bob_y=bob, blush_level=0.80, star_phase=t * 3.0)
        draw_anime_eye(
            c, "left", gaze_x=0, gaze_y=0, sparkle_phase=t * 3.0,
            star_iris=True, bob_y=bob, brow_style="raised",
        )
        draw_anime_eye(
            c, "right", gaze_x=0, gaze_y=0, sparkle_phase=t * 3.0 + 0.25,
            star_iris=True, bob_y=bob, brow_style="raised",
        )
        draw_anime_hair_and_star(c, bob_y=bob, hair_sway=1 if bob < 0 else 0, star_phase=t * 3.0)
        draw_mini_sparkle(c, 4, 10 + bob, PAL["star_cyan"], size=2 if (i % 8) < 4 else 1)
        draw_mini_sparkle(c, 67, 10 + bob, PAL["star_lilac"], size=1 if (i % 8) < 4 else 2)
        frames.append(c.to_image())
    return frames


def gen_pat(n: int = 24) -> list[Image.Image]:
    """Blissful head-pat (pat.webp): soft purring closed arcs gently bobbing + deep blush + rising hearts."""
    frames: list[Image.Image] = []
    for i in range(n):
        t = i / n
        bob = 1 if (i % 12) in (2, 3, 4, 5) else 0
        sway = 1 if (i % 12) in (3, 4, 5, 6) else 0
        c = Canvas()
        draw_backdrop_and_face(c, bob_y=bob, blush_level=0.98, blush_lines=True, star_phase=t)
        draw_closed_eye(c, "left", curve="pat", bob_y=bob)
        draw_closed_eye(c, "right", curve="pat", bob_y=bob)
        draw_anime_hair_and_star(c, bob_y=bob, hair_sway=sway, star_phase=t)
        hy_l = 12 - ((i // 3) % 5)
        hy_r = 12 - (((i + 6) // 3) % 5)
        draw_mini_heart(c, 4, hy_l, bright=(i % 6 < 3))
        draw_mini_heart(c, 67, hy_r, bright=(i % 6 >= 3))
        frames.append(c.to_image())
    return frames


def gen_sleepy(n: int = 40) -> list[Image.Image]:
    """Drowsy / low quota (tired.webp + sleeping): heavy drooping eyelids nodding off + drifting Zzz."""
    frames: list[Image.Image] = []
    for i in range(n):
        t = i / n
        if i < 10:
            lid, closed, bob = 2, False, 0
        elif i < 16:
            lid, closed, bob = 3, False, 1
        elif i < 32:
            lid, closed, bob = 4, True, (1 if (i % 16) < 8 else 0)
        else:
            lid, closed, bob = (3 if i < 36 else 2), False, 0

        c = Canvas()
        draw_backdrop_and_face(c, bob_y=bob, blush_level=0.38, star_phase=t * 0.5)
        if closed:
            draw_closed_eye(c, "left", curve="sleep", bob_y=bob)
            draw_closed_eye(c, "right", curve="sleep", bob_y=bob)
        else:
            draw_anime_eye(c, "left", gaze_x=0, gaze_y=1, lid_top=lid, sparkle_phase=t, bob_y=bob, brow_style="sleepy")
            draw_anime_eye(c, "right", gaze_x=0, gaze_y=1, lid_top=lid, sparkle_phase=t, bob_y=bob, brow_style="sleepy")
        draw_anime_hair_and_star(c, bob_y=bob, star_phase=t * 0.5)
        z_step = (i // 4) % 5
        draw_tiny_z(c, 2 + (z_step % 2), 12 - z_step * 2, PAL["sleep_blue"], alpha=1.0 if z_step < 4 else 0.35)
        frames.append(c.to_image())
    return frames


def gen_annoyed(n: int = 28) -> list[Image.Image]:
    """Pout / poked too much (annoyed.webp + redhot.webp): fierce V-brows, side-eye glare, tremble, anger mark."""
    frames: list[Image.Image] = []
    for i in range(n):
        t = i / n
        gx = -1 if i < 16 else 1
        tremble_y = 0 if (i % 6) != 0 else -1
        c = Canvas()
        draw_backdrop_and_face(
            c, bob_y=tremble_y, blush_level=0.80,
            red_flush=0.65 + 0.25 * math.sin(t * 4.0 * math.pi), star_phase=t * 2.0,
        )
        draw_anime_eye(
            c, "left", gaze_x=gx, gaze_y=0, lid_top=2, lid_bottom=1,
            sparkle_phase=t * 2.0, bob_y=tremble_y, brow_style="angry",
        )
        draw_anime_eye(
            c, "right", gaze_x=gx, gaze_y=0, lid_top=2, lid_bottom=1,
            sparkle_phase=t * 2.0, bob_y=tremble_y, brow_style="angry",
        )
        draw_anime_hair_and_star(c, bob_y=tremble_y, star_phase=t * 2.0)
        draw_anger_mark(c, 4, 10 + tremble_y, pulse=(i % 6) < 3)
        frames.append(c.to_image())
    return frames


def gen_dizzy(n: int = 24) -> list[Image.Image]:
    """Error / oops / shaken (dizzy.webp): spinning spiral heterochromia eyes + worried brows + sweatdrop."""
    frames: list[Image.Image] = []
    for i in range(n):
        t = i / n
        wx = 1 if i in range(4, 10) else (-1 if i in range(16, 22) else 0)
        c = Canvas()
        draw_backdrop_and_face(c, blush_level=0.62, star_phase=t * 2.0)
        draw_anime_eye(
            c, "left", gaze_x=wx, gaze_y=0,
            spiral_iris=True, spiral_angle=t * 2.0 * math.pi * 2.0, brow_style="worried",
        )
        draw_anime_eye(
            c, "right", gaze_x=wx, gaze_y=0,
            spiral_iris=True, spiral_angle=t * 2.0 * math.pi * 2.0, brow_style="worried",
        )
        draw_anime_hair_and_star(c, hair_sway=1 if wx > 0 else 0, star_phase=t * 2.0)
        draw_sweatdrop(c, 67, 10 + ((i // 4) % 3))
        frames.append(c.to_image())
    return frames


EMOTION_GENERATORS: list[Tuple[str, Callable[[], list[Image.Image]]]] = [
    ("idle", gen_idle),
    ("happy", gen_happy),
    ("thinking", gen_thinking),
    ("working", gen_working),
    ("searching", gen_searching),
    ("wink", gen_wink),
    ("surprised", gen_surprised),
    ("starry", gen_starry),
    ("pat", gen_pat),
    ("sleepy", gen_sleepy),
    ("annoyed", gen_annoyed),
    ("dizzy", gen_dizzy),
]


# ---------------------------------------------------------------------------
# Official BUSY Bar bicycle1 .anim Encoder (faithful to firmware scripts/seq2anim.py)
# ---------------------------------------------------------------------------
MAX_BLOCKS_PER_BYTE = 127
RLE_BLOCK_THRESHOLD = 3


def rle_compress(source: bytes, blk_size: int) -> bytes:
    src_i = 0
    src_len = len(source)
    assert src_len % blk_size == 0
    dest = bytearray()

    while src_i < src_len:
        repeat_count = 0
        for i in range(src_i, src_len, blk_size):
            if source[i : i + blk_size] == source[src_i : src_i + blk_size]:
                repeat_count += 1
            else:
                break
        repeat_count = min(repeat_count, MAX_BLOCKS_PER_BYTE)
        if repeat_count == 0:
            break
        if repeat_count < RLE_BLOCK_THRESHOLD:
            repeat_count = 0
            verbatim_count = 0
            for i in range(src_i, src_len, blk_size):
                if source[i : i + blk_size] == source[i + blk_size : i + (blk_size * 2)]:
                    repeat_count += 1
                    if repeat_count > RLE_BLOCK_THRESHOLD:
                        break
                else:
                    verbatim_count += 1 + repeat_count
                    repeat_count = 0
            verbatim_count += repeat_count
            verbatim_count = min(verbatim_count, MAX_BLOCKS_PER_BYTE)
            dest.append(0x80 | verbatim_count)
            dest.extend(source[src_i : src_i + (verbatim_count * blk_size)])
            src_i += verbatim_count * blk_size
        else:
            dest.append(repeat_count)
            dest.extend(source[src_i : src_i + blk_size])
            src_i += repeat_count * blk_size
    return bytes(dest)


def qoi_pixel_hash(pixel: bytes) -> int:
    r, g, b, a = pixel
    return (r * 3 + g * 5 + b * 7 + a * 11) % 64


def qoi_headerless_compress(new_pixels: bytes, old_pixels: bytes) -> bytes:
    assert len(new_pixels) == len(old_pixels)
    hash_lut = [bytes([0, 0, 0, 0]) for _ in range(64)]
    compressed = bytearray()
    last_px = bytes([0, 0, 0, 0xFF])
    last_opcode_is_run = False

    for i in range(0, len(new_pixels), 4):
        px = new_pixels[i : i + 4]
        if px == last_px:
            extended = False
            if last_opcode_is_run:
                new_run = compressed[-1] + 1
                if new_run < 0b11_111110:
                    compressed[-1] = new_run
                    extended = True
            if not extended:
                compressed.append(0b11_000000)
            hash_lut[qoi_pixel_hash(px)] = px
            last_opcode_is_run = True
            last_px = px
            continue

        last_opcode_is_run = False
        if hash_lut[qoi_pixel_hash(px)] == px:
            compressed.append(qoi_pixel_hash(px))
            last_px = px
            continue

        dr = px[0] - last_px[0]
        dg = px[1] - last_px[1]
        db = px[2] - last_px[2]
        if -2 <= dr < 2 and -2 <= dg < 2 and -2 <= db < 2 and px[3] == last_px[3]:
            compressed.append(0b01_000000 | ((dr + 2) << 4) | ((dg + 2) << 2) | (db + 2))
            hash_lut[qoi_pixel_hash(px)] = px
            last_px = px
            continue

        dr_dg = dr - dg
        db_dg = db - dg
        if -32 <= dg < 32 and -8 <= dr_dg < 8 and -8 <= db_dg < 8 and px[3] == last_px[3]:
            compressed.append(0b10_000000 | (dg + 32))
            compressed.append(((dr_dg + 8) << 4) | (db_dg + 8))
            hash_lut[qoi_pixel_hash(px)] = px
            last_px = px
            continue

        if px[3] == last_px[3]:
            compressed.append(0xFE)
            compressed.extend(px[0:3])
        else:
            compressed.append(0xFF)
            compressed.extend(px)
        hash_lut[qoi_pixel_hash(px)] = px
        last_px = px

    return bytes(compressed)


class MaskEncoding(Enum):
    FULLY_BLACK = 0
    FULLY_WHITE = 1
    RLE_FIRST_BLACK = 2
    RLE_FIRST_WHITE = 3
    BITMAP = 4


class PixelEncoding(Enum):
    RAW = 0
    RLE = 1
    QOI_LIKE = 2


class BitQueue:
    def __init__(self) -> None:
        self.queue = 0
        self.queue_len = 0
        self.bytes = bytearray()
        self.total_bits = 0

    def push_bits(self, bits: int, count: int) -> None:
        bits &= (1 << count) - 1
        self.queue = (self.queue << count) | bits
        self.queue_len += count
        self.total_bits += count
        while self.queue_len >= 8:
            low_bit = self.queue_len - 8
            self.bytes.append(self.queue >> low_bit)
            self.queue_len -= 8
            self.queue &= (1 << self.queue_len) - 1

    def serialize(self) -> Tuple[bytes, int]:
        if self.queue_len > 0:
            self.bytes.append(self.queue << (8 - self.queue_len))
            self.queue_len = 0
            self.queue = 0
        return (bytes(self.bytes), self.total_bits)


@dataclass
class AnimSection:
    start: int
    end: int
    name: str
    frame_offs: int = 0

    def length(self) -> int:
        return struct.calcsize("<III") + len(self.name.encode("utf-8")) + 1

    def to_bytes(self) -> bytes:
        return struct.pack("<III", self.start, self.end, self.frame_offs) + self.name.encode("utf-8") + b"\x00"


@dataclass
class AnimFrame:
    mask_encoding: MaskEncoding
    mask_bytes: bytes
    mask_bits: int
    px_encoding: PixelEncoding
    pixels: bytes

    def length(self) -> int:
        return struct.calcsize("<BHH") + len(self.mask_bytes) + len(self.pixels)

    def to_bytes(self) -> bytes:
        joint = self.px_encoding.value | (self.mask_encoding.value << 4)
        return struct.pack("<BHH", joint, self.mask_bits, len(self.pixels)) + self.mask_bytes + self.pixels


def encode_mask(mask: list[bool]) -> Tuple[bytes, int, MaskEncoding]:
    first_pixel = mask[0]
    run_lengths: list[int] = []
    run_val = first_pixel
    run_len = 0
    for px in mask:
        if px == run_val:
            run_len += 1
        else:
            run_lengths.append(run_len)
            run_val = px
            run_len = 1
    run_lengths.append(run_len)

    if len(run_lengths) == 1:
        return (b"", 0, MaskEncoding.FULLY_WHITE if first_pixel else MaskEncoding.FULLY_BLACK)

    bit_q = BitQueue()
    for length in run_lengths:
        if length >= 7:
            while length >= 255:
                bit_q.push_bits(7, 3)
                bit_q.push_bits(255, 8)
                length -= 255
                bit_q.push_bits(0, 3)
            bit_q.push_bits(7, 3)
            bit_q.push_bits(length, 8)
        else:
            bit_q.push_bits(length, 3)
    compressed, compressed_bits = bit_q.serialize()

    if compressed_bits <= len(mask) * 0.75:
        enc = MaskEncoding.RLE_FIRST_WHITE if first_pixel else MaskEncoding.RLE_FIRST_BLACK
        return (compressed, compressed_bits, enc)

    bitmap = bytearray()
    for i in range(0, len(mask), 8):
        byte = 0
        for j in range(min(8, len(mask) - i)):
            if mask[i + j]:
                byte |= 128 >> j
        bitmap.append(byte)
    return (bytes(bitmap), len(mask), MaskEncoding.BITMAP)


def write_anim(
    images: list[Image.Image],
    sections_meta: list[Tuple[str, int, int]],
    output_path: Path,
    fps: int = FPS,
) -> int:
    sections = [AnimSection(0, len(images) - 1, "default")] + [
        AnimSection(start, end, name) for name, start, end in sections_meta
    ]
    section_starts = {s.start for s in sections}

    encoded_frames: list[AnimFrame] = []
    frames_chunk_len = 0
    max_mask_len = 0
    max_pixel_len = 0
    last_pixels: bytes | None = None

    for idx, img in enumerate(images):
        raw = img.convert("RGBA").tobytes()
        reduced = bytearray()
        for p in range(0, len(raw), 4):
            reduced.extend(raw[p : p + 3])
            reduced.append(0xFF)
        raw_pixels = bytes(reduced)

        must_be_keyframe = idx in section_starts
        if must_be_keyframe or last_pixels is None:
            sel_pixels = raw_pixels
            old_sel = None
            mask = [True] * (len(raw_pixels) // 4)
        else:
            sel_buf = bytearray()
            old_buf = bytearray()
            mask = [False] * (len(raw_pixels) // 4)
            for p in range(0, len(raw_pixels), 4):
                np = raw_pixels[p : p + 4]
                op = last_pixels[p : p + 4]
                if np != op:
                    sel_buf.extend(np)
                    old_buf.extend(op)
                    mask[p // 4] = True
            sel_pixels = bytes(sel_buf)
            old_sel = bytes(old_buf)

        packed = bytearray()
        for p in range(0, len(sel_pixels), 4):
            packed.extend([sel_pixels[p + 2], sel_pixels[p + 1], sel_pixels[p + 0]])
        packed_bytes = bytes(packed)

        candidates: list[Tuple[bytes, PixelEncoding]] = [
            (packed_bytes, PixelEncoding.RAW),
            (rle_compress(packed_bytes, 3), PixelEncoding.RLE),
        ]
        if old_sel is not None:
            candidates.append((qoi_headerless_compress(sel_pixels, old_sel), PixelEncoding.QOI_LIKE))
        best_px, px_enc = min(candidates, key=lambda item: len(item[0]))

        mask_bytes, mask_bits, mask_enc = encode_mask(mask)
        frame = AnimFrame(mask_enc, mask_bytes, mask_bits, px_enc, best_px)
        encoded_frames.append(frame)
        frames_chunk_len += frame.length()
        max_mask_len = max(max_mask_len, mask_bits)
        max_pixel_len = max(max_pixel_len, len(best_px))
        last_pixels = raw_pixels

    sections_chunk_len = sum(s.length() for s in sections)
    header_len = struct.calcsize("<8s BBBB HHBB II II")

    frame_offsets: list[int] = []
    offs = header_len + sections_chunk_len
    for f in encoded_frames:
        frame_offsets.append(offs)
        offs += f.length()
    for s in sections:
        s.frame_offs = frame_offsets[s.start]

    header_bytes = struct.pack(
        "<8s BBBB HHBB II II",
        b"bicycle1",
        0,
        W,
        H,
        0,
        max_mask_len,
        max_pixel_len,
        fps,
        0,
        sections_chunk_len,
        frames_chunk_len,
        len(sections),
        len(encoded_frames),
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "wb") as out:
        out.write(header_bytes)
        for s in sections:
            out.write(s.to_bytes())
        for f in encoded_frames:
            out.write(f.to_bytes())
        return out.tell()


# ---------------------------------------------------------------------------
# App Icons (8x8 Front Color + 11x11 Back 1-bit: Pair of Hagemi cat ears)
# ---------------------------------------------------------------------------
def generate_icons(appmeta_dir: Path) -> None:
    front_grid = [
        "........",
        ".B....B.",
        "BLB..BLB",
        "BPB..BPB",
        "BPPBBPPB",
        "BBBBBBBB",
        "B......B",
        "........",
    ]
    cmap: dict[str, RGBA] = {
        ".": (0, 0, 0, 0),
        "B": (0x54, 0x6E, 0xFF, 255),  # cobalt blue ears
        "L": (0x92, 0xAC, 0xFF, 255),  # light blue highlight
        "P": (0xFF, 0x58, 0xC0, 255),  # bright pink inner ear
    }
    front = Image.new("RGBA", (8, 8))
    front.putdata([cmap[ch] for row in front_grid for ch in row])
    front.save(appmeta_dir / "icon_front_8x8.png", "PNG")

    back_grid = [
        "...........",
        "..W.....W..",
        ".WWW...WWW.",
        ".W.W...W.W.",
        "WW.WW.WW.WW",
        "WW.WWWWW.WW",
        "WWWWWWWWWWW",
        "WW.......WW",
        "W.........W",
        "...........",
        "...........",
    ]
    gmap: dict[str, RGBA] = {
        ".": (0, 0, 0, 0),
        "W": (0xFF, 0xFF, 0xFF, 255),
    }
    back = Image.new("RGBA", (11, 11))
    back.putdata([gmap[ch] for row in back_grid for ch in row])
    back.save(appmeta_dir / "icon_back_11x11.png", "PNG")


def build_contact_sheet(
    section_samples: list[Tuple[str, list[Image.Image]]],
    out_path: Path,
    scale: int = 4,
) -> None:
    cols = 3
    rows = len(section_samples)
    pad = 4
    cell_w = W * scale
    cell_h = H * scale
    sheet_w = cols * (cell_w + pad) + pad
    sheet_h = rows * (cell_h + pad) + pad
    sheet = Image.new("RGBA", (sheet_w, sheet_h), (16, 16, 24, 255))

    for r, (_name, imgs) in enumerate(section_samples):
        picks = [imgs[0], imgs[len(imgs) // 3], imgs[(2 * len(imgs)) // 3]]
        for c_idx, frame in enumerate(picks):
            up = frame.resize((cell_w, cell_h), Image.Resampling.NEAREST)
            sheet.paste(up, (pad + c_idx * (cell_w + pad), pad + r * (cell_h + pad)))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, "PNG")


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate anime pixel art .anim and icons for Hagemi Eyes")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    parser.add_argument("--preview", type=Path, default=None)
    parser.add_argument(
        "--legacy",
        action="store_true",
        help="use the old procedural art in this file instead of the key frames in tools/art/",
    )
    args = parser.parse_args()

    all_frames: list[Image.Image] = []
    sections_meta: list[Tuple[str, int, int]] = []
    samples: list[Tuple[str, list[Image.Image]]] = []

    if args.legacy:
        named = [(name, fn()) for name, fn in EMOTION_GENERATORS]
    else:
        # Codex-derived key frames, animated by moving their own pixels (see hagemi_frames.py):
        # 12 loops, then a `<name>_out` (1 frame) and a `<name>_in` (2 frames) per expression.
        import hagemi_frames as HF

        built = HF.Frames(HF.load_keys())
        named = [(name, [HF.to_image(g) for g in grids]) for name, grids in built.sections()]

    for name, frames in named:
        start = len(all_frames)
        all_frames.extend(frames)
        end = len(all_frames) - 1
        sections_meta.append((name, start, end))
        if len(frames) >= 3:
            samples.append((name, frames))

    anim_path = args.root / "src" / "animations" / "hagemi_eyes.anim"
    size_bytes = write_anim(all_frames, sections_meta, anim_path, fps=FPS)
    generate_icons(args.root / "src" / "appmeta")

    print(f"Generated {anim_path} ({len(all_frames)} frames, {len(sections_meta)} sections, {size_bytes} bytes)")
    for name, start, end in sections_meta:
        print(f"  - {name:10s}: frames {start:3d}..{end:3d} ({end - start + 1} frames)")

    if args.preview:
        build_contact_sheet(samples, args.preview)
        print(f"Saved preview contact sheet to {args.preview}")


if __name__ == "__main__":
    main()
