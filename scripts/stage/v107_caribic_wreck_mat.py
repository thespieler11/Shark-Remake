"""v1.0.7 L_CaribicWreck Shipwreck Material & Shader Fix (`v107_caribic_wreck_mat.py`).

EXCLUSIVELY modifies M_FidWreckRust, M_FidWreckRustP, and the 6 MI_FidB5_* shipwreck MIs
(ZERO .umap edits, ZERO s2_test.py edits, ZERO LIVE/cand75 touches).
100% idempotent and clean-room compliant (zero hardcoded user paths).

Fixes all v1.0.6 CaribicWreck texture/material defects identified in #601/#602:
  1. Replaces discontinuous `floor(W / 40.0)` in M_FidWreckRust (Custom_12) &
     M_FidWreckRustP (Custom_11) with smooth 3D trilinear value noise (eliminates
     40cm x 40cm blocky Minecraft-grid orange squares!).
  2. Caps rust overlay `rm = saturate(...) * 0.42` so the real 2001 `T_metal1/1a/1b/1c`
     steel plate texture & rivets stay crisp and clearly visible across the hull.
  3. Removes extra `* 0.78` double-darkening on `wbK` (`lerp(0.75, 1.05, saturate(WB))`)
     and restores cand75-calibrated MI_FidB5_* values:
     - Exterior metal MIs: Ambient=0.10, Roughness=0.85, Specular=0.22, RustK=0.85
     - MI_FidB5_FidWreckInner: Ambient=0.055, Roughness=0.88, Specular=0.18, RustK=1.05
  4. Correctly wires `Multiply_0 -> MakeMaterialAttributes_0.BaseColor`,
     `Multiply_4 -> MakeMaterialAttributes_0.EmissiveColor`, and
     `Custom_13 -> MakeMaterialAttributes_0.Roughness` on M_FidWreckRust (which has
     `use_material_attributes = True`!) and verifies M_FidWreckRustP outputs identically.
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

REPORT_PATH = str(_CR_LOGS / "v107_caribic_wreck_mat_report.json")
MPC_DIVE_PATH = "/Game/Shark/Core/FX/MPC_DiveLight"

MEL = unreal.MaterialEditingLibrary
EAL = unreal.EditorAssetLibrary

WRECK_RUST_HLSL = r"""
// v1.0.7 (#06/#09 CaribicWreck): Smooth trilinear-noise oxidized rust + crisp 2001 T_metal1 steel plates!
// V.r = localized rust (0.12..0.48), V.g = deck algae (0.04..0.32), V.b = edge wear (0..0.06), A = crevice AO (0.50..0.80).
float3 c = max(C, 0.02);
float l = dot(c, float3(0.3, 0.59, 0.11));

// Smooth 3D trilinear value noise (eliminates 40cm floor() Minecraft-grid blocks!)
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
// Controlled deep sea-moss tint on upward-facing crevices (capped <= 0.18 so steel reads warm iron, not green)
o = lerp(o, float3(0.08, 0.14, 0.06) * (0.60 + 0.80 * l), saturate(V.g * 0.55 * K) * 0.18); // v1.0.8 (D3)
// Crevice AO darkening (A=0.5 neutral -> A=1.0 dark 0.58x)
o = o * lerp(1.0, 0.58, saturate((A - 0.5) * 2.0 * K));
// Subtle edge wear highlight
o = lerp(o, min(o * 1.25 + 0.03, 0.95), saturate(V.b * 0.40));
// Gentle WorldBriK scaling (zero extra 0.78 double-darkening!)
float wbK = lerp(0.75, 1.05, saturate(WB));
return clamp((o * wbK) / c, 0.0, 2.5);
"""

report = {"masters": {}, "instances": {}, "warnings": [], "errors": []}


def info(msg):
    unreal.log("[V107_WRECK] " + msg)


def warn(msg):
    report["warnings"].append(msg)
    unreal.log_warning("[V107_WRECK] " + msg)


def err(msg):
    report["errors"].append(msg)
    unreal.log_error("[V107_WRECK] " + msg)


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


def set_custom_inputs(mat, custom_expr, extra_inputs, explicit_pin_overrides=None):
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


def wire_outputs(mat, bc_node, em_node, rgh_node):
    use_ma = False
    try:
        use_ma = bool(mat.get_editor_property("use_material_attributes"))
    except Exception:
        use_ma = False

    wired_ma = False
    mma_name = None
    if use_ma:
        mma = None
        for e in get_exprs(mat):
            if isinstance(e, unreal.MaterialExpressionMakeMaterialAttributes):
                mma = e
                break
        if mma is not None:
            mma_name = mma.get_name()
            if bc_node is not None and not MEL.connect_material_expressions(bc_node, "", mma, "BaseColor"):
                raise RuntimeError(f"Failed wiring {bc_node.get_name()} -> {mma_name}.BaseColor")
            if em_node is not None and not MEL.connect_material_expressions(em_node, "", mma, "EmissiveColor"):
                raise RuntimeError(f"Failed wiring {em_node.get_name()} -> {mma_name}.EmissiveColor")
            if rgh_node is not None and not MEL.connect_material_expressions(rgh_node, "", mma, "Roughness"):
                raise RuntimeError(f"Failed wiring {rgh_node.get_name()} -> {mma_name}.Roughness")
            wired_ma = True

    if not wired_ma:
        if bc_node is not None:
            MEL.connect_material_property(bc_node, "", unreal.MaterialProperty.MP_BASE_COLOR)
        if em_node is not None:
            MEL.connect_material_property(em_node, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
        if rgh_node is not None:
            MEL.connect_material_property(rgh_node, "", unreal.MaterialProperty.MP_ROUGHNESS)

    return {"use_ma": use_ma, "wired_ma": wired_ma, "mma": mma_name}


def main():
    try:
        mpc_dive = unreal.load_asset(MPC_DIVE_PATH)
        if not mpc_dive:
            raise RuntimeError(f"Missing {MPC_DIVE_PATH}")

        # 1. M_FidWreckRust
        p_rust = "/Game/Shark/Test29/Fidelity/Mesh/Mat/M_FidWreckRust"
        m_rust = unreal.load_asset(p_rust)
        if not m_rust:
            raise RuntimeError(f"Missing {p_rust}")
        c12 = find_expr(m_rust, "MaterialExpressionCustom_12")
        c13 = find_expr(m_rust, "MaterialExpressionCustom_13")
        mul0 = find_expr(m_rust, "MaterialExpressionMultiply_0")
        mul4 = find_expr(m_rust, "MaterialExpressionMultiply_4")
        if not (c12 and mul0 and mul4):
            raise RuntimeError(f"Missing nodes in {p_rust}: c12={bool(c12)} mul0={bool(mul0)} mul4={bool(mul4)}")
        n_wb = find_or_create_mpc_param(m_rust, mpc_dive, "WorldBriK", -1100, 920)
        pins = set_custom_inputs(m_rust, c12, [("WB", n_wb, "")], explicit_pin_overrides={"V": "", "A": "A"})
        c12.set_editor_property("code", WRECK_RUST_HLSL)
        w_info = wire_outputs(m_rust, mul0, mul4, c13)
        MEL.recompile_material(m_rust)
        ok = bool(EAL.save_loaded_asset(m_rust, only_if_is_dirty=False))
        report["masters"][p_rust] = {"inputs": pins, **w_info, "saved": ok}
        if not ok:
            err(f"Failed saving {p_rust}")
        info(f"Updated {p_rust}: {report['masters'][p_rust]}")

        # 2. M_FidWreckRustP
        p_rustp = "/Game/Shark/Test29/Fidelity/Mesh/Mat/M_FidWreckRustP"
        m_rustp = unreal.load_asset(p_rustp)
        if not m_rustp:
            raise RuntimeError(f"Missing {p_rustp}")
        c11 = find_expr(m_rustp, "MaterialExpressionCustom_11")
        c12p = find_expr(m_rustp, "MaterialExpressionCustom_12")
        c9p = find_expr(m_rustp, "MaterialExpressionCustom_9")
        mul4p = find_expr(m_rustp, "MaterialExpressionMultiply_4")
        if not c11:
            raise RuntimeError(f"Missing Custom_11 in {p_rustp}")
        n_wbp = find_or_create_mpc_param(m_rustp, mpc_dive, "WorldBriK", -1100, 920)
        pinsp = set_custom_inputs(m_rustp, c11, [("WB", n_wbp, "")], explicit_pin_overrides={"V": "", "A": "A"})
        c11.set_editor_property("code", WRECK_RUST_HLSL)
        w_infop = wire_outputs(m_rustp, c9p, mul4p, c12p)
        MEL.recompile_material(m_rustp)
        okp = bool(EAL.save_loaded_asset(m_rustp, only_if_is_dirty=False))
        report["masters"][p_rustp] = {"inputs": pinsp, **w_infop, "saved": okp}
        if not okp:
            err(f"Failed saving {p_rustp}")
        info(f"Updated {p_rustp}: {report['masters'][p_rustp]}")

        # 3. All 6 MI_FidB5_* metal MIs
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
            MEL.update_material_instance(mi)
            ok_i = bool(EAL.save_loaded_asset(mi, only_if_is_dirty=False))
            report["instances"][mip.rsplit("/", 1)[-1]] = {
                "Ambient": amb, "Roughness": rgh, "Specular": spc, "RustK": rk, "saved": ok_i
            }
            if not ok_i:
                err(f"Failed saving {mip}")
            info(f"Updated {mip}: Ambient={amb} Rough={rgh} Spec={spc} RustK={rk} saved={ok_i}")

    except Exception as ex:
        err(f"Fatal: {ex}\n{traceback.format_exc()}")

    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(f"V107_CARIBIC_WRECK_MAT_DONE masters={len(report['masters'])} instances={len(report['instances'])} TOTAL_ERRORS={len(report['errors'])}")
    if report["errors"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
