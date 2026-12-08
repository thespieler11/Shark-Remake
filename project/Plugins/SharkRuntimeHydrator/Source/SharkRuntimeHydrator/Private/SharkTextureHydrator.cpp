#include "SharkTextureHydrator.h"

#include "Async/ParallelFor.h"
#include "Engine/Texture2D.h"
#include "HAL/PlatformTime.h"
#include "ImageCore.h"
#include "ImageUtils.h"
#include "Misc/Paths.h"
#include "PixelFormat.h"
#include "RenderingThread.h"
#include "TextureResource.h"

#if PLATFORM_WINDOWS
#include "Windows/AllowWindowsPlatformTypes.h"
#include <wincodec.h>
#include <wrl/client.h>
#include "Windows/HideWindowsPlatformTypes.h"
#ifdef LoadImage
#undef LoadImage
#endif
#endif

namespace
{
	struct FSrgbLookupTables
	{
		float SrgbToLinear[256];
		uint8 LinearToSrgb4096[4096];

		FSrgbLookupTables()
		{
			for (int32 i = 0; i < 256; ++i)
			{
				const float s = static_cast<float>(i) / 255.0f;
				SrgbToLinear[i] = (s <= 0.04045f)
					? (s / 12.92f)
					: FMath::Pow((s + 0.055f) / 1.055f, 2.4f);
			}
			for (int32 i = 0; i < 4096; ++i)
			{
				const float Linear = static_cast<float>(i) / 4095.0f;
				const float Srgb = (Linear <= 0.0031308f)
					? (Linear * 12.92f)
					: (1.055f * FMath::Pow(Linear, 1.0f / 2.4f) - 0.055f);
				LinearToSrgb4096[i] = static_cast<uint8>(FMath::Clamp(FMath::RoundToInt(Srgb * 255.0f), 0, 255));
			}
		}

		FORCEINLINE uint8 LinearToSrgbByte(float Linear) const
		{
			const int32 Idx = FMath::Clamp(static_cast<int32>(Linear * 4095.0f + 0.5f), 0, 4095);
			return LinearToSrgb4096[Idx];
		}
	};

	const FSrgbLookupTables& GetSrgbLUT()
	{
		static const FSrgbLookupTables Instance;
		return Instance;
	}

	// Lock-free multi-threaded PNG decode on Windows via stock WIC (bypasses UE FPngImageWrapper's global GPNGSection mutex).
	bool DecodePngFastBGRA8(const FString& FullPath, bool bSRGB, TArray<FColor>& OutPixels, int32& OutWidth, int32& OutHeight)
	{
		OutWidth = 0;
		OutHeight = 0;
		OutPixels.Reset();

#if PLATFORM_WINDOWS
		{
			const HRESULT CoHr = ::CoInitializeEx(nullptr, COINIT_MULTITHREADED);
			const bool bShouldUninit = (CoHr == S_OK || CoHr == S_FALSE);
			bool bWicOk = false;

			if (SUCCEEDED(CoHr) || CoHr == RPC_E_CHANGED_MODE)
			{
				Microsoft::WRL::ComPtr<IWICImagingFactory> Factory;
				if (SUCCEEDED(::CoCreateInstance(CLSID_WICImagingFactory, nullptr, CLSCTX_INPROC_SERVER, IID_PPV_ARGS(&Factory))) && Factory)
				{
					Microsoft::WRL::ComPtr<IWICBitmapDecoder> Decoder;
					if (SUCCEEDED(Factory->CreateDecoderFromFilename(*FullPath, nullptr, GENERIC_READ, WICDecodeMetadataCacheOnDemand, &Decoder)) && Decoder)
					{
						Microsoft::WRL::ComPtr<IWICBitmapFrameDecode> Frame;
						if (SUCCEEDED(Decoder->GetFrame(0, &Frame)) && Frame)
						{
							UINT W = 0, H = 0;
							if (SUCCEEDED(Frame->GetSize(&W, &H)) && W > 0 && H > 0 && W <= 16384 && H <= 16384)
							{
								WICPixelFormatGUID SrcFmt = {};
								const int64 NumPixels = static_cast<int64>(W) * static_cast<int64>(H);
								OutPixels.SetNumUninitialized(static_cast<int32>(NumPixels));
								const UINT Stride = W * 4u;
								const UINT BufBytes = static_cast<UINT>(NumPixels * 4);

								if (SUCCEEDED(Frame->GetPixelFormat(&SrcFmt)) && IsEqualGUID(SrcFmt, GUID_WICPixelFormat32bppBGRA))
								{
									bWicOk = SUCCEEDED(Frame->CopyPixels(nullptr, Stride, BufBytes, reinterpret_cast<BYTE*>(OutPixels.GetData())));
								}
								else
								{
									Microsoft::WRL::ComPtr<IWICFormatConverter> Converter;
									if (SUCCEEDED(Factory->CreateFormatConverter(&Converter)) && Converter)
									{
										if (SUCCEEDED(Converter->Initialize(
											Frame.Get(),
											GUID_WICPixelFormat32bppBGRA,
											WICBitmapDitherTypeNone,
											nullptr,
											0.0,
											WICBitmapPaletteTypeCustom)))
										{
											bWicOk = SUCCEEDED(Converter->CopyPixels(nullptr, Stride, BufBytes, reinterpret_cast<BYTE*>(OutPixels.GetData())));
										}
									}
								}

								if (bWicOk)
								{
									OutWidth = static_cast<int32>(W);
									OutHeight = static_cast<int32>(H);
								}
								else
								{
									OutPixels.Reset();
								}
							}
						}
					}
				}
			}

			if (bShouldUninit)
			{
				::CoUninitialize();
			}

			if (bWicOk)
			{
				return true;
			}
		}
#endif

		// Portable fallback via UE ImageUtils (handles non-Windows or any unusual PNG encoding).
		FImage Decoded;
		if (!FImageUtils::LoadImage(*FullPath, Decoded) || Decoded.SizeX <= 0 || Decoded.SizeY <= 0)
		{
			return false;
		}
		const EGammaSpace TargetGamma = bSRGB ? EGammaSpace::sRGB : EGammaSpace::Linear;
		Decoded.GammaSpace = TargetGamma;
		if (Decoded.Format != ERawImageFormat::BGRA8)
		{
			Decoded.ChangeFormat(ERawImageFormat::BGRA8, TargetGamma);
		}
		const int64 NumPixels = static_cast<int64>(Decoded.SizeX) * static_cast<int64>(Decoded.SizeY);
		if (Decoded.RawData.Num() < NumPixels * static_cast<int64>(sizeof(FColor)))
		{
			return false;
		}
		OutWidth = Decoded.SizeX;
		OutHeight = Decoded.SizeY;
		OutPixels.SetNumUninitialized(static_cast<int32>(NumPixels));
		FMemory::Memcpy(OutPixels.GetData(), Decoded.RawData.GetData(), static_cast<SIZE_T>(NumPixels * sizeof(FColor)));
		return true;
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

	// -----------------------------------------------------------------------
	// Fast, High-Quality Real-Time BC4 / BC5 / BC1 / BC3 GPU Block Encoders
	// Reduces 2048px VRAM & GPU texture bandwidth by 4x-8x (matching Gold Master).
	// -----------------------------------------------------------------------

	FORCEINLINE void EncodeBC4Block(const uint8 Values[16], uint8* Out8)
	{
		uint8 MinV = 255;
		uint8 MaxV = 0;
		for (int32 i = 0; i < 16; ++i)
		{
			const uint8 V = Values[i];
			if (V < MinV) { MinV = V; }
			if (V > MaxV) { MaxV = V; }
		}

		Out8[0] = MaxV;
		Out8[1] = MinV;

		if (MaxV == MinV)
		{
			FMemory::Memzero(Out8 + 2, 6);
			return;
		}

		// 8-entry linear ramp: 0=MaxV, 1=MinV, 2=(6Max+Min)/7, ..., 7=(Max+6Min)/7
		static constexpr uint8 StepToBc4[8] = { 1, 7, 6, 5, 4, 3, 2, 0 };
		const int32 Span = static_cast<int32>(MaxV) - static_cast<int32>(MinV);
		const int32 HalfSpan = Span >> 1;

		uint64 Bits = 0;
		for (int32 i = 0; i < 16; ++i)
		{
			const int32 Step = ((static_cast<int32>(Values[i]) - static_cast<int32>(MinV)) * 7 + HalfSpan) / Span;
			const uint64 Code = StepToBc4[FMath::Clamp(Step, 0, 7)];
			Bits |= (Code << (i * 3));
		}

		Out8[2] = static_cast<uint8>(Bits & 0xFFu);
		Out8[3] = static_cast<uint8>((Bits >> 8) & 0xFFu);
		Out8[4] = static_cast<uint8>((Bits >> 16) & 0xFFu);
		Out8[5] = static_cast<uint8>((Bits >> 24) & 0xFFu);
		Out8[6] = static_cast<uint8>((Bits >> 32) & 0xFFu);
		Out8[7] = static_cast<uint8>((Bits >> 40) & 0xFFu);
	}

	FORCEINLINE uint16 PackRGB565(int32 R, int32 G, int32 B)
	{
		const uint16 R5 = static_cast<uint16>(FMath::Clamp((R * 31 + 127) / 255, 0, 31));
		const uint16 G6 = static_cast<uint16>(FMath::Clamp((G * 63 + 127) / 255, 0, 63));
		const uint16 B5 = static_cast<uint16>(FMath::Clamp((B * 31 + 127) / 255, 0, 31));
		return static_cast<uint16>((R5 << 11) | (G6 << 5) | B5);
	}

	FORCEINLINE void UnpackRGB565(uint16 C, int32& OutR, int32& OutG, int32& OutB)
	{
		const int32 R5 = (C >> 11) & 31;
		const int32 G6 = (C >> 5) & 63;
		const int32 B5 = C & 31;
		OutR = (R5 << 3) | (R5 >> 2);
		OutG = (G6 << 2) | (G6 >> 4);
		OutB = (B5 << 3) | (B5 >> 2);
	}

	FORCEINLINE void EncodeBC1Block(const FColor Pixels[16], uint8* Out8)
	{
		int32 MinR = 255, MinG = 255, MinB = 255;
		int32 MaxR = 0, MaxG = 0, MaxB = 0;
		int32 SumR = 0, SumG = 0, SumB = 0;

		for (int32 i = 0; i < 16; ++i)
		{
			const int32 R = Pixels[i].R;
			const int32 G = Pixels[i].G;
			const int32 B = Pixels[i].B;
			if (R < MinR) MinR = R;
			if (G < MinG) MinG = G;
			if (B < MinB) MinB = B;
			if (R > MaxR) MaxR = R;
			if (G > MaxG) MaxG = G;
			if (B > MaxB) MaxB = B;
			SumR += R;
			SumG += G;
			SumB += B;
		}

		// Choose principal diagonal of the RGB bounding box via sign of covariance around mean.
		const int32 AvgR = SumR >> 4;
		const int32 AvgG = SumG >> 4;
		const int32 AvgB = SumB >> 4;
		int32 CovRG = 0, CovRB = 0, CovGB = 0;
		for (int32 i = 0; i < 16; ++i)
		{
			const int32 dR = static_cast<int32>(Pixels[i].R) - AvgR;
			const int32 dG = static_cast<int32>(Pixels[i].G) - AvgG;
			const int32 dB = static_cast<int32>(Pixels[i].B) - AvgB;
			CovRG += dR * dG;
			CovRB += dR * dB;
			CovGB += dG * dB;
		}

		// Inset bounding box by 1/16 (classic Real-Time DXT1 PSNR improvement).
		const int32 InsetR = (MaxR - MinR) >> 4;
		const int32 InsetG = (MaxG - MinG) >> 4;
		const int32 InsetB = (MaxB - MinB) >> 4;
		MinR = FMath::Min(255, MinR + InsetR);
		MinG = FMath::Min(255, MinG + InsetG);
		MinB = FMath::Min(255, MinB + InsetB);
		MaxR = FMath::Max(0, MaxR - InsetR);
		MaxG = FMath::Max(0, MaxG - InsetG);
		MaxB = FMath::Max(0, MaxB - InsetB);

		int32 AR = MaxR, AG = MaxG, AB = MaxB;
		int32 BR = MinR, BG = MinG, BB = MinB;
		if (MaxR > MinR)
		{
			if (CovRG < 0) { Swap(AG, BG); }
			if (CovRB < 0) { Swap(AB, BB); }
		}
		else if (MaxG > MinG)
		{
			if (CovGB < 0) { Swap(AB, BB); }
		}

		uint16 C0 = PackRGB565(AR, AG, AB);
		uint16 C1 = PackRGB565(BR, BG, BB);

		if (C0 < C1)
		{
			Swap(C0, C1);
		}

		Out8[0] = static_cast<uint8>(C0 & 0xFFu);
		Out8[1] = static_cast<uint8>(C0 >> 8);
		Out8[2] = static_cast<uint8>(C1 & 0xFFu);
		Out8[3] = static_cast<uint8>(C1 >> 8);

		if (C0 == C1)
		{
			// Index 0 always decodes to opaque C0 even when C0 == C1.
			Out8[4] = 0;
			Out8[5] = 0;
			Out8[6] = 0;
			Out8[7] = 0;
			return;
		}

		// 4-color opaque BC1 palette: P0=C0, P1=C1, P2=(2C0+C1)/3, P3=(C0+2C1)/3
		int32 PR[4], PG[4], PB[4];
		UnpackRGB565(C0, PR[0], PG[0], PB[0]);
		UnpackRGB565(C1, PR[1], PG[1], PB[1]);
		PR[2] = (2 * PR[0] + PR[1] + 1) / 3;
		PG[2] = (2 * PG[0] + PG[1] + 1) / 3;
		PB[2] = (2 * PB[0] + PB[1] + 1) / 3;
		PR[3] = (PR[0] + 2 * PR[1] + 1) / 3;
		PG[3] = (PG[0] + 2 * PG[1] + 1) / 3;
		PB[3] = (PB[0] + 2 * PB[1] + 1) / 3;

		uint32 Mask = 0;
		for (int32 i = 0; i < 16; ++i)
		{
			const int32 R = Pixels[i].R;
			const int32 G = Pixels[i].G;
			const int32 B = Pixels[i].B;

			uint32 BestIdx = 0;
			int32 BestErr = INT32_MAX;
			for (uint32 k = 0; k < 4u; ++k)
			{
				const int32 dR = R - PR[k];
				const int32 dG = G - PG[k];
				const int32 dB = B - PB[k];
				const int32 Err = dR * dR * 2 + dG * dG * 4 + dB * dB;
				if (Err < BestErr)
				{
					BestErr = Err;
					BestIdx = k;
				}
			}
			Mask |= (BestIdx << (i * 2));
		}

		Out8[4] = static_cast<uint8>(Mask & 0xFFu);
		Out8[5] = static_cast<uint8>((Mask >> 8) & 0xFFu);
		Out8[6] = static_cast<uint8>((Mask >> 16) & 0xFFu);
		Out8[7] = static_cast<uint8>((Mask >> 24) & 0xFFu);
	}

	void CompressMipToBCn(const FColor* Src, int32 W, int32 H, EPixelFormat Format, uint8* DstBytes, bool bUseParallelRows)
	{
		const int32 BlocksX = FMath::Max(1, (W + 3) >> 2);
		const int32 BlocksY = FMath::Max(1, (H + 3) >> 2);
		const int32 BlockBytes = (Format == PF_DXT1) ? 8 : 16;

		auto ProcessBlockRow = [&](int32 By)
		{
			const int32 Py0 = FMath::Min(By * 4 + 0, H - 1);
			const int32 Py1 = FMath::Min(By * 4 + 1, H - 1);
			const int32 Py2 = FMath::Min(By * 4 + 2, H - 1);
			const int32 Py3 = FMath::Min(By * 4 + 3, H - 1);
			const FColor* Rows[4] = {
				Src + Py0 * W,
				Src + Py1 * W,
				Src + Py2 * W,
				Src + Py3 * W
			};
			uint8* RowOut = DstBytes + static_cast<int64>(By) * BlocksX * BlockBytes;

			for (int32 Bx = 0; Bx < BlocksX; ++Bx)
			{
				const int32 Px0 = FMath::Min(Bx * 4 + 0, W - 1);
				const int32 Px1 = FMath::Min(Bx * 4 + 1, W - 1);
				const int32 Px2 = FMath::Min(Bx * 4 + 2, W - 1);
				const int32 Px3 = FMath::Min(Bx * 4 + 3, W - 1);

				FColor Block[16];
				for (int32 r = 0; r < 4; ++r)
				{
					Block[r * 4 + 0] = Rows[r][Px0];
					Block[r * 4 + 1] = Rows[r][Px1];
					Block[r * 4 + 2] = Rows[r][Px2];
					Block[r * 4 + 3] = Rows[r][Px3];
				}

				uint8* OutBlock = RowOut + Bx * BlockBytes;
				if (Format == PF_BC5)
				{
					uint8 RCh[16], GCh[16];
					for (int32 k = 0; k < 16; ++k)
					{
						RCh[k] = Block[k].R;
						GCh[k] = Block[k].G;
					}
					EncodeBC4Block(RCh, OutBlock);
					EncodeBC4Block(GCh, OutBlock + 8);
				}
				else if (Format == PF_DXT1)
				{
					EncodeBC1Block(Block, OutBlock);
				}
				else // PF_DXT5 (BC3)
				{
					uint8 ACh[16];
					for (int32 k = 0; k < 16; ++k)
					{
						ACh[k] = Block[k].A;
					}
					EncodeBC4Block(ACh, OutBlock);
					EncodeBC1Block(Block, OutBlock + 8);
				}
			}
		};

		if (bUseParallelRows && BlocksY >= 64)
		{
			ParallelFor(BlocksY, ProcessBlockRow);
		}
		else
		{
			for (int32 By = 0; By < BlocksY; ++By)
			{
				ProcessBlockRow(By);
			}
		}
	}

	struct FSharkTextureJob
	{
		UTexture2D* Texture = nullptr;
		const FSharkTextureManifestEntry* Entry = nullptr;
		FString FullPath;

		// Pre-captured on GameThread so worker threads never read UObject state.
		TextureCompressionSettings EffectiveCompression = TC_Default;
		TextureGroup EffectiveLODGroup = TEXTUREGROUP_World;
		TextureMipGenSettings EffectiveMipGen = TMGS_FromTextureGroup;
		bool bIsNormalMap = false;
		bool bSRGB = true;
		float AlphaCoverageThreshold = 0.0f;

		// Output built off-thread
		FTexturePlatformData* NewPlatformData = nullptr;
		bool bSuccess = false;
	};

	void PrepareTextureJobOnWorker(FSharkTextureJob& Job, bool bUseParallelRows)
	{
		if (!FPaths::FileExists(Job.FullPath))
		{
			return;
		}

		TArray<FColor> Mip0Pixels;
		int32 Width = 0;
		int32 Height = 0;
		if (!DecodePngFastBGRA8(Job.FullPath, Job.bSRGB, Mip0Pixels, Width, Height) || Width <= 0 || Height <= 0)
		{
			return;
		}

		const int32 NumPixels = Width * Height;

		const bool bPreserveAlphaCoverage = (!Job.bIsNormalMap && Job.AlphaCoverageThreshold > 0.0f);
		const float TargetAlphaCoverage = bPreserveAlphaCoverage
			? ComputeAlphaCoverage(Mip0Pixels.GetData(), NumPixels, Job.AlphaCoverageThreshold)
			: 1.0f;

		const bool bGenerateMips = (Job.EffectiveMipGen != TMGS_NoMipmaps)
			&& !(Job.EffectiveLODGroup == TEXTUREGROUP_UI && Job.Entry->Recipe.StartsWith(TEXT("ui_")));

		// Choose optimal GPU format:
		// - UI / Fonts / Loading / single-mip / non-mult4: lossless PF_B8G8R8A8 for razor-sharp pixels.
		// - 3D Normal maps: PF_BC5 (4x less VRAM & bandwidth, matches DX12 BC5_UNORM UnpackNormalMap .rg).
		// - 3D Opaque color: PF_DXT1 (8x less VRAM & bandwidth, native hardware sRGB).
		// - 3D Alpha color: PF_DXT5 (4x less VRAM & bandwidth, native hardware sRGB + BC4 alpha).
		const bool bIsUIOrLossless =
			(Job.EffectiveLODGroup == TEXTUREGROUP_UI)
			|| (Job.EffectiveCompression == TC_EditorIcon)
			|| Job.Entry->Recipe.StartsWith(TEXT("ui_"))
			|| Job.Entry->Recipe.StartsWith(TEXT("loading_"))
			|| !bGenerateMips
			|| Width < 4 || Height < 4
			|| ((Width & 3) != 0) || ((Height & 3) != 0);

		EPixelFormat TargetFormat = PF_B8G8R8A8;
		if (!bIsUIOrLossless)
		{
			if (Job.bIsNormalMap)
			{
				TargetFormat = PF_BC5;
			}
			else
			{
				bool bHasAlpha = false;
				const FColor* Pix = Mip0Pixels.GetData();
				for (int32 i = 0; i < NumPixels; ++i)
				{
					if (Pix[i].A < 250)
					{
						bHasAlpha = true;
						break;
					}
				}
				TargetFormat = bHasAlpha ? PF_DXT5 : PF_DXT1;
			}
		}

		// Build full mip pyramid on CPU.
		struct FMipBuffer
		{
			int32 W = 0;
			int32 H = 0;
			TArray<FColor> Pixels;
		};

		TArray<FMipBuffer> MipPyramid;
		MipPyramid.Reserve(12);
		{
			FMipBuffer& BaseMip = MipPyramid.AddDefaulted_GetRef();
			BaseMip.W = Width;
			BaseMip.H = Height;
			BaseMip.Pixels = MoveTemp(Mip0Pixels);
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

				const bool bRowPar = bUseParallelRows && (NextH >= 256);
				if (Job.bIsNormalMap)
				{
					FSharkTextureHydrator::BuildMipLevelNormal(MipPyramid[PrevIdx].Pixels.GetData(), CurW, CurH, NextMip.Pixels.GetData(), NextW, NextH, bRowPar);
				}
				else if (Job.bSRGB)
				{
					FSharkTextureHydrator::BuildMipLevelSRGB(MipPyramid[PrevIdx].Pixels.GetData(), CurW, CurH, NextMip.Pixels.GetData(), NextW, NextH, bRowPar);
					if (bPreserveAlphaCoverage)
					{
						ScaleMipAlphaForCoverage(NextMip.Pixels.GetData(), NextW * NextH, TargetAlphaCoverage, Job.AlphaCoverageThreshold);
					}
				}
				else
				{
					FSharkTextureHydrator::BuildMipLevelLinear(MipPyramid[PrevIdx].Pixels.GetData(), CurW, CurH, NextMip.Pixels.GetData(), NextW, NextH, bRowPar);
				}

				MipPyramid.Add(MoveTemp(NextMip));
				CurW = NextW;
				CurH = NextH;
			}
		}

		// Populate FTexturePlatformData in TargetFormat (BC1/BC3/BC5 or BGRA8).
		FTexturePlatformData* NewPlatformData = new FTexturePlatformData();
		NewPlatformData->SizeX = Width;
		NewPlatformData->SizeY = Height;
		NewPlatformData->SetNumSlices(1);
		NewPlatformData->PixelFormat = TargetFormat;

		for (const FMipBuffer& MipBuf : MipPyramid)
		{
			FTexture2DMipMap* Mip = new FTexture2DMipMap(MipBuf.W, MipBuf.H, 1);
			if (TargetFormat == PF_B8G8R8A8)
			{
				const int64 ByteCount = static_cast<int64>(MipBuf.Pixels.Num()) * static_cast<int64>(sizeof(FColor));
				Mip->BulkData.Lock(LOCK_READ_WRITE);
				void* DestPtr = Mip->BulkData.Realloc(ByteCount);
				FMemory::Memcpy(DestPtr, MipBuf.Pixels.GetData(), static_cast<SIZE_T>(ByteCount));
				Mip->BulkData.Unlock();
			}
			else
			{
				const int32 BlocksX = FMath::Max(1, (MipBuf.W + 3) >> 2);
				const int32 BlocksY = FMath::Max(1, (MipBuf.H + 3) >> 2);
				const int64 BlockBytes = (TargetFormat == PF_DXT1) ? 8 : 16;
				const int64 ByteCount = static_cast<int64>(BlocksX) * static_cast<int64>(BlocksY) * BlockBytes;
				Mip->BulkData.Lock(LOCK_READ_WRITE);
				uint8* DestPtr = static_cast<uint8*>(Mip->BulkData.Realloc(ByteCount));
				CompressMipToBCn(MipBuf.Pixels.GetData(), MipBuf.W, MipBuf.H, TargetFormat, DestPtr, bUseParallelRows);
				Mip->BulkData.Unlock();
			}
			NewPlatformData->Mips.Add(Mip);
		}

		Job.NewPlatformData = NewPlatformData;
		Job.bSuccess = true;
	}

	void PopulateTextureJobMetadata(FSharkTextureJob& Job, UTexture2D* Texture, const FSharkTextureManifestEntry& Entry, const FString& RetailCacheDir)
	{
		Job.Texture = Texture;
		Job.Entry = &Entry;
		Job.FullPath = FPaths::Combine(RetailCacheDir, Entry.CacheRelPath);

		Job.EffectiveCompression = Entry.bHasCompression
			? Entry.CompressionSettings
			: Texture->CompressionSettings.GetValue();

		Job.bIsNormalMap = (Job.EffectiveCompression == TC_Normalmap)
			|| Entry.Recipe.StartsWith(TEXT("derive_normal"));

		Job.bSRGB = Job.bIsNormalMap
			? false
			: (Entry.bHasSRGB ? Entry.bSRGB : (Texture->SRGB != 0));

		Job.EffectiveLODGroup = Entry.bHasLODGroup
			? Entry.LODGroup
			: Texture->LODGroup.GetValue();

		Job.EffectiveMipGen = Entry.bHasMipGen
			? Entry.MipGenSettings
			: TMGS_FromTextureGroup;

		float AlphaCov = Entry.AlphaCoverageThreshold;
		if (AlphaCov <= 0.0f && !Job.bIsNormalMap)
		{
#if WITH_EDITORONLY_DATA
			if (Texture->bDoScaleMipsForAlphaCoverage && Texture->AlphaCoverageThresholds.W > 0.0f)
			{
				AlphaCov = static_cast<float>(Texture->AlphaCoverageThresholds.W);
			}
#endif
			if (AlphaCov <= 0.0f && Job.EffectiveMipGen == TMGS_Sharpen4)
			{
				AlphaCov = 0.5f;
			}
		}
		Job.AlphaCoverageThreshold = AlphaCov;
	}

	void CommitPreparedTextureOnGameThread(const FSharkTextureJob& Job)
	{
		UTexture2D* Texture = Job.Texture;
		const FSharkTextureManifestEntry& Entry = *Job.Entry;

		Texture->SRGB = Job.bSRGB ? 1 : 0;
		Texture->CompressionSettings = Job.EffectiveCompression;
		Texture->LODGroup = Job.EffectiveLODGroup;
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

		Texture->NeverStream = true;
		Texture->bNotOfflineProcessed = true;
		Texture->VirtualTextureStreaming = 0;
		if (Job.NewPlatformData->Mips.Num() <= 1)
		{
			Texture->LODBias = 0;
		}

		// UTexture2D::SetPlatformData() internally deletes any existing PrivatePlatformData (Texture2D.cpp:304-312).
		// ReleaseResource() + FlushRenderingCommands() already completed prior to this call.
		Texture->SetPlatformData(Job.NewPlatformData);

#if WITH_EDITOR
		Texture->UTexture::UpdateResourceWithParams(UTexture::EUpdateResourceFlags::None);
#else
		Texture->UpdateResource();
#endif
	}
}

void FSharkTextureHydrator::BuildMipLevelSRGB(const FColor* Src, int32 SrcW, int32 SrcH, FColor* Dst, int32 DstW, int32 DstH, bool bUseParallelRows)
{
	const FSrgbLookupTables& LUT = GetSrgbLUT();

	auto ProcessRow = [&](int32 Y)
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

			const FColor P0 = Row0[Sx0];
			const FColor P1 = Row0[Sx1];
			const FColor P2 = Row1[Sx0];
			const FColor P3 = Row1[Sx1];

			// Fast path for opaque 2x2 quads (95%+ of terrain/world pixels).
			if ((P0.A & P1.A & P2.A & P3.A) == 255)
			{
				const float OutR = 0.25f * (LUT.SrgbToLinear[P0.R] + LUT.SrgbToLinear[P1.R] + LUT.SrgbToLinear[P2.R] + LUT.SrgbToLinear[P3.R]);
				const float OutG = 0.25f * (LUT.SrgbToLinear[P0.G] + LUT.SrgbToLinear[P1.G] + LUT.SrgbToLinear[P2.G] + LUT.SrgbToLinear[P3.G]);
				const float OutB = 0.25f * (LUT.SrgbToLinear[P0.B] + LUT.SrgbToLinear[P1.B] + LUT.SrgbToLinear[P2.B] + LUT.SrgbToLinear[P3.B]);
				DstRow[X] = FColor(LUT.LinearToSrgbByte(OutR), LUT.LinearToSrgbByte(OutG), LUT.LinearToSrgbByte(OutB), 255);
				continue;
			}

			// Alpha-weighted linear averaging prevents dark fringes on masked foliage/UI cutouts.
			const FColor P[4] = { P0, P1, P2, P3 };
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
			Out.R = LUT.LinearToSrgbByte(OutR);
			Out.G = LUT.LinearToSrgbByte(OutG);
			Out.B = LUT.LinearToSrgbByte(OutB);
			Out.A = static_cast<uint8>(FMath::Clamp(FMath::RoundToInt(SumA * 0.25f * 255.0f), 0, 255));
			DstRow[X] = Out;
		}
	};

	if (bUseParallelRows && DstH >= 256)
	{
		ParallelFor(DstH, ProcessRow);
	}
	else
	{
		for (int32 Y = 0; Y < DstH; ++Y)
		{
			ProcessRow(Y);
		}
	}
}

void FSharkTextureHydrator::BuildMipLevelNormal(const FColor* Src, int32 SrcW, int32 SrcH, FColor* Dst, int32 DstW, int32 DstH, bool bUseParallelRows)
{
	constexpr float Inv127_5 = 2.0f / 255.0f;

	auto ProcessRow = [&](int32 Y)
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
			Out.R = static_cast<uint8>(FMath::Clamp(static_cast<int32>((N.X * 0.5f + 0.5f) * 255.0f + 0.5f), 0, 255));
			Out.G = static_cast<uint8>(FMath::Clamp(static_cast<int32>((N.Y * 0.5f + 0.5f) * 255.0f + 0.5f), 0, 255));
			Out.B = static_cast<uint8>(FMath::Clamp(static_cast<int32>((N.Z * 0.5f + 0.5f) * 255.0f + 0.5f), 0, 255));
			Out.A = 255;
			DstRow[X] = Out;
		}
	};

	if (bUseParallelRows && DstH >= 256)
	{
		ParallelFor(DstH, ProcessRow);
	}
	else
	{
		for (int32 Y = 0; Y < DstH; ++Y)
		{
			ProcessRow(Y);
		}
	}
}

void FSharkTextureHydrator::BuildMipLevelLinear(const FColor* Src, int32 SrcW, int32 SrcH, FColor* Dst, int32 DstW, int32 DstH, bool bUseParallelRows)
{
	auto ProcessRow = [&](int32 Y)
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
	};

	if (bUseParallelRows && DstH >= 256)
	{
		ParallelFor(DstH, ProcessRow);
	}
	else
	{
		for (int32 Y = 0; Y < DstH; ++Y)
		{
			ProcessRow(Y);
		}
	}
}

bool FSharkTextureHydrator::HydrateTexture(UTexture2D* Texture, const FSharkTextureManifestEntry& Entry, const FString& RetailCacheDir)
{
	if (!IsValid(Texture))
	{
		return false;
	}

	// Ensure LUT is initialized before any parallel work begins.
	GetSrgbLUT();

	FSharkTextureJob Job;
	PopulateTextureJobMetadata(Job, Texture, Entry, RetailCacheDir);
	PrepareTextureJobOnWorker(Job, /*bUseParallelRows=*/true);

	if (!Job.bSuccess || !Job.NewPlatformData)
	{
		UE_LOG(LogSharkHydrator, Warning, TEXT("Failed hydrating texture '%s' from '%s'"),
			*Entry.PackagePath.ToString(), *Job.FullPath);
		return false;
	}

	Texture->ReleaseResource();
	FlushRenderingCommands();
	CommitPreparedTextureOnGameThread(Job);
	return true;
}

int32 FSharkTextureHydrator::HydrateTexturesBatch(
	const TArray<TPair<UTexture2D*, const FSharkTextureManifestEntry*>>& Items,
	const FString& RetailCacheDir,
	TArray<UTexture2D*>& OutSucceeded,
	TArray<UTexture2D*>& OutFailed)
{
	OutSucceeded.Reset();
	OutFailed.Reset();

	if (Items.Num() == 0)
	{
		return 0;
	}

	// Ensure singleton LUT is constructed on GameThread before ParallelFor workers read it.
	GetSrgbLUT();

	const double StartTime = FPlatformTime::Seconds();

	TArray<FSharkTextureJob> Jobs;
	Jobs.SetNum(Items.Num());
	for (int32 i = 0; i < Items.Num(); ++i)
	{
		UTexture2D* Tex = Items[i].Key;
		const FSharkTextureManifestEntry* Entry = Items[i].Value;
		if (IsValid(Tex) && Entry != nullptr)
		{
			PopulateTextureJobMetadata(Jobs[i], Tex, *Entry, RetailCacheDir);
		}
	}

	// Parallelize across textures when batch has multiple items; otherwise parallelize rows within the single texture.
	if (Jobs.Num() == 1)
	{
		if (Jobs[0].Texture && Jobs[0].Entry)
		{
			PrepareTextureJobOnWorker(Jobs[0], /*bUseParallelRows=*/true);
		}
	}
	else
	{
		ParallelFor(Jobs.Num(), [&Jobs](int32 Idx)
		{
			if (Jobs[Idx].Texture && Jobs[Idx].Entry)
			{
				PrepareTextureJobOnWorker(Jobs[Idx], /*bUseParallelRows=*/false);
			}
		});
	}

	// Release GPU resources for all succeeded textures, then perform ONE single FlushRenderingCommands() for the entire batch!
	int32 SucceededCount = 0;
	for (const FSharkTextureJob& Job : Jobs)
	{
		if (Job.bSuccess && Job.NewPlatformData && IsValid(Job.Texture))
		{
			Job.Texture->ReleaseResource();
			++SucceededCount;
		}
	}

	if (SucceededCount > 0)
	{
		FlushRenderingCommands();
	}

	OutSucceeded.Reserve(SucceededCount);
	for (const FSharkTextureJob& Job : Jobs)
	{
		if (Job.bSuccess && Job.NewPlatformData && IsValid(Job.Texture))
		{
			CommitPreparedTextureOnGameThread(Job);
			OutSucceeded.Add(Job.Texture);
		}
		else if (IsValid(Job.Texture))
		{
			if (Job.NewPlatformData)
			{
				delete Job.NewPlatformData;
			}
			UE_LOG(LogSharkHydrator, Warning, TEXT("Batch texture hydration failed for '%s' ('%s')"),
				Job.Entry ? *Job.Entry->PackagePath.ToString() : TEXT("?"), *Job.FullPath);
			OutFailed.Add(Job.Texture);
		}
		else if (Job.NewPlatformData)
		{
			delete Job.NewPlatformData;
		}
	}

	const double ElapsedMs = (FPlatformTime::Seconds() - StartTime) * 1000.0;
	UE_LOG(LogSharkHydrator, Log, TEXT("Parallel texture batch hydrated %d/%d textures in %.1f ms (BCn+WIC)"),
		OutSucceeded.Num(), Items.Num(), ElapsedMs);

	return OutSucceeded.Num();
}
