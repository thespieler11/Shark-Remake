#pragma once

#include "CoreMinimal.h"
#include "SharkHydratorTypes.h"

class FSharkHydratorManifest
{
public:
	/** Discover retail_cache directory using CONTRACT.json priority order. */
	static bool DiscoverRetailCacheDir(FString& OutCacheDir, bool& OutManifestComplete);

	/** Locate hydrator_manifest.json (NonUFS Content/Hydrator/hydrator_manifest.json with fallback). */
	static bool LocateHydratorManifestFile(const FString& RetailCacheDir, FString& OutManifestPath);

	/** Normalize a UE asset or package path ("/Game/A/B.B" -> "/Game/A/B"). */
	static FName NormalizePackagePath(const FString& InPath);

	/** Extract short asset name ("/Game/A/B" or "/Game/A/B.B" -> "B"). */
	static FName ExtractAssetName(const FString& InPath);

	/** Load and parse hydrator_manifest.json. */
	bool LoadFromFile(const FString& ManifestPath);

	const FSharkTextureManifestEntry* FindTexture(FName PackagePath) const;
	const FSharkStaticMeshManifestEntry* FindStaticMesh(FName PackagePath) const;
	const FSharkSkeletalMeshManifestEntry* FindSkeletalMesh(FName PackagePath) const;
	const FSharkSoundWaveManifestEntry* FindSoundWave(FName PackagePath) const;
	const FSharkSoundWaveManifestEntry* FindSoundWaveByAssetName(FName AssetName) const;
	const FBox2D* FindMapPlayableBounds(FName MapName) const;

	const TMap<FName, FSharkTextureManifestEntry>& GetTextures() const { return Textures; }
	const TMap<FName, FSharkStaticMeshManifestEntry>& GetStaticMeshes() const { return StaticMeshes; }
	const TMap<FName, FSharkSkeletalMeshManifestEntry>& GetSkeletalMeshes() const { return SkeletalMeshes; }
	const TMap<FName, FSharkSoundWaveManifestEntry>& GetSoundWaves() const { return SoundWaves; }
	const TMap<FString, FString>& GetTextBindings() const { return TextBindings; }
	const TMap<FName, FBox2D>& GetMapPlayableBounds() const { return MapPlayableBounds; }

	bool IsLoaded() const { return bLoaded; }
	const FString& GetContractVersion() const { return ContractVersion; }

private:
	static bool ValidateCacheManifest(const FString& CacheDir, bool& OutComplete);
	static bool ParseCompressionSettings(const FString& Str, TextureCompressionSettings& OutVal);
	static bool ParseTextureAddress(const FString& Str, TextureAddress& OutVal);
	static bool ParseTextureFilter(const FString& Str, TextureFilter& OutVal);
	static bool ParseTextureGroup(const FString& Str, TextureGroup& OutVal);
	static bool ParseMipGenSettings(const FString& Str, TextureMipGenSettings& OutVal);
	static bool ParseCollisionTraceFlag(const FString& Str, TEnumAsByte<ECollisionTraceFlag>& OutVal);

	bool bLoaded = false;
	FString ContractVersion;

	TMap<FName, FSharkTextureManifestEntry> Textures;
	TMap<FName, FSharkStaticMeshManifestEntry> StaticMeshes;
	TMap<FName, FSharkSkeletalMeshManifestEntry> SkeletalMeshes;
	TMap<FName, FSharkSoundWaveManifestEntry> SoundWaves;
	TMap<FName, FName> SoundWaveAssetNameToPackage;
	TMap<FString, FString> TextBindings;
	TMap<FName, FBox2D> MapPlayableBounds;
};
