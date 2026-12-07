#pragma once

#include "CoreMinimal.h"
#include "Engine/TextureDefines.h"
#include "Engine/Texture.h"
#include "BodySetupEnums.h"

DECLARE_LOG_CATEGORY_EXTERN(LogSharkHydrator, Log, All);

struct FSharkTextureManifestEntry
{
	FName PackagePath;
	FString CacheRelPath;
	FString RetailSource;
	FString Recipe;
	int32 OrigWidth = 0;
	int32 OrigHeight = 0;
	bool bHasSRGB = false;
	bool bSRGB = true;
	bool bHasCompression = false;
	TextureCompressionSettings CompressionSettings = TC_Default;
	bool bFlipGreen = false;
	bool bHasAddressX = false;
	TextureAddress AddressX = TA_Wrap;
	bool bHasAddressY = false;
	TextureAddress AddressY = TA_Wrap;
	bool bHasFilter = false;
	TextureFilter Filter = TF_Default;
	bool bHasLODGroup = false;
	TextureGroup LODGroup = TEXTUREGROUP_World;
	bool bHasMipGen = false;
	TextureMipGenSettings MipGenSettings = TMGS_FromTextureGroup;
	bool bNeverStream = true;
	float AlphaCoverageThreshold = 0.0f;
};

struct FSharkStaticMeshManifestEntry
{
	FName PackagePath;
	FString CacheRelPath;
	FString RetailSource;
	FString Recipe;
	float WorldScale = 1.5f;
	TArray<FString> StaticMaterials;
	bool bHasCollisionTraceFlag = false;
	TEnumAsByte<ECollisionTraceFlag> CollisionTraceFlag = CTF_UseDefault;
};

struct FSharkSkeletalMeshManifestEntry
{
	FName PackagePath;
	FString CacheRelPath;
	FString RetailSource;
	FString Recipe;
	FString SkeletonPath;
	TArray<FString> Materials;
};

struct FSharkSoundWaveManifestEntry
{
	FName PackagePath;
	FName AssetName;
	FString CacheRelPath;
	FString RetailSource;
	bool bLooping = false;
};

struct FSharkHydratorStats
{
	int32 TexturesHydrated = 0;
	int32 TexturesFailed = 0;
	int32 StaticMeshesHydrated = 0;
	int32 StaticMeshesFailed = 0;
	int32 SkeletalMeshesHydrated = 0;
	int32 SkeletalMeshesFailed = 0;
	int32 SoundWavesRegistered = 0;
	int32 SoundWavesSynced = 0;
	int32 TextFilesLoaded = 0;
	int32 HISMComponentsRebuilt = 0;
};
