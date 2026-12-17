#include "SharkStartMapQA.h"
#include "SharkHydratorTypes.h"

#include "Camera/CameraComponent.h"
#include "Camera/PlayerCameraManager.h"
#include "CollisionQueryParams.h"
#include "Components/PrimitiveComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Containers/StringConv.h"
#include "Engine/Engine.h"
#include "Engine/HitResult.h"
#include "Engine/PostProcessVolume.h"
#include "Engine/Scene.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/Actor.h"
#include "GameFramework/Character.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/GameModeBase.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/PlayerController.h"
#include "HAL/FileManager.h"
#include "HAL/IConsoleManager.h"
#include "Kismet/GameplayStatics.h"
#include "Materials/Material.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Materials/MaterialInterface.h"
#include "Materials/MaterialParameterCollection.h"
#include "Materials/MaterialParameterCollectionInstance.h"
#include "Misc/CommandLine.h"
#include "Misc/DateTime.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "UObject/UObjectIterator.h"
#include "UObject/UnrealType.h"

namespace
{
	// Self-contained 16-playable-map allow-list & PlayerBounds_Orig fallback table (UE cm).
	// Strictly excludes L_MainMenu and L_SunkenCity. Kept independent of SharkBoundaryMurk.h
	// so this file compiles unchanged on both lane/shark-murk-edges and v1.0.12 (5f513b8).
	static const FSharkStartMapQA::FPlayableMapBoundsEntry GQaPlayableMaps[] =
	{
		{ TEXT("L_AfricaReef"),      -3073.00,   2641.00,  -2041.00,   3361.00 },
		{ TEXT("L_AjantaTemple"),    -3973.00,   3097.00,  -3611.50,   1945.00 },
		{ TEXT("L_AustraliaReef"),   -1825.00,   3697.00,  -2233.00,   8521.00 },
		{ TEXT("L_CaliforniaBeach"), -4873.00,   5701.00,  -6409.00,   3385.00 },
		{ TEXT("L_CaribicReef"),     -1993.00,   5485.00,  -1177.00,   6289.00 },
		{ TEXT("L_CaribicWreck"),    -1639.00,   3049.00,  -4513.00,   3553.00 },
		{ TEXT("L_CrackCanyon"),     -5305.00,   2185.00,  -2761.00,   1249.00 },
		{ TEXT("L_CubaCaves"),       -4249.00,   3241.00,  -2521.00,   5041.00 },
		{ TEXT("L_FloridaPlatform"),  1223.00,  11113.00,   2447.00,  16129.00 },
		{ TEXT("L_HawaiiWreck"),     -1537.00,   4513.00,   -817.00,   5569.00 },
		{ TEXT("L_MontereyReef"),     -119.35,   5484.98,    360.23,   7993.87 },
		{ TEXT("L_Mystery"),          6551.00,  19729.00,  -8953.00,    121.00 },
		{ TEXT("L_PalauReef"),       -1513.00,   7297.00,  -1417.00,   9049.00 },
		{ TEXT("L_RhodosTemple"),    -2137.00,   2305.00,  -2431.00,   1609.00 },
		{ TEXT("L_RockGate"),        -1489.00,   3433.00,  -1441.00,   3865.00 },
		{ TEXT("L_TahitiIsland"),    -3313.00,   3841.00,    -25.00,   4081.00 },
	};

	static bool QaReadBoolProp(const UObject* Obj, FName PropName, bool& OutVal)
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

	static bool QaReadFloatProp(const UObject* Obj, FName PropName, float& OutVal)
	{
		if (!IsValid(Obj))
		{
			return false;
		}
		if (const FFloatProperty* FloatProp = FindFProperty<FFloatProperty>(Obj->GetClass(), PropName))
		{
			const float Val = FloatProp->GetPropertyValue_InContainer(Obj);
			if (FMath::IsFinite(Val))
			{
				OutVal = Val;
				return true;
			}
		}
		if (const FDoubleProperty* DoubleProp = FindFProperty<FDoubleProperty>(Obj->GetClass(), PropName))
		{
			const double Val = DoubleProp->GetPropertyValue_InContainer(Obj);
			if (FMath::IsFinite(Val))
			{
				OutVal = static_cast<float>(Val);
				return true;
			}
		}
		return false;
	}

	static std::string QaToUtf8StdString(const FString& InStr)
	{
		if (InStr.IsEmpty())
		{
			return std::string();
		}
		FTCHARToUTF8 Utf8(*InStr);
		return std::string(Utf8.Get(), static_cast<size_t>(Utf8.Length()));
	}

	static FString QaSanitizeLogToken(const FString& Raw)
	{
		FString Clean = Raw;
		Clean.TrimStartAndEndInline();
		Clean.ReplaceInline(TEXT("\r"), TEXT(""));
		Clean.ReplaceInline(TEXT("\n"), TEXT(""));
		Clean.ReplaceInline(TEXT("\t"), TEXT("_"));
		Clean.ReplaceInline(TEXT(" "), TEXT("_"));
		Clean.ReplaceInline(TEXT("\""), TEXT(""));
		return Clean.IsEmpty() ? TEXT("NONE") : Clean;
	}

	static bool QaIsIgnoredSnapActorOrComp(const AActor* Actor, const UPrimitiveComponent* Comp)
	{
		static const FName EdgeMirrorTag(TEXT("Cand75EdgeMirror"));
		static const FName OobBackdropTag(TEXT("SharkOobBackdrop"));

		if (IsValid(Actor))
		{
			if (Actor->IsA<APawn>())
			{
				return true;
			}
			if (Actor->ActorHasTag(EdgeMirrorTag) || Actor->ActorHasTag(OobBackdropTag))
			{
				return true;
			}
			if (SharkQaSnap::IsIgnoredSurfaceOrNonSeabedName(QaToUtf8StdString(Actor->GetName())))
			{
				return true;
			}
			if (const UClass* Cls = Actor->GetClass())
			{
				if (SharkQaSnap::IsIgnoredSurfaceOrNonSeabedName(QaToUtf8StdString(Cls->GetName())))
				{
					return true;
				}
			}
		}

		if (IsValid(Comp))
		{
			if (Comp->ComponentHasTag(EdgeMirrorTag) || Comp->ComponentHasTag(OobBackdropTag))
			{
				return true;
			}
			if (SharkQaSnap::IsIgnoredSurfaceOrNonSeabedName(QaToUtf8StdString(Comp->GetName())))
			{
				return true;
			}
			if (const UStaticMeshComponent* SMC = Cast<UStaticMeshComponent>(Comp))
			{
				if (const UStaticMesh* SM = SMC->GetStaticMesh())
				{
					if (SharkQaSnap::IsIgnoredSurfaceOrNonSeabedName(QaToUtf8StdString(SM->GetName())))
					{
						return true;
					}
				}
			}
		}

		return false;
	}

	static FString QaDescribeHitActor(const AActor* Actor, const UPrimitiveComponent* Comp)
	{
		FString ActorName = IsValid(Actor) ? Actor->GetName() : TEXT("NONE");
		if (const UStaticMeshComponent* SMC = Cast<UStaticMeshComponent>(Comp))
		{
			if (const UStaticMesh* SM = SMC->GetStaticMesh())
			{
				const FString MeshName = SM->GetName();
				if (!MeshName.IsEmpty() && !ActorName.Contains(MeshName, ESearchCase::IgnoreCase))
				{
					return QaSanitizeLogToken(FString::Printf(TEXT("%s:%s"), *ActorName, *MeshName));
				}
			}
		}
		return QaSanitizeLogToken(ActorName);
	}

	static UMaterialInstanceDynamic* QaReadMidProp(const UObject* Obj, FName PropName)
	{
		if (!IsValid(Obj))
		{
			return nullptr;
		}
		if (const FObjectPropertyBase* ObjProp = FindFProperty<FObjectPropertyBase>(Obj->GetClass(), PropName))
		{
			return Cast<UMaterialInstanceDynamic>(ObjProp->GetObjectPropertyValue_InContainer(Obj));
		}
		return nullptr;
	}

	static UMaterialParameterCollection* QaReadMpcProp(const UObject* Obj, FName PropName)
	{
		if (!IsValid(Obj))
		{
			return nullptr;
		}
		if (const FObjectPropertyBase* ObjProp = FindFProperty<FObjectPropertyBase>(Obj->GetClass(), PropName))
		{
			return Cast<UMaterialParameterCollection>(ObjProp->GetObjectPropertyValue_InContainer(Obj));
		}
		return nullptr;
	}

	static FString QaFormatScalar(const UMaterialInterface* Mat, FName ParamName)
	{
		float Val = 0.0f;
		if (IsValid(Mat) && Mat->GetScalarParameterValue(FMaterialParameterInfo(ParamName), Val) && FMath::IsFinite(Val))
		{
			return FString::Printf(TEXT("%.4f"), Val);
		}
		return TEXT("NA");
	}

	static FString QaFormatVector(const UMaterialInterface* Mat, FName ParamName)
	{
		FLinearColor Val = FLinearColor::Black;
		if (IsValid(Mat) && Mat->GetVectorParameterValue(FMaterialParameterInfo(ParamName), Val))
		{
			return FString::Printf(TEXT("(%.4f,%.4f,%.4f)"), Val.R, Val.G, Val.B);
		}
		return TEXT("NA");
	}

	static FString QaFormatMpcScalar(UMaterialParameterCollectionInstance* Inst, FName ParamName)
	{
		float Val = 0.0f;
		if (IsValid(Inst) && Inst->GetScalarParameterValue(ParamName, Val) && FMath::IsFinite(Val))
		{
			return FString::Printf(TEXT("%.4f"), Val);
		}
		return TEXT("NA");
	}

	static bool QaMatHasAnyFogParam(const UMaterialInterface* Mat)
	{
		if (!IsValid(Mat))
		{
			return false;
		}
		float Dummy = 0.0f;
		return Mat->GetScalarParameterValue(FMaterialParameterInfo(FName(TEXT("FogEndM"))), Dummy)
			|| Mat->GetScalarParameterValue(FMaterialParameterInfo(FName(TEXT("FogRhoPerM"))), Dummy)
			|| Mat->GetScalarParameterValue(FMaterialParameterInfo(FName(TEXT("MurkPerM"))), Dummy)
			|| Mat->GetScalarParameterValue(FMaterialParameterInfo(FName(TEXT("EdgeDistM"))), Dummy);
	}

	static FString QaDescribeBlendableObject(UObject* Obj)
	{
		if (!IsValid(Obj))
		{
			return TEXT("None");
		}
		if (const UMaterialInstanceDynamic* Mid = Cast<UMaterialInstanceDynamic>(Obj))
		{
			const FString ParentName = IsValid(Mid->Parent) ? Mid->Parent->GetName() : TEXT("None");
			return FString::Printf(TEXT("%s(MID,par=%s)"), *Mid->GetName(), *ParentName);
		}
		if (const UMaterialInterface* Mat = Cast<UMaterialInterface>(Obj))
		{
			const UMaterial* Base = Mat->GetMaterial();
			const FString BaseName = IsValid(Base) ? Base->GetName() : TEXT("None");
			return FString::Printf(TEXT("%s(base=%s)"), *Mat->GetName(), *BaseName);
		}
		return Obj->GetName();
	}
}

FString FSharkStartMapQA::NormalizeMapName(const FString& RawName)
{
	FString Clean = RawName;
	Clean.TrimStartAndEndInline();
	Clean.ReplaceInline(TEXT("\\"), TEXT("/"));

	int32 SlashIdx = INDEX_NONE;
	if (Clean.FindLastChar(TEXT('/'), SlashIdx))
	{
		Clean.RightChopInline(SlashIdx + 1, EAllowShrinking::No);
	}

	int32 DotIdx = INDEX_NONE;
	if (Clean.FindChar(TEXT('.'), DotIdx))
	{
		Clean.LeftInline(DotIdx, EAllowShrinking::No);
	}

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

const FSharkStartMapQA::FPlayableMapBoundsEntry* FSharkStartMapQA::FindPlayableMapEntry(const FString& NormalizedMapName)
{
	for (int32 i = 0; i < UE_ARRAY_COUNT(GQaPlayableMaps); ++i)
	{
		if (NormalizedMapName.Equals(GQaPlayableMaps[i].MapName, ESearchCase::IgnoreCase))
		{
			return &GQaPlayableMaps[i];
		}
	}
	return nullptr;
}

FString FSharkStartMapQA::ResolveWorldMapName(UWorld* World)
{
	if (!IsValid(World))
	{
		return FString();
	}
	FString RawName;
	if (UPackage* Pkg = World->GetOutermost())
	{
		RawName = Pkg->GetName();
	}
	if (RawName.IsEmpty())
	{
		RawName = World->GetName();
	}
	return NormalizeMapName(RawName);
}

FString FSharkStartMapQA::GetQaLogFilePath()
{
	const FString QaDir = FPaths::ConvertRelativePathToFull(FPaths::Combine(FPaths::ProjectSavedDir(), TEXT("QA")));
	return FPaths::Combine(QaDir, TEXT("murk_qa.txt"));
}

void FSharkStartMapQA::AppendQaLogLine(const FString& Line)
{
	if (!bStartMapSessionActive)
	{
		return;
	}

	const FString QaLogPath = GetQaLogFilePath();
	if (!bQaDirCreated)
	{
		const FString QaDir = FPaths::GetPath(QaLogPath);
		IFileManager::Get().MakeDirectory(*QaDir, true);
		bQaDirCreated = true;
	}

	const FString WithNewline = Line + LINE_TERMINATOR;
	FFileHelper::SaveStringToFile(
		WithNewline,
		*QaLogPath,
		FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM,
		&IFileManager::Get(),
		FILEWRITE_Append);
}

void FSharkStartMapQA::InitializeFromCommandLine()
{
	Shutdown();

	const TCHAR* CmdLine = FCommandLine::Get();
	FString RawMapArg;
	if (!FParse::Value(CmdLine, TEXT("StartMap="), RawMapArg, /*bShouldStopOnSeparator=*/false))
	{
		return;
	}

	RawMapArg.TrimStartAndEndInline();
	RawMapArg.TrimQuotesInline();
	RawMapArg.RemoveFromStart(TEXT("\""), ESearchCase::CaseSensitive);
	RawMapArg.RemoveFromEnd(TEXT("\""), ESearchCase::CaseSensitive);
	RawMapArg.TrimStartAndEndInline();
	if (RawMapArg.IsEmpty())
	{
		return;
	}

	// Support optional embedded options in -StartMap=/Game/Shark/Maps/L_RockGate?hunt=1?qafrz=1
	FString MapPart = RawMapArg;
	FString InlineOpts;
	int32 QueryIdx = INDEX_NONE;
	if (MapPart.FindChar(TEXT('?'), QueryIdx))
	{
		InlineOpts = MapPart.Mid(QueryIdx + 1);
		MapPart.LeftInline(QueryIdx, EAllowShrinking::No);
	}

	MapPart.ReplaceInline(TEXT("\\"), TEXT("/"));
	MapPart.TrimStartAndEndInline();

	// Strip optional trailing ".ObjectName" suffix (e.g. /Game/Shark/Maps/L_RockGate.L_RockGate)
	int32 DotIdx = INDEX_NONE;
	if (MapPart.FindLastChar(TEXT('.'), DotIdx))
	{
		int32 SlashIdx = INDEX_NONE;
		MapPart.FindLastChar(TEXT('/'), SlashIdx);
		if (DotIdx > SlashIdx)
		{
			MapPart.LeftInline(DotIdx, EAllowShrinking::No);
		}
	}

	if (MapPart.IsEmpty())
	{
		return;
	}

	// If a package path was provided, only allow /Game/Shark/Maps/<Map> (no subdirs or other roots).
	if (MapPart.Contains(TEXT("/")))
	{
		const TCHAR* MapsPrefix = TEXT("/Game/Shark/Maps/");
		const int32 PrefixLen = FCString::Strlen(MapsPrefix);
		if (!MapPart.StartsWith(MapsPrefix, ESearchCase::IgnoreCase)
			|| MapPart.Mid(PrefixLen).Contains(TEXT("/")))
		{
			UE_LOG(LogSharkHydrator, Warning,
				TEXT("[SharkStartMap] Ignoring -StartMap='%s': expected <Map> or /Game/Shark/Maps/<Map>."),
				*RawMapArg);
			return;
		}
	}

	// Strictly allow-list the 16 playable maps (rejects L_MainMenu, L_SunkenCity, and unknown maps).
	const FString CandidateNorm = NormalizeMapName(MapPart);
	const FPlayableMapBoundsEntry* Entry = FindPlayableMapEntry(CandidateNorm);
	if (!Entry && !CandidateNorm.StartsWith(TEXT("L_"), ESearchCase::IgnoreCase) && !MapPart.Contains(TEXT("/")))
	{
		Entry = FindPlayableMapEntry(TEXT("L_") + CandidateNorm);
	}
	if (!Entry)
	{
		UE_LOG(LogSharkHydrator, Warning,
			TEXT("[SharkStartMap] Ignoring -StartMap='%s' (norm='%s'): not one of the 16 playable maps."),
			*RawMapArg, *CandidateNorm);
		return;
	}

	StartMapNormalizedName = Entry->MapName;
	StartMapPackagePath = FString::Printf(TEXT("/Game/Shark/Maps/%s"), Entry->MapName);

	// Optional explicit -StartMapOpts=<opts> (accepts '?' separators; "none" forces empty options).
	FString ExplicitOpts;
	const bool bHasExplicitOpts = FParse::Value(CmdLine, TEXT("StartMapOpts="), ExplicitOpts, /*bShouldStopOnSeparator=*/false);
	if (bHasExplicitOpts)
	{
		ExplicitOpts.TrimStartAndEndInline();
		ExplicitOpts.TrimQuotesInline();
		ExplicitOpts.RemoveFromStart(TEXT("\""), ESearchCase::CaseSensitive);
		ExplicitOpts.RemoveFromEnd(TEXT("\""), ESearchCase::CaseSensitive);
		ExplicitOpts.TrimStartAndEndInline();
		while (ExplicitOpts.StartsWith(TEXT("?")))
		{
			ExplicitOpts.RightChopInline(1, EAllowShrinking::No);
		}
	}

	while (InlineOpts.StartsWith(TEXT("?")))
	{
		InlineOpts.RightChopInline(1, EAllowShrinking::No);
	}

	if (bHasExplicitOpts && ExplicitOpts.Equals(TEXT("none"), ESearchCase::IgnoreCase))
	{
		StartMapOptions.Reset();
	}
	else if (!InlineOpts.IsEmpty() && !ExplicitOpts.IsEmpty())
	{
		StartMapOptions = InlineOpts + TEXT("?") + ExplicitOpts;
	}
	else if (!ExplicitOpts.IsEmpty())
	{
		StartMapOptions = ExplicitOpts;
	}
	else if (!InlineOpts.IsEmpty())
	{
		StartMapOptions = InlineOpts;
	}
	else
	{
		// BP_SharkGameMode::StartInMenu defaults to true; default to hunt=1 so the dive starts immediately.
		StartMapOptions = TEXT("hunt=1");
	}

	// Optional scratch-only seabed snap options — strictly gated on valid -StartMap= AND qasnap=1.
	SnapOpts = SharkQaSnap::ParseStartMapOptions(QaToUtf8StdString(StartMapOptions));

	// Optional scratch-only QA brightness/exposure overrides — strictly gated on valid -StartMap=.
	float ParsedGamma = 0.0f;
	if (FParse::Value(CmdLine, TEXT("StartMapGamma="), ParsedGamma) && FMath::IsFinite(ParsedGamma) && ParsedGamma > 0.1f)
	{
		bHasGammaOverride = true;
		GammaOverride = FMath::Clamp(ParsedGamma, 1.0f, 5.0f);
	}

	float ParsedExposureBias = 0.0f;
	if (FParse::Value(CmdLine, TEXT("StartMapExposureBias="), ParsedExposureBias) && FMath::IsFinite(ParsedExposureBias))
	{
		bHasExposureBiasOverride = true;
		ExposureBiasOverride = FMath::Clamp(ParsedExposureBias, -4.0f, 6.0f);
	}

	bStartMapSessionActive = true;
	bStartMapPending = true;

	UE_LOG(LogSharkHydrator, Log,
		TEXT("[SharkStartMap] Armed one-shot redirect: map='%s' (norm='%s'), opts='%s', qa_log='%s', qasnap=%d, gamma_ovr=%d(%.2f), ev_ovr=%d(%.2f)"),
		*StartMapPackagePath, *StartMapNormalizedName, *StartMapOptions, *GetQaLogFilePath(),
		SnapOpts.bSnapEnabled ? 1 : 0,
		bHasGammaOverride ? 1 : 0, GammaOverride,
		bHasExposureBiasOverride ? 1 : 0, ExposureBiasOverride);
}

void FSharkStartMapQA::ResetWorldSnapState()
{
	bSnapHit = false;
	bSnapLogged = false;
	bSnappedThisTick = false;
	SnapHitZ = 0.0;
	SnapCamOffsetZ = 31.0;
	SnapHitActorName.Reset();
	SnappedPawnLoc = FVector::ZeroVector;
	SnappedControlRot = FRotator::ZeroRotator;
	LastSnapTraceElapsedSec = -10.0;
	SnapTraceAttempts = 0;
}

void FSharkStartMapQA::Shutdown()
{
	bStartMapSessionActive = false;
	bStartMapPending = false;
	bStartMapTriggered = false;
	StartMapMenuTickCount = 0;
	StartMapPackagePath.Reset();
	StartMapNormalizedName.Reset();
	StartMapOptions.Reset();
	SnapOpts = SharkQaSnap::FQaSnapOptions();
	ResetWorldSnapState();
	bHasGammaOverride = false;
	GammaOverride = 2.2f;
	bHasExposureBiasOverride = false;
	ExposureBiasOverride = 0.0f;
	TrackedWorld.Reset();
	WorldElapsedSec = 0.0;
	LastLogElapsedSec = -10.0;
	bQaDirCreated = false;
}

void FSharkStartMapQA::TryTriggerStartMapRedirect(UWorld* World)
{
	if (!bStartMapPending || bStartMapTriggered || !IsValid(World) || !World->IsGameWorld())
	{
		return;
	}

	if (!World->HasBegunPlay() || World->GetFirstPlayerController() == nullptr)
	{
		return;
	}

	const FString CurrentNorm = ResolveWorldMapName(World);

	// If already on the requested map, consume without reopening.
	if (CurrentNorm.Equals(StartMapNormalizedName, ESearchCase::IgnoreCase))
	{
		bStartMapPending = false;
		bStartMapTriggered = true;
		const FString Ts = FDateTime::Now().ToIso8601();
		const FString GammaOvrStr = bHasGammaOverride ? FString::Printf(TEXT("%.2f"), GammaOverride) : TEXT("none");
		const FString EvOvrStr = bHasExposureBiasOverride ? FString::Printf(TEXT("%.2f"), ExposureBiasOverride) : TEXT("none");
		AppendQaLogLine(FString::Printf(
			TEXT("[STARTMAP_OPEN] ts=%s action=already_on_target map=%s pkg=%s opts=\"%s\" gamma_ovr=%s ev_ovr=%s"),
			*Ts, *CurrentNorm, *StartMapPackagePath, *StartMapOptions, *GammaOvrStr, *EvOvrStr));
		return;
	}

	// Wait a few ticks after L_MainMenu begins play so MoviePlayer & frame-1 HUD init unwind cleanly.
	++StartMapMenuTickCount;
	if (StartMapMenuTickCount < 5)
	{
		return;
	}

	// Mark consumed BEFORE OpenLevel so returning to L_MainMenu later never re-triggers.
	bStartMapPending = false;
	bStartMapTriggered = true;

	const FString Ts = FDateTime::Now().ToIso8601();
	const FString GammaOvrStr = bHasGammaOverride ? FString::Printf(TEXT("%.2f"), GammaOverride) : TEXT("none");
	const FString EvOvrStr = bHasExposureBiasOverride ? FString::Printf(TEXT("%.2f"), ExposureBiasOverride) : TEXT("none");
	AppendQaLogLine(FString::Printf(
		TEXT("[STARTMAP_OPEN] ts=%s action=open_level from=%s target=%s pkg=%s ticks=%d opts=\"%s\" gamma_ovr=%s ev_ovr=%s"),
		*Ts, *CurrentNorm, *StartMapNormalizedName, *StartMapPackagePath, StartMapMenuTickCount, *StartMapOptions,
		*GammaOvrStr, *EvOvrStr));

	UE_LOG(LogSharkHydrator, Log,
		TEXT("[SharkStartMap] Opening '%s' with options '%s' (from '%s' after %d ticks)."),
		*StartMapPackagePath, *StartMapOptions, *CurrentNorm, StartMapMenuTickCount);

	UGameplayStatics::OpenLevel(World, FName(*StartMapPackagePath), /*bAbsolute=*/true, StartMapOptions);
}

void FSharkStartMapQA::ApplyQaBrightnessOverrides(UWorld* World)
{
	if (!bStartMapSessionActive || !IsValid(World))
	{
		return;
	}

	if (bHasGammaOverride && GEngine != nullptr)
	{
		GEngine->DisplayGamma = GammaOverride;
	}

	if (bHasExposureBiasOverride)
	{
		for (TActorIterator<APostProcessVolume> It(World); It; ++It)
		{
			APostProcessVolume* PPV = *It;
			if (!IsValid(PPV) || !PPV->bEnabled)
			{
				continue;
			}
			PPV->Settings.bOverride_AutoExposureBias = true;
			PPV->Settings.AutoExposureBias = ExposureBiasOverride;
		}
	}
}

bool FSharkStartMapQA::PerformSeabedLineTrace(
	UWorld* World,
	double TraceX,
	double TraceY,
	double WaterSurfaceZ,
	APawn* IgnorePawn,
	double& OutHitZ,
	FString& OutHitActorName) const
{
	if (!IsValid(World))
	{
		return false;
	}

	static constexpr double StartAboveZ = 2000.0;
	static constexpr double EndBelowZ = -20000.0;
	static constexpr int32 MaxStepIterations = 16;

	auto RunSteppedTrace = [&](int32 TraceMode) -> bool
	{
		FCollisionQueryParams Params(FName(TEXT("SharkQaSeabedSnap")), /*bInTraceComplex=*/true);
		Params.bReturnPhysicalMaterial = false;
		if (IsValid(IgnorePawn))
		{
			Params.AddIgnoredActor(IgnorePawn);
		}

		double CurStartZ = StartAboveZ;
		for (int32 Iter = 0; Iter < MaxStepIterations && CurStartZ > EndBelowZ + 10.0; ++Iter)
		{
			const FVector Start(TraceX, TraceY, CurStartZ);
			const FVector End(TraceX, TraceY, EndBelowZ);

			TArray<FHitResult> Hits;
			bool bAnyHit = false;
			if (TraceMode == 0)
			{
				bAnyHit = World->LineTraceMultiByChannel(Hits, Start, End, ECC_Visibility, Params);
			}
			else if (TraceMode == 1)
			{
				FCollisionObjectQueryParams ObjParams(ECC_WorldStatic);
				bAnyHit = World->LineTraceMultiByObjectType(Hits, Start, End, ObjParams, Params);
			}
			else
			{
				bAnyHit = World->LineTraceMultiByChannel(Hits, Start, End, ECC_WorldStatic, Params);
			}

			if (!bAnyHit || Hits.Num() == 0)
			{
				break;
			}

			Hits.Sort([](const FHitResult& A, const FHitResult& B)
			{
				return A.Distance < B.Distance;
			});

			double LowestHitZ = CurStartZ;
			for (const FHitResult& Hit : Hits)
			{
				const double HitZ = static_cast<double>(Hit.ImpactPoint.Z);
				if (FMath::IsFinite(HitZ))
				{
					LowestHitZ = FMath::Min(LowestHitZ, HitZ);
				}

				const AActor* HitActor = Hit.GetActor();
				const UPrimitiveComponent* HitComp = Hit.GetComponent();
				const bool bIgnoredActorOrComp = QaIsIgnoredSnapActorOrComp(HitActor, HitComp);
				const bool bBelowSurface = SharkQaSnap::IsValidSeabedHitZ(HitZ, WaterSurfaceZ);

				if (!bIgnoredActorOrComp && bBelowSurface)
				{
					OutHitZ = HitZ;
					OutHitActorName = QaDescribeHitActor(HitActor, HitComp);
					return true;
				}

				// Ignore non-seabed actors (pawns, water planes, bounds) so subsequent steps pass right through them.
				// Never blacklist valid terrain/rock actors that merely had an above-water cliff face!
				if (bIgnoredActorOrComp && IsValid(HitActor))
				{
					Params.AddIgnoredActor(HitActor);
				}
			}

			double NextStartZ = LowestHitZ - 5.0;
			if (LowestHitZ >= WaterSurfaceZ - 10.0)
			{
				NextStartZ = FMath::Min(NextStartZ, WaterSurfaceZ - 5.0);
			}
			if (NextStartZ >= CurStartZ - 1.0)
			{
				NextStartZ = CurStartZ - 25.0;
			}
			CurStartZ = NextStartZ;
		}
		return false;
	};

	// Hydrated terrain meshes cook complex Chaos BVH trimeshes (CTF_UseComplexAsSimple) and respond
	// to ECC_Visibility (TraceTypeQuery1, matching s2_test.py seabed traces) and ECC_WorldStatic.
	if (RunSteppedTrace(0))
	{
		return true;
	}
	if (RunSteppedTrace(1))
	{
		return true;
	}
	return RunSteppedTrace(2);
}

void FSharkStartMapQA::HoldSnappedPawn(APlayerController* PC, APawn* Pawn)
{
	if (!IsValid(PC) || !IsValid(Pawn))
	{
		return;
	}

	if (ACharacter* Char = Cast<ACharacter>(Pawn))
	{
		if (UCharacterMovementComponent* CMC = Char->GetCharacterMovement())
		{
			CMC->GravityScale = 0.0f;
			if (CMC->MovementMode != MOVE_Flying)
			{
				CMC->SetMovementMode(MOVE_Flying);
			}
			CMC->StopMovementImmediately();
		}
	}

	Pawn->SetActorLocation(SnappedPawnLoc, /*bSweep=*/false, nullptr, ETeleportType::TeleportPhysics);
	PC->SetControlRotation(SnappedControlRot);
}

void FSharkStartMapQA::UpdateSeabedSnap(UWorld* World)
{
	bSnappedThisTick = false;

	// Strictly gated on -StartMap= AND qasnap=1.
	if (!bStartMapSessionActive || !SnapOpts.bSnapEnabled || !IsValid(World))
	{
		return;
	}

	APlayerController* PC = World->GetFirstPlayerController();
	APawn* Pawn = IsValid(PC) ? PC->GetPawn() : nullptr;
	if (!IsValid(PC) || !IsValid(Pawn))
	{
		return;
	}

	// Once snapped, continuously keep the QA pawn locked at the seabed pose (gravity disabled, zero drift).
	if (bSnapHit)
	{
		HoldSnappedPawn(PC, Pawn);
		return;
	}

	// Wait until BP_SharkGameMode::hunt()'s Delay(0.2) + ?qax/?qay/?qaz teleport + DevInit have settled.
	AGameModeBase* GM = World->GetAuthGameMode();
	bool bDevReady = false;
	if (IsValid(GM))
	{
		QaReadBoolProp(GM, FName(TEXT("DevReady")), bDevReady);
	}
	if (WorldElapsedSec < 0.35 || (!bDevReady && WorldElapsedSec < 0.75))
	{
		return;
	}

	// Retry periodically for up to 6.0 s if hydrated collision is still settling.
	static constexpr double MaxSnapRetryWindowSec = 6.0;
	static constexpr double RetryIntervalSec = 0.15;
	if (WorldElapsedSec > MaxSnapRetryWindowSec || (WorldElapsedSec - LastSnapTraceElapsedSec) < RetryIntervalSec)
	{
		return;
	}

	LastSnapTraceElapsedSec = WorldElapsedSec;
	++SnapTraceAttempts;

	float WaterSurfaceZ = 37.5f;
	if (IsValid(GM))
	{
		QaReadFloatProp(GM, FName(TEXT("WaterSurfaceZ")), WaterSurfaceZ);
	}

	// Verify BP_Diver camera Z offset above pawn root (31.0 cm per s2_test.py:151,222 & r6/r7 QA logs).
	double CamOffsetZ = 31.0;
	if (UCameraComponent* CamComp = Pawn->FindComponentByClass<UCameraComponent>())
	{
		const double RelZ = static_cast<double>(CamComp->GetRelativeLocation().Z);
		if (FMath::IsFinite(RelZ) && RelZ >= 1.0 && RelZ <= 120.0)
		{
			CamOffsetZ = RelZ;
		}
	}

	const FVector CurPawnLoc = Pawn->GetActorLocation();
	const double TraceX = SnapOpts.bHasX ? SnapOpts.X : static_cast<double>(CurPawnLoc.X);
	const double TraceY = SnapOpts.bHasY ? SnapOpts.Y : static_cast<double>(CurPawnLoc.Y);

	double HitZ = 0.0;
	FString HitActorName;
	if (!PerformSeabedLineTrace(World, TraceX, TraceY, static_cast<double>(WaterSurfaceZ), Pawn, HitZ, HitActorName))
	{
		return;
	}

	const SharkQaSnap::FSnapPlacement Placement = SharkQaSnap::ComputeSnapPlacement(
		HitZ, static_cast<double>(WaterSurfaceZ), CamOffsetZ);
	const double TargetPitch = SharkQaSnap::SelectSnapPitch(SnapOpts.bHasPitch, SnapOpts.Pitch);
	const double TargetYaw = SnapOpts.bHasYaw ? SnapOpts.Yaw : static_cast<double>(PC->GetControlRotation().Yaw);

	bSnapHit = true;
	bSnappedThisTick = true;
	SnapHitZ = HitZ;
	SnapCamOffsetZ = CamOffsetZ;
	SnapHitActorName = HitActorName;
	SnappedPawnLoc = FVector(TraceX, TraceY, Placement.TargetPawnZ);
	SnappedControlRot = FRotator(TargetPitch, TargetYaw, 0.0);

	HoldSnappedPawn(PC, Pawn);

	if (!bSnapLogged)
	{
		bSnapLogged = true;
		const FString Ts = FDateTime::Now().ToIso8601();
		AppendQaLogLine(FString::Printf(
			TEXT("[QA_SNAP] ts=%s t=%.2fs attempts=%d xy=(%.1f,%.1f) hit_z=%.1f target_cam_z=%.1f target_pawn_z=%.1f cam_off=%.1f rot=(p=%.2f,y=%.2f) hit_actor=%s"),
			*Ts, WorldElapsedSec, SnapTraceAttempts, TraceX, TraceY,
			SnapHitZ, Placement.TargetCamZ, Placement.TargetPawnZ, CamOffsetZ,
			TargetPitch, TargetYaw, *SnapHitActorName));
		UE_LOG(LogSharkHydrator, Log,
			TEXT("[SharkStartMap] Seabed snap succeeded (attempts=%d): xy=(%.1f,%.1f) hit_z=%.1f -> pawn_z=%.1f cam_z=%.1f rot=(p=%.2f,y=%.2f) actor=%s"),
			SnapTraceAttempts, TraceX, TraceY, SnapHitZ, Placement.TargetPawnZ, Placement.TargetCamZ,
			TargetPitch, TargetYaw, *SnapHitActorName);
	}
}

void FSharkStartMapQA::OnWorldPostActorTick(UWorld* World, float DeltaSeconds, const FSharkMurkQaTelemetry* MurkTelemetry)
{
	// Completely inert unless -StartMap= matched a playable map at startup.
	if (!bStartMapSessionActive || !IsValid(World) || !World->IsGameWorld())
	{
		return;
	}

	if (bStartMapPending && !bStartMapTriggered)
	{
		TryTriggerStartMapRedirect(World);
		return;
	}

	const FString NormMapName = ResolveWorldMapName(World);
	const FPlayableMapBoundsEntry* MapEntry = FindPlayableMapEntry(NormMapName);
	if (!MapEntry)
	{
		// Skip non-playable maps (e.g. L_MainMenu).
		return;
	}

	if (TrackedWorld.Get() != World)
	{
		TrackedWorld = World;
		WorldElapsedSec = 0.0;
		LastLogElapsedSec = -10.0;
		ResetWorldSnapState();
	}

	if (DeltaSeconds > 0.0f && FMath::IsFinite(DeltaSeconds))
	{
		WorldElapsedSec += static_cast<double>(FMath::Min(DeltaSeconds, 0.25f));
	}

	// Enforce gated scratch-only QA brightness overrides after DevApply/ApplyUserBri.
	ApplyQaBrightnessOverrides(World);

	// Apply gated QA seabed snap (no-op unless qasnap=1 is present in -StartMapOpts).
	UpdateSeabedSnap(World);

	// Emit one telemetry line immediately on entry and once per second thereafter.
	if (WorldElapsedSec - LastLogElapsedSec >= 1.0)
	{
		LastLogElapsedSec = WorldElapsedSec;
		EmitTelemetryLine(World, NormMapName, MapEntry, MurkTelemetry);
	}
}

void FSharkStartMapQA::EmitTelemetryLine(
	UWorld* World,
	const FString& NormMapName,
	const FPlayableMapBoundsEntry* MapEntry,
	const FSharkMurkQaTelemetry* MurkTelemetry)
{
	// 1. Camera location/rotation and Player Pawn location
	FVector CamLoc = FVector::ZeroVector;
	FRotator CamRot = FRotator::ZeroRotator;
	bool bHasCam = false;
	FVector PawnLoc = FVector::ZeroVector;
	bool bHasPawn = false;

	APlayerController* PC = World->GetFirstPlayerController();
	if (IsValid(PC))
	{
		APawn* Pawn = PC->GetPawn();
		if (IsValid(Pawn))
		{
			PawnLoc = Pawn->GetActorLocation();
			bHasPawn = true;
		}
		if (bSnappedThisTick && IsValid(Pawn))
		{
			if (UCameraComponent* CamComp = Pawn->FindComponentByClass<UCameraComponent>())
			{
				CamLoc = CamComp->GetComponentLocation();
			}
			else
			{
				CamLoc = PawnLoc + FVector(0.0, 0.0, SnapCamOffsetZ);
			}
			CamRot = SnappedControlRot;
			bHasCam = true;
		}
		else if (IsValid(PC->PlayerCameraManager))
		{
			CamLoc = PC->PlayerCameraManager->GetCameraLocation();
			CamRot = PC->PlayerCameraManager->GetCameraRotation();
			bHasCam = true;
		}
		else if (bHasPawn)
		{
			PC->GetPlayerViewPoint(CamLoc, CamRot);
			bHasCam = true;
		}
	}

	// 2. Playable bounds, nearest side, signed distance (cm & m), and yaw facing nearest side
	double MinX = MapEntry ? MapEntry->MinX : 0.0;
	double MaxX = MapEntry ? MapEntry->MaxX : 0.0;
	double MinY = MapEntry ? MapEntry->MinY : 0.0;
	double MaxY = MapEntry ? MapEntry->MaxY : 0.0;
	FString BoundsSrc = TEXT("qa_table");

	if (MurkTelemetry && MurkTelemetry->bBoundsValid)
	{
		MinX = MurkTelemetry->MinX;
		MaxX = MurkTelemetry->MaxX;
		MinY = MurkTelemetry->MinY;
		MaxY = MurkTelemetry->MaxY;
		BoundsSrc = MurkTelemetry->BoundsSource.IsEmpty() ? TEXT("controller") : MurkTelemetry->BoundsSource;
	}

	const double DNegX = CamLoc.X - MinX;
	const double DPosX = MaxX - CamLoc.X;
	const double DNegY = CamLoc.Y - MinY;
	const double DPosY = MaxY - CamLoc.Y;

	const TCHAR* NearSide = TEXT("+X");
	double DistCm = DPosX;
	double FaceYaw = 0.0;
	if (DNegX < DistCm)
	{
		DistCm = DNegX;
		NearSide = TEXT("-X");
		FaceYaw = 180.0;
	}
	if (DPosY < DistCm)
	{
		DistCm = DPosY;
		NearSide = TEXT("+Y");
		FaceYaw = 90.0;
	}
	if (DNegY < DistCm)
	{
		DistCm = DNegY;
		NearSide = TEXT("-Y");
		FaceYaw = -90.0;
	}
	const double DistM = DistCm / 100.0;

	// 3. Murk controller state
	const bool bMurkCtrlOn = (MurkTelemetry && MurkTelemetry->bControllerActive);
	const double EdgeT = bMurkCtrlOn ? MurkTelemetry->EdgeT : 0.0;
	const double BandU = bMurkCtrlOn ? MurkTelemetry->BandU : 0.0;
	const bool bClamping = bMurkCtrlOn && MurkTelemetry->bClamping;
	const FString EffWallStr = (bMurkCtrlOn && MurkTelemetry->EffectiveWallM > 0.0)
		? FString::Printf(TEXT("%.2f"), MurkTelemetry->EffectiveWallM)
		: TEXT("NA");
	const FString OverhangStr = (bMurkCtrlOn && MurkTelemetry->OverhangM > 0.0)
		? FString::Printf(TEXT("%.2f"), MurkTelemetry->OverhangM)
		: TEXT("NA");

	// 4. GameMode DevReady / DevPPMid / DevMPC / OptionsString
	AGameModeBase* GM = World->GetAuthGameMode();
	bool bDevReady = false;
	UMaterialInstanceDynamic* DevPP = nullptr;
	UMaterialInstanceDynamic* DevSF = nullptr;
	UMaterialInstanceDynamic* DevScat = nullptr;
	UMaterialParameterCollection* DevMpc = nullptr;
	FString GmOpts = TEXT("NONE");

	if (IsValid(GM))
	{
		QaReadBoolProp(GM, FName(TEXT("DevReady")), bDevReady);
		DevPP = QaReadMidProp(GM, FName(TEXT("DevPPMid")));
		DevSF = QaReadMidProp(GM, FName(TEXT("DevSFMid")));
		DevScat = QaReadMidProp(GM, FName(TEXT("DevScatMid")));
		DevMpc = QaReadMpcProp(GM, FName(TEXT("DevMPC")));
		GmOpts = GM->OptionsString;
		GmOpts.ReplaceInline(TEXT("\r"), TEXT(""));
		GmOpts.ReplaceInline(TEXT("\n"), TEXT(""));
		GmOpts.ReplaceInline(TEXT("\""), TEXT("'"));
	}

	if (!IsValid(DevMpc))
	{
		for (TObjectIterator<UMaterialParameterCollection> It; It; ++It)
		{
			UMaterialParameterCollection* Candidate = *It;
			if (IsValid(Candidate) && Candidate->GetName().Contains(TEXT("MPC_DiveLight"), ESearchCase::IgnoreCase))
			{
				DevMpc = Candidate;
				break;
			}
		}
	}

	// 5. Inspect all PostProcessVolumes (blendables + auto-exposure) and Camera blendables
	FString PpvBlendsStr;
	FString PpvAeStr;
	const UMaterialInterface* FallbackFogMat = nullptr;

	for (TActorIterator<APostProcessVolume> It(World); It; ++It)
	{
		APostProcessVolume* PPV = *It;
		if (!IsValid(PPV))
		{
			continue;
		}

		// Blendables on this PPV
		FString OnePpvBlends;
		for (const FWeightedBlendable& B : PPV->Settings.WeightedBlendables.Array)
		{
			if (!OnePpvBlends.IsEmpty())
			{
				OnePpvBlends += TEXT(",");
			}
			OnePpvBlends += FString::Printf(TEXT("%s:w=%.2f"), *QaDescribeBlendableObject(B.Object), B.Weight);

			if (!FallbackFogMat && B.Weight > 0.0f)
			{
				if (const UMaterialInterface* Mat = Cast<UMaterialInterface>(B.Object))
				{
					if (QaMatHasAnyFogParam(Mat))
					{
						FallbackFogMat = Mat;
					}
				}
			}
		}
		if (!PpvBlendsStr.IsEmpty())
		{
			PpvBlendsStr += TEXT(";");
		}
		PpvBlendsStr += FString::Printf(
			TEXT("%s(en=%d,unb=%d,pri=%.1f,bw=%.2f)[%s]"),
			*PPV->GetName(),
			PPV->bEnabled ? 1 : 0,
			PPV->bUnbound ? 1 : 0,
			PPV->Priority,
			PPV->BlendWeight,
			*OnePpvBlends);

		// Auto-exposure state on this PPV
		const FPostProcessSettings& S = PPV->Settings;
		if (!PpvAeStr.IsEmpty())
		{
			PpvAeStr += TEXT(";");
		}
		PpvAeStr += FString::Printf(
			TEXT("%s(m=%d[o=%d],bias=%.2f[o=%d],min=%.2f[o=%d],max=%.2f[o=%d])"),
			*PPV->GetName(),
			static_cast<int32>(S.AutoExposureMethod), S.bOverride_AutoExposureMethod ? 1 : 0,
			S.AutoExposureBias, S.bOverride_AutoExposureBias ? 1 : 0,
			S.AutoExposureMinBrightness, S.bOverride_AutoExposureMinBrightness ? 1 : 0,
			S.AutoExposureMaxBrightness, S.bOverride_AutoExposureMaxBrightness ? 1 : 0);
	}

	FString CamBlendsStr;
	if (IsValid(PC))
	{
		TArray<AActor*, TInlineAllocator<2>> CameraOwners;
		if (AActor* VT = PC->GetViewTarget())
		{
			CameraOwners.AddUnique(VT);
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
				FString OneCamBlends;
				for (const FWeightedBlendable& B : CamComp->PostProcessSettings.WeightedBlendables.Array)
				{
					if (!OneCamBlends.IsEmpty())
					{
						OneCamBlends += TEXT(",");
					}
					OneCamBlends += FString::Printf(TEXT("%s:w=%.2f"), *QaDescribeBlendableObject(B.Object), B.Weight);
				}
				if (!OneCamBlends.IsEmpty())
				{
					if (!CamBlendsStr.IsEmpty())
					{
						CamBlendsStr += TEXT(";");
					}
					CamBlendsStr += FString::Printf(TEXT("%s.%s(bw=%.2f)[%s]"),
						*Owner->GetName(), *CamComp->GetName(), CamComp->PostProcessBlendWeight, *OneCamBlends);
				}
			}
		}
	}

	// 6. Live read-back of driven PP material parameters (prefer DevPPMid, fallback to active PPV fog material)
	const UMaterialInterface* ProbeMat = IsValid(DevPP) ? static_cast<const UMaterialInterface*>(DevPP) : FallbackFogMat;
	const FString ProbeMatName = IsValid(ProbeMat) ? ProbeMat->GetName() : TEXT("NONE");

	const FString StrMurkShallow = QaFormatVector(ProbeMat, FName(TEXT("MurkShallow")));
	const FString StrMurkDeep    = QaFormatVector(ProbeMat, FName(TEXT("MurkDeep")));
	const FString StrDD          = QaFormatScalar(ProbeMat, FName(TEXT("DepthDarkenPerM")));
	const FString StrCDK         = QaFormatScalar(ProbeMat, FName(TEXT("CamDarkPerM")));
	const FString StrFogEndM     = QaFormatScalar(ProbeMat, FName(TEXT("FogEndM")));
	const FString StrFogStartM   = QaFormatScalar(ProbeMat, FName(TEXT("FogStartM")));
	const FString StrFogTurb     = QaFormatScalar(ProbeMat, FName(TEXT("FogTurbidity")));
	const FString StrFogRho      = QaFormatScalar(ProbeMat, FName(TEXT("FogRhoPerM")));
	const FString StrMurkPerM    = QaFormatScalar(ProbeMat, FName(TEXT("MurkPerM")));
	const FString StrReplace     = QaFormatScalar(ProbeMat, FName(TEXT("Replace")));
	const FString StrEdgeDistM   = QaFormatScalar(ProbeMat, FName(TEXT("EdgeDistM")));

	// 7. Live read-back of MPC_DiveLight scalars
	UMaterialParameterCollectionInstance* MpcInst = IsValid(DevMpc) ? World->GetParameterCollectionInstance(DevMpc) : nullptr;
	const FString StrWorldBriK   = QaFormatMpcScalar(MpcInst, FName(TEXT("WorldBriK")));
	const FString StrAbyssStartM = QaFormatMpcScalar(MpcInst, FName(TEXT("AbyssStartM")));
	const FString StrAbyssGrad   = QaFormatMpcScalar(MpcInst, FName(TEXT("AbyssGradStr")));
	const FString StrSurfFogK    = QaFormatMpcScalar(MpcInst, FName(TEXT("SurfFogK")));
	const FString StrTorchOn     = QaFormatMpcScalar(MpcInst, FName(TEXT("On")));

	// 8. DisplayGamma & EyeAdaptationQuality CVar
	const float DisplayGamma = (GEngine != nullptr) ? GEngine->DisplayGamma : 0.0f;
	int32 EaQual = -1;
	if (IConsoleVariable* EaVar = IConsoleManager::Get().FindConsoleVariable(TEXT("r.EyeAdaptationQuality")))
	{
		EaQual = EaVar->GetInt();
	}

	const FString Ts = FDateTime::Now().ToIso8601();
	const FString CamStr = bHasCam
		? FString::Printf(TEXT("(%.1f,%.1f,%.1f)"), CamLoc.X, CamLoc.Y, CamLoc.Z)
		: TEXT("NONE");
	const FString RotStr = bHasCam
		? FString::Printf(TEXT("(p=%.2f,y=%.2f)"), CamRot.Pitch, CamRot.Yaw)
		: TEXT("NONE");
	const FString PawnStr = bHasPawn
		? FString::Printf(TEXT("(%.1f,%.1f,%.1f)"), PawnLoc.X, PawnLoc.Y, PawnLoc.Z)
		: TEXT("NONE");
	const FString SnapHitZStr = bSnapHit
		? FString::Printf(TEXT("%.1f"), SnapHitZ)
		: TEXT("NA");
	const FString SnapCamZStr = bHasCam
		? FString::Printf(TEXT("%.1f"), CamLoc.Z)
		: TEXT("NA");
	const FString SnapHitActorStr = (bSnapHit && !SnapHitActorName.IsEmpty())
		? SnapHitActorName
		: TEXT("NONE");

	const FString DevPPName = IsValid(DevPP) ? DevPP->GetName() : TEXT("NONE");
	const FString DevSFName = IsValid(DevSF) ? DevSF->GetName() : TEXT("NONE");
	const FString DevScatName = IsValid(DevScat) ? DevScat->GetName() : TEXT("NONE");

	const FString Line = FString::Printf(
		TEXT("[QA_TICK] ts=%s t=%.2fs map=%s cam=%s cam_rot=%s pawn=%s snap=%d snap_hit=%d hit_z=%s cam_z=%s hit_actor=%s bounds=[%.1f,%.1f,%.1f,%.1f] bounds_src=%s near_side=%s dist_cm=%.1f dist_m=%.2f face_yaw=%.0f murk_ctrl=%s edge_t=%.3f band_u=%.3f clamp=%d eff_wall_m=%s overhang_m=%s dev_ready=%d dev_pp=%s dev_sf=%s dev_scat=%s gm_opts=\"%s\" pp_src=%s FogEndM=%s FogStartM=%s FogTurb=%s FogRho=%s MurkPerM=%s Replace=%s EdgeDistM=%s DepthDarkenPerM=%s CamDarkPerM=%s MurkShallow=%s MurkDeep=%s WorldBriK=%s AbyssStartM=%s AbyssGradStr=%s SurfFogK=%s TorchOn=%s gamma=%.3f ea_qual=%d ppv_ae=[%s] ppv_blends=[%s] cam_blends=[%s]"),
		*Ts, WorldElapsedSec, *NormMapName,
		*CamStr, *RotStr, *PawnStr,
		SnapOpts.bSnapEnabled ? 1 : 0, bSnapHit ? 1 : 0, *SnapHitZStr, *SnapCamZStr, *SnapHitActorStr,
		MinX, MaxX, MinY, MaxY, *BoundsSrc,
		NearSide, DistCm, DistM, FaceYaw,
		bMurkCtrlOn ? TEXT("ON") : TEXT("OFF"), EdgeT, BandU, bClamping ? 1 : 0, *EffWallStr, *OverhangStr,
		bDevReady ? 1 : 0,
		*DevPPName,
		*DevSFName,
		*DevScatName,
		*GmOpts,
		*ProbeMatName,
		*StrFogEndM, *StrFogStartM, *StrFogTurb, *StrFogRho, *StrMurkPerM, *StrReplace, *StrEdgeDistM,
		*StrDD, *StrCDK, *StrMurkShallow, *StrMurkDeep,
		*StrWorldBriK, *StrAbyssStartM, *StrAbyssGrad, *StrSurfFogK, *StrTorchOn,
		DisplayGamma, EaQual,
		*PpvAeStr, *PpvBlendsStr, *CamBlendsStr);

	AppendQaLogLine(Line);
}
