# fix36: data-driven content registry (pure Python, no unreal import) - built-in definitions + <Project>/Mods/<ModName>/mod.json
# Used at build time by core_build/s2_test.py (via mod_assets.py) and standalone by mod_validate.py.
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
import os, json, re, time
ROOT = str(_CR_WORK / 'SharkRemake')
PROJ = str(_CR_WORK / 'SharkRemake')   # CAND72 sandbox
MODS = PROJ + '/Mods'
DATA = PROJ + '/Content/Shark/Core/Data'
REGD = str(_CR_CB / 'registry')   # CAND72 sandbox
LOGF = PROJ + '/Saved/Logs/ModRegistry.log'
SCHEMA = 1
TYPES = ('levels', 'missions', 'weapons', 'equipment', 'sharks', 'vegetation')
# fix37: per-level vegetation scatter overrides (keys of levels/vegetation_rules.json 'defaults')
VEG_KEYS = {'dense': float, 'more_dense': float, 'include': list, 'exclude': list, 'extra_meshes': list, 'radius_cm': list, 'max_dz_cm': float,
            'max_slope_deg': float, 'min_depth_cm': float, 'keep_out_player_start_cm': float, 'keep_out_shark_spawn_cm': float, 'keep_out_boat_cm': float,
            'scale': list, 'sink_cm': float, 'max_per_tier': int}
# random-mission order (index = MapLevels index = ov_mrandom_<i> overlay); keys of levels/levels_cfg.json
BUILTIN_LEVELS = ['tahiti_island', 'hawaii_wreck', 'rock_gate', 'africa_reef', 'caribic_reef', 'monterey_reef', 'palau_reef', 'crack_canyon',
                  'ajanta_temple', 'australia_reef', 'california_beach', 'caribic_wreck', 'cuba_caves', 'florida_platform', 'mystery', 'rhodos_temple',
                  'sunken_city']   # SC7U1: index 16 = s2_test MapLevels L_SunkenCity (keep both lists in the same order)
EQ_CATS = {'weapon': 0, 'tank': 1, 'suit': 2, 'fins': 3}
WSTATS = {'DisplayName': str, 'ShortName': str, 'Ammo': int, 'RangeCm': float, 'ReloadTimeSec': float, 'FireCooldownSec': float, 'Ranged': bool,
          'ProjectileSpeedCmS': float, 'MuzzleOffsetCm': float, 'ImpactDamage': float, 'DotDamagePerSec': float, 'PoisonDurationSec': float,
          'PoisonDelaySec': float, 'DepthAffectsDamage': bool, 'DistanceFalloff': bool, 'HitZoneMultipliers': bool, 'LeavesDart': bool}
SSTATS = {'Species': str, 'LengthMinM': float, 'LengthMaxM': float, 'WeightMinKg': float, 'WeightMaxKg': float, 'ScoreMin': float, 'ScoreMax': float,
          'ScaleMin': float, 'ScaleMax': float, 'SpeedMinCmS': float, 'SpeedMaxCmS': float, 'PitchRateDegPerSec': float, 'YawRateDegPerSec': float,
          'HitPointsMin': float, 'HitPointsMax': float, 'BiteDamageMin': float, 'BiteDamageMax': float, 'AttackDistanceCm': float, 'AvoidRadiusCm': float}
ID_RE = re.compile(r'^[a-z][a-z0-9_]{1,31}$')
_log = []
def log(m):
    _log.append(m)
    try: import unreal; unreal.log('[mods] ' + m)
    except Exception: print('[mods] ' + m)
class ModError(Exception): pass
def _need(d, k, t, where):
    if k not in d: raise ModError('%s: missing required field "%s"' % (where, k))
    v = d[k]
    if t is float and isinstance(v, int) and not isinstance(v, bool): return float(v)
    if not isinstance(v, t) or (t is int and isinstance(v, bool)): raise ModError('%s: field "%s" must be %s, got %r' % (where, k, t.__name__, v))
    return v
def _opt(d, k, t, dflt, where): return _need(d, k, t, where) if k in d else dflt
def _stats(st, allowed, where):
    if not isinstance(st, dict): raise ModError('%s: "stats" must be an object' % where)
    out = {}
    for k, v in st.items():
        if k not in allowed: raise ModError('%s: unknown stat "%s" (allowed: %s)' % (where, k, ', '.join(sorted(allowed))))
        out[k] = _need(st, k, allowed[k], where)
        if isinstance(out[k], float) and out[k] < 0: raise ModError('%s: stat "%s" must be >= 0' % (where, k))
    return out
def builtin_weapons():
    return sorted(f[5:-7] for f in os.listdir(DATA) if f.startswith('DA_W_weapon') and f.endswith('.uasset'))
def builtin_sharks():
    return sorted(f[5:-7] for f in os.listdir(DATA) if f.startswith('DA_S_') and f.endswith('.uasset'))
def builtin_icons():
    d = PROJ + '/Content/Shark/Core/UI/icons'
    return sorted(f[8:-7] for f in os.listdir(d) if f.startswith('T_icons_') and f.endswith('.uasset')) if os.path.isdir(d) else []
def _load_json(p, where):
    try: return json.load(open(p, encoding='utf-8'))
    except Exception as e: raise ModError('%s: invalid JSON (%s)' % (where, e))

def parse_mod(d, ctx):
    """Validate one mod folder; returns its entries or raises ModError (whole mod skipped)."""
    name = os.path.basename(d); mf = d + '/mod.json'
    if not os.path.isfile(mf): raise ModError('%s: no mod.json' % name)
    m = _load_json(mf, name + '/mod.json')
    if not isinstance(m, dict): raise ModError('%s/mod.json: must be an object' % name)
    mid = _need(m, 'id', str, name + '/mod.json')
    if not ID_RE.match(mid): raise ModError('%s/mod.json: id "%s" must match %s' % (name, mid, ID_RE.pattern))
    _need(m, 'name', str, name + '/mod.json'); _need(m, 'version', str, name + '/mod.json')
    sv = _opt(m, 'schema', int, SCHEMA, name + '/mod.json')
    if sv > SCHEMA: raise ModError('%s/mod.json: schema %d is newer than supported %d' % (name, sv, SCHEMA))
    out = {'id': mid, 'name': m['name'], 'version': m['version'], 'folder': name, 'enabled': _opt(m, 'enabled', bool, True, name),
           'load_order': _opt(m, 'load_order', int, 100, name), 'content_plugin': _opt(m, 'content_plugin', str, '', name)}
    files = _opt(m, 'files', dict, {}, name + '/mod.json')
    for k in files:
        if k not in TYPES: raise ModError('%s/mod.json: unknown content type "%s" in files (allowed: %s)' % (name, k, ', '.join(TYPES)))
    for t in TYPES:
        fn = files.get(t, t + '.json'); p = d + '/' + fn
        if t in files and not os.path.isfile(p): raise ModError('%s: listed file %s not found' % (name, fn))
        rows = _load_json(p, '%s/%s' % (name, fn)) if os.path.isfile(p) else []
        if not isinstance(rows, list): raise ModError('%s/%s: must be a JSON array' % (name, fn))
        res = []
        for i, r in enumerate(rows):
            w = '%s/%s[%d]' % (name, fn, i)
            if not isinstance(r, dict): raise ModError(w + ': entry must be an object')
            lid = _need(r, 'id', str, w)
            if not ID_RE.match(lid): raise ModError('%s: id "%s" must match %s' % (w, lid, ID_RE.pattern))
            e = {'id': lid, 'uid': mid + '.' + lid, 'mod': mid}
            if t == 'weapons':
                e['base'] = _need(r, 'base', str, w)
                if e['base'] not in ctx['weapons']: raise ModError('%s: base weapon "%s" unknown (built-in: %s)' % (w, e['base'], ', '.join(ctx['weapons'])))
                e['name'] = _need(r, 'name', str, w); e['short_name'] = _opt(r, 'short_name', str, e['name'], w)
                e['desc'] = _need(r, 'desc', str, w); e['icon'] = _opt(r, 'icon', str, '', w)
                e['stats'] = _stats(r.get('stats', {}), WSTATS, w)
            elif t == 'equipment':
                c = _need(r, 'category', str, w)
                if c not in ('tank', 'suit', 'fins'): raise ModError('%s: category must be tank|suit|fins (weapons go in weapons.json)' % w)
                e['category'] = c; e['name'] = _need(r, 'name', str, w); e['desc'] = _need(r, 'desc', str, w); e['icon'] = _need(r, 'icon', str, w)
                e['value'] = _opt(r, 'oxygen_seconds', int, 0, w)
                if c == 'tank' and not (60 <= e['value'] <= 3600): raise ModError('%s: tank needs oxygen_seconds 60..3600' % w)
                e['o2_modif'] = _opt(r, 'o2_modif', float, 0.0, w); e['speed_modif'] = _opt(r, 'speed_modif', float, 0.0, w)
                for k, lo_, hi_ in (('o2_modif', -0.5, 0.5), ('speed_modif', -0.5, 1.0)):   # UBERFINS 2026-10-31: speed_modif up to +1.0 (x2 swim); o2_modif stays -0.5..0.5
                    if not lo_ <= e[k] <= hi_: raise ModError('%s: %s must be within %g..%g' % (w, k, lo_, hi_))
            elif t == 'sharks':
                e['base'] = _need(r, 'base', str, w)
                if e['base'] not in ctx['sharks']: raise ModError('%s: base shark "%s" unknown (built-in: %s)' % (w, e['base'], ', '.join(ctx['sharks'])))
                e['name'] = _need(r, 'name', str, w); e['latin'] = _opt(r, 'latin', str, '', w); e['desc'] = _need(r, 'desc', str, w)
                e['aggressivity'] = _opt(r, 'aggressivity', int, 2, w)
                if not 0 <= e['aggressivity'] <= 3: raise ModError('%s: aggressivity must be 0..3' % w)
                e['stats'] = _stats(r.get('stats', {}), SSTATS, w)
            elif t == 'vegetation':
                e['level'] = _need(r, 'level', str, w)
                if e['level'] not in BUILTIN_LEVELS: raise ModError('%s: level "%s" unknown (built-in: %s)' % (w, e['level'], ', '.join(BUILTIN_LEVELS)))
                rr = _need(r, 'rules', dict, w); e['rules'] = {}
                for k in rr:
                    if k not in VEG_KEYS: raise ModError('%s: unknown vegetation rule "%s" (allowed: %s)' % (w, k, ', '.join(sorted(VEG_KEYS))))
                    e['rules'][k] = _need(rr, k, VEG_KEYS[k], w)
                for k in ('dense', 'more_dense'):
                    if k in e['rules'] and not 1.0 <= e['rules'][k] <= 8.0: raise ModError('%s: %s multiplier must be within 1..8' % (w, k))
                for k in ('extra_meshes',):
                    for m_ in e['rules'].get(k, []):
                        if not (isinstance(m_, str) and m_.startswith('/')): raise ModError('%s: extra_meshes entries must be asset paths like /Game/... or /<Plugin>/...' % w)
            else:   # levels / missions: random-mission entries on an existing map
                e['base_level'] = _need(r, 'base_level', str, w)
                if e['base_level'] not in BUILTIN_LEVELS and not e['base_level'].startswith('/'):
                    raise ModError('%s: base_level "%s" unknown (built-in: %s)' % (w, e['base_level'], ', '.join(BUILTIN_LEVELS)))
                e['title'] = _need(r, 'title', str, w).upper()
                e['sharks'] = _opt(r, 'sharks', list, [], w)
                for s in e['sharks']:
                    if not isinstance(s, str): raise ModError(w + ': sharks must be a list of ids')
                e['max_sharks'] = _opt(r, 'max_sharks', int, 0, w)
                if not 0 <= e['max_sharks'] <= 8: raise ModError(w + ': max_sharks must be 0..8 (0 = level default)')
                e['fog_density_scale'] = _opt(r, 'fog_density_scale', float, 1.0, w)
                if not 0.25 <= e['fog_density_scale'] <= 4.0: raise ModError(w + ': fog_density_scale must be within 0.25..4.0')
            res.append(e)
        out[t] = res
    return out

def load(mods_dir=MODS, write_log=True):
    """Scan Mods/, validate, resolve cross-references; bad mods are skipped with a logged error."""
    del _log[:]
    ctx = {'weapons': builtin_weapons(), 'sharks': builtin_sharks()}
    log('registry scan %s  builtin: %d levels, %d weapons, %d shark data assets' % (mods_dir, len(BUILTIN_LEVELS), len(ctx['weapons']), len(ctx['sharks'])))
    mods, errors = [], []
    names = sorted(n for n in os.listdir(mods_dir) if os.path.isdir(os.path.join(mods_dir, n))) if os.path.isdir(mods_dir) else []
    for n in names:
        if n.startswith('_') or n.startswith('.'): log('skip %s (folder starts with _ / .)' % n); continue
        try:
            m = parse_mod(mods_dir + '/' + n, ctx)
            if not m['enabled']: log('skip %s (enabled=false)' % n); continue
            if any(x['id'] == m['id'] for x in mods): raise ModError('%s: duplicate mod id "%s"' % (n, m['id']))
            mods.append(m)
        except ModError as e: errors.append(str(e)); log('ERROR mod skipped: %s' % e)
        except Exception as e: errors.append('%s: %r' % (n, e)); log('ERROR mod skipped: %s: unexpected %r' % (n, e))
    mods.sort(key=lambda m: (m['load_order'], m['id']))
    # cross-mod references: level shark lists may name built-in DA_S_<x> or any loaded mod shark (uid or plain id of the same mod)
    shark_uids = {s['uid'] for m in mods for s in m['sharks']}
    ok = []
    for m in mods:
        try:
            for t in ('levels', 'missions'):
                for e in m[t]:
                    rs = []
                    for s in e['sharks']:
                        u = s if '.' in s else m['id'] + '.' + s
                        if u in shark_uids: rs.append(('mod', u))
                        elif s in ctx['sharks']: rs.append(('builtin', s))
                        else: raise ModError('%s level "%s": shark "%s" is neither built-in nor a loaded mod shark' % (m['folder'], e['id'], s))
                    e['shark_refs'] = rs
            ok.append(m)
        except ModError as e:
            errors.append(str(e)); log('ERROR mod skipped: %s' % e)
            shark_uids -= {s['uid'] for s in m['sharks']}
    for m in ok: log('mod OK %s %s v%s: %s' % (m['folder'], m['id'], m['version'], ', '.join('%d %s' % (len(m[t]), t) for t in TYPES if m[t])))
    reg = {'mods': ok, 'errors': errors, 'builtin': ctx}
    if write_log:
        try:
            os.makedirs(os.path.dirname(LOGF), exist_ok=True)
            open(LOGF, 'w').write('%s\n%s\n' % (time.strftime('%Y-%m-%d %H:%M:%S'), '\n'.join(_log)))
        except Exception: pass
    return reg
def entries(reg, t): return [e for m in reg['mods'] for e in m[t]]
def random_entries(reg): return entries(reg, 'levels') + entries(reg, 'missions')
def write_builtin(kind, rows):
    """Built-in content expressed in the same per-type JSON format (generated from the build's own tables)."""
    os.makedirs(REGD + '/builtin', exist_ok=True)
    json.dump(rows, open('%s/builtin/%s.json' % (REGD, kind), 'w'), indent=1)
