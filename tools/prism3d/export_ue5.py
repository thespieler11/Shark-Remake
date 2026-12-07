#!/usr/bin/env python3
"""Clean-room Shark! (2001) -> Unreal Engine 5.8 glTF 2.0 (.glb) & layout exporter.

Reads the user's locally extracted 2001 Prism3D files (from build/extracted_fs/)
and converts models (.pmd) and levels (mesh.gdt + world.scr) into spec-correct
glTF 2.0 binaries (right-handed Y-up metres) and UE5 layout JSONs inside
build/ue5_export/.

ZERO copyrighted retail assets are stored in this repository.
"""
from __future__ import annotations

import argparse
import io
import json
import math
import os
import random
import re
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import gdt_parser as gdt  # noqa: E402
import paths as P  # noqa: E402
import pmd_parser as pmd  # noqa: E402

CM2M = 0.01

# Core retail model catalog (paths relative to extracted_fs/)
DEFAULT_MODELS: dict[str, tuple[str, list[str] | None, list[str]]] = {
    "SM_BlueShark": ("models/shark/blue/blue.pmd", None, ["s"]),
    "SM_BullShark": ("models/shark/bull/bull.pmd", None, ["s"]),
    "SM_HammerShark": ("models/shark/hammer/hammer.pmd", None, ["s"]),
    "SM_LemonShark": ("models/shark/lemon/lemon.pmd", None, ["s"]),
    "SM_MakoShark": ("models/shark/mako/mako.pmd", None, ["s"]),
    "SM_TigerShark": ("models/shark/tiger/tiger.pmd", None, ["s"]),
    "SM_WhiteShark": ("models/shark/white/white.pmd", None, ["s"]),
    "SM_WhitetipShark": ("models/shark/wtip/wtip.pmd", None, ["s"]),
    "SM_Diver": ("models/players/diver/diver.pmd", None, ["default"]),
    "SM_Pneuspear": ("models/weapons/pneuspear/mesh.pmd", None, ["atack"]),
    "SM_CoralFish07": ("models/smallfish/coral_fish07/coral_fish07.pmd", None, ["default"]),
    "SM_Sardine": ("models/smallfish/sardine/sardine.pmd", None, ["default"]),
    "SM_Anchovy": ("models/smallfish/anchovy/anchovy.pmd", None, ["default"]),
    "SM_CessnaWreck": ("models/object/cessna_wreck/cessna_wreck.pmd", None, []),
    "SM_SimpleBoat": ("models/object/simple_boat/simple_boat.pmd", None, []),
    "SM_Barrel01": ("models/object/barrel01/barrel01.pmd", None, []),
    "SM_BigGrass01": ("models/plant/big_grass01/big_grass01.pmd", None, []),
    "SM_Bush01": ("models/plant/bush01/bush01.pmd", None, []),
    "SM_Bush05": ("models/plant/bush05/bush05.pmd", None, []),
    "SM_Grass01": ("models/plant/grass01/grass01.pmd", None, []),
    "SM_Grass06": ("models/plant/grass06/grass06.pmd", None, []),
}


def shd_texture(fs_root: Path, shd: str | None) -> Path | None:
    if not shd:
        return None
    p = fs_root / shd.lstrip("/")
    if not p.is_file():
        return None
    text = p.read_text(encoding="utf-8", errors="ignore")
    for t in re.findall(r"source\s+(\S+)", text):
        if "effects/env" in t:
            continue
        t_clean = t.strip('"').lstrip("/")
        stem = os.path.splitext(t_clean)[0]
        for cand in [t_clean] + [stem + ext for ext in (".png", ".jpg", ".tga", ".bmp")]:
            cp = fs_root / cand
            if cp.is_file():
                return cp
    return None


def part_shaders(fs_root: Path, pmd_rel: str, nparts: int) -> list[str | None]:
    d = (fs_root / pmd_rel).parent
    rel = os.path.dirname(pmd_rel).replace("\\", "/")
    if not d.is_dir():
        return [None] * nparts
    shds = sorted(f.name for f in d.iterdir() if f.suffix.lower() == ".shd")
    txts = sorted(f for f in d.iterdir() if f.suffix.lower() == ".txt")
    for t in txts:
        m = re.search(r"shaders:\s*\{([^}]*)\}", t.read_text(encoding="utf-8", errors="ignore"))
        if m:
            lst = m.group(1).split()
            if lst:
                return [f"{rel}/{lst[min(i, len(lst) - 1)]}" for i in range(nparts)]
    out: list[str | None] = []
    for i in range(nparts):
        cand = f"main{i}.shd"
        if cand in shds:
            out.append(f"{rel}/{cand}")
        elif shds:
            out.append(f"{rel}/{shds[0]}")
        else:
            out.append(None)
    return out


class GLB:
    def __init__(self, fs_root: Path, matmap: list[dict], cur_asset: str) -> None:
        self.fs_root = fs_root
        self.matmap = matmap
        self.cur_asset = cur_asset
        self.j: dict = dict(
            asset=dict(version="2.0", generator="shark-remake clean-room tools/prism3d/export_ue5.py"),
            scene=0,
            scenes=[dict(nodes=[])],
            nodes=[],
            meshes=[],
            materials=[],
            textures=[],
            images=[],
            samplers=[dict(magFilter=9729, minFilter=9987, wrapS=10497, wrapT=10497)],
            accessors=[],
            bufferViews=[],
            buffers=[],
        )
        self.bin = bytearray()
        self.mat: dict[str, int] = {}

    def view(self, data: bytes, target: int | None = None) -> int:
        while len(self.bin) % 4:
            self.bin += b"\0"
        bv: dict = dict(buffer=0, byteOffset=len(self.bin), byteLength=len(data))
        if target:
            bv["target"] = target
        self.bin += data
        self.j["bufferViews"].append(bv)
        return len(self.j["bufferViews"]) - 1

    def acc(self, arr, ctype: int, typ: str, target: int | None = None, minmax: bool = False, normalized: bool = False) -> int:
        arr = np.ascontiguousarray(arr)
        a: dict = dict(bufferView=self.view(arr.tobytes(), target), componentType=ctype, count=int(arr.shape[0]), type=typ)
        if normalized:
            a["normalized"] = True
        if minmax and arr.shape[0] > 0:
            flat = arr.reshape(arr.shape[0], -1)
            a["min"] = [float(x) for x in flat.min(0)]
            a["max"] = [float(x) for x in flat.max(0)]
        self.j["accessors"].append(a)
        return len(self.j["accessors"]) - 1

    def f3(self, a, mm: bool = True) -> int:
        return self.acc(np.asarray(a, np.float32), 5126, "VEC3", 34962, mm)

    def f2(self, a) -> int:
        return self.acc(np.asarray(a, np.float32), 5126, "VEC2", 34962)

    def idx(self, a) -> int:
        return self.acc(np.asarray(a, np.uint32).reshape(-1), 5125, "SCALAR", 34963, True)

    def material(self, shd: str | None) -> int:
        key = shd or "none"
        if key in self.mat:
            return self.mat[key]
        name = "M_" + re.sub(r"[^A-Za-z0-9]+", "_", os.path.splitext(key)[0].replace("models/", "").replace("shaders/", "")).strip("_")
        m: dict = dict(
            name=name,
            pbrMetallicRoughness=dict(metallicFactor=0.0, roughnessFactor=0.85),
            doubleSided=False,
            extras=dict(prism3d_shader=shd),
        )
        tex_path = shd_texture(self.fs_root, shd)
        if tex_path and tex_path.is_file():
            im = Image.open(tex_path)
            im.load()
            has_a = im.mode in ("RGBA", "LA") and (np.asarray(im.convert("RGBA"))[..., 3] < 250).mean() > 0.001
            buf = io.BytesIO()
            if has_a:
                im.convert("RGBA").save(buf, "PNG", optimize=True)
                mime = "image/png"
            else:
                im.convert("RGB").save(buf, "JPEG", quality=92, subsampling=0)
                mime = "image/jpeg"
            iname = "T_" + re.sub(r"[^A-Za-z0-9]+", "_", tex_path.stem)
            self.j["images"].append(dict(name=iname, mimeType=mime, bufferView=self.view(buf.getvalue())))
            self.j["textures"].append(dict(sampler=0, source=len(self.j["images"]) - 1))
            m["pbrMetallicRoughness"]["baseColorTexture"] = dict(index=len(self.j["textures"]) - 1)
            masked = False
            if im.mode in ("RGBA", "LA"):
                a = np.asarray(im.convert("RGBA"))[..., 3]
                if (a < 128).mean() > 0.01:
                    m["alphaMode"] = "MASK"
                    m["alphaCutoff"] = 0.5
                    m["doubleSided"] = True
                    masked = True
            self.matmap.append(dict(asset=self.cur_asset, material=name, texture=iname, shader=shd, masked=masked))
        self.j["materials"].append(m)
        self.mat[key] = len(self.j["materials"]) - 1
        return self.mat[key]

    def save(self, path: Path) -> None:
        while len(self.bin) % 4:
            self.bin += b"\0"
        self.j["buffers"] = [dict(byteLength=len(self.bin))]
        for k in [k for k, v in self.j.items() if v == []]:
            del self.j[k]
        js = json.dumps(self.j, separators=(",", ":")).encode()
        js += b" " * ((4 - len(js) % 4) % 4)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "wb") as f:
            f.write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(self.bin)))
            f.write(struct.pack("<II", len(js), 0x4E4F534A))
            f.write(js)
            f.write(struct.pack("<II", len(self.bin), 0x004E4942))
            f.write(self.bin)


def vnormals(P_arr: np.ndarray, F: np.ndarray) -> np.ndarray:
    n = np.zeros_like(P_arr)
    fn = np.cross(P_arr[F[:, 1]] - P_arr[F[:, 0]], P_arr[F[:, 2]] - P_arr[F[:, 0]])
    for k in range(3):
        np.add.at(n, F[:, k], fn)
    l = np.linalg.norm(n, axis=1)
    bad = l < 1e-12
    n[bad] = (0, 1, 0)
    l[bad] = 1
    return (n / l[:, None]).astype(np.float32)


def vec(s: str) -> list[float]:
    return [float(x) for x in s.strip("<> ").split()]


def to_ue(p_cm: list[float]) -> list[float]:
    return [round(p_cm[0], 2), round(p_cm[2], 2), round(p_cm[1], 2)]


def parse_world(path: Path) -> list[dict]:
    t = path.read_text(encoding="utf-8", errors="ignore")
    ents = []
    for m in re.finditer(r"\n  spawn (\w+) \{(.*?)\n  \}", t, re.S):
        e: dict = dict(type=m.group(1))
        for k, v in re.findall(r"\n\s+(\w+):(.*)", m.group(2)):
            e.setdefault(k, []).append(v.strip().strip('"'))
        ents.append(e)
    return ents


def export_model(fs_root: Path, out_root: Path, matmap: list[dict], animinfo: dict, name: str, rel_pmd: str, anim_names: list[str]) -> dict | None:
    pmd_path = fs_root / rel_pmd
    if not pmd_path.is_file():
        return None
    cur = name.replace("SM_", "SK_") if anim_names else name
    g = GLB(fs_root, matmap, cur)
    m = pmd.load(pmd_path)
    shds = part_shaders(fs_root, rel_pmd, len(m["parts"]))
    anims = []
    for an in anim_names:
        a = next((x for x in m["anims"] if x["name"] == an), None)
        if a and a["frames"] > 1:
            anims.append(a)
    base_frame = anims[0]["frame_index"][0] if anims else 0
    tf: list[int] = []
    for a in anims:
        for fi in a["frame_index"]:
            if fi != base_frame and int(fi) not in tf:
                tf.append(int(fi))
    skinned = bool(anim_names) and bool(tf)

    prims = []
    for pi, p in enumerate(m["parts"]):
        vs, ve = p["vbase"], p["vbase"] + p["verts"]
        F = p["faces"] - vs
        if len(F) == 0:
            continue
        P0 = m["pos"][base_frame][vs:ve] * CM2M
        uv = np.nan_to_num(m["uv"][vs:ve]).astype(np.float32)
        attr = dict(POSITION=g.f3(P0), NORMAL=g.f3(vnormals(P0, F), False), TEXCOORD_0=g.f2(uv))
        if skinned:
            attr["JOINTS_0"] = g.acc(np.zeros((len(P0), 4), np.uint8), 5121, "VEC4", 34962)
            attr["WEIGHTS_0"] = g.acc(np.tile(np.array([1, 0, 0, 0], np.float32), (len(P0), 1)), 5126, "VEC4", 34962)
        pr: dict = dict(attributes=attr, indices=g.idx(F), material=g.material(shds[pi]))
        if tf:
            pr["targets"] = [dict(POSITION=g.f3(m["pos"][fi][vs:ve] * CM2M - P0)) for fi in tf]
        prims.append(pr)

    mesh: dict = dict(name=name, primitives=prims)
    if tf:
        mesh["weights"] = [0.0] * len(tf)
        mesh["extras"] = dict(targetNames=[f"f{fi:04d}" for fi in tf])
    g.j["meshes"].append(mesh)
    mi = len(g.j["meshes"]) - 1

    if skinned:
        g.j["nodes"] = [dict(name="root"), dict(name=name, mesh=mi, skin=0)]
        ibm = g.acc(np.eye(4, dtype=np.float32).reshape(1, 16), 5126, "MAT4")
        g.j["skins"] = [dict(name=name + "_Skeleton", joints=[0], skeleton=0, inverseBindMatrices=ibm)]
        g.j["scenes"][0]["nodes"] = [0, 1]
        for a in anims:
            ft = [float(x) for x in a["frame_time"]]
            pos_ = [x for x in ft if x > 0]
            med = float(np.median(pos_)) if pos_ else 1.0 / 15.0
            ft = [x if x > 0 else med for x in ft]
            t = [0.0]
            for d in ft:
                t.append(t[-1] + d)
            keys = list(a["frame_index"]) + [a["frame_index"][0]]
            W = np.zeros((len(keys), len(tf)), np.float32)
            for k, fi in enumerate(keys):
                if fi != base_frame:
                    W[k, tf.index(int(fi))] = 1.0
            inp = g.acc(np.array(t, np.float32), 5126, "SCALAR", None, True)
            out_w = g.acc(W.reshape(-1), 5126, "SCALAR")
            animinfo.setdefault(cur, []).append(
                dict(anim=a["name"], morph_targets_in_order=[f"f{fi:04d}" if fi != base_frame else None for fi in keys], key_times=t)
            )
            aname = "Swim" if a["name"] == "s" else ("Loop" if a["name"] == "default" else a["name"])
            g.j.setdefault("animations", []).append(
                dict(
                    name=aname,
                    samplers=[dict(input=inp, output=out_w, interpolation="LINEAR")],
                    channels=[dict(sampler=0, target=dict(node=1, path="weights"))],
                )
            )
    else:
        g.j["nodes"] = [dict(name=name, mesh=mi)]
        g.j["scenes"][0]["nodes"] = [0]

    sub = (
        "Characters"
        if ("Shark" in name or name == "SM_Diver")
        else ("Weapons" if "spear" in name.lower() else ("Fish" if any(k in name for k in ("Fish", "Sardine", "Anchovy")) else "Props"))
    )
    out = out_root / sub / f"{cur}.glb"
    g.save(out)
    return dict(asset=cur, file=str(out), skeletal=skinned, morph_targets=len(tf), tris=int(sum(p["tris"] for p in m["parts"])))


def export_level(fs_root: Path, out_root: Path, matmap: list[dict], mapname: str) -> dict | None:
    mapdir = fs_root / "maps" / mapname
    mesh_gdt = mapdir / "mesh.gdt"
    if not mesh_gdt.is_file():
        return None
    camel = "".join(w.capitalize() for w in mapname.split("_"))
    asset_name = f"SM_{camel}_Terrain"
    g = GLB(fs_root, matmap, asset_name)
    surfs, skipped, ok = gdt.load(mesh_gdt)
    texs = gdt.read_textures(mapdir / "textures")
    groups: dict[str, list[dict]] = {}
    for s in surfs:
        sh = texs[s["tex"]] if s["tex"] < len(texs) else None
        if sh is None or "helpers/invis" in sh:
            continue
        groups.setdefault(sh, []).append(s)

    prims = []
    for sh, ss in groups.items():
        P_l, UV_l, LM_l, C_l, N_l, I_l = [], [], [], [], [], []
        vb = 0
        for s in ss:
            nv = len(s["pos"])
            P_l += s["pos"]
            UV_l += s["uv"]
            LM_l += s.get("lmuv", [(0, 0)] * nv)
            C_l += [tuple(b) for b in s["rgba"]]
            N_l += s["nrm"] if "nrm" in s else [tuple(s["plane"][:3])] * nv
            ii = np.array(s["idx"][: len(s["idx"]) // 3 * 3], dtype=np.uint32) + vb
            I_l.append(ii)
            vb += nv
        if not I_l:
            continue
        P_arr = np.array(P_l, np.float32) * CM2M
        N_arr = np.array(N_l, np.float32)
        N_arr /= np.linalg.norm(N_arr, axis=1, keepdims=True) + 1e-9
        C_arr = np.array(C_l, np.uint8)
        attr = dict(
            POSITION=g.f3(P_arr),
            NORMAL=g.f3(N_arr, False),
            TEXCOORD_0=g.f2(UV_l),
            TEXCOORD_1=g.f2(LM_l),
            COLOR_0=g.acc(C_arr, 5121, "VEC4", 34962, normalized=True),
        )
        prims.append(dict(attributes=attr, indices=g.idx(np.concatenate(I_l)), material=g.material(sh)))

    g.j["meshes"].append(dict(name=asset_name, primitives=prims))
    g.j["nodes"].append(dict(name=asset_name, mesh=0))
    g.j["scenes"][0]["nodes"] = [0]
    g.save(out_root / mapname / "Maps" / f"{asset_name}.glb")

    layout: dict = dict(
        map=mapname,
        props=[],
        player_start=None,
        shark_spawns=[],
        fish_herds=[],
        bigfish=[],
        lights=[],
        water=None,
        level=None,
        ai_server=None,
    )
    world_scr = mapdir / "world.scr"
    if world_scr.is_file():
        ents = parse_world(world_scr)
        rng = random.Random(1337)
        pm = {v[0]: k for k, v in DEFAULT_MODELS.items()}

        def place(e: dict, model: str, pos: list[float], rot: list[float], scl: list[float]) -> None:
            a = pm.get(model, model)
            layout["props"].append(
                dict(
                    asset=a,
                    source=e["type"],
                    location=to_ue(pos),
                    yaw_deg=round(-rot[1], 3),
                    pitch_deg=round(rot[0], 3),
                    roll_deg=round(rot[2], 3),
                    scale=[scl[0], scl[2], scl[1]],
                )
            )

        for e in ents:
            try:
                T = e["type"]
                pos = vec(e.get("relpos", e.get("position", ["0 0 0"]))[0])
                if T in ("model_container", "health"):
                    place(e, e["model_name"][0], pos, vec(e.get("model_rotation", ["0 0 0"])[0]), vec(e.get("model_scale", ["1 1 1"])[0]))
                    if T == "health":
                        layout["props"][-1]["gameplay"] = dict(kind="resupply_boat", oxygen=float(e.get("oxygen", ["100"])[0]))
                elif T == "plant_generator" and "model_name" in e:
                    G_ = lambda k, d: e.get(k, [d])[0]
                    br = vec(G_("box_range", "0 0 0"))
                    mn = vec(G_("min_scale", "1 1 1"))
                    mx = vec(G_("max_scale", "1 1 1"))
                    r0 = vec(G_("min_rot", "0 0 0"))
                    r1 = vec(G_("max_rot", "0 0 0"))
                    for _ in range(int(G_("item_count", "1"))):
                        p = [pos[i] + rng.uniform(-br[i] / 2, br[i] / 2) for i in range(3)]
                        p[1] = pos[1]
                        sc = rng.uniform(mn[0], mx[0])
                        place(e, e["model_name"][0], p, [0, rng.uniform(r0[1], r1[1]) % 360, 0], [sc] * 3)
                elif T == "player_start":
                    r = vec(e.get("rotation", ["0 0 0"])[0])
                    layout["player_start"] = dict(location=to_ue(vec(e["position"][0])), yaw_deg=round(-r[1], 3), pitch_deg=r[0])
                elif T == "shark_factory":
                    r = vec(e.get("rotation", ["0 0 0"])[0])
                    layout["shark_spawns"].append(dict(name=e.get("name", ["spawn"])[0], location=to_ue(vec(e["position"][0])), yaw_deg=round(-r[1], 3)))
                elif T == "sfish_herd":
                    layout["fish_herds"].append(
                        dict(location=to_ue(pos), species=e["args"][0], fish_count=int(e["fish_count"][0]), model_count=int(e["model_count"][0]))
                    )
                elif T == "bigfish":
                    layout["bigfish"].append(dict(location=to_ue(pos), species=e["args"][0]))
                elif T == "plain_light":
                    c = vec(e["color"][0])
                    layout["lights"].append(
                        dict(location=to_ue(pos), color=[x / 255.0 for x in c], radius_cm=float(e["distance"][0]), luminance=float(e["luminance"][0]))
                    )
                elif T == "water_bell":
                    layout["water"] = {k: (v[0] if len(v) == 1 else v) for k, v in e.items() if k != "type"}
                    layout["water"]["surface_location"] = to_ue(pos)
                elif T == "_level_controller":
                    layout["level"] = dict(shark_desc=e.get("shark_desc", []), shark_count=int(e.get("shark_count", ["1"])[0]))
                elif T == "_shark_ai_server":
                    layout["ai_server"] = {k: float(v[0]) for k, v in e.items() if k not in ("type", "name")}
            except (KeyError, ValueError, IndexError):
                continue

    layout_out = out_root / mapname / "Maps" / f"L_{camel}_Layout.json"
    layout_out.parent.mkdir(parents=True, exist_ok=True)
    layout_out.write_text(json.dumps(layout, indent=1), encoding="utf-8")
    return dict(map=mapname, surfaces=len(surfs), groups=len(groups), props=len(layout["props"]), lights=len(layout["lights"]), skipped_patch=skipped)


def main() -> int:
    ap = argparse.ArgumentParser(description="Export extracted 2001 Shark! assets into UE5-ready glTF 2.0 binaries")
    ap.add_argument("--fs", type=Path, default=P.extracted_fs_dir(), help="Extracted 2001 fs directory")
    ap.add_argument("--out", type=Path, default=P.ue5_export_dir(), help="Output directory for glTF binaries")
    ap.add_argument("--maps", nargs="*", default=None, help="Optional subset of map names to export (defaults to all maps in fs/maps)")
    ns = ap.parse_args()

    matmap: list[dict] = []
    animinfo: dict = {}
    manifest: dict = dict(models=[], levels=[])

    for name, (rel_pmd, _, anims) in DEFAULT_MODELS.items():
        res = export_model(ns.fs, ns.out, matmap, animinfo, name, rel_pmd, anims)
        if res:
            manifest["models"].append(res)
            print(f"[export_ue5] model {res['asset']}: {res['tris']} tris, morphs={res['morph_targets']}")

    maps_root = ns.fs / "maps"
    map_list = ns.maps or sorted(p.name for p in maps_root.iterdir() if p.is_dir()) if maps_root.is_dir() else []
    for mapname in map_list:
        res = export_level(ns.fs, ns.out, matmap, mapname)
        if res:
            manifest["levels"].append(res)
            print(f"[export_ue5] level {mapname}: {res['surfaces']} surfs, {res['props']} props")

    ns.out.mkdir(parents=True, exist_ok=True)
    (ns.out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    (ns.out / "material_and_anim_map.json").write_text(
        json.dumps(dict(materials=matmap, morph_animations=animinfo), indent=2), encoding="utf-8"
    )
    print(f"[export_ue5] Done: {len(manifest['models'])} models, {len(manifest['levels'])} levels -> {ns.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
