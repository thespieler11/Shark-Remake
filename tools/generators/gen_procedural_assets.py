#!/usr/bin/env python3
"""Clean-room procedural asset generator for Shark! Remastered (100% original math).

Generates all original remaster procedural textures locally into build/procedural/:
  - 2048x2048 shark dermal-denticle head normal maps (9 species)
  - Serrated shark teeth normal map (T_SharkTeeth_Serrated_N.png)
  - Circular underwater bubble flipbooks (T_enh_bubbles_ov.png, T_FlareBubble_Wobble4x4.png,
    T_GrabBubble_BigGulp_Variants2x2.png, T_GrabBubble_Churn_Flipbook8x8.png)
  - Dive flashlight circular Maglite cookie (T_DiveCookie.png)
  - Invokes R32 frosted ocean-glass UI kit generator when present in tools/generators/

ZERO copyrighted 2001 textures are included in this script or repository.
"""
from __future__ import annotations

import argparse
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import paths as P  # noqa: E402

SPECIES_HEADS = [
    ("BlueShark", 101),
    ("BullShark", 202),
    ("HammerShark", 303),
    ("LemonShark", 404),
    ("MakoShark", 505),
    ("MegaShark", 606),
    ("TigerShark", 707),
    ("WhiteShark", 808),
    ("WhitetipShark", 909),
]


def _height_to_normal(h: np.ndarray, strength: float = 2.2) -> np.ndarray:
    gx = (np.roll(h, -1, axis=1) - np.roll(h, 1, axis=1)) * 0.5 * strength
    gy = (np.roll(h, -1, axis=0) - np.roll(h, 1, axis=0)) * 0.5 * strength
    nx = -gx
    ny = -gy
    nz = np.ones_like(h)
    inv = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    rgb = np.stack([(nx * inv * 0.5 + 0.5), (ny * inv * 0.5 + 0.5), (nz * inv * 0.5 + 0.5)], axis=-1)
    return np.clip(rgb * 255.0, 0, 255).astype(np.uint8)


def generate_denticle_normal(out_path: Path, seed: int, size: int = 2048) -> None:
    """Synthesize a tileable dermal-denticle micro-scale normal map for shark skin."""
    rng = np.random.default_rng(seed)
    y = np.linspace(0, 2 * math.pi, size, endpoint=False, dtype=np.float32)
    x = np.linspace(0, 2 * math.pi, size, endpoint=False, dtype=np.float32)
    xx, yy = np.meshgrid(x, y)
    # Diamond-packed shark denticle ridges + subtle organic pore variation
    freq = 96.0
    h = (
        0.55 * np.sin(xx * freq + yy * freq * 0.5) * np.cos(yy * freq - xx * freq * 0.5)
        + 0.25 * np.sin(xx * freq * 2.0) * np.sin(yy * freq * 2.0)
        + 0.20 * rng.standard_normal((size, size)).astype(np.float32)
    )
    img = Image.fromarray(_height_to_normal(h, strength=1.6), mode="RGB")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, "PNG")


def generate_teeth_normal(out_path: Path, size: int = 512) -> None:
    """Synthesize fine vertical enamel striations + serrated edge normal map."""
    y = np.linspace(0, 2 * math.pi, size, endpoint=False, dtype=np.float32)
    x = np.linspace(0, 2 * math.pi, size, endpoint=False, dtype=np.float32)
    xx, yy = np.meshgrid(x, y)
    h = 0.6 * np.sin(xx * 28.0) + 0.35 * np.sin(yy * 64.0) * np.sin(xx * 14.0)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(_height_to_normal(h, strength=2.0), mode="RGB").save(out_path, "PNG")


def generate_dive_cookie(out_path: Path, size: int = 512) -> None:
    """Synthesize a soft Maglite-style underwater flashlight beam cookie."""
    c = np.linspace(-1.0, 1.0, size, dtype=np.float32)
    xx, yy = np.meshgrid(c, c)
    r = np.sqrt(xx * xx + yy * yy)
    core = np.exp(-(r * r) / (2.0 * 0.28 * 0.28))
    ring = 0.22 * np.exp(-((r - 0.58) ** 2) / (2.0 * 0.10 * 0.10))
    edge = np.clip(1.0 - np.clip((r - 0.72) / 0.26, 0.0, 1.0), 0.0, 1.0)
    lum = np.clip((core * 0.92 + ring) * edge, 0.0, 1.0)
    arr = (lum * 255.0).astype(np.uint8)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(np.stack([arr, arr, arr], axis=-1), mode="RGB").save(out_path, "PNG")


def _bubble_tile(tile_size: int, wobble: float = 0.0, phase: float = 0.0) -> np.ndarray:
    c = np.linspace(-1.0, 1.0, tile_size, dtype=np.float32)
    xx, yy = np.meshgrid(c, c)
    ang = np.arctan2(yy, xx)
    rad = np.sqrt(xx * xx + yy * yy)
    r_eff = rad / (1.0 + wobble * np.sin(2.0 * ang + phase))
    inside = np.clip(1.0 - np.clip((r_eff - 0.78) / 0.12, 0.0, 1.0), 0.0, 1.0)
    rim = np.exp(-((r_eff - 0.74) ** 2) / (2.0 * 0.08 * 0.08))
    spec = np.exp(-(((xx + 0.28) ** 2 + (yy + 0.28) ** 2) / (2.0 * 0.14 * 0.14)))
    rgb = np.zeros((tile_size, tile_size, 3), dtype=np.float32)
    rgb[..., 0] = np.clip(0.55 * rim + 0.95 * spec, 0.0, 1.0)
    rgb[..., 1] = np.clip(0.82 * rim + 0.98 * spec, 0.0, 1.0)
    rgb[..., 2] = np.clip(0.95 * rim + 1.00 * spec, 0.0, 1.0)
    alpha = np.clip((0.18 + 0.72 * rim + 0.85 * spec) * inside, 0.0, 1.0)
    return np.clip(np.concatenate([rgb, alpha[..., None]], axis=-1) * 255.0, 0, 255).astype(np.uint8)


def generate_bubble_pack(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    # Single circular bubble
    Image.fromarray(_bubble_tile(256, wobble=0.0), mode="RGBA").save(out_dir / "T_enh_bubbles_ov.png", "PNG")
    # 2x2 BigGulp variants
    g2 = np.zeros((512, 512, 4), dtype=np.uint8)
    for idx in range(4):
        r, c = divmod(idx, 2)
        g2[r * 256 : (r + 1) * 256, c * 256 : (c + 1) * 256] = _bubble_tile(256, wobble=0.06, phase=idx * 1.1)
    Image.fromarray(g2, mode="RGBA").save(out_dir / "T_GrabBubble_BigGulp_Variants2x2.png", "PNG")
    # 4x4 Wobble flipbook
    g4 = np.zeros((512, 512, 4), dtype=np.uint8)
    for idx in range(16):
        r, c = divmod(idx, 4)
        g4[r * 128 : (r + 1) * 128, c * 128 : (c + 1) * 128] = _bubble_tile(128, wobble=0.08, phase=idx * (2 * math.pi / 16))
    Image.fromarray(g4, mode="RGBA").save(out_dir / "T_FlareBubble_Wobble4x4.png", "PNG")
    # 8x8 Churn flipbook
    g8 = np.zeros((1024, 1024, 4), dtype=np.uint8)
    for idx in range(64):
        r, c = divmod(idx, 8)
        g8[r * 128 : (r + 1) * 128, c * 128 : (c + 1) * 128] = _bubble_tile(128, wobble=0.10, phase=idx * (2 * math.pi / 64))
    Image.fromarray(g8, mode="RGBA").save(out_dir / "T_GrabBubble_Churn_Flipbook8x8.png", "PNG")


def main() -> int:
    ap = argparse.ArgumentParser(description="Generate all clean-room procedural remaster textures")
    ap.add_argument("--out", type=Path, default=P.procedural_dir(), help="Output directory (gitignored build/procedural)")
    ap.add_argument("--head-size", type=int, default=2048, help="Shark head denticle normal map resolution")
    ns = ap.parse_args()

    head_dir = ns.out / "shark_head_n"
    for sp, seed in SPECIES_HEADS:
        out_p = head_dir / f"T_{sp}_HeadR_N.png"
        if not out_p.is_file():
            generate_denticle_normal(out_p, seed=seed, size=ns.head_size)

    generate_teeth_normal(ns.out / "T_SharkTeeth_Serrated_N.png")
    generate_dive_cookie(ns.out / "T_DiveCookie.png")
    generate_bubble_pack(ns.out / "round_bubbles")

    # Optional hook: run R32 frosted ocean-glass UI generator when present
    ui_gen = Path(__file__).resolve().parent / "gen_r32_ui_kit.py"
    if ui_gen.is_file():
        print(f"[procedural] Running clean-room R32 UI generator: {ui_gen.name}")
        rc = subprocess.run([sys.executable, str(ui_gen), "--out", str(ns.out / "ui_r32")], check=False).returncode
        if rc != 0:
            return rc

    print(f"[procedural] Generated clean-room procedural assets -> {ns.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
