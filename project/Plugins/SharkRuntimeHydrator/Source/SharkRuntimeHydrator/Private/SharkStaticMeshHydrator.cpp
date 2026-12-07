#include "SharkStaticMeshHydrator.h"
#include "SharkHydratorManifest.h"

#include "Chaos/TriangleMeshImplicitObject.h"
#include "Components/HierarchicalInstancedStaticMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "PhysicsEngine/BodySetup.h"
#include "RenderingThread.h"
#include "StaticMeshResources.h"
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
	// In UE 5.8 Shipping (WITH_EDITOR == 0), UBodySetup::CreatePhysicsMeshes() skips RuntimeCookPhysics_Chaos()
	// because UStaticMesh::GetWorld() is null (IsRuntime() returns false in BodySetup.cpp:403-458).
	// Building FTriangleMeshImplicitObject directly matches UStaticMesh::GetPhysicsTriMeshData (bFlipNormals=true)
	// and Chaos::Cooking::BuildSingleTrimesh (ChaosCooking.cpp:41-163) + FinishCreatingPhysicsMeshes_Chaos (BodySetup.cpp:661-684).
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
}

bool FSharkStaticMeshHydrator::HydrateStaticMesh(UStaticMesh* StaticMesh, const FSharkStaticMeshManifestEntry& Entry, const FString& RetailCacheDir)
{
	if (!IsValid(StaticMesh))
	{
		return false;
	}

	const FString FullPath = FPaths::Combine(RetailCacheDir, Entry.CacheRelPath);
	TArray<uint8> FileBytes;
	if (!FFileHelper::LoadFileToArray(FileBytes, *FullPath))
	{
		UE_LOG(LogSharkHydrator, Warning, TEXT("Missing cached .srmesh '%s' for '%s'"), *FullPath, *Entry.PackagePath.ToString());
		return false;
	}

	FBinaryReader Reader(FileBytes.GetData(), FileBytes.Num());
	FSrm1Header Header;
	if (!Reader.Read(Header))
	{
		UE_LOG(LogSharkHydrator, Error, TEXT("Truncated SRM1 header in '%s'"), *FullPath);
		return false;
	}

	constexpr uint32 SRM1_MAGIC = 0x314D5253u; // "SRM1" LE
	if (Header.Magic != SRM1_MAGIC || Header.Version != 1u)
	{
		UE_LOG(LogSharkHydrator, Error, TEXT("Invalid SRM1 magic/version (0x%08X v%u) in '%s'"), Header.Magic, Header.Version, *FullPath);
		return false;
	}

	if (Header.VertexCount == 0 || Header.IndexCount == 0 || Header.SectionCount == 0 || (Header.IndexCount % 3u) != 0)
	{
		UE_LOG(LogSharkHydrator, Error, TEXT("Invalid SRM1 counts (V=%u I=%u S=%u) in '%s'"),
			Header.VertexCount, Header.IndexCount, Header.SectionCount, *FullPath);
		return false;
	}

	const bool bHasUV1 = (Header.Flags & 1u) != 0;
	const bool bHasColors = (Header.Flags & 2u) != 0;
	const bool bComplexCollisionFlag = (Header.Flags & 4u) != 0;

	TArray<FSrm1Section> Sections;
	Sections.SetNumUninitialized(static_cast<int32>(Header.SectionCount));
	if (!Reader.ReadBytes(Sections.GetData(), static_cast<int64>(Header.SectionCount) * sizeof(FSrm1Section)))
	{
		UE_LOG(LogSharkHydrator, Error, TEXT("Truncated SRM1 sections in '%s'"), *FullPath);
		return false;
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
		UE_LOG(LogSharkHydrator, Error, TEXT("Truncated SRM1 vertex/index streams in '%s'"), *FullPath);
		return false;
	}

	// Compute exact bounding box from vertices (fallback/validation against header bounds).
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

	// Detach render states of any components currently referencing this UStaticMesh.
	{
		FStaticMeshComponentRecreateRenderStateContext RecreateContext(StaticMesh, /*InUnbuildLighting=*/false, /*InRefreshBounds=*/true);

		StaticMesh->ReleaseResources();
		StaticMesh->ReleaseResourcesFence.Wait();

		TUniquePtr<FStaticMeshRenderData> RenderData = MakeUnique<FStaticMeshRenderData>();
		RenderData->AllocateLODResources(1);

		FStaticMeshLODResources& LOD = RenderData->LODResources[0];
		LOD.bBuffersInlined = true;
		LOD.bIsOptionalLOD = false;
		LOD.MaxDeviation = 0.0f;
		LOD.bHasDepthOnlyIndices = false;
		LOD.bHasReversedIndices = false;
		LOD.bHasReversedDepthOnlyIndices = false;
		LOD.bHasWireframeIndices = false;

		// 1. Position buffer
		LOD.VertexBuffers.PositionVertexBuffer.Init(Positions, /*bInNeedsCPUAccess=*/true);

		// 2. Tangents + UV buffer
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

		// 3. Optional Color buffer
		if (bHasColors)
		{
			LOD.bHasColorVertexData = true;
			LOD.VertexBuffers.ColorVertexBuffer.InitFromColorArray(Colors.GetData(), Header.VertexCount, sizeof(FColor), /*bNeedsCPUAccess=*/true);
		}
		else
		{
			LOD.bHasColorVertexData = false;
		}

		// 4. Index buffer (CPU access required in Shipping for GetPhysicsTriMeshDataCheckComplex)
		LOD.IndexBuffer.TrySetAllowCPUAccess(true);
		LOD.IndexBuffer.SetIndices(Indices, EIndexBufferStride::AutoDetect);

		// 5. Sections
		const int32 MaxMaterialSlot = FMath::Max(0, StaticMesh->GetStaticMaterials().Num() - 1);
		LOD.Sections.Reset(Sections.Num());
		for (const FSrm1Section& SrcSec : Sections)
		{
			if (SrcSec.NumTriangles == 0 || SrcSec.FirstIndex + SrcSec.NumTriangles * 3u > Header.IndexCount)
			{
				continue;
			}
			FStaticMeshSection& DstSec = LOD.Sections.AddDefaulted_GetRef();
			DstSec.MaterialIndex = FMath::Clamp<int32>(static_cast<int32>(SrcSec.MaterialIndex), 0, MaxMaterialSlot);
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

		if (LOD.Sections.Num() == 0)
		{
			FStaticMeshSection& DstSec = LOD.Sections.AddDefaulted_GetRef();
			DstSec.MaterialIndex = 0;
			DstSec.FirstIndex = 0;
			DstSec.NumTriangles = Header.IndexCount / 3u;
			DstSec.MinVertexIndex = 0;
			DstSec.MaxVertexIndex = Header.VertexCount - 1u;
			DstSec.bEnableCollision = true;
			DstSec.bCastShadow = true;
			DstSec.bVisibleInRayTracing = true;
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

		LOD.SourceMeshBounds = Bounds;
		RenderData->Bounds = Bounds;
		RenderData->NumInlinedLODs = 1;
		RenderData->CurrentFirstLODIdx = 0;
		RenderData->ScreenSize[0].Default = 1.0f;

#if RHI_RAYTRACING
		if (StaticMesh->bSupportRayTracing)
		{
			RenderData->InitializeRayTracingRepresentationFromRenderingLODs();
		}
#endif

		// Mandatory in Shipping for complex trimesh collision generation (StaticMesh.cpp:9274).
		StaticMesh->bAllowCPUAccess = true;
		StaticMesh->SetRenderData(MoveTemp(RenderData));
		StaticMesh->CalculateExtendedBounds();
		StaticMesh->InitResources();

		// Rebuild BodySetup collision from our hydrated geometry (Shipping-safe synchronous Chaos trimesh).
		StaticMesh->CreateBodySetup();
		if (UBodySetup* BodySetup = StaticMesh->GetBodySetup())
		{
			if (Entry.bHasCollisionTraceFlag)
			{
				BodySetup->CollisionTraceFlag = Entry.CollisionTraceFlag;
			}
			else if (bComplexCollisionFlag)
			{
				BodySetup->CollisionTraceFlag = CTF_UseComplexAsSimple;
			}

			BodySetup->InvalidatePhysicsData();

			const bool bWantsComplexTriMesh = (BodySetup->GetCollisionTraceFlag() != CTF_UseSimpleAsComplex);
			Chaos::FTriangleMeshImplicitObjectPtr RuntimeTriMesh;
			if (bWantsComplexTriMesh && StaticMesh->GetRenderData() && StaticMesh->GetRenderData()->LODResources.Num() > 0)
			{
				RuntimeTriMesh = BuildRuntimeChaosTriMesh(
					Positions,
					Indices,
					StaticMesh->GetRenderData()->LODResources[0].Sections);
			}

			if (RuntimeTriMesh.IsValid())
			{
				BodySetup->TriMeshGeometries.Reset();
				BodySetup->TriMeshGeometries.Add(MoveTemp(RuntimeTriMesh));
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
	}

	// Refresh bounds, physics state, and HISM cluster trees on any already-instantiated components.
	for (TObjectIterator<UStaticMeshComponent> It; It; ++It)
	{
		UStaticMeshComponent* Comp = *It;
		if (!IsValid(Comp) || Comp->IsTemplate() || Comp->GetStaticMesh() != StaticMesh)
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
		}
	}

	return true;
}

int32 FSharkStaticMeshHydrator::RefreshWorldMeshComponents(UWorld* World, const TSet<FName>& HydratedStaticMeshPackages)
{
	if (!IsValid(World) || HydratedStaticMeshPackages.Num() == 0)
	{
		return 0;
	}

	int32 RebuiltCount = 0;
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
		}
	}

	return RebuiltCount;
}
