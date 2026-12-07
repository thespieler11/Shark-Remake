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
};
