"""
Round 32 Final Delivery Polish — Zero-Flicker Master Materials Script (`r32_zero_flicker_gfx.py`).
EXCLUSIVELY modifies Master Materials (ZERO .umap, ZERO s2_test.py, ZERO caustics_hq.py, ZERO LIVE touches).
100% idempotent.

Fixes all material-side texture & lighting flicker vectors (Bugs 00306, 00307, 00309, 00313, 00303):
  1. M_Caustics_LF (Custom_9): Tighten light-function modulation to silky [0.72..1.32] (zero fallback strobe).
  2. M_PP_Water_Faithful (Custom_0 wpC2): Soften full-screen post-process caustics (denominators >= 0.08,
     pow(abs(cc),8) -> pow(saturate(cc),3.2), slower phase 0.30->0.18, tight clamp [0.88..1.30]) so PP caustics
     never double-strobe onto seabed terrain or flat swimming stingrays/fish!
  3. M_LvlMaster_Ground (Custom_3, Custom_5, Custom_10):
     - Replace implicit-derivative `Texture2DSample(R2, R2Sampler, ...)` after early return `if (M < 0.001)`
       with explicit-mip `Texture2DSampleLevel(..., mipR2)` -> kills triplanar quad-edge texture shimmer on cliffs/rocks!
     - Replace implicit-derivative `Texture2DSample(DN, DNSampler, ...)` after `if (GD <= 0.001)` in Custom_10
       with explicit-mip `Texture2DSampleLevel(..., mipDn)` and smooth relief normal mip floor (`1.0 -> 1.45`) ->
       kills sub-pixel normal-map sparkle on seabed sand & rock!
  4. M_WaterSurface_Faithful (Custom_24): Soften procedural sin^12 twinkle strobe on water underside (`pow(...,4)*0.40`).
  5. Safety assert `used_with_instanced_static_meshes = True` on core HISM surface masters.

Writes JSON report to r32_zero_flicker_gfx_report.json.
"""
# --- Clean-room dynamic path bindings (auto-injected, zero hardcoded user paths) ---
import os as _cr_os
from pathlib import Path as _CRPath
_CR_REPO = _CRPath(_cr_os.environ.get("SHARK_REPO_ROOT", _CRPath(__file__).resolve().parents[3])).resolve()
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

REPORT_PATH = str(_CR_LOGS / 'r32_zero_flicker_gfx_report.json')

MEL = unreal.MaterialEditingLibrary
EAL = unreal.EditorAssetLibrary

report = {
    "materials_patched": {},
    "hism_flag_verified": {},
    "warnings": [],
    "errors": [],
}


def info(msg):
    unreal.log("[R32_GFX] " + msg)


def warn(msg):
    report["warnings"].append(msg)
    unreal.log_warning("[R32_GFX] " + msg)


def err(msg):
    report["errors"].append(msg)
    unreal.log_error("[R32_GFX] " + msg)


def find_expr(mat, name):
    for e in MEL.get_material_expressions(mat):
        if e and e.get_name() == name:
            return e
    return None


def compile_and_save(mpath, mat, meta):
    MEL.recompile_material(mat)
    saved = EAL.save_loaded_asset(mat, only_if_is_dirty=False)
    rec = dict(meta)
    rec["saved"] = bool(saved)
    report["materials_patched"][mpath] = rec
    if not saved:
        err(f"Failed saving {mpath}")
    info(f"Compiled & saved {mpath}: {rec}")


# 1. M_Caustics_LF: Silky, flicker-free fallback LightFunction [0.72..1.32]
def step_caustics_lf():
    mpath = "/Game/Shark/Water/Materials/M_Caustics_LF"
    mat = unreal.load_asset(mpath)
    if not mat:
        raise RuntimeError(f"Missing {mpath}")
    c9 = find_expr(mat, "MaterialExpressionCustom_9")
    if not c9:
        raise RuntimeError("Missing Custom_9 in M_Caustics_LF")
    c9.set_editor_property("code", r"""
// R32 (Zero-Flicker): Silky, flicker-free underwater sunlight caustics LightFunction [0.72..1.32]
float c = min(A.r, B.r);
c = smoothstep(0.10, 0.88, c * 1.25);
float dm = max(SZ - P.z, 0.0) / 100.0;
float caus = min(Str, 1.6) * 0.28 * exp(-dm * 0.06);
float shafts = 0.86 + min(LW, 1.0) * 0.14 * smoothstep(0.18, 0.88, L.r);
if (P.z > SZ + 30.0) return 1.0;
return clamp((max(Base, 0.72) + c * caus) * shafts, 0.72, 1.32) * exp(-Kd * dm);
""")
    compile_and_save(mpath, mat, {"node": "Custom_9", "range": "0.72..1.32"})


# 2. M_PP_Water_Faithful: Soften post-process caustics so they never double-strobe terrain or flat fish!
def step_pp_water_caustics():
    mpath = "/Game/Shark/Water/Materials/M_PP_Water_Faithful"
    mat = unreal.load_asset(mpath)
    if not mat:
        raise RuntimeError(f"Missing {mpath}")
    c0 = find_expr(mat, "MaterialExpressionCustom_0")
    if not c0:
        raise RuntimeError("Missing Custom_0 in M_PP_Water_Faithful")
    code = str(c0.get_editor_property("code")).replace("\r\n", "\n")

    old_ca = (
        "    float caT = t * 0.30 + 23.0;\n"
        "    float2 caQ = (wdw.xy + float2(0.35, 0.2) * (SZ - wdw.z)) / max(CaS, 10.0);\n"
        "    float caV = 0.0;\n"
        "    for (int cL = 0; cL < 2; cL++) {\n"
        "      float2 cp = frac(caQ * (cL == 0 ? 1.0 : 1.618) + (cL == 0 ? 0.0 : 0.37)) * 6.28318 - 250.0;\n"
        "      float2 ci2 = cp; float cc = 1.0;\n"
        "      for (int cn = 0; cn < 5; cn++) {\n"
        "        float tt = caT * (1.0 - (3.5 / float(cn + 1))) * (cL == 0 ? 1.0 : 0.8);\n"
        "        ci2 = cp + float2(cos(tt - ci2.x) + sin(tt + ci2.y), sin(tt - ci2.y) + cos(tt + ci2.x));\n"
        "        float sCa = sin(ci2.x + tt); float cCa = cos(ci2.y + tt);\n"
        "        float sSafe = (abs(sCa) < 1e-4) ? 1e-4 : sCa;\n"
        "        float cSafe = (abs(cCa) < 1e-4) ? 1e-4 : cCa;\n"
        "        cc += 1.0 / max(length(float2(cp.x / (sSafe / 0.005), cp.y / (cSafe / 0.005))), 1e-4);\n"
        "      }\n"
        "      cc /= 5.0; cc = 1.17 - pow(max(cc, 0.0), 1.4);\n"
        "      caV += pow(abs(cc), 8.0) * (cL == 0 ? 0.7 : 0.45);\n"
        "    }\n"
        "    float caP = pow(smoothstep(0.10, 0.55, caV), 1.8);\n"
        "    caP = lerp(caP, 0.3, saturate(caDm / 18.0) * 0.5);\n"
        "    float caKK = saturate(caK * 0.75 * exp(-caDm * 0.06 * CaD)) * caW * under;\n"
        "    float lRaw = dot(C.rgb, float3(0.2126, 0.7152, 0.0722));\n"
        "    C.rgb *= clamp(1.0 + caKK * (caP * CaH - CaF), 1.0 - CaF, CaX);\n"
        "    // R27 (#15): Subtle caustic ripple lift inside shadowed upward-facing seabed so shadows look softly wave-dappled\n"
        "    float shMask = (1.0 - smoothstep(0.015, 0.12, lRaw)) * smoothstep(0.42, 0.85, NW.z);\n"
        "    C.rgb += Sh.rgb * (caP * caKK * shMask * 0.22);"
    )
    new_ca = (
        "    // R32 (Zero-Flicker): Silky, denom-guarded post-process caustics [0.88..1.30] (zero strobe on terrain/stingrays!)\n"
        "    float caT = t * 0.18 + 23.0;\n"
        "    float2 caQ = (wdw.xy + float2(0.35, 0.2) * (SZ - wdw.z)) / max(CaS, 10.0);\n"
        "    float caV = 0.0;\n"
        "    for (int cL = 0; cL < 2; cL++) {\n"
        "      float2 cp = frac(caQ * (cL == 0 ? 1.0 : 1.618) + (cL == 0 ? 0.0 : 0.37)) * 6.28318 - 250.0;\n"
        "      float2 ci2 = cp; float cc = 1.0;\n"
        "      for (int cn = 0; cn < 5; cn++) {\n"
        "        float tt = caT * (1.0 - (3.5 / float(cn + 1))) * (cL == 0 ? 1.0 : 0.8);\n"
        "        ci2 = cp + float2(cos(tt - ci2.x) + sin(tt + ci2.y), sin(tt - ci2.y) + cos(tt + ci2.x));\n"
        "        float sCa = sin(ci2.x + tt); float cCa = cos(ci2.y + tt);\n"
        "        float sSafe = (sCa >= 0.0 ? 1.0 : -1.0) * max(abs(sCa), 0.08);\n"
        "        float cSafe = (cCa >= 0.0 ? 1.0 : -1.0) * max(abs(cCa), 0.08);\n"
        "        cc += 1.0 / max(length(float2(cp.x / (sSafe / 0.005), cp.y / (cSafe / 0.005))), 0.05);\n"
        "      }\n"
        "      cc /= 5.0; cc = 1.17 - pow(max(cc, 0.0), 1.4);\n"
        "      caV += pow(saturate(cc), 3.2) * (cL == 0 ? 0.62 : 0.38);\n"
        "    }\n"
        "    float caP = smoothstep(0.08, 0.68, caV);\n"
        "    caP = lerp(caP, 0.32, saturate(caDm / 16.0) * 0.55);\n"
        "    float caKK = saturate(caK * 0.58 * exp(-caDm * 0.065 * CaD)) * caW * under;\n"
        "    float lRaw = dot(C.rgb, float3(0.2126, 0.7152, 0.0722));\n"
        "    float caLo = max(1.0 - min(CaF, 0.12), 0.88);\n"
        "    float caHi = min(max(CaX, 1.05), 1.30);\n"
        "    C.rgb *= clamp(1.0 + caKK * (caP * min(CaH, 0.85) - min(CaF, 0.10)), caLo, caHi);\n"
        "    float shMask = (1.0 - smoothstep(0.015, 0.12, lRaw)) * smoothstep(0.42, 0.85, NW.z);\n"
        "    C.rgb += Sh.rgb * (caP * caKK * shMask * 0.12);"
    )

    matched = False
    if old_ca in code:
        code = code.replace(old_ca, new_ca)
        matched = True
    elif "// R32 (Zero-Flicker):" in code:
        matched = True
    else:
        raise RuntimeError("Could not match wpC2 caustics block in M_PP_Water_Faithful Custom_0!")

    c0.set_editor_property("code", code)
    compile_and_save(mpath, mat, {"node": "Custom_0", "pp_caustics_tamed": matched})


# 3. M_LvlMaster_Ground: Eliminate implicit-derivative triplanar & normal-map texture shimmer!
def step_ground_explicit_mip():
    mpath = "/Game/Shark/Levels/Common/Materials/M_LvlMaster_Ground"
    mat = unreal.load_asset(mpath)
    if not mat:
        raise RuntimeError(f"Missing {mpath}")

    patched_nodes = []
    # Custom_3 & Custom_5: replace implicit Texture2DSample(R2, ...) after early return with Texture2DSampleLevel(..., mipR2)
    old_r2 = "float3 r2 = Texture2DSample(R2, R2Sampler, W.yz / 420.0).rgb * an.x + Texture2DSample(R2, R2Sampler, W.xz / 420.0).rgb * an.y + Texture2DSample(R2, R2Sampler, W.xy / 420.0 + 0.37).rgb * an.z;"
    new_r2 = (
        "float mipR2 = log2(max(length(W - CP) / 220.0, 1.0)); // R32: explicit mip eliminates divergent triplanar texture shimmer\n"
        "float3 r2 = Texture2DSampleLevel(R2, R2Sampler, W.yz / 420.0, mipR2).rgb * an.x + Texture2DSampleLevel(R2, R2Sampler, W.xz / 420.0, mipR2).rgb * an.y + Texture2DSampleLevel(R2, R2Sampler, W.xy / 420.0 + 0.37, mipR2).rgb * an.z;"
    )
    for cname in ("MaterialExpressionCustom_3", "MaterialExpressionCustom_5"):
        cu = find_expr(mat, cname)
        if not cu:
            raise RuntimeError(f"Missing {cname} in M_LvlMaster_Ground")
        code = str(cu.get_editor_property("code")).replace("\r\n", "\n")
        if old_r2 in code:
            code = code.replace(old_r2, new_r2)
            cu.set_editor_property("code", code)
            patched_nodes.append(cname)
        elif "mipR2" in code:
            patched_nodes.append(cname + "(already)")
        else:
            warn(f"{cname} did not match old_r2 verbatim")

    # Custom_10: replace implicit Texture2DSample(DN, ...) after early return with explicit Texture2DSampleLevel + softer mipv floor
    c10 = find_expr(mat, "MaterialExpressionCustom_10")
    if not c10:
        raise RuntimeError("Missing Custom_10 in M_LvlMaster_Ground")
    code10 = str(c10.get_editor_property("code")).replace("\r\n", "\n")
    old_dn = "float2 dn = (Texture2DSample(DN, DNSampler, u1).rg * 2.0 - 1.0) * 0.6 + (Texture2DSample(DN, DNSampler, u2).rg * 2.0 - 1.0) * 0.4;"
    new_dn = (
        "float mipDn = log2(max(dgd / 150.0, 1.0)); // R32: explicit mip eliminates normal-map quad-edge sparkle\n"
        "float2 dn = (Texture2DSampleLevel(DN, DNSampler, u1, mipDn).rg * 2.0 - 1.0) * 0.6 + (Texture2DSampleLevel(DN, DNSampler, u2, mipDn).rg * 2.0 - 1.0) * 0.4;"
    )
    if old_dn in code10:
        code10 = code10.replace(old_dn, new_dn)
        patched_nodes.append("Custom_10_DN")
    elif "mipDn" in code10:
        patched_nodes.append("Custom_10_DN(already)")
    else:
        warn("Custom_10 did not match old_dn verbatim")

    old_mipv = "float mipv = log2(max(dgd / 125.0, 1.0));"
    new_mipv = "float mipv = log2(max(dgd / 95.0, 1.45)); // R32: softer relief-normal mip kills sub-pixel terrain sparkle"
    if old_mipv in code10:
        code10 = code10.replace(old_mipv, new_mipv)
        patched_nodes.append("Custom_10_mipv")
    elif "dgd / 95.0, 1.45" in code10:
        patched_nodes.append("Custom_10_mipv(already)")

    c10.set_editor_property("code", code10)
    compile_and_save(mpath, mat, {"patched_nodes": patched_nodes})


# 4. M_WaterSurface_Faithful: Soften procedural sin^12 twinkle flashes on underside surface
def step_water_surface_twinkle():
    mpath = "/Game/Shark/Water/Materials/M_WaterSurface_Faithful"
    mat = unreal.load_asset(mpath)
    if not mat:
        raise RuntimeError(f"Missing {mpath}")
    c24 = find_expr(mat, "MaterialExpressionCustom_24")
    if not c24:
        raise RuntimeError("Missing Custom_24 in M_WaterSurface_Faithful")
    code = str(c24.get_editor_property("code")).replace("\r\n", "\n")
    old_sp = "float spark = step(0.93, cell) * gdisc * pow(saturate(sin(T * (2.5 + 4.0 * cell2) + cell * 60.0)), 12.0);"
    new_sp = "float spark = step(0.93, cell) * gdisc * pow(saturate(sin(T * (1.6 + 2.2 * cell2) + cell * 60.0)), 4.0) * 0.40;"
    changed = False
    if old_sp in code:
        code = code.replace(old_sp, new_sp)
        changed = True
    elif "pow(saturate(sin(T * (1.6 + 2.2 * cell2)" in code:
        changed = True
    c24.set_editor_property("code", code)
    compile_and_save(mpath, mat, {"node": "Custom_24", "twinkle_softened": changed})


# 5. Safety assert InstancedStaticMeshes usage flag on core HISM surface masters
def step_verify_hism_flags():
    core_masters = [
        "/Game/Shark/Levels/Common/Materials/M_LvlMaster_Ground",
        "/Game/Shark/Levels/Common/Materials/M_LvlMaster",
        "/Game/Shark/Levels/Common/Materials/M_LvlMaster_Masked",
        "/Game/Shark/Enh9/Corals/M_ReefCoral_Enh9",
    ]
    for mpath in core_masters:
        mat = unreal.load_asset(mpath)
        if not mat:
            continue
        has_ism = bool(mat.get_editor_property("used_with_instanced_static_meshes"))
        if not has_ism:
            mat.set_editor_property("used_with_instanced_static_meshes", True)
            MEL.recompile_material(mat)
            EAL.save_loaded_asset(mat, only_if_is_dirty=False)
            has_ism = True
        report["hism_flag_verified"][mpath] = has_ism


def main():
    steps = [
        ("caustics_lf", step_caustics_lf),
        ("pp_water_caustics", step_pp_water_caustics),
        ("ground_explicit_mip", step_ground_explicit_mip),
        ("water_surface_twinkle", step_water_surface_twinkle),
        ("verify_hism_flags", step_verify_hism_flags),
    ]
    for name, fn in steps:
        try:
            info(f"--- Running step: {name} ---")
            fn()
        except Exception as ex:
            err(f"{name}: {ex}\n{traceback.format_exc()}")

    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    info(f"COMPLETE. Report: {REPORT_PATH} | errors={len(report['errors'])} warnings={len(report['warnings'])}")
    if report["errors"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
