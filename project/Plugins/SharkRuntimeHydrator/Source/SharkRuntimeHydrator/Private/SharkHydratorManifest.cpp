#include "SharkHydratorManifest.h"

#include "Dom/JsonObject.h"
#include "HAL/PlatformMisc.h"
#include "HAL/PlatformProcess.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"

FName FSharkHydratorManifest::NormalizePackagePath(const FString& InPath)
{
	FString Clean = InPath;
	Clean.TrimStartAndEndInline();
	Clean.ReplaceInline(TEXT("\\"), TEXT("/"));

	// Strip trailing dot object name if present: /Game/Foo/Bar.Bar -> /Game/Foo/Bar
	int32 DotIdx = INDEX_NONE;
	if (Clean.FindLastChar(TEXT('.'), DotIdx))
	{
		int32 SlashIdx = INDEX_NONE;
		Clean.FindLastChar(TEXT('/'), SlashIdx);
		if (DotIdx > SlashIdx)
		{
			Clean.LeftInline(DotIdx, EAllowShrinking::No);
		}
	}

	while (Clean.EndsWith(TEXT("/")))
	{
		Clean.LeftChopInline(1, EAllowShrinking::No);
	}

	return Clean.IsEmpty() ? NAME_None : FName(*Clean);
}

FName FSharkHydratorManifest::ExtractAssetName(const FString& InPath)
{
	FString Clean = NormalizePackagePath(InPath).ToString();
	int32 SlashIdx = INDEX_NONE;
	if (Clean.FindLastChar(TEXT('/'), SlashIdx))
	{
		Clean.RightChopInline(SlashIdx + 1, EAllowShrinking::No);
	}
	return Clean.IsEmpty() ? NAME_None : FName(*Clean);
}

bool FSharkHydratorManifest::ValidateCacheManifest(const FString& CacheDir, bool& OutComplete)
{
	OutComplete = false;
	if (CacheDir.IsEmpty() || !FPaths::DirectoryExists(CacheDir))
	{
		return false;
	}

	const FString SentinelPath = FPaths::Combine(CacheDir, TEXT("cache_manifest.json"));
	if (!FPaths::FileExists(SentinelPath))
	{
		return false;
	}

	FString JsonText;
	if (!FFileHelper::LoadFileToString(JsonText, *SentinelPath))
	{
		return false;
	}

	TSharedPtr<FJsonObject> Root;
	const TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(JsonText);
	if (!FJsonSerializer::Deserialize(Reader, Root) || !Root.IsValid())
	{
		return false;
	}

	bool bComplete = false;
	if (Root->TryGetBoolField(TEXT("complete"), bComplete))
	{
		OutComplete = bComplete;
	}
	return true;
}

bool FSharkHydratorManifest::DiscoverRetailCacheDir(FString& OutCacheDir, bool& OutManifestComplete)
{
	OutCacheDir.Reset();
	OutManifestComplete = false;

	const bool bAllowIncomplete = FParse::Param(FCommandLine::Get(), TEXT("SharkHydratorAllowIncompleteCache"));

	TArray<FString> Candidates;

	// Priority 1: CLI flag -SharkRetailCache=<abs_path>
	FString CliCache;
	if (FParse::Value(FCommandLine::Get(), TEXT("SharkRetailCache="), CliCache))
	{
		CliCache.TrimStartAndEndInline();
		CliCache.TrimQuotesInline();
		if (!CliCache.IsEmpty())
		{
			Candidates.Add(CliCache);
		}
	}

	// Priority 2: Environment variable SHARK_RETAIL_CACHE
	FString EnvCache = FPlatformMisc::GetEnvironmentVariable(TEXT("SHARK_RETAIL_CACHE"));
	EnvCache.TrimStartAndEndInline();
	EnvCache.TrimQuotesInline();
	if (!EnvCache.IsEmpty())
	{
		Candidates.AddUnique(EnvCache);
	}

	// Priority 3: Sibling folders (<UserDir>/retail_cache, <ProjectDir>/retail_cache, <ExeDir>/retail_cache, <InstallRoot>/retail_cache)
	Candidates.AddUnique(FPaths::Combine(FPaths::ProjectUserDir(), TEXT("retail_cache")));
	Candidates.AddUnique(FPaths::Combine(FPaths::ProjectDir(), TEXT("retail_cache")));
	Candidates.AddUnique(FPaths::Combine(FPlatformProcess::BaseDir(), TEXT("retail_cache")));
	Candidates.AddUnique(FPaths::Combine(FPlatformProcess::BaseDir(), TEXT("../../../retail_cache")));

	FString FallbackExistingDir;

	for (const FString& RawCandidate : Candidates)
	{
		FString Candidate = FPaths::ConvertRelativePathToFull(RawCandidate);
		FPaths::NormalizeDirectoryName(Candidate);
		FPaths::CollapseRelativeDirectories(Candidate);

		if (!FPaths::DirectoryExists(Candidate))
		{
			continue;
		}

		bool bComplete = false;
		if (ValidateCacheManifest(Candidate, bComplete))
		{
			if (bComplete || bAllowIncomplete)
			{
				OutCacheDir = Candidate;
				OutManifestComplete = bComplete;
				return true;
			}
			UE_LOG(LogSharkHydrator, Warning, TEXT("Found retail_cache at '%s' but cache_manifest.json has complete=false"), *Candidate);
		}
		else if (FallbackExistingDir.IsEmpty() && bAllowIncomplete)
		{
			FallbackExistingDir = Candidate;
		}
	}

	if (!FallbackExistingDir.IsEmpty())
	{
		OutCacheDir = FallbackExistingDir;
		OutManifestComplete = false;
		return true;
	}

	return false;
}

bool FSharkHydratorManifest::LocateHydratorManifestFile(const FString& RetailCacheDir, FString& OutManifestPath)
{
	OutManifestPath.Reset();

	TArray<FString> Candidates;
	// Primary canonical path per CONTRACT.json (staged NonUFS)
	Candidates.Add(FPaths::Combine(FPaths::ProjectContentDir(), TEXT("Hydrator/hydrator_manifest.json")));
	// Fallbacks for standalone/test runs
	Candidates.Add(FPaths::Combine(FPlatformProcess::BaseDir(), TEXT("../../../SharkRemake/Content/Hydrator/hydrator_manifest.json")));
	if (!RetailCacheDir.IsEmpty())
	{
		Candidates.Add(FPaths::Combine(RetailCacheDir, TEXT("hydrator_manifest.json")));
	}

	for (const FString& RawCandidate : Candidates)
	{
		FString Candidate = FPaths::ConvertRelativePathToFull(RawCandidate);
		FPaths::NormalizeFilename(Candidate);
		FPaths::CollapseRelativeDirectories(Candidate);
		if (FPaths::FileExists(Candidate))
		{
			OutManifestPath = Candidate;
			return true;
		}
	}

	return false;
}

bool FSharkHydratorManifest::ParseCompressionSettings(const FString& Str, TextureCompressionSettings& OutVal)
{
	if (Str.Equals(TEXT("TC_Default"), ESearchCase::IgnoreCase)) { OutVal = TC_Default; return true; }
	if (Str.Equals(TEXT("TC_Normalmap"), ESearchCase::IgnoreCase)) { OutVal = TC_Normalmap; return true; }
	if (Str.Equals(TEXT("TC_Masks"), ESearchCase::IgnoreCase)) { OutVal = TC_Masks; return true; }
	if (Str.Equals(TEXT("TC_Grayscale"), ESearchCase::IgnoreCase)) { OutVal = TC_Grayscale; return true; }
	if (Str.Equals(TEXT("TC_Displacementmap"), ESearchCase::IgnoreCase)) { OutVal = TC_Displacementmap; return true; }
	if (Str.Equals(TEXT("TC_VectorDisplacementmap"), ESearchCase::IgnoreCase)) { OutVal = TC_VectorDisplacementmap; return true; }
	if (Str.Equals(TEXT("TC_HDR"), ESearchCase::IgnoreCase)) { OutVal = TC_HDR; return true; }
	if (Str.Equals(TEXT("TC_EditorIcon"), ESearchCase::IgnoreCase)) { OutVal = TC_EditorIcon; return true; }
	if (Str.Equals(TEXT("TC_Alpha"), ESearchCase::IgnoreCase)) { OutVal = TC_Alpha; return true; }
	if (Str.Equals(TEXT("TC_DistanceFieldFont"), ESearchCase::IgnoreCase)) { OutVal = TC_DistanceFieldFont; return true; }
	if (Str.Equals(TEXT("TC_HDR_Compressed"), ESearchCase::IgnoreCase)) { OutVal = TC_HDR_Compressed; return true; }
	if (Str.Equals(TEXT("TC_BC7"), ESearchCase::IgnoreCase)) { OutVal = TC_BC7; return true; }
	if (Str.Equals(TEXT("TC_HalfFloat"), ESearchCase::IgnoreCase)) { OutVal = TC_HalfFloat; return true; }
	return false;
}

bool FSharkHydratorManifest::ParseTextureAddress(const FString& Str, TextureAddress& OutVal)
{
	if (Str.Equals(TEXT("TA_Wrap"), ESearchCase::IgnoreCase)) { OutVal = TA_Wrap; return true; }
	if (Str.Equals(TEXT("TA_Clamp"), ESearchCase::IgnoreCase)) { OutVal = TA_Clamp; return true; }
	if (Str.Equals(TEXT("TA_Mirror"), ESearchCase::IgnoreCase)) { OutVal = TA_Mirror; return true; }
	return false;
}

bool FSharkHydratorManifest::ParseTextureFilter(const FString& Str, TextureFilter& OutVal)
{
	if (Str.Equals(TEXT("TF_Nearest"), ESearchCase::IgnoreCase)) { OutVal = TF_Nearest; return true; }
	if (Str.Equals(TEXT("TF_Bilinear"), ESearchCase::IgnoreCase)) { OutVal = TF_Bilinear; return true; }
	if (Str.Equals(TEXT("TF_Trilinear"), ESearchCase::IgnoreCase)) { OutVal = TF_Trilinear; return true; }
	if (Str.Equals(TEXT("TF_Default"), ESearchCase::IgnoreCase)) { OutVal = TF_Default; return true; }
	return false;
}

bool FSharkHydratorManifest::ParseTextureGroup(const FString& Str, TextureGroup& OutVal)
{
	if (Str.Equals(TEXT("TEXTUREGROUP_World"), ESearchCase::IgnoreCase)) { OutVal = TEXTUREGROUP_World; return true; }
	if (Str.Equals(TEXT("TEXTUREGROUP_WorldNormalMap"), ESearchCase::IgnoreCase)) { OutVal = TEXTUREGROUP_WorldNormalMap; return true; }
	if (Str.Equals(TEXT("TEXTUREGROUP_WorldSpecular"), ESearchCase::IgnoreCase)) { OutVal = TEXTUREGROUP_WorldSpecular; return true; }
	if (Str.Equals(TEXT("TEXTUREGROUP_Character"), ESearchCase::IgnoreCase)) { OutVal = TEXTUREGROUP_Character; return true; }
	if (Str.Equals(TEXT("TEXTUREGROUP_CharacterNormalMap"), ESearchCase::IgnoreCase)) { OutVal = TEXTUREGROUP_CharacterNormalMap; return true; }
	if (Str.Equals(TEXT("TEXTUREGROUP_CharacterSpecular"), ESearchCase::IgnoreCase)) { OutVal = TEXTUREGROUP_CharacterSpecular; return true; }
	if (Str.Equals(TEXT("TEXTUREGROUP_Weapon"), ESearchCase::IgnoreCase)) { OutVal = TEXTUREGROUP_Weapon; return true; }
	if (Str.Equals(TEXT("TEXTUREGROUP_WeaponNormalMap"), ESearchCase::IgnoreCase)) { OutVal = TEXTUREGROUP_WeaponNormalMap; return true; }
	if (Str.Equals(TEXT("TEXTUREGROUP_WeaponSpecular"), ESearchCase::IgnoreCase)) { OutVal = TEXTUREGROUP_WeaponSpecular; return true; }
	if (Str.Equals(TEXT("TEXTUREGROUP_Vehicle"), ESearchCase::IgnoreCase)) { OutVal = TEXTUREGROUP_Vehicle; return true; }
	if (Str.Equals(TEXT("TEXTUREGROUP_Cinematic"), ESearchCase::IgnoreCase)) { OutVal = TEXTUREGROUP_Cinematic; return true; }
	if (Str.Equals(TEXT("TEXTUREGROUP_Effects"), ESearchCase::IgnoreCase)) { OutVal = TEXTUREGROUP_Effects; return true; }
	if (Str.Equals(TEXT("TEXTUREGROUP_EffectsNotFiltered"), ESearchCase::IgnoreCase)) { OutVal = TEXTUREGROUP_EffectsNotFiltered; return true; }
	if (Str.Equals(TEXT("TEXTUREGROUP_Skybox"), ESearchCase::IgnoreCase)) { OutVal = TEXTUREGROUP_Skybox; return true; }
	if (Str.Equals(TEXT("TEXTUREGROUP_UI"), ESearchCase::IgnoreCase)) { OutVal = TEXTUREGROUP_UI; return true; }
	if (Str.Equals(TEXT("TEXTUREGROUP_Lightmap"), ESearchCase::IgnoreCase)) { OutVal = TEXTUREGROUP_Lightmap; return true; }
	if (Str.Equals(TEXT("TEXTUREGROUP_Shadowmap"), ESearchCase::IgnoreCase)) { OutVal = TEXTUREGROUP_Shadowmap; return true; }
	if (Str.Equals(TEXT("TEXTUREGROUP_ColorLookupTable"), ESearchCase::IgnoreCase)) { OutVal = TEXTUREGROUP_ColorLookupTable; return true; }
	if (Str.Equals(TEXT("TEXTUREGROUP_Terrain_Heightmap"), ESearchCase::IgnoreCase)) { OutVal = TEXTUREGROUP_Terrain_Heightmap; return true; }
	if (Str.Equals(TEXT("TEXTUREGROUP_Terrain_Weightmap"), ESearchCase::IgnoreCase)) { OutVal = TEXTUREGROUP_Terrain_Weightmap; return true; }
	if (Str.Equals(TEXT("TEXTUREGROUP_Pixels2D"), ESearchCase::IgnoreCase)) { OutVal = TEXTUREGROUP_Pixels2D; return true; }
	return false;
}

bool FSharkHydratorManifest::ParseMipGenSettings(const FString& Str, TextureMipGenSettings& OutVal)
{
	if (Str.Equals(TEXT("TMGS_FromTextureGroup"), ESearchCase::IgnoreCase)) { OutVal = TMGS_FromTextureGroup; return true; }
	if (Str.Equals(TEXT("TMGS_SimpleAverage"), ESearchCase::IgnoreCase)) { OutVal = TMGS_SimpleAverage; return true; }
	if (Str.Equals(TEXT("TMGS_Sharpen0"), ESearchCase::IgnoreCase)) { OutVal = TMGS_Sharpen0; return true; }
	if (Str.Equals(TEXT("TMGS_Sharpen1"), ESearchCase::IgnoreCase)) { OutVal = TMGS_Sharpen1; return true; }
	if (Str.Equals(TEXT("TMGS_Sharpen2"), ESearchCase::IgnoreCase)) { OutVal = TMGS_Sharpen2; return true; }
	if (Str.Equals(TEXT("TMGS_Sharpen3"), ESearchCase::IgnoreCase)) { OutVal = TMGS_Sharpen3; return true; }
	if (Str.Equals(TEXT("TMGS_Sharpen4"), ESearchCase::IgnoreCase)) { OutVal = TMGS_Sharpen4; return true; }
	if (Str.Equals(TEXT("TMGS_Sharpen5"), ESearchCase::IgnoreCase)) { OutVal = TMGS_Sharpen5; return true; }
	if (Str.Equals(TEXT("TMGS_NoMipmaps"), ESearchCase::IgnoreCase)) { OutVal = TMGS_NoMipmaps; return true; }
	if (Str.Equals(TEXT("TMGS_LeaveExistingMips"), ESearchCase::IgnoreCase)) { OutVal = TMGS_LeaveExistingMips; return true; }
	return false;
}

bool FSharkHydratorManifest::ParseCollisionTraceFlag(const FString& Str, TEnumAsByte<ECollisionTraceFlag>& OutVal)
{
	if (Str.Equals(TEXT("CTF_UseDefault"), ESearchCase::IgnoreCase)) { OutVal = CTF_UseDefault; return true; }
	if (Str.Equals(TEXT("CTF_UseSimpleAndComplex"), ESearchCase::IgnoreCase)) { OutVal = CTF_UseSimpleAndComplex; return true; }
	if (Str.Equals(TEXT("CTF_UseSimpleAsComplex"), ESearchCase::IgnoreCase)) { OutVal = CTF_UseSimpleAsComplex; return true; }
	if (Str.Equals(TEXT("CTF_UseComplexAsSimple"), ESearchCase::IgnoreCase)) { OutVal = CTF_UseComplexAsSimple; return true; }
	return false;
}

bool FSharkHydratorManifest::LoadFromFile(const FString& ManifestPath)
{
	bLoaded = false;
	Textures.Reset();
	StaticMeshes.Reset();
	SkeletalMeshes.Reset();
	SoundWaves.Reset();
	SoundWaveAssetNameToPackage.Reset();
	TextBindings.Reset();
	MapPlayableBounds.Reset();

	FString JsonText;
	if (!FFileHelper::LoadFileToString(JsonText, *ManifestPath))
	{
		UE_LOG(LogSharkHydrator, Error, TEXT("Failed to read hydrator manifest: '%s'"), *ManifestPath);
		return false;
	}

	TSharedPtr<FJsonObject> Root;
	const TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(JsonText);
	if (!FJsonSerializer::Deserialize(Reader, Root) || !Root.IsValid())
	{
		UE_LOG(LogSharkHydrator, Error, TEXT("Failed to parse JSON in hydrator manifest: '%s'"), *ManifestPath);
		return false;
	}

	Root->TryGetStringField(TEXT("contract_version"), ContractVersion);

	// 1. Textures
	const TArray<TSharedPtr<FJsonValue>>* TexArray = nullptr;
	if (Root->TryGetArrayField(TEXT("textures"), TexArray) && TexArray)
	{
		Textures.Reserve(TexArray->Num());
		for (const TSharedPtr<FJsonValue>& Val : *TexArray)
		{
			const TSharedPtr<FJsonObject>* ObjPtr = nullptr;
			if (!Val.IsValid() || !Val->TryGetObject(ObjPtr) || !ObjPtr || !ObjPtr->IsValid())
			{
				continue;
			}
			const TSharedPtr<FJsonObject>& Obj = *ObjPtr;

			FString UePath;
			FString CacheRelPath;
			if (!Obj->TryGetStringField(TEXT("ue_path"), UePath) || !Obj->TryGetStringField(TEXT("cache_relpath"), CacheRelPath))
			{
				continue;
			}

			FSharkTextureManifestEntry Entry;
			Entry.PackagePath = NormalizePackagePath(UePath);
			Entry.CacheRelPath = CacheRelPath;
			Obj->TryGetStringField(TEXT("retail_source"), Entry.RetailSource);
			Obj->TryGetStringField(TEXT("recipe"), Entry.Recipe);
			Obj->TryGetNumberField(TEXT("orig_width"), Entry.OrigWidth);
			Obj->TryGetNumberField(TEXT("orig_height"), Entry.OrigHeight);

			if (Obj->TryGetBoolField(TEXT("srgb"), Entry.bSRGB))
			{
				Entry.bHasSRGB = true;
			}
			Obj->TryGetBoolField(TEXT("flip_green"), Entry.bFlipGreen);
			Obj->TryGetBoolField(TEXT("never_stream"), Entry.bNeverStream);
			double AlphaCovThresh = 0.0;
			if (Obj->TryGetNumberField(TEXT("alpha_coverage_threshold"), AlphaCovThresh) && AlphaCovThresh > 0.0)
			{
				Entry.AlphaCoverageThreshold = static_cast<float>(FMath::Clamp(AlphaCovThresh, 0.0, 0.99));
			}

			FString StrVal;
			if (Obj->TryGetStringField(TEXT("compression"), StrVal))
			{
				Entry.bHasCompression = ParseCompressionSettings(StrVal, Entry.CompressionSettings);
			}
			if (Obj->TryGetStringField(TEXT("address_x"), StrVal))
			{
				Entry.bHasAddressX = ParseTextureAddress(StrVal, Entry.AddressX);
			}
			if (Obj->TryGetStringField(TEXT("address_y"), StrVal))
			{
				Entry.bHasAddressY = ParseTextureAddress(StrVal, Entry.AddressY);
			}
			if (Obj->TryGetStringField(TEXT("filter"), StrVal))
			{
				Entry.bHasFilter = ParseTextureFilter(StrVal, Entry.Filter);
			}
			if (Obj->TryGetStringField(TEXT("lod_group"), StrVal))
			{
				Entry.bHasLODGroup = ParseTextureGroup(StrVal, Entry.LODGroup);
			}
			if (Obj->TryGetStringField(TEXT("mip_gen"), StrVal))
			{
				Entry.bHasMipGen = ParseMipGenSettings(StrVal, Entry.MipGenSettings);
			}

			if (!Entry.PackagePath.IsNone() && !Entry.CacheRelPath.IsEmpty())
			{
				Textures.Add(Entry.PackagePath, MoveTemp(Entry));
			}
		}
	}

	// 2. Static Meshes
	const TArray<TSharedPtr<FJsonValue>>* StaticArray = nullptr;
	if (Root->TryGetArrayField(TEXT("static_meshes"), StaticArray) && StaticArray)
	{
		StaticMeshes.Reserve(StaticArray->Num());
		for (const TSharedPtr<FJsonValue>& Val : *StaticArray)
		{
			const TSharedPtr<FJsonObject>* ObjPtr = nullptr;
			if (!Val.IsValid() || !Val->TryGetObject(ObjPtr) || !ObjPtr || !ObjPtr->IsValid())
			{
				continue;
			}
			const TSharedPtr<FJsonObject>& Obj = *ObjPtr;

			FString UePath;
			FString CacheRelPath;
			if (!Obj->TryGetStringField(TEXT("ue_path"), UePath) || !Obj->TryGetStringField(TEXT("cache_relpath"), CacheRelPath))
			{
				continue;
			}

			FSharkStaticMeshManifestEntry Entry;
			Entry.PackagePath = NormalizePackagePath(UePath);
			Entry.CacheRelPath = CacheRelPath;
			Obj->TryGetStringField(TEXT("retail_source"), Entry.RetailSource);
			Obj->TryGetStringField(TEXT("recipe"), Entry.Recipe);
			if (Entry.Recipe.IsEmpty())
			{
				Entry.Recipe = Entry.RetailSource.Contains(TEXT(".gdt"), ESearchCase::IgnoreCase)
					? TEXT("gdt_terrain")
					: TEXT("pmd_static");
			}
			double ScaleVal = 1.5;
			if (Obj->TryGetNumberField(TEXT("world_scale"), ScaleVal))
			{
				Entry.WorldScale = static_cast<float>(ScaleVal);
			}

			// Prefer actual assigned material_interfaces when exported (matching tools/extractor/src/main.cpp:1068-1070),
			// falling back to static_materials so slot names stay aligned even on remapped terrain meshes.
			const TArray<TSharedPtr<FJsonValue>>* MatsArray = nullptr;
			const bool bHasMatInterfaces = Obj->TryGetArrayField(TEXT("material_interfaces"), MatsArray) && MatsArray && MatsArray->Num() > 0;
			if (!bHasMatInterfaces)
			{
				Obj->TryGetArrayField(TEXT("static_materials"), MatsArray);
			}
			if (MatsArray)
			{
				for (const TSharedPtr<FJsonValue>& MatVal : *MatsArray)
				{
					FString MatName;
					if (MatVal.IsValid() && MatVal->TryGetString(MatName))
					{
						Entry.StaticMaterials.Add(MatName);
					}
				}
			}

			FString ColFlagStr;
			if (Obj->TryGetStringField(TEXT("collision_trace_flag"), ColFlagStr))
			{
				Entry.bHasCollisionTraceFlag = ParseCollisionTraceFlag(ColFlagStr, Entry.CollisionTraceFlag);
			}

			// Extract per-map playable XY bounds (recipe_params.pb_world_xy + ue_map) for boundary-murk blending.
			const TSharedPtr<FJsonObject>* RecipeParamsPtr = nullptr;
			if (Obj->TryGetObjectField(TEXT("recipe_params"), RecipeParamsPtr) && RecipeParamsPtr && RecipeParamsPtr->IsValid())
			{
				const TSharedPtr<FJsonObject>& RP = *RecipeParamsPtr;
				double Bx0 = 0.0, Bx1 = 0.0, By0 = 0.0, By1 = 0.0;
				bool bHasBounds = false;

				auto TryReadBoundsArray = [&](const TCHAR* FieldName) -> bool
				{
					const TArray<TSharedPtr<FJsonValue>>* BoundsArr = nullptr;
					if (RP->TryGetArrayField(FieldName, BoundsArr) && BoundsArr && BoundsArr->Num() >= 4)
					{
						double V0 = 0.0, V1 = 0.0, V2 = 0.0, V3 = 0.0;
						if ((*BoundsArr)[0].IsValid() && (*BoundsArr)[0]->TryGetNumber(V0)
							&& (*BoundsArr)[1].IsValid() && (*BoundsArr)[1]->TryGetNumber(V1)
							&& (*BoundsArr)[2].IsValid() && (*BoundsArr)[2]->TryGetNumber(V2)
							&& (*BoundsArr)[3].IsValid() && (*BoundsArr)[3]->TryGetNumber(V3))
						{
							Bx0 = V0;
							Bx1 = V1;
							By0 = V2;
							By1 = V3;
							return true;
						}
					}
					return false;
				};

				if (TryReadBoundsArray(TEXT("pb_world_xy"))
					|| TryReadBoundsArray(TEXT("player_bounds_xy"))
					|| TryReadBoundsArray(TEXT("player_bounds")))
				{
					bHasBounds = true;
				}
				else if (RP->TryGetNumberField(TEXT("bx0"), Bx0)
					&& RP->TryGetNumberField(TEXT("bx1"), Bx1)
					&& RP->TryGetNumberField(TEXT("by0"), By0)
					&& RP->TryGetNumberField(TEXT("by1"), By1))
				{
					bHasBounds = true;
				}

				if (bHasBounds
					&& FMath::IsFinite(Bx0) && FMath::IsFinite(Bx1) && FMath::IsFinite(By0) && FMath::IsFinite(By1)
					&& Bx0 < Bx1 && By0 < By1)
				{
					FString MapKey;
					if (!RP->TryGetStringField(TEXT("ue_map"), MapKey) || MapKey.IsEmpty())
					{
						// Fallback: derive L_<Base> from SM_<Base>_EdgeMirror asset name
						FString AssetNameStr = ExtractAssetName(UePath).ToString();
						if (AssetNameStr.StartsWith(TEXT("SM_")) && AssetNameStr.EndsWith(TEXT("_EdgeMirror")))
						{
							AssetNameStr.RightChopInline(3, EAllowShrinking::No);
							AssetNameStr.LeftChopInline(11, EAllowShrinking::No);
							if (!AssetNameStr.IsEmpty())
							{
								MapKey = TEXT("L_") + AssetNameStr;
							}
						}
					}
					MapKey.TrimStartAndEndInline();
					if (!MapKey.IsEmpty())
					{
						MapPlayableBounds.Add(FName(*MapKey), FBox2D(FVector2D(Bx0, By0), FVector2D(Bx1, By1)));
					}
				}
			}

			if (!Entry.PackagePath.IsNone() && !Entry.CacheRelPath.IsEmpty())
			{
				StaticMeshes.Add(Entry.PackagePath, MoveTemp(Entry));
			}
		}
	}

	// 3. Skeletal Meshes
	const TArray<TSharedPtr<FJsonValue>>* SkelArray = nullptr;
	if (Root->TryGetArrayField(TEXT("skeletal_meshes"), SkelArray) && SkelArray)
	{
		SkeletalMeshes.Reserve(SkelArray->Num());
		for (const TSharedPtr<FJsonValue>& Val : *SkelArray)
		{
			const TSharedPtr<FJsonObject>* ObjPtr = nullptr;
			if (!Val.IsValid() || !Val->TryGetObject(ObjPtr) || !ObjPtr || !ObjPtr->IsValid())
			{
				continue;
			}
			const TSharedPtr<FJsonObject>& Obj = *ObjPtr;

			FString UePath;
			FString CacheRelPath;
			if (!Obj->TryGetStringField(TEXT("ue_path"), UePath) || !Obj->TryGetStringField(TEXT("cache_relpath"), CacheRelPath))
			{
				continue;
			}

			FSharkSkeletalMeshManifestEntry Entry;
			Entry.PackagePath = NormalizePackagePath(UePath);
			Entry.CacheRelPath = CacheRelPath;
			Obj->TryGetStringField(TEXT("retail_source"), Entry.RetailSource);
			Obj->TryGetStringField(TEXT("recipe"), Entry.Recipe);
			Obj->TryGetStringField(TEXT("skeleton_path"), Entry.SkeletonPath);

			const TArray<TSharedPtr<FJsonValue>>* MatsArray = nullptr;
			if (Obj->TryGetArrayField(TEXT("materials"), MatsArray) && MatsArray)
			{
				for (const TSharedPtr<FJsonValue>& MatVal : *MatsArray)
				{
					FString MatName;
					if (MatVal.IsValid() && MatVal->TryGetString(MatName))
					{
						Entry.Materials.Add(MatName);
					}
				}
			}

			if (!Entry.PackagePath.IsNone() && !Entry.CacheRelPath.IsEmpty())
			{
				SkeletalMeshes.Add(Entry.PackagePath, MoveTemp(Entry));
			}
		}
	}

	// 4. Sound Waves
	const TArray<TSharedPtr<FJsonValue>>* SoundArray = nullptr;
	if (Root->TryGetArrayField(TEXT("sound_waves"), SoundArray) && SoundArray)
	{
		SoundWaves.Reserve(SoundArray->Num());
		for (const TSharedPtr<FJsonValue>& Val : *SoundArray)
		{
			const TSharedPtr<FJsonObject>* ObjPtr = nullptr;
			if (!Val.IsValid() || !Val->TryGetObject(ObjPtr) || !ObjPtr || !ObjPtr->IsValid())
			{
				continue;
			}
			const TSharedPtr<FJsonObject>& Obj = *ObjPtr;

			FString UePath;
			FString CacheRelPath;
			if (!Obj->TryGetStringField(TEXT("ue_path"), UePath) || !Obj->TryGetStringField(TEXT("cache_relpath"), CacheRelPath))
			{
				continue;
			}

			FSharkSoundWaveManifestEntry Entry;
			Entry.PackagePath = NormalizePackagePath(UePath);
			Entry.AssetName = ExtractAssetName(UePath);
			Entry.CacheRelPath = CacheRelPath;
			Obj->TryGetStringField(TEXT("retail_source"), Entry.RetailSource);
			Obj->TryGetBoolField(TEXT("looping"), Entry.bLooping);

			if (!Entry.PackagePath.IsNone() && !Entry.CacheRelPath.IsEmpty())
			{
				SoundWaveAssetNameToPackage.Add(Entry.AssetName, Entry.PackagePath);
				SoundWaves.Add(Entry.PackagePath, MoveTemp(Entry));
			}
		}
	}

	// 5. Text bindings
	const TSharedPtr<FJsonObject>* TextObjPtr = nullptr;
	if (Root->TryGetObjectField(TEXT("text_bindings"), TextObjPtr) && TextObjPtr && TextObjPtr->IsValid())
	{
		for (const TPair<FString, TSharedPtr<FJsonValue>>& Pair : (*TextObjPtr)->Values)
		{
			FString RelPath;
			if (Pair.Value.IsValid() && Pair.Value->TryGetString(RelPath) && !RelPath.IsEmpty())
			{
				TextBindings.Add(Pair.Key, RelPath);
			}
		}
	}

	bLoaded = true;
	UE_LOG(LogSharkHydrator, Log,
		TEXT("Loaded hydrator_manifest.json (v%s): %d textures, %d static meshes, %d skeletal meshes, %d sounds, %d text tables, %d map bounds"),
		*ContractVersion, Textures.Num(), StaticMeshes.Num(), SkeletalMeshes.Num(), SoundWaves.Num(), TextBindings.Num(), MapPlayableBounds.Num());
	return true;
}

const FSharkTextureManifestEntry* FSharkHydratorManifest::FindTexture(FName PackagePath) const
{
	return Textures.Find(PackagePath);
}

const FSharkStaticMeshManifestEntry* FSharkHydratorManifest::FindStaticMesh(FName PackagePath) const
{
	return StaticMeshes.Find(PackagePath);
}

const FSharkSkeletalMeshManifestEntry* FSharkHydratorManifest::FindSkeletalMesh(FName PackagePath) const
{
	return SkeletalMeshes.Find(PackagePath);
}

const FSharkSoundWaveManifestEntry* FSharkHydratorManifest::FindSoundWave(FName PackagePath) const
{
	return SoundWaves.Find(PackagePath);
}

const FSharkSoundWaveManifestEntry* FSharkHydratorManifest::FindSoundWaveByAssetName(FName AssetName) const
{
	if (const FName* PkgPath = SoundWaveAssetNameToPackage.Find(AssetName))
	{
		return SoundWaves.Find(*PkgPath);
	}
	return nullptr;
}

const FBox2D* FSharkHydratorManifest::FindMapPlayableBounds(FName MapName) const
{
	return MapPlayableBounds.Find(MapName);
}
