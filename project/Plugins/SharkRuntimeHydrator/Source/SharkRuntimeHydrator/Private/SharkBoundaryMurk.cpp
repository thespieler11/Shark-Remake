#include "SharkBoundaryMurk.h"
#include "SharkHydratorManifest.h"
#include "SharkHydratorTypes.h"
#include "SharkStartMapQA.h"

#include "Camera/CameraComponent.h"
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
#include "Materials/MaterialParameterCollection.h"
#include "Materials/MaterialParameterCollectionInstance.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "UObject/UObjectIterator.h"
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
		// Material scalar & vector parameter names matching M_PP_Water_Stack, M_PP_Water_Faithful,
		// M_WaterSurface_Faithful, and M_PP_Scatter.
		FName FogEndM         = FName(TEXT("FogEndM"));
		FName FogTurbidity    = FName(TEXT("FogTurbidity"));
		FName FogStartM       = FName(TEXT("FogStartM"));
		FName FogRhoPerM      = FName(TEXT("FogRhoPerM"));
		FName MurkPerM        = FName(TEXT("MurkPerM"));
		FName Replace         = FName(TEXT("Replace"));
		FName EdgeDistM       = FName(TEXT("EdgeDistM"));
		FName DepthDarkenPerM = FName(TEXT("DepthDarkenPerM"));
		FName CamDarkPerM     = FName(TEXT("CamDarkPerM"));
		FName MurkShallow     = FName(TEXT("MurkShallow"));
		FName MurkDeep        = FName(TEXT("MurkDeep"));
		FName SurfaceZ        = FName(TEXT("SurfaceZ"));

		// MPC_DiveLight scalar parameter names (scripts/core_build/divelight_g.py, s2_test.py).
		FName AbyssStartM  = FName(TEXT("AbyssStartM"));
		FName AbyssGradStr = FName(TEXT("AbyssGradStr"));
		FName SurfFogK     = FName(TEXT("SurfFogK"));
		FName WorldBriK    = FName(TEXT("WorldBriK"));

		// BP_SharkGameMode reflection property names (from scripts/core_build/s2_test.py).
		FName DevReady          = FName(TEXT("DevReady"));
		FName DevVals           = FName(TEXT("DevVals"));
		FName DevPPMid          = FName(TEXT("DevPPMid"));
		FName DevSFMid          = FName(TEXT("DevSFMid"));
		FName DevScatMid        = FName(TEXT("DevScatMid"));
		FName DevMPC            = FName(TEXT("DevMPC"));
		FName ModMID            = FName(TEXT("ModMID"));
		FName WaterSurfaceZ     = FName(TEXT("WaterSurfaceZ"));
		FName Cand75EdgeMirror  = FName(TEXT("Cand75EdgeMirror"));
		FName SharkOobBackdrop  = FName(TEXT("SharkOobBackdrop"));
	};

	static const FMurkNames& GetMurkNames()
	{
		static const FMurkNames Names;
		return Names;
	}

	// Indices into BP_SharkGameMode::DevVals (44-element array, scripts/core_build/s2_test.py:1100-1243).
	static constexpr int32 DevValsFogBriIndex       = 8;
	static constexpr int32 DevValsFogRIndex         = 9;
	static constexpr int32 DevValsFogGIndex         = 10;
	static constexpr int32 DevValsFogBIndex         = 11;
	static constexpr int32 DevValsDeepRatioIndex    = 12;
	static constexpr int32 DevValsFogEndIndex       = 13;
	static constexpr int32 DevValsDepthDarkenIndex  = 14;
	static constexpr int32 DevValsWorldBriKIndex    = 16;
	static constexpr int32 DevValsSurfFogKIndex     = 25;
	static constexpr int32 DevValsAbyssStartMIndex  = 32;
	static constexpr int32 DevValsAbyssGradStrIndex = 33;

	// Complete 16-map compiled-in preset & fallback bounds table.
	// Strictly excludes L_MainMenu (map_ui) and L_SunkenCity so menus/UI and cut maps are never modified.
	//
	// Data provenance:
	//   - FallbackMinX/MaxX/MinY/MaxY (cm): exact PlayerBounds_Orig pb_world_xy exported in
	//     Content/Hydrator/hydrator_manifest.json (used only if manifest is absent or missing a map).
	//   - Orig2001FogDensity (fd) & Orig2001FogR/G/B: original 2001 Shark! Hunting the Great White
	//     world.scr water_bell fog_density & linear sRGB->linear fog_color (Prism3D GL_EXP2 at 1.5 cm/unit:
	//       rho = fd / 1000.0 / 0.015 = fd / 15.0 m^-1,
	//       95% opaque visibility distance d95 = sqrt(3.0) / rho = 7.42 m .. 12.99 m).
	//     Recorded verbatim in tools/prism3d/export_ue5.py (water_bell parser) and legacy fog_pass.py.
	//   - Orig2001FarM: Prism3D far clip FAR * 1.5 / 100.0 from scripts/levels/level_build.py.
	//   - CanonicalFogEndM / DepthDarkenPerM / WorldBriK / AbyssStartM / AbyssGradStr / SurfFogK:
	//     remake enhanced _R31_BAKED_PRESETS[lvl] indices [13], [14], [16], [32], [33], [25] in s2_test.py:6742-6758.
	//   - CanonicalTurbidity: remake MI_PP_Water FogTurbidity (scripts/stage/v105_pre_fog_blur_pp.py).
	//   - PresetMurkPerM: remake scripts/levels/levels_presets.json preset.murk.
	static const FSharkBoundaryMurkController::FPlayableMapPreset GPlayableMapPresets[] =
	{
		// MapName                      MinX       MaxX       MinY       MaxY       fd2001  FarM   FogEndM    Turb     PresetMurk AbyssStartM AbyssGradStr SurfFogK  DepthDark  WorldBriK  Fog2001R  Fog2001G  Fog2001B
		{ TEXT("L_AfricaReef"),        -3073.00,   2641.00,  -2041.00,   3361.00,   2.80,  120.0,  36.9000,  1.0000,  0.079,      0.000000,   2.000000,    0.074600, 0.1529,    1.1509,    0.0000,   0.0782,   0.0630 }, // d95=9.28m
		{ TEXT("L_AjantaTemple"),      -3973.00,   3097.00,  -3611.50,   1945.00,   2.90,  135.0,  28.3667,  1.0000,  0.072,      4.478261,   1.053623,    0.000000, 0.1367,    1.0654,    0.0000,   0.0452,   0.0343 }, // d95=8.96m
		{ TEXT("L_AustraliaReef"),     -1825.00,   3697.00,  -2233.00,   8521.00,   3.30,  120.0,  21.9667,  1.0000,  0.093,     14.000000,   0.750000,    0.808000, 0.0000,    1.0654,    0.0000,   0.0331,   0.0382 }, // d95=7.87m
		{ TEXT("L_CaliforniaBeach"),   -4873.00,   5701.00,  -6409.00,   3385.00,   2.40,  180.0,  22.7250,  1.0000,  0.045,      0.000000,   2.000000,    0.000000, 0.0000,    1.7500,    0.0152,   0.1095,   0.1046 }, // d95=10.83m
		{ TEXT("L_CaribicReef"),       -1993.00,   5485.00,  -1177.00,   6289.00,   3.20,  120.0,  63.1250,  1.9255,  0.090,      0.000000,   1.042000,    0.000000, 0.0126,    0.3728,    0.0000,   0.0497,   0.0612 }, // d95=8.12m (EffWall=32.78m)
		{ TEXT("L_CaribicWreck"),      -1639.00,   3049.00,  -4513.00,   3553.00,   3.30,  150.0,  27.1667,  1.0000,  0.074,      0.000000,   1.395652,    0.000000, 0.0271,    0.6721,    0.0000,   0.0356,   0.0612 }, // d95=7.87m
		{ TEXT("L_CrackCanyon"),       -5305.00,   2185.00,  -2761.00,   1249.00,   3.20,  150.0,  28.7667,  1.0000,  0.072,      0.000000,   1.088406,    0.000000, 0.0230,    0.1505,    0.0000,   0.0000,   0.0242 }, // d95=8.12m
		{ TEXT("L_CubaCaves"),         -4249.00,   3241.00,  -2521.00,   5041.00,   2.30,  120.0,  25.3000,  1.0000,  0.065,     14.000000,   0.750000,    0.000000, 0.0000,    0.7747,    0.0000,   0.0561,   0.0823 }, // d95=11.30m
		{ TEXT("L_FloridaPlatform"),    1223.00,  11113.00,   2447.00,  16129.00,   3.00,   37.5,  11.9667,  1.0000,  0.250,     14.000000,   0.750000,    0.000000, 0.0068,    0.0821,    0.0012,   0.0021,   0.0048 }, // d95=8.66m
		{ TEXT("L_HawaiiWreck"),       -1537.00,   4513.00,   -817.00,   5569.00,   2.00,   90.0,  23.1667,  1.0000,  0.075,      0.000000,   1.685500,    0.512300, 0.0000,    0.5695,    0.0000,   0.0222,   0.0284 }, // d95=12.99m
		{ TEXT("L_MontereyReef"),       -119.35,   5484.98,    360.23,   7993.87,   2.25,  120.0,  47.3000,  1.0000,  0.063,      0.000000,   2.000000,    1.000000, 0.1732,    1.4929,    0.0000,   0.0382,   0.0482 }, // d95=11.55m
		{ TEXT("L_Mystery"),            6551.00,  19729.00,  -8953.00,    121.00,   3.30,  105.0,  22.7250,  1.0000,  0.106,      3.782609,   0.750000,    0.000000, 0.0041,    1.4929,    0.0000,   0.0152,   0.0242 }, // d95=7.87m
		{ TEXT("L_PalauReef"),         -1513.00,   7297.00,  -1417.00,   9049.00,   2.40,  120.0,  24.3667,  0.9682,  0.067,     14.000000,   0.750000,    0.000000, 0.2000,    0.1419,    0.0000,   0.0356,   0.0452 }, // d95=10.83m (EffWall=25.17m)
		{ TEXT("L_RhodosTemple"),      -2137.00,   2305.00,  -2431.00,   1609.00,   3.50,   27.0,  22.2333,  1.0000,  0.250,     14.000000,   0.750000,    0.506522, 0.0000,    0.9371,    0.0000,   0.0262,   0.0331 }, // d95=7.42m
		{ TEXT("L_RockGate"),          -1489.00,   3433.00,  -1441.00,   3865.00,   2.30,  120.0,  23.8333,  1.0000,  0.065,     14.000000,   0.750000,    0.000000, 0.0000,    2.7926,    0.0000,   0.0343,   0.0423 }, // d95=11.30m
		{ TEXT("L_TahitiIsland"),      -3313.00,   3841.00,    -25.00,   4081.00,   3.20,  135.0,  36.9000,  1.0000,  0.080,      0.000000,   2.000000,    0.103623, 0.0225,    3.0000,    0.0000,   0.0513,   0.0452 }, // d95=8.12m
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

	static bool ProbeScalarParam(const UMaterialInterface* Mat, FName ParamName, float& OutVal)
	{
		if (!IsValid(Mat))
		{
			return false;
		}
		return Mat->GetScalarParameterValue(FMaterialParameterInfo(ParamName), OutVal);
	}

	static bool ProbeVectorParam(const UMaterialInterface* Mat, FName ParamName, FLinearColor& OutVal)
	{
		if (!IsValid(Mat))
		{
			return false;
		}
		return Mat->GetVectorParameterValue(FMaterialParameterInfo(ParamName), OutVal);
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
	bLoggedTrackedMidsSummary = false;
	bLoggedEdgeClampSample = false;
	bSeenDevReady = false;
	bHasOobBackdropVisibilityState = false;
	bLastOobBackdropHidden = true;
	bHasMpcSnapshot = false;
	TickCounter = 0;
	WorldElapsedSec = 0.0;
	ActiveWorld.Reset();
	ActiveMapName.Reset();
	ActiveBoundsSource.Reset();
	ActivePreset = nullptr;
	ActiveBounds = SharkMurk::FPlayableBounds2D();
	ActiveBand = SharkMurk::FBandConfig();
	LastBlendFactor = SharkMurk::FBlendFactor();
	MeasuredMinOpenOverhangM = 0.0;
	LastEffectiveWallM = 0.0;
	CachedDevMpc.Reset();
	BaseAbyssStartM = 14.0f;
	BaseAbyssGradStr = 0.75f;
	BaseSurfFogK = 0.0f;
	BaseWorldBriK = 1.0f;
	CachedEdgeMirrorActors.Reset();
	CachedEdgeMirrorComponents.Reset();
	CachedOobBackdropComponents.Reset();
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
		EnforceEdgeMirrorVisibility(World);
		DiscoverOobBackdropComponents(World);
		MeasureTerrainOverhangBounds(World);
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
	ActiveBoundsSource = BoundsSource;
	ActivePreset = Preset;
	ActiveBounds = ResolvedBounds;
	ActiveBand = SharkMurk::ComputeAdaptiveBandConfig(ActiveBounds);
	LastBlendFactor = SharkMurk::FBlendFactor();
	bActiveOnCurrentWorld = true;

	DiscoverEdgeMirrorActors(World);
	bLastEdgeMirrorEnabled = IsEdgeMirrorEnabled();
	EnforceEdgeMirrorVisibility(World);
	DiscoverOobBackdropComponents(World);
	MeasureTerrainOverhangBounds(World);

	const double OrigRho = ComputeOrig2001Rho(Preset->Orig2001FogDensity);
	const double RawOrigD95M = ComputeOrig2001D95M(Preset->Orig2001FogDensity);
	const double EffWallM = SharkMurk::ComputeEffectiveBoundaryWallM(RawOrigD95M, MeasuredMinOpenOverhangM);
	LastEffectiveWallM = EffWallM;
	const double CanonWallM = Preset->CanonicalFogEndM / FMath::Max(Preset->CanonicalTurbidity, 0.2);

	UE_LOG(LogSharkHydrator, Log,
		TEXT("[SharkBoundaryMurk] Activated on '%s': bounds=[%.1f, %.1f] x [%.1f, %.1f] cm (%s), band=[%.1fm..%.1fm], raw_d95=%.2fm (fd=%.2f, rho=%.4f), eff_wall=%.2fm (overhang=%.2fm), interior_wall=%.2fm, canon_abyss=(start=%.1fm, grad=%.2f), edge_mirrors=%s (actors=%d, comps=%d), oob_backdrops=%d"),
		*ActiveMapName,
		ActiveBounds.MinX, ActiveBounds.MaxX, ActiveBounds.MinY, ActiveBounds.MaxY,
		BoundsSource,
		ActiveBand.OuterMarginCm / 100.0,
		ActiveBand.InnerBandCm / 100.0,
		RawOrigD95M,
		Preset->Orig2001FogDensity,
		OrigRho,
		EffWallM,
		MeasuredMinOpenOverhangM,
		CanonWallM,
		Preset->CanonicalAbyssStartM,
		Preset->CanonicalAbyssGradStr,
		bLastEdgeMirrorEnabled ? TEXT("ENABLED") : TEXT("HIDDEN"),
		CachedEdgeMirrorActors.Num(),
		CachedEdgeMirrorComponents.Num(),
		CachedOobBackdropComponents.Num());
}

void FSharkBoundaryMurkController::OnWorldHydrated(UWorld* World)
{
	if (!bActiveOnCurrentWorld || !IsValid(World) || World != ActiveWorld.Get())
	{
		return;
	}

	// Re-discover and force hidden state AFTER mesh hydration & RefreshWorldMeshComponents recreate render states!
	DiscoverEdgeMirrorActors(World);
	if (!IsEdgeMirrorEnabled())
	{
		for (const TWeakObjectPtr<AActor>& WeakActor : CachedEdgeMirrorActors)
		{
			if (AActor* Actor = WeakActor.Get())
			{
				SetActorEdgeMirrorHidden(Actor, true);
			}
		}
		for (const TWeakObjectPtr<UPrimitiveComponent>& WeakComp : CachedEdgeMirrorComponents)
		{
			if (UPrimitiveComponent* Comp = WeakComp.Get())
			{
				SetComponentEdgeMirrorHidden(Comp, true);
			}
		}
	}

	DiscoverOobBackdropComponents(World);
	const double PrevOverhang = MeasuredMinOpenOverhangM;
	MeasureTerrainOverhangBounds(World);
	if (ActivePreset)
	{
		LastEffectiveWallM = SharkMurk::ComputeEffectiveBoundaryWallM(
			ComputeOrig2001D95M(ActivePreset->Orig2001FogDensity), MeasuredMinOpenOverhangM);
	}

	if (ActivePreset && (FMath::Abs(MeasuredMinOpenOverhangM - PrevOverhang) > 0.05 || CachedOobBackdropComponents.Num() > 0 || CachedEdgeMirrorComponents.Num() > 0))
	{
		const double RawOrigD95M = ComputeOrig2001D95M(ActivePreset->Orig2001FogDensity);
		const double EffWallM = SharkMurk::ComputeEffectiveBoundaryWallM(RawOrigD95M, MeasuredMinOpenOverhangM);
		UE_LOG(LogSharkHydrator, Log,
			TEXT("[SharkBoundaryMurk] Post-hydration sync on '%s': eff_wall=%.2fm (raw_d95=%.2fm, overhang=%.2fm), edge_mirrors=(actors=%d, comps=%d, hidden=%d), oob_backdrops=%d"),
			*ActiveMapName,
			EffWallM,
			RawOrigD95M,
			MeasuredMinOpenOverhangM,
			CachedEdgeMirrorActors.Num(),
			CachedEdgeMirrorComponents.Num(),
			IsEdgeMirrorEnabled() ? 0 : 1,
			CachedOobBackdropComponents.Num());
	}
}

void FSharkBoundaryMurkController::OnLevelAddedToWorld(UWorld* World)
{
	if (!bActiveOnCurrentWorld || !IsValid(World) || World != ActiveWorld.Get())
	{
		return;
	}

	DiscoverEdgeMirrorActors(World);
	EnforceEdgeMirrorVisibility(World);
	DiscoverOobBackdropComponents(World);
	MeasureTerrainOverhangBounds(World);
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
		TInlineComponentArray<UPrimitiveComponent*> PrimComps;
		SpawnedActor->GetComponents<UPrimitiveComponent>(PrimComps);
		for (UPrimitiveComponent* PC : PrimComps)
		{
			if (IsValid(PC))
			{
				CachedEdgeMirrorComponents.AddUnique(TWeakObjectPtr<UPrimitiveComponent>(PC));
			}
		}
		if (!IsEdgeMirrorEnabled())
		{
			SetActorEdgeMirrorHidden(SpawnedActor, true);
		}
	}

	// Also catch any dynamically attached/spawned SharkOobBackdrop components.
	const FName OobTag = GetMurkNames().SharkOobBackdrop;
	TInlineComponentArray<UStaticMeshComponent*> MeshComps;
	SpawnedActor->GetComponents<UStaticMeshComponent>(MeshComps);
	for (UStaticMeshComponent* SMC : MeshComps)
	{
		if (IsValid(SMC) && SMC->ComponentHasTag(OobTag))
		{
			CachedOobBackdropComponents.AddUnique(TWeakObjectPtr<UStaticMeshComponent>(SMC));
		}
	}
}

bool FSharkBoundaryMurkController::IsEdgeMirrorComponent(const UPrimitiveComponent* Comp)
{
	if (!IsValid(Comp) || Comp->IsTemplate())
	{
		return false;
	}

	if (Comp->ComponentHasTag(GetMurkNames().Cand75EdgeMirror))
	{
		return true;
	}

	if (Comp->GetName().Contains(TEXT("EdgeMirror"), ESearchCase::IgnoreCase))
	{
		return true;
	}

	if (const UStaticMeshComponent* SMC = Cast<UStaticMeshComponent>(Comp))
	{
		if (const UStaticMesh* SM = SMC->GetStaticMesh())
		{
			if (SM->GetName().Contains(TEXT("EdgeMirror"), ESearchCase::IgnoreCase))
			{
				return true;
			}
			if (const UPackage* Pkg = SM->GetOutermost())
			{
				if (Pkg->GetName().Contains(TEXT("EdgeMirror"), ESearchCase::IgnoreCase))
				{
					return true;
				}
			}
		}
	}

	return false;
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

	if (Actor->GetName().Contains(TEXT("EdgeMirror"), ESearchCase::IgnoreCase))
	{
		return true;
	}

	// Fallback check: inspect all PrimitiveComponents (StaticMesh / ISM / HISM) for SM_<Map>_EdgeMirror.
	TInlineComponentArray<UPrimitiveComponent*> PrimComps;
	Actor->GetComponents<UPrimitiveComponent>(PrimComps);
	for (const UPrimitiveComponent* PC : PrimComps)
	{
		if (IsEdgeMirrorComponent(PC))
		{
			return true;
		}
	}

	return false;
}

void FSharkBoundaryMurkController::SetComponentEdgeMirrorHidden(UPrimitiveComponent* Comp, bool bHidden)
{
	if (!IsValid(Comp))
	{
		return;
	}

	Comp->SetHiddenInGame(bHidden, true);
	Comp->SetVisibility(!bHidden, true);
	if (bHidden)
	{
		Comp->SetCastShadow(false);
	}
	Comp->MarkRenderStateDirty();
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
			SetComponentEdgeMirrorHidden(PC, bHidden);
		}
	}
}

void FSharkBoundaryMurkController::DiscoverEdgeMirrorActors(UWorld* World)
{
	CachedEdgeMirrorActors.Reset();
	CachedEdgeMirrorComponents.Reset();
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
			TInlineComponentArray<UPrimitiveComponent*> PrimComps;
			Actor->GetComponents<UPrimitiveComponent>(PrimComps);
			for (UPrimitiveComponent* PC : PrimComps)
			{
				if (IsValid(PC))
				{
					CachedEdgeMirrorComponents.AddUnique(TWeakObjectPtr<UPrimitiveComponent>(PC));
				}
			}
		}
	}

	// Also sweep all UPrimitiveComponents (catches ISM/HISM, child actor components, or untagged components).
	for (TObjectIterator<UPrimitiveComponent> It; It; ++It)
	{
		UPrimitiveComponent* PC = *It;
		if (!IsValid(PC) || PC->IsTemplate() || PC->GetWorld() != World)
		{
			continue;
		}
		if (IsEdgeMirrorComponent(PC))
		{
			CachedEdgeMirrorComponents.AddUnique(TWeakObjectPtr<UPrimitiveComponent>(PC));
			if (AActor* Owner = PC->GetOwner())
			{
				CachedEdgeMirrorActors.AddUnique(TWeakObjectPtr<AActor>(Owner));
			}
		}
	}
}

void FSharkBoundaryMurkController::EnforceEdgeMirrorVisibility(UWorld* World)
{
	const bool bEnabledNow = IsEdgeMirrorEnabled();
	const bool bToggled = (bEnabledNow != bLastEdgeMirrorEnabled);
	bLastEdgeMirrorEnabled = bEnabledNow;

	// Periodically re-discover during early ticks or if cache is empty (handles late hydration / sublevels).
	if (IsValid(World) && (TickCounter <= 10 || (TickCounter % 60) == 0 || (CachedEdgeMirrorActors.Num() == 0 && CachedEdgeMirrorComponents.Num() == 0)))
	{
		DiscoverEdgeMirrorActors(World);
	}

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
			// or render-state recreations cannot re-enable mirrored skirts while murk edges are active.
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

	for (int32 i = CachedEdgeMirrorComponents.Num() - 1; i >= 0; --i)
	{
		UPrimitiveComponent* Comp = CachedEdgeMirrorComponents[i].Get();
		if (!IsValid(Comp))
		{
			CachedEdgeMirrorComponents.RemoveAtSwap(i);
			continue;
		}

		if (!bEnabledNow)
		{
			if (bToggled || Comp->IsVisible() || !Comp->bHiddenInGame)
			{
				SetComponentEdgeMirrorHidden(Comp, true);
			}
		}
		else if (bToggled)
		{
			SetComponentEdgeMirrorHidden(Comp, false);
		}
	}
}

void FSharkBoundaryMurkController::DiscoverOobBackdropComponents(UWorld* World)
{
	CachedOobBackdropComponents.Reset();
	if (!IsValid(World))
	{
		return;
	}

	const FName OobTag = GetMurkNames().SharkOobBackdrop;
	for (TObjectIterator<UStaticMeshComponent> It; It; ++It)
	{
		UStaticMeshComponent* SMC = *It;
		if (!IsValid(SMC) || SMC->IsTemplate() || SMC->GetWorld() != World)
		{
			continue;
		}
		if (SMC->ComponentHasTag(OobTag))
		{
			CachedOobBackdropComponents.AddUnique(TWeakObjectPtr<UStaticMeshComponent>(SMC));
		}
	}
}

void FSharkBoundaryMurkController::UpdateOobBackdropVisibility(bool bSubmerged)
{
	const bool bShouldHide = bSubmerged;
	const bool bStateChanged = (!bHasOobBackdropVisibilityState) || (bShouldHide != bLastOobBackdropHidden);
	bHasOobBackdropVisibilityState = true;
	bLastOobBackdropHidden = bShouldHide;

	for (int32 i = CachedOobBackdropComponents.Num() - 1; i >= 0; --i)
	{
		UStaticMeshComponent* Comp = CachedOobBackdropComponents[i].Get();
		if (!IsValid(Comp))
		{
			CachedOobBackdropComponents.RemoveAtSwap(i);
			continue;
		}

		const bool bDesynced = bShouldHide ? (Comp->IsVisible() || !Comp->bHiddenInGame) : (!Comp->IsVisible() || Comp->bHiddenInGame);
		if (bStateChanged || bDesynced)
		{
			Comp->SetHiddenInGame(bShouldHide, false);
			Comp->SetVisibility(!bShouldHide, false);
		}
	}
}

void FSharkBoundaryMurkController::MeasureTerrainOverhangBounds(UWorld* World)
{
	if (!IsValid(World) || !ActiveBounds.IsValid())
	{
		return;
	}

	const FName OobTag = GetMurkNames().SharkOobBackdrop;
	FBox TerrainBox(ForceInit);
	for (TObjectIterator<UStaticMeshComponent> It; It; ++It)
	{
		UStaticMeshComponent* SMC = *It;
		if (!IsValid(SMC) || SMC->IsTemplate() || !SMC->IsRegistered() || SMC->GetWorld() != World)
		{
			continue;
		}
		if (SMC->ComponentHasTag(OobTag) || IsEdgeMirrorComponent(SMC))
		{
			continue;
		}
		const UStaticMesh* SM = SMC->GetStaticMesh();
		if (!IsValid(SM))
		{
			continue;
		}
		const FString MeshName = SM->GetName();
		if (!MeshName.Contains(TEXT("_Terrain"), ESearchCase::IgnoreCase)
			&& !MeshName.Contains(TEXT("TerrainNoHull"), ESearchCase::IgnoreCase))
		{
			continue;
		}

		const FBox CompBox = SMC->Bounds.GetBox();
		if (CompBox.IsValid && CompBox.GetSize().X > 500.0 && CompBox.GetSize().Y > 500.0)
		{
			TerrainBox += CompBox;
		}
	}

	if (!TerrainBox.IsValid)
	{
		return;
	}

	const double OverhangsM[4] = {
		(ActiveBounds.MinX - TerrainBox.Min.X) / 100.0,
		(TerrainBox.Max.X - ActiveBounds.MaxX) / 100.0,
		(ActiveBounds.MinY - TerrainBox.Min.Y) / 100.0,
		(TerrainBox.Max.Y - ActiveBounds.MaxY) / 100.0
	};

	double MinPosOverhangM = 0.0;
	for (double OvM : OverhangsM)
	{
		if (OvM > 1.0 && (MinPosOverhangM <= 0.0 || OvM < MinPosOverhangM))
		{
			MinPosOverhangM = OvM;
		}
	}

	if (MinPosOverhangM > 1.0)
	{
		MeasuredMinOpenOverhangM = MinPosOverhangM;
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
	State.bHasDepthDarkenPerM = ProbeScalarParam(Mid, N.DepthDarkenPerM, State.BaseDepthDarkenPerM);
	State.bHasCamDarkPerM = ProbeScalarParam(Mid, N.CamDarkPerM, State.BaseCamDarkPerM);
	State.bHasMurkShallow = ProbeVectorParam(Mid, N.MurkShallow, State.BaseMurkShallow);
	State.bHasMurkDeep = ProbeVectorParam(Mid, N.MurkDeep, State.BaseMurkDeep);
	State.bHasSnapshot = true;
}

void FSharkBoundaryMurkController::SnapshotAllTrackedMids()
{
	for (FTrackedMidState& State : TrackedMids)
	{
		SnapshotMidBaseline(State);
	}
}

void FSharkBoundaryMurkController::TrackMidIfRelevant(UMaterialInstanceDynamic* Mid, bool bIsGmDevMid, bool bIsSurfaceMid, bool bPromotedByMurk)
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
			if (bIsGmDevMid)
			{
				Existing.bPromotedByMurk = false;
			}
			return;
		}
	}

	// Only track MIDs that actually expose at least one underwater fog/murk parameter.
	FTrackedMidState State;
	State.Mid = Mid;
	State.bIsGmDevMid = bIsGmDevMid;
	State.bIsSurfaceMid = bIsSurfaceMid;
	State.bPromotedByMurk = bPromotedByMurk;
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

void FSharkBoundaryMurkController::DisableMurkPromotedDuplicates(UWorld* World)
{
	if (!IsValid(World))
	{
		return;
	}

	TSet<UMaterialInstanceDynamic*> PromotedSet;
	for (int32 i = TrackedMids.Num() - 1; i >= 0; --i)
	{
		if (TrackedMids[i].bPromotedByMurk && !TrackedMids[i].bIsGmDevMid)
		{
			if (UMaterialInstanceDynamic* Mid = TrackedMids[i].Mid.Get())
			{
				PromotedSet.Add(Mid);
			}
			TrackedMids.RemoveAtSwap(i);
		}
	}

	if (PromotedSet.Num() == 0)
	{
		return;
	}

	int32 ZeroedCount = 0;
	for (TActorIterator<APostProcessVolume> It(World); It; ++It)
	{
		APostProcessVolume* PPV = *It;
		if (!IsValid(PPV))
		{
			continue;
		}
		for (FWeightedBlendable& Blendable : PPV->Settings.WeightedBlendables.Array)
		{
			if (UMaterialInstanceDynamic* Mid = Cast<UMaterialInstanceDynamic>(Blendable.Object))
			{
				if (PromotedSet.Contains(Mid) && Blendable.Weight > 0.0f)
				{
					Blendable.Weight = 0.0f;
					++ZeroedCount;
				}
			}
		}
	}

	if (APlayerController* PC = World->GetFirstPlayerController())
	{
		TArray<AActor*, TInlineAllocator<2>> CameraOwners;
		if (AActor* ViewTarget = PC->GetViewTarget())
		{
			CameraOwners.AddUnique(ViewTarget);
		}
		if (APawn* Pawn = PC->GetPawn())
		{
			CameraOwners.AddUnique(Pawn);
		}
		for (AActor* Owner : CameraOwners)
		{
			TInlineComponentArray<UCameraComponent*> CamComps;
			Owner->GetComponents<UCameraComponent>(CamComps);
			for (UCameraComponent* CamComp : CamComps)
			{
				if (!IsValid(CamComp))
				{
					continue;
				}
				for (FWeightedBlendable& Blendable : CamComp->PostProcessSettings.WeightedBlendables.Array)
				{
					if (UMaterialInstanceDynamic* Mid = Cast<UMaterialInstanceDynamic>(Blendable.Object))
					{
						if (PromotedSet.Contains(Mid) && Blendable.Weight > 0.0f)
						{
							Blendable.Weight = 0.0f;
							++ZeroedCount;
						}
					}
				}
			}
		}
	}

	if (ZeroedCount > 0)
	{
		UE_LOG(LogSharkHydrator, Log,
			TEXT("[SharkBoundaryMurk] Zeroed %d murk-promoted duplicate PPV/camera blendables after DevInit created GM DevMIDs on '%s'"),
			ZeroedCount, *ActiveMapName);
	}
}

bool FSharkBoundaryMurkController::MaterialHasAnyFogParam(const UMaterialInterface* Mat)
{
	if (!IsValid(Mat))
	{
		return false;
	}
	const FMurkNames& N = GetMurkNames();
	float Dummy = 0.0f;
	return ProbeScalarParam(Mat, N.FogEndM, Dummy)
		|| ProbeScalarParam(Mat, N.FogRhoPerM, Dummy)
		|| ProbeScalarParam(Mat, N.MurkPerM, Dummy)
		|| ProbeScalarParam(Mat, N.EdgeDistM, Dummy);
}

void FSharkBoundaryMurkController::RefreshDevMpc(AGameModeBase* GM)
{
	if (CachedDevMpc.IsValid())
	{
		return;
	}
	if (IsValid(GM))
	{
		if (UMaterialParameterCollection* Mpc = ReadMpcProp(GM, GetMurkNames().DevMPC))
		{
			CachedDevMpc = Mpc;
			return;
		}
	}
	for (TObjectIterator<UMaterialParameterCollection> It; It; ++It)
	{
		UMaterialParameterCollection* Mpc = *It;
		if (IsValid(Mpc) && Mpc->GetName().Contains(TEXT("MPC_DiveLight"), ESearchCase::IgnoreCase))
		{
			CachedDevMpc = Mpc;
			return;
		}
	}
}

void FSharkBoundaryMurkController::SnapshotDevMpc(UWorld* World)
{
	UMaterialParameterCollection* Mpc = CachedDevMpc.Get();
	if (!IsValid(World) || !IsValid(Mpc))
	{
		return;
	}
	if (UMaterialParameterCollectionInstance* MpcInst = World->GetParameterCollectionInstance(Mpc))
	{
		const FMurkNames& N = GetMurkNames();
		float Val = 0.0f;
		if (MpcInst->GetScalarParameterValue(N.AbyssStartM, Val) && FMath::IsFinite(Val))
		{
			BaseAbyssStartM = Val;
		}
		else if (ActivePreset)
		{
			BaseAbyssStartM = static_cast<float>(ActivePreset->CanonicalAbyssStartM);
		}

		if (MpcInst->GetScalarParameterValue(N.AbyssGradStr, Val) && FMath::IsFinite(Val))
		{
			BaseAbyssGradStr = Val;
		}
		else if (ActivePreset)
		{
			BaseAbyssGradStr = static_cast<float>(ActivePreset->CanonicalAbyssGradStr);
		}

		if (MpcInst->GetScalarParameterValue(N.SurfFogK, Val) && FMath::IsFinite(Val))
		{
			BaseSurfFogK = Val;
		}
		else if (ActivePreset)
		{
			BaseSurfFogK = static_cast<float>(ActivePreset->CanonicalSurfFogK);
		}

		if (MpcInst->GetScalarParameterValue(N.WorldBriK, Val) && FMath::IsFinite(Val))
		{
			BaseWorldBriK = Val;
		}
		else if (ActivePreset)
		{
			BaseWorldBriK = static_cast<float>(ActivePreset->CanonicalWorldBriK);
		}

		bHasMpcSnapshot = true;
	}
}

void FSharkBoundaryMurkController::RestoreDevMpc(UWorld* World, AGameModeBase* GM)
{
	UMaterialParameterCollection* Mpc = CachedDevMpc.Get();
	if (!IsValid(World) || !IsValid(Mpc) || !bHasMpcSnapshot)
	{
		return;
	}
	if (UMaterialParameterCollectionInstance* MpcInst = World->GetParameterCollectionInstance(Mpc))
	{
		const FMurkNames& N = GetMurkNames();
		float LiveVal = 0.0f;
		const float RestoreAbyssStart = ReadGameModeDevVal(GM, DevValsAbyssStartMIndex, LiveVal) ? LiveVal : BaseAbyssStartM;
		const float RestoreAbyssGrad  = ReadGameModeDevVal(GM, DevValsAbyssGradStrIndex, LiveVal) ? LiveVal : BaseAbyssGradStr;
		const float RestoreSurfFog    = ReadGameModeDevVal(GM, DevValsSurfFogKIndex, LiveVal) ? LiveVal : BaseSurfFogK;
		const float RestoreWorldBriK  = ReadGameModeDevVal(GM, DevValsWorldBriKIndex, LiveVal) ? LiveVal : BaseWorldBriK;
		MpcInst->SetScalarParameterValue(N.AbyssStartM, RestoreAbyssStart);
		MpcInst->SetScalarParameterValue(N.AbyssGradStr, RestoreAbyssGrad);
		MpcInst->SetScalarParameterValue(N.SurfFogK, RestoreSurfFog);
		MpcInst->SetScalarParameterValue(N.WorldBriK, RestoreWorldBriK);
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

	bool bDevReady = false;
	bool bHasGmDevMid = false;
	if (IsValid(GM))
	{
		const FMurkNames& N = GetMurkNames();
		ReadBoolProp(GM, N.DevReady, bDevReady);
		UMaterialInstanceDynamic* DevPP = ReadMidProp(GM, N.DevPPMid);
		UMaterialInstanceDynamic* DevSF = ReadMidProp(GM, N.DevSFMid);
		UMaterialInstanceDynamic* DevScat = ReadMidProp(GM, N.DevScatMid);
		UMaterialInstanceDynamic* ModMid = ReadMidProp(GM, N.ModMID);
		bHasGmDevMid = IsValid(DevPP) || IsValid(DevScat);
		TrackMidIfRelevant(DevPP,   /*bIsGmDevMid=*/true,  /*bIsSurfaceMid=*/false);
		TrackMidIfRelevant(DevSF,   /*bIsGmDevMid=*/true,  /*bIsSurfaceMid=*/true);
		TrackMidIfRelevant(DevScat, /*bIsGmDevMid=*/true,  /*bIsSurfaceMid=*/false);
		TrackMidIfRelevant(ModMid,  /*bIsGmDevMid=*/false, /*bIsSurfaceMid=*/false);
	}
	RefreshDevMpc(GM);

	// If GM DevInit created DevPPMid/DevScatMid, immediately zero any fallback murk-promoted duplicate
	// so two weight-1.0 M_PP_Water_Faithful passes can never stack on PPV_Underwater.
	if (bHasGmDevMid)
	{
		DisableMurkPromotedDuplicates(World);
	}

	// If DevReady transitions false -> true while already clamping (e.g. diver spawned inside band),
	// re-snapshot baselines now that DevInit / DevApply / DevTuneV6 have populated final interior values,
	// and force an immediate PPV/camera scan on this tick to catch any secondary active non-MID blendables.
	bool bForceScanOnDevReady = false;
	if (bDevReady && !bSeenDevReady)
	{
		bSeenDevReady = true;
		bForceScanOnDevReady = true;
		if (bWasClamping)
		{
			SnapshotAllTrackedMids();
			SnapshotDevMpc(World);
		}
	}

	const bool bCanPromotePreDevFallback = SharkMurk::ShouldPromoteNonMidBlendable(bDevReady, WorldElapsedSec, bHasGmDevMid);
	// Once DevReady is true, BP_SharkGameMode::DevInit has already finished zeroing its target
	// MI_PP_Water / MI_PP_Scatter assets (Weight=0.0). Any remaining active (Weight > 0) non-MID
	// fog blendable on a PPV or camera is a secondary asset (e.g. ShipTune MI_PP_L_*_01 or extra PPV)
	// that would otherwise bypass boundary murk; promote & track it without marking it as a pre-DevInit duplicate.
	const bool bCanPromoteSecondaryPostDev = bDevReady;
	const bool bCanPromoteNonMids = bCanPromotePreDevFallback || bCanPromoteSecondaryPostDev;
	const bool bMarkAsPreDevDuplicate = !bDevReady;

	// 2. Scan active PostProcessVolumes and player CameraComponents for any other underwater PP blendables.
	if ((bScanPostProcessVolumes || bForceScanOnDevReady) && IsValid(World))
	{
		for (TActorIterator<APostProcessVolume> It(World); It; ++It)
		{
			APostProcessVolume* PPV = *It;
			if (!IsValid(PPV))
			{
				continue;
			}
			for (FWeightedBlendable& Blendable : PPV->Settings.WeightedBlendables.Array)
			{
				if (Blendable.Weight <= 0.0f)
				{
					continue;
				}
				if (UMaterialInstanceDynamic* BlendMid = Cast<UMaterialInstanceDynamic>(Blendable.Object))
				{
					TrackMidIfRelevant(BlendMid, /*bIsGmDevMid=*/false, /*bIsSurfaceMid=*/false);
				}
				else if (bCanPromoteNonMids)
				{
					if (UMaterialInterface* NonMid = Cast<UMaterialInterface>(Blendable.Object))
					{
						if (MaterialHasAnyFogParam(NonMid))
						{
							if (UMaterialInstanceDynamic* PromotedMid = UMaterialInstanceDynamic::Create(NonMid, PPV))
							{
								Blendable.Object = PromotedMid;
								TrackMidIfRelevant(PromotedMid, /*bIsGmDevMid=*/false, /*bIsSurfaceMid=*/false, /*bPromotedByMurk=*/bMarkAsPreDevDuplicate);
								UE_LOG(LogSharkHydrator, Log,
									TEXT("[SharkBoundaryMurk] Promoted %s non-MID PPV blendable '%s' on '%s' to MID (elapsed=%.2fs)"),
									bMarkAsPreDevDuplicate ? TEXT("fallback") : TEXT("post-DevReady secondary"),
									*NonMid->GetName(), *PPV->GetName(), WorldElapsedSec);
							}
						}
					}
				}
			}
		}

		// Also inspect active player CameraComponents for camera-level post-process blendables.
		if (APlayerController* PC = World->GetFirstPlayerController())
		{
			TArray<AActor*, TInlineAllocator<2>> CameraOwners;
			if (AActor* ViewTarget = PC->GetViewTarget())
			{
				CameraOwners.AddUnique(ViewTarget);
			}
			if (APawn* Pawn = PC->GetPawn())
			{
				CameraOwners.AddUnique(Pawn);
			}
			for (AActor* Owner : CameraOwners)
			{
				TInlineComponentArray<UCameraComponent*> CamComps;
				Owner->GetComponents<UCameraComponent>(CamComps);
				for (UCameraComponent* CamComp : CamComps)
				{
					if (!IsValid(CamComp))
					{
						continue;
					}
					for (FWeightedBlendable& Blendable : CamComp->PostProcessSettings.WeightedBlendables.Array)
					{
						if (Blendable.Weight <= 0.0f)
						{
							continue;
						}
						if (UMaterialInstanceDynamic* BlendMid = Cast<UMaterialInstanceDynamic>(Blendable.Object))
						{
							TrackMidIfRelevant(BlendMid, /*bIsGmDevMid=*/false, /*bIsSurfaceMid=*/false);
						}
						else if (bCanPromoteNonMids)
						{
							if (UMaterialInterface* NonMid = Cast<UMaterialInterface>(Blendable.Object))
							{
								if (MaterialHasAnyFogParam(NonMid))
								{
									if (UMaterialInstanceDynamic* PromotedMid = UMaterialInstanceDynamic::Create(NonMid, CamComp))
									{
										Blendable.Object = PromotedMid;
										TrackMidIfRelevant(PromotedMid, /*bIsGmDevMid=*/false, /*bIsSurfaceMid=*/false, /*bPromotedByMurk=*/bMarkAsPreDevDuplicate);
										UE_LOG(LogSharkHydrator, Log,
											TEXT("[SharkBoundaryMurk] Promoted %s non-MID camera blendable '%s' on '%s' to MID (elapsed=%.2fs)"),
											bMarkAsPreDevDuplicate ? TEXT("fallback") : TEXT("post-DevReady secondary"),
											*NonMid->GetName(), *Owner->GetName(), WorldElapsedSec);
									}
								}
							}
						}
					}
				}
			}
		}
	}

	if (!bLoggedTrackedMidsSummary && bDevReady && TrackedMids.Num() > 0)
	{
		bLoggedTrackedMidsSummary = true;
		FString Summary;
		for (const FTrackedMidState& S : TrackedMids)
		{
			if (UMaterialInstanceDynamic* Mid = S.Mid.Get())
			{
				const FString ParentName = IsValid(Mid->Parent) ? Mid->Parent->GetName() : TEXT("None");
				Summary += FString::Printf(TEXT(" [%s(parent=%s,gm=%d): end=%d(%.2f) turb=%d(%.2f) rho=%d(%.3f) murk=%d(%.3f) dd=%d(%.3f) cdk=%d(%.3f) col=%d/%d]"),
					*Mid->GetName(), *ParentName, S.bIsGmDevMid ? 1 : 0,
					S.bHasFogEndM ? 1 : 0, S.BaseFogEndM,
					S.bHasFogTurbidity ? 1 : 0, S.BaseFogTurbidity,
					S.bHasFogRhoPerM ? 1 : 0, S.BaseFogRhoPerM,
					S.bHasMurkPerM ? 1 : 0, S.BaseMurkPerM,
					S.bHasDepthDarkenPerM ? 1 : 0, S.BaseDepthDarkenPerM,
					S.bHasCamDarkPerM ? 1 : 0, S.BaseCamDarkPerM,
					S.bHasMurkShallow ? 1 : 0, S.bHasMurkDeep ? 1 : 0);
			}
		}
		UE_LOG(LogSharkHydrator, Log,
			TEXT("[SharkBoundaryMurk] Tracked MIDs on '%s' (count=%d, DevMPC=%s):%s"),
			*ActiveMapName, TrackedMids.Num(),
			CachedDevMpc.IsValid() ? *CachedDevMpc->GetName() : TEXT("None"),
			*Summary);
	}
}

void FSharkBoundaryMurkController::RestoreInteriorParameters(UWorld* World, AGameModeBase* GM)
{
	float DevFogEndM = 0.0f;
	const bool bHasDevFogEnd = ReadGameModeDevVal(GM, DevValsFogEndIndex, DevFogEndM) && DevFogEndM > 0.1f;
	float DevDepthDarken = 0.0f;
	const bool bHasDevDepthDarken = ReadGameModeDevVal(GM, DevValsDepthDarkenIndex, DevDepthDarken) && DevDepthDarken >= 0.0f;
	FLinearColor DevShallow = FLinearColor::Black;
	FLinearColor DevDeep = FLinearColor::Black;
	const bool bHasDevColors = ReadGameModeDevMurkColors(GM, DevShallow, DevDeep);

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
		if (State.bHasDepthDarkenPerM)
		{
			const float RestoreDD = (State.bIsGmDevMid && bHasDevDepthDarken) ? DevDepthDarken : State.BaseDepthDarkenPerM;
			Mid->SetScalarParameterValue(N.DepthDarkenPerM, RestoreDD);
		}
		if (State.bHasCamDarkPerM)
		{
			const float RestoreCDK = (State.bIsGmDevMid && bHasDevDepthDarken) ? (DevDepthDarken * 0.45f) : State.BaseCamDarkPerM;
			Mid->SetScalarParameterValue(N.CamDarkPerM, RestoreCDK);
		}
		if (State.bHasMurkShallow)
		{
			Mid->SetVectorParameterValue(N.MurkShallow, (State.bIsGmDevMid && bHasDevColors) ? DevShallow : State.BaseMurkShallow);
		}
		if (State.bHasMurkDeep)
		{
			Mid->SetVectorParameterValue(N.MurkDeep, (State.bIsGmDevMid && bHasDevColors) ? DevDeep : State.BaseMurkDeep);
		}
	}

	RestoreDevMpc(World, GM);
}

bool FSharkBoundaryMurkController::ReadGameModeDevVal(const AGameModeBase* GM, int32 Index, float& OutVal) const
{
	if (!IsValid(GM) || Index < 0)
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
	if (ReadFloatArrayElem(GM, N.DevVals, Index, Val) && FMath::IsFinite(Val))
	{
		OutVal = Val;
		return true;
	}

	return false;
}

bool FSharkBoundaryMurkController::ReadGameModeDevMurkColors(const AGameModeBase* GM, FLinearColor& OutShallow, FLinearColor& OutDeep) const
{
	float FogBri = 0.0f, FogR = 0.0f, FogG = 0.0f, FogB = 0.0f, DeepRatio = 0.0f;
	if (!ReadGameModeDevVal(GM, DevValsFogBriIndex, FogBri)
		|| !ReadGameModeDevVal(GM, DevValsFogRIndex, FogR)
		|| !ReadGameModeDevVal(GM, DevValsFogGIndex, FogG)
		|| !ReadGameModeDevVal(GM, DevValsFogBIndex, FogB)
		|| !ReadGameModeDevVal(GM, DevValsDeepRatioIndex, DeepRatio))
	{
		return false;
	}

	// Exact DevApply formula from scripts/core_build/s2_test.py:1107-1109.
	OutShallow = FLinearColor(
		FMath::Max(0.0f, FogR * FogBri),
		FMath::Max(0.0f, FogG * FogBri),
		FMath::Max(0.0f, FogB * FogBri),
		1.0f);
	OutDeep = FLinearColor(
		FMath::Max(0.0f, FogR * FogBri * DeepRatio),
		FMath::Max(0.0f, FogG * FogBri * DeepRatio),
		FMath::Max(0.0f, FogB * FogBri * DeepRatio),
		1.0f);
	return true;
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
	if (DeltaSeconds > 0.0f && FMath::IsFinite(DeltaSeconds))
	{
		WorldElapsedSec += static_cast<double>(FMath::Min(DeltaSeconds, 0.25f));
	}

	// 1. Enforce EdgeMirror hidden/visible state (runs even when paused in F8 Dev Studio).
	EnforceEdgeMirrorVisibility(World);

	// 2. Discover/maintain live underwater MIDs (DevPPMid, DevSFMid, DevScatMid, ModMID, PPV/camera blendables) and DevMPC.
	AGameModeBase* GM = World->GetAuthGameMode();
	const bool bShouldScanPPVs = (TrackedMids.Num() == 0) || (TickCounter <= 5) || ((TickCounter % 60) == 0);
	RefreshTrackedMids(World, GM, bShouldScanPPVs);

	if (TickCounter <= 10 || (TickCounter % 120) == 0)
	{
		if (CachedOobBackdropComponents.Num() == 0)
		{
			DiscoverOobBackdropComponents(World);
		}
		if (MeasuredMinOpenOverhangM <= 0.0)
		{
			MeasureTerrainOverhangBounds(World);
		}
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

	// 4. Toggle split out-of-bounds coastal backdrop cliffs/slabs (hide whenever submerged with a tight
	//    5 cm surface margin matching BP_Diver::CamAbove; show when surfacing above WaterSurfaceZ).
	const float WaterSurfaceZ = ResolveWaterSurfaceZ(GM);
	const bool bSubmergedForBackdrop = SharkMurk::IsSubmergedForOobBackdrop(CamLoc.Z, WaterSurfaceZ);
	UpdateOobBackdropVisibility(bSubmergedForBackdrop);

	if (TrackedMids.Num() == 0 && !CachedDevMpc.IsValid())
	{
		return;
	}

	// 5. Evaluate distance-to-boundary blend factor (strictly settings-independent).
	const bool bCameraWellAboveWater = (CamLoc.Z > WaterSurfaceZ + 60.0f);

	const SharkMurk::FBlendFactor Factor = SharkMurk::ComputeBlendFactor(
		CamLoc.X, CamLoc.Y, ActiveBounds, ActiveBand);
	LastBlendFactor = Factor;
	LastEffectiveWallM = SharkMurk::ComputeEffectiveBoundaryWallM(
		ComputeOrig2001D95M(ActivePreset->Orig2001FogDensity), MeasuredMinOpenOverhangM);
	const bool bShouldClamp = (!bCameraWellAboveWater) && (Factor.T > 1e-5);

	// Interior & above-water guarantee:
	//   - When returning from the boundary band to interior (or rising above water), restore
	//     every MID & MPC parameter cleanly ONCE.
	//   - While staying in the interior, DO NOT modify any MID or MPC parameter.
	if (!bShouldClamp)
	{
		if (bWasClamping)
		{
			RestoreInteriorParameters(World, GM);
			bWasClamping = false;
		}
		return;
	}

	// Entering boundary band from clean interior: snapshot live MID + MPC values before first write
	// so returning to the interior restores the exact pre-band state.
	if (!bWasClamping)
	{
		SnapshotAllTrackedMids();
		SnapshotDevMpc(World);
		bWasClamping = true;
	}

	float DevFogEndM = 0.0f;
	const bool bHasDevFogEnd = ReadGameModeDevVal(GM, DevValsFogEndIndex, DevFogEndM) && DevFogEndM > 0.1f;
	float DevDepthDarken = 0.0f;
	const bool bHasDevDepthDarken = ReadGameModeDevVal(GM, DevValsDepthDarkenIndex, DevDepthDarken) && DevDepthDarken >= 0.0f;
	FLinearColor DevShallow = FLinearColor::Black;
	FLinearColor DevDeep = FLinearColor::Black;
	const bool bHasDevColors = ReadGameModeDevMurkColors(GM, DevShallow, DevDeep);

	const double RawOrigD95M = ComputeOrig2001D95M(ActivePreset->Orig2001FogDensity);
	const double EffectiveWallM = SharkMurk::ComputeEffectiveBoundaryWallM(RawOrigD95M, MeasuredMinOpenOverhangM);
	const double EffOrigRho = (EffectiveWallM > 1e-3) ? (std::sqrt(3.0) / EffectiveWallM) : 0.25;
	const double EffOrigMurkPerM = (EffectiveWallM > 1e-3) ? (3.5 / EffectiveWallM) : 0.50;
	const double CanonEffWallM = ActivePreset->CanonicalFogEndM / FMath::Max(ActivePreset->CanonicalTurbidity, 0.2);

	const SharkMurk::FLinearRgb Orig2001DeepRgb{
		ActivePreset->Orig2001FogR,
		ActivePreset->Orig2001FogG,
		ActivePreset->Orig2001FogB
	};
	const SharkMurk::FLinearRgb Orig2001ShallowRgb{
		ActivePreset->Orig2001FogR * 1.25,
		ActivePreset->Orig2001FogG * 1.25,
		ActivePreset->Orig2001FogB * 1.25
	};

	const FMurkNames& N = GetMurkNames();
	double LogFogEndM = EffectiveWallM;
	double LogRho = EffOrigRho;
	double LogDD = 0.045;
	double LogCDK = 0.020;
	FLinearColor LogDeepColor(static_cast<float>(Orig2001DeepRgb.R), static_cast<float>(Orig2001DeepRgb.G), static_cast<float>(Orig2001DeepRgb.B), 1.0f);

	// 6. Apply smooth, un-bypassable boundary murk across every active underwater MID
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
		CanonicalInterior.FogRhoPerM = FMath::Min(EffOrigRho, FMath::Max(ActivePreset->PresetMurkPerM, 0.05));
		CanonicalInterior.MurkReplace = State.bHasReplace ? FMath::Clamp(static_cast<double>(State.BaseReplace), 0.0, 1.0) : 0.80;
		CanonicalInterior.EdgeDistM = FMath::Max(ActivePreset->Orig2001FarM, CanonEffWallM);
		CanonicalInterior.DepthDarkenPerM = FMath::Max(0.0, ActivePreset->CanonicalDepthDarkenPerM);
		CanonicalInterior.CamDarkPerM = CanonicalInterior.DepthDarkenPerM * 0.45;

		SharkMurk::FVisibilityParams OriginalMurk;
		OriginalMurk.FogTurbidity = CanonTurb;
		OriginalMurk.FogEndM = EffectiveWallM * CanonTurb; // Ensures EffectiveFogWallM == EffectiveWallM on every map (incl. L_CaribicReef & L_RockGate!)
		OriginalMurk.FogStartM = FMath::Min(0.5, OriginalMurk.FogEndM * 0.15);
		OriginalMurk.MurkPerM = EffOrigMurkPerM;
		OriginalMurk.FogRhoPerM = EffOrigRho;
		OriginalMurk.MurkReplace = 1.0;
		OriginalMurk.EdgeDistM = EffectiveWallM;
		// Keep DepthDarkenPerM / CamDarkPerM gentle (0.015 / 0.007 floor, preserving higher canonical values
		// like L_TahitiIsland's 0.0225) so bright maps like L_RockGate are not darkened 27% into dark navy void
		// while their fog wall closes in to EffectiveWallM.
		OriginalMurk.DepthDarkenPerM = FMath::Max(CanonicalInterior.DepthDarkenPerM, 0.015);
		OriginalMurk.CamDarkPerM = FMath::Max(CanonicalInterior.CamDarkPerM, 0.007);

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
		if (State.bHasDepthDarkenPerM)
		{
			UserParams.DepthDarkenPerM = (State.bIsGmDevMid && bHasDevDepthDarken)
				? static_cast<double>(DevDepthDarken)
				: FMath::Max(0.0, static_cast<double>(State.BaseDepthDarkenPerM));
		}
		if (State.bHasCamDarkPerM)
		{
			UserParams.CamDarkPerM = (State.bIsGmDevMid && bHasDevDepthDarken)
				? (static_cast<double>(DevDepthDarken) * 0.45)
				: FMath::Max(0.0, static_cast<double>(State.BaseCamDarkPerM));
		}

		const SharkMurk::FBlendResult Blend = SharkMurk::EvaluateBoundaryMurk(
			CamLoc.X, CamLoc.Y, ActiveBounds, ActiveBand,
			CanonicalInterior, OriginalMurk, UserParams);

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
		if (State.bHasDepthDarkenPerM)
		{
			Mid->SetScalarParameterValue(N.DepthDarkenPerM, static_cast<float>(Blend.Blended.DepthDarkenPerM));
		}
		if (State.bHasCamDarkPerM)
		{
			Mid->SetScalarParameterValue(N.CamDarkPerM, static_cast<float>(Blend.Blended.CamDarkPerM));
		}
		if (State.bHasMurkShallow)
		{
			const FLinearColor SrcShallow = (State.bIsGmDevMid && bHasDevColors) ? DevShallow : State.BaseMurkShallow;
			const SharkMurk::FLinearRgb BlendedSh = SharkMurk::BlendBoundaryMurkColor(
				{ SrcShallow.R, SrcShallow.G, SrcShallow.B }, Orig2001ShallowRgb, Blend.Factor.T, 0.75);
			Mid->SetVectorParameterValue(N.MurkShallow, FLinearColor(
				static_cast<float>(BlendedSh.R), static_cast<float>(BlendedSh.G), static_cast<float>(BlendedSh.B), SrcShallow.A));
		}
		if (State.bHasMurkDeep)
		{
			const FLinearColor SrcDeep = (State.bIsGmDevMid && bHasDevColors) ? DevDeep : State.BaseMurkDeep;
			const SharkMurk::FLinearRgb BlendedDp = SharkMurk::BlendBoundaryMurkColor(
				{ SrcDeep.R, SrcDeep.G, SrcDeep.B }, Orig2001DeepRgb, Blend.Factor.T, 0.75);
			const FLinearColor OutDeep(
				static_cast<float>(BlendedDp.R), static_cast<float>(BlendedDp.G), static_cast<float>(BlendedDp.B), SrcDeep.A);
			Mid->SetVectorParameterValue(N.MurkDeep, OutDeep);
			if (State.bIsGmDevMid && !State.bIsSurfaceMid)
			{
				LogDeepColor = OutDeep;
			}
		}

		if (State.bIsGmDevMid && !State.bIsSurfaceMid)
		{
			LogFogEndM = Blend.Blended.FogEndM;
			LogRho = Blend.Blended.FogRhoPerM;
			LogDD = Blend.Blended.DepthDarkenPerM;
			LogCDK = Blend.Blended.CamDarkPerM;
		}
	}

	// 7. Drive MPC_DiveLight atmospheric/abyssal murk & boundary brightness damping
	//    (AbyssStartM, AbyssGradStr, SurfFogK, WorldBriK) so bright clear-blue maps like L_RockGate
	//    (WorldBriK=2.79, AbyssStartM=14m) transition smoothly into dense murky boundary water while
	//    dark night maps never brighten and interior values (t == 0) remain 100% untouched.
	double LogWorldBriK = ActivePreset->CanonicalWorldBriK;
	if (UMaterialParameterCollection* DevMpc = CachedDevMpc.Get())
	{
		if (UMaterialParameterCollectionInstance* MpcInst = World->GetParameterCollectionInstance(DevMpc))
		{
			SharkMurk::FVisibilityParams MpcCanon;
			MpcCanon.AbyssStartM = ActivePreset->CanonicalAbyssStartM;
			MpcCanon.AbyssGradStr = ActivePreset->CanonicalAbyssGradStr;
			MpcCanon.SurfFogK = ActivePreset->CanonicalSurfFogK;
			MpcCanon.WorldBriK = FMath::Max(0.05, ActivePreset->CanonicalWorldBriK);

			SharkMurk::FVisibilityParams MpcOrig = MpcCanon;
			MpcOrig.AbyssStartM = 0.0;
			MpcOrig.AbyssGradStr = 1.65;
			MpcOrig.SurfFogK = 0.15;
			MpcOrig.WorldBriK = FMath::Min(MpcCanon.WorldBriK, 1.15);

			SharkMurk::FVisibilityParams MpcUser = MpcCanon;
			float LiveVal = 0.0f;
			MpcUser.AbyssStartM = ReadGameModeDevVal(GM, DevValsAbyssStartMIndex, LiveVal)
				? FMath::Max(0.0, static_cast<double>(LiveVal))
				: (bHasMpcSnapshot ? FMath::Max(0.0, static_cast<double>(BaseAbyssStartM)) : MpcCanon.AbyssStartM);
			MpcUser.AbyssGradStr = ReadGameModeDevVal(GM, DevValsAbyssGradStrIndex, LiveVal)
				? FMath::Max(0.0, static_cast<double>(LiveVal))
				: (bHasMpcSnapshot ? FMath::Max(0.0, static_cast<double>(BaseAbyssGradStr)) : MpcCanon.AbyssGradStr);
			MpcUser.SurfFogK = ReadGameModeDevVal(GM, DevValsSurfFogKIndex, LiveVal)
				? FMath::Clamp(static_cast<double>(LiveVal), 0.0, 1.0)
				: (bHasMpcSnapshot ? FMath::Clamp(static_cast<double>(BaseSurfFogK), 0.0, 1.0) : MpcCanon.SurfFogK);
			MpcUser.WorldBriK = ReadGameModeDevVal(GM, DevValsWorldBriKIndex, LiveVal)
				? FMath::Max(0.05, static_cast<double>(LiveVal))
				: (bHasMpcSnapshot ? FMath::Max(0.05, static_cast<double>(BaseWorldBriK)) : MpcCanon.WorldBriK);

			const SharkMurk::FBlendResult MpcBlend = SharkMurk::EvaluateBoundaryMurk(
				CamLoc.X, CamLoc.Y, ActiveBounds, ActiveBand,
				MpcCanon, MpcOrig, MpcUser);

			MpcInst->SetScalarParameterValue(N.AbyssStartM, static_cast<float>(MpcBlend.Blended.AbyssStartM));
			MpcInst->SetScalarParameterValue(N.AbyssGradStr, static_cast<float>(MpcBlend.Blended.AbyssGradStr));
			MpcInst->SetScalarParameterValue(N.SurfFogK, static_cast<float>(MpcBlend.Blended.SurfFogK));
			MpcInst->SetScalarParameterValue(N.WorldBriK, static_cast<float>(MpcBlend.Blended.WorldBriK));
			LogWorldBriK = MpcBlend.Blended.WorldBriK;
		}
	}

	if (!bLoggedEdgeClampSample && Factor.T >= 0.95)
	{
		bLoggedEdgeClampSample = true;
		UE_LOG(LogSharkHydrator, Log,
			TEXT("[SharkBoundaryMurk] Edge clamp active on '%s': cam=(%.0f,%.0f,%.0f) d=%.0fcm t=%.2f eff_wall=%.2fm fog_end=%.2fm rho=%.3f dd=%.3f cdk=%.3f world_bri=%.2f murk_deep=(%.3f,%.3f,%.3f) mids=%d"),
			*ActiveMapName, CamLoc.X, CamLoc.Y, CamLoc.Z, Factor.DistanceCm, Factor.T,
			EffectiveWallM, LogFogEndM, LogRho, LogDD, LogCDK, LogWorldBriK,
			LogDeepColor.R, LogDeepColor.G, LogDeepColor.B, TrackedMids.Num());
	}
}

void FSharkBoundaryMurkController::FillQaTelemetry(FSharkMurkQaTelemetry& OutTelemetry) const
{
	OutTelemetry.bControllerActive = bActiveOnCurrentWorld;
	OutTelemetry.bBoundsValid = bActiveOnCurrentWorld && ActiveBounds.IsValid();
	OutTelemetry.BoundsSource = ActiveBoundsSource;
	OutTelemetry.MinX = ActiveBounds.MinX;
	OutTelemetry.MaxX = ActiveBounds.MaxX;
	OutTelemetry.MinY = ActiveBounds.MinY;
	OutTelemetry.MaxY = ActiveBounds.MaxY;
	OutTelemetry.DistanceCm = LastBlendFactor.DistanceCm;
	OutTelemetry.BandU = LastBlendFactor.BandU;
	OutTelemetry.EdgeT = LastBlendFactor.T;
	OutTelemetry.bClamping = bWasClamping;
	OutTelemetry.EffectiveWallM = LastEffectiveWallM;
	OutTelemetry.OverhangM = MeasuredMinOpenOverhangM;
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

UMaterialParameterCollection* FSharkBoundaryMurkController::ReadMpcProp(const UObject* Obj, FName PropName)
{
	if (!IsValid(Obj))
	{
		return nullptr;
	}
	if (const FObjectPropertyBase* ObjProp = FindFProperty<FObjectPropertyBase>(Obj->GetClass(), PropName))
	{
		UObject* RawObj = ObjProp->GetObjectPropertyValue_InContainer(Obj);
		return Cast<UMaterialParameterCollection>(RawObj);
	}
	return nullptr;
}
