"""Clean-room validator and extractor for Shark! Hunting the Great White (2001) retail files.

Supports both:
  1. Standard retail installations containing Prism3D .scs archives (e.g. base.scs, standard ZIP format).
  2. Already-unpacked retail directories containing maps/, models/, textures/, sound/, scripts/.

This script reads the user's legally owned 2001 game folder read-only and extracts
into the local gitignored build workspace (build/extracted_fs/).
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import zipfile
from pathlib import Path


EXPECTED_DIRS = ("maps", "models", "textures")
OPTIONAL_DIRS = ("sound", "scripts", "def", "ui", "shaders", "font", "fonts")


def find_scs_archives(orig_dir: Path) -> list[Path]:
    """Locate Prism3D .zipfs / .scs archives in the retail install directory.

    Order: auxiliary archives (e.g. data.zipfs) first, primary archive
    (shark_base.zipfs / base.scs) last so primary entries take precedence.
    """
    def _sort_key(p: Path) -> tuple[int, str]:
        n = p.name.lower()
        if n in ("shark_base.zipfs", "base.scs"):
            return (2, n)
        if n == "data.zipfs":
            return (0, n)
        return (1, n)

    def _glob_archives(d: Path) -> list[Path]:
        return [p for p in d.iterdir() if p.is_file() and p.suffix.lower() in (".zipfs", ".scs")]

    found = sorted(_glob_archives(orig_dir), key=_sort_key)
    if not found:
        # Some retail/CD layouts store shark_base.zipfs / base.scs under a data/ or game/ subfolder
        for sub in ("data", "game", "Shark", "SHARK"):
            sub_dir = orig_dir / sub
            if sub_dir.is_dir():
                found.extend(_glob_archives(sub_dir))
        found.sort(key=_sort_key)
    return found


def has_unpacked_layout(root: Path) -> bool:
    return all((root / d).is_dir() for d in EXPECTED_DIRS)


def validate_original_dir(orig_dir: Path) -> dict:
    """Validate that orig_dir looks like a legitimate 2001 retail installation."""
    if not orig_dir.is_dir():
        raise FileNotFoundError(f"Original game directory does not exist: {orig_dir}")

    scs_files = find_scs_archives(orig_dir)
    unpacked = has_unpacked_layout(orig_dir)
    if not scs_files and not unpacked:
        raise RuntimeError(
            f"Could not find Shark! (2001) retail archives (*.zipfs / *.scs) or unpacked "
            f"maps/models/textures folders in: {orig_dir}\n"
            f"Please point -OriginalGameDir to your legally owned 2001 installation directory."
        )

    valid_zips = []
    for scs in scs_files:
        if zipfile.is_zipfile(scs):
            valid_zips.append(scs)

    if scs_files and not valid_zips and not unpacked:
        raise RuntimeError(
            f"Found .scs files ({[p.name for p in scs_files]}) but none are standard ZIP-based Prism3D archives."
        )

    return {
        "original_dir": str(orig_dir.resolve()),
        "scs_archives": [str(p) for p in valid_zips],
        "has_unpacked_dirs": unpacked,
    }


def safe_extract_zip(archive: Path, out_dir: Path) -> int:
    """Extract ZIP archive safely (preventing path traversal)."""
    out_resolved = out_dir.resolve()
    count = 0
    with zipfile.ZipFile(archive, "r") as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            rel = Path(info.filename.replace("\\", "/").lstrip("/"))
            target = (out_resolved / rel).resolve()
            if not str(target).startswith(str(out_resolved)):
                raise ValueError(f"Unsafe archive entry path: {info.filename}")
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info, "r") as src, open(target, "wb") as dst:
                shutil.copyfileobj(src, dst, length=1024 * 1024)
            count += 1
    return count


def extract_original(orig_dir: Path, out_dir: Path, dry_run: bool = False) -> dict:
    info = validate_original_dir(orig_dir)
    if dry_run:
        return {"status": "dry_run_ok", **info}

    out_dir.mkdir(parents=True, exist_ok=True)
    extracted_files = 0

    for scs_str in info["scs_archives"]:
        scs = Path(scs_str)
        print(f"[extract] Unpacking {scs.name} -> {out_dir}")
        extracted_files += safe_extract_zip(scs, out_dir)

    if info["has_unpacked_dirs"]:
        for dname in EXPECTED_DIRS + OPTIONAL_DIRS:
            src_sub = orig_dir / dname
            if not src_sub.is_dir():
                continue
            dst_sub = out_dir / dname
            print(f"[extract] Mirroring unpacked folder {dname}/ -> {dst_sub}")
            for p in src_sub.rglob("*"):
                if p.is_file():
                    rel = p.relative_to(orig_dir)
                    dst = out_dir / rel
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    if not dst.exists():
                        shutil.copy2(p, dst)
                        extracted_files += 1

    # Post-extract sanity verification
    missing = [d for d in EXPECTED_DIRS if not (out_dir / d).is_dir()]
    if missing:
        raise RuntimeError(
            f"Extraction succeeded ({extracted_files} files) but expected 2001 folders "
            f"are missing from {out_dir}: {missing}"
        )

    maps_found = sorted(p.name for p in (out_dir / "maps").iterdir() if p.is_dir())
    sharks_found = sorted(p.name for p in (out_dir / "models" / "shark").iterdir() if p.is_dir()) if (out_dir / "models" / "shark").is_dir() else []

    manifest = {
        "status": "ok",
        "files_extracted": extracted_files,
        "maps_count": len(maps_found),
        "maps": maps_found,
        "shark_folders": sharks_found,
        **info,
    }
    (out_dir / "_extract_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"[extract] OK: {extracted_files} files, {len(maps_found)} maps, {len(sharks_found)} shark species folders.")
    return manifest


def main() -> int:
    ap = argparse.ArgumentParser(description="Validate & extract Shark! (2001) retail assets into local build workspace")
    ap.add_argument("--orig", required=True, type=Path, help="Path to legally owned 2001 Shark! install directory")
    ap.add_argument("--out", required=True, type=Path, help="Destination workspace folder (e.g. build/extracted_fs)")
    ap.add_argument("--dry-run", action="store_true", help="Only validate original files without extracting")
    ns = ap.parse_args()
    res = extract_original(ns.orig, ns.out, dry_run=ns.dry_run)
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
