"""
Shark! remake - Milestone 1 (Hawaii wreck + blue shark) - Unreal Editor Python script.
PERSONAL USE ONLY: the assets are extracted from Clint's own copy of the 2001 game. Do not share or upload them.

Run inside UE 5.3+ (Edit > Editor Preferences > Python enabled; plugins "Python Editor Script Plugin",
"Interchange" and "glTF Importer" on), with Output Log > Python:
    py "C:/path/to/ue5_milestone1/ue5/import_assets.py"
Optional args:  --src <dir with ue5_export>   --skip-import   --skip-level

What it does
 1. Imports every .glb from ../ue5_export into /Game/Shark/{Characters,Fish,Weapons,Props,Maps} (Interchange glTF).
    glTF is Y-up metres by spec; UE's importer converts to Z-up cm, so import scale stays 1.0.
 2. Builds two master materials (M_ShkMaster opaque, M_ShkMaster_Masked two-sided cutout) and one material instance per
    original .shd shader, using the textures imported from the .glb (names in ue5_export/material_and_anim_map.json),
    and assigns them to the meshes (replacing Interchange's generic glTF materials).
 3. Creates /Game/Shark/Maps/L_HawaiiWreck: terrain, 1,197 props/plants, 58 point lights, PlayerStart,
    shark/fish spawn TargetPoints (tagged), exponential height fog, sky light, a sun with light shafts and an unbound
    underwater PostProcessVolume, from ue5_export/Maps/L_HawaiiWreck_Layout.json.
Re-runnable: existing assets are replaced, the level is rebuilt.
"""
import os, sys, json, math
import unreal

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.normpath(os.path.join(HERE, '..', 'ue5_export'))
args = sys.argv[1:]
if '--src' in args: SRC = args[args.index('--src') + 1]
ROOT = '/Game/Shark'
LEVEL = ROOT + '/Maps/L_HawaiiWreck'
# Layout positions were converted Prism3D(x,y,z) -> UE(x, z, y), matching the glTF importer's axis swap.
# If props come out mirrored/rotated vs. the terrain, flip these two and re-run with --skip-import.
YAW_SIGN = 1.0
MIRROR_Y = False

atools = unreal.AssetToolsHelpers.get_asset_tools()
eal = unreal.EditorAssetLibrary
mel = unreal.MaterialEditingLibrary
log = unreal.log

def ensure_dir(p):
    if not eal.does_directory_exist(p): eal.make_directory(p)

# ---------------------------------------------------------------- 1. import
def import_glbs():
    tasks = []
    for sub in ('Characters', 'Fish', 'Weapons', 'Props', 'Maps'):
        d = os.path.join(SRC, sub)
        if not os.path.isdir(d): continue
        ensure_dir(f'{ROOT}/{sub}')
        for f in sorted(os.listdir(d)):
            if not f.lower().endswith('.glb'): continue
            name = os.path.splitext(f)[0]
            t = unreal.AssetImportTask()
            t.filename = os.path.join(d, f)
            t.destination_path = f'{ROOT}/{sub}/{name}'    # one folder per asset: mesh, skeleton, anim, textures
            t.automated = True; t.replace_existing = True; t.save = True
            tasks.append(t)
    log(f'[shark] importing {len(tasks)} glb files from {SRC}')
    atools.import_asset_tasks(tasks)
    for t in tasks: log(f'[shark]  {os.path.basename(t.filename)} -> {list(t.imported_object_paths)}')

def find_assets(folder, cls_name):
    out = []
    for p in eal.list_assets(folder, recursive=True, include_folder=False):
        d = eal.find_asset_data(p)
        if str(d.asset_class_path.asset_name) == cls_name: out.append(d.get_asset())
    return out

# ---------------------------------------------------------------- 2. materials
def make_master(path, masked):
    if eal.does_asset_exist(path): return eal.load_asset(path)
    pkg, name = path.rsplit('/', 1)
    m = atools.create_asset(name, pkg, unreal.Material, unreal.MaterialFactoryNew())
    if masked:
        m.set_editor_property('blend_mode', unreal.BlendMode.BLEND_MASKED)
        m.set_editor_property('two_sided', True)
        m.set_editor_property('opacity_mask_clip_value', 0.5)
    tex = mel.create_material_expression(m, unreal.MaterialExpressionTextureSampleParameter2D, -600, 0)
    tex.set_editor_property('parameter_name', 'BaseColor')
    tint = mel.create_material_expression(m, unreal.MaterialExpressionVectorParameter, -600, 250)
    tint.set_editor_property('parameter_name', 'Tint'); tint.set_editor_property('default_value', unreal.LinearColor(1, 1, 1, 1))
    mul = mel.create_material_expression(m, unreal.MaterialExpressionMultiply, -300, 0)
    mel.connect_material_expressions(tex, 'RGB', mul, 'A'); mel.connect_material_expressions(tint, '', mul, 'B')
    mel.connect_material_property(mul, '', unreal.MaterialProperty.MP_BASE_COLOR)
    rough = mel.create_material_expression(m, unreal.MaterialExpressionScalarParameter, -300, 200)
    rough.set_editor_property('parameter_name', 'Roughness'); rough.set_editor_property('default_value', 0.85)
    mel.connect_material_property(rough, '', unreal.MaterialProperty.MP_ROUGHNESS)
    spec = mel.create_material_expression(m, unreal.MaterialExpressionScalarParameter, -300, 300)
    spec.set_editor_property('parameter_name', 'Specular'); spec.set_editor_property('default_value', 0.3)
    mel.connect_material_property(spec, '', unreal.MaterialProperty.MP_SPECULAR)
    if masked: mel.connect_material_property(tex, 'A', unreal.MaterialProperty.MP_OPACITY_MASK)
    m.set_editor_property('used_with_skeletal_mesh', True)
    m.set_editor_property('used_with_morph_targets', True)
    m.set_editor_property('used_with_instanced_static_meshes', True)
    mel.recompile_material(m); eal.save_loaded_asset(m)
    return m

def build_materials():
    ensure_dir(ROOT + '/Materials')
    mo = make_master(ROOT + '/Materials/M_ShkMaster', False)
    mm = make_master(ROOT + '/Materials/M_ShkMaster_Masked', True)
    mp = json.load(open(os.path.join(SRC, 'material_and_anim_map.json')))
    # all imported textures by name
    textures = {t.get_name(): t for t in find_assets(ROOT, 'Texture2D')}
    by_mat = {}
    for e in mp['materials']:
        mi_path = f"{ROOT}/Materials/MI_{e['material'][2:]}"
        if e['material'] in by_mat: continue
        tex = textures.get(e['texture']) or next((t for n, t in textures.items() if n.endswith(e['texture'][2:])), None)
        if eal.does_asset_exist(mi_path): mi = eal.load_asset(mi_path)
        else:
            pkg, name = mi_path.rsplit('/', 1)
            mi = atools.create_asset(name, pkg, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
        mel.set_material_instance_parent(mi, mm if e['masked'] else mo)
        if tex: mel.set_material_instance_texture_parameter_value(mi, 'BaseColor', tex)
        else: unreal.log_warning(f"[shark] texture {e['texture']} not found for {e['material']}")
        eal.save_loaded_asset(mi); by_mat[e['material']] = mi
    # assign by slot name (Interchange keeps the glTF material name as slot name)
    for sm in find_assets(ROOT, 'StaticMesh'):
        mats = sm.get_editor_property('static_materials')
        for i, sl in enumerate(mats):
            mi = by_mat.get(str(sl.material_slot_name)) or by_mat.get(sl.material_interface.get_name() if sl.material_interface else '')
            if mi: sm.set_material(i, mi)
        eal.save_loaded_asset(sm)
    for sk in find_assets(ROOT, 'SkeletalMesh'):
        new = []   # array elements are copies in UE Python: rebuild the list and set it back
        for sl in sk.get_editor_property('materials'):
            mi = by_mat.get(str(sl.material_slot_name)) or by_mat.get(sl.material_interface.get_name() if sl.material_interface else '')
            if mi: sl.set_editor_property('material_interface', mi)
            new.append(sl)
        sk.set_editor_property('materials', new); eal.save_loaded_asset(sk)
    log(f'[shark] {len(by_mat)} material instances assigned')

# ---------------------------------------------------------------- 3. level
def mesh_by_name():
    return {m.get_name(): m for m in find_assets(ROOT, 'StaticMesh')}

def ue_loc(l):
    return unreal.Vector(l[0], -l[1] if MIRROR_Y else l[1], l[2])

def _eas():
    return unreal.get_editor_subsystem(unreal.EditorActorSubsystem)

def spawn_obj(obj, loc, rot=None):
    # Actor factories (spawn_actor_from_object) don't spawn inside the -run=pythonscript commandlet,
    # so spawn a StaticMeshActor by class and assign the mesh.
    a = _eas().spawn_actor_from_class(unreal.StaticMeshActor, loc, rot or unreal.Rotator(0, 0, 0))
    if a is None: raise RuntimeError(f'spawn failed for {obj.get_name()}')
    a.static_mesh_component.set_static_mesh(obj)
    a.set_actor_label(obj.get_name())
    return a

def spawn(cls, loc, rot=None, label=None, folder=None):
    a = _eas().spawn_actor_from_class(cls, loc, rot or unreal.Rotator(0, 0, 0))
    if a is None: raise RuntimeError(f'spawn_actor_from_class failed for {cls}')
    if label: a.set_actor_label(label)
    if folder: a.set_folder_path(folder)
    return a

def build_level():
    lay = json.load(open(os.path.join(SRC, 'Maps', 'L_HawaiiWreck_Layout.json')))
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    ensure_dir(ROOT + '/Maps')
    ok = False
    if not eal.does_asset_exist(LEVEL): ok = les.new_level(LEVEL)
    if not ok or not unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world():
        # commandlet fallback: create the World asset, then load it as the editor world
        if not eal.does_asset_exist(LEVEL):
            pkg, name = LEVEL.rsplit('/', 1)
            atools.create_asset(name, pkg, unreal.World, unreal.WorldFactory())
        unreal.EditorLoadingAndSavingUtils.load_map(LEVEL)
        old = _eas().get_all_level_actors()   # rebuild: clear what a previous run placed in OUR map only
        if old: _eas().destroy_actors(old)
    log(f"[shark] editor world: {unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()}")
    meshes = mesh_by_name()
    terrain = meshes.get('SM_HawaiiWreck_Terrain')
    if terrain:
        a = spawn_obj(terrain, unreal.Vector(0, 0, 0))
        a.set_actor_label('Terrain'); a.set_folder_path('World')
        bx = a.get_actor_bounds(False); log(f'[shark] terrain bounds origin={bx[0]} extent={bx[1]}')
    n = 0
    for p in lay['props']:
        m = meshes.get(p['asset'])
        if not m: continue
        rot = unreal.Rotator(roll=p['roll_deg'], pitch=p['pitch_deg'], yaw=YAW_SIGN * p['yaw_deg'])
        a = spawn_obj(m, ue_loc(p['location']), rot)
        a.set_actor_scale3d(unreal.Vector(*p['scale']))
        a.set_folder_path('Props/' + ('Plants' if p['source'] == 'plant_generator' else 'Objects'))
        if p.get('gameplay'): a.tags = [unreal.Name('ResupplyBoat')]
        n += 1
    log(f'[shark] placed {n} props (plants are individual actors; convert to Foliage/HISM later for perf)')
    for i, l in enumerate(lay['lights']):
        a = spawn(unreal.PointLight, ue_loc(l['location']), label=f'Light_{i:02d}', folder='Lights')
        c = a.point_light_component
        c.set_light_color(unreal.LinearColor(*l['color'], 1.0)); c.set_attenuation_radius(l['radius_cm'] * 1.5)
        c.set_intensity(8.0 * l['luminance'] / 255.0); c.set_cast_shadows(False)
    ps = lay['player_start']
    if ps: spawn(unreal.PlayerStart, ue_loc(ps['location']), unreal.Rotator(0, 0, YAW_SIGN * ps['yaw_deg']), 'PlayerStart', 'Gameplay')
    for s in lay['shark_spawns']:
        a = spawn(unreal.TargetPoint, ue_loc(s['location']), unreal.Rotator(0, 0, YAW_SIGN * s['yaw_deg']), 'SharkSpawn_' + s['name'], 'Gameplay')
        a.tags = [unreal.Name('SharkSpawn')]
    for i, h in enumerate(lay['fish_herds']):
        a = spawn(unreal.TargetPoint, ue_loc(h['location']), label=f'FishHerd_{i:02d}', folder='Gameplay/Fish')
        a.tags = [unreal.Name('FishHerd'), unreal.Name(h['species']), unreal.Name(str(h['fish_count'] * h['model_count']))]
    for i, b in enumerate(lay['bigfish']):
        a = spawn(unreal.TargetPoint, ue_loc(b['location']), label=f'BigFish_{i:02d}', folder='Gameplay/Fish')
        a.tags = [unreal.Name('BigFish'), unreal.Name(b['species'])]
    # ---- atmosphere: original water_bell fog_color <0 41 47>, fog_density 2, far_clip 6000
    w = lay.get('water') or {}
    fc = [float(x) / 255.0 for x in str(w.get('fog_color', '0 41 47')).strip('<> ').split()]
    surf_z = w.get('surface_location', [0, 0, 300])[2] + float(w.get('surface_offset', 25))
    sun = spawn(unreal.DirectionalLight, unreal.Vector(0, 0, surf_z + 2000), unreal.Rotator(0, -60, 30), 'Sun', 'Atmosphere')
    dl = sun.light_component
    dl.set_intensity(6.0); dl.set_light_color(unreal.LinearColor(0.75, 0.95, 1.0, 1))
    dl.set_editor_property('enable_light_shaft_bloom', True); dl.set_editor_property('enable_light_shaft_occlusion', True)
    dl.set_editor_property('bloom_scale', 0.4); dl.set_editor_property('bloom_threshold', 0.1)
    dl.set_editor_property('use_inset_shadows_for_movable_objects', False)
    dl.set_editor_property('cast_volumetric_shadow', True)
    spawn(unreal.SkyLight, unreal.Vector(0, 0, surf_z + 1000), label='SkyLight', folder='Atmosphere').light_component.set_intensity(1.5)
    fog = spawn(unreal.ExponentialHeightFog, unreal.Vector(0, 0, surf_z), label='UnderwaterFog', folder='Atmosphere')
    fc_l = unreal.LinearColor(fc[0] + 0.02, fc[1] + 0.02, fc[2] + 0.02, 1)
    f = fog.component
    f.set_editor_property('fog_density', 0.08); f.set_editor_property('fog_height_falloff', 0.001)
    f.set_editor_property('fog_inscattering_luminance', fc_l)
    f.set_editor_property('enable_volumetric_fog', True)
    f.set_editor_property('volumetric_fog_scattering_distribution', 0.6)
    f.set_editor_property('volumetric_fog_albedo', unreal.Color(110, 200, 210, 255))
    f.set_editor_property('volumetric_fog_extinction_scale', 2.0)
    ppv = spawn(unreal.PostProcessVolume, unreal.Vector(0, 0, 0), label='PPV_Underwater', folder='Atmosphere')
    ppv.set_editor_property('unbound', True)
    s = ppv.settings
    for k, v in [('override_white_temp', True), ('white_temp', 9500.0),
                 ('override_scene_color_tint', True), ('scene_color_tint', unreal.LinearColor(0.70, 0.95, 1.0, 1)),
                 ('override_bloom_intensity', True), ('bloom_intensity', 0.9),
                 ('override_vignette_intensity', True), ('vignette_intensity', 0.6),
                 ('override_depth_of_field_focal_distance', True), ('depth_of_field_focal_distance', 1500.0),
                 ('override_auto_exposure_bias', True), ('auto_exposure_bias', 0.5)]:
        try: s.set_editor_property(k, v)
        except Exception as ex: unreal.log_warning(f'[shark] PPV {k}: {ex}')
    ppv.set_editor_property('settings', s)
    # caustics: light function material placeholder on the sun - see SETUP.md (M_Caustics_LF)
    if eal.does_asset_exist(ROOT + '/Materials/M_Caustics_LF'):
        dl.set_editor_property('light_function_material', eal.load_asset(ROOT + '/Materials/M_Caustics_LF'))
    les.save_current_level()
    log(f'[shark] level saved: {LEVEL}')

if __name__ == '__main__':
    with unreal.ScopedSlowTask(3, 'Shark! milestone 1 import') as task:
        task.make_dialog(True)
        task.enter_progress_frame(1, 'Importing glb')
        if '--skip-import' not in args: import_glbs()
        task.enter_progress_frame(1, 'Materials'); build_materials()
        task.enter_progress_frame(1, 'Level')
        if '--skip-level' not in args: build_level()
    log('[shark] done')
