#include "SharkTextureHydrator.h"

#include "Engine/Texture2D.h"
#include "ImageCore.h"
#include "ImageUtils.h"
#include "Misc/Paths.h"
#include "PixelFormat.h"
#include "RenderingThread.h"
#include "TextureResource.h"

namespace
{
	struct FSrgbLookupTables
	{
		float SrgbToLinear[256];

		FSrgbLookupTables()
		{
			for (int32 i = 0; i < 256; ++i)
			{
				const float s = static_cast<float>(i) / 255.0f;
				SrgbToLinear[i] = (s <= 0.04045f)
					? (s / 12.92f)
					: FMath::Pow((s + 0.055f) / 1.055f, 2.4f);
			}
		}

		static FORCEINLINE uint8 LinearToSrgbByte(float Linear)
		{
			const float Clamped = FMath::Clamp(Linear, 0.0f, 1.0f);
			const float Srgb = (Clamped <= 0.0031308f)
				? (Clamped * 12.92f)
				: (1.055f * FMath::Pow(Clamped, 1.0f / 2.4f) - 0.055f);
			return static_cast<uint8>(FMath::Clamp(FMath::RoundToInt(Srgb * 255.0f), 0, 255));
		}
	};

	const FSrgbLookupTables& GetSrgbLUT()
	{
		static const FSrgbLookupTables Instance;
		return Instance;
	}

	// Computes fraction of pixels whose alpha >= Threshold (in [0..1]).
	float ComputeAlphaCoverage(const FColor* Pixels, int32 NumPixels, float Threshold, float Scale = 1.0f)
	{
		if (!Pixels || NumPixels <= 0)
		{
			return 1.0f;
		}
		const float Cutoff = FMath::Clamp(Threshold, 0.01f, 0.99f);
		int32 Covered = 0;
		for (int32 i = 0; i < NumPixels; ++i)
		{
			const float ScaledA = FMath::Min(1.0f, (static_cast<float>(Pixels[i].A) * (1.0f / 255.0f)) * Scale);
			if (ScaledA >= Cutoff)
			{
				++Covered;
			}
		}
		return static_cast<float>(Covered) / static_cast<float>(NumPixels);
	}

	// Scales mip alpha via binary search to match mip-0 alpha coverage (matches UE5 bDoScaleMipsForAlphaCoverage).
	void ScaleMipAlphaForCoverage(FColor* Pixels, int32 NumPixels, float TargetCoverage, float Threshold)
	{
		if (!Pixels || NumPixels <= 0 || TargetCoverage <= 0.0f || TargetCoverage >= 0.995f)
		{
			return;
		}
		float Lo = 0.5f;
		float Hi = 4.0f;
		for (int32 Iter = 0; Iter < 10; ++Iter)
		{
			const float Mid = 0.5f * (Lo + Hi);
			const float Cov = ComputeAlphaCoverage(Pixels, NumPixels, Threshold, Mid);
			if (Cov < TargetCoverage)
			{
				Lo = Mid;
			}
			else
			{
				Hi = Mid;
			}
		}
		const float BestScale = 0.5f * (Lo + Hi);
		for (int32 i = 0; i < NumPixels; ++i)
		{
			const int32 Scaled = FMath::RoundToInt(static_cast<float>(Pixels[i].A) * BestScale);
			Pixels[i].A = static_cast<uint8>(FMath::Clamp(Scaled, 0, 255));
		}
	}
}

void FSharkTextureHydrator::BuildMipLevelSRGB(const FColor* Src, int32 SrcW, int32 SrcH, FColor* Dst, int32 DstW, int32 DstH)
{
	const FSrgbLookupTables& LUT = GetSrgbLUT();

	for (int32 Y = 0; Y < DstH; ++Y)
	{
		const int32 Sy0 = FMath::Min(Y * 2, SrcH - 1);
		const int32 Sy1 = FMath::Min(Y * 2 + 1, SrcH - 1);
		const FColor* Row0 = Src + Sy0 * SrcW;
		const FColor* Row1 = Src + Sy1 * SrcW;
		FColor* DstRow = Dst + Y * DstW;

		for (int32 X = 0; X < DstW; ++X)
		{
			const int32 Sx0 = FMath::Min(X * 2, SrcW - 1);
			const int32 Sx1 = FMath::Min(X * 2 + 1, SrcW - 1);

			const FColor P[4] = { Row0[Sx0], Row0[Sx1], Row1[Sx0], Row1[Sx1] };

			// Alpha-weighted linear averaging prevents dark fringes on masked foliage/UI cutouts.
			float SumR = 0.0f, SumG = 0.0f, SumB = 0.0f, SumW = 0.0f;
			float SumA = 0.0f;
			float UnweightedR = 0.0f, UnweightedG = 0.0f, UnweightedB = 0.0f;

			for (int32 k = 0; k < 4; ++k)
			{
				const float Lr = LUT.SrgbToLinear[P[k].R];
				const float Lg = LUT.SrgbToLinear[P[k].G];
				const float Lb = LUT.SrgbToLinear[P[k].B];
				const float A = static_cast<float>(P[k].A) * (1.0f / 255.0f);

				UnweightedR += Lr;
				UnweightedG += Lg;
				UnweightedB += Lb;
				SumA += A;

				if (A > 0.0f)
				{
					SumR += Lr * A;
					SumG += Lg * A;
					SumB += Lb * A;
					SumW += A;
				}
			}

			float OutR, OutG, OutB;
			if (SumW > 1e-4f)
			{
				const float InvW = 1.0f / SumW;
				OutR = SumR * InvW;
				OutG = SumG * InvW;
				OutB = SumB * InvW;
			}
			else
			{
				OutR = UnweightedR * 0.25f;
				OutG = UnweightedG * 0.25f;
				OutB = UnweightedB * 0.25f;
			}

			FColor Out;
			Out.R = FSrgbLookupTables::LinearToSrgbByte(OutR);
			Out.G = FSrgbLookupTables::LinearToSrgbByte(OutG);
			Out.B = FSrgbLookupTables::LinearToSrgbByte(OutB);
			Out.A = static_cast<uint8>(FMath::Clamp(FMath::RoundToInt(SumA * 0.25f * 255.0f), 0, 255));
			DstRow[X] = Out;
		}
	}
}

void FSharkTextureHydrator::BuildMipLevelNormal(const FColor* Src, int32 SrcW, int32 SrcH, FColor* Dst, int32 DstW, int32 DstH)
{
	constexpr float Inv127_5 = 2.0f / 255.0f;

	for (int32 Y = 0; Y < DstH; ++Y)
	{
		const int32 Sy0 = FMath::Min(Y * 2, SrcH - 1);
		const int32 Sy1 = FMath::Min(Y * 2 + 1, SrcH - 1);
		const FColor* Row0 = Src + Sy0 * SrcW;
		const FColor* Row1 = Src + Sy1 * SrcW;
		FColor* DstRow = Dst + Y * DstW;

		for (int32 X = 0; X < DstW; ++X)
		{
			const int32 Sx0 = FMath::Min(X * 2, SrcW - 1);
			const int32 Sx1 = FMath::Min(X * 2 + 1, SrcW - 1);

			const FColor P[4] = { Row0[Sx0], Row0[Sx1], Row1[Sx0], Row1[Sx1] };

			FVector3f Sum(0.0f, 0.0f, 0.0f);
			for (int32 k = 0; k < 4; ++k)
			{
				const float Nx = static_cast<float>(P[k].R) * Inv127_5 - 1.0f;
				const float Ny = static_cast<float>(P[k].G) * Inv127_5 - 1.0f;
				float Nz = static_cast<float>(P[k].B) * Inv127_5 - 1.0f;
				if (Nz <= 0.0f)
				{
					Nz = FMath::Sqrt(FMath::Max(0.0f, 1.0f - Nx * Nx - Ny * Ny));
				}
				Sum += FVector3f(Nx, Ny, Nz);
			}

			const float LenSq = Sum.SizeSquared();
			const FVector3f N = (LenSq > 1e-8f) ? (Sum * FMath::InvSqrt(LenSq)) : FVector3f(0.0f, 0.0f, 1.0f);

			FColor Out;
			Out.R = static_cast<uint8>(FMath::Clamp(FMath::RoundToInt((N.X * 0.5f + 0.5f) * 255.0f), 0, 255));
			Out.G = static_cast<uint8>(FMath::Clamp(FMath::RoundToInt((N.Y * 0.5f + 0.5f) * 255.0f), 0, 255));
			Out.B = static_cast<uint8>(FMath::Clamp(FMath::RoundToInt((N.Z * 0.5f + 0.5f) * 255.0f), 0, 255));
			Out.A = 255;
			DstRow[X] = Out;
		}
	}
}

void FSharkTextureHydrator::BuildMipLevelLinear(const FColor* Src, int32 SrcW, int32 SrcH, FColor* Dst, int32 DstW, int32 DstH)
{
	for (int32 Y = 0; Y < DstH; ++Y)
	{
		const int32 Sy0 = FMath::Min(Y * 2, SrcH - 1);
		const int32 Sy1 = FMath::Min(Y * 2 + 1, SrcH - 1);
		const FColor* Row0 = Src + Sy0 * SrcW;
		const FColor* Row1 = Src + Sy1 * SrcW;
		FColor* DstRow = Dst + Y * DstW;

		for (int32 X = 0; X < DstW; ++X)
		{
			const int32 Sx0 = FMath::Min(X * 2, SrcW - 1);
			const int32 Sx1 = FMath::Min(X * 2 + 1, SrcW - 1);

			const FColor& P0 = Row0[Sx0];
			const FColor& P1 = Row0[Sx1];
			const FColor& P2 = Row1[Sx0];
			const FColor& P3 = Row1[Sx1];

			FColor Out;
			Out.R = static_cast<uint8>((static_cast<uint32>(P0.R) + P1.R + P2.R + P3.R + 2u) >> 2);
			Out.G = static_cast<uint8>((static_cast<uint32>(P0.G) + P1.G + P2.G + P3.G + 2u) >> 2);
			Out.B = static_cast<uint8>((static_cast<uint32>(P0.B) + P1.B + P2.B + P3.B + 2u) >> 2);
			Out.A = static_cast<uint8>((static_cast<uint32>(P0.A) + P1.A + P2.A + P3.A + 2u) >> 2);
			DstRow[X] = Out;
		}
	}
}

bool FSharkTextureHydrator::HydrateTexture(UTexture2D* Texture, const FSharkTextureManifestEntry& Entry, const FString& RetailCacheDir)
{
	if (!IsValid(Texture))
	{
		return false;
	}

	const FString FullPath = FPaths::Combine(RetailCacheDir, Entry.CacheRelPath);
	if (!FPaths::FileExists(FullPath))
	{
		UE_LOG(LogSharkHydrator, Warning, TEXT("Missing cached texture file '%s' for '%s'"), *FullPath, *Entry.PackagePath.ToString());
		return false;
	}

	FImage Decoded;
	if (!FImageUtils::LoadImage(*FullPath, Decoded) || Decoded.SizeX <= 0 || Decoded.SizeY <= 0)
	{
		UE_LOG(LogSharkHydrator, Error, TEXT("Failed to decode PNG '%s' for '%s'"), *FullPath, *Entry.PackagePath.ToString());
		return false;
	}

	// Resolve effective texture parameters (manifest overrides placeholder if specified).
	const TextureCompressionSettings EffectiveCompression = Entry.bHasCompression
		? Entry.CompressionSettings
		: Texture->CompressionSettings.GetValue();

	const bool bIsNormalMap = (EffectiveCompression == TC_Normalmap)
		|| Entry.Recipe.StartsWith(TEXT("derive_normal"));

	const bool bSRGB = bIsNormalMap
		? false
		: (Entry.bHasSRGB ? Entry.bSRGB : (Texture->SRGB != 0));

	const TextureGroup EffectiveLODGroup = Entry.bHasLODGroup
		? Entry.LODGroup
		: Texture->LODGroup.GetValue();

	const TextureMipGenSettings EffectiveMipGen = Entry.bHasMipGen
		? Entry.MipGenSettings
		: TMGS_FromTextureGroup;

	// Prevent unwanted gamma conversion when converting RGB8/G8/RGBA8 -> BGRA8.
	const EGammaSpace TargetGamma = bSRGB ? EGammaSpace::sRGB : EGammaSpace::Linear;
	Decoded.GammaSpace = TargetGamma;
	if (Decoded.Format != ERawImageFormat::BGRA8)
	{
		Decoded.ChangeFormat(ERawImageFormat::BGRA8, TargetGamma);
	}

	const int32 Width = Decoded.SizeX;
	const int32 Height = Decoded.SizeY;
	const int64 NumPixels = static_cast<int64>(Width) * static_cast<int64>(Height);
	if (Decoded.RawData.Num() < NumPixels * static_cast<int64>(sizeof(FColor)))
	{
		UE_LOG(LogSharkHydrator, Error, TEXT("Decoded BGRA8 buffer size mismatch for '%s'"), *FullPath);
		return false;
	}

	// Contract ownership (single-owner flip_green): shark_extract.exe applies Entry.bFlipGreen when
	// synthesizing cached normal map PNGs, so cached normal maps are already DX/UE tangent-space ready.
	FColor* Mip0Pixels = reinterpret_cast<FColor*>(Decoded.RawData.GetData());

	// Resolve alpha-coverage preservation threshold for thin cutout meshes (e.g. CaliforniaBeach T_net1/T_net3).
	float AlphaCoverageThreshold = Entry.AlphaCoverageThreshold;
	if (AlphaCoverageThreshold <= 0.0f && !bIsNormalMap)
	{
#if WITH_EDITORONLY_DATA
		if (Texture->bDoScaleMipsForAlphaCoverage && Texture->AlphaCoverageThresholds.W > 0.0f)
		{
			AlphaCoverageThreshold = static_cast<float>(Texture->AlphaCoverageThresholds.W);
		}
#endif
		// Gold Master fix44_apply.py sets TMGS_Sharpen4 + AlphaCoverage=0.5 on shark-net cutouts (T_net1/T_net3).
		if (AlphaCoverageThreshold <= 0.0f && EffectiveMipGen == TMGS_Sharpen4)
		{
			AlphaCoverageThreshold = 0.5f;
		}
	}

	const bool bPreserveAlphaCoverage = (!bIsNormalMap && AlphaCoverageThreshold > 0.0f);
	const float TargetAlphaCoverage = bPreserveAlphaCoverage
		? ComputeAlphaCoverage(Mip0Pixels, static_cast<int32>(NumPixels), AlphaCoverageThreshold)
		: 1.0f;

	// Determine whether full mip chain is needed.
	// Always build full mips for 3D world/character/weapon/normal/skybox textures to prevent seabed flickering.
	const bool bGenerateMips = (EffectiveMipGen != TMGS_NoMipmaps)
		&& !(EffectiveLODGroup == TEXTUREGROUP_UI && Entry.Recipe.StartsWith(TEXT("ui_")));

	// Build full mip pyramid on CPU before touching GPU resources.
	struct FMipBuffer
	{
		int32 W = 0;
		int32 H = 0;
		TArray<FColor> Pixels;
	};

	TArray<FMipBuffer> MipPyramid;
	{
		FMipBuffer& BaseMip = MipPyramid.AddDefaulted_GetRef();
		BaseMip.W = Width;
		BaseMip.H = Height;
		BaseMip.Pixels.SetNumUninitialized(static_cast<int32>(NumPixels));
		FMemory::Memcpy(BaseMip.Pixels.GetData(), Mip0Pixels, static_cast<SIZE_T>(NumPixels * sizeof(FColor)));
	}

	if (bGenerateMips)
	{
		int32 CurW = Width;
		int32 CurH = Height;
		while (CurW > 1 || CurH > 1)
		{
			const int32 NextW = FMath::Max(1, CurW >> 1);
			const int32 NextH = FMath::Max(1, CurH >> 1);
			const int32 PrevIdx = MipPyramid.Num() - 1;

			FMipBuffer NextMip;
			NextMip.W = NextW;
			NextMip.H = NextH;
			NextMip.Pixels.SetNumUninitialized(NextW * NextH);

			if (bIsNormalMap)
			{
				BuildMipLevelNormal(MipPyramid[PrevIdx].Pixels.GetData(), CurW, CurH, NextMip.Pixels.GetData(), NextW, NextH);
			}
			else if (bSRGB)
			{
				BuildMipLevelSRGB(MipPyramid[PrevIdx].Pixels.GetData(), CurW, CurH, NextMip.Pixels.GetData(), NextW, NextH);
				if (bPreserveAlphaCoverage)
				{
					ScaleMipAlphaForCoverage(NextMip.Pixels.GetData(), NextW * NextH, TargetAlphaCoverage, AlphaCoverageThreshold);
				}
			}
			else
			{
				BuildMipLevelLinear(MipPyramid[PrevIdx].Pixels.GetData(), CurW, CurH, NextMip.Pixels.GetData(), NextW, NextH);
			}

			MipPyramid.Add(MoveTemp(NextMip));
			CurW = NextW;
			CurH = NextH;
		}
	}

	// Build new FTexturePlatformData in PF_B8G8R8A8 (matches UnpackNormalMap .rg on DX12 SM6 and native sRGB).
	FTexturePlatformData* NewPlatformData = new FTexturePlatformData();
	NewPlatformData->SizeX = Width;
	NewPlatformData->SizeY = Height;
	NewPlatformData->SetNumSlices(1);
	NewPlatformData->PixelFormat = PF_B8G8R8A8;

	for (const FMipBuffer& MipBuf : MipPyramid)
	{
		FTexture2DMipMap* Mip = new FTexture2DMipMap(MipBuf.W, MipBuf.H, 1);
		const int64 ByteCount = static_cast<int64>(MipBuf.Pixels.Num()) * static_cast<int64>(sizeof(FColor));
		Mip->BulkData.Lock(LOCK_READ_WRITE);
		void* DestPtr = Mip->BulkData.Realloc(ByteCount);
		FMemory::Memcpy(DestPtr, MipBuf.Pixels.GetData(), static_cast<SIZE_T>(ByteCount));
		Mip->BulkData.Unlock();
		NewPlatformData->Mips.Add(Mip);
	}

	// Release existing GPU resource cleanly on game + render thread before swapping PlatformData.
	Texture->ReleaseResource();
	FlushRenderingCommands();

	// Apply exact sampling / color space / filtering metadata.
	Texture->SRGB = bSRGB ? 1 : 0;
	Texture->CompressionSettings = EffectiveCompression;
	Texture->LODGroup = EffectiveLODGroup;
	if (Entry.bHasAddressX)
	{
		Texture->AddressX = Entry.AddressX;
	}
	if (Entry.bHasAddressY)
	{
		Texture->AddressY = Entry.AddressY;
	}
	if (Entry.bHasFilter)
	{
		Texture->Filter = Entry.Filter;
	}
	// Runtime-hydrated textures keep all mips inlined; disable streaming & VT so TextureStreamer never evicts them.
	Texture->NeverStream = true;
	Texture->bNotOfflineProcessed = true;
	Texture->VirtualTextureStreaming = 0;
	if (NewPlatformData->Mips.Num() <= 1)
	{
		Texture->LODBias = 0;
	}

	// UTexture2D::SetPlatformData() internally deletes any existing PrivatePlatformData (Texture2D.cpp:304-312).
	// ReleaseResource() + FlushRenderingCommands() already completed above, so replacing directly avoids any double-free.
	Texture->SetPlatformData(NewPlatformData);

	// Recreate FTexture2DResource and update TextureReferenceRHI in-place (all materials/MIDs/HUD arrays auto-update).
#if WITH_EDITOR
	// Bypass UTexture2D::UpdateResourceWithParams which calls CachePlatformData from Editor Source.
	Texture->UTexture::UpdateResourceWithParams(UTexture::EUpdateResourceFlags::None);
#else
	Texture->UpdateResource();
#endif

	return true;
}
