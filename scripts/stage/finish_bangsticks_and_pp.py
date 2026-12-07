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
import unreal, json

eal = unreal.EditorAssetLibrary
mel = unreal.MaterialEditingLibrary
at = unreal.AssetToolsHelpers.get_asset_tools()

LOG = {'weapons': {}, 'pp_day_shafts': 0, 'errors': []}

WEPS = [
    ('bangstick',  '/Game/Shark/Core/Data/DA_W_weapon01_bangstick',  '/Game/Shark/Core/Weapons/SM_W_bangstick_mesh/mesh/Materials/MI_ViewGun'),
    ('bangstick2', '/Game/Shark/Core/Data/DA_W_weapon02_bangstick2', '/Game/Shark/Core/Weapons/SM_W_bangstick2_mesh/mesh/Materials/MI_ViewGun'),
]
for name, da_path, mat_path in WEPS:
    try:
        glb = f'{str(_CR_WORK)}/SharkRemake_SBX_cand75/stage/weapons_smooth/{name}_smooth.glb'
        dest_dir = f'/Game/Shark/ShipTune/Weapons/{name}'
        task = unreal.AssetImportTask()
        task.filename = glb
        task.destination_path = dest_dir
        task.destination_name = f'SM_{name}_smooth'
        task.automated = True
        task.replace_existing = True
        task.save = True
        at.import_asset_tasks([task])

        new_sm = None
        for ap in eal.list_assets(dest_dir, recursive=True, include_folder=False):
            obj = unreal.load_asset(ap)
            if isinstance(obj, unreal.StaticMesh):
                new_sm = obj
                break
        if not new_sm:
            raise RuntimeError(f'No StaticMesh in {dest_dir}')

        mi = unreal.load_asset(mat_path)
        da = unreal.load_asset(da_path)
        new_sm.set_material(0, mi)
        eal.save_loaded_asset(new_sm)
        da.set_editor_property('GunMesh', new_sm)
        eal.save_loaded_asset(da)
        nb = new_sm.get_bounding_box()
        LOG['weapons'][name] = {
            'ok': True,
            'sm': new_sm.get_path_name(),
            'mat': mi.get_path_name(),
            'size': [round(nb.max.x-nb.min.x,1), round(nb.max.y-nb.min.y,1), round(nb.max.z-nb.min.z,1)],
        }
    except Exception as e:
        LOG['weapons'][name] = {'ok': False, 'error': str(e)}
        LOG['errors'].append(f'{name}: {e}')

# Boost volumetric sun shafts + caustics on day-level MI_PP_L_* (M_PP_Water_Stack instances)
NIGHT_LVLS = {'FloridaPlatform', 'PalauReef', 'AustraliaReef', 'Mystery'}
for ap in eal.list_assets('/Game/Shark', recursive=True, include_folder=False):
    bn = ap.rsplit('/', 1)[-1].split('.')[0]
    if bn.startswith('MI_PP_L_'):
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
            LOG['pp_day_shafts'] += 1

out_json = str(_CR_LOGS / 'finish_bangsticks_and_pp.json')
with open(out_json, 'w') as f:
    json.dump(LOG, f, indent=2)
print('FINISH_BANGSTICKS_DONE errors=', len(LOG['errors']), 'pp=', LOG['pp_day_shafts'])
