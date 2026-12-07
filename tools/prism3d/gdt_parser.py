"""Clean-room Prism3D .gdt (2001 level mesh geometry) & texture table parser.

Provides the interface expected by export_ue5.py:
  - read_textures(path) -> list[str]
  - load(path) -> (surfs: list[dict], skipped: int, ok: int)
"""
from __future__ import annotations

import struct
from pathlib import Path


def read_textures(path: str | Path) -> list[str]:
    """Read a Prism3D map `textures` shader list file."""
    p = Path(path)
    if not p.is_file():
        return []
    out = []
    for raw in p.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw.strip().strip('"')
        if not line or line.startswith("#") or line.startswith("//"):
            continue
        # Handle either plain shader path or indexed entries like `0 shaders/sand.shd`
        parts = line.split()
        if len(parts) >= 2 and parts[0].isdigit():
            out.append(parts[1].strip('"'))
        else:
            out.append(parts[0].strip('"'))
    return out


def load(path: str | Path) -> tuple[list[dict], int, int]:
    """Parse a Prism3D map `mesh.gdt` geometry file into surface dictionaries."""
    data = Path(path).read_bytes()
    if len(data) < 16:
        raise ValueError(f"GDT file too small ({len(data)} bytes): {path}")

    version, num_surfs = struct.unpack_from("<2I", data, 0)
    off = 8
    surfs: list[dict] = []
    skipped = 0
    ok = 0

    for _ in range(num_surfs):
        if off + 28 > len(data):
            break
        stype, tex_idx, nverts, nidx = struct.unpack_from("<4I", data, off)
        off += 16
        plane = struct.unpack_from("<4f", data, off)
        off += 16

        # Patch / bezier surfaces (stype == 2) without triangulated indices are counted as skipped
        if nverts == 0 or nidx < 3:
            skipped += 1
            continue

        # Each vertex: pos(3f), uv(2f), lmuv(2f), nrm(3f), rgba(4B) = 44 bytes
        vstride = 44
        vbytes = nverts * vstride
        ibytes = nidx * 2
        if off + vbytes + ibytes > len(data):
            skipped += 1
            break

        pos = []
        uv = []
        lmuv = []
        nrm = []
        rgba = []
        for vi in range(nverts):
            vo = off + vi * vstride
            px, py, pz, u, v, lu, lv, nx, ny, nz = struct.unpack_from("<10f", data, vo)
            r, g, b, a = struct.unpack_from("<4B", data, vo + 40)
            pos.append((px, py, pz))
            uv.append((u, v))
            lmuv.append((lu, lv))
            nrm.append((nx, ny, nz))
            rgba.append((r, g, b, a))
        off += vbytes

        idx = list(struct.unpack_from(f"<{nidx}H", data, off))
        off += ibytes

        surfs.append(
            {
                "type": int(stype),
                "tex": int(tex_idx),
                "plane": plane,
                "pos": pos,
                "uv": uv,
                "lmuv": lmuv,
                "nrm": nrm,
                "rgba": rgba,
                "idx": idx,
            }
        )
        ok += 1

    return surfs, skipped, ok
