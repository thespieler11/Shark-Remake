"""Shark! remake - FAITHFUL pass for /Game/Shark/Maps/L_HawaiiWreck. PERSONAL USE ONLY.
Map is restored 1:1 from the pre-spooky backup before this runs (see faithful.ps1). Only water/atmosphere is added:
surface (Gerstner swell, both sides), underwater absorption/murk with waterline split, caustics (light function on the ORIGINAL sun),
light shafts, marine snow, bubbles, original sky7 sky box for the above-water view. Original lighting/materials/placement untouched.
ThirdParty actors were deleted from the level by scale_hawaii.py (assets kept); world is x1.5 (1 map unit = 1.5 cm). Original blue / bull / whitetip sharks are placed at the original shark_factory spawns."""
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
SP = str(_CR_WORK / 'spooky_build.py')
src = open(SP).read(); src = src[:src.index('def main():')]
exec(compile(src, SP, 'exec'))          # helpers: G, imp, tex, build_caustics_lf, build_shaft, build_particle, particle_mesh, spawn ...
S = 1.0                                  # 1:1 - no scaling
FT = str(_CR_WORK / 'faithful')
RAW = json.load(open(str(_CR_WORK / 'tune.json')))
TUNE.clear(); TUNE.update(RAW['presets'][RAW.get('level', 'hawaii_wreck')])
W = TUNE.get('waves', {}); WX = TUNE.get('weather', {})
def flog(m): unreal.log('[faithful] ' + str(m))
FOLDER = 'Water'
SKY = WX.get('sky_override') or WX.get('sky', 'sky7')

def impf(fn, dest):
    t = unreal.AssetImportTask(); t.filename = f'{FT}/tex/{fn}'; t.destination_path = dest; t.automated = True; t.replace_existing = True; t.save = True
    atools.import_asset_tasks([t]); objs = list(t.imported_object_paths); flog(f'import {fn} -> {len(objs)} objs'); return objs
def assets(folder, cls):
    out = []
    for p in eal.list_assets(folder, recursive=True, include_folder=False):
        d = eal.find_asset_data(p)
        if str(d.asset_class_path.asset_name) == cls: out.append(d.get_asset())
    return out

WAVE_HLSL = '''
float2 WD[3] = { normalize(float2(1.0, 0.25)), normalize(float2(0.55, 0.85)), normalize(float2(-0.35, 1.0)) };
float  F[3] = { 1.0, 0.62, 0.37 };   // wavelength factors
float  AF[3] = { 1.0, 0.45, 0.22 };  // amplitude factors
float3 o = 0; float2 sl = 0;
for (int i = 0; i < 3; i++) {
  float k = 6.2831853 / (Lw * F[i]); float w = sqrt(981.0 * k) * Sp; float a = Amp * AF[i];
  float ph = k * dot(WD[i], P.xy) - w * t;
  o.xy += St * a * WD[i] * cos(ph); o.z += a * sin(ph); sl += a * k * WD[i] * cos(ph);
}
'''
def wave_inputs(g, wp, tm):
    return [('P', wp), ('t', tm), ('Amp', g.sp('WaveAmpCm', W.get('amp', 7.5))), ('Lw', g.sp('WaveLenCm', W.get('wavelength', 1200.0))),
            ('Sp', g.sp('WaveSpeed', min(W.get('speed', 1.0), 1.5) * 0.6)), ('St', g.sp('Steep', W.get('steep', 0.3)))]

def build_surface(wn):
    g = G(ROOT + '/Materials/M_WaterSurface_Faithful', shading=unreal.MaterialShadingModel.MSM_UNLIT, two_sided=True)
    wp = g.e(unreal.MaterialExpressionWorldPosition); tm = g.e(unreal.MaterialExpressionTime); cv = g.e(unreal.MaterialExpressionCameraVectorWS)
    wpo = g.custom(WAVE_HLSL + 'return o;', wave_inputs(g, wp, tm)); g.out(wpo, MP.MP_WORLD_POSITION_OFFSET)
    slope = g.custom(WAVE_HLSL + 'return sl;', wave_inputs(g, wp, tm), unreal.CustomMaterialOutputType.CMOT_FLOAT2)
    uv1 = g.custom('return P.xy/300.0 + float2(0.010, 0.006)*t;', [('P', wp), ('t', tm)], unreal.CustomMaterialOutputType.CMOT_FLOAT2)
    uv2 = g.custom('return P.yx/520.0 + float2(-0.007, 0.004)*t;', [('P', wp), ('t', tm)], unreal.CustomMaterialOutputType.CMOT_FLOAT2)
    a = g.tp('WaterNormal', wn, unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL); g.c(uv1, a, 'UVs')
    b = g.tp('WaterNormal2', wn, unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL); g.c(uv2, b, 'UVs')
    _p, _y = math.radians(T('sun_pitch', -60)), math.radians(T('sun_yaw', 30))
    code = '''
float2 n = (A.xy + B.xy) * 0.5 * Det + Sl;          // detail ripples + swell slope
float3 v = normalize(-V);                             // camera -> surface
float3 N = normalize(float3(-n.x, -n.y, 1));
float3 sd = normalize(SunD.rgb);
if (v.z < 0) {                                        // ---- seen from ABOVE (air side)
  float c = saturate(dot(-v, N));
  float fr = 0.02 + 0.98 * pow(1.0 - c, 5.0);
  float3 r = reflect(v, N); float hz = saturate(r.z);
  float3 sky = lerp(Hor.rgb, Zen.rgb, pow(hz, 0.5)) * SkyE;
  float glint = pow(saturate(dot(r, sd)), 600.0) * SunI + pow(saturate(dot(r, sd)), 60.0) * SunI * 0.02;
  float3 body = Body.rgb * (0.35 + 0.65 * saturate(sd.z)) * SkyE * (0.7 + 0.3 * c);
  return lerp(body, sky, fr) + glint;
}
// ---- seen from BELOW: Snell window + total internal reflection
float c = saturate(dot(v, N));
float w = smoothstep(0.62, 0.70, c);
float fres = pow(1.0 - saturate((c - 0.661) / 0.339), 5.0);
float3 sk = lerp(Hor.rgb, Zen.rgb, c) * SkyI * (0.55 + 0.45*c);
float3 sunr = pow(saturate(dot(v, sd)), 900.0) * SunI + pow(saturate(dot(v, sd)), 40.0) * SunI*0.03;
float3 refl = TIR.rgb * (1.0 + 0.6*n.x);
return lerp(refl, (sk + sunr) * (1.0 - fres) + refl*fres, w) + lerp(Hor.rgb, Zen.rgb, 0.5) * SkyI * 0.6 * w * (1.0 - smoothstep(0.66, 0.78, c));'''
    o = g.custom(code, [('A', a), ('B', b), ('Sl', slope), ('V', cv), ('Det', g.sp('DetailNormal', 0.35)),
                        ('Hor', g.vp('SkyHorizon', tuple(T('sky_horizon', [0.75, 0.85, 0.95, 1])))), ('Zen', g.vp('SkyZenith', tuple(T('sky_zenith', [0.25, 0.5, 0.95, 1])))),
                        ('SkyE', g.sp('AirSkyExposure', T('air_sky', 1.0))), ('SkyI', g.sp('SkyIntensity', T('sky_window', 1.2))),
                        ('Body', g.vp('WaterBody', tuple(T('water_body', [0.02, 0.22, 0.26, 1])))), ('TIR', g.vp('TIRColor', tuple(T('tir', [0.03, 0.15, 0.22, 1])))),
                        ('SunD', g.vp('SunDirToward', (-math.cos(_p)*math.cos(_y), -math.cos(_p)*math.sin(_y), -math.sin(_p), 1))), ('SunI', g.sp('SunIntensity', T('sun_disc', 20.0)))])
    g.out(o, MP.MP_EMISSIVE_COLOR); return g.done()

def build_pp_faithful():
    g = G(ROOT + '/Materials/M_PP_Water_Faithful', domain=unreal.MaterialDomain.MD_POST_PROCESS)
    g.m.set_editor_property('blendable_location', unreal.BlendableLocation.BL_SCENE_COLOR_BEFORE_DOF)
    sc = g.e(unreal.MaterialExpressionSceneTexture, scene_texture_id=unreal.SceneTextureId.PPI_POST_PROCESS_INPUT0)
    sd = g.e(unreal.MaterialExpressionSceneTexture, scene_texture_id=unreal.SceneTextureId.PPI_SCENE_DEPTH)
    cv = g.e(unreal.MaterialExpressionCameraVectorWS); cp = g.e(unreal.MaterialExpressionCameraPositionWS); tm = g.e(unreal.MaterialExpressionTime)
    ins = [('P', cp), ('t', tm), ('Amp', g.sp('WaveAmpCm', W.get('amp', 7.5))), ('Lw', g.sp('WaveLenCm', W.get('wavelength', 1200.0))),
           ('Sp', g.sp('WaveSpeed', min(W.get('speed', 1.0), 1.5) * 0.6)), ('St', g.sp('Steep', W.get('steep', 0.3)))]
    code = WAVE_HLSL.replace('P.xy', 'Pn.xy').replace('float3 o = 0;', 'float3 o = 0; float3 Pn = P - CV * 12.0;') + '''
// near-lens point of this pixel's view ray vs. the local wave height -> per-pixel split at the waterline
float h = SZ + o.z;
float under = smoothstep(0.6, -0.6, Pn.z - h);
float d = min(D.r, 1e7) / 100.0;
float3 Tr = exp(-Abs.rgb * d);
float m = 1.0 - exp(-Mk * d);
float up = saturate(-CV.z);
float camDepth = max(SZ - P.z, 0) / 100.0;
float3 murk = lerp(Deep.rgb, Sh.rgb, pow(up, 1.6)) * exp(-DD * camDepth);
float3 uw = C.rgb * Tr * (1.0 - m*Rep) + murk * m;
float3 col = lerp(C.rgb, uw, under);
float mn = 1.0 - smoothstep(0.0, 1.2, abs(Pn.z - h));          // meniscus band across the lens
return lerp(col, col * 0.55 + Sh.rgb * 0.3, mn * 0.8);'''
    o = g.custom(code, ins + [('C', (sc, 'Color')), ('D', (sd, 'Color')), ('CV', cv), ('Abs', g.vp('AbsorptionPerM', tuple(T('absorb', [0.14, 0.035, 0.022, 1])))),
                              ('Mk', g.sp('MurkPerM', T('murk', 0.075))), ('Deep', g.vp('MurkDeep', tuple(T('murk_deep', [0.01, 0.14, 0.28, 1])))),
                              ('Sh', g.vp('MurkShallow', tuple(T('murk_shallow', [0.04, 0.32, 0.55, 1])))), ('SZ', g.sp('SurfaceZ', SURF_Z)),
                              ('DD', g.sp('DepthDarkenPerM', T('depth_darken', 0.012))), ('Rep', g.sp('Replace', T('murk_replace', 0.8)))])
    g.out(o, MP.MP_EMISSIVE_COLOR); return g.done()

def build_sky_mat(ct):
    g = G(ROOT + '/Materials/M_SkyBoxOriginal', shading=unreal.MaterialShadingModel.MSM_UNLIT, two_sided=True)
    t = g.e(unreal.MaterialExpressionTextureSampleParameter2D, parameter_name='Sky', texture=ct)
    k = g.sp('Exposure', T('air_sky', 1.0) * 2.0)
    o = g.custom('return T.rgb * K;', [('T', t), ('K', k)]); g.out(o, MP.MP_EMISSIVE_COLOR)
    g.m.set_editor_property('is_sky', True) if hasattr(g.m, 'is_sky') else None
    return g.done()

def main():
    ct = tex('T_Caustics.png', 'gray'); wn = tex('T_WaterNormal.png', 'normal')
    # caustics LF must not touch anything above the water line
    m_lf = build_caustics_lf(ct)
    m_surf = build_surface(wn); m_pp = build_pp_faithful(); m_shaft = build_shaft(ct); m_sky = build_sky_mat(ct)
    m_snow = build_particle('M_MarineSnow', 'snow'); m_bub = build_particle('M_Bubbles', 'bubble')
    sm_snow = particle_mesh('SM_MarineSnow.glb', m_snow, (200000, 200000, 200000))
    sm_bub = particle_mesh('SM_BubbleColumn.glb', m_bub, (300, 300, 600))
    # ---- assets: water grid, original sky7 sky box, original bull / whitetip sharks
    impf('SM_WaterGrid.glb', ROOT + '/Faithful/SM_WaterGrid')
    impf('SM_SkyBox_%s.glb' % SKY, ROOT + '/Faithful/SM_SkyBox_' + SKY)
    for nm in ('SK_BullShark', 'SK_WhitetipShark'):
        if not assets(f'/Game/Shark/Characters/{nm}', 'SkeletalMesh'): impf(f'{nm}.glb', f'/Game/Shark/Characters/{nm}')
    grid = assets(ROOT + '/Faithful/SM_WaterGrid', 'StaticMesh')[0]
    try:
        ns = grid.get_editor_property('nanite_settings'); ns.set_editor_property('enabled', False); grid.set_editor_property('nanite_settings', ns)
        grid.set_editor_property('positive_bounds_extension', unreal.Vector(0, 0, 300)); grid.set_editor_property('negative_bounds_extension', unreal.Vector(0, 0, 300))
    except Exception as ex: flog(ex)
    grid.set_material(0, m_surf); eal.save_loaded_asset(grid)
    skym = assets(ROOT + '/Faithful/SM_SkyBox_' + SKY, 'StaticMesh')
    texs = {t.get_name(): t for t in assets(ROOT + '/Faithful/SM_SkyBox_' + SKY, 'Texture2D')}
    flog('sky meshes %s textures %s' % ([m.get_name() for m in skym], list(texs)))
    for sm in skym:
        for i, sl in enumerate(sm.get_editor_property('static_materials')):
            key = str(sl.material_slot_name).replace('Sky_', '')
            order_ = ['side1', 'side2', 'side3', 'side4', 'top']; key = sm.get_name() if sm.get_name() in order_ else key
            tx = texs.get('SM_SkyBox_' + SKY + '_texture_%d' % order_.index(key)) if key in order_ else None
            mi_p = f'{ROOT}/Faithful/MI_Sky_{SKY}_{key}'
            mi = eal.load_asset(mi_p) if eal.does_asset_exist(mi_p) else atools.create_asset(f'MI_Sky_{SKY}_{key}', ROOT + '/Faithful', unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
            mel.set_material_instance_parent(mi, m_sky)
            if tx:
                tx.set_editor_property('address_x', unreal.TextureAddress.TA_CLAMP); tx.set_editor_property('address_y', unreal.TextureAddress.TA_CLAMP); eal.save_loaded_asset(tx)
                mel.set_material_instance_texture_parameter_value(mi, 'Sky', tx)
            eal.save_loaded_asset(mi); sm.set_material(i, mi)
        eal.save_loaded_asset(sm)
    master = eal.load_asset('/Game/Shark/Materials/M_ShkMaster')
    sharks = {}
    for nm in ('SK_BlueShark', 'SK_BullShark', 'SK_WhitetipShark'):
        sk = assets(f'/Game/Shark/Characters/{nm}', 'SkeletalMesh'); an = assets(f'/Game/Shark/Characters/{nm}', 'AnimSequence')
        if not sk: flog('missing ' + nm); continue
        sk = sk[0]
        if nm != 'SK_BlueShark' and master:          # same master the original import uses, original texture
            tx = assets(f'/Game/Shark/Characters/{nm}', 'Texture2D')
            mi_p = f'/Game/Shark/Materials/MI_{nm}'
            mi = eal.load_asset(mi_p) if eal.does_asset_exist(mi_p) else atools.create_asset(f'MI_{nm}', '/Game/Shark/Materials', unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
            mel.set_material_instance_parent(mi, master)
            if tx: mel.set_material_instance_texture_parameter_value(mi, 'BaseColor', tx[0])
            eal.save_loaded_asset(mi)
            new = []
            for sl in sk.get_editor_property('materials'): sl.set_editor_property('material_interface', mi); new.append(sl)
            sk.set_editor_property('materials', new); eal.save_loaded_asset(sk)
        sharks[nm] = (sk, an[0] if an else None); flog(f'{nm}: anim {an[0].get_name() if an else None}')

    unreal.EditorLoadingAndSavingUtils.load_map(LEVEL)
    acts = eas().get_all_level_actors(); by = {a.get_actor_label(): a for a in acts}
    old = [a for a in acts if str(a.get_folder_path()).startswith(FOLDER) or str(a.get_folder_path()).startswith('Spooky') or str(a.get_folder_path()).startswith('Sharks')]
    if old: eas().destroy_actors(old)            # only actors placed by these scripts
    # ---- hide third-party actors (assets untouched)
    hid = []
    for a in eas().get_all_level_actors():
        n = a.get_actor_label(); f = str(a.get_folder_path()); paths = []
        for c in a.get_components_by_class(unreal.MeshComponent):
            m = c.get_editor_property('static_mesh') if isinstance(c, unreal.StaticMeshComponent) else c.get_editor_property('skeletal_mesh_asset') if hasattr(c, 'skeletal_mesh_asset') else None
            if m: paths.append(m.get_path_name())
        if n.startswith('TP_') or f.startswith('ThirdParty') or any('/ThirdParty/' in p for p in paths):
            a.set_actor_hidden_in_game(True); a.set_is_temporarily_hidden_in_editor(True); a.set_actor_enable_collision(False)
            a.set_folder_path('ThirdParty_Hidden'); a.tags = list(a.tags) + ['HiddenThirdParty']; hid.append(n)
    flog('hidden third-party: %s' % hid)
    # ---- original sharks at the original shark_factory spawns (blue, bull, whitetip per hawaii shark_desc)
    spawns = sorted([a for a in eas().get_all_level_actors() if 'SharkSpawn' in [str(x) for x in a.tags]], key=lambda a: a.get_actor_label())
    order = ['SK_BlueShark', 'SK_BullShark', 'SK_WhitetipShark', 'SK_BlueShark']
    have = [a.get_actor_label() for a in spawns]
    # original hawaii shark_factory spawns (world.scr, Y-up cm -> UE x, z, y); add any the import did not create
    for nm_, (x, y, z, ry) in {'startpos2': (2096, -128, 1600, 352.405), 'startpos5': (1648, -240, 160, 274.764), 'startpos3': (-288, -208, 352, 0), 'startpos4': (-221, -208, 2282, 0)}.items():
        if 'SharkSpawn_' + nm_ not in have:
            t_ = spawn(unreal.TargetPoint, unreal.Vector(x * 1.5, z * 1.5, 48 + (y - 48) * 1.5), unreal.Rotator(0, 0, ry), 'SharkSpawn_' + nm_, 'Gameplay'); t_.tags = [unreal.Name('SharkSpawn')]; spawns.append(t_)
    spawns = sorted(spawns, key=lambda a: a.get_actor_label())
    placed = []
    for i, sp_ in enumerate(spawns):
        nm = order[i % len(order)]
        if nm not in sharks: continue
        sk, an = sharks[nm]
        a = spawn(unreal.SkeletalMeshActor, sp_.get_actor_location(), unreal.Rotator(0, 0, sp_.get_actor_rotation().yaw + T('shark_mesh_yaw', 0)), f'Shark_{nm[3:]}_{i}', 'Sharks')
        c = a.skeletal_mesh_component
        c.set_skinned_asset_and_update(sk) if hasattr(c, 'set_skinned_asset_and_update') else c.set_skeletal_mesh(sk)
        if an:
            c.set_editor_property('animation_mode', unreal.AnimationMode.ANIMATION_SINGLE_NODE)
            pd = unreal.SingleAnimationPlayData(); pd.set_editor_property('anim_to_play', an)
            pd.set_editor_property('saved_looping', True); pd.set_editor_property('saved_playing', True); pd.set_editor_property('saved_play_rate', 1.0)
            pd.set_editor_property('saved_position', 0.37 * i)
            c.set_editor_property('animation_data', pd)
        try: c.set_editor_property('visibility_based_anim_tick_option', unreal.VisibilityBasedAnimTickOption.ALWAYS_TICK_POSE_AND_REFRESH_BONES)
        except Exception: pass
        placed.append([a.get_actor_label(), sp_.get_actor_label()])
    flog('sharks %s' % placed)
    # ---- original lighting stays; the water only adds the caustic light function to the original sun
    sun = by.get('Sun')
    if sun: sun.light_component.set_editor_property('light_function_material', m_lf)
    p_ = sun.get_actor_rotation() if sun else unreal.Rotator(0, -60, 30)
    fog = by.get('UnderwaterFog')
    if fog:   # air side keeps only the original thin air fog; underwater visibility comes from the water PP (original far_clip-based murk)
        fc = fog.component
        fc.set_editor_property('fog_density', 0.002 + 0.01 * WX.get('air_fog', 0.03)); fc.set_editor_property('enable_volumetric_fog', False)
    # ---- water surface (displaced grid) and sky box (original sky7)
    ws = spawn(unreal.StaticMeshActor, unreal.Vector(0, 0, SURF_Z), label='WaterSurface', folder=FOLDER)
    ws.static_mesh_component.set_static_mesh(grid); ws.static_mesh_component.set_cast_shadow(False); ws.static_mesh_component.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
    pl_ = [a for a in eas().get_all_level_actors() if isinstance(a, unreal.PlayerStart)][0]; pl = pl_.get_actor_location(); yaw = pl_.get_actor_rotation().yaw
    ws.set_actor_location(unreal.Vector(pl.x, pl.y, SURF_Z), False, True)
    for sm in skym:
        sb = spawn(unreal.StaticMeshActor, unreal.Vector(pl.x, pl.y, SURF_Z), label='SkyBox_' + SKY + '_' + sm.get_name(), folder=FOLDER)
        sb.static_mesh_component.set_static_mesh(sm); sb.static_mesh_component.set_cast_shadow(False); sb.static_mesh_component.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
    # ---- post process: only the water blendable is added to the original PPV
    ppv = by.get('PPV_Underwater')
    if ppv:
        ppv.set_editor_property('unbound', True); s = ppv.settings
        wb = unreal.WeightedBlendables(); wb.set_editor_property('array', [unreal.WeightedBlendable(1.0, m_pp)]); s.set_editor_property('weighted_blendables', wb); ppv.settings = s
    # ---- light shafts, sized for the x1.5 depth (shaft_len_cm)
    sp, sy = p_.pitch, p_.yaw
    dirv = unreal.Vector(math.cos(math.radians(sp)) * math.cos(math.radians(sy)), math.cos(math.radians(sp)) * math.sin(math.radians(sy)), math.sin(math.radians(sp)))
    mi_s = eal.load_asset(ROOT + '/Materials/MI_GodRayShaft') or atools.create_asset('MI_GodRayShaft', ROOT + '/Materials', unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    mel.set_material_instance_parent(mi_s, m_shaft); mel.set_material_instance_vector_parameter_value(mi_s, 'Axis', unreal.LinearColor(-dirv.x, -dirv.y, -dirv.z, 1))
    mel.set_material_instance_scalar_parameter_value(mi_s, 'Intensity', T('shaft_int', 0.35)); eal.save_loaded_asset(mi_s)
    import random; random.seed(11); cyl = eal.load_asset('/Engine/BasicShapes/Cylinder')
    for j in range(T('shafts_per', 14) * 2):
        L = T('shaft_len_cm', 700.0); w = random.uniform(60, 220)
        top = unreal.Vector(pl.x + random.uniform(-1500, 1500), pl.y + random.uniform(-1500, 1500), SURF_Z)
        a_ = spawn(unreal.StaticMeshActor, top + dirv * (L * 0.5), label=f'LightShaft_{j:02d}', folder=FOLDER)
        c_ = a_.static_mesh_component; c_.set_static_mesh(cyl); c_.set_material(0, mi_s); c_.set_cast_shadow(False); c_.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
        a_.set_actor_rotation(unreal.MathLibrary.make_rot_from_z(unreal.Vector(-dirv.x, -dirv.y, -dirv.z)), True); a_.set_actor_scale3d(unreal.Vector(w / 100, w / 100, L / 100))
    if sm_snow:
        sn = spawn(unreal.StaticMeshActor, unreal.Vector(0, 0, 0), label='MarineSnow', folder=FOLDER); sn.static_mesh_component.set_static_mesh(sm_snow)
        sn.static_mesh_component.set_cast_shadow(False); sn.static_mesh_component.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
    bub = [pl + unreal.Vector(math.cos(math.radians(yaw)) * 150, math.sin(math.radians(yaw)) * 150, -60)]
    for a in eas().get_all_level_actors():
        if isinstance(a, unreal.StaticMeshActor) and a.static_mesh_component.static_mesh and 'Cessna' in a.static_mesh_component.static_mesh.get_name(): bub.append(a.get_actor_location())
    for i, p in enumerate(bub):
        if not sm_bub: break
        b = spawn(unreal.StaticMeshActor, p, label=f'Bubbles_{i:02d}', folder=FOLDER); b.static_mesh_component.set_static_mesh(sm_bub)
        b.static_mesh_component.set_cast_shadow(False); b.static_mesh_component.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
    unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()
    info = {'player_start': [pl.x, pl.y, pl.z, yaw], 'sun': [p_.pitch, p_.yaw], 'surf_z': SURF_Z}
    for a in eas().get_all_level_actors():
        n = a.get_actor_label()
        if n.startswith('Shark_') or n in ('Terrain',) or 'Boat' in n or (isinstance(a, unreal.StaticMeshActor) and a.static_mesh_component.static_mesh and any(k in a.static_mesh_component.static_mesh.get_name() for k in ('Cessna', 'SimpleBoat'))):
            o, e = a.get_actor_bounds(False); info[n] = [round(o.x), round(o.y), round(o.z), round(e.x), round(e.y), round(e.z)]
    json.dump(info, open(FT + '/layout.json', 'w'), indent=1); flog('LAYOUT ' + json.dumps(info)); flog('done')
main()
