# divelight (S25 item F, Clint 2026-10-22): hand-held dive flashlight on the diver, toggled with a rebindable key (default F; G reserved for throwables).
# Settings: core_build\src\divelight.json. Used by s2_test.py (component + CDO). Separate from headlamp.py (HeadLamp stays tabled / master-off).
# Parts: SpotLight 'DiveLight' (child of Cam) + StaticMesh 'DiveBeam' (child of DiveLight, engine cone, M_DiveBeam: faint additive scatter cone, underwater only).
# Binding persists in its own SaveGame slot 'SharkControls' (BP_ControlsSave.FlashKey = key name) - never SharkSave / tuning JSONs.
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
import unreal, json, math
CFG = str(_CR_SRC / 'divelight.json')
MAT = '/Game/Shark/Core/FX/M_DiveBeam'
MPC = '/Game/Shark/Core/MPC_Water'
CONE = '/Engine/BasicShapes/Cone.Cone'
SLOT = 'SharkControls'
# rebindable keys (UE FKey name, menu label). Not offered: W A S D C SpaceBar LMB Escape P F1 (in use), R B (shown as reload / bait in the controls text),
# G (reserved for throwables), F10 (never), F12, Tilde (console).
KEYS = [('F', 'F'), ('E', 'E'), ('Q', 'Q'), ('T', 'T'), ('V', 'V'), ('X', 'X'), ('Z', 'Z'), ('H', 'H'), ('I', 'I'), ('J', 'J'), ('K', 'K'), ('L', 'L'), ('M', 'M'),
        ('N', 'N'), ('O', 'O'), ('U', 'U'), ('Y', 'Y'),
        ('One', '1'), ('Two', '2'), ('Three', '3'), ('Four', '4'), ('Five', '5'), ('Six', '6'), ('Seven', '7'), ('Eight', '8'), ('Nine', '9'), ('Zero', '0'),
        ('Tab', 'TAB'), ('LeftShift', 'L SHIFT'), ('LeftControl', 'L CTRL'), ('LeftAlt', 'L ALT'), ('CapsLock', 'CAPS'), ('Enter', 'ENTER'),
        ('RightMouseButton', 'RIGHT MOUSE'), ('MiddleMouseButton', 'MIDDLE MOUSE'), ('ThumbMouseButton', 'MOUSE 4'), ('ThumbMouseButton2', 'MOUSE 5'),
        ('F2', 'F2'), ('F3', 'F3'), ('F4', 'F4'), ('F5', 'F5'), ('F6', 'F6'), ('F7', 'F7'), ('F8', 'F8'), ('F9', 'F9'), ('F11', 'F11')]
RESERVED_G = 'G'
IN_USE = ['W', 'A', 'S', 'D', 'C', 'SpaceBar', 'P', 'F1', 'R', 'B', 'F10', 'F12']
def cfg(): return json.load(open(CFG, encoding='utf-8-sig'))
def names(): return [k for k, _ in KEYS]
def labels(): return [l for _, l in KEYS]
def default_index():
    k = cfg().get('default_key', 'F'); n = names()
    return n.index(k) if k in n else 0
def beam_material(log):
    C = cfg(); B = C.get('beam', {})
    eal = unreal.EditorAssetLibrary; mel = unreal.MaterialEditingLibrary
    if eal.does_asset_exist(MAT):
        m = eal.load_asset(MAT); mel.delete_all_material_expressions(m)
    else:
        if not eal.does_directory_exist('/Game/Shark/Core/FX'): eal.make_directory('/Game/Shark/Core/FX')
        m = unreal.AssetToolsHelpers.get_asset_tools().create_asset('M_DiveBeam', '/Game/Shark/Core/FX', unreal.Material, unreal.MaterialFactoryNew())
    m.set_editor_property('shading_model', unreal.MaterialShadingModel.MSM_UNLIT); m.set_editor_property('blend_mode', unreal.BlendMode.BLEND_ADDITIVE)
    m.set_editor_property('two_sided', True)
    try: m.set_editor_property('translucency_pass', unreal.MaterialTranslucencyPass.MTP_AFTER_DOF)   # as M_VolLightBeam: after the water absorption PP (it would replace the beam with murk); own distance fade below
    except Exception as ex: log('divebeam pass', ex)
    st = {'y': 0}
    def e(cls, **pr):
        x = mel.create_material_expression(m, cls, -700, st['y']); st['y'] += 120
        for k, v in pr.items(): x.set_editor_property(k, v)
        return x
    def sp(n, v): return e(unreal.MaterialExpressionScalarParameter, parameter_name=n, default_value=float(v))
    c = B.get('color', [1.0, 0.95, 0.86])
    tint = e(unreal.MaterialExpressionVectorParameter, parameter_name='Tint', default_value=unreal.LinearColor(c[0], c[1], c[2], 1.0))
    k = sp('Intensity', B.get('intensity', 0.05)); ln = sp('LengthCm', float(B.get('length_m', 7.0)) * 100.0); ext = sp('ExtPerM', B.get('extinction_per_m', 0.25))
    wp = e(unreal.MaterialExpressionWorldPosition); cp = e(unreal.MaterialExpressionCameraPositionWS)
    nw = e(unreal.MaterialExpressionVertexNormalWS); cv = e(unreal.MaterialExpressionCameraVectorWS)
    df = e(unreal.MaterialExpressionDepthFade, fade_distance_default=float(B.get('depth_fade_cm', 80.0)))
    ab = e(unreal.MaterialExpressionCollectionParameter, collection=eal.load_asset(MPC), parameter_name='CameraAboveWater')
    code = '''
float soft = saturate(abs(dot(normalize(N), normalize(V))) * 1.4);
float dist = length(P - Cam);
float nearf = saturate((dist - 40.0) / 160.0);
float farf = saturate(1.0 - dist / max(L, 1.0)); farf = farf * farf;
float att = exp(-dist / 100.0 * E);
return Tint.rgb * K * soft * nearf * farf * att * DF * (1.0 - saturate(Ab));'''
    cu = e(unreal.MaterialExpressionCustom, code=code, output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT3)
    ins = [('N', nw), ('V', cv), ('P', wp), ('Cam', cp), ('L', ln), ('E', ext), ('DF', df), ('Ab', ab), ('Tint', tint), ('K', k)]
    ci = []
    for n, _ in ins:
        x = unreal.CustomInput(); x.set_editor_property('input_name', n); ci.append(x)
    cu.set_editor_property('inputs', ci)
    for n, s in ins: mel.connect_material_expressions(s, '', cu, n)
    mel.connect_material_property(cu, '', unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    mel.layout_material_expressions(m); mel.recompile_material(m); eal.save_loaded_asset(m)
    log('divebeam material', MAT, B.get('intensity'), B.get('length_m')); return m
def component(Dbp, comp, log):
    C = cfg(); L = comp(Dbp, unreal.SpotLightComponent, 'DiveLight', 'Cam')
    o = C.get('offset_cm', [6, -14, -9]); a = C.get('aim_deg', [1.0, 3.0])
    L.set_editor_property('relative_location', unreal.Vector(o[0], o[1], o[2])); L.set_editor_property('relative_rotation', unreal.Rotator(roll=0.0, pitch=a[0], yaw=a[1]))
    try: L.set_editor_property('intensity_units', unreal.LightUnits.CANDELAS)
    except Exception as e: log('divelight units', e)
    L.set_editor_property('intensity', float(C['intensity_cd'])); L.set_editor_property('attenuation_radius', float(C['attenuation_m']) * 100.0)
    L.set_editor_property('inner_cone_angle', float(C['inner_cone_deg'])); L.set_editor_property('outer_cone_angle', float(C['outer_cone_deg']))
    c = C['color']; L.set_editor_property('light_color', unreal.Color(r=int(c[0]), g=int(c[1]), b=int(c[2]), a=255))
    L.set_editor_property('cast_shadows', bool(C.get('cast_shadows', False))); L.set_editor_property('cast_volumetric_shadow', False)
    L.set_editor_property('volumetric_scattering_intensity', float(C.get('volumetric', 0.0)))
    L.set_editor_property('affect_translucent_lighting', bool(C.get('affects_translucent', False)))
    L.set_editor_property('source_radius', float(C.get('source_radius_cm', 2.0))); L.set_editor_property('soft_source_radius', float(C.get('soft_source_radius_cm', 0.0)))
    L.set_editor_property('specular_scale', float(C.get('specular', 0.5))); L.set_editor_property('use_inverse_squared_falloff', True)
    try: L.set_editor_property('indirect_lighting_intensity', float(C.get('indirect', 0.0)))   # low cost: no Lumen bounce from the torch
    except Exception as e: log('divelight indirect', e)
    L.set_editor_property('visible', False)   # off at spawn; ToggleLight switches it
    B = C.get('beam', {}); M = beam_material(log)
    bm = comp(Dbp, unreal.StaticMeshComponent, 'DiveBeam', 'DiveLight')
    bm.set_editor_property('static_mesh', unreal.load_asset(CONE)); bm.set_editor_property('override_materials', [M])
    ln = float(B.get('length_m', 7.0)) * 100.0; ha = math.radians(float(C['outer_cone_deg']) * float(B.get('cone_frac', 0.75)))
    r = ln * math.tan(ha)
    # engine cone: 100 cm tall, 50 cm radius, pivot at its centre, apex +Z -> pitch 90 turns the apex back to the lamp (-X), base forward
    bm.set_editor_property('relative_location', unreal.Vector(ln * 0.5, 0, 0)); bm.set_editor_property('relative_rotation', unreal.Rotator(roll=0.0, pitch=90.0, yaw=0.0))
    bm.set_editor_property('relative_scale3d', unreal.Vector(r / 50.0, r / 50.0, ln / 100.0))
    bm.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
    for p_, v_ in (('cast_shadow', False), ('affect_distance_field_lighting', False), ('affect_dynamic_indirect_lighting', False), ('visible_in_ray_tracing', False), ('visible_in_reflection_captures', False), ('receives_decals', False)):
        try: bm.set_editor_property(p_, v_)
        except Exception as e: log('divebeam prop', p_, e)
    bm.set_editor_property('visible', False); bm.set_editor_property('hidden_in_game', not bool(B.get('enabled', True)))
    log('divelight component', C['intensity_cd'], C['attenuation_m'], C['inner_cone_deg'], C['outer_cone_deg'], 'shadows', C.get('cast_shadows'), 'beam', B.get('enabled', True), round(r, 1)); return L
def cdo(Dbp, Hbp, log):
    d = unreal.get_default_object(Dbp.generated_class()); d.set_editor_property('KeyNames', names()); d.set_editor_property('FlashIdx', default_index())
    h = unreal.get_default_object(Hbp.generated_class()); h.set_editor_property('KeyNames', names()); h.set_editor_property('KeyLbl', labels()); h.set_editor_property('FlashIdx', default_index())
    log('divelight keys', len(KEYS), 'default', names()[default_index()])
