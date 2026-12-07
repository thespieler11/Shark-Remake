"""Headless check of the milestone-1 import (read-only). Run with -run=pythonscript."""
import unreal
eal = unreal.EditorAssetLibrary
def assets(cls):
    out = []
    for p in eal.list_assets('/Game/Shark', recursive=True, include_folder=False):
        d = eal.find_asset_data(p)
        if str(d.asset_class_path.asset_name) == cls: out.append(d.get_asset())
    return out
for sk in assets('SkeletalMesh'):
    mt = sk.get_editor_property('morph_targets')
    mats = [m.material_interface.get_name() if m.material_interface else None for m in sk.get_editor_property('materials')]
    unreal.log(f'[verify] SK {sk.get_name()}: morph_targets={len(mt)} materials={mats}')
for an in assets('AnimSequence'):
    curves = unreal.AnimationLibrary.get_animation_curve_names(an, unreal.RawCurveTrackTypes.RCT_FLOAT)
    unreal.log(f'[verify] Anim {an.get_name()}: length={an.get_editor_property("sequence_length") if hasattr(an,"sequence_length") else unreal.AnimationLibrary.get_sequence_length(an):.2f}s float_curves={len(curves)}')
for sm in assets('StaticMesh'):
    mats = [m.material_interface.get_name() if m.material_interface else None for m in sm.get_editor_property('static_materials')]
    unreal.log(f'[verify] SM {sm.get_name()}: tris(LOD0/fallback)={sm.get_num_triangles(0)} nanite={sm.get_editor_property("nanite_settings").enabled} materials={mats[:4]}{chr(46)*3 if len(mats)>4 else chr(32)} ({len(mats)})')
unreal.EditorLoadingAndSavingUtils.load_map('/Game/Shark/Maps/L_HawaiiWreck')
acts = unreal.get_editor_subsystem(unreal.EditorActorSubsystem).get_all_level_actors()
from collections import Counter
unreal.log(f'[verify] map actors={len(acts)} by class={dict(Counter(a.get_class().get_name() for a in acts))}')
