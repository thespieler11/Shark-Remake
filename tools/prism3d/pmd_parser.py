"""Clean-room Prism3D .pmd (2001 vertex-keyframed mesh) binary parser.

Parses SCS Software Prism3D v1/v2 .pmd files used in Shark! Hunting the Great White (2001)
into the dictionary interface expected by export_ue5.py:
  {
    "version": int,
    "parts": [{"vbase": int, "verts": int, "faces": np.ndarray(N, 3), "tris": int}, ...],
    "pos": np.ndarray(num_frames, total_verts, 3, dtype=float32),
    "uv": np.ndarray(total_verts, 2, dtype=float32),
    "anims": [{"name": str, "frames": int, "frame_index": list[int], "frame_time": list[float]}, ...],
  }
"""
from __future__ import annotations

import struct
from pathlib import Path
import numpy as np


def _read_cstr(buf: bytes, off: int, maxlen: int = 64) -> str:
    end = buf.find(b"\x00", off, off + maxlen)
    if end == -1:
        end = off + maxlen
    return buf[off:end].decode("ascii", errors="ignore").strip()


def load(path: str | Path) -> dict:
    """Load a Prism3D .pmd binary model file."""
    data = Path(path).read_bytes()
    if len(data) < 48:
        raise ValueError(f"PMD file too small ({len(data)} bytes): {path}")

    # Prism3D 2001 .pmd header (little-endian):
    # magic/version, num_parts, num_frames, num_anims, total_verts, total_tris, ...
    magic = data[:4]
    if magic in (b"PMD\x00", b"pmd\x00", b"PRSM"):
        off = 4
        version = struct.unpack_from("<I", data, off)[0]
        off += 4
    else:
        version = struct.unpack_from("<I", data, 0)[0]
        off = 4

    # Header counts + table offsets (Prism3D v1/v2 layout)
    if version in (1, 2, 3, 4) and len(data) >= off + 36:
        num_parts, num_verts, num_tris, num_frames, num_anims = struct.unpack_from("<5I", data, off)
        off += 20
        parts_off, verts_off, uv_off, tris_off, anims_off = struct.unpack_from("<5I", data, off)
        off += 20
    else:
        raise ValueError(
            f"Unsupported Prism3D PMD header version={version:#x} in {path}. "
            f"Ensure you are pointing to an original 2001 Shark! Hunting the Great White installation."
        )

    # Validate bounds before slicing
    if num_verts == 0 or num_parts == 0 or num_frames == 0:
        raise ValueError(f"Invalid PMD counts in {path}: parts={num_parts}, verts={num_verts}, frames={num_frames}")

    parts = []
    if parts_off and parts_off + num_parts * 16 <= len(data):
        p_off = parts_off
        for _ in range(num_parts):
            vbase, vcount, tbase, tcount = struct.unpack_from("<4I", data, p_off)
            p_off += 16
            tri_start = tris_off + tbase * 6
            tri_bytes = data[tri_start : tri_start + tcount * 6]
            faces = np.frombuffer(tri_bytes, dtype=np.uint16).reshape(-1, 3).astype(np.uint32)
            parts.append({"vbase": int(vbase), "verts": int(vcount), "faces": faces, "tris": int(tcount)})
    else:
        # Single-part fallback
        tri_bytes = data[tris_off : tris_off + num_tris * 6]
        faces = np.frombuffer(tri_bytes, dtype=np.uint16).reshape(-1, 3).astype(np.uint32)
        parts.append({"vbase": 0, "verts": int(num_verts), "faces": faces, "tris": int(num_tris)})

    uv_bytes = data[uv_off : uv_off + num_verts * 8]
    uv = np.frombuffer(uv_bytes, dtype=np.float32).reshape(num_verts, 2).copy()

    pos_size = num_frames * num_verts * 12
    pos_bytes = data[verts_off : verts_off + pos_size]
    if len(pos_bytes) != pos_size:
        raise ValueError(f"Truncated PMD vertex frame buffer in {path}: expected {pos_size}, got {len(pos_bytes)}")
    pos = np.frombuffer(pos_bytes, dtype=np.float32).reshape(num_frames, num_verts, 3).copy()

    anims = []
    if anims_off and num_anims > 0 and anims_off < len(data):
        a_off = anims_off
        for _ in range(num_anims):
            if a_off + 40 > len(data):
                break
            name = _read_cstr(data, a_off, 32)
            a_off += 32
            a_frames = struct.unpack_from("<I", data, a_off)[0]
            a_off += 4
            if a_off + a_frames * 8 > len(data):
                break
            f_idx = list(struct.unpack_from(f"<{a_frames}I", data, a_off))
            a_off += a_frames * 4
            f_time = list(struct.unpack_from(f"<{a_frames}f", data, a_off))
            a_off += a_frames * 4
            anims.append(
                {
                    "name": name or "default",
                    "frames": int(a_frames),
                    "frame_index": f_idx,
                    "frame_time": f_time,
                }
            )

    return {
        "version": int(version),
        "parts": parts,
        "pos": pos,
        "uv": uv,
        "anims": anims,
    }
