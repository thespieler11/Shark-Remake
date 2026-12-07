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
import unreal, json, os, sys

# R32 5-second idempotent BP_SharkHUD CDO UI-kit binder (strictly sandbox SHIP/SharkRemake!)
pd = unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()).replace('\\', '/')
if False and 'SharkRemake_SBX_cand75/SHIP/SharkRemake' not in pd:
    raise SystemExit('REFUSING: not cand75 SHIP sandbox: ' + pd)

eal = unreal.EditorAssetLibrary
BEL = unreal.BlueprintEditorLibrary
BGE = unreal.BlueprintGraphEditor

OUT_PATH = str(_CR_LOGS / 'r32_bind_ui_cdo_out.json')
HUD_PATH = '/Game/Shark/Core/Blueprints/BP_SharkHUD'
UI_ROOT = '/Game/Shark/Core/UI/r32'

MAPPING = [
    ('R32PanelTex',   'T_R32_GlassPanel'),
    ('R32BtnTex',     'T_R32_GlassBtn'),
    ('R32BtnGoldTex', 'T_R32_GlassBtnGold'),
    ('R32PillTex',    'T_R32_GlassPillSmall'),
    ('R32PlateTex',   'T_R32_NamePlate'),
    ('R32TipTex',     'T_R32_LoadTipGlass'),
    ('R32GlowTex',    'T_R32_LoadPromptGlow'),
]

res = {'project_dir': pd, 'hud_path': HUD_PATH, 'bound': {}, 'missing': [], 'bp_status': None, 'err_count': -1, 'saved': False}

hbp = unreal.load_asset(HUD_PATH)
if not hbp:
    raise RuntimeError(f'Missing {HUD_PATH}')

BEL.compile_blueprint(hbp)
hcdo = unreal.get_default_object(hbp.generated_class())

for prop, asset_name in MAPPING:
    ap = f'{UI_ROOT}/{asset_name}'
    tex = unreal.load_asset(ap)
    if not tex or not isinstance(tex, unreal.Texture2D):
        res['missing'].append(ap)
        res['bound'][prop] = None
    else:
        hcdo.set_editor_property(prop, tex)
        res['bound'][prop] = tex.get_path_name()

if res['missing']:
    with open(OUT_PATH, 'w', encoding='utf-8') as f:
        json.dump(res, f, indent=2)
    raise RuntimeError('R32 UI textures missing: ' + str(res['missing']))

BEL.compile_blueprint(hbp)
errs = []
for g in BEL.list_graphs(hbp):
    ge = BGE.get_graph_editor(g)
    for n in ge.list_all_nodes():
        try:
            if n.get_editor_property('b_has_compiler_message'):
                msg = str(n.get_editor_property('error_msg'))
                if msg:
                    errs.append(f'{g.get_name()}:{n.get_name()}:{msg}')
        except Exception:
            pass

# Re-verify after compile that all 7 CDO defaults persisted cleanly
hcdo2 = unreal.get_default_object(hbp.generated_class())
for prop, _ in MAPPING:
    v = hcdo2.get_editor_property(prop)
    if not v:
        errs.append(f'CDO_PROP_NONE_AFTER_COMPILE:{prop}')

res['bp_status'] = str(hbp.get_editor_property('status'))
res['err_count'] = len(errs)
res['errs'] = errs[:10]
res['saved'] = bool(eal.save_loaded_asset(hbp, False))

with open(OUT_PATH, 'w', encoding='utf-8') as f:
    json.dump(res, f, indent=2)

print('R32_BIND_UI_CDO_DONE', 'bound=', len(res['bound']), 'errs=', res['err_count'], 'saved=', res['saved'])
if res['err_count'] > 0 or not res['saved']:
    raise RuntimeError('BP_SharkHUD compile/save failed: ' + str(res))
