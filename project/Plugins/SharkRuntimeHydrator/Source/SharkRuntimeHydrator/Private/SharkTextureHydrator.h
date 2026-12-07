#pragma once

#include "CoreMinimal.h"
#include "SharkHydratorTypes.h"

class UTexture2D;

class FSharkTextureHydrator
{
public:
	/**
	 * Hydrates a cooked placeholder UTexture2D in-place from a PNG in retail_cache.
	 * Generates full mip chains (gamma-correct sRGB with alpha-weighted filtering for color,
	 * unit-vector renormalized tangent space for normal maps, linear box for masks).
	 * Shipping-safe & Editor-PIE-safe.
	 */
	static bool HydrateTexture(UTexture2D* Texture, const FSharkTextureManifestEntry& Entry, const FString& RetailCacheDir);

private:
	static void BuildMipLevelSRGB(const FColor* Src, int32 SrcW, int32 SrcH, FColor* Dst, int32 DstW, int32 DstH);
	static void BuildMipLevelNormal(const FColor* Src, int32 SrcW, int32 SrcH, FColor* Dst, int32 DstW, int32 DstH);
	static void BuildMipLevelLinear(const FColor* Src, int32 SrcW, int32 SrcH, FColor* Dst, int32 DstW, int32 DstH);
};
