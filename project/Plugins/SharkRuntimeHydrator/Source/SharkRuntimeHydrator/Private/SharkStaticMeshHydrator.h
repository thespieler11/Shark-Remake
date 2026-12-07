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
	 * Rebuilds FStaticMeshRenderData, UBodySetup collision, and refreshes any live StaticMesh/HISM components.
	 */
	static bool HydrateStaticMesh(UStaticMesh* StaticMesh, const FSharkStaticMeshManifestEntry& Entry, const FString& RetailCacheDir);

	/**
	 * Rebuilds cluster trees, bounds, and physics states for all HISM & StaticMesh components in a loaded world
	 * whose static mesh was hydrated (ensuring cooked placeholder HISM ClusterTrees never frustum-cull real geometry).
	 */
	static int32 RefreshWorldMeshComponents(UWorld* World, const TSet<FName>& HydratedStaticMeshPackages);
};
