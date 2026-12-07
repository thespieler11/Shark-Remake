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
import unreal, os, json, traceback

pd = unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()).replace("\\", "/")
if False and "SharkRemake_SBX_cand75/SHIP/SharkRemake" not in pd:
    raise SystemExit("REFUSING: not cand75 SHIP sandbox: " + pd)

EAL = unreal.EditorAssetLibrary
MEL = unreal.MaterialEditingLibrary
AT = unreal.AssetToolsHelpers.get_asset_tools()
OUT = str(_CR_LOGS / 'apply_cand75_sharks.json')
HEAD_N_DIR = str(_CR_PROC / "shark_head_n")

R = {"sharks": {}, "mako_slots": [], "errors": []}

def S6(rig, sub):
    return f"/Game/Shark/Levels/Common/Sharks/{rig}/{rig}/{sub}"

SHARK_SPECS = [
    ("Blue",     "SK_BlueShark_Rig",     S6("SK_BlueShark_Rig",     "MaterialsS6/MI_BLUE_S6_BodyS6Gill"),     S6("SK_BlueShark_Rig",     "MaterialsS6/MI_BLUE_S6_Head"),     S6("SK_BlueShark_Rig",     "MaterialsS6/M_LvlMaster_BluenoJaw_S6"),     [], {}, None),
    ("Bull",     "SK_BullShark_Rig",     S6("SK_BullShark_Rig",     "MaterialsS6/MI_BULL_S6_BodyS6Gill"),     S6("SK_BullShark_Rig",     "MaterialsS6/MI_BULL_S6_Head"),     S6("SK_BullShark_Rig",     "MaterialsS6/M_LvlMaster_BullnoJaw_S6"),     [], {}, None),
    ("Hammer",   "SK_HammerShark_Rig",   S6("SK_HammerShark_Rig",   "MaterialsS6/MI_HAMMER_S6_BodyS6Gill"),   S6("SK_HammerShark_Rig",   "MaterialsS6/MI_HAMMER_S6_Head"),   S6("SK_HammerShark_Rig",   "MaterialsS6/M_LvlMaster_HammernoJaw_S6"),   [], {}, None),
    ("Lemon",    "SK_LemonShark_Rig",    S6("SK_LemonShark_Rig",    "MaterialsS6/MI_LEMON_S6_BodyS6Gill"),    S6("SK_LemonShark_Rig",    "MaterialsS6/MI_LEMON_S6_Head"),    S6("SK_LemonShark_Rig",    "MaterialsS6/M_LvlMaster_LemonnoJaw_S6"),    [], {}, None),
    ("Mako",     "SK_MakoShark_Rig",     S6("SK_MakoShark_Rig",     "MaterialsS6/MI_MAKO_S6_BodyS6Gill"),     S6("SK_MakoShark_Rig",     "MaterialsS6/MI_MAKO_S6_Head"),     S6("SK_MakoShark_Rig",     "MaterialsS6/M_LvlMaster_MakonoJaw_S6"),     [], {}, None),
    ("Mega",     "SK_MegaShark_Rig",     "/Game/Shark/Levels/Common/Materials/MI_shark_mega_main0",           S6("SK_MegaShark_Rig",     "MaterialsS6/MI_MEGA_S6_Head"),     S6("SK_MegaShark_Rig",     "MaterialsS6/M_LvlMaster_MeganoJaw_S6"),     [S6("SK_MegaShark_Rig", "MaterialsS6/MI_MEGA_S6_Head_EyeRim")], {"AlbFloor": 0.07, "AlbMax": 0.56, "AlbDesat": 0.25, "TintDesat": 0.35}, None),
    ("Tiger",    "SK_TigerShark_Rig",    S6("SK_TigerShark_Rig",    "MaterialsS6/MI_TIGER_S6_BodyS6Gill"),    S6("SK_TigerShark_Rig",    "MaterialsS6/MI_TIGER_S6_Head"),    S6("SK_TigerShark_Rig",    "MaterialsS6/M_LvlMaster_TigernoJaw_S6"),    [], {}, None),
    ("White",    "SK_WhiteShark_Rig",    "/Game/Shark/Levels/Common/Materials/MI_shark_white_main0",          S6("SK_WhiteShark_Rig",    "MaterialsS6/MI_WHITE_S6_Head"),    S6("SK_WhiteShark_Rig",    "MaterialsS6/M_LvlMaster_WhitenoJaw_S6"),    [], {}, S6("SK_WhiteShark_Rig", "Textures/T_whiteshark_N24")),
    ("Whitetip", "SK_WhitetipShark_Rig", S6("SK_WhitetipShark_Rig", "MaterialsS6/MI_WHITETIP_S6_BodyS6Gill"), S6("SK_WhitetipShark_Rig", "MaterialsS6/MI_WHITETIP_S6_Head"), S6("SK_WhitetipShark_Rig", "MaterialsS6/M_LvlMaster_WhitetipnoJaw_S6"), [], {"AlbFloor": 0.05, "AlbMax": 0.65, "AlbDesat": 0.15}, None),
]

SHARED_SHARK_PBR = {"Roughness": 0.50, "Specular": 0.42, "Ambient": 0.24, "AmbientBellyK": 0.30}

for sp, rig, body_p, head_p, nojaw_p, extra_heads, extra_sc, body_n_upg in SHARK_SPECS:
    try:
        info = {}
        png_path = os.path.join(HEAD_N_DIR, f"T_{sp}Shark_HeadR_N.png")
        tex_dest_dir = S6(rig, "TexturesS6")
        tex_name = f"T_{sp}Shark_HeadR_N"
        tex_asset_path = f"{tex_dest_dir}/{tex_name}"
        it = unreal.AssetImportTask()
        it.filename = png_path
        it.destination_path = tex_dest_dir
        it.destination_name = tex_name
        it.automated = True
        it.replace_existing = True
        it.save = False
        AT.import_asset_tasks([it])
        ntex = unreal.load_asset(tex_asset_path)
        assert ntex is not None, "failed import " + tex_asset_path
        ntex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP)
        ntex.set_editor_property("srgb", False)
        ntex.set_editor_property("lod_group", unreal.TextureGroup.TEXTUREGROUP_WORLD_NORMAL_MAP)
        EAL.save_loaded_asset(ntex, False)
        info["head_n"] = tex_asset_path

        nojaw_m = unreal.load_asset(nojaw_p)
        body_mi = unreal.load_asset(body_p)
        head_mi = unreal.load_asset(head_p)
        assert nojaw_m is not None, "missing " + nojaw_p
        assert body_mi is not None, "missing " + body_p
        assert head_mi is not None, "missing " + head_p

        MEL.set_material_instance_parent(body_mi, nojaw_m)
        info["body_parent"] = nojaw_m.get_name()
        if body_n_upg:
            bn = unreal.load_asset(body_n_upg)
            assert bn is not None, "missing " + body_n_upg
            MEL.set_material_instance_texture_parameter_value(body_mi, "NormalTex", bn)
            info["body_n_upg"] = bn.get_name()

        sc_all = dict(SHARED_SHARK_PBR)
        sc_all.update(extra_sc)
        targets = [body_mi, head_mi] + [unreal.load_asset(ep) for ep in extra_heads]
        for mi in targets:
            assert mi is not None
            for k, v in sc_all.items():
                MEL.set_material_instance_scalar_parameter_value(mi, k, float(v))
            if mi is not body_mi:
                MEL.set_material_instance_texture_parameter_value(mi, "NormalTex", ntex)
            MEL.update_material_instance(mi)
            EAL.save_loaded_asset(mi, False)

        # Read back head NormalTex + body parent to prove persistence
        h_n = MEL.get_material_instance_texture_parameter_value(head_mi, "NormalTex")
        b_p = body_mi.get_editor_property("parent")
        info["verify"] = {
            "body_parent": b_p.get_name() if b_p else None,
            "head_normal": h_n.get_name() if h_n else None,
            "body_rough": round(float(MEL.get_material_instance_scalar_parameter_value(body_mi, "Roughness")), 3),
            "head_rough": round(float(MEL.get_material_instance_scalar_parameter_value(head_mi, "Roughness")), 3),
            "body_amb": round(float(MEL.get_material_instance_scalar_parameter_value(body_mi, "Ambient")), 3),
        }
        R["sharks"][sp] = info
    except Exception:
        R["sharks"][sp] = {"err": traceback.format_exc()[-500:]}
        R["errors"].append(f"shark {sp}")

# Fix SK_MakoShark_Rig_UB3 material slots with exact doubled paths!
try:
    nsk = unreal.load_asset("/Game/Shark/ShipTune/MakoUB3/SK_MakoShark_Rig_UB3")
    assert nsk is not None
    mako_map = {
        "headr": unreal.load_asset(S6("SK_MakoShark_Rig", "MaterialsS6/MI_MAKO_S6_Head")),
        "mouth": unreal.load_asset(S6("SK_MakoShark_Rig", "MaterialsS6/MI_MAKO_S6_Mouth")),
        "gum":   unreal.load_asset(S6("SK_MakoShark_Rig", "MaterialsS6/MI_MAKO_S6_Gum")),
        "teeth": unreal.load_asset(S6("SK_MakoShark_Rig", "MaterialsS6/MI_MAKO_S6_Teeth")),
        "body":  unreal.load_asset(S6("SK_MakoShark_Rig", "MaterialsS6/MI_MAKO_S6_BodyS6Gill")),
    }
    assert all(v is not None for v in mako_map.values()), "missing mako MI"
    new_mats = []
    for m in list(nsk.get_editor_property("materials")):
        sn = str(m.get_editor_property("material_slot_name"))
        lo = sn.lower()
        mi = mako_map["headr"] if "headr" in lo else mako_map["mouth"] if "mouth" in lo else mako_map["gum"] if "gum" in lo else mako_map["teeth"] if "teeth" in lo else mako_map["body"]
        sm = unreal.SkeletalMaterial(material_interface=mi, material_slot_name=sn)
        try:
            sm.set_editor_property("uv_channel_data", m.get_editor_property("uv_channel_data"))
        except Exception:
            pass
        new_mats.append(sm)
    nsk.set_editor_property("materials", new_mats)
    EAL.save_loaded_asset(nsk, False)
    R["mako_slots"] = [(str(m.get_editor_property("material_slot_name")), m.get_editor_property("material_interface").get_name()) for m in nsk.get_editor_property("materials")]
except Exception:
    R["errors"].append("mako_slots: " + traceback.format_exc()[-500:])

with open(OUT, "w", encoding="utf-8") as f:
    json.dump(R, f, indent=1, default=str)
unreal.log("[cand75_sharks] DONE errors=" + str(len(R["errors"])))
