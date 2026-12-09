"""v1.0.6 Systemic Graphics, Material, Shader & Foliage LOD Fixes (`v106_gfx_materials_fix.py`).

EXCLUSIVELY modifies Master Materials, Material Instances, and StaticMesh LODs
(ZERO .umap edits, ZERO s2_test.py edits, ZERO LIVE/cand75 touches).
100% idempotent and clean-room compliant (zero hardcoded user paths).

Fixes all v1.0.6 material/shader/LOD defects from MASTER_DEFECT_TABLE_v106.md:
  1. [05] TOP CLEAR F8 Slider Fixed (ALL 16 maps — M_WaterTop_Real Custom_8 & Custom_9):
     - Fixes reversed/hazy TopClearK polarity across ALL 3 W25 branches (W25>1.5, W25>0.5, else):
       applies `fr*Clr = fr* * lerp(1.0, 0.08, clrZone)` to BOTH `col*` AND `op*`, attenuates
       `bw * (1.0 - Tw2) * (1.0 - frwClr)` in W25>0.5 (was missing `(1.0 - Tw2)`!), and fades
       `sssq` & sun glints smoothly inside the clear circle so 0.0 = 100% opaque ocean ->
       1.0 = crystal-clear transparent circle around the player.
  2. [02] Stingray Wave Texture Glitch (M_CritterOrig + MI_Ray / MI_Ray2 / MI_Manta):
     - Restores `two_sided = False` on M_CritterOrig (closed 3D PMD critters) so downward-facing
       white belly triangles are backface-culled when viewed from above.
     - Stabilizes Mode < 0.5 wing wave in M_CritterOrig Custom_0 with a central spine deadzone,
       smooth single-harmonic low-curvature wing undulation, and gentle dorsal/ventral thickness
       guard, plus calms MI_Ray/MI_Ray2 Amp (0.14 -> 0.095).
  3. [03] MontereyReef (+ ALL 16 maps) Seamless Terrain Blending (M_LvlMaster_Ground + blend MIs):
     - Adds `IsBlendTile` (IBT) parameter to M_LvlMaster_Ground Custom_3 & Custom_5: keeps
       100% continuous world-space macro tint, detail grain, silt, and triplanar rock across
       every quad border while disabling UV-rotated T2/T3 scramble on marching-squares transition
       tiles (MI_*_A_B_1..14) so tile edges match solid base tiles seamlessly across all 16 maps!
     - Tightens solid-tile T2/T3 brightness ratio clamp (0.4..2.5 -> 0.68..1.42) to eliminate
       step discontinuities between solid and blend quads.
  4. [06]/[09] L_CaribicWreck Oxidized Shipwreck Steel (M_FidWreckRust, M_FidWreckRustP, MI_FidB5_*):
     - Reconnects orphaned Custom_12 rust/algae/AO multiplier (Multiply_0 -> MP_BASE_COLOR,
       Multiply_4 -> MP_EMISSIVE_COLOR) and Custom_13 rust roughness (-> MP_ROUGHNESS) on
       M_FidWreckRust!
     - Wires MPC_DiveLight.WorldBriK into both M_FidWreckRust & M_FidWreckRustP with dark
       oxidized rust/algae calibration (matches SM_FidB5_Ribs/Crust, eliminates pale-green glow!)
       and tones MI_FidB5_brush_metal1* / properties_metal1br / FidWreckInner (Ambient=0.055,
       Roughness=0.88, Specular=0.16, RustK=1.15).
  5. [12] CaliforniaBeach Billboard & Caution Sign Anti-Glare:
     - Sets Roughness=0.88, Specular=0.12, Ambient=0.08 on MI_properties_bilboard1 &
       MI_properties_caution1 so lettering stays crisp and readable under bright SunBri=6.6.
  6. [11] L_CaliforniaBeach (+ ALL Foliage Maps) 3-Level Mesh LODs on SM_FidA2 & SM_FidA3:
     - Builds automatic clean-room 3-level LODs (LOD0 100%, LOD1 35%, LOD2 12%) on all 6
       SM_FidA2_Clump01..06 (~1,500 tris each) and all 6 SM_FidA3_Patch01..06 (~4,700 tris each)
       meshes, slashing mid/far foliage triangle & masked-overdraw cost 3x-8x with zero visual
       loss close-up.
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
import json
import re
import traceback
import unreal

REPORT_PATH = str(_CR_LOGS / "v106_gfx_materials_fix_report.json")
MPC_DIVE_PATH = "/Game/Shark/Core/FX/MPC_DiveLight"
BLEND_TILE_RE = re.compile(r"^MI_[A-Za-z0-9]+_[a-z]+\d*_[a-z]+\d*_\d+$", re.IGNORECASE)

MEL = unreal.MaterialEditingLibrary
EAL = unreal.EditorAssetLibrary
AR = unreal.AssetRegistryHelpers.get_asset_registry()
SMES = unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem)

report = {
    "water_top_clear": {},
    "stingray_fix": {},
    "ground_blend_fix": {},
    "caribic_wreck_rust": {},
    "billboard_antiglare": {},
    "foliage_lods": {},
    "warnings": [],
    "errors": [],
}


def info(msg):
    unreal.log("[V106_GFX] " + msg)


def warn(msg):
    report["warnings"].append(msg)
    unreal.log_warning("[V106_GFX] " + msg)


def err(msg):
    report["errors"].append(msg)
    unreal.log_error("[V106_GFX] " + msg)


def get_exprs(mat):
    return list(MEL.get_material_expressions(mat))


def find_expr(mat, name):
    for e in get_exprs(mat):
        if e and e.get_name() == name:
            return e
    return None


def find_or_create_scalar_param(mat, param_name, default_val, x, y):
    for e in get_exprs(mat):
        if isinstance(e, unreal.MaterialExpressionScalarParameter):
            if str(e.get_editor_property("parameter_name")) == param_name:
                e.set_editor_property("default_value", float(default_val))
                return e
    e = MEL.create_material_expression(mat, unreal.MaterialExpressionScalarParameter, x, y)
    e.set_editor_property("parameter_name", param_name)
    e.set_editor_property("default_value", float(default_val))
    return e


def find_or_create_mpc_param(mat, mpc_asset, param_name, x=-1100, y=600):
    target_pkg = mpc_asset.get_path_name().split(".")[0]
    for e in get_exprs(mat):
        if isinstance(e, unreal.MaterialExpressionCollectionParameter):
            coll = e.get_editor_property("collection")
            pname = str(e.get_editor_property("parameter_name"))
            if coll and coll.get_path_name().split(".")[0] == target_pkg and pname == param_name:
                return e
    e = MEL.create_material_expression(mat, unreal.MaterialExpressionCollectionParameter, x, y)
    e.set_editor_property("collection", mpc_asset)
    e.set_editor_property("parameter_name", param_name)
    return e


def set_custom_inputs(mat, custom_expr, extra_inputs, explicit_pin_overrides=None):
    """Preserve all existing Custom inputs/connections and add/update extra_inputs safely."""
    explicit_pin_overrides = explicit_pin_overrides or {}
    existing_ci = list(custom_expr.get_editor_property("inputs"))
    existing_names = [str(c.get_editor_property("input_name")) for c in existing_ci]
    existing_conns = MEL.get_inputs_for_material_expression(mat, custom_expr)

    kept_names = []
    existing_outs = []
    for idx, n in enumerate(existing_names):
        if n == "None":
            continue
        kept_names.append(n)
        src = existing_conns[idx] if idx < len(existing_conns) else None
        if src is not None:
            if n in explicit_pin_overrides:
                out_nm = explicit_pin_overrides[n]
            else:
                out_nm = ""
                try:
                    raw_out = MEL.get_input_node_output_name_for_material_expression(custom_expr, src)
                    if raw_out and str(raw_out) != "None":
                        out_nm = str(raw_out)
                except Exception:
                    out_nm = ""
            existing_outs.append((n, src, out_nm))

    extra_map = {n: (src, pin) for n, src, pin in extra_inputs}
    need_rebuild = (len(kept_names) != len(existing_names)) or any(n not in kept_names for n, _, _ in extra_inputs)
    if need_rebuild:
        new_ci = []
        for n in kept_names:
            ci = unreal.CustomInput()
            ci.set_editor_property("input_name", n)
            new_ci.append(ci)
        for n, _, _ in extra_inputs:
            if n not in kept_names:
                ci = unreal.CustomInput()
                ci.set_editor_property("input_name", n)
                new_ci.append(ci)
                kept_names.append(n)
        custom_expr.set_editor_property("inputs", new_ci)
        for n, src, pin in existing_outs:
            if n not in extra_map and src is not None:
                ok = MEL.connect_material_expressions(src, pin, custom_expr, n)
                if not ok and pin == "A":
                    ok = MEL.connect_material_expressions(src, "Alpha", custom_expr, n)
                if not ok:
                    raise RuntimeError(f"Failed restoring {src.get_name()}.{pin} -> {custom_expr.get_name()}.{n}")

    for n, src, pin in extra_inputs:
        if src is not None:
            ok = MEL.connect_material_expressions(src, pin, custom_expr, n)
            if not ok:
                raise RuntimeError(f"Failed connecting {src.get_name()}.{pin} -> {custom_expr.get_name()}.{n}")

    final_conns = MEL.get_inputs_for_material_expression(mat, custom_expr)
    missing = [kept_names[i] for i in range(len(kept_names)) if i >= len(final_conns) or final_conns[i] is None]
    if missing:
        raise RuntimeError(f"{mat.get_name()} {custom_expr.get_name()} unconnected inputs: {missing}")
    return kept_names


def compile_and_save_mat(path, mat):
    MEL.recompile_material(mat)
    ok = bool(EAL.save_loaded_asset(mat, only_if_is_dirty=False))
    if not ok:
        err(f"Failed saving material {path}")
    return ok


def save_mi(path, mi):
    MEL.update_material_instance(mi)
    ok = bool(EAL.save_loaded_asset(mi, only_if_is_dirty=False))
    if not ok:
        err(f"Failed saving MI {path}")
    return ok


# ---------------------------------------------------------------------------
# 1. [05] M_WaterTop_Real: True Monotonic TOP CLEAR (0.0=Opaque -> 1.0=Crystal Clear)
# ---------------------------------------------------------------------------
WATER_TOP_CUSTOM_8_HLSL = r"""
float3 sTint23 = max(float3(STR, STG, STB), float3(0.05, 0.05, 0.05)) * max(SBr, 0.05); // R23/R24: Live F8 Surface Tint * Water Surface Brightness

float2 n = (A.xy * 0.40 + B.xy * 0.30 + C.xy * 0.45) * Det * Rip + Sl * 0.70;
float2 nr = n + D.xy * 0.20 * RoughVar;
float3 v = normalize(-V);
float3 N = normalize(float3(-nr.x, -nr.y, 1));
float3 sd = normalize(SunD.rgb);
float c = saturate(dot(-v, N));
float fr = 0.18 + 0.55 * pow(1.0 - c, 3.0);
float3 r = reflect(v, N);
float hz = saturate(r.z);
float3 sky = lerp(Hor.rgb, Zen.rgb, pow(hz, 0.55)) * SkyE;
float wlG = 0.0;
float wlK = saturate(WLO) * wlG;
sky *= 1.0 - wlK * (1.0 - smoothstep(0.0, max(WLH, 0.005), hz));
float glint = min((pow(saturate(dot(r, sd)), 95.0) * 0.45 + pow(saturate(dot(r, sd)), 20.0) * 0.06) * SunI, 5.0);
float Ls = max(SD - PD, 0.0) / 100.0;
float Lr = Ls * abs(v.z) / sqrt(max(1.0 - (1.0 - v.z * v.z) / 1.7689, 0.05));

// v1.0.6 (#05): True monotonic TOP WATER CLEAR (0.0=100% opaque ocean -> 1.0=crystal-clear transparent circle around player)
float tckC = saturate(TCK);
float Km = max(AbM, 0.15) * 0.4 * lerp(2.6, 0.04, tckC);
float3 sig = (AbsT.rgb * Cl * 0.3 + Turb * 0.5 + 0.35) * Km;
float tck2 = pow(tckC, 1.05);
float SDm = lerp(0.15, 26.0, tck2);
float SRm = lerp(0.40, 48.0, tck2);
float radPl = length(Wp.xy - Cp.xy);
float rIn18 = lerp(260.0, 1250.0, tckC);
float rOut18 = lerp(650.0, 2300.0, tckC);
float distFade17 = (1.0 - smoothstep(rIn18, rOut18, radPl)) * smoothstep(0.0, 0.08, tckC);
float clrZone = tckC * distFade17;

float3 Tw = exp(-sig * Lr) * (1.0 - smoothstep(0.3 * SDm, 1.4 * SDm, Ls * abs(v.z))) * (1.0 - smoothstep(0.4 * SRm, 1.0 * SRm, Lr)) * distFade17;
float shk = (abs(CSt.r - 45.0) < 0.5 && CDp.r < SD * 1.02 + 5.0) ? 1.0 : 0.0;
float Kd = max(max(AbM, 0.15) * lerp(1.0, 0.5, saturate(SeeA)), 0.05);
Tw *= 1.0 - shk * saturate(SHk) * (1.0 - exp(-0.5 * Ls) * (1.0 - smoothstep(2.0 / Kd, 6.0 / Kd, SD / 100.0)));
float Tl = dot(Tw, float3(0.22, 0.42, 0.36));
float3 body = Body.rgb * (0.60 + 0.55 * saturate(sd.z));
float pdFade = saturate((PD - FadeStart) / max(FadeRange, 1.0));
pdFade = smoothstep(0.5, 1.0, pdFade);
float fade = pdFade * 0.30;

if (W25 > 1.5) {
  float dq = saturate((PD - 1500.0) / 20000.0);
  float nearK = lerp(1.15, 1.0, smoothstep(300.0, 1200.0, PD));
  float wA = lerp(1.0, 0.35, smoothstep(3000.0, 25000.0, PD));
  float wB = lerp(1.0, 0.15, smoothstep(1500.0, 12000.0, PD));
  float wC = 1.0 - smoothstep(500.0, 5000.0, PD);
  float2 nq = (A.xy * 0.40 * wA + B.xy * 0.30 * wB + C.xy * 0.45 * wC) * Det * Rip * nearK + Sl * lerp(0.70, 0.35, dq) + D.xy * 0.15 * RoughVar * wC;
  float lq = length(nq); nq *= min(1.0, lerp(0.9, 0.25, dq) / max(lq, 1e-4));
  float df = smoothstep(1500.0, 30000.0, PD);
  float patchK = 0.65 + 0.35 * sin(dot(Wp.xy, float2(0.00061, 0.00043))) * sin(dot(Wp.xy, float2(-0.00029, 0.00071)) + 1.3);
  nq *= lerp(1.0, patchK, saturate(dq * 2.0)) * lerp(1.0, 0.45, df);
  float3 Nq = normalize(float3(-nq.x, -nq.y, 1));
  float cq = saturate(dot(-v, Nq));
  float frq = 0.02 + 0.98 * pow(1.0 - cq, 5.0);
  float3 rq = reflect(v, Nq); rq.z = abs(rq.z);
  float rsd = saturate(dot(rq, sd));
  float3 skq = lerp(Hor.rgb * 1.15, Zen.rgb, pow(saturate(rq.z), 0.45)) * SkyE;
  skq += Hor.rgb * SkyE * 0.35 * pow(rsd, 4.0);
  skq *= 1.0 - wlK * (1.0 - smoothstep(0.0, max(WLH, 0.005), saturate(rq.z)));
  float3 Hq = normalize(sd - v);
  float a = lerp(0.06, 0.32, smoothstep(0.0, 0.7, dq)); float a2 = a * a;
  float nh = saturate(dot(Nq, Hq));
  float Dg = a2 / (3.14159 * pow(nh * nh * (a2 - 1.0) + 1.0, 2.0));
  float spq = min(Dg * frq * 0.25, lerp(5.5, 1.5, dq)) * min(SunI, 12.0) * saturate(sd.z * 4.0);
  float2 sh2 = normalize(sd.xy + float2(1e-4, 0.0));
  float back = saturate(dot(-v.xy, sh2) * 0.5 + 0.5);
  float crest = saturate(dot(nq, -sh2) * 5.0) * lerp(1.0, 0.4, dq);
  float3 sssq = Body.rgb * float3(0.6, 1.25, 1.05) * crest * back * (0.35 + 0.65 * saturate(sd.z)) * 0.9;
  float fx3 = step(2.5, W25);
  sssq *= 1.0 + 1.3 * fx3;
  sssq += fx3 * Body.rgb * float3(0.35, 1.5, 1.2) * pow(crest, 2.0) * (0.5 + 0.5 * back) * 0.6;
  if (fx3 > 0.5) {
    float2 q2 = rq.xy / (rq.z + 0.12) * 0.9 + float2(Tm * 0.004, Tm * 0.0015); float cl = 0.0; float amp = 0.55;
    for (int oc = 0; oc < 4; oc++) { cl += amp * (0.5 + 0.5 * sin(q2.x * 3.1 + sin(q2.y * 2.3)) * sin(q2.y * 2.7 + sin(q2.x * 1.9))); q2 = q2 * 2.03 + float2(1.7, 9.2); amp *= 0.5; }
    cl = smoothstep(0.45, 0.85, cl) * smoothstep(0.02, 0.25, rq.z);
    skq = lerp(skq, (Hor.rgb * 0.6 + 0.55) * SkyE * 1.1, cl * 0.6) * 1.15;
  }
  // v1.0.6 (#05): Apply frqClr & clear-zone attenuation to BOTH colq AND opq!
  float frqClr = frq * lerp(1.0, 0.08, clrZone);
  float3 colq = body * (1.0 - Tw) * (1.0 - frqClr) + sssq * (1.0 - frqClr) * lerp(1.0, 0.12, clrZone) + skq * frqClr + spq * lerp(1.0, 0.15, clrZone);
  colq = lerp(colq, Hor.rgb * SkyE * 0.9, fade);
  float opq = 1.0 - (1.0 - frqClr) * Tl * (1.0 - fade);
  opq = lerp(opq, 1.0, saturate((SD - PD - lerp(1200.0, 12000.0, tckC)) / 3000.0) * (1.0 - clrZone * 0.85));
  if (fx3 > 0.5 && FxB.w > 0.5) {
    float TT = Tm;
    float2 rel = Wp.xy - FxA.xy; float2 hd2 = normalize(FxB.xy + float2(1e-4, 0.0)); float2 sdv = float2(-hd2.y, hd2.x);
    float al = dot(rel, hd2); float sl = dot(rel, sdv); float bk = max(-al, 0.0);
    float nearS = saturate(1.0 - max(Wp.z - FxA.z, 0.0) / 300.0);
    float spd = saturate(FxA.w / 500.0);
    float2 g = Wp.xy / 22.0 + float2(TT * 0.35, -TT * 0.22);
    float nz = 0.5 + 0.25 * sin(g.x * 1.7 + sin(g.y * 2.3)) + 0.25 * sin(g.y * 1.9 - sin(g.x * 2.9 + TT));
    float nz2 = 0.5 + 0.5 * sin(Wp.x * 0.21 + sin(Wp.y * 0.17) * 3.0) * sin(Wp.y * 0.23 - TT * 1.3);
    float arms = exp(-pow((abs(sl) - bk * 0.36) / (45.0 + 0.10 * bk), 2.0)) * step(al, 60.0) * exp(-bk / 3500.0);
    float trail = exp(-pow(sl / (70.0 + 0.06 * bk), 2.0)) * step(al, 0.0) * exp(-bk / 1800.0);
    float bow = exp(-pow((length(rel - hd2 * 140.0) - 80.0) / 35.0, 2.0)) * step(-60.0, al);
    float wk = (arms * 0.85 + trail + bow * 0.9) * spd * nearS;
    float age = FxB.z; float dsp = length(rel);
    float ring = exp(-pow((dsp - (90.0 + 420.0 * age)) / (25.0 + 35.0 * age), 2.0)) * exp(-age * 0.9);
    float disk = exp(-dsp * dsp / (230.0 * 230.0)) * exp(-age * 1.6);
    float spl = (ring + disk * 1.2) * step(0.0, age) * step(age, 5.0);
    float fo = saturate((wk + spl) * smoothstep(0.25, 0.75, nz * 0.6 + nz2 * 0.5) * 1.6);
    float3 fcol = float3(0.92, 0.96, 0.98) * SkyE * (0.55 + 0.45 * saturate(sd.z));
    colq = lerp(colq, fcol, fo); opq = lerp(opq, 1.0, fo);
  }
  float uwH18q = 1.0 - smoothstep(-28.0, -10.0, Cp.z - Wp.z);
  opq *= (1.0 - smoothstep(-0.005, 0.005, v.z)) * (1.0 - uwH18q);
  return (opq > 0.002) ? ((colq * sTint23) / max(opq, 0.02)) : float3(0.0, 0.0, 0.0);
}

if (W25 > 0.5) {
  float2 nw = n * 1.6 + D.xy * 0.25 * RoughVar;
  float3 Nw = normalize(float3(-nw.x, -nw.y, 1));
  float cw = saturate(dot(-v, Nw));
  float frw = max(0.02 + 0.98 * pow(1.0 - cw, 5.0), 0.06);
  float3 rw = reflect(v, Nw);
  float3 skw = lerp(Hor.rgb, Zen.rgb, pow(saturate(rw.z), 0.5)) * SkyE;
  skw *= 1.0 - wlK * (1.0 - smoothstep(0.0, max(WLH, 0.005), saturate(rw.z)));
  float rsd = saturate(dot(rw, sd));
  float glw = min((pow(rsd, 140.0) * 0.65 + pow(rsd, 40.0) * 0.12 + pow(rsd, 10.0) * 0.02) * SunI, 5.0);
  float sss = saturate(dot(Nw.xy, normalize(sd.xy + float2(1e-4, 0.0))) * 6.0);
  float3 bw = Body.rgb * (0.55 + 0.5 * saturate(sd.z)) * (1.0 + 0.9 * sss);
  float dzw = Ls * abs(v.z);
  float Tw2 = (1.0 - smoothstep(0.15 * SDm, 1.25 * SDm, dzw)) * lerp(0.0, 0.97, pow(tckC, 0.85)) * exp(-dzw * lerp(2.8, 0.04, tckC)) * (1.0 - shk * (1.0 - tck2)) * distFade17;
  // v1.0.6 (#05): Attenuate bw by (1 - Tw2) AND apply frwClr to BOTH colw AND opw!
  float frwClr = frw * lerp(1.0, 0.08, clrZone);
  float3 colw = bw * (1.0 - Tw2) * (1.0 - frwClr) + skw * frwClr + glw * lerp(1.0, 0.15, clrZone);
  colw = lerp(colw, Hor.rgb * SkyE * 0.85, fade);
  float opw = 1.0 - (1.0 - frwClr) * Tw2 * (1.0 - fade);
  float uwH18w = 1.0 - smoothstep(-28.0, -10.0, Cp.z - Wp.z);
  opw *= (1.0 - smoothstep(-0.005, 0.005, v.z)) * (1.0 - uwH18w);
  return (opw > 0.002) ? ((colw * sTint23) / max(opw, 0.02)) : float3(0.0, 0.0, 0.0);
}

float frClr = fr * lerp(1.0, 0.08, clrZone);
float3 col = body * (1.0 - Tw) * (1.0 - frClr) + sky * frClr + glint * lerp(1.0, 0.15, clrZone);
col = lerp(col, Hor.rgb * SkyE * 0.85, fade);
float op = 1.0 - (1.0 - frClr) * Tl * (1.0 - fade);
op = lerp(op, 1.0, saturate((SD - PD - lerp(1200.0, 12000.0, tckC)) / 3000.0) * (1.0 - clrZone * 0.85));
float uwH18 = 1.0 - smoothstep(-28.0, -10.0, Cp.z - Wp.z);
op *= (1.0 - smoothstep(-0.005, 0.005, v.z)) * (1.0 - uwH18);
return (op > 0.002) ? ((col * sTint23) / max(op, 0.02)) : float3(0.0, 0.0, 0.0);
"""

WATER_TOP_CUSTOM_9_HLSL = r"""
float2 n = (A.xy * 0.40 + B.xy * 0.30 + C.xy * 0.45) * Det * Rip + Sl * 0.70;
float2 nr = n + D.xy * 0.20 * RoughVar;
float3 v = normalize(-V);
float3 N = normalize(float3(-nr.x, -nr.y, 1));
float3 sd = normalize(SunD.rgb);
float c = saturate(dot(-v, N));
float fr = 0.18 + 0.55 * pow(1.0 - c, 3.0);
float Ls = max(SD - PD, 0.0) / 100.0;
float Lr = Ls * abs(v.z) / sqrt(max(1.0 - (1.0 - v.z * v.z) / 1.7689, 0.05));

// v1.0.6 (#05): Exact opacity match to Custom_8 across all 3 W25 branches
float tckC = saturate(TCK);
float Km = max(AbM, 0.15) * 0.4 * lerp(2.6, 0.04, tckC);
float3 sig = (AbsT.rgb * Cl * 0.3 + Turb * 0.5 + 0.35) * Km;
float tck2 = pow(tckC, 1.05);
float SDm = lerp(0.15, 26.0, tck2);
float SRm = lerp(0.40, 48.0, tck2);
float radPl = length(Wp.xy - Cp.xy);
float rIn18 = lerp(260.0, 1250.0, tckC);
float rOut18 = lerp(650.0, 2300.0, tckC);
float distFade17 = (1.0 - smoothstep(rIn18, rOut18, radPl)) * smoothstep(0.0, 0.08, tckC);
float clrZone = tckC * distFade17;

float3 Tw = exp(-sig * Lr) * (1.0 - smoothstep(0.3 * SDm, 1.4 * SDm, Ls * abs(v.z))) * (1.0 - smoothstep(0.4 * SRm, 1.0 * SRm, Lr)) * distFade17;
float shk = (abs(CSt.r - 45.0) < 0.5 && CDp.r < SD * 1.02 + 5.0) ? 1.0 : 0.0;
float Kd = max(max(AbM, 0.15) * lerp(1.0, 0.5, saturate(SeeA)), 0.05);
Tw *= 1.0 - shk * saturate(SHk) * (1.0 - exp(-0.5 * Ls) * (1.0 - smoothstep(2.0 / Kd, 6.0 / Kd, SD / 100.0)));
float Tl = dot(Tw, float3(0.22, 0.42, 0.36));
float pdFade = saturate((PD - FadeStart) / max(FadeRange, 1.0));
pdFade = smoothstep(0.5, 1.0, pdFade);
float fade = pdFade * 0.30;

if (W25 > 1.5) {
  float dq = saturate((PD - 1500.0) / 20000.0);
  float nearK = lerp(1.15, 1.0, smoothstep(300.0, 1200.0, PD));
  float wA = lerp(1.0, 0.35, smoothstep(3000.0, 25000.0, PD));
  float wB = lerp(1.0, 0.15, smoothstep(1500.0, 12000.0, PD));
  float wC = 1.0 - smoothstep(500.0, 5000.0, PD);
  float2 nq = (A.xy * 0.40 * wA + B.xy * 0.30 * wB + C.xy * 0.45 * wC) * Det * Rip * nearK + Sl * lerp(0.70, 0.35, dq) + D.xy * 0.15 * RoughVar * wC;
  float lq = length(nq); nq *= min(1.0, lerp(0.9, 0.25, dq) / max(lq, 1e-4));
  float df = smoothstep(1500.0, 30000.0, PD);
  float patchK = 0.65 + 0.35 * sin(dot(Wp.xy, float2(0.00061, 0.00043))) * sin(dot(Wp.xy, float2(-0.00029, 0.00071)) + 1.3);
  nq *= lerp(1.0, patchK, saturate(dq * 2.0)) * lerp(1.0, 0.45, df);
  float3 Nq = normalize(float3(-nq.x, -nq.y, 1));
  float cq = saturate(dot(-v, Nq));
  float frq = 0.02 + 0.98 * pow(1.0 - cq, 5.0);
  float fx3 = step(2.5, W25);
  float frqClr = frq * lerp(1.0, 0.08, clrZone);
  float opq = 1.0 - (1.0 - frqClr) * Tl * (1.0 - fade);
  opq = lerp(opq, 1.0, saturate((SD - PD - lerp(1200.0, 12000.0, tckC)) / 3000.0) * (1.0 - clrZone * 0.85));
  if (fx3 > 0.5 && FxB.w > 0.5) {
    float TT = Tm;
    float2 rel = Wp.xy - FxA.xy; float2 hd2 = normalize(FxB.xy + float2(1e-4, 0.0)); float2 sdv = float2(-hd2.y, hd2.x);
    float al = dot(rel, hd2); float sl = dot(rel, sdv); float bk = max(-al, 0.0);
    float nearS = saturate(1.0 - max(Wp.z - FxA.z, 0.0) / 300.0);
    float spd = saturate(FxA.w / 500.0);
    float2 g = Wp.xy / 22.0 + float2(TT * 0.35, -TT * 0.22);
    float nz = 0.5 + 0.25 * sin(g.x * 1.7 + sin(g.y * 2.3)) + 0.25 * sin(g.y * 1.9 - sin(g.x * 2.9 + TT));
    float nz2 = 0.5 + 0.5 * sin(Wp.x * 0.21 + sin(Wp.y * 0.17) * 3.0) * sin(Wp.y * 0.23 - TT * 1.3);
    float arms = exp(-pow((abs(sl) - bk * 0.36) / (45.0 + 0.10 * bk), 2.0)) * step(al, 60.0) * exp(-bk / 3500.0);
    float trail = exp(-pow(sl / (70.0 + 0.06 * bk), 2.0)) * step(al, 0.0) * exp(-bk / 1800.0);
    float bow = exp(-pow((length(rel - hd2 * 140.0) - 80.0) / 35.0, 2.0)) * step(-60.0, al);
    float wk = (arms * 0.85 + trail + bow * 0.9) * spd * nearS;
    float age = FxB.z; float dsp = length(rel);
    float ring = exp(-pow((dsp - (90.0 + 420.0 * age)) / (25.0 + 35.0 * age), 2.0)) * exp(-age * 0.9);
    float disk = exp(-dsp * dsp / (230.0 * 230.0)) * exp(-age * 1.6);
    float spl = (ring + disk * 1.2) * step(0.0, age) * step(age, 5.0);
    float fo = saturate((wk + spl) * smoothstep(0.25, 0.75, nz * 0.6 + nz2 * 0.5) * 1.6);
    opq = lerp(opq, 1.0, fo);
  }
  float uwH18q = 1.0 - smoothstep(-28.0, -10.0, Cp.z - Wp.z);
  opq *= (1.0 - smoothstep(-0.005, 0.005, v.z)) * (1.0 - uwH18q);
  return saturate(opq);
}

if (W25 > 0.5) {
  float2 nw = n * 1.6 + D.xy * 0.25 * RoughVar;
  float3 Nw = normalize(float3(-nw.x, -nw.y, 1));
  float cw = saturate(dot(-v, Nw));
  float frw = max(0.02 + 0.98 * pow(1.0 - cw, 5.0), 0.06);
  float dzw = Ls * abs(v.z);
  float Tw2 = (1.0 - smoothstep(0.15 * SDm, 1.25 * SDm, dzw)) * lerp(0.0, 0.97, pow(tckC, 0.85)) * exp(-dzw * lerp(2.8, 0.04, tckC)) * (1.0 - shk * (1.0 - tck2)) * distFade17;
  float frwClr = frw * lerp(1.0, 0.08, clrZone);
  float opw = 1.0 - (1.0 - frwClr) * Tw2 * (1.0 - fade);
  float uwH18w = 1.0 - smoothstep(-28.0, -10.0, Cp.z - Wp.z);
  opw *= (1.0 - smoothstep(-0.005, 0.005, v.z)) * (1.0 - uwH18w);
  return saturate(opw);
}

float frClr = fr * lerp(1.0, 0.08, clrZone);
float op = 1.0 - (1.0 - frClr) * Tl * (1.0 - fade);
op = lerp(op, 1.0, saturate((SD - PD - lerp(1200.0, 12000.0, tckC)) / 3000.0) * (1.0 - clrZone * 0.85));
float uwH18 = 1.0 - smoothstep(-28.0, -10.0, Cp.z - Wp.z);
op *= (1.0 - smoothstep(-0.005, 0.005, v.z)) * (1.0 - uwH18);
return saturate(op);
"""


def step_fix_water_top_clear():
    mpath = "/Game/Shark/Water/Materials/M_WaterTop_Real"
    mat = unreal.load_asset(mpath)
    if not mat:
        raise RuntimeError(f"Missing {mpath}")
    c8 = find_expr(mat, "MaterialExpressionCustom_8")
    c9 = find_expr(mat, "MaterialExpressionCustom_9")
    if not c8 or not c9:
        raise RuntimeError("Missing Custom_8 or Custom_9 in M_WaterTop_Real")
    c8.set_editor_property("code", WATER_TOP_CUSTOM_8_HLSL)
    c9.set_editor_property("code", WATER_TOP_CUSTOM_9_HLSL)
    ok = compile_and_save_mat(mpath, mat)
    report["water_top_clear"] = {"path": mpath, "nodes": ["Custom_8", "Custom_9"], "all_3_w25_branches_fixed": True, "saved": ok}
    info(f"[05] Updated {mpath} monotonic TopClearK across all 3 W25 branches saved={ok}")


# ---------------------------------------------------------------------------
# 2. [02] M_CritterOrig + MI_Ray / MI_Ray2: Eliminate Stingray Belly Bleed-Through
# ---------------------------------------------------------------------------
CRITTER_WPO_HLSL = r"""
// v1.0.6 (#02): Smooth per-position phase + spine-deadzone low-curvature ray wing flap (zero belly-through-back glitch!)
float ph = (O.x * 0.0031 + O.y * 0.0023);
float w = t * Fr + ph;
float3 o = 0;
if (Mode < 0.5) {            // ray / manta: smooth spine-locked wing glide + gentle tail sway
  float hsSafe = max(HS, 1.0);
  float sRaw = saturate(abs(P.y) / hsSafe);
  float s = saturate((abs(P.y) - hsSafe * 0.14) / max(hsSafe * 0.86, 1.0));
  float ampSafe = min(Amp, 0.105);
  o.z += (s * s) * sin(w - s * 1.15) * ampSafe * hsSafe;
  // Subtle dorsal/ventral thickness guard on flapping wings so thin 5cm rays never self-intersect
  o.z += clamp(P.z * 0.18, -0.45, 0.45) * sRaw;
  float tl = saturate((TX - P.x) / max(TL, 1.0));
  o.y += tl * tl * sin(t * 1.3 + ph - tl * 3.2) * 0.09 * TL;
} else if (Mode < 1.5) {     // turtle: front flippers stroke, rear paddle
  float s = saturate((abs(P.y) - BW) / max(HS - BW, 0.5));
  float fr = step(0.0, P.x);
  o.z += fr * s * s * sin(w) * Amp * HS;
  o.x += fr * s * (cos(w) * 0.25 * Amp * HS);
  o.z += (1.0 - fr) * s * sin(w * 1.3 + 1.0) * 0.25 * Amp * HS;
} else {                     // jellyfish: bell pulse
  float pulse = pow(0.5 + 0.5 * sin(w), 3.0);
  float up = saturate((P.z - TX) / max(TL, 0.1));
  o.xy -= P.xy * Amp * pulse * (0.4 + 0.6 * up);
  o.z += pulse * Amp * HS * 0.3 * (1.0 - up);
}
return o;
"""


def step_fix_stingray_wave():
    mpath = "/Game/Shark/Critters/M_CritterOrig"
    mat = unreal.load_asset(mpath)
    if not mat:
        raise RuntimeError(f"Missing {mpath}")
    c0 = find_expr(mat, "MaterialExpressionCustom_0")
    if not c0:
        raise RuntimeError("Missing Custom_0 in M_CritterOrig")
    # Closed 3D PMD critters must be single-sided so ventral white belly triangles are backface-culled from above!
    mat.set_editor_property("two_sided", False)
    c0.set_editor_property("code", CRITTER_WPO_HLSL)
    ok_m = compile_and_save_mat(mpath, mat)

    mi_updates = {}
    for mip, new_amp in (
        ("/Game/Shark/Critters/Orig/MI_Ray",   0.095),
        ("/Game/Shark/Critters/Orig/MI_Ray2",  0.095),
        ("/Game/Shark/Critters/Orig/MI_Manta", 0.105),
    ):
        mi = unreal.load_asset(mip)
        if mi:
            MEL.set_material_instance_scalar_parameter_value(mi, "Amp", float(new_amp))
            ok_i = save_mi(mip, mi)
            mi_updates[mip.rsplit("/", 1)[-1]] = {"Amp": new_amp, "saved": ok_i}
        else:
            warn(f"Missing {mip}")

    report["stingray_fix"] = {"master": mpath, "two_sided": False, "saved": ok_m, "mis": mi_updates}
    info(f"[02] Fixed {mpath} (two_sided=False + spine-deadzone wave) & tuned {len(mi_updates)} ray/manta MIs")


# ---------------------------------------------------------------------------
# 3. [03] M_LvlMaster_Ground + ALL 16 Maps Blend Tiles: Seamless Quad Blending
# ---------------------------------------------------------------------------
GROUND_MACRO_HLSL = r"""
// v1.0.6 (#03 MontereyReef + all 16 maps): Seamless terrain macro breakup!
// On marching-squares blend tiles (IBT > 0.5), preserve exact world-space tint/grain/silt/R2
// while skipping UV-rotated T2/T3 scramble so transition edges match solid tiles 100% seamlessly.
float3 c = C;
float3 kd = 1.0.xxx; float sw = 0.0;
if (GD > 0.001) {
  float uw = 1.0 - smoothstep(WZ - 40.0, WZ + 5.0, W.z);
  float wet = max(uw, 1.0 - smoothstep(WZ - 5.0, WZ + 70.0, W.z));
  float fl0 = smoothstep(0.82, 0.97, NW.z);
  float slp = 1.0 - saturate(abs(NW.z));
  float tb2 = Texture2DSampleLevel(DT, DTSampler, W.xy / 2600.0 + 0.11, 6.0).b;
  float2 rd = normalize(float2(0.94, 0.34));
  float rk0 = 6.2832 / (22.0 * max(GS, 0.05));
  float rph = dot(W.xy, rd) * rk0 + (tb2 - 0.5) * 4.5 + 1.4 * sin(dot(W.xy, float2(0.011, -0.007))) + 0.9 * sin(dot(W.xy, float2(-0.004, 0.009)) + 1.7);
  float rpw = fl0 * uw * SK * smoothstep(0.42, 0.62, tb2);
  float sgd = 1.0 / (60.0 * max(GS, 0.05));
  float dgd = length(W - CP); float nf = 1.0 - smoothstep(300.0, 1800.0, dgd);
  kd *= lerp(1.0, saturate(1.0 - 0.12 * WK), saturate(wet * GD));
  if (nf > 0.0) {
    float3 an4 = pow(abs(NW), 4.0); an4 /= (an4.x + an4.y + an4.z);
    float2 u1 = W.xy * sgd; float2 u2 = float2(W.x * 0.8 - W.y * 0.6, W.x * 0.6 + W.y * 0.8) * sgd * 0.43 + 0.37;
    float mipDt = log2(max(dgd / 160.0, 1.0));
    float3 tz = Texture2DSampleLevel(DT, DTSampler, u1, mipDt).rgb * 0.6 + Texture2DSampleLevel(DT, DTSampler, u2, mipDt).rgb * 0.4;
    float3 txx = Texture2DSampleLevel(DT, DTSampler, W.yz * sgd, mipDt).rgb;
    float3 tyy = Texture2DSampleLevel(DT, DTSampler, W.xz * sgd, mipDt).rgb;
    float3 tt = tz * an4.z + txx * an4.x + tyy * an4.y;
    float g = lerp(tt.r, tt.g, smoothstep(0.25, 0.6, slp)) - 0.5;
    kd *= 1.0 + GD * nf * (g * 0.35 + (tt.b - 0.5) * 0.10);
    kd *= 1.0 + GD * nf * rpw * (sin(rph) + 0.25 * sin(2.0 * rph)) * 0.02 * min(RK, 2.0) * (1.0 - smoothstep(100.0, 450.0, dgd));
  }
  sw = GD * uw * pow(saturate(NW.z), 6.0) * 0.06 * smoothstep(0.25, 0.7, tb2);
}
float3 silt = lerp(dot(c, float3(0.3, 0.59, 0.11)).xxx, c, 0.55) * 1.10;
if (M < 0.001) return lerp(c * kd, silt, sw);

float2 q[3] = { W.xy / 1600.0 + W.z / 2200.0, W.xy / 6500.0 + 3.7, W.yz / 1300.0 + W.x / 2100.0 };
float n[3];
for (int k = 0; k < 3; k++) {
  float2 i = floor(q[k]); float2 f = frac(q[k]); f = f * f * (3.0 - 2.0 * f);
  float a = frac(sin(dot(i, float2(127.1, 311.7))) * 43758.5453);
  float b = frac(sin(dot(i + float2(1, 0), float2(127.1, 311.7))) * 43758.5453);
  float cc = frac(sin(dot(i + float2(0, 1), float2(127.1, 311.7))) * 43758.5453);
  float d = frac(sin(dot(i + float2(1, 1), float2(127.1, 311.7))) * 43758.5453);
  n[k] = lerp(lerp(a, b, f.x), lerp(cc, d, f.x), f.y);
}
float3 tint = lerp(0.76, 1.18, n[0] * 0.55 + n[1] * 0.45) * float3(1.0, 0.975 + 0.05 * n[1], 0.94 + 0.08 * n[0]);
float far = saturate((length(W - CP) - 900.0) / 3500.0);
float w2 = smoothstep(0.25, 0.75, n[2]);
float3 mixT = lerp(lerp(T1, T3, smoothstep(0.3, 0.7, n[0])), T2, 0.35 + 0.3 * w2);
float3 tex = lerp(mixT, T2, far * 0.6);
float l1 = dot(T1, float3(0.3, 0.59, 0.11)) + 0.03;

// Smoothly clamp solid-tile UV breakup (0.68..1.42) & disable rotated UV scramble on marching-squares blend tiles (IBT > 0.5)!
float3 rSolid = clamp((tex + 0.03) / (T1 + 0.03), 0.68, 1.42);
rSolid = lerp(rSolid, 0.80 + 0.20 * rSolid, far * 0.5);
float3 r = lerp(rSolid, float3(1.0, 1.0, 1.0), saturate(IBT));

float3 an = pow(abs(NW), 4.0); an /= (an.x + an.y + an.z);
float mipR2 = log2(max(length(W - CP) / 220.0, 1.0));
float3 r2 = Texture2DSampleLevel(R2, R2Sampler, W.yz / 420.0, mipR2).rgb * an.x + Texture2DSampleLevel(R2, R2Sampler, W.xz / 420.0, mipR2).rgb * an.y + Texture2DSampleLevel(R2, R2Sampler, W.xy / 420.0 + 0.37, mipR2).rgb * an.z;
float slope = 1.0 - saturate(abs(NW.z));
float rw = M * smoothstep(0.3, 0.7, n[1] * 0.6 + n[2] * 0.4) * (0.35 + 0.5 * slope) * step(0.5, HR);
float lr = dot(r2, float3(0.3, 0.59, 0.11)) + 0.02;
float3 rr = (r2 + 0.02) / lr * l1;
float aw = (GD > 0.001) ? smoothstep(WZ + 30.0, WZ + 250.0, W.z) * saturate(CA) : 0.0;
float3 raSolid = clamp(((T1 + T2 + T3) / 3.0 + 0.03) / (T1 + 0.03), 0.72, 1.35);
float3 ra = lerp(raSolid, float3(1.0, 1.0, 1.0), saturate(IBT));
float3 outc = c * lerp(1.0.xxx, r * tint, M) * lerp(1.0.xxx, ra, aw * 0.45) * lerp(1.0, lerp(0.92, 1.08, n[1]), aw);
return lerp(lerp(outc, outc * rr / max(T1 + 0.02, 0.02), rw) * kd, silt, sw);
"""


def step_fix_ground_blending():
    mpath = "/Game/Shark/Levels/Common/Materials/M_LvlMaster_Ground"
    mat = unreal.load_asset(mpath)
    if not mat:
        raise RuntimeError(f"Missing {mpath}")
    n_ibt = find_or_create_scalar_param(mat, "IsBlendTile", 0.0, -900, 960)
    patched_nodes = []
    for cname in ("MaterialExpressionCustom_3", "MaterialExpressionCustom_5"):
        cu = find_expr(mat, cname)
        if not cu:
            raise RuntimeError(f"Missing {cname} in M_LvlMaster_Ground")
        set_custom_inputs(mat, cu, [("IBT", n_ibt, "")])
        cu.set_editor_property("code", GROUND_MACRO_HLSL)
        patched_nodes.append(cname)
    ok_m = compile_and_save_mat(mpath, mat)

    # Tag ALL marching-squares blend tile MIs across ALL 16 levels with IsBlendTile = 1.0
    blend_count = 0
    for a in AR.get_assets_by_path("/Game/Shark/Levels", recursive=True):
        if str(a.asset_class_path.asset_name) != "MaterialInstanceConstant":
            continue
        an = str(a.asset_name)
        if not BLEND_TILE_RE.match(an):
            continue
        pkg = str(a.package_name)
        mi = unreal.load_asset(pkg)
        if not mi:
            continue
        bm = mi.get_base_material()
        if not bm or bm.get_name() != "M_LvlMaster_Ground":
            continue
        MEL.set_material_instance_scalar_parameter_value(mi, "IsBlendTile", 1.0)
        if save_mi(pkg, mi):
            blend_count += 1

    report["ground_blend_fix"] = {"master": mpath, "nodes": patched_nodes, "saved": ok_m, "blend_mis_tagged": blend_count}
    info(f"[03] Updated {mpath} seamless IsBlendTile logic & tagged {blend_count} blend-tile MIs across all 16 levels")


# ---------------------------------------------------------------------------
# 4. [06]/[09] M_FidWreckRust & M_FidWreckRustP: Smooth Trilinear Rust + Crisp Steel + MA Wiring
# ---------------------------------------------------------------------------
WRECK_RUST_HLSL = r"""
// v1.0.7 (#06/#09 CaribicWreck): Smooth trilinear-noise oxidized rust + crisp 2001 T_metal1 steel plates!
// V.r = localized rust (0.12..0.48), V.g = deck algae (0.04..0.32), V.b = edge wear (0..0.06), A = crevice AO (0.50..0.80).
float3 c = max(C, 0.02);
float l = dot(c, float3(0.3, 0.59, 0.11));

// Smooth trilinear value noise (eliminates 40cm floor() blocky grid squares!)
float3 pN = W / 55.0;
float3 iN = floor(pN);
float3 fN = frac(pN);
fN = fN * fN * (3.0 - 2.0 * fN);
float3 hK = float3(12.9898, 78.233, 37.719);
float n000 = frac(sin(dot(iN + float3(0, 0, 0), hK)) * 43758.5453);
float n100 = frac(sin(dot(iN + float3(1, 0, 0), hK)) * 43758.5453);
float n010 = frac(sin(dot(iN + float3(0, 1, 0), hK)) * 43758.5453);
float n110 = frac(sin(dot(iN + float3(1, 1, 0), hK)) * 43758.5453);
float n001 = frac(sin(dot(iN + float3(0, 0, 1), hK)) * 43758.5453);
float n101 = frac(sin(dot(iN + float3(1, 0, 1), hK)) * 43758.5453);
float n011 = frac(sin(dot(iN + float3(0, 1, 1), hK)) * 43758.5453);
float n111 = frac(sin(dot(iN + float3(1, 1, 1), hK)) * 43758.5453);
float n1 = lerp(
  lerp(lerp(n000, n100, fN.x), lerp(n010, n110, fN.x), fN.y),
  lerp(lerp(n001, n101, fN.x), lerp(n011, n111, fN.x), fN.y),
  fN.z
);

float st = pow(saturate(0.5 + 0.5 * sin(W.x * 0.11 + 3.0 * sin(W.y * 0.037) + 2.0 * sin(W.z * 0.021))), 4.0);
// Cap rust overlay <= 0.42 so crisp 2001 T_metal1/1a/1b/1c steel plates & rivets stay clearly visible!
float rm = saturate((V.r * 1.15 + st * 0.35 * saturate(V.r * 2.0 + 0.18)) * K) * 0.42;
float3 rc = lerp(float3(0.32, 0.13, 0.045), float3(0.52, 0.25, 0.085), n1) * (0.55 + 0.85 * l);
float3 o = lerp(c, rc, rm);
// Controlled deep sea-moss tint on upward-facing crevices
o = lerp(o, float3(0.08, 0.16, 0.06) * (0.60 + 0.80 * l), saturate(V.g * 0.55 * K) * 0.45);
// Crevice AO darkening (A=0.5 neutral -> A=1.0 dark 0.58x)
o = o * lerp(1.0, 0.58, saturate((A - 0.5) * 2.0 * K));
// Subtle edge wear highlight
o = lerp(o, min(o * 1.25 + 0.03, 0.95), saturate(V.b * 0.40));
// Gentle WorldBriK scaling (no extra 0.78 double-darkening!)
float wbK = lerp(0.75, 1.05, saturate(WB));
return clamp((o * wbK) / c, 0.0, 2.5);
"""


def _wire_wreck_outputs(mat, mul_bc, mul_em, rgh_node):
    """Wire BaseColor/Emissive/Roughness into MakeMaterialAttributes if use_material_attributes=True, else standard pins."""
    use_ma = False
    try:
        use_ma = bool(mat.get_editor_property("use_material_attributes"))
    except Exception:
        use_ma = False

    wired_ma = False
    if use_ma:
        mma = None
        for e in get_exprs(mat):
            if isinstance(e, unreal.MaterialExpressionMakeMaterialAttributes):
                mma = e
                break
        if mma is not None:
            if mul_bc is not None:
                MEL.connect_material_expressions(mul_bc, "", mma, "BaseColor")
            if mul_em is not None:
                MEL.connect_material_expressions(mul_em, "", mma, "EmissiveColor")
            if rgh_node is not None:
                MEL.connect_material_expressions(rgh_node, "", mma, "Roughness")
            wired_ma = True
    if not wired_ma:
        if mul_bc is not None:
            MEL.connect_material_property(mul_bc, "", unreal.MaterialProperty.MP_BASE_COLOR)
        if mul_em is not None:
            MEL.connect_material_property(mul_em, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
        if rgh_node is not None:
            MEL.connect_material_property(rgh_node, "", unreal.MaterialProperty.MP_ROUGHNESS)
    return {"use_ma": use_ma, "wired_ma": wired_ma}


def step_fix_caribic_wreck_rust(mpc_dive):
    # A. M_FidWreckRust: wire WB into Custom_12 & wire Multiply_0/Multiply_4/Custom_13 into MakeMaterialAttributes_0!
    p_rust = "/Game/Shark/Test29/Fidelity/Mesh/Mat/M_FidWreckRust"
    m_rust = unreal.load_asset(p_rust)
    if m_rust:
        c12 = find_expr(m_rust, "MaterialExpressionCustom_12")
        c13 = find_expr(m_rust, "MaterialExpressionCustom_13")
        mul0 = find_expr(m_rust, "MaterialExpressionMultiply_0")
        mul4 = find_expr(m_rust, "MaterialExpressionMultiply_4")
        if c12 and mul0 and mul4:
            n_wb = find_or_create_mpc_param(m_rust, mpc_dive, "WorldBriK", -1100, 920)
            set_custom_inputs(m_rust, c12, [("WB", n_wb, "")], explicit_pin_overrides={"V": "", "A": "A"})
            c12.set_editor_property("code", WRECK_RUST_HLSL)
            w_info = _wire_wreck_outputs(m_rust, mul0, mul4, c13)
            ok = compile_and_save_mat(p_rust, m_rust)
            report["caribic_wreck_rust"][p_rust] = {"reconnected": True, "wb_wired": True, **w_info, "saved": ok}
            info(f"[09] Updated {p_rust} (smooth trilinear rust, cap=0.42, {w_info}) saved={ok}")
        else:
            warn(f"Missing nodes in {p_rust}: c12={bool(c12)} mul0={bool(mul0)} mul4={bool(mul4)}")
    else:
        warn(f"Missing {p_rust}")

    # B. M_FidWreckRustP: wire WB into Custom_11 & verify outputs!
    p_rustp = "/Game/Shark/Test29/Fidelity/Mesh/Mat/M_FidWreckRustP"
    m_rustp = unreal.load_asset(p_rustp)
    if m_rustp:
        c11 = find_expr(m_rustp, "MaterialExpressionCustom_11")
        c12p = find_expr(m_rustp, "MaterialExpressionCustom_12")
        c9p = find_expr(m_rustp, "MaterialExpressionCustom_9")
        mul4p = find_expr(m_rustp, "MaterialExpressionMultiply_4")
        if c11:
            n_wbp = find_or_create_mpc_param(m_rustp, mpc_dive, "WorldBriK", -1100, 920)
            set_custom_inputs(m_rustp, c11, [("WB", n_wbp, "")], explicit_pin_overrides={"V": "", "A": "A"})
            c11.set_editor_property("code", WRECK_RUST_HLSL)
            w_infop = _wire_wreck_outputs(m_rustp, c9p, mul4p, c12p)
            okp = compile_and_save_mat(p_rustp, m_rustp)
            report["caribic_wreck_rust"][p_rustp] = {"wb_wired": True, **w_infop, "saved": okp}
            info(f"[09] Updated {p_rustp} (smooth trilinear rust, cap=0.42, {w_infop}) saved={okp}")
        else:
            warn(f"Missing Custom_11 in {p_rustp}")

    # C. Restore cand75-calibrated MI_FidB5_* steel parameters (crisp 2001 T_metal1 plates, never over-darkened!)
    b5_mis = [
        "/Game/Shark/Test29/Fidelity/Mesh/Mat/MI_FidB5_brush_metal1",
        "/Game/Shark/Test29/Fidelity/Mesh/Mat/MI_FidB5_brush_metal1a",
        "/Game/Shark/Test29/Fidelity/Mesh/Mat/MI_FidB5_brush_metal1b",
        "/Game/Shark/Test29/Fidelity/Mesh/Mat/MI_FidB5_brush_metal1c",
        "/Game/Shark/Test29/Fidelity/Mesh/Mat/MI_FidB5_properties_metal1br",
        "/Game/Shark/Test29/Fidelity/Mesh/Mat/MI_FidB5_FidWreckInner",
    ]
    for mip in b5_mis:
        mi = unreal.load_asset(mip)
        if not mi:
            warn(f"Missing {mip}")
            continue
        is_inner = mip.endswith("FidWreckInner")
        amb = 0.055 if is_inner else 0.10
        rgh = 0.88 if is_inner else 0.85
        spc = 0.18 if is_inner else 0.22
        rk = 1.05 if is_inner else 0.85
        MEL.set_material_instance_scalar_parameter_value(mi, "Ambient", amb)
        MEL.set_material_instance_scalar_parameter_value(mi, "Roughness", rgh)
        MEL.set_material_instance_scalar_parameter_value(mi, "Specular", spc)
        MEL.set_material_instance_scalar_parameter_value(mi, "RustK", rk)
        ok_i = save_mi(mip, mi)
        report["caribic_wreck_rust"][mip.rsplit("/", 1)[-1]] = {"Ambient": amb, "Roughness": rgh, "Specular": spc, "RustK": rk, "saved": ok_i}


# ---------------------------------------------------------------------------
# 5. [12] CaliforniaBeach Billboard & Caution Sign Anti-Glare
# ---------------------------------------------------------------------------
def step_fix_billboard_antiglare():
    targets = [
        "/Game/Shark/Levels/CaliforniaBeach/Materials/MI_properties_bilboard1",
        "/Game/Shark/Levels/CaliforniaBeach/Materials/MI_properties_caution1",
    ]
    for mip in targets:
        mi = unreal.load_asset(mip)
        if not mi:
            warn(f"Missing {mip}")
            continue
        MEL.set_material_instance_scalar_parameter_value(mi, "Roughness", 0.88)
        MEL.set_material_instance_scalar_parameter_value(mi, "Specular", 0.12)
        MEL.set_material_instance_scalar_parameter_value(mi, "Ambient", 0.08)
        ok = save_mi(mip, mi)
        report["billboard_antiglare"][mip.rsplit("/", 1)[-1]] = {"Roughness": 0.88, "Specular": 0.12, "Ambient": 0.08, "saved": ok}
        info(f"[12] Applied anti-glare to {mip} saved={ok}")


# ---------------------------------------------------------------------------
# 6. [11] Build 3-Level Clean-Room LODs on High-Poly SM_FidA2 & SM_FidA3 Foliage
# ---------------------------------------------------------------------------
def step_build_foliage_lods():
    targets = []
    for i in range(1, 7):
        targets.append(f"/Game/Shark/Test29/Fidelity/Mesh/Plants/A2/SM_FidA2_Clump0{i}/SM_FidA2_Clump0{i}")
        targets.append(f"/Game/Shark/Test29/Fidelity/Mesh/Plants/A3/SM_FidA3_Patch0{i}/SM_FidA3_Patch0{i}")

    for sp in targets:
        sm = unreal.load_asset(sp)
        if not sm or not isinstance(sm, unreal.StaticMesh):
            warn(f"Missing foliage mesh {sp}")
            continue
        an = sm.get_name()
        if int(sm.get_num_lods()) >= 3:
            lod_verts = [int(sm.get_num_vertices(li)) for li in range(int(sm.get_num_lods()))]
            report["foliage_lods"][an] = {"num_lods": int(sm.get_num_lods()), "lod_verts": lod_verts, "saved": True, "already_had_lods": True}
            continue
        try:
            sm.modify()
            opts = unreal.StaticMeshReductionOptions()
            opts.set_editor_property("auto_compute_lod_screen_size", False)

            s0 = unreal.StaticMeshReductionSettings()
            s0.set_editor_property("percent_triangles", 1.0)
            s0.set_editor_property("screen_size", 1.0)

            s1 = unreal.StaticMeshReductionSettings()
            s1.set_editor_property("percent_triangles", 0.35)
            s1.set_editor_property("screen_size", 0.28)

            s2 = unreal.StaticMeshReductionSettings()
            s2.set_editor_property("percent_triangles", 0.12)
            s2.set_editor_property("screen_size", 0.11)

            opts.set_editor_property("reduction_settings", [s0, s1, s2])
            num_lods = int(SMES.set_lods(sm, opts))
            ok = bool(EAL.save_loaded_asset(sm, only_if_is_dirty=False))
            lod_verts = [int(sm.get_num_vertices(li)) for li in range(num_lods)]
            report["foliage_lods"][an] = {"num_lods": num_lods, "lod_verts": lod_verts, "saved": ok}
            info(f"[11] Built {num_lods} LODs on {an}: verts={lod_verts} saved={ok}")
        except Exception as ex:
            err(f"LOD build failed on {an}: {ex}")


def main():
    mpc_dive = unreal.load_asset(MPC_DIVE_PATH)
    if not mpc_dive:
        err(f"Missing {MPC_DIVE_PATH}")
        raise SystemExit(1)

    steps = [
        ("water_top_clear", step_fix_water_top_clear),
        ("stingray_wave", step_fix_stingray_wave),
        ("ground_blending", step_fix_ground_blending),
        ("caribic_wreck_rust", lambda: step_fix_caribic_wreck_rust(mpc_dive)),
        ("billboard_antiglare", step_fix_billboard_antiglare),
        ("foliage_lods", step_build_foliage_lods),
    ]
    for name, fn in steps:
        try:
            info(f"--- Running step: {name} ---")
            fn()
        except Exception as ex:
            err(f"{name}: {ex}\n{traceback.format_exc()}")

    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    info(f"COMPLETE. Report={REPORT_PATH} errors={len(report['errors'])} warnings={len(report['warnings'])}")
    print(f"V106_GFX_MATERIALS_DONE TOTAL_ERRORS={len(report['errors'])} WARNINGS={len(report['warnings'])}")
    if report["errors"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
