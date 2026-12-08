# headlamp: ONE shared diver head lamp (author).
# Settings + level list come from levels\wp\water_profile.json (global.headlamp, global.dark_levels). Used by s2_test.py (core rebuild) and
# runnable standalone (headlamp_apply.py) to re-tune the BP_Diver component template without a full rebuild.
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
import unreal, json
PROF = str(_CR_LV / 'backups/pre_hw31_20261029_172324/water_profile.json')
def cfg():
    if _cr_os.path.exists(PROF):
        G = json.load(open(PROF, encoding='utf-8-sig'))['global']; return G['headlamp'], list(G.get('dark_levels', []))
    return {'enabled': False, 'intensity_cd': 1.0, 'attenuation_m': 10.0, 'inner_cone_deg': 15.0, 'outer_cone_deg': 30.0, 'color': [255, 248, 230]}, []
def component(Dbp, comp, log):
    H, _ = cfg(); L = comp(Dbp, unreal.SpotLightComponent, 'HeadLamp', 'Cam')
    o = H.get('offset_cm', [4, 14, 6]); a = H.get('aim_deg', [-5, 2.5])
    L.set_editor_property('relative_location', unreal.Vector(o[0], o[1], o[2])); L.set_editor_property('relative_rotation', unreal.Rotator(roll=0.0, pitch=a[0], yaw=a[1]))
    try: L.set_editor_property('intensity_units', unreal.LightUnits.CANDELAS)
    except Exception as e: log('headlamp units', e)
    L.set_editor_property('intensity', float(H['intensity_cd'])); L.set_editor_property('attenuation_radius', float(H['attenuation_m']) * 100.0)
    L.set_editor_property('inner_cone_angle', float(H['inner_cone_deg'])); L.set_editor_property('outer_cone_angle', float(H['outer_cone_deg']))
    c = H['color']; L.set_editor_property('light_color', unreal.Color(r=int(c[0]), g=int(c[1]), b=int(c[2]), a=255))
    L.set_editor_property('cast_shadows', bool(H.get('cast_shadows', True))); L.set_editor_property('cast_volumetric_shadow', False)
    L.set_editor_property('volumetric_scattering_intensity', float(H.get('volumetric', 0.0)))
    L.set_editor_property('affect_translucent_lighting', bool(H.get('affects_translucent', False)))
    L.set_editor_property('source_radius', float(H.get('source_radius_cm', 3.0))); L.set_editor_property('specular_scale', float(H.get('specular', 0.4)))
    L.set_editor_property('use_inverse_squared_falloff', True)
    L.set_editor_property('visible', False)   # BeginPlay turns it on for global.dark_levels only
    log('headlamp component', H.get('intensity_cd'), H.get('attenuation_m'), H.get('outer_cone_deg')); return L
def cdo(Dbp, log):
    H, lv = cfg()
    if not H.get('enabled', True): lv = []   # master off switch (STEP 6, author 2026-10-18 'table the headlamp'): lamp stays in the BP but never turns on
    d = unreal.get_default_object(Dbp.generated_class()); d.set_editor_property('LampLvl', lv); log('headlamp levels', lv, 'enabled', H.get('enabled', True))

