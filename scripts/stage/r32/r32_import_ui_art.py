"""
Shark! Hunting the Great White - Remastered (R32)
UE 5.8 Editor Python Import Script: Native Frosted Ocean-Glass UI Art Kit
Imports all 7 2x-supersampled RGBA PNGs into /Game/Shark/Core/UI/r32/ with
TC_EditorIcon (uncompressed RGBA8), TEXTUREGROUP_UI, NoMipmaps, Clamp, NeverStream.
Idempotent: safe to re-run at any time. Never touches LIVE project.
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
import json
import os
import sys
import unreal

DEFAULT_SRC_DIR = str(_CR_PROC / "ui_r32")
OUT_JSON = str(_CR_LOGS / 'r32_import_ui_art_out.json')
DEST_PATH = "/Game/Shark/Core/UI/r32"

EXPECTED_ASSETS = [
    ("T_R32_GlassPanel", 900, 560),
    ("T_R32_GlassBtn", 320, 72),
    ("T_R32_GlassBtnGold", 320, 72),
    ("T_R32_GlassPillSmall", 120, 44),
    ("T_R32_NamePlate", 360, 64),
    ("T_R32_LoadTipGlass", 560, 148),
    ("T_R32_LoadPromptGlow", 520, 54),
]


def main():
    src_dir = os.environ.get("R32_UI_SRC_DIR", DEFAULT_SRC_DIR)
    proj_dir = unreal.Paths.project_dir()
    if "SharkRemake_SBX" not in proj_dir and "SharkRemake_GitHub" not in proj_dir:
        # Safety check: warn clearly if not in sandbox/cleanroom, refuse LIVE path
        norm = os.path.normcase(os.path.abspath(proj_dir))
        live = os.path.normcase(os.path.abspath(str(_CR_PROJ)))
        if norm.startswith(live):
            raise RuntimeError(f"REFUSED: Never run R32 UI import against LIVE project ({proj_dir})!")

    asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
    eal = unreal.EditorAssetLibrary

    tasks = []
    missing = []
    for name, w, h in EXPECTED_ASSETS:
        png_path = os.path.join(src_dir, f"{name}.png")
        if not os.path.isfile(png_path):
            missing.append(png_path)
            continue
        task = unreal.AssetImportTask()
        task.filename = png_path
        task.destination_path = DEST_PATH
        task.destination_name = name
        task.automated = True
        task.replace_existing = True
        task.replace_existing_settings = True
        task.save = False
        tasks.append(task)

    if missing:
        raise FileNotFoundError(f"Missing R32 UI PNGs: {missing}")

    unreal.log(f"[R32_UI] Importing {len(tasks)} frosted ocean-glass UI textures into {DEST_PATH} ...")
    asset_tools.import_asset_tasks(tasks)

    results = []
    errors = []
    for name, exp_w, exp_h in EXPECTED_ASSETS:
        asset_path = f"{DEST_PATH}/{name}"
        tex = unreal.load_asset(asset_path)
        if not tex:
            errors.append(f"Failed to load imported texture: {asset_path}")
            continue

        # Configure crisp uncompressed RGBA8 UI settings (zero DXT banding on glass gradients!)
        # Note: set_editor_property triggers PostEditChangeProperty internally in UE 5.8 Python
        # (UTexture2D has no .post_edit_change() Python method).
        tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_EDITOR_ICON)
        tex.set_editor_property("lod_group", unreal.TextureGroup.TEXTUREGROUP_UI)
        tex.set_editor_property("mip_gen_settings", unreal.TextureMipGenSettings.TMGS_NO_MIPMAPS)
        tex.set_editor_property("srgb", True)
        tex.set_editor_property("never_stream", True)
        tex.set_editor_property("address_x", unreal.TextureAddress.TA_CLAMP)
        tex.set_editor_property("address_y", unreal.TextureAddress.TA_CLAMP)
        tex.set_editor_property("filter", unreal.TextureFilter.TF_BILINEAR)

        saved = eal.save_loaded_asset(tex, only_if_is_dirty=False)

        if hasattr(tex, "blueprint_get_size_x") and hasattr(tex, "blueprint_get_size_y"):
            got_w = int(tex.blueprint_get_size_x())
            got_h = int(tex.blueprint_get_size_y())
        else:
            sz = tex.get_editor_property("imported_size")
            got_w, got_h = int(sz.x), int(sz.y)

        uasset_disk = os.path.join(
            unreal.Paths.project_content_dir(),
            "Shark", "Core", "UI", "r32", f"{name}.uasset",
        )
        on_disk = os.path.isfile(uasset_disk)
        ok_dim = (got_w == exp_w and got_h == exp_h)
        if not ok_dim:
            errors.append(f"Dimension mismatch on {asset_path}: got {got_w}x{got_h}, expected {exp_w}x{exp_h}")
        if not saved:
            errors.append(f"Save returned False for {asset_path}")
        if not on_disk:
            errors.append(f"Saved uasset missing on disk: {uasset_disk}")

        rec = {
            "name": name,
            "asset_path": asset_path,
            "width": got_w,
            "height": got_h,
            "saved": bool(saved),
            "on_disk": bool(on_disk),
            "ok": bool(ok_dim and saved and on_disk),
        }
        results.append(rec)
        unreal.log(f"[R32_UI] OK {asset_path} ({got_w}x{got_h}) saved={saved} on_disk={on_disk}")

    summary = {
        "dest_path": DEST_PATH,
        "src_dir": src_dir,
        "count": len(results),
        "all_ok": (len(results) == len(EXPECTED_ASSETS) and len(errors) == 0),
        "errors": errors,
        "assets": results,
    }
    try:
        with open(OUT_JSON, "w", encoding="utf-8") as f:
            json.dump(summary, f, indent=2)
    except Exception as ex:
        unreal.log_warning(f"[R32_UI] Could not write summary JSON: {ex}")

    if not summary["all_ok"]:
        raise RuntimeError(f"[R32_UI] Import failed: {errors}")

    unreal.log(f"[R32_UI] SUCCESS: All {len(results)}/7 R32 UI textures imported & saved cleanly!")


if __name__ == "__main__":
    main()
