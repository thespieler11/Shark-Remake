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
import unreal, json, traceback
L = []
eal = unreal.EditorAssetLibrary; BEL = unreal.BlueprintEditorLibrary; BGE = unreal.BlueprintGraphEditor
# original career scripts (scripts/maps/career/*.scr msk_succ + objectives): exact shark counts; quests use the level's own shark_count
CAREER = {'ajanta_temple': (1, 1), 'australia_reef': (2, 1), 'california_beach': (2, 2), 'caribic_wreck': (2, 2), 'cuba_caves': (1, 1), 'florida_platform': (2, 1), 'mystery': (1, 1), 'rhodos_temple': (2, 2)}
try:
    cfg = json.load(open(str(_CR_SRC / "levels_cfg.json")))
    for k, c in cfg.items():
        N = c['Name']; bp = unreal.load_asset('/Game/Shark/Levels/%s/BP_GM_%s' % (N, N))
        if bp is None: L.append('NO GM ' + N); continue
        BEL.compile_blueprint(bp)
        cdo = unreal.get_default_object(bp.generated_class())
        ai = c.get('ai') or {}
        cdo.set_editor_property('FreezeDistCm', float(ai.get('freeze_dist', 800.0)) * 1.5)
        if k != 'map_ui':
            cdo.set_editor_property('WaterSurfaceZ', float(c.get('surf_z', 37.5)))
        if k in CAREER:
            n_, k_ = CAREER[k]; cdo.set_editor_property('MinSharks', n_); cdo.set_editor_property('MaxSharks', n_); cdo.set_editor_property('KillsRequired', k_)
        elif k != 'map_ui':   # random hunt defaults: Min=2, Max=4
            cdo.set_editor_property('MinSharks', 2); cdo.set_editor_property('MaxSharks', 4)
        ev = [n.get_name() for g in BEL.list_graphs(bp) for n in BGE.get_graph_editor(g).list_all_nodes() if 'Event' in n.get_class().get_name()]
        eal.save_loaded_asset(bp)
        L.append('%s types=%s flee=%s attack=%s sharks=%s-%s freeze=%s surf=%s events=%s' % (N, [d.get_name() for d in cdo.get_editor_property('SharkTypes')], cdo.get_editor_property('FleeTimeSec'),
                 cdo.get_editor_property('AttackTimeSec'), cdo.get_editor_property('MinSharks'), cdo.get_editor_property('MaxSharks'), cdo.get_editor_property('FreezeDistCm'), cdo.get_editor_property('WaterSurfaceZ'), ev))
except Exception: L.append('S5 FAIL ' + traceback.format_exc())
open(str(_CR_LOGS / "s5.txt"), 'w').write('\n'.join(L))
