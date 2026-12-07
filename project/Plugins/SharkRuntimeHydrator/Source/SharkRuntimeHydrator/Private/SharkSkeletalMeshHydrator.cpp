#include "SharkSkeletalMeshHydrator.h"

#include "Animation/MorphTarget.h"
#include "ComponentRecreateRenderStateContext.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/SkinnedMeshComponent.h"
#include "Engine/SkeletalMesh.h"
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
}

bool FSharkSkeletalMeshHydrator::HydrateSkeletalMesh(USkeletalMesh* SkelMesh, const FSharkSkeletalMeshManifestEntry& Entry, const FString& RetailCacheDir)
{
	if (!IsValid(SkelMesh))
	{
		return false;
	}

	FSkeletalMeshRenderData* RenderData = SkelMesh->GetResourceForRendering();
	if (!RenderData || RenderData->LODRenderData.Num() == 0)
	{
		UE_LOG(LogSharkHydrator, Error, TEXT("USkeletalMesh '%s' has no cooked LOD0 placeholder render data"), *Entry.PackagePath.ToString());
		return false;
	}

	const FString FullPath = FPaths::Combine(RetailCacheDir, Entry.CacheRelPath);
	TArray<uint8> FileBytes;
	if (!FFileHelper::LoadFileToArray(FileBytes, *FullPath))
	{
		UE_LOG(LogSharkHydrator, Warning, TEXT("Missing cached .srskel '%s' for '%s'"), *FullPath, *Entry.PackagePath.ToString());
		return false;
	}

	FSkelBinaryReader Reader(FileBytes.GetData(), FileBytes.Num());
	FSrs1Header Header;
	if (!Reader.Read(Header))
	{
		UE_LOG(LogSharkHydrator, Error, TEXT("Truncated SRS1 header in '%s'"), *FullPath);
		return false;
	}

	constexpr uint32 SRS1_MAGIC = 0x31535253u; // "SRS1" LE
	if (Header.Magic != SRS1_MAGIC || Header.Version != 1u)
	{
		UE_LOG(LogSharkHydrator, Error, TEXT("Invalid SRS1 magic/version (0x%08X v%u) in '%s'"), Header.Magic, Header.Version, *FullPath);
		return false;
	}

	if (Header.VertexCount == 0 || Header.IndexCount == 0 || Header.SectionCount == 0 || (Header.IndexCount % 3u) != 0)
	{
		UE_LOG(LogSharkHydrator, Error, TEXT("Invalid SRS1 counts (V=%u I=%u S=%u) in '%s'"),
			Header.VertexCount, Header.IndexCount, Header.SectionCount, *FullPath);
		return false;
	}

	// 1. Read bone name table and remap to the cooked RefSkeleton indices.
	const FReferenceSkeleton& RefSkeleton = SkelMesh->GetRefSkeleton();
	const int32 NumRefBones = FMath::Max(1, RefSkeleton.GetNum());

	TArray<FBoneIndexType> FileBoneToRefBone;
	FileBoneToRefBone.SetNumUninitialized(static_cast<int32>(FMath::Max(1u, Header.BoneCount)));
	for (uint32 b = 0; b < Header.BoneCount; ++b)
	{
		FString BoneNameStr;
		if (!Reader.ReadUtf8StringU16(BoneNameStr))
		{
			UE_LOG(LogSharkHydrator, Error, TEXT("Truncated SRS1 bone table in '%s'"), *FullPath);
			return false;
		}
		int32 RefIdx = RefSkeleton.FindBoneIndex(FName(*BoneNameStr));
		if (RefIdx == INDEX_NONE)
		{
			// Case-insensitive fallback match against RefSkeleton
			for (int32 r = 0; r < RefSkeleton.GetNum(); ++r)
			{
				if (RefSkeleton.GetBoneName(r).ToString().Equals(BoneNameStr, ESearchCase::IgnoreCase))
				{
					RefIdx = r;
					break;
				}
			}
		}
		if (RefIdx == INDEX_NONE)
		{
			UE_LOG(LogSharkHydrator, Warning, TEXT("SRS1 bone '%s' not found in RefSkeleton of '%s'; mapping to root (0)"),
				*BoneNameStr, *Entry.PackagePath.ToString());
			RefIdx = 0;
		}
		FileBoneToRefBone[b] = static_cast<FBoneIndexType>(FMath::Clamp(RefIdx, 0, NumRefBones - 1));
	}
	if (Header.BoneCount == 0)
	{
		FileBoneToRefBone[0] = 0;
	}

	// 2. Read sections
	TArray<FSrs1Section> Sections;
	Sections.SetNumUninitialized(static_cast<int32>(Header.SectionCount));
	if (!Reader.ReadBytes(Sections.GetData(), static_cast<int64>(Header.SectionCount) * sizeof(FSrs1Section)))
	{
		UE_LOG(LogSharkHydrator, Error, TEXT("Truncated SRS1 sections in '%s'"), *FullPath);
		return false;
	}

	// 3. Read SoA vertex streams + skin weights + indices
	TArray<FVector3f> Positions;
	TArray<FVector3f> Normals;
	TArray<FVector4f> Tangents;
	TArray<FVector2f> UV0;
	TArray<uint8> RawBoneIndices;
	TArray<uint8> RawBoneWeights;
	TArray<uint32> Indices;

	Positions.SetNumUninitialized(static_cast<int32>(Header.VertexCount));
	Normals.SetNumUninitialized(static_cast<int32>(Header.VertexCount));
	Tangents.SetNumUninitialized(static_cast<int32>(Header.VertexCount));
	UV0.SetNumUninitialized(static_cast<int32>(Header.VertexCount));
	RawBoneIndices.SetNumUninitialized(static_cast<int32>(Header.VertexCount * 4u));
	RawBoneWeights.SetNumUninitialized(static_cast<int32>(Header.VertexCount * 4u));
	Indices.SetNumUninitialized(static_cast<int32>(Header.IndexCount));

	const bool bStreamsOk =
		Reader.ReadBytes(Positions.GetData(), static_cast<int64>(Header.VertexCount) * sizeof(FVector3f)) &&
		Reader.ReadBytes(Normals.GetData(), static_cast<int64>(Header.VertexCount) * sizeof(FVector3f)) &&
		Reader.ReadBytes(Tangents.GetData(), static_cast<int64>(Header.VertexCount) * sizeof(FVector4f)) &&
		Reader.ReadBytes(UV0.GetData(), static_cast<int64>(Header.VertexCount) * sizeof(FVector2f)) &&
		Reader.ReadBytes(RawBoneIndices.GetData(), static_cast<int64>(Header.VertexCount) * 4) &&
		Reader.ReadBytes(RawBoneWeights.GetData(), static_cast<int64>(Header.VertexCount) * 4) &&
		Reader.ReadBytes(Indices.GetData(), static_cast<int64>(Header.IndexCount) * sizeof(uint32));

	if (!bStreamsOk)
	{
		UE_LOG(LogSharkHydrator, Error, TEXT("Truncated SRS1 vertex/skin/index streams in '%s'"), *FullPath);
		return false;
	}

	// 4. Optional morph target block
	TArray<FSrs1MorphTarget> Morphs;
	if (Header.MorphCount > 0)
	{
		Morphs.Reserve(static_cast<int32>(Header.MorphCount));
		for (uint32 m = 0; m < Header.MorphCount; ++m)
		{
			FSrs1MorphTarget Morph;
			uint32 DeltaCount = 0;
			if (!Reader.ReadUtf8StringU16(Morph.Name) || !Reader.Read(DeltaCount))
			{
				UE_LOG(LogSharkHydrator, Warning, TEXT("Truncated SRS1 morph header %u in '%s'"), m, *FullPath);
				break;
			}
			Morph.Deltas.SetNumUninitialized(static_cast<int32>(DeltaCount));
			if (!Reader.ReadBytes(Morph.Deltas.GetData(), static_cast<int64>(DeltaCount) * sizeof(FSrs1MorphDeltaDisk)))
			{
				UE_LOG(LogSharkHydrator, Warning, TEXT("Truncated SRS1 morph deltas %u in '%s'"), m, *FullPath);
				break;
			}
			if (!Morph.Name.IsEmpty() && DeltaCount > 0)
			{
				Morphs.Add(MoveTemp(Morph));
			}
		}
	}

	// Compute bounds from vertices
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

	// Detach render states on any live USkinnedMeshComponents referencing this SkelMesh.
	TArray<USkinnedMeshComponent*> AffectedComponents;
	TArray<FComponentRecreateRenderStateContext> RecreateContexts;
	for (TObjectIterator<USkinnedMeshComponent> It; It; ++It)
	{
		USkinnedMeshComponent* Comp = *It;
		if (!IsValid(Comp) || Comp->IsTemplate() || Comp->GetSkinnedAsset() != SkelMesh)
		{
			continue;
		}
		if (Comp->IsRegistered() && Comp->IsRenderStateCreated())
		{
			RecreateContexts.Emplace(static_cast<UActorComponent*>(Comp));
		}
		AffectedComponents.Add(Comp);
	}
	if (RecreateContexts.Num() > 0)
	{
		FlushRenderingCommands();
	}

	// Release GPU resources of the placeholder SkeletalMesh while preserving LODRenderData[0] (bIsDataReady == true).
	SkelMesh->ReleaseResources();
	SkelMesh->ReleaseResourcesFence.Wait();

	// Trim any extra cooked LODs > 0 while keeping LODRenderData[0] intact.
	while (RenderData->LODRenderData.Num() > 1)
	{
		RenderData->LODRenderData.RemoveAt(RenderData->LODRenderData.Num() - 1);
	}

	FSkeletalMeshLODRenderData& LOD = RenderData->LODRenderData[0];

	// Build identity BoneMap [0..NumRefBones-1] so every section can reference any skeleton bone directly.
	const bool bUse16BitBoneIndex = (NumRefBones > 255);
	TArray<FBoneIndexType> IdentityBoneMap;
	IdentityBoneMap.SetNumUninitialized(NumRefBones);
	for (int32 b = 0; b < NumRefBones; ++b)
	{
		IdentityBoneMap[b] = static_cast<FBoneIndexType>(b);
	}

	// Populate RenderSections
	const int32 MaxMaterialSlot = FMath::Max(0, SkelMesh->GetMaterials().Num() - 1);
	LOD.RenderSections.Reset(Sections.Num());
	for (const FSrs1Section& SrcSec : Sections)
	{
		if (SrcSec.NumTriangles == 0 || SrcSec.FirstIndex + SrcSec.NumTriangles * 3u > Header.IndexCount)
		{
			continue;
		}
		FSkelMeshRenderSection& DstSec = LOD.RenderSections.AddDefaulted_GetRef();
		DstSec.MaterialIndex = static_cast<uint16>(FMath::Clamp<int32>(static_cast<int32>(SrcSec.MaterialIndex), 0, MaxMaterialSlot));
		DstSec.BaseIndex = SrcSec.FirstIndex;
		DstSec.NumTriangles = SrcSec.NumTriangles;
		DstSec.BaseVertexIndex = FMath::Min(SrcSec.BaseVertexIndex, Header.VertexCount - 1u);
		DstSec.NumVertices = FMath::Min(SrcSec.NumVertices, Header.VertexCount - DstSec.BaseVertexIndex);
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
		DstSec.NumTriangles = Header.IndexCount / 3u;
		DstSec.BaseVertexIndex = 0;
		DstSec.NumVertices = Header.VertexCount;
		DstSec.BoneMap = IdentityBoneMap;
		DstSec.MaxBoneInfluences = 4;
		DstSec.bCastShadow = true;
		DstSec.bVisibleInRayTracing = true;
		DstSec.bDisabled = false;
	}

	// Populate PositionVertexBuffer
	LOD.StaticVertexBuffers.PositionVertexBuffer.CleanUp();
	LOD.StaticVertexBuffers.PositionVertexBuffer.Init(Positions, /*bInNeedsCPUAccess=*/true);

	// Populate StaticMeshVertexBuffer (tangents + UV0)
	LOD.StaticVertexBuffers.StaticMeshVertexBuffer.CleanUp();
	LOD.StaticVertexBuffers.StaticMeshVertexBuffer.SetUseFullPrecisionUVs(true);
	LOD.StaticVertexBuffers.StaticMeshVertexBuffer.SetUseHighPrecisionTangentBasis(false);
	LOD.StaticVertexBuffers.StaticMeshVertexBuffer.Init(Header.VertexCount, 1u, /*bNeedsCPUAccess=*/true);

	for (uint32 v = 0; v < Header.VertexCount; ++v)
	{
		FVector3f TanX, TanY, TanZ;
		BuildSafeSkelTangentBasis(Normals[v], Tangents[v], TanX, TanY, TanZ);
		LOD.StaticVertexBuffers.StaticMeshVertexBuffer.SetVertexTangents(v, TanX, TanY, TanZ);
		LOD.StaticVertexBuffers.StaticMeshVertexBuffer.SetVertexUV(v, 0, UV0[v]);
	}

	// Keep ColorVertexBuffer vertex count in sync with hydrated vertices (stripped placeholders only have stub_verts).
	LOD.StaticVertexBuffers.ColorVertexBuffer.CleanUp();
	if (SkelMesh->GetHasVertexColors())
	{
		LOD.StaticVertexBuffers.ColorVertexBuffer.InitFromSingleColor(FColor::White, Header.VertexCount);
	}

	// Populate SkinWeightVertexBuffer
	// CRITICAL UE 5.8 DETAIL (SkinWeightVertexBuffer.cpp:595):
	// When Use16BitBoneWeight()==false, SetBoneWeight stores (uint8)(BoneWeight >> 8)!
	// So uint8 weight w in [0..255] MUST be expanded to (w << 8) | w in FSkinWeightInfo!
	TArray<FSkinWeightInfo> SkinWeights;
	SkinWeights.SetNumZeroed(static_cast<int32>(Header.VertexCount));
	const int32 FileBoneMapCount = FileBoneToRefBone.Num();

	for (uint32 v = 0; v < Header.VertexCount; ++v)
	{
		FSkinWeightInfo& Info = SkinWeights[v];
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

	LOD.SkinWeightVertexBuffer.CleanUp();
	LOD.SkinWeightVertexBuffer.SetNeedsCPUAccess(true);
	LOD.SkinWeightVertexBuffer.SetMaxBoneInfluences(4);
	LOD.SkinWeightVertexBuffer.SetUse16BitBoneIndex(bUse16BitBoneIndex);
	LOD.SkinWeightVertexBuffer.SetUse16BitBoneWeight(false);
	LOD.SkinWeightVertexBuffer = SkinWeights;
	LOD.SkinWeightProfilesData.Init(&LOD.SkinWeightVertexBuffer);

	// Populate MultiSizeIndexContainer
	const uint8 IndexDataTypeSize = (Header.VertexCount > MAX_uint16) ? sizeof(uint32) : sizeof(uint16);
	LOD.MultiSizeIndexContainer.RebuildIndexBuffer(IndexDataTypeSize, Indices);

	// Active & Required bones (sorted)
	LOD.ActiveBoneIndices = IdentityBoneMap;
	LOD.RequiredBones = IdentityBoneMap;

	LOD.bStreamedDataInlined = true;
	LOD.bIsLODOptional = false;

	// Compute accurate non-zero BuffersSize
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

	// Hydrate optional morph targets (e.g., JawOpen / BiteLift for 3D shark grab jaws)
	if (Morphs.Num() > 0)
	{
		SkelMesh->UnregisterAllMorphTarget();

		TArray<const FMorphTargetLODModel*> MorphLODPtrs;
		MorphLODPtrs.Reserve(Morphs.Num());

		TArray<int32> AllSectionIndices;
		for (int32 s = 0; s < LOD.RenderSections.Num(); ++s)
		{
			AllSectionIndices.Add(s);
		}

		for (const FSrs1MorphTarget& SrcMorph : Morphs)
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
			LODModel.NumBaseMeshVerts = static_cast<int32>(Header.VertexCount);
			LODModel.SectionIndices = AllSectionIndices;
			LODModel.bGeneratedByEngine = false;
			LODModel.Vertices.Reserve(SrcMorph.Deltas.Num());

			for (const FSrs1MorphDeltaDisk& DiskDelta : SrcMorph.Deltas)
			{
				if (DiskDelta.VertIdx >= Header.VertexCount)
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

		// Build GPU morph target buffer in Shipping-safe mode via InitMorphResourcesStreaming
		const TArray<TObjectPtr<UMorphTarget>>& RegisteredMorphs = SkelMesh->GetMorphTargets();
		MorphLODPtrs.Reset(RegisteredMorphs.Num());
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
			static_cast<int32>(Header.VertexCount),
			PosTolerance);
	}

	// Update bounds & re-initialize GPU resources (also uploads MorphTargetVertexInfoBuffers if initialized).
	SkelMesh->SetImportedBounds(Bounds);
	SkelMesh->InitResources();

	// Recreate render states via RAII contexts and refresh animation bone transforms on live components.
	RecreateContexts.Reset();
	for (USkinnedMeshComponent* Comp : AffectedComponents)
	{
		if (!IsValid(Comp))
		{
			continue;
		}
		Comp->UpdateBounds();
		if (Comp->IsRegistered())
		{
			if (USkeletalMeshComponent* SkelComp = Cast<USkeletalMeshComponent>(Comp))
			{
				SkelComp->RefreshBoneTransforms();
			}
			Comp->MarkRenderStateDirty();
		}
	}

	return true;
}
