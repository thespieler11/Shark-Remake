#include "SharkSkeletalMeshHydrator.h"

#include "Animation/AnimInstance.h"
#include "Animation/MorphTarget.h"
#include "Async/ParallelFor.h"
#include "ComponentRecreateRenderStateContext.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/SkinnedMeshComponent.h"
#include "Engine/SkeletalMesh.h"
#include "HAL/PlatformTime.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Rendering/MorphTargetVertexInfoBuffers.h"
#include "Rendering/MultiSizeIndexContainer.h"
#include "Rendering/SkeletalMeshLODRenderData.h"
#include "Rendering/SkeletalMeshRenderData.h"
#include "Rendering/SkinWeightVertexBuffer.h"
#include "RenderingThread.h"
#include "RHI.h"
#include "UObject/UObjectIterator.h"

namespace
{
	struct FSkelBinaryReader
	{
		const uint8* Base = nullptr;
		int64 Size = 0;
		int64 Offset = 0;

		FSkelBinaryReader(const uint8* InBase, int64 InSize)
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

		bool ReadUtf8StringU16(FString& OutStr)
		{
			uint16 Len = 0;
			if (!Read(Len) || !CanRead(Len))
			{
				return false;
			}
			if (Len == 0)
			{
				OutStr.Reset();
				return true;
			}
			FUTF8ToTCHAR Converter(reinterpret_cast<const ANSICHAR*>(Base + Offset), static_cast<int32>(Len));
			OutStr = FString(Converter.Length(), Converter.Get());
			Offset += Len;
			return true;
		}
	};

	struct FSrs1Header
	{
		uint32 Magic = 0;
		uint32 Version = 0;
		uint32 Flags = 0;
		uint32 VertexCount = 0;
		uint32 IndexCount = 0;
		uint32 SectionCount = 0;
		uint32 BoneCount = 0;
		uint32 MorphCount = 0;
		float BoundsMin[3] = { 0.0f, 0.0f, 0.0f };
		float BoundsMax[3] = { 0.0f, 0.0f, 0.0f };
	};
	static_assert(sizeof(FSrs1Header) == 56, "SRS1 header must be 56 bytes per CONTRACT.json");

	struct FSrs1Section
	{
		uint32 MaterialIndex = 0;
		uint32 FirstIndex = 0;
		uint32 NumTriangles = 0;
		uint32 BaseVertexIndex = 0;
		uint32 NumVertices = 0;
	};
	static_assert(sizeof(FSrs1Section) == 20, "SRS1 section must be 20 bytes per CONTRACT.json");

	struct FSrs1MorphDeltaDisk
	{
		uint32 VertIdx = 0;
		float DPos[3] = { 0.0f, 0.0f, 0.0f };
		float DNorm[3] = { 0.0f, 0.0f, 0.0f };
	};
	static_assert(sizeof(FSrs1MorphDeltaDisk) == 28, "SRS1 morph delta must be 28 bytes per CONTRACT.json");

	struct FSrs1MorphTarget
	{
		FString Name;
		TArray<FSrs1MorphDeltaDisk> Deltas;
	};

	FORCEINLINE void BuildSafeSkelTangentBasis(const FVector3f& InNormal, const FVector4f& InTangent, FVector3f& OutX, FVector3f& OutY, FVector3f& OutZ)
	{
		OutZ = InNormal.GetSafeNormal();
		if (OutZ.IsNearlyZero())
		{
			OutZ = FVector3f(0.0f, 0.0f, 1.0f);
		}

		FVector3f T(InTangent.X, InTangent.Y, InTangent.Z);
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

	struct FSharkSkelMeshJob
	{
		USkeletalMesh* SkelMesh = nullptr;
		const FSharkSkeletalMeshManifestEntry* Entry = nullptr;
		FString FullPath;

		// Pre-captured on GameThread so worker threads never read UObject state.
		TArray<FName> RefBoneNames;
		int32 MaxMaterialSlot = 0;

		// Parsed off-thread in ParallelFor.
		uint32 VertexCount = 0;
		uint32 IndexCount = 0;
		TArray<FSrs1Section> Sections;
		TArray<FVector3f> Positions;
		TArray<FVector3f> TanX;
		TArray<FVector3f> TanY;
		TArray<FVector3f> TanZ;
		TArray<FVector2f> UV0;
		TArray<FSkinWeightInfo> SkinWeights;
		TArray<uint32> Indices;
		TArray<FSrs1MorphTarget> Morphs;
		FBoxSphereBounds Bounds;
		bool bSuccess = false;
		FString ErrorMsg;
	};

	void PrepareSkelMeshJobOnWorker(FSharkSkelMeshJob& Job)
	{
		TArray<uint8> FileBytes;
		if (!FFileHelper::LoadFileToArray(FileBytes, *Job.FullPath))
		{
			Job.ErrorMsg = FString::Printf(TEXT("Missing cached .srskel '%s'"), *Job.FullPath);
			return;
		}

		FSkelBinaryReader Reader(FileBytes.GetData(), FileBytes.Num());
		FSrs1Header Header;
		if (!Reader.Read(Header))
		{
			Job.ErrorMsg = FString::Printf(TEXT("Truncated SRS1 header in '%s'"), *Job.FullPath);
			return;
		}

		constexpr uint32 SRS1_MAGIC = 0x31535253u; // "SRS1" LE
		if (Header.Magic != SRS1_MAGIC || Header.Version != 1u)
		{
			Job.ErrorMsg = FString::Printf(TEXT("Invalid SRS1 magic/version (0x%08X v%u) in '%s'"), Header.Magic, Header.Version, *Job.FullPath);
			return;
		}

		if (Header.VertexCount == 0 || Header.IndexCount == 0 || Header.SectionCount == 0 || (Header.IndexCount % 3u) != 0)
		{
			Job.ErrorMsg = FString::Printf(TEXT("Invalid SRS1 counts (V=%u I=%u S=%u) in '%s'"),
				Header.VertexCount, Header.IndexCount, Header.SectionCount, *Job.FullPath);
			return;
		}

		// 1. Remap bone name table against pre-captured RefBoneNames snapshot.
		const int32 NumRefBones = FMath::Max(1, Job.RefBoneNames.Num());
		TArray<FBoneIndexType> FileBoneToRefBone;
		FileBoneToRefBone.SetNumUninitialized(static_cast<int32>(FMath::Max(1u, Header.BoneCount)));
		for (uint32 b = 0; b < Header.BoneCount; ++b)
		{
			FString BoneNameStr;
			if (!Reader.ReadUtf8StringU16(BoneNameStr))
			{
				Job.ErrorMsg = FString::Printf(TEXT("Truncated SRS1 bone table in '%s'"), *Job.FullPath);
				return;
			}
			const FName BoneFName(*BoneNameStr);
			int32 RefIdx = Job.RefBoneNames.IndexOfByKey(BoneFName);
			if (RefIdx == INDEX_NONE)
			{
				for (int32 r = 0; r < Job.RefBoneNames.Num(); ++r)
				{
					if (Job.RefBoneNames[r].ToString().Equals(BoneNameStr, ESearchCase::IgnoreCase))
					{
						RefIdx = r;
						break;
					}
				}
			}
			if (RefIdx == INDEX_NONE)
			{
				RefIdx = 0;
			}
			FileBoneToRefBone[b] = static_cast<FBoneIndexType>(FMath::Clamp(RefIdx, 0, NumRefBones - 1));
		}
		if (Header.BoneCount == 0)
		{
			FileBoneToRefBone[0] = 0;
		}

		// 2. Read sections.
		Job.Sections.SetNumUninitialized(static_cast<int32>(Header.SectionCount));
		if (!Reader.ReadBytes(Job.Sections.GetData(), static_cast<int64>(Header.SectionCount) * sizeof(FSrs1Section)))
		{
			Job.ErrorMsg = FString::Printf(TEXT("Truncated SRS1 sections in '%s'"), *Job.FullPath);
			return;
		}

		// 3. Read SoA vertex streams + skin weights + indices.
		TArray<FVector3f> Normals;
		TArray<FVector4f> Tangents;
		TArray<uint8> RawBoneIndices;
		TArray<uint8> RawBoneWeights;

		Job.Positions.SetNumUninitialized(static_cast<int32>(Header.VertexCount));
		Normals.SetNumUninitialized(static_cast<int32>(Header.VertexCount));
		Tangents.SetNumUninitialized(static_cast<int32>(Header.VertexCount));
		Job.UV0.SetNumUninitialized(static_cast<int32>(Header.VertexCount));
		RawBoneIndices.SetNumUninitialized(static_cast<int32>(Header.VertexCount * 4u));
		RawBoneWeights.SetNumUninitialized(static_cast<int32>(Header.VertexCount * 4u));
		Job.Indices.SetNumUninitialized(static_cast<int32>(Header.IndexCount));

		const bool bStreamsOk =
			Reader.ReadBytes(Job.Positions.GetData(), static_cast<int64>(Header.VertexCount) * sizeof(FVector3f)) &&
			Reader.ReadBytes(Normals.GetData(), static_cast<int64>(Header.VertexCount) * sizeof(FVector3f)) &&
			Reader.ReadBytes(Tangents.GetData(), static_cast<int64>(Header.VertexCount) * sizeof(FVector4f)) &&
			Reader.ReadBytes(Job.UV0.GetData(), static_cast<int64>(Header.VertexCount) * sizeof(FVector2f)) &&
			Reader.ReadBytes(RawBoneIndices.GetData(), static_cast<int64>(Header.VertexCount) * 4) &&
			Reader.ReadBytes(RawBoneWeights.GetData(), static_cast<int64>(Header.VertexCount) * 4) &&
			Reader.ReadBytes(Job.Indices.GetData(), static_cast<int64>(Header.IndexCount) * sizeof(uint32));

		if (!bStreamsOk)
		{
			Job.ErrorMsg = FString::Printf(TEXT("Truncated SRS1 vertex/skin/index streams in '%s'"), *Job.FullPath);
			return;
		}

		// 4. Optional morph target block.
		if (Header.MorphCount > 0)
		{
			Job.Morphs.Reserve(static_cast<int32>(Header.MorphCount));
			for (uint32 m = 0; m < Header.MorphCount; ++m)
			{
				FSrs1MorphTarget Morph;
				uint32 DeltaCount = 0;
				if (!Reader.ReadUtf8StringU16(Morph.Name) || !Reader.Read(DeltaCount))
				{
					break;
				}
				Morph.Deltas.SetNumUninitialized(static_cast<int32>(DeltaCount));
				if (!Reader.ReadBytes(Morph.Deltas.GetData(), static_cast<int64>(DeltaCount) * sizeof(FSrs1MorphDeltaDisk)))
				{
					break;
				}
				if (!Morph.Name.IsEmpty() && DeltaCount > 0)
				{
					Job.Morphs.Add(MoveTemp(Morph));
				}
			}
		}

		// 5. Pre-compute bounds, orthonormal tangent basis, and 8->16-bit expanded skin weights off-thread.
		FBox3d VertexBox(ForceInit);
		Job.TanX.SetNumUninitialized(static_cast<int32>(Header.VertexCount));
		Job.TanY.SetNumUninitialized(static_cast<int32>(Header.VertexCount));
		Job.TanZ.SetNumUninitialized(static_cast<int32>(Header.VertexCount));
		Job.SkinWeights.SetNumZeroed(static_cast<int32>(Header.VertexCount));
		const int32 FileBoneMapCount = FileBoneToRefBone.Num();

		for (uint32 v = 0; v < Header.VertexCount; ++v)
		{
			VertexBox += FVector(Job.Positions[v]);
			BuildSafeSkelTangentBasis(Normals[v], Tangents[v], Job.TanX[v], Job.TanY[v], Job.TanZ[v]);

			// UE 5.8 (SkinWeightVertexBuffer.cpp:595): when !Use16BitBoneWeight(), SetBoneWeight stores (uint8)(BoneWeight >> 8).
			FSkinWeightInfo& Info = Job.SkinWeights[v];
			uint32 SumWeights = 0;
			for (uint32 k = 0; k < 4u; ++k)
			{
				const uint8 FileBoneIdx = RawBoneIndices[v * 4u + k];
				const uint8 Weight8 = RawBoneWeights[v * 4u + k];
				const FBoneIndexType RefBoneIdx = (FileBoneIdx < FileBoneMapCount) ? FileBoneToRefBone[FileBoneIdx] : 0;

				Info.InfluenceBones[k] = RefBoneIdx;
				Info.InfluenceWeights[k] = static_cast<uint16>((static_cast<uint16>(Weight8) << 8) | static_cast<uint16>(Weight8));
				SumWeights += Weight8;
			}
			if (SumWeights == 0)
			{
				Info.InfluenceBones[0] = 0;
				Info.InfluenceWeights[0] = 0xFFFFu;
			}
		}

		// Include all morph target deformed vertex positions so morph-animated meshes
		// (e.g. SK_Cessna banner wave / propeller, biting shark jaws, octopus) are never frustum-culled.
		for (const FSrs1MorphTarget& Morph : Job.Morphs)
		{
			for (const FSrs1MorphDeltaDisk& D : Morph.Deltas)
			{
				if (D.VertIdx < Header.VertexCount)
				{
					const FVector3f Deformed = Job.Positions[D.VertIdx] + FVector3f(D.DPos[0], D.DPos[1], D.DPos[2]);
					VertexBox += FVector(Deformed);
				}
			}
		}

		const FVector HeaderMin(Header.BoundsMin[0], Header.BoundsMin[1], Header.BoundsMin[2]);
		const FVector HeaderMax(Header.BoundsMax[0], Header.BoundsMax[1], Header.BoundsMax[2]);
		if (HeaderMax.X >= HeaderMin.X && HeaderMax.Y >= HeaderMin.Y && HeaderMax.Z >= HeaderMin.Z)
		{
			VertexBox += HeaderMin;
			VertexBox += HeaderMax;
		}

		if (!VertexBox.IsValid)
		{
			VertexBox = FBox3d(HeaderMin, HeaderMax);
		}

		Job.Bounds = FBoxSphereBounds(VertexBox);
		Job.VertexCount = Header.VertexCount;
		Job.IndexCount = Header.IndexCount;
		Job.bSuccess = true;
	}
}

bool FSharkSkeletalMeshHydrator::HydrateSkeletalMesh(USkeletalMesh* SkelMesh, const FSharkSkeletalMeshManifestEntry& Entry, const FString& RetailCacheDir)
{
	if (!IsValid(SkelMesh))
	{
		return false;
	}

	TArray<TPair<USkeletalMesh*, const FSharkSkeletalMeshManifestEntry*>> SingleItem;
	SingleItem.Emplace(SkelMesh, &Entry);
	TArray<USkeletalMesh*> Succeeded;
	TArray<USkeletalMesh*> Failed;
	return HydrateSkeletalMeshesBatch(SingleItem, RetailCacheDir, Succeeded, Failed) == 1;
}

int32 FSharkSkeletalMeshHydrator::HydrateSkeletalMeshesBatch(
	const TArray<TPair<USkeletalMesh*, const FSharkSkeletalMeshManifestEntry*>>& Items,
	const FString& RetailCacheDir,
	TArray<USkeletalMesh*>& OutSucceeded,
	TArray<USkeletalMesh*>& OutFailed)
{
	OutSucceeded.Reset();
	OutFailed.Reset();

	if (Items.Num() == 0)
	{
		return 0;
	}

	const double StartTime = FPlatformTime::Seconds();

	// 1. Pre-capture RefSkeleton bone names & material counts on GameThread.
	TArray<FSharkSkelMeshJob> Jobs;
	Jobs.SetNum(Items.Num());
	for (int32 i = 0; i < Items.Num(); ++i)
	{
		USkeletalMesh* SkelMesh = Items[i].Key;
		const FSharkSkeletalMeshManifestEntry* Entry = Items[i].Value;
		if (!IsValid(SkelMesh) || Entry == nullptr)
		{
			continue;
		}
		FSkeletalMeshRenderData* RenderData = SkelMesh->GetResourceForRendering();
		if (!RenderData || RenderData->LODRenderData.Num() == 0)
		{
			UE_LOG(LogSharkHydrator, Error, TEXT("USkeletalMesh '%s' has no cooked LOD0 placeholder render data"), *Entry->PackagePath.ToString());
			OutFailed.Add(SkelMesh);
			continue;
		}

		Jobs[i].SkelMesh = SkelMesh;
		Jobs[i].Entry = Entry;
		Jobs[i].FullPath = FPaths::Combine(RetailCacheDir, Entry->CacheRelPath);
		Jobs[i].MaxMaterialSlot = FMath::Max(0, SkelMesh->GetMaterials().Num() - 1);

		const FReferenceSkeleton& RefSkeleton = SkelMesh->GetRefSkeleton();
		const int32 NumRefBones = RefSkeleton.GetNum();
		Jobs[i].RefBoneNames.Reserve(NumRefBones);
		for (int32 r = 0; r < NumRefBones; ++r)
		{
			Jobs[i].RefBoneNames.Add(RefSkeleton.GetBoneName(r));
		}
	}

	// 2. Parse SRS1 streams, remap bones, and compute tangents + skin weights in parallel!
	if (Jobs.Num() == 1)
	{
		if (Jobs[0].SkelMesh && Jobs[0].Entry)
		{
			PrepareSkelMeshJobOnWorker(Jobs[0]);
		}
	}
	else
	{
		ParallelFor(Jobs.Num(), [&Jobs](int32 Idx)
		{
			if (Jobs[Idx].SkelMesh && Jobs[Idx].Entry)
			{
				PrepareSkelMeshJobOnWorker(Jobs[Idx]);
			}
		});
	}

	// 3. Collect succeeded skeletal meshes.
	TSet<USkeletalMesh*> SucceededSkelSet;
	SucceededSkelSet.Reserve(Jobs.Num());
	for (const FSharkSkelMeshJob& Job : Jobs)
	{
		if (Job.bSuccess && IsValid(Job.SkelMesh))
		{
			SucceededSkelSet.Add(Job.SkelMesh);
		}
		else if (IsValid(Job.SkelMesh))
		{
			UE_LOG(LogSharkHydrator, Warning, TEXT("SkeletalMesh hydration failed for '%s': %s"),
				Job.Entry ? *Job.Entry->PackagePath.ToString() : TEXT("?"), *Job.ErrorMsg);
			OutFailed.Add(Job.SkelMesh);
		}
	}

	if (SucceededSkelSet.Num() == 0)
	{
		return 0;
	}

	// 4. ONE pass over live USkinnedMeshComponents + batched ReleaseResources() + ONE FlushRenderingCommands()!
	TArray<USkinnedMeshComponent*> AffectedComponents;
	TArray<FComponentRecreateRenderStateContext> RecreateContexts;
	for (TObjectIterator<USkinnedMeshComponent> It; It; ++It)
	{
		USkinnedMeshComponent* Comp = *It;
		USkeletalMesh* CompSkel = Cast<USkeletalMesh>(Comp ? Comp->GetSkinnedAsset() : nullptr);
		if (!IsValid(Comp) || Comp->IsTemplate() || !CompSkel || !SucceededSkelSet.Contains(CompSkel))
		{
			continue;
		}
		if (Comp->IsRegistered() && Comp->IsRenderStateCreated())
		{
			RecreateContexts.Emplace(static_cast<UActorComponent*>(Comp));
		}
		AffectedComponents.Add(Comp);
	}

	for (USkeletalMesh* SkelMesh : SucceededSkelSet)
	{
		SkelMesh->ReleaseResources();
	}

	FlushRenderingCommands();

	// 5. Commit LOD0 buffers, morph targets, and GPU InitResources on GameThread.
	OutSucceeded.Reserve(SucceededSkelSet.Num());
	for (FSharkSkelMeshJob& Job : Jobs)
	{
		if (!Job.bSuccess || !IsValid(Job.SkelMesh))
		{
			continue;
		}

		USkeletalMesh* SkelMesh = Job.SkelMesh;
		SkelMesh->ReleaseResourcesFence.Wait();

		FSkeletalMeshRenderData* RenderData = SkelMesh->GetResourceForRendering();
		if (!RenderData || RenderData->LODRenderData.Num() == 0)
		{
			OutFailed.Add(SkelMesh);
			continue;
		}

		while (RenderData->LODRenderData.Num() > 1)
		{
			RenderData->LODRenderData.RemoveAt(RenderData->LODRenderData.Num() - 1);
		}

		FSkeletalMeshLODRenderData& LOD = RenderData->LODRenderData[0];

		const int32 NumRefBones = FMath::Max(1, Job.RefBoneNames.Num());
		const bool bUse16BitBoneIndex = (NumRefBones > 255);
		TArray<FBoneIndexType> IdentityBoneMap;
		IdentityBoneMap.SetNumUninitialized(NumRefBones);
		for (int32 b = 0; b < NumRefBones; ++b)
		{
			IdentityBoneMap[b] = static_cast<FBoneIndexType>(b);
		}

		LOD.RenderSections.Reset(Job.Sections.Num());
		for (const FSrs1Section& SrcSec : Job.Sections)
		{
			if (SrcSec.NumTriangles == 0 || SrcSec.FirstIndex + SrcSec.NumTriangles * 3u > Job.IndexCount)
			{
				continue;
			}
			FSkelMeshRenderSection& DstSec = LOD.RenderSections.AddDefaulted_GetRef();
			DstSec.MaterialIndex = static_cast<uint16>(FMath::Clamp<int32>(static_cast<int32>(SrcSec.MaterialIndex), 0, Job.MaxMaterialSlot));
			DstSec.BaseIndex = SrcSec.FirstIndex;
			DstSec.NumTriangles = SrcSec.NumTriangles;
			DstSec.BaseVertexIndex = FMath::Min(SrcSec.BaseVertexIndex, Job.VertexCount - 1u);
			DstSec.NumVertices = FMath::Min(SrcSec.NumVertices, Job.VertexCount - DstSec.BaseVertexIndex);
			DstSec.BoneMap = IdentityBoneMap;
			DstSec.MaxBoneInfluences = 4;
			DstSec.bCastShadow = true;
			DstSec.bVisibleInRayTracing = true;
			DstSec.bDisabled = false;
			DstSec.bRecomputeTangent = false;
			DstSec.bUnifiedBoneMap = false;
		}

		if (LOD.RenderSections.Num() == 0)
		{
			FSkelMeshRenderSection& DstSec = LOD.RenderSections.AddDefaulted_GetRef();
			DstSec.MaterialIndex = 0;
			DstSec.BaseIndex = 0;
			DstSec.NumTriangles = Job.IndexCount / 3u;
			DstSec.BaseVertexIndex = 0;
			DstSec.NumVertices = Job.VertexCount;
			DstSec.BoneMap = IdentityBoneMap;
			DstSec.MaxBoneInfluences = 4;
			DstSec.bCastShadow = true;
			DstSec.bVisibleInRayTracing = true;
			DstSec.bDisabled = false;
		}

		LOD.StaticVertexBuffers.PositionVertexBuffer.CleanUp();
		LOD.StaticVertexBuffers.PositionVertexBuffer.Init(Job.Positions, /*bInNeedsCPUAccess=*/true);

		LOD.StaticVertexBuffers.StaticMeshVertexBuffer.CleanUp();
		LOD.StaticVertexBuffers.StaticMeshVertexBuffer.SetUseFullPrecisionUVs(true);
		LOD.StaticVertexBuffers.StaticMeshVertexBuffer.SetUseHighPrecisionTangentBasis(false);
		LOD.StaticVertexBuffers.StaticMeshVertexBuffer.Init(Job.VertexCount, 1u, /*bNeedsCPUAccess=*/true);

		for (uint32 v = 0; v < Job.VertexCount; ++v)
		{
			LOD.StaticVertexBuffers.StaticMeshVertexBuffer.SetVertexTangents(v, Job.TanX[v], Job.TanY[v], Job.TanZ[v]);
			LOD.StaticVertexBuffers.StaticMeshVertexBuffer.SetVertexUV(v, 0, Job.UV0[v]);
		}

		// Keep ColorVertexBuffer vertex count in sync with hydrated vertices (stripped placeholders only have stub_verts).
		LOD.StaticVertexBuffers.ColorVertexBuffer.CleanUp();
		if (SkelMesh->GetHasVertexColors())
		{
			LOD.StaticVertexBuffers.ColorVertexBuffer.InitFromSingleColor(FColor::White, Job.VertexCount);
		}

		LOD.SkinWeightVertexBuffer.CleanUp();
		LOD.SkinWeightVertexBuffer.SetNeedsCPUAccess(true);
		LOD.SkinWeightVertexBuffer.SetMaxBoneInfluences(4);
		LOD.SkinWeightVertexBuffer.SetUse16BitBoneIndex(bUse16BitBoneIndex);
		LOD.SkinWeightVertexBuffer.SetUse16BitBoneWeight(false);
		LOD.SkinWeightVertexBuffer = Job.SkinWeights;
		LOD.SkinWeightProfilesData.Init(&LOD.SkinWeightVertexBuffer);

		const uint8 IndexDataTypeSize = (Job.VertexCount > MAX_uint16) ? sizeof(uint32) : sizeof(uint16);
		LOD.MultiSizeIndexContainer.RebuildIndexBuffer(IndexDataTypeSize, Job.Indices);

		LOD.ActiveBoneIndices = IdentityBoneMap;
		LOD.RequiredBones = IdentityBoneMap;
		LOD.bStreamedDataInlined = true;
		LOD.bIsLODOptional = false;

		const uint32 IndexBytes = LOD.MultiSizeIndexContainer.IsIndexBufferValid()
			? static_cast<uint32>(LOD.MultiSizeIndexContainer.GetIndexBuffer()->GetResourceDataSize())
			: 0u;
		LOD.BuffersSize =
			IndexBytes +
			LOD.StaticVertexBuffers.PositionVertexBuffer.GetStride() * LOD.StaticVertexBuffers.PositionVertexBuffer.GetNumVertices() +
			LOD.StaticVertexBuffers.StaticMeshVertexBuffer.GetResourceSize() +
			LOD.StaticVertexBuffers.ColorVertexBuffer.GetAllocatedSize() +
			LOD.SkinWeightVertexBuffer.GetVertexDataSize();
		if (LOD.BuffersSize == 0)
		{
			LOD.BuffersSize = 1;
		}

		RenderData->NumInlinedLODs = 1;
		RenderData->NumNonOptionalLODs = 1;
		RenderData->CurrentFirstLODIdx = 0;
		RenderData->PendingFirstLODIdx = 0;

		if (Job.Morphs.Num() > 0)
		{
			SkelMesh->UnregisterAllMorphTarget();

			TArray<int32> AllSectionIndices;
			for (int32 s = 0; s < LOD.RenderSections.Num(); ++s)
			{
				AllSectionIndices.Add(s);
			}

			for (const FSrs1MorphTarget& SrcMorph : Job.Morphs)
			{
				const FName MorphFName(*SrcMorph.Name);
				UMorphTarget* MorphObj = FindObject<UMorphTarget>(SkelMesh, *SrcMorph.Name);
				if (!MorphObj)
				{
					MorphObj = NewObject<UMorphTarget>(SkelMesh, MorphFName);
				}
				MorphObj->BaseSkelMesh = SkelMesh;

				TArray<FMorphTargetLODModel>& MorphLODModels = MorphObj->GetMorphLODModels();
				MorphLODModels.Reset(1);
				FMorphTargetLODModel& LODModel = MorphLODModels.AddDefaulted_GetRef();
				LODModel.NumBaseMeshVerts = static_cast<int32>(Job.VertexCount);
				LODModel.SectionIndices = AllSectionIndices;
				LODModel.bGeneratedByEngine = false;
				LODModel.Vertices.Reserve(SrcMorph.Deltas.Num());

				for (const FSrs1MorphDeltaDisk& DiskDelta : SrcMorph.Deltas)
				{
					if (DiskDelta.VertIdx >= Job.VertexCount)
					{
						continue;
					}
					FMorphTargetDelta& DstDelta = LODModel.Vertices.AddDefaulted_GetRef();
					DstDelta.SourceIdx = DiskDelta.VertIdx;
					DstDelta.PositionDelta = FVector3f(DiskDelta.DPos[0], DiskDelta.DPos[1], DiskDelta.DPos[2]);
					DstDelta.TangentZDelta = FVector3f(DiskDelta.DNorm[0], DiskDelta.DNorm[1], DiskDelta.DNorm[2]);
				}
				LODModel.NumVertices = LODModel.Vertices.Num();

				if (LODModel.NumVertices > 0)
				{
					SkelMesh->RegisterMorphTarget(MorphObj, /*bInvalidateRenderData=*/false);
				}
			}

			SkelMesh->InitMorphTargets(/*bInKeepEmptyMorphTargets=*/false);

			const TArray<TObjectPtr<UMorphTarget>>& RegisteredMorphs = SkelMesh->GetMorphTargets();
			TArray<const FMorphTargetLODModel*> MorphLODPtrs;
			MorphLODPtrs.Reserve(RegisteredMorphs.Num());
			for (UMorphTarget* MT : RegisteredMorphs)
			{
				const FMorphTargetLODModel* ModelPtr = (MT && MT->GetMorphLODModels().Num() > 0) ? &MT->GetMorphLODModels()[0] : nullptr;
				MorphLODPtrs.Add(ModelPtr);
			}
			const FSkeletalMeshLODInfo* LODInfo = SkelMesh->GetLODInfo(0);
			const float PosTolerance = LODInfo ? LODInfo->MorphTargetPositionErrorTolerance : 0.001f;
			LOD.MorphTargetVertexInfoBuffers.InitMorphResourcesStreaming(
				GMaxRHIShaderPlatform,
				LOD.RenderSections,
				MorphLODPtrs,
				static_cast<int32>(Job.VertexCount),
				PosTolerance);
		}

		SkelMesh->SetImportedBounds(Job.Bounds);
		SkelMesh->InitResources();

		OutSucceeded.Add(SkelMesh);
	}

	// 6. Recreate render states via RAII and refresh animation bone transforms.
	RecreateContexts.Reset();
	for (USkinnedMeshComponent* Comp : AffectedComponents)
	{
		if (!IsValid(Comp))
		{
			continue;
		}
		Comp->UpdateBounds();
		Comp->MarkRenderTransformDirty();
		if (Comp->IsRegistered())
		{
			if (USkeletalMeshComponent* SkelComp = Cast<USkeletalMeshComponent>(Comp))
			{
				if (!SkelComp->IsRunningParallelEvaluation())
				{
					if (UAnimInstance* AnimInst = SkelComp->GetAnimInstance())
					{
						AnimInst->RefreshCurves(SkelComp);
					}
					if (UAnimInstance* PostAnimInst = SkelComp->GetPostProcessInstance())
					{
						PostAnimInst->RefreshCurves(SkelComp);
					}
				}
				SkelComp->RefreshBoneTransforms();
			}
			Comp->MarkRenderStateDirty();
		}
	}

	const double ElapsedMs = (FPlatformTime::Seconds() - StartTime) * 1000.0;
	if (Items.Num() > 1)
	{
		UE_LOG(LogSharkHydrator, Log, TEXT("Parallel skeletal mesh batch hydrated %d/%d meshes in %.1f ms"),
			OutSucceeded.Num(), Items.Num(), ElapsedMs);
	}

	return OutSucceeded.Num();
}
