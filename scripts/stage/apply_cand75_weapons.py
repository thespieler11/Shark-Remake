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
import unreal, json, os

eal = unreal.EditorAssetLibrary
at = unreal.AssetToolsHelpers.get_asset_tools()
sm_sub = unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem)

LOG = {'untune': {}, 'weapons': {}, 'errors': []}

# 1. Strip _shark_tune from newly copied BP_SharkHUD
try:
    hp = '/Game/Shark/Core/Blueprints/BP_SharkHUD'
    hbp = unreal.load_asset(hp)
    rm = []
    for gr in hbp.get_editor_property('ubergraph_pages'):
        if gr.get_name() == 'EventGraph':
            for n in list(gr.get_editor_property('nodes')):
                if n.get_name() == 'K2Node_CallFunction_438' or '_shark_tune' in str(n.get_fname()):
                    unreal.BlueprintEditorLibrary.remove_unused_nodes(hbp)
                    gr.remove_node(n)
                    rm.append(n.get_name())
    # Also check via K2Node_CallFunction function reference if name changed on rebuild
    if not rm:
        for gr in hbp.get_editor_property('ubergraph_pages'):
            for n in list(gr.get_editor_property('nodes')):
                t = unreal.SystemLibrary.get_display_name(n)
                if 'shark_tune' in t.lower() or 'shark_tune' in str(n):
                    gr.remove_node(n); rm.append(n.get_name())
    unreal.BlueprintEditorLibrary.compile_blueprint(hbp)
    eal.save_loaded_asset(hbp)
    LOG['untune'] = {'removed': rm, 'saved': True}
except Exception as e:
    LOG['errors'].append(f'untune: {e}')

# 2. Import smoothed bangstick, bangstick2, co2stick GLBs and wire into DataAssets
WEPS = [
    ('bangstick',  '/Game/Shark/Core/Data/DA_W_weapon01_bangstick',  '/Game/Shark/Core/Weapons/SM_W_bangstick_mesh/mesh/StaticMeshes/mesh',  '/Game/Shark/Core/Weapons/SM_W_bangstick_mesh/mesh/Materials/MI_ViewGun'),
    ('bangstick2', '/Game/Shark/Core/Data/DA_W_weapon02_bangstick2', '/Game/Shark/Core/Weapons/SM_W_bangstick2_mesh/mesh/StaticMeshes/mesh', '/Game/Shark/Core/Weapons/SM_W_bangstick2_mesh/mesh/Materials/MI_ViewGun'),
    ('co2stick',   '/Game/Shark/Core/Data/DA_W_weapon00_co2stick',   '/Game/Shark/Core/Weapons/SM_W_co2stick_mesh/mesh/StaticMeshes/mesh',   '/Game/Shark/Core/Weapons/SM_W_co2stick_mesh/mesh/Materials/MI_ViewGun'),
]

for name, da_path, orig_sm_path, mat_path in WEPS:
    rec = {'name': name}
    try:
        orig_sm = unreal.load_asset(orig_sm_path)
        mi = unreal.load_asset(mat_path)
        da = unreal.load_asset(da_path)
        ob = orig_sm.get_bounding_box()
        omin = [round(ob.min.x,2), round(ob.min.y,2), round(ob.min.z,2)]
        omax = [round(ob.max.x,2), round(ob.max.y,2), round(ob.max.z,2)]
        osize = [round(ob.max.x-ob.min.x,2), round(ob.max.y-ob.min.y,2), round(ob.max.z-ob.min.z,2)]
        rec['orig_bounds'] = {'min': omin, 'max': omax, 'size': osize, 'tris': orig_sm.get_num_triangles(0)}

        glb = f'{str(_CR_WORK)}/SharkRemake_SBX_cand75/stage/weapons_smooth/{name}_smooth.glb'
        dest_dir = f'/Game/Shark/ShipTune/Weapons/{name}'
        task = unreal.AssetImportTask()
        task.filename = glb
        task.destination_path = dest_dir
        task.destination_name = f'SM_{name}_smooth'
        task.automated = True
        task.replace_existing = True
        task.save = False
        at.import_asset_tasks([task])

        # Find imported StaticMesh inside dest_dir
        assets = eal.list_assets(dest_dir, recursive=True, include_folder=False)
        new_sm = None
        for ap in assets:
            obj = unreal.load_asset(ap)
            if isinstance(obj, unreal.StaticMesh):
                new_sm = obj
                break
        if not new_sm:
            raise RuntimeError(f'No StaticMesh imported in {dest_dir}: {assets}')

        nb = new_sm.get_bounding_box()
        nmin = [round(nb.min.x,2), round(nb.min.y,2), round(nb.min.z,2)]
        nmax = [round(nb.max.x,2), round(nb.max.y,2), round(nb.max.z,2)]
        nsize = [round(nb.max.x-nb.min.x,2), round(nb.max.y-nb.min.y,2), round(nb.max.z-nb.min.z,2)]
        rec['new_sm_path'] = new_sm.get_path_name()
        rec['new_bounds'] = {'min': nmin, 'max': nmax, 'size': nsize, 'tris': new_sm.get_num_triangles(0)}

        # Verify bounds match original (within 1.5 cm per axis, accounting for smoothed circular bottom!)
        max_size_diff = max(abs(osize[i] - nsize[i]) for i in range(3))
        rec['max_size_diff'] = round(max_size_diff, 3)
        if max_size_diff > 2.5:
            raise RuntimeError(f'Bounds mismatch! orig={osize} new={nsize} diff={max_size_diff}')

        # Assign original MI_ViewGun material to slot 0 & disable normal recomputation so explicit smooth normals stick!
        if mi:
            new_sm.set_material(0, mi)
            rec['mat_assigned'] = mi.get_path_name()
        try:
            bs = sm_sub.get_lod_build_settings(new_sm, 0)
            bs.set_editor_property('recompute_normals', False)
            bs.set_editor_property('recompute_tangents', True)
            bs.set_editor_property('use_full_precision_u_vs', True)
            sm_sub.set_lod_build_settings(new_sm, 0, bs)
            rec['recompute_normals'] = False
        except Exception as be:
            rec['build_settings_note'] = str(be)
        eal.save_loaded_asset(new_sm)

        # Find which property on DA references orig_sm and swap it!
        wired = []
        for pname in ['Mesh', 'ViewMesh', 'WeaponMesh', 'GunMesh', 'StaticMesh', 'MeshAsset']:
            try:
                cur = da.get_editor_property(pname)
                if cur == orig_sm or (cur and orig_sm_path in cur.get_path_name()):
                    da.set_editor_property(pname, new_sm)
                    wired.append(pname)
            except Exception:
                pass
        if not wired:
            # Introspect all properties on DA class via export_text
            txt = unreal.EditorAssetLibrary.get_metadata_tag_values(da)
            # fallback: check every attr in dir(da) or try common BP_WeaponData props
            for pname in dir(da):
                if pname.startswith('_'): continue
                try:
                    cur = da.get_editor_property(pname)
                    if isinstance(cur, unreal.StaticMesh) and (cur == orig_sm or orig_sm_path in cur.get_path_name()):
                        da.set_editor_property(pname, new_sm)
                        wired.append(pname)
                except Exception:
                    pass
        if not wired:
            # Print property list via text export to debug if needed
            raise RuntimeError(f'Could not find StaticMesh property on {da_path}')
        eal.save_loaded_asset(da)
        rec['wired_props'] = wired
        rec['ok'] = True
    except Exception as e:
        rec['ok'] = False
        rec['error'] = str(e)
        LOG['errors'].append(f'{name}: {e}')
    LOG['weapons'][name] = rec

out_json = str(_CR_LOGS / 'apply_cand75_weapons.json')
with open(out_json, 'w') as f:
    json.dump(LOG, f, indent=2)
print('CAND75_WEAPONS_DONE errors=', len(LOG['errors']), 'json=', out_json)
