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
	static bool HydrateStaticMesh(
		UStaticMesh* StaticMesh,
		const FSharkStaticMeshManifestEntry& Entry,
		const FString& RetailCacheDir,
		const TMap<FName, FBox2D>* MapPlayableBounds = nullptr);

	/**
	 * Hydrates a batch of UStaticMesh assets in parallel across all CPU cores (ParallelFor),
	 * parsing SRM1 streams, constructing FStaticMeshRenderData buffers, and cooking Chaos BVH trimeshes
	 * off the Game Thread, followed by a single batched FlushRenderingCommands() GPU swap.
	 *
	 * When MapPlayableBounds (or built-in playable presets) match a gdt_terrain mesh, out-of-bounds
	 * coastal backdrop cliff/tree triangles (properties_stone* / properties_trees*) are split into an
	 * underwater-toggleable child component tagged "SharkOobBackdrop" while preserving full collision.
	 */
	static int32 HydrateStaticMeshesBatch(
		const TArray<TPair<UStaticMesh*, const FSharkStaticMeshManifestEntry*>>& Items,
		const FString& RetailCacheDir,
		TArray<UStaticMesh*>& OutSucceeded,
		TArray<UStaticMesh*>& OutFailed,
		const TMap<FName, FBox2D>* MapPlayableBounds = nullptr);

	/**
	 * Rebuilds cluster trees, bounds, and physics states for all HISM & StaticMesh components in a loaded world
	 * whose static mesh was hydrated (ensuring cooked placeholder HISM ClusterTrees never frustum-cull real geometry).
	 */
	static int32 RefreshWorldMeshComponents(UWorld* World, const TSet<FName>& HydratedStaticMeshPackages);

	/** Releases transient out-of-bounds coastal backdrop mesh references cleanly before module shutdown. */
	static void ClearOobBackdropMeshCache();
};
