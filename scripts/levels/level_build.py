"""Batch level import for the Shark! remake (PERSONAL USE ONLY). Headless:
UnrealEditor-Cmd SharkRemake.uproject -run=pythonscript -script="<LOCAL_BUILD_ROOT>/SharkRemake/levels/level_build.py" (reads run.json)
run.json: {"mode": "common"} builds shared water/storm assets in /Game/Shark/Water and the original sharks in /Game/Shark/Levels/Common;
          {"mode": "level", "level": "crack_canyon"} builds /Game/Shark/Maps/L_<Name> from export/<level>/ at 1:1.
Writes only: /Game/Shark/Water, /Game/Shark/Levels/..., /Game/Shark/Maps/L_<Name> (never L_HawaiiWreck, Core or config)."""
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
import unreal, os, json, math, random
D = str(_CR_WORK / 'levels')
RUN = json.load(open(D + '/run.json')); CFG = json.load(open(D + '/levels_cfg.json'))
SP = D + '/spooky_build.py'; FB = D + '/faithful_build.py'
src = open(SP).read(); src = src[:src.index('\ndef main():')]
exec(compile(src, SP, 'exec'), globals())
fsrc = open(FB).read(); fsrc = fsrc[fsrc.index('WAVE_HLSL ='):fsrc.index('\ndef main():')]
W, WX = {}, {}
exec(compile(fsrc, FB, 'exec'), globals())
ROOT = '/Game/Shark/Water'; SRC = D + '/tex'; S = 1.0
FORBID = ('/Game/Shark/Core',)
def L(m): unreal.log('[levels] ' + str(m))
def assets(folder, cls):
    out = []
    if not eal.does_directory_exist(folder): return out
    for p in eal.list_assets(folder, recursive=True, include_folder=False):
        d = eal.find_asset_data(p)
        if str(d.asset_class_path.asset_name) == cls: out.append(d.get_asset())
    return out
def imp_glb(path, dest):
    assert not dest.startswith(FORBID)
    t = unreal.AssetImportTask(); t.filename = path; t.destination_path = dest; t.automated = True; t.replace_existing = True; t.save = True
    atools.import_asset_tasks([t]); return list(t.imported_object_paths)
def imp_wav(fn, dest, loop=False):
    p = dest + '/' + os.path.splitext(fn)[0]
    if eal.does_asset_exist(p): return eal.load_asset(p)
    imp_glb(D + '/audio/' + fn, dest); a = eal.load_asset(p)
    if a and loop: a.set_editor_property('looping', True); eal.save_loaded_asset(a)
    return a
def mi(parent, path, scal={}, vec={}):
    assert not path.startswith(FORBID)
    pkg, name = path.rsplit('/', 1)
    m = eal.load_asset(path) if eal.does_asset_exist(path) else atools.create_asset(name, pkg, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    mel.set_material_instance_parent(m, parent)
    for k, v in scal.items(): mel.set_material_instance_scalar_parameter_value(m, k, float(v))
    for k, v in vec.items(): mel.set_material_instance_vector_parameter_value(m, k, unreal.LinearColor(*(list(v) + [1])[:4]))
    eal.save_loaded_asset(m); return m

# ------------------------------------------------------------------ shared assets
def build_mpc():
    p = ROOT + '/MPC_Storm'
    if eal.does_asset_exist(p): return eal.load_asset(p)
    m = atools.create_asset('MPC_Storm', ROOT, unreal.MaterialParameterCollection, unreal.MaterialParameterCollectionFactoryNew())
    sp_ = unreal.CollectionScalarParameter(); sp_.set_editor_property('parameter_name', 'Flash'); sp_.set_editor_property('default_value', 0.0)
    m.set_editor_property('scalar_parameters', [sp_]); eal.save_loaded_asset(m); return m
def build_storm_sky(mpc):
    g = G(ROOT + '/Materials/M_StormSky', shading=unreal.MaterialShadingModel.MSM_UNLIT, two_sided=True)
    cv = g.e(unreal.MaterialExpressionCameraVectorWS); tm = g.e(unreal.MaterialExpressionTime)
    fl = g.e(unreal.MaterialExpressionCollectionParameter, collection=mpc, parameter_name='Flash')
    code = '''
float3 d = normalize(-V); float h = saturate(d.z);
float2 p = d.xy / max(d.z + 0.08, 0.02) * 1.6 + float2(t * 0.02, t * 0.013);
float n = 0, a = 0.5;
for (int i = 0; i < 6; i++) { float2 q = p * exp2(i); float2 ip = floor(q), fp = frac(q); fp = fp*fp*(3-2*fp);
  float h00 = frac(sin(dot(ip, float2(127.1, 311.7))) * 43758.5); float h10 = frac(sin(dot(ip + float2(1,0), float2(127.1, 311.7))) * 43758.5);
  float h01 = frac(sin(dot(ip + float2(0,1), float2(127.1, 311.7))) * 43758.5); float h11 = frac(sin(dot(ip + float2(1,1), float2(127.1, 311.7))) * 43758.5);
  n += a * lerp(lerp(h00, h10, fp.x), lerp(h01, h11, fp.x), fp.y); a *= 0.5; }
float cl = smoothstep(0.35, 0.8, n);
float3 base = lerp(float3(0.035, 0.04, 0.05), float3(0.012, 0.014, 0.02), cl) * K;
float3 fla = float3(0.6, 0.65, 0.8) * F * (0.4 + 1.6 * (1 - cl)) * (0.5 + h);
return (base + fla) * (0.6 + 0.4 * h) + float3(0.02, 0.022, 0.03) * K * (1 - h);'''
    o = g.custom(code, [('V', cv), ('t', tm), ('F', fl), ('K', g.sp('Brightness', 1.0))]); g.out(o, MP.MP_EMISSIVE_COLOR)
    return g.done()
def build_rain():
    g = G(ROOT + '/Materials/M_Rain', blend=unreal.BlendMode.BLEND_TRANSLUCENT, shading=unreal.MaterialShadingModel.MSM_UNLIT, two_sided=True)
    wp = g.e(unreal.MaterialExpressionWorldPosition); tm = g.e(unreal.MaterialExpressionTime); cp = g.e(unreal.MaterialExpressionCameraPositionWS)
    uv0 = g.e(unreal.MaterialExpressionTextureCoordinate, coordinate_index=0); uv1 = g.e(unreal.MaterialExpressionTextureCoordinate, coordinate_index=1)
    rx = g.e(unreal.MaterialExpressionTransform, transform_source_type=unreal.MaterialVectorCoordTransformSource.TRANSFORMSOURCE_VIEW, transform_type=unreal.MaterialVectorCoordTransform.TRANSFORM_WORLD)
    g.c(g.e(unreal.MaterialExpressionConstant3Vector, constant=unreal.LinearColor(1, 0, 0, 0)), rx)
    code = '''
float r = U1.x; float B = 1500.0;
float3 fall = float3(t * 180.0, t * 60.0, -t * 900.0);       // wind-driven fall
float3 rel = P + float3(r*B, frac(r*7.13)*B, frac(r*3.71)*B) + fall - Cam;
float3 w = rel - B*floor(rel/B + 0.5);
if (max(abs(w.x), max(abs(w.y), abs(w.z))) > 0.45*B) return (Cam + w) - P;   // s28k WRAPKEEP: zero-size flake at its own wrapped spot (was s12d WRAPTEAR corner collapse -> 15-26 m motion vectors = thin white lines)
float3 bb = U0.x * R * 0.25 + float3(0.12, 0.04, 0.6) * U0.y * 40.0;   // thin streak along the fall direction
return (Cam + w + bb) - P;'''
    g.out(g.custom(code, [('P', wp), ('t', tm), ('Cam', cp), ('U0', uv0), ('U1', uv1), ('R', rx)]), MP.MP_WORLD_POSITION_OFFSET)
    op = g.custom('return (W.z > SZ ? 1.0 : 0.0) * Op * (1 - abs(U.y)) * (1 - abs(U.x));', [('W', g.e(unreal.MaterialExpressionWorldPosition)), ('SZ', g.sp('SurfaceZ', 25.0)), ('U', uv0), ('Op', g.sp('Opacity', 0.35))], unreal.CustomMaterialOutputType.CMOT_FLOAT1)
    g.out(op, MP.MP_OPACITY); g.out(g.vp('Color', (0.5, 0.55, 0.6, 1)), MP.MP_EMISSIVE_COLOR)
    return g.done()
def build_storm_bp(mpc, thunders):
    import sys; sys.path.insert(0, str(_CR_CB)); import dsl
    T_ = dsl.types(); R, B = T_['real'], T_['bool']
    bp = dsl.new_bp(ROOT, 'BP_Storm', unreal.Actor)
    lc = dsl.comp(bp, unreal.DirectionalLightComponent, 'Lightning')
    try:
        lc.set_editor_property('intensity', 0.0); lc.set_editor_property('light_color', unreal.Color(200, 210, 255, 255)); lc.set_editor_property('cast_shadows', False)
        lc.set_editor_property('mobility', unreal.ComponentMobility.MOVABLE); lc.set_editor_property('relative_rotation', unreal.Rotator(0, -55, 40))
    except Exception as ex: L('lc %s' % ex)
    for n, d in (('FlashesPerMin', '6'), ('FlashLux', '12'), ('NextFlash', '3'), ('FlashT', '-100'), ('ThunderAt', '-1'), ('Now', '0'), ('Fl', '0')): dsl.var(bp, n, R, d)
    dsl.var(bp, 'MPC', BEL_ref(unreal.MaterialParameterCollection), '')
    dsl.var(bp, 'Thunder', unreal.BlueprintEditorLibrary.get_array_type(BEL_ref(unreal.SoundBase)) if hasattr(unreal.BlueprintEditorLibrary, 'get_array_type') else BEL_ref(unreal.SoundBase), '')
    unreal.BlueprintEditorLibrary.compile_blueprint(bp)
    g = dsl.evg(bp); ev = g.event('ReceiveTick')
    KM = '/Script/Engine.KismetMathLibrary'
    g.set('Now', g.now())
    def flash():
        g.set('FlashT', g.get('Now')); g.set('ThunderAt', g.expr('Now + 0.4 + 2.6 * r', r=g.pure(KM + ':RandomFloat')))
        g.set('NextFlash', g.expr('Now + (60.0 / max(f, 0.1)) * (0.4 + 1.2 * r)', f=g.get('FlashesPerMin'), r=g.pure(KM + ':RandomFloat')))
    g.IF(g.expr('Now > NextFlash'), flash)
    # flash envelope with a double flicker
    # underwater falloff: light from a surface flash is absorbed with camera depth (MPC CameraDepthCm, >0 below the surface): e-fold every 9 m, floor 3%
    # camera depth below the water surface (surface z = 25 map units x 1.5 = 37.5 cm in every level)
    cam_ = g.pure('/Script/Engine.PlayerCameraManager:GetCameraLocation', self=g.pure('/Script/Engine.GameplayStatics:GetPlayerCameraManager', PlayerIndex=0))
    cd_ = g.expr('37.5 - z', z=g.brk(cam_)['Z'])
    g.set('Fl', g.expr('max(0.0, 1.0 - (Now - FlashT) * 3.0) * (0.55 + 0.45 * abs(sin((Now - FlashT) * 40.0)))'))
    dk_ = g.pure(KM + ':FClamp', Value=g.pure(KM + ':Exp', A=g.expr('0.0 - d / 900.0', d=cd_)), Min=0.03, Max=1.0)
    g.set('Fl', g.expr('Fl * k', k=dk_))
    g.call('/Script/Engine.KismetMaterialLibrary:SetScalarParameterValue', Collection=g.get('MPC'), ParameterName='Flash', ParameterValue=g.get('Fl'))
    g.call('/Script/Engine.LightComponent:SetIntensity', self=g.get('Lightning'), NewIntensity=g.expr('Fl * FlashLux'))
    def thunder():
        g.set('ThunderAt', -1.0)
        th = g.get('Thunder')
        try:
            ln = g.pure('/Script/Engine.KismetArrayLibrary:Array_Length', TargetArray=th)
            it = g.pure('/Script/Engine.KismetArrayLibrary:Array_Get', TargetArray=g.get('Thunder'), Index=g.pure(KM + ':RandomIntegerInRange', Min=0, Max=g.expr('n - 1', n=ln)))
            g.play(it['Item'], 1.0)
        except Exception as ex: L('thunder arr %s' % ex); g.play(th, 1.0)
    g.IF(g.expr('(ThunderAt > 0.0) && (Now > ThunderAt)'), thunder)
    unreal.BlueprintEditorLibrary.compile_blueprint(bp)
    cdo = unreal.get_default_object(bp.generated_class())
    cdo.set_editor_property('MPC', mpc)
    try: cdo.set_editor_property('Thunder', thunders)
    except Exception: cdo.set_editor_property('Thunder', thunders[0])
    eal.save_loaded_asset(bp); L('BP_Storm errors %s' % dsl.errors(bp)); return bp
def BEL_ref(cls): return unreal.BlueprintEditorLibrary.get_object_reference_type(cls) if hasattr(unreal.BlueprintEditorLibrary, 'get_object_reference_type') else None

def common():
    ct = tex('T_Caustics.png', 'gray'); wn = tex('T_WaterNormal.png', 'normal')
    build_caustics_lf(ct); build_surface(wn); build_pp_faithful(); build_shaft(ct); build_sky_mat(ct)
    m_snow = build_particle('M_MarineSnow', 'snow'); m_bub = build_particle('M_Bubbles', 'bubble')
    particle_mesh('SM_MarineSnow.glb', m_snow, (200000, 200000, 200000)); particle_mesh('SM_BubbleColumn.glb', m_bub, (300, 300, 600))
    mpc = build_mpc(); build_storm_sky(mpc); m_rain = build_rain()
    if not assets(ROOT + '/Meshes/SM_Rain', 'StaticMesh'):
        imp_glb(SRC + '/SM_MarineSnow.glb', ROOT + '/Meshes/SM_Rain')
    for sm in assets(ROOT + '/Meshes/SM_Rain', 'StaticMesh'):
        sm.set_material(0, m_rain)
        try: sm.set_editor_property('positive_bounds_extension', unreal.Vector(200000, 200000, 200000)); sm.set_editor_property('negative_bounds_extension', unreal.Vector(200000, 200000, 200000))
        except Exception: pass
        eal.save_loaded_asset(sm)
    if not assets(ROOT + '/Meshes/SM_WaterGrid', 'StaticMesh'): imp_glb(SRC + '/SM_WaterGrid.glb', ROOT + '/Meshes/SM_WaterGrid')
    grid = assets(ROOT + '/Meshes/SM_WaterGrid', 'StaticMesh')[0]
    try:
        ns = grid.get_editor_property('nanite_settings'); ns.set_editor_property('enabled', False); grid.set_editor_property('nanite_settings', ns)
        grid.set_editor_property('positive_bounds_extension', unreal.Vector(0, 0, 400)); grid.set_editor_property('negative_bounds_extension', unreal.Vector(0, 0, 400))
    except Exception as ex: L(ex)
    eal.save_loaded_asset(grid)
    for k in range(1, 10):
        if not assets(f'{ROOT}/Sky/SM_SkyBox_sky{k}', 'StaticMesh'): imp_glb(f'{SRC}/SM_SkyBox_sky{k}.glb', f'{ROOT}/Sky/SM_SkyBox_sky{k}')
        texs = {t.get_name(): t for t in assets(f'{ROOT}/Sky/SM_SkyBox_sky{k}', 'Texture2D')}
        order_ = ['side1', 'side2', 'side3', 'side4', 'top']
        for sm in assets(f'{ROOT}/Sky/SM_SkyBox_sky{k}', 'StaticMesh'):
            tx = texs.get(f'SM_SkyBox_sky{k}_texture_%d' % order_.index(sm.get_name())) if sm.get_name() in order_ else None
            if tx:
                tx.set_editor_property('address_x', unreal.TextureAddress.TA_CLAMP); tx.set_editor_property('address_y', unreal.TextureAddress.TA_CLAMP); eal.save_loaded_asset(tx)
            m = mi(eal.load_asset(ROOT + '/Materials/M_SkyBoxOriginal'), f'{ROOT}/Sky/MI_Sky{k}_{sm.get_name()}')
            if tx: mel.set_material_instance_texture_parameter_value(m, 'Sky', tx); eal.save_loaded_asset(m)
            sm.set_material(0, m); eal.save_loaded_asset(sm)
    th = [imp_wav(f'S_Thunder0{i}.wav', ROOT + '/Audio') for i in (1, 2, 3)]
    imp_wav('S_RainLoop.wav', ROOT + '/Audio', True); imp_wav('S_amb_wind.wav', ROOT + '/Audio', True)
    build_storm_bp(mpc, th)
    # original sharks (blue already exists in /Game/Shark/Characters)
    for f in sorted(os.listdir(D + '/export/Common/Props')):
        n = f[:-4]
        if not assets('/Game/Shark/Levels/Common/Sharks/' + n, 'SkeletalMesh'): imp_glb(f'{D}/export/Common/Props/{f}', '/Game/Shark/Levels/Common/Sharks/' + n)
    build_lvl_master(MASTER_O, False); build_lvl_master(MASTER_M, True)
    L('common done')

SHARK_MESH = {'blue': '/Game/Shark/Characters/SK_BlueShark'}
for s, n in [('bull', 'Bull'), ('hammer', 'Hammer'), ('lemon', 'Lemon'), ('mako', 'Mako'), ('mega', 'Mega'), ('tiger', 'Tiger'), ('white', 'White'), ('wtip', 'Whitetip')]:
    SHARK_MESH[s] = f'/Game/Shark/Levels/Common/Sharks/SK_{n}Shark'

MASTER_O, MASTER_M = '/Game/Shark/Levels/Common/Materials/M_LvlMaster', '/Game/Shark/Levels/Common/Materials/M_LvlMaster_Masked'
def build_lvl_master(path, masked):
    """Same as Hawaii's M_ShkMaster (original texture x Tint, rough 0.85, spec 0.3, two-sided cutout for plants) plus
    Emissive = texture x Ambient: stands in for the original baked vertex lighting so night levels aren't black silhouettes."""
    g = G(path, blend=unreal.BlendMode.BLEND_MASKED if masked else None, two_sided=masked)
    dt = eal.load_asset('/Engine/EngineResources/DefaultTexture')
    t = g.tp('BaseColor', dt); tint = g.vp('Tint', (1, 1, 1, 1)); amb = g.sp('Ambient', 0.3); ac = g.vp('AmbientColor', (1, 1, 1, 1))
    bc = g.e(unreal.MaterialExpressionMultiply); g.c(t, bc, 'A', 'RGB'); g.c(tint, bc, 'B'); g.out(bc, MP.MP_BASE_COLOR)
    em1 = g.e(unreal.MaterialExpressionMultiply); g.c(bc, em1, 'A'); g.c(amb, em1, 'B')
    em = g.e(unreal.MaterialExpressionMultiply); g.c(em1, em, 'A'); g.c(ac, em, 'B'); g.out(em, MP.MP_EMISSIVE_COLOR)
    g.out(g.sp('Roughness', 0.85), MP.MP_ROUGHNESS); g.out(g.sp('Specular', 0.3), MP.MP_SPECULAR)
    if masked: g.out(t, MP.MP_OPACITY_MASK, 'A'); g.m.set_editor_property('opacity_mask_clip_value', 0.5)
    # life: plant sway (height-weighted, roots fixed, phase by position) and boat bob/roll; both 0 by default
    wpo = g.custom('''
float3 rel = P - O;
float ph = dot(O.xy, float2(0.0013, 0.0021));
float h = saturate(rel.z / max(SH, 1.0));
float3 sway = float3(sin(t * 0.55 + ph) + 0.35 * sin(t * 1.3 + ph * 2.1), cos(t * 0.45 + ph * 1.7) + 0.3 * sin(t * 1.1 + ph), 0.0) * Sway * 28.0 * h * h;
float r = Bob * 0.035 * sin(t * 0.9 + ph);
float p = Bob * 0.025 * sin(t * 0.7 + ph * 1.3 + 1.0);
float3 bob = float3(-rel.z * p, -rel.z * r, rel.y * r + rel.x * p + Bob * 12.0 * sin(t * 0.8 + ph));
return sway + bob;''', [('P', g.e(unreal.MaterialExpressionWorldPosition)), ('O', g.e(unreal.MaterialExpressionObjectPositionWS)), ('t', g.e(unreal.MaterialExpressionTime)),
                       ('Sway', g.sp('Sway', 0.0)), ('SH', g.sp('SwayHeight', 600.0)), ('Bob', g.sp('Bob', 0.0))])
    g.out(wpo, MP.MP_WORLD_POSITION_OFFSET)
    for f in ('used_with_skeletal_mesh', 'used_with_morph_targets', 'used_with_instanced_static_meshes'): g.m.set_editor_property(f, True)
    return g.done()
# ============================================================================================================
# FIXMATS SKIP GUARD (2026-11-01, HLA/Clint hard gate) -- DO NOT REMOVE / DO NOT WIDEN fix_materials PAST THIS.
# The S2 L_SunkenCity level_build (13:26 CT) ran fix_materials over /Game/Shark/Levels/Common/Sharks and
# re-pointed all 9 LIVE shark rigs (SK_*Shark_Rig) to Common MI_MI_* and rewrote the main0 MIs, wiping the
# LIVE S6 shark materials (MaterialsS6/MI_*_S6_*). Repaired by sc2fix (backups/pre_sc2fix_20261101_133617).
# fix_materials must NEVER touch shark skeletal meshes, their material slots, or the Common material MIs
# the rigs still reference (e.g. Common/Materials/MI_shark_white_main0, MI_shark_mega_main0).
# Shark materials are owned by the S6 art lane only.
# ============================================================================================================
FIXMATS_PROTECTED_PREFIXES = (
    '/Game/Shark/Levels/Common/Sharks',      # all 9 shark rigs + their MaterialsS6 (LIVE S6 mats)
    '/Game/Shark/Characters',                # player shark SK_BlueShark (+ its mats)
    '/Game/Shark/Levels/Common/Materials/',  # Common MIs (MI_shark_*_main0 etc. still LIVE on rigs); M_LvlMaster lives here but is built by build_lvl_master, not fix_materials
)
def _fixmats_protected(path):
    """True if a content path (folder, asset, or object path) is under a FIXMATS_PROTECTED_PREFIXES entry. Pure python (no unreal)."""
    p = str(path or '').split('.')[0].rstrip('/')
    for x in FIXMATS_PROTECTED_PREFIXES:
        xb = x.rstrip('/')
        if p == xb or p.startswith(xb + '/'): return True
    return False

def fix_materials(folders, mat_dir, masked_names=(), ambient=0.3):
    """Original-texture materials like Hawaii: one MI per original .shd (slot), parent M_ShkMaster / M_ShkMaster_Masked
    (two-sided cutout for plants). Interchange's glTF MIs multiply by the exported vertex colour, which renders black."""
    # FIXMATS SKIP GUARD: never write MIs into a protected dir, never walk protected folders/meshes (S6 LIVE shark mats)
    if _fixmats_protected(mat_dir + '/MI_x'):
        L(f'FIXMATS SKIP: mat_dir {mat_dir} is protected (S6 LIVE shark mats) - fix_materials refused'); return
    skip = [fo for fo in folders if _fixmats_protected(fo)]
    if skip: L(f'FIXMATS SKIP: protected folders not touched (S6 LIVE shark mats): {skip}')
    folders = [fo for fo in folders if not _fixmats_protected(fo)]
    mo, mm = eal.load_asset(MASTER_O), eal.load_asset(MASTER_M); made = 0; miss = []
    cache = {}
    for fo in folders:
        for cls in ('StaticMesh', 'SkeletalMesh'):
            for m in assets(fo, cls):
                if cls == 'SkeletalMesh' or _fixmats_protected(m.get_path_name()):   # FIXMATS SKIP GUARD: no skeletal meshes (sharks) ever
                    L(f'FIXMATS SKIP: {cls} {m.get_path_name()} not touched'); continue
                slots = m.get_editor_property('static_materials') if cls == 'StaticMesh' else m.get_editor_property('materials')
                new = []
                for i, sl in enumerate(slots):
                    cur = sl.material_interface; slot = str(sl.material_slot_name)
                    if cur and _fixmats_protected(cur.get_path_name()):   # FIXMATS SKIP GUARD: slot already on a protected (shark/S6/Common) MI - leave it
                        new.append(sl); continue
                    tex = None; two = False
                    if isinstance(cur, unreal.MaterialInstance):
                        for tp in cur.get_editor_property('texture_parameter_values'):
                            if 'BaseColor' in str(tp.parameter_info.name) and tp.parameter_value: tex = tp.parameter_value
                        par = cur.get_editor_property('parent'); pn = par.get_name() if par else ''
                        two = ('Mask' in pn) or ('DS' in pn) or ('TwoSided' in pn) or ('Blend' in pn)
                    masked = two or slot in masked_names
                    key = slot
                    if key not in cache:
                        path = f'{mat_dir}/MI_{slot[2:] if slot.startswith("M_") else slot}'
                        x = mi(mm if masked else mo, path, dict(Roughness=0.85, Specular=0.3, Ambient=ambient))
                        if tex: mel.set_material_instance_texture_parameter_value(x, 'BaseColor', tex)
                        else: miss.append(slot)
                        eal.save_loaded_asset(x); cache[key] = x; made += 1
                    if cls == 'StaticMesh': m.set_material(i, cache[key])
                    else: sl.set_editor_property('material_interface', cache[key])
                    new.append(sl)
                if cls == 'SkeletalMesh': m.set_editor_property('materials', new)
                eal.save_loaded_asset(m)
    L(f'materials {folders}: {made} MIs, no texture: {miss}')

def _lum(c): return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
def natural(c, lo, hi):
    """keep the original hue but clamp brightness into [lo, hi] (max channel) and pull extreme saturation toward natural sea water"""
    c = [max(float(x), 1e-5) for x in c[:3]]; mx = max(c)
    k = min(max(mx, lo), hi) / mx; c = [x * k for x in c]
    b = c[2]; c[1] = max(c[1], 0.30 * b); c[0] = max(c[0], 0.08 * b)        # no pure electric blue / magenta
    mx = max(c); c = [x * min(max(mx, lo), hi) / mx for x in c]
    return c

def level(key):
    c = CFG[key]; N = c['Name']; P = c['preset']; LV = c['map']; base = f'/Game/Shark/Levels/{N}'
    assert LV.startswith('/Game/Shark/Maps/L_')
    ex = f'{D}/export/{key}'; lay = json.load(open(f'{ex}/Maps/L_{N}_Layout.json'))
    P = dict(P); WS = float(c.get('world_scale', 1.0)); night0 = P.get('weather', {}).get('type') in ('clear_night', 'storm')
    lo, hi = (0.012, 0.035) if night0 else (0.08, 0.22)
    if night0:   # night water: original hue pulled toward a natural deep navy (no purple / electric blue)
        for k_ in ('murk_deep', 'murk_shallow', 'fog_color'):
            c_ = [max(x, 1e-5) for x in P[k_][:3]]; m_ = max(c_); NV = (0.05, 0.35, 1.0)
            P[k_] = [0.2 * x + 0.8 * n * m_ for x, n in zip(c_, NV)] + [1]
    ORIG = {"africa_reef": [0, 79, 71], "ajanta_temple": [0, 60, 52], "california_beach": [33, 93, 91], "caribic_reef": [0, 63, 70], "rhodos_temple": [0, 45, 51], "tahiti_island": [0, 64, 60]}
    if key in ORIG:   # cut the cyan washout: water colour straight from the original fog_color (sRGB 0-255 -> linear)
        _l = [((v / 255.0 + 0.055) / 1.055) ** 2.4 for v in ORIG[key]]
        P['murk_deep'] = [x * 0.8 for x in _l] + [1]; P['fog_color'] = list(_l) + [1]; P['murk_shallow'] = [x * 1.7 for x in _l] + [1]
        lo, hi = 0.03, 0.12
    P['murk_deep'] = natural(P['murk_deep'], lo, hi); P['murk_shallow'] = natural(P['murk_shallow'], lo * 2.0, hi * 1.6); P['fog_color'] = natural(P['fog_color'], lo, hi * 0.9)
    if P['absorb'][1] > 0.08 or P['absorb'][2] < 0.01: P['absorb'] = [0.14, 0.035, 0.022, 1]
    FAR = {"africa_reef": 8000.0, "ajanta_temple": 9000.001, "australia_reef": 8000.0, "california_beach": 12000.021, "caribic_reef": 8000.0, "caribic_wreck": 10000.001, "crack_canyon": 10000.001, "cuba_caves": 8000.0, "florida_platform": 2500.0, "hawaii_wreck": 6000.0, "map_ui": 1750.0, "monterey_reef": 8000.0, "mystery": 7000.0, "palau_reef": 8000.0, "profile": 8000.0, "rhodos_temple": 1800.0, "rock_gate": 8000.0, "sharkopedia": 2050000.25, "tahiti_island": 9000.001}
    P['murk'] = 3.5 / (FAR.get(key, 8000.0) * WS / 100.0); P['depth_darken'] = P.get('depth_darken', 0.012) / WS; P['murk_replace'] = 1.0
    SZ = float(c['surf_z']); Wv = P.get('waves', {}); Wx = P.get('weather', {}); storm = Wx.get('type') == 'storm'
    # 1. import terrain + props
    if RUN.get('reimport_terrain') or not assets(base + '/Terrain', 'StaticMesh'): imp_glb(f'{ex}/Maps/SM_{N}_Terrain.glb', base + '/Terrain')
    for f in sorted(os.listdir(ex + '/Props')):
        if f.startswith('SK_'): continue
        if not assets(f'{base}/Props/{f[:-4]}', 'StaticMesh'): imp_glb(f'{ex}/Props/{f}', f'{base}/Props/{f[:-4]}')
    meshes = {m.get_name(): m for m in assets(base + '/Props', 'StaticMesh')}
    terrain = assets(base + '/Terrain', 'StaticMesh')[0]
    # FIXMATS SKIP GUARD (2026-11-01): the Common/Sharks fix_materials call was removed - it wiped the LIVE S6 shark mats on all 9 rigs.
    # was: fix_materials(['/Game/Shark/Levels/Common/Sharks'], '/Game/Shark/Levels/Common/Materials', ambient=0.2)
    mjs = json.load(open(f'{ex}/material_and_anim_map.json'))['materials']
    fix_materials([base + '/Terrain', base + '/Props'], base + '/Materials', set(e['material'] for e in mjs if e['masked']), ambient=0.4 if night0 else 0.2)
    # 2. per-level water material instances
    _o, _e = terrain.get_bounds().origin, terrain.get_bounds().box_extent
    EDGE_M = min(FAR.get(key, 8000.0) * WS / 100.0, max(_e.x, _e.y) / 100.0)
    W_ = ROOT + '/Materials/'
    _p, _y = math.radians(P.get('sun_pitch', -60)), math.radians(P.get('sun_yaw', 30))
    sund = (-math.cos(_p) * math.cos(_y), -math.cos(_p) * math.sin(_y), -math.sin(_p))
    wv = dict(WaveAmpCm=Wv.get('amp', 10), WaveLenCm=Wv.get('wavelength', 1200), WaveSpeed=min(Wv.get('speed', 1.0), 1.5) * 0.6, Steep=Wv.get('steep', 0.3))
    night = Wx.get('type') in ('clear_night', 'storm')
    sky_h = [0.05, 0.06, 0.08] if night else ([0.85, 0.6, 0.4] if Wx.get('type') == 'clear_sunset' else ([0.6, 0.62, 0.65] if Wx.get('type') == 'overcast_haze' else [0.75, 0.85, 0.95]))
    sky_z = [0.01, 0.015, 0.03] if night else ([0.3, 0.35, 0.6] if Wx.get('type') == 'clear_sunset' else ([0.45, 0.48, 0.52] if Wx.get('type') == 'overcast_haze' else [0.25, 0.5, 0.95]))
    m_surf = mi(eal.load_asset(W_ + 'M_WaterSurface_Faithful'), f'{base}/Water/MI_WaterSurface', dict(wv, SkyIntensity=P.get('sky_window', 1.2), SunIntensity=0 if night else P.get('sun_disc', 20), AirSkyExposure=0.25 if night else (0.45 if key in ORIG or key == 'cuba_caves' else 1.0), MurkPerM=P['murk'], EdgeDistM=EDGE_M),
                dict(SkyHorizon=sky_h, SkyZenith=sky_z, WaterBody=[x * 2.5 for x in P.get('murk_deep', [0.01, 0.14, 0.28])[:3]], TIRColor=[x * 1.1 for x in P['murk_deep'][:3]], SunDirToward=sund, MurkDeep=P['murk_deep'][:3], MurkShallow=P['murk_shallow'][:3]))
    m_pp = mi(eal.load_asset(W_ + 'M_PP_Water_Faithful'), f'{base}/Water/MI_PP_Water', dict(wv, EdgeDistM=EDGE_M, MurkPerM=P.get('murk', 0.075), SurfaceZ=SZ, DepthDarkenPerM=P.get('depth_darken', 0.012), Replace=P.get('murk_replace', 0.8)),
              dict(AbsorptionPerM=P['absorb'][:3], MurkDeep=P['murk_deep'][:3], MurkShallow=P['murk_shallow'][:3]))
    import sys as _sys; _sys.path.insert(0, D); import fog_pass; fog_pass.apply_level(key, m_pp, m_surf); eal.save_loaded_asset(m_pp); eal.save_loaded_asset(m_surf)   # fix30: original EXP2 fog post-pass
    m_lf = mi(eal.load_asset(W_ + 'M_Caustics_LF'), f'{base}/Water/MI_Caustics', dict(Strength=P.get('caus_str', 12), DownwellingPerM=P.get('kd', 0.025), SurfaceZ=SZ, ShaftWeight=P.get('shaft_w', 1.2)))
    m_snow = mi(eal.load_asset(W_ + 'M_MarineSnow'), f'{base}/Water/MI_MarineSnow', dict(SurfaceZ=SZ, EmitScale=P.get('snow_emit', 40) * (0.15 if night else 1)))
    m_bub = mi(eal.load_asset(W_ + 'M_Bubbles'), f'{base}/Water/MI_Bubbles', dict(SurfaceZ=SZ, BubbleHeightCm=600))
    # 3. map (new, ours only)
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    if not eal.does_asset_exist(LV): les.new_level(LV)
    else: les.load_level(LV)
    old = eas().get_all_level_actors()
    old = [a for a in old if not isinstance(a, unreal.WorldSettings) and (not isinstance(a, unreal.Brush) or isinstance(a, unreal.Volume))]   # PPVs are Brushes too: remove ours (were stacking up)
    if old: eas().destroy_actors(old)
    def put(cls, loc, rot=unreal.Rotator(0, 0, 0), label='', folder=''):
        a = eas().spawn_actor_from_class(cls, loc, rot)
        if label: a.set_actor_label(label)
        if folder: a.set_folder_path(folder)
        return a
    def smactor(m, loc, rot=unreal.Rotator(0, 0, 0), label='', folder='', shadow=True):
        a = put(unreal.StaticMeshActor, loc, rot, label or m.get_name(), folder); a.static_mesh_component.set_static_mesh(m)
        if not shadow: a.static_mesh_component.set_cast_shadow(False); a.static_mesh_component.set_collision_profile_name('NoCollision'); a.static_mesh_component.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION); a.set_actor_enable_collision(False)
        return a
    V = lambda l: unreal.Vector(l[0], l[1], l[2])
    t = smactor(terrain, unreal.Vector(0, 0, 0), label='Terrain', folder='World')
    bs = terrain.get_editor_property('body_setup')
    if bs: bs.set_editor_property('collision_trace_flag', unreal.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE); eal.save_loaded_asset(terrain)
    GR = 200.0; TC = {}; TRI = []
    for si in range(terrain.get_num_sections(0)):
        sec = unreal.ProceduralMeshLibrary.get_section_from_static_mesh(terrain, 0, si); vs, ix = sec[0], sec[1]
        for t_ in range(0, len(ix) - 2, 3):
            a_, b_, c_ = vs[ix[t_]], vs[ix[t_ + 1]], vs[ix[t_ + 2]]; TRI.append((a_.x, a_.y, a_.z, b_.x, b_.y, b_.z, c_.x, c_.y, c_.z)); ti = len(TRI) - 1
            for gx in range(int(min(a_.x, b_.x, c_.x) // GR), int(max(a_.x, b_.x, c_.x) // GR) + 1):
                for gy in range(int(min(a_.y, b_.y, c_.y) // GR), int(max(a_.y, b_.y, c_.y) // GR) + 1): TC.setdefault((gx, gy), []).append(ti)
    def surf_zs(x, y):   # exact terrain surface heights under (x, y) (all layers: arches, overhangs)
        out = []
        for ti in TC.get((int(x // GR), int(y // GR)), []):
            ax, ay, az, bx, by, bz, cx, cy, cz = TRI[ti]; d = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
            if abs(d) < 1e-6: continue
            l1 = ((by - cy) * (x - cx) + (cx - bx) * (y - cy)) / d; l2 = ((cy - ay) * (x - cx) + (ax - cx) * (y - cy)) / d; l3 = 1 - l1 - l2
            if l1 >= -1e-4 and l2 >= -1e-4 and l3 >= -1e-4: out.append(l1 * az + l2 * bz + l3 * cz)
        return out
    def ground_below(x, y, z):
        zs = [q for q in surf_zs(x, y) if q <= z + 15]; return max(zs) if zs else None
    HG = TC
    n = 0; nsnap = 0
    for p in lay['props']:
        m = meshes.get(p['asset'])
        if not m: continue
        a = smactor(m, V(p['location']), unreal.Rotator(p['roll_deg'], p['pitch_deg'], p['yaw_deg']), folder='Props/' + ('Plants' if p['source'] == 'plant_generator' else 'Objects'))
        a.set_actor_scale3d(unreal.Vector(*p['scale'])); n += 1
        if p['source'] == 'plant_generator':   # some plants were exported at a constant height (floating kelp): snap to the seabed
            o_, e_ = a.get_actor_bounds(False); g_ = ground_below(o_.x, o_.y, o_.z - e_.z)
            if g_ is not None and (o_.z - e_.z) - g_ > 60: a.set_actor_location(a.get_actor_location() - unreal.Vector(0, 0, (o_.z - e_.z) - g_ + 5), False, False); nsnap += 1
        if p['source'] == 'plant_generator': a.static_mesh_component.set_collision_profile_name('NoCollision'); a.static_mesh_component.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
        if p.get('gameplay'): a.tags = [unreal.Name('ResupplyBoat')]
        if p['asset'] in ('SM_Boat', 'SM_SimpleBoat'):   # float the boat: hull bottom ~30% of its height below the water surface (x1.5 scale had sunk it)
            o_, e_ = a.get_actor_bounds(False); dz = (SZ - 0.3 * 2 * e_.z) - (o_.z - e_.z)
            a.set_actor_location(a.get_actor_location() + unreal.Vector(0, 0, dz), False, False); L('boat %s z %.1f -> %.1f (hull %.1f..%.1f)' % (p['asset'], o_.z, o_.z + dz, o_.z - e_.z + dz, o_.z + e_.z + dz))
    for i, l in enumerate(lay['lights']):
        a = put(unreal.PointLight, V(l['location']), label=f'Light_{i:02d}', folder='Lights'); lc = a.point_light_component
        lc.set_light_color(unreal.LinearColor(*l['color'], 1.0)); lc.set_attenuation_radius(l['radius_cm'] * 1.5); lc.set_intensity(8.0 * l['luminance'] / 255.0); lc.set_cast_shadows(False)
    ps = lay['player_start']
    if ps:   # find open water for the diver: original spot, else nearest point (ring search) where the seabed is >= 3 m below the surface
        w_ = unreal.EditorLevelLibrary.get_editor_world(); x0, y0 = ps['location'][0], ps['location'][1]; best = None
        L('floor grid cells %d, plants snapped %d' % (len(HG), nsnap))
        def floor_z(x, y):
            zs = [q for q in surf_zs(x, y) if q < SZ]; return max(zs) if zs else None
        def props_top(x, y, z):   # highest prop top overlapping a 120 cm column
            tp = None
            for o_, e_ in PB:
                if abs(o_.x - x) < e_.x + 120 and abs(o_.y - y) < e_.y + 120: tp = max(tp if tp is not None else -1e9, o_.z + e_.z)
            return tp
        PB = [p_.get_actor_bounds(False) for p_ in eas().get_all_level_actors() if isinstance(p_, unreal.StaticMeshActor) and p_.get_actor_label() not in ('Terrain', 'WaterSurface', 'MarineSnow') and not p_.get_actor_label().startswith('Sky')]
        z0 = ps['location'][2]
        for r_ in [0, 25, 50, 75, 100, 150, 200, 300, 400, 600]:   # original spot first; minimal nudge to clear geometry
            for k_ in range(1 if r_ == 0 else 12):
                x_, y_ = x0 + r_ * math.cos(k_ * 0.5236), y0 + r_ * math.sin(k_ * 0.5236); fz = floor_z(x_, y_)
                pt = props_top(x_, y_, fz); top = max(fz if fz is not None else -1e9, pt if pt is not None else -1e9)
                zc = min(max(z0, top + 130.0), SZ - 60.0)
                if zc >= top + 130.0: best = (x_, y_, zc); break
            if best: break
        L('player start %s -> %s offset %.1f cm' % (ps['location'], best, math.dist(ps['location'], best) if best else -1))
        if best: ps = dict(ps, location=list(best))
    if ps: put(unreal.PlayerStart, V(ps['location']), unreal.Rotator(0, ps.get('pitch_deg', 0.0), ps['yaw_deg']), 'PlayerStart', 'Gameplay')
    sp_list = list(lay['shark_spawns'])
    if not sp_list and ps: sp_list = [dict(name='fallback', location=[ps['location'][0] + 1500, ps['location'][1], ps['location'][2]], yaw_deg=0)]
    spawns = []
    for s in sp_list:
        a = put(unreal.TargetPoint, V(s['location']), unreal.Rotator(0, 0, s['yaw_deg']), 'SharkSpawn_' + s['name'], 'Gameplay'); a.tags = [unreal.Name('SharkSpawn')]; spawns.append(a)
    for i, h in enumerate(lay['fish_herds']):
        a = put(unreal.TargetPoint, V(h['location']), label=f'FishHerd_{i:02d}', folder='Gameplay/Fish'); a.tags = [unreal.Name('FishHerd'), unreal.Name(h['species']), unreal.Name(str(h['fish_count'] * h['model_count']))]
    for i, b in enumerate(lay['bigfish']):
        a = put(unreal.TargetPoint, V(b['location']), label=f'BigFish_{i:02d}', folder='Gameplay/Fish'); a.tags = [unreal.Name('BigFish'), unreal.Name(b['species'])]
    # preview sharks (original species of this level) - hidden in game; BP_SharkGameMode spawns the playable ones
    for i, sp_ in enumerate(spawns):
        sp = c['shark_species'][i % len(c['shark_species'])]; mp = SHARK_MESH.get(sp)
        sk = assets(mp, 'SkeletalMesh') if mp else []; an = assets(mp, 'AnimSequence') if mp else []
        if not sk: continue
        a = put(unreal.SkeletalMeshActor, sp_.get_actor_location(), sp_.get_actor_rotation(), f'PreviewShark_{sp}_{i}', 'Sharks_Preview')
        cpn = a.skeletal_mesh_component; cpn.set_skinned_asset_and_update(sk[0]) if hasattr(cpn, 'set_skinned_asset_and_update') else cpn.set_skeletal_mesh(sk[0])
        if an:
            cpn.set_editor_property('animation_mode', unreal.AnimationMode.ANIMATION_SINGLE_NODE)
            pd = unreal.SingleAnimationPlayData(); pd.set_editor_property('anim_to_play', an[0]); pd.set_editor_property('saved_looping', True); pd.set_editor_property('saved_playing', True)
            cpn.set_editor_property('animation_data', pd)
        a.set_actor_hidden_in_game(True); a.set_actor_enable_collision(False); a.tags = [unreal.Name('PreviewShark')]
    # 4. lighting (sun/moon from the preset) + water
    sun = put(unreal.DirectionalLight, unreal.Vector(0, 0, SZ + 2000), unreal.Rotator(0, P.get('sun_pitch', -60), P.get('sun_yaw', 30)), 'Sun', 'Atmosphere')
    dl = sun.light_component; dl.set_intensity(P.get('sun_lux', 6) * 0.45); dl.set_light_color(unreal.LinearColor(*P.get('sun_color', [0.75, 0.92, 1.0, 1])))
    dl.set_editor_property('light_function_material', m_lf); dl.set_editor_property('mobility', unreal.ComponentMobility.MOVABLE)
    skyl = put(unreal.SkyLight, unreal.Vector(0, 0, SZ + 1000), label='SkyLight', folder='Atmosphere'); skyl.light_component.set_intensity(max(min(P.get('sky_int', 1.5), 1.5), 1.0))
    try: skyl.light_component.set_editor_property('mobility', unreal.ComponentMobility.MOVABLE); skyl.light_component.set_light_color(unreal.LinearColor(*P.get('sky_color', [0.45, 0.8, 1, 1])))
    except Exception: pass
    fog = put(unreal.ExponentialHeightFog, unreal.Vector(0, 0, SZ), label='UnderwaterFog', folder='Atmosphere').component
    fog.set_editor_property('fog_density', 0.0003); fog.set_editor_property('fog_height_falloff', 0.001); fog.set_editor_property('enable_volumetric_fog', False)
    fog.set_editor_property('start_distance', 0.0); fog.set_editor_property('fog_max_opacity', 0.85)
    fog.set_editor_property('fog_inscattering_luminance', unreal.LinearColor(*(P['fog_color'][:3] + [1])))
    ppv = put(unreal.PostProcessVolume, unreal.Vector(0, 0, 0), label='PPV_Underwater', folder='Atmosphere'); ppv.set_editor_property('unbound', True); s = ppv.settings
    s.set_editor_property('override_auto_exposure_bias', True); s.set_editor_property('auto_exposure_bias', 0.5 if not night else 2.0)
    if key in ORIG:   # day levels styled from the original fog colour: fixed exposure so eye adaptation can't wash the water out
        s.set_editor_property('auto_exposure_bias', {'ajanta_temple': 0.7, 'california_beach': 0.2}.get(key, -0.5))
    if key in fog_pass.DAY_FIXEXP: s.set_editor_property('auto_exposure_bias', fog_pass.DAY_FIXEXP[key])   # fix30b
    if key == 'palau_reef': s.set_editor_property('auto_exposure_bias', 0.2)   # match the darker navy of the other night levels
    if night or key in ORIG or key in fog_pass.DAY_FIXEXP:   # night: fixed exposure (no eye adaptation pulling the dark water up to grey)
        for k_, v_ in (('override_auto_exposure_min_brightness', True), ('auto_exposure_min_brightness', fog_pass.EXPO_MIN), ('override_auto_exposure_max_brightness', True), ('auto_exposure_max_brightness', fog_pass.EXPO_MAX)):   # rollback: window, not locked
            try: s.set_editor_property(k_, v_)
            except Exception as ex_: L('pp %s %s' % (k_, ex_))
    wb = unreal.WeightedBlendables(); wb.set_editor_property('array', [unreal.WeightedBlendable(1.0, m_pp)]); s.set_editor_property('weighted_blendables', wb); ppv.settings = s
    cx, cy = (ps['location'][0], ps['location'][1]) if ps else (0, 0)
    grid = assets(ROOT + '/Meshes/SM_WaterGrid', 'StaticMesh')[0]
    ws = smactor(grid, unreal.Vector(cx, cy, SZ), label='WaterSurface', folder='Water', shadow=False); ws.static_mesh_component.set_material(0, m_surf)
    sky_folder = f"{ROOT}/Sky/SM_SkyBox_{c['sky']}"
    m_storm = eal.load_asset(ROOT + '/Materials/M_StormSky') if storm else None
    for sm in assets(sky_folder, 'StaticMesh'):
        a = smactor(sm, unreal.Vector(cx, cy, SZ), label='Sky_' + sm.get_name(), folder='Water', shadow=False)
        if m_storm: a.static_mesh_component.set_material(0, m_storm)
        elif night or key in ORIG:   # the original sky box is a bright daytime texture: dim it to the level's fixed exposure (night / styled day)
            a.static_mesh_component.set_material(0, mi(sm.get_material(0), f'{base}/Water/MI_Sky_{sm.get_name()}', dict(Exposure=0.15 if night else 0.9)))
    # shafts only in daylight levels
    shafts = 0 if night else P.get('shafts_per', 14)
    if shafts:
        dirv = unreal.Vector(math.cos(_p) * math.cos(_y), math.cos(_p) * math.sin(_y), math.sin(_p))
        m_sh = mi(eal.load_asset(W_ + 'M_GodRayShaft'), f'{base}/Water/MI_Shaft', dict(Intensity=min(P.get('shaft_int', 0.22), 0.22) * 0.5, SurfaceZ=SZ, FadeInM=1.0), dict(Axis=[-dirv.x, -dirv.y, -dirv.z]))
        cyl = eal.load_asset('/Engine/BasicShapes/Cylinder'); random.seed(11)
        for j in range(shafts * 2):
            Lh = 900.0; w = random.uniform(150, 400); top = unreal.Vector(cx + random.uniform(-2000, 2000), cy + random.uniform(-2000, 2000), SZ)
            a = smactor(cyl, top + dirv * (Lh * 0.5), label=f'LightShaft_{j:02d}', folder='Water', shadow=False); a.static_mesh_component.set_material(0, m_sh)
            a.set_actor_rotation(unreal.MathLibrary.make_rot_from_z(unreal.Vector(-dirv.x, -dirv.y, -dirv.z)), True); a.set_actor_scale3d(unreal.Vector(w / 100, w / 100, Lh / 100))
    snow = eal.load_asset(ROOT + '/Meshes/SM_MarineSnow/StaticMeshes/SM_MarineSnow')
    if snow: a = smactor(snow, unreal.Vector(0, 0, 0), label='MarineSnow', folder='Water', shadow=False); a.static_mesh_component.set_material(0, m_snow)
    bub = eal.load_asset(ROOT + '/Meshes/SM_BubbleColumn/StaticMeshes/SM_BubbleColumn')
    if bub and ps:
        far_ = [h for h in lay['fish_herds'] + lay['bigfish'] if math.dist(h['location'][:2], ps['location'][:2]) > 800]
        if far_:
            a = smactor(bub, V(far_[0]['location']) + unreal.Vector(0, 0, -200), label='Bubbles_00', folder='Water', shadow=False); a.static_mesh_component.set_material(0, m_bub)
    # 5. storm (Crack Canyon only)
    if storm:
        rain = assets(ROOT + '/Meshes/SM_Rain', 'StaticMesh')
        if rain:
            a = smactor(rain[0], unreal.Vector(0, 0, 0), label='Rain', folder='Storm', shadow=False)
            a.static_mesh_component.set_material(0, mi(eal.load_asset(ROOT + '/Materials/M_Rain'), f'{base}/Water/MI_Rain', dict(SurfaceZ=SZ, Opacity=0.35)))
        bp = eal.load_asset(ROOT + '/BP_Storm')
        if bp: put(bp.generated_class(), unreal.Vector(cx, cy, SZ + 500), label='BP_Storm', folder='Storm')
        for snd, lab, vol in (('S_RainLoop', 'Amb_Rain', 0.7), ('S_amb_wind', 'Amb_Wind', 0.6)):
            sw = eal.load_asset(f'{ROOT}/Audio/{snd}')
            if sw:
                am = put(unreal.AmbientSound, unreal.Vector(cx, cy, SZ + 200), label=lab, folder='Storm'); ac = am.get_component_by_class(unreal.AudioComponent)
                ac.set_sound(sw); ac.set_editor_property('volume_multiplier', vol); ac.set_editor_property('auto_activate', True)
    # 6. game mode: child of BP_SharkGameMode with this level's random-mission data (Core untouched)
    import sys; sys.path.insert(0, str(_CR_CB)); import dsl
    gm_parent = eal.load_asset('/Game/Shark/Core/Blueprints/BP_SharkGameMode')
    gmp = f'{base}/BP_GM_{N}'
    if eal.does_asset_exist(gmp): gm = eal.load_asset(gmp)
    else:
        f_ = unreal.BlueprintFactory(); f_.set_editor_property('parent_class', gm_parent.generated_class()); gm = atools.create_asset(f'BP_GM_{N}', base, unreal.Blueprint, f_)
    unreal.BlueprintEditorLibrary.compile_blueprint(gm)
    cdo = unreal.get_default_object(gm.generated_class())
    das = [eal.load_asset(f'/Game/Shark/Core/Data/DA_S_{d}') for d in c['sharks_da']]
    das = [d for d in das if d]
    ai = c.get('ai') or {}
    for k_, v_ in (('SharkTypes', das), ('FleeTimeSec', float(ai.get('flee_time', 20))), ('AttackTimeSec', float(ai.get('attack_time', 40))),
                   ('MinSharks', 1), ('MaxSharks', int(c.get('shark_count', 2))), ('MapName', c['map_title']), ('MapDesc', c.get('map_desc', '')), ('WaterSurfaceZ', SZ)):
        try: cdo.set_editor_property(k_, v_)
        except Exception as ex_: L(f'gm {k_}: {ex_}')
    eal.save_loaded_asset(gm)
    wset = unreal.EditorLevelLibrary.get_editor_world().get_world_settings(); wset.set_editor_property('default_game_mode', gm.generated_class())
    unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()
    info = dict(level=key, map=LV, props=n, lights=len(lay['lights']), spawns=len(spawns), fish=len(lay['fish_herds']), surf_z=SZ, storm=storm, sharks=[d.get_name() for d in das],
                player_start=ps['location'] if ps else None, terrain=[round(x) for x in list(t.get_actor_bounds(False)[0].to_tuple()) + list(t.get_actor_bounds(False)[1].to_tuple())])
    json.dump(info, open(f'{D}/out_{key}.json', 'w'), indent=1); L('LEVEL ' + json.dumps(info))

if RUN['mode'] == 'common': common()
else:
    for k in RUN.get('levels', [RUN.get('level')]):
        try: level(k)
        except Exception:
            import traceback; L('LEVEL FAIL %s %s' % (k, traceback.format_exc()))
L('done')





