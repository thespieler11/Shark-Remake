#pragma once

#include "CoreMinimal.h"
#include "Engine/EngineBaseTypes.h"
#include "SharkBoundaryMurkMath.h"

class AActor;
class AGameModeBase;
class UMaterialInstanceDynamic;
class UMaterialInterface;
class UMaterialParameterCollection;
class UPrimitiveComponent;
class UStaticMeshComponent;
class UWorld;
class FSharkHydratorManifest;
struct FSharkMurkQaTelemetry;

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
		double CanonicalAbyssStartM;     // Remake _R31_BAKED_PRESETS[lvl][32] MPC_DiveLight AbyssStartM (m)
		double CanonicalAbyssGradStr;    // Remake _R31_BAKED_PRESETS[lvl][33] MPC_DiveLight AbyssGradStr
		double CanonicalSurfFogK;        // Remake _R31_BAKED_PRESETS[lvl][25] MPC_DiveLight SurfFogK
		double CanonicalDepthDarkenPerM; // Remake _R31_BAKED_PRESETS[lvl][14] DepthDarkenPerM
		double CanonicalWorldBriK;       // Remake _R31_BAKED_PRESETS[lvl][16] MPC_DiveLight WorldBriK
		double Orig2001FogR;             // 2001 world.scr water_bell linear fog_color R
		double Orig2001FogG;             // 2001 world.scr water_bell linear fog_color G
		double Orig2001FogB;             // 2001 world.scr water_bell linear fog_color B
	};

	FSharkBoundaryMurkController();
	~FSharkBoundaryMurkController();

	void Initialize();
	void Shutdown();

	/** Activate/deactivate for a newly loaded or initialized world. */
	void OnWorldReady(UWorld* World, const FSharkHydratorManifest* Manifest);

	/** Called after runtime mesh hydration & render-state refresh so EdgeMirrors, OOB backdrops, and terrain overhangs are up to date. */
	void OnWorldHydrated(UWorld* World);

	/** Catch any sublevels streamed into the active world. */
	void OnLevelAddedToWorld(UWorld* World);

	/** Catch any late-spawned EdgeMirror or OOB backdrop actors on the active world. */
	void OnActorSpawned(AActor* SpawnedActor);

	/** Post-actor-tick authoritative enforcement (runs after all Blueprint ticks/settings). */
	void OnWorldPostActorTick(UWorld* World, ELevelTick TickType, float DeltaSeconds);

	/** Populate optional scratch-only QA telemetry snapshot (zero effect when -StartMap= is inactive). */
	void FillQaTelemetry(FSharkMurkQaTelemetry& OutTelemetry) const;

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
		bool bPromotedByMurk = false;
		bool bHasSnapshot = false;

		bool bHasFogEndM = false;
		bool bHasFogTurbidity = false;
		bool bHasFogStartM = false;
		bool bHasFogRhoPerM = false;
		bool bHasMurkPerM = false;
		bool bHasReplace = false;
		bool bHasEdgeDistM = false;
		bool bHasDepthDarkenPerM = false;
		bool bHasCamDarkPerM = false;
		bool bHasMurkShallow = false;
		bool bHasMurkDeep = false;

		float BaseFogEndM = 24.0f;
		float BaseFogTurbidity = 1.0f;
		float BaseFogStartM = 2.0f;
		float BaseFogRhoPerM = 0.06f;
		float BaseMurkPerM = 0.075f;
		float BaseReplace = 0.80f;
		float BaseEdgeDistM = 90.0f;
		float BaseDepthDarkenPerM = 0.012f;
		float BaseCamDarkPerM = 0.0054f;
		FLinearColor BaseMurkShallow = FLinearColor(0.05f, 0.25f, 0.30f, 1.0f);
		FLinearColor BaseMurkDeep = FLinearColor(0.02f, 0.12f, 0.16f, 1.0f);
	};

	void ResetWorldState();
	void DiscoverEdgeMirrorActors(UWorld* World);
	void EnforceEdgeMirrorVisibility(UWorld* World);
	static bool IsEdgeMirrorActor(const AActor* Actor);
	static bool IsEdgeMirrorComponent(const UPrimitiveComponent* Comp);
	static void SetComponentEdgeMirrorHidden(UPrimitiveComponent* Comp, bool bHidden);
	static void SetActorEdgeMirrorHidden(AActor* Actor, bool bHidden);

	void DiscoverOobBackdropComponents(UWorld* World);
	void UpdateOobBackdropVisibility(bool bSubmerged);
	void MeasureTerrainOverhangBounds(UWorld* World);

	void RefreshTrackedMids(UWorld* World, AGameModeBase* GM, bool bScanPostProcessVolumes);
	void TrackMidIfRelevant(UMaterialInstanceDynamic* Mid, bool bIsGmDevMid, bool bIsSurfaceMid, bool bPromotedByMurk = false);
	void DisableMurkPromotedDuplicates(UWorld* World);
	static bool MaterialHasAnyFogParam(const UMaterialInterface* Mat);
	static void SnapshotMidBaseline(FTrackedMidState& State);
	void SnapshotAllTrackedMids();
	void RestoreInteriorParameters(UWorld* World, AGameModeBase* GM);

	void RefreshDevMpc(AGameModeBase* GM);
	void SnapshotDevMpc(UWorld* World);
	void RestoreDevMpc(UWorld* World, AGameModeBase* GM);

	bool ReadGameModeDevVal(const AGameModeBase* GM, int32 Index, float& OutVal) const;
	bool ReadGameModeDevMurkColors(const AGameModeBase* GM, FLinearColor& OutShallow, FLinearColor& OutDeep) const;
	float ResolveWaterSurfaceZ(const AGameModeBase* GM) const;

	// UE 5.8 reflection helpers (handle both float and double Blueprint reals safely)
	static bool ReadBoolProp(const UObject* Obj, FName PropName, bool& OutVal);
	static bool ReadFloatProp(const UObject* Obj, FName PropName, float& OutVal);
	static bool ReadFloatArrayElem(const UObject* Obj, FName ArrayPropName, int32 Index, float& OutVal);
	static UMaterialInstanceDynamic* ReadMidProp(const UObject* Obj, FName PropName);
	static UMaterialParameterCollection* ReadMpcProp(const UObject* Obj, FName PropName);

private:
	bool bInitialized = false;
	bool bActiveOnCurrentWorld = false;
	bool bWasClamping = false;
	bool bLastEdgeMirrorEnabled = false;
	bool bLoggedTrackedMidsSummary = false;
	bool bLoggedEdgeClampSample = false;
	bool bSeenDevReady = false;
	bool bHasOobBackdropVisibilityState = false;
	bool bLastOobBackdropHidden = true;
	bool bHasMpcSnapshot = false;
	uint32 TickCounter = 0;
	double WorldElapsedSec = 0.0;

	TWeakObjectPtr<UWorld> ActiveWorld;
	FString ActiveMapName;
	FString ActiveBoundsSource;
	const FPlayableMapPreset* ActivePreset = nullptr;
	SharkMurk::FPlayableBounds2D ActiveBounds;
	SharkMurk::FBandConfig ActiveBand;
	SharkMurk::FBlendFactor LastBlendFactor;
	double MeasuredMinOpenOverhangM = 0.0;
	double LastEffectiveWallM = 0.0;

	TWeakObjectPtr<UMaterialParameterCollection> CachedDevMpc;
	float BaseAbyssStartM = 14.0f;
	float BaseAbyssGradStr = 0.75f;
	float BaseSurfFogK = 0.0f;
	float BaseWorldBriK = 1.0f;

	TArray<TWeakObjectPtr<AActor>> CachedEdgeMirrorActors;
	TArray<TWeakObjectPtr<UPrimitiveComponent>> CachedEdgeMirrorComponents;
	TArray<TWeakObjectPtr<UStaticMeshComponent>> CachedOobBackdropComponents;
	TArray<FTrackedMidState> TrackedMids;
};
