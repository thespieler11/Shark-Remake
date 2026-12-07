# fix36: after gm_snap restore - give every level GameMode the merged weapon list + mod shark pool + fog materials from BP_SharkGameMode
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
eal = unreal.EditorAssetLibrary; L = []
par = unreal.get_default_object(unreal.load_asset('/Game/Shark/Core/Blueprints/BP_SharkGameMode').generated_class())
ar = unreal.AssetRegistryHelpers.get_asset_registry()
for a in ar.get_assets_by_path('/Game/Shark/Levels', recursive=True):
    if not str(a.asset_name).startswith('BP_GM_'): continue
    bp = unreal.load_asset(str(a.package_name)); unreal.BlueprintEditorLibrary.compile_blueprint(bp)
    c = unreal.get_default_object(bp.generated_class())
    for k in ('Weapons', 'ModSharkPool', 'ModFogMats'): c.set_editor_property(k, par.get_editor_property(k))
    eal.save_loaded_asset(bp); L.append('%s weapons=%d pool=%d fog=%d' % (a.asset_name, len(c.get_editor_property('Weapons')), len(c.get_editor_property('ModSharkPool')), len(c.get_editor_property('ModFogMats'))))
open(str(_CR_LOGS / "mods_post.txt"), 'w').write('\n'.join(L))
