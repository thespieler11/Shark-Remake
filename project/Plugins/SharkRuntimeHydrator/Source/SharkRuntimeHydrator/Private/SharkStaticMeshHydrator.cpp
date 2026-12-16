#include "SharkStaticMeshHydrator.h"
#include "SharkBoundaryMurk.h"
#include "SharkBoundaryMurkMath.h"
#include "SharkHydratorManifest.h"

#include "Async/ParallelFor.h"
#include "Chaos/TriangleMeshImplicitObject.h"
#include "ComponentRecreateRenderStateContext.h"
#include "Components/HierarchicalInstancedStaticMeshComponent.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "GameFramework/Actor.h"
#include "HAL/PlatformTime.h"
#include "Materials/MaterialInterface.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "PhysicsEngine/BodySetup.h"
#include "RenderingThread.h"
#include "StaticMeshResources.h"
#include "UObject/ObjectKey.h"
#include "UObject/StrongObjectPtr.h"
#include "UObject/UObjectIterator.h"

namespace
{
	struct FBinaryReader
	{
		const uint8* Base = nullptr;
		int64 Size = 0;
		int64 Offset = 0;

		FBinaryReader(const uint8* InBase, int64 InSize)
			: Base(InBase)
			, Size(InSize)
			, Offset(0)
		{
		}

		bool CanRead(int64 Bytes) const
		{
			return Bytes >= 0 && Offset + Bytes <= Size;
		}

		template <typename T>
		bool Read(T& OutVal)
		{
			if (!CanRead(sizeof(T)))
			{
				return false;
			}
			FMemory::Memcpy(&OutVal, Base + Offset, sizeof(T));
			Offset += sizeof(T);
			return true;
		}

		bool ReadBytes(void* Dst, int64 Bytes)
		{
			if (!CanRead(Bytes))
			{
				return false;
			}
			if (Bytes > 0)
			{
				FMemory::Memcpy(Dst, Base + Offset, static_cast<SIZE_T>(Bytes));
				Offset += Bytes;
			}
			return true;
		}
	};

	struct FSrm1Header
	{
		uint32 Magic = 0;
		uint32 Version = 0;
		uint32 Flags = 0;
		uint32 VertexCount = 0;
		uint32 IndexCount = 0;
		uint32 SectionCount = 0;
		float BoundsMin[3] = { 0.0f, 0.0f, 0.0f };
		float BoundsMax[3] = { 0.0f, 0.0f, 0.0f };
	};
	static_assert(sizeof(FSrm1Header) == 48, "SRM1 header must be 48 bytes per CONTRACT.json");

	struct FSrm1Section
	{
		uint32 MaterialIndex = 0;
		uint32 FirstIndex = 0;
		uint32 NumTriangles = 0;
		uint32 MinVertexIndex = 0;
		uint32 MaxVertexIndex = 0;
	};
	static_assert(sizeof(FSrm1Section) == 20, "SRM1 section must be 20 bytes per CONTRACT.json");

	FORCEINLINE void BuildSafeTangentBasis(const FVector3f& InNormal, const FVector4f& InTangent, FVector3f& OutX, FVector3f& OutY, FVector3f& OutZ)
	{
		OutZ = InNormal.GetSafeNormal();
		if (OutZ.IsNearlyZero())
		{
			OutZ = FVector3f(0.0f, 0.0f, 1.0f);
		}

		FVector3f T(InTangent.X, InTangent.Y, InTangent.Z);
		// Gram-Schmidt orthogonalize TangentX against Normal
		T = T - OutZ * FVector3f::DotProduct(T, OutZ);
		if (!T.Normalize())
		{
			const FVector3f Ref = (FMath::Abs(OutZ.Z) < 0.99f) ? FVector3f(0.0f, 0.0f, 1.0f) : FVector3f(1.0f, 0.0f, 0.0f);
			T = FVector3f::CrossProduct(Ref, OutZ).GetSafeNormal();
		}

		OutX = T;
		const float Sign = (InTangent.W < 0.0f) ? -1.0f : 1.0f;
		OutY = FVector3f::CrossProduct(OutZ, OutX) * Sign;
	}

	// Build a synchronous, Shipping-safe Chaos BVH trimesh directly from hydrated LOD0 geometry.
	// Safe to invoke concurrently on worker threads (same constructor used by UBodySetup::CreatePhysicsMeshesAsync).
	Chaos::FTriangleMeshImplicitObjectPtr BuildRuntimeChaosTriMesh(
		const TArray<FVector3f>& Positions,
		const TArray<uint32>& Indices,
		const FStaticMeshSectionArray& Sections)
	{
		const int32 NumVerts = Positions.Num();
		const int32 NumIndices = Indices.Num();
		if (NumVerts == 0 || NumIndices < 3)
		{
			return nullptr;
		}

		Chaos::FTriangleMeshImplicitObject::ParticlesType TriMeshParticles;
		TriMeshParticles.AddParticles(NumVerts);
		for (int32 VertIdx = 0; VertIdx < NumVerts; ++VertIdx)
		{
			const FVector3f& P = Positions[VertIdx];
			TriMeshParticles.SetX(VertIdx, Chaos::TVector<Chaos::FRealSingle, 3>(P.X, P.Y, P.Z));
		}

		auto BuildWithIndexType = [&](auto& Triangles) -> Chaos::FTriangleMeshImplicitObjectPtr
		{
			using IdxType = std::remove_reference_t<decltype(Triangles[0][0])>;
			const int32 EstTris = NumIndices / 3;
			Triangles.Reserve(EstTris);
			TArray<uint16> MaterialIndices;
			MaterialIndices.Reserve(EstTris);

			auto AddRange = [&](uint32 FirstIdx, uint32 TriCount, uint16 MatIdx)
			{
				const uint32 EndIdx = FMath::Min<uint32>(FirstIdx + TriCount * 3u, static_cast<uint32>(NumIndices));
				for (uint32 k = FirstIdx; k + 2u < EndIdx; k += 3u)
				{
					const uint32 i0 = Indices[k + 0u];
					const uint32 i1 = Indices[k + 1u];
					const uint32 i2 = Indices[k + 2u];
					if (i0 >= static_cast<uint32>(NumVerts) || i1 >= static_cast<uint32>(NumVerts) || i2 >= static_cast<uint32>(NumVerts))
					{
						continue;
					}
					// Match UStaticMesh::GetPhysicsTriMeshData (bFlipNormals=true) + ChaosCooking.cpp:41-43 -> (i1, i0, i2)
					const FVector3f& A = Positions[i1];
					const FVector3f& B = Positions[i0];
					const FVector3f& C = Positions[i2];
					if (FVector3f::CrossProduct(B - A, C - A).SizeSquared() <= 1e-8f)
					{
						continue;
					}
					Triangles.Add(Chaos::TVector<IdxType, 3>(
						static_cast<IdxType>(i1),
						static_cast<IdxType>(i0),
						static_cast<IdxType>(i2)));
					MaterialIndices.Add(MatIdx);
				}
			};

			if (Sections.Num() > 0)
			{
				for (const FStaticMeshSection& Sec : Sections)
				{
					if (Sec.bEnableCollision && Sec.NumTriangles > 0)
					{
						AddRange(Sec.FirstIndex, Sec.NumTriangles, static_cast<uint16>(Sec.MaterialIndex));
					}
				}
			}
			else
			{
				AddRange(0u, static_cast<uint32>(EstTris), 0u);
			}

			if (Triangles.Num() == 0)
			{
				return nullptr;
			}

			Chaos::FTriangleMeshImplicitObject::FBuildSettings BuildSettings;
			BuildSettings.PerFaceBounds = Chaos::FTrimeshBVH::EPerFaceBoundsRepresentation::VectorizedFloat;
			constexpr bool bCullsBackFaceRaycast = false;
			Chaos::FTriangleMeshImplicitObjectPtr TriMesh(new Chaos::FTriangleMeshImplicitObject(
				MoveTemp(TriMeshParticles),
				MoveTemp(Triangles),
				MoveTemp(MaterialIndices),
				nullptr,
				nullptr,
				bCullsBackFaceRaycast,
				BuildSettings));

			// Exact parity with UBodySetup::FinishCreatingPhysicsMeshes_Chaos (BodySetup.cpp:674)
			TriMesh->SetDoCollide(false);
			return TriMesh;
		};

		if (NumVerts < TNumericLimits<uint16>::Max())
		{
			TArray<Chaos::TVector<uint16, 3>> SmallTris;
			return BuildWithIndexType(SmallTris);
		}
		else
		{
			TArray<Chaos::TVector<int32, 3>> LargeTris;
			return BuildWithIndexType(LargeTris);
		}
	}

	static FName GetOobBackdropTag()
	{
		static const FName Tag(TEXT("SharkOobBackdrop"));
		return Tag;
	}

	struct FOobBackdropEntry
	{
		TWeakObjectPtr<UStaticMesh> SourceMesh;
		TStrongObjectPtr<UStaticMesh> BackdropMesh;
	};

	// GameThread-only map from hydrated terrain UStaticMesh -> transient out-of-bounds coastal backdrop UStaticMesh.
	// Uses TStrongObjectPtr while SourceMesh is alive, and prunes whenever SourceMesh is GC'd on map unload.
	static TMap<FObjectKey, FOobBackdropEntry>& GetOobBackdropMeshMap()
	{
		static TMap<FObjectKey, FOobBackdropEntry> Map;
		return Map;
	}

	static void PruneStaleOobBackdropMeshes()
	{
		TMap<FObjectKey, FOobBackdropEntry>& BackdropMap = GetOobBackdropMeshMap();
		for (auto It = BackdropMap.CreateIterator(); It; ++It)
		{
			if (!It.Value().SourceMesh.IsValid() || !It.Value().BackdropMesh.IsValid())
			{
				It.RemoveCurrent();
			}
		}
	}

	static bool IsCoastalBackdropMaterialName(const FString& MatName)
	{
		return MatName.Contains(TEXT("properties_stone"), ESearchCase::IgnoreCase)
			|| MatName.Contains(TEXT("properties_trees"), ESearchCase::IgnoreCase);
	}

	static bool IsTerrainMeshRecipe(const FSharkStaticMeshManifestEntry* Entry)
	{
		if (!Entry)
		{
			return false;
		}
		if (Entry->Recipe.Equals(TEXT("gdt_terrain"), ESearchCase::IgnoreCase)
			|| Entry->Recipe.Equals(TEXT("gdt_caribic_nohull"), ESearchCase::IgnoreCase))
		{
			return true;
		}
		if (Entry->Recipe.IsEmpty() && Entry->RetailSource.Contains(TEXT(".gdt"), ESearchCase::IgnoreCase))
		{
			return true;
		}
		return false;
	}

	static bool ResolveTerrainPlayableBounds(
		const FSharkStaticMeshManifestEntry* Entry,
		const TMap<FName, FBox2D>* MapPlayableBounds,
		SharkMurk::FPlayableBounds2D& OutBounds)
	{
		if (!IsTerrainMeshRecipe(Entry))
		{
			return false;
		}

		FString MapName;
		const FString PkgStr = Entry->PackagePath.ToString();
		const int32 LevelsIdx = PkgStr.Find(TEXT("/Levels/"), ESearchCase::IgnoreCase);
		if (LevelsIdx != INDEX_NONE)
		{
			const int32 StartIdx = LevelsIdx + 8;
			const int32 EndIdx = PkgStr.Find(TEXT("/"), ESearchCase::CaseSensitive, ESearchDir::FromStart, StartIdx);
			const FString Segment = (EndIdx != INDEX_NONE) ? PkgStr.Mid(StartIdx, EndIdx - StartIdx) : PkgStr.Mid(StartIdx);
			if (!Segment.IsEmpty())
			{
				MapName = FString::Printf(TEXT("L_%s"), *Segment);
			}
		}

		const FSharkBoundaryMurkController::FPlayableMapPreset* Preset =
			MapName.IsEmpty() ? nullptr : FSharkBoundaryMurkController::FindPlayableMapPreset(MapName);

		if (!Preset)
		{
			FString ShortName = FSharkHydratorManifest::ExtractAssetName(PkgStr).ToString();
			if (ShortName.StartsWith(TEXT("SM_"), ESearchCase::IgnoreCase)
				&& ShortName.EndsWith(TEXT("_Terrain"), ESearchCase::IgnoreCase)
				&& ShortName.Len() > 11)
			{
				const FString Mid = ShortName.Mid(3, ShortName.Len() - 11);
				MapName = FString::Printf(TEXT("L_%s"), *Mid);
				Preset = FSharkBoundaryMurkController::FindPlayableMapPreset(MapName);
			}
			else if (ShortName.Contains(TEXT("TerrainNoHull"), ESearchCase::IgnoreCase)
				|| Entry->Recipe.Equals(TEXT("gdt_caribic_nohull"), ESearchCase::IgnoreCase))
			{
				Preset = FSharkBoundaryMurkController::FindPlayableMapPreset(TEXT("L_CaribicWreck"));
			}
		}

		// Strictly skip non-playable maps (L_MainMenu, L_SunkenCity, unknown).
		if (!Preset)
		{
			return false;
		}

		if (MapPlayableBounds)
		{
			if (const FBox2D* Box = MapPlayableBounds->Find(FName(Preset->MapName)))
			{
				SharkMurk::FPlayableBounds2D Candidate;
				Candidate.MinX = Box->Min.X;
				Candidate.MaxX = Box->Max.X;
				Candidate.MinY = Box->Min.Y;
				Candidate.MaxY = Box->Max.Y;
				if (Candidate.IsValid())
				{
					OutBounds = Candidate;
					return true;
				}
			}
		}

		OutBounds.MinX = Preset->FallbackMinX;
		OutBounds.MaxX = Preset->FallbackMaxX;
		OutBounds.MinY = Preset->FallbackMinY;
		OutBounds.MaxY = Preset->FallbackMaxY;
		return OutBounds.IsValid();
	}

	static void EnsureOobBackdropAttachment(UStaticMeshComponent* TerrainComp)
	{
		if (!IsValid(TerrainComp) || TerrainComp->IsTemplate() || !TerrainComp->IsRegistered())
		{
			return;
		}
		if (TerrainComp->IsA<UInstancedStaticMeshComponent>() || TerrainComp->ComponentHasTag(GetOobBackdropTag()))
		{
			return;
		}

		UStaticMesh* TerrainMesh = TerrainComp->GetStaticMesh();
		if (!IsValid(TerrainMesh))
		{
			return;
		}

		TMap<FObjectKey, FOobBackdropEntry>& BackdropMap = GetOobBackdropMeshMap();
		const FOobBackdropEntry* FoundEntry = BackdropMap.Find(FObjectKey(TerrainMesh));
		if (!FoundEntry)
		{
			return;
		}
		UStaticMesh* BackdropMesh = FoundEntry->BackdropMesh.Get();
		if (!IsValid(BackdropMesh))
		{
			BackdropMap.Remove(FObjectKey(TerrainMesh));
			return;
		}

		AActor* Owner = TerrainComp->GetOwner();
		if (!IsValid(Owner) || !IsValid(TerrainComp->GetWorld()))
		{
			return;
		}

		// Idempotent check: avoid creating duplicate backdrop components on the same actor.
		TInlineComponentArray<UStaticMeshComponent*> ExistingComps;
		Owner->GetComponents<UStaticMeshComponent>(ExistingComps);
		for (UStaticMeshComponent* Existing : ExistingComps)
		{
			if (IsValid(Existing) && Existing->ComponentHasTag(GetOobBackdropTag()) && Existing->GetStaticMesh() == BackdropMesh)
			{
				return;
			}
		}

		UStaticMeshComponent* BackdropComp = NewObject<UStaticMeshComponent>(Owner, NAME_None, RF_Transient);
		if (!IsValid(BackdropComp))
		{
			return;
		}

		BackdropComp->SetStaticMesh(BackdropMesh);
		const int32 NumMats = TerrainComp->GetNumMaterials();
		for (int32 MatIdx = 0; MatIdx < NumMats; ++MatIdx)
		{
			if (UMaterialInterface* Mat = TerrainComp->GetMaterial(MatIdx))
			{
				if (Mat != BackdropMesh->GetMaterial(MatIdx))
				{
					BackdropComp->SetMaterial(MatIdx, Mat);
				}
			}
		}

		BackdropComp->SetMobility(EComponentMobility::Movable);
		BackdropComp->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		BackdropComp->SetCastShadow(false);
		BackdropComp->bAffectDistanceFieldLighting = false;
		BackdropComp->ComponentTags.Add(GetOobBackdropTag());
		// Start hidden underwater; FSharkBoundaryMurkController shows it whenever the camera is near/above WaterSurfaceZ.
		BackdropComp->SetHiddenInGame(true);
		BackdropComp->SetVisibility(false, false);
		BackdropComp->SetupAttachment(TerrainComp);
		BackdropComp->RegisterComponent();
	}

	struct FSharkStaticMeshJob
	{
		UStaticMesh* StaticMesh = nullptr;
		const FSharkStaticMeshManifestEntry* Entry = nullptr;
		FString FullPath;

		// Pre-captured on GameThread so worker threads never read UObject state.
		int32 MaxMaterialSlot = 0;
		bool bHasExistingCollisionFlag = false;
		TEnumAsByte<ECollisionTraceFlag> ExistingCollisionFlag = CTF_UseDefault;
		bool bFilterOobBackdrop = false;
		SharkMurk::FPlayableBounds2D PlayableBounds;
		TArray<bool> BackdropMaterialSlots;

		// Built completely off-thread in ParallelFor.
		TUniquePtr<FStaticMeshRenderData> RenderData;
		TUniquePtr<FStaticMeshRenderData> OobBackdropRenderData;
		int32 MatchedBackdropSlotCount = 0;
		int32 OobBackdropTriCount = 0;
		int32 OobBackdropSlotTris = 0;
		int32 OobGroundSlabTris = 0;
		int32 MainTriCount = 0;
		Chaos::FTriangleMeshImplicitObjectPtr RuntimeTriMesh;
		bool bComplexCollisionFlag = false;
		bool bSuccess = false;
		FString ErrorMsg;
	};

	void PrepareStaticMeshJobOnWorker(FSharkStaticMeshJob& Job)
	{
		TArray<uint8> FileBytes;
		if (!FFileHelper::LoadFileToArray(FileBytes, *Job.FullPath))
		{
			Job.ErrorMsg = FString::Printf(TEXT("Missing cached .srmesh '%s'"), *Job.FullPath);
			return;
		}

		FBinaryReader Reader(FileBytes.GetData(), FileBytes.Num());
		FSrm1Header Header;
		if (!Reader.Read(Header))
		{
			Job.ErrorMsg = FString::Printf(TEXT("Truncated SRM1 header in '%s'"), *Job.FullPath);
			return;
		}

		constexpr uint32 SRM1_MAGIC = 0x314D5253u; // "SRM1" LE
		if (Header.Magic != SRM1_MAGIC || Header.Version != 1u)
		{
			Job.ErrorMsg = FString::Printf(TEXT("Invalid SRM1 magic/version (0x%08X v%u) in '%s'"), Header.Magic, Header.Version, *Job.FullPath);
			return;
		}

		if (Header.VertexCount == 0 || Header.IndexCount == 0 || Header.SectionCount == 0 || (Header.IndexCount % 3u) != 0)
		{
			Job.ErrorMsg = FString::Printf(TEXT("Invalid SRM1 counts (V=%u I=%u S=%u) in '%s'"),
				Header.VertexCount, Header.IndexCount, Header.SectionCount, *Job.FullPath);
			return;
		}

		const bool bHasUV1 = (Header.Flags & 1u) != 0;
		const bool bHasColors = (Header.Flags & 2u) != 0;
		Job.bComplexCollisionFlag = (Header.Flags & 4u) != 0;

		TArray<FSrm1Section> Sections;
		Sections.SetNumUninitialized(static_cast<int32>(Header.SectionCount));
		if (!Reader.ReadBytes(Sections.GetData(), static_cast<int64>(Header.SectionCount) * sizeof(FSrm1Section)))
		{
			Job.ErrorMsg = FString::Printf(TEXT("Truncated SRM1 sections in '%s'"), *Job.FullPath);
			return;
		}

		TArray<FVector3f> Positions;
		TArray<FVector3f> Normals;
		TArray<FVector4f> Tangents;
		TArray<FVector2f> UV0;
		TArray<FVector2f> UV1;
		TArray<FColor> Colors;
		TArray<uint32> Indices;

		Positions.SetNumUninitialized(static_cast<int32>(Header.VertexCount));
		Normals.SetNumUninitialized(static_cast<int32>(Header.VertexCount));
		Tangents.SetNumUninitialized(static_cast<int32>(Header.VertexCount));
		UV0.SetNumUninitialized(static_cast<int32>(Header.VertexCount));

		bool bReadOk = Reader.ReadBytes(Positions.GetData(), static_cast<int64>(Header.VertexCount) * sizeof(FVector3f))
			&& Reader.ReadBytes(Normals.GetData(), static_cast<int64>(Header.VertexCount) * sizeof(FVector3f))
			&& Reader.ReadBytes(Tangents.GetData(), static_cast<int64>(Header.VertexCount) * sizeof(FVector4f))
			&& Reader.ReadBytes(UV0.GetData(), static_cast<int64>(Header.VertexCount) * sizeof(FVector2f));

		if (bReadOk && bHasUV1)
		{
			UV1.SetNumUninitialized(static_cast<int32>(Header.VertexCount));
			bReadOk = Reader.ReadBytes(UV1.GetData(), static_cast<int64>(Header.VertexCount) * sizeof(FVector2f));
		}
		if (bReadOk && bHasColors)
		{
			Colors.SetNumUninitialized(static_cast<int32>(Header.VertexCount));
			bReadOk = Reader.ReadBytes(Colors.GetData(), static_cast<int64>(Header.VertexCount) * sizeof(FColor));
		}
		if (bReadOk)
		{
			Indices.SetNumUninitialized(static_cast<int32>(Header.IndexCount));
			bReadOk = Reader.ReadBytes(Indices.GetData(), static_cast<int64>(Header.IndexCount) * sizeof(uint32));
		}

		if (!bReadOk)
		{
			Job.ErrorMsg = FString::Printf(TEXT("Truncated SRM1 vertex/index streams in '%s'"), *Job.FullPath);
			return;
		}

		FBox3d VertexBox(ForceInit);
		for (uint32 v = 0; v < Header.VertexCount; ++v)
		{
			VertexBox += FVector(Positions[v]);
		}
		if (!VertexBox.IsValid)
		{
			VertexBox = FBox3d(
				FVector(Header.BoundsMin[0], Header.BoundsMin[1], Header.BoundsMin[2]),
				FVector(Header.BoundsMax[0], Header.BoundsMax[1], Header.BoundsMax[2]));
		}
		const FBoxSphereBounds Bounds(VertexBox);

		FStaticMeshSectionArray OriginalSections;
		OriginalSections.Reserve(Sections.Num());
		for (const FSrm1Section& SrcSec : Sections)
		{
			if (SrcSec.NumTriangles == 0 || SrcSec.FirstIndex + SrcSec.NumTriangles * 3u > Header.IndexCount)
			{
				continue;
			}
			FStaticMeshSection& DstSec = OriginalSections.AddDefaulted_GetRef();
			DstSec.MaterialIndex = FMath::Clamp<int32>(static_cast<int32>(SrcSec.MaterialIndex), 0, Job.MaxMaterialSlot);
			DstSec.FirstIndex = SrcSec.FirstIndex;
			DstSec.NumTriangles = SrcSec.NumTriangles;
			DstSec.MinVertexIndex = FMath::Min(SrcSec.MinVertexIndex, Header.VertexCount - 1u);
			DstSec.MaxVertexIndex = FMath::Min(SrcSec.MaxVertexIndex, Header.VertexCount - 1u);
			DstSec.bEnableCollision = true;
			DstSec.bCastShadow = true;
			DstSec.bVisibleInRayTracing = true;
			DstSec.bForceOpaque = false;
			DstSec.bAffectDistanceFieldLighting = true;
		}

		if (OriginalSections.Num() == 0)
		{
			FStaticMeshSection& DstSec = OriginalSections.AddDefaulted_GetRef();
			DstSec.MaterialIndex = 0;
			DstSec.FirstIndex = 0;
			DstSec.NumTriangles = Header.IndexCount / 3u;
			DstSec.MinVertexIndex = 0;
			DstSec.MaxVertexIndex = Header.VertexCount - 1u;
			DstSec.bEnableCollision = true;
			DstSec.bCastShadow = true;
			DstSec.bVisibleInRayTracing = true;
		}

		// Determine effective collision trace flag and cook Chaos BVH trimesh from ALL original geometry!
		TEnumAsByte<ECollisionTraceFlag> EffectiveFlag = Job.bHasExistingCollisionFlag
			? Job.ExistingCollisionFlag
			: TEnumAsByte<ECollisionTraceFlag>(CTF_UseDefault);
		if (Job.Entry->bHasCollisionTraceFlag)
		{
			EffectiveFlag = Job.Entry->CollisionTraceFlag;
		}
		else if (Job.bComplexCollisionFlag)
		{
			EffectiveFlag = CTF_UseComplexAsSimple;
		}

		if (EffectiveFlag != CTF_UseSimpleAsComplex)
		{
			Job.RuntimeTriMesh = BuildRuntimeChaosTriMesh(Positions, Indices, OriginalSections);
		}

		auto BuildRenderData = [&](
			const TArray<uint32>& InIndices,
			const FStaticMeshSectionArray& InSections,
			const FBoxSphereBounds& InBounds,
			bool bEnableCollisionAndShadows) -> TUniquePtr<FStaticMeshRenderData>
		{
			TUniquePtr<FStaticMeshRenderData> RD = MakeUnique<FStaticMeshRenderData>();
			RD->AllocateLODResources(1);

			FStaticMeshLODResources& LOD = RD->LODResources[0];
			LOD.bBuffersInlined = true;
			LOD.bIsOptionalLOD = false;
			LOD.MaxDeviation = 0.0f;
			LOD.bHasDepthOnlyIndices = false;
			LOD.bHasReversedIndices = false;
			LOD.bHasReversedDepthOnlyIndices = false;
			LOD.bHasWireframeIndices = false;

			LOD.VertexBuffers.PositionVertexBuffer.Init(Positions, /*bInNeedsCPUAccess=*/true);

			const uint32 NumTexCoords = bHasUV1 ? 2u : 1u;
			LOD.VertexBuffers.StaticMeshVertexBuffer.SetUseFullPrecisionUVs(true);
			LOD.VertexBuffers.StaticMeshVertexBuffer.SetUseHighPrecisionTangentBasis(false);
			LOD.VertexBuffers.StaticMeshVertexBuffer.Init(Header.VertexCount, NumTexCoords, /*bNeedsCPUAccess=*/true);

			for (uint32 v = 0; v < Header.VertexCount; ++v)
			{
				FVector3f TanX, TanY, TanZ;
				BuildSafeTangentBasis(Normals[v], Tangents[v], TanX, TanY, TanZ);
				LOD.VertexBuffers.StaticMeshVertexBuffer.SetVertexTangents(v, TanX, TanY, TanZ);
				LOD.VertexBuffers.StaticMeshVertexBuffer.SetVertexUV(v, 0, UV0[v]);
				if (bHasUV1)
				{
					LOD.VertexBuffers.StaticMeshVertexBuffer.SetVertexUV(v, 1, UV1[v]);
				}
			}

			if (bHasColors)
			{
				LOD.bHasColorVertexData = true;
				LOD.VertexBuffers.ColorVertexBuffer.InitFromColorArray(Colors.GetData(), Header.VertexCount, sizeof(FColor), /*bNeedsCPUAccess=*/true);
			}
			else
			{
				LOD.bHasColorVertexData = false;
			}

			LOD.IndexBuffer.TrySetAllowCPUAccess(true);
			LOD.IndexBuffer.SetIndices(InIndices, EIndexBufferStride::AutoDetect);

			LOD.Sections = InSections;
			if (!bEnableCollisionAndShadows)
			{
				for (FStaticMeshSection& Sec : LOD.Sections)
				{
					Sec.bEnableCollision = false;
					Sec.bCastShadow = false;
					Sec.bAffectDistanceFieldLighting = false;
				}
			}

			// Critical in UE 5.8 (StaticMesh.cpp:3000): GetFirstValidLODIdx skips any LOD with BuffersSize == 0!
			LOD.BuffersSize =
				static_cast<uint32>(LOD.VertexBuffers.PositionVertexBuffer.GetAllocatedSize()) +
				static_cast<uint32>(LOD.VertexBuffers.StaticMeshVertexBuffer.GetResourceSize()) +
				static_cast<uint32>(LOD.VertexBuffers.ColorVertexBuffer.GetAllocatedSize()) +
				static_cast<uint32>(LOD.IndexBuffer.GetAllocatedSize());
			if (LOD.BuffersSize == 0)
			{
				LOD.BuffersSize = 1;
			}

			LOD.SourceMeshBounds = InBounds;
			RD->Bounds = InBounds;
			RD->NumInlinedLODs = 1;
			RD->CurrentFirstLODIdx = 0;
			RD->ScreenSize[0].Default = 1.0f;
			return RD;
		};

		// Split out-of-bounds coastal backdrop cliffs/trees (properties_stone* / properties_trees*)
		// AND strictly out-of-bounds near/above-water coastal terrain slabs (ground/coral/sand slots
		// outside PlayerBounds_Orig with MaxZ >= -60 cm) into an underwater-toggleable component so
		// floating slabs like L_AfricaReef +Y never poke through near the edge while above-water
		// coastlines and 100% of Chaos BVH collision remain intact.
		bool bDidSplitOobBackdrop = false;
		if (Job.bFilterOobBackdrop && Job.PlayableBounds.IsValid())
		{
			TArray<uint32> MainIndices;
			TArray<uint32> OobIndices;
			MainIndices.Reserve(Indices.Num());

			FStaticMeshSectionArray MainSections;
			FStaticMeshSectionArray OobSections;
			FBox3d MainBox(ForceInit);
			FBox3d OobBox(ForceInit);
			int32 BackdropSlotOobTris = 0;
			int32 GroundSlabOobTris = 0;

			for (const FStaticMeshSection& SrcSec : OriginalSections)
			{
				const bool bIsBackdropSlot =
					Job.BackdropMaterialSlots.IsValidIndex(SrcSec.MaterialIndex)
					&& Job.BackdropMaterialSlots[SrcSec.MaterialIndex];

				const uint32 EndIdx = FMath::Min<uint32>(SrcSec.FirstIndex + SrcSec.NumTriangles * 3u, static_cast<uint32>(Indices.Num()));
				const uint32 MainStart = static_cast<uint32>(MainIndices.Num());
				const uint32 OobStart = static_cast<uint32>(OobIndices.Num());
				uint32 MainTris = 0, OobTris = 0;
				uint32 MainMinV = MAX_uint32, MainMaxV = 0;
				uint32 OobMinV = MAX_uint32, OobMaxV = 0;

				for (uint32 k = SrcSec.FirstIndex; k + 2u < EndIdx; k += 3u)
				{
					const uint32 i0 = Indices[k + 0u];
					const uint32 i1 = Indices[k + 1u];
					const uint32 i2 = Indices[k + 2u];
					bool bSendToOob = false;
					if (i0 < Header.VertexCount && i1 < Header.VertexCount && i2 < Header.VertexCount)
					{
						const FVector3f& P0 = Positions[i0];
						const FVector3f& P1 = Positions[i1];
						const FVector3f& P2 = Positions[i2];
						bSendToOob = SharkMurk::IsOutOfBoundsTerrainBackdropTriangle(
							static_cast<double>(P0.X), static_cast<double>(P0.Y), static_cast<double>(P0.Z),
							static_cast<double>(P1.X), static_cast<double>(P1.Y), static_cast<double>(P1.Z),
							static_cast<double>(P2.X), static_cast<double>(P2.Y), static_cast<double>(P2.Z),
							Job.PlayableBounds,
							bIsBackdropSlot);
					}

					if (bSendToOob)
					{
						OobIndices.Add(i0);
						OobIndices.Add(i1);
						OobIndices.Add(i2);
						OobMinV = FMath::Min(OobMinV, FMath::Min3(i0, i1, i2));
						OobMaxV = FMath::Max(OobMaxV, FMath::Max3(i0, i1, i2));
						OobBox += FVector(Positions[i0]);
						OobBox += FVector(Positions[i1]);
						OobBox += FVector(Positions[i2]);
						++OobTris;
						if (bIsBackdropSlot)
						{
							++BackdropSlotOobTris;
						}
						else
						{
							++GroundSlabOobTris;
						}
					}
					else
					{
						MainIndices.Add(i0);
						MainIndices.Add(i1);
						MainIndices.Add(i2);
						MainMinV = FMath::Min(MainMinV, FMath::Min3(i0, i1, i2));
						MainMaxV = FMath::Max(MainMaxV, FMath::Max3(i0, i1, i2));
						if (i0 < Header.VertexCount) MainBox += FVector(Positions[i0]);
						if (i1 < Header.VertexCount) MainBox += FVector(Positions[i1]);
						if (i2 < Header.VertexCount) MainBox += FVector(Positions[i2]);
						++MainTris;
					}
				}

				if (MainTris > 0)
				{
					FStaticMeshSection MainSec = SrcSec;
					MainSec.FirstIndex = MainStart;
					MainSec.NumTriangles = MainTris;
					MainSec.MinVertexIndex = FMath::Min(MainMinV, Header.VertexCount - 1u);
					MainSec.MaxVertexIndex = FMath::Min(MainMaxV, Header.VertexCount - 1u);
					MainSections.Add(MainSec);
				}
				if (OobTris > 0)
				{
					FStaticMeshSection OobSec = SrcSec;
					OobSec.FirstIndex = OobStart;
					OobSec.NumTriangles = OobTris;
					OobSec.MinVertexIndex = FMath::Min(OobMinV, Header.VertexCount - 1u);
					OobSec.MaxVertexIndex = FMath::Min(OobMaxV, Header.VertexCount - 1u);
					OobSections.Add(OobSec);
				}
			}

			Job.MainTriCount = MainIndices.Num() / 3;
			Job.OobBackdropSlotTris = BackdropSlotOobTris;
			Job.OobGroundSlabTris = GroundSlabOobTris;

			if (OobIndices.Num() >= 3 && MainIndices.Num() >= 3 && OobSections.Num() > 0 && MainSections.Num() > 0)
			{
				const FBoxSphereBounds MainBounds(MainBox.IsValid ? MainBox : VertexBox);
				const FBoxSphereBounds OobBounds(OobBox.IsValid ? OobBox : VertexBox);
				Job.RenderData = BuildRenderData(MainIndices, MainSections, MainBounds, /*bEnableCollisionAndShadows=*/true);
				Job.OobBackdropRenderData = BuildRenderData(OobIndices, OobSections, OobBounds, /*bEnableCollisionAndShadows=*/false);
				Job.OobBackdropTriCount = OobIndices.Num() / 3;
				bDidSplitOobBackdrop = true;
			}
		}

		if (!bDidSplitOobBackdrop)
		{
			Job.MainTriCount = Indices.Num() / 3;
			Job.RenderData = BuildRenderData(Indices, OriginalSections, Bounds, /*bEnableCollisionAndShadows=*/true);
		}

		Job.bSuccess = true;
	}
}

bool FSharkStaticMeshHydrator::HydrateStaticMesh(
	UStaticMesh* StaticMesh,
	const FSharkStaticMeshManifestEntry& Entry,
	const FString& RetailCacheDir,
	const TMap<FName, FBox2D>* MapPlayableBounds)
{
	if (!IsValid(StaticMesh))
	{
		return false;
	}

	TArray<TPair<UStaticMesh*, const FSharkStaticMeshManifestEntry*>> SingleItem;
	SingleItem.Emplace(StaticMesh, &Entry);
	TArray<UStaticMesh*> Succeeded;
	TArray<UStaticMesh*> Failed;
	return HydrateStaticMeshesBatch(SingleItem, RetailCacheDir, Succeeded, Failed, MapPlayableBounds) == 1;
}

int32 FSharkStaticMeshHydrator::HydrateStaticMeshesBatch(
	const TArray<TPair<UStaticMesh*, const FSharkStaticMeshManifestEntry*>>& Items,
	const FString& RetailCacheDir,
	TArray<UStaticMesh*>& OutSucceeded,
	TArray<UStaticMesh*>& OutFailed,
	const TMap<FName, FBox2D>* MapPlayableBounds)
{
	OutSucceeded.Reset();
	OutFailed.Reset();

	if (Items.Num() == 0)
	{
		return 0;
	}

	const double StartTime = FPlatformTime::Seconds();
	PruneStaleOobBackdropMeshes();

	// 1. Pre-capture UObject metadata on GameThread.
	TArray<FSharkStaticMeshJob> Jobs;
	Jobs.SetNum(Items.Num());
	for (int32 i = 0; i < Items.Num(); ++i)
	{
		UStaticMesh* Mesh = Items[i].Key;
		const FSharkStaticMeshManifestEntry* Entry = Items[i].Value;
		if (IsValid(Mesh) && Entry != nullptr)
		{
			Jobs[i].StaticMesh = Mesh;
			Jobs[i].Entry = Entry;
			Jobs[i].FullPath = FPaths::Combine(RetailCacheDir, Entry->CacheRelPath);
			const TArray<FStaticMaterial>& MeshMaterials = Mesh->GetStaticMaterials();
			Jobs[i].MaxMaterialSlot = FMath::Max(0, MeshMaterials.Num() - 1);
			if (const UBodySetup* ExistingBody = Mesh->GetBodySetup())
			{
				Jobs[i].bHasExistingCollisionFlag = true;
				Jobs[i].ExistingCollisionFlag = ExistingBody->CollisionTraceFlag;
			}

			SharkMurk::FPlayableBounds2D ResolvedBounds;
			if (ResolveTerrainPlayableBounds(Entry, MapPlayableBounds, ResolvedBounds))
			{
				const int32 NumSlots = Jobs[i].MaxMaterialSlot + 1;
				Jobs[i].BackdropMaterialSlots.Init(false, NumSlots);
				int32 MatchedSlots = 0;
				for (int32 SlotIdx = 0; SlotIdx < NumSlots; ++SlotIdx)
				{
					bool bMatch = false;
					if (Entry->StaticMaterials.IsValidIndex(SlotIdx) && IsCoastalBackdropMaterialName(Entry->StaticMaterials[SlotIdx]))
					{
						bMatch = true;
					}
					if (!bMatch && MeshMaterials.IsValidIndex(SlotIdx))
					{
						if (IsCoastalBackdropMaterialName(MeshMaterials[SlotIdx].MaterialSlotName.ToString()))
						{
							bMatch = true;
						}
						else if (IsValid(MeshMaterials[SlotIdx].MaterialInterface)
							&& IsCoastalBackdropMaterialName(MeshMaterials[SlotIdx].MaterialInterface->GetName()))
						{
							bMatch = true;
						}
					}
					if (bMatch)
					{
						Jobs[i].BackdropMaterialSlots[SlotIdx] = true;
						++MatchedSlots;
					}
				}
				Jobs[i].MatchedBackdropSlotCount = MatchedSlots;
				Jobs[i].bFilterOobBackdrop = true;
				Jobs[i].PlayableBounds = ResolvedBounds;
			}
		}
	}

	// 2. Parse SRM1 streams, build render buffers, and cook Chaos BVH trimeshes in parallel!
	if (Jobs.Num() == 1)
	{
		if (Jobs[0].StaticMesh && Jobs[0].Entry)
		{
			PrepareStaticMeshJobOnWorker(Jobs[0]);
		}
	}
	else
	{
		ParallelFor(Jobs.Num(), [&Jobs](int32 Idx)
		{
			if (Jobs[Idx].StaticMesh && Jobs[Idx].Entry)
			{
				PrepareStaticMeshJobOnWorker(Jobs[Idx]);
			}
		});
	}

	// 3. Collect succeeded meshes into a set for ONE pass over UStaticMeshComponents.
	TSet<UStaticMesh*> SucceededMeshSet;
	SucceededMeshSet.Reserve(Jobs.Num());
	for (const FSharkStaticMeshJob& Job : Jobs)
	{
		if (Job.bSuccess && Job.RenderData.IsValid() && IsValid(Job.StaticMesh))
		{
			SucceededMeshSet.Add(Job.StaticMesh);
		}
		else if (IsValid(Job.StaticMesh))
		{
			UE_LOG(LogSharkHydrator, Warning, TEXT("StaticMesh hydration failed for '%s': %s"),
				Job.Entry ? *Job.Entry->PackagePath.ToString() : TEXT("?"), *Job.ErrorMsg);
			OutFailed.Add(Job.StaticMesh);
		}
	}

	if (SucceededMeshSet.Num() == 0)
	{
		return 0;
	}

	// 4. Detach render states on affected components & release placeholder GPU resources for ALL meshes in ONE batch!
	TArray<UStaticMeshComponent*> AffectedComponents;
	TArray<FComponentRecreateRenderStateContext> RecreateContexts;
	for (TObjectIterator<UStaticMeshComponent> It; It; ++It)
	{
		UStaticMeshComponent* Comp = *It;
		if (!IsValid(Comp) || Comp->IsTemplate() || !SucceededMeshSet.Contains(Comp->GetStaticMesh()))
		{
			continue;
		}
		if (Comp->IsRegistered() && Comp->IsRenderStateCreated())
		{
			RecreateContexts.Emplace(static_cast<UActorComponent*>(Comp));
		}
		AffectedComponents.Add(Comp);
	}

	for (UStaticMesh* Mesh : SucceededMeshSet)
	{
		Mesh->ReleaseResources();
	}

	// ONE single FlushRenderingCommands() completes all ReleaseResources fences and component detaches!
	FlushRenderingCommands();

	// 5. Commit RenderData + pre-cooked Chaos BVH trimeshes on GameThread.
	OutSucceeded.Reserve(SucceededMeshSet.Num());
	for (FSharkStaticMeshJob& Job : Jobs)
	{
		if (!Job.bSuccess || !Job.RenderData.IsValid() || !IsValid(Job.StaticMesh))
		{
			continue;
		}

		UStaticMesh* StaticMesh = Job.StaticMesh;
		const FSharkStaticMeshManifestEntry& Entry = *Job.Entry;

		// Instant no-op after FlushRenderingCommands(); keeps ReleaseResourcesFence state synchronized.
		StaticMesh->ReleaseResourcesFence.Wait();

#if RHI_RAYTRACING
		if (StaticMesh->bSupportRayTracing)
		{
			Job.RenderData->InitializeRayTracingRepresentationFromRenderingLODs();
		}
#endif

		StaticMesh->bAllowCPUAccess = true;
		StaticMesh->SetRenderData(MoveTemp(Job.RenderData));
		StaticMesh->CalculateExtendedBounds();
		StaticMesh->InitResources();

		if (Job.OobBackdropRenderData.IsValid())
		{
			UStaticMesh* BackdropMesh = NewObject<UStaticMesh>(StaticMesh, NAME_None, RF_Transient);
			if (IsValid(BackdropMesh))
			{
				BackdropMesh->SetStaticMaterials(StaticMesh->GetStaticMaterials());
				BackdropMesh->bAllowCPUAccess = true;
#if RHI_RAYTRACING
				if (BackdropMesh->bSupportRayTracing)
				{
					Job.OobBackdropRenderData->InitializeRayTracingRepresentationFromRenderingLODs();
				}
#endif
				BackdropMesh->SetRenderData(MoveTemp(Job.OobBackdropRenderData));
				BackdropMesh->CalculateExtendedBounds();
				BackdropMesh->InitResources();
				FOobBackdropEntry BackdropEntry;
				BackdropEntry.SourceMesh = StaticMesh;
				BackdropEntry.BackdropMesh = TStrongObjectPtr<UStaticMesh>(BackdropMesh);
				GetOobBackdropMeshMap().Add(FObjectKey(StaticMesh), MoveTemp(BackdropEntry));
				UE_LOG(LogSharkHydrator, Log,
					TEXT("[SharkBoundaryMurk] Split %d OOB coastal tris (backdrop_slot=%d, ground_slab=%d, matched_slots=%d, main_tris=%d) from '%s' (recipe='%s')"),
					Job.OobBackdropTriCount, Job.OobBackdropSlotTris, Job.OobGroundSlabTris,
					Job.MatchedBackdropSlotCount, Job.MainTriCount, *Entry.PackagePath.ToString(), *Entry.Recipe);
			}
		}
		else if (Job.bFilterOobBackdrop)
		{
			UE_LOG(LogSharkHydrator, Log,
				TEXT("[SharkBoundaryMurk] Terrain OOB scan on '%s' (recipe='%s', matched_slots=%d, main_tris=%d): 0 OOB coastal tris to split"),
				*Entry.PackagePath.ToString(), *Entry.Recipe, Job.MatchedBackdropSlotCount, Job.MainTriCount);
		}

		StaticMesh->CreateBodySetup();
		if (UBodySetup* BodySetup = StaticMesh->GetBodySetup())
		{
			if (Entry.bHasCollisionTraceFlag)
			{
				BodySetup->CollisionTraceFlag = Entry.CollisionTraceFlag;
			}
			else if (Job.bComplexCollisionFlag)
			{
				BodySetup->CollisionTraceFlag = CTF_UseComplexAsSimple;
			}

			BodySetup->InvalidatePhysicsData();

			if (Job.RuntimeTriMesh.IsValid() && BodySetup->GetCollisionTraceFlag() != CTF_UseSimpleAsComplex)
			{
				BodySetup->TriMeshGeometries.Reset();
				BodySetup->TriMeshGeometries.Add(MoveTemp(Job.RuntimeTriMesh));
				for (FKConvexElem& Convex : BodySetup->AggGeom.ConvexElems)
				{
					Convex.ComputeChaosConvexIndices();
				}
				BodySetup->bCreatedPhysicsMeshes = true;
			}
			else
			{
				BodySetup->CreatePhysicsMeshes();
			}
		}

		OutSucceeded.Add(StaticMesh);
	}

	// 6. Recreate render states via RAII and refresh bounds, physics, and HISM cluster trees.
	RecreateContexts.Reset();
	for (UStaticMeshComponent* Comp : AffectedComponents)
	{
		if (!IsValid(Comp))
		{
			continue;
		}
		Comp->UpdateBounds();
		if (Comp->IsRegistered())
		{
			Comp->RecreatePhysicsState();
			if (UHierarchicalInstancedStaticMeshComponent* HISM = Cast<UHierarchicalInstancedStaticMeshComponent>(Comp))
			{
				HISM->BuildTreeIfOutdated(/*Async=*/false, /*ForceUpdate=*/true);
			}
			Comp->MarkRenderStateDirty();
			EnsureOobBackdropAttachment(Comp);
		}
	}

	const double ElapsedMs = (FPlatformTime::Seconds() - StartTime) * 1000.0;
	if (Items.Num() > 1)
	{
		UE_LOG(LogSharkHydrator, Log, TEXT("Parallel static mesh batch hydrated %d/%d meshes (incl. Chaos BVH) in %.1f ms"),
			OutSucceeded.Num(), Items.Num(), ElapsedMs);
	}

	return OutSucceeded.Num();
}

int32 FSharkStaticMeshHydrator::RefreshWorldMeshComponents(UWorld* World, const TSet<FName>& HydratedStaticMeshPackages)
{
	if (!IsValid(World) || HydratedStaticMeshPackages.Num() == 0)
	{
		return 0;
	}

	PruneStaleOobBackdropMeshes();

	// Collect matching components first so creating transient SharkOobBackdrop components never mutates GUObjectArray mid-iteration.
	TArray<UStaticMeshComponent*> ComponentsToRefresh;
	for (TObjectIterator<UStaticMeshComponent> It; It; ++It)
	{
		UStaticMeshComponent* Comp = *It;
		if (!IsValid(Comp) || Comp->IsTemplate() || Comp->GetWorld() != World)
		{
			continue;
		}

		UStaticMesh* Mesh = Comp->GetStaticMesh();
		if (!IsValid(Mesh))
		{
			continue;
		}

		const FName PkgName = FSharkHydratorManifest::NormalizePackagePath(Mesh->GetOutermost()->GetName());
		if (!HydratedStaticMeshPackages.Contains(PkgName))
		{
			continue;
		}

		ComponentsToRefresh.Add(Comp);
	}

	int32 RebuiltCount = 0;
	for (UStaticMeshComponent* Comp : ComponentsToRefresh)
	{
		if (!IsValid(Comp))
		{
			continue;
		}

		Comp->UpdateBounds();
		if (Comp->IsRegistered())
		{
			Comp->RecreatePhysicsState();
			if (UHierarchicalInstancedStaticMeshComponent* HISM = Cast<UHierarchicalInstancedStaticMeshComponent>(Comp))
			{
				HISM->BuildTreeIfOutdated(/*Async=*/false, /*ForceUpdate=*/true);
				++RebuiltCount;
			}
			Comp->MarkRenderStateDirty();
			EnsureOobBackdropAttachment(Comp);
		}
	}

	return RebuiltCount;
}

void FSharkStaticMeshHydrator::ClearOobBackdropMeshCache()
{
	GetOobBackdropMeshMap().Reset();
}
