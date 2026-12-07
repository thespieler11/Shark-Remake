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
import unreal, json, os, re

eal = unreal.EditorAssetLibrary
mel = unreal.MaterialEditingLibrary

LOG = {'weapons': {}, 'water_shaders': {}, 'water_mis': {}, 'pp_mis': {}, 'errors': []}

# ==============================================================================
# 1. Wire smoothed 78-sided bangstick & bangstick2 (and verify co2stick)
# ==============================================================================
WEPS = [
    ('bangstick',  '/Game/Shark/Core/Data/DA_W_weapon01_bangstick',  '/Game/Shark/ShipTune/Weapons/bangstick/bangstick_smooth/StaticMeshes/SM_bangstick_smooth',  '/Game/Shark/Core/Weapons/SM_W_bangstick_mesh/mesh/Materials/MI_ViewGun'),
    ('bangstick2', '/Game/Shark/Core/Data/DA_W_weapon02_bangstick2', '/Game/Shark/ShipTune/Weapons/bangstick2/bangstick2_smooth/StaticMeshes/SM_bangstick2_smooth', '/Game/Shark/Core/Weapons/SM_W_bangstick2_mesh/mesh/Materials/MI_ViewGun'),
    ('co2stick',   '/Game/Shark/Core/Data/DA_W_weapon00_co2stick',   '/Game/Shark/ShipTune/Weapons/co2stick/co2stick_smooth/StaticMeshes/SM_co2stick_smooth',    '/Game/Shark/Core/Weapons/SM_W_co2stick_mesh/mesh/Materials/MI_ViewGun'),
]
for name, da_path, sm_path, mat_path in WEPS:
    try:
        sm = unreal.load_asset(sm_path)
        mi = unreal.load_asset(mat_path)
        da = unreal.load_asset(da_path)
        if not sm or not mi or not da:
            raise RuntimeError(f'Missing asset sm={bool(sm)} mi={bool(mi)} da={bool(da)}')
        sm.set_material(0, mi)
        eal.save_loaded_asset(sm)
        da.set_editor_property('GunMesh', sm)
        eal.save_loaded_asset(da)
        LOG['weapons'][name] = {'ok': True, 'sm': sm.get_path_name(), 'mat': mi.get_path_name(), 'da': da.get_path_name()}
    except Exception as e:
        LOG['weapons'][name] = {'ok': False, 'error': str(e)}
        LOG['errors'].append(f'weapon_{name}: {e}')

# ==============================================================================
# 2. AAA Water Shaders Overhaul (W75 AAA on W25 > 1.5 branch + M_PP_Water_Stack)
# ==============================================================================

# 2A. M_WaterSurface_Faithful (underside ceiling looking up from underwater)
SF_PATH = '/Game/Shark/Water/Materials/M_WaterSurface_Faithful'
SF_W75 = r'''if (W25 > 1.5) {   // W75 AAA underside: chromatic dispersion Snell window, 5-layer liquid-mercury capillary TIR ceiling, underside caustic lattice & glints
  float2 rq = n * 1.25;
  rq += float2(sin(dot(Wp.xy, float2(0.019, 0.015)) + T * 1.5), cos(dot(Wp.xy, float2(-0.013, 0.021)) - T * 1.2)) * 0.040 * RipK;
  rq += float2(sin(dot(Wp.xy, float2(0.071, -0.047)) - T * 2.7), cos(dot(Wp.xy, float2(0.043, 0.069)) + T * 2.2)) * 0.022 * RipK;
  rq += float2(sin(dot(Wp.xy, float2(0.165, 0.118)) + T * 3.9), cos(dot(Wp.xy, float2(-0.128, 0.184)) - T * 3.4)) * 0.011 * RipK;
  rq += float2(sin(dot(Wp.xy, float2(0.34, -0.27)) - T * 5.2), cos(dot(Wp.xy, float2(0.25, 0.36)) + T * 4.8)) * 0.005 * RipK * (1.0 - smoothstep(6.0, 22.0, dm));
  float3 Nq = normalize(float3(-rq.x, -rq.y, 1));
  float cq = saturate(dot(v, Nq)); float s2 = 1.0 - cq * cq;
  float3 eta = float3(1.328, 1.333, 1.339);
  float3 s2t = eta * eta * s2; float3 ct = sqrt(saturate(1.0 - s2t));
  float3 rs = (eta * cq - ct) / (eta * cq + ct + 1e-5); float3 rp = (cq - eta * ct) / (cq + eta * ct + 1e-5);
  float3 Fq = saturate(0.5 * (rs * rs + rp * rp));
  Fq = lerp(Fq, 1.0, smoothstep(0.975, 1.0, s2t));
  Fq *= 1.0 - saturate(SeeB);
  float3 tq = normalize(1.333 * v + (ct.g - 1.333 * cq) * Nq);
  float zq = saturate(v.z);
  float3 skq = lerp(Hor.rgb * 1.30, Zen.rgb, pow(saturate(tq.z), 0.55)) * SkyI;
  float3 winq = (skq * 1.38 + Sh.rgb * 0.42) * WinK * (0.85 + 1.50 * pow(zq, 1.4));
  float suq = saturate(dot(tq, sd));
  float3 sunq = step(0.05, SunI) * (pow(suq, 900.0) * 10.0 + pow(suq, 55.0) * 0.75 + pow(suq, 6.0) * 0.16) * SunI * float3(1.0, 0.97, 0.88);
  float edge = smoothstep(0.76, 0.96, s2 * 1.776) * (1.0 - smoothstep(0.96, 1.0, s2 * 1.776));
  winq *= 1.0 + edge * float3(-0.18, 0.08, 0.42);
  float cnq = saturate(K1.r * K2.r * 3.5); cnq *= cnq;
  float bands = saturate(0.5 + 3.4 * (rq.x * 0.72 + rq.y * 0.52));
  float3 tirq = lerp(Deep.rgb, Sh.rgb, 0.30 + 0.45 * bands) * (0.92 + 0.62 * bands) * lerp(0.60, 1.0, saturate(TirK));
  tirq += Sh.rgb * 0.28 * pow(bands, 3.0) * max(SunI, 0.25);
  float3 ucq = (winq + sunq) * (1.0 - Fq) + tirq * Fq;
  ucq += (Sh.rgb * 2.0 + float3(0.18, 0.24, 0.26)) * cnq * Shim * (0.45 + 0.55 * (1.0 - Fq.g)) * lerp(0.40, 1.0, zq);
  float hq = saturate(dot(Nq, normalize(sd + float3(0, 0, 1))));
  ucq += (pow(hq, 850.0) * 1.6 + pow(hq, 130.0) * 0.09) * GlintK * max(SunI, 0.25) * 0.10 * float3(0.95, 1.0, 1.0);
  float mmq = smoothstep(FgS, FgE, dm * max(Tb, 0.2));
  mmq *= lerp(1.0, 0.25, (1.0 - Fq.g) * saturate(zq * 1.4));
  mmq *= 1.0 - 0.85 * saturate(SeeB);
  return lerp(ucq, lerp(Deep.rgb, Sh.rgb, pow(zq, 3.0)), saturate(mmq));
}
'''

# 2B. M_WaterTop_Real (above-water ocean surface: capillary micro-ripples, GGX sun path, emerald SSS, boat/shoreline contact foam & crest whitecaps)
TP_PATH = '/Game/Shark/Water/Materials/M_WaterTop_Real'
TP_W75 = r'''if (W25 > 1.5) {   // W75 AAA air side: multi-scale capillary normals, GGX sun path, emerald backlit SSS, boat/shore contact foam & whitecaps
  float dq = saturate((PD - 1200.0) / 18000.0);
  float nearF = 1.0 - smoothstep(400.0, 4500.0, PD);
  float2 nq = n * lerp(1.18, 0.45, dq) + D.xy * 0.18 * RoughVar * (1.0 - dq) + C.xy * 0.14 * nearF;
  float3 Nq = normalize(float3(-nq.x, -nq.y, 1));
  float cq = saturate(dot(-v, Nq));
  float frq = 0.02 + 0.98 * pow(1.0 - cq, 5.0);
  float3 rq = reflect(v, Nq); rq.z = abs(rq.z);
  float rsd = saturate(dot(rq, sd));
  float3 skq = lerp(Hor.rgb * 1.18, Zen.rgb, pow(saturate(rq.z), 0.45)) * SkyE;
  skq += Hor.rgb * SkyE * 0.42 * pow(rsd, 4.0);
  float3 Hq = normalize(sd - v);
  float a = lerp(0.042, 0.20, dq); float a2 = a * a;
  float nh = saturate(dot(Nq, Hq));
  float Dg = a2 / (3.14159 * pow(nh * nh * (a2 - 1.0) + 1.0, 2.0));
  float spq = min(Dg * frq * 0.28, 45.0) * SunI * saturate(sd.z * 4.0);
  float2 sh2 = normalize(sd.xy + float2(1e-4, 0.0));
  float back = saturate(dot(-v.xy, sh2) * 0.5 + 0.5);
  float crest = saturate(dot(nq, -sh2) * 5.5);
  float3 sssq = Body.rgb * float3(0.45, 1.32, 1.18) * crest * back * (0.40 + 0.60 * saturate(sd.z)) * 1.15;
  // Boat hull & shoreline lacy contact foam + steep crest whitecaps (using scrolling K1/K2 noise & SD-PD water thickness)
  float wdep = max(SD - PD, 0.0) * saturate(-v.z);
  float fpat = smoothstep(0.28, 0.78, K1.r * 0.62 + K2.r * 0.58);
  float shoreF = (1.0 - smoothstep(6.0, 85.0, wdep)) * smoothstep(1.0, 4.0, wdep) * (0.45 + 0.55 * fpat) * (1.0 - dq);
  float crestF = smoothstep(0.22, 0.42, length(nq)) * fpat * 0.38 * (1.0 - dq);
  float foamA = saturate(max(shoreF * 0.80, crestF)) * saturate(FoamK);
  float3 foamCol = lerp(Hor.rgb * SkyE * 0.85, float3(0.92, 0.97, 1.0) * max(SkyE, 0.45), 0.75);
  float3 colq = body * (1.0 - Tw) * (1.0 - frq) + sssq * (1.0 - frq) + skq * frq + spq;
  colq = lerp(colq, foamCol, foamA);
  colq = lerp(colq, Hor.rgb * SkyE * 0.9, fade);
  float opq = 1.0 - (1.0 - frq) * Tl * (1.0 - fade);
  opq = max(opq, foamA * 0.92);
  opq = lerp(opq, 1.0, saturate((SD - PD - 3000.0) / 3000.0));
  if (v.z > 0.04) { opq = 0.0; }
  %RET%
}
'''

def replace_w28_or_insert(mat_path, new_block, is_top=False):
    m = unreal.load_asset(mat_path)
    if not m:
        raise RuntimeError(f'Missing {mat_path}')
    patched = 0
    for c in unreal.ObjectIterator(unreal.MaterialExpressionCustom):
        if c.get_outer() != m:
            continue
        code = c.get_editor_property('code')
        if 'W25 > 0.5' not in code:
            continue
        ret = ''
        if is_top:
            s = code.rstrip()
            if s.endswith('return col / max(op, 0.02);'): ret = 'return colq / max(opq, 0.02);'
            elif s.endswith('return saturate(op);'): ret = 'return saturate(opq);'
            else: continue
        blk = new_block.replace('%RET%', ret) if is_top else new_block
        # Replace existing W25 > 1.5 block if present, else insert before W25 > 0.5
        if 'if (W25 > 1.5)' in code:
            # Find start of if (W25 > 1.5) and end right before if (W25 > 0.5)
            i0 = code.index('if (W25 > 1.5)')
            i1 = code.index('if (W25 > 0.5)', i0)
            new_code = code[:i0] + blk + code[i1:]
        else:
            i1 = code.index('if (W25 > 0.5)')
            new_code = code[:i1] + blk + code[i1:]
        c.set_editor_property('code', new_code)
        patched += 1
    if patched:
        mel.recompile_material(m)
        eal.save_loaded_asset(m, False)
    return patched

try:
    n_sf = replace_w28_or_insert(SF_PATH, SF_W75, is_top=False)
    LOG['water_shaders']['M_WaterSurface_Faithful'] = {'patched': n_sf}
except Exception as e:
    LOG['errors'].append(f'SF: {e}')

try:
    n_tp = replace_w28_or_insert(TP_PATH, TP_W75, is_top=True)
    LOG['water_shaders']['M_WaterTop_Real'] = {'patched': n_tp}
except Exception as e:
    LOG['errors'].append(f'TP: {e}')

# 2C. M_PP_Water_Stack: Chromatic dispersion traced caustics + richer waterline meniscus lens
PPW_PATH = '/Game/Shark/Test29/Fidelity/Water/M_PP_Water_Stack'
try:
    m = unreal.load_asset(PPW_PATH)
    n_ppw = 0
    old_c = (
        "    float wcT0 = Texture2DSampleGrad(CT, CTSampler, wcO0 + wcU * (803.0 / 4096.0), wcDx, wcDy).r;\n"
        "    float wcT1 = Texture2DSampleGrad(CT, CTSampler, wcO1 + wcU * (803.0 / 4096.0), wcDx, wcDy).r;\n"
        "    float wcT = lerp(wcT0, wcT1, wcA) / 0.2622;                                              // mean 1: gaps ~0.8, net peaks ~3.8\n"
        "    wcT = lerp(wcT, 1.0, saturate(wcDm / max(StCausDepthM, 1.0)) * 0.25);                    // deep water softens the net\n"
        "    float wcKK = saturate(wcK * 0.6 * exp(-wcDm / max(StCausDepthM, 1.0))) * wcW;   // wst3: dial can beat the depth fade             // own depth fade: e-fold StCausDepthM (25 m), not the legacy CausDepthK\n"
        "    C.rgb *= clamp(1.0 + wcKK * (wcT - 1.0), 0.0, max(StCausPeak, 1.0));"
    )
    new_c = (
        "    float2 wcDsp = float2(0.0020, 0.0012) * exp(-wcDm / 10.0) * (1.0 - smoothstep(4.0, 16.0, d));   // W75 chromatic caustic dispersion\n"
        "    float2 wcUR = frac(wcQ + wcDsp); float2 wcUB = frac(wcQ - wcDsp);\n"
        "    float wcT0g = Texture2DSampleGrad(CT, CTSampler, wcO0 + wcU * (803.0 / 4096.0), wcDx, wcDy).r;\n"
        "    float wcT1g = Texture2DSampleGrad(CT, CTSampler, wcO1 + wcU * (803.0 / 4096.0), wcDx, wcDy).r;\n"
        "    float wcT0r = Texture2DSampleGrad(CT, CTSampler, wcO0 + wcUR * (803.0 / 4096.0), wcDx, wcDy).r;\n"
        "    float wcT1r = Texture2DSampleGrad(CT, CTSampler, wcO1 + wcUR * (803.0 / 4096.0), wcDx, wcDy).r;\n"
        "    float wcT0b = Texture2DSampleGrad(CT, CTSampler, wcO0 + wcUB * (803.0 / 4096.0), wcDx, wcDy).r;\n"
        "    float wcT1b = Texture2DSampleGrad(CT, CTSampler, wcO1 + wcUB * (803.0 / 4096.0), wcDx, wcDy).r;\n"
        "    float3 wcT3 = float3(lerp(wcT0r, wcT1r, wcA), lerp(wcT0g, wcT1g, wcA), lerp(wcT0b, wcT1b, wcA)) / 0.2622;\n"
        "    wcT3 = lerp(wcT3, float3(1.0, 1.0, 1.0), saturate(wcDm / max(StCausDepthM, 1.0)) * 0.25);\n"
        "    float wcKK = saturate(wcK * 0.64 * exp(-wcDm / max(StCausDepthM, 1.0))) * wcW;\n"
        "    C.rgb *= clamp(1.0 + wcKK * (wcT3 - 1.0), 0.0, max(StCausPeak, 1.0));"
    )
    old_mn = (
        "float mn = saturate((1.0 - smoothstep(0.0, 2.2, abs(Pn.z - h))) * under * (1.0 - under) * 4.0);\n"
        "col = lerp(col, col * 0.78 + Sh.rgb * 0.18, mn * MenK * 0.45);  // subtler droplets/meniscus"
    )
    new_mn = (
        "float mn = saturate((1.0 - smoothstep(0.0, 3.6, abs(Pn.z - h))) * under * (1.0 - under) * 4.2);\n"
        "col = lerp(col, col * 0.72 + Sh.rgb * 0.32 + float3(0.05, 0.09, 0.11), mn * MenK * 0.65);  // W75 luminous waterline meniscus lens"
    )
    for c in unreal.ObjectIterator(unreal.MaterialExpressionCustom):
        if c.get_outer() != m: continue
        code = c.get_editor_property('code')
        ch = False
        if old_c in code:
            code = code.replace(old_c, new_c, 1); ch = True
        if old_mn in code:
            code = code.replace(old_mn, new_mn, 1); ch = True
        if ch:
            c.set_editor_property('code', code); n_ppw += 1
    if n_ppw:
        mel.recompile_material(m)
        eal.save_loaded_asset(m, False)
    LOG['water_shaders']['M_PP_Water_Stack'] = {'patched': n_ppw}
except Exception as e:
    LOG['errors'].append(f'PPW: {e}')

# 2D. M_PP_Scatter: set GlowSoft = 1.0 for clean jittered scatter (no tap rings)
try:
    msc = unreal.load_asset('/Game/Shark/Levels/Common/Materials/M_PP_Scatter')
    for p in unreal.ObjectIterator(unreal.MaterialExpressionScalarParameter):
        if p.get_outer() == msc and str(p.get_editor_property('parameter_name')) == 'GlowSoft':
            p.set_editor_property('default_value', 1.0)
    mel.recompile_material(msc)
    eal.save_loaded_asset(msc, False)
    LOG['water_shaders']['M_PP_Scatter_GlowSoft'] = 1.0
except Exception as e:
    LOG['errors'].append(f'Scatter: {e}')

# ==============================================================================
# 3. Set W25 = 2.0 (W75 AAA) on ALL MI_SF_L_* & MI_TOP_L_* + polish sun shafts on day MI_PP_Water_*
# ==============================================================================
sf_cnt = tp_cnt = pp_cnt = 0
NIGHT_LVLS = {'FloridaPlatform', 'PalauReef', 'AustraliaReef', 'Mystery'}
for ap in eal.list_assets('/Game/Shark', recursive=True, include_folder=False):
    bn = ap.rsplit('/', 1)[-1].split('.')[0]
    if bn.startswith('MI_SF_L_') or bn.startswith('MI_TOP_L_'):
        mi = unreal.load_asset(ap)
        if isinstance(mi, unreal.MaterialInstanceConstant):
            mel.set_material_instance_scalar_parameter_value(mi, 'W25', 2.0)
            eal.save_loaded_asset(mi)
            if bn.startswith('MI_SF_L_'): sf_cnt += 1
            else: tp_cnt += 1
    elif bn.startswith('MI_PP_Water_') or bn.startswith('MI_WStack_'):
        mi = unreal.load_asset(ap)
        if isinstance(mi, unreal.MaterialInstanceConstant):
            is_night = any(nl.lower() in bn.lower() for nl in NIGHT_LVLS)
            cur_sh = mel.get_material_instance_scalar_parameter_value(mi, 'StShaft')
            if not is_night:
                if cur_sh < 0.48:
                    mel.set_material_instance_scalar_parameter_value(mi, 'StShaft', 0.48)
                cur_ck = mel.get_material_instance_scalar_parameter_value(mi, 'StCausK')
                if cur_ck < 1.15:
                    mel.set_material_instance_scalar_parameter_value(mi, 'StCausK', 1.15)
                mel.set_material_instance_scalar_parameter_value(mi, 'StCausPeak', 2.65)
            else:
                if cur_sh < 0.14:
                    mel.set_material_instance_scalar_parameter_value(mi, 'StShaft', 0.14)
            eal.save_loaded_asset(mi)
            pp_cnt += 1

LOG['water_mis'] = {'sf_W25_2': sf_cnt, 'top_W25_2': tp_cnt, 'pp_water_tuned': pp_cnt}

out_json = str(_CR_LOGS / 'apply_cand75_water_and_weapons.json')
with open(out_json, 'w') as f:
    json.dump(LOG, f, indent=2)
print('CAND75_WATER_WEAPONS_DONE errors=', len(LOG['errors']), 'sf=', sf_cnt, 'top=', tp_cnt, 'pp=', pp_cnt)
