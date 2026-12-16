#pragma once

#include "CoreMinimal.h"
#include "Containers/Ticker.h"
#include "Engine/EngineBaseTypes.h"
#include "Modules/ModuleInterface.h"
#include "Modules/ModuleManager.h"
#include "SharkHydratorTypes.h"

class ULevel;
class UWorld;
class UObject;
class UTexture2D;
class UStaticMesh;
class USkeletalMesh;
class FSharkHydratorManifest;
class FSharkAudioDecoderOverride;
class FSharkTextHydrator;
class FSharkAchievementManager;
class FSharkBoundaryMurkController;
class IInputProcessor;

class SHARKRUNTIMEHYDRATOR_API FSharkRuntimeHydratorModule : public IModuleInterface
{
public:
	static FSharkRuntimeHydratorModule& Get();
	static bool IsAvailable();

	virtual void StartupModule() override;
	virtual void ShutdownModule() override;

	/** Re-scan currently loaded assets and hydrate any manifest entries not yet hydrated. */
	void SweepLoadedAssets();

	/** Rebuild HISM trees, static mesh bounds/physics, and hydrate Blueprint text in the given world. */
	void OnWorldReady(UWorld* World);

	/** Hydrate a single loaded asset if it belongs to the manifest. Safe to call repeatedly. */
	bool HydrateObjectIfNeeded(UObject* Object);

	bool IsCacheReady() const { return bCacheReady; }
	const FString& GetRetailCacheDir() const { return RetailCacheDir; }
	const FSharkHydratorStats& GetStats() const { return Stats; }
	const FSharkTextHydrator* GetTextHydrator() const { return TextHydrator.Get(); }

private:
	void TryInitializeRuntime();
	void HandleHotfixableAssetLoaded(UObject* LoadedObject);
	void HandlePreLoadMap(const FString& MapName);
	void HandlePostLoadMapWithWorld(UWorld* LoadedWorld);
	void HandlePostWorldInitialization(UWorld* World, const UWorld::InitializationValues IVS);
	void HandleLevelAddedToWorld(ULevel* Level, UWorld* World);
	void HandleWorldPostActorTick(UWorld* World, ELevelTick TickType, float DeltaSeconds);
	void HandleActorSpawned(AActor* SpawnedActor);
	void FlushPendingTextureBatch(bool bIncludeAllLoadedTextures = false);
	void FlushPendingStaticMeshBatch(bool bIncludeAllLoadedMeshes = false);
	void FlushPendingSkeletalMeshBatch(bool bIncludeAllLoadedMeshes = false);
	void RegisterHotfixClasses();
	void UnregisterHotfixClasses();
	void EnsureScreenshotHotkeyRegistered();
	void UnregisterScreenshotHotkey();
	void ParseStartMapCommandLine();
	void TryTriggerStartMapRedirect(UWorld* World);

	bool bRuntimeInitialized = false;
	bool bCacheReady = false;
	bool bHotfixClassesRegistered = false;
	bool bIsHydrating = false;
	bool bDeferringTextureBatch = false;

	// Optional scratch/QA CLI direct-map launch hook (-StartMap=<Map> [-StartMapOpts=<Opts>]).
	// Completely inactive unless -StartMap= is passed with one of the 16 playable maps.
	bool bStartMapPending = false;
	bool bStartMapTriggered = false;
	int32 StartMapMenuTickCount = 0;
	FString StartMapPackagePath;
	FString StartMapNormalizedName;
	FString StartMapOptions;

	FString RetailCacheDir;
	FString ManifestFilePath;

	TUniquePtr<FSharkHydratorManifest> Manifest;
	TUniquePtr<FSharkAudioDecoderOverride> AudioOverride;
	TUniquePtr<FSharkTextHydrator> TextHydrator;
	TUniquePtr<FSharkAchievementManager> AchievementManager;
	TUniquePtr<FSharkBoundaryMurkController> BoundaryMurkController;
	TSharedPtr<IInputProcessor> ScreenshotInputProcessor;

	// Tracks UObject instances already hydrated (keyed by FObjectKey so GC/reload re-hydrates cleanly).
	TSet<FObjectKey> HydratedObjects;
	// Tracks UWorld instances that already had actor-spawn delegate bound.
	TSet<FObjectKey> BoundWorlds;
	// Deferred queue for any asset loaded re-entrantly while HydrateObjectIfNeeded is active.
	TArray<TWeakObjectPtr<UObject>> PendingReentrantObjects;
	// Batched asset queues collected during PreLoadMap -> OnWorldReady for ParallelFor hydration.
	TArray<TWeakObjectPtr<UTexture2D>> PendingBatchTextures;
	TArray<TWeakObjectPtr<UStaticMesh>> PendingBatchStaticMeshes;
	TArray<TWeakObjectPtr<USkeletalMesh>> PendingBatchSkeletalMeshes;

	FSharkHydratorStats Stats;

	FDelegateHandle OnHotfixableAssetLoadedHandle;
	FDelegateHandle PreLoadMapHandle;
	FDelegateHandle PostLoadMapHandle;
	FDelegateHandle PostWorldInitHandle;
	FDelegateHandle LevelAddedToWorldHandle;
	FDelegateHandle PostActorTickHandle;
	FDelegateHandle OnViewportRenderedHandle;
	FTSTicker::FDelegateHandle ScreenshotTickerHandle;
};
