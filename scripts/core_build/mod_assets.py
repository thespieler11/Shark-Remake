# fix36: editor-side half of the mod registry - turns validated registry entries into data assets under /Game/Shark/Mods/<mod_id>/
# (each mod asset is a duplicate of a built-in DATA asset with stat overrides; meshes / rigs / materials are only referenced, never copied)
import unreal, mod_registry as MR
eal = unreal.EditorAssetLibrary
CORE = '/Game/Shark/Core'; MODC = '/Game/Shark/Mods'
def _variant(base_path, folder, name, props, where):
    if not eal.does_asset_exist(base_path): MR.log('ERROR %s: base asset %s missing - entry skipped' % (where, base_path)); return None
    dst = '%s/%s/%s' % (MODC, folder, name)
    if eal.does_asset_exist(dst): eal.delete_asset(dst)   # regenerated every build from JSON (only ever under /Game/Shark/Mods)
    o = eal.duplicate_asset(base_path, dst)
    if o is None: MR.log('ERROR %s: could not create %s' % (where, dst)); return None
    for k, v in props.items():
        try: o.set_editor_property(k, v)
        except Exception as e: MR.log('ERROR %s: stat %s rejected (%s) - entry skipped' % (where, k, e)); eal.delete_asset(dst); return None
    eal.save_loaded_asset(o); return o
def weapons(reg):
    out = []
    for e in MR.entries(reg, 'weapons'):
        p = dict(e['stats']); p['DisplayName'] = e['name']; p['ShortName'] = e['short_name']; p['RandomHuntAvailable'] = True
        o = _variant('%s/Data/DA_W_%s' % (CORE, e['base']), e['mod'], 'DA_W_mod_%s_%s' % (e['mod'], e['id']), p, e['uid'])
        if o: e['asset'] = o; out.append(o); MR.log('weapon %s -> %s (base %s)' % (e['uid'], o.get_name(), e['base']))
    return out
def sharks(reg):
    out = {}
    for e in MR.entries(reg, 'sharks'):
        p = dict(e['stats']); p.setdefault('Species', e['name'])
        o = _variant('%s/Data/DA_S_%s' % (CORE, e['base']), e['mod'], 'DA_S_mod_%s_%s' % (e['mod'], e['id']), p, e['uid'])
        if o and not o.get_editor_property('SkMesh'): MR.log('WARNING %s: base %s has no skeletal mesh (Sharkopaedia model empty)' % (e['uid'], e['base']))
        if o: e['asset'] = o; out[e['uid']] = o; MR.log('shark %s -> %s (base %s)' % (e['uid'], o.get_name(), e['base']))
    return out
