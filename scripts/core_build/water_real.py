"""Water realism pass (water-only enhancement; every level keeps its own MI colours / absorption / style).
- underside (M_WaterSurface_Faithful): drifting foam patches; drawn from below only (masked)
- air side (new M_WaterTop_Real, translucent copy of each level's water grid): Fresnel sky reflection + sun glint,
  depth-tinted transparency (thickness from scene depth), shoreline + crest foam, the same Gerstner swell + ripple normals
- water PP: spectral down-welling absorption (reds die first with depth as well as distance)
- scatter PP: near-surface lens wobble
- plankton (second, closer parallax layer) + diver exhale bubbles (S28g: world space via MPC_Exhale; camera-relative fallback)"""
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
import unreal, math
D = str(_CR_WORK / 'levels')
WF = D + '/water_fix.py'
src = open(WF).read(); src = src[:src.index("ct = tex('T_Caustics.png'")]
def rep(s, a, b):
    assert a in s, a[:60]; return s.replace(a, b, 1)
src = rep(src, "assert anchor in fsrc\n", "assert anchor in fsrc\nfsrc = fsrc.replace('float3 Tr = exp(-Abs.rgb * d);', 'float3 Tr = exp(-Abs.rgb * d); float3 wdw = P - CV * min(D.r, 1e7); Tr *= exp(-Abs.rgb * DW * min(max(SZ - wdw.z, 0) / 100.0, 60.0));', 1)\nfsrc = fsrc.replace(\"('E', g.sp('EdgeDistM', 1000000.0))])\\n    g.out(o, MP.MP_EMISSIVE_COLOR); return g.done()\\n\\ndef build_sky_mat\", \"('E', g.sp('EdgeDistM', 1000000.0)), ('DW', g.sp('DownwellAbs', 0.45))])\\n    g.out(o, MP.MP_EMISSIVE_COLOR); return g.done()\\n\\ndef build_sky_mat\", 1)\nassert 'DownwellAbs' in fsrc and 'Tr *= exp' in fsrc\n")
src = rep(src, "// fade to the same murk as the post process", '''float crest = saturate(length(Sl) * 6.0 - 0.15);
float fm = smoothstep(0.42, 0.75, K1.r * 0.6 + K2.r * 0.6) * (0.35 + crest);
uc = lerp(uc, Sh.rgb * 2.2 + sky * 0.35, saturate(fm * FoamK) * 0.55);   // drifting foam patches seen from below
// fade to the same murk as the post process''')
src = rep(src, "('Shim', g.sp('Shimmer', 0.6)),", "('Shim', g.sp('Shimmer', 0.6)), ('FoamK', g.sp('FoamAmount', 0.8)),")
src = rep(src, "    g.out(o, MP.MP_EMISSIVE_COLOR); return g.done()\n\ndef build_shaft2", "    g.m.set_editor_property('blend_mode', unreal.BlendMode.BLEND_MASKED)\n    g.out(g.custom('return -V.z;', [('V', cv)], unreal.CustomMaterialOutputType.CMOT_FLOAT1), MP.MP_OPACITY_MASK)\n    g.out(o, MP.MP_EMISSIVE_COLOR); return g.done()\n\ndef build_shaft2")
exec(compile(src, WF, 'exec'), globals())
def L(m): unreal.log('[wreal] ' + str(m))
ct = tex('T_Caustics.png', 'gray'); wn = tex('T_WaterNormal.png', 'normal')
build_surface2(wn, ct); L('underside ok')
build_pp_faithful(); L('pp ok')

TOP = r'''
float2 n = (A.xy * 0.55 + B.xy * 0.45 + C.xy * 0.35) * Det * Rip + Sl;
float3 v = normalize(-V);
float3 N = normalize(float3(-n.x, -n.y, 1));
float3 sd = normalize(SunD.rgb);
float c = saturate(dot(-v, N));
float fr = 0.02 + 0.98 * pow(1.0 - c, 5.0);
float3 r = reflect(v, N); float hz = saturate(r.z);
float3 sky = lerp(Hor.rgb, Zen.rgb, pow(hz, 0.5)) * SkyE;
float glint = pow(saturate(dot(r, sd)), 600.0) * SunI + pow(saturate(dot(r, sd)), 60.0) * SunI * 0.02;
float th = max(SD - PD, 0.0) / 100.0;                       // metres of water along the view ray
float thv = th * saturate(-v.z) + 0.001;                    // ~ vertical water depth under this point
float3 Tm = exp(-AbsT.rgb * th);                            // reds go first
float tr = dot(Tm, float3(0.25, 0.4, 0.35)) * (1.0 - fr);
float3 body = Body.rgb * (0.35 + 0.65 * saturate(sd.z)) * SkyE;
float3 col = body * (1.0 - Tm) * (1.0 - fr) + sky * fr + glint;
float op = 1.0 - tr;
float nz = K1.r * 0.6 + K2.r * 0.6;
float shore = 1.0 - smoothstep(0.03, 0.45, thv);
float crest = saturate(length(Sl) * 6.0 - 0.2);
float foam = saturate(smoothstep(0.35, 0.8, nz + shore * 0.5) * (shore * 1.4 + crest * 0.7)) * FoamK;
foam *= smoothstep(0.0, 0.02, thv);                          // fade at the exact contact line
float3 fc = float3(0.82, 0.86, 0.86) * SkyE * (0.55 + 0.45 * saturate(sd.z));
if (v.z > 0) { op = 0.0; foam = 0.0; }                       // from below: the masked underside material draws
'''
def build_top(wn, ct):
    g = G(ROOT + '/Materials/M_WaterTop_Real', shading=unreal.MaterialShadingModel.MSM_UNLIT, blend=unreal.BlendMode.BLEND_TRANSLUCENT, two_sided=True)
    wp = g.e(unreal.MaterialExpressionWorldPosition); tm = g.e(unreal.MaterialExpressionTime); cv = g.e(unreal.MaterialExpressionCameraVectorWS)
    wpo = g.custom(WAVE_HLSL + 'return o;', wave_inputs(g, wp, tm)); g.out(wpo, MP.MP_WORLD_POSITION_OFFSET)
    slope = g.custom(WAVE_HLSL + 'return sl;', wave_inputs(g, wp, tm), unreal.CustomMaterialOutputType.CMOT_FLOAT2)
    def uvn(code): return g.custom(code, [('P', wp), ('t', tm)], unreal.CustomMaterialOutputType.CMOT_FLOAT2)
    a = g.tp('WaterNormal', wn, unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL); g.c(uvn('return P.xy/260.0 + float2(0.021, 0.013)*t;'), a, 'UVs')
    b = g.tp('WaterNormal2', wn, unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL); g.c(uvn('return P.yx/430.0 + float2(-0.016, 0.009)*t;'), b, 'UVs')
    c3 = g.tp('WaterNormal3', wn, unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL); g.c(uvn('return P.xy/90.0 + float2(0.05, -0.035)*t;'), c3, 'UVs')
    k1 = g.tp('Caustics', ct, unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR); g.c(uvn('return P.xy/180.0 + float2(0.012, 0.02)*t;'), k1, 'UVs')
    k2 = g.tp('Caustics2', ct, unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR); g.c(uvn('return P.yx/290.0 - float2(0.017, 0.008)*t;'), k2, 'UVs')
    sdp = g.e(unreal.MaterialExpressionSceneDepth); pdp = g.e(unreal.MaterialExpressionPixelDepth)
    _p, _y = math.radians(-60), math.radians(30)
    def ins(): return [('A', a), ('B', b), ('C', c3), ('Sl', slope), ('V', cv), ('Det', g.sp('DetailNormal', 0.35)), ('Rip', g.sp('RippleStrength', 1.8)),
            ('K1', k1), ('K2', k2), ('FoamK', g.sp('FoamAmount', 0.8)), ('SD', sdp), ('PD', pdp),
            ('Hor', g.vp('SkyHorizon', (0.75, 0.85, 0.95, 1))), ('Zen', g.vp('SkyZenith', (0.25, 0.5, 0.95, 1))), ('SkyE', g.sp('AirSkyExposure', 1.0)),
            ('Body', g.vp('WaterBody', (0.02, 0.22, 0.26, 1))), ('AbsT', g.vp('AbsorptionPerM', (0.30, 0.07, 0.045, 1))),
            ('SunD', g.vp('SunDirToward', (-math.cos(_p)*math.cos(_y), -math.cos(_p)*math.sin(_y), -math.sin(_p), 1))), ('SunI', g.sp('SunIntensity', 20.0))]
    col = g.custom(TOP + 'return lerp(col / max(op, 0.02), fc, foam);', ins())
    opc = g.custom(TOP + 'return saturate(max(op, foam));', ins(), unreal.CustomMaterialOutputType.CMOT_FLOAT1)
    g.out(col, MP.MP_EMISSIVE_COLOR); g.out(opc, MP.MP_OPACITY); return g.done()
mtop = build_top(wn, ct); L('top ok')

def build_plankton():
    g = G(ROOT + '/Materials/M_Plankton', blend=unreal.BlendMode.BLEND_MASKED, two_sided=True)
    g.m.set_editor_property('tangent_space_normal', False)
    wp = g.e(unreal.MaterialExpressionWorldPosition); tm = g.e(unreal.MaterialExpressionTime); cp = g.e(unreal.MaterialExpressionCameraPositionWS)
    uv0 = g.e(unreal.MaterialExpressionTextureCoordinate, coordinate_index=0); uv1 = g.e(unreal.MaterialExpressionTextureCoordinate, coordinate_index=1)
    def vw(x, y, z):
        e = g.e(unreal.MaterialExpressionTransform, transform_source_type=unreal.MaterialVectorCoordTransformSource.TRANSFORMSOURCE_VIEW, transform_type=unreal.MaterialVectorCoordTransform.TRANSFORM_WORLD)
        g.c(g.e(unreal.MaterialExpressionConstant3Vector, constant=unreal.LinearColor(x, y, z, 0)), e); return e
    code = '''
float r = U1.x, sz = U1.y;
float3 drift = float3(sin(t*0.37 + r*6.283)*12.0, cos(t*0.29 + r*4.1)*12.0, sin(t*0.5 + r*9.0)*6.0 + t*(0.5 + 1.5*r));
float B = 900.0;                                   // denser, closer layer: strong parallax against the 30 m snow box
float3 rel = P + float3(frac(r*3.1)*B, frac(r*7.7)*B, frac(r*5.3)*B) + drift - Cam;
float3 w = rel - B*floor(rel/B + 0.5);
float s = 0.12 + 0.35*sz*sz;
return (Cam + w + (U0.x*R + U0.y*Up) * s) - P;'''
    g.out(g.custom(code, [('P', wp), ('t', tm), ('Cam', cp), ('U0', uv0), ('U1', uv1), ('R', vw(1, 0, 0)), ('Up', vw(0, 1, 0))]), MP.MP_WORLD_POSITION_OFFSET)
    g.out(g.custom('return (1.0 - length(U.xy)) * (W.z < SZ ? 1.0 : -1.0);', [('U', uv0), ('W', wp), ('SZ', g.sp('SurfaceZ', 37.5))], unreal.CustomMaterialOutputType.CMOT_FLOAT1), MP.MP_OPACITY_MASK)
    g.out(g.e(unreal.MaterialExpressionCameraVectorWS), MP.MP_NORMAL)
    g.out(g.vp('Color', (0.45, 0.55, 0.42, 1)), MP.MP_BASE_COLOR); g.out(g.sp('Rough', 0.8), MP.MP_ROUGHNESS)
    g.out(g.custom('return float3(0.0008,0.0016,0.0012)*K*(0.6+0.4*sin(t*2.0+U1.x*50.0));', [('t', tm), ('U1', uv1), ('K', g.sp('EmitScale', 1.0))]), MP.MP_EMISSIVE_COLOR)
    return g.done()

def build_exhale():
    g = G(ROOT + '/Materials/M_DiverExhale', blend=unreal.BlendMode.BLEND_MASKED, two_sided=True)
    g.m.set_editor_property('tangent_space_normal', False)
    wp = g.e(unreal.MaterialExpressionWorldPosition); tm = g.e(unreal.MaterialExpressionTime); cp = g.e(unreal.MaterialExpressionCameraPositionWS)
    uv0 = g.e(unreal.MaterialExpressionTextureCoordinate, coordinate_index=0); uv1 = g.e(unreal.MaterialExpressionTextureCoordinate, coordinate_index=1)
    def vw(x, y, z):
        e = g.e(unreal.MaterialExpressionTransform, transform_source_type=unreal.MaterialVectorCoordTransformSource.TRANSFORMSOURCE_VIEW, transform_type=unreal.MaterialVectorCoordTransform.TRANSFORM_WORLD)
        g.c(g.e(unreal.MaterialExpressionConstant3Vector, constant=unreal.LinearColor(x, y, z, 0)), e); return e
    code = '''
// S28g: world-space exhale. MPC_Exhale ExO = camera position at this cycle's start (w = cycle index), ExF/ExR = camera axes then,
// ExV = camera velocity (release point follows the swim over the ~1.1 s release). ExO.w < 0 = never written: old camera-relative bubbles.
float r = U1.x, sz = U1.y;
float cyc = 4.6;                                          // one exhale every 4.6 s
float n = floor(t / cyc);
float age = frac(t / cyc) * cyc - r * 1.1;                // bubbles leave over ~1.1 s
float vis = step(0.0, age) * step(age, 2.4);
age = max(age, 0.0);
float side = (frac(r * 13.7) < 0.5) ? -1.0 : 1.0;         // regulator exhaust: both cheeks
float sw = side * (14.0 + 10.0 * frac(r * 5.3));
float3 base;
if (EO.w < -0.5) base = Cam + Fw * 18.0 + R * sw - float3(0, 0, 14.0);
else {
  vis *= step(abs(EO.w - n), 0.5);                        // origin of another cycle (cycle-edge frame): hide
  base = EO.xyz + EV.xyz * (r * 1.1) + EF.xyz * 18.0 + ER.xyz * sw - float3(0, 0, 14.0);
}
float3 off = float3(sin(t*4.0 + r*40.0), cos(t*3.3 + r*31.0), 0) * (2.0 + age * 5.0) + float3(0, 0, age * (45.0 + 35.0 * sz) + age * age * 8.0);
float s = (0.15 + 0.55 * sz) * (1.0 + age * 0.35) * vis;
return (base + off + (U0.x*R + U0.y*Up) * s) - P;'''
    # S28g (2026-10-24): world-space exhale - MPC_Exhale (ExO/ExF/ExR/ExV, written by tune_rt mv28_tick once per cycle; ExO.w < 0 = old camera-relative)
    mpcx = unreal.EditorAssetLibrary.load_asset('/Game/Shark/Core/FX/MPC_Exhale'); assert mpcx, 'MPC_Exhale missing (made by core_build/s28g_mat.py)'
    ex = [(n[:1] + n[2:], g.e(unreal.MaterialExpressionCollectionParameter, collection=mpcx, parameter_name=n)) for n in ('ExO', 'ExF', 'ExR', 'ExV')]
    g.out(g.custom(code, [('P', wp), ('t', tm), ('Cam', cp), ('U0', uv0), ('U1', uv1), ('R', vw(1, 0, 0)), ('Up', vw(0, 1, 0)), ('Fw', vw(0, 0, 1))] + ex), MP.MP_WORLD_POSITION_OFFSET)
    g.out(g.custom('return (1.0 - length(U.xy)) * (W.z < SZ ? 1.0 : -1.0);', [('U', uv0), ('W', wp), ('SZ', g.sp('SurfaceZ', 37.5))], unreal.CustomMaterialOutputType.CMOT_FLOAT1), MP.MP_OPACITY_MASK)
    g.out(g.e(unreal.MaterialExpressionCameraVectorWS), MP.MP_NORMAL)
    g.out(g.vp('Color', (0.05, 0.08, 0.09, 1)), MP.MP_BASE_COLOR); g.out(g.sp('Rough', 0.05), MP.MP_ROUGHNESS); g.out(g.sp('Spec', 1.0), MP.MP_SPECULAR)
    g.out(g.custom('float r = length(U.xy); float ring = smoothstep(0.55,0.92,r)*(1-smoothstep(0.92,1.0,r)); float hl = 1-smoothstep(0,0.25,length(U.xy-float2(-0.35,0.35))); return (float3(0.10,0.16,0.18)*ring + float3(0.4,0.5,0.5)*hl)*K;',
                   [('U', uv0), ('K', g.sp('Glow', 0.35))]), MP.MP_EMISSIVE_COLOR)
    return g.done()
mpl = build_plankton(); mex = build_exhale(); L('particles ok')

# ---- per level: air-side copy of every water grid + plankton + exhale actors
mel_ = unreal.MaterialEditingLibrary; eal_ = unreal.EditorAssetLibrary
atools = unreal.AssetToolsHelpers.get_asset_tools()
les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem); eas_ = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
sm_snow = eal_.load_asset(ROOT + '/Meshes/SM_MarineSnow/StaticMeshes/SM_MarineSnow'); sm_bub = eal_.load_asset(ROOT + '/Meshes/SM_BubbleColumn/StaticMeshes/SM_BubbleColumn')
SC = ['WaveAmpCm', 'WaveLenCm', 'WaveSpeed', 'Steep', 'DetailNormal', 'RippleStrength', 'AirSkyExposure', 'SunIntensity']
VC = ['SkyHorizon', 'SkyZenith', 'WaterBody', 'SunDirToward']
maps = sorted(str(a.package_name) for a in unreal.AssetRegistryHelpers.get_asset_registry().get_assets_by_path('/Game/Shark/Maps') if str(a.asset_name).startswith('L_') and str(a.asset_name) not in ('L_MainMenu', 'L_GameplayTest'))
for mp in maps:
    nm = mp.rsplit('/L_', 1)[1]
    les.load_level(mp); acts = eas_.get_all_level_actors()
    for a in acts:
        if a.get_actor_label().startswith(('WaterTop_', 'Plankton', 'DiverExhale')): eas_.destroy_actor(a)
    acts = eas_.get_all_level_actors()
    # the level's water absorption (PP MI) feeds the air-side tint
    absv = None
    for a in acts:
        if isinstance(a, unreal.PostProcessVolume):
            for x in a.settings.get_editor_property('weighted_blendables').get_editor_property('array'):
                o = x.get_editor_property('object')
                if isinstance(o, unreal.MaterialInstance) and o.get_base_material().get_name() == 'M_PP_Water_Faithful':
                    absv = mel_.get_material_instance_vector_parameter_value(o, 'AbsorptionPerM')
    nw = 0
    for a in acts:
        if not isinstance(a, unreal.StaticMeshActor): continue
        smc = a.static_mesh_component
        if smc.get_num_materials() < 1: continue
        mt = smc.get_material(0)
        if not mt or mt.get_base_material().get_name() != 'M_WaterSurface_Faithful': continue
        mip = '/Game/Shark/Water/Materials/MI_WaterTop_%s_%d' % (nm, nw)
        mi = eal_.load_asset(mip) if eal_.does_asset_exist(mip) else atools.create_asset(mip.rsplit('/', 1)[1], '/Game/Shark/Water/Materials', unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
        mel_.set_material_instance_parent(mi, mtop)
        if isinstance(mt, unreal.MaterialInstance):
            for p in SC: mel_.set_material_instance_scalar_parameter_value(mi, p, mel_.get_material_instance_scalar_parameter_value(mt, p))
            for p in VC: mel_.set_material_instance_vector_parameter_value(mi, p, mel_.get_material_instance_vector_parameter_value(mt, p))
        if absv: mel_.set_material_instance_vector_parameter_value(mi, 'AbsorptionPerM', absv)
        eal_.save_loaded_asset(mi)
        t = eas_.spawn_actor_from_class(unreal.StaticMeshActor, a.get_actor_location(), a.get_actor_rotation())
        t.set_actor_scale3d(a.get_actor_scale3d()); t.set_actor_label('WaterTop_%d' % nw)
        t.static_mesh_component.set_static_mesh(smc.static_mesh); t.static_mesh_component.set_material(0, mi)
        t.static_mesh_component.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION); t.static_mesh_component.set_editor_property('cast_shadow', False)
        try: t.set_folder_path('Water')
        except Exception: pass
        nw += 1
    for lab, sm, mat in (('Plankton', sm_snow, mpl), ('DiverExhale', sm_bub, mex)):
        p = eas_.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(0, 0, 0), unreal.Rotator(0, 0, 0)); p.set_actor_label(lab)
        p.static_mesh_component.set_static_mesh(sm); p.static_mesh_component.set_material(0, mat)
        p.static_mesh_component.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION); p.static_mesh_component.set_editor_property('cast_shadow', False)
        p.static_mesh_component.set_editor_property('bounds_scale', 1000.0)
    les.save_current_level()
    L('%s: %d water tops, abs %s' % (nm, nw, absv))
L('done')
