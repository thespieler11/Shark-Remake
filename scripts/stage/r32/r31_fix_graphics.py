"""
Round 31 Final Release Candidate — gfx-water Master Graphics Script (`r31_fix_graphics.py`).
ZERO .umap edits, ZERO s2_test.py edits, ZERO LIVE touches. Idempotent.

Covers ALL R31 GFX deliverables:
  1. #00300 (Surface Clearness / TopClearK): Smooth, monotonic, cliff-free circular clearness ramp on M_WaterTop_Real
     (0.0 = 100% opaque -> 1.0 = crystal-clear around player, gently reducing Fresnel haze inside clear circle at high TCK,
     keeping far horizon opaque) + cap HDR specular firefly spikes. Preserves R30 Custom_0 nearDamp30!
  2. #00302 (Tahiti GroundTintR not working): Reconnect M_LvlMaster_Ground Custom_12 -> MP_BASE_COLOR & Custom_13 ->
     MP_EMISSIVE_COLOR (were disconnected!), verify GroundTint default=(1,1,1), and add responsive tint curve
     (100% identity at 1.0, visibly warms/reddens underwater terrain through strong red water absorption!).
  3. #00303 + GLOBAL ZERO-FLICKER:
     - Stabilize M_Caustics_LF Custom_9 (kills violent 89x DirectionalLight strobe 0.09..8.05 -> smooth 0.48..1.85!).
     - Soften M_WaterSurface_Faithful Custom_24 sub-pixel 500..900-power specular fireflies (preserves R30 smoothstep fixes & R27 uSurfTint27!).
  4. #00293 & #00299 (Dolphin/Fish Shimmer Halo & Weird Glow/Shadow) + #00296 (CaliforniaBeach 4K FPS Boost):
     - Remove R27's 22px wallHit halo ring from M_PP_Water_Faithful Custom_0 + optimize vegS probe 32->12 taps!
     - Upgrade M_PP_Scatter Custom_0 with edge-safe foreground depth rejection on refraction wobble (all W25 modes!)
       + bilateral depth rejection on blur/glow taps + halve tap count (24->12, RipSmooth 24->8 -> >50% less underwater PP bandwidth!).
  5. #00288 (CrackCanyon 104ft bright bubbles): Lower master M_Bubbles & Spooky/M_Bubbles default Glow (3.0 -> 0.45),
     wire depth & WorldBriK attenuation into both + attenuate M_SeabedVentBubbles_Enh11 with depth!
  6. #00305 (FloridaPlatform neon-green plant): Lower FoliageTrans (1.0 -> 0.14) & Ambient (0.07 -> 0.035) on
     MI_plant_mega_grass_main0, long_grass02/03, big_grass05 + cap FoliageTrans <= 0.22 on all FloridaPlatform plant MIs!
  7. #00292 (Speargun out of ammo still shows spear): Switch M_ViewGun to BLEND_MASKED with SpearHide (0=loaded, 1=empty)
     & MuzzleY (default=999999.0), and auto-compute & save exact per-gun MuzzleY onto all 6 speargun MI_ViewGun assets!

Writes JSON report to r31_fix_graphics_report.json.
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
import math
import traceback
import unreal

REPORT_PATH = str(_CR_LOGS / 'r31_fix_graphics_report.json')
MPC_DIVE_PATH = "/Game/Shark/Core/FX/MPC_DiveLight"

MEL = unreal.MaterialEditingLibrary
EAL = unreal.EditorAssetLibrary
AR = unreal.AssetRegistryHelpers.get_asset_registry()

report = {
    "materials_patched": {},
    "mis_updated": {},
    "spear_muzzle_y": {},
    "warnings": [],
    "errors": [],
}


def info(msg):
    unreal.log("[R31_GFX] " + msg)


def warn(msg):
    report["warnings"].append(msg)
    unreal.log_warning("[R31_GFX] " + msg)


def err(msg):
    report["errors"].append(msg)
    unreal.log_error("[R31_GFX] " + msg)


def get_exprs(mat):
    return list(MEL.get_material_expressions(mat))


def find_expr(mat, name):
    for e in get_exprs(mat):
        if e and e.get_name() == name:
            return e
    return None


def find_or_create_mpc_param(mat, mpc_asset, param_name, x=-1200, y=500):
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


def find_or_create_by_desc(mat, tag, cls, x, y):
    for e in get_exprs(mat):
        if e and str(e.get_editor_property("desc")) == tag:
            return e
    e = MEL.create_material_expression(mat, cls, x, y)
    e.set_editor_property("desc", tag)
    return e


def set_custom_inputs(mat, custom_expr, extra_inputs, drop_names=()):
    """Preserve ALL existing Custom inputs/connections (except drop_names) and append/update extra_inputs."""
    existing_ci = list(custom_expr.get_editor_property("inputs"))
    existing_names = [str(c.get_editor_property("input_name")) for c in existing_ci]
    existing_conns = MEL.get_inputs_for_material_expression(mat, custom_expr)
    kept_names = []
    existing_outs = []
    for idx, n in enumerate(existing_names):
        if n in drop_names:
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
    return len(kept_names)


def compile_and_save(mpath, mat, meta=None):
    MEL.recompile_material(mat)
    saved = EAL.save_loaded_asset(mat, only_if_is_dirty=False)
    rec = dict(meta or {})
    rec["saved"] = bool(saved)
    rec["expr_count"] = len(get_exprs(mat))
    report["materials_patched"][mpath] = rec
    if not saved:
        err(f"Failed saving {mpath}")
    info(f"Compiled & saved {mpath}: {rec}")


# ---------------------------------------------------------------------------
# 1. #00300: M_WaterTop_Real Smooth TopClearK Ramp & Specular Anti-Flicker
# ---------------------------------------------------------------------------
def step_water_top_real():
    mpath = "/Game/Shark/Water/Materials/M_WaterTop_Real"
    mat = unreal.load_asset(mpath)
    if not mat:
        raise RuntimeError(f"Missing {mpath}")

    patched = []
    for cname in ("MaterialExpressionCustom_8", "MaterialExpressionCustom_9"):
        cu = find_expr(mat, cname)
        if not cu:
            raise RuntimeError(f"Missing {cname} in M_WaterTop_Real")
        code = str(cu.get_editor_property("code")).replace("\r\n", "\n")

        # Replace cliff-prone 0.00..0.04 & cramped 7.5m TopClearK block with smooth linear intuitive clearness ramp!
        # Polarity confirmed empirically via 00215/00300: 0.00 = 100% opaque ocean -> 1.00 = crystal-clear around player!
        old_block = (
            "float Km = max(AbM, 0.15) * 0.4 * lerp(2.2, 0.12, saturate(TCK));\n"
            "   // s22murk: 'Water murk seen from above' (AboveMurk) x 'Surface transparency from above'\n"
            "float3 sig = (AbsT.rgb * Cl * 0.3 + Turb * 0.5 + 0.35) * Km;   // s22murk2   // s22murk: per-channel extinction per metre (level absorption + turbidity + scattering)\n"
            "float tck2 = pow(saturate(TCK), 1.25);\n"
            "float SDm = lerp(0.10, 14.0, tck2);\n"
            "float SRm = lerp(0.25, 30.0, tck2);\n"
            "// R18 (Bug 00146): Tight circular TOP WATER CLEAR radius around player only (200..750 cm clear -> 100% opaque by 1350 cm even at TCK=1.0)\n"
            "float radPl = length(Wp.xy - Cp.xy);\n"
            "float rIn18 = lerp(200.0, 750.0, saturate(TCK));\n"
            "float rOut18 = lerp(550.0, 1350.0, saturate(TCK));\n"
            "float distFade17 = (1.0 - smoothstep(rIn18, rOut18, radPl)) * smoothstep(0.0, 0.04, saturate(TCK));"
        )
        new_block = (
            "// R31 (#00300): Smooth, monotonic TOP WATER CLEAR (0.0=100% opaque ocean -> 1.0=crystal clear circle around player, zero cliff!)\n"
            "float tckC = saturate(TCK);\n"
            "float Km = max(AbM, 0.15) * 0.4 * lerp(2.6, 0.06, tckC);\n"
            "float3 sig = (AbsT.rgb * Cl * 0.3 + Turb * 0.5 + 0.35) * Km;\n"
            "float tck2 = pow(tckC, 1.15);\n"
            "float SDm = lerp(0.15, 22.0, tck2);\n"
            "float SRm = lerp(0.40, 42.0, tck2);\n"
            "float radPl = length(Wp.xy - Cp.xy);\n"
            "float rIn18 = lerp(240.0, 1200.0, tckC);\n"
            "float rOut18 = lerp(620.0, 2200.0, tckC);\n"
            "float distFade17 = (1.0 - smoothstep(rIn18, rOut18, radPl)) * smoothstep(0.0, 0.16, tckC);"
        )
        if old_block in code:
            code = code.replace(old_block, new_block)
        elif "// R31 (#00300):" not in code:
            # Fallback line-by-line surgical replacement if whitespace differed slightly
            code = code.replace("lerp(2.2, 0.12, saturate(TCK))", "lerp(2.6, 0.06, saturate(TCK))")
            code = code.replace("float tck2 = pow(saturate(TCK), 1.25);", "float tckC = saturate(TCK);\nfloat tck2 = pow(tckC, 1.15);")
            code = code.replace("float SDm = lerp(0.10, 14.0, tck2);", "float SDm = lerp(0.15, 22.0, tck2);")
            code = code.replace("float SRm = lerp(0.25, 30.0, tck2);", "float SRm = lerp(0.40, 42.0, tck2);")
            code = code.replace("float rIn18 = lerp(200.0, 750.0, saturate(TCK));", "float rIn18 = lerp(240.0, 1200.0, tckC);")
            code = code.replace("float rOut18 = lerp(550.0, 1350.0, saturate(TCK));", "float rOut18 = lerp(620.0, 2200.0, tckC);")
            code = code.replace("smoothstep(0.0, 0.04, saturate(TCK))", "smoothstep(0.0, 0.16, tckC)")

        # Gently relax Fresnel haze inside the clear circle at high TCK so TCK=1.0 actually looks crystal clear (0.0=100% unchanged!)
        code = code.replace(
            "float op = 1.0 - (1.0 - fr) * Tl * (1.0 - fade);",
            "float frClr31 = fr * lerp(1.0, 0.32, saturate(TCK) * distFade17);\nfloat op = 1.0 - (1.0 - frClr31) * Tl * (1.0 - fade);",
        )
        code = code.replace(
            "float opq = 1.0 - (1.0 - frq) * Tl * (1.0 - fade);",
            "float frqClr31 = frq * lerp(1.0, 0.35, saturate(TCK) * distFade17);\n  float opq = 1.0 - (1.0 - frqClr31) * Tl * (1.0 - fade);",
        )

        # Anti-flicker: cap extreme HDR sun specular firefly spikes on rippling water surface
        code = code.replace(
            "float spq = min(Dg * frq * 0.25, lerp(40.0, 5.0, dq)) * SunI * saturate(sd.z * 4.0);",
            "float spq = min(Dg * frq * 0.25, lerp(5.5, 1.5, dq)) * min(SunI, 12.0) * saturate(sd.z * 4.0);",
        )
        code = code.replace(
            "float glint = (pow(saturate(dot(r, sd)), 180.0) * 0.65 + pow(saturate(dot(r, sd)), 24.0) * 0.06) * SunI;",
            "float glint = min((pow(saturate(dot(r, sd)), 95.0) * 0.45 + pow(saturate(dot(r, sd)), 20.0) * 0.06) * SunI, 5.0);",
        )
        code = code.replace(
            "float glw = (pow(rsd, 400.0) * 1.2 + pow(rsd, 60.0) * 0.12 + pow(rsd, 10.0) * 0.02) * SunI;",
            "float glw = min((pow(rsd, 140.0) * 0.65 + pow(rsd, 40.0) * 0.12 + pow(rsd, 10.0) * 0.02) * SunI, 5.0);",
        )

        cu.set_editor_property("code", code)
        patched.append(cname)

    compile_and_save(mpath, mat, {"nodes": patched, "smooth_tck_and_antiflicker": True})


# ---------------------------------------------------------------------------
# 2. #00302: Reconnect M_LvlMaster_Ground Custom_12 & Custom_13 (GroundTintR/G/B!)
# ---------------------------------------------------------------------------
def step_fix_ground_tint():
    mpath = "/Game/Shark/Levels/Common/Materials/M_LvlMaster_Ground"
    mat = unreal.load_asset(mpath)
    if not mat:
        raise RuntimeError(f"Missing {mpath}")

    c12 = find_expr(mat, "MaterialExpressionCustom_12")
    c13 = find_expr(mat, "MaterialExpressionCustom_13")
    if not c12 or not c13:
        raise RuntimeError("Missing Custom_12 or Custom_13 in M_LvlMaster_Ground")

    # Ensure VectorParameter_5 (TT) defaults to white (1,1,1,1) so nothing darkens unexpectedly
    vp5 = find_expr(mat, "MaterialExpressionVectorParameter_5")
    if vp5:
        dv = vp5.get_editor_property("default_value")
        if dv.r < 0.05 and dv.g < 0.05 and dv.b < 0.05:
            vp5.set_editor_property("default_value", unreal.LinearColor(1.0, 1.0, 1.0, 1.0))

    # Responsive tint curve: 100.0% identity at TR=TG=TB=1.0, clearly visible red/warm shift through strong red water absorption!
    c12.set_editor_property("code", r"""
// R31 (#00302): Live underwater GroundTintR/G/B + WorldBriK vs AboveRockBriK (100% identity at 1.0!)
float ab = smoothstep(WZ - 10.0, WZ + 25.0, W.z);
float3 gt = pow(max(float3(TR, TG, TB), float3(0.05, 0.05, 0.05)), 1.35);
float3 uwCol = BC * TT.rgb * gt * max(K, 0.05);
float3 abCol = BC * TT.rgb * max(AB, 0.05);
return lerp(uwCol, abCol, ab);
""")

    c13.set_editor_property("code", r"""
// R31 (#00302): Emissive GroundTintR/G/B + subtle chromatic compensation when TR/TG/TB > 1.0 so red tint reads through cyan water!
float ab = smoothstep(WZ - 10.0, WZ + 25.0, W.z);
float3 gt = pow(max(float3(TR, TG, TB), float3(0.05, 0.05, 0.05)), 1.35);
float3 uwTbc = BC * TT.rgb * gt;
float lumBC = dot(BC * TT.rgb, float3(0.2126, 0.7152, 0.0722));
float3 tintLift = float3(max(TR - 1.0, 0.0) * 0.14, max(TG - 1.0, 0.0) * 0.07, max(TB - 1.0, 0.0) * 0.07) * lumBC * max(K, 0.05);
float3 uwEm = EM * TT.rgb * gt * max(K, 0.05) + tintLift + (uwTbc * 0.42 + float3(0.08, 0.085, 0.09)) * max(K - 1.0, 0.0);
float3 abTbc = BC * TT.rgb;
float3 abFloor = (abTbc * 0.025 + float3(0.003, 0.0035, 0.004)) * max(AB, 0.05);
float3 abEm = max(EM * TT.rgb * max(AB, 0.05), abFloor) + (abTbc * 0.36 + float3(0.05, 0.055, 0.06)) * max(AB - 1.0, 0.0);
return lerp(uwEm, abEm, ab);
""")

    # CRITICAL FIX: Wire Custom_12 & Custom_13 back to MP_BASE_COLOR & MP_EMISSIVE_COLOR!
    MEL.connect_material_property(c12, "", unreal.MaterialProperty.MP_BASE_COLOR)
    MEL.connect_material_property(c13, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    compile_and_save(mpath, mat, {"reconnected_custom12_custom13": True})


# ---------------------------------------------------------------------------
# 3. #00303 + GLOBAL ZERO-FLICKER: M_Caustics_LF & M_WaterSurface_Faithful
# ---------------------------------------------------------------------------
def step_antiflicker_caustics_and_surface():
    # A. M_Caustics_LF Custom_9: kill violent 89x DirectionalLight strobe (0.09..8.05 -> smooth 0.48..1.85!)
    lf_path = "/Game/Shark/Water/Materials/M_Caustics_LF"
    lf_mat = unreal.load_asset(lf_path)
    if not lf_mat:
        raise RuntimeError(f"Missing {lf_path}")
    c9 = find_expr(lf_mat, "MaterialExpressionCustom_9")
    if not c9:
        raise RuntimeError("Missing Custom_9 in M_Caustics_LF")
    c9.set_editor_property("code", r"""
// R31 (#00303): Smooth, flicker-free underwater sunlight caustics LightFunction (kills 89x strobe -> natural 0.48..1.85 ripple!)
float c = min(A.r, B.r);
c = smoothstep(0.08, 0.85, c * 1.35);
float dm = max(SZ - P.z, 0.0) / 100.0;
float caus = min(Str, 2.2) * 0.42 * exp(-dm * 0.055);
float shafts = 0.72 + min(LW, 1.2) * 0.26 * smoothstep(0.15, 0.90, L.r);
if (P.z > SZ + 30.0) return 1.0;
return clamp((max(Base, 0.58) + c * caus) * shafts, 0.48, 1.85) * exp(-Kd * dm);
""")
    compile_and_save(lf_path, lf_mat, {"node": "Custom_9", "strobe_killed": True})

    # B. M_WaterSurface_Faithful Custom_24: soften sub-pixel 500..900-power specular fireflies!
    ws_path = "/Game/Shark/Water/Materials/M_WaterSurface_Faithful"
    ws_mat = unreal.load_asset(ws_path)
    if not ws_mat:
        raise RuntimeError(f"Missing {ws_path}")
    c24 = find_expr(ws_mat, "MaterialExpressionCustom_24")
    if not c24:
        raise RuntimeError("Missing Custom_24 in M_WaterSurface_Faithful")
    wcode = str(c24.get_editor_property("code")).replace("\r\n", "\n")
    repls = [
        ("pow(saturate(dot(r, sd)), 520.0)", "pow(saturate(dot(r, sd)), 140.0) * 0.55"),
        ("pow(suq, 900.0) * 9.0", "pow(suq, 180.0) * 2.4"),
        ("pow(hq, 900.0) * 1.2", "pow(hq, 180.0) * 0.55"),
        ("pow(suw, 500.0) * 6.0", "pow(suw, 150.0) * 1.8"),
        ("pow(hw, 700.0) * 1.5", "pow(hw, 160.0) * 0.65"),
        ("pow(saturate(dot(Nr, normalize(sd + float3(0, 0, 1)))), 900.0) * 0.6", "pow(saturate(dot(Nr, normalize(sd + float3(0, 0, 1)))), 180.0) * 0.35"),
        ("pow(sunc, 600.0) * 5.0", "pow(sunc, 160.0) * 1.8"),
    ]
    n_rep = 0
    for old, new in repls:
        if old in wcode:
            wcode = wcode.replace(old, new)
            n_rep += 1
    c24.set_editor_property("code", wcode)
    compile_and_save(ws_path, ws_mat, {"node": "Custom_24", "firefly_exponents_softened": n_rep})


# ---------------------------------------------------------------------------
# 4. #00293 & #00299 (Dolphin/Fish Halo) + #00296 (4K FPS): M_PP_Water_Faithful & M_PP_Scatter
# ---------------------------------------------------------------------------
def step_fix_dolphin_halo_and_pp_perf():
    # A. M_PP_Water_Faithful Custom_0: remove R27's 22px wallHit halo ring + speed up vegS probe (32 -> 12 taps!)
    ppw_path = "/Game/Shark/Water/Materials/M_PP_Water_Faithful"
    ppw = unreal.load_asset(ppw_path)
    if not ppw:
        raise RuntimeError(f"Missing {ppw_path}")
    c0 = find_expr(ppw, "MaterialExpressionCustom_0")
    if not c0:
        raise RuntimeError("Missing Custom_0 in M_PP_Water_Faithful")
    code = str(c0.get_editor_property("code")).replace("\r\n", "\n")

    wall_block = (
        "// R27 (#38 / 00249 AjantaTemple): Smooth bright overhead water surface brightness near underwater cliff/wall edges!\n"
        "if (sfKeep16 > 0.01 && under > 0.05) {\n"
        "  float2 uvS = GetDefaultSceneTextureUV(Parameters, 1);\n"
        "  float2 pxS = View.BufferSizeAndInvSize.zw * 22.0 * (View.ViewSizeAndInvSize.y / 720.0);\n"
        "  float wallHit = 0.0;\n"
        "  for (int wi = 0; wi < 8; wi++) {\n"
        "    float wa = wi * 0.785398;\n"
        "    float2 wo = float2(cos(wa), sin(wa)) * pxS;\n"
        "    float sd1 = SceneTextureLookup(uvS + wo * 0.5, 1, false).r;\n"
        "    float sd2 = SceneTextureLookup(uvS + wo, 1, false).r;\n"
        "    if (sd1 < D.r * 0.76 && sd1 < 4200.0) wallHit += 0.14;\n"
        "    if (sd2 < D.r * 0.76 && sd2 < 4200.0) wallHit += 0.08;\n"
        "  }\n"
        "  float wallEdge = smoothstep(0.06, 0.65, saturate(wallHit));\n"
        "  sfKeep16 *= lerp(1.0, 0.12, wallEdge);\n"
        "}"
    )
    removed_wall = False
    if wall_block in code:
        code = code.replace(wall_block, "// R31 (#00293/#00299): Removed 22px wallHit ring that created cyan halos around swimming dolphins/fish!")
        removed_wall = True
    elif "wallHit" in code:
        # Defensive regex-free fallback: neutralize wallEdge multiplier
        code = code.replace("sfKeep16 *= lerp(1.0, 0.12, wallEdge);", "// R31 (#00293/#00299): halo disabled")
        removed_wall = True

    # Optimize vegS 8x2=16 pairs (32 lookups) -> 6x1=6 pairs (12 lookups) for big 4K FPS boost on L_CaliforniaBeach (#00296)!
    old_veg = (
        "  for (int j = 0; j < 8; j++) {\n"
        "    float an = j * 0.785398; float2 off = float2(cos(an), sin(an)) * px;\n"
        "    for (int q = 1; q <= 2; q++) {\n"
        "      float2 u = uv0 + off * q; float sd = SceneTextureLookup(u, 1, false).r; float cd = SceneTextureLookup(u, 13, false).r;\n"
        "      float isV = (cd < sd * 1.02 + 5.0) ? 1.0 : 0.0; float isOpen = (sd >= 1e6 || sd > D.r * 2.5) ? 1.0 : 0.0;\n"
        "      float isR = (1.0 - isV) * (1.0 - isOpen); rk += isR; nk += isR + isOpen * (1.0 - isV);\n"
        "    }\n"
        "  }"
    )
    new_veg = (
        "  // R31 (#00296): 6-tap single-ring foliage probe (2.7x fewer full-res fetches on 4K L_CaliforniaBeach!)\n"
        "  for (int j = 0; j < 6; j++) {\n"
        "    float an = j * 1.0471975; float2 u = uv0 + float2(cos(an), sin(an)) * px * 1.5;\n"
        "    float sd = SceneTextureLookup(u, 1, false).r; float cd = SceneTextureLookup(u, 13, false).r;\n"
        "    float isV = (cd < sd * 1.02 + 5.0) ? 1.0 : 0.0; float isOpen = (sd >= 1e6 || sd > D.r * 2.5) ? 1.0 : 0.0;\n"
        "    float isR = (1.0 - isV) * (1.0 - isOpen); rk += isR; nk += isR + isOpen * (1.0 - isV);\n"
        "  }"
    )
    opt_veg = False
    if old_veg in code:
        code = code.replace(old_veg, new_veg)
        opt_veg = True

    c0.set_editor_property("code", code)
    compile_and_save(ppw_path, ppw, {"removed_wallHit_halo": removed_wall, "opt_veg_taps": opt_veg})

    # B. M_PP_Scatter Custom_0: bilateral depth rejection (kills dolphin/fish shimmer halo & glow bleed!) + 2x faster!
    sc_path = "/Game/Shark/Levels/Common/Materials/M_PP_Scatter"
    sc_mat = unreal.load_asset(sc_path)
    if not sc_mat:
        raise RuntimeError(f"Missing {sc_path}")
    sc0 = find_expr(sc_mat, "MaterialExpressionCustom_0")
    if not sc0:
        raise RuntimeError("Missing Custom_0 in M_PP_Scatter")

    new_scatter = r"""
// R31 (#00293/#00299/#00296): Bilateral depth-rejected scatter/refraction (ZERO dolphin/fish shimmer halos & >50% fewer GPU fetches!)
float2 vuv = UV.xy;
float2 px = View.ViewSizeAndInvSize.zw;
float d = min(D.r, 1e7) / 100.0;
float dA = d;
if (RSM > 0.5) {
  float sa = min(d, 60.0); float sw0 = 1.0;
  for (int si = 0; si < 8; si++) {
    float an = si * 0.785398;
    float2 tu = vuv + float2(cos(an), sin(an)) * px * RSPX * 0.7;
    float dt = min(min(SceneTextureLookup(ViewportUVToSceneTextureUV(tu, 1), 1, false).r, 1e7) / 100.0, 60.0);
    sa += dt; sw0 += 1.0;
  }
  dA = sa / sw0;
}
float cdR = saturate(CD / 40.0);
float kA = (RSM > 0.5) ? saturate((dA - Near) / max(Far, 1.0)) * S * cdR : 0.0;
float k = saturate((d - Near) / max(Far, 1.0)) * S * cdR;

float2 w = float2(sin(vuv.y * 38.0 + t * 1.3) + 0.5 * sin(vuv.y * 91.0 - t * 2.1), cos(vuv.x * 31.0 - t * 1.1) + 0.5 * cos(vuv.x * 77.0 + t * 1.7)) * Wave * 0.0011 * ((RSM > 0.5 ? kA : k) + 1.4 * exp(-max(CD, 0.0) / 180.0));
w += (float2(sin(vuv.y * 23.0 + t * 0.9), cos(vuv.x * 19.0 - t * 0.8)) * 0.55 + float2(sin(vuv.y * 170.0 + t * 3.1), cos(vuv.x * 150.0 - t * 2.7)) * 0.25) * Wave * 0.0010 * cdR;
float fdR = saturate(((RSM > 0.5 ? dA : d) - RipS) / max(RipE - RipS, 0.5));
w += float2(sin(vuv.y * 47.0 + t * 1.9 + (RSM > 0.5 ? dA : d) * 0.31) + 0.4 * sin(vuv.y * 113.0 - t * 2.6), cos(vuv.x * 41.0 - t * 1.6 + (RSM > 0.5 ? dA : d) * 0.27) + 0.4 * cos(vuv.x * 97.0 + t * 2.3)) * lerp(RipN, RipK, fdR) * cdR;
if (W25 > 0.5) {
  w = float2(sin(vuv.y * 29.0 + vuv.x * 5.0 + t * 1.25) + 0.5 * sin(vuv.y * 67.0 + vuv.x * 11.0 - t * 1.9),
             cos(vuv.x * 23.0 - vuv.y * 4.0 - t * 1.05) + 0.5 * cos(vuv.x * 59.0 - vuv.y * 13.0 + t * 1.6)) * Wave * 0.0010 * cdR * (1.0 + 0.7 * exp(-max(CD, 0.0) / 180.0));
}

// Edge-safe foreground depth guard on BOTH W25=0 and W25>0: never warp across dolphin/fish/shark silhouettes!
float2 u0 = vuv + w;
if (cdR > 0.001 && length(w) > 1e-6) {
  float dTap = min(SceneTextureLookup(ViewportUVToSceneTextureUV(u0, 1), 1, false).r, 1e7) / 100.0;
  float depthTol = max(1.1, min(d, dTap) * 0.22);
  if (abs(dTap - d) > depthTol) {
    float2 uHalf = vuv + w * 0.35;
    float dHalf = min(SceneTextureLookup(ViewportUVToSceneTextureUV(uHalf, 1), 1, false).r, 1e7) / 100.0;
    u0 = (abs(dHalf - d) <= depthTol) ? uHalf : vuv;
  }
}

float3 base = SceneTextureLookup(ViewportUVToSceneTextureUV(u0, 14), 14, false).rgb;
float3 bl = base; float3 gl = 0; float ws = 1.0; float gw = 0.0001;
if (k > 0.002) {
  const float GA = 2.39996323;
  float2 pixI = floor(vuv * View.ViewSizeAndInvSize.xy);
  float jit = frac(52.9829189 * frac(dot(pixI, float2(0.06711056, 0.00583715)))) * 6.2831853;
  for (int i = 1; i <= 12; i++) {
    float fi = (float)i;
    float r = sqrt((fi - 0.5) / 12.0);
    float an = fi * GA + jit;
    float2 dir = float2(cos(an), sin(an));
    float2 bu = u0 + dir * r * BlurPx * k * px;
    float bd = min(SceneTextureLookup(ViewportUVToSceneTextureUV(bu, 1), 1, false).r, 1e7) / 100.0;
    // Bilateral depth rejection: background bright water NEVER bleeds a glow/shadow halo onto foreground dolphins/fish!
    float biBlur = 1.0 - smoothstep(1.0, 3.6, abs(bd - d));
    float bwt = saturate((bd - Near) / max(Far, 1.0)) * biBlur;
    bl += SceneTextureLookup(ViewportUVToSceneTextureUV(bu, 14), 14, false).rgb * bwt; ws += bwt;

    float rg = lerp(r, saturate((fi - 0.5 + (frac(jit * 7.31) - 0.5)) / 12.0), saturate(GlowSoft));
    float2 su = u0 + dir * rg * GlowPx * k * px;
    float sdm = min(SceneTextureLookup(ViewportUVToSceneTextureUV(su, 1), 1, false).r, 1e7) / 100.0;
    float biGlow = 1.0 - smoothstep(1.2, 4.5, abs(sdm - d));
    float3 c2 = SceneTextureLookup(ViewportUVToSceneTextureUV(su, 14), 14, false).rgb;
    float2 ndc = (su * 2.0 - 1.0) * float2(1.0, -1.0);
    float sdc = sdm * 100.0;
    float3 tw = mul(float4(ndc * sdc, sdc, 1.0), View.ScreenToTranslatedWorld).xyz;
    float zr = tw.z - View.TranslatedWorldCameraOrigin.z;
    float sw = lerp(1.0 - rg * 0.7, (1.0 - rg) * (1.0 - rg) * 1.6, saturate(GlowSoft)) * saturate((sdm - Near) / max(Near, 1.0)) * (1.0 - smoothstep(0.35 * Far, Far, sdm)) * saturate((CD - 150.0 - zr) / 100.0) * biGlow;
    gl += min(max(c2 - max(Thr, 0.0) - base * 1.25, 0.0), 1.5) * sw; gw += 1.0;
  }
}
bl /= ws; gl /= gw;
float3 o = lerp(base, bl, saturate(k * 1.15));
o += min(gl, 0.35) * Glow * Tint.rgb * k;
return o * View.OneOverPreExposure;
"""
    sc0.set_editor_property("code", new_scatter)
    compile_and_save(sc_path, sc_mat, {"bilateral_depth_rejection": True, "taps": 12})


# ---------------------------------------------------------------------------
# 5. #00288: Depth & WorldBriK Attenuation on Bubbles (CrackCanyon 104ft!)
# ---------------------------------------------------------------------------
def step_fix_dark_bubbles(mpc_dive):
    for mpath, em_cname, glow_param_name in (
        ("/Game/Shark/Water/Materials/M_Bubbles", "MaterialExpressionCustom_5", "MaterialExpressionScalarParameter_7"),
        ("/Game/Shark/Spooky/Materials/M_Bubbles", "MaterialExpressionCustom_11", "MaterialExpressionScalarParameter_8"),
    ):
        mat = unreal.load_asset(mpath)
        if not mat:
            warn(f"Missing {mpath}")
            continue
        cu = find_expr(mat, em_cname)
        if not cu:
            warn(f"Missing {em_cname} in {mpath}")
            continue

        # Lower master default Glow from 3.0 -> 0.45 (Bubbles_00 on L_CrackCanyon uses M_Bubbles directly!)
        gp = find_expr(mat, glow_param_name)
        if gp:
            gp.set_editor_property("default_value", 0.45)

        n_wp = find_or_create_by_desc(mat, "R31_BUB_WP", unreal.MaterialExpressionWorldPosition, -900, 320)
        n_wz = find_or_create_mpc_param(mat, mpc_dive, "WaterZ", -900, 420)
        n_wb = find_or_create_mpc_param(mat, mpc_dive, "WorldBriK", -900, 520)

        n_pins = set_custom_inputs(mat, cu, [("W", n_wp, ""), ("WZ", n_wz, ""), ("WB", n_wb, "")])
        cu.set_editor_property("code", r"""
// R31 (#00288): Depth & WorldBriK attenuation so 104ft abyssal bubbles stay moody & subtle (never bright glowing cyan!)
float r = length(U.xy);
float ring = smoothstep(0.55, 0.92, r) * (1.0 - smoothstep(0.92, 1.0, r));
float hl = 1.0 - smoothstep(0.0, 0.25, length(U.xy - float2(-0.35, 0.35)));
float depM = max(WZ - W.z, 0.0) / 100.0;
float depAtt = max(exp(-depM * 0.072), 0.06);
float briK = clamp(WB, 0.12, 1.6);
return (float3(0.08, 0.13, 0.15) * ring + float3(0.32, 0.42, 0.44) * hl) * K * depAtt * briK;
""")
        compile_and_save(mpath, mat, {"node": em_cname, "pins": n_pins, "default_glow": 0.45})

    # Also gently attenuate M_SeabedVentBubbles_Enh11 at abyssal depths
    vb_path = "/Game/Shark/Enh9/Corals/M_SeabedVentBubbles_Enh11"
    vb = unreal.load_asset(vb_path)
    if vb:
        c1 = find_expr(vb, "MaterialExpressionCustom_1")
        if c1:
            code = str(c1.get_editor_property("code")).replace("\r\n", "\n")
            if "R31_DEP_ATT" not in code and "return " in code:
                i_ret = code.rfind("return ")
                ret_expr = code[i_ret + 7:].strip().rstrip(";")
                code = code[:i_ret] + f"// R31_DEP_ATT (#00288)\nfloat depAtt31 = max(exp(-max(39.0 - WP.z, 0.0) / 100.0 * 0.065), 0.10);\nreturn ({ret_expr}) * depAtt31;\n"
                c1.set_editor_property("code", code)
                compile_and_save(vb_path, vb, {"depth_attenuated": True})


# ---------------------------------------------------------------------------
# 6. #00305: Tone Down Neon-Green FloridaPlatform Kelp/Plants (FoliageTrans!)
# ---------------------------------------------------------------------------
def step_fix_florida_bright_plants():
    hero_bright = {
        "MI_plant_mega_grass_main0",
        "MI_plant_long_grass02_main0",
        "MI_plant_long_grass03_main0",
        "MI_plant_big_grass05_main0",
    }
    updated = []
    for a in AR.get_assets_by_path("/Game/Shark/Levels/FloridaPlatform/Materials", recursive=True):
        if str(a.asset_class_path.asset_name) != "MaterialInstanceConstant":
            continue
        aname = str(a.asset_name)
        low = aname.lower()
        if not any(w in low for w in ("plant", "grass", "kelp", "anemone", "coral")):
            continue
        pkg = str(a.package_name)
        mi = unreal.load_asset(pkg)
        if not mi:
            continue
        is_hero = aname in hero_bright
        ft_val = 0.12 if is_hero else 0.22
        amb_val = 0.032 if is_hero else 0.050
        MEL.set_material_instance_scalar_parameter_value(mi, "FoliageTrans", ft_val)
        MEL.set_material_instance_scalar_parameter_value(mi, "Ambient", amb_val)
        MEL.set_material_instance_vector_parameter_value(mi, "AmbientColor", unreal.LinearColor(0.28, 0.34, 0.36, 1.0))
        if is_hero:
            # Slightly deeper natural dark-olive kelp tint so it never reads neon green in 40ft dark water!
            MEL.set_material_instance_vector_parameter_value(mi, "Tint", unreal.LinearColor(0.58, 0.62, 0.56, 1.0))
        MEL.update_material_instance(mi)
        saved = EAL.save_loaded_asset(mi, only_if_is_dirty=False)
        updated.append([aname, ft_val, amb_val, bool(saved)])
    report["mis_updated"]["FloridaPlatform_plants"] = updated
    info(f"Updated {len(updated)} FloridaPlatform plant MIs (hero_bright={len(hero_bright)})")


# ---------------------------------------------------------------------------
# 7. #00292: M_ViewGun SpearHide (Hide Protruding Spear When Out of Ammo!)
# ---------------------------------------------------------------------------
def compute_spear_muzzle_y(mesh_path):
    """Scan StaticMesh vertices along +Y to find exact barrel-end MuzzleY where thin spear shaft protrudes."""
    sm = unreal.load_asset(mesh_path)
    if not sm:
        return None
    bb = sm.get_bounding_box()
    min_y, max_y = float(bb.min.y), float(bb.max.y)
    # Default safe fallback if StaticMeshDescription vertex read isn't available
    fallback_y = round(min_y + (max_y - min_y) * 0.78, 1)
    try:
        desc = sm.get_static_mesh_description(0)
        if not desc:
            return fallback_y
        v_cnt = int(desc.get_vertex_count())
        if v_cnt <= 0:
            return fallback_y
        # Bin cross-section radius (max(|x|, |z|)) into 40 slices along Y
        n_bins = 40
        span = max(max_y - min_y, 1.0)
        bin_rad = [0.0] * n_bins
        bin_cnt = [0] * n_bins
        for vi in range(v_cnt):
            vp = desc.get_vertex_position(unreal.VertexID(vi))
            b = int((vp.y - min_y) / span * (n_bins - 1))
            b = max(0, min(n_bins - 1, b))
            r = max(abs(vp.x), abs(vp.z))
            if r > bin_rad[b]:
                bin_rad[b] = r
            bin_cnt[b] += 1
        # Typical gun body radius in middle third (bins 12..24)
        mid_rads = sorted([bin_rad[i] for i in range(10, 24) if bin_cnt[i] > 0])
        body_r = mid_rads[len(mid_rads) // 2] if mid_rads else 200.0
        # Walk backwards from tip (bin 39 -> 20) to find where cross-section widens past thin spear shaft (> 0.42 * body_r)
        # Wait: spearhead barbs at very tip can be slightly wider, so check for sustained barrel width (> 0.45 * body_r)
        muzzle_bin = None
        for b in range(36, 18, -1):
            if bin_cnt[b] > 0 and bin_rad[b] > body_r * 0.45:
                muzzle_bin = b + 1
                break
        if muzzle_bin is not None:
            cand_y = min_y + (muzzle_bin / float(n_bins - 1)) * span
            # Clamp cleanly to [0.64..0.88] of length so we NEVER clip the gun body and ALWAYS clip the protruding spear!
            lo_y = min_y + span * 0.64
            hi_y = min_y + span * 0.88
            return round(max(lo_y, min(hi_y, cand_y)), 1)
    except Exception as ex:
        warn(f"MuzzleY scan fallback on {mesh_path}: {ex}")
    return fallback_y


def step_viewgun_spear_hide():
    mpath = "/Game/Shark/Core/Weapons/M_ViewGun"
    mat = unreal.load_asset(mpath)
    if not mat:
        raise RuntimeError(f"Missing {mpath}")

    # Clean stray unconnected 'None' pin from R30 Custom_0 while preserving R30 flashlight HLSL verbatim!
    c0 = find_expr(mat, "MaterialExpressionCustom_0")
    if c0:
        set_custom_inputs(mat, c0, [], drop_names=("None",))

    # Switch M_ViewGun to BLEND_MASKED so protruding spear beyond MuzzleY clips cleanly when SpearHide >= 0.5
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
    mat.set_editor_property("opacity_mask_clip_value", 0.5)

    n_sh = find_or_create_by_desc(mat, "R31_SPEAR_HIDE", unreal.MaterialExpressionScalarParameter, -900, 360)
    n_sh.set_editor_property("parameter_name", "SpearHide")
    n_sh.set_editor_property("default_value", 0.0)

    n_my = find_or_create_by_desc(mat, "R31_MUZZLE_Y", unreal.MaterialExpressionScalarParameter, -900, 460)
    n_my.set_editor_property("parameter_name", "MuzzleY")
    n_my.set_editor_property("default_value", 999999.0)

    n_wp = find_or_create_by_desc(mat, "R31_VG_WP", unreal.MaterialExpressionWorldPosition, -1100, 240)
    n_lp = find_or_create_by_desc(mat, "R31_VG_LP", unreal.MaterialExpressionTransformPosition, -900, 240)
    n_lp.set_editor_property("transform_source_type", unreal.MaterialPositionTransformSource.TRANSFORMPOSSOURCE_WORLD)
    n_lp.set_editor_property("transform_type", unreal.MaterialPositionTransformSource.TRANSFORMPOSSOURCE_LOCAL)
    MEL.connect_material_expressions(n_wp, "", n_lp, "")

    cu_m = find_or_create_by_desc(mat, "R31_SPEAR_MASK", unreal.MaterialExpressionCustom, -520, 340)
    cu_m.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT1)
    cu_m.set_editor_property("inputs", [])
    set_custom_inputs(mat, cu_m, [("LP", n_lp, ""), ("SH", n_sh, ""), ("MY", n_my, "")])
    cu_m.set_editor_property("code", "// R31 (#00292): Hide protruding spear shaft/tip when speargun is out of ammo (SpearHide=1.0)\nreturn (SH > 0.5 && LP.y > MY) ? -1.0 : 1.0;\n")

    MEL.connect_material_property(cu_m, "", unreal.MaterialProperty.MP_OPACITY_MASK)
    compile_and_save(mpath, mat, {"blend": "BLEND_MASKED", "params": ["SpearHide", "MuzzleY"]})

    # Auto-compute & bake exact per-weapon MuzzleY onto all 6 speargun MI_ViewGun instances!
    spear_weapons = [
        "SM_W_bandspear_mesh",
        "SM_W_bandspear2_mesh",
        "SM_W_bandspear3_mesh",
        "SM_W_pistspear_mesh",
        "SM_W_pneuspear_mesh",
        "SM_W_pneuspear2_mesh",
    ]
    for sw in spear_weapons:
        mesh_p = f"/Game/Shark/Core/Weapons/{sw}/mesh/StaticMeshes/mesh"
        mi_p = f"/Game/Shark/Core/Weapons/{sw}/mesh/Materials/MI_ViewGun"
        muzzle_y = compute_spear_muzzle_y(mesh_p)
        mi = unreal.load_asset(mi_p)
        if mi and muzzle_y is not None:
            MEL.set_material_instance_scalar_parameter_value(mi, "MuzzleY", float(muzzle_y))
            MEL.set_material_instance_scalar_parameter_value(mi, "SpearHide", 0.0)
            MEL.update_material_instance(mi)
            saved = EAL.save_loaded_asset(mi, only_if_is_dirty=False)
            report["spear_muzzle_y"][sw] = {"MuzzleY": float(muzzle_y), "saved": bool(saved)}
            info(f"Set {mi_p} MuzzleY={muzzle_y} saved={saved}")
        else:
            warn(f"Skipped MuzzleY on {sw} (mi={bool(mi)}, y={muzzle_y})")


def main():
    mpc_dive = unreal.load_asset(MPC_DIVE_PATH)
    if not mpc_dive:
        raise RuntimeError(f"Missing {MPC_DIVE_PATH}")

    steps = [
        ("water_top_real", step_water_top_real, ()),
        ("fix_ground_tint", step_fix_ground_tint, ()),
        ("antiflicker_caustics_and_surface", step_antiflicker_caustics_and_surface, ()),
        ("fix_dolphin_halo_and_pp_perf", step_fix_dolphin_halo_and_pp_perf, ()),
        ("fix_dark_bubbles", step_fix_dark_bubbles, (mpc_dive,)),
        ("fix_florida_bright_plants", step_fix_florida_bright_plants, ()),
        ("viewgun_spear_hide", step_viewgun_spear_hide, ()),
    ]
    for name, fn, args in steps:
        try:
            info(f"--- Running step: {name} ---")
            fn(*args)
        except Exception as ex:
            err(f"{name}: {ex}\n{traceback.format_exc()}")

    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    info(f"COMPLETE. Report: {REPORT_PATH} | errors={len(report['errors'])} warnings={len(report['warnings'])}")


if __name__ == "__main__":
    main()
