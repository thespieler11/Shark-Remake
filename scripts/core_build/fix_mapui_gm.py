import unreal
eal = unreal.EditorAssetLibrary; BEL = unreal.BlueprintEditorLibrary
bp = eal.load_asset('/Game/Shark/Levels/MapUI/BP_GM_MapUI'); BEL.compile_blueprint(bp)
cdo = unreal.get_default_object(bp.generated_class())
da = eal.load_asset('/Game/Shark/Core/Data/DA_S_white_var')
cdo.set_editor_property('SharkTypes', [da]); cdo.set_editor_property('MinSharks', 0); cdo.set_editor_property('MaxSharks', 0)
eal.save_loaded_asset(bp); unreal.log('[levels] MapUI SharkTypes %s' % [d.get_name() for d in cdo.get_editor_property('SharkTypes')])
