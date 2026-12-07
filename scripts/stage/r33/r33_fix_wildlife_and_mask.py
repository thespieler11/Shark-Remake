"""
Round 33 Final Polish — Wildlife Lighting, Diver Mask Goggles, Bubbles & ViewGun (`r33_fix_wildlife_and_mask.py`).
EXCLUSIVELY modifies Materials / MaterialInstances (ZERO .umap, ZERO s2_test.py, ZERO LIVE touches).
100% idempotent.

Fixes:
  1. Bug 00320 (SK_DiverMask "GOGGLES NOT VISIBLE"):
     - M_object_mask_main0 (frame/skirt/strap): Dark charcoal-slate diving silicone using T_mask UV detail,
       matte rubber (Roughness=0.65, Metallic=0.0, Specular=0.28), subtle readability fill (never washes out white!).
     - M_object_mask_main1 (glass lens): Semi-transparent tinted ocean-glass (BLEND_TRANSLUCENT, two-sided,
       TLM_SURFACE, Roughness=0.08, Fresnel opacity 0.42..0.86, crisp cool-aqua glass rim reflection).
  2. Bug 00321 ("LIGHTING ISSUE ON WILDLIFE"):
     - All Fidelity wildlife masters (/Game/Shark/Test29/Fidelity/ M_bigfish_*, M_smallfish_*, M_FidJelly)
       and Critter masters (/Game/Shark/Critters/ M_CritterOrig, M_CritterJelly, M_Ray, M_Turtle):
       strip stray 'None' pins, wire MPC_DiveLight.WorldBriK & WaterZ + WorldPosition, cut hardcoded neon
       self-emissive fill so wildlife blends naturally into dark water (Hawaii, CrackCanyon) while staying
       crisp in bright sunlit water.
     - Manta / Ray / Stingray / Turtle masters: two_sided=True, Metallic=0.0, Specular=0.16, Roughness=0.78
       to eliminate bright glowing dorsal center vs abruptly dark wingtips!
     - Update MI_Manta, MI_Ray, MI_Ray2, MI_Turtle Ambient (0.28/0.26/0.20 -> 0.06/0.055/0.065) & Rough=0.76.
  3. Bug 00321 Secondary Polish — Glowing Cyan Seabed Bubbles:
     - M_Bubbles & Spooky/M_Bubbles: scale BaseColor & Emissive by pow(WorldBriK, 1.25) * depth so 8ft Hawaii
       bubbles never light up neon cyan under SunBri=6.47.
     - M_SeabedVentBubbles_Enh11: wire WorldBriK attenuation into Custom_1.
  4. Bug 00321 Secondary Polish — M_ViewGun Dark-Water Rim:
     - Calm BaseColor mul (1.35->0.88), Metallic (0.22->0.08), Roughness (0.44->0.62) while preserving
       R30 flashlight wrap/rim and R31 SpearHide mask.

Writes JSON report to r33_fix_wildlife_and_mask_report.json.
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

REPORT_PATH = str(_CR_LOGS / 'r33_fix_wildlife_and_mask_report.json')
MPC_DIVE_PATH = "/Game/Shark/Core/FX/MPC_DiveLight"

MEL = unreal.MaterialEditingLibrary
EAL = unreal.EditorAssetLibrary
AR = unreal.AssetRegistryHelpers.get_asset_registry()

report = {
    "mask_materials": {},
    "wildlife_masters": {},
    "wildlife_mis": {},
    "bubbles": {},
    "viewgun": {},
    "warnings": [],
    "errors": [],
}


def info(msg):
    unreal.log("[R33_GFX] " + msg)


def warn(msg):
    report["warnings"].append(msg)
    unreal.log_warning("[R33_GFX] " + msg)


def err(msg):
    report["errors"].append(msg)
    unreal.log_error("[R33_GFX] " + msg)


def get_exprs(mat):
    return list(MEL.get_material_expressions(mat))


def find_expr(mat, name):
    for e in get_exprs(mat):
        if e and e.get_name() == name:
            return e
    return None


def find_or_create_by_desc(mat, tag, cls, x, y):
    for e in get_exprs(mat):
        if e and str(e.get_editor_property("desc")) == tag:
            return e
    e = MEL.create_material_expression(mat, cls, x, y)
    e.set_editor_property("desc", tag)
    return e


def find_or_create_mpc_param(mat, mpc_asset, param_name, x=-1100, y=500):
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


def set_custom_inputs(mat, custom_expr, extra_inputs, drop_names=("None",)):
    """Preserve all existing real Custom inputs/connections (dropping drop_names) and add/update extra_inputs."""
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
    return kept_names


def save_mat(mat):
    MEL.recompile_material(mat)
    return bool(EAL.save_loaded_asset(mat, only_if_is_dirty=False))


# ---------------------------------------------------------------------------
# 1. Bug 00320: SK_DiverMask High-Contrast Dark Silicone Frame + Tinted Glass
# ---------------------------------------------------------------------------
def step_fix_diver_mask():
    # A. M_object_mask_main0: Dark charcoal-slate diving silicone frame/strap (never washes out white!)
    p0 = "/Game/Shark/Test29/Fidelity/Remains/Mask/M_object_mask_main0"
    m0 = unreal.load_asset(p0)
    t_mask = unreal.load_asset("/Game/Shark/Test29/Fidelity/Remains/Mask/T_mask")
    if not m0:
        raise RuntimeError(f"Missing {p0}")

    MEL.delete_all_material_expressions(m0)
    m0.set_editor_property("blend_mode", unreal.BlendMode.BLEND_OPAQUE)
    m0.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_DEFAULT_LIT)
    m0.set_editor_property("two_sided", True)
    try:
        m0.set_editor_property("used_with_skeletal_mesh", True)
    except Exception:
        pass

    tex_node = MEL.create_material_expression(m0, unreal.MaterialExpressionTextureSampleParameter2D, -720, -100)
    tex_node.set_editor_property("parameter_name", "BaseColorTexture")
    if t_mask:
        tex_node.set_editor_property("texture", t_mask)

    cu_bc = MEL.create_material_expression(m0, unreal.MaterialExpressionCustom, -360, -100)
    cu_bc.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT3)
    cu_bc.set_editor_property("inputs", [])
    set_custom_inputs(m0, cu_bc, [("T", tex_node, "")])
    cu_bc.set_editor_property("code", r"""
// R33 (#00320): Iconic dark charcoal-slate scuba silicone frame & strap with crisp ocean-teal accent contrast!
float lum = dot(T.rgb, float3(0.2126, 0.7152, 0.0722));
float3 darkSilicone = float3(0.022, 0.028, 0.036);
float3 tealTrim     = float3(0.06, 0.24, 0.30);
float detail = smoothstep(0.18, 0.85, lum);
float3 col = lerp(darkSilicone, tealTrim, detail * 0.55);
return col * (0.72 + 0.45 * T.rgb);
""")

    c_met = MEL.create_material_expression(m0, unreal.MaterialExpressionConstant, -360, 100)
    c_met.set_editor_property("r", 0.0)
    c_spec = MEL.create_material_expression(m0, unreal.MaterialExpressionConstant, -360, 180)
    c_spec.set_editor_property("r", 0.28)
    c_rgh = MEL.create_material_expression(m0, unreal.MaterialExpressionConstant, -360, 260)
    c_rgh.set_editor_property("r", 0.64)

    cu_em = MEL.create_material_expression(m0, unreal.MaterialExpressionCustom, -360, 360)
    cu_em.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT3)
    cu_em.set_editor_property("inputs", [])
    n_nw = MEL.create_material_expression(m0, unreal.MaterialExpressionVertexNormalWS, -720, 320)
    n_cv = MEL.create_material_expression(m0, unreal.MaterialExpressionCameraVectorWS, -720, 420)
    set_custom_inputs(m0, cu_em, [("BC", cu_bc, ""), ("NW", n_nw, ""), ("CV", n_cv, "")])
    cu_em.set_editor_property("code", r"""
// Subtle readable rim + low ambient floor so dark goggles silhouette reads clearly without ever washing out!
float rim = pow(saturate(1.0 - abs(dot(normalize(NW), normalize(CV)))), 2.6);
return BC * 0.14 + float3(0.035, 0.10, 0.13) * rim;
""")

    MEL.connect_material_property(cu_bc, "", unreal.MaterialProperty.MP_BASE_COLOR)
    MEL.connect_material_property(c_met, "", unreal.MaterialProperty.MP_METALLIC)
    MEL.connect_material_property(c_spec, "", unreal.MaterialProperty.MP_SPECULAR)
    MEL.connect_material_property(c_rgh, "", unreal.MaterialProperty.MP_ROUGHNESS)
    MEL.connect_material_property(cu_em, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    ok0 = save_mat(m0)
    report["mask_materials"][p0] = {"saved": ok0, "style": "dark_silicone_teal_trim"}
    info(f"Updated {p0} saved={ok0}")

    # B. M_object_mask_main1: Glossy tinted translucent ocean-glass diving lens!
    p1 = "/Game/Shark/Test29/Fidelity/Remains/Mask/M_object_mask_main1"
    m1 = unreal.load_asset(p1)
    t_glass = unreal.load_asset("/Game/Shark/Test29/Fidelity/Remains/Mask/T_glass")
    if not m1:
        raise RuntimeError(f"Missing {p1}")

    MEL.delete_all_material_expressions(m1)
    m1.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    m1.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_DEFAULT_LIT)
    m1.set_editor_property("two_sided", True)
    try:
        m1.set_editor_property("translucency_lighting_mode", unreal.TranslucencyLightingMode.TLM_SURFACE)
    except Exception:
        pass
    try:
        m1.set_editor_property("used_with_skeletal_mesh", True)
    except Exception:
        pass

    n_nw1 = MEL.create_material_expression(m1, unreal.MaterialExpressionVertexNormalWS, -720, 120)
    n_cv1 = MEL.create_material_expression(m1, unreal.MaterialExpressionCameraVectorWS, -720, 220)
    tex_g = MEL.create_material_expression(m1, unreal.MaterialExpressionTextureSampleParameter2D, -720, -120)
    tex_g.set_editor_property("parameter_name", "GlassTexture")
    if t_glass:
        tex_g.set_editor_property("texture", t_glass)

    c_bc1 = MEL.create_material_expression(m1, unreal.MaterialExpressionConstant3Vector, -360, -120)
    c_bc1.set_editor_property("constant", unreal.LinearColor(0.03, 0.14, 0.20, 1.0))
    c_met1 = MEL.create_material_expression(m1, unreal.MaterialExpressionConstant, -360, -20)
    c_met1.set_editor_property("r", 0.05)
    c_spec1 = MEL.create_material_expression(m1, unreal.MaterialExpressionConstant, -360, 60)
    c_spec1.set_editor_property("r", 0.85)
    c_rgh1 = MEL.create_material_expression(m1, unreal.MaterialExpressionConstant, -360, 140)
    c_rgh1.set_editor_property("r", 0.08)

    cu_em1 = MEL.create_material_expression(m1, unreal.MaterialExpressionCustom, -360, 240)
    cu_em1.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT3)
    cu_em1.set_editor_property("inputs", [])
    set_custom_inputs(m1, cu_em1, [("NW", n_nw1, ""), ("CV", n_cv1, ""), ("G", tex_g, "")])
    cu_em1.set_editor_property("code", r"""
// R33 (#00320): Glossy dark-tinted scuba glass lens with cool Fresnel reflection glint!
float ndv = saturate(abs(dot(normalize(NW), normalize(CV))));
float fr = pow(saturate(1.0 - ndv), 2.8);
float glint = pow(saturate(dot(reflect(-normalize(CV), normalize(NW)), normalize(float3(0.3, 0.2, 0.93)))), 24.0);
return float3(0.015, 0.065, 0.095) + float3(0.24, 0.56, 0.72) * (fr * 0.45 + glint * 0.35);
""")

    cu_op1 = MEL.create_material_expression(m1, unreal.MaterialExpressionCustom, -360, 380)
    cu_op1.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT1)
    cu_op1.set_editor_property("inputs", [])
    set_custom_inputs(m1, cu_op1, [("NW", n_nw1, ""), ("CV", n_cv1, "")])
    cu_op1.set_editor_property("code", r"""
float ndv = saturate(abs(dot(normalize(NW), normalize(CV))));
return lerp(0.46, 0.88, pow(saturate(1.0 - ndv), 2.2));
""")

    MEL.connect_material_property(c_bc1, "", unreal.MaterialProperty.MP_BASE_COLOR)
    MEL.connect_material_property(c_met1, "", unreal.MaterialProperty.MP_METALLIC)
    MEL.connect_material_property(c_spec1, "", unreal.MaterialProperty.MP_SPECULAR)
    MEL.connect_material_property(c_rgh1, "", unreal.MaterialProperty.MP_ROUGHNESS)
    MEL.connect_material_property(cu_em1, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    MEL.connect_material_property(cu_op1, "", unreal.MaterialProperty.MP_OPACITY)
    ok1 = save_mat(m1)
    report["mask_materials"][p1] = {"saved": ok1, "style": "translucent_tinted_glass_lens"}
    info(f"Updated {p1} saved={ok1}")


# ---------------------------------------------------------------------------
# 2. Bug 00321: Natural Dark-Water Wildlife Lighting (ALL Fish/Rays/Mantas/Critters)
# ---------------------------------------------------------------------------
def step_fix_wildlife_lighting(mpc_dive):
    # Discover ALL Fidelity wildlife masters + Critter masters dynamically
    target_mats = []
    for a in AR.get_assets_by_path("/Game/Shark/Test29/Fidelity", recursive=True):
        if str(a.asset_class_path.asset_name) != "Material":
            continue
        pkg = str(a.package_name)
        an = str(a.asset_name).lower()
        if an.startswith("m_bigfish_") or an.startswith("m_smallfish_") or an == "m_fidjelly":
            target_mats.append(pkg)
    for cp in (
        "/Game/Shark/Critters/M_CritterOrig",
        "/Game/Shark/Critters/M_CritterJelly",
        "/Game/Shark/Critters/M_Ray",
        "/Game/Shark/Critters/M_Turtle",
    ):
        if EAL.does_asset_exist(cp):
            target_mats.append(cp)

    target_mats = sorted(set(target_mats))
    info(f"Patching {len(target_mats)} wildlife master materials for natural dark-water lighting...")

    ray_like_kw = ("manta", "ray", "turtle", "critterorig")

    for mpath in target_mats:
        mat = unreal.load_asset(mpath)
        if not mat or not isinstance(mat, unreal.Material):
            continue
        low = mpath.lower()
        is_ray_like = any(k in low for k in ray_like_kw)
        is_critter_orig = mpath.endswith("/M_CritterOrig")
        is_jelly = "jelly" in low

        rec = {"emissive_updated": False, "surface_fixed": False}

        # A. Upgrade MP_EMISSIVE_COLOR Custom node with WorldBriK + depth attenuation
        em_node = MEL.get_material_property_input_node(mat, unreal.MaterialProperty.MP_EMISSIVE_COLOR)
        if isinstance(em_node, unreal.MaterialExpressionCustom):
            cur_inputs = [str(c.get_editor_property("input_name")) for c in em_node.get_editor_property("inputs")]
            has_em = "EM" in cur_inputs
            has_bc = "BC" in cur_inputs
            has_k = "K" in cur_inputs
            if has_bc and has_k:
                n_wb = find_or_create_mpc_param(mat, mpc_dive, "WorldBriK", -1100, 620)
                n_wz = find_or_create_mpc_param(mat, mpc_dive, "WaterZ", -1100, 720)
                n_wp = find_or_create_by_desc(mat, "R33_WILD_WP", unreal.MaterialExpressionWorldPosition, -1100, 820)
                pins = set_custom_inputs(
                    mat, em_node,
                    [("WB", n_wb, ""), ("WZ", n_wz, ""), ("W", n_wp, "")],
                    drop_names=("None",),
                )
                if has_em:
                    # Fidelity M_bigfish_*/M_smallfish_* had raw 0.18..0.22 self-emissive fill -> scale by 0.18!
                    # M_CritterOrig uses MI Ambient (which we lower below to ~0.055) -> scale by 0.55!
                    # Jellyfish keep gentle ethereal glow -> scale by 0.42!
                    em_scale = 0.55 if is_critter_orig else (0.42 if is_jelly else 0.18)
                    em_node.set_editor_property("code", f"""
// R33 (#00321): Natural dark-water wildlife lighting (respects WorldBriK, FishBriK & depth; zero neon glow!)
float depM = max(WZ - W.z, 0.0) / 100.0;
float depAtt = lerp(0.24, 1.0, exp(-depM * 0.06));
float wbK = clamp(WB, 0.08, 1.45);
float fk = max(K, 0.05);
float3 emFill = EM * {em_scale:.2f} * pow(wbK, 1.30) * depAtt * fk;
float3 emBoost = BC * max(fk - 1.0, 0.0) * 0.10 * wbK;
return emFill + emBoost;
""")
                else:
                    em_node.set_editor_property("code", r"""
// R33 (#00321): Natural dark-water wildlife boost scaled by WorldBriK & depth
float depM = max(WZ - W.z, 0.0) / 100.0;
float depAtt = lerp(0.24, 1.0, exp(-depM * 0.06));
float wbK = clamp(WB, 0.08, 1.45);
float fk = max(K, 0.05);
return BC * max(fk - 1.0, 0.0) * 0.10 * wbK * depAtt;
""")
                rec["emissive_updated"] = True
                rec["pins"] = pins

        # B. Fix bright-center vs dark-wingtips specular/metallic/two-sided artifact on Rays, Mantas & Turtles!
        if is_ray_like:
            mat.set_editor_property("two_sided", True)
            if not is_critter_orig and mpath not in ("/Game/Shark/Critters/M_Ray", "/Game/Shark/Critters/M_Turtle"):
                c_met = find_or_create_by_desc(mat, "R33_WILD_MET", unreal.MaterialExpressionConstant, -520, 120)
                c_met.set_editor_property("r", 0.0)
                c_spec = find_or_create_by_desc(mat, "R33_WILD_SPEC", unreal.MaterialExpressionConstant, -520, 200)
                c_spec.set_editor_property("r", 0.16)
                c_rgh = find_or_create_by_desc(mat, "R33_WILD_RGH", unreal.MaterialExpressionConstant, -520, 280)
                c_rgh.set_editor_property("r", 0.78)
                MEL.connect_material_property(c_met, "", unreal.MaterialProperty.MP_METALLIC)
                MEL.connect_material_property(c_spec, "", unreal.MaterialProperty.MP_SPECULAR)
                MEL.connect_material_property(c_rgh, "", unreal.MaterialProperty.MP_ROUGHNESS)
                rec["surface_fixed"] = True
            else:
                # M_CritterOrig / M_Ray / M_Turtle: add Specular=0.16 & Metallic=0.0, raise default Rough
                c_met = find_or_create_by_desc(mat, "R33_WILD_MET", unreal.MaterialExpressionConstant, -520, 120)
                c_met.set_editor_property("r", 0.0)
                c_spec = find_or_create_by_desc(mat, "R33_WILD_SPEC", unreal.MaterialExpressionConstant, -520, 200)
                c_spec.set_editor_property("r", 0.16)
                MEL.connect_material_property(c_met, "", unreal.MaterialProperty.MP_METALLIC)
                MEL.connect_material_property(c_spec, "", unreal.MaterialProperty.MP_SPECULAR)
                for e in get_exprs(mat):
                    if isinstance(e, unreal.MaterialExpressionScalarParameter) and str(e.get_editor_property("parameter_name")) == "Rough":
                        e.set_editor_property("default_value", 0.76)
                rec["surface_fixed"] = True

        rec["saved"] = save_mat(mat)
        report["wildlife_masters"][mpath] = rec
        if not rec["saved"]:
            err(f"Failed saving {mpath}")

    # C. Lower MI_Manta, MI_Ray, MI_Ray2, MI_Turtle Ambient & Rough overrides
    mi_targets = {
        "/Game/Shark/Critters/Orig/MI_Manta":  (0.060, 0.76, unreal.LinearColor(0.45, 0.50, 0.54, 1.0)),
        "/Game/Shark/Critters/Orig/MI_Ray":    (0.055, 0.76, unreal.LinearColor(0.46, 0.50, 0.50, 1.0)),
        "/Game/Shark/Critters/Orig/MI_Ray2":   (0.055, 0.76, unreal.LinearColor(0.46, 0.50, 0.50, 1.0)),
        "/Game/Shark/Critters/Orig/MI_Turtle": (0.065, 0.74, unreal.LinearColor(0.50, 0.46, 0.40, 1.0)),
    }
    for mip, (amb, rgh, amb_col) in mi_targets.items():
        mi = unreal.load_asset(mip)
        if not mi:
            warn(f"Missing {mip}")
            continue
        MEL.set_material_instance_scalar_parameter_value(mi, "Ambient", amb)
        MEL.set_material_instance_scalar_parameter_value(mi, "Rough", rgh)
        MEL.set_material_instance_vector_parameter_value(mi, "AmbientColor", amb_col)
        MEL.update_material_instance(mi)
        ok = bool(EAL.save_loaded_asset(mi, only_if_is_dirty=False))
        report["wildlife_mis"][mip] = {"Ambient": amb, "Rough": rgh, "saved": ok}
        info(f"Updated {mip}: Ambient={amb}, Rough={rgh}, saved={ok}")


# ---------------------------------------------------------------------------
# 3. Bug 00321 Secondary Polish: Tone Down Bright Cyan Seabed Bubbles
# ---------------------------------------------------------------------------
def step_fix_bubbles(mpc_dive):
    for mpath, em_cname in (
        ("/Game/Shark/Water/Materials/M_Bubbles", "MaterialExpressionCustom_5"),
        ("/Game/Shark/Spooky/Materials/M_Bubbles", "MaterialExpressionCustom_11"),
    ):
        mat = unreal.load_asset(mpath)
        if not mat:
            continue
        n_wp = find_or_create_by_desc(mat, "R31_BUB_WP", unreal.MaterialExpressionWorldPosition, -900, 320)
        n_wz = find_or_create_mpc_param(mat, mpc_dive, "WaterZ", -900, 420)
        n_wb = find_or_create_mpc_param(mat, mpc_dive, "WorldBriK", -900, 520)

        # Attenuate BaseColor so SunBri=6.47 on L_HawaiiWreck doesn't turn bubbles neon cyan!
        bc_src = MEL.get_material_property_input_node(mat, unreal.MaterialProperty.MP_BASE_COLOR)
        cu_bc = find_or_create_by_desc(mat, "R33_BUB_BC", unreal.MaterialExpressionCustom, -520, -120)
        if bc_src and bc_src != cu_bc:
            cu_bc.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT3)
            cu_bc.set_editor_property("inputs", [])
            set_custom_inputs(mat, cu_bc, [("Col", bc_src, ""), ("W", n_wp, ""), ("WZ", n_wz, ""), ("WB", n_wb, "")])
            MEL.connect_material_property(cu_bc, "", unreal.MaterialProperty.MP_BASE_COLOR)
        cu_bc.set_editor_property("code", r"""
// R33 (#00321): Natural subtle air-bubble albedo scaled by WorldBriK & depth (zero electric-cyan pop!)
float depM = max(WZ - W.z, 0.0) / 100.0;
float depAtt = lerp(0.18, 1.0, exp(-depM * 0.075));
float briK = pow(clamp(WB, 0.10, 1.35), 1.30);
return Col.rgb * 0.24 * depAtt * briK;
""")

        # Also soften Emissive highlights so bubbles look delicate & pearlescent
        cu_em = find_expr(mat, em_cname)
        if cu_em:
            set_custom_inputs(mat, cu_em, [("W", n_wp, ""), ("WZ", n_wz, ""), ("WB", n_wb, "")])
            cu_em.set_editor_property("code", r"""
// R33 (#00321): Subtle pearlescent bubble rim/highlight attenuated by depth & pow(WorldBriK, 1.35)
float r = length(U.xy);
float ring = smoothstep(0.55, 0.92, r) * (1.0 - smoothstep(0.92, 1.0, r));
float hl = 1.0 - smoothstep(0.0, 0.25, length(U.xy - float2(-0.35, 0.35)));
float depM = max(WZ - W.z, 0.0) / 100.0;
float depAtt = max(exp(-depM * 0.080), 0.05);
float briK = pow(clamp(WB, 0.10, 1.40), 1.35);
return (float3(0.04, 0.06, 0.07) * ring + float3(0.16, 0.21, 0.23) * hl) * K * depAtt * briK;
""")

        ok = save_mat(mat)
        report["bubbles"][mpath] = {"saved": ok, "basecolor_and_emissive_tamed": True}
        info(f"Updated {mpath} saved={ok}")

    # M_SeabedVentBubbles_Enh11: add WorldBriK attenuation into Custom_1
    vb_path = "/Game/Shark/Enh9/Corals/M_SeabedVentBubbles_Enh11"
    vb = unreal.load_asset(vb_path)
    if vb:
        c1 = find_expr(vb, "MaterialExpressionCustom_1")
        if c1:
            n_wb = find_or_create_mpc_param(vb, mpc_dive, "WorldBriK", -900, 420)
            set_custom_inputs(vb, c1, [("WB", n_wb, "")])
            code = str(c1.get_editor_property("code")).replace("\r\n", "\n")
            if "R33_WB_ATT" not in code and "return " in code:
                i_ret = code.rfind("return ")
                ret_expr = code[i_ret + 7:].strip().rstrip(";")
                code = code[:i_ret] + f"// R33_WB_ATT (#00321)\nfloat wbAtt33 = 0.55 * pow(clamp(WB, 0.12, 1.30), 1.25);\nreturn ({ret_expr}) * wbAtt33;\n"
                c1.set_editor_property("code", code)
            ok = save_mat(vb)
            report["bubbles"][vb_path] = {"saved": ok, "wb_attenuated": True}
            info(f"Updated {vb_path} saved={ok}")


# ---------------------------------------------------------------------------
# 4. Bug 00321 Secondary Polish: Calm M_ViewGun Dark-Water Metallic Rim
# ---------------------------------------------------------------------------
def step_polish_viewgun():
    vg_path = "/Game/Shark/Core/Weapons/M_ViewGun"
    vg = unreal.load_asset(vg_path)
    if not vg:
        warn(f"Missing {vg_path}")
        return
    c2 = find_expr(vg, "MaterialExpressionConstant_2")  # BaseColor mul (was 1.35)
    c3 = find_expr(vg, "MaterialExpressionConstant_3")  # Metallic (was 0.22)
    c4 = find_expr(vg, "MaterialExpressionConstant_4")  # Roughness (was 0.44)
    if c2:
        c2.set_editor_property("r", 0.88)
    if c3:
        c3.set_editor_property("r", 0.08)
    if c4:
        c4.set_editor_property("r", 0.62)
    ok = save_mat(vg)
    report["viewgun"] = {"base_mul": 0.88, "metallic": 0.08, "roughness": 0.62, "saved": ok}
    info(f"Polished {vg_path} saved={ok}")


def main():
    mpc_dive = unreal.load_asset(MPC_DIVE_PATH)
    if not mpc_dive:
        raise RuntimeError(f"Missing {MPC_DIVE_PATH}")

    steps = [
        ("fix_diver_mask", step_fix_diver_mask, ()),
        ("fix_wildlife_lighting", step_fix_wildlife_lighting, (mpc_dive,)),
        ("fix_bubbles", step_fix_bubbles, (mpc_dive,)),
        ("polish_viewgun", step_polish_viewgun, ()),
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
    if report["errors"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
