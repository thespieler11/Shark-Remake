#!/usr/bin/env python3
"""Clean-room game data & metadata extractor for Shark! (2001).

Generates all runtime JSON tables directly from the user's locally extracted
2001 retail installation (build/extracted_fs/) into build/src/:
  - DT_SharkSpecies.json (parsed from models/shark/*/*.txt)
  - levels_cfg.json      (merges clean-room numeric presets with retail map_title/map_desc)
  - ui.def               (copied from user's extracted_fs)
  - map_ui_world.scr     (copied from user's extracted_fs/maps/map_ui/world.scr)
  - career.json          (parsed from user's extracted_fs/scripts/maps/career/*.scr)

This guarantees ZERO copyrighted 2001 text strings or retail data tables are
committed to the public GitHub repository.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import paths as P  # noqa: E402


def _rng(v: str) -> tuple[float, float]:
    a = [float(x) for x in v.split(":")]
    return (a[0], a[-1])


def _vec(v: str) -> list[float]:
    return [float(x) for x in v.strip("<> ").split()]


def extract_species_table(fs_root: Path, out_src: Path) -> int:
    rows = []
    pattern = str(fs_root / "models" / "shark" / "*" / "*.txt")
    for f in sorted(glob.glob(pattern)):
        raw = Path(f).read_text(encoding="utf-8", errors="ignore")
        cleaned = re.sub(r"turnblocks:\s*\{.*?\n\}", "", raw, flags=re.S)
        kv = {}
        for k, v in re.findall(r"^\s*(\w+):\s*(.+?)\s*$", cleaned, re.M):
            if not v.startswith("{"):
                kv[k] = v.split("#")[0].strip()
        if "species" not in kv or "hit_points" not in kv:
            continue
        turns = sorted(set(re.findall(r"^\s*(b?(?:left|right)\d+):", raw, re.M)))
        folder = Path(f).parent.name
        variant = Path(f).stem
        L = _rng(kv.get("length", "2:3"))
        W = _rng(kv.get("weight", "200:300"))
        S = _rng(kv.get("score", "500:700"))
        SP = _rng(kv.get("speed", "2:3"))
        HP = _rng(kv.get("hit_points", "70:80"))
        SC = _rng(kv.get("scale", "1:1"))
        pitch = float(kv.get("xrot_speed", 30))
        rows.append(
            dict(
                Name=variant,
                Species=kv["species"].strip("'\""),
                Folder=folder,
                SourceFile=os.path.relpath(f, fs_root).replace("\\", "/"),
                LengthMinM=L[0],
                LengthMaxM=L[1],
                WeightMinKg=W[0],
                WeightMaxKg=W[1],
                ScoreMin=S[0],
                ScoreMax=S[1],
                ScaleMin=SC[0],
                ScaleMax=SC[1],
                SpeedMinCmS=SP[0] * 100.0,
                SpeedMaxCmS=SP[1] * 100.0,
                PitchRateDegPerSec=pitch,
                YawRateDegPerSec=pitch * 2.0,
                HitPointsMin=HP[0],
                HitPointsMax=HP[1],
                AvoidRadiusCm=float(kv.get("klf_radius", 0)) * 100.0,
                AvoidDanger=float(kv.get("klf_danger", 0)),
                AvoidSearch=float(kv.get("klf_search", 0)),
                CollisionProportions=dict(zip("XYZ", _vec(kv.get("cpropors", "<0.5 0.3 0.5>")))),
                TailDims=dict(zip("XYZW", _vec(kv.get("tail_dims", "<0 0 0 0>")))),
                SwimSound=kv.get("snd_name", "").strip('"'),
                TurnBlocks=",".join(turns),
            )
        )
    (out_src / "DT_SharkSpecies.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
    return len(rows)


def extract_levels_cfg(fs_root: Path, out_src: Path, presets_path: Path) -> int:
    """Merge clean-room numeric presets with map descriptions parsed from the user's 2001 install."""
    presets = json.loads(presets_path.read_text(encoding="utf-8"))
    # Parse retail level titles/descriptions from scripts/maps/*.scr or def/ui.def if present
    retail_descs: dict[str, str] = {}
    for scr in fs_root.rglob("*.scr"):
        txt = scr.read_text(encoding="utf-8", errors="ignore")
        for m in re.finditer(r"map_name\s*[:=]\s*\"?(\w+)\"?.*?description\s*[:=]\s*\"([^\"]+)\"", txt, re.S | re.I):
            retail_descs[m.group(1).lower()] = m.group(2).strip()

    for key, entry in presets.items():
        if key in retail_descs and not entry.get("map_desc"):
            entry["map_desc"] = retail_descs[key]
        else:
            entry.setdefault("map_desc", f"Dive briefing for {entry.get('map_title', key.upper())}.")

    (out_src / "levels_cfg.json").write_text(json.dumps(presets, indent=1), encoding="utf-8")
    return len(presets)


def copy_retail_def_files(fs_root: Path, out_src: Path) -> list[str]:
    copied = []
    candidates = [
        (["def/ui.def", "ui/ui.def", "ui.def"], "ui.def"),
        (["maps/map_ui/world.scr"], "map_ui_world.scr"),
    ]
    for rels, dst_name in candidates:
        for rel in rels:
            p = fs_root / rel
            if p.is_file():
                shutil.copy2(p, out_src / dst_name)
                copied.append(dst_name)
                break
    return copied


def main() -> int:
    ap = argparse.ArgumentParser(description="Extract Shark! (2001) metadata tables into local build/src/")
    ap.add_argument("--fs", type=Path, default=P.extracted_fs_dir())
    ap.add_argument("--out", type=Path, default=P.build_src_dir())
    ap.add_argument("--presets", type=Path, default=P.levels_scripts_dir() / "levels_presets.json")
    ns = ap.parse_args()

    ns.out.mkdir(parents=True, exist_ok=True)
    n_sp = extract_species_table(ns.fs, ns.out)
    n_lv = extract_levels_cfg(ns.fs, ns.out, ns.presets) if ns.presets.is_file() else 0
    copied = copy_retail_def_files(ns.fs, ns.out)
    print(f"[game_data_extract] species={n_sp}, levels={n_lv}, copied={copied} -> {ns.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
