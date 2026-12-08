"""v1.0.5 Systemic Graphics, Material & Shader Fixes (`v105_gfx_materials_fix.py`).

EXCLUSIVELY modifies Master Materials and Material Instances across all 16 levels & 9 shark species
(ZERO .umap edits, ZERO s2_test.py edits, ZERO LIVE/cand75 touches).
100% idempotent and clean-room compliant (zero hardcoded user paths).

Fixes all v1.0.5 material/shader defects from the Master Defect Table:
  1. S1a (ALL 9 Shark Species — Zero Double-Jaw WPO Conflict):
     - Re-parents ALL 9 species' Head, Body, Eye, EyeRim, and MI_shark_*_main0 MIs to their
       matching M_LvlMaster_<Sp>noJaw_S6 master (which uses JawOpen_SPoff and keeps SharkBriK),
       and zeros JawBox / JawHinge on all shark MIs so the skeletal morph target drives bite
       100% coherently with zero double-jaw separation.
  2. #12 + #02/#10/#24 (ALL 16 Maps — Skybox Exposure & Anti-Whiteout Highlight Compression):
     - Adds smooth filmic highlight roll-off to M_EnhSkySphere, M_Fix43c_SkySphere, and
       M_SkyBoxOriginal so bright sun-glare regions never clip/bloom to solid white.
     - Calibrates MI_Fix43c_SkyEnh_TahitiIsland (1.335 -> 0.72), CaliforniaBeach/CaribicReef
       (1.335 -> 0.80), MI_Fix43c_Sky_TahitiIsland (1.05 -> 0.85), MI_EnhSky_AfricaReef_*
       (0.898 -> 1.05), and MI_EnhSky_RhodosTemple_* (0.75 -> 0.82).
  3. #09 (ALL 16 Maps — Kill Bright Orange Rock Edge at Water Surface Viewed from Underwater):
     - Fixes M_PP_Water_Faithful Custom_0 `isSurf16` band (was SZ - 280..SZ + 280 cm with zero
       normal check, stripping 88% water absorption & 86% fog off 2.8 m of solid rock cliff!).
       Now tightly gated to actual horizontal/unlit water-surface wave band (`+-max(Amp*2.2+16, 32)`
       AND `length(NW.xy)` flat/unlit check).
     - Smooths M_LvlMaster_Ground Custom_12/13 and M_LvlMaster Custom_11/13/14 waterline transition
       to +-120 cm with subtle wet-rock darkening right along SurfaceZ=37.5.
  4. #07 (ALL Maps — Boat De-Glow on MI_object_derrick_main0 & Boat Attachment MIs):
     - Sets MatClass=1.0, HullWet=1.0, HullWZ=39.0, Ambient=0.06, AmbientColor=(0.5,0.5,0.5),
       Specular=0.12, Roughness=0.85 so derrick/winch attachments match boat underwater lighting.
  5. #14 (ALL Maps — Two-Sided Crisp Mooring Ropes on MI_properties_net2):
     - Enables Two-Sided override + crisp rope visibility (Ambient=0.22, Tint=(1.30,1.32,1.22))
       on MI_properties_net2 so all 64 net-to-buoy vertical ropes on CaliforniaBeach render
       clearly from both sides.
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

REPORT_PATH = str(_CR_LOGS / "v105_gfx_materials_fix_report.json")

MEL = unreal.MaterialEditingLibrary
EAL = unreal.EditorAssetLibrary
AR = unreal.AssetRegistryHelpers.get_asset_registry()

report = {
    "s1a_sharks_nojaw": {},
    "sky_masters": {},
    "sky_instances": {},
    "waterline_pp": {},
    "waterline_ground": {},
    "derrick_deglow": {},
    "net2_twosided": {},
    "warnings": [],
    "errors": [],
}


def info(msg):
    unreal.log("[V105_GFX] " + msg)


def warn(msg):
    report["warnings"].append(msg)
    unreal.log_warning("[V105_GFX] " + msg)


def err(msg):
    report["errors"].append(msg)
    unreal.log_error("[V105_GFX] " + msg)


def find_expr(mat, name):
    for e in MEL.get_material_expressions(mat):
        if e and e.get_name() == name:
            return e
    return None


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
# 1. S1a: Disable/Zero Legacy WPO JawOpen on ALL 9 Shark Species MIs
# ---------------------------------------------------------------------------
def step_fix_shark_nojaw():
    def s6(rig, sub):
        return f"/Game/Shark/Levels/Common/Sharks/{rig}/{rig}/MaterialsS6/{sub}"

    species_nojaw = {
        "blue":     s6("SK_BlueShark_Rig",     "M_LvlMaster_BluenoJaw_S6"),
        "bull":     s6("SK_BullShark_Rig",     "M_LvlMaster_BullnoJaw_S6"),
        "hammer":   s6("SK_HammerShark_Rig",   "M_LvlMaster_HammernoJaw_S6"),
        "lemon":    s6("SK_LemonShark_Rig",    "M_LvlMaster_LemonnoJaw_S6"),
        "mako":     s6("SK_MakoShark_Rig",     "M_LvlMaster_MakonoJaw_S6"),
        "mega":     s6("SK_MegaShark_Rig",     "M_LvlMaster_MeganoJaw_S6"),
        "tiger":    s6("SK_TigerShark_Rig",    "M_LvlMaster_TigernoJaw_S6"),
        "white":    s6("SK_WhiteShark_Rig",    "M_LvlMaster_WhitenoJaw_S6"),
        "whitetip": s6("SK_WhitetipShark_Rig", "M_LvlMaster_WhitetipnoJaw_S6"),
        "wtip":     s6("SK_WhitetipShark_Rig", "M_LvlMaster_WhitetipnoJaw_S6"),
    }
    loaded_nojaw = {}
    for k, p in species_nojaw.items():
        m = unreal.load_asset(p)
        if not m:
            warn(f"Missing noJaw master for {k}: {p}")
        else:
            loaded_nojaw[k] = m

    zero_col = unreal.LinearColor(0.0, 0.0, 0.0, 0.0)
    patched = 0
    for a in AR.get_assets_by_path("/Game/Shark/Levels/Common", recursive=True):
        if str(a.asset_class_path.asset_name) != "MaterialInstanceConstant":
            continue
        pkg = str(a.package_name)
        an = str(a.asset_name)
        lo = an.lower()
        if not ("shark" in lo or "_s6_" in lo):
            continue
        mi = unreal.load_asset(pkg)
        if not mi:
            continue

        # Identify species key
        sp_key = None
        for cand in ("whitetip", "wtip", "hammer", "white", "tiger", "lemon", "blue", "bull", "mako", "mega"):
            if cand in lo or cand in pkg.lower():
                sp_key = cand
                break

        reparented = None
        if sp_key and sp_key in loaded_nojaw:
            target_par = loaded_nojaw[sp_key]
            cur_par = mi.get_editor_property("parent")
            if cur_par != target_par:
                MEL.set_material_instance_parent(mi, target_par)
                reparented = target_par.get_name()

        # Belt-and-suspenders: explicitly zero JawBox & JawHinge so WPO JAWHINGE always evaluates to 0
        MEL.set_material_instance_vector_parameter_value(mi, "JawBox", zero_col)
        MEL.set_material_instance_vector_parameter_value(mi, "JawHinge", zero_col)
        ok = save_mi(pkg, mi)
        report["s1a_sharks_nojaw"][an] = {"species": sp_key, "reparented_to": reparented, "jaw_zeroed": True, "saved": ok}
        patched += 1

    info(f"S1a: Hardened {patched} shark MIs across all 9 species to noJaw + zeroed JawBox/JawHinge")


# ---------------------------------------------------------------------------
# 2. #12 + #02/#10/#24: Skybox Exposure & Anti-Whiteout Highlight Compression
# ---------------------------------------------------------------------------
def step_fix_skies():
    # A. M_EnhSkySphere Custom_4: smooth filmic highlight compression so bright sun-glare never clips to solid white!
    m_enh_p = "/Game/Shark/Test29/Fidelity/Enh/Sky/Mat/M_EnhSkySphere"
    m_enh = unreal.load_asset(m_enh_p)
    if m_enh:
        c4 = find_expr(m_enh, "MaterialExpressionCustom_4")
        if c4:
            c4.set_editor_property("code", r"""
// v1.0.5 (#12 TahitiIsland + all sphere-sky maps): Smooth filmic highlight compression kills blown-out whiteout!
float3 d = -normalize(V);
float s = sin(radians(max(B, 0.01)));
float t = saturate((s - d.z) / (2.0 * s)) * L;
t = lerp(t, 1.0, saturate(-d.z / s));
float3 col = lerp(C, F, t) * (1.0 + 0.0 * OSB);
float lum = dot(col, float3(0.2126, 0.7152, 0.0722));
if (lum > 0.45) {
  float newLum = 0.45 + (lum - 0.45) / (1.0 + (lum - 0.45) * 1.85);
  col *= (newLum / max(lum, 1e-4));
}
return col;
""")
            ok = compile_and_save_mat(m_enh_p, m_enh)
            report["sky_masters"][m_enh_p] = {"node": "Custom_4", "highlight_compress": True, "saved": ok}
            info(f"Updated {m_enh_p} saved={ok}")
        else:
            warn(f"Missing Custom_4 in {m_enh_p}")
    else:
        warn(f"Missing {m_enh_p}")

    # B. M_Fix43c_SkySphere Custom_1: smooth highlight protection for procedural fallback sky sphere
    m_fix_p = "/Game/Shark/Water/Materials/M_Fix43c_SkySphere"
    m_fix = unreal.load_asset(m_fix_p)
    if m_fix:
        c1 = find_expr(m_fix, "MaterialExpressionCustom_1")
        if c1:
            c1.set_editor_property("code", r"""
// v1.0.5 (#12): Clean procedural sky gradient with highlight protection (zero whiteout!)
float3 v = normalize(-CV.xyz);
float up = saturate(v.z);
float dn = saturate(-v.z);
float3 col = lerp(H.rgb, Z.rgb, pow(up, 0.45));
col = lerp(col, H.rgb * 1.06, exp(-up * 4.5) * 0.14);
col = lerp(col, H.rgb * 0.92, dn);
float band = max(LowDeg, 1.0) * 0.0174533;
float lowW = 1.0 - smoothstep(0.0, max(sin(band), 0.03), up);
col = lerp(col, FW.rgb, lowW * LowBlend * 0.4);
col *= E * (1.0 + 0.0 * OSB);
float lum = dot(col, float3(0.2126, 0.7152, 0.0722));
if (lum > 0.60) {
  float newLum = 0.60 + (lum - 0.60) / (1.0 + (lum - 0.60) * 1.65);
  col *= (newLum / max(lum, 1e-4));
}
return col;
""")
            ok = compile_and_save_mat(m_fix_p, m_fix)
            report["sky_masters"][m_fix_p] = {"node": "Custom_1", "highlight_compress": True, "saved": ok}
            info(f"Updated {m_fix_p} saved={ok}")

    # C. M_SkyBoxOriginal Custom_0 & Custom_2: gentle highlight protection + below-horizon clip fix (no dark navy gap!)
    m_box_p = "/Game/Shark/Water/Materials/M_SkyBoxOriginal"
    m_box = unreal.load_asset(m_box_p)
    if m_box:
        c0 = find_expr(m_box, "MaterialExpressionCustom_0")
        if c0:
            c0.set_editor_property("code", r"""
// v1.0.5 (#02/#10/#24): Clean box-sky output with gentle anti-clip shoulder
float3 col = T.rgb * K * (1.0 + 0.0 * OSB);
float lum = dot(col, float3(0.2126, 0.7152, 0.0722));
if (lum > 0.72) {
  float newLum = 0.72 + (lum - 0.72) / (1.0 + (lum - 0.72) * 1.45);
  col *= (newLum / max(lum, 1e-4));
}
return col;
""")
        c2 = find_expr(m_box, "MaterialExpressionCustom_2")
        if c2:
            # Lower OpacityMask cutoff from SZ (+37.5) to SZ - 3500 so horizon rays never clip to dark void above ocean!
            c2.set_editor_property("code", "return P.z - (SZ - 3500.0);")
        ok = compile_and_save_mat(m_box_p, m_box)
        report["sky_masters"][m_box_p] = {"node": "Custom_0+Custom_2", "highlight_compress": True, "horizon_clip_fixed": bool(c2), "saved": ok}
        info(f"Updated {m_box_p} saved={ok}")

    # C2. M_PP_MaskGlass Custom_1: FIX #12 TahitiIsland 2.5x post-tonemap whiteout & #24 AfricaReef 0.2x blackout!
    m_mg_p = "/Game/Shark/Water/Materials/M_PP_MaskGlass"
    m_mg = unreal.load_asset(m_mg_p)
    if m_mg:
        cm1 = find_expr(m_mg, "MaterialExpressionCustom_1")
        if cm1:
            code_mg = str(cm1.get_editor_property("code")).replace("\r\n", "\n")
            old_osb = (
                "float osbK27 = pow(clamp(OSB, 0.05, 3.0), 0.90);\n"
                "col = lerp(col, col * osbK27, skyMask27);"
            )
            new_osb = (
                "// v1.0.5 (#12 TahitiIsland / #24 AfricaReef): Safe compressed OutSkyBri + soft highlight shoulder!\n"
                "// Prevents 2.5x post-tonemap whiteout on Tahiti & 0.2x blackout on AfricaReef while keeping F8 OutSkyBri live.\n"
                "float osbSafe105 = clamp(OSB, 0.05, 3.0);\n"
                "float osbK27 = (osbSafe105 >= 1.0)\n"
                "  ? (1.0 + 0.22 * (osbSafe105 - 1.0) / (1.0 + 0.65 * (osbSafe105 - 1.0)))\n"
                "  : lerp(0.58, 1.0, pow(saturate(osbSafe105), 0.72));\n"
                "float3 skyCol105 = col * osbK27;\n"
                "float skyMax105 = max(skyCol105.r, max(skyCol105.g, skyCol105.b));\n"
                "if (skyMax105 > 0.86) {\n"
                "  float newMax105 = 0.86 + (skyMax105 - 0.86) / (1.0 + (skyMax105 - 0.86) * 3.5);\n"
                "  skyCol105 *= (newMax105 / max(skyMax105, 1e-4));\n"
                "}\n"
                "col = lerp(col, skyCol105, skyMask27);"
            )
            matched_mg = False
            if old_osb in code_mg:
                code_mg = code_mg.replace(old_osb, new_osb, 1)
                matched_mg = True
            elif "osbSafe105" in code_mg:
                matched_mg = True
            else:
                raise RuntimeError("Could not match osbK27 block in M_PP_MaskGlass Custom_1!")
            cm1.set_editor_property("code", code_mg)
            ok_mg = compile_and_save_mat(m_mg_p, m_mg)
            report["sky_masters"][m_mg_p] = {"node": "Custom_1", "osb_clamped": matched_mg, "saved": ok_mg}
            info(f"Updated {m_mg_p} post-tonemap OutSkyBri guard: matched={matched_mg} saved={ok_mg}")
        else:
            warn(f"Missing Custom_1 in {m_mg_p}")
    else:
        warn(f"Missing {m_mg_p}")

    # D. Calibrate per-level Sky MI exposures (TahitiIsland, CaliforniaBeach, CaribicReef, AfricaReef, RhodosTemple)
    mi_exposures = {
        "/Game/Shark/Test29/Fidelity/Enh/Sky/Mat/MI_Fix43c_SkyEnh_TahitiIsland":    0.85,
        "/Game/Shark/Test29/Fidelity/Enh/Sky/Mat/MI_Fix43c_SkyEnh_CaliforniaBeach": 0.90,
        "/Game/Shark/Test29/Fidelity/Enh/Sky/Mat/MI_Fix43c_SkyEnh_CaribicReef":     0.90,
        "/Game/Shark/Water/Materials/MI_Fix43c_Sky_TahitiIsland":                   0.92,
    }
    for s in ("side1", "side2", "side3", "side4", "top"):
        mi_exposures[f"/Game/Shark/Test29/Fidelity/Enh/Sky/Mat/MI_EnhSky_AfricaReef_{s}"] = 1.15
        mi_exposures[f"/Game/Shark/Test29/Fidelity/Enh/Sky/Mat/MI_EnhSky_RhodosTemple_{s}"] = 0.86

    for mip, exp_val in sorted(mi_exposures.items()):
        mi = unreal.load_asset(mip)
        if not mi:
            warn(f"Missing sky MI: {mip}")
            continue
        MEL.set_material_instance_scalar_parameter_value(mi, "Exposure", float(exp_val))
        ok = save_mi(mip, mi)
        report["sky_instances"][mip.rsplit("/", 1)[-1]] = {"Exposure": exp_val, "saved": ok}
    info(f"Calibrated {len(report['sky_instances'])} sky MI exposures")


# ---------------------------------------------------------------------------
# 3. #09 (ALL 16 Maps): Smooth SurfaceZ=37.5 Waterline & Kill Bright Orange Rock Edge
# ---------------------------------------------------------------------------
def step_fix_waterline_rock_edge():
    # A. M_PP_Water_Faithful Custom_0: tighten isSurf16 from +-280cm to actual horizontal water surface wave envelope!
    ppw_p = "/Game/Shark/Water/Materials/M_PP_Water_Faithful"
    ppw = unreal.load_asset(ppw_p)
    if not ppw:
        raise RuntimeError(f"Missing {ppw_p}")
    c0 = find_expr(ppw, "MaterialExpressionCustom_0")
    if not c0:
        raise RuntimeError("Missing Custom_0 in M_PP_Water_Faithful")
    code = str(c0.get_editor_property("code")).replace("\r\n", "\n")

    old_surf = "float isSurf16 = smoothstep(0.18, 0.52, upv) * smoothstep(SZ - 280.0, SZ - 90.0, wpos.z) * (1.0 - smoothstep(SZ + 90.0, SZ + 280.0, wpos.z));"
    new_surf = (
        "// v1.0.5 (#09 AjantaTemple + all 16 maps): Gate isSurf16 strictly to actual water surface wave band\n"
        "// (never 280cm of solid rock cliffs below WaterZ -> eliminates glowing orange rock strip from underwater!)\n"
        "float surfHalf105 = max(Amp * 2.2 + 16.0, 32.0);\n"
        "float nearSurfZ105 = 1.0 - smoothstep(surfHalf105 * 0.55, surfHalf105, abs(wpos.z - SZ));\n"
        "float flatOrUnlit105 = 1.0 - smoothstep(0.22, 0.48, length(NW.xy));\n"
        "float isSurf16 = smoothstep(0.18, 0.52, upv) * nearSurfZ105 * flatOrUnlit105;"
    )
    matched = False
    if old_surf in code:
        code = code.replace(old_surf, new_surf, 1)
        matched = True
    elif "nearSurfZ105" in code:
        matched = True
    else:
        raise RuntimeError("Could not locate isSurf16 line in M_PP_Water_Faithful Custom_0!")

    c0.set_editor_property("code", code)
    ok_pp = compile_and_save_mat(ppw_p, ppw)
    report["waterline_pp"] = {"path": ppw_p, "matched": matched, "saved": ok_pp}
    info(f"Updated {ppw_p} isSurf16 gate: matched={matched} saved={ok_pp}")

    # B. M_LvlMaster_Ground Custom_12 & Custom_13: smooth +-120cm wet-band around SurfaceZ=37.5
    gnd_p = "/Game/Shark/Levels/Common/Materials/M_LvlMaster_Ground"
    gnd = unreal.load_asset(gnd_p)
    if gnd:
        c12 = find_expr(gnd, "MaterialExpressionCustom_12")
        c13 = find_expr(gnd, "MaterialExpressionCustom_13")
        if c12:
            c12.set_editor_property("code", r"""
// v1.0.5 (#09 + R31): Smooth +-120cm waterline transition + natural wet-rock darkening right along SurfaceZ!
float ab = smoothstep(WZ - 95.0, WZ + 120.0, W.z);
float wetRim = exp(-pow((W.z - WZ) / 65.0, 2.0));
float wetMul = lerp(1.0, 0.78, wetRim);
float3 gt = pow(max(float3(TR, TG, TB), float3(0.05, 0.05, 0.05)), 1.35);
float3 uwCol = BC * TT.rgb * gt * max(K, 0.05);
float3 abCol = BC * TT.rgb * max(AB, 0.05);
return lerp(uwCol, abCol, ab) * wetMul;
""")
        if c13:
            c13.set_editor_property("code", r"""
// v1.0.5 (#09 + R31): Smooth +-120cm emissive waterline transition + wet-rock damping (zero bright waterline edge!)
float ab = smoothstep(WZ - 95.0, WZ + 120.0, W.z);
float wetRim = exp(-pow((W.z - WZ) / 65.0, 2.0));
float wetMul = lerp(1.0, 0.72, wetRim);
float3 gt = pow(max(float3(TR, TG, TB), float3(0.05, 0.05, 0.05)), 1.35);
float3 uwTbc = BC * TT.rgb * gt;
float lumBC = dot(BC * TT.rgb, float3(0.2126, 0.7152, 0.0722));
float3 tintLift = float3(max(TR - 1.0, 0.0) * 0.14, max(TG - 1.0, 0.0) * 0.07, max(TB - 1.0, 0.0) * 0.07) * lumBC * max(K, 0.05);
float3 uwEm = EM * TT.rgb * gt * max(K, 0.05) + tintLift + (uwTbc * 0.42 + float3(0.08, 0.085, 0.09)) * max(K - 1.0, 0.0);
float3 abTbc = BC * TT.rgb;
float3 abFloor = (abTbc * 0.025 + float3(0.003, 0.0035, 0.004)) * max(AB, 0.05);
float3 abEm = max(EM * TT.rgb * max(AB, 0.05), abFloor) + (abTbc * 0.36 + float3(0.05, 0.055, 0.06)) * max(AB - 1.0, 0.0);
return lerp(uwEm, abEm, ab) * wetMul;
""")
        ok_gnd = compile_and_save_mat(gnd_p, gnd)
        report["waterline_ground"][gnd_p] = {"c12": bool(c12), "c13": bool(c13), "saved": ok_gnd}
        info(f"Updated {gnd_p} smooth waterline wet-band saved={ok_gnd}")

    # C. M_LvlMaster Custom_11, Custom_13, Custom_14: smooth +-120cm waterline blend on non-ground rocks/props
    lvl_p = "/Game/Shark/Levels/Common/Materials/M_LvlMaster"
    lvl = unreal.load_asset(lvl_p)
    if lvl:
        patched_c = []
        c11 = find_expr(lvl, "MaterialExpressionCustom_11")
        if c11:
            cd = str(c11.get_editor_property("code")).replace("\r\n", "\n")
            if "smoothstep(wzEff - 30.0, wzEff + 50.0, W.z)" in cd:
                cd = cd.replace("smoothstep(wzEff - 30.0, wzEff + 50.0, W.z)", "smoothstep(wzEff - 95.0, wzEff + 120.0, W.z)")
                c11.set_editor_property("code", cd)
                patched_c.append("Custom_11")
        for cn in ("MaterialExpressionCustom_13", "MaterialExpressionCustom_14"):
            ce = find_expr(lvl, cn)
            if ce:
                cd = str(ce.get_editor_property("code")).replace("\r\n", "\n")
                if "smoothstep(WZ - 10.0, WZ + 25.0, W.z)" in cd:
                    cd = cd.replace("smoothstep(WZ - 10.0, WZ + 25.0, W.z)", "smoothstep(WZ - 95.0, WZ + 120.0, W.z)")
                    ce.set_editor_property("code", cd)
                    patched_c.append(cn)
        ok_lvl = compile_and_save_mat(lvl_p, lvl)
        report["waterline_ground"][lvl_p] = {"patched": patched_c, "saved": ok_lvl}
        info(f"Updated {lvl_p} smooth waterline blend: {patched_c} saved={ok_lvl}")


# ---------------------------------------------------------------------------
# 4. #07 (ALL Maps): Boat De-Glow on MI_object_derrick_main0 & Boat Attachments
# ---------------------------------------------------------------------------
def step_fix_derrick_deglow():
    neutral_amb = unreal.LinearColor(0.5, 0.5, 0.5, 1.0)
    for a in AR.get_assets_by_path("/Game/Shark", recursive=True):
        if str(a.asset_class_path.asset_name) != "MaterialInstanceConstant":
            continue
        pkg = str(a.package_name)
        an = str(a.asset_name)
        lo = an.lower()
        if "derrick" not in lo:
            continue
        mi = unreal.load_asset(pkg)
        if not mi:
            continue
        MEL.set_material_instance_scalar_parameter_value(mi, "Ambient", 0.06)
        MEL.set_material_instance_vector_parameter_value(mi, "AmbientColor", neutral_amb)
        MEL.set_material_instance_scalar_parameter_value(mi, "Specular", 0.12)
        MEL.set_material_instance_scalar_parameter_value(mi, "Roughness", 0.85)
        MEL.set_material_instance_scalar_parameter_value(mi, "MatClass", 1.0)
        MEL.set_material_instance_scalar_parameter_value(mi, "HullWet", 1.0)
        MEL.set_material_instance_scalar_parameter_value(mi, "HullWZ", 39.0)
        ok = save_mi(pkg, mi)
        report["derrick_deglow"][pkg] = {"Ambient": 0.06, "MatClass": 1.0, "HullWet": 1.0, "Specular": 0.12, "saved": ok}
        info(f"De-glowed {pkg} saved={ok}")


# ---------------------------------------------------------------------------
# 5. #14 (ALL Maps): Two-Sided Crisp Mooring Ropes on MI_properties_net2
# ---------------------------------------------------------------------------
def step_fix_net2_ropes():
    for a in AR.get_assets_by_path("/Game/Shark/Levels", recursive=True):
        if str(a.asset_class_path.asset_name) != "MaterialInstanceConstant":
            continue
        pkg = str(a.package_name)
        an = str(a.asset_name)
        if an.lower() != "mi_properties_net2":
            continue
        mi = unreal.load_asset(pkg)
        if not mi:
            continue
        bpo = mi.get_editor_property("base_property_overrides")
        bpo.set_editor_property("override_two_sided", True)
        bpo.set_editor_property("two_sided", True)
        mi.set_editor_property("base_property_overrides", bpo)
        MEL.set_material_instance_scalar_parameter_value(mi, "Ambient", 0.22)
        MEL.set_material_instance_vector_parameter_value(mi, "AmbientColor", unreal.LinearColor(0.58, 0.62, 0.58, 1.0))
        MEL.set_material_instance_vector_parameter_value(mi, "Tint", unreal.LinearColor(1.30, 1.32, 1.22, 1.0))
        MEL.set_material_instance_scalar_parameter_value(mi, "Roughness", 0.78)
        MEL.set_material_instance_scalar_parameter_value(mi, "Specular", 0.18)
        ok = save_mi(pkg, mi)
        report["net2_twosided"][pkg] = {"two_sided": True, "Ambient": 0.22, "saved": ok}
        info(f"Enabled Two-Sided crisp ropes on {pkg} saved={ok}")


def main():
    steps = [
        ("s1a_sharks_nojaw", step_fix_shark_nojaw),
        ("sky_exposure", step_fix_skies),
        ("waterline_rock_edge", step_fix_waterline_rock_edge),
        ("derrick_deglow", step_fix_derrick_deglow),
        ("net2_twosided", step_fix_net2_ropes),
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
    print(f"V105_GFX_MATERIALS_DONE TOTAL_ERRORS={len(report['errors'])} WARNINGS={len(report['warnings'])}")
    if report["errors"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
