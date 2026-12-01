"""Slice a sheet of five dragon icons drawn on white (names written under them) into five
transparent WebP icons, without the names.

    cd server && uv run --no-env-file python -I ../scripts/spikes/dragon_sheet.py <sheet.png> <out>

The white that touches the edge of each icon becomes transparent, fading with how white it is,
so a scene that fades into the paper (mountains, clouds) keeps a soft edge."""

import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

CODES = ("A1", "A2", "B1", "B2", "C1")
SIZE = 256


def runs(on: np.ndarray, min_len: int) -> list[tuple[int, int]]:
    out, start = [], None
    for i, x in enumerate(np.append(on, False)):
        if x and start is None:
            start = i
        elif not x and start is not None:
            if i - start >= min_len:
                out.append((start, i))
            start = None
    return out


def layout(a: np.ndarray) -> tuple[tuple[int, int], list[tuple[int, int]]]:
    """The band of pictures (the first tall run of ink rows; the names come after it) and the
    columns of the five pictures in it."""
    ink = (255 - a.min(axis=2)) > 40
    band = runs(ink.sum(axis=1) > 3, 150)[0]
    soft = (255 - a[band[0] : band[1]].min(axis=2)) > 12
    cols = runs(soft.sum(axis=0) > 2, 30)
    if len(cols) != len(CODES):
        raise SystemExit(f"expected {len(CODES)} pictures, found {len(cols)}: {cols}")
    return band, cols


def cut(a: np.ndarray) -> Image.Image:
    low = a.min(axis=2)
    chroma = a.max(axis=2) - low
    paper = (low > 236) & (chroma < 20)
    labels, _ = ndimage.label(paper)
    edge = np.unique(np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]]))
    bg = np.isin(labels, edge[edge > 0])
    bg = ndimage.binary_dilation(bg, iterations=2) & (low > 200)
    # how far from white: the paper (and its faint grain) is clear, the drawing's soft edge fades
    alpha = np.where(bg, np.clip((242.0 - low) / 40.0, 0, 1), 1.0)
    colour = np.where(
        bg[..., None],
        (a - (1 - alpha[..., None]) * 255) / np.maximum(alpha, 1e-3)[..., None],
        a,
    ).clip(0, 255)
    # keep the picture itself: drop bits of a neighbour's wing caught in the margin
    solid = alpha > 0.3
    parts, n = ndimage.label(solid)
    if n > 1:
        sizes = ndimage.sum(solid, parts, range(1, n + 1))
        keep = 1 + np.flatnonzero(sizes >= sizes.max() * 0.03)
        alpha = np.where(np.isin(parts, keep) | (alpha <= 0.3), alpha, 0.0)
        near = ndimage.binary_dilation(np.isin(parts, keep), iterations=6)
        alpha = np.where(near, alpha, 0.0)
    rgba = np.dstack([colour, alpha * 255]).astype(np.uint8)
    return Image.fromarray(rgba, "RGBA")


def square(im: Image.Image) -> Image.Image:
    im = im.crop(im.getchannel("A").point(lambda v: 255 if v > 16 else 0).getbbox())
    side = max(im.size)
    sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    sq.paste(im, ((side - im.width) // 2, (side - im.height) // 2))
    return sq.convert("RGBa").resize((SIZE, SIZE), Image.LANCZOS).convert("RGBA")


sheet, out = Path(sys.argv[1]), Path(sys.argv[2])
a = np.asarray(Image.open(sheet).convert("RGB")).astype(np.float32)
(top, bottom), cols = layout(a.astype(int))
pad = 24
for i, (code, (x0, x1)) in enumerate(zip(CODES, cols, strict=True)):
    # never into the next picture's columns (two pictures may almost touch)
    left = max(0, x0 - pad) if i == 0 else max(x0 - pad, cols[i - 1][1] + 1)
    right = x1 + pad if i == len(cols) - 1 else min(x1 + pad, cols[i + 1][0] - 1)
    piece = a[max(0, top - pad) : bottom + pad, left:right]
    icon = square(cut(piece))
    icon.save(out / f"{code}.webp", "WEBP", quality=90, method=6)
    icon.save(out / f"{code}.png")
    print(code, (out / f"{code}.webp").stat().st_size, "bytes")
