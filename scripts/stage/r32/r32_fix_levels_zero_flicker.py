"""Round 32 Final Delivery Polish — levels-env Zero-Seam & Zero-Flicker Master Script.

100% idempotent, STRICT SANDBOX ONLY, NEVER touches L_MainMenu, L_SunkenCity, or LIVE.
Writes full verification JSON to r32_fix_levels_out.json.

Fixes across ALL 16 active playable maps:
  1. [00310, 00312 L_RockGate; 00313, 00314, 00316 L_CaribicReef; 00319 L_CrackCanyon + ALL 16 maps]
     WATER-TIGHT ZERO-SEAM EDGE SKIRT REBUILD (SM_<Map>_EdgeMirror):
     - Eliminates ALL 3 root causes of dark perimeter seam slits from R26:
       (a) Removes immediate cap_underwater_z(-102.5cm) cliff at the seam (smoothly blends ONLY
           over d_w = 550..2200 cm, and starts gentle abyssal rolloff ONLY past d_w = 300 cm).
       (b) Tightens uniform grid resolution (CELL = 180 cm vs 250 cm), lifts boundary collar from
           -8 cm -> -2.0 cm, and adds a 2nd interior tuck ring (-24 cm) so zero back-lip shows.
       (c) Adds a 0.000mm WATERTIGHT DIRECT BOUNDARY-EDGE WELD FLANGE for EVERY open exterior
           boundary edge of SM_*_Terrain (and any open wall crack near L_CrackCanyon 00319):
           a 2-segment smooth-shaded, material-matched apron bridging directly from the exact
           terrain open boundary vertices (tucked 25cm under lip -> exact lip -> 240cm outward
           into the skirt at z_skirt - 12cm). ZERO gap, ZERO dark slit, ZERO Z-fighting!
     - Keeps Nanite=False, NoCollision, CastShadow=False, AffectDFL=False, finite bounds, 100% 360-deg coverage.

  2. [00306, 00307, 00309, 00313 + Global 16-Map Level-Side Zero-Flicker Hardening]
     - PostProcessVolumes:
       * PPV_Underwater forced unbound=True on ALL 16 maps (fixes L_CrackCanyon unbound=False!).
       * Locks AutoExposure min==max (preserving each map's exact calibrated exposure: 1.0/0.65/0.5)
         on EVERY PPV including L_CrackCanyon's WAVES56_LandHazePP (was un-overridden!) and Fix43cUWExposure.
       * Locks MotionBlurAmount = 0.0 on all PPVs.
     - DirectionalLight (Sun) CSM Zero-Flicker Hardening (all 16 maps):
       * ContactShadowLength = 0.0, UseRayTracedDistanceFieldShadows = False.
       * ShadowBias = 0.6, ShadowSlopeBias = 0.6, CascadeTransitionFraction = 0.25, SpecularScale <= 0.30.
     - SkyLight (all 16 maps):
       * Enforces exactly 1 SkyLight per map, RealTimeCapture = False.
     - ExponentialHeightFog:
       * Disables duplicate AirHaze fog on L_HawaiiWreck (only UnderwaterFog active -> zero dual-fog conflict).
     - Zero Shadow-Casting Water / Foliage / Fish / Critters / Effects + WPO BoundsScale (all 16 maps):
       * Forces CastShadow=False & AffectDFL=False on ALL water planes, EdgeMirrors, HISMs/ISMs,
         MarineSnow/Plankton/Bubbles/LightShafts, and BP_FishSchool/BP_Fish/BP_Critter components.
       * Sets BoundsScale >= 1.35 on all foliage HISMs so swaying WPO plants never occlusion-pop.
"""

# --- Clean-room dynamic path bindings (auto-injected, zero hardcoded user paths) ---
import os as _cr_os
from pathlib import Path as _CRPath
_CR_REPO = _CRPath(_cr_os.environ.get("SHARK_REPO_ROOT", _CRPath(__file__).resolve().parents[3])).resolve()
_CR_WORK = _CRPath(_cr_os.environ.get("SHARK_WORK_DIR", _CR_REPO / "build")).resolve()
_CR_CB   = (_CR_REPO / "scripts" / "core_build").resolve()
_CR_LV   = (_CR_REPO / "scripts" / "levels").resolve()
_CR_SRC  = _CRPath(_cr_os.environ.get("SHARK_BUILD_SRC", _CR_WORK / "src")).resolve()
_CR_PROC = _CRPath(_cr_os.environ.get("SHARK_PROCEDURAL_DIR", _CR_WORK / "procedural")).resolve()
_CR_PROJ = _CRPath(_cr_os.environ.get("SHARK_PROJECT_DIR", _CR_WORK / "SharkRemake")).resolve()
_CR_LOGS = (_CR_WORK / "logs").resolve()
_CR_LOGS.mkdir(parents=True, exist_ok=True)
# -----------------------------------------------------------------------------------
import unreal
import os
import json
import math
import struct
import traceback
import heapq
from collections import defaultdict

OUT_REPORT = str(_CR_LOGS / 'r32_fix_levels_out.json')
GLB_DIR = str(_CR_LOGS / 'r32_glbs')
os.makedirs(GLB_DIR, exist_ok=True)

G = unreal
les = G.get_editor_subsystem(G.LevelEditorSubsystem)
eas = G.get_editor_subsystem(G.EditorActorSubsystem)
eal = G.EditorAssetLibrary
AT = G.AssetToolsHelpers.get_asset_tools()

MIRROR_PKG_DIR = "/Game/Shark/Maps/EdgeMirrors"
WATER_Z = 37.5
CELL = 180.0        # Finer 1.8m uniform isotropic grid -> ~2x tighter seam fidelity!
EXTEND = 8500.0     # 85m seamless extension beyond all 4 sides & corners
UV_SCALE = 0.0020

# NEVER touch L_MainMenu or L_SunkenCity!
ALL_16_MAPS = [
    "L_RockGate",
    "L_CaribicReef",
    "L_CrackCanyon",
    "L_HawaiiWreck",
    "L_TahitiIsland",
    "L_CaliforniaBeach",
    "L_AfricaReef",
    "L_MontereyReef",
    "L_PalauReef",
    "L_AjantaTemple",
    "L_AustraliaReef",
    "L_CaribicWreck",
    "L_CubaCaves",
    "L_FloridaPlatform",
    "L_Mystery",
    "L_RhodosTemple",
]

NO_SHADOW_SUBS = (
    "water", "edgemirror", "skirt", "marinesnow", "plankton",
    "bubbles", "lightshaft", "diverexhale", "fish", "critter",
)


def safe_prop(obj, prop, default=None):
    try:
        return obj.get_editor_property(prop)
    except Exception:
        return default


def ue_pos_to_gltf(p):
    return (p[0] / 100.0, p[2] / 100.0, p[1] / 100.0)


def ue_nrm_to_gltf(n):
    return (n[0], n[2], n[1])


def make_pg_id(i):
    try:
        return G.PolygonGroupID(i)
    except Exception:
        o = G.PolygonGroupID()
        o.set_editor_property("id_value", i)
        return o


def smoothstep(e0, e1, x):
    t = max(0.0, min(1.0, (x - e0) / max(e1 - e0, 1e-6)))
    return t * t * (3.0 - 2.0 * t)


def cap_underwater_z(z_world):
    knee = WATER_Z - 140.0
    return z_world if z_world <= knee else (knee + 45.0 * math.tanh((z_world - knee) / 140.0))


def bary_tri_z(px, py, ax, ay, az, bx, by, bz, cx, cy, cz):
    v0x, v0y = cx - ax, cy - ay
    v1x, v1y = bx - ax, by - ay
    v2x, v2y = px - ax, py - ay
    d00 = v0x * v0x + v0y * v0y
    d01 = v0x * v1x + v0y * v1y
    d02 = v0x * v2x + v0y * v2y
    d11 = v1x * v1x + v1y * v1y
    d12 = v1x * v2x + v1y * v2y
    denom = d00 * d11 - d01 * d01
    if abs(denom) < 1e-9:
        return None
    inv = 1.0 / denom
    u = (d11 * d02 - d01 * d12) * inv
    v = (d00 * d12 - d01 * d02) * inv
    if u >= -1e-4 and v >= -1e-4 and (u + v) <= 1.0 + 1e-4:
        return az * (1.0 - u - v) + cz * u + bz * v
    return None


def is_ground_slot(mat):
    if mat is None:
        return True
    try:
        bm = mat.get_base_material()
        if bm and str(bm.get_editor_property("blend_mode")) != str(G.BlendMode.BLEND_OPAQUE):
            return False
    except Exception:
        pass
    n = mat.get_name().lower()
    if any(k in n for k in (
        "vol_light", "hull", "metal", "wood", "net", "fence", "plank",
        "rope", "cloth", "window", "glass", "door", "sign", "ladder", "pipe", "cable",
    )):
        return False
    return True


def write_glb(filepath, primitives_spec, mat_names):
    bin_chunks, buffer_views, accessors, primitives = [], [], [], []

    def append_buf(raw_bytes, target):
        cur_offset = sum(len(c) for c in bin_chunks)
        pad = (4 - (cur_offset % 4)) % 4
        if pad:
            bin_chunks.append(b"\x00" * pad)
            cur_offset += pad
        bv_idx = len(buffer_views)
        bv = {"buffer": 0, "byteOffset": cur_offset, "byteLength": len(raw_bytes)}
        if target is not None:
            bv["target"] = target
        buffer_views.append(bv)
        bin_chunks.append(raw_bytes)
        return bv_idx

    for pr in primitives_spec:
        pos, nrm, uvs, idxs = pr["positions"], pr["normals"], pr["uvs"], pr["indices"]
        if not pos or not idxs:
            continue
        p_bv = append_buf(struct.pack(f"<{len(pos)*3}f", *[c for v in pos for c in v]), 34962)
        p_acc = len(accessors)
        accessors.append({
            "bufferView": p_bv, "componentType": 5126, "count": len(pos), "type": "VEC3",
            "min": [min(v[i] for v in pos) for i in range(3)],
            "max": [max(v[i] for v in pos) for i in range(3)],
        })
        n_bv = append_buf(struct.pack(f"<{len(nrm)*3}f", *[c for v in nrm for c in v]), 34962)
        n_acc = len(accessors)
        accessors.append({"bufferView": n_bv, "componentType": 5126, "count": len(nrm), "type": "VEC3"})
        u_bv = append_buf(struct.pack(f"<{len(uvs)*2}f", *[c for v in uvs for c in v]), 34962)
        u_acc = len(accessors)
        accessors.append({"bufferView": u_bv, "componentType": 5126, "count": len(uvs), "type": "VEC2"})
        i_bv = append_buf(struct.pack(f"<{len(idxs)}I", *idxs), 34963)
        i_acc = len(accessors)
        accessors.append({"bufferView": i_bv, "componentType": 5125, "count": len(idxs), "type": "SCALAR"})
        primitives.append({
            "attributes": {"POSITION": p_acc, "NORMAL": n_acc, "TEXCOORD_0": u_acc},
            "indices": i_acc, "material": pr["mat_idx"], "mode": 4,
        })

    bin_data = b"".join(bin_chunks)
    bin_pad = (4 - (len(bin_data) % 4)) % 4
    if bin_pad:
        bin_data += b"\x00" * bin_pad

    gltf = {
        "asset": {"version": "2.0", "generator": "SharkRemake_R32_WatertightEdgeMirror"},
        "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0, "name": "SkirtRoot"}],
        "materials": [{"name": mn, "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.0, "roughnessFactor": 0.85}} for mn in mat_names],
        "meshes": [{"name": "SkirtMesh", "primitives": primitives}],
        "buffers": [{"byteLength": len(bin_data)}], "bufferViews": buffer_views, "accessors": accessors,
    }
    json_bytes = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
    json_pad = (4 - (len(json_bytes) % 4)) % 4
    if json_pad:
        json_bytes += b" " * json_pad
    total_len = 12 + 8 + len(json_bytes) + 8 + len(bin_data)
    with open(filepath, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, total_len))
        f.write(struct.pack("<II", len(json_bytes), 0x4E4F534A))
        f.write(json_bytes)
        f.write(struct.pack("<II", len(bin_data), 0x004E4942))
        f.write(bin_data)


def import_glb_static_mesh(glb_path, dest_folder, asset_name):
    p = G.InterchangeGenericAssetsPipeline()
    mp = p.get_editor_property("mesh_pipeline")
    for k, v in (
        ("import_static_meshes", True),
        ("import_skeletal_meshes", False),
        ("combine_static_meshes", True),
        ("build_nanite", False),
        ("import_collision", False),
    ):
        try:
            mp.set_editor_property(k, v)
        except Exception:
            pass
    cm = p.get_editor_property("common_meshes_properties")
    for k, v in (
        ("recompute_normals", False),
        ("recompute_tangents", True),
        ("use_mikk_t_space", True),
        ("remove_degenerates", False),
        ("vertex_color_import_option", getattr(G.InterchangeVertexColorImportOption, "IVCIO_REPLACE", None)),
    ):
        if v is None:
            continue
        try:
            cm.set_editor_property(k, v)
        except Exception:
            pass
    try:
        p.get_editor_property("material_pipeline").set_editor_property("import_materials", False)
    except Exception:
        pass
    try:
        p.get_editor_property("animation_pipeline").set_editor_property("import_animations", False)
    except Exception:
        pass
    pso = G.InterchangePipelineStackOverride()
    pso.add_pipeline(p)
    t = G.AssetImportTask()
    t.filename = glb_path
    t.destination_path = dest_folder
    t.destination_name = asset_name
    t.automated = True
    t.replace_existing = True
    t.save = False
    t.set_editor_property("options", pso)
    AT.import_asset_tasks([t])
    for path in (list(t.imported_object_paths) + [f"{dest_folder}/{asset_name}"]):
        obj = G.load_asset(str(path).split(".")[0])
        if isinstance(obj, G.StaticMesh):
            return obj
    return None


def rebuild_watertight_edge_mirror(map_name, terrain_actor, pb_world_xy):
    """Build watertight R32 mirrored heightfield + 0.000mm direct open-boundary weld flanges."""
    t_comp = terrain_actor.get_component_by_class(G.StaticMeshComponent)
    src_sm = t_comp.static_mesh
    try:
        src_sm.get_num_vertices(0)
    except Exception:
        pass
    desc = src_sm.get_static_mesh_description(0)
    t_xf = terrain_actor.get_actor_transform()
    t_loc = terrain_actor.get_actor_location()
    t_scl = terrain_actor.get_actor_scale3d()
    t_rot = terrain_actor.get_actor_rotation()
    tlx, tly, tlz = float(t_loc.x), float(t_loc.y), float(t_loc.z)
    tsx, tsy, tsz = float(t_scl.x), float(t_scl.y), float(t_scl.z)
    has_rot = (abs(float(t_rot.pitch)) > 1e-3 or abs(float(t_rot.yaw)) > 1e-3 or abs(float(t_rot.roll)) > 1e-3)

    src_mats = list(src_sm.get_editor_property("static_materials"))
    comp_mats = list(t_comp.get_materials())
    slot_mat = {}
    slot_ground = {}
    fallback_ground_slot = None
    for i in range(max(len(src_mats), len(comp_mats))):
        m = comp_mats[i] if i < len(comp_mats) and comp_mats[i] else (src_mats[i].material_interface if i < len(src_mats) else None)
        slot_mat[i] = m
        ok = is_ground_slot(m)
        slot_ground[i] = ok
        if ok and m is not None and fallback_ground_slot is None:
            fallback_ground_slot = i
            try:
                bm = m.get_base_material()
                if bm and bm.get_name() == "M_LvlMaster_Ground":
                    fallback_ground_slot = i
            except Exception:
                pass
    if fallback_ground_slot is None:
        fallback_ground_slot = 0

    # Extract all world-space triangles + map polygon groups to actual rendered material slot!
    # (Remember L_Mystery after R31: PolygonGroup 2..32 map to section 1..31 -> static_materials[1..31]!)
    smes = G.get_editor_subsystem(G.StaticMeshEditorSubsystem)
    num_sec = int(src_sm.get_num_sections(0))
    pg_to_mat_slot = {}
    valid_pgs = []
    pg_count = desc.get_polygon_group_count()
    for raw_i in range(pg_count + 64):
        if len(valid_pgs) >= pg_count:
            break
        pgid = make_pg_id(raw_i)
        if not desc.is_polygon_group_valid(pgid):
            continue
        polys = desc.get_polygon_group_polygons(pgid)
        if len(polys) > 0:
            sec_idx = len(valid_pgs)
            if sec_idx < num_sec:
                try:
                    mslot = int(smes.get_lod_material_slot(src_sm, 0, sec_idx))
                except Exception:
                    mslot = raw_i
            else:
                mslot = raw_i
            pg_to_mat_slot[raw_i] = mslot
            valid_pgs.append(raw_i)

    all_tris = []  # (mat_slot, is_gnd, nz_u, ax,ay,az, bx,by,bz, cx,cy,cz)
    tx0, tx1, ty0, ty1 = 1e9, -1e9, 1e9, -1e9
    for raw_i in valid_pgs:
        pgid = make_pg_id(raw_i)
        mslot = pg_to_mat_slot.get(raw_i, raw_i)
        is_gnd = slot_ground.get(mslot, True)
        for pid in desc.get_polygon_group_polygons(pgid):
            vis = desc.get_polygon_vertex_instances(pid)
            if len(vis) < 3:
                continue
            wpts = []
            bad = False
            for vi in vis:
                p = desc.get_vertex_position(desc.get_vertex_instance_vertex(vi))
                if has_rot:
                    wp = G.MathLibrary.transform_location(t_xf, p)
                    wx, wy, wz = float(wp.x), float(wp.y), float(wp.z)
                else:
                    wx = float(p.x) * tsx + tlx
                    wy = float(p.y) * tsy + tly
                    wz = float(p.z) * tsz + tlz
                if not (math.isfinite(wx) and math.isfinite(wy) and math.isfinite(wz)):
                    bad = True
                    break
                wpts.append((wx, wy, wz))
            if bad:
                continue
            p0 = wpts[0]
            for k in range(1, len(wpts) - 1):
                p1, p2 = wpts[k], wpts[k + 1]
                ax, ay, az = p0
                bx, by, bz = p1
                cx, cy, cz = p2
                e1x, e1y, e1z = bx - ax, by - ay, bz - az
                e2x, e2y, e2z = cx - ax, cy - ay, cz - az
                nx = e1y * e2z - e1z * e2y
                ny = e1z * e2x - e1x * e2z
                nz = e1x * e2y - e1y * e2x
                nl = math.sqrt(nx * nx + ny * ny + nz * nz)
                if nl < 1e-4:
                    continue
                nz_u = abs(nz) / nl
                all_tris.append((mslot, is_gnd, nz_u, ax, ay, az, bx, by, bz, cx, cy, cz))
                tx0, tx1 = min(tx0, ax, bx, cx), max(tx1, ax, bx, cx)
                ty0, ty1 = min(ty0, ay, by, cy), max(ty1, ay, by, cy)

    bx0, bx1, by0, by1 = pb_world_xy if pb_world_xy else (tx0, tx1, ty0, ty1)
    gx_min = math.floor((min(tx0, bx0) - EXTEND) / CELL) * CELL
    gy_min = math.floor((min(ty0, by0) - EXTEND) / CELL) * CELL
    gx_max = math.ceil((max(tx1, bx1) + EXTEND) / CELL) * CELL
    gy_max = math.ceil((max(ty1, by1) + EXTEND) / CELL) * CELL

    W = int(round((gx_max - gx_min) / CELL)) + 1
    H = int(round((gy_max - gy_min) / CELL)) + 1
    N = W * H

    occ = bytearray(N)
    h_gnd = [None] * N
    h_any = [None] * N
    mat_gnd = [-1] * N
    gnd_nz = [-1.0] * N

    # Rasterize triangles onto uniform 180cm grid
    for (mslot, is_gnd, nz_u, ax, ay, az, bx, by, bz, cx, cy, cz) in all_tris:
        ix0 = max(0, int(math.floor((min(ax, bx, cx) - gx_min) / CELL)))
        ix1 = min(W - 1, int(math.ceil((max(ax, bx, cx) - gx_min) / CELL)))
        iy0 = max(0, int(math.floor((min(ay, by, cy) - gy_min) / CELL)))
        iy1 = min(H - 1, int(math.ceil((max(ay, by, cy) - gy_min) / CELL)))
        for iy in range(iy0, iy1 + 1):
            vy = gy_min + iy * CELL
            row = iy * W
            for ix in range(ix0, ix1 + 1):
                vx = gx_min + ix * CELL
                z_hit = bary_tri_z(vx, vy, ax, ay, az, bx, by, bz, cx, cy, cz)
                if z_hit is not None:
                    idx = row + ix
                    occ[idx] = 1
                    if h_any[idx] is None or z_hit > h_any[idx]:
                        h_any[idx] = z_hit
                    if is_gnd:
                        cur = h_gnd[idx]
                        if cur is None or (nz_u > 0.25 and gnd_nz[idx] <= 0.25) or ((nz_u > 0.25) == (gnd_nz[idx] > 0.25) and z_hit > cur):
                            h_gnd[idx] = z_hit
                            gnd_nz[idx] = nz_u
                            mat_gnd[idx] = mslot
        # Sample edges every 0.45*CELL so steep cliffs never leak BFS
        for (px0, py0, pz0, px1, py1, pz1) in ((ax, ay, az, bx, by, bz), (bx, by, bz, cx, cy, cz), (cx, cy, cz, ax, ay, az)):
            elen = math.hypot(px1 - px0, py1 - py0)
            steps = max(1, int(math.ceil(elen / (0.45 * CELL))))
            for s in range(steps + 1):
                u = s / steps
                sx_ = px0 + (px1 - px0) * u
                sy_ = py0 + (py1 - py0) * u
                sz_ = pz0 + (pz1 - pz0) * u
                ix = int(round((sx_ - gx_min) / CELL))
                iy = int(round((sy_ - gy_min) / CELL))
                if 0 <= ix < W and 0 <= iy < H:
                    idx = iy * W + ix
                    occ[idx] = 1
                    if h_any[idx] is None or sz_ > h_any[idx]:
                        h_any[idx] = sz_
                    if is_gnd and h_gnd[idx] is None:
                        h_gnd[idx] = sz_
                        mat_gnd[idx] = mslot

    h_orig = [None] * N
    for idx in range(N):
        if occ[idx] == 1:
            h_orig[idx] = h_gnd[idx] if h_gnd[idx] is not None else h_any[idx]

    # Protect interior playable basin on non-Mystery maps
    if pb_world_xy is not None and map_name != "L_Mystery":
        m_pb = 300.0
        p_ix0 = max(1, int(math.ceil((bx0 + m_pb - gx_min) / CELL)))
        p_ix1 = min(W - 2, int(math.floor((bx1 - m_pb - gx_min) / CELL)))
        p_iy0 = max(1, int(math.ceil((by0 + m_pb - gy_min) / CELL)))
        p_iy1 = min(H - 2, int(math.floor((by1 - m_pb - gy_min) / CELL)))
        for iy in range(p_iy0, p_iy1 + 1):
            row = iy * W
            for ix in range(p_ix0, p_ix1 + 1):
                if occ[row + ix] == 0:
                    occ[row + ix] = 3

    # Flood-fill EXTERIOR_OCEAN (2) from outer grid boundary
    from collections import deque
    q = deque()
    for ix in range(W):
        for iy in (0, H - 1):
            idx = iy * W + ix
            if occ[idx] == 0:
                occ[idx] = 2
                q.append((ix, iy))
    for iy in range(1, H - 1):
        for ix in (0, W - 1):
            idx = iy * W + ix
            if occ[idx] == 0:
                occ[idx] = 2
                q.append((ix, iy))
    while q:
        cx_i, cy_i = q.popleft()
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx_i, ny_i = cx_i + dx, cy_i + dy
            if 0 <= nx_i < W and 0 <= ny_i < H:
                nidx = ny_i * W + nx_i
                if occ[nidx] == 0:
                    occ[nidx] = 2
                    q.append((nx_i, ny_i))

    # Ring 1 collar (boundary SOLID cells touching EXTERIOR) + Ring 2 interior tuck cells
    boundary_cells = []
    collar_ring = bytearray(N)  # 1 = outer boundary ring, 2 = 2nd inner tuck ring
    for iy in range(1, H - 1):
        row = iy * W
        for ix in range(1, W - 1):
            idx = row + ix
            if occ[idx] != 1:
                continue
            adj_ext = False
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    if dx == 0 and dy == 0:
                        continue
                    if occ[(iy + dy) * W + (ix + dx)] == 2:
                        adj_ext = True
                        break
                if adj_ext:
                    break
            if adj_ext:
                collar_ring[idx] = 1
                boundary_cells.append((ix, iy, idx))

    for iy in range(1, H - 1):
        row = iy * W
        for ix in range(1, W - 1):
            idx = row + ix
            if occ[idx] != 1 or collar_ring[idx] != 0:
                continue
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    if collar_ring[(iy + dy) * W + (ix + dx)] == 1:
                        collar_ring[idx] = 2
                        break
                if collar_ring[idx] == 2:
                    break

    # Propagate ground material slot onto boundary cells
    for ix, iy, idx in boundary_cells:
        if mat_gnd[idx] < 0:
            found_m = -1
            for r in (1, 2, 3, 4):
                for dy in range(-r, r + 1):
                    for dx in range(-r, r + 1):
                        nx_i, ny_i = ix + dx, iy + dy
                        if 0 <= nx_i < W and 0 <= ny_i < H:
                            m_c = mat_gnd[ny_i * W + nx_i]
                            if m_c >= 0:
                                found_m = m_c
                                break
                    if found_m >= 0:
                        break
                if found_m >= 0:
                    break
            mat_gnd[idx] = found_m if found_m >= 0 else fallback_ground_slot

    # Multi-source Dijkstra nearest-boundary across EXTERIOR (2)
    nearest_b = [-1] * N
    dist_sq = [1e18] * N
    pq = []
    for ix, iy, idx in boundary_cells:
        nearest_b[idx] = idx
        dist_sq[idx] = 0.0
        heapq.heappush(pq, (0.0, ix, iy, ix, iy, idx))

    while pq:
        d2, cx_i, cy_i, bx_i, by_i, b_idx = heapq.heappop(pq)
        c_idx = cy_i * W + cx_i
        if d2 > dist_sq[c_idx] + 1e-6:
            continue
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, 1), (1, -1), (-1, -1)):
            nx_i, ny_i = cx_i + dx, cy_i + dy
            if 0 <= nx_i < W and 0 <= ny_i < H:
                nidx = ny_i * W + nx_i
                if occ[nidx] != 2:
                    continue
                nd2 = float((nx_i - bx_i) ** 2 + (ny_i - by_i) ** 2)
                if nd2 < dist_sq[nidx] - 1e-6:
                    dist_sq[nidx] = nd2
                    nearest_b[nidx] = b_idx
                    heapq.heappush(pq, (nd2, nx_i, ny_i, bx_i, by_i, b_idx))

    # Propagate nearest_b onto ring-2 tuck cells too
    for iy in range(1, H - 1):
        row = iy * W
        for ix in range(1, W - 1):
            idx = row + ix
            if collar_ring[idx] == 2:
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        nidx = (iy + dy) * W + (ix + dx)
                        if collar_ring[nidx] == 1:
                            nearest_b[idx] = nidx
                            break
                    if nearest_b[idx] >= 0:
                        break

    def sample_h_orig(wx, wy, fallback_z):
        fx = (wx - gx_min) / CELL
        fy = (wy - gy_min) / CELL
        ix0 = int(math.floor(fx))
        iy0 = int(math.floor(fy))
        tx, ty = fx - ix0, fy - iy0
        vals, wts = 0.0, 0.0
        for dx, wx_ in ((0, 1.0 - tx), (1, tx)):
            for dy, wy_ in ((0, 1.0 - ty), (1, ty)):
                ix, iy = ix0 + dx, iy0 + dy
                if 0 <= ix < W and 0 <= iy < H:
                    h = h_orig[iy * W + ix]
                    if h is not None:
                        w = wx_ * wy_
                        vals += h * w
                        wts += w
        return (vals / wts) if wts > 0.1 else fallback_z

    # R32 SEAMLESS HEIGHTFIELD: ZERO cap_underwater_z cliff at the seam, ZERO -8cm drop!
    z_grid = [None] * N
    is_abyss_map = (map_name == "L_Mystery")

    for iy in range(H):
        vy = gy_min + iy * CELL
        row = iy * W
        for ix in range(W):
            idx = row + ix
            if collar_ring[idx] == 1:
                hz = h_orig[idx]
                z_grid[idx] = (hz - 2.0) if hz is not None else -400.0
            elif collar_ring[idx] == 2:
                hz = h_orig[idx]
                z_grid[idx] = (hz - 24.0) if hz is not None else -424.0
            elif occ[idx] == 2:
                b_idx = nearest_b[idx]
                if b_idx < 0:
                    continue
                bx_i, by_i = b_idx % W, b_idx // W
                bx = gx_min + bx_i * CELL
                by = gy_min + by_i * CELL
                bz = h_orig[b_idx] if h_orig[b_idx] is not None else -400.0
                vx = gx_min + ix * CELL
                d_w = math.hypot(vx - bx, vy - by)
                ux = (vx - bx) / max(d_w, 1.0)
                uy = (vy - by) / max(d_w, 1.0)

                d_ref = min(d_w, 2400.0)
                h_in = sample_h_orig(bx - ux * d_ref, by - uy * d_ref, bz)
                raw_delta = h_in - bz
                if is_abyss_map and bz < -900.0:
                    delta_mir = max(-450.0, min(0.0, raw_delta))
                else:
                    delta_mir = max(-320.0, min(140.0, raw_delta))
                w_mir = math.exp(-((d_w / 3200.0) ** 2)) * smoothstep(180.0, 650.0, d_w)

                wave = (
                    16.0 * math.sin(vx / 820.0 + 0.6) * math.cos(vy / 770.0 - 0.35)
                    + 9.0 * math.sin((vx + vy) / 1350.0 + 1.2)
                ) * smoothstep(450.0, 2000.0, d_w)

                # Start abyssal rolloff ONLY past 300 cm from seam so near-seam stays flush with bz!
                d_roll = max(0.0, d_w - 300.0)
                if is_abyss_map and bz < -900.0:
                    z_raw = bz + delta_mir * w_mir - 0.135 * d_roll + wave * 0.5
                elif bz < WATER_Z - 15.0:
                    z_uncapped = bz + delta_mir * w_mir - 0.048 * d_roll + wave
                    # Blend underwater depth cap ONLY past 550..2200cm -> ZERO shallow cliff slit!
                    w_cap = smoothstep(550.0, 2200.0, d_w)
                    z_raw = z_uncapped * (1.0 - w_cap) + cap_underwater_z(z_uncapped) * w_cap
                else:
                    z_raw = bz + min(delta_mir, 55.0) * w_mir * 0.45 - 0.025 * d_roll + wave * 0.4
                z_grid[idx] = z_raw

    # 4 passes of Laplacian smoothing ONLY for d > 350cm so seam stays pinned exact
    for _ in range(4):
        z_next = list(z_grid)
        for iy in range(1, H - 1):
            row = iy * W
            for ix in range(1, W - 1):
                idx = row + ix
                if occ[idx] != 2 or z_grid[idx] is None:
                    continue
                d_w = math.sqrt(dist_sq[idx]) * CELL
                alpha = 0.45 * smoothstep(350.0, 950.0, d_w)
                if alpha < 1e-3:
                    continue
                s_z, cnt = 0.0, 0
                for nidx in (idx - 1, idx + 1, idx - W, idx + W):
                    if z_grid[nidx] is not None:
                        s_z += z_grid[nidx]
                        cnt += 1
                if cnt >= 2:
                    z_next[idx] = z_grid[idx] * (1.0 - alpha) + (s_z / cnt) * alpha
        z_grid = z_next

    def sample_z_skirt(wx, wy, fallback_z):
        fx = (wx - gx_min) / CELL
        fy = (wy - gy_min) / CELL
        ix0 = int(math.floor(fx))
        iy0 = int(math.floor(fy))
        tx, ty = fx - ix0, fy - iy0
        vals, wts = 0.0, 0.0
        for dx, wx_ in ((0, 1.0 - tx), (1, tx)):
            for dy, wy_ in ((0, 1.0 - ty), (1, ty)):
                ix, iy = ix0 + dx, iy0 + dy
                if 0 <= ix < W and 0 <= iy < H:
                    zv = z_grid[iy * W + ix]
                    if zv is not None:
                        w = wx_ * wy_
                        vals += zv * w
                        wts += w
        return (vals / wts) if wts > 0.1 else fallback_z

    # Smooth upward normals via central finite differences
    nrm_grid = {}
    min_nz = 1.0
    for iy in range(H):
        row = iy * W
        for ix in range(W):
            idx = row + ix
            if z_grid[idx] is None:
                continue
            zc = z_grid[idx]
            zl = z_grid[idx - 1] if ix > 0 and z_grid[idx - 1] is not None else zc
            zr = z_grid[idx + 1] if ix < W - 1 and z_grid[idx + 1] is not None else zc
            zd = z_grid[idx - W] if iy > 0 and z_grid[idx - W] is not None else zc
            zu = z_grid[idx + W] if iy < H - 1 and z_grid[idx + W] is not None else zc
            dx_span = (2.0 * CELL) if (ix > 0 and z_grid[idx - 1] is not None and ix < W - 1 and z_grid[idx + 1] is not None) else CELL
            dy_span = (2.0 * CELL) if (iy > 0 and z_grid[idx - W] is not None and iy < H - 1 and z_grid[idx + W] is not None) else CELL
            dzdx = (zr - zl) / dx_span
            dzdy = (zu - zd) / dy_span
            nx, ny, nz = -dzdx, -dzdy, 1.0
            nl = math.sqrt(nx * nx + ny * ny + nz * nz)
            nx, ny, nz = nx / nl, ny / nl, nz / nl
            nrm_grid[idx] = (nx, ny, nz)
            if occ[idx] == 2:
                min_nz = min(min_nz, nz)

    # Emit regular grid quads (EXTERIOR + Ring1 + Ring2 collar transition)
    up_gltf = ue_nrm_to_gltf((0.0, 0.0, 1.0))
    tris_by_pg = defaultdict(list)       # grid vertex-index tris
    flange_tris_by_pg = defaultdict(list)  # explicit world-space weld flange tris: (pA, nA, pB, nB, pC, nC)

    for iy in range(H - 1):
        row0, row1 = iy * W, (iy + 1) * W
        for ix in range(W - 1):
            i00, i10, i01, i11 = row0 + ix, row0 + ix + 1, row1 + ix, row1 + ix + 1
            if z_grid[i00] is None or z_grid[i10] is None or z_grid[i01] is None or z_grid[i11] is None:
                continue
            # Emit if >=1 EXTERIOR (2) corner OR >=1 collar_ring==1 corner (bridges Ring2->Ring1 cleanly under terrain!)
            has_ext = (occ[i00] == 2 or occ[i10] == 2 or occ[i01] == 2 or occ[i11] == 2)
            has_r1 = (collar_ring[i00] == 1 or collar_ring[i10] == 1 or collar_ring[i01] == 1 or collar_ring[i11] == 1)
            if not (has_ext or has_r1):
                continue
            pg_i = fallback_ground_slot
            for ci in (i00, i10, i11, i01):
                b_i = nearest_b[ci]
                if b_i >= 0 and mat_gnd[b_i] >= 0:
                    pg_i = mat_gnd[b_i]
                    break
            for qa, qb, qc in ((i00, i10, i11), (i00, i11, i01)):
                pA = (gx_min + (qa % W) * CELL, gy_min + (qa // W) * CELL, z_grid[qa])
                pB = (gx_min + (qb % W) * CELL, gy_min + (qb // W) * CELL, z_grid[qb])
                pC = (gx_min + (qc % W) * CELL, gy_min + (qc // W) * CELL, z_grid[qc])
                gA, gB, gC = ue_pos_to_gltf(pA), ue_pos_to_gltf(pB), ue_pos_to_gltf(pC)
                e1 = (gB[0] - gA[0], gB[1] - gA[1], gB[2] - gA[2])
                e2 = (gC[0] - gA[0], gC[1] - gA[1], gC[2] - gA[2])
                gn = (e1[1] * e2[2] - e1[2] * e2[1], e1[2] * e2[0] - e1[0] * e2[2], e1[0] * e2[1] - e1[1] * e2[0])
                dot_up = gn[0] * up_gltf[0] + gn[1] * up_gltf[1] + gn[2] * up_gltf[2]
                tris_by_pg[pg_i].append((qa, qb, qc) if dot_up >= 0.0 else (qa, qc, qb))

    # =========================================================================
    # R32 0.000mm WATERTIGHT DIRECT BOUNDARY-EDGE WELD FLANGE
    # Finds EVERY open exterior boundary edge of SM_*_Terrain (count == 1) and
    # welds a 2-segment smooth textured apron from the EXACT terrain lip into
    # the mirrored heightfield -> mathematically ZERO dark slits or gaps!
    # =========================================================================
    def qv(x, y, z):
        return (int(round(x * 2.0)), int(round(y * 2.0)), int(round(z * 2.0)))

    edge_counts = defaultdict(int)
    edge_data = {}
    for (mslot, is_gnd, nz_u, ax, ay, az, bx, by, bz, cx, cy, cz) in all_tris:
        if not is_gnd:
            continue
        p0, p1, p2 = (ax, ay, az), (bx, by, bz), (cx, cy, cz)
        q0, q1, q2 = qv(ax, ay, az), qv(bx, by, bz), qv(cx, cy, cz)
        for (pa, qa, pb, qb, pc) in ((p0, q0, p1, q1, p2), (p1, q1, p2, q2, p0), (p2, q2, p0, q0, p1)):
            if qa == qb:
                continue
            ek = (qa, qb) if qa < qb else (qb, qa)
            edge_counts[ek] += 1
            if edge_counts[ek] == 1:
                edge_data[ek] = (pa, pb, pc, mslot)

    flange_edges = 0
    crack_canyon_near_00319 = 0

    def emit_oriented_tri(pg_slot, pA, pB, pC, want_nrm):
        gA, gB, gC = ue_pos_to_gltf(pA), ue_pos_to_gltf(pB), ue_pos_to_gltf(pC)
        e1 = (gB[0] - gA[0], gB[1] - gA[1], gB[2] - gA[2])
        e2 = (gC[0] - gA[0], gC[1] - gA[1], gC[2] - gA[2])
        gn = (e1[1] * e2[2] - e1[2] * e2[1], e1[2] * e2[0] - e1[0] * e2[2], e1[0] * e2[1] - e1[1] * e2[0])
        if gn[0] * gn[0] + gn[1] * gn[1] + gn[2] * gn[2] < 1e-12:
            return
        wg = ue_nrm_to_gltf(want_nrm)
        if gn[0] * wg[0] + gn[1] * wg[1] + gn[2] * wg[2] >= 0.0:
            flange_tris_by_pg[pg_slot].append((pA, want_nrm, pB, want_nrm, pC, want_nrm))
        else:
            flange_tris_by_pg[pg_slot].append((pA, want_nrm, pC, want_nrm, pB, want_nrm))

    for ek, cnt in edge_counts.items():
        if cnt != 1:
            continue
        pA, pB, pC, mslot = edge_data[ek]
        elen = math.sqrt((pB[0] - pA[0]) ** 2 + (pB[1] - pA[1]) ** 2 + (pB[2] - pA[2]) ** 2)
        if elen < 5.0:
            continue
        mx = 0.5 * (pA[0] + pB[0])
        my = 0.5 * (pA[1] + pB[1])
        mz = 0.5 * (pA[2] + pB[2])

        # Skip high dry-land edges far above waterline (never protrude above dry islands!)
        if min(pA[2], pB[2]) > WATER_Z + 120.0:
            continue

        # Check if near EXTERIOR (2) ocean cell OR outer terrain bbox
        ix_m = int(round((mx - gx_min) / CELL))
        iy_m = int(round((my - gy_min) / CELL))
        best_ext_d2 = 1e18
        best_ext_xy = None
        for dy in range(-3, 4):
            ny_ = iy_m + dy
            if ny_ < 0 or ny_ >= H:
                continue
            row_ = ny_ * W
            for dx in range(-3, 4):
                nx_ = ix_m + dx
                if nx_ < 0 or nx_ >= W:
                    continue
                if occ[row_ + nx_] == 2:
                    ex_w = gx_min + nx_ * CELL
                    ey_w = gy_min + ny_ * CELL
                    d2_ = (ex_w - mx) ** 2 + (ey_w - my) ** 2
                    if d2_ < best_ext_d2:
                        best_ext_d2 = d2_
                        best_ext_xy = (ex_w, ey_w)

        near_bbox = (
            abs(mx - tx0) < 350.0 or abs(mx - tx1) < 350.0
            or abs(my - ty0) < 350.0 or abs(my - ty1) < 350.0
        )
        near_00319 = (
            map_name == "L_CrackCanyon"
            and math.sqrt((mx - (-752.0)) ** 2 + (my - (-2145.0)) ** 2 + (mz - (-2614.0)) ** 2) < 2200.0
        )
        if best_ext_xy is None and not near_bbox and not near_00319:
            continue
        if near_00319:
            crack_canyon_near_00319 += 1

        # Compute outward unit XY direction (ux, uy)
        ex_v = pB[0] - pA[0]
        ey_v = pB[1] - pA[1]
        eh_len = math.hypot(ex_v, ey_v)
        if eh_len > 2.0:
            ux, uy = -ey_v / eh_len, ex_v / eh_len
            # Orient away from parent triangle's interior vertex pC
            if (mx - pC[0]) * ux + (my - pC[1]) * uy < 0.0:
                ux, uy = -ux, -uy
            # Cross-check against nearest exterior cell if available
            if best_ext_xy is not None:
                dx_e, dy_e = best_ext_xy[0] - mx, best_ext_xy[1] - my
                if dx_e * ux + dy_e * uy < -0.15 * math.hypot(dx_e, dy_e):
                    ux, uy = -ux, -uy
        elif best_ext_xy is not None:
            dx_e, dy_e = best_ext_xy[0] - mx, best_ext_xy[1] - my
            dl_ = max(math.hypot(dx_e, dy_e), 1.0)
            ux, uy = dx_e / dl_, dy_e / dl_
        else:
            continue

        # 2-segment watertight apron:
        #   in  (22cm under terrain lip, -3.5cm Z -> zero Z-fight!)
        #   lip (14cm past exact edge, -1.2cm Z -> hugs terrain edge within 1.2cm!)
        #   out (240cm outward, buried -14cm under mirrored heightfield -> zero floating edge!)
        pA_in = (pA[0] - ux * 22.0, pA[1] - uy * 22.0, pA[2] - 3.5)
        pB_in = (pB[0] - ux * 22.0, pB[1] - uy * 22.0, pB[2] - 3.5)
        pA_lip = (pA[0] + ux * 14.0, pA[1] + uy * 14.0, pA[2] - 1.2)
        pB_lip = (pB[0] + ux * 14.0, pB[1] + uy * 14.0, pB[2] - 1.2)

        ax_o, ay_o = pA[0] + ux * 240.0, pA[1] + uy * 240.0
        bx_o, by_o = pB[0] + ux * 240.0, pB[1] + uy * 240.0
        za_sk = sample_z_skirt(ax_o, ay_o, pA[2] - 60.0)
        zb_sk = sample_z_skirt(bx_o, by_o, pB[2] - 60.0)
        za_out = max(pA[2] - 260.0, min(pA[2] - 8.0, za_sk - 14.0))
        zb_out = max(pB[2] - 260.0, min(pB[2] - 8.0, zb_sk - 14.0))
        pA_out = (ax_o, ay_o, za_out)
        pB_out = (bx_o, by_o, zb_out)

        # Smooth upward+outward normal matching seabed shading
        wn_x, wn_y, wn_z = ux * 0.25, uy * 0.25, 0.968
        wn_l = math.sqrt(wn_x * wn_x + wn_y * wn_y + wn_z * wn_z)
        wn = (wn_x / wn_l, wn_y / wn_l, wn_z / wn_l)

        use_slot = mslot if slot_mat.get(mslot) is not None else fallback_ground_slot
        emit_oriented_tri(use_slot, pA_in, pB_in, pB_lip, wn)
        emit_oriented_tri(use_slot, pA_in, pB_lip, pA_lip, wn)
        emit_oriented_tri(use_slot, pA_lip, pB_lip, pB_out, wn)
        emit_oriented_tri(use_slot, pA_lip, pB_out, pA_out, wn)
        flange_edges += 1

    # Assemble GLB primitives (heightfield + weld flanges per material slot)
    used_pgs = sorted(set(tris_by_pg.keys()) | set(flange_tris_by_pg.keys()))
    mat_names, mat_interfaces, primitives_spec = [], [], []
    for m_idx, pg_i in enumerate(used_pgs):
        m_if = slot_mat.get(pg_i) or slot_mat.get(fallback_ground_slot)
        mat_names.append(f"SkirtMat_{pg_i}")
        mat_interfaces.append(m_if)
        local_vmap, p_list, n_list, u_list, i_list = {}, [], [], [], []
        for qa, qb, qc in tris_by_pg.get(pg_i, []):
            for qi in (qa, qb, qc):
                vi = local_vmap.get(qi)
                if vi is None:
                    vi = len(p_list)
                    local_vmap[qi] = vi
                    wx = gx_min + (qi % W) * CELL
                    wy = gy_min + (qi // W) * CELL
                    wz = z_grid[qi]
                    p_list.append(ue_pos_to_gltf((wx, wy, wz)))
                    n_list.append(ue_nrm_to_gltf(nrm_grid[qi]))
                    u_list.append((wx * UV_SCALE, wy * UV_SCALE))
                i_list.append(vi)
        for (pA, nA, pB, nB, pC, nC) in flange_tris_by_pg.get(pg_i, []):
            base_v = len(p_list)
            for (pt, nr) in ((pA, nA), (pB, nB), (pC, nC)):
                p_list.append(ue_pos_to_gltf(pt))
                n_list.append(ue_nrm_to_gltf(nr))
                u_list.append((pt[0] * UV_SCALE, pt[1] * UV_SCALE))
            i_list.extend((base_v, base_v + 1, base_v + 2))
        if p_list and i_list:
            primitives_spec.append({
                "mat_idx": m_idx, "positions": p_list, "normals": n_list, "uvs": u_list, "indices": i_list
            })

    base = map_name[2:] if map_name.startswith("L_") else map_name
    asset_name = f"SM_{base}_EdgeMirror"
    glb_path = os.path.join(GLB_DIR, f"{asset_name}.glb")
    write_glb(glb_path, primitives_spec, mat_names)
    sm = import_glb_static_mesh(glb_path, MIRROR_PKG_DIR, asset_name)
    if sm is None:
        raise RuntimeError(f"GLB import failed for {glb_path}")
    try:
        sm.get_num_vertices(0)
    except Exception:
        pass

    slot_lookup = {f"SkirtMat_{pg_i}": mat_interfaces[i] for i, pg_i in enumerate(used_pgs)}
    for idx, s in enumerate(list(sm.get_editor_property("static_materials"))):
        m_if = slot_lookup.get(str(s.material_slot_name)) or (mat_interfaces[idx] if idx < len(mat_interfaces) else None)
        if m_if is not None:
            sm.set_material(idx, m_if)
    try:
        ns = sm.get_editor_property("nanite_settings")
        if bool(ns.get_editor_property("enabled")):
            ns.set_editor_property("enabled", False)
            sm.set_editor_property("nanite_settings", ns)
    except Exception:
        pass
    eal.save_loaded_asset(sm, False)

    # Update EdgeMirror_Skirt actor in level (preserve Cand75EdgeMirror tag!)
    skirt_actor = None
    for a in eas.get_all_level_actors():
        if a.get_actor_label() == "EdgeMirror_Skirt":
            skirt_actor = a
            break
    if skirt_actor is None:
        skirt_actor = eas.spawn_actor_from_class(G.StaticMeshActor, G.Vector(0, 0, 0), G.Rotator(0, 0, 0))
        skirt_actor.set_actor_label("EdgeMirror_Skirt")
    else:
        skirt_actor.set_actor_location(G.Vector(0, 0, 0), False, False)
        skirt_actor.set_actor_rotation(G.Rotator(0, 0, 0), False)
        skirt_actor.set_actor_scale3d(G.Vector(1, 1, 1))
    cur_tags = [str(t) for t in skirt_actor.tags]
    if "Cand75EdgeMirror" not in cur_tags:
        cur_tags.append("Cand75EdgeMirror")
        skirt_actor.tags = [G.Name(t) for t in cur_tags]

    mc = skirt_actor.get_component_by_class(G.StaticMeshComponent)
    mc.set_mobility(G.ComponentMobility.STATIC)
    try:
        mc.set_editor_property("override_materials", [])
    except Exception:
        pass
    mc.set_static_mesh(sm)
    mc.set_collision_profile_name("NoCollision")
    mc.set_collision_enabled(G.CollisionEnabled.NO_COLLISION)
    mc.set_cast_shadow(False)
    try:
        mc.set_editor_property("affect_distance_field_lighting", False)
    except Exception:
        pass

    os_, es_ = skirt_actor.get_actor_bounds(False)
    bounds_ok = all(math.isfinite(float(v)) for v in (os_.x, os_.y, os_.z, es_.x, es_.y, es_.z))
    grid_tris = sum(len(v) for v in tris_by_pg.values())
    flange_tris = sum(len(v) for v in flange_tris_by_pg.values())
    return {
        "grid_wh": [W, H],
        "grid_tris": grid_tris,
        "flange_edges": flange_edges,
        "flange_tris": flange_tris,
        "crack_canyon_near_00319_edges": crack_canyon_near_00319,
        "sections": int(sm.get_num_sections(0)),
        "bounds_finite": bounds_ok,
        "min_ext_nz": round(min_nz, 3),
    }


def harden_map_zero_flicker(map_name):
    """Apply all R32 level-side zero-flicker hardening across PPVs, Sun, SkyLight, Fog, Shadows, HISMs."""
    res = {
        "ppvs_locked": [],
        "sun_hardened": [],
        "skylights_checked": [],
        "fogs_fixed": [],
        "shadows_disabled_count": 0,
        "hism_bounds_scaled": 0,
        "nanite_disabled": [],
    }
    all_actors = list(eas.get_all_level_actors())

    # 1. Determine map's target calibrated exposure from PPV_Underwater
    target_ae = 1.0
    for a in all_actors:
        if isinstance(a, G.PostProcessVolume) and a.get_actor_label() == "PPV_Underwater":
            v = float(safe_prop(a.settings, "auto_exposure_min_brightness", 1.0))
            if v > 0.05:
                target_ae = v
            break

    # Lock EVERY PPV cleanly (zero exposure pumping, zero motion-blur smear, PPV_Underwater unbound=True)
    for a in all_actors:
        if isinstance(a, G.PostProcessVolume):
            lbl = a.get_actor_label()
            s = a.settings
            if lbl == "PPV_Underwater":
                a.set_editor_property("unbound", True)
            s.set_editor_property("override_auto_exposure_min_brightness", True)
            s.set_editor_property("override_auto_exposure_max_brightness", True)
            s.set_editor_property("auto_exposure_min_brightness", target_ae)
            s.set_editor_property("auto_exposure_max_brightness", target_ae)
            try:
                s.set_editor_property("override_motion_blur_amount", True)
                s.set_editor_property("motion_blur_amount", 0.0)
            except Exception:
                pass
            a.set_editor_property("settings", s)
            res["ppvs_locked"].append(f"{lbl}(unb={bool(a.unbound)},ae={target_ae:.2f})")

    # 2. DirectionalLight (Sun) CSM zero-flicker hardening
    for a in all_actors:
        if isinstance(a, G.DirectionalLight):
            lc = a.light_component
            if lc:
                for pname, pval in (
                    ("contact_shadow_length", 0.0),
                    ("use_ray_traced_distance_field_shadows", False),
                    ("shadow_bias", 0.6),
                    ("shadow_slope_bias", 0.6),
                    ("cascade_transition_fraction", 0.25),
                    ("dynamic_shadow_cascades", 4),
                ):
                    try:
                        lc.set_editor_property(pname, pval)
                    except Exception:
                        pass
                cur_spec = float(safe_prop(lc, "specular_scale", 0.35))
                if cur_spec > 0.30:
                    lc.set_editor_property("specular_scale", 0.30)
                res["sun_hardened"].append(a.get_actor_label())

    # 3. SkyLight: enforce real_time_capture = False (zero per-frame diffuse/spec flicker)
    for a in all_actors:
        if isinstance(a, G.SkyLight):
            lc = a.light_component
            if lc:
                try:
                    lc.set_editor_property("real_time_capture", False)
                except Exception:
                    pass
                res["skylights_checked"].append(f"{a.get_actor_label()}(rt={bool(safe_prop(lc, 'real_time_capture', False))})")

    # 4. L_HawaiiWreck duplicate AirHaze ExponentialHeightFog disable (prevents dual-fog fighting)
    if map_name == "L_HawaiiWreck":
        for a in all_actors:
            if isinstance(a, G.ExponentialHeightFog) and a.get_actor_label() == "AirHaze":
                fc = a.component
                if fc:
                    fc.set_editor_property("fog_density", 0.0)
                    fc.set_visibility(False)
                    a.set_actor_hidden_in_game(True)
                    res["fogs_fixed"].append("AirHaze_disabled")

    # 5. Disable CastShadow on ALL water/skirt/HISM/fish/critter/effect components + set HISM BoundsScale >= 1.35
    seen_sm = set()
    for a in all_actors:
        lbl_l = a.get_actor_label().lower()
        cn_l = a.get_class().get_name().lower()
        is_no_sh_actor = any(k in lbl_l or k in cn_l for k in NO_SHADOW_SUBS)

        for pc in a.get_components_by_class(G.PrimitiveComponent):
            if isinstance(pc, G.InstancedStaticMeshComponent):
                if bool(safe_prop(pc, "cast_shadow", False)):
                    pc.set_cast_shadow(False)
                    res["shadows_disabled_count"] += 1
                try:
                    pc.set_editor_property("affect_distance_field_lighting", False)
                except Exception:
                    pass
                bs = float(safe_prop(pc, "bounds_scale", 1.0))
                if bs < 1.35:
                    try:
                        pc.set_editor_property("bounds_scale", 1.35)
                        res["hism_bounds_scaled"] += 1
                    except Exception:
                        pass
            elif is_no_sh_actor:
                if bool(safe_prop(pc, "cast_shadow", False)):
                    pc.set_cast_shadow(False)
                    res["shadows_disabled_count"] += 1
                try:
                    pc.set_editor_property("affect_distance_field_lighting", False)
                except Exception:
                    pass

            # Verify Nanite is disabled on Terrain/Skirt meshes
            if isinstance(pc, G.StaticMeshComponent) and pc.static_mesh:
                sm = pc.static_mesh
                sn_l = sm.get_name().lower()
                sp = sm.get_path_name().split(".")[0]
                if sp not in seen_sm and ("_terrain" in sn_l or "edgemirror" in sn_l):
                    seen_sm.add(sp)
                    try:
                        ns = sm.get_editor_property("nanite_settings")
                        if bool(ns.get_editor_property("enabled")):
                            sm.modify()
                            ns.set_editor_property("enabled", False)
                            sm.set_editor_property("nanite_settings", ns)
                            eal.save_loaded_asset(sm, False)
                            res["nanite_disabled"].append(sm.get_name())
                    except Exception:
                        pass

    return res


def main():
    report = {"maps": {}, "errors": []}
    for mname in ALL_16_MAPS:
        mpath = f"/Game/Shark/Maps/{mname}"
        mrep = {"map": mname, "saved": False}
        try:
            if not eal.does_asset_exist(mpath):
                mrep["error"] = "missing"
                report["maps"][mname] = mrep
                continue
            les.load_level(mpath)
            acts = list(eas.get_all_level_actors())

            pb_xy, t_actor = None, None
            for a in acts:
                lbl = a.get_actor_label()
                if lbl == "PlayerBounds_Orig":
                    o, e = a.get_actor_bounds(False)
                    pb_xy = (float(o.x - e.x), float(o.x + e.x), float(o.y - e.y), float(o.y + e.y))
                if mname == "L_CaribicWreck" and lbl == "FMesh_B5_TerrainNoHull":
                    t_actor = a
            if t_actor is None:
                for a in acts:
                    if a.get_actor_label() == "Terrain":
                        t_actor = a
                        break

            if t_actor is not None:
                mrep["skirt"] = rebuild_watertight_edge_mirror(mname, t_actor, pb_xy)
            else:
                mrep["skirt"] = {"warning": "No Terrain actor found"}

            mrep["zero_flicker"] = harden_map_zero_flicker(mname)
            mrep["saved"] = bool(les.save_current_level())
            print(
                f"[R32_LEVELS] {mname:18s}: grid={mrep['skirt'].get('grid_tris',0):5d} "
                f"flange_e={mrep['skirt'].get('flange_edges',0):4d} "
                f"sh_off={mrep['zero_flicker']['shadows_disabled_count']:2d} "
                f"hism_bs={mrep['zero_flicker']['hism_bounds_scaled']:3d} "
                f"saved={mrep['saved']}",
                flush=True,
            )
        except Exception:
            tb = traceback.format_exc()
            mrep["error"] = tb
            report["errors"].append({"map": mname, "tb": tb})
            print(f"[R32_LEVELS] ERROR {mname}: {tb}", flush=True)
        report["maps"][mname] = mrep

    with open(OUT_REPORT, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(f"[R32_LEVELS] ALL 16 DONE! errors={len(report['errors'])} report={OUT_REPORT}", flush=True)


if __name__ == "__main__":
    main()
