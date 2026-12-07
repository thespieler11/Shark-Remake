# fix45: Fish Density rules = core_build/fish_rules.json + <Project>/Mods/*/fish_rules.json (pure Python, shared by s2_test.py and levels/fish_build.py)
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
import json, os, glob
D = os.path.dirname(os.path.abspath(__file__))
PROJ = str(_CR_WORK / 'SharkRemake')   # CAND72 sandbox
LOG = []
def load():
    r = json.load(open(os.path.join(D, 'fish_rules.json'), encoding='utf-8-sig'))
    sp = {s['id']: s for s in r['species']}
    for f in sorted(glob.glob(os.path.join(PROJ, 'Mods', '*', 'fish_rules.json'))):
        try:
            m = json.load(open(f, encoding='utf-8-sig'))
            for s in m.get('species', []): sp[int(s['id'])] = s
            for k in ('level_types', 'levels'): r.setdefault(k, {}).update(m.get(k, {}))
            for k in ('cull_cm', 'fog_end_margin_m'):
                if k in m: r[k] = m[k]
            LOG.append('mod rules %s ok' % f)
        except Exception as e: LOG.append('mod rules %s FAILED %s' % (f, e))
    r['species'] = [sp[k] for k in sorted(sp)]
    return r
def fish_species(r): return [s for s in r['species'] if 'critter_kind' not in s and s.get('mesh')]
def level_type(r, key, night=()):
    if key in r.get('levels', {}): return r['levels'][key]
    return r['level_type_night'] if key in night else r['level_type_default']
