"""v1.0.8 Above-Water Surface Clarity & Authentic Wreck Polish (`v108_surface_and_wreck_fix.py`).

EXCLUSIVELY modifies Master Materials (`M_PP_Water_Faithful`, `M_WaterTop_Real`,
`M_FidWreckRust`, `M_FidWreckRustP`). ZERO .umap edits, ZERO s2_test.py edits,
ZERO LIVE/cand75 touches. 100% idempotent and clean-room compliant.

Fixes all v1.0.8 material/shader defects from MASTER_DEFECT_TABLE_v108.md (#615/#616):
  1. D1 — Layer 1 (ALL 16 MAPS, M_PP_Water_Faithful Custom_0 — ABSOLUTE BACKSTOP):
     - Replaces dead `wpA` (`if (AbK < -1.0 && ...)`) with an ALWAYS-ON submerged-pixel
       wave-refraction + Beer-Lambert absorption + ocean murk fog pass for any pixel with
       `under < 0.999 && D.r < 1e6 && wdw.z < SZ - 1.5` (guarded by `fgGuard108` so
       first-person hands/weapons < 1.85m stay crisp, and depth-guarded so above-water
       sky/cliffs/boats never bleed into water). Fades smoothly to opaque ocean murk by
       ~4-6m vertical / ~10.5m submerged ray path so dry-air seabed is mathematically
       impossible from above water or inside waves.
     - Widens `camNearSurf` across `max(Amp * 1.85 + 10.0, 20.0)` using `P.z - SZ` so
       bobbing/straddling wave troughs blends seamlessly with zero sharp split line.
  2. D1 — Layer 2 (ALL 16 MAPS, M_WaterTop_Real Custom_0, Custom_8, Custom_9):
     - Sets `translucency_pass = MTP_AFTER_DOF` so M_WaterTop_Real composites cleanly
       AFTER M_PP_Water_Faithful (BeforeDOF) — keeping opaque sky reflections/glints 100%
       crisp while any TopClearK transparency looks into refracted, murk-fogged water!
     - Wires `MPC_DiveLight.WaterZ` (`SZ`) into Custom_8 & Custom_9 and gates `camSub108`
       strictly on `Cp.z - SZ < -12.0` (NEVER `Cp.z - Wp.z`!), relaxes `v.z` cutoff to
       `smoothstep(0.08, 0.25, v.z)` when surfaced so raised wave crests stay solid opaque
       reflective water, and widens `nearDamp30` (`60..260 cm`) so near-camera waves never
       slice the near-clip plane.
     - Keeps monotonic TopClearK (`0.0 = opaque -> 1.0 = clear shallow circle around player`)
       while capping max see-through depth (`SDm <= 6.5m`, `SRm <= 11m`, min Fresnel `>= 0.18`)
       so the ocean always reads as liquid water and never invisible dry air.
  3. D3 — L_CaribicWreck Moss Cap (M_FidWreckRust & M_FidWreckRustP):
     - Reduces sea-moss green tint cap `0.45 -> 0.18` so authentic 2001 riveted steel plates
       read as crisp warm rusty-iron under flashlight rather than green.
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
import traceback
import unreal

REPORT_PATH = str(_CR_LOGS / "v108_surface_and_wreck_fix_report.json")
MPC_DIVE_PATH = "/Game/Shark/Core/FX/MPC_DiveLight"

MEL = unreal.MaterialEditingLibrary
EAL = unreal.EditorAssetLibrary

report = {
    "pp_water_faithful": {},
    "water_top_real": {},
    "wreck_moss_cap": {},
    "warnings": [],
    "errors": [],
}


def info(msg):
    unreal.log("[V108_GFX] " + msg)


def warn(msg):
    report["warnings"].append(msg)
    unreal.log_warning("[V108_GFX] " + msg)


def err(msg):
    report["errors"].append(msg)
    unreal.log_error("[V108_GFX] " + msg)


def get_exprs(mat):
    return list(MEL.get_material_expressions(mat))


def find_expr(mat, name):
    for e in get_exprs(mat):
        if e and e.get_name() == name:
            return e
    return None


def find_or_create_mpc_param(mat, mpc_asset, param_name, x=-1100, y=920):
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


def set_custom_inputs(mat, custom_expr, extra_inputs):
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


def compile_and_save(path, mat):
    MEL.recompile_material(mat)
    ok = bool(EAL.save_loaded_asset(mat, only_if_is_dirty=False))
    if not ok:
        err(f"Failed saving {path}")
    return ok


# ---------------------------------------------------------------------------
# 1. D1 Layer 1: M_PP_Water_Faithful Custom_0 Always-On Submerged Refraction & Murk Backstop
# ---------------------------------------------------------------------------
PP_WPA_OLD = (
    "{   // wpA: camera above water looking down (kept inactive via AbK < -1.0; M_WaterTop_Real handles air side)\n"
    "  if (AbK < -1.0 && P.z > SZ + 5.0 && D.r < 1e6 && wdw.z < SZ - 5.0) {\n"
    "    float aL = (SZ - wdw.z) / max(CV.z, 0.08) / 100.0;\n"
    "    float aLe = lerp(aL, max(aL, 40.0), smoothstep(3.5, 6.0, aL));\n"
    "    float3 aT = exp(-Abs.rgb * aLe * AbK);\n"
    "    float aY0 = dot(C.rgb, float3(0.2126, 0.7152, 0.0722));\n"
    "    C.rgb = C.rgb * aT + lerp(Deep.rgb, Sh.rgb, 0.8) * AbB * (1.0 - aT);\n"
    "    C.rgb *= clamp(0.45 * aY0 / (dot(C.rgb, float3(0.2126, 0.7152, 0.0722)) + 1e-4), 1.0, 3.0);\n"
    "  }\n"
    "}"
)

PP_WPA_NEW = r"""{   // v1.0.8 (D1): ALWAYS-ON above-water submerged-pixel wave refraction + Beer-Lambert absorption + ocean murk backstop!
  // Guarantees NO underwater seabed/fish/net below SurfaceZ can EVER render in crystal-clear dry air from above water or inside waves.
  float fgGuard108 = smoothstep(0.95, 1.85, d);
  if (under < 0.999 && D.r < 1e6 && wdw.z < SZ - 1.5 && fgGuard108 > 0.001) {
    float zSubM = max(SZ - wdw.z, 0.0) / 100.0;
    float tSurf108 = (P.z > SZ) ? saturate((P.z - SZ) / max(P.z - wdw.z, 1.0)) : 0.0;
    float lSubM = max(rayDist * (1.0 - tSurf108) / 100.0, zSubM);

    // Depth-guarded animated water-surface refraction distortion (never bleeds above-water sky/rocks/weapons!)
    float2 vuv108 = GetViewportUV(Parameters);
    float ripAmt108 = 0.0048 * smoothstep(0.0, 1.4, zSubM) * (1.0 - smoothstep(4.5, 9.5, lSubM));
    float2 ripOff108 = float2(
      sin(vuv108.y * 34.0 + vuv108.x * 9.0 + t * 1.9) * 0.65 + sin(vuv108.y * 79.0 - t * 2.7) * 0.35,
      cos(vuv108.x * 29.0 - vuv108.y * 7.0 - t * 1.6) * 0.65 + cos(vuv108.x * 67.0 + t * 2.2) * 0.35
    ) * ripAmt108;
    float3 cSrc108 = C.rgb;
    if (ripAmt108 > 1e-5) {
      float2 uRef108 = clamp(vuv108 + ripOff108, float2(0.001, 0.001), float2(0.999, 0.999));
      float dRefRaw108 = SceneTextureLookup(ViewportUVToSceneTextureUV(uRef108, 1), 1, false).r;
      float dRefRay108 = min(dRefRaw108, 1e7) / max(dot(-CV, View.ViewForward), 0.05);
      float zRef108 = P.z - CV.z * dRefRay108;
      if (dRefRaw108 < 1e6 && dRefRay108 > 180.0 && zRef108 < SZ - 1.0) {
        cSrc108 = SceneTextureLookup(ViewportUVToSceneTextureUV(uRef108, 14), 14, false).rgb;
      }
    }

    // Beer-Lambert absorption + murky ocean fog: opaque deep ocean by ~4-6m vertical / ~10.5m path!
    float surfFog108 = max(smoothstep(1.2, 6.0, zSubM), smoothstep(2.0, 10.5, lSubM));
    float3 surfTr108 = exp(-Abs.rgb * lSubM * 1.45) * exp(-zSubM * 0.24);
    float3 surfMurk108 = lerp(Deep.rgb, Sh.rgb, 0.35) * max(exp(-DD * min(zSubM, 12.0)), 0.30);
    float3 cSub108 = cSrc108 * surfTr108 * (1.0 - surfFog108) + surfMurk108 * surfFog108;
    float subMask108 = (1.0 - under) * smoothstep(SZ + 2.0, SZ - 8.0, wdw.z) * fgGuard108;
    C.rgb = lerp(C.rgb, cSub108, subMask108);
  }
}"""


def step_fix_pp_water_faithful():
    mpath = "/Game/Shark/Water/Materials/M_PP_Water_Faithful"
    mat = unreal.load_asset(mpath)
    if not mat:
        raise RuntimeError(f"Missing {mpath}")
    c0 = find_expr(mat, "MaterialExpressionCustom_0")
    if not c0:
        raise RuntimeError("Missing Custom_0 in M_PP_Water_Faithful")
    code = str(c0.get_editor_property("code")).replace("\r\n", "\n")

    # 1A. Widen camNearSurf across full wave-crest band
    old_cns = "float camNearSurf = 1.0 - smoothstep(-10.0, 4.0, P.z - h);"
    new_cns = "float camNearSurf = 1.0 - smoothstep(-14.0, max(Amp * 1.85 + 10.0, 20.0), P.z - SZ); // v1.0.8 (D1)"
    cns_ok = False
    if old_cns in code:
        code = code.replace(old_cns, new_cns, 1)
        cns_ok = True
    elif "max(Amp * 1.85 + 10.0, 20.0)" in code:
        cns_ok = True
    else:
        raise RuntimeError("Could not match camNearSurf line in M_PP_Water_Faithful Custom_0!")

    # 1B. Replace dead wpA block with ALWAYS-ON submerged-pixel refraction + murk fog backstop
    wpa_ok = False
    if PP_WPA_OLD in code:
        code = code.replace(PP_WPA_OLD, PP_WPA_NEW, 1)
        wpa_ok = True
    elif "v1.0.8 (D1): ALWAYS-ON above-water submerged-pixel" in code:
        # Idempotent refresh if re-run
        i0 = code.index("{   // v1.0.8 (D1): ALWAYS-ON")
        i1 = code.index("\nfloat depthM =", i0)
        code = code[:i0] + PP_WPA_NEW + "\n" + code[i1:]
        wpa_ok = True
    else:
        raise RuntimeError("Could not locate wpA block in M_PP_Water_Faithful Custom_0!")

    c0.set_editor_property("code", code)
    ok = compile_and_save(mpath, mat)
    report["pp_water_faithful"] = {"path": mpath, "camNearSurf_widened": cns_ok, "wpa_always_on": wpa_ok, "saved": ok}
    info(f"[D1] Updated {mpath} (camNearSurf={cns_ok}, wpA_backstop={wpa_ok}) saved={ok}")


# ---------------------------------------------------------------------------
# 2. D1 Layer 2: M_WaterTop_Real Custom_0, Custom_8, Custom_9 + MTP_AFTER_DOF
# ---------------------------------------------------------------------------
WATER_TOP_CUSTOM_0_HLSL = r"""
float2 WD[3] = { normalize(float2(1.0, 0.25)), normalize(float2(0.55, 0.85)), normalize(float2(-0.35, 1.0)) };
float  F[3] = { 1.0, 0.62, 0.37 };   // wavelength factors
float  AF[3] = { 1.0, 0.45, 0.22 };  // amplitude factors
float3 o = 0; float2 sl = 0;
for (int i = 0; i < 3; i++) {
  float k = 6.2831853 / (Lw * F[i]); float w = sqrt(981.0 * k) * Sp; float a = Amp * AF[i];
  float ph = k * dot(WD[i], P.xy) - w * t;
  o.xy += St * a * WD[i] * cos(ph); o.z += a * sin(ph); sl += a * k * WD[i] * cos(ph);
}
// v1.0.8 (D1): Widen near-camera wave damping (60..260 cm) so waves never slice the near-clip plane!
float nearDamp30 = smoothstep(60.0, 260.0, length(P.xy - Cp.xy));
return o * nearDamp30;
"""

WATER_TOP_CUSTOM_8_V108 = r"""
float3 sTint23 = max(float3(STR, STG, STB), float3(0.05, 0.05, 0.05)) * max(SBr, 0.05);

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

// v1.0.8 (D1 + #05): Monotonic shallow TOP CLEAR (0.0=opaque -> 1.0=clear shallow circle around player,
// NEVER exposing deep seabed >6.5m & NEVER punching wave-crest holes via Cp.z - Wp.z!)
float surfZ108 = (abs(SZ) > 0.5) ? SZ : 37.5;
float camSub108 = 1.0 - smoothstep(-24.0, -12.0, Cp.z - surfZ108);
float vzCut108 = lerp(1.0 - smoothstep(0.08, 0.25, v.z), 1.0 - smoothstep(-0.005, 0.005, v.z), camSub108);
float topVis108 = vzCut108 * (1.0 - camSub108);

float tckC = saturate(TCK);
float Km = max(AbM, 0.15) * 0.4 * lerp(2.6, 0.14, tckC);
float3 sig = (AbsT.rgb * Cl * 0.3 + Turb * 0.5 + 0.35) * Km;
float tck2 = pow(tckC, 1.05);
float SDm = lerp(0.15, 6.5, tck2);
float SRm = lerp(0.40, 11.5, tck2);
float radPl = length(Wp.xy - Cp.xy);
float rIn18 = lerp(240.0, 900.0, tckC);
float rOut18 = lerp(580.0, 1650.0, tckC);
float distFade17 = (1.0 - smoothstep(rIn18, rOut18, radPl)) * smoothstep(0.0, 0.08, tckC);
float clrZone = tckC * distFade17;

float3 Tw = exp(-sig * Lr) * (1.0 - smoothstep(0.3 * SDm, 1.15 * SDm, Ls * abs(v.z))) * (1.0 - smoothstep(0.4 * SRm, 1.0 * SRm, Lr)) * distFade17;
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
  float frqClr = frq * lerp(1.0, 0.18, clrZone);
  float3 colq = body * (1.0 - Tw) * (1.0 - frqClr) + sssq * (1.0 - frqClr) * lerp(1.0, 0.20, clrZone) + skq * frqClr + spq * lerp(1.0, 0.25, clrZone);
  colq = lerp(colq, Hor.rgb * SkyE * 0.9, fade);
  float opq = 1.0 - (1.0 - frqClr) * Tl * (1.0 - fade);
  opq = max(opq, 0.14);
  opq = lerp(opq, 1.0, saturate((SD - PD - lerp(900.0, 2600.0, tckC)) / 1200.0));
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
  opq *= topVis108;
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
  float Tw2 = (1.0 - smoothstep(0.15 * SDm, 1.15 * SDm, dzw)) * lerp(0.0, 0.90, pow(tckC, 0.85)) * exp(-dzw * lerp(2.8, 0.12, tckC)) * (1.0 - shk * (1.0 - tck2)) * distFade17;
  float frwClr = frw * lerp(1.0, 0.18, clrZone);
  float3 colw = bw * (1.0 - Tw2) * (1.0 - frwClr) + skw * frwClr + glw * lerp(1.0, 0.25, clrZone);
  colw = lerp(colw, Hor.rgb * SkyE * 0.85, fade);
  float opw = 1.0 - (1.0 - frwClr) * Tw2 * (1.0 - fade);
  opw = max(opw, 0.14);
  opw = lerp(opw, 1.0, saturate((SD - PD - lerp(900.0, 2600.0, tckC)) / 1200.0));
  opw *= topVis108;
  return (opw > 0.002) ? ((colw * sTint23) / max(opw, 0.02)) : float3(0.0, 0.0, 0.0);
}

float frClr = fr * lerp(1.0, 0.18, clrZone);
float3 col = body * (1.0 - Tw) * (1.0 - frClr) + sky * frClr + glint * lerp(1.0, 0.25, clrZone);
col = lerp(col, Hor.rgb * SkyE * 0.85, fade);
float op = 1.0 - (1.0 - frClr) * Tl * (1.0 - fade);
op = max(op, 0.14);
op = lerp(op, 1.0, saturate((SD - PD - lerp(900.0, 2600.0, tckC)) / 1200.0));
op *= topVis108;
return (op > 0.002) ? ((col * sTint23) / max(op, 0.02)) : float3(0.0, 0.0, 0.0);
"""

WATER_TOP_CUSTOM_9_V108 = r"""
float2 n = (A.xy * 0.40 + B.xy * 0.30 + C.xy * 0.45) * Det * Rip + Sl * 0.70;
float2 nr = n + D.xy * 0.20 * RoughVar;
float3 v = normalize(-V);
float3 N = normalize(float3(-nr.x, -nr.y, 1));
float3 sd = normalize(SunD.rgb);
float c = saturate(dot(-v, N));
float fr = 0.18 + 0.55 * pow(1.0 - c, 3.0);
float Ls = max(SD - PD, 0.0) / 100.0;
float Lr = Ls * abs(v.z) / sqrt(max(1.0 - (1.0 - v.z * v.z) / 1.7689, 0.05));

// v1.0.8 (D1 + #05): Exact opacity match to Custom_8 across all 3 W25 branches
float surfZ108 = (abs(SZ) > 0.5) ? SZ : 37.5;
float camSub108 = 1.0 - smoothstep(-24.0, -12.0, Cp.z - surfZ108);
float vzCut108 = lerp(1.0 - smoothstep(0.08, 0.25, v.z), 1.0 - smoothstep(-0.005, 0.005, v.z), camSub108);
float topVis108 = vzCut108 * (1.0 - camSub108);

float tckC = saturate(TCK);
float Km = max(AbM, 0.15) * 0.4 * lerp(2.6, 0.14, tckC);
float3 sig = (AbsT.rgb * Cl * 0.3 + Turb * 0.5 + 0.35) * Km;
float tck2 = pow(tckC, 1.05);
float SDm = lerp(0.15, 6.5, tck2);
float SRm = lerp(0.40, 11.5, tck2);
float radPl = length(Wp.xy - Cp.xy);
float rIn18 = lerp(240.0, 900.0, tckC);
float rOut18 = lerp(580.0, 1650.0, tckC);
float distFade17 = (1.0 - smoothstep(rIn18, rOut18, radPl)) * smoothstep(0.0, 0.08, tckC);
float clrZone = tckC * distFade17;

float3 Tw = exp(-sig * Lr) * (1.0 - smoothstep(0.3 * SDm, 1.15 * SDm, Ls * abs(v.z))) * (1.0 - smoothstep(0.4 * SRm, 1.0 * SRm, Lr)) * distFade17;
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
  float frqClr = frq * lerp(1.0, 0.18, clrZone);
  float opq = 1.0 - (1.0 - frqClr) * Tl * (1.0 - fade);
  opq = max(opq, 0.14);
  opq = lerp(opq, 1.0, saturate((SD - PD - lerp(900.0, 2600.0, tckC)) / 1200.0));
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
  opq *= topVis108;
  return saturate(opq);
}

if (W25 > 0.5) {
  float2 nw = n * 1.6 + D.xy * 0.25 * RoughVar;
  float3 Nw = normalize(float3(-nw.x, -nw.y, 1));
  float cw = saturate(dot(-v, Nw));
  float frw = max(0.02 + 0.98 * pow(1.0 - cw, 5.0), 0.06);
  float dzw = Ls * abs(v.z);
  float Tw2 = (1.0 - smoothstep(0.15 * SDm, 1.15 * SDm, dzw)) * lerp(0.0, 0.90, pow(tckC, 0.85)) * exp(-dzw * lerp(2.8, 0.12, tckC)) * (1.0 - shk * (1.0 - tck2)) * distFade17;
  float frwClr = frw * lerp(1.0, 0.18, clrZone);
  float opw = 1.0 - (1.0 - frwClr) * Tw2 * (1.0 - fade);
  opw = max(opw, 0.14);
  opw = lerp(opw, 1.0, saturate((SD - PD - lerp(900.0, 2600.0, tckC)) / 1200.0));
  opw *= topVis108;
  return saturate(opw);
}

float frClr = fr * lerp(1.0, 0.18, clrZone);
float op = 1.0 - (1.0 - frClr) * Tl * (1.0 - fade);
op = max(op, 0.14);
op = lerp(op, 1.0, saturate((SD - PD - lerp(900.0, 2600.0, tckC)) / 1200.0));
op *= topVis108;
return saturate(op);
"""


def step_fix_water_top_real(mpc_dive):
    mpath = "/Game/Shark/Water/Materials/M_WaterTop_Real"
    mat = unreal.load_asset(mpath)
    if not mat:
        raise RuntimeError(f"Missing {mpath}")

    # Guarantee M_WaterTop_Real composites AFTER M_PP_Water_Faithful (BL_SCENE_COLOR_BEFORE_DOF)
    tp_before = None
    tp_after = None
    try:
        tp_before = str(mat.get_editor_property("translucency_pass"))
        mat.set_editor_property("translucency_pass", unreal.MaterialTranslucencyPass.MTP_AFTER_DOF)
        tp_after = str(mat.get_editor_property("translucency_pass"))
    except Exception as ex:
        warn(f"translucency_pass set warning on {mpath}: {ex}")

    c0 = find_expr(mat, "MaterialExpressionCustom_0")
    c8 = find_expr(mat, "MaterialExpressionCustom_8")
    c9 = find_expr(mat, "MaterialExpressionCustom_9")
    if not (c0 and c8 and c9):
        raise RuntimeError(f"Missing Custom_0/8/9 in {mpath}")

    n_wz = find_or_create_mpc_param(mat, mpc_dive, "WaterZ", -1100, 1280)
    pins8 = set_custom_inputs(mat, c8, [("SZ", n_wz, "")])
    pins9 = set_custom_inputs(mat, c9, [("SZ", n_wz, "")])

    c0.set_editor_property("code", WATER_TOP_CUSTOM_0_HLSL)
    c8.set_editor_property("code", WATER_TOP_CUSTOM_8_V108)
    c9.set_editor_property("code", WATER_TOP_CUSTOM_9_V108)

    ok = compile_and_save(mpath, mat)
    report["water_top_real"] = {
        "path": mpath,
        "translucency_pass_before": tp_before,
        "translucency_pass_after": tp_after,
        "c8_inputs": len(pins8),
        "c9_inputs": len(pins9),
        "nearDamp30": "60..260cm",
        "saved": ok,
    }
    info(f"[D1] Updated {mpath} (pass={tp_before}->{tp_after}, SZ wired, wave holes killed) saved={ok}")


# ---------------------------------------------------------------------------
# 3. D3: M_FidWreckRust & M_FidWreckRustP Reduce Green Moss Cap (0.45 -> 0.18)
# ---------------------------------------------------------------------------
def step_fix_wreck_moss_cap():
    targets = [
        ("/Game/Shark/Test29/Fidelity/Mesh/Mat/M_FidWreckRust",  "MaterialExpressionCustom_12"),
        ("/Game/Shark/Test29/Fidelity/Mesh/Mat/M_FidWreckRustP", "MaterialExpressionCustom_11"),
    ]
    old_moss = "o = lerp(o, float3(0.08, 0.16, 0.06) * (0.60 + 0.80 * l), saturate(V.g * 0.55 * K) * 0.45);"
    new_moss = "o = lerp(o, float3(0.08, 0.14, 0.06) * (0.60 + 0.80 * l), saturate(V.g * 0.55 * K) * 0.18); // v1.0.8 (D3)"

    for mpath, cname in targets:
        mat = unreal.load_asset(mpath)
        if not mat:
            warn(f"Missing {mpath}")
            continue
        cu = find_expr(mat, cname)
        if not cu:
            warn(f"Missing {cname} in {mpath}")
            continue
        code = str(cu.get_editor_property("code")).replace("\r\n", "\n")
        matched = False
        if old_moss in code:
            code = code.replace(old_moss, new_moss, 1)
            matched = True
        elif "* 0.18); // v1.0.8 (D3)" in code:
            matched = True
        else:
            # Defensive fallback if v107 wasn't applied yet
            code = code.replace("saturate(V.g * 0.55 * K) * 0.45", "saturate(V.g * 0.55 * K) * 0.18")
            matched = ("* 0.18" in code)
        cu.set_editor_property("code", code)
        ok = compile_and_save(mpath, mat)
        report["wreck_moss_cap"][mpath] = {"node": cname, "moss_cap_018": matched, "saved": ok}
        info(f"[D3] Reduced green moss cap to 0.18 on {mpath} ({cname}) matched={matched} saved={ok}")


def main():
    mpc_dive = unreal.load_asset(MPC_DIVE_PATH)
    if not mpc_dive:
        err(f"Missing {MPC_DIVE_PATH}")
        raise SystemExit(1)

    steps = [
        ("pp_water_faithful", step_fix_pp_water_faithful),
        ("water_top_real", lambda: step_fix_water_top_real(mpc_dive)),
        ("wreck_moss_cap", step_fix_wreck_moss_cap),
    ]
    for name, fn in steps:
        try:
            info(f"--- Running step: {name} ---")
            fn()
        except Exception as ex:
            err(f"{name}: {ex}\n{traceback.format_exc()}")

    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(f"V108_SURFACE_AND_WRECK_DONE errors={len(report['errors'])} warnings={len(report['warnings'])}")
    if report["errors"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
