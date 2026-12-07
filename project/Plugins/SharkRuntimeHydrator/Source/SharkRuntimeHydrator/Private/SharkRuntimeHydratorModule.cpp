#include "SharkRuntimeHydratorModule.h"
#include "SharkAudioHydrator.h"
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
#include "GameFramework/Actor.h"
#include "GameFramework/GameModeBase.h"
#include "GameFramework/HUD.h"
#include "Misc/App.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "Sound/SoundWave.h"
#include "UObject/UObjectGlobals.h"
#include "UObject/UObjectIterator.h"

DEFINE_LOG_CATEGORY(LogSharkHydrator);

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

	TryInitializeRuntime();

	RegisterHotfixClasses();
	OnHotfixableAssetLoadedHandle = FCoreUObjectDelegates::OnHotfixableAssetLoaded.AddRaw(
		this, &FSharkRuntimeHydratorModule::HandleHotfixableAssetLoaded);
	PostLoadMapHandle = FCoreUObjectDelegates::PostLoadMapWithWorld.AddRaw(
		this, &FSharkRuntimeHydratorModule::HandlePostLoadMapWithWorld);
	PostWorldInitHandle = FWorldDelegates::OnPostWorldInitialization.AddRaw(
		this, &FSharkRuntimeHydratorModule::HandlePostWorldInitialization);

	if (bCacheReady)
	{
		SweepLoadedAssets();
	}
}

void FSharkRuntimeHydratorModule::ShutdownModule()
{
	if (OnHotfixableAssetLoadedHandle.IsValid())
	{
		FCoreUObjectDelegates::OnHotfixableAssetLoaded.Remove(OnHotfixableAssetLoadedHandle);
		OnHotfixableAssetLoadedHandle.Reset();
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

	UnregisterHotfixClasses();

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
	bRuntimeInitialized = false;
	bCacheReady = false;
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
				if (FSharkStaticMeshHydrator::HydrateStaticMesh(StaticMesh, *Entry, RetailCacheDir))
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
	if (!IsInGameThread())
	{
		return;
	}
	HydrateObjectIfNeeded(LoadedObject);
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

	for (TObjectIterator<UTexture2D> It; It; ++It)
	{
		HydrateObjectIfNeeded(*It);
	}
	for (TObjectIterator<UStaticMesh> It; It; ++It)
	{
		HydrateObjectIfNeeded(*It);
	}
	for (TObjectIterator<USkeletalMesh> It; It; ++It)
	{
		HydrateObjectIfNeeded(*It);
	}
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
	if (!bCacheReady || !IsValid(World) || !Manifest.IsValid())
	{
		return;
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

void FSharkRuntimeHydratorModule::HandleActorSpawned(AActor* SpawnedActor)
{
	if (!bCacheReady || !IsValid(SpawnedActor) || !TextHydrator.IsValid() || !TextHydrator->HasLoadedTables())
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
