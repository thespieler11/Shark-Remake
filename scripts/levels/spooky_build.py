"""Shark! remake - 'spooky realistic underwater' pass for /Game/Shark/Maps/L_HawaiiWreck.  PERSONAL USE ONLY.
Headless: UnrealEditor-Cmd.exe SharkRemake.uproject -run=pythonscript -script="<LOCAL_BUILD_ROOT>/SharkRemake/spooky/spooky_build.py" -unattended -nullrhi
Idempotent: level scaling runs once (Terrain gets tag SpookyScaled); everything in outliner folder 'Spooky' is rebuilt each run.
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
import unreal, os, math, json
SRC = str(_CR_WORK / 'tex')
LEVEL = '/Game/Shark/Maps/L_HawaiiWreck'
ROOT = '/Game/Shark/Spooky'
S = 6.0                      # level scale factor: seabed -350 -> about -2340 (24 m of water)
SURF_Z = 48.0                # water surface / boat height (pivot of the scaling)
eal = unreal.EditorAssetLibrary; mel = unreal.MaterialEditingLibrary
atools = unreal.AssetToolsHelpers.get_asset_tools()
TUNE = json.load(open(str(_CR_WORK / 'tune.json'))) if os.path.exists(str(_CR_WORK / 'tune.json')) else {}
if 'presets' in TUNE:   # {"preset": "day", "presets": {"day": {...}, "night": {...}}}
    TUNE = dict(TUNE['presets'][TUNE.get('preset', 'day')])
def T(k, d): return TUNE.get(k, d)
def log(m): unreal.log('[spooky] ' + str(m))

# ------------------------------------------------------------------ import
def imp(fn, dest, name=None):
    b = name or os.path.splitext(fn)[0]
    p = f'{dest}/{b}/StaticMeshes/{b}' if fn.endswith('.glb') else f'{dest}/{b}'
    if eal.does_asset_exist(p) and not T('reimport', False): return eal.load_asset(p)
    t = unreal.AssetImportTask(); t.filename = f'{SRC}/{fn}'; t.destination_path = dest; t.automated = True; t.replace_existing = True; t.save = True
    if name: t.destination_name = name
    atools.import_asset_tasks([t])
    objs = list(t.imported_object_paths); log(f'import {fn} -> {objs}')
    if eal.does_asset_exist(p): return eal.load_asset(p)
    for o in objs:
        a = eal.load_asset(o)
        if isinstance(a, unreal.StaticMesh): return a
    for o in objs:
        a = eal.load_asset(o)
        if a: return a
def tex(fn, kind='color'):
    t = imp(fn, ROOT + '/Textures')
    if kind == 'normal':
        t.set_editor_property('compression_settings', unreal.TextureCompressionSettings.TC_NORMALMAP); t.set_editor_property('srgb', False)
    elif kind == 'mask':
        t.set_editor_property('compression_settings', unreal.TextureCompressionSettings.TC_MASKS); t.set_editor_property('srgb', False)
    elif kind == 'gray':
        t.set_editor_property('compression_settings', unreal.TextureCompressionSettings.TC_DEFAULT); t.set_editor_property('srgb', False)
    eal.save_loaded_asset(t); return t

# ------------------------------------------------------------------ material helpers
class G:
    def __init__(s, path, domain=None, shading=None, blend=None, two_sided=False):
        pkg, name = path.rsplit('/', 1)
        if eal.does_asset_exist(path):
            s.m = eal.load_asset(path); mel.delete_all_material_expressions(s.m)
        else:
            s.m = atools.create_asset(name, pkg, unreal.Material, unreal.MaterialFactoryNew())
        if domain: s.m.set_editor_property('material_domain', domain)
        if shading: s.m.set_editor_property('shading_model', shading)
        if blend: s.m.set_editor_property('blend_mode', blend)
        s.m.set_editor_property('two_sided', two_sided); s.y = 0
    def e(s, cls, **props):
        x = mel.create_material_expression(s.m, cls, -600, s.y); s.y += 120
        for k, v in props.items(): x.set_editor_property(k, v)
        return x
    def c(s, a, b, pin='', out=''): mel.connect_material_expressions(a, out, b, pin)
    def out(s, a, prop, out=''): mel.connect_material_property(a, out, prop)
    def custom(s, code, ins, otype=unreal.CustomMaterialOutputType.CMOT_FLOAT3):
        x = s.e(unreal.MaterialExpressionCustom, code=code, output_type=otype)
        ci = []
        for n, _ in ins:
            c = unreal.CustomInput(); c.set_editor_property('input_name', n); ci.append(c)
        x.set_editor_property('inputs', ci)
        for n, src in ins:
            if isinstance(src, tuple): s.c(src[0], x, n, out=src[1])
            else: s.c(src, x, n)
        return x
    def sp(s, name, v): return s.e(unreal.MaterialExpressionScalarParameter, parameter_name=name, default_value=v)
    def vp(s, name, c): return s.e(unreal.MaterialExpressionVectorParameter, parameter_name=name, default_value=unreal.LinearColor(*c))
    def tp(s, name, t, stype=None):
        x = s.e(unreal.MaterialExpressionTextureSampleParameter2D, parameter_name=name, texture=t)
        if stype is not None: x.set_editor_property('sampler_type', stype)
        return x
    def done(s):
        mel.layout_material_expressions(s.m); mel.recompile_material(s.m); eal.save_loaded_asset(s.m); return s.m

MP = unreal.MaterialProperty
def build_seabed(t):
    g = G(ROOT + '/Materials/M_Seabed')
    wp = g.e(unreal.MaterialExpressionWorldPosition)
    sand_s = g.sp('SandTileCm', 260.0); rock_s = g.sp('RockTileCm', 420.0)
    uvs = g.custom('return In.xy / Tile;', [('In', wp), ('Tile', sand_s)], unreal.CustomMaterialOutputType.CMOT_FLOAT2)
    uvr = g.custom('return In.xy / Tile + float2(0.37,0.61);', [('In', wp), ('Tile', rock_s)], unreal.CustomMaterialOutputType.CMOT_FLOAT2)
    sd = g.tp('SandDiff', t['sd']); g.c(uvs, sd, 'UVs')
    uvs2 = g.custom('return In.xy / (Tile*3.7) + float2(0.13,0.71);', [('In', wp), ('Tile', sand_s)], unreal.CustomMaterialOutputType.CMOT_FLOAT2)
    sd2 = g.tp('SandDiff2', t['sd']); g.c(uvs2, sd2, 'UVs')
    sn = g.tp('SandNorm', t['sn'], unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL); g.c(uvs, sn, 'UVs')
    sa = g.tp('SandARM', t['sa'], unreal.MaterialSamplerType.SAMPLERTYPE_MASKS); g.c(uvs, sa, 'UVs')
    rd = g.tp('RockDiff', t['rd']); g.c(uvr, rd, 'UVs')
    rn = g.tp('RockNorm', t['rn'], unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL); g.c(uvr, rn, 'UVs')
    ra = g.tp('RockARM', t['ra'], unreal.MaterialSamplerType.SAMPLERTYPE_MASKS); g.c(uvr, ra, 'UVs')
    orig = g.tp('BaseColor', t['sd'])          # original Shark! texture, used as macro colour variation
    nrm = g.e(unreal.MaterialExpressionVertexNormalWS)
    tint = g.vp('Tint', tuple(T('sand_tint', [0.36, 0.37, 0.38, 1]))); macro = g.sp('MacroStrength', T('macro', 0.3)); nint = g.sp('NormalStrength', 1.2)
    code_bc = ('float m = smoothstep(0.55, 0.85, N.z);'
               'float3 o = Orig.rgb / max(dot(Orig.rgb, float3(0.333,0.333,0.333)), 0.05);'
               'float3 sv = lerp(S.rgb, S2.rgb, 0.5) * (0.75 + 0.5*S2.g);'
               'float3 c = lerp(R.rgb, sv, m) * lerp(float3(1,1,1), saturate(o*0.8), Macro) * Tint.rgb;'
               'return c;')
    bc = g.custom(code_bc, [('S', sd), ('S2', sd2), ('R', rd), ('Orig', orig), ('N', nrm), ('Tint', tint), ('Macro', macro)])
    nn = g.custom('float m = smoothstep(0.55, 0.85, N.z); float3 n = lerp(RN, SN, m); n.xy *= K; return normalize(n);',
                  [('SN', sn), ('RN', rn), ('N', nrm), ('K', nint)])
    ar = g.custom('float m = smoothstep(0.55, 0.85, N.z); return lerp(RA.rgb, SA.rgb, m);', [('SA', sa), ('RA', ra), ('N', nrm)])
    r_ = g.e(unreal.MaterialExpressionComponentMask, r=True, g=False, b=False, a=False); g.c(ar, r_)
    g_ = g.e(unreal.MaterialExpressionComponentMask, r=False, g=True, b=False, a=False); g.c(ar, g_)
    g.out(bc, MP.MP_BASE_COLOR); g.out(nn, MP.MP_NORMAL); g.out(g_, MP.MP_ROUGHNESS); g.out(r_, MP.MP_AMBIENT_OCCLUSION)
    return g.done()

def build_caustics_lf(ct):
    g = G(ROOT + '/Materials/M_Caustics_LF', domain=unreal.MaterialDomain.MD_LIGHT_FUNCTION)
    wp = g.e(unreal.MaterialExpressionWorldPosition); tm = g.e(unreal.MaterialExpressionTime)
    sc = g.sp('ScaleCm', 520.0); st = g.sp('Strength', T('caus_str', 4.0)); base = g.sp('Base', 0.22)
    uv1 = g.custom('return P.xy/Sc + float2(0.021, 0.013)*t;', [('P', wp), ('Sc', sc), ('t', tm)], unreal.CustomMaterialOutputType.CMOT_FLOAT2)
    uv2 = g.custom('return P.yx/(Sc*0.77) + float2(-0.016, 0.019)*t + 0.31;', [('P', wp), ('Sc', sc), ('t', tm)], unreal.CustomMaterialOutputType.CMOT_FLOAT2)
    a = g.tp('Caustics', ct, unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR); g.c(uv1, a, 'UVs')
    b = g.tp('Caustics2', ct, unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR); g.c(uv2, b, 'UVs')
    kd = g.sp('DownwellingPerM', T('kd', 0.085)); szs = g.sp('SurfaceZ', SURF_Z)
    uv3 = g.custom('return P.xy/LS + float2(0.004, 0.0025)*t;', [('P', wp), ('t', tm), ('LS', g.sp('ShaftScaleCm', T('shaft_scale', 3500.0)))], unreal.CustomMaterialOutputType.CMOT_FLOAT2)
    c3 = g.tp('CausticsLow', ct, unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR); g.c(uv3, c3, 'UVs')
    o = g.custom('float c = min(A.r, B.r); c = pow(saturate(c*1.6), 1.2); float dm = max(SZ - P.z, 0)/100.0; float caus = Str * exp(-dm*0.05); float shafts = 0.25 + LW * pow(saturate(L.r*1.8), 1.5); if (P.z > SZ + 30.0) return 1.0; return (Base + c*caus) * shafts * exp(-Kd*dm);',
                 [('A', a), ('B', b), ('Base', base), ('Str', st), ('P', wp), ('Kd', kd), ('SZ', szs), ('L', c3), ('LW', g.sp('ShaftWeight', T('shaft_w', 2.2)))],
                 unreal.CustomMaterialOutputType.CMOT_FLOAT1)
    g.out(o, MP.MP_EMISSIVE_COLOR); return g.done()

def build_water(wn):
    g = G(ROOT + '/Materials/M_WaterSurface_Underside', shading=unreal.MaterialShadingModel.MSM_UNLIT, two_sided=True)
    wp = g.e(unreal.MaterialExpressionWorldPosition); tm = g.e(unreal.MaterialExpressionTime); cv = g.e(unreal.MaterialExpressionCameraVectorWS)
    uv1 = g.custom('return P.xy/900.0 + float2(0.010, 0.006)*t;', [('P', wp), ('t', tm)], unreal.CustomMaterialOutputType.CMOT_FLOAT2)
    uv2 = g.custom('return P.yx/1500.0 + float2(-0.007, 0.004)*t;', [('P', wp), ('t', tm)], unreal.CustomMaterialOutputType.CMOT_FLOAT2)
    a = g.tp('WaterNormal', wn, unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL); g.c(uv1, a, 'UVs')
    b = g.tp('WaterNormal2', wn, unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL); g.c(uv2, b, 'UVs')
    sky = g.vp('SkyColor', (0.55, 0.85, 1.0, 1)); skyi = g.sp('SkyIntensity', T('sky_window', 2.5))
    tir = g.vp('TIRColor', tuple(T('tir', [0.004, 0.018, 0.024, 1]))); edge = g.sp('EdgeBoost', 2.5)
    _p, _y = math.radians(T('sun_pitch', -72)), math.radians(T('sun_yaw', 35))
    sun = g.vp('SunDirToward', (-math.cos(_p)*math.cos(_y), -math.cos(_p)*math.sin(_y), -math.sin(_p), 1)); suni = g.sp('SunIntensity', T('sun_disc', 15.0))
    code = '''
float2 n = (A.xy + B.xy) * 0.5;
float3 v = normalize(-V);                    // view ray, camera -> surface
if (v.z < 0) { return TIR.rgb; }             // seen from above: never in game, keep dark
// refraction through a wavy surface: perturb the incidence by the normal
float3 N = normalize(float3(-n.x*Pert, -n.y*Pert, 1));
float c = saturate(dot(v, N));               // cos(incidence) at the interface
// Snell window: water->air critical angle 48.6 deg => cos = 0.661. Beyond it -> total internal reflection
float w = smoothstep(0.62, 0.70, c);
float fres = pow(1.0 - saturate((c - 0.661) / 0.339), 5.0);          // reflectance rises to 1 at the critical angle
float3 sk = Sky.rgb * SkyI * (0.55 + 0.45*c);
float3 sunr = pow(saturate(dot(v, normalize(SunD.rgb))), 900.0) * SunI + pow(saturate(dot(v, normalize(SunD.rgb))), 40.0) * SunI*0.03;
float3 refr = (sk + sunr) * (1.0 - fres);
float3 refl = TIR.rgb * (1.0 + 0.6*n.x);
float3 col = lerp(refl, refr + refl*fres, w);
col += Sky.rgb * SkyI * 0.25 * Edge * w * (1.0 - smoothstep(0.66, 0.78, c));   // bright ring at the window edge
return col;'''
    o = g.custom(code, [('A', a), ('B', b), ('V', cv), ('Sky', sky), ('SkyI', skyi), ('TIR', tir), ('Edge', edge), ('SunD', sun), ('SunI', suni), ('Pert', g.sp('Perturb', 0.5))])
    g.out(o, MP.MP_EMISSIVE_COLOR); return g.done()

def build_shaft(ct):
    g = G(ROOT + '/Materials/M_GodRayShaft', shading=unreal.MaterialShadingModel.MSM_UNLIT, blend=unreal.BlendMode.BLEND_ADDITIVE, two_sided=True)
    try: g.m.set_editor_property('translucency_pass', unreal.MaterialTranslucencyPass.MTP_AFTER_DOF)   # composited after the absorption PP
    except Exception as ex: log('translucency pass: %s' % ex)
    wp = g.e(unreal.MaterialExpressionWorldPosition); tm = g.e(unreal.MaterialExpressionTime); cv = g.e(unreal.MaterialExpressionCameraVectorWS)
    nw = g.e(unreal.MaterialExpressionVertexNormalWS); cp = g.e(unreal.MaterialExpressionCameraPositionWS)
    uv = g.custom('return float2((P.x + P.y)/9000.0 + t*0.01, 0.5);', [('P', wp), ('t', tm)], unreal.CustomMaterialOutputType.CMOT_FLOAT2)
    nz = g.tp('Noise', ct, unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR); g.c(uv, nz, 'UVs')
    df = g.e(unreal.MaterialExpressionDepthFade, fade_distance_default=400.0)
    col = g.vp('Color', (0.45, 0.85, 1.0, 1)); k = g.sp('Intensity', T('shaft_int', 0.05)); ax = g.vp('Axis', (0, 0, 1, 1)); sz = g.sp('SurfaceZ', SURF_Z)
    code = '''
float side = 1.0 - abs(dot(normalize(N), normalize(Ax.rgb)));          // kill the end caps
side = step(0.5, side);
float edge = pow(saturate(abs(dot(normalize(N), V))), 5.0);
float depthM = max(SZ - P.z, 0) / 100.0;
float top = exp(-depthM * 0.075);                                          // brightest just under the surface
float dist = length(P - Cam) / 100.0;
float atten = exp(-dist * 0.07) * saturate((dist - FadeIn) / (FadeIn*2.5 + 0.01));
float flick = 0.8 + 0.2 * Nz.r;
return Col.rgb * K * side * edge * top * atten * flick * DF;'''
    o = g.custom(code, [('N', nw), ('V', cv), ('Ax', ax), ('SZ', sz), ('P', wp), ('Cam', cp), ('Nz', nz), ('Col', col), ('K', k), ('DF', df), ('FadeIn', g.sp('FadeInM', T('shaft_fade_m', 4.0)))])
    g.out(o, MP.MP_EMISSIVE_COLOR); return g.done()

def build_pp():
    g = G(ROOT + '/Materials/M_PP_UnderwaterAbsorption', domain=unreal.MaterialDomain.MD_POST_PROCESS)
    for nm in ('BL_SCENE_COLOR_BEFORE_TRANSLUCENCY', 'BL_BEFORE_TRANSLUCENCY', 'BL_SCENE_COLOR_BEFORE_DOF'):
        if hasattr(unreal.BlendableLocation, nm):
            try: g.m.set_editor_property('blendable_location', getattr(unreal.BlendableLocation, nm)); log('pp location ' + nm); break
            except Exception as ex: log(ex)
    sc = g.e(unreal.MaterialExpressionSceneTexture, scene_texture_id=unreal.SceneTextureId.PPI_POST_PROCESS_INPUT0)
    sd = g.e(unreal.MaterialExpressionSceneTexture, scene_texture_id=unreal.SceneTextureId.PPI_SCENE_DEPTH)
    cv = g.e(unreal.MaterialExpressionCameraVectorWS); cp = g.e(unreal.MaterialExpressionCameraPositionWS)
    absb = g.vp('AbsorptionPerM', tuple(T('absorb', [0.40, 0.06, 0.045, 1])))      # red goes first, then green; blue-teal survives longest
    murkk = g.sp('MurkPerM', T('murk', 0.06)); deep = g.vp('MurkDeep', tuple(T('murk_deep', [0.0010, 0.0045, 0.0065, 1]))); shallow = g.vp('MurkShallow', tuple(T('murk_shallow', [0.006, 0.030, 0.038, 1])))
    surf = g.sp('SurfaceZ', SURF_Z); ddark = g.sp('DepthDarkenPerM', T('depth_darken', 0.045))
    code = '''
float d = min(D.r, 1e7) / 100.0;                  // metres along the view ray
float3 Tr = exp(-Abs.rgb * d);
float m = 1.0 - exp(-Mk * d);
float up = saturate(-CV.z);                      // 1 when looking straight up
float camDepth = max(SZ - CP.z, 0) / 100.0;
float3 murk = lerp(Deep.rgb, Sh.rgb, pow(up, 1.6)) * exp(-DD * camDepth) * 1.0;
return C.rgb * Tr * (1.0 - m*Rep) + murk * m;'''
    o = g.custom(code, [('C', (sc, 'Color')), ('D', (sd, 'Color')), ('CV', cv), ('CP', cp), ('Abs', absb), ('Mk', murkk),
                        ('Deep', deep), ('Sh', shallow), ('SZ', surf), ('DD', ddark), ('Rep', g.sp('Replace', T('murk_replace', 0.7)))])
    g.out(o, MP.MP_EMISSIVE_COLOR); return g.done()

def build_particle(name, kind):
    g = G(ROOT + f'/Materials/{name}', blend=unreal.BlendMode.BLEND_MASKED, two_sided=True)
    g.m.set_editor_property('tangent_space_normal', False)
    try: g.m.set_editor_property('used_with_static_lighting', False)
    except Exception: pass
    wp = g.e(unreal.MaterialExpressionWorldPosition); tm = g.e(unreal.MaterialExpressionTime); cp = g.e(unreal.MaterialExpressionCameraPositionWS)
    uv0 = g.e(unreal.MaterialExpressionTextureCoordinate, coordinate_index=0); uv1 = g.e(unreal.MaterialExpressionTextureCoordinate, coordinate_index=1)
    rx = g.e(unreal.MaterialExpressionTransform, transform_source_type=unreal.MaterialVectorCoordTransformSource.TRANSFORMSOURCE_VIEW,
             transform_type=unreal.MaterialVectorCoordTransform.TRANSFORM_WORLD)
    g.c(g.e(unreal.MaterialExpressionConstant3Vector, constant=unreal.LinearColor(1, 0, 0, 0)), rx)
    ux = g.e(unreal.MaterialExpressionTransform, transform_source_type=unreal.MaterialVectorCoordTransformSource.TRANSFORMSOURCE_VIEW,
             transform_type=unreal.MaterialVectorCoordTransform.TRANSFORM_WORLD)
    g.c(g.e(unreal.MaterialExpressionConstant3Vector, constant=unreal.LinearColor(0, 1, 0, 0)), ux)
    if kind == 'snow':
        code = '''
float r = U1.x, sz = U1.y;
float3 drift = float3(sin(t*0.13 + r*6.283)*25.0, cos(t*0.11 + r*4.1)*25.0, -t*(2.0 + 4.0*r));
float B = 3000.0;
float3 rel = P*1.0 + float3(r*B, frac(r*7.13)*B, frac(r*3.71)*B) + drift - Cam;
float3 w = rel - B*floor(rel/B + 0.5);
float s = 0.5 + 1.6*sz*sz;                         // 0.5 - 2.1 cm flakes
float3 bb = (U0.x*R + U0.y*Up) * s;
return (Cam + w + bb) - P;'''
    else:
        code = '''
float r = U1.x, sz = U1.y; float H = BH;
float ph = frac(t*(0.020 + 0.02*sz) + r);
float z = ph*H;
float3 off = float3(sin(t*2.3 + r*40.0)*(6.0 + z*0.02), cos(t*1.9 + r*31.0)*(6.0 + z*0.02), z);
float s = (0.4 + 1.8*sz) * (1.0 + ph*1.2);         // bubbles grow as pressure drops
float3 bb = (U0.x*R + U0.y*Up) * s;
return off + bb;'''
    ins = [('P', wp), ('t', tm), ('Cam', cp), ('U0', uv0), ('U1', uv1), ('R', rx), ('Up', ux)] + ([('BH', g.sp('BubbleHeightCm', T('bubble_h', 2600.0)))] if kind != 'snow' else [])
    wpo = g.custom(code, ins)
    g.out(wpo, MP.MP_WORLD_POSITION_OFFSET)
    mask = g.custom('return (1.0 - length(U.xy)) * (W.z < SZ ? 1.0 : -1.0);', [('U', uv0), ('W', g.e(unreal.MaterialExpressionWorldPosition)), ('SZ', g.sp('SurfaceZ', SURF_Z))], unreal.CustomMaterialOutputType.CMOT_FLOAT1)   # no snow/bubbles in the air
    g.out(mask, MP.MP_OPACITY_MASK)
    cv = g.e(unreal.MaterialExpressionCameraVectorWS); g.out(cv, MP.MP_NORMAL)
    if kind == 'snow':
        bc = g.vp('Color', (0.55, 0.58, 0.55, 1)); g.out(bc, MP.MP_BASE_COLOR)
        em = g.custom('return float3(0.0006,0.0012,0.0014)*K*(1-length(U.xy));', [('U', uv0), ('K', g.sp('EmitScale', T('snow_emit', 1.0)))]); g.out(em, MP.MP_EMISSIVE_COLOR)
        g.out(g.sp('Rough', 0.9), MP.MP_ROUGHNESS)
    else:
        bc = g.vp('Color', tuple(T('bubble_color', [0.05, 0.08, 0.09, 1]))); g.out(bc, MP.MP_BASE_COLOR)
        em = g.custom('float r = length(U.xy); float ring = smoothstep(0.55,0.92,r)*(1-smoothstep(0.92,1.0,r)); float hl = 1-smoothstep(0,0.25,length(U.xy-float2(-0.35,0.35))); return float3(0.10,0.16,0.18)*ring*K + float3(0.4,0.5,0.5)*hl*K;',
                      [('U', uv0), ('K', g.sp('Glow', T('bubble_glow', 0.25)))]); g.out(em, MP.MP_EMISSIVE_COLOR)
        g.out(g.sp('Rough', 0.05), MP.MP_ROUGHNESS); g.out(g.sp('Spec', 1.0), MP.MP_SPECULAR)
    return g.done()

def particle_mesh(fn, mat, ext):
    sm = imp(fn, ROOT + '/Meshes')
    if isinstance(sm, unreal.StaticMesh):
        try:
            ns = sm.get_editor_property('nanite_settings'); ns.set_editor_property('enabled', False); sm.set_editor_property('nanite_settings', ns)
        except Exception as ex: log(ex)
        sm.set_material(0, mat)
        try:
            sm.set_editor_property('positive_bounds_extension', unreal.Vector(*ext))
            sm.set_editor_property('negative_bounds_extension', unreal.Vector(ext[0], ext[1], ext[2] if ext[2] > 5000 else 10))
        except Exception as ex: log('bounds ext: %s' % ex)
        try: unreal.EditorStaticMeshLibrary.remove_collisions(sm)
        except Exception: pass
        eal.save_loaded_asset(sm)
    return sm

# ------------------------------------------------------------------ level
def eas(): return unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
def xf(v):  # scale about (0,0,SURF_Z)
    return unreal.Vector(v.x * S, v.y * S, SURF_Z + (v.z - SURF_Z) * S)
def spawn(cls, loc, rot=unreal.Rotator(0, 0, 0), label='', folder='Spooky'):
    a = eas().spawn_actor_from_class(cls, loc, rot); a.set_actor_label(label); a.set_folder_path(folder); return a

def main():
    ldir = str(_CR_PROJ / 'Content/Shark/Maps')
    # textures / sounds / meshes
    t = {'sd': tex('T_coast_sand_01_diff.jpg'), 'sn': tex('T_coast_sand_01_nor_dx.jpg', 'normal'), 'sa': tex('T_coast_sand_01_arm.jpg', 'mask'),
         'rd': tex('T_low_tide_rocks_diff.jpg'), 'rn': tex('T_low_tide_rocks_nor_dx.jpg', 'normal'), 'ra': tex('T_low_tide_rocks_arm.jpg', 'mask')}
    ct = tex('T_Caustics.png', 'gray'); wn = tex('T_WaterNormal.png', 'normal')
    m_seabed = build_seabed(t); m_lf = build_caustics_lf(ct); m_water = build_water(wn); m_pp = build_pp(); m_shaft = build_shaft(ct)
    m_snow = build_particle('M_MarineSnow', 'snow'); m_bub = build_particle('M_Bubbles', 'bubble')
    sm_snow = particle_mesh('SM_MarineSnow.glb', m_snow, (200000, 200000, 200000))
    sm_bub = particle_mesh('SM_BubbleColumn.glb', m_bub, (300, 300, 2700))
    drone = imp('S_DeepDrone.wav', ROOT + '/Audio')
    if drone: drone.set_editor_property('looping', True); eal.save_loaded_asset(drone)

    unreal.EditorLoadingAndSavingUtils.load_map(LEVEL)
    acts = eas().get_all_level_actors()
    by = {a.get_actor_label(): a for a in acts}
    old = [a for a in acts if str(a.get_folder_path()).startswith('Spooky')]
    if old: eas().destroy_actors(old)
    acts = [a for a in eas().get_all_level_actors()]
    terrain = by['Terrain']
    # ---------------- 1. scale
    if 'SpookyScaled' not in [str(x) for x in terrain.tags]:
        log('scaling level x%.1f' % S)
        for a in acts:
            f = str(a.get_folder_path()); n = a.get_actor_label()
            if f.startswith('Atmosphere'): continue
            loc = a.get_actor_location(); nl = xf(loc)
            if n in ('TP_Whaleboat_Surface',) or 'SimpleBoat' in n or (isinstance(a, unreal.StaticMeshActor) and a.static_mesh_component.static_mesh and 'SimpleBoat' in a.static_mesh_component.static_mesh.get_name()):
                nl.z = loc.z                                     # boats stay on the surface
            a.set_actor_location(nl, False, True)
            sc = a.get_actor_scale3d()
            if n == 'Terrain' or f.startswith('Props/Plants'):
                a.set_actor_scale3d(sc * S)
            elif f.startswith('Props/Objects'):
                mesh = a.static_mesh_component.static_mesh.get_name()
                k = {'SM_CessnaWreck': 2.0, 'SM_Barrel01': 2.4, 'SM_SimpleBoat': 2.6}.get(mesh, 2.5)   # to real-world size
                a.set_actor_scale3d(sc * k)
            elif n.startswith('TP_Coral'):
                a.set_actor_scale3d(sc * 1.6)
            if isinstance(a, unreal.PointLight):
                lc = a.point_light_component; lc.set_editor_property('attenuation_radius', lc.get_editor_property('attenuation_radius') * S)
        terrain.tags = list(terrain.tags) + ['SpookyScaled']
    # collision for traces
    tc = terrain.static_mesh_component
    tsm = tc.static_mesh; bs = tsm.get_editor_property('body_setup')
    if bs and bs.get_editor_property('collision_trace_flag') != unreal.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE:
        bs.set_editor_property('collision_trace_flag', unreal.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE); tsm.set_editor_property('body_setup', bs); eal.save_loaded_asset(tsm)
    tc.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION); tc.set_collision_enabled(unreal.CollisionEnabled.QUERY_AND_PHYSICS)
    tc.recreate_physics_state() if hasattr(tc, 'recreate_physics_state') else None
    # CPU ray-cast against the terrain triangles (physics collision isn't cooked in the headless commandlet)
    tris = []
    xform = terrain.get_actor_transform()
    for sec in range(tsm.get_num_sections(0)):
        try: vs, ix = unreal.ProceduralMeshLibrary.get_section_from_static_mesh(tsm, 0, sec)[:2]
        except Exception as ex: log('section %d: %s' % (sec, ex)); continue
        wv = [unreal.MathLibrary.transform_location(xform, v) for v in vs]
        for k in range(0, len(ix) - 2, 3): tris.append((wv[ix[k]], wv[ix[k + 1]], wv[ix[k + 2]]))
    CELL = 1000.0; grid = {}
    for t_ in tris:
        xs = [p.x for p in t_]; ys = [p.y for p in t_]
        for gx in range(int(min(xs) // CELL), int(max(xs) // CELL) + 1):
            for gy in range(int(min(ys) // CELL), int(max(ys) // CELL) + 1): grid.setdefault((gx, gy), []).append(t_)
    log('terrain tris %d' % len(tris))
    def ground(x, y):
        best = None
        for a_, b_, c_ in grid.get((int(x // CELL), int(y // CELL)), []):
            d = (b_.y - c_.y) * (a_.x - c_.x) + (c_.x - b_.x) * (a_.y - c_.y)
            if abs(d) < 1e-9: continue
            l1 = ((b_.y - c_.y) * (x - c_.x) + (c_.x - b_.x) * (y - c_.y)) / d
            l2 = ((c_.y - a_.y) * (x - c_.x) + (a_.x - c_.x) * (y - c_.y)) / d
            l3 = 1 - l1 - l2
            if l1 < -1e-6 or l2 < -1e-6 or l3 < -1e-6: continue
            z = l1 * a_.z + l2 * b_.z + l3 * c_.z
            if best is None or z > best: best = z
        return best
    # ---------------- snap plants / props / seabed actors with downward traces
    snapped = miss = 0
    for a in eas().get_all_level_actors():
        f = str(a.get_folder_path()); n = a.get_actor_label()
        if not (f.startswith('Props/Plants') or f.startswith('Props/Objects') or n.startswith('TP_Coral') or n == 'TP_Wreck_SSRifleStern'): continue
        if 'Boat' in n or (isinstance(a, unreal.StaticMeshActor) and 'SimpleBoat' in a.static_mesh_component.static_mesh.get_name()): continue
        l = a.get_actor_location(); z = ground(l.x, l.y)
        if z is None: miss += 1; continue
        o, e = a.get_actor_bounds(False)
        bottom = o.z - e.z; embed = {'TP_Wreck_SSRifleStern': 0.18}.get(n, 0.06) * e.z * 2
        a.set_actor_location(unreal.Vector(l.x, l.y, l.z + (z - bottom) - embed), False, True); snapped += 1
    log(f'snapped {snapped}, trace misses {miss}')
    # ---------------- seabed material instances on the terrain
    mats = tc.get_materials()
    for i, m in enumerate(mats):
        orig = None
        try:
            src = m if not m.get_name().startswith('MI_Seabed_') else m.get_editor_property('parent')
            for p in m.get_editor_property('texture_parameter_values'):
                if str(p.parameter_info.name) == 'BaseColor': orig = p.parameter_value
        except Exception: pass
        path = f'{ROOT}/Materials/Seabed/MI_Seabed_{i:02d}'
        mi = eal.load_asset(path) if eal.does_asset_exist(path) else atools.create_asset(f'MI_Seabed_{i:02d}', f'{ROOT}/Materials/Seabed', unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
        mel.set_material_instance_parent(mi, m_seabed)
        if orig and not m.get_name().startswith('MI_Seabed_'): mel.set_material_instance_texture_parameter_value(mi, 'BaseColor', orig)
        if 'metal' in m.get_name().lower(): mel.set_material_instance_vector_parameter_value(mi, 'Tint', unreal.LinearColor(0.25, 0.23, 0.21, 1))
        eal.save_loaded_asset(mi); tc.set_material(i, mi)
    # ---------------- sharks: not metallic (was the reason they rendered near-black underwater)
    for p in [] if not T('edit_shark_mats', True) else ('/Game/Shark/ThirdParty/GreatWhite92B/Materials/MI_white_shark', '/Game/Shark/ThirdParty/GreatWhite92B/Materials/MI_white_shark_001',
              '/Game/Shark/ThirdParty/Hammerhead73A/Materials/MI_body_v3'):
        if eal.does_asset_exist(p):
            mi = eal.load_asset(p); mel.set_material_instance_scalar_parameter_value(mi, 'Metallic', 0.0)
            mel.set_material_instance_scalar_parameter_value(mi, 'Roughness', T('shark_rough', 0.55)); mel.set_material_instance_vector_parameter_value(mi, 'Tint', unreal.LinearColor(*T('shark_tint', [0.5, 0.52, 0.55, 1]))); eal.save_loaded_asset(mi)
    for p, rgh in (('MI_Material_25', 1.0), ('MI_Material_26', 0.85)):
        a_ = eal.load_asset('/Game/Shark/ThirdParty/SternSSRifle/Materials/' + p)
        if a_:
            mel.set_material_instance_scalar_parameter_value(a_, 'Metallic', T('wreck_metal', 0.25))
            mel.set_material_instance_scalar_parameter_value(a_, 'Roughness', rgh)
            mel.set_material_instance_vector_parameter_value(a_, 'Tint', unreal.LinearColor(0.09, 0.08, 0.065, 1) if p == 'MI_Material_26' else unreal.LinearColor(*T('wreck_tint', [0.4, 0.38, 0.34, 1])))
            eal.save_loaded_asset(a_)
    # ---------------- reposition sharks relative to the (scaled) player start
    ps = [a for a in eas().get_all_level_actors() if isinstance(a, unreal.PlayerStart)][0]
    pl = ps.get_actor_location(); yaw = ps.get_actor_rotation().yaw
    fw = unreal.Vector(math.cos(math.radians(yaw)), math.sin(math.radians(yaw)), 0); rt = unreal.Vector(-fw.y, fw.x, 0)
    def at(d, s, z): return unreal.Vector(pl.x + fw.x * d + rt.x * s, pl.y + fw.y * d + rt.y * s, pl.z + z)
    gw = by.get('TP_GreatWhite'); hh = by.get('TP_Hammerhead')
    gw_off = T('gw_off', [1300, 120, -120, 180 - 25]); hh_off = T('hh_off', [2400, -1300, -500, 60])
    if gw: gw.set_actor_location(at(*gw_off[:3]), False, True); gw.set_actor_rotation(unreal.Rotator(T('gw_roll', 0), T('gw_pitch', 0), yaw + gw_off[3] + T('gw_mesh_yaw', 0)), True)
    if hh: hh.set_actor_location(at(*hh_off[:3]), False, True); hh.set_actor_rotation(unreal.Rotator(0, 0, yaw + hh_off[3] + T('gw_mesh_yaw', 0)), True)
    # ---------------- atmosphere
    sun = by['Sun']; slc = sun.light_component
    sun.set_actor_rotation(unreal.Rotator(0, T('sun_pitch', -72), T('sun_yaw', 35)), True)
    slc.set_intensity(T('sun_lux', 6.0)); slc.set_light_color(unreal.LinearColor(*T('sun_color', [0.75, 0.92, 1.0, 1])))
    slc.set_editor_property('light_function_material', m_lf)
    slc.set_editor_property('volumetric_scattering_intensity', T('sun_vol', 3.0)); slc.set_editor_property('cast_volumetric_shadow', True)
    try: slc.set_editor_property('enable_light_shaft_bloom', False)
    except Exception: pass
    sky = by['SkyLight']; sl = sky.light_component
    sl.set_intensity(T('sky_int', 0.25)); sl.set_light_color(unreal.LinearColor(*T('sky_color', [0.35, 0.75, 0.85, 1])))
    try: sl.set_editor_property('lower_hemisphere_is_black', True)
    except Exception: pass
    fog = by['UnderwaterFog'].component
    fog.set_editor_property('fog_density', T('fog_density', 0.035)); fog.set_editor_property('fog_height_falloff', 0.0001)
    fog.set_editor_property('fog_inscattering_luminance', unreal.LinearColor(*T('fog_color', [0.0015, 0.008, 0.011, 1])))
    fog.set_editor_property('start_distance', 0.0)
    fog.set_editor_property('enable_volumetric_fog', True)
    fog.set_editor_property('volumetric_fog_scattering_distribution', T('vf_g', 0.8))
    fog.set_editor_property('volumetric_fog_albedo', unreal.Color(*T('vf_albedo', [150, 215, 230, 255])))
    fog.set_editor_property('volumetric_fog_extinction_scale', T('vf_ext', 1.0))
    try: fog.set_editor_property('volumetric_fog_distance', 6000.0)
    except Exception as ex: log(ex)
    by['UnderwaterFog'].set_actor_location(unreal.Vector(0, 0, SURF_Z), False, True)
    # original point lights: keep, dim heavily (spooky)
    for a in eas().get_all_level_actors():
        if isinstance(a, unreal.PointLight) and str(a.get_folder_path()) == 'Lights':
            a.point_light_component.set_intensity(T('orig_light', 0.6)); a.point_light_component.set_light_color(unreal.LinearColor(0.5, 0.8, 0.85, 1))
    # water surface
    wsa = spawn(unreal.StaticMeshActor, unreal.Vector(0, 0, SURF_Z + 2), label='WaterSurface_Underside')
    wc = wsa.static_mesh_component; wc.set_static_mesh(eal.load_asset('/Engine/BasicShapes/Plane')); wc.set_material(0, m_water)
    wsa.set_actor_scale3d(unreal.Vector(7000, 7000, 1)); wc.set_cast_shadow(False); wc.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
    for k_ in ('affect_distance_field_lighting', 'affect_dynamic_indirect_lighting', 'affect_indirect_lighting_while_hidden'):
        try: wc.set_editor_property(k_, False)
        except Exception as ex: log('water %s: %s' % (k_, ex))
    try: wc.set_editor_property('emissive_light_source', False)
    except Exception: pass
    # post process
    ppv = by['PPV_Underwater']; ppv.set_editor_property('unbound', True)
    s = ppv.settings
    def setp(k, v):
        try: s.set_editor_property('override_' + k, True)
        except Exception: pass
        try: s.set_editor_property(k, v)
        except Exception as ex: log(f'pp {k}: {ex}')
    setp('auto_exposure_method', unreal.AutoExposureMethod.AEM_MANUAL); setp('auto_exposure_apply_physical_camera_exposure', False)
    setp('auto_exposure_bias', T('ev', 2.0))
    setp('bloom_intensity', 0.6); setp('bloom_threshold', 1.0)
    setp('vignette_intensity', T('vignette', 0.75)); setp('scene_fringe_intensity', T('fringe', 1.2))
    setp('film_grain_intensity', T('grain', 0.35)); setp('film_grain_intensity_shadows', 0.6)
    setp('white_temp', 6500.0); setp('scene_color_tint', unreal.LinearColor(1, 1, 1, 1))
    setp('color_saturation', unreal.Vector4(0.85, 0.9, 0.9, 1)); setp('color_contrast', unreal.Vector4(1.12, 1.12, 1.12, 1))
    setp('dynamic_global_illumination_method', unreal.DynamicGlobalIlluminationMethod.LUMEN)
    setp('reflection_method', unreal.ReflectionMethod.LUMEN)
    setp('lumen_scene_lighting_quality', 2.0); setp('lumen_final_gather_quality', 2.0)
    setp('ambient_occlusion_intensity', 0.6)
    setp('motion_blur_amount', 0.0)
    wb = unreal.WeightedBlendables(); wb.set_editor_property('array', [unreal.WeightedBlendable(1.0, m_pp)]); s.set_editor_property('weighted_blendables', wb)
    ppv.settings = s
    # flashlight (diver) at the player start; BP_DiverPawn should attach this to its camera at runtime
    fl = spawn(unreal.SpotLight, pl + fw * 30 + rt * 25 + unreal.Vector(0, 0, -15), unreal.Rotator(0, -6, yaw), 'DiverFlashlight')
    flc = fl.spot_light_component; flc.set_intensity(T('torch', 9000.0)); flc.set_editor_property('intensity_units', unreal.LightUnits.CANDELAS) if False else None
    flc.set_editor_property('inner_cone_angle', 9.0); flc.set_editor_property('outer_cone_angle', 26.0)
    flc.set_editor_property('attenuation_radius', 4500.0); flc.set_editor_property('use_temperature', True); flc.set_editor_property('temperature', 5200.0)
    flc.set_editor_property('volumetric_scattering_intensity', T('torch_vol', 2.0)); flc.set_editor_property('source_radius', 3.0)
    fl.root_component.set_editor_property('mobility', unreal.ComponentMobility.MOVABLE)
    fl.tags = ['DiverFlashlight']
    if not T('torch_on', True):
        flc.set_editor_property('visible', False); flc.set_intensity(0.0)
    # subtle ambient glow at shark spawns (and on the two placed sharks)
    spots = [a for a in eas().get_all_level_actors() if 'SharkSpawn' in [str(x) for x in a.tags]]
    for i, a in enumerate((spots + [x for x in (gw, hh) if x]) if T('shark_amb', 40.0) > 0 else []):
        p = a.get_actor_location() + unreal.Vector(0, 0, 450)
        l = spawn(unreal.PointLight, p, label=f'SharkAmbient_{i:02d}')
        c = l.point_light_component; c.set_intensity(T('shark_amb', 40.0)); c.set_light_color(unreal.LinearColor(0.35, 0.7, 0.8, 1))
        c.set_editor_property('attenuation_radius', 1400.0); c.set_cast_shadows(False); c.set_editor_property('volumetric_scattering_intensity', 0.3)
        l.root_component.set_editor_property('mobility', unreal.ComponentMobility.MOVABLE)
    # surface rim light for the sharks: a weak cool directional from above/behind with no shadows-from-surface issue
    rim = spawn(unreal.DirectionalLight, unreal.Vector(0, 0, SURF_Z + 500), unreal.Rotator(0, -50, yaw + 160), 'SurfaceRim')
    rc = rim.directional_light_component if hasattr(rim, 'directional_light_component') else rim.light_component
    rc.set_intensity(T('rim_lux', 0.8)); rc.set_editor_property('light_function_material', m_lf); rc.set_light_color(unreal.LinearColor(0.55, 0.85, 1.0, 1)); rc.set_cast_shadows(False)
    rc.set_editor_property('volumetric_scattering_intensity', 0.0)
    try: rc.set_editor_property('atmosphere_sun_light', False); rc.set_editor_property('forward_shading_priority', 0)
    except Exception: pass
    # day preset: soft upward fill = light scattered back up from the bright sand / water column
    if T('bounce_lux', 0) > 0:
        bo = spawn(unreal.DirectionalLight, unreal.Vector(0, 0, SURF_Z - 1500), unreal.Rotator(0, 65, yaw + 30), 'SeabedBounceFill')
        boc = bo.get_component_by_class(unreal.DirectionalLightComponent)
        boc.set_intensity(T('bounce_lux', 0)); boc.set_light_color(unreal.LinearColor(*T('bounce_color', [0.55, 0.8, 0.95, 1]))); boc.set_cast_shadows(False)
        boc.set_editor_property('volumetric_scattering_intensity', 0.0)
        try: boc.set_editor_property('forward_shading_priority', 0)
        except Exception: pass
    # god-ray shafts: slanted along the sun, from the surface down
    sp_, sy_ = T('sun_pitch', -72), T('sun_yaw', 35)
    tilt = 90 + sp_                     # degrees from vertical
    dirv = unreal.Vector(math.cos(math.radians(sp_)) * math.cos(math.radians(sy_)), math.cos(math.radians(sp_)) * math.sin(math.radians(sy_)), math.sin(math.radians(sp_)))
    mi_s = eal.load_asset(ROOT + '/Materials/MI_GodRayShaft') if eal.does_asset_exist(ROOT + '/Materials/MI_GodRayShaft') else atools.create_asset('MI_GodRayShaft', ROOT + '/Materials', unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    mel.set_material_instance_parent(mi_s, m_shaft); mel.set_material_instance_vector_parameter_value(mi_s, 'Axis', unreal.LinearColor(-dirv.x, -dirv.y, -dirv.z, 1)); eal.save_loaded_asset(mi_s)
    import random; random.seed(11)
    centres = [pl, by['TP_Wreck_SSRifleStern'].get_actor_location(), by['TP_Whaleboat_Surface'].get_actor_location()]
    cyl = eal.load_asset('/Engine/BasicShapes/Cylinder'); nsh = 0
    for cc in centres:
        for j in range(T('shafts_per', 9)):
            L = 3400.0; w = random.uniform(70, 300)
            top = unreal.Vector(cc.x + random.uniform(-2200, 2200), cc.y + random.uniform(-2200, 2200), SURF_Z)
            mid = top + dirv * (L * 0.5)
            a_ = spawn(unreal.StaticMeshActor, mid, unreal.Rotator(0, 0, 0), f'GodRay_{nsh:02d}'); nsh += 1
            c_ = a_.static_mesh_component; c_.set_static_mesh(cyl); c_.set_material(0, mi_s)
            c_.set_cast_shadow(False); c_.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
            try: c_.set_editor_property('affect_distance_field_lighting', False)
            except Exception: pass
            a_.set_actor_rotation(unreal.MathLibrary.make_rot_from_z(unreal.Vector(-dirv.x, -dirv.y, -dirv.z)), True)
            a_.set_actor_scale3d(unreal.Vector(w / 100, w / 100, L / 100))
    # marine snow (camera-wrapped, one mesh) and bubble columns
    if sm_snow:
        sn = spawn(unreal.StaticMeshActor, unreal.Vector(0, 0, 0), label='MarineSnow'); sn.static_mesh_component.set_static_mesh(sm_snow)
        sn.static_mesh_component.set_cast_shadow(False); sn.static_mesh_component.set_editor_property('bounds_scale', 1.0); sn.static_mesh_component.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
        sn.root_component.set_editor_property('mobility', unreal.ComponentMobility.MOVABLE)
    bub_spots = []
    if 'TP_Wreck_SSRifleStern' in by: bub_spots.append(by['TP_Wreck_SSRifleStern'].get_actor_location())
    for a in eas().get_all_level_actors():
        if isinstance(a, unreal.StaticMeshActor) and a.static_mesh_component.static_mesh and 'Cessna' in a.static_mesh_component.static_mesh.get_name(): bub_spots.append(a.get_actor_location())
    bub_spots.append(pl + fw * 400 + rt * 60 + unreal.Vector(0, 0, -150))
    for i, p in enumerate(bub_spots):
        if not sm_bub: break
        b = spawn(unreal.StaticMeshActor, p, label=f'Bubbles_{i:02d}'); b.static_mesh_component.set_static_mesh(sm_bub)
        b.static_mesh_component.set_cast_shadow(False); b.static_mesh_component.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
        b.root_component.set_editor_property('mobility', unreal.ComponentMobility.MOVABLE)
        if i == len(bub_spots) - 1: b.tags = ['DiverBubbles']
    # ambience
    if drone:
        am = spawn(unreal.AmbientSound, pl, label='Ambience_DeepDrone'); ac = am.get_component_by_class(unreal.AudioComponent)
        ac.set_sound(drone); ac.set_editor_property('auto_activate', True); ac.set_editor_property('volume_multiplier', T('drone_vol', 0.8))
    unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()
    info = {'player_start': [pl.x, pl.y, pl.z, yaw]}
    for a in eas().get_all_level_actors():
        n = a.get_actor_label()
        if n in ('TP_GreatWhite', 'TP_Hammerhead', 'TP_Wreck_SSRifleStern', 'TP_Whaleboat_Surface', 'Terrain') or (isinstance(a, unreal.StaticMeshActor) and a.static_mesh_component.static_mesh and 'Cessna' in a.static_mesh_component.static_mesh.get_name()):
            o, e = a.get_actor_bounds(False); r = a.get_actor_rotation()
            info[n] = [round(o.x), round(o.y), round(o.z), round(e.x), round(e.y), round(e.z), round(r.yaw, 1)]
    info['ground_at_ps'] = ground(pl.x, pl.y)
    json.dump(info, open(str(_CR_WORK / 'layout_after.json'), 'w'), indent=1)
    log('LAYOUT ' + json.dumps(info)); log('done')

main()
