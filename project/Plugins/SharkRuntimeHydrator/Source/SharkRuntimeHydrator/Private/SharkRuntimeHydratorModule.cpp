#include "SharkRuntimeHydratorModule.h"
#include "SharkAchievements.h"
#include "SharkAudioHydrator.h"
#include "SharkBoundaryMurk.h"
#include "SharkHydratorManifest.h"
#include "SharkSkeletalMeshHydrator.h"
#include "SharkStaticMeshHydrator.h"
#include "SharkTextHydrator.h"
#include "SharkTextureHydrator.h"

#include "Engine/DataTable.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/StaticMesh.h"
#include "Engine/Texture2D.h"
#include "Engine/World.h"
#include "Engine/GameViewportClient.h"
#include "Framework/Application/IInputProcessor.h"
#include "Framework/Application/SlateApplication.h"
#include "GameFramework/Actor.h"
#include "GameFramework/GameModeBase.h"
#include "GameFramework/HUD.h"
#include "HAL/FileManager.h"
#include "HAL/PlatformMisc.h"
#include "HAL/PlatformProcess.h"
#include "HAL/PlatformTime.h"
#include "IImageWrapper.h"
#include "IImageWrapperModule.h"
#include "Input/Events.h"
#include "InputCoreTypes.h"
#include "Kismet/GameplayStatics.h"
#include "Misc/App.h"
#include "Misc/CommandLine.h"
#include "Misc/DateTime.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "Modules/ModuleManager.h"
#include "Sound/SoundWave.h"
#include "UnrealClient.h"
#include "UObject/UObjectGlobals.h"
#include "UObject/UObjectIterator.h"

#if PLATFORM_WINDOWS
#include "Windows/AllowWindowsPlatformTypes.h"
#include <Windows.h>
#include "Windows/HideWindowsPlatformTypes.h"
#endif

DEFINE_LOG_CATEGORY(LogSharkHydrator);

namespace
{
	static std::atomic<bool> GSharkPendingF3Capture{ false };
	static double GSharkLastF3TriggerTime = -10.0;

	static void RequestF3Capture()
	{
		const double Now = FPlatformTime::Seconds();
		if (Now - GSharkLastF3TriggerTime < 0.25)
		{
			return;
		}
		GSharkLastF3TriggerTime = Now;
		GSharkPendingF3Capture.store(true);
	}

	static bool SaveViewportPngDirect(FViewport* InViewport)
	{
		if (!InViewport)
		{
			return false;
		}
		const FIntPoint Size = InViewport->GetSizeXY();
		if (Size.X <= 0 || Size.Y <= 0)
		{
			return false;
		}

		TArray<FColor> Pixels;
		FReadSurfaceDataFlags Flags(RCM_UNorm, CubeFace_MAX);
		Flags.SetLinearToGamma(false);
		if (!InViewport->ReadPixels(Pixels, Flags) || Pixels.Num() != Size.X * Size.Y)
		{
			return false;
		}

		for (FColor& C : Pixels)
		{
			C.A = 255;
		}

		IImageWrapperModule& ImageWrapperModule = FModuleManager::LoadModuleChecked<IImageWrapperModule>(TEXT("ImageWrapper"));
		TSharedPtr<IImageWrapper> PngWriter = ImageWrapperModule.CreateImageWrapper(EImageFormat::PNG);
		if (!PngWriter.IsValid() || !PngWriter->SetRaw(Pixels.GetData(), Pixels.Num() * sizeof(FColor), Size.X, Size.Y, ERGBFormat::BGRA, 8))
		{
			return false;
		}

		const TArray64<uint8>& PngBytes = PngWriter->GetCompressed(0);
		if (PngBytes.Num() <= 0)
		{
			return false;
		}

		const FString ShotDir = FPaths::ConvertRelativePathToFull(FPaths::ScreenShotDir());
		IFileManager::Get().MakeDirectory(*ShotDir, true);
		const FDateTime Now = FDateTime::Now();
		const FString FileName = FString::Printf(
			TEXT("SharkRemake_%04d%02d%02d_%02d%02d%02d_%03d.png"),
			Now.GetYear(), Now.GetMonth(), Now.GetDay(),
			Now.GetHour(), Now.GetMinute(), Now.GetSecond(), Now.GetMillisecond());
		const FString FullPath = FPaths::Combine(ShotDir, FileName);
		const bool bOk = FFileHelper::SaveArrayToFile(PngBytes, *FullPath);
		UE_LOG(LogSharkHydrator, Log, TEXT("[SharkScreenshot] F3 direct PNG (%dx%d, %lld B, ok=%d) -> %s"),
			Size.X, Size.Y, static_cast<int64>(PngBytes.Num()), bOk ? 1 : 0, *FullPath);
		return bOk;
	}

	/** Shipping-safe global F3 instant screenshot hotkey (works in Menus, Pause, F8 Dev Studio & Live Dive). */
	class FSharkScreenshotInputProcessor final : public IInputProcessor
	{
	public:
		virtual void Tick(const float DeltaTime, FSlateApplication& SlateApp, TSharedRef<ICursor> Cursor) override
		{
		}

		virtual bool HandleKeyDownEvent(FSlateApplication& SlateApp, const FKeyEvent& InKeyEvent) override
		{
			if (InKeyEvent.GetKey() == EKeys::F3 && !InKeyEvent.IsRepeat())
			{
				RequestF3Capture();
			}
			// Never consume F3 so BP_SharkHUD can also play the shutter click & show next-frame toast.
			return false;
		}
	};
}

FSharkRuntimeHydratorModule& FSharkRuntimeHydratorModule::Get()
{
	return FModuleManager::LoadModuleChecked<FSharkRuntimeHydratorModule>(TEXT("SharkRuntimeHydrator"));
}

bool FSharkRuntimeHydratorModule::IsAvailable()
{
	return FModuleManager::Get().IsModuleLoaded(TEXT("SharkRuntimeHydrator"));
}

void FSharkRuntimeHydratorModule::StartupModule()
{
	// CRITICAL CLEAN-ROOM SAFETY:
	// Never hydrate retail assets while cooking, running editor python strip scripts, or editing assets in Unreal Editor!
	// Active in Packaged Development/Shipping builds, -game standalone runs, or explicit -SharkHydratorInEditor.
	const bool bIsCommandletOrCook = IsRunningCommandlet() || GIsCookerLoadingPackage;
	const bool bExplicitlyDisabled = FParse::Param(FCommandLine::Get(), TEXT("NoSharkHydrator"));
	const bool bIsEditorNonGame = GIsEditor
		&& !FParse::Param(FCommandLine::Get(), TEXT("game"))
		&& !FParse::Param(FCommandLine::Get(), TEXT("SharkHydratorInEditor"));

	if (bIsCommandletOrCook || bExplicitlyDisabled || bIsEditorNonGame)
	{
		UE_LOG(LogSharkHydrator, Log,
			TEXT("SharkRuntimeHydrator inactive in current mode (Commandlet=%d, EditorNonGame=%d, Disabled=%d)."),
			bIsCommandletOrCook ? 1 : 0, bIsEditorNonGame ? 1 : 0, bExplicitlyDisabled ? 1 : 0);
		return;
	}

	Manifest = MakeUnique<FSharkHydratorManifest>();
	AudioOverride = MakeUnique<FSharkAudioDecoderOverride>();
	TextHydrator = MakeUnique<FSharkTextHydrator>();
	AchievementManager = MakeUnique<FSharkAchievementManager>();
	AchievementManager->Initialize(TEXT("1.0.12"));
	BoundaryMurkController = MakeUnique<FSharkBoundaryMurkController>();
	BoundaryMurkController->Initialize();
	ParseStartMapCommandLine();

	TryInitializeRuntime();

	RegisterHotfixClasses();
	OnHotfixableAssetLoadedHandle = FCoreUObjectDelegates::OnHotfixableAssetLoaded.AddRaw(
		this, &FSharkRuntimeHydratorModule::HandleHotfixableAssetLoaded);
	PreLoadMapHandle = FCoreUObjectDelegates::PreLoadMap.AddRaw(
		this, &FSharkRuntimeHydratorModule::HandlePreLoadMap);
	PostLoadMapHandle = FCoreUObjectDelegates::PostLoadMapWithWorld.AddRaw(
		this, &FSharkRuntimeHydratorModule::HandlePostLoadMapWithWorld);
	PostWorldInitHandle = FWorldDelegates::OnPostWorldInitialization.AddRaw(
		this, &FSharkRuntimeHydratorModule::HandlePostWorldInitialization);
	LevelAddedToWorldHandle = FWorldDelegates::LevelAddedToWorld.AddRaw(
		this, &FSharkRuntimeHydratorModule::HandleLevelAddedToWorld);
	PostActorTickHandle = FWorldDelegates::OnWorldPostActorTick.AddRaw(
		this, &FSharkRuntimeHydratorModule::HandleWorldPostActorTick);

	if (bCacheReady)
	{
		SweepLoadedAssets();
	}

	// Register core ticker immediately so F3 screenshot hook binds as soon as Slate & Viewport come online,
	// even if cache discovery or OnWorldReady happens before Slate initializes.
	ScreenshotTickerHandle = FTSTicker::GetCoreTicker().AddTicker(
		FTickerDelegate::CreateLambda([this](float DeltaTime) -> bool
		{
			EnsureScreenshotHotkeyRegistered();
			if (AchievementManager.IsValid())
			{
				AchievementManager->Tick(DeltaTime);
			}

#if PLATFORM_WINDOWS
			static bool bWasF3Down = false;
			const bool bIsF3Down = (::GetAsyncKeyState(VK_F3) & 0x8000) != 0;
			if (bIsF3Down && !bWasF3Down)
			{
				DWORD FgPid = 0;
				HWND FgWnd = ::GetForegroundWindow();
				if (FgWnd)
				{
					::GetWindowThreadProcessId(FgWnd, &FgPid);
				}
				if (FgPid == ::GetCurrentProcessId())
				{
					RequestF3Capture();
				}
			}
			bWasF3Down = bIsF3Down;
#endif
			return true;
		}), 0.0f);
}

void FSharkRuntimeHydratorModule::ShutdownModule()
{
	if (OnHotfixableAssetLoadedHandle.IsValid())
	{
		FCoreUObjectDelegates::OnHotfixableAssetLoaded.Remove(OnHotfixableAssetLoadedHandle);
		OnHotfixableAssetLoadedHandle.Reset();
	}
	if (PreLoadMapHandle.IsValid())
	{
		FCoreUObjectDelegates::PreLoadMap.Remove(PreLoadMapHandle);
		PreLoadMapHandle.Reset();
	}
	if (PostLoadMapHandle.IsValid())
	{
		FCoreUObjectDelegates::PostLoadMapWithWorld.Remove(PostLoadMapHandle);
		PostLoadMapHandle.Reset();
	}
	if (PostWorldInitHandle.IsValid())
	{
		FWorldDelegates::OnPostWorldInitialization.Remove(PostWorldInitHandle);
		PostWorldInitHandle.Reset();
	}
	if (LevelAddedToWorldHandle.IsValid())
	{
		FWorldDelegates::LevelAddedToWorld.Remove(LevelAddedToWorldHandle);
		LevelAddedToWorldHandle.Reset();
	}
	if (PostActorTickHandle.IsValid())
	{
		FWorldDelegates::OnWorldPostActorTick.Remove(PostActorTickHandle);
		PostActorTickHandle.Reset();
	}

	UnregisterScreenshotHotkey();
	UnregisterHotfixClasses();

	if (BoundaryMurkController.IsValid())
	{
		BoundaryMurkController->Shutdown();
		BoundaryMurkController.Reset();
	}

	FSharkStaticMeshHydrator::ClearOobBackdropMeshCache();

	if (AchievementManager.IsValid())
	{
		AchievementManager->Shutdown();
		AchievementManager.Reset();
	}

	if (AudioOverride.IsValid())
	{
		AudioOverride->UnregisterFromAudioRegistry();
		AudioOverride.Reset();
	}

	TextHydrator.Reset();
	Manifest.Reset();
	HydratedObjects.Reset();
	BoundWorlds.Reset();
	PendingReentrantObjects.Reset();
	PendingBatchTextures.Reset();
	PendingBatchStaticMeshes.Reset();
	PendingBatchSkeletalMeshes.Reset();
	bDeferringTextureBatch = false;
	bRuntimeInitialized = false;
	bCacheReady = false;
	bStartMapPending = false;
	bStartMapTriggered = false;
	StartMapMenuTickCount = 0;
	StartMapPackagePath.Reset();
	StartMapNormalizedName.Reset();
	StartMapOptions.Reset();
}

void FSharkRuntimeHydratorModule::RegisterHotfixClasses()
{
	if (bHotfixClassesRegistered)
	{
		return;
	}
	FCoreUObjectDelegates::RegisterHotfixableAssetClass(UTexture2D::StaticClass());
	FCoreUObjectDelegates::RegisterHotfixableAssetClass(UStaticMesh::StaticClass());
	FCoreUObjectDelegates::RegisterHotfixableAssetClass(USkeletalMesh::StaticClass());
	FCoreUObjectDelegates::RegisterHotfixableAssetClass(USoundWave::StaticClass());
	FCoreUObjectDelegates::RegisterHotfixableAssetClass(UDataTable::StaticClass());
	bHotfixClassesRegistered = true;
}

void FSharkRuntimeHydratorModule::UnregisterHotfixClasses()
{
	if (!bHotfixClassesRegistered)
	{
		return;
	}
	FCoreUObjectDelegates::UnregisterHotfixableAssetClass(UTexture2D::StaticClass());
	FCoreUObjectDelegates::UnregisterHotfixableAssetClass(UStaticMesh::StaticClass());
	FCoreUObjectDelegates::UnregisterHotfixableAssetClass(USkeletalMesh::StaticClass());
	FCoreUObjectDelegates::UnregisterHotfixableAssetClass(USoundWave::StaticClass());
	FCoreUObjectDelegates::UnregisterHotfixableAssetClass(UDataTable::StaticClass());
	bHotfixClassesRegistered = false;
}

void FSharkRuntimeHydratorModule::EnsureScreenshotHotkeyRegistered()
{
	if (!OnViewportRenderedHandle.IsValid())
	{
		OnViewportRenderedHandle = UGameViewportClient::OnViewportRendered().AddLambda([](FViewport* InViewport)
		{
			if (GSharkPendingF3Capture.exchange(false))
			{
				SaveViewportPngDirect(InViewport);
			}
		});
	}
	if (!ScreenshotInputProcessor.IsValid() && FSlateApplication::IsInitialized())
	{
		ScreenshotInputProcessor = MakeShared<FSharkScreenshotInputProcessor>();
		FSlateApplication::Get().RegisterInputPreProcessor(ScreenshotInputProcessor);
		UE_LOG(LogSharkHydrator, Log, TEXT("Registered Shipping-safe direct F3 PNG screenshot hook (dir='%s')"), *FPaths::ScreenShotDir());
	}
}

void FSharkRuntimeHydratorModule::UnregisterScreenshotHotkey()
{
	if (ScreenshotTickerHandle.IsValid())
	{
		FTSTicker::GetCoreTicker().RemoveTicker(ScreenshotTickerHandle);
		ScreenshotTickerHandle.Reset();
	}
	if (OnViewportRenderedHandle.IsValid())
	{
		UGameViewportClient::OnViewportRendered().Remove(OnViewportRenderedHandle);
		OnViewportRenderedHandle.Reset();
	}
	if (ScreenshotInputProcessor.IsValid())
	{
		if (FSlateApplication::IsInitialized())
		{
			FSlateApplication::Get().UnregisterInputPreProcessor(ScreenshotInputProcessor);
		}
		ScreenshotInputProcessor.Reset();
	}
}

void FSharkRuntimeHydratorModule::TryInitializeRuntime()
{
	if (bRuntimeInitialized)
	{
		return;
	}
	bRuntimeInitialized = true;

	bool bManifestComplete = false;
	if (!FSharkHydratorManifest::DiscoverRetailCacheDir(RetailCacheDir, bManifestComplete))
	{
		UE_LOG(LogSharkHydrator, Error,
			TEXT("Retail cache directory not found! Pass -SharkRetailCache=<path>, set SHARK_RETAIL_CACHE, or run prepare_recomp.cmd."));
		return;
	}

	UE_LOG(LogSharkHydrator, Log, TEXT("Discovered retail_cache at '%s' (cache_manifest complete=%d)"),
		*RetailCacheDir, bManifestComplete ? 1 : 0);

	if (!FSharkHydratorManifest::LocateHydratorManifestFile(RetailCacheDir, ManifestFilePath))
	{
		UE_LOG(LogSharkHydrator, Error,
			TEXT("hydrator_manifest.json not found (expected Content/Hydrator/hydrator_manifest.json)."));
		return;
	}

	if (!Manifest->LoadFromFile(ManifestFilePath))
	{
		return;
	}

	// Register UE 5.8 IAudioDecoderOverride immediately so even startup music/UI sounds stream retail PCM.
	AudioOverride->Configure(RetailCacheDir, Manifest->GetSoundWaves());
	AudioOverride->RegisterWithAudioRegistry();
	Stats.SoundWavesRegistered = Manifest->GetSoundWaves().Num();

	// Load retail text JSON tables
	Stats.TextFilesLoaded = TextHydrator->LoadTextTables(RetailCacheDir, Manifest->GetTextBindings());

	bCacheReady = true;
	UE_LOG(LogSharkHydrator, Log, TEXT("SharkRuntimeHydrator initialized and READY (manifest='%s')."), *ManifestFilePath);
}

bool FSharkRuntimeHydratorModule::HydrateObjectIfNeeded(UObject* Object)
{
	if (!bCacheReady || !IsValid(Object) || !Manifest.IsValid())
	{
		return false;
	}

	if (Object->HasAnyFlags(RF_ClassDefaultObject | RF_ArchetypeObject))
	{
		return false;
	}

	const FObjectKey ObjKey(Object);
	if (HydratedObjects.Contains(ObjKey))
	{
		return false;
	}

	// If an inner hydration triggers a synchronous load of another manifest asset, queue it instead of skipping.
	if (bIsHydrating)
	{
		PendingReentrantObjects.AddUnique(Object);
		return false;
	}

	UPackage* Pkg = Object->GetOutermost();
	if (!Pkg)
	{
		return false;
	}

	const FName PackagePath = FSharkHydratorManifest::NormalizePackagePath(Pkg->GetName());
	if (PackagePath.IsNone())
	{
		return false;
	}

	bool bHydrated = false;
	{
		TGuardValue<bool> ReentrancyGuard(bIsHydrating, true);

		if (UTexture2D* Tex = Cast<UTexture2D>(Object))
		{
			if (const FSharkTextureManifestEntry* Entry = Manifest->FindTexture(PackagePath))
			{
				if (FSharkTextureHydrator::HydrateTexture(Tex, *Entry, RetailCacheDir))
				{
					HydratedObjects.Add(ObjKey);
					++Stats.TexturesHydrated;
					bHydrated = true;
				}
				else
				{
					++Stats.TexturesFailed;
				}
			}
		}
		else if (UStaticMesh* StaticMesh = Cast<UStaticMesh>(Object))
		{
			if (const FSharkStaticMeshManifestEntry* Entry = Manifest->FindStaticMesh(PackagePath))
			{
				if (FSharkStaticMeshHydrator::HydrateStaticMesh(StaticMesh, *Entry, RetailCacheDir, &Manifest->GetMapPlayableBounds()))
				{
					HydratedObjects.Add(ObjKey);
					++Stats.StaticMeshesHydrated;
					bHydrated = true;
				}
				else
				{
					++Stats.StaticMeshesFailed;
				}
			}
		}
		else if (USkeletalMesh* SkelMesh = Cast<USkeletalMesh>(Object))
		{
			if (const FSharkSkeletalMeshManifestEntry* Entry = Manifest->FindSkeletalMesh(PackagePath))
			{
				if (FSharkSkeletalMeshHydrator::HydrateSkeletalMesh(SkelMesh, *Entry, RetailCacheDir))
				{
					HydratedObjects.Add(ObjKey);
					++Stats.SkeletalMeshesHydrated;
					bHydrated = true;
				}
				else
				{
					++Stats.SkeletalMeshesFailed;
				}
			}
		}
		else if (USoundWave* SoundWave = Cast<USoundWave>(Object))
		{
			if (const FSharkSoundWaveManifestEntry* Entry = Manifest->FindSoundWave(PackagePath))
			{
				if (AudioOverride.IsValid() && AudioOverride->SyncSoundWaveMetadata(SoundWave, *Entry))
				{
					HydratedObjects.Add(ObjKey);
					++Stats.SoundWavesSynced;
					bHydrated = true;
				}
			}
		}
		else if (UDataTable* DataTable = Cast<UDataTable>(Object))
		{
			if (TextHydrator.IsValid() && TextHydrator->HasLoadedTables() && PackagePath.ToString().StartsWith(TEXT("/Game/Shark")))
			{
				if (TextHydrator->HydrateDataTable(DataTable))
				{
					HydratedObjects.Add(ObjKey);
					bHydrated = true;
				}
			}
		}
	}

	// Drain any objects queued during re-entrant loads now that bIsHydrating is false.
	while (PendingReentrantObjects.Num() > 0 && !bIsHydrating)
	{
		TArray<TWeakObjectPtr<UObject>> Batch = MoveTemp(PendingReentrantObjects);
		PendingReentrantObjects.Reset();
		for (const TWeakObjectPtr<UObject>& WeakObj : Batch)
		{
			if (UObject* PendingObj = WeakObj.Get())
			{
				HydrateObjectIfNeeded(PendingObj);
			}
		}
	}

	return bHydrated;
}

void FSharkRuntimeHydratorModule::HandleHotfixableAssetLoaded(UObject* LoadedObject)
{
	if (!IsInGameThread() || !bCacheReady || !IsValid(LoadedObject))
	{
		return;
	}
	// During map load, queue Texture2D / StaticMesh / SkeletalMesh assets for ParallelFor + single-flush batches in OnWorldReady.
	if (bDeferringTextureBatch && !LoadedObject->HasAnyFlags(RF_ClassDefaultObject | RF_ArchetypeObject))
	{
		const FObjectKey ObjKey(LoadedObject);
		if (!HydratedObjects.Contains(ObjKey))
		{
			if (UTexture2D* Tex = Cast<UTexture2D>(LoadedObject))
			{
				PendingBatchTextures.Add(Tex);
				return;
			}
			if (UStaticMesh* StaticMesh = Cast<UStaticMesh>(LoadedObject))
			{
				PendingBatchStaticMeshes.Add(StaticMesh);
				return;
			}
			if (USkeletalMesh* SkelMesh = Cast<USkeletalMesh>(LoadedObject))
			{
				PendingBatchSkeletalMeshes.Add(SkelMesh);
				return;
			}
		}
	}
	HydrateObjectIfNeeded(LoadedObject);
}

void FSharkRuntimeHydratorModule::HandlePreLoadMap(const FString& MapName)
{
	if (!bCacheReady)
	{
		return;
	}
	bDeferringTextureBatch = true;
}

void FSharkRuntimeHydratorModule::FlushPendingTextureBatch(bool bIncludeAllLoadedTextures)
{
	bDeferringTextureBatch = false;

	if (!bCacheReady || !Manifest.IsValid())
	{
		PendingBatchTextures.Reset();
		return;
	}

	TArray<TPair<UTexture2D*, const FSharkTextureManifestEntry*>> BatchItems;
	TSet<FObjectKey> QueuedKeys;

	auto TryEnqueueTex = [&](UTexture2D* Tex)
	{
		if (!IsValid(Tex) || Tex->HasAnyFlags(RF_ClassDefaultObject | RF_ArchetypeObject))
		{
			return;
		}
		const FObjectKey ObjKey(Tex);
		if (HydratedObjects.Contains(ObjKey) || QueuedKeys.Contains(ObjKey))
		{
			return;
		}
		UPackage* Pkg = Tex->GetOutermost();
		if (!Pkg)
		{
			return;
		}
		const FName PackagePath = FSharkHydratorManifest::NormalizePackagePath(Pkg->GetName());
		if (PackagePath.IsNone())
		{
			return;
		}
		if (const FSharkTextureManifestEntry* Entry = Manifest->FindTexture(PackagePath))
		{
			QueuedKeys.Add(ObjKey);
			BatchItems.Emplace(Tex, Entry);
		}
	};

	for (const TWeakObjectPtr<UTexture2D>& WeakTex : PendingBatchTextures)
	{
		TryEnqueueTex(WeakTex.Get());
	}
	PendingBatchTextures.Reset();

	if (bIncludeAllLoadedTextures)
	{
		for (TObjectIterator<UTexture2D> It; It; ++It)
		{
			TryEnqueueTex(*It);
		}
	}

	if (BatchItems.Num() == 0)
	{
		return;
	}

	TGuardValue<bool> ReentrancyGuard(bIsHydrating, true);
	TArray<UTexture2D*> Succeeded;
	TArray<UTexture2D*> Failed;
	FSharkTextureHydrator::HydrateTexturesBatch(BatchItems, RetailCacheDir, Succeeded, Failed);

	for (UTexture2D* Tex : Succeeded)
	{
		HydratedObjects.Add(FObjectKey(Tex));
		++Stats.TexturesHydrated;
	}
	Stats.TexturesFailed += Failed.Num();
}

void FSharkRuntimeHydratorModule::FlushPendingStaticMeshBatch(bool bIncludeAllLoadedMeshes)
{
	if (!bCacheReady || !Manifest.IsValid())
	{
		PendingBatchStaticMeshes.Reset();
		return;
	}

	TArray<TPair<UStaticMesh*, const FSharkStaticMeshManifestEntry*>> BatchItems;
	TSet<FObjectKey> QueuedKeys;

	auto TryEnqueueMesh = [&](UStaticMesh* Mesh)
	{
		if (!IsValid(Mesh) || Mesh->HasAnyFlags(RF_ClassDefaultObject | RF_ArchetypeObject))
		{
			return;
		}
		const FObjectKey ObjKey(Mesh);
		if (HydratedObjects.Contains(ObjKey) || QueuedKeys.Contains(ObjKey))
		{
			return;
		}
		UPackage* Pkg = Mesh->GetOutermost();
		if (!Pkg)
		{
			return;
		}
		const FName PackagePath = FSharkHydratorManifest::NormalizePackagePath(Pkg->GetName());
		if (PackagePath.IsNone())
		{
			return;
		}
		if (const FSharkStaticMeshManifestEntry* Entry = Manifest->FindStaticMesh(PackagePath))
		{
			QueuedKeys.Add(ObjKey);
			BatchItems.Emplace(Mesh, Entry);
		}
	};

	for (const TWeakObjectPtr<UStaticMesh>& WeakMesh : PendingBatchStaticMeshes)
	{
		TryEnqueueMesh(WeakMesh.Get());
	}
	PendingBatchStaticMeshes.Reset();

	if (bIncludeAllLoadedMeshes)
	{
		for (TObjectIterator<UStaticMesh> It; It; ++It)
		{
			TryEnqueueMesh(*It);
		}
	}

	if (BatchItems.Num() == 0)
	{
		return;
	}

	TGuardValue<bool> ReentrancyGuard(bIsHydrating, true);
	TArray<UStaticMesh*> Succeeded;
	TArray<UStaticMesh*> Failed;
	FSharkStaticMeshHydrator::HydrateStaticMeshesBatch(BatchItems, RetailCacheDir, Succeeded, Failed, &Manifest->GetMapPlayableBounds());

	for (UStaticMesh* Mesh : Succeeded)
	{
		HydratedObjects.Add(FObjectKey(Mesh));
		++Stats.StaticMeshesHydrated;
	}
	Stats.StaticMeshesFailed += Failed.Num();
}

void FSharkRuntimeHydratorModule::FlushPendingSkeletalMeshBatch(bool bIncludeAllLoadedMeshes)
{
	if (!bCacheReady || !Manifest.IsValid())
	{
		PendingBatchSkeletalMeshes.Reset();
		return;
	}

	TArray<TPair<USkeletalMesh*, const FSharkSkeletalMeshManifestEntry*>> BatchItems;
	TSet<FObjectKey> QueuedKeys;

	auto TryEnqueueSkel = [&](USkeletalMesh* Skel)
	{
		if (!IsValid(Skel) || Skel->HasAnyFlags(RF_ClassDefaultObject | RF_ArchetypeObject))
		{
			return;
		}
		const FObjectKey ObjKey(Skel);
		if (HydratedObjects.Contains(ObjKey) || QueuedKeys.Contains(ObjKey))
		{
			return;
		}
		UPackage* Pkg = Skel->GetOutermost();
		if (!Pkg)
		{
			return;
		}
		const FName PackagePath = FSharkHydratorManifest::NormalizePackagePath(Pkg->GetName());
		if (PackagePath.IsNone())
		{
			return;
		}
		if (const FSharkSkeletalMeshManifestEntry* Entry = Manifest->FindSkeletalMesh(PackagePath))
		{
			QueuedKeys.Add(ObjKey);
			BatchItems.Emplace(Skel, Entry);
		}
	};

	for (const TWeakObjectPtr<USkeletalMesh>& WeakSkel : PendingBatchSkeletalMeshes)
	{
		TryEnqueueSkel(WeakSkel.Get());
	}
	PendingBatchSkeletalMeshes.Reset();

	if (bIncludeAllLoadedMeshes)
	{
		for (TObjectIterator<USkeletalMesh> It; It; ++It)
		{
			TryEnqueueSkel(*It);
		}
	}

	if (BatchItems.Num() == 0)
	{
		return;
	}

	TGuardValue<bool> ReentrancyGuard(bIsHydrating, true);
	TArray<USkeletalMesh*> Succeeded;
	TArray<USkeletalMesh*> Failed;
	FSharkSkeletalMeshHydrator::HydrateSkeletalMeshesBatch(BatchItems, RetailCacheDir, Succeeded, Failed);

	for (USkeletalMesh* Skel : Succeeded)
	{
		HydratedObjects.Add(FObjectKey(Skel));
		++Stats.SkeletalMeshesHydrated;
	}
	Stats.SkeletalMeshesFailed += Failed.Num();
}

void FSharkRuntimeHydratorModule::SweepLoadedAssets()
{
	if (!bCacheReady || !Manifest.IsValid())
	{
		return;
	}

	// Prune stale GC'd weak keys occasionally if set grew large
	for (auto It = HydratedObjects.CreateIterator(); It; ++It)
	{
		if (It->ResolveObjectPtr() == nullptr)
		{
			It.RemoveCurrent();
		}
	}

	// Hydrate all loaded textures, static meshes (+ Chaos BVH), and skeletal meshes in ParallelFor batches (3 flushes total!).
	FlushPendingTextureBatch(/*bIncludeAllLoadedTextures=*/true);
	FlushPendingStaticMeshBatch(/*bIncludeAllLoadedMeshes=*/true);
	FlushPendingSkeletalMeshBatch(/*bIncludeAllLoadedMeshes=*/true);

	for (TObjectIterator<USoundWave> It; It; ++It)
	{
		HydrateObjectIfNeeded(*It);
	}
	for (TObjectIterator<UDataTable> It; It; ++It)
	{
		HydrateObjectIfNeeded(*It);
	}
}

void FSharkRuntimeHydratorModule::OnWorldReady(UWorld* World)
{
	if (!IsValid(World))
	{
		return;
	}

	// Activate boundary-murk & EdgeMirror controller even if retail_cache/manifest is absent
	// (falls back cleanly to compiled-in 16-map PlayerBounds_Orig table).
	if (BoundaryMurkController.IsValid())
	{
		BoundaryMurkController->OnWorldReady(World, Manifest.Get());
		const FObjectKey WorldKey(World);
		if (!BoundWorlds.Contains(WorldKey))
		{
			BoundWorlds.Add(WorldKey);
			World->AddOnActorSpawnedHandler(FOnActorSpawned::FDelegate::CreateRaw(
				this, &FSharkRuntimeHydratorModule::HandleActorSpawned));
		}
	}

	if (!bCacheReady || !Manifest.IsValid())
	{
		return;
	}

	// 0. Ensure Shipping-safe F3 screenshot input hook is active once Slate is ready.
	EnsureScreenshotHotkeyRegistered();
	if (AchievementManager.IsValid())
	{
		AchievementManager->OnWorldReady(World);
	}

	// 1. Ensure all assets loaded with this world are hydrated.
	SweepLoadedAssets();

	// 2. Rebuild HISM ClusterTrees & physics states for all hydrated static meshes in this world.
	// Cooked HISM components serialize ClusterTree bounds built from tiny placeholder meshes;
	// forcing BuildTreeIfOutdated(false, true) ensures zero frustum-culling pops on corals/rocks/terrain!
	TSet<FName> ManifestStaticMeshPkgs;
	ManifestStaticMeshPkgs.Reserve(Manifest->GetStaticMeshes().Num());
	for (const TPair<FName, FSharkStaticMeshManifestEntry>& Pair : Manifest->GetStaticMeshes())
	{
		ManifestStaticMeshPkgs.Add(Pair.Key);
	}
	const int32 RebuiltHisms = FSharkStaticMeshHydrator::RefreshWorldMeshComponents(World, ManifestStaticMeshPkgs);
	Stats.HISMComponentsRebuilt += RebuiltHisms;

	// 2b. Re-sync boundary murk controller AFTER hydration & RefreshWorldMeshComponents recreate render states
	//     (guarantees EdgeMirror skirts remain hidden, discovers SharkOobBackdrop components, and measures terrain overhangs).
	if (BoundaryMurkController.IsValid())
	{
		BoundaryMurkController->OnWorldHydrated(World);
	}

	// 3. Hydrate Blueprint HUD/GameMode text properties in this world + hook future actor spawns (e.g. PlayerController->SpawnHUD).
	if (TextHydrator.IsValid() && TextHydrator->HasLoadedTables())
	{
		TextHydrator->HydrateWorldObjects(World);

		const FObjectKey WorldKey(World);
		if (!BoundWorlds.Contains(WorldKey))
		{
			BoundWorlds.Add(WorldKey);
			World->AddOnActorSpawnedHandler(FOnActorSpawned::FDelegate::CreateRaw(
				this, &FSharkRuntimeHydratorModule::HandleActorSpawned));
		}
	}

	UE_LOG(LogSharkHydrator, Log,
		TEXT("World '%s' hydration complete: Tex=%d (fail=%d), SM=%d (fail=%d), SK=%d (fail=%d), Sfx=%d/%d, HISM_Rebuilt=%d"),
		*World->GetName(),
		Stats.TexturesHydrated, Stats.TexturesFailed,
		Stats.StaticMeshesHydrated, Stats.StaticMeshesFailed,
		Stats.SkeletalMeshesHydrated, Stats.SkeletalMeshesFailed,
		Stats.SoundWavesSynced, Stats.SoundWavesRegistered,
		RebuiltHisms);
}

void FSharkRuntimeHydratorModule::HandlePostLoadMapWithWorld(UWorld* LoadedWorld)
{
	OnWorldReady(LoadedWorld);
}

void FSharkRuntimeHydratorModule::HandlePostWorldInitialization(UWorld* World, const UWorld::InitializationValues IVS)
{
	if (IsValid(World) && World->IsGameWorld())
	{
		OnWorldReady(World);
	}
}

void FSharkRuntimeHydratorModule::HandleLevelAddedToWorld(ULevel* Level, UWorld* World)
{
	if (IsValid(World) && World->IsGameWorld() && BoundaryMurkController.IsValid())
	{
		BoundaryMurkController->OnLevelAddedToWorld(World);
	}
}

void FSharkRuntimeHydratorModule::HandleWorldPostActorTick(UWorld* World, ELevelTick TickType, float DeltaSeconds)
{
	if (BoundaryMurkController.IsValid())
	{
		BoundaryMurkController->OnWorldPostActorTick(World, TickType, DeltaSeconds);
	}

	if (bStartMapPending && !bStartMapTriggered)
	{
		TryTriggerStartMapRedirect(World);
	}
}

void FSharkRuntimeHydratorModule::ParseStartMapCommandLine()
{
	bStartMapPending = false;
	bStartMapTriggered = false;
	StartMapMenuTickCount = 0;
	StartMapPackagePath.Reset();
	StartMapNormalizedName.Reset();
	StartMapOptions.Reset();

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
	const FString CandidateNorm = FSharkBoundaryMurkController::NormalizeMapName(MapPart);
	const FSharkBoundaryMurkController::FPlayableMapPreset* Preset =
		FSharkBoundaryMurkController::FindPlayableMapPreset(CandidateNorm);
	if (!Preset && !CandidateNorm.StartsWith(TEXT("L_"), ESearchCase::IgnoreCase) && !MapPart.Contains(TEXT("/")))
	{
		Preset = FSharkBoundaryMurkController::FindPlayableMapPreset(TEXT("L_") + CandidateNorm);
	}
	if (!Preset)
	{
		UE_LOG(LogSharkHydrator, Warning,
			TEXT("[SharkStartMap] Ignoring -StartMap='%s' (norm='%s'): not one of the 16 playable maps."),
			*RawMapArg, *CandidateNorm);
		return;
	}

	StartMapNormalizedName = Preset->MapName;
	StartMapPackagePath = FString::Printf(TEXT("/Game/Shark/Maps/%s"), Preset->MapName);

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

	bStartMapPending = true;
	UE_LOG(LogSharkHydrator, Log,
		TEXT("[SharkStartMap] Armed one-shot redirect: map='%s' (norm='%s'), opts='%s'"),
		*StartMapPackagePath, *StartMapNormalizedName, *StartMapOptions);
}

void FSharkRuntimeHydratorModule::TryTriggerStartMapRedirect(UWorld* World)
{
	if (!bStartMapPending || bStartMapTriggered || !IsValid(World) || !World->IsGameWorld())
	{
		return;
	}

	if (!World->HasBegunPlay() || World->GetFirstPlayerController() == nullptr)
	{
		return;
	}

	FString CurrentRaw;
	if (UPackage* Pkg = World->GetOutermost())
	{
		CurrentRaw = Pkg->GetName();
	}
	if (CurrentRaw.IsEmpty())
	{
		CurrentRaw = World->GetName();
	}
	const FString CurrentNorm = FSharkBoundaryMurkController::NormalizeMapName(CurrentRaw);

	// If already on the requested map, consume without reopening.
	if (CurrentNorm.Equals(StartMapNormalizedName, ESearchCase::IgnoreCase))
	{
		bStartMapPending = false;
		bStartMapTriggered = true;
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

	UE_LOG(LogSharkHydrator, Log,
		TEXT("[SharkStartMap] Opening '%s' with options '%s' (from '%s' after %d ticks)."),
		*StartMapPackagePath, *StartMapOptions, *CurrentNorm, StartMapMenuTickCount);

	UGameplayStatics::OpenLevel(World, FName(*StartMapPackagePath), /*bAbsolute=*/true, StartMapOptions);
}

void FSharkRuntimeHydratorModule::HandleActorSpawned(AActor* SpawnedActor)
{
	if (!IsValid(SpawnedActor))
	{
		return;
	}

	if (BoundaryMurkController.IsValid())
	{
		BoundaryMurkController->OnActorSpawned(SpawnedActor);
	}

	if (!bCacheReady || !TextHydrator.IsValid() || !TextHydrator->HasLoadedTables())
	{
		return;
	}

	const FString ClassName = SpawnedActor->GetClass()->GetName();
	if (SpawnedActor->IsA<AHUD>() || SpawnedActor->IsA<AGameModeBase>() || ClassName.StartsWith(TEXT("BP_Shark")))
	{
		TextHydrator->HydrateObjectProperties(SpawnedActor);
	}
}

IMPLEMENT_MODULE(FSharkRuntimeHydratorModule, SharkRuntimeHydrator)
