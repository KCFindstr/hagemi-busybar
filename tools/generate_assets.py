#!/usr/bin/env python3
"""
Generate the pixel-art animation (.anim), key-frame sheet, and menu icons for Hagemi Eyes.

Produces:
  - src/animations/hagemi_eyes.anim  (72x16 RGB888 BUSY Bar bicycle1 animation with 12 loops + 24 transitions)
  - src/appmeta/icon_front_8x8.png   (8x8 RGBA front menu icon)
  - src/appmeta/icon_back_11x11.png  (11x11 RGBA monochrome back menu icon)
  - tools/art/hagemi_keys.png        (72x192 reference sheet of the 12 canonical key frames)
  - docs/images/expressions.gif & docs/images/showcase.gif (when `--docs` is passed)
"""

from __future__ import annotations

import argparse
import struct
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Tuple

from PIL import Image

import hagemi_frames as HF

W = 72
H = 16
FPS = 10

RGBA = Tuple[int, int, int, int]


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
# App Icons (8x8 Front Color + 11x11 Back Monochrome: White Odd-Eyed Neko)
# ---------------------------------------------------------------------------
def generate_icons(appmeta_dir: Path) -> None:
    front_grid = [
        ".W....W.",
        "WRW..WPW",
        "WWWWWWWW",
        "WBBWWEEW",
        "WBBWWEEW",
        "WSPWWPSW",
        ".SSSSSS.",
        "........",
    ]
    cmap: dict[str, RGBA] = {
        ".": (0, 0, 0, 0),
        "W": (0xF4, 0xF1, 0xFC, 255),  # snow-white neko fur
        "S": (0xD6, 0xD2, 0xEC, 255),  # soft pearl-silver chin shading
        "P": (0xFF, 0x8E, 0xB2, 255),  # sakura inner ear & cheek blush
        "R": (0xEC, 0x3B, 0x6A, 255),  # crimson ribbon bow dot (left ear)
        "B": (0x34, 0xA4, 0xFF, 255),  # sapphire blue left eye
        "E": (0x34, 0xDE, 0x7A, 255),  # emerald green right eye
    }
    front = Image.new("RGBA", (8, 8))
    front.putdata([cmap[ch] for row in front_grid for ch in row])
    front.save(appmeta_dir / "icon_front_8x8.png", "PNG")

    back_grid = [
        "...........",
        ".W.......W.",
        ".WW.....WW.",
        ".WWW...WWW.",
        ".WWWWWWWWW.",
        "WWW.WWW.WWW",
        ".WW.WWW.WW.",
        "WWWWWWWWWWW",
        ".WWWWWWWWW.",
        "..WWWWWWW..",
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
    parser = argparse.ArgumentParser(description="Generate pixel-art .anim, key sheet, and icons for Hagemi Eyes")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    parser.add_argument("--preview", type=Path, default=None)
    parser.add_argument("--docs", action="store_true", help="also regenerate docs/images/expressions.gif and showcase.gif")
    args = parser.parse_args()

    built = HF.Frames()
    named = [(name, [HF.to_image(g) for g in grids]) for name, grids in built.sections()]

    all_frames: list[Image.Image] = []
    sections_meta: list[Tuple[str, int, int]] = []
    samples: list[Tuple[str, list[Image.Image]]] = []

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
    HF.save_keys_sheet(built, args.root / "tools" / "art" / "hagemi_keys.png")

    print(f"Generated {anim_path} ({len(all_frames)} frames, {len(sections_meta)} sections, {size_bytes} bytes)")
    for name, start, end in sections_meta:
        print(f"  - {name:14s}: frames {start:3d}..{end:3d} ({end - start + 1} frames)")

    if args.docs:
        HF.save_docs_gifs(built, args.root / "docs" / "images")
        print(f"Regenerated docs GIFs in {args.root / 'docs' / 'images'}")

    if args.preview:
        build_contact_sheet(samples, args.preview)
        print(f"Saved preview contact sheet to {args.preview}")


if __name__ == "__main__":
    main()
