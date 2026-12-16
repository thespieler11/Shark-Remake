#include "SharkBoundaryMurk.h"
#include "SharkHydratorManifest.h"
#include "SharkHydratorTypes.h"

#include "Camera/PlayerCameraManager.h"
#include "Components/PrimitiveComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/PostProcessVolume.h"
#include "Engine/Scene.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/Actor.h"
#include "GameFramework/GameModeBase.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/PlayerController.h"
#include "HAL/IConsoleManager.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Materials/MaterialInterface.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "UObject/UnrealType.h"

namespace
{
	// Console variable to optionally re-enable legacy mirrored-terrain edge skirts.
	// Default 0 (disabled): map boundaries use smooth, un-bypassable boundary murk instead.
	// Can also be turned on at launch via -EnableEdgeMirrors.
	static TAutoConsoleVariable<int32> CVarSharkEdgeMirror(
		TEXT("shark.EdgeMirror"),
		0,
		TEXT("Enable legacy mirrored-terrain map edge skirts (0 = disabled / murk edges [default], 1 = re-enable EdgeMirror skirts). Also controllable via -EnableEdgeMirrors."),
		ECVF_Default);

	// Lazily initialized FName cache (never constructed at CRT static-init time before FName pool init).
	struct FMurkNames
	{
		// Material scalar parameter names matching M_PP_Water_Stack, M_PP_Water_Faithful,
		// M_WaterSurface_Faithful, and M_PP_Scatter.
		FName FogEndM      = FName(TEXT("FogEndM"));
		FName FogTurbidity = FName(TEXT("FogTurbidity"));
		FName FogStartM    = FName(TEXT("FogStartM"));
		FName FogRhoPerM   = FName(TEXT("FogRhoPerM"));
		FName MurkPerM     = FName(TEXT("MurkPerM"));
		FName Replace      = FName(TEXT("Replace"));
		FName EdgeDistM    = FName(TEXT("EdgeDistM"));
		FName SurfaceZ     = FName(TEXT("SurfaceZ"));

		// BP_SharkGameMode reflection property names (from scripts/core_build/s2_test.py).
		FName DevReady          = FName(TEXT("DevReady"));
		FName DevVals           = FName(TEXT("DevVals"));
		FName DevPPMid          = FName(TEXT("DevPPMid"));
		FName DevSFMid          = FName(TEXT("DevSFMid"));
		FName DevScatMid        = FName(TEXT("DevScatMid"));
		FName ModMID            = FName(TEXT("ModMID"));
		FName WaterSurfaceZ     = FName(TEXT("WaterSurfaceZ"));
		FName Cand75EdgeMirror  = FName(TEXT("Cand75EdgeMirror"));
	};

	static const FMurkNames& GetMurkNames()
	{
		static const FMurkNames Names;
		return Names;
	}

	// Index of UWFogVisM (FogEndM) in BP_SharkGameMode::DevVals (44-element array).
	static constexpr int32 DevValsFogEndIndex = 13;

	// Complete 16-map compiled-in preset & fallback bounds table.
	// Strictly excludes L_MainMenu (map_ui) and L_SunkenCity so menus/UI and cut maps are never modified.
	//
	// Data provenance:
	//   - FallbackMinX/MaxX/MinY/MaxY (cm): exact PlayerBounds_Orig pb_world_xy exported in
	//     Content/Hydrator/hydrator_manifest.json (used only if manifest is absent or missing a map).
	//   - Orig2001FogDensity (fd): original 2001 Shark! Hunting the Great White world.scr water_bell
	//     fog_density values (Prism3D GL_EXP2 underwater fog at world_scale = 1.5 cm/unit:
	//       rho = fd / 1000.0 / 0.015 = fd / 15.0 m^-1,
	//       95% opaque visibility distance d95 = sqrt(3.0) / rho = 7.42 m .. 12.99 m).
	//     Recorded verbatim in tools/prism3d/export_ue5.py (water_bell parser) and legacy fog_pass.py.
	//   - Orig2001FarM: Prism3D far clip FAR * 1.5 / 100.0 from scripts/levels/level_build.py.
	//   - CanonicalFogEndM: remake enhanced _R31_BAKED_PRESETS[lvl][13] in scripts/core_build/s2_test.py.
	//   - CanonicalTurbidity: remake MI_PP_Water FogTurbidity (scripts/stage/v105_pre_fog_blur_pp.py).
	//   - PresetMurkPerM: remake scripts/levels/levels_presets.json preset.murk.
	static const FSharkBoundaryMurkController::FPlayableMapPreset GPlayableMapPresets[] =
	{
		// MapName                      MinX       MaxX       MinY       MaxY       fd2001  FarM   FogEndM    Turb     PresetMurk
		{ TEXT("L_AfricaReef"),        -3073.00,   2641.00,  -2041.00,   3361.00,   2.80,  120.0,  36.9000,  1.0000,  0.079 }, // rho=0.1867, d95=9.28m
		{ TEXT("L_AjantaTemple"),      -3973.00,   3097.00,  -3611.50,   1945.00,   2.90,  135.0,  28.3667,  1.0000,  0.072 }, // rho=0.1933, d95=8.96m
		{ TEXT("L_AustraliaReef"),     -1825.00,   3697.00,  -2233.00,   8521.00,   3.30,  120.0,  21.9667,  1.0000,  0.093 }, // rho=0.2200, d95=7.87m
		{ TEXT("L_CaliforniaBeach"),   -4873.00,   5701.00,  -6409.00,   3385.00,   2.40,  180.0,  22.7250,  1.0000,  0.045 }, // rho=0.1600, d95=10.83m
		{ TEXT("L_CaribicReef"),       -1993.00,   5485.00,  -1177.00,   6289.00,   3.20,  120.0,  63.1250,  1.9255,  0.090 }, // rho=0.2133, d95=8.12m (EffWall=32.78m)
		{ TEXT("L_CaribicWreck"),      -1639.00,   3049.00,  -4513.00,   3553.00,   3.30,  150.0,  27.1667,  1.0000,  0.074 }, // rho=0.2200, d95=7.87m
		{ TEXT("L_CrackCanyon"),       -5305.00,   2185.00,  -2761.00,   1249.00,   3.20,  150.0,  28.7667,  1.0000,  0.072 }, // rho=0.2133, d95=8.12m
		{ TEXT("L_CubaCaves"),         -4249.00,   3241.00,  -2521.00,   5041.00,   2.30,  120.0,  25.3000,  1.0000,  0.065 }, // rho=0.1533, d95=11.30m
		{ TEXT("L_FloridaPlatform"),    1223.00,  11113.00,   2447.00,  16129.00,   3.00,   37.5,  11.9667,  1.0000,  0.250 }, // rho=0.2000, d95=8.66m
		{ TEXT("L_HawaiiWreck"),       -1537.00,   4513.00,   -817.00,   5569.00,   2.00,   90.0,  23.1667,  1.0000,  0.075 }, // rho=0.1333, d95=12.99m
		{ TEXT("L_MontereyReef"),       -119.35,   5484.98,    360.23,   7993.87,   2.25,  120.0,  47.3000,  1.0000,  0.063 }, // rho=0.1500, d95=11.55m
		{ TEXT("L_Mystery"),            6551.00,  19729.00,  -8953.00,    121.00,   3.30,  105.0,  22.7250,  1.0000,  0.106 }, // rho=0.2200, d95=7.87m
		{ TEXT("L_PalauReef"),         -1513.00,   7297.00,  -1417.00,   9049.00,   2.40,  120.0,  24.3667,  0.9682,  0.067 }, // rho=0.1600, d95=10.83m (EffWall=25.17m)
		{ TEXT("L_RhodosTemple"),      -2137.00,   2305.00,  -2431.00,   1609.00,   3.50,   27.0,  22.2333,  1.0000,  0.250 }, // rho=0.2333, d95=7.42m
		{ TEXT("L_RockGate"),          -1489.00,   3433.00,  -1441.00,   3865.00,   2.30,  120.0,  23.8333,  1.0000,  0.065 }, // rho=0.1533, d95=11.30m
		{ TEXT("L_TahitiIsland"),      -3313.00,   3841.00,    -25.00,   4081.00,   3.20,  135.0,  36.9000,  1.0000,  0.080 }, // rho=0.2133, d95=8.12m
	};

	static constexpr int32 GPlayableMapPresetCount = UE_ARRAY_COUNT(GPlayableMapPresets);

	static double ComputeOrig2001Rho(double Fd2001)
	{
		// Prism3D GL_EXP2 fog_density at world_scale = 1.5 cm/unit (0.015 m/unit):
		// rho = (fd / 1000.0) / 0.015 = fd / 15.0 m^-1.
		return Fd2001 / 15.0;
	}

	static double ComputeOrig2001D95M(double Fd2001)
	{
		// 95% opaque visibility distance for GL_EXP2: 1 - exp(-(rho * d)^2) = 0.95 => rho * d = sqrt(ln(20)) ~= sqrt(3.0).
		const double Rho = ComputeOrig2001Rho(Fd2001);
		return (Rho > 1e-6) ? (std::sqrt(3.0) / Rho) : 10.0;
	}

	static bool ProbeScalarParam(const UMaterialInstanceDynamic* Mid, FName ParamName, float& OutVal)
	{
		if (!IsValid(Mid))
		{
			return false;
		}
		return Mid->GetScalarParameterValue(FMaterialParameterInfo(ParamName), OutVal);
	}
}

FSharkBoundaryMurkController::FSharkBoundaryMurkController() = default;

FSharkBoundaryMurkController::~FSharkBoundaryMurkController()
{
	Shutdown();
}

void FSharkBoundaryMurkController::Initialize()
{
	if (bInitialized)
	{
		return;
	}
	bInitialized = true;

	// Honor CLI opt-in flag -EnableEdgeMirrors while allowing runtime CVar shark.EdgeMirror overrides.
	if (FParse::Param(FCommandLine::Get(), TEXT("EnableEdgeMirrors")))
	{
		if (IConsoleVariable* Var = IConsoleManager::Get().FindConsoleVariable(TEXT("shark.EdgeMirror")))
		{
			Var->Set(1, ECVF_SetByCommandline);
		}
	}

	bLastEdgeMirrorEnabled = IsEdgeMirrorEnabled();
	UE_LOG(LogSharkHydrator, Log,
		TEXT("[SharkBoundaryMurk] Initialized (maps=%d, shark.EdgeMirror=%d)"),
		GPlayableMapPresetCount, bLastEdgeMirrorEnabled ? 1 : 0);
}

void FSharkBoundaryMurkController::Shutdown()
{
	ResetWorldState();
	bInitialized = false;
}

bool FSharkBoundaryMurkController::IsEdgeMirrorEnabled()
{
	return CVarSharkEdgeMirror.GetValueOnGameThread() != 0;
}

FString FSharkBoundaryMurkController::NormalizeMapName(const FString& RawName)
{
	FString Clean = RawName;
	Clean.TrimStartAndEndInline();
	Clean.ReplaceInline(TEXT("\\"), TEXT("/"));

	// Strip package directory prefix: "/Game/Shark/Maps/L_AfricaReef" -> "L_AfricaReef"
	int32 SlashIdx = INDEX_NONE;
	if (Clean.FindLastChar(TEXT('/'), SlashIdx))
	{
		Clean.RightChopInline(SlashIdx + 1, EAllowShrinking::No);
	}

	// Strip trailing ".ObjectName" if present
	int32 DotIdx = INDEX_NONE;
	if (Clean.FindChar(TEXT('.'), DotIdx))
	{
		Clean.LeftInline(DotIdx, EAllowShrinking::No);
	}

	// Strip UE PIE / streaming prefixes (e.g. "UEDPIE_0_L_AfricaReef", "UEDPC_1_L_AfricaReef")
	static const TCHAR* StreamingPrefixes[] = {
		TEXT("UEDPIE_"),
		TEXT("UEDPC_"),
		TEXT("UEDSRV_"),
	};
	for (const TCHAR* Prefix : StreamingPrefixes)
	{
		if (Clean.StartsWith(Prefix, ESearchCase::IgnoreCase))
		{
			const int32 PrefixLen = FCString::Strlen(Prefix);
			int32 UnderscoreIdx = Clean.Find(TEXT("_"), ESearchCase::CaseSensitive, ESearchDir::FromStart, PrefixLen);
			if (UnderscoreIdx != INDEX_NONE && UnderscoreIdx + 1 < Clean.Len())
			{
				Clean.RightChopInline(UnderscoreIdx + 1, EAllowShrinking::No);
			}
		}
	}

	return Clean;
}

const FSharkBoundaryMurkController::FPlayableMapPreset* FSharkBoundaryMurkController::FindPlayableMapPreset(const FString& NormalizedMapName)
{
	for (int32 i = 0; i < GPlayableMapPresetCount; ++i)
	{
		if (NormalizedMapName.Equals(GPlayableMapPresets[i].MapName, ESearchCase::IgnoreCase))
		{
			return &GPlayableMapPresets[i];
		}
	}
	return nullptr;
}

void FSharkBoundaryMurkController::ResetWorldState()
{
	bActiveOnCurrentWorld = false;
	bWasClamping = false;
	TickCounter = 0;
	ActiveWorld.Reset();
	ActiveMapName.Reset();
	ActivePreset = nullptr;
	ActiveBounds = SharkMurk::FPlayableBounds2D();
	ActiveBand = SharkMurk::FBandConfig();
	CachedEdgeMirrorActors.Reset();
	TrackedMids.Reset();
}

void FSharkBoundaryMurkController::OnWorldReady(UWorld* World, const FSharkHydratorManifest* Manifest)
{
	if (!bInitialized)
	{
		Initialize();
	}

	if (!IsValid(World) || !World->IsGameWorld())
	{
		ResetWorldState();
		return;
	}

	// Idempotent guard: both OnPostWorldInitialization and PostLoadMapWithWorld invoke OnWorldReady
	// for the same UWorld instance. Preserve tracked MIDs and avoid duplicate activation logs.
	if (bActiveOnCurrentWorld && ActiveWorld.Get() == World)
	{
		DiscoverEdgeMirrorActors(World);
		EnforceEdgeMirrorVisibility();
		return;
	}

	ResetWorldState();

	// Resolve normalized map name from package name first, falling back to world object name.
	FString RawName;
	if (UPackage* Pkg = World->GetOutermost())
	{
		RawName = Pkg->GetName();
	}
	if (RawName.IsEmpty())
	{
		RawName = World->GetName();
	}

	const FString NormName = NormalizeMapName(RawName);
	const FPlayableMapPreset* Preset = FindPlayableMapPreset(NormName);
	if (!Preset)
	{
		UE_LOG(LogSharkHydrator, Log,
			TEXT("[SharkBoundaryMurk] Skipping non-playable map '%s' (raw='%s') — menus/UI untouched."),
			*NormName, *RawName);
		return;
	}

	// Prefer bounds parsed from Content/Hydrator/hydrator_manifest.json; fall back to compiled-in 16-map table.
	SharkMurk::FPlayableBounds2D ResolvedBounds;
	const TCHAR* BoundsSource = TEXT("fallback");
	if (Manifest && Manifest->IsLoaded())
	{
		if (const FBox2D* ManifestBox = Manifest->FindMapPlayableBounds(FName(Preset->MapName)))
		{
			SharkMurk::FPlayableBounds2D Candidate;
			Candidate.MinX = ManifestBox->Min.X;
			Candidate.MaxX = ManifestBox->Max.X;
			Candidate.MinY = ManifestBox->Min.Y;
			Candidate.MaxY = ManifestBox->Max.Y;
			if (Candidate.IsValid())
			{
				ResolvedBounds = Candidate;
				BoundsSource = TEXT("manifest");
			}
		}
	}

	if (!ResolvedBounds.IsValid())
	{
		ResolvedBounds.MinX = Preset->FallbackMinX;
		ResolvedBounds.MaxX = Preset->FallbackMaxX;
		ResolvedBounds.MinY = Preset->FallbackMinY;
		ResolvedBounds.MaxY = Preset->FallbackMaxY;
	}

	ActiveWorld = World;
	ActiveMapName = Preset->MapName;
	ActivePreset = Preset;
	ActiveBounds = ResolvedBounds;
	ActiveBand = SharkMurk::ComputeAdaptiveBandConfig(ActiveBounds);
	bActiveOnCurrentWorld = true;

	DiscoverEdgeMirrorActors(World);
	bLastEdgeMirrorEnabled = IsEdgeMirrorEnabled();
	EnforceEdgeMirrorVisibility();

	const double OrigRho = ComputeOrig2001Rho(Preset->Orig2001FogDensity);
	const double OrigD95M = ComputeOrig2001D95M(Preset->Orig2001FogDensity);
	const double CanonWallM = Preset->CanonicalFogEndM / FMath::Max(Preset->CanonicalTurbidity, 0.2);

	UE_LOG(LogSharkHydrator, Log,
		TEXT("[SharkBoundaryMurk] Activated on '%s': bounds=[%.1f, %.1f] x [%.1f, %.1f] cm (%s), band=[%.1fm..%.1fm], orig2001_d95=%.2fm (fd=%.2f, rho=%.4f), interior_wall=%.2fm, edge_mirrors=%s (actors=%d)"),
		*ActiveMapName,
		ActiveBounds.MinX, ActiveBounds.MaxX, ActiveBounds.MinY, ActiveBounds.MaxY,
		BoundsSource,
		ActiveBand.OuterMarginCm / 100.0,
		ActiveBand.InnerBandCm / 100.0,
		OrigD95M,
		Preset->Orig2001FogDensity,
		OrigRho,
		CanonWallM,
		bLastEdgeMirrorEnabled ? TEXT("ENABLED") : TEXT("HIDDEN"),
		CachedEdgeMirrorActors.Num());
}

void FSharkBoundaryMurkController::OnActorSpawned(AActor* SpawnedActor)
{
	if (!bActiveOnCurrentWorld || !IsValid(SpawnedActor) || SpawnedActor->GetWorld() != ActiveWorld.Get())
	{
		return;
	}

	if (IsEdgeMirrorActor(SpawnedActor))
	{
		CachedEdgeMirrorActors.AddUnique(TWeakObjectPtr<AActor>(SpawnedActor));
		if (!IsEdgeMirrorEnabled())
		{
			SetActorEdgeMirrorHidden(SpawnedActor, true);
		}
	}
}

bool FSharkBoundaryMurkController::IsEdgeMirrorActor(const AActor* Actor)
{
	if (!IsValid(Actor))
	{
		return false;
	}

	if (Actor->ActorHasTag(GetMurkNames().Cand75EdgeMirror))
	{
		return true;
	}

	// Fallback check: inspect StaticMeshComponents for SM_<Map>_EdgeMirror in case actor tag was stripped.
	TInlineComponentArray<UStaticMeshComponent*> MeshComps;
	Actor->GetComponents<UStaticMeshComponent>(MeshComps);
	for (const UStaticMeshComponent* SMC : MeshComps)
	{
		if (IsValid(SMC))
		{
			if (const UStaticMesh* SM = SMC->GetStaticMesh())
			{
				if (SM->GetName().Contains(TEXT("EdgeMirror"), ESearchCase::IgnoreCase))
				{
					return true;
				}
			}
		}
	}

	return false;
}

void FSharkBoundaryMurkController::SetActorEdgeMirrorHidden(AActor* Actor, bool bHidden)
{
	if (!IsValid(Actor))
	{
		return;
	}

	Actor->SetActorHiddenInGame(bHidden);

	TInlineComponentArray<UPrimitiveComponent*> PrimComps;
	Actor->GetComponents<UPrimitiveComponent>(PrimComps);
	for (UPrimitiveComponent* PC : PrimComps)
	{
		if (IsValid(PC))
		{
			PC->SetVisibility(!bHidden, true);
		}
	}
}

void FSharkBoundaryMurkController::DiscoverEdgeMirrorActors(UWorld* World)
{
	CachedEdgeMirrorActors.Reset();
	if (!IsValid(World))
	{
		return;
	}

	for (TActorIterator<AActor> It(World); It; ++It)
	{
		AActor* Actor = *It;
		if (IsEdgeMirrorActor(Actor))
		{
			CachedEdgeMirrorActors.AddUnique(TWeakObjectPtr<AActor>(Actor));
		}
	}
}

void FSharkBoundaryMurkController::EnforceEdgeMirrorVisibility()
{
	const bool bEnabledNow = IsEdgeMirrorEnabled();
	const bool bToggled = (bEnabledNow != bLastEdgeMirrorEnabled);
	bLastEdgeMirrorEnabled = bEnabledNow;

	for (int32 i = CachedEdgeMirrorActors.Num() - 1; i >= 0; --i)
	{
		AActor* Actor = CachedEdgeMirrorActors[i].Get();
		if (!IsValid(Actor))
		{
			CachedEdgeMirrorActors.RemoveAtSwap(i);
			continue;
		}

		if (!bEnabledNow)
		{
			// Continuously enforce hidden state so F8 DevAction #6 ("Hide/Show Map Borders")
			// cannot re-enable mirrored skirts while boundary murk mode is active.
			if (bToggled || !Actor->IsHidden())
			{
				SetActorEdgeMirrorHidden(Actor, true);
			}
		}
		else if (bToggled)
		{
			// User explicitly re-enabled via shark.EdgeMirror 1: restore visibility once.
			SetActorEdgeMirrorHidden(Actor, false);
		}
	}
}

void FSharkBoundaryMurkController::SnapshotMidBaseline(FTrackedMidState& State)
{
	UMaterialInstanceDynamic* Mid = State.Mid.Get();
	if (!IsValid(Mid))
	{
		return;
	}

	const FMurkNames& N = GetMurkNames();
	State.bHasFogEndM = ProbeScalarParam(Mid, N.FogEndM, State.BaseFogEndM);
	State.bHasFogTurbidity = ProbeScalarParam(Mid, N.FogTurbidity, State.BaseFogTurbidity);
	State.bHasFogStartM = ProbeScalarParam(Mid, N.FogStartM, State.BaseFogStartM);
	State.bHasFogRhoPerM = ProbeScalarParam(Mid, N.FogRhoPerM, State.BaseFogRhoPerM);
	State.bHasMurkPerM = ProbeScalarParam(Mid, N.MurkPerM, State.BaseMurkPerM);
	State.bHasReplace = ProbeScalarParam(Mid, N.Replace, State.BaseReplace);
	State.bHasEdgeDistM = ProbeScalarParam(Mid, N.EdgeDistM, State.BaseEdgeDistM);
	State.bHasSnapshot = true;
}

void FSharkBoundaryMurkController::SnapshotAllTrackedMids()
{
	for (FTrackedMidState& State : TrackedMids)
	{
		SnapshotMidBaseline(State);
	}
}

void FSharkBoundaryMurkController::TrackMidIfRelevant(UMaterialInstanceDynamic* Mid, bool bIsGmDevMid, bool bIsSurfaceMid)
{
	if (!IsValid(Mid))
	{
		return;
	}

	for (FTrackedMidState& Existing : TrackedMids)
	{
		if (Existing.Mid.Get() == Mid)
		{
			Existing.bIsGmDevMid |= bIsGmDevMid;
			Existing.bIsSurfaceMid |= bIsSurfaceMid;
			return;
		}
	}

	// Only track MIDs that actually expose at least one underwater fog/murk parameter.
	FTrackedMidState State;
	State.Mid = Mid;
	State.bIsGmDevMid = bIsGmDevMid;
	State.bIsSurfaceMid = bIsSurfaceMid;
	SnapshotMidBaseline(State);

	const bool bHasAnyFogParam =
		State.bHasFogEndM
		|| State.bHasFogRhoPerM
		|| State.bHasMurkPerM
		|| State.bHasEdgeDistM;

	if (bHasAnyFogParam)
	{
		TrackedMids.Add(MoveTemp(State));
	}
}

void FSharkBoundaryMurkController::RefreshTrackedMids(UWorld* World, AGameModeBase* GM, bool bScanPostProcessVolumes)
{
	// Prune GC'd weak pointers.
	for (int32 i = TrackedMids.Num() - 1; i >= 0; --i)
	{
		if (!TrackedMids[i].Mid.IsValid())
		{
			TrackedMids.RemoveAtSwap(i);
		}
	}

	// 1. Direct BP_SharkGameMode MID references (created by _m_fog and DevInit in BeginPlay).
	if (IsValid(GM))
	{
		const FMurkNames& N = GetMurkNames();
		TrackMidIfRelevant(ReadMidProp(GM, N.DevPPMid),   /*bIsGmDevMid=*/true,  /*bIsSurfaceMid=*/false);
		TrackMidIfRelevant(ReadMidProp(GM, N.DevSFMid),   /*bIsGmDevMid=*/true,  /*bIsSurfaceMid=*/true);
		TrackMidIfRelevant(ReadMidProp(GM, N.DevScatMid), /*bIsGmDevMid=*/true,  /*bIsSurfaceMid=*/false);
		TrackMidIfRelevant(ReadMidProp(GM, N.ModMID),     /*bIsGmDevMid=*/false, /*bIsSurfaceMid=*/false);
	}

	// 2. Scan active PostProcessVolumes for any other underwater PP MIDs (e.g. mod/custom blendables).
	if (bScanPostProcessVolumes && IsValid(World))
	{
		for (TActorIterator<APostProcessVolume> It(World); It; ++It)
		{
			const APostProcessVolume* PPV = *It;
			if (!IsValid(PPV))
			{
				continue;
			}
			for (const FWeightedBlendable& Blendable : PPV->Settings.WeightedBlendables.Array)
			{
				if (Blendable.Weight > 0.0f)
				{
					if (UMaterialInstanceDynamic* BlendMid = Cast<UMaterialInstanceDynamic>(Blendable.Object))
					{
						TrackMidIfRelevant(BlendMid, /*bIsGmDevMid=*/false, /*bIsSurfaceMid=*/false);
					}
				}
			}
		}
	}
}

void FSharkBoundaryMurkController::RestoreInteriorParameters(AGameModeBase* GM)
{
	float DevFogEndM = 0.0f;
	const bool bHasDevFogEnd = ReadGameModeDevFogEndM(GM, DevFogEndM);

	const FMurkNames& N = GetMurkNames();
	for (const FTrackedMidState& State : TrackedMids)
	{
		UMaterialInstanceDynamic* Mid = State.Mid.Get();
		if (!IsValid(Mid) || !State.bHasSnapshot)
		{
			continue;
		}

		if (State.bHasFogEndM)
		{
			const float RestoreFogEndM = (State.bIsGmDevMid && bHasDevFogEnd) ? DevFogEndM : State.BaseFogEndM;
			Mid->SetScalarParameterValue(N.FogEndM, RestoreFogEndM);
		}
		if (State.bHasFogTurbidity)
		{
			Mid->SetScalarParameterValue(N.FogTurbidity, State.BaseFogTurbidity);
		}
		if (State.bHasFogStartM)
		{
			Mid->SetScalarParameterValue(N.FogStartM, State.BaseFogStartM);
		}
		if (State.bHasFogRhoPerM)
		{
			Mid->SetScalarParameterValue(N.FogRhoPerM, State.BaseFogRhoPerM);
		}
		if (State.bHasMurkPerM)
		{
			Mid->SetScalarParameterValue(N.MurkPerM, State.BaseMurkPerM);
		}
		if (State.bHasReplace)
		{
			Mid->SetScalarParameterValue(N.Replace, State.BaseReplace);
		}
		if (State.bHasEdgeDistM)
		{
			Mid->SetScalarParameterValue(N.EdgeDistM, State.BaseEdgeDistM);
		}
	}
}

bool FSharkBoundaryMurkController::ReadGameModeDevFogEndM(const AGameModeBase* GM, float& OutFogEndM) const
{
	if (!IsValid(GM))
	{
		return false;
	}

	const FMurkNames& N = GetMurkNames();
	bool bDevReady = false;
	if (!ReadBoolProp(GM, N.DevReady, bDevReady) || !bDevReady)
	{
		return false;
	}

	float Val = 0.0f;
	if (ReadFloatArrayElem(GM, N.DevVals, DevValsFogEndIndex, Val) && FMath::IsFinite(Val) && Val > 0.1f)
	{
		OutFogEndM = Val;
		return true;
	}

	return false;
}

float FSharkBoundaryMurkController::ResolveWaterSurfaceZ(const AGameModeBase* GM) const
{
	const FMurkNames& N = GetMurkNames();
	float SurfaceZ = 37.5f; // Canonical surf_z across all 16 levels (scripts/levels/levels_presets.json)
	if (IsValid(GM) && ReadFloatProp(GM, N.WaterSurfaceZ, SurfaceZ) && FMath::IsFinite(SurfaceZ))
	{
		return SurfaceZ;
	}

	for (const FTrackedMidState& State : TrackedMids)
	{
		float MidSurfZ = 37.5f;
		if (ProbeScalarParam(State.Mid.Get(), N.SurfaceZ, MidSurfZ) && FMath::IsFinite(MidSurfZ))
		{
			return MidSurfZ;
		}
	}

	return 37.5f;
}

void FSharkBoundaryMurkController::OnWorldPostActorTick(UWorld* World, ELevelTick TickType, float DeltaSeconds)
{
	if (!bActiveOnCurrentWorld || !ActivePreset || !IsValid(World) || World != ActiveWorld.Get())
	{
		return;
	}

	++TickCounter;

	// 1. Enforce EdgeMirror hidden/visible state (runs even when paused in F8 Dev Studio).
	EnforceEdgeMirrorVisibility();

	// 2. Discover/maintain live underwater MIDs (DevPPMid, DevSFMid, DevScatMid, ModMID, PPV blendables).
	AGameModeBase* GM = World->GetAuthGameMode();
	const bool bShouldScanPPVs = (TrackedMids.Num() == 0) || (TickCounter <= 5) || ((TickCounter % 60) == 0);
	RefreshTrackedMids(World, GM, bShouldScanPPVs);

	if (TrackedMids.Num() == 0)
	{
		return;
	}

	// 3. Read active camera position (covers first-person, third-person, noclip, and death camera).
	FVector CamLoc = FVector::ZeroVector;
	bool bHasCamera = false;
	if (APlayerController* PC = World->GetFirstPlayerController())
	{
		if (IsValid(PC->PlayerCameraManager))
		{
			CamLoc = PC->PlayerCameraManager->GetCameraLocation();
			bHasCamera = true;
		}
		else if (APawn* Pawn = PC->GetPawn())
		{
			CamLoc = Pawn->GetActorLocation();
			bHasCamera = true;
		}
	}

	if (!bHasCamera)
	{
		return;
	}

	// 4. Evaluate distance-to-boundary blend factor (strictly settings-independent).
	const float WaterSurfaceZ = ResolveWaterSurfaceZ(GM);
	const bool bCameraWellAboveWater = (CamLoc.Z > WaterSurfaceZ + 60.0f);

	const SharkMurk::FBlendFactor Factor = SharkMurk::ComputeBlendFactor(
		CamLoc.X, CamLoc.Y, ActiveBounds, ActiveBand);
	const bool bShouldClamp = (!bCameraWellAboveWater) && (Factor.T > 1e-5);

	// Interior & above-water guarantee:
	//   - When returning from the boundary band to interior (or rising above water), restore
	//     every MID cleanly ONCE.
	//   - While staying in the interior, DO NOT modify any MID parameter.
	if (!bShouldClamp)
	{
		if (bWasClamping)
		{
			RestoreInteriorParameters(GM);
			bWasClamping = false;
		}
		return;
	}

	// Entering boundary band from clean interior: snapshot live MID values before first write
	// so returning to the interior restores the exact pre-band state.
	if (!bWasClamping)
	{
		SnapshotAllTrackedMids();
		bWasClamping = true;
	}

	float DevFogEndM = 0.0f;
	const bool bHasDevFogEnd = ReadGameModeDevFogEndM(GM, DevFogEndM);

	const double OrigRho = ComputeOrig2001Rho(ActivePreset->Orig2001FogDensity);
	const double OrigD95M = ComputeOrig2001D95M(ActivePreset->Orig2001FogDensity);
	const double OrigMurkPerM = (OrigD95M > 1e-3) ? (3.5 / OrigD95M) : 0.35;
	const double CanonEffWallM = ActivePreset->CanonicalFogEndM / FMath::Max(ActivePreset->CanonicalTurbidity, 0.2);

	// 5. Apply smooth, un-bypassable boundary murk across every active underwater MID
	//    (terrain/objects/horizon PP, water underside surface, pre-fog scatter blur, and mod MIDs).
	for (const FTrackedMidState& State : TrackedMids)
	{
		UMaterialInstanceDynamic* Mid = State.Mid.Get();
		if (!IsValid(Mid) || !State.bHasSnapshot)
		{
			continue;
		}

		const double CanonTurb = State.bIsSurfaceMid
			? (State.bHasFogTurbidity ? FMath::Max(static_cast<double>(State.BaseFogTurbidity), 0.2) : ActivePreset->CanonicalTurbidity)
			: FMath::Max(ActivePreset->CanonicalTurbidity, 0.2);

		SharkMurk::FVisibilityParams CanonicalInterior;
		CanonicalInterior.FogTurbidity = CanonTurb;
		CanonicalInterior.FogEndM = CanonEffWallM * CanonTurb;
		CanonicalInterior.FogStartM = State.bHasFogStartM ? FMath::Max(0.0, static_cast<double>(State.BaseFogStartM)) : 2.0;
		CanonicalInterior.MurkPerM = ActivePreset->PresetMurkPerM;
		CanonicalInterior.FogRhoPerM = FMath::Min(OrigRho, FMath::Max(ActivePreset->PresetMurkPerM, 0.05));
		CanonicalInterior.MurkReplace = State.bHasReplace ? FMath::Clamp(static_cast<double>(State.BaseReplace), 0.0, 1.0) : 0.80;
		CanonicalInterior.EdgeDistM = FMath::Max(ActivePreset->Orig2001FarM, CanonEffWallM);
		CanonicalInterior.DepthDarkenPerM = 0.012;

		SharkMurk::FVisibilityParams OriginalMurk;
		OriginalMurk.FogTurbidity = CanonTurb;
		OriginalMurk.FogEndM = OrigD95M * CanonTurb; // Ensures EffectiveFogWallM == OrigD95M on every map (incl. L_CaribicReef!)
		OriginalMurk.FogStartM = FMath::Min(1.5, OriginalMurk.FogEndM * 0.25);
		OriginalMurk.MurkPerM = OrigMurkPerM;
		OriginalMurk.FogRhoPerM = OrigRho;
		OriginalMurk.MurkReplace = 1.0;
		OriginalMurk.EdgeDistM = OrigD95M;
		OriginalMurk.DepthDarkenPerM = CanonicalInterior.DepthDarkenPerM;

		SharkMurk::FVisibilityParams UserParams = CanonicalInterior;
		if (State.bHasFogEndM)
		{
			UserParams.FogEndM = (State.bIsGmDevMid && bHasDevFogEnd)
				? static_cast<double>(DevFogEndM)
				: static_cast<double>(State.BaseFogEndM);
		}
		if (State.bHasFogTurbidity)
		{
			UserParams.FogTurbidity = FMath::Max(static_cast<double>(State.BaseFogTurbidity), 0.2);
		}
		if (State.bHasFogStartM)
		{
			UserParams.FogStartM = FMath::Max(0.0, static_cast<double>(State.BaseFogStartM));
		}
		if (State.bHasFogRhoPerM)
		{
			UserParams.FogRhoPerM = FMath::Max(0.0, static_cast<double>(State.BaseFogRhoPerM));
		}
		if (State.bHasMurkPerM)
		{
			UserParams.MurkPerM = FMath::Max(0.0, static_cast<double>(State.BaseMurkPerM));
		}
		if (State.bHasReplace)
		{
			UserParams.MurkReplace = FMath::Clamp(static_cast<double>(State.BaseReplace), 0.0, 1.0);
		}
		if (State.bHasEdgeDistM)
		{
			UserParams.EdgeDistM = FMath::Max(0.5, static_cast<double>(State.BaseEdgeDistM));
		}

		const SharkMurk::FBlendResult Blend = SharkMurk::EvaluateBoundaryMurk(
			CamLoc.X, CamLoc.Y, ActiveBounds, ActiveBand,
			CanonicalInterior, OriginalMurk, UserParams);

		const FMurkNames& N = GetMurkNames();
		if (State.bHasFogEndM)
		{
			Mid->SetScalarParameterValue(N.FogEndM, static_cast<float>(Blend.Blended.FogEndM));
		}
		if (State.bHasFogTurbidity)
		{
			Mid->SetScalarParameterValue(N.FogTurbidity, static_cast<float>(Blend.Blended.FogTurbidity));
		}
		if (State.bHasFogStartM)
		{
			// Guarantee FogStartM < FogEndM so HLSL smoothstep(FgS, FgE, ...) never degenerates.
			const float MaxSafeStart = FMath::Max(0.0f, static_cast<float>(Blend.Blended.FogEndM) - 0.5f);
			const float SafeStartM = FMath::Clamp(static_cast<float>(Blend.Blended.FogStartM), 0.0f, MaxSafeStart);
			Mid->SetScalarParameterValue(N.FogStartM, SafeStartM);
		}
		if (State.bHasFogRhoPerM)
		{
			Mid->SetScalarParameterValue(N.FogRhoPerM, static_cast<float>(Blend.Blended.FogRhoPerM));
		}
		if (State.bHasMurkPerM)
		{
			Mid->SetScalarParameterValue(N.MurkPerM, static_cast<float>(Blend.Blended.MurkPerM));
		}
		if (State.bHasReplace)
		{
			Mid->SetScalarParameterValue(N.Replace, static_cast<float>(Blend.Blended.MurkReplace));
		}
		if (State.bHasEdgeDistM)
		{
			Mid->SetScalarParameterValue(N.EdgeDistM, static_cast<float>(Blend.Blended.EdgeDistM));
		}
	}
}

// ----------------------------------------------------------------------------
// UE 5.8 Blueprint Reflection Helpers
// ----------------------------------------------------------------------------

bool FSharkBoundaryMurkController::ReadBoolProp(const UObject* Obj, FName PropName, bool& OutVal)
{
	if (!IsValid(Obj))
	{
		return false;
	}
	if (const FBoolProperty* Prop = FindFProperty<FBoolProperty>(Obj->GetClass(), PropName))
	{
		OutVal = Prop->GetPropertyValue_InContainer(Obj);
		return true;
	}
	return false;
}

bool FSharkBoundaryMurkController::ReadFloatProp(const UObject* Obj, FName PropName, float& OutVal)
{
	if (!IsValid(Obj))
	{
		return false;
	}
	if (const FNumericProperty* NumProp = FindFProperty<FNumericProperty>(Obj->GetClass(), PropName))
	{
		if (NumProp->IsFloatingPoint())
		{
			OutVal = static_cast<float>(NumProp->GetFloatingPointPropertyValue(NumProp->ContainerPtrToValuePtr<void>(Obj)));
			return true;
		}
	}
	return false;
}

bool FSharkBoundaryMurkController::ReadFloatArrayElem(const UObject* Obj, FName ArrayPropName, int32 Index, float& OutVal)
{
	if (!IsValid(Obj) || Index < 0)
	{
		return false;
	}
	if (const FArrayProperty* ArrProp = FindFProperty<FArrayProperty>(Obj->GetClass(), ArrayPropName))
	{
		if (const FNumericProperty* InnerNum = CastField<FNumericProperty>(ArrProp->Inner))
		{
			if (InnerNum->IsFloatingPoint())
			{
				FScriptArrayHelper Helper(ArrProp, ArrProp->ContainerPtrToValuePtr<void>(Obj));
				if (Index < Helper.Num())
				{
					OutVal = static_cast<float>(InnerNum->GetFloatingPointPropertyValue(Helper.GetRawPtr(Index)));
					return true;
				}
			}
		}
	}
	return false;
}

UMaterialInstanceDynamic* FSharkBoundaryMurkController::ReadMidProp(const UObject* Obj, FName PropName)
{
	if (!IsValid(Obj))
	{
		return nullptr;
	}
	if (const FObjectPropertyBase* ObjProp = FindFProperty<FObjectPropertyBase>(Obj->GetClass(), PropName))
	{
		UObject* RawObj = ObjProp->GetObjectPropertyValue_InContainer(Obj);
		return Cast<UMaterialInstanceDynamic>(RawObj);
	}
	return nullptr;
}
