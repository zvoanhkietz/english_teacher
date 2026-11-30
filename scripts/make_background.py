"""Render a perspective background image from a 360° equirectangular panorama.

Poly Haven panoramas are CC0. TalkingHead's narrow camera (10° FOV) would show a tiny, pixelated
slice of a 3D sky-box, so the room is pre-rendered as a normal photo and placed behind the
transparent avatar canvas.

Usage (from server/):
  uv run python ../scripts/make_background.py PANO.jpg OUT.jpg --yaw 40 --pitch 12 --fov 72
  (positive pitch tilts the view DOWN so the floor is visible: a standing avatar needs a floor)
  uv run python ../scripts/make_background.py PANO.jpg SHEET.jpg --sheet   # 4 directions
"""

from __future__ import annotations

import argparse
import sys

import numpy as np
from PIL import Image


def perspective(
    pano: np.ndarray, yaw_deg: float, pitch_deg: float, hfov_deg: float, width: int, height: int
) -> np.ndarray:
    """Sample a pinhole view from an equirect image (yaw turns right, positive pitch looks down)."""
    ph, pw = pano.shape[:2]
    f = (width / 2) / np.tan(np.radians(hfov_deg) / 2)
    xs, ys = np.meshgrid(np.arange(width) - width / 2 + 0.5, np.arange(height) - height / 2 + 0.5)
    dirs = np.stack([xs, -ys, np.full_like(xs, f)], axis=-1)
    dirs /= np.linalg.norm(dirs, axis=-1, keepdims=True)
    pitch, yaw = np.radians(pitch_deg), np.radians(yaw_deg)
    rot_x = np.array([[1, 0, 0], [0, np.cos(pitch), -np.sin(pitch)], [0, np.sin(pitch), np.cos(pitch)]])
    rot_y = np.array([[np.cos(yaw), 0, np.sin(yaw)], [0, 1, 0], [-np.sin(yaw), 0, np.cos(yaw)]])
    d = dirs @ (rot_y @ rot_x).T
    lon = np.arctan2(d[..., 0], d[..., 2])
    lat = np.arcsin(np.clip(d[..., 1], -1, 1))
    u = (lon / (2 * np.pi) + 0.5) * pw
    v = (0.5 - lat / np.pi) * ph
    # bilinear sampling
    u0 = np.floor(u).astype(int)
    v0 = np.clip(np.floor(v).astype(int), 0, ph - 2)
    du, dv = (u - u0)[..., None], (v - v0)[..., None]
    u0 %= pw
    u1 = (u0 + 1) % pw
    a, b = pano[v0, u0], pano[v0, u1]
    c, e = pano[v0 + 1, u0], pano[v0 + 1, u1]
    out = (a * (1 - du) + b * du) * (1 - dv) + (c * (1 - du) + e * du) * dv
    return out.astype(np.uint8)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("pano")
    ap.add_argument("out")
    ap.add_argument("--yaw", type=float, default=0)
    ap.add_argument("--pitch", type=float, default=12)
    ap.add_argument("--fov", type=float, default=70)
    ap.add_argument("--size", default="2560x1600")
    ap.add_argument("--sheet", action="store_true")
    args = ap.parse_args()
    pano = np.asarray(Image.open(args.pano).convert("RGB")).astype(np.float32)
    if args.sheet:
        tiles = [perspective(pano, yaw, args.pitch, args.fov, 640, 400) for yaw in (0, 90, 180, 270)]
        sheet = np.concatenate([np.concatenate(tiles[:2], 1), np.concatenate(tiles[2:], 1)], 0)
        Image.fromarray(sheet).save(args.out, quality=80)
        return 0
    w, h = (int(x) for x in args.size.split("x"))
    img = perspective(pano, args.yaw, args.pitch, args.fov, w, h)
    Image.fromarray(img).save(args.out, quality=85, optimize=True, progressive=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
