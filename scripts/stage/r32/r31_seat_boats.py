"""Round 31 — Exact Waterline Seating for SM_SimpleBoat across all 6 maps.

Sets SM_SimpleBoat so bmin_z == -2.0 cm (26 cm lower than +24.0, 16 cm higher than sunk -18.0):
keel sits cleanly in WaterZ = 37.5 while full hull & cabin ride smoothly above waves.
100% idempotent, STRICT SANDBOX ONLY, NEVER touches L_MainMenu or LIVE.
"""

# --- Clean-room dynamic path bindings (auto-injected, zero hardcoded user paths) ---
import os as _cr_os
from pathlib import Path as _CRPath
_CR_REPO = _CRPath(_cr_os.environ.get("SHARK_REPO_ROOT", _CRPath(__file__).resolve().parents[2])).resolve()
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
import json
import traceback

OUT_REPORT = str(_CR_LOGS / 'r31_seat_boats_out.json')
TARGET_BMIN_Z = -2.0

MAPS = [
    "L_HawaiiWreck",
    "L_TahitiIsland",
    "L_RockGate",
    "L_PalauReef",
    "L_AjantaTemple",
    "L_RhodosTemple",
]

G = unreal
les = G.get_editor_subsystem(G.LevelEditorSubsystem)
eas = G.get_editor_subsystem(G.EditorActorSubsystem)
eal = G.EditorAssetLibrary


def main():
    report = {"target_bmin_z": TARGET_BMIN_Z, "maps": {}, "errors": []}
    for mname in MAPS:
        mpath = f"/Game/Shark/Maps/{mname}"
        mrep = {"saved": False, "boats": []}
        try:
            if not eal.does_asset_exist(mpath):
                mrep["error"] = "Map asset not found"
                report["maps"][mname] = mrep
                continue
            les.load_level(mpath)
            changed = False
            for a in list(eas.get_all_level_actors()):
                if not isinstance(a, G.StaticMeshActor):
                    continue
                mc = a.static_mesh_component
                if not mc or not mc.static_mesh:
                    continue
                if mc.static_mesh.get_name() != "SM_SimpleBoat":
                    continue
                lbl = a.get_actor_label()
                if "wreck" in lbl.lower() or "sunken" in lbl.lower():
                    continue
                try:
                    mc.set_mobility(G.ComponentMobility.MOVABLE)
                except Exception:
                    pass
                o, e = a.get_actor_bounds(False)
                bmin_z = float(o.z - e.z)
                loc = a.get_actor_location()
                dz = TARGET_BMIN_Z - bmin_z
                if abs(dz) > 0.05:
                    new_loc = G.Vector(float(loc.x), float(loc.y), float(loc.z) + dz)
                    a.set_actor_location(new_loc, False, True)
                    changed = True
                o2, e2 = a.get_actor_bounds(False)
                loc2 = a.get_actor_location()
                mrep["boats"].append({
                    "lbl": lbl,
                    "old_loc_z": round(float(loc.z), 2),
                    "new_loc_z": round(float(loc2.z), 2),
                    "old_bmin_z": round(bmin_z, 2),
                    "new_bmin_z": round(float(o2.z - e2.z), 2),
                    "new_bmax_z": round(float(o2.z + e2.z), 2),
                })
            mrep["saved"] = bool(les.save_current_level()) if changed else True
            mrep["changed"] = changed
        except Exception:
            err = traceback.format_exc()
            mrep["error"] = err
            report["errors"].append({"map": mname, "tb": err})
        report["maps"][mname] = mrep

    with open(OUT_REPORT, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(f"[R31_SEAT_BOATS] DONE errors={len(report['errors'])} report={OUT_REPORT}")


if __name__ == "__main__":
    main()
