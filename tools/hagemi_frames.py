#!/usr/bin/env python3
"""
Hagemi Eyes front-display frames, built from the 12 cleaned 72x16 key frames in
`tools/art/hagemi_keys.png` (one 72x16 row per expression, in `NAMES` order).

The key frames come from Codex (diffusion) concept sheets, snapped to a fixed palette and
cleaned up: flat skin with shadows only where the hair casts it, one shared hair layer and star
pin, no mouth except on happy. The art direction is to keep those eyes and hair, so the
animations move the key frames' own pixels instead of redrawing them:

  lid(g, frac)    the upper lash slides down over the eye (frac 1 = closed, a lash curve)
  glance(g, dx)   the eye contents slide sideways inside the eye mask
  bob(g, dy)      the whole face moves 1 px
  breeze(g, ...)  small hair parts translate 1 px sideways, each on its own schedule

Only shapes that do not survive pixelation are drawn as sprites: the starry four-point star,
the dizzy spiral, the anger mark (Codex's design: four red L pieces around a navy cross),
and tiny sparkles.

Sections (same names, lengths and beats as the earlier procedural design):
  <name>       the looping expression
  <name>_out   1 frame: the expression's eyes half shut (played when leaving it)
  <name>_in    2 frames: closed, then half open (played when entering it)

Frames are grids of palette names; `to_image()` turns one into a 72x16 RGB image.
"""

from __future__ import annotations

import math
from collections import Counter
from pathlib import Path

from PIL import Image

W, H = 72, 16
KEYS_PNG = Path(__file__).resolve().parent / "art" / "hagemi_keys.png"

NAMES = ["idle", "happy", "thinking", "working", "searching", "wink",
         "surprised", "starry", "pat", "sleepy", "annoyed", "dizzy"]

# --------------------------------------------------------------------------- palette ----
COL_HEX = {
    "hairline": "#22195A", "hair_d": "#3A32A6", "hair_m": "#5A54DE", "hair_b": "#8580F6",
    "hair_s": "#C9CBFF", "orch_d": "#7A3CC0", "orch": "#A25ED8", "pink_h": "#DA8CEE",
    "pink_h2": "#F2A6F0",
    "skin": "#FFE6DC", "skin_s": "#F2C4BE", "blush": "#FF9EB8", "blush_hi": "#FF7AA0",
    "nose": "#E2A2A4", "mouth": "#9C3A52", "mouth_in": "#FF7F9E",
    "lash": "#1E0E22", "lash_r": "#8E2440",
    "white": "#FFFFFF", "scl_s": "#D8CCEA",
    "m0": "#4A0A50", "m1": "#8E1A78", "m2": "#D0309A", "m3": "#FF6CC0", "m4": "#FFB2E2",
    "g0": "#5A2604", "g1": "#A65A0A", "g2": "#E8961C", "g3": "#FFC83A", "g4": "#FFEE9A",
    "cyan": "#7FF2FF", "gold": "#FFE070", "red": "#FF3050",
    "lilac": "#E7A6FF", "sky": "#9CC8FF", "sparkle_b": "#8CA8FF",
}
COL = {n: (int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16)) for n, c in COL_HEX.items()}
NAME_OF = {rgb: n for n, rgb in COL.items()}

CLASS: dict[str, str] = {}
for _n in ("hairline", "hair_d", "hair_m", "hair_b", "hair_s", "orch_d", "orch", "pink_h", "pink_h2"):
    CLASS[_n] = "hair"
for _n in ("skin", "skin_s", "blush", "mouth"):
    CLASS[_n] = "skin"
for _n in ("lash", "lash_r"):
    CLASS[_n] = "lash"
for _n in ("white", "scl_s"):
    CLASS[_n] = "sclera"
for _n in ("m0", "m1", "m2", "m3", "m4", "g0", "g1", "g2", "g3", "g4"):
    CLASS[_n] = "iris"
for _n in ("cyan", "gold", "red"):
    CLASS[_n] = "fx"

Grid = list[list[str]]


def cls(n: str) -> str:
    return CLASS.get(n, "other")


def cp(g: Grid) -> Grid:
    return [r[:] for r in g]


def to_image(g: Grid) -> Image.Image:
    im = Image.new("RGB", (W, H))
    im.putdata([COL[n] for row in g for n in row])
    return im


def load_keys(path: Path = KEYS_PNG) -> dict[str, Grid]:
    im = Image.open(path).convert("RGB")
    if im.size != (W, H * len(NAMES)):
        raise ValueError(f"{path}: expected {W}x{H * len(NAMES)}, got {im.size[0]}x{im.size[1]}")
    px = im.load()
    keys = {}
    for k, name in enumerate(NAMES):
        g = []
        for y in range(H):
            row = []
            for x in range(W):
                c = px[x, k * H + y]
                if c not in NAME_OF:
                    raise ValueError(f"{path}: {name} ({x},{y}) colour {c} is not in the palette")
                row.append(NAME_OF[c])
            g.append(row)
        keys[name] = g
    return keys


# ------------------------------------------------------------------------ star pin ----
STAR = [  # Codex's iridescent pin, 7x7, outlined in hairline navy
    "...c...",
    "...W...",
    "..lWc..",
    "cWWWWWg",
    "..cWl..",
    "...W...",
    "...g...",
]
STAR_COL = {"c": "cyan", "W": "white", "l": "lilac", "g": "gold"}
STAR_X, STAR_Y = 62, -1


def in_star(x: int, y: int) -> bool:
    return x >= STAR_X - 1 and y <= STAR_Y + 7


def star_pin(g: Grid, phase: int = 0, flash: bool = False) -> Grid:
    """The pin's glints rotate colours with `phase`; `flash` adds a white twinkle."""
    g = cp(g)
    rot = ["cyan", "lilac", "gold", "sparkle_b"]
    for j, row in enumerate(STAR):
        for i, ch in enumerate(row):
            x, y = STAR_X + i, STAR_Y + j
            if ch == "." or not (0 <= x < W and 0 <= y < H):
                continue
            n = STAR_COL[ch]
            if n in rot:
                n = rot[(rot.index(n) + phase) % 4]
            g[y][x] = n
    for j in range(-1, 8):
        for i in range(-1, 8):
            x, y = STAR_X + i, STAR_Y + j
            if not (0 <= x < W and 0 <= y < H):
                continue
            inside = 0 <= j < 7 and 0 <= i < 7 and STAR[j][i] != "."
            near = any(0 <= j + b < 7 and 0 <= i + a < 7 and STAR[j + b][i + a] != "."
                       for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1)))
            if near and not inside:
                g[y][x] = "hairline"
    if flash:
        for (x, y) in ((STAR_X + 3, 0), (STAR_X + 1, 2), (STAR_X + 5, 2), (STAR_X + 3, 4)):
            if 0 <= y < H:
                g[y][x] = "white"
    return g


# ----------------------------------------------------------------------- eye masks ----
EYES = {"L": (3, 34), "R": (37, 68)}


def _components(pts):
    pts = set(pts)
    comps = []
    while pts:
        stack = [pts.pop()]
        comp = set(stack)
        while stack:
            x, y = stack.pop()
            for a in (-1, 0, 1):
                for b in (-1, 0, 1):
                    q = (x + a, y + b)
                    if q in pts:
                        pts.remove(q)
                        comp.add(q)
                        stack.append(q)
        comps.append(comp)
    return comps


def eyeball(g: Grid, side: str) -> set:
    """White + iris of one eye (largest blob and its neighbours), plus the pupil / glints enclosed in it."""
    x0, x1 = EYES[side]
    raw = [(x, y) for y in range(2, H) for x in range(x0, x1 + 1)
           if (cls(g[y][x]) in ("iris", "sclera") or (side == "R" and g[y][x] == "gold" and x <= 57))
           and not in_star(x, y)]
    if not raw:
        return set()
    comps = sorted(_components(raw), key=len, reverse=True)
    big = comps[0]
    bx0, by0 = min(p[0] for p in big) - 3, min(p[1] for p in big) - 3
    bx1, by1 = max(p[0] for p in big) + 3, max(p[1] for p in big) + 3
    pts = set(big)
    for c in comps[1:]:
        cx = sum(p[0] for p in c) / len(c)
        cy = sum(p[1] for p in c) / len(c)
        if bx0 <= cx <= bx1 and by0 <= cy <= by1 and len(c) >= 2:
            pts |= c
    for y in range(2, H):
        row = sorted(x for (x, yy) in pts if yy == y)
        if len(row) < 2:
            continue
        for x in range(row[0], row[-1] + 1):
            if (x, y) in pts:
                continue
            if cls(g[y][x]) in ("lash", "fx", "skin", "other") and \
                    any((x - d, y) in pts for d in (1, 2, 3)) and any((x + d, y) in pts for d in (1, 2, 3)):
                pts.add((x, y))
    return pts


def lash_runs(g: Grid, ball: set, maxh: int = 3) -> dict:
    """Per eyeball column: the upper lash run right above it (at most maxh rows: the lash merges
    into the dark hair outline, which must stay put)."""
    tops: dict[int, int] = {}
    for (x, y) in ball:
        tops[x] = min(tops.get(x, 99), y)
    runs = {}
    for x, t in tops.items():
        y = t - 1
        if y >= 1 and cls(g[y][x]) != "lash" and cls(g[y - 1][x]) == "lash":
            y -= 1
        if y < 0 or cls(g[y][x]) != "lash" or in_star(x, y):
            continue
        yb = y
        while y - 1 >= 0 and cls(g[y - 1][x]) == "lash" and yb - (y - 1) < maxh:
            y -= 1
        runs[x] = (y, yb)
    return runs


def _shade(g: Grid, x: int, y: int) -> str:
    return "skin_s" if (y >= 1 and cls(g[y - 1][x]) == "hair" and y <= 10) else "skin"


# ----------------------------------------------------------------------- operators ----
HAIR_SOLID = {"hairline", "hair_d", "hair_m", "hair_b", "orch_d", "orch", "pink_h", "pink_h2"}


def upper_lash_mask(g: Grid, side: str, ball: set):
    """All upper-lash pixels belonging to this eye's frame (including outer & inner corners),
    excluding dark hair-bang outlines that share the `lash` palette entry."""
    core = [(x, y) for (x, y) in ball if y < H - 1]
    if not core:
        core = list(ball)
    bx0 = min(x for x, _ in core)
    bx1 = max(x for x, _ in core)
    eye_bot = max(y for _, y in core)
    x0, x1 = EYES[side]

    tops: dict[int, int] = {}
    for x, y in core:
        tops[x] = min(tops.get(x, 99), y)
    seeds = set()
    for x, t in tops.items():
        for dy in (1, 2):
            y = t - dy
            if 2 <= y < H and cls(g[y][x]) == "lash" and not in_star(x, y):
                seeds.add((x, y))

    mask = set(seeds)
    stack = list(seeds)
    lim_l = max(x0, bx0 - 3)
    lim_r = min(x1, bx1 + 4)
    while stack:
        x, y = stack.pop()
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            nx, ny = x + dx, y + dy
            if (nx, ny) in mask or not (lim_l <= nx <= lim_r and 2 <= ny <= eye_bot - 2):
                continue
            if in_star(nx, ny) or cls(g[ny][nx]) != "lash":
                continue
            # Keep the center hair bang outline (between the two eyes) in place
            if side == "L" and nx >= bx1 and nx + 1 < W and g[ny][nx + 1] in HAIR_SOLID:
                continue
            if side == "R" and nx <= bx0 and nx - 1 >= 0 and g[ny][nx - 1] in HAIR_SOLID:
                continue
            # Keep far-side hair outline in place
            if side == "L" and nx <= bx0 - 2 and ny <= 6 and nx - 1 >= 0 and g[ny][nx - 1] in HAIR_SOLID:
                continue
            if side == "R" and nx >= bx1 + 2 and ny <= 6 and nx + 1 < W and g[ny][nx + 1] in HAIR_SOLID:
                continue
            mask.add((nx, ny))
            stack.append((nx, ny))
    return mask, bx0, bx1, eye_bot


def lid(g: Grid, frac: float, sides=("L", "R"), clear_below=None) -> Grid:
    """Lower the entire upper eye frame (arch + corners) together toward a smooth closed-eye
    curve. frac >= 0.999 closes the eye and clears eye contents below the closed lash."""
    if frac <= 0:
        return g
    out = cp(g)
    closing = frac >= 0.999 if clear_below is None else clear_below
    for side in sides:
        ball = eyeball(g, side)
        if not ball:
            continue
        mask, bx0, bx1, eye_bot = upper_lash_mask(g, side, ball)
        if not mask:
            continue
        cols: dict[int, list[int]] = {}
        for x, y in mask:
            if x not in cols:
                cols[x] = [y, y]
            else:
                cols[x][0] = min(cols[x][0], y)
                cols[x][1] = max(cols[x][1], y)

        y_close = min(H - 3, eye_bot - 2)
        cx = (bx0 + bx1) / 2.0
        half_w = max(1.0, (bx1 - bx0) / 2.0)

        new_yb: dict[int, int] = {}
        for x, (ya, yb) in cols.items():
            dist = abs(x - cx) / half_w
            yc = y_close - (1 if dist > 0.85 else 0)
            new_yb[x] = int(round(yb + frac * (yc - yb)))

        # Clear original upper lash pixels to skin
        for x, (ya, yb) in cols.items():
            for y in range(ya, yb + 1):
                out[y][x] = _shade(out, x, y) if y == ya else "skin"

        # Draw lowered lid at new_yb, clearing everything between old ya and new top
        max_thick = 2 if closing else 3
        for x, (ya, yb) in cols.items():
            nyb = new_yb[x]
            thick = min(yb - ya + 1, max_thick)
            nya = nyb - thick + 1
            for y in range(ya, min(H, nya)):
                if not in_star(x, y) and out[y][x] not in HAIR_SOLID:
                    out[y][x] = _shade(out, x, y) if y == ya else "skin"
            for k in range(thick):
                src_y = yb - k
                dst_y = nyb - k
                if 0 <= dst_y < H and not in_star(x, dst_y):
                    out[dst_y][x] = g[src_y][x] if cls(g[src_y][x]) == "lash" else "lash"

        if closing:
            rx = sorted(new_yb)
            for x in range(min(rx) - 1, max(rx) + 2):
                if not 0 <= x < W:
                    continue
                nb = new_yb[min(rx, key=lambda c: abs(c - x))]
                # Clear stray eye-corner hair_s above the closed lid too (e.g. sleepy)
                for y in range(6, nb):
                    if out[y][x] == "hair_s" and bx0 - 2 <= x <= bx1 + 2:
                        out[y][x] = "skin"
                for y in range(nb + 1, H):
                    n = out[y][x]
                    if in_star(x, y) or n in ("blush", "mouth", "red"):
                        continue
                    if cls(n) in ("lash", "iris", "sclera", "other") or (n == "gold" and side == "R") \
                            or (n in ("hair_s", "cyan") and bx0 - 2 <= x <= bx1 + 2):
                        out[y][x] = "skin"
            for (x, y) in ball:
                if cls(out[y][x]) in ("iris", "sclera"):
                    out[y][x] = "skin"
        else:
            for x, (ya, yb) in cols.items():
                nya = new_yb[x] - min(yb - ya + 1, max_thick) + 1
                for y in range(ya, max(ya, nya)):
                    if out[y][x] == "hair_s":
                        out[y][x] = "skin"
    return out


def glance(g: Grid, dx: int, sides=("L", "R")) -> Grid:
    if dx == 0:
        return g
    out = cp(g)
    for side in sides:
        ball = eyeball(g, side)
        if not ball:
            continue
        top = min(y for (_, y) in ball)
        for (x, y) in ball:
            src = (x - dx, y)
            if src in ball:
                out[y][x] = g[src[1]][src[0]]
            else:       # uncovered eye white: shaded in the lid's shadow (top rows), white below
                out[y][x] = "scl_s" if y <= top + 1 else "white"
    return out


def bob(g: Grid, dy: int) -> Grid:
    if dy == 0:
        return g
    return [g[min(H - 1, max(0, y - dy))][:] for y in range(H)]


# --- breeze: small parts of the hair translate 1 px sideways, each on its own schedule ---
# A part is a few row segments of the shared hair layer (a lock's tips, a bang's tip), each
# bounded by bare skin. While its pattern says 1, the whole part (outline, fill, the skin gaps
# inside it) shifts 1 px in its direction `d`; it never goes further and never swings both ways.
# Patterns have 8 steps spread over the loop, all start at 0 (so loops and transitions meet the
# plain key frame) and differ per part, so a few independent moves read as a breeze.
# (name, [(row, x0, x1), ...], d, pattern)
HAIR_PARTS = [
    ("left lock tips", [(13, 0, 10), (14, 0, 10), (15, 0, 10)], -1, "00111000"),
    ("right lock tips", [(13, 59, 71), (14, 59, 71), (15, 59, 71)], 1, "00000111"),
    ("middle lock tips", [(8, 31, 39), (9, 37, 39)], 1, "00011000"),
    ("left bang tip", [(2, 8, 10), (3, 8, 9)], 1, "01100000"),
    ("right bang edge", [(2, 43, 45)], 1, "00000110"),
]


def translate(g: Grid, segs, d: int, ref: Grid) -> Grid:
    """Shift each row segment of g by d (1 or -1). The part only moves where it is exactly the
    shared hair layer `ref` and every pixel it moves into is bare skin there, so a sprite or an
    effect on top of it, or an eye next to it, keeps it still. The pixel it uncovers becomes the
    skin beyond it, unless hair continues there (beyond it or right above the part's top row):
    then the part stretches instead of tearing, so outlines stay joined."""
    rows = {y for (y, _, _) in segs}
    for (y, x0, x1) in segs:
        lead = x1 + 1 if d > 0 else x0 - 1
        if any(g[y][x] != ref[y][x] for x in range(x0, x1 + 1)):
            return g
        if 0 <= lead < W and (g[y][lead] != ref[y][lead] or cls(g[y][lead]) != "skin"):
            return g
    out = cp(g)
    for (y, x0, x1) in segs:
        for x in range(x0, x1 + 1):
            if 0 <= x + d < W:
                out[y][x + d] = g[y][x]
        trail = x0 if d > 0 else x1
        beyond = trail - d
        hair_beyond = 0 <= beyond < W and cls(g[y][beyond]) == "hair"
        hair_above = y - 1 >= 0 and (y - 1) not in rows and cls(g[y - 1][trail]) in ("hair", "lash")
        if hair_beyond or hair_above:
            out[y][trail] = g[y][trail]
        elif 0 <= beyond < W and cls(g[y][beyond]) == "skin":
            out[y][trail] = g[y][beyond]
        else:
            out[y][trail] = "skin"
    return out


def breeze(g: Grid, i: int, n: int, ref: Grid) -> Grid:
    """Move the hair parts whose pattern is on at step (8 * i) // n of an n-frame loop."""
    k = (8 * i) // n
    for (_, segs, d, pattern) in HAIR_PARTS:
        if pattern[k % 8] == "1":
            g = translate(g, segs, d, ref)
    return g


def paste(g: Grid, cells: dict) -> Grid:
    out = cp(g)
    for (x, y), n in cells.items():
        if 0 <= x < W and 0 <= y < H:
            out[y][x] = n
    return out


def take(g: Grid, src: Grid, box, pred=lambda n: True) -> Grid:
    """Copy src's pixels inside box (x0, y0, x1, y1) where pred(src name)."""
    out = cp(g)
    x0, y0, x1, y1 = box
    for y in range(max(0, y0), min(H, y1 + 1)):
        for x in range(max(0, x0), min(W, x1 + 1)):
            if pred(src[y][x]):
                out[y][x] = src[y][x]
    return out


def recolor(g: Grid, box, mapping: dict) -> Grid:
    out = cp(g)
    x0, y0, x1, y1 = box
    for y in range(max(0, y0), min(H, y1 + 1)):
        for x in range(max(0, x0), min(W, x1 + 1)):
            if out[y][x] in mapping:
                out[y][x] = mapping[out[y][x]]
    return out


# ------------------------------------------------------------------- sprite art ----
def iris_box(g: Grid, side: str):
    """Bounding box of the iris: its largest connected blob, so stray iris-coloured pixels at
    the eye's edge (the lash wing) don't pull it off centre."""
    pts = [(x, y) for (x, y) in eyeball(g, side) if cls(g[y][x]) == "iris"]
    blob = max(_components(pts), key=len)
    xs = sorted(p[0] for p in blob)
    ys = sorted(p[1] for p in blob)
    return xs[0], ys[0], xs[-1], ys[-1]


STAR_BIG = ["...t...",
            "...W...",
            "..tWt..",
            "tWWWWWt",
            "..tWt..",
            "...W...",
            "...t..."]
STAR_SMALL = ["..t..",
              "..W..",
              "tWWWt",
              "..W..",
              "..t.."]


def starry_eyes(g: Grid, big: bool = True) -> Grid:
    """Clean irises (the concept's star went mushy) and a crisp four-point star in each."""
    out = cp(g)
    for side, tint in (("L", "m4"), ("R", "g4")):
        ball = eyeball(g, side)
        x0, y0, x1, y1 = iris_box(g, side)
        for y in range(y0, y1 + 1):
            row = [x for x in range(x0, x1 + 1) if (x, y) in ball]
            irs = [out[y][x] for x in row if cls(out[y][x]) == "iris"]
            if not irs:
                continue
            fill = Counter(irs).most_common(1)[0][0]
            first = min(x for x in row if cls(out[y][x]) == "iris")
            last = max(x for x in row if cls(out[y][x]) == "iris")
            for x in range(first, last + 1):
                if cls(out[y][x]) in ("skin", "other") or out[y][x] == "white" and 2 < x - x0 < x1 - x0 - 2 \
                        and y > y0 + 1:
                    out[y][x] = fill
        cx, cy = (x0 + x1 + 1) // 2, (y0 + y1 + 1) // 2
        spr = STAR_BIG if big else STAR_SMALL
        r = len(spr) // 2
        for j, row in enumerate(spr):
            for i, ch in enumerate(row):
                if ch != ".":
                    out[cy - r + j][cx - r + i] = "white" if ch == "W" else tint
    return out


def dizzy_eyes(g: Grid, phase: int) -> Grid:
    """Swirl irises in the eye's own colours: a crisp spiral, rotated by phase (8 steps per turn)."""
    out = cp(g)
    for side, (dark, mid, light) in (("L", ("m0", "m2", "m4")), ("R", ("g0", "g2", "g4"))):
        ball = eyeball(g, side)
        x0, y0, x1, y1 = iris_box(g, side)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2 + 0.3
        R = min(x1 - x0, y1 - y0) / 2 + 0.6
        b = 2.6 / (2 * math.pi)        # Archimedean spiral, arms 2.6 px apart
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                if (x, y) not in ball:
                    continue
                dx, dy = x - cx, y - cy
                r = math.hypot(dx, dy)
                if r > R:
                    continue
                if r > R - 1.0:
                    out[y][x] = dark
                    continue
                th = math.atan2(dy, dx) - phase * math.pi / 4
                d = (r - b * (th % (2 * math.pi))) % 2.6
                out[y][x] = dark if d < 1.0 else (light if r < 1.2 else mid)
    return out


SPARK_BIG = {(0, 0), (-1, 0), (1, 0), (0, -1), (0, 1)}


def sparkle(g: Grid, x: int, y: int, color: str, big: bool) -> Grid:
    if not big:
        return paste(g, {(x, y): color})
    return paste(g, {(x + a, y + b): ("white" if a == b == 0 else color) for (a, b) in SPARK_BIG})


# Codex's anger mark: four red L pieces hugging a navy cross, navy outline (n = hairline, R = red)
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
ANGER_SMALL = [   # the throb: thinner pieces, the outline hugging each one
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
ANGER_C = (6, 4)


def anger(g: Grid, big: bool = True) -> Grid:
    out = cp(g)
    for y in range(0, 10):          # the concept's snapped blob goes back to hair
        for x in range(0, 13):
            if out[y][x] == "red":
                out[y][x] = "hair_m"
    spr = ANGER_BIG if big else ANGER_SMALL
    r = len(spr) // 2
    for j, row in enumerate(spr):
        for i, ch in enumerate(row):
            x, y = ANGER_C[0] - r + i, ANGER_C[1] - r + j
            if ch != "." and 0 <= x < W and 0 <= y < H:
                out[y][x] = "red" if ch == "R" else "hairline"
    return out


# --------------------------------------------------------------------- the frames ----
# where each expression keeps its effects (restored from clean hair/skin backdrop when hidden)
FX_BOX = {
    "surprised": [(4, 4, 10, 13), (59, 5, 64, 13)],
    "sleepy": [(3, 3, 8, 11)],
    "dizzy": [(4, 1, 8, 9)],
    "wink": [(56, 3, 62, 6)],
}
CLOSED_EYES = {"happy", "pat"}


class Frames:
    """The 12 loops and their transitions, built from the key frames."""

    def __init__(self, keys: dict[str, Grid]):
        self.raw = keys
        K = {n: star_pin(g) for n, g in keys.items()}
        K["annoyed"] = anger(K["annoyed"], True)
        K["starry"] = starry_eyes(K["starry"], True)
        self.dizzy = {p: dizzy_eyes(K["dizzy"], p) for p in range(8)}
        K["dizzy"] = self.dizzy[0]
        self.K = K
        self.idle = K["idle"]
        # Clean hair/skin backdrop (from pat, with side lash-wing pixels turned back to hair)
        # so hiding side effects (wink sparkle, surprised lines) never pastes idle's eyelashes.
        bg = cp(K["pat"])
        for y in range(4, 10):
            for x in range(4, 10):
                if bg[y][x] in ("m0", "lash"):
                    bg[y][x] = "hair_m" if x <= 7 else ("hairline" if x <= 9 and y >= 7 else "hair_m")
            for x in range(59, 64):
                if bg[y][x] in ("g0", "lash"):
                    bg[y][x] = "skin" if x <= 60 else ("hairline" if x == 61 and y >= 7 else "hair_m")
        self.fx_bg = bg

    # -- helpers --
    def hide_fx(self, g: Grid, name: str) -> Grid:
        if name == "wink":
            return take(g, self.K["pat"], FX_BOX["wink"][0])
        if name == "surprised":
            out = cp(g)
            for (x0, y0, x1, y1) in FX_BOX["surprised"]:
                # Erase gold surprise marks and any dark mark-outline pixels touching them
                marks = {(x, y) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)
                         if out[y][x] == "gold"}
                erase = set(marks)
                for (mx, my) in marks:
                    for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                        nx, ny = mx + dx, my + dy
                        if x0 <= nx <= x1 and y0 <= ny <= y1 and out[ny][nx] in ("lash", "m0", "g0"):
                            # Keep surprised's own eye lash (inner edge x>=10 on L, x<=59 on R)
                            if (x0 < 20 and nx <= 9) or (x0 > 40 and nx >= 60):
                                erase.add((nx, ny))
                for (x, y) in erase:
                    out[y][x] = self.fx_bg[y][x]
                if x0 < 20 and out[4][5] == "m0":
                    out[4][5] = self.fx_bg[4][5]
            return out
        for box in FX_BOX[name]:
            g = take(g, self.idle, box)
        return g

    def finish(self, g: Grid, phase: int = 0, flash: bool = False, dy: int = 0, t=None) -> Grid:
        if t is not None:
            g = breeze(g, t[0], t[1], self.idle)
        return bob(star_pin(g, phase, flash), dy)

    # -- loops --
    def idle_loop(self, n=48):
        fr = []
        for i in range(n):
            g = self.K["idle"]
            if 12 <= i < 18:
                g = glance(g, 1)
            elif 28 <= i < 34:
                g = glance(g, -1)
            if i in (41, 44):
                g = lid(g, 0.45)
            elif i in (42, 43):
                g = lid(g, 1.0)
            fr.append(self.finish(g, (i // 12) % 4, flash=i in (20, 21), t=(i, n)))
        return fr

    def happy_loop(self, n=24):
        fr = []
        for i in range(n):
            big = (i % 8) < 4
            g = sparkle(self.K["happy"], 12, 4, "cyan", big)
            g = sparkle(g, 59, 5, "gold", not big)
            dy = -1 if (i % 12) in (2, 3, 4, 5) else 0
            fr.append(self.finish(g, (i // 6) % 4, dy=dy, t=(i, n)))
        return fr

    def thinking_loop(self, n=32):
        fr = []
        for i in range(n):
            g = self.K["thinking"]
            if 16 <= i < 29:
                g = glance(g, 1)
            if i in (29, 31):
                g = lid(g, 0.35)
            elif i == 30:
                g = lid(g, 0.6)
            fr.append(self.finish(g, (i // 8) % 4, t=(i, n)))
        return fr

    def working_loop(self, n=28):
        fr = []
        for i in range(n):
            p = i % 14
            dx = -1 if p < 4 else (0 if p < 8 else (1 if p < 12 else 0))
            g = glance(self.K["working"], dx)
            if i % 3 == 2:   # screen glint flickers
                g = recolor(g, (0, 0, 35, 15), {"cyan": "m2"})
                g = recolor(g, (36, 0, 57, 15), {"cyan": "g2"})
            if i == 26:
                g = lid(g, 1.0)
            fr.append(self.finish(g, (i // 7) % 4, t=(i, n)))
        return fr

    def searching_loop(self, n=32):
        fr = []
        for i in range(n):
            g = self.K["searching"]
            if i < 13:
                dx, sq = 0, 7 <= i <= 11
            elif i < 17:
                dx, sq = -2, False
            elif i < 29:
                dx, sq = -3, 22 <= i <= 26
            else:
                dx, sq = -2, False
            g = glance(g, dx)
            if sq:
                g = lid(g, 0.25)
            if i in (8, 9, 10):
                g = sparkle(g, 57, 12, "gold", i == 9)
            if i in (23, 24, 25):
                g = sparkle(g, 12, 12, "cyan", i == 24)
            fr.append(self.finish(g, (i // 8) % 4, t=(i, n)))
        return fr

    def _wink_open(self, frac):
        """Wink frame whose right eye is idle's, lowered by frac (the wink closing)."""
        return take(self.K["wink"], lid(self.idle, frac, sides=("R",)), (38, 2, 57, 12))

    def wink_loop(self, n=28):
        fr = []
        for i in range(n):
            g = self._wink_open(0.45) if i == 0 else self.K["wink"]
            if (i % 14) not in (4, 5, 6, 7, 8):
                g = self.hide_fx(g, "wink")
            dy = -1 if i in (4, 5, 6, 7) else 0
            fr.append(self.finish(g, (i // 7) % 4, dy=dy, t=(i, n)))
        return fr

    def surprised_loop(self, n=24):
        fr = []
        for i in range(n):
            jx = 1 if (i % 8) == 0 else (-1 if (i % 8) == 4 else 0)
            g = glance(self.K["surprised"], jx)
            if (i % 6) >= 4:
                g = self.hide_fx(g, "surprised")
            dy = -1 if i in (0, 1, 2, 12, 13) else 0
            fr.append(self.finish(g, (i // 4) % 4, dy=dy, t=(i, n)))
        return fr

    def starry_loop(self, n=24):
        base = star_pin(self.raw["starry"])
        big_k, small_k = starry_eyes(base, True), starry_eyes(base, False)
        fr = []
        for i in range(n):
            big = (i % 8) < 4
            g = big_k if (i % 6) < 4 else small_k
            g = sparkle(g, 12, 4, "cyan", big)
            g = sparkle(g, 59, 5, "lilac", not big)
            dy = -1 if (i % 12) in (3, 4, 5) else 0
            fr.append(self.finish(g, (i // 4) % 4, flash=(i % 12) in (3, 4), dy=dy, t=(i, n)))
        return fr

    def pat_loop(self, n=24):
        fr = []
        for i in range(n):
            g = self.K["pat"]
            if (i % 6) >= 3:
                g = recolor(g, (0, 11, 71, 15), {"red": "blush"})
            dy = 1 if (i % 12) in (2, 3, 4, 5) else 0   # leans into the pat
            fr.append(self.finish(g, (i // 12) % 4, dy=dy, t=(i, n)))
        return fr

    def sleepy_loop(self, n=40):
        fr = []
        for i in range(n):
            g = self.K["sleepy"]
            dy = 0
            if 10 <= i < 16:
                g, dy = lid(g, 0.5), 1
            elif 16 <= i < 32:
                g, dy = lid(g, 1.0), (1 if (i % 16) < 8 else 0)
            elif 32 <= i < 36:
                g = lid(g, 0.5)
            zs = (i // 5) % 4      # z marks: lower, both, none, none
            if zs == 0:
                g = take(g, self.idle, (3, 3, 8, 7))
            elif zs >= 2:
                g = self.hide_fx(g, "sleepy")
            fr.append(self.finish(g, (i // 20) % 4, dy=dy, t=(i, n)))
        return fr

    def annoyed_loop(self, n=28):
        small = anger(star_pin(self.raw["annoyed"]), False)
        fr = []
        for i in range(n):
            g = self.K["annoyed"] if (i % 6) < 4 else small     # the mark throbs
            g = glance(g, 0 if i < 16 else -1)
            dy = -1 if (i % 6) == 0 else 0
            fr.append(self.finish(g, (i // 7) % 4, dy=dy, t=(i, n)))
        return fr

    def dizzy_loop(self, n=24):
        fr = []
        src = self.K["dizzy"]
        for i in range(n):
            g = self.dizzy[i % 8]
            wx = 1 if 4 <= i < 10 else (-1 if 16 <= i < 22 else 0)
            g = glance(g, wx)
            drop = (i // 4) % 3
            if drop:     # the sweat drop slides down
                sweat = {(x, y + drop): src[y][x] for y in range(1, 9) for x in range(4, 9)
                         if src[y][x] == "cyan"}
                g = paste(self.hide_fx(g, "dizzy"), sweat)
            fr.append(self.finish(g, (i // 6) % 4, t=(i, n)))
        return fr

    def loop(self, name: str) -> list[Grid]:
        return getattr(self, f"{name}_loop")()

    # -- transitions --
    def half(self, name: str) -> Grid:
        if name in CLOSED_EYES:
            return self.finish(self.K[name])
        if name == "wink":
            return self.finish(lid(self.K["wink"], 0.45, sides=("L",)))
        if name == "sleepy":
            return self.finish(lid(self.K["sleepy"], 0.5))
        return self.finish(lid(self.K[name], 0.45))

    def closed(self, name: str) -> Grid:
        if name in CLOSED_EYES:   # idle's closed lids with this expression's blush, mouth and marks
            src = self.K[name]
            g = take(lid(self.idle, 1.0), src, (0, 11, 71, 15),
                     pred=lambda n: n in ("blush", "red", "mouth", "m3"))
            if name == "happy":
                g = take(g, src, (31, 12, 39, 15))
            return self.finish(g)
        if name == "wink":
            return self.finish(lid(self.K["wink"], 1.0, sides=("L",)))
        return self.finish(lid(self.K[name], 1.0))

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


# ------------------------------------------------------------------------ previews ----
def soft_led(im: Image.Image, s: int = 8) -> Image.Image:
    """LED-ish preview: each pixel a square with a slightly darker 1 px seam."""
    from PIL import ImageDraw
    out = Image.new("RGB", (im.width * s, im.height * s))
    d = ImageDraw.Draw(out)
    for y in range(im.height):
        for x in range(im.width):
            c = im.getpixel((x, y))
            d.rectangle([x * s, y * s, x * s + s - 1, y * s + s - 1], fill=tuple(int(v * 0.72) for v in c))
            d.rectangle([x * s, y * s, x * s + s - 2, y * s + s - 2], fill=c)
    return out


def save_gif(frames: list[Grid], path: Path, s: int = 8, ms: int = 100) -> None:
    ims = [soft_led(to_image(g), s).convert("P", palette=Image.ADAPTIVE, colors=160) for g in frames]
    ims[0].save(path, save_all=True, append_images=ims[1:], duration=ms, loop=0, disposal=2)


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Preview the Hagemi Eyes loops as GIFs")
    ap.add_argument("out_dir", type=Path)
    args = ap.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    fr = Frames(load_keys())
    secs = dict(fr.sections())
    for n in NAMES:
        save_gif(secs[n], args.out_dir / f"loop_{n}.gif")
    reel = []
    for n in NAMES:
        reel += secs[f"{n}_in"] + secs[n] + secs[f"{n}_out"]
    save_gif(reel, args.out_dir / "showreel.gif")
    print(f"wrote {len(NAMES) + 1} GIFs to {args.out_dir}")
