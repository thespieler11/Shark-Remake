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
import unreal, json, sys
mode = sys.argv[-1]
F = str(_CR_CB / 'gm_snap.json')
V = ['Difficulty', 'KillsRequired', 'FleeTimeSec', 'AttackTimeSec', 'WaterSurfaceZ', 'StartInMenu', 'MinSharks', 'MaxSharks', 'MapName', 'MapDesc', 'SpawnFish', 'FishPerHerd', 'FreezeDistCm', 'WeaponIndex', 'TankSeconds', 'SharkSurfMarginCm']
O = ['SharkTypes', 'Weapons', 'Diver']
eal = unreal.EditorAssetLibrary
ar = unreal.AssetRegistryHelpers.get_asset_registry()
gms = [a for a in ar.get_assets_by_path('/Game/Shark/Levels', recursive=True) if str(a.asset_name).startswith('BP_GM_')]
out = {} if mode == 'save' else json.load(open(F)); log = []
for a in gms:
    bp = unreal.load_asset(str(a.package_name)); unreal.BlueprintEditorLibrary.compile_blueprint(bp)
    cdo = unreal.get_default_object(bp.generated_class()); k = str(a.package_name)
    if mode == 'save':
        d = {}
        for v in V:
            try: d[v] = cdo.get_editor_property(v)
            except Exception as e: d[v] = None
        for o in O:
            try:
                x = cdo.get_editor_property(o)
                d[o] = [i.get_path_name() for i in x] if isinstance(x, unreal.Array) else (x.get_path_name() if x else None)
            except Exception: d[o] = None
        out[k] = d
    else:
        d = out.get(k, {})
        for v, val in d.items():
            if val is None: continue
            try:
                if v in O: val = [unreal.load_asset(p) for p in val] if isinstance(val, list) else unreal.load_asset(val)
                cdo.set_editor_property(v, val)
            except Exception as e: log.append('%s %s %s' % (k, v, e))
        eal.save_loaded_asset(bp)
        log.append('%s restored surf=%s types=%s' % (k, cdo.get_editor_property('WaterSurfaceZ'), [t.get_name() for t in cdo.get_editor_property('SharkTypes')]))
if mode == 'save': json.dump(out, open(F, 'w'), indent=1); log.append('saved %d' % len(out))
open(str(_CR_CB / 'gm_snap_%s.txt') % mode, 'w').write('\n'.join(log))
