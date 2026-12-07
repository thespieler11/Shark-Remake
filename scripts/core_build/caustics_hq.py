# fix34: HQ caustics light function (procedural, animated, projected along the sun direction onto underwater surfaces)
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
CORE = '/Game/Shark/Core'; FX = CORE + '/FX'; MEL = unreal.MaterialEditingLibrary; eal = unreal.EditorAssetLibrary
# weather -> caustic multiplier (night / storm: none; overcast haze weak; sunset softer); cave levels keep sun shadowing
MUL = {'clear': 1.0, 'clear_sunset': 0.6, 'overcast_haze': 0.3, 'clear_night': 0.0, 'storm': 0.0}
CODE = r'''
float uw = smoothstep(SZ + 30.0, SZ - 25.0, P.z);
if (uw <= 0.001) return 1.0;
float d = max(SZ - P.z, 0.0);
float dm = d / 100.0;
float3 S = normalize(SunD.xyz);
S.z = max(S.z, 0.30);
float2 q = (P.xy + (S.xy / S.z) * d) / max(Sc, 60.0);     // sun-ray footprint on the water surface
float t = Tm * Spd;
// R32 Zero-Flicker Caustics: 100% singularity-free, smoothly band-limited 2-octave ocean-wave caustic ridges (ZERO divide-by-zero / pow8 strobing!)
float2 p1 = q * 3.14159;
float w1a = sin(p1.x * 1.15 + p1.y * 0.45 + t * 1.10 + 0.45 * sin(p1.y * 1.30 - t * 0.75));
float w1b = sin(p1.x * -0.55 + p1.y * 1.25 - t * 0.92 + 0.45 * cos(p1.x * 1.15 + t * 0.68));
float c1 = 1.0 - abs(0.5 * (w1a + w1b));
c1 = smoothstep(0.18, 0.98, saturate(c1));
c1 = c1 * c1;
float2 p2 = q * 4.85 + float2(11.3, 7.1);
float w2a = sin(p2.x * 0.85 - p2.y * 0.95 - t * 0.82 + 0.35 * cos(p2.y * 1.10 + t * 0.62));
float w2b = sin(p2.x * 1.05 + p2.y * 0.70 + t * 0.74 + 0.35 * sin(p2.x * 0.95 - t * 0.58));
float c2 = 1.0 - abs(0.5 * (w2a + w2b));
c2 = smoothstep(0.22, 0.98, saturate(c2));
c2 = c2 * c2;
float v = c1 * 0.62 + c2 * 0.38;
float focus = saturate(dm / 1.4);
float blur = saturate(dm / max(Bl, 4.0));
v = lerp(v, 0.30, blur * 0.82);
float k = min(Str, 1.25) * saturate(Mul) * exp(-dm * Fall) * focus;
float modL = clamp(Amb + (v - 0.25) * k, 0.74, 1.34) * exp(-Kd * dm);
return lerp(1.0, modL, uw);
'''
def sp(m, n, v, x):
    e = MEL.create_material_expression(m, unreal.MaterialExpressionScalarParameter, x, 0); e.set_editor_property('parameter_name', n); e.set_editor_property('default_value', v); return e
def build(log):
    if not eal.does_directory_exist(FX): eal.make_directory(FX)
    mp = FX + '/M_Caustics_HQ'
    m = unreal.load_asset(mp) if eal.does_asset_exist(mp) else unreal.AssetToolsHelpers.get_asset_tools().create_asset('M_Caustics_HQ', FX, unreal.Material, unreal.MaterialFactoryNew())
    MEL.delete_all_material_expressions(m)
    m.set_editor_property('material_domain', unreal.MaterialDomain.MD_LIGHT_FUNCTION)
    cu = MEL.create_material_expression(m, unreal.MaterialExpressionCustom, -300, 0)
    cu.set_editor_property('code', CODE); cu.set_editor_property('output_type', unreal.CustomMaterialOutputType.CMOT_FLOAT1)
    names = ['P', 'Tm', 'SunD', 'SZ', 'Sc', 'Spd', 'Str', 'Mul', 'Fall', 'Bl', 'Amb', 'Kd']
    ins = []
    for n in names:
        ci = unreal.CustomInput(); ci.set_editor_property('input_name', n); ins.append(ci)
    cu.set_editor_property('inputs', ins)
    wp = MEL.create_material_expression(m, unreal.MaterialExpressionWorldPosition, -700, 0)
    tm = MEL.create_material_expression(m, unreal.MaterialExpressionTime, -700, 100)
    sd = MEL.create_material_expression(m, unreal.MaterialExpressionVectorParameter, -700, 200); sd.set_editor_property('parameter_name', 'SunDir'); sd.set_editor_property('default_value', unreal.LinearColor(0.3, 0.2, 0.93, 0))
    src = {'P': wp, 'Tm': tm, 'SunD': sd, 'SZ': sp(m, 'SurfaceZ', 0.0, -700), 'Sc': sp(m, 'ScaleCm', 240.0, -700), 'Spd': sp(m, 'Speed', 0.22, -700),
           'Str': sp(m, 'Strength', 0.65, -700), 'Mul': sp(m, 'WeatherMul', 1.0, -700), 'Fall': sp(m, 'FalloffPerM', 0.075, -700), 'Bl': sp(m, 'BlurDepthM', 18.0, -700),
           'Amb': sp(m, 'Ambient', 0.92, -700), 'Kd': sp(m, 'DownwellingPerM', 0.025, -700)}
    for n in names: MEL.connect_material_expressions(src[n], '', cu, n)
    MEL.connect_material_property(cu, '', unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    MEL.recompile_material(m); eal.save_loaded_asset(m)
    cfg = json.load(open(str(_CR_SRC / "levels_cfg.json")))
    lv, mis, info = [], [], []
    for k, c in cfg.items():
        N = c['Name']; old = unreal.load_asset('/Game/Shark/Levels/%s/Water/MI_Caustics' % N)
        if old is None: info.append('%s: no MI_Caustics' % N); continue
        w = ((c.get('preset') or {}).get('weather') or c.get('weather') or {}).get('type', 'clear')
        ip = FX + '/MI_CausHQ_' + N
        mi = unreal.load_asset(ip) if eal.does_asset_exist(ip) else unreal.AssetToolsHelpers.get_asset_tools().create_asset('MI_CausHQ_' + N, FX, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
        MEL.set_material_instance_parent(mi, m)
        sz = MEL.get_material_instance_scalar_parameter_value(old, 'SurfaceZ'); kd = MEL.get_material_instance_scalar_parameter_value(old, 'DownwellingPerM')
        MEL.set_material_instance_scalar_parameter_value(mi, 'SurfaceZ', sz); MEL.set_material_instance_scalar_parameter_value(mi, 'DownwellingPerM', kd)
        MEL.set_material_instance_scalar_parameter_value(mi, 'WeatherMul', MUL.get(w, 1.0))
        MEL.update_material_instance(mi); eal.save_loaded_asset(mi)
        lv.append('L_' + N); mis.append(mi); info.append('%s %s sz=%.0f kd=%.3f mul=%.2f' % (N, w, sz, kd, MUL.get(w, 1.0)))
    log('caustics HQ', info)
    return lv, mis
