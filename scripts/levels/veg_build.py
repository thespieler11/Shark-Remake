# fix37 + fix40 + fix41 + fix42: Vegetation scatter. Copies of the level's own plant/coral/stone props around originals.
# Tagged Veg1 (Dense) / Veg2 (More Dense), hidden by default; BP_SharkHUD:ApplyVeg shows by GfxVeg.
# fix40: line traces often miss in editor (nohit) — fall back to source seabed Z; california_beach densified.
# fix41: IDW seabed-Z fallback; wider XY/Z size variance; Default original scale jitter;
#        mix_meshes pool (coral/rock/anemone/seastar from project) blended into Dense/More Dense.
# fix42: CA coral blend — nest mix among grass (tighter radius), bury bases deeper, assign muted
#        CA-local blend MIs (Tint/Ambient toward seabed murk), natural roll/yaw, contact shadows.
#        Density caps/fog unchanged. California Beach only.
# UnrealEditor ... -ExecutePythonScript="<LOCAL_BUILD_ROOT>/SharkRemake/levels/veg_build.py"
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
import unreal, json, math, random, os, sys, time
D = str(_CR_WORK / 'levels')
sys.path.insert(0, str(_CR_CB)); import mod_registry as MODREG36
sys.path.insert(0, D)
eal = unreal.EditorAssetLibrary; les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem); eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
OUT = []
def L(m): OUT.append(str(m)); unreal.log('[veg] ' + str(m))
CFG = json.load(open(D + '/levels_cfg.json', encoding='utf-8-sig'))
RULES = json.load(open(D + '/vegetation_rules.json', encoding='utf-8-sig'))
REG = MODREG36.load(write_log=False)
RUN = json.load(open(D + '/veg_run.json', encoding='utf-8-sig')) if os.path.isfile(D + '/veg_run.json') else {}
BLEND_MAP = {}
if os.path.isfile(D + '/fix42_blend_mat_map.json'):
    try:
        BLEND_MAP = json.load(open(D + '/fix42_blend_mat_map.json', encoding='utf-8-sig'))
        L('blend mat map %d entries' % len(BLEND_MAP))
    except Exception as ex:
        L('blend mat map load fail %s' % ex)
def rules(key):
    r = dict(RULES['defaults']); r.update(RULES.get('levels', {}).get(key, {}))
    for e in MODREG36.entries(REG, 'vegetation'):
        if e['level'] == key: r.update(e['rules']); L('%s: mod rules %s applied %s' % (key, e['uid'], sorted(e['rules'])))
    return r
IGN = []   # fix46: huge shells (sky spheres etc.) that traces start inside
def hit_down(world, x, y, z0, z1):
    for ch in (unreal.TraceTypeQuery.TRACE_TYPE_QUERY1, unreal.TraceTypeQuery.TRACE_TYPE_QUERY2):
        try:
            h = unreal.SystemLibrary.line_trace_single(world, unreal.Vector(x, y, z0), unreal.Vector(x, y, z1), ch, True, IGN, unreal.DrawDebugTrace.NONE, True)
        except Exception:
            h = None
        if h is None: continue
        try:
            if h.get_editor_property('blocking_hit'):
                return h.get_editor_property('impact_point'), h.get_editor_property('impact_normal')
        except Exception:
            pass
    return None
def seabed_z_idw(x, y, src_locs, k=5):
    if not src_locs:
        return 0.0
    dists = [((p.x - x) * (p.x - x) + (p.y - y) * (p.y - y), p.z) for p in src_locs]
    dists.sort(key=lambda t: t[0])
    near = dists[:min(k, len(dists))]
    if near[0][0] < 1.0:
        return near[0][1]
    wsum = 0.0; zsum = 0.0
    for d2, z in near:
        w = 1.0 / max(d2, 1.0)
        wsum += w; zsum += w * z
    return zsum / wsum
def rand_scale(rnd, xy_range, z_range, base, xy_clamp=(0.35, 2.2), z_clamp=(0.30, 2.8)):
    sxy = rnd.uniform(*xy_range)
    sz = rnd.uniform(*z_range)
    x = max(xy_clamp[0], min(xy_clamp[1], abs(base.x * sxy)))
    y = max(xy_clamp[0], min(xy_clamp[1], abs(base.y * sxy)))
    z = max(z_clamp[0], min(z_clamp[1], abs(base.z * sz)))
    return unreal.Vector(x, y, z)
def jitter_defaults(src, r, rnd, key):
    jxy = r.get('default_scale_jitter')
    jz = r.get('default_scale_z_jitter', jxy)
    if not jxy:
        return 0
    n = 0
    for a in src:
        tags = [str(t) for t in a.tags]
        if 'VegScaleJittered' in tags:
            continue
        sc = a.get_actor_scale3d()
        sxy = rnd.uniform(*jxy); sz = rnd.uniform(*jz)
        a.set_actor_scale3d(unreal.Vector(max(0.35,min(2.2,abs(sc.x*sxy))), max(0.35,min(2.2,abs(sc.y*sxy))), max(0.30,min(2.8,abs(sc.z*sz)))))
        a.tags = list(a.tags) + [unreal.Name('VegScaleJittered')]
        n += 1
    L('%s: default scale jittered %d originals' % (key, n))
    return n
def load_mix(r):
    meshes = []
    for path in r.get('mix_meshes') or []:
        m = eal.load_asset(path)
        if m is None:
            L('mix MISS %s' % path); continue
        meshes.append(m)
    L('mix loaded %d / %d weight=%.2f' % (len(meshes), len(r.get('mix_meshes') or []), float(r.get('mix_weight') or 0)))
    return meshes
def is_rigid_mix(name):
    n = name.lower()
    return any(k in n for k in ('flowerstone', 'shell', 'echinus', 'seastar', 'star', 'stone', 'rock'))
def is_grass_src(a):
    sm = a.static_mesh_component.static_mesh
    if sm is None: return False
    n = sm.get_name().lower()
    return any(k in n for k in ('grass', 'weed', 'kelp', 'plant', 'bush'))
def blend_mi_for(sm_name):
    path = BLEND_MAP.get(sm_name)
    if not path: return None
    if not eal.does_asset_exist(path):
        L('blend MI miss %s' % path); return None
    return eal.load_asset(path)
# fix44b: rule-driven CustomStencil for vegetation fog (see vegetation_rules.json fog_stencil*)
def fog_stencil_value(key, r):
    v = int(r.get('fog_stencil', 0) or 0)
    if not v: return 0
    try:
        import fog_pass as _fp
        if key in _fp.NIGHT and not r.get('fog_stencil_night', False): return 0
    except Exception: pass
    return v
def fog_stencil_match(name, r):
    n = name.lower()
    return any(x in n for x in r.get('fog_stencil_include', [])) and not any(x in n for x in r.get('fog_stencil_exclude', []))
def fog_stencil_comp(mc, name, r, val=None):
    val = r.get('_fog_stencil_val', 0) if val is None else val
    if val and fog_stencil_match(name, r):
        mc.set_editor_property('render_custom_depth', True); mc.set_editor_property('custom_depth_stencil_value', val); return True
    return False
def tag_fog_stencil(key, r):
    val = fog_stencil_value(key, r); r['_fog_stencil_val'] = val; cc = {}
    if not val: L('%s: fog stencil off' % key); return cc
    for a in eas.get_all_level_actors():
        if not isinstance(a, unreal.StaticMeshActor): continue
        sm = a.static_mesh_component.static_mesh
        if sm and fog_stencil_comp(a.static_mesh_component, sm.get_name(), r, val): cc[sm.get_name()] = cc.get(sm.get_name(), 0) + 1
    L('%s: fog stencil %d on %d actors %s' % (key, val, sum(cc.values()), cc)); return cc
def build(key):
    c = CFG[key]; N = c['Name']; mp = '/Game/Shark/Maps/L_' + N
    les.load_level(mp); world = unreal.EditorLevelLibrary.get_editor_world()
    r = rules(key); rnd = random.Random(hash(key) & 0xffff)
    r['_fog_stencil_val'] = fog_stencil_value(key, r)
    if RUN.get('tag_only'):
        cc = tag_fog_stencil(key, r); les.save_current_level(); return {'fog_stencil': r['_fog_stencil_val'], 'tagged': sum(cc.values())}
    acts = eas.get_all_level_actors()
    old = [a for a in acts if any(str(t) in ('Veg1', 'Veg2') for t in a.tags)]
    for a in old: eas.destroy_actor(a)
    acts = [a for a in eas.get_all_level_actors()]
    inc = [s.lower() for s in r['include']]; exc = [s.lower() for s in r['exclude']]
    pref = '/Game/Shark/Levels/%s/Props/' % N
    src = []
    for a in acts:
        if not isinstance(a, unreal.StaticMeshActor): continue
        sm = a.static_mesh_component.static_mesh
        if sm is None: continue
        p = sm.get_path_name(); n = sm.get_name().lower()
        if not p.startswith(pref) and p.split('.')[0] not in r['extra_meshes']: continue
        if any(x in n for x in exc) or not any(x in n for x in inc): continue
        src.append(a)
    gm = world.get_world_settings().get_editor_property('default_game_mode')
    SZ = unreal.get_default_object(gm).get_editor_property('WaterSurfaceZ') if gm else 0.0
    ko = [(a.get_actor_location(), r['keep_out_player_start_cm']) for a in acts if isinstance(a, unreal.PlayerStart)]
    ko += [(a.get_actor_location(), r['keep_out_shark_spawn_cm']) for a in acts if any(str(t) == 'SharkSpawn' for t in a.tags)]
    ko += [(a.get_actor_location(), r['keep_out_boat_cm']) for a in acts if 'boat' in a.get_class().get_name().lower()]
    ms = math.cos(math.radians(r['max_slope_deg']))
    mix = load_mix(r); mix_w = float(r.get('mix_weight') or 0.0)
    mix_xy = r.get('mix_scale', r.get('scale', [0.8, 1.2]))
    mix_z = r.get('mix_scale_z', r.get('scale_z', mix_xy))
    mix_tilt = float(r.get('mix_tilt_deg') or 0.0)
    mix_rad = r.get('mix_radius_cm')  # tighter nest among grass; None = use radius_cm
    mix_sink = float(r.get('mix_sink_cm', r.get('sink_cm', 4.0)))
    mix_sink_rigid = float(r.get('mix_sink_rigid_cm', mix_sink * 0.7))
    grass_src = [a for a in src if is_grass_src(a)] or src
    info = {'level': key, 'sources': len(src), 'grass_sources': len(grass_src),
            'meshes': sorted({a.static_mesh_component.static_mesh.get_name() for a in src}),
            'surface_z': SZ, 'mix': [m.get_name() for m in mix], 'mix_weight': mix_w,
            'blend_map': list(BLEND_MAP.keys())}
    if not src: L('%s: no matching props - nothing scattered' % key); info.update(tier1=0, tier2=0); return info
    info['default_jitter'] = jitter_defaults(src, r, rnd, key)
    src_locs = [a.get_actor_location() for a in src]
    grass_locs = [a.get_actor_location() for a in grass_src]
    stats = {'tries': 0, 'nohit': 0, 'fallback_z': 0, 'depth': 0, 'slope': 0, 'keepout': 0,
             'mix_used': 0, 'local_used': 0, 'blend_mi': 0, 'open_sand_reject': 0}
    xy_range = r.get('scale', [0.8, 1.2]); z_range = r.get('scale_z', xy_range)
    def near_grass_count(x, y, rad=380.0):
        r2 = rad * rad; n = 0
        for p in grass_locs:
            dx = p.x - x; dy = p.y - y
            if dx * dx + dy * dy < r2:
                n += 1
                if n >= 3: return n
        return n
    def place(n, tag, folder):
        made = 0; tries = 0
        while made < n and tries < n * 16:
            tries += 1; stats['tries'] += 1
            use_mix = bool(mix) and rnd.random() < mix_w
            # nest mix among grass clumps: pick grass source + tighter radius
            if use_mix:
                s = rnd.choice(grass_src)
                rad_lo, rad_hi = (mix_rad if mix_rad else r['radius_cm'])
            else:
                s = rnd.choice(src)
                rad_lo, rad_hi = r['radius_cm']
            sl = s.get_actor_location()
            ang = rnd.uniform(0, 2 * math.pi); rad = rnd.uniform(rad_lo, rad_hi)
            x = sl.x + math.cos(ang) * rad; y = sl.y + math.sin(ang) * rad
            # reject mix sitting alone on open sand (hard silhouette)
            if use_mix and near_grass_count(x, y, 420.0) < 2:
                stats['open_sand_reject'] += 1
                continue
            h = hit_down(world, x, y, sl.z + 500.0, sl.z - 1200.0)
            if h is None:
                stats['nohit'] += 1; stats['fallback_z'] += 1
                z = seabed_z_idw(x, y, src_locs)
                ip = unreal.Vector(x, y, z); nr = unreal.Vector(0.0, 0.0, 1.0)
            else:
                ip, nr = h
            if abs(ip.z - sl.z) > r['max_dz_cm']:
                stats['depth'] += 1; continue
            if ip.z > SZ - r['min_depth_cm']:
                stats['depth'] += 1; continue
            if nr.z < ms:
                stats['slope'] += 1; continue
            if any((ip - p).length() < d for p, d in ko):
                stats['keepout'] += 1; continue
            if use_mix:
                sm = rnd.choice(mix)
                sc = rand_scale(rnd, mix_xy, mix_z, unreal.Vector(1, 1, 1))
                rigid = is_rigid_mix(sm.get_name())
                # natural sit: yaw always; pitch/roll for coral+rigid
                yaw = rnd.uniform(0, 360)
                if rigid or 'coral' in sm.get_name().lower() or 'anemone' in sm.get_name().lower():
                    pitch = rnd.uniform(-mix_tilt, mix_tilt)
                    roll = rnd.uniform(-mix_tilt * 0.7, mix_tilt * 0.7)
                else:
                    pitch = 0.0; roll = 0.0
                sink = mix_sink_rigid if rigid else mix_sink
                # scale sink with XY so tall specimens bury proportionally
                sink = sink * max(0.7, min(1.4, (sc.x + sc.y) * 0.5))
                stats['mix_used'] += 1
            else:
                sm = s.static_mesh_component.static_mesh
                sc = rand_scale(rnd, xy_range, z_range, s.get_actor_scale3d())
                pitch = 0.0; roll = 0.0; yaw = rnd.uniform(0, 360)
                sink = float(r['sink_cm']) * max(0.8, min(1.3, sc.z))
                stats['local_used'] += 1
            a = eas.spawn_actor_from_class(
                unreal.StaticMeshActor,
                unreal.Vector(ip.x, ip.y, ip.z - sink),
                unreal.Rotator(pitch=pitch, yaw=yaw, roll=roll))
            a.set_actor_scale3d(sc)
            mc = a.static_mesh_component
            mc.set_static_mesh(sm)
            if use_mix:
                bmi = blend_mi_for(sm.get_name())
                if bmi is not None:
                    # override all slots with muted CA blend MI
                    try:
                        nmat = mc.get_num_materials()
                    except Exception:
                        nmat = 1
                    for i in range(max(1, nmat)):
                        mc.set_material(i, bmi)
                    stats['blend_mi'] += 1
                # contact / cast shadow so bases read grounded
                try: mc.set_editor_property('cast_shadow', True)
                except Exception: pass
                try: fog_stencil_comp(mc, sm.get_name() if sm else '', r)   # fix44b rule-driven veg fog stencil
                except Exception: pass
                try: mc.set_editor_property('cast_contact_shadow', True)
                except Exception: pass
                try: mc.set_editor_property('affect_distance_field_lighting', True)
                except Exception: pass
            else:
                sc0 = s.static_mesh_component
                for i, m in enumerate(sc0.get_materials()): mc.set_material(i, m)
                mc.set_editor_property('cast_shadow', sc0.get_editor_property('cast_shadow'))
                mc.set_editor_property('ld_max_draw_distance', sc0.get_editor_property('ld_max_draw_distance'))
            mc.set_collision_profile_name('NoCollision'); mc.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
            mc.set_editor_property('generate_overlap_events', False)
            a.set_actor_hidden_in_game(True); a.tags = [unreal.Name(tag), unreal.Name('Vegetation')]
            if use_mix: a.tags = list(a.tags) + [unreal.Name('VegMix')]
            a.set_folder_path(folder); a.set_actor_label('%s_%04d' % (tag, made))
            made += 1
        return made
    n1 = min(int(round(len(src) * (r['dense'] - 1.0))), r['max_per_tier'])
    n2 = max(0, min(int(round(len(src) * (r['more_dense'] - r['dense']))), r['max_per_tier']))
    t0 = time.time(); info['tier1'] = place(n1, 'Veg1', 'Vegetation/Dense'); info['tier2'] = place(n2, 'Veg2', 'Vegetation/MoreDense')
    info.update(want1=n1, want2=n2, rejects=stats, secs=round(time.time() - t0, 1))
    info['fog_stencil'] = sum(tag_fog_stencil(key, r).values())
    les.save_current_level(); L('LEVEL ' + json.dumps(info)); return info
res = {}
for k in RUN.get('levels', MODREG36.BUILTIN_LEVELS):
    try: res[k] = build(k)
    except Exception as e:
        import traceback; L('FAIL %s %s' % (k, traceback.format_exc()))
json.dump(res, open(D + '/veg_out.json', 'w'), indent=1); open(D + '/veg_build.txt', 'w', encoding='utf-8').write('\n'.join(OUT))
