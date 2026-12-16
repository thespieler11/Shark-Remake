#pragma once

#include "CoreMinimal.h"
#include "Engine/EngineBaseTypes.h"
#include "SharkBoundaryMurkMath.h"

class AActor;
class AGameModeBase;
class UMaterialInstanceDynamic;
class UWorld;
class FSharkHydratorManifest;

/**
 * Runtime boundary-murk & edge-mirror controller for Shark! Remake (zero-cook C++).
 *
 * Replaces legacy mirrored-terrain map border skirts (EdgeMirror_Skirt / Cand75EdgeMirror)
 * with smooth, un-bypassable distance-to-boundary murk that blends from the remake's clear
 * enhanced interior water back to each map's original 2001 underwater visibility near
 * PlayerBounds_Orig.
 *
 * Key invariants:
 *  - Activates strictly on the 16 playable maps (L_MainMenu, UI, and cut maps are never touched).
 *  - Runs in FWorldDelegates::OnWorldPostActorTick (after all Blueprint ticks, DevApply,
 *    ApplyUserBri, F8 DevAction #6, and mod hooks) so no visibility setting or mod can defeat it.
 *  - Leaves interior water (t == 0) untouched: does not write any MID parameters while the camera
 *    is farther than the transition band from every boundary.
 *  - Hides Cand75EdgeMirror actors by default unless re-enabled via CVar shark.EdgeMirror 1 or
 *    CLI flag -EnableEdgeMirrors.
 */
class FSharkBoundaryMurkController
{
public:
	struct FPlayableMapPreset
	{
		const TCHAR* MapName;          // e.g. TEXT("L_AfricaReef")
		double FallbackMinX;           // PlayerBounds_Orig pb_world_xy[0] (cm)
		double FallbackMaxX;           // PlayerBounds_Orig pb_world_xy[1] (cm)
		double FallbackMinY;           // PlayerBounds_Orig pb_world_xy[2] (cm)
		double FallbackMaxY;           // PlayerBounds_Orig pb_world_xy[3] (cm)
		double Orig2001FogDensity;     // 2001 world.scr water_bell fog_density (GL_EXP2: rho = fd / 15.0 m^-1)
		double Orig2001FarM;           // 2001 Prism3D FAR * 1.5 / 100.0 (m)
		double CanonicalFogEndM;       // Remake _R31_BAKED_PRESETS[lvl][13] FogEndM (m)
		double CanonicalTurbidity;     // Remake MI_PP_Water FogTurbidity
		double PresetMurkPerM;         // levels_presets.json preset.murk (m^-1)
	};

	FSharkBoundaryMurkController();
	~FSharkBoundaryMurkController();

	void Initialize();
	void Shutdown();

	/** Activate/deactivate for a newly loaded or initialized world. */
	void OnWorldReady(UWorld* World, const FSharkHydratorManifest* Manifest);

	/** Catch any late-spawned EdgeMirror actors on the active world. */
	void OnActorSpawned(AActor* SpawnedActor);

	/** Post-actor-tick authoritative enforcement (runs after all Blueprint ticks/settings). */
	void OnWorldPostActorTick(UWorld* World, ELevelTick TickType, float DeltaSeconds);

	/** Strip package path, trailing object suffix, and PIE/streaming prefixes ("UEDPIE_0_L_Foo" -> "L_Foo"). */
	static FString NormalizeMapName(const FString& RawName);

	/** Look up one of the 16 active playable maps by normalized name. Returns nullptr for menus/UI/unknown. */
	static const FPlayableMapPreset* FindPlayableMapPreset(const FString& NormalizedMapName);

	/** Whether legacy EdgeMirror skirts are currently enabled via shark.EdgeMirror or -EnableEdgeMirrors. */
	static bool IsEdgeMirrorEnabled();

private:
	struct FTrackedMidState
	{
		TWeakObjectPtr<UMaterialInstanceDynamic> Mid;
		bool bIsGmDevMid = false;
		bool bIsSurfaceMid = false;
		bool bHasSnapshot = false;

		bool bHasFogEndM = false;
		bool bHasFogTurbidity = false;
		bool bHasFogStartM = false;
		bool bHasFogRhoPerM = false;
		bool bHasMurkPerM = false;
		bool bHasReplace = false;
		bool bHasEdgeDistM = false;

		float BaseFogEndM = 24.0f;
		float BaseFogTurbidity = 1.0f;
		float BaseFogStartM = 2.0f;
		float BaseFogRhoPerM = 0.06f;
		float BaseMurkPerM = 0.075f;
		float BaseReplace = 0.80f;
		float BaseEdgeDistM = 90.0f;
	};

	void ResetWorldState();
	void DiscoverEdgeMirrorActors(UWorld* World);
	void EnforceEdgeMirrorVisibility();
	static bool IsEdgeMirrorActor(const AActor* Actor);
	static void SetActorEdgeMirrorHidden(AActor* Actor, bool bHidden);

	void RefreshTrackedMids(UWorld* World, AGameModeBase* GM, bool bScanPostProcessVolumes);
	void TrackMidIfRelevant(UMaterialInstanceDynamic* Mid, bool bIsGmDevMid, bool bIsSurfaceMid);
	static void SnapshotMidBaseline(FTrackedMidState& State);
	void SnapshotAllTrackedMids();
	void RestoreInteriorParameters(AGameModeBase* GM);
	bool ReadGameModeDevFogEndM(const AGameModeBase* GM, float& OutFogEndM) const;
	float ResolveWaterSurfaceZ(const AGameModeBase* GM) const;

	// UE 5.8 reflection helpers (handle both float and double Blueprint reals safely)
	static bool ReadBoolProp(const UObject* Obj, FName PropName, bool& OutVal);
	static bool ReadFloatProp(const UObject* Obj, FName PropName, float& OutVal);
	static bool ReadFloatArrayElem(const UObject* Obj, FName ArrayPropName, int32 Index, float& OutVal);
	static UMaterialInstanceDynamic* ReadMidProp(const UObject* Obj, FName PropName);

private:
	bool bInitialized = false;
	bool bActiveOnCurrentWorld = false;
	bool bWasClamping = false;
	bool bLastEdgeMirrorEnabled = false;
	uint32 TickCounter = 0;

	TWeakObjectPtr<UWorld> ActiveWorld;
	FString ActiveMapName;
	const FPlayableMapPreset* ActivePreset = nullptr;
	SharkMurk::FPlayableBounds2D ActiveBounds;
	SharkMurk::FBandConfig ActiveBand;

	TArray<TWeakObjectPtr<AActor>> CachedEdgeMirrorActors;
	TArray<FTrackedMidState> TrackedMids;
};
