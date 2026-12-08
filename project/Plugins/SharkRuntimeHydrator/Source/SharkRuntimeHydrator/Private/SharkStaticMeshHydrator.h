#pragma once

#include "CoreMinimal.h"
#include "SharkHydratorTypes.h"

class UStaticMesh;
class UWorld;

class FSharkStaticMeshHydrator
{
public:
	/**
	 * Hydrates a cooked placeholder UStaticMesh in-place from an SRM1 v1 binary file in retail_cache.
	 * Rebuilds FStaticMeshRenderData, UBodySetup Chaos BVH collision, and refreshes any live StaticMesh/HISM components.
	 */
	static bool HydrateStaticMesh(UStaticMesh* StaticMesh, const FSharkStaticMeshManifestEntry& Entry, const FString& RetailCacheDir);

	/**
	 * Hydrates a batch of UStaticMesh assets in parallel across all CPU cores (ParallelFor),
	 * parsing SRM1 streams, constructing FStaticMeshRenderData buffers, and cooking Chaos BVH trimeshes
	 * off the Game Thread, followed by a single batched FlushRenderingCommands() GPU swap.
	 */
	static int32 HydrateStaticMeshesBatch(
		const TArray<TPair<UStaticMesh*, const FSharkStaticMeshManifestEntry*>>& Items,
		const FString& RetailCacheDir,
		TArray<UStaticMesh*>& OutSucceeded,
		TArray<UStaticMesh*>& OutFailed);

	/**
	 * Rebuilds cluster trees, bounds, and physics states for all HISM & StaticMesh components in a loaded world
	 * whose static mesh was hydrated (ensuring cooked placeholder HISM ClusterTrees never frustum-cull real geometry).
	 */
	static int32 RefreshWorldMeshComponents(UWorld* World, const TSet<FName>& HydratedStaticMeshPackages);
};
