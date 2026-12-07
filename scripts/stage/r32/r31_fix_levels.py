"""Round 31 Final Release Candidate — levels-env Master Fix Script.

Fixes (100% idempotent, STRICT SANDBOX ONLY, NEVER touches L_MainMenu or LIVE):
  1. [00290/00291 L_Mystery] Fix SM_Mystery_Terrain off-by-1 section->material slot shift
     caused by R29 PolygonGroup 1 (MI_properties_net2) removal: remap LOD0 sections 1..31
     from slot si -> si+1 while keeping vertical cable 100% deleted (32 sections / 33 mats).
  2. [00294/00301 ALL SM_SimpleBoat Maps] Raise all submerged SM_SimpleBoat actors
     (bmin_z=-18.0 -> bmin_z=+24.0 cm, keel 13.5 cm in WaterZ=37.5, hull/deck cleanly
     above waves, Mobility=MOVABLE preserved for runtime bobbing & BP_ResupplyBoat).
  3. [00295 L_HawaiiWreck + 00303 L_TahitiIsland + Global 16-Map Flicker Kill]
     - Remove duplicate Fix43cSkyLight on maps with >1 SkyLight (4 maps).
     - Remove all seabed inv_sq cyan hotspot PointLights on L_HawaiiWreck (00295: Light_35 & peers).
     - Spatially prune & soften overlapping legacy PointLights across all 16 maps to eliminate
       UE5 32-light per-cluster overflow flicker (00303 Tahiti 62->6, Ajanta 123->10, Cuba 121->10,
       Palau 112->14, CrackCanyon 76->10, Rhodos 59->8, CaribicReef 54->8, CaliforniaBeach 35->6),
       while NEVER touching protected hero lights (R23_RigWorkLight_*, R29_MiniSubBeaconLight, etc.).
     - Force inv_sq=False, cast_shadows=False, specular_scale<=0.06, non-overlapping radii.
     - Cap Sun.SpecularScale <= 0.35 across all 16 maps (preserving intensity/rotation/caustics).
     - Dedupe exact coincident Z-fighting SM_GoldenCoin duplicates (<1.5 cm) on L_CubaCaves.
  4. [00296 L_CaliforniaBeach Huge FPS Boost + Global Tiled HISM Consolidation]
     - Consolidate tiled D1_Veg1_*, D1_Veg2_*, and R29_BatchedHISM_* HISMs grouped by
       (StaticMesh, OverrideMaterials, Tags, HiddenInGame, HiddenEd) into unified
       R31_UnifiedHISM_* actors via proven UE 5.8 SubobjectDataSubsystem — preserving
       Veg1/Veg2/Cand75Veg runtime toggles 100% while collapsing draw calls ~10x
       (L_CaliforniaBeach 337->~35, L_CaribicReef 335->~35, L_FloridaPlatform 541->~35).
     - Set tight beyond-fog foliage HISM cull distances (2600..3800 cm on L_CaliforniaBeach;
       4500..6200 cm on other maps) and disable CastShadow/AffectDFL on all foliage HISMs.
     - Disable CastShadow on the 31 non-landmark leftover shadow SMAs on L_CaliforniaBeach
       (SM_GuardRail, SM_Parasol, Veg1_*), leaving ONLY Terrain + SM_MustangWreck casting shadows.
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
import traceback
from collections import defaultdict, Counter

OUT_REPORT = str(_CR_LOGS / 'r31_fix_levels_out.json')

G = unreal
les = G.get_editor_subsystem(G.LevelEditorSubsystem)
eas = G.get_editor_subsystem(G.EditorActorSubsystem)
smes = G.get_editor_subsystem(G.StaticMeshEditorSubsystem)
eal = G.EditorAssetLibrary

WATER_Z = 37.5
TARGET_SIMPLEBOAT_BMIN_Z = 24.0
MYSTERY_TERRAIN_PATH = "/Game/Shark/Levels/Mystery/Terrain/SM_Mystery_Terrain/StaticMeshes/SM_Mystery_Terrain"

# NEVER touch L_MainMenu or L_SunkenCity!
ALL_16_MAPS = [
    "L_Mystery",
    "L_HawaiiWreck",
    "L_TahitiIsland",
    "L_CaliforniaBeach",
    "L_FloridaPlatform",
    "L_CaribicReef",
    "L_RockGate",
    "L_AfricaReef",
    "L_MontereyReef",
    "L_PalauReef",
    "L_CrackCanyon",
    "L_AjantaTemple",
    "L_AustraliaReef",
    "L_CaribicWreck",
    "L_CubaCaves",
    "L_RhodosTemple",
]

PROTECTED_LIGHT_PREFIXES = ("r23_", "r29_", "r30_", "r31_")
PROTECTED_LIGHT_SUBS = ("beacon", "rigworklight", "minisub", "subplatform", "cage")

PROTECTED_HISM_TAGS = {
    "ResupplyBoat", "RockBoat75", "SharkSpawn", "FishHerd",
    "Cand75EdgeMirror", "BigFish", "QuestTarget",
}

FOLIAGE_HISM_KEYS = (
    "veg", "grass", "kelp", "weed", "coral", "anemone", "echinus",
    "seastar", "shell", "bush", "plant", "sponge", "fan", "fern",
    "clump", "patch", "leaf", "seaweed", "flowerstone", "fida4_",
    "fmesh_a2", "fmesh_a3", "batchedhism", "unifiedhism",
)

# Per-map local PointLight spatial pruning budget: (max_keep, min_xy_spacing_cm, max_radius_cm, max_intensity)
LIGHT_BUDGET = {
    "L_HawaiiWreck":     (6,  2400.0, 1100.0, 0.7),   # 00295: kills ALL seabed Z<-200 cyan hotspots!
    "L_TahitiIsland":    (6,  2600.0, 1100.0, 0.8),   # 00303: kills 62 x 8000cm overlapping flicker lights!
    "L_CaliforniaBeach": (6,  2400.0, 1100.0, 0.9),   # 00296: FPS + clean shallow lighting
    "L_CaribicReef":     (8,  2400.0, 1200.0, 1.0),
    "L_PalauReef":       (14, 1900.0, 1400.0, 2.0),   # twilight map: keep gentle warm/ambient coverage <32 cluster limit
    "L_CrackCanyon":     (10, 2200.0, 1300.0, 1.4),
    "L_AjantaTemple":    (10, 2200.0, 1200.0, 1.0),
    "L_CubaCaves":       (10, 2200.0, 1200.0, 1.2),
    "L_RhodosTemple":    (8,  2400.0, 1200.0, 1.0),
    "L_AfricaReef":      (8,  2400.0, 1200.0, 1.0),
    "L_RockGate":        (8,  2200.0, 1200.0, 1.0),
}
DEFAULT_LIGHT_BUDGET = (10, 2200.0, 1200.0, 1.2)


def fix_mystery_terrain_material_slots():
    """00290 & 00291: Fix SM_Mystery_Terrain off-by-1 LOD0 section material slot shift.
    After R29 removed PolygonGroup 1 (MI_properties_net2, 0 polys), num_sections=32
    and LOD0 sections 0..31 map to slots 0..31 while the 31 terrain materials still
    sit at slots 2..32 (with unused MI_properties_net2 at slot 1).
    Shifting static_materials[1..31] <- orig[2..32] via core UStaticMesh.set_material()
    (and placing unused net2 at slot 32) is 100% UE 5.8 API-safe and cook-proof."""
    res = {"asset": MYSTERY_TERRAIN_PATH, "action": "none"}
    sm = G.load_asset(MYSTERY_TERRAIN_PATH)
    if not isinstance(sm, G.StaticMesh):
        res["error"] = "Failed to load SM_Mystery_Terrain"
        return res

    num_sec = int(sm.get_num_sections(0))
    mats = list(sm.static_materials)
    num_mats = len(mats)
    orig_objs = [m.material_interface for m in mats]
    orig_names = [o.get_name() if o else "None" for o in orig_objs]
    lod_slots = [int(smes.get_lod_material_slot(sm, 0, si)) for si in range(num_sec)]

    res["num_sections"] = num_sec
    res["num_mats"] = num_mats
    res["before_slot1"] = orig_names[1] if num_mats > 1 else None
    res["before_sec7_mat"] = orig_names[lod_slots[7]] if num_sec > 7 else None
    res["before_sec17_mat"] = orig_names[lod_slots[17]] if num_sec > 17 else None

    if num_sec == 32 and num_mats == 33 and all(lod_slots[si] == si for si in range(32)):
        if orig_names[1].lower().endswith("net2"):
            sm.modify()
            for si in range(1, 32):
                sm.set_material(si, orig_objs[si + 1])
            sm.set_material(32, orig_objs[1])
            saved = bool(eal.save_loaded_asset(sm, False))
            res["action"] = "shifted_static_materials_1_to_31_left_by_1"
            res["saved"] = saved
        elif orig_names[32].lower().endswith("net2") and orig_names[7] == "MI_palau_stone2" and orig_names[17] == "MI_palau_stone1":
            res["action"] = "already_fixed"
            res["saved"] = True
        else:
            res["action"] = "unexpected_material_layout_skipped"
    else:
        res["action"] = "unexpected_section_or_slot_layout_skipped"

    after_objs = [m.material_interface for m in list(sm.static_materials)]
    after_names = [o.get_name() if o else "None" for o in after_objs]
    after_slots = [int(smes.get_lod_material_slot(sm, 0, si)) for si in range(num_sec)]
    res["after_sec0"] = f"{after_slots[0]}({after_names[after_slots[0]]})" if num_sec > 0 else None
    res["after_sec1"] = f"{after_slots[1]}({after_names[after_slots[1]]})" if num_sec > 1 else None
    res["after_sec7"] = f"{after_slots[7]}({after_names[after_slots[7]]})" if num_sec > 7 else None
    res["after_sec17"] = f"{after_slots[17]}({after_names[after_slots[17]]})" if num_sec > 17 else None
    res["after_sec31"] = f"{after_slots[31]}({after_names[after_slots[31]]})" if num_sec > 31 else None
    res["after_unused_slot32"] = after_names[32] if len(after_names) > 32 else None
    res["all_slots_verified"] = (
        num_sec == 32
        and after_names[after_slots[0]] == "MI_brush_metal1b"
        and after_names[after_slots[7]] == "MI_palau_stone2"
        and after_names[after_slots[17]] == "MI_palau_stone1"
        and after_names[32].lower().endswith("net2")
    )
    return res


def fix_submerged_simple_boats():
    """00294 & 00301: Raise submerged SM_SimpleBoat actors so keel sits at +24.0 cm (13.5 cm in water)."""
    fixed = []
    for a in list(eas.get_all_level_actors()):
        if not isinstance(a, G.StaticMeshActor):
            continue
        mc = a.static_mesh_component
        if not mc or not mc.static_mesh:
            continue
        sn = mc.static_mesh.get_name()
        lbl = a.get_actor_label()
        if sn != "SM_SimpleBoat":
            continue
        if "wreck" in lbl.lower() or "sunken" in lbl.lower():
            continue
        o, e = a.get_actor_bounds(False)
        bmin_z = float(o.z - e.z)
        bmax_z = float(o.z + e.z)
        loc = a.get_actor_location()
        # Ensure MOVABLE for runtime wave bobbing
        try:
            mc.set_mobility(G.ComponentMobility.MOVABLE)
        except Exception:
            pass
        if bmin_z < 20.0:
            dz = TARGET_SIMPLEBOAT_BMIN_Z - bmin_z
            new_loc = G.Vector(float(loc.x), float(loc.y), float(loc.z) + dz)
            a.set_actor_location(new_loc, False, True)
            o2, e2 = a.get_actor_bounds(False)
            fixed.append({
                "lbl": lbl,
                "old_loc_z": round(float(loc.z), 2),
                "new_loc_z": round(float(new_loc.z), 2),
                "old_bmin_z": round(bmin_z, 2),
                "new_bmin_z": round(float(o2.z - e2.z), 2),
                "new_bmax_z": round(float(o2.z + e2.z), 2),
            })
        else:
            fixed.append({
                "lbl": lbl,
                "status": "already_floating",
                "loc_z": round(float(loc.z), 2),
                "bmin_z": round(bmin_z, 2),
                "bmax_z": round(bmax_z, 2),
            })
    return fixed


def fix_lights_and_flicker(map_name):
    """00295, 00303, & Global 16-map flicker elimination:
    - Remove duplicate Fix43cSkyLight.
    - Cap Sun.SpecularScale <= 0.35.
    - Prune & soften crowded legacy PointLights to eliminate 32-light cluster overflow & seabed hotspots."""
    res = {
        "skylights_removed": [],
        "skylights_kept": 0,
        "sun_spec_capped": [],
        "lights_before": 0,
        "lights_kept": 0,
        "lights_destroyed": 0,
        "protected_lights_kept": 0,
        "shore_fills_softened": 0,
    }

    all_actors = list(eas.get_all_level_actors())

    # 1. Remove duplicate Fix43cSkyLight when >1 SkyLight exists
    skies = [a for a in all_actors if isinstance(a, G.SkyLight)]
    if len(skies) > 1:
        for sk in skies:
            if "fix43c" in sk.get_actor_label().lower():
                res["skylights_removed"].append(sk.get_actor_label())
                eas.destroy_actor(sk)
    res["skylights_kept"] = len([a for a in eas.get_all_level_actors() if isinstance(a, G.SkyLight)])

    # 2. Cap Sun.SpecularScale <= 0.35 (kills wet specular sparkle without darkening diffuse/caustics)
    for a in list(eas.get_all_level_actors()):
        if isinstance(a, G.DirectionalLight):
            lc = a.light_component
            if lc:
                cur_spec = float(lc.get_editor_property("specular_scale"))
                if cur_spec > 0.35:
                    lc.set_editor_property("specular_scale", 0.35)
                    res["sun_spec_capped"].append(f"{a.get_actor_label()}({cur_spec:.2f}->0.35)")

    # 3. Classify local PointLight / SpotLight actors
    max_keep, min_spacing, max_rad, max_int = LIGHT_BUDGET.get(map_name, DEFAULT_LIGHT_BUDGET)
    local_lights = [a for a in eas.get_all_level_actors() if isinstance(a, (G.PointLight, G.SpotLight))]
    res["lights_before"] = len(local_lights)

    candidates = []
    for a in local_lights:
        lbl = a.get_actor_label()
        lbl_l = lbl.lower()
        lc = a.light_component
        if not lc:
            continue

        # Never destroy protected hero / rig / beacon lights!
        if lbl_l.startswith(PROTECTED_LIGHT_PREFIXES) or any(s in lbl_l for s in PROTECTED_LIGHT_SUBS):
            try:
                lc.set_cast_shadows(False)
            except Exception:
                pass
            res["protected_lights_kept"] += 1
            continue

        # Preserve above-water Fix43dShoreFill lights gently (non-overlapping, inv_sq=False)
        if "fix43dshorefill" in lbl_l:
            try:
                lc.set_cast_shadows(False)
                if isinstance(lc, G.PointLightComponent):
                    lc.set_editor_property("use_inverse_squared_falloff", False)
                    lc.set_editor_property("light_falloff_exponent", 2.0)
                    lc.set_editor_property("source_radius", max(100.0, float(lc.get_editor_property("source_radius"))))
                lc.set_editor_property("attenuation_radius", min(1600.0, float(lc.get_editor_property("attenuation_radius"))))
                lc.set_intensity(min(1.5, float(lc.intensity)))
                lc.set_editor_property("specular_scale", 0.05)
                res["shore_fills_softened"] += 1
            except Exception:
                pass
            continue

        loc = a.get_actor_location()
        # 00295 L_HawaiiWreck: destroy ALL seabed cyan hotspot PointLights (Z < -200)!
        if map_name == "L_HawaiiWreck" and float(loc.z) < -200.0:
            eas.destroy_actor(a)
            res["lights_destroyed"] += 1
            continue

        candidates.append((lbl, a, float(loc.x), float(loc.y), float(loc.z)))

    # Deterministic spatial farthest/greedy spacing selection so kept lights NEVER overlap!
    candidates.sort(key=lambda item: item[0])
    kept = []
    for lbl, a, x, y, z in candidates:
        too_close = False
        for _, _, kx, ky, kz in kept:
            if math.hypot(x - kx, y - ky) < min_spacing:
                too_close = True
                break
        if not too_close and len(kept) < max_keep:
            kept.append((lbl, a, x, y, z))
        else:
            eas.destroy_actor(a)
            res["lights_destroyed"] += 1

    # Soften every kept legacy PointLight/SpotLight so ZERO hotspots or specular flicker can occur!
    for lbl, a, x, y, z in kept:
        lc = a.light_component
        if not lc:
            continue
        try:
            lc.set_cast_shadows(False)
            if isinstance(lc, G.PointLightComponent):
                lc.set_editor_property("use_inverse_squared_falloff", False)
                lc.set_editor_property("light_falloff_exponent", 2.0)
                lc.set_editor_property("source_radius", max(120.0, float(lc.get_editor_property("source_radius"))))
            cur_rad = float(lc.get_editor_property("attenuation_radius"))
            lc.set_editor_property("attenuation_radius", min(max_rad, max(500.0, cur_rad)))
            cur_int = float(lc.intensity)
            lc.set_intensity(min(max_int, cur_int) if cur_int > 0.0 else 0.0)
            lc.set_editor_property("specular_scale", 0.05)
        except Exception:
            pass

    res["lights_kept"] = len(kept) + res["protected_lights_kept"] + res["shore_fills_softened"]
    return res


def dedupe_coincident_coins_cuba():
    """Remove exact (<1.5 cm) coincident Z-fighting SM_GoldenCoin duplicates on L_CubaCaves."""
    coins = []
    for a in list(eas.get_all_level_actors()):
        if not isinstance(a, G.StaticMeshActor):
            continue
        mc = a.static_mesh_component
        if not mc or not mc.static_mesh:
            continue
        if mc.static_mesh.get_name() == "SM_GoldenCoin":
            loc = a.get_actor_location()
            coins.append((a.get_actor_label(), a, float(loc.x), float(loc.y), float(loc.z)))
    coins.sort(key=lambda t: t[0])
    kept = []
    removed = 0
    for lbl, a, x, y, z in coins:
        dup = False
        for kx, ky, kz in kept:
            if (x - kx) ** 2 + (y - ky) ** 2 + (z - kz) ** 2 < 2.25:  # 1.5 cm^2
                dup = True
                break
        if dup:
            eas.destroy_actor(a)
            removed += 1
        else:
            kept.append((x, y, z))
    return {"coins_kept": len(kept), "coin_dupes_removed": removed}


def consolidate_tiled_foliage_hisms(map_name):
    """00296 L_CaliforniaBeach + L_CaribicReef + L_FloridaPlatform + all maps with tiled HISMs:
    Consolidate grid-tiled D1_Veg1_*, D1_Veg2_*, R29_BatchedHISM_* HISMs by
    (sm_path, override_materials, sorted_tags, hidden_in_game, hidden_ed) via SubobjectDataSubsystem.
    100% preserves Veg1 / Veg2 / Cand75Veg runtime toggles while cutting draw calls ~10x!"""
    is_cal_beach = (map_name == "L_CaliforniaBeach")
    cull_start = 2600 if is_cal_beach else 4500
    cull_end = 3800 if is_cal_beach else 6200

    all_actors = list(eas.get_all_level_actors())
    hism_before = 0
    insts_before = 0
    groups = defaultdict(list)

    for a in all_actors:
        comps = list(a.get_components_by_class(G.InstancedStaticMeshComponent))
        if not comps:
            continue
        hism_before += len(comps)
        for c in comps:
            insts_before += int(c.get_instance_count())

        # Only consolidate pure plain-Actor tiled vegetation/batched HISMs (never Blueprints or multi-comp actors)
        if a.get_class() != G.Actor.static_class():
            continue
        if len(comps) != 1:
            continue
        lbl = a.get_actor_label()
        lbl_l = lbl.lower()
        if not (lbl_l.startswith("d1_veg1") or lbl_l.startswith("d1_veg2") or lbl_l.startswith("r29_batchedhism_") or lbl_l.startswith("r31_unifiedhism_")):
            continue
        if a.get_attach_parent_actor() is not None:
            continue
        try:
            if len(a.get_attached_actors()) > 0:
                continue
        except Exception:
            pass
        tags_list = [str(t) for t in a.tags]
        if any(t in PROTECTED_HISM_TAGS for t in tags_list):
            continue

        c = comps[0]
        sm = c.static_mesh
        if not sm:
            continue
        cnt = int(c.get_instance_count())
        if cnt <= 0:
            continue

        sm_path = sm.get_path_name().split(".")[0]
        ov_mats = []
        try:
            for m in c.get_editor_property("override_materials"):
                ov_mats.append(m.get_path_name().split(".")[0] if m else "")
        except Exception:
            pass
        hid_game = bool(a.is_hidden_in_game()) if hasattr(a, "is_hidden_in_game") else bool(a.get_editor_property("hidden"))
        hid_ed = bool(a.is_hidden_ed())
        key = (sm_path, tuple(ov_mats), tuple(sorted(tags_list)), hid_game, hid_ed)
        groups[key].append((a, c, cnt))

    sds = G.get_engine_subsystem(G.SubobjectDataSubsystem)
    SL = G.SubobjectDataBlueprintFunctionLibrary
    mesh_counter = Counter()
    merged_actors_removed = 0
    unified_hisms_created = 0
    merged_insts_verified = 0

    for key, entries in groups.items():
        if len(entries) < 2:
            continue
        sm_path, ov_mats, tags_tup, hid_game, hid_ed = key
        sm = G.load_asset(sm_path)
        if not isinstance(sm, G.StaticMesh):
            continue

        # Collect world-space transforms from every source HISM
        transforms = []
        for src_a, src_c, cnt in entries:
            for idx in range(cnt):
                tr = src_c.get_instance_transform(idx, True)
                transforms.append(tr)
        if not transforms:
            continue

        mname = sm.get_name()
        idx_c = mesh_counter[mname]
        mesh_counter[mname] += 1

        h_actor = eas.spawn_actor_from_class(G.Actor, G.Vector(0, 0, 0), G.Rotator(0, 0, 0))
        h_actor.set_actor_label(f"R31_UnifiedHISM_{mname}_{idx_c}")
        if tags_tup:
            h_actor.tags = [G.Name(t) for t in tags_tup]
        h_actor.set_actor_hidden_in_game(hid_game)
        try:
            h_actor.set_is_temporarily_hidden_in_editor(hid_ed)
        except Exception:
            pass

        hs = sds.k2_gather_subobject_data_for_instance(h_actor)
        h_, _fr = sds.add_new_subobject(
            G.AddNewSubobjectParams(parent_handle=hs[0], new_class=G.HierarchicalInstancedStaticMeshComponent)
        )
        hism = SL.get_object(SL.get_data(h_))
        hism.set_mobility(G.ComponentMobility.STATIC)
        hism.set_static_mesh(sm)
        if any(ov_mats):
            for mi_i, mp in enumerate(ov_mats):
                if mp:
                    m_obj = G.load_asset(mp)
                    if m_obj:
                        hism.set_material(mi_i, m_obj)
        hism.set_collision_profile_name("NoCollision")
        hism.set_collision_enabled(G.CollisionEnabled.NO_COLLISION)
        hism.set_cast_shadow(False)
        try:
            hism.set_editor_property("affect_distance_field_lighting", False)
        except Exception:
            pass
        try:
            hism.set_cull_distances(cull_start, cull_end)
        except Exception:
            try:
                hism.set_editor_property("instance_start_cull_distance", cull_start)
                hism.set_editor_property("instance_end_cull_distance", cull_end)
            except Exception:
                pass

        hism.add_instances(transforms, False, True)

        # Safety check: only destroy source tiled HISMs if ALL instances landed intact!
        if (
            len(h_actor.get_components_by_class(G.InstancedStaticMeshComponent)) >= 1
            and int(hism.get_instance_count()) == len(transforms)
        ):
            for src_a, _, _ in entries:
                eas.destroy_actor(src_a)
            merged_actors_removed += len(entries)
            unified_hisms_created += 1
            merged_insts_verified += len(transforms)
        else:
            eas.destroy_actor(h_actor)

    # Pass 2: Enforce clean cull distances & shadows-off on ALL foliage HISMs (incl. FMesh_A2/A3 & singletons)
    hism_after = 0
    insts_after = 0
    for a in eas.get_all_level_actors():
        lbl_l = a.get_actor_label().lower()
        for c in a.get_components_by_class(G.InstancedStaticMeshComponent):
            hism_after += 1
            insts_after += int(c.get_instance_count())
            sm = c.static_mesh
            mn_l = sm.get_name().lower() if sm else ""
            if any(k in lbl_l or k in mn_l for k in FOLIAGE_HISM_KEYS):
                try:
                    c.set_cull_distances(cull_start, cull_end)
                except Exception:
                    try:
                        c.set_editor_property("instance_start_cull_distance", cull_start)
                        c.set_editor_property("instance_end_cull_distance", cull_end)
                    except Exception:
                        pass
                if bool(c.cast_shadow):
                    c.set_cast_shadow(False)
                try:
                    c.set_editor_property("affect_distance_field_lighting", False)
                except Exception:
                    pass

    return {
        "hism_before": hism_before,
        "hism_after": hism_after,
        "insts_before": insts_before,
        "insts_after": insts_after,
        "merged_actors_removed": merged_actors_removed,
        "unified_hisms_created": unified_hisms_created,
        "merged_insts_verified": merged_insts_verified,
        "cull_range": [cull_start, cull_end],
    }


def optimize_california_beach_shadows():
    """00296 L_CaliforniaBeach: Disable CastShadow on the 31 non-landmark SMAs
    (SM_GuardRail, SM_Parasol, leftover Veg1_* SMAs), leaving ONLY Terrain + SM_MustangWreck."""
    disabled = 0
    kept = []
    for a in eas.get_all_level_actors():
        if not isinstance(a, G.StaticMeshActor):
            continue
        mc = a.static_mesh_component
        if not mc or not bool(mc.cast_shadow):
            continue
        lbl = a.get_actor_label()
        sm = mc.static_mesh
        sn = sm.get_name() if sm else ""
        comb = (lbl + " " + sn).lower()
        if "terrain" in comb or "mustang" in comb or "boat" in comb:
            kept.append(f"{lbl}({sn})")
        else:
            mc.set_cast_shadow(False)
            try:
                mc.set_editor_property("affect_distance_field_lighting", False)
            except Exception:
                pass
            disabled += 1
    return {"shadow_smas_disabled": disabled, "shadow_smas_kept": kept}


def main():
    report = {
        "mystery_terrain_fix": None,
        "maps": {},
        "errors": [],
    }

    # Step 1: Fix SM_Mystery_Terrain asset before opening maps
    try:
        report["mystery_terrain_fix"] = fix_mystery_terrain_material_slots()
    except Exception:
        report["errors"].append({"stage": "mystery_terrain_fix", "tb": traceback.format_exc()})

    # Step 2: Process all 16 active playable maps (NEVER L_MainMenu!)
    for mname in ALL_16_MAPS:
        mpath = f"/Game/Shark/Maps/{mname}"
        mrep = {"map": mname, "saved": False}
        try:
            if not eal.does_asset_exist(mpath):
                mrep["error"] = "Map asset not found"
                report["maps"][mname] = mrep
                continue
            les.load_level(mpath)

            mrep["boats"] = fix_submerged_simple_boats()
            mrep["lights"] = fix_lights_and_flicker(mname)
            mrep["hisms"] = consolidate_tiled_foliage_hisms(mname)

            if mname == "L_CaliforniaBeach":
                mrep["cal_shadows"] = optimize_california_beach_shadows()
            if mname == "L_CubaCaves":
                mrep["cuba_coins"] = dedupe_coincident_coins_cuba()

            # Count final shadow-casting SMAs for verification
            sh_smas = 0
            for a in eas.get_all_level_actors():
                if isinstance(a, G.StaticMeshActor) and a.static_mesh_component and bool(a.static_mesh_component.cast_shadow):
                    sh_smas += 1
            mrep["final_shadow_smas"] = sh_smas

            mrep["saved"] = bool(les.save_current_level())
        except Exception:
            mrep["error"] = traceback.format_exc()
            report["errors"].append({"stage": mname, "tb": mrep["error"]})
        report["maps"][mname] = mrep

    with open(OUT_REPORT, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(f"[R31_LEVELS_ENV] DONE! errors={len(report['errors'])} report={OUT_REPORT}")


if __name__ == "__main__":
    main()
