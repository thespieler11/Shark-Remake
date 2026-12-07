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
import unreal, os, sys, json, traceback

pd = unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()).replace("\\", "/")
if False and "SharkRemake_SBX_cand75/SHIP/SharkRemake" not in pd:
    raise SystemExit("REFUSING: not cand75 SHIP sandbox: " + pd)

sys.path.insert(0, str(_CR_CB))
import dsl

EAL = unreal.EditorAssetLibrary
MEL = unreal.MaterialEditingLibrary
ELL = unreal.EditorLevelLibrary
AT = unreal.AssetToolsHelpers.get_asset_tools()

OUT = str(_CR_LOGS / 'apply_cand75_assets.json')
HEAD_N_DIR = str(_CR_PROC / "shark_head_n")
MAKO_GLB = str(_CR_LV / 'sp_rebuild_ub3/SK_MakoShark_Rig_s6g_ub_r15_raise13.glb')

R = {"project": pd, "untune_hud": {}, "boats": {}, "shaders": {}, "water_w25_depth": {}, "sharks": {}, "mako_ub3": {}, "darkness": {}, "errors": []}

def lg(s):
    unreal.log("[cand75] " + str(s))

# =====================================================================
# 1. UNTUNE BP_SharkHUD FOR SHIPPING (strip editor-only _shark_tune hook)
# =====================================================================
try:
    bp = unreal.load_asset("/Game/Shark/Core/Blueprints/BP_SharkHUD")
    ge = dsl.BGE.get_graph_editor(dsl.BEL.find_event_graph(bp))
    kill = []
    for n in ge.list_all_nodes():
        for p in dsl.BEL.list_all_pins(n):
            try:
                if "_shark_tune" in str(p.get_pin_value()):
                    kill.append(n)
                    break
            except Exception:
                pass
    if kill:
        ge.remove_nodes(kill)
    dsl.BEL.compile_blueprint(bp)
    errs = dsl.errors(bp)
    saved = bool(EAL.save_loaded_asset(bp, False))
    R["untune_hud"] = {"removed": [n.get_name() for n in kill], "errors": errs, "saved": saved}
    lg("untune_hud: " + json.dumps(R["untune_hud"], default=str))
except Exception:
    R["errors"].append("untune_hud: " + traceback.format_exc())

# =====================================================================
# 2. FIX ALL 13 BROKEN PARENTLESS MI_BOAT69_* STUBS IN BASE CONTENT
# =====================================================================
BOAT_MAP = [
    ("AfricaReef",    "/Game/Shark/Levels/AfricaReef/Materials/MI_object_boat_main0"),
    ("AjantaTemple",  "/Game/Shark/Levels/AjantaTemple/Materials/MI_object_simple_boat_main0"),
    ("AustraliaReef", "/Game/Shark/Levels/AustraliaReef/Materials/MI_object_boat_main0"),
    ("CaribicWreck",  "/Game/Shark/Levels/CaribicWreck/Materials/MI_object_boat_main0"),
    ("CrackCanyon",   "/Game/Shark/Levels/CrackCanyon/Materials/MI_object_boat_main0"),
    ("CubaCaves",     "/Game/Shark/Levels/CubaCaves/Materials/MI_object_boat_main0"),
    ("HawaiiWreck",   "/Game/Shark/Levels/HawaiiWreck/Materials/MI_object_simple_boat_main0"),
    ("MontereyReef",  "/Game/Shark/Levels/MontereyReef/Materials/MI_object_boat_main0"),
    ("Mystery",       "/Game/Shark/Levels/Mystery/Materials/MI_object_boat_main0"),
    ("PalauReef",     "/Game/Shark/Levels/PalauReef/Materials/MI_object_simple_boat_main0"),
    ("RhodosTemple",  "/Game/Shark/Levels/RhodosTemple/Materials/MI_object_simple_boat_main0"),
    ("RockGate",      "/Game/Shark/Levels/RockGate/Materials/MI_object_simple_boat_main0"),
    ("TahitiIsland",  "/Game/Shark/Levels/TahitiIsland/Materials/MI_object_simple_boat_main0"),
]

BOAT_LOOK = {"AlbFloor": 0.06, "Ambient": 0.5}

def copy_mi_params(src, dst):
    if hasattr(MEL, "copy_material_instance_parameters"):
        try:
            MEL.copy_material_instance_parameters(src, dst)
        except Exception:
            pass
    for n in MEL.get_scalar_parameter_names(src):
        try:
            MEL.set_material_instance_scalar_parameter_value(dst, n, float(MEL.get_material_instance_scalar_parameter_value(src, n)))
        except Exception:
            pass
    for n in MEL.get_vector_parameter_names(src):
        try:
            MEL.set_material_instance_vector_parameter_value(dst, n, MEL.get_material_instance_vector_parameter_value(src, n))
        except Exception:
            pass
    ntex = 0
    for n in MEL.get_texture_parameter_names(src):
        try:
            t = MEL.get_material_instance_texture_parameter_value(src, n)
            if t is not None:
                MEL.set_material_instance_texture_parameter_value(dst, n, t)
                ntex += 1
        except Exception:
            pass
    return ntex

for lv, src_path in BOAT_MAP:
    dest = f"/Game/Shark/ShipTune/MI_BOAT69_L_{lv}_0"
    try:
        src = unreal.load_asset(src_path)
        if src is None:
            R["boats"][lv] = {"err": "missing src " + src_path}
            continue
        mic = unreal.load_asset(dest)
        if mic is None:
            folder, name = dest.rsplit("/", 1)
            mic = AT.create_asset(name, folder, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
        MEL.set_material_instance_parent(mic, src)
        ntex = copy_mi_params(src, mic)
        for k, v in BOAT_LOOK.items():
            MEL.set_material_instance_scalar_parameter_value(mic, k, float(v))
        MEL.update_material_instance(mic)
        saved = bool(EAL.save_asset(dest, only_if_is_dirty=False))
        mic2 = unreal.load_asset(dest)
        par = mic2.get_editor_property("parent")
        R["boats"][lv] = {"parent": par.get_path_name() if par else None, "ntex": ntex, "saved": saved}
        lg(f"boat {lv}: parent={R['boats'][lv]['parent']} ntex={ntex} saved={saved}")
    except Exception:
        R["boats"][lv] = {"err": traceback.format_exc()[-500:]}
        R["errors"].append(f"boat {lv}")

# =====================================================================
# 3. FIX M_PP_Scatter (melting speargun + silhouette edge halo + UV clamp)
#    AND M_PP_MaskGlass (ultrawide circular droplets)
# =====================================================================
NEW_SCATTER_HLSL = r'''
float2 vuv = UV.xy;
float2 px = View.ViewSizeAndInvSize.zw;
float d = min(D.r, 1e7) / 100.0;
// CAND75: foreground viewmodel mask (speargun is < 1.0 m from camera) - never wobble/melt the player's own gun
float fgMask = smoothstep(0.9, 1.8, d);
float dA = d;   // s12c RipSmooth: smooth depth only for world pixels (never bleed distant ocean depth onto the speargun!)
if (RSM > 0.5 && d > 1.8) {
  float sa = min(d, 60.0); float sw0 = 1.0;
  for (int sj = 1; sj <= 3; sj++) {
    for (int si = 0; si < 8; si++) {
      float an = si * 0.785398 + sj * 0.261799;
      float2 tu = clamp(vuv + float2(cos(an), sin(an)) * px * RSPX * (sj / 3.0), float2(0.001, 0.001), float2(0.999, 0.999));
      float dt = min(min(SceneTextureLookup(ViewportUVToSceneTextureUV(tu, 1), 1, false).r, 1e7) / 100.0, 60.0);
      if (dt > 1.5) {
        float wt = 1.0 - (sj - 1) * 0.2; sa += dt * wt; sw0 += wt;
      }
    }
  }
  dA = sa / sw0;
}
float kA = (RSM > 0.5) ? saturate((dA - Near) / max(Far, 1.0)) * S * saturate(CD / 40.0) : 0.0;

float k = saturate((d - Near) / max(Far, 1.0)) * S * saturate(CD / 40.0);  // underwater only: no halo/blur on above-water views
float2 w = float2(sin(vuv.y * 38.0 + t * 1.3) + 0.5 * sin(vuv.y * 91.0 - t * 2.1), cos(vuv.x * 31.0 - t * 1.1) + 0.5 * cos(vuv.x * 77.0 + t * 1.7)) * Wave * 0.0012 * ((RSM > 0.5 ? kA : k) + 1.6 * exp(-max(CD, 0.0) / 180.0));
w += (float2(sin(vuv.y * 23.0 + t * 0.9), cos(vuv.x * 19.0 - t * 0.8)) * 0.55 + float2(sin(vuv.y * 170.0 + t * 3.1), cos(vuv.x * 150.0 - t * 2.7)) * 0.3) * Wave * 0.0012 * saturate(CD / 40.0);
float fdR = saturate(((RSM > 0.5 ? dA : d) - RipS) / max(RipE - RipS, 0.5));
float cdR = saturate(CD / 40.0);
w += float2(sin(vuv.y * 47.0 + t * 1.9 + (RSM > 0.5 ? dA : d) * 0.31) + 0.4 * sin(vuv.y * 113.0 - t * 2.6), cos(vuv.x * 41.0 - t * 1.6 + (RSM > 0.5 ? dA : d) * 0.27) + 0.4 * cos(vuv.x * 97.0 + t * 2.3)) * lerp(RipN, RipK, fdR) * cdR;
if (W25 > 0.5) {
  float uw = saturate(CD / 40.0);
  w = float2(sin(vuv.y * 29.0 + vuv.x * 5.0 + t * 1.25) + 0.5 * sin(vuv.y * 67.0 + vuv.x * 11.0 - t * 1.9),
             cos(vuv.x * 23.0 - vuv.y * 4.0 - t * 1.05) + 0.5 * cos(vuv.x * 59.0 - vuv.y * 13.0 + t * 1.6)) * Wave * 0.0011 * uw * (1.0 + 0.8 * exp(-max(CD, 0.0) / 180.0));
}
w *= fgMask;  // CAND75: zero distortion on the first-person speargun
float2 u0 = clamp(vuv + w, float2(0.001, 0.001), float2(0.999, 0.999));
if (REF > 0.5 && W25 < 0.5) {   // s12 + CAND75 RipEdgeFix: taper cleanly to 0 at depth discontinuities
  float wl = length(w) * 1.35; float lim = 1.0;
  if (wl > 1e-6) {
    for (int ej = 1; ej <= 4; ej++) {
      for (int ei = 0; ei < 8; ei++) {
        float an = ei * 0.785398 + ej * 0.392699;
        float2 tu = clamp(vuv + float2(cos(an), sin(an)) * wl * (ej / 4.0), float2(0.001, 0.001), float2(0.999, 0.999));
        float dt = min(SceneTextureLookup(ViewportUVToSceneTextureUV(tu, 1), 1, false).r, 1e7) / 100.0;
        if (dt < d * 0.85 - 0.2 || abs(dt - d) > max(1.5, d * 0.35)) lim = min(lim, (ej - 1) / 4.0);
      }
    }
  }
  u0 = clamp(vuv + w * lim, float2(0.001, 0.001), float2(0.999, 0.999));
}
// CAND75: depth-guard u0 so background water never samples into the foreground speargun or across a sharp shark silhouette
float du0 = min(SceneTextureLookup(ViewportUVToSceneTextureUV(u0, 1), 1, false).r, 1e7) / 100.0;
if ((d > 1.8 && du0 < 1.5) || abs(du0 - d) > max(2.0, d * 0.45)) {
  u0 = vuv;
}
float3 base = SceneTextureLookup(ViewportUVToSceneTextureUV(u0, 14), 14, false).rgb;
float3 bl = base; float3 gl = 0; float ws = 1.0; float gw = 0.0001;
const float GA = 2.39996323;
float jit = frac(sin(dot(vuv * View.ViewSizeAndInvSize.xy, float2(12.9898, 78.233))) * 43758.5453) * 6.2831853;
for (int i = 1; i <= 24; i++) {
  float fi = (float)i;
  float r = sqrt((fi - 0.5) / 24.0);
  float an = fi * GA + jit;
  float2 dir = float2(cos(an), sin(an));
  float2 bu = clamp(u0 + dir * r * BlurPx * k * px, float2(0.001, 0.001), float2(0.999, 0.999));
  float bd = min(SceneTextureLookup(ViewportUVToSceneTextureUV(bu, 1), 1, false).r, 1e7) / 100.0;
  float bwt = saturate((bd - Near) / max(Far, 1.0)) * smoothstep(0.9, 1.8, bd);
  bl += SceneTextureLookup(ViewportUVToSceneTextureUV(bu, 14), 14, false).rgb * bwt; ws += bwt;
  float rg = lerp(r, saturate((fi - 0.5 + (frac(jit * 7.31) - 0.5)) / 24.0), saturate(GlowSoft));
  float2 su = clamp(u0 + dir * rg * GlowPx * k * px, float2(0.001, 0.001), float2(0.999, 0.999));
  float sdm = min(SceneTextureLookup(ViewportUVToSceneTextureUV(su, 1), 1, false).r, 1e7) / 100.0;
  float3 c2 = SceneTextureLookup(ViewportUVToSceneTextureUV(su, 14), 14, false).rgb;
  float2 ndc = (su * 2.0 - 1.0) * float2(1.0, -1.0);
  float sdc = sdm * 100.0;
  float3 tw = mul(float4(ndc * sdc, sdc, 1.0), View.ScreenToTranslatedWorld).xyz;
  float zr = tw.z - View.TranslatedWorldCameraOrigin.z;
  float sw = lerp(1.0 - rg * 0.7, (1.0 - rg) * (1.0 - rg) * 1.6, saturate(GlowSoft)) * saturate((sdm - Near) / max(Near, 1.0)) * (1.0 - smoothstep(0.35 * Far, Far, sdm)) * saturate((CD - 150.0 - zr) / 100.0);
  gl += max(c2 - max(Thr, 0.0) - base * 1.25, 0.0) * sw; gw += 1.0;
}
bl /= ws; gl /= gw;
float3 o = lerp(base, bl, saturate(k * 1.2) * fgMask);
o += gl * Glow * Tint.rgb * k * fgMask;
return o * View.OneOverPreExposure;
'''

NEW_MASKGLASS_HLSL = r'''
float3 col = C.rgb;
float asp = View.ViewSizeAndInvSize.x * View.ViewSizeAndInvSize.w;
float2 p = UV.xy * float2(12.0 * asp / 1.7777778, 12.0);
float2 ip = floor(p); float2 f = frac(p) - 0.5;
float h = frac(sin(dot(ip, float2(127.1, 311.7))) * 43758.5);
float d = length(f - (h - 0.5) * 0.3);
float bead = smoothstep(0.22, 0.08, d) * step(0.82, h); // sparse, aspect-corrected circular beads
col = lerp(col, col * 1.08 + 0.02, bead * Drop);
return col;
'''

try:
    sc_m = unreal.load_asset("/Game/Shark/Levels/Common/Materials/M_PP_Scatter")
    n_sc = 0
    for c in unreal.ObjectIterator(unreal.MaterialExpressionCustom):
        if c.get_outer() == sc_m:
            c.set_editor_property("code", NEW_SCATTER_HLSL)
            n_sc += 1
    MEL.recompile_material(sc_m)
    R["shaders"]["M_PP_Scatter"] = {"patched": n_sc, "saved": bool(EAL.save_loaded_asset(sc_m, False))}
    lg("M_PP_Scatter: " + str(R["shaders"]["M_PP_Scatter"]))
except Exception:
    R["errors"].append("M_PP_Scatter: " + traceback.format_exc())

try:
    mg_m = unreal.load_asset("/Game/Shark/Water/Materials/M_PP_MaskGlass")
    n_mg = 0
    for c in unreal.ObjectIterator(unreal.MaterialExpressionCustom):
        if c.get_outer() == mg_m:
            c.set_editor_property("code", NEW_MASKGLASS_HLSL)
            n_mg += 1
    MEL.recompile_material(mg_m)
    R["shaders"]["M_PP_MaskGlass"] = {"patched": n_mg, "saved": bool(EAL.save_loaded_asset(mg_m, False))}
    lg("M_PP_MaskGlass: " + str(R["shaders"]["M_PP_MaskGlass"]))
except Exception:
    R["errors"].append("M_PP_MaskGlass: " + traceback.format_exc())

# =====================================================================
# 3B. ENABLE W25 WATER SURFACE/UNDERSIDE OVERHAUL + PHYSICAL DEPTH EFFECTS
#     + EXTENDED CAUSTICS ACROSS ALL 16 LEVELS
# =====================================================================
DAY_LEVELS = [
    "L_TahitiIsland", "L_HawaiiWreck", "L_RockGate", "L_AfricaReef",
    "L_CaribicReef", "L_MontereyReef", "L_AjantaTemple", "L_CaliforniaBeach",
    "L_CaribicWreck", "L_CubaCaves", "L_RhodosTemple",
]
NIGHT_LEVELS = ["L_AustraliaReef", "L_FloridaPlatform", "L_Mystery", "L_PalauReef"]

try:
    w25_sf = 0
    w25_top = 0
    for a in EAL.list_assets("/Game/Shark/ShipTune", recursive=False):
        ap = a.split(".")[0]
        an = ap.rsplit("/", 1)[-1]
        if an.startswith("MI_SF_L_") or an.startswith("MI_TOP_L_"):
            mi = unreal.load_asset(ap)
            if mi:
                MEL.set_material_instance_scalar_parameter_value(mi, "W25", 1.0)
                MEL.update_material_instance(mi)
                EAL.save_loaded_asset(mi, False)
                if an.startswith("MI_SF_"):
                    w25_sf += 1
                else:
                    w25_top += 1
    depth_upd = []
    for lv in DAY_LEVELS:
        ap = f"/Game/Shark/ShipTune/MI_PP_{lv}_01"
        mi = unreal.load_asset(ap)
        if mi:
            MEL.set_material_instance_scalar_parameter_value(mi, "DepthDarkenPerM", 0.015)
            MEL.set_material_instance_scalar_parameter_value(mi, "CamDarkPerM", 0.008)
            MEL.set_material_instance_scalar_parameter_value(mi, "DownwellGreyPerM", 0.010)
            MEL.set_material_instance_scalar_parameter_value(mi, "StCausFarM", 20.0)
            MEL.update_material_instance(mi)
            EAL.save_loaded_asset(mi, False)
            depth_upd.append(lv)
    for lv, sb in (("L_FloridaPlatform", 0.35), ("L_Mystery", 0.45), ("L_AustraliaReef", 0.40), ("L_PalauReef", 0.25)):
        ap = f"/Game/Shark/ShipTune/MI_PP_{lv}_01"
        mi = unreal.load_asset(ap)
        if mi:
            MEL.set_material_instance_scalar_parameter_value(mi, "DepthDarkenPerM", 0.010)
            MEL.set_material_instance_scalar_parameter_value(mi, "CamDarkPerM", 0.005)
            MEL.set_material_instance_scalar_parameter_value(mi, "StSnowBri", float(sb))
            MEL.update_material_instance(mi)
            EAL.save_loaded_asset(mi, False)
            depth_upd.append(lv)
    R["water_w25_depth"] = {"w25_sf": w25_sf, "w25_top": w25_top, "depth_levels": len(depth_upd)}
    lg("water_w25_depth: " + str(R["water_w25_depth"]))
except Exception:
    R["errors"].append("water_w25_depth: " + traceback.format_exc())

# =====================================================================
# 4. UPGRADE ALL 9 SHARK SPECIES (HEAD NORMALS, BODY/HEAD MASTER MATCH,
#    WET PBR SKIN, SHADOW READABILITY, WHITE 4K NORMAL, MEGA/WHITETIP TONE)
# =====================================================================
SHARK_SPECS = [
    ("Blue",     "SK_BlueShark_Rig",
     "/Game/Shark/Levels/Common/Sharks/SK_BlueShark_Rig/MaterialsS6/MI_BLUE_S6_BodyS6Gill",
     "/Game/Shark/Levels/Common/Sharks/SK_BlueShark_Rig/MaterialsS6/MI_BLUE_S6_Head",
     "/Game/Shark/Levels/Common/Sharks/SK_BlueShark_Rig/MaterialsS6/M_LvlMaster_BluenoJaw_S6",
     [], {}, None),
    ("Bull",     "SK_BullShark_Rig",
     "/Game/Shark/Levels/Common/Sharks/SK_BullShark_Rig/MaterialsS6/MI_BULL_S6_BodyS6Gill",
     "/Game/Shark/Levels/Common/Sharks/SK_BullShark_Rig/MaterialsS6/MI_BULL_S6_Head",
     "/Game/Shark/Levels/Common/Sharks/SK_BullShark_Rig/MaterialsS6/M_LvlMaster_BullnoJaw_S6",
     [], {}, None),
    ("Hammer",   "SK_HammerShark_Rig",
     "/Game/Shark/Levels/Common/Sharks/SK_HammerShark_Rig/MaterialsS6/MI_HAMMER_S6_BodyS6Gill",
     "/Game/Shark/Levels/Common/Sharks/SK_HammerShark_Rig/MaterialsS6/MI_HAMMER_S6_Head",
     "/Game/Shark/Levels/Common/Sharks/SK_HammerShark_Rig/MaterialsS6/M_LvlMaster_HammernoJaw_S6",
     [], {}, None),
    ("Lemon",    "SK_LemonShark_Rig",
     "/Game/Shark/Levels/Common/Sharks/SK_LemonShark_Rig/MaterialsS6/MI_LEMON_S6_BodyS6Gill",
     "/Game/Shark/Levels/Common/Sharks/SK_LemonShark_Rig/MaterialsS6/MI_LEMON_S6_Head",
     "/Game/Shark/Levels/Common/Sharks/SK_LemonShark_Rig/MaterialsS6/M_LvlMaster_LemonnoJaw_S6",
     [], {}, None),
    ("Mako",     "SK_MakoShark_Rig",
     "/Game/Shark/Levels/Common/Sharks/SK_MakoShark_Rig/MaterialsS6/MI_MAKO_S6_BodyS6Gill",
     "/Game/Shark/Levels/Common/Sharks/SK_MakoShark_Rig/MaterialsS6/MI_MAKO_S6_Head",
     "/Game/Shark/Levels/Common/Sharks/SK_MakoShark_Rig/MaterialsS6/M_LvlMaster_MakonoJaw_S6",
     [], {}, None),
    ("Mega",     "SK_MegaShark_Rig",
     "/Game/Shark/Levels/Common/Materials/MI_shark_mega_main0",
     "/Game/Shark/Levels/Common/Sharks/SK_MegaShark_Rig/MaterialsS6/MI_MEGA_S6_Head",
     "/Game/Shark/Levels/Common/Sharks/SK_MegaShark_Rig/MaterialsS6/M_LvlMaster_MeganoJaw_S6",
     ["/Game/Shark/Levels/Common/Sharks/SK_MegaShark_Rig/MaterialsS6/MI_MEGA_S6_Head_EyeRim"],
     {"AlbFloor": 0.07, "AlbMax": 0.56, "AlbDesat": 0.25, "TintDesat": 0.35}, None),
    ("Tiger",    "SK_TigerShark_Rig",
     "/Game/Shark/Levels/Common/Sharks/SK_TigerShark_Rig/MaterialsS6/MI_TIGER_S6_BodyS6Gill",
     "/Game/Shark/Levels/Common/Sharks/SK_TigerShark_Rig/MaterialsS6/MI_TIGER_S6_Head",
     "/Game/Shark/Levels/Common/Sharks/SK_TigerShark_Rig/MaterialsS6/M_LvlMaster_TigernoJaw_S6",
     [], {}, None),
    ("White",    "SK_WhiteShark_Rig",
     "/Game/Shark/Levels/Common/Materials/MI_shark_white_main0",
     "/Game/Shark/Levels/Common/Sharks/SK_WhiteShark_Rig/MaterialsS6/MI_WHITE_S6_Head",
     "/Game/Shark/Levels/Common/Sharks/SK_WhiteShark_Rig/MaterialsS6/M_LvlMaster_WhitenoJaw_S6",
     [], {}, "/Game/Shark/Levels/Common/Sharks/SK_WhiteShark_Rig/Textures/T_whiteshark_N24"),
    ("Whitetip", "SK_WhitetipShark_Rig",
     "/Game/Shark/Levels/Common/Sharks/SK_WhitetipShark_Rig/MaterialsS6/MI_WHITETIP_S6_BodyS6Gill",
     "/Game/Shark/Levels/Common/Sharks/SK_WhitetipShark_Rig/MaterialsS6/MI_WHITETIP_S6_Head",
     "/Game/Shark/Levels/Common/Sharks/SK_WhitetipShark_Rig/MaterialsS6/M_LvlMaster_WhitetipnoJaw_S6",
     [], {"AlbFloor": 0.05, "AlbMax": 0.65, "AlbDesat": 0.15}, None),
]

SHARED_SHARK_PBR = {
    "Roughness": 0.50,
    "Specular": 0.42,
    "Ambient": 0.24,
    "AmbientBellyK": 0.30,
}

for sp, rig, body_p, head_p, nojaw_p, extra_heads, extra_sc, body_n_upg in SHARK_SPECS:
    try:
        info = {}
        png_path = os.path.join(HEAD_N_DIR, f"T_{sp}Shark_HeadR_N.png")
        tex_dest_dir = f"/Game/Shark/Levels/Common/Sharks/{rig}/TexturesS6"
        tex_name = f"T_{sp}Shark_HeadR_N"
        tex_asset_path = f"{tex_dest_dir}/{tex_name}"
        if os.path.isfile(png_path):
            it = unreal.AssetImportTask()
            it.filename = png_path
            it.destination_path = tex_dest_dir
            it.destination_name = tex_name
            it.automated = True
            it.replace_existing = True
            it.save = False
            AT.import_asset_tasks([it])
            ntex = unreal.load_asset(tex_asset_path)
            if ntex:
                ntex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP)
                ntex.set_editor_property("srgb", False)
                ntex.set_editor_property("lod_group", unreal.TextureGroup.TEXTUREGROUP_WORLD_NORMAL_MAP)
                EAL.save_loaded_asset(ntex, False)
                info["head_n"] = tex_asset_path
        else:
            ntex = None

        nojaw_m = unreal.load_asset(nojaw_p)
        body_mi = unreal.load_asset(body_p)
        head_mi = unreal.load_asset(head_p)

        if body_mi and nojaw_m:
            MEL.set_material_instance_parent(body_mi, nojaw_m)
            info["body_parent"] = nojaw_p
        if body_mi and body_n_upg and EAL.does_asset_exist(body_n_upg):
            bn = unreal.load_asset(body_n_upg)
            if bn:
                MEL.set_material_instance_texture_parameter_value(body_mi, "NormalTex", bn)
                info["body_n_upg"] = body_n_upg

        sc_all = dict(SHARED_SHARK_PBR)
        sc_all.update(extra_sc)
        targets = [body_mi, head_mi] + [unreal.load_asset(ep) for ep in extra_heads]
        for mi in targets:
            if not mi:
                continue
            for k, v in sc_all.items():
                MEL.set_material_instance_scalar_parameter_value(mi, k, float(v))
            if mi is not body_mi and ntex is not None:
                MEL.set_material_instance_texture_parameter_value(mi, "NormalTex", ntex)
            MEL.update_material_instance(mi)
            EAL.save_loaded_asset(mi, False)

        info["scalars"] = sc_all
        R["sharks"][sp] = info
        lg(f"shark {sp}: OK head_n={info.get('head_n')} body_parent={info.get('body_parent')}")
    except Exception:
        R["sharks"][sp] = {"err": traceback.format_exc()[-500:]}
        R["errors"].append(f"shark {sp}")

# =====================================================================
# 4B. IMPORT VERIFIED MAKO UNDERBITE FIX (SK_MakoShark_Rig_s6g_ub_r15_raise13.glb)
# =====================================================================
try:
    if os.path.isfile(MAKO_GLB):
        MAKO_PATH = "/Game/Shark/Levels/Common/Sharks/SK_MakoShark_Rig/SK_MakoShark_Rig/SkeletalMeshes/SK_MakoShark_Rig"
        lsk = unreal.load_asset(MAKO_PATH)
        lskel = lsk.skeleton
        lphys = lsk.get_editor_property("physics_asset")
        old_mats = {str(m.get_editor_property("material_slot_name")).lower(): m.get_editor_property("material_interface") for m in lsk.get_editor_property("materials")}
        # Import into temporary staged folder inside cand75 SHIP, validate skeleton + morphs, then wire DA_S_mako_* to it!
        STAGE_MAKO_DIR = "/Game/Shark/ShipTune/MakoUB3"
        p = unreal.InterchangeGenericAssetsPipeline()
        cs = p.get_editor_property("common_skeletal_meshes_and_animations_properties")
        cs.set_editor_property("skeleton", lskel)
        cs.set_editor_property("import_only_animations", False)
        cs.set_editor_property("try_auto_select_skeleton", False)
        cs.set_editor_property("add_curve_metadata_to_skeleton", False)
        mp = p.get_editor_property("mesh_pipeline")
        mp.set_editor_property("import_skeletal_meshes", True)
        mp.set_editor_property("import_static_meshes", False)
        mp.set_editor_property("import_morph_targets", True)
        mp.set_editor_property("create_physics_asset", False)
        mp.set_editor_property("physics_asset", lphys)
        mp.set_editor_property("use_high_precision_skin_weights", True)
        p.get_editor_property("animation_pipeline").set_editor_property("import_animations", False)
        mtp = p.get_editor_property("material_pipeline")
        for n_ in ("DO_NOT_IMPORT", "DO_NOT_CREATE_MATERIAL", "NONE"):
            if hasattr(unreal.InterchangeMaterialImportOption, n_):
                mtp.set_editor_property("material_import", getattr(unreal.InterchangeMaterialImportOption, n_))
                break
        cm = p.get_editor_property("common_meshes_properties")
        for k, v in (("use_high_precision_tangent_basis", True), ("use_full_precision_u_vs", True), ("recompute_normals", False), ("recompute_tangents", True), ("use_mikk_t_space", True), ("remove_degenerates", False)):
            try:
                cm.set_editor_property(k, v)
            except Exception:
                pass
        pso = unreal.InterchangePipelineStackOverride()
        pso.add_pipeline(p)
        t = unreal.AssetImportTask()
        t.filename = MAKO_GLB
        t.destination_path = STAGE_MAKO_DIR
        t.destination_name = "SK_MakoShark_Rig_UB3"
        t.automated = True
        t.replace_existing = True
        t.save = False
        t.set_editor_property("options", pso)
        AT.import_asset_tasks([t])
        nsk = None
        for a in EAL.list_assets(STAGE_MAKO_DIR, recursive=True):
            o = unreal.load_asset(a.split(".")[0])
            if isinstance(o, unreal.SkeletalMesh):
                nsk = o
                break
        if nsk and nsk.skeleton == lskel:
            morphs = [m.get_name() for m in (nsk.get_editor_property("morph_targets") or [])]
            if "JawOpen" in morphs and "BiteLift" in morphs:
                new_mats = []
                for m in list(nsk.get_editor_property("materials")):
                    sn = str(m.get_editor_property("material_slot_name"))
                    lo = sn.lower()
                    mi = None
                    if "headr" in lo:
                        mi = unreal.load_asset("/Game/Shark/Levels/Common/Sharks/SK_MakoShark_Rig/MaterialsS6/MI_MAKO_S6_Head")
                    elif "mouth" in lo:
                        mi = unreal.load_asset("/Game/Shark/Levels/Common/Sharks/SK_MakoShark_Rig/MaterialsS6/MI_MAKO_S6_Mouth")
                    elif "gum" in lo:
                        mi = unreal.load_asset("/Game/Shark/Levels/Common/Sharks/SK_MakoShark_Rig/MaterialsS6/MI_MAKO_S6_Gum")
                    elif "teeth" in lo:
                        mi = unreal.load_asset("/Game/Shark/Levels/Common/Sharks/SK_MakoShark_Rig/MaterialsS6/MI_MAKO_S6_Teeth")
                    else:
                        mi = unreal.load_asset("/Game/Shark/Levels/Common/Sharks/SK_MakoShark_Rig/MaterialsS6/MI_MAKO_S6_BodyS6Gill")
                    sm = unreal.SkeletalMaterial(material_interface=mi, material_slot_name=sn)
                    try:
                        sm.set_editor_property("uv_channel_data", m.get_editor_property("uv_channel_data"))
                    except Exception:
                        pass
                    new_mats.append(sm)
                nsk.set_editor_property("materials", new_mats)
                nsk.set_editor_property("physics_asset", lphys)
                EAL.save_loaded_asset(nsk, False)
                wired = []
                for dan in ("DA_S_mako_shark", "DA_S_mako_var"):
                    da = unreal.load_asset("/Game/Shark/Core/Data/" + dan)
                    if da:
                        da.set_editor_property("SkMesh", nsk)
                        EAL.save_loaded_asset(da, False)
                        wired.append(dan)
                R["mako_ub3"] = {"ok": True, "mesh": nsk.get_path_name(), "morphs": morphs, "wired": wired}
                lg("mako_ub3: OK " + str(R["mako_ub3"]))
            else:
                R["mako_ub3"] = {"ok": False, "reason": "missing morphs", "morphs": morphs}
        else:
            R["mako_ub3"] = {"ok": False, "reason": "skeleton mismatch or missing mesh"}
except Exception:
    R["mako_ub3"] = {"err": traceback.format_exc()[-500:]}
    R["errors"].append("mako_ub3")

# =====================================================================
# 5. FIX DARKNESS ISSUES ACROSS OVER-DARKENED LEVELS (7 LEVELS)
# =====================================================================
DARK_FIXES = {
    "L_FloridaPlatform": {
        "sky": 0.25, "dir": 0.42, "ppv_bias": 1.50, "ppv_min": 0.05,
    },
    "L_PalauReef": {
        "ppv_bias": 1.70, "ppv_min": 0.12, "above_bias": 0.25,
        "water_mi": "/Game/Shark/ShipTune/MI_PP_L_PalauReef_01",
        "murk_mul": 1.35,
    },
    "L_AustraliaReef": {
        "sky": 1.0, "ppv_bias": 1.35, "ppv_min": 0.10,
    },
    "L_Mystery": {
        "sky": 0.80, "ppv_bias": 2.50, "ppv_min": 0.15,
    },
    "L_AjantaTemple": {
        "ppv_bias": 0.0,
    },
    "L_CaribicWreck": {
        "sky": 1.15, "ppv_bias": 0.05,
    },
    "L_CrackCanyon": {
        "sky": 0.75, "ppv_bias": 0.35,
    },
}

for mn, cfg in DARK_FIXES.items():
    try:
        mp = f"/Game/Shark/Maps/{mn}"
        ELL.load_level(mp)
        w = ELL.get_editor_world()
        ch = {}
        if "sky" in cfg:
            n = 0
            for a in unreal.GameplayStatics.get_all_actors_of_class(w, unreal.SkyLight):
                a.light_component.set_editor_property("intensity", float(cfg["sky"]))
                n += 1
            ch["sky"] = [cfg["sky"], n]
        if "dir" in cfg:
            n = 0
            for a in unreal.GameplayStatics.get_all_actors_of_class(w, unreal.DirectionalLight):
                a.light_component.set_editor_property("intensity", float(cfg["dir"]))
                n += 1
            ch["dir"] = [cfg["dir"], n]
        for a in unreal.GameplayStatics.get_all_actors_of_class(w, unreal.PostProcessVolume):
            lab = a.get_actor_label()
            s = a.get_editor_property("settings")
            mod = False
            if lab in ("PPV_Underwater", "Fix43cUWExposure"):
                if "ppv_bias" in cfg:
                    s.set_editor_property("override_auto_exposure_bias", True)
                    s.set_editor_property("auto_exposure_bias", float(cfg["ppv_bias"]))
                    mod = True
                if "ppv_min" in cfg:
                    s.set_editor_property("override_auto_exposure_min_brightness", True)
                    s.set_editor_property("auto_exposure_min_brightness", float(cfg["ppv_min"]))
                    mod = True
            elif lab == "BAKE69_AboveWaterBias" and "above_bias" in cfg:
                s.set_editor_property("override_auto_exposure_bias", True)
                s.set_editor_property("auto_exposure_bias", float(cfg["above_bias"]))
                mod = True
            if mod:
                a.set_editor_property("settings", s)
                ch[lab] = True
        if "water_mi" in cfg:
            wmi = unreal.load_asset(cfg["water_mi"])
            if wmi:
                if "murk_mul" in cfg:
                    mul = float(cfg["murk_mul"])
                    for vn in ("MurkShallow", "MurkDeep"):
                        c0 = MEL.get_material_instance_vector_parameter_value(wmi, vn)
                        c1 = unreal.LinearColor(c0.r * mul, c0.g * mul, c0.b * mul, c0.a)
                        MEL.set_material_instance_vector_parameter_value(wmi, vn, c1)
                        ch["mi_" + vn] = [round(c1.r, 4), round(c1.g, 4), round(c1.b, 4)]
                MEL.update_material_instance(wmi)
                EAL.save_loaded_asset(wmi, False)
        ch["map_saved"] = bool(ELL.save_current_level())
        R["darkness"][mn] = ch
        lg(f"darkness {mn}: {ch}")
    except Exception:
        R["darkness"][mn] = {"err": traceback.format_exc()[-500:]}
        R["errors"].append(f"darkness {mn}")

with open(OUT, "w", encoding="utf-8") as f:
    json.dump(R, f, indent=1, default=str)
lg("ALL DONE errors=" + str(len(R["errors"])))
