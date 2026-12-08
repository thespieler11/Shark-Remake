#pragma once

#include "CoreMinimal.h"
#include "SharkHydratorTypes.h"

class USkeletalMesh;

class FSharkSkeletalMeshHydrator
{
public:
	/**
	 * Hydrates a cooked placeholder USkeletalMesh in-place from an SRS1 v1 binary file in retail_cache.
	 * Preserves the cooked USkeleton, RefSkeleton, RefBasesInvMatrix, Materials, and PhysicsAsset,
	 * remaps bone names via RefSkeleton.FindBoneIndex, builds skin weights & optional morph targets,
	 * and refreshes all live USkinnedMeshComponents.
	 */
	static bool HydrateSkeletalMesh(USkeletalMesh* SkelMesh, const FSharkSkeletalMeshManifestEntry& Entry, const FString& RetailCacheDir);

	/**
	 * Hydrates a batch of USkeletalMesh assets in parallel across all CPU cores (ParallelFor),
	 * parsing SRS1 streams, remapping bone indices, and computing tangents & skin weights off
	 * the Game Thread, followed by a single batched FlushRenderingCommands() GPU swap.
	 */
	static int32 HydrateSkeletalMeshesBatch(
		const TArray<TPair<USkeletalMesh*, const FSharkSkeletalMeshManifestEntry*>>& Items,
		const FString& RetailCacheDir,
		TArray<USkeletalMesh*>& OutSucceeded,
		TArray<USkeletalMesh*>& OutFailed);
};
