# S25 G: Maglite-style dive light - light-function cookie (T_DiveCookie / M_DiveCookie), subtle visible beam as a camera post-process
# ray-march (M_DiveBeamPP, after the water fog), and gun + light sway/lag/idle bob. Config: core_build/src/divelight.json (cookie, beam_pp, sway).
# Runtime A/B knobs live in MPC_DiveLight: BeamK (beam multiplier, default 1) and CookieMix (0 = plain spot, 1 = cookie).
import unreal, os, json, math
HERE = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.environ.get('SHARK_BUILD_SRC') or os.path.join(HERE, 'src')
FX = '/Game/Shark/Core/FX'; TEX = FX + '/T_DiveCookie'; LFM = FX + '/M_DiveCookie'; PPM = FX + '/M_DiveBeamPP'; MPCD = FX + '/MPC_DiveLight'
MPCW = '/Game/Shark/Core/MPC_Water'
def cfg():
    with open(os.path.join(SRC_DIR, 'divelight.json'), encoding='utf-8-sig') as f: return json.load(f)
def tan_outer(): return math.tan(math.radians(float(cfg().get('outer_cone_deg', 17.0))))
def _mk(name, cls, fac):
    eal = unreal.EditorAssetLibrary
    if eal.does_asset_exist(FX + '/' + name): return eal.load_asset(FX + '/' + name), False
    if not eal.does_directory_exist(FX): eal.make_directory(FX)
    return unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, FX, cls, fac), True
def texture(log):
    fn = os.path.join(SRC_DIR, 'T_DiveCookie.png')
    if unreal.EditorAssetLibrary.does_asset_exist(TEX) and not os.path.exists(fn):
        return unreal.load_asset(TEX)
    t = unreal.AssetImportTask(); t.set_editor_property('filename', fn)
    t.set_editor_property('destination_path', FX); t.set_editor_property('destination_name', 'T_DiveCookie')
    t.set_editor_property('replace_existing', True); t.set_editor_property('automated', True); t.set_editor_property('save', False)
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([t])
    tx = unreal.load_asset(TEX)
    tx.set_editor_property('srgb', False); tx.set_editor_property('compression_settings', unreal.TextureCompressionSettings.TC_GRAYSCALE)
    tx.set_editor_property('address_x', unreal.TextureAddress.TA_CLAMP); tx.set_editor_property('address_y', unreal.TextureAddress.TA_CLAMP)
    unreal.EditorAssetLibrary.save_loaded_asset(tx, False); log('cookie texture', TEX, tx.blueprint_get_size_x()); return tx
def _ex(m, st):
    mel = unreal.MaterialEditingLibrary
    def e(cls, **pr):
        x = mel.create_material_expression(m, cls, -700, st['y']); st['y'] += 120
        for k, v in pr.items(): x.set_editor_property(k, v)
        return x
    return e
def _custom(m, e, code, ins, out=unreal.CustomMaterialOutputType.CMOT_FLOAT3):
    mel = unreal.MaterialEditingLibrary
    cu = e(unreal.MaterialExpressionCustom, code=code, output_type=out)
    ci = []
    for n, _, _p in ins:
        x = unreal.CustomInput(); x.set_editor_property('input_name', n); ci.append(x)
    cu.set_editor_property('inputs', ci)
    for n, s, p in ins: mel.connect_material_expressions(s, p, cu, n)
    return cu
# light-function space: the dominant |axis| of the light vector is the spot axis; UV radius 0.5 = outer cone (cookie r = 1)
UV_CODE = r'''
float3 a = abs(LV); float f; float2 q;
if (a.x >= a.y && a.x >= a.z) { f = a.x; q = LV.yz; }
else if (a.y >= a.z) { f = a.y; q = LV.xz; }
else { f = a.z; q = LV.xy; }
return q / (max(f, 1e-4) * 2.0 * TanO) + 0.5;'''
def cookie_material(log, tx, mpcd):
    C = cfg().get('cookie', {}); mel = unreal.MaterialEditingLibrary
    m, new = _mk('M_DiveCookie', unreal.Material, unreal.MaterialFactoryNew())
    if not new: mel.delete_all_material_expressions(m)
    m.set_editor_property('material_domain', unreal.MaterialDomain.MD_LIGHT_FUNCTION)
    st = {'y': 0}; e = _ex(m, st)
    lv = e(unreal.MaterialExpressionLightVector)
    to = e(unreal.MaterialExpressionScalarParameter, parameter_name='TanOuter', default_value=tan_outer())
    uv = _custom(m, e, UV_CODE, [('LV', lv, ''), ('TanO', to, '')], unreal.CustomMaterialOutputType.CMOT_FLOAT2)
    ts = e(unreal.MaterialExpressionTextureSampleParameter2D, parameter_name='Cookie', texture=tx, sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_GRAYSCALE)
    mel.connect_material_expressions(uv, '', ts, 'UVs')
    gain = e(unreal.MaterialExpressionScalarParameter, parameter_name='Gain', default_value=float(C.get('gain', 1.0)))
    floor_ = e(unreal.MaterialExpressionScalarParameter, parameter_name='Floor', default_value=float(C.get('floor', 0.0)))
    mix = e(unreal.MaterialExpressionCollectionParameter, collection=mpcd, parameter_name='CookieMix')
    # v8: Floor = lift (0.5 == the old CookieMix 0.5 look: hotspot + ring + usable spill)
    cu = _custom(m, e, 'return saturate(lerp(1.0, (F + (1.0 - F) * T) * G, M));', [('T', ts, 'R'), ('G', gain, ''), ('F', floor_, ''), ('M', mix, '')], unreal.CustomMaterialOutputType.CMOT_FLOAT1)
    mel.connect_material_property(cu, '', unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    mel.layout_material_expressions(m); mel.recompile_material(m); unreal.EditorAssetLibrary.save_loaded_asset(m, False); log('cookie material', LFM); return m
def mpc(log):
    m, new = _mk('MPC_DiveLight', unreal.MaterialParameterCollection, unreal.MaterialParameterCollectionFactoryNew())
    have = [p.get_editor_property('parameter_name') for p in m.get_editor_property('scalar_parameters')] + [p.get_editor_property('parameter_name') for p in m.get_editor_property('vector_parameters')]
    # SNOWK60 (POLISH60 2026-11-16): SnowK restored (SNOW pass 2026-10-26; lost when this file was rolled to v8) and the list is no longer
    # rebuilt when it differs - missing parameters are APPENDED so existing parameter GUIDs survive (a rebuild re-GUIDs every entry and silently
    # breaks every material node that reads the MPC: M_MarineSnow / M_Plankton fell back to the default material).
    want = ['On', 'WaterZ', 'BeamK', 'CookieMix', 'SnowK', 'EnhOn', 'WorldBriK', 'BoatBriK', 'SharkBriK', 'FishBriK', 'SnowBriK', 'SnowSizeK', 'TorchSnowK', 'PlantSwayK', 'SurfFogK', 'TopClearK', 'GroundTintR', 'GroundTintG', 'GroundTintB', 'AboveRockBriK', 'VegBriK', 'AbyssStartM', 'AbyssGradStr', 'SurfTintR', 'SurfTintG', 'SurfTintB', 'BoatUnderBri', 'OutSkyBri', 'SurfBri', 'UnderSurfTintR', 'UnderSurfTintG', 'UnderSurfTintB', 'LPos', 'LDir']
    if not new and set(str(x) for x in have) != set(want):
        sc = list(m.get_editor_property('scalar_parameters')); vc = list(m.get_editor_property('vector_parameters')); hs = [str(x) for x in have]
        for n, v in (('On', 0.0), ('WaterZ', 0.0), ('BeamK', 1.0), ('CookieMix', 1.0), ('SnowK', 1.0), ('EnhOn', 0.0),
                     ('WorldBriK', 1.0), ('BoatBriK', 1.0), ('SharkBriK', 1.0), ('FishBriK', 1.0),
                     ('SnowBriK', 1.0), ('SnowSizeK', 1.0), ('TorchSnowK', 1.0), ('PlantSwayK', 1.0), ('SurfFogK', 0.0), ('TopClearK', 0.20),
                     ('GroundTintR', 1.0), ('GroundTintG', 1.0), ('GroundTintB', 1.0),
                     ('AboveRockBriK', 1.0), ('VegBriK', 1.0),
                     ('AbyssStartM', 14.0), ('AbyssGradStr', 0.75),
                     ('SurfTintR', 1.0), ('SurfTintG', 1.0), ('SurfTintB', 1.0),
                     ('BoatUnderBri', 1.35),
                     ('OutSkyBri', 1.0), ('SurfBri', 1.0),
                     ('UnderSurfTintR', 1.0), ('UnderSurfTintG', 1.0), ('UnderSurfTintB', 1.0)):
            if n not in hs: c = unreal.CollectionScalarParameter(); c.set_editor_property('parameter_name', n); c.set_editor_property('default_value', v); sc.append(c)
        for n, v in (('LPos', unreal.LinearColor(0, 0, 0, 0)), ('LDir', unreal.LinearColor(1, 0, 0, 0))):
            if n not in hs: c = unreal.CollectionVectorParameter(); c.set_editor_property('parameter_name', n); c.set_editor_property('default_value', v); vc.append(c)
        m.set_editor_property('scalar_parameters', sc); m.set_editor_property('vector_parameters', vc)
    if new:
        sc = []; vc = []
        for n, v in (('On', 0.0), ('WaterZ', 0.0), ('BeamK', 1.0), ('CookieMix', 1.0), ('SnowK', 1.0), ('EnhOn', 0.0),
                     ('WorldBriK', 1.0), ('BoatBriK', 1.0), ('SharkBriK', 1.0), ('FishBriK', 1.0),
                     ('SnowBriK', 1.0), ('SnowSizeK', 1.0), ('TorchSnowK', 1.0), ('PlantSwayK', 1.0), ('SurfFogK', 0.0), ('TopClearK', 0.20),
                     ('GroundTintR', 1.0), ('GroundTintG', 1.0), ('GroundTintB', 1.0),
                     ('AboveRockBriK', 1.0), ('VegBriK', 1.0),
                     ('AbyssStartM', 14.0), ('AbyssGradStr', 0.75),
                     ('SurfTintR', 1.0), ('SurfTintG', 1.0), ('SurfTintB', 1.0),
                     ('BoatUnderBri', 1.35),
                     ('OutSkyBri', 1.0), ('SurfBri', 1.0),
                     ('UnderSurfTintR', 1.0), ('UnderSurfTintG', 1.0), ('UnderSurfTintB', 1.0)):
            c = unreal.CollectionScalarParameter(); c.set_editor_property('parameter_name', n); c.set_editor_property('default_value', v); sc.append(c)
        for n, v in (('LPos', unreal.LinearColor(0, 0, 0, 0)), ('LDir', unreal.LinearColor(1, 0, 0, 0))):
            c = unreal.CollectionVectorParameter(); c.set_editor_property('parameter_name', n); c.set_editor_property('default_value', v); vc.append(c)
        m.set_editor_property('scalar_parameters', sc); m.set_editor_property('vector_parameters', vc)
    sc_cur = list(m.get_editor_property('scalar_parameters'))
    for sp_ in sc_cur:
        if str(sp_.get_editor_property('parameter_name')) == 'SnowK':
            sp_.set_editor_property('default_value', 1.0)
    m.set_editor_property('scalar_parameters', sc_cur)
    unreal.EditorAssetLibrary.save_loaded_asset(m, False); log('mpc divelight', MPCD, new, have); return m
# beam: single-scatter ray-march along the view ray (16 quadratic steps, jittered, TSR resolves), underwater samples only,
# v8 (s25g8): beam * sqrt(EyeAdaptation) instead of * EyeAdaptation, intensity 1.0; cookie Floor = lift 0.5.
# v7 (s25g7): early-out removed, ph floor 0.002.
# v6 (s25g6): ph = 0.01+0.99*(1-|cos|)^2, intensity 0.8.
# v5 (s25g5): soft gaussian core+spill, along-beam damping, beam fades out by distance from the TORCH (no camera-sphere clip), base intensity 0.12.
# v4: radial profile = the cookie's analytic shape (hotspot r 0.235, spill 0.40..0.90, soft edges), 1/max(d,1m)^2 + extinction, faded in over NearFade from the TORCH (v4: no near-lens blowout).
BEAM_CODE = r'''
float3 col = Scene;
float on = On * (1.0 - saturate(Ab));
float kk = K * BK;
if (on > 0.001 && kk > 0.0)
{
  float3 d = P - Cam; float sd = length(d); float3 rd = d / max(sd, 0.001);
  float3 ld = normalize(LDir.xyz + float3(0.0, 0.0, 1e-5));
  float tmax = min(sd, LenCm + length(LPos.xyz - Cam));
  if (tmax > Near)
  {
    float j = frac(52.9829189 * frac(dot(floor(Px), float2(0.06711056, 0.00583715))));
    float acc = 0.0;
    for (int i = 0; i < 16; i++)
    {
      float u = (i + j) / 16.0;
      float t = Near + (tmax - Near) * u * u;
      float w = (tmax - Near) * 2.0 * u / 16.0;
      float3 x = Cam + rd * t;
      float3 v = x - LPos.xyz; float dl = max(length(v), 1.0);
      float c = dot(v, ld) / dl;
      if (c > 0.5 && x.z < WZ)
      {
        float r = sqrt(saturate(1.0 - c * c)) / c / TanO;
        float prof = 0.72 * exp(-r * r / 0.055) + SpillA * 0.45 * exp(-r * r / 0.34);
        float ph = 0.0085 + 0.9915 * pow(saturate(1.0 - abs(dot(v / dl, rd))), 2.0);   // CAND75r8b: subtle dark-water shaft with clear crosshair sightline!
        float ef = 1.0 - smoothstep(0.5 * LenCm, LenCm, dl);
        float dm = dl * 0.01;
        float nf = smoothstep(0.0, 1.0, saturate((dl - Near) / NearFade));
        acc += prof * ph * ef * exp(-Sigma * (dm + t * 0.01)) / max(dm * dm, 1.0) * w * 0.01 * nf;
      }
    }
    // CAND75r9: Physically depth-occluded 3D world-space micro-plankton & marine snow illuminated ONLY inside the dive torch cone (Enhanced mode ONLY)!
    float plank = 0.0;
    float pmax = min(sd - 14.0, 680.0);
    if (pmax > 115.0 && EnhOn > 0.5)
    {
      for (int k = 0; k < 14; k++)
      {
        float tmid = 122.0 + k * 40.0;
        if (tmid < pmax)
        {
          float3 drift = float3(sin(Tm * 0.31 + k * 0.73) * 16.0, cos(Tm * 0.27 + k * 0.91) * 16.0, Tm * 5.2);
          float3 probe = Cam + rd * tmid + drift;
          float3 cell = floor(probe / 38.0);
          float3 h = frac(sin(float3(dot(cell, float3(127.1, 311.7, 74.7)), dot(cell, float3(269.5, 183.3, 246.1)), dot(cell, float3(113.5, 271.9, 124.6)))) * 43758.5453);
          if (frac(h.x + h.y) > 0.36)
          {
            float3 ps = (cell + 0.14 + 0.72 * h) * 38.0 - drift;
            if (ps.z < WZ - 8.0)
            {
              float ts = dot(ps - Cam, rd);
              if (ts > 110.0 && ts < pmax)
              {
                float3 vs = ps - LPos.xyz; float dls = max(length(vs), 1.0);
                float cs = dot(vs, ld) / dls;
                if (cs > 0.76)
                {
                  float rs = sqrt(saturate(1.0 - cs * cs)) / cs / TanO;
                  float coneS = exp(-rs * rs / 0.28);
                  float rdist = length(ps - (Cam + rd * ts));
                  float rad = lerp(0.28, 0.78, h.z) * (1.0 + ts * 0.0012);
                  float spark = smoothstep(rad, rad * 0.22, rdist);
                  float twk = 0.58 + 0.42 * sin(Tm * (1.7 + 2.3 * h.x) + h.y * 6.28318);
                  float att = exp(-Sigma * (dls * 0.016)) * (1.0 - smoothstep(420.0, 680.0, ts)) * smoothstep(110.0, 175.0, ts);
                  plank += spark * coneS * twk * att;
                }
              }
            }
          }
        }
      }
    }
    float luma = dot(Scene, float3(0.299, 0.587, 0.114));
    float darkBoost = 0.45 + 1.15 * saturate(1.0 - luma * 5.0);
    float exK = min(2.2, sqrt(max(Ex, 0.0)));
    col += Tint.rgb * (kk * on * exK) * min(acc, 0.26);
    col += (Tint.rgb * float3(0.90, 0.98, 0.96)) * (on * EnhOn * max(TSK, 0.0) * max(SBK, 0.0) * exK * darkBoost * 0.045 * min(plank, 1.35));
  }
}
return col;'''
def beam_material(log, mpcd):
    B = cfg().get('beam_pp', {}); mel = unreal.MaterialEditingLibrary; eal = unreal.EditorAssetLibrary
    m, new = _mk('M_DiveBeamPP', unreal.Material, unreal.MaterialFactoryNew())
    if not new: mel.delete_all_material_expressions(m)
    m.set_editor_property('material_domain', unreal.MaterialDomain.MD_POST_PROCESS)
    m.set_editor_property('blendable_location', unreal.BlendableLocation.BL_SCENE_COLOR_BEFORE_BLOOM)   # after the water fog PP (BEFORE_DOF), so the beam is not fogged twice
    m.set_editor_property('blendable_priority', 5)
    st = {'y': 0}; e = _ex(m, st)
    def sp(n, v): return e(unreal.MaterialExpressionScalarParameter, parameter_name=n, default_value=float(v))
    c = B.get('color', [1.0, 0.95, 0.86])
    tint = e(unreal.MaterialExpressionVectorParameter, parameter_name='Tint', default_value=unreal.LinearColor(c[0], c[1], c[2], 1.0))
    sc = e(unreal.MaterialExpressionSceneTexture, scene_texture_id=unreal.SceneTextureId.PPI_POST_PROCESS_INPUT0)
    wp = e(unreal.MaterialExpressionWorldPosition); cp = e(unreal.MaterialExpressionCameraPositionWS)
    spos = e(unreal.MaterialExpressionScreenPosition); tm = e(unreal.MaterialExpressionTime)
    ea = e(unreal.MaterialExpressionEyeAdaptation)
    def cp_(coll, n): return e(unreal.MaterialExpressionCollectionParameter, collection=coll, parameter_name=n)
    mw = eal.load_asset(MPCW)
    ins = [('Scene', sc, 'Color'), ('P', wp, ''), ('Cam', cp, ''), ('Px', spos, 'PixelPosition'), ('Tm', tm, ''), ('Ex', ea, ''),
           ('On', cp_(mpcd, 'On'), ''), ('WZ', cp_(mpcd, 'WaterZ'), ''), ('LPos', cp_(mpcd, 'LPos'), ''), ('LDir', cp_(mpcd, 'LDir'), ''), ('BK', cp_(mpcd, 'BeamK'), ''), ('TSK', cp_(mpcd, 'TorchSnowK'), ''), ('SBK', cp_(mpcd, 'SnowBriK'), ''), ('EnhOn', cp_(mpcd, 'EnhOn'), ''), ('Ab', cp_(mw, 'CameraAboveWater'), ''),
           ('K', sp('Intensity', B.get('intensity', 0.6)), ''), ('Sigma', sp('ExtPerM', B.get('extinction_per_m', 0.3)), ''), ('LenCm', sp('LengthCm', float(B.get('length_m', 9.0)) * 100.0), ''),
           ('TanO', sp('TanOuter', tan_outer()), ''), ('Near', sp('NearCm', B.get('near_cm', 25.0)), ''), ('NearFade', sp('NearFadeCm', B.get('near_fade_cm', 120.0)), ''),
           ('SpillA', sp('SpillA', B.get('spill', 0.3)), ''), ('Tint', tint, '')]
    cu = _custom(m, e, BEAM_CODE, ins)
    mel.connect_material_property(cu, '', unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    mel.layout_material_expressions(m); mel.recompile_material(m); eal.save_loaded_asset(m, False); log('beam pp material', PPM); return m
def assets(log):
    tx = texture(log); mp = mpc(log); lf = cookie_material(log, tx, mp); bm = beam_material(log, mp); return tx, lf, mp, bm
# ---------------- blueprint side
def component(Dbp, comp, cam, log):
    C = cfg(); ck = C.get('cookie', {}); bp = C.get('beam_pp', {})
    L = comp(Dbp, unreal.SpotLightComponent, 'DiveLight', 'Cam')
    L.set_editor_property('light_function_material', unreal.load_asset(LFM) if ck.get('enabled', True) else None)
    # R30 (#00284): Realistic warm-white dive-torch fill light positioned right beside the weapon so Flashlight ON/OFF clearly illuminates the gun!
    HF = comp(Dbp, unreal.PointLightComponent, 'DiveHandFill', 'Cam')
    HF.set_editor_property('relative_location', unreal.Vector(18.0, -8.0, -4.0))
    HF.set_editor_property('intensity_units', unreal.LightUnits.UNITLESS)
    HF.set_editor_property('intensity', 3.5)
    HF.set_editor_property('attenuation_radius', 120.0)
    HF.set_editor_property('light_color', unreal.Color(255, 244, 224, 255))
    HF.set_editor_property('cast_shadows', False)
    HF.set_editor_property('use_inverse_squared_falloff', False)
    HF.set_editor_property('light_falloff_exponent', 1.8)
    HF.set_editor_property('visible', False)
    ps = cam.get_editor_property('post_process_settings'); old = list(ps.get_editor_property('weighted_blendables').get_editor_property('array'))
    keep = [w for w in old if not (w.get_editor_property('object') and w.get_editor_property('object').get_path_name().startswith(PPM))]
    if bp.get('enabled', True):
        wb = unreal.WeightedBlendable(); wb.set_editor_property('weight', 1.0); wb.set_editor_property('object', unreal.load_asset(PPM)); keep.append(wb)
    arr = unreal.WeightedBlendables(); arr.set_editor_property('array', keep); ps.set_editor_property('weighted_blendables', arr)
    cam.set_editor_property('post_process_settings', ps)
    if keep: cam.set_editor_property('post_process_blend_weight', 1.0)
    log('divelight G component', 'cookie', ck.get('enabled', True), 'beam_pp', bp.get('enabled', True), 'blendables', len(old), '->', len(keep))
SW_VARS = ['SwY', 'SwP', 'SwX', 'SwL', 'SwZ', 'SwYV', 'SwPV', 'SwXV', 'SwLV', 'SwZV', 'SwPY', 'SwPP', 'SwPh', 'SwDt', 'SwBZ', 'SwBY', 'SwBP', 'SwGX', 'SwGY', 'SwGZ', 'SwGR', 'SwGP', 'SwGW']
def vars_list(R, B, OBJ):
    S = cfg().get('sway', {})
    v = [(n, R, '0') for n in SW_VARS]
    for n, k, d in (('SwOn', 'enabled', 1.0), ('SwK', 'spring', 110.0), ('SwD', 'damping', 14.0), ('SwLag', 'turn_lag_s', 0.012), ('SwMaxA', 'max_deg', 3.5), ('SwMoveK', 'move_cm_per_cms', 0.005),
                    ('SwMaxM', 'max_move_cm', 1.2), ('SwBobA', 'bob_cm', 0.25), ('SwBobAM', 'bob_move_cm', 0.45), ('SwBobR', 'bob_pitch_deg', 0.4), ('SwLightK', 'light_follow', 1.0)):
        x = S.get(k, d); v.append((n, R, str((1.0 if x else 0.0) if isinstance(x, bool) else float(x))))
    v.append(('DLDetached', B, 'false'))   # QA side view detaches the torch; the tick then leaves its transform alone
    v.append(('DLMPC', OBJ(unreal.MaterialParameterCollection), ''))
    return v
def sway_tick(g, KM, b2f):
    """spring-damped lag of the view model + light behind the view rotation / swim velocity, plus a gentle idle bob (all small)."""
    cr = g.pure('/Script/Engine.Pawn:GetControlRotation'); rb = g.pure(KM + ':BreakRotator', InRot=cr)
    g.set('SwDt', g.pure(KM + ':FClamp', Value=g.get('Dt'), Min=0.0, Max=0.05))
    dy = g.pure(KM + ':NormalizeAxis', Angle=g.expr('a - b', a=rb['Yaw'], b=g.get('SwPY')))
    dp = g.pure(KM + ':NormalizeAxis', Angle=g.expr('a - b', a=rb['Pitch'], b=g.get('SwPP')))
    ty = g.pure(KM + ':FClamp', Value=g.expr('0.0 - d / max(SwDt, 0.001) * SwLag * SwOn', d=dy), Min=g.expr('0.0 - SwMaxA'), Max=g.get('SwMaxA'))
    tp = g.pure(KM + ':FClamp', Value=g.expr('0.0 - d / max(SwDt, 0.001) * SwLag * SwOn', d=dp), Min=g.expr('0.0 - SwMaxA * 0.7'), Max=g.expr('SwMaxA * 0.7'))
    vel = g.pure('/Script/Engine.Actor:GetVelocity')
    def lv(fn): return g.pure(KM + ':FClamp', Value=g.expr('0.0 - x * SwMoveK * SwOn', x=g.pure(KM + ':Dot_VectorVector', A=vel, B=g.pure(KM + ':' + fn, InRot=cr))), Min=g.expr('0.0 - SwMaxM'), Max=g.get('SwMaxM'))
    tx_, tl_, tz_ = lv('GetForwardVector'), lv('GetRightVector'), lv('GetUpVector')
    for s_, v_, t_ in (('SwY', 'SwYV', ty), ('SwP', 'SwPV', tp), ('SwX', 'SwXV', tx_), ('SwL', 'SwLV', tl_), ('SwZ', 'SwZV', tz_)):
        g.set(v_, g.expr('%s + ((t - %s) * SwK - %s * SwD) * SwDt' % (v_, s_, v_), t=t_))
        g.set(s_, g.expr('%s + %s * SwDt' % (s_, v_)))
    g.set('SwPY', rb['Yaw']); g.set('SwPP', rb['Pitch'])
    m_ = g.pure(KM + ':FClamp', Value=g.expr('v / max(SwimSpeed, 1.0)', v=g.pure(KM + ':VSize', A=vel)), Min=0.0, Max=1.0)
    g.set('SwPh', g.pure(KM + ':FMod', Dividend=g.expr('SwPh + SwDt * (1.3 + 1.1 * m)', m=m_), Divisor=62.831853))
    a_ = g.expr('(SwBobA + SwBobAM * m) * SwOn', m=m_)
    g.set('SwBZ', g.expr('a * sin(SwPh)', a=a_)); g.set('SwBY', g.expr('a * 0.5 * sin(SwPh * 0.5 + 0.9)', a=a_))
    g.set('SwBP', g.expr('SwBobR * SwOn * (1.0 + m) * sin(SwPh + 0.6)', m=m_))
    # combined offsets in camera space (cm / deg): rotation lag also shifts the model a little the same way
    g.set('SwGX', g.expr('SwX')); g.set('SwGY', g.expr('SwL + SwY * 0.25 + SwBY')); g.set('SwGZ', g.expr('SwZ + SwP * 0.25 + SwBZ'))
    g.set('SwGW', g.expr('SwY')); g.set('SwGP', g.expr('SwP + SwBP')); g.set('SwGR', g.expr('SwY * 0.6'))
def gun_rot(g, KM, base_rot):
    return g.pure(KM + ':ComposeRotators', A=base_rot, B=g.pure(KM + ':MakeRotator', Roll=g.get('SwGR'), Pitch=g.get('SwGP'), Yaw=g.get('SwGW')))
def _c(v):   # math-expression nodes do not parse a leading unary minus
    v = float(v); return ('%s' % v) if v >= 0 else ('(0.0 - %s)' % -v)
def light_tick(g, KM, b2f):
    """DiveLight follows the same sway (scaled SwLightK); MPC_DiveLight gets the light's actual world origin/axis for the beam."""
    C = cfg(); o = C.get('offset_cm', [6, -16, -10]); a = C.get('aim_deg', [1.0, 3.0])
    rl = g.vec(g.expr('%s + SwGX * SwLightK' % _c(o[0])), g.expr('%s + SwGY * SwLightK' % _c(o[1])), g.expr('%s + SwGZ * SwLightK' % _c(o[2])))
    rr = g.pure(KM + ':MakeRotator', Roll=0.0, Pitch=g.expr('%s + SwGP * SwLightK' % _c(a[0])), Yaw=g.expr('%s + SwGW * SwLightK' % _c(a[1])))
    g.IF(g.expr('!DLDetached'), lambda: g.call('/Script/Engine.SceneComponent:K2_SetRelativeLocationAndRotation', self=g.get('DiveLight'), NewLocation=rl, NewRotation=rr, bSweep=False, bTeleport=True))
    # beam axis from THIS frame's control rotation (the camera picks it up later in the frame); detached QA torch -> its own world transform
    cr = g.pure('/Script/Engine.Pawn:GetControlRotation')
    lp0 = g.pure(KM + ':Add_VectorVector', A=g.pure('/Script/Engine.SceneComponent:K2_GetComponentLocation', self=g.get('Cam')), B=g.pure(KM + ':GreaterGreater_VectorRotator', A=rl, B=cr))
    ld0 = g.pure(KM + ':GetForwardVector', InRot=g.pure(KM + ':ComposeRotators', A=rr, B=cr))
    lp = g.pure(KM + ':SelectVector', A=g.pure('/Script/Engine.SceneComponent:K2_GetComponentLocation', self=g.get('DiveLight')), B=lp0, bPickA=g.get('DLDetached'))
    ld = g.pure(KM + ':SelectVector', A=g.pure('/Script/Engine.SceneComponent:GetForwardVector', self=g.get('DiveLight')), B=ld0, bPickA=g.get('DLDetached'))
    ML = '/Script/Engine.KismetMaterialLibrary'
    g.call(ML + ':SetVectorParameterValue', Collection=g.get('DLMPC'), ParameterName='LPos', ParameterValue=g.pure(KM + ':Conv_VectorToLinearColor', InVec=lp))
    g.call(ML + ':SetVectorParameterValue', Collection=g.get('DLMPC'), ParameterName='LDir', ParameterValue=g.pure(KM + ':Conv_VectorToLinearColor', InVec=ld))
    g.call(ML + ':SetScalarParameterValue', Collection=g.get('DLMPC'), ParameterName='On', ParameterValue=b2f(g, g.get('LightOn')))
    g.call(ML + ':SetScalarParameterValue', Collection=g.get('DLMPC'), ParameterName='WaterZ', ParameterValue=g.get('WaterZ'))
    g.call(ML + ':SetScalarParameterValue', Collection=g.get('DLMPC'), ParameterName='EnhOn', ParameterValue=b2f(g, g.get('EnhOn')))
def cdo(Dbp, log):
    unreal.get_default_object(Dbp.generated_class()).set_editor_property('DLMPC', unreal.load_asset(MPCD)); log('divelight G cdo MPC', MPCD)
