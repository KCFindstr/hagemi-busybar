#!/usr/bin/env python3
"""
Hagemi Eyes front-display pixel-art animation generator (72x16 RGB).

Draws all 12 expressions from scratch in code for a snow-white-haired odd-eyed neko
character (sapphire-blue left eye, emerald-mint right eye, crimson ribbon bow with
golden cat-bell on the left temple, subtle hair breeze, and animated manga symbols).

Sections generated:
  <name>       looping expression (24-48 frames @ 10 FPS)
  <name>_out   1 frame: expression eyes half-shut (played when leaving)
  <name>_in    2 frames: closed eyes, then half-open (played when entering)

Also supports exporting the 12-row 72x192 key-frame sheet (`tools/art/hagemi_keys.png`)
and optimized preview GIFs (`docs/images/expressions.gif`, `docs/images/showcase.gif`).
"""

from __future__ import annotations

import math
from pathlib import Path
from PIL import Image, ImageDraw

W, H = 72, 16
KEYS_PNG = Path(__file__).resolve().parent / "art" / "hagemi_keys.png"

NAMES = [
    "idle", "happy", "thinking", "working", "searching", "wink",
    "surprised", "starry", "pat", "sleepy", "annoyed", "dizzy",
]

# --------------------------------------------------------------------------- palette ----
COL_HEX: dict[str, str] = {
    # Silky snow-white / frost-lavender anime hair with subtle pastel-sakura tips
    "h_out":    "#2E2854",
    "h_sh2":    "#64609E",
    "h_sh1":    "#9C9AD0",
    "h_mid":    "#CFCFF0",
    "h_lit":    "#EEF0FF",
    "h_hi":     "#FFFFFF",
    "h_tip1":   "#DFC2EE",
    "h_tip2":   "#F4D4F2",

    # Crimson-rose ribbon bow + gleaming gold cat-bell (top-left hair)
    "rb_out":   "#5A0E28",
    "rb_d":     "#B01A46",
    "rb_m":     "#EE3266",
    "rb_hi":    "#FF88AE",
    "bell_d":   "#BA760C",
    "bell_m":   "#FFD848",
    "bell_hi":  "#FFF8C8",

    # Warm porcelain skin, blush, mouth
    "skin":     "#FFEAE0",
    "skin_sh":  "#ECC2BE",
    "blush_s":  "#FFCBD6",
    "blush":    "#FF90B0",
    "blush_h":  "#FF4878",
    "nose":     "#56263A",
    "mouth":    "#8C2C48",
    "mouth_in": "#FF7C9E",

    # Velvety anime eyelashes & sclera
    "lash":     "#1E0E20",
    "lash_w":   "#7C2846",
    "lash_r":   "#3A1630",
    "brow":     "#4A4074",
    "white":    "#FFFFFF",
    "scl_s":    "#D4CEE8",

    # Viewer's Left Eye: Ice-Sapphire Blue
    "b0": "#102262",
    "b1": "#1A4EB4",
    "b2": "#2A8CF4",
    "b3": "#6ED2FF",
    "b4": "#CEFAFF",

    # Viewer's Right Eye: Emerald-Mint Green
    "e0": "#0C3E24",
    "e1": "#167E48",
    "e2": "#28C26A",
    "e3": "#74F29C",
    "e4": "#D4FFE2",

    # Manga FX
    "fx_cyan": "#56ECFF",
    "fx_blue": "#3C7EF0",
    "fx_gold": "#FFD638",
    "fx_star": "#FFF49C",
    "fx_red":  "#FF2A4A",
    "fx_pink": "#FF78C4",
}

COL = {k: (int(v[1:3], 16), int(v[3:5], 16), int(v[5:7], 16)) for k, v in COL_HEX.items()}
Grid = list[list[str]]


def blank(fill: str = "skin") -> Grid:
    return [[fill for _ in range(W)] for _ in range(H)]


def cp(g: Grid) -> Grid:
    return [row[:] for row in g]


def put(g: Grid, x: int, y: int, col: str) -> None:
    if 0 <= x < W and 0 <= y < H:
        g[y][x] = col


_BOB_CLEAR_BOTTOM = {
    "mouth", "mouth_in", "blush", "blush_h", "blush_s", "nose",
    "b0", "b1", "b2", "b3", "b4", "e0", "e1", "e2", "e3", "e4",
    "white", "scl_s", "lash", "lash_w", "lash_r",
}
_BOB_CLEAR_TOP = {"rb_out", "rb_d", "rb_m", "rb_hi", "bell_d", "bell_m", "bell_hi"}


def bob(g: Grid, dy: int) -> Grid:
    if dy == 0:
        return g
    out = [g[min(H - 1, max(0, y - dy))][:] for y in range(H)]
    if dy < 0:
        # Uncovered bottom rows below the lifted face stay clean skin (never duplicate mouth/blush/iris).
        for y in range(H + dy, H):
            for x in range(W):
                if out[y][x] in _BOB_CLEAR_BOTTOM:
                    out[y][x] = "skin"
    elif dy > 0:
        # Uncovered top rows above a downward nod keep clean hair (never stretch top of ribbon bow).
        for y in range(0, dy):
            for x in range(W):
                if out[y][x] in _BOB_CLEAR_TOP:
                    out[y][x] = "h_lit"
    return out


def to_image(g: Grid) -> Image.Image:
    im = Image.new("RGB", (W, H))
    im.putdata([COL[c] for row in g for c in row])
    return im


# --------------------------------------------------------------------------- hair & skin ----
L_INNER = [12, 11, 10, 10, 10, 9, 9, 9, 9, 9, 10, 10, 10, 11, 11, 12]
R_INNER = [59, 60, 61, 61, 61, 62, 62, 62, 62, 62, 61, 61, 61, 60, 60, 59]


def draw_anime_hair_and_skin(g: Grid, breeze_l: int = 0, breeze_r: int = 0, bang_sway: int = 0) -> None:
    for y in range(H):
        for x in range(W):
            g[y][x] = "skin"

    for (x, y) in [
        (11, 14), (12, 14), (13, 14), (11, 15), (12, 15), (13, 15),
        (58, 14), (59, 14), (60, 14), (58, 15), (59, 15), (60, 15),
    ]:
        put(g, x, y, "blush_s")

    # Left flowing white hair with subtle 1px tip breeze on lower rows
    for y in range(H):
        ex = L_INNER[y] + (breeze_l if y >= 12 else 0)
        put(g, ex + 1, y, "skin_sh")
        wave = int(round(math.sin(y * 0.42) * 1.2))
        for x in range(0, ex + 1):
            if x == ex:
                col = "h_out"
            elif x == (3 + wave) and y >= 4:
                col = "h_out" if y >= 10 else "h_sh2"
            elif x == (7 + (wave // 2)) and y >= 6:
                col = "h_sh1"
            elif x == 0:
                col = "h_sh2" if y < 10 else "h_sh1"
            elif y in (1, 2) and x in (4, 5, 6):
                col = "h_hi"
            elif y >= 11 and x <= 5:
                col = "h_tip2" if y >= 13 else "h_tip1"
            elif y >= 12 and x >= 6:
                col = "h_tip1" if x < ex - 1 else "h_mid"
            elif x <= 2:
                col = "h_mid" if y >= 5 else "h_sh1"
            elif x == ex - 1:
                col = "h_mid" if y >= 8 else "h_lit"
            else:
                col = "h_lit"
            put(g, x, y, col)

    # Right flowing white hair with subtle 1px tip breeze on lower rows
    for y in range(H):
        sx = R_INNER[y] + (breeze_r if y >= 12 else 0)
        put(g, sx - 1, y, "skin_sh")
        wave = int(round(math.sin(y * 0.42 + 0.5) * 1.2))
        for x in range(sx, W):
            if x == sx:
                col = "h_out"
            elif x == (68 - wave) and y >= 4:
                col = "h_out" if y >= 10 else "h_sh2"
            elif x == (64 - (wave // 2)) and y >= 6:
                col = "h_sh1"
            elif x == W - 1:
                col = "h_sh2" if y < 10 else "h_sh1"
            elif y in (1, 2) and x in (65, 66, 67):
                col = "h_hi"
            elif y >= 11 and x >= 66:
                col = "h_tip2" if y >= 13 else "h_tip1"
            elif y >= 12 and x <= 65:
                col = "h_tip1" if x > sx + 1 else "h_mid"
            elif x >= 69:
                col = "h_mid" if y >= 5 else "h_sh1"
            elif x == sx + 1:
                col = "h_mid" if y >= 8 else "h_lit"
            else:
                col = "h_lit"
            put(g, x, y, col)

    for x in range(12, 60):
        g[0][x] = "h_lit" if x % 4 != 0 else "h_mid"

    bang_strands = [
        [(0, 11, 15), (1, 10, 14), (2, 10, 12)],
        [
            (0, 27, 42), (1, 28, 41), (2, 29, 40), (3, 30, 39), (4, 30, 38),
            (5, 31, 37),
            (6, 32 + bang_sway, 36 + bang_sway),
            (7, 32 + bang_sway, 35 + bang_sway),
            (8, 33 + bang_sway, 34 + bang_sway),
        ],
        [(0, 43, 47), (1, 43, 46), (2, 43, 45), (3, 44, 45), (4, 44, 44)],
        [(0, 23, 26), (1, 24, 26), (2, 25, 25)],
        [(0, 56, 60), (1, 57, 61), (2, 59, 61)],
    ]
    bang_cells: set[tuple[int, int]] = set()
    for strand in bang_strands:
        for (y, x0, x1) in strand:
            for x in range(x0, x1 + 1):
                bang_cells.add((x, y))

    for (x, y) in bang_cells:
        if y + 1 < H and (x, y + 1) not in bang_cells and g[y + 1][x] == "skin":
            g[y + 1][x] = "skin_sh"

    for (x, y) in bang_cells:
        below_open = (x, y + 1) not in bang_cells
        left_open = (x - 1, y) not in bang_cells
        right_open = (x + 1, y) not in bang_cells
        if below_open and y >= 2:
            col = "h_out"
        elif (left_open or right_open) and y >= 2:
            col = "h_out" if y >= 4 else "h_sh2"
        elif y == 1 and x in (32, 33, 36, 37):
            col = "h_hi"
        elif y == 0:
            col = "h_lit"
        elif y in (5, 6) and not left_open and not right_open:
            col = "h_mid"
        elif y >= 6:
            col = "h_tip1"
        else:
            col = "h_lit" if x in (31, 32, 33, 35, 36, 37) else "h_mid"
        g[y][x] = col

    put(g, 35, 14, "nose")


# --------------------------------------------------------------------------- ribbon bow ----
BOW_SPRITE = [
    ".oo..oo.",
    "oHRooRHo",
    "oRMGGMRo",
    "oRDBWBDo",
    ".ooGGoo.",
    ".oR..Ro.",
    ".oo..oo.",
]
BOW_MAP = {
    "o": "rb_out", "D": "rb_d", "R": "rb_m", "M": "rb_m",
    "H": "rb_hi", "B": "bell_d", "G": "bell_m", "W": "bell_hi",
}


def draw_ribbon_bow(g: Grid, x0: int = 1, y0: int = 0, twinkle: bool = False, tail_shift: int = 0) -> None:
    """Crimson-rose ribbon bow with a gleaming golden cat-bell on the left temple."""
    for j, row in enumerate(BOW_SPRITE):
        shift = tail_shift if j >= 5 else 0
        for i, ch in enumerate(row):
            if ch == ".":
                continue
            col = BOW_MAP[ch]
            if twinkle and ch in ("G", "W"):
                col = "white"
            put(g, x0 + i + shift, y0 + j, col)


# --------------------------------------------------------------------------- anime eyes ----
SCLERA_BIG = [
    "..SSSSSSSSSSSS..",
    ".SSWWWWWWWWWWSS.",
    ".WWWWWWWWWWWWWW.",
    ".WWWWWWWWWWWWWW.",
    ".WWWWWWWWWWWWWW.",
    ".WWWWWWWWWWWWWW.",
    "..WWWWWWWWWWWW..",
    "..WWWWWWWWWWWW..",
    "...WWWWWWWWWW...",
    "....WWWWWWWW....",
    ".....WWWWWW.....",
]

IRIS_ANIME = [
    "..00WWW00..",
    ".000WWW000.",
    "00110W01100",
    "01220002210",
    "01220002210",
    "0222202W220",
    "02333333320",
    "02344444320",
    ".034444430.",
    "..0233320..",
]

IRIS_SURPRISED = [
    "..00W00..",
    ".00WWW00.",
    "012000210",
    "022000220",
    "023202320",
    "023444320",
    ".0344430.",
    "..02320..",
]

IRIS_STARRY_BIG = [
    "..000W000..",
    ".0011W1100.",
    "0012SWW2100",
    "012SWWWS210",
    "02SWWWWWS20",
    "012SWWWS210",
    "0233SW33320",
    "02344W44320",
    ".0344S4430.",
    "..0233320..",
]

IRIS_STARRY_SMALL = [
    "..0000000..",
    ".001111100.",
    "00122W22100",
    "0122SWS2210",
    "022SWWWS220",
    "0122SWS2210",
    "02333W33320",
    "02344444320",
    ".034444430.",
    "..0233320..",
]


def _make_dizzy_iris(phase: int) -> list[str]:
    rows = []
    cx, cy = 5.0, 4.7
    b = 2.65 / (2 * math.pi)
    for r in range(10):
        line = []
        for c in range(11):
            dx, dy = (c - cx) / 1.08, (r - cy)
            rad = math.hypot(dx, dy)
            if rad > 4.75:
                line.append(".")
            elif rad > 3.85:
                line.append("0")
            else:
                th = math.atan2(dy, dx) - phase * (math.pi / 4.0)
                d = (rad - b * (th % (2 * math.pi))) % 2.65
                if d < 1.15:
                    line.append("0")
                elif rad < 1.4:
                    line.append("4")
                else:
                    line.append("4" if d > 1.75 else "2")
        rows.append("".join(line))
    return rows


DIZZY_IRISES = [_make_dizzy_iris(p) for p in range(8)]


def draw_brow(g: Grid, side: str, style: str) -> None:
    if style == "none":
        return
    is_left = (side == "L")
    xs = range(15, 25) if is_left else range(47, 57)
    for idx, x in enumerate(xs):
        u = idx if is_left else (9 - idx)
        if style == "raised":
            y = 1 if 2 <= u <= 7 else 2
        elif style == "think":
            y = (1 if u <= 5 else 2) if is_left else (2 if u <= 4 else 1)
        elif style == "focused":
            y = 1 if u <= 3 else (2 if u <= 6 else 3)
        elif style == "sleepy":
            y = 2 if u <= 4 else 1
        elif style == "angry":
            y = 1 if u <= 1 else (2 if u <= 4 else (3 if u <= 7 else 4))
        else:
            continue
        if 0 <= y < H and g[y][x] in ("skin", "skin_sh"):
            put(g, x, y, "lash")


def draw_blink_closed_eye(g: Grid, side: str, y_line: int = 11, brow_style: str = "none") -> None:
    """Symmetric closed eyelid curve for blinks, sleepy nodding, and transitions."""
    is_left = (side == "L")
    ex = 13 if is_left else 43
    for u in range(-1, 15):
        x = ex + (u if is_left else (15 - u))
        if u in (-1, 14):
            put(g, x, y_line - 1, "lash_w")
        elif u in (0, 13):
            put(g, x, y_line - 1, "lash")
            put(g, x, y_line, "lash_w")
        else:
            put(g, x, y_line, "lash")
            if 2 <= u <= 11:
                put(g, x, y_line + 1, "lash")
    draw_brow(g, side, brow_style)


def draw_anime_eye(
    g: Grid,
    side: str,
    gaze_x: int = 0,
    gaze_y: int = 0,
    lid_drop: int = 0,
    wide: bool = False,
    flat_lid: bool = False,
    iris_kind: str = "normal",
    dizzy_phase: int = 0,
    code_glint: bool = False,
    brow_style: str = "none",
) -> None:
    if lid_drop >= 7:
        draw_blink_closed_eye(g, side, y_line=11, brow_style=brow_style)
        return

    is_left = (side == "L")
    ex = 13 if is_left else 43
    ey = 4 if wide else 5
    p = "b" if is_left else "e"

    top_clip = lid_drop
    bot_clip = 10

    ball: set[tuple[int, int]] = set()
    for r, row in enumerate(SCLERA_BIG):
        if r < top_clip or r > bot_clip:
            continue
        for c, ch in enumerate(row):
            if ch == ".":
                continue
            x, y = ex + c, ey + r
            col = "scl_s" if r <= top_clip + 1 else "white"
            put(g, x, y, col)
            ball.add((x, y))

    if iris_kind == "small":
        iris_grid = IRIS_SURPRISED
        ix0 = ex + 4 + gaze_x
        iy0 = ey + 2 + gaze_y
    elif iris_kind == "starry_big":
        iris_grid = IRIS_STARRY_BIG
        ix0 = ex + (3 if is_left else 2) + gaze_x
        iy0 = ey + gaze_y
    elif iris_kind == "starry_small":
        iris_grid = IRIS_STARRY_SMALL
        ix0 = ex + (3 if is_left else 2) + gaze_x
        iy0 = ey + gaze_y
    elif iris_kind == "dizzy":
        iris_grid = DIZZY_IRISES[dizzy_phase % 8]
        ix0 = ex + (3 if is_left else 2) + gaze_x
        iy0 = ey + gaze_y
    else:
        iris_grid = IRIS_ANIME
        ix0 = ex + (3 if is_left else 2) + gaze_x
        iy0 = ey + gaze_y

    for r, row in enumerate(iris_grid):
        for c, ch in enumerate(row):
            if ch == ".":
                continue
            x, y = ix0 + c, iy0 + r
            if (x, y) not in ball:
                continue
            if ch == "W":
                col = "white"
            elif ch == "S":
                col = "fx_star"
            else:
                col = f"{p}{ch}"
            if y == ey + top_clip and iris_kind not in ("dizzy", "starry_big", "starry_small") and col not in ("white", f"{p}0"):
                col = f"{p}0"
            put(g, x, y, col)

    if code_glint:
        gx = ix0 + 4
        gy = ey + top_clip + 2
        for dx, dy, col in (
            (0, 0, "white"), (1, 0, "white"), (2, 0, "fx_cyan"),
            (0, 1, "fx_cyan"), (1, 1, "white"), (2, 1, "fx_cyan"),
        ):
            if (gx + dx, gy + dy) in ball:
                put(g, gx + dx, gy + dy, col)

    ly = ey + top_clip
    use_flat = flat_lid or lid_drop >= 3
    for c in range(-2, 16):
        x = ex + c
        u = c if is_left else (15 - c)
        if u == -2:
            put(g, x, ly - 1, "lash_w")
            put(g, x, ly, "lash_w")
        elif u == -1:
            put(g, x, ly - 1, "lash_w")
            put(g, x, ly, "lash")
            put(g, x, ly + 1, "lash_w")
        elif u == 0:
            put(g, x, ly - 1, "lash")
            put(g, x, ly, "lash")
            put(g, x, ly + 1, "lash")
        elif u == 1:
            put(g, x, ly - (1 if use_flat else 2), "lash")
            put(g, x, ly - 1, "lash")
            put(g, x, ly, "lash")
            put(g, x, ly + 1, "lash")
        elif 2 <= u <= 12:
            if use_flat:
                put(g, x, ly - 1, "lash")
                put(g, x, ly, "lash")
                if u in (2, 3, 11, 12):
                    put(g, x, ly + 1, "lash")
            else:
                top_dy = -3 if 4 <= u <= 10 else -2
                bot_dy = -1 if 5 <= u <= 9 else 0
                for dy in range(top_dy, bot_dy + 1):
                    put(g, x, ly + dy, "lash")
        elif u == 13:
            put(g, x, ly - 1, "lash")
            put(g, x, ly, "lash")
            put(g, x, ly + 1, "lash")
        elif u == 14:
            put(g, x, ly, "lash")
            put(g, x, ly + 1, "lash_r")
            put(g, x, ly + 2, "lash_r")
        elif u == 15:
            put(g, x, ly + 1, "lash_w")

    if iris_kind == "normal" and lid_drop == 0 and not wide:
        cx_hi = ix0 + 5
        put(g, cx_hi, ey, "white")
        put(g, cx_hi - 1, ey + 1, "white")
        put(g, cx_hi, ey + 1, "white")
        put(g, cx_hi + 1, ey + 1, "white")

    draw_brow(g, side, brow_style)


def draw_closed_anime_eye(g: Grid, side: str, style: str = "happy", y_off: int = 0) -> None:
    is_left = (side == "L")
    ex = 13 if is_left else 43
    base_y = 9 + y_off

    if style == "pat":
        curve = [
            (-1, 0, "lash_w"), (0, 0, "lash"), (1, -1, "lash"), (2, -1, "lash"),
            (3, -2, "lash"), (4, -2, "lash"), (5, -2, "lash"), (6, -2, "lash"),
            (7, -2, "lash"), (8, -2, "lash"), (9, -2, "lash"), (10, -2, "lash"),
            (11, -1, "lash"), (12, -1, "lash"), (13, 0, "lash"), (14, 0, "lash_w"),
        ]
    else:
        curve = [
            (-1, -1, "lash_w"), (0, 0, "lash"), (1, -1, "lash"), (2, -2, "lash"),
            (3, -2, "lash"), (4, -3, "lash"), (5, -3, "lash"), (6, -3, "lash"),
            (7, -3, "lash"), (8, -3, "lash"), (9, -3, "lash"), (10, -2, "lash"),
            (11, -2, "lash"), (12, -1, "lash"), (13, 0, "lash"), (14, 0, "lash_w"),
        ]
    for (u, dy, col) in curve:
        x = ex + (u if is_left else (15 - u))
        y = base_y + dy
        put(g, x, y, col)
        if 1 <= u <= 12:
            put(g, x, y + 1, "lash")
        if style == "happy" and 4 <= u <= 9:
            put(g, x, y - 1, "lash_r")


def draw_blush(g: Grid, strong: bool = False, sides=("L", "R")) -> None:
    col = "blush_h" if strong else "blush"
    for side in sides:
        xs = (12, 15, 18, 21) if side == "L" else (49, 52, 55, 58)
        for bx in xs:
            put(g, bx, 14, col)
            put(g, bx + 1, 13, col)
            if strong:
                put(g, bx, 15, col)
                put(g, bx + 1, 14, "blush_h")


def draw_neko_mouth(g: Grid, open_smile: bool = True) -> None:
    put(g, 35, 14, "skin")
    if open_smile:
        for x in range(32, 39):
            put(g, x, 13, "mouth")
        for x in range(33, 38):
            put(g, x, 14, "mouth_in")
        put(g, 32, 14, "mouth")
        put(g, 38, 14, "mouth")
        for x in range(33, 38):
            put(g, x, 15, "mouth")
    else:
        for (x, y) in ((32, 13), (33, 14), (34, 13), (35, 13), (36, 13), (37, 14), (38, 13)):
            put(g, x, y, "mouth")


# --------------------------------------------------------------------------- manga FX ----
ANGER_BIG = [
    "..nnnnnnn..",
    ".nnRRnRRnn.",
    "nnnRRnRRnnn",
    "nRRRRnRRRRn",
    "nRRRRnRRRRn",
    "nnnnnnnnnnn",
    "nRRRRnRRRRn",
    "nRRRRnRRRRn",
    "nnnRRnRRnnn",
    ".nnRRnRRnn.",
    "..nnnnnnn..",
]
ANGER_SMALL = [
    "..nnnnn..",
    "..nRnRn..",
    "nnnRnRnnn",
    "nRRRnRRRn",
    "nnnnnnnnn",
    "nRRRnRRRn",
    "nnnRnRnnn",
    "..nRnRn..",
    "..nnnnn..",
]


def draw_anger_mark(g: Grid, cx: int = 65, cy: int = 5, big: bool = True) -> None:
    spr = ANGER_BIG if big else ANGER_SMALL
    rh, rw = len(spr) // 2, len(spr[0]) // 2
    for j, row in enumerate(spr):
        for i, ch in enumerate(row):
            if ch == ".":
                continue
            put(g, cx - rw + i, cy - rh + j, "fx_red" if ch == "R" else "h_out")


def draw_sweatdrop(g: Grid, cx: int = 66, cy: int = 4) -> None:
    spr = [
        "..o..",
        "..o..",
        ".oCo.",
        "oCWCo",
        "oCWCo",
        "oCCCo",
        ".ooo.",
    ]
    for j, row in enumerate(spr):
        for i, ch in enumerate(row):
            if ch == ".":
                continue
            col = "h_out" if ch == "o" else ("white" if ch == "W" else "fx_cyan")
            put(g, cx - 2 + i, cy - 3 + j, col)


def draw_sleepy_zs(g: Grid, stage: int = 1) -> None:
    """stage: 0 = small z, 1 = both Z + z, >=2 = hidden."""
    if stage >= 2:
        return
    small_z = ["ooooo", "oBBBo", "ooBoo", "oBBBo", "ooooo"]
    for j, row in enumerate(small_z):
        for i, ch in enumerate(row):
            if ch == "B":
                put(g, 61 + i, 8 + j, "fx_blue")
            elif ch == "o" and any(
                0 <= j + dy < len(small_z) and 0 <= i + dx < len(row) and small_z[j + dy][i + dx] == "B"
                for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1))
            ):
                put(g, 61 + i, 8 + j, "h_out")
    if stage == 1:
        big_z = ["oooooo", "oBBBBo", "oooBoo", "ooBooo", "oBBBBo", "oooooo"]
        for j, row in enumerate(big_z):
            for i, ch in enumerate(row):
                if ch == "B":
                    put(g, 64 + i, 1 + j, "fx_blue")
                elif ch == "o" and any(
                    0 <= j + dy < len(big_z) and 0 <= i + dx < len(row) and big_z[j + dy][i + dx] == "B"
                    for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1))
                ):
                    put(g, 64 + i, 1 + j, "h_out")


def draw_shock_rays(g: Grid) -> None:
    left_burst = [
        "..GG..",
        "...GGG",
        "....GG",
        "GG....",
        "GGGG..",
        "......",
        "....GG",
        "..GGG.",
        ".GG...",
    ]
    right_burst = [
        "...GG.",
        ".GGG..",
        ".GG...",
        "....GG",
        "..GGGG",
        "......",
        ".GG...",
        "..GGG.",
        "...GG.",
    ]
    for (bx, by, spr) in ((5, 6, left_burst), (60, 5, right_burst)):
        gold_pts = {
            (bx + i, by + j)
            for j, row in enumerate(spr)
            for i, ch in enumerate(row)
            if ch == "G"
        }
        for (gx, gy) in gold_pts:
            if (gx, gy + 1) not in gold_pts:
                put(g, gx, gy + 1, "h_out")
        for (gx, gy) in gold_pts:
            put(g, gx, gy, "fx_gold")


def draw_sparkle(g: Grid, cx: int, cy: int, col: str, big: bool = True) -> None:
    if big:
        for dx, dy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
            put(g, cx + dx, cy + dy, "h_out")
        put(g, cx, cy, "white")
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            put(g, cx + dx, cy + dy, col)
    else:
        put(g, cx, cy, col)


def _breeze_params(i: int, n: int) -> tuple[int, int, int, int]:
    k = (8 * i) // n
    bl = -1 if "00111000"[k % 8] == "1" else 0
    br = 1 if "00000111"[k % 8] == "1" else 0
    bs = 1 if "00011000"[k % 8] == "1" else 0
    bt = 1 if "01100010"[k % 8] == "1" else 0
    return bl, br, bs, bt


# --------------------------------------------------------------------------- frame builder ----
class Frames:
    """All 12 expression loops plus `<name>_out` / `<name>_in` blink-through transitions."""

    def __init__(self) -> None:
        self._loops = {n: getattr(self, f"{n}_loop")() for n in NAMES}

    def key_frame(self, name: str) -> Grid:
        """Canonical showcase key frame for each expression."""
        if name == "sleepy":
            g = blank()
            draw_anime_hair_and_skin(g)
            draw_anime_eye(g, "L", gaze_y=1, lid_drop=3, flat_lid=True, brow_style="sleepy")
            draw_anime_eye(g, "R", gaze_y=1, lid_drop=3, flat_lid=True, brow_style="sleepy")
            draw_sleepy_zs(g, stage=1)
            draw_ribbon_bow(g)
            return g
        if name == "wink":
            g = blank()
            draw_anime_hair_and_skin(g)
            draw_anime_eye(g, "L", gaze_x=0)
            draw_closed_anime_eye(g, "R", style="happy")
            draw_blush(g, strong=False, sides=("R",))
            draw_sparkle(g, 65, 5, "fx_gold", big=True)
            draw_ribbon_bow(g, twinkle=True)
            return g
        if name == "surprised":
            g = blank()
            draw_anime_hair_and_skin(g)
            draw_anime_eye(g, "L", wide=True, iris_kind="small", brow_style="raised")
            draw_anime_eye(g, "R", wide=True, iris_kind="small", brow_style="raised")
            draw_shock_rays(g)
            draw_ribbon_bow(g)
            return g
        if name == "annoyed":
            g = blank()
            draw_anime_hair_and_skin(g)
            draw_anime_eye(g, "L", lid_drop=2, flat_lid=True, brow_style="angry")
            draw_anime_eye(g, "R", lid_drop=2, flat_lid=True, brow_style="angry")
            draw_anger_mark(g, big=True)
            draw_ribbon_bow(g)
            return g
        return self._loops[name][0]

    def idle_loop(self, n: int = 48) -> list[Grid]:
        fr = []
        for i in range(n):
            bl, br, bs, bt = _breeze_params(i, n)
            g = blank()
            draw_anime_hair_and_skin(g, bl, br, bs)
            gx = 1 if 12 <= i < 18 else (-1 if 28 <= i < 34 else 0)
            ld = 4 if i in (41, 44) else (7 if i in (42, 43) else 0)
            draw_anime_eye(g, "L", gaze_x=gx, lid_drop=ld)
            draw_anime_eye(g, "R", gaze_x=gx, lid_drop=ld)
            draw_ribbon_bow(g, twinkle=(i in (20, 21)), tail_shift=bt)
            fr.append(g)
        return fr

    def happy_loop(self, n: int = 24) -> list[Grid]:
        fr = []
        for i in range(n):
            bl, br, bs, bt = _breeze_params(i, n)
            g = blank()
            draw_anime_hair_and_skin(g, bl, br, bs)
            draw_closed_anime_eye(g, "L", style="happy")
            draw_closed_anime_eye(g, "R", style="happy")
            draw_blush(g, strong=False)
            draw_neko_mouth(g, open_smile=True)
            big = (i % 8) < 4
            draw_sparkle(g, 8, 11, "fx_cyan", big=big)
            draw_sparkle(g, 65, 5, "fx_gold", big=not big)
            draw_sparkle(g, 63, 12, "fx_pink", big=big)
            draw_ribbon_bow(g, twinkle=(i % 8 in (0, 1)), tail_shift=bt)
            dy = -1 if (i % 12) in (2, 3, 4, 5) else 0
            fr.append(bob(g, dy))
        return fr

    def thinking_loop(self, n: int = 32) -> list[Grid]:
        fr = []
        for i in range(n):
            bl, br, bs, bt = _breeze_params(i, n)
            g = blank()
            draw_anime_hair_and_skin(g, bl, br, bs)
            gx = -2 if i < 16 else -1
            ld_l, ld_r = 1, 0
            if i in (29, 31):
                ld_l, ld_r = 3, 3
            elif i == 30:
                ld_l, ld_r = 5, 5
            draw_anime_eye(g, "L", gaze_x=gx, gaze_y=-1, lid_drop=ld_l, brow_style="think")
            draw_anime_eye(g, "R", gaze_x=gx, gaze_y=-1, lid_drop=ld_r, brow_style="think")
            draw_ribbon_bow(g, tail_shift=bt)
            fr.append(g)
        return fr

    def working_loop(self, n: int = 28) -> list[Grid]:
        fr = []
        for i in range(n):
            bl, br, bs, bt = _breeze_params(i, n)
            g = blank()
            draw_anime_hair_and_skin(g, bl, br, bs)
            p = i % 14
            gx = -1 if p < 4 else (0 if p < 8 else (1 if p < 12 else 0))
            glint = (i % 3 != 2)
            ld = 7 if i == 26 else 2
            draw_anime_eye(g, "L", gaze_x=gx, lid_drop=ld, flat_lid=True, code_glint=glint, brow_style="focused")
            draw_anime_eye(g, "R", gaze_x=gx, lid_drop=ld, flat_lid=True, code_glint=glint, brow_style="focused")
            draw_ribbon_bow(g, tail_shift=bt)
            fr.append(g)
        return fr

    def searching_loop(self, n: int = 32) -> list[Grid]:
        fr = []
        for i in range(n):
            bl, br, bs, bt = _breeze_params(i, n)
            g = blank()
            draw_anime_hair_and_skin(g, bl, br, bs)
            if i < 13:
                gx, sq = 2, (7 <= i <= 11)
            elif i < 17:
                gx, sq = 0, False
            elif i < 29:
                gx, sq = -2, (22 <= i <= 26)
            else:
                gx, sq = 0, False
            ld = 1 if sq else 0
            draw_anime_eye(g, "L", gaze_x=gx, lid_drop=ld, brow_style="raised")
            draw_anime_eye(g, "R", gaze_x=gx, lid_drop=ld, brow_style="raised")
            if i in (8, 9, 10):
                draw_sparkle(g, 65, 5, "fx_gold", big=(i == 9))
            if i in (23, 24, 25):
                draw_sparkle(g, 8, 11, "fx_cyan", big=(i == 24))
            draw_ribbon_bow(g, tail_shift=bt)
            fr.append(g)
        return fr

    def wink_loop(self, n: int = 28) -> list[Grid]:
        fr = []
        for i in range(n):
            bl, br, bs, bt = _breeze_params(i, n)
            g = blank()
            draw_anime_hair_and_skin(g, bl, br, bs)
            draw_anime_eye(g, "L", gaze_x=0)
            if i == 0:
                draw_anime_eye(g, "R", lid_drop=4)
            else:
                draw_closed_anime_eye(g, "R", style="happy")
            draw_blush(g, strong=False, sides=("R",))
            if (i % 14) in (4, 5, 6, 7, 8):
                draw_sparkle(g, 65, 5, "fx_gold", big=((i % 14) in (5, 6, 7)))
            draw_ribbon_bow(g, twinkle=((i % 14) in (5, 6)), tail_shift=bt)
            dy = -1 if i in (4, 5, 6, 7) else 0
            fr.append(bob(g, dy))
        return fr

    def surprised_loop(self, n: int = 24) -> list[Grid]:
        fr = []
        for i in range(n):
            bl, br, bs, bt = _breeze_params(i, n)
            g = blank()
            draw_anime_hair_and_skin(g, bl, br, bs)
            jx = 1 if (i % 8) == 0 else (-1 if (i % 8) == 4 else 0)
            draw_anime_eye(g, "L", gaze_x=jx, wide=True, iris_kind="small", brow_style="raised")
            draw_anime_eye(g, "R", gaze_x=jx, wide=True, iris_kind="small", brow_style="raised")
            if (i % 6) < 4:
                draw_shock_rays(g)
            draw_ribbon_bow(g, tail_shift=bt)
            dy = -1 if i in (0, 1, 2, 12, 13) else 0
            fr.append(bob(g, dy))
        return fr

    def starry_loop(self, n: int = 24) -> list[Grid]:
        fr = []
        for i in range(n):
            bl, br, bs, bt = _breeze_params(i, n)
            g = blank()
            draw_anime_hair_and_skin(g, bl, br, bs)
            kind = "starry_big" if (i % 6) < 4 else "starry_small"
            draw_anime_eye(g, "L", iris_kind=kind)
            draw_anime_eye(g, "R", iris_kind=kind)
            draw_blush(g, strong=False)
            big = (i % 8) < 4
            draw_sparkle(g, 8, 11, "fx_cyan", big=big)
            draw_sparkle(g, 65, 5, "fx_gold", big=not big)
            draw_sparkle(g, 63, 12, "fx_pink", big=big)
            draw_ribbon_bow(g, twinkle=((i % 12) in (3, 4)), tail_shift=bt)
            dy = -1 if (i % 12) in (3, 4, 5) else 0
            fr.append(bob(g, dy))
        return fr

    def pat_loop(self, n: int = 24) -> list[Grid]:
        fr = []
        for i in range(n):
            bl, br, bs, bt = _breeze_params(i, n)
            g = blank()
            draw_anime_hair_and_skin(g, bl, br, bs)
            draw_closed_anime_eye(g, "L", style="pat", y_off=1)
            draw_closed_anime_eye(g, "R", style="pat", y_off=1)
            draw_blush(g, strong=((i % 6) < 3))
            draw_neko_mouth(g, open_smile=False)
            draw_ribbon_bow(g, tail_shift=bt)
            dy = 1 if (i % 12) in (2, 3, 4, 5) else 0
            fr.append(bob(g, dy))
        return fr

    def sleepy_loop(self, n: int = 40) -> list[Grid]:
        fr = []
        for i in range(n):
            bl, br, bs, bt = _breeze_params(i, n)
            g = blank()
            draw_anime_hair_and_skin(g, bl, br, bs)
            dy = 0
            if 10 <= i < 16:
                ld, dy = 5, 1
            elif 16 <= i < 32:
                ld, dy = 7, (1 if (i % 16) < 8 else 0)
            elif 32 <= i < 36:
                ld = 5
            else:
                ld = 3
            draw_anime_eye(g, "L", gaze_y=1, lid_drop=ld, flat_lid=True, brow_style="sleepy")
            draw_anime_eye(g, "R", gaze_y=1, lid_drop=ld, flat_lid=True, brow_style="sleepy")
            draw_sleepy_zs(g, stage=(i // 5) % 4)
            draw_ribbon_bow(g, tail_shift=bt)
            fr.append(bob(g, dy))
        return fr

    def annoyed_loop(self, n: int = 28) -> list[Grid]:
        fr = []
        for i in range(n):
            bl, br, bs, bt = _breeze_params(i, n)
            g = blank()
            draw_anime_hair_and_skin(g, bl, br, bs)
            gx = 0 if i < 16 else -1
            draw_anime_eye(g, "L", gaze_x=gx, lid_drop=2, flat_lid=True, brow_style="angry")
            draw_anime_eye(g, "R", gaze_x=gx, lid_drop=2, flat_lid=True, brow_style="angry")
            draw_anger_mark(g, big=((i % 6) < 4))
            draw_ribbon_bow(g, tail_shift=bt)
            dy = -1 if (i % 6) == 0 else 0
            fr.append(bob(g, dy))
        return fr

    def dizzy_loop(self, n: int = 24) -> list[Grid]:
        fr = []
        for i in range(n):
            bl, br, bs, bt = _breeze_params(i, n)
            g = blank()
            draw_anime_hair_and_skin(g, bl, br, bs)
            wx = 1 if 4 <= i < 10 else (-1 if 16 <= i < 22 else 0)
            draw_anime_eye(g, "L", gaze_x=wx, iris_kind="dizzy", dizzy_phase=i % 8, brow_style="sleepy")
            draw_anime_eye(g, "R", gaze_x=wx, iris_kind="dizzy", dizzy_phase=i % 8, brow_style="sleepy")
            drop = (i // 4) % 3
            draw_sweatdrop(g, cx=66, cy=4 + drop)
            draw_ribbon_bow(g, tail_shift=bt)
            fr.append(g)
        return fr

    def loop(self, name: str) -> list[Grid]:
        return self._loops[name]

    # -- blink-through transitions --
    def half(self, name: str) -> Grid:
        if name in ("happy", "pat"):
            return self.key_frame(name)
        g = blank()
        draw_anime_hair_and_skin(g)
        if name == "wink":
            draw_anime_eye(g, "L", lid_drop=4)
            draw_closed_anime_eye(g, "R", style="happy")
            draw_blush(g, strong=False, sides=("R",))
        elif name == "thinking":
            draw_anime_eye(g, "L", gaze_x=-2, gaze_y=-1, lid_drop=4, brow_style="think")
            draw_anime_eye(g, "R", gaze_x=-2, gaze_y=-1, lid_drop=4, brow_style="think")
        elif name == "working":
            draw_anime_eye(g, "L", lid_drop=4, flat_lid=True, brow_style="focused")
            draw_anime_eye(g, "R", lid_drop=4, flat_lid=True, brow_style="focused")
        elif name == "searching":
            draw_anime_eye(g, "L", gaze_x=2, lid_drop=4, brow_style="raised")
            draw_anime_eye(g, "R", gaze_x=2, lid_drop=4, brow_style="raised")
        elif name == "surprised":
            draw_anime_eye(g, "L", lid_drop=4, iris_kind="small", brow_style="raised")
            draw_anime_eye(g, "R", lid_drop=4, iris_kind="small", brow_style="raised")
        elif name == "starry":
            draw_anime_eye(g, "L", lid_drop=4, iris_kind="starry_small")
            draw_anime_eye(g, "R", lid_drop=4, iris_kind="starry_small")
            draw_blush(g, strong=False)
        elif name == "sleepy":
            draw_anime_eye(g, "L", gaze_y=1, lid_drop=5, flat_lid=True, brow_style="sleepy")
            draw_anime_eye(g, "R", gaze_y=1, lid_drop=5, flat_lid=True, brow_style="sleepy")
        elif name == "annoyed":
            draw_anime_eye(g, "L", lid_drop=4, flat_lid=True, brow_style="angry")
            draw_anime_eye(g, "R", lid_drop=4, flat_lid=True, brow_style="angry")
            draw_anger_mark(g, big=False)
        elif name == "dizzy":
            draw_anime_eye(g, "L", lid_drop=4, iris_kind="dizzy", dizzy_phase=0, brow_style="sleepy")
            draw_anime_eye(g, "R", lid_drop=4, iris_kind="dizzy", dizzy_phase=0, brow_style="sleepy")
        else:
            draw_anime_eye(g, "L", lid_drop=4)
            draw_anime_eye(g, "R", lid_drop=4)
        draw_ribbon_bow(g)
        return g

    def closed(self, name: str) -> Grid:
        g = blank()
        draw_anime_hair_and_skin(g)
        brow = "angry" if name == "annoyed" else ("focused" if name == "working" else ("sleepy" if name in ("sleepy", "dizzy") else "none"))
        draw_blink_closed_eye(g, "L", y_line=11, brow_style=brow)
        draw_blink_closed_eye(g, "R", y_line=11, brow_style=brow)
        if name == "happy":
            draw_blush(g, strong=False)
            draw_neko_mouth(g, open_smile=True)
        elif name == "pat":
            draw_blush(g, strong=True)
            draw_neko_mouth(g, open_smile=False)
        elif name == "wink":
            draw_blush(g, strong=False, sides=("R",))
        elif name == "annoyed":
            draw_anger_mark(g, big=False)
        draw_ribbon_bow(g)
        return g

    def out(self, name: str) -> list[Grid]:
        return [self.half(name)]

    def enter(self, name: str) -> list[Grid]:
        return [self.closed(name), self.half(name)]

    def sections(self) -> list[tuple[str, list[Grid]]]:
        """Every named section in file order: the 12 loops, then each `<name>_out` and `<name>_in`."""
        secs = [(n, self.loop(n)) for n in NAMES]
        for n in NAMES:
            secs.append((f"{n}_out", self.out(n)))
            secs.append((f"{n}_in", self.enter(n)))
        return secs


# --------------------------------------------------------------------------- exports ----
def save_keys_sheet(fr: Frames, path: Path = KEYS_PNG) -> None:
    """Save the 12 canonical 72x16 key frames stacked vertically (72x192 PNG)."""
    sheet = Image.new("RGB", (W, H * len(NAMES)))
    for idx, name in enumerate(NAMES):
        sheet.paste(to_image(fr.key_frame(name)), (0, idx * H))
    path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(path, "PNG")


def soft_led(im: Image.Image, s: int = 6) -> Image.Image:
    """LED-style preview: each pixel is a bright tile with a subtle darker 1 px seam."""
    out = Image.new("RGB", (im.width * s, im.height * s), (16, 16, 22))
    d = ImageDraw.Draw(out)
    for y in range(im.height):
        for x in range(im.width):
            c = im.getpixel((x, y))
            d.rectangle([x * s, y * s, x * s + s - 1, y * s + s - 1], fill=tuple(int(v * 0.74) for v in c))
            d.rectangle([x * s, y * s, x * s + s - 2, y * s + s - 2], fill=c)
    return out


def _quantize_shared(rgb_frames: list[Image.Image], colors: int = 128) -> list[Image.Image]:
    sample_idx = sorted({0, len(rgb_frames) // 5, len(rgb_frames) // 2, (4 * len(rgb_frames)) // 5})
    w, h = rgb_frames[0].size
    strip = Image.new("RGB", (w, h * len(sample_idx)))
    for k, idx in enumerate(sample_idx):
        strip.paste(rgb_frames[idx], (0, k * h))
    pal = strip.quantize(colors=colors, method=Image.Quantize.MEDIANCUT)
    return [im.quantize(palette=pal, dither=Image.Dither.NONE) for im in rgb_frames]


def save_gif(frames: list[Grid], path: Path, s: int = 6, ms: int = 100) -> None:
    rgb = [soft_led(to_image(g), s) for g in frames]
    q = _quantize_shared(rgb, colors=128)
    path.parent.mkdir(parents=True, exist_ok=True)
    q[0].save(path, save_all=True, append_images=q[1:], duration=ms, loop=0, optimize=True)


def save_docs_gifs(fr: Frames, docs_dir: Path) -> None:
    """Export `docs/images/expressions.gif` (12-mood grid) and `docs/images/showcase.gif` (bezel reel)."""
    docs_dir.mkdir(parents=True, exist_ok=True)

    # 1. expressions.gif (4x LED grid, 48 frames @ 10 FPS, shared palette)
    scale = 4
    cell_w, cell_h = W * scale, H * scale
    pad_x, pad_y, label_h = 14, 12, 20
    cols, rows = 2, 6
    sheet_w = cols * cell_w + (cols + 1) * pad_x
    sheet_h = rows * (cell_h + label_h + pad_y) + pad_y

    grid_rgb: list[Image.Image] = []
    for f in range(48):
        canvas = Image.new("RGB", (sheet_w, sheet_h), (24, 24, 34))
        draw = ImageDraw.Draw(canvas)
        for idx, name in enumerate(NAMES):
            r, c = divmod(idx, cols)
            x = pad_x + c * (cell_w + pad_x)
            y = pad_y + r * (cell_h + label_h + pad_y)
            draw.text((x, y + 4), name, fill=(235, 232, 248))
            seq = fr.loop(name)
            canvas.paste(soft_led(to_image(seq[f % len(seq)]), scale), (x, y + label_h))
        grid_rgb.append(canvas)

    q_grid = _quantize_shared(grid_rgb, colors=128)
    q_grid[0].save(
        docs_dir / "expressions.gif",
        save_all=True,
        append_images=q_grid[1:],
        duration=100,
        loop=0,
        optimize=True,
    )

    # 2. showcase.gif (bezel-framed highlight reel with blink-through transitions)
    reel_order = ["idle", "happy", "wink", "starry", "working", "surprised", "annoyed", "dizzy", "pat"]
    reel_grids: list[Grid] = []
    for idx, name in enumerate(reel_order):
        if idx > 0:
            reel_grids.extend(fr.enter(name))
        seq = fr.loop(name)
        reel_grids.extend(seq[:16])
        reel_grids.extend(fr.out(name))
    reel_grids.extend(fr.enter("idle"))

    s_show = 6
    bw, bh = W * s_show + 20, H * s_show + 20  # 452 x 116 matching bezel look
    show_rgb: list[Image.Image] = []
    for g in reel_grids:
        frame = Image.new("RGB", (bw, bh), (18, 18, 24))
        d = ImageDraw.Draw(frame)
        d.rounded_rectangle([2, 2, bw - 3, bh - 3], radius=8, fill=(28, 28, 36), outline=(56, 56, 70), width=2)
        frame.paste(soft_led(to_image(g), s_show), (10, 10))
        show_rgb.append(frame)

    q_show = _quantize_shared(show_rgb, colors=128)
    q_show[0].save(
        docs_dir / "showcase.gif",
        save_all=True,
        append_images=q_show[1:],
        duration=100,
        loop=0,
        optimize=True,
    )


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="Preview the Hagemi Eyes loops as GIFs")
    ap.add_argument("out_dir", type=Path)
    args = ap.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    fr = Frames()
    secs = dict(fr.sections())
    for n in NAMES:
        save_gif(secs[n], args.out_dir / f"loop_{n}.gif")
    reel: list[Grid] = []
    for n in NAMES:
        reel += secs[f"{n}_in"] + secs[n] + secs[f"{n}_out"]
    save_gif(reel, args.out_dir / "showreel.gif")
    print(f"wrote {len(NAMES) + 1} GIFs to {args.out_dir}")
