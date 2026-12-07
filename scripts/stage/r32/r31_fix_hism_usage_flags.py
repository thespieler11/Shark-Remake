"""
Round 31 Final Release Candidate — HISM InstancedStaticMeshes Usage Flag Fix (`r31_fix_hism_usage_flags.py`).
Fixes the Shipping Cook bug caught in SharkRemake.log (#374/#376):
  9 Coral MIs under /Game/Shark/Enh9/Corals/ logged:
    "needed to set usage flag InstancedStaticMeshes"
In Packaged Shipping builds UE5 cannot add usage flags at runtime, so any HISM material missing
`bUsedWithInstancedStaticMeshes = True` on its parent Master Material falls back to grey WorldGridMaterial!

This script scans:
  1. Base Materials of ALL MaterialInstanceConstants under /Game/Shark/Enh9/ (incl. Corals/),
     /Game/Shark/Test29/Fidelity/, and /Game/Shark/Levels/
  2. ALL MD_SURFACE Master Materials under /Game/Shark/Enh9/, /Game/Shark/Levels/Common/Materials/,
     /Game/Shark/Test29/Fidelity/, and any surface Material under /Game/Shark matching foliage/coral/rock/prop names.
Sets `used_with_instanced_static_meshes = True` on any MD_SURFACE master missing it, recompiles, and saves.
100% idempotent, ZERO .umap edits, ZERO s2_test.py edits, ZERO LIVE touches.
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
import json
import traceback
import unreal

REPORT_PATH = str(_CR_LOGS / 'r31_fix_hism_usage_flags_report.json')

MEL = unreal.MaterialEditingLibrary
EAL = unreal.EditorAssetLibrary
AR = unreal.AssetRegistryHelpers.get_asset_registry()

CORAL_MIS = [
    "/Game/Shark/Enh9/Corals/MI_Coral_BrainOchre",
    "/Game/Shark/Enh9/Corals/MI_Coral_BrainEmerald",
    "/Game/Shark/Enh9/Corals/MI_Coral_StagTangerine",
    "/Game/Shark/Enh9/Corals/MI_Coral_StagRose",
    "/Game/Shark/Enh9/Corals/MI_Coral_StagIvoryGold",
    "/Game/Shark/Enh9/Corals/MI_Coral_SpongeRust",
    "/Game/Shark/Enh9/Corals/MI_Coral_SpongePlum",
    "/Game/Shark/Enh9/Corals/MI_Coral_FanCrimson",
    "/Game/Shark/Enh9/Corals/MI_Coral_FanAmber",
]

SCAN_MI_ROOTS = [
    "/Game/Shark/Enh9",
    "/Game/Shark/Test29/Fidelity",
    "/Game/Shark/Levels",
]

SCAN_MAT_ROOTS = [
    "/Game/Shark/Enh9",
    "/Game/Shark/Levels/Common/Materials",
    "/Game/Shark/Test29/Fidelity",
]

PROP_KEYWORDS = (
    "coral", "veg", "plant", "kelp", "rock", "foliage", "lvlmaster",
    "grass", "reef", "seaweed", "anemone", "sponge", "algae", "prop",
    "wreck", "ship", "debris", "stone", "cliff", "ground", "sand",
)


def main():
    report = {
        "checked_masters": 0,
        "updated_masters": [],
        "already_enabled_masters": [],
        "skipped_non_surface": [],
        "coral_mi_audit": {},
        "errors": [],
    }
    candidate_masters = {}  # pkg_path -> unreal.Material

    def register_mat(obj):
        if obj is None:
            return
        if isinstance(obj, unreal.Material):
            pkg = obj.get_path_name().split(".")[0]
            candidate_masters[pkg] = obj
        elif isinstance(obj, unreal.MaterialInterface):
            try:
                base = obj.get_base_material()
                if base and isinstance(base, unreal.Material):
                    pkg = base.get_path_name().split(".")[0]
                    candidate_masters[pkg] = base
            except Exception:
                pass

    # 1. Explicit audit of the 9 Coral MIs flagged in SharkRemake.log
    for mp in CORAL_MIS:
        mi = unreal.load_asset(mp)
        if not mi:
            report["coral_mi_audit"][mp] = {"found": False}
            continue
        base = mi.get_base_material()
        register_mat(base)
        report["coral_mi_audit"][mp] = {
            "found": True,
            "base_material": base.get_path_name().split(".")[0] if base else None,
        }

    # 2. All Material assets under core world/coral/fidelity roots + keyword-matched /Game/Shark surface materials
    for root in SCAN_MAT_ROOTS:
        for a in AR.get_assets_by_path(root, recursive=True):
            if str(a.asset_class_path.asset_name) == "Material":
                pkg = str(a.package_name)
                if pkg not in candidate_masters:
                    register_mat(unreal.load_asset(pkg))

    for a in AR.get_assets_by_path("/Game/Shark", recursive=True):
        if str(a.asset_class_path.asset_name) == "Material":
            low = str(a.asset_name).lower()
            if any(k in low for k in PROP_KEYWORDS):
                pkg = str(a.package_name)
                if pkg not in candidate_masters:
                    register_mat(unreal.load_asset(pkg))

    # 3. Base materials of ALL MaterialInstanceConstants under Enh9, Fidelity, Levels
    seen_mi_parents = set()
    for root in SCAN_MI_ROOTS:
        for a in AR.get_assets_by_path(root, recursive=True):
            if str(a.asset_class_path.asset_name) != "MaterialInstanceConstant":
                continue
            pkg = str(a.package_name)
            try:
                mi = unreal.load_asset(pkg)
                if not mi:
                    continue
                base = mi.get_base_material()
                if base and isinstance(base, unreal.Material):
                    bpkg = base.get_path_name().split(".")[0]
                    if bpkg not in seen_mi_parents:
                        seen_mi_parents.add(bpkg)
                        candidate_masters[bpkg] = base
            except Exception as ex:
                report["errors"].append(f"MI scan {pkg}: {ex}")

    report["checked_masters"] = len(candidate_masters)
    unreal.log(f"[R31_HISM_FLAGS] Checking {len(candidate_masters)} candidate master materials...")

    updated_pkgs = set()
    for pkg in sorted(candidate_masters.keys()):
        mat = candidate_masters[pkg]
        try:
            dom = mat.get_editor_property("material_domain")
            if dom != unreal.MaterialDomain.MD_SURFACE:
                report["skipped_non_surface"].append([pkg, str(dom)])
                continue
            has_ism = bool(mat.get_editor_property("used_with_instanced_static_meshes"))
            if has_ism:
                report["already_enabled_masters"].append(pkg)
                continue
            mat.set_editor_property("used_with_instanced_static_meshes", True)
            MEL.recompile_material(mat)
            saved = EAL.save_loaded_asset(mat, only_if_is_dirty=False)
            updated_pkgs.add(pkg)
            report["updated_masters"].append({"material": pkg, "saved": bool(saved)})
            unreal.log(f"[R31_HISM_FLAGS] Enabled used_with_instanced_static_meshes=True & saved: {pkg} (saved={saved})")
            if not saved:
                report["errors"].append(f"Failed saving {pkg}")
        except Exception as ex:
            report["errors"].append(f"{pkg}: {ex}\n{traceback.format_exc()}")

    # Re-verify all 9 Coral MIs now report base.used_with_instanced_static_meshes == True
    for mp in CORAL_MIS:
        mi = unreal.load_asset(mp)
        if not mi:
            continue
        base = mi.get_base_material()
        bpkg = base.get_path_name().split(".")[0] if base else None
        ok_flag = bool(base.get_editor_property("used_with_instanced_static_meshes")) if base else False
        report["coral_mi_audit"][mp]["base_ism_enabled"] = ok_flag
        if bpkg in updated_pkgs:
            try:
                MEL.update_material_instance(mi)
                EAL.save_loaded_asset(mi, only_if_is_dirty=False)
                report["coral_mi_audit"][mp]["mi_resaved"] = True
            except Exception as ex:
                report["errors"].append(f"MI resave {mp}: {ex}")
        if not ok_flag:
            report["errors"].append(f"Coral MI {mp} base {bpkg} still missing InstancedStaticMeshes!")

    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    unreal.log(
        f"[R31_HISM_FLAGS] COMPLETE checked={report['checked_masters']} "
        f"updated={len(report['updated_masters'])} already={len(report['already_enabled_masters'])} "
        f"errors={len(report['errors'])}"
    )
    if report["errors"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
