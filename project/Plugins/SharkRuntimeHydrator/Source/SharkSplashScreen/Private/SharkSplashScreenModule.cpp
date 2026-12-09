#include "Brushes/SlateColorBrush.h"
#include "Brushes/SlateDynamicImageBrush.h"
#include "CoreGlobals.h"
#include "HAL/PlatformMisc.h"
#include "HAL/PlatformProcess.h"
#include "HAL/PlatformSplash.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "Modules/ModuleInterface.h"
#include "Modules/ModuleManager.h"
#include "MoviePlayer.h"
#include "Widgets/Images/SImage.h"
#include "Widgets/Layout/SBorder.h"
#include "Widgets/Layout/SScaleBox.h"

#if PLATFORM_WINDOWS
#include "Windows/AllowWindowsPlatformTypes.h"
#include <wincodec.h>
#include <wrl/client.h>
#include "Windows/HideWindowsPlatformTypes.h"
#ifdef LoadImage
#undef LoadImage
#endif
#endif

DEFINE_LOG_CATEGORY_STATIC(LogSharkSplash, Log, All);

namespace
{
	FString ResolveSplashImagePath()
	{
		// Priority 1: Player-extracted authentic 2001 splash from <RetailCacheDir>/splash/Splash.{png,bmp,jpg}.
		// Matches FSharkHydratorManifest::DiscoverRetailCacheDir priority order while keeping SharkSplashScreen zero-Engine.
		TArray<FString> CacheCandidates;

		FString CliCache;
		if (FParse::Value(FCommandLine::Get(), TEXT("SharkRetailCache="), CliCache))
		{
			CliCache.TrimStartAndEndInline();
			CliCache.TrimQuotesInline();
			if (!CliCache.IsEmpty())
			{
				CacheCandidates.Add(CliCache);
			}
		}

		FString EnvCache = FPlatformMisc::GetEnvironmentVariable(TEXT("SHARK_RETAIL_CACHE"));
		EnvCache.TrimStartAndEndInline();
		EnvCache.TrimQuotesInline();
		if (!EnvCache.IsEmpty())
		{
			CacheCandidates.AddUnique(EnvCache);
		}

		CacheCandidates.AddUnique(FPaths::Combine(FPaths::ProjectUserDir(), TEXT("retail_cache")));
		CacheCandidates.AddUnique(FPaths::Combine(FPaths::ProjectDir(), TEXT("retail_cache")));
		CacheCandidates.AddUnique(FPaths::Combine(FPlatformProcess::BaseDir(), TEXT("retail_cache")));
		CacheCandidates.AddUnique(FPaths::Combine(FPlatformProcess::BaseDir(), TEXT("../../../retail_cache")));
		CacheCandidates.AddUnique(FPaths::Combine(FPaths::LaunchDir(), TEXT("retail_cache")));
		CacheCandidates.AddUnique(FPaths::Combine(FPaths::LaunchDir(), TEXT("../../../retail_cache")));

		static const TCHAR* CacheExtensions[] = { TEXT(".png"), TEXT(".bmp"), TEXT(".jpg") };
		for (const FString& RawDir : CacheCandidates)
		{
			FString Dir = FPaths::ConvertRelativePathToFull(RawDir);
			FPaths::NormalizeDirectoryName(Dir);
			FPaths::CollapseRelativeDirectories(Dir);
			if (!FPaths::DirectoryExists(Dir))
			{
				continue;
			}

			const FString SplashBase = FPaths::Combine(Dir, TEXT("splash"), TEXT("Splash"));
			for (const TCHAR* Ext : CacheExtensions)
			{
				const FString Candidate = SplashBase + Ext;
				if (FPaths::FileExists(Candidate))
				{
					return Candidate;
				}
			}
		}

		// Priority 2: Minimal clean-room fallback under Content/Splash/Splash.{png,jpg,bmp} if cache not prepared yet.
		static const TCHAR* FallbackExtensions[] = { TEXT(".png"), TEXT(".jpg"), TEXT(".bmp") };
		const FString ProjectSplashBase = FPaths::ConvertRelativePathToFull(
			FPaths::Combine(FPaths::ProjectContentDir(), TEXT("Splash"), TEXT("Splash")));
		for (const TCHAR* Ext : FallbackExtensions)
		{
			const FString Candidate = ProjectSplashBase + Ext;
			if (FPaths::FileExists(Candidate))
			{
				return Candidate;
			}
		}

		const FString LaunchSplashBase = FPaths::ConvertRelativePathToFull(
			FPaths::Combine(FPaths::LaunchDir(), TEXT("SharkRemake"), TEXT("Content"), TEXT("Splash"), TEXT("Splash")));
		for (const TCHAR* Ext : FallbackExtensions)
		{
			const FString Candidate = LaunchSplashBase + Ext;
			if (FPaths::FileExists(Candidate))
			{
				return Candidate;
			}
		}

		return FString();
	}

	bool DecodeSplashImageBGRA8(const FString& FullPath, TArray<uint8>& OutBGRA, int32& OutWidth, int32& OutHeight)
	{
		OutBGRA.Reset();
		OutWidth = 0;
		OutHeight = 0;

#if PLATFORM_WINDOWS
		const HRESULT CoHr = ::CoInitializeEx(nullptr, COINIT_MULTITHREADED);
		const bool bShouldUninit = (CoHr == S_OK || CoHr == S_FALSE);
		bool bOk = false;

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
						if (SUCCEEDED(Frame->GetSize(&W, &H)) && W > 0 && H > 0 && W <= 8192 && H <= 8192)
						{
							const uint64 NumBytes = static_cast<uint64>(W) * static_cast<uint64>(H) * 4ull;
							if (NumBytes <= static_cast<uint64>(MAX_int32))
							{
								OutBGRA.SetNumUninitialized(static_cast<int32>(NumBytes));
								const UINT Stride = W * 4u;
								const UINT BufBytes = static_cast<UINT>(NumBytes);

								WICPixelFormatGUID SrcFmt = {};
								if (SUCCEEDED(Frame->GetPixelFormat(&SrcFmt)) && IsEqualGUID(SrcFmt, GUID_WICPixelFormat32bppBGRA))
								{
									bOk = SUCCEEDED(Frame->CopyPixels(nullptr, Stride, BufBytes, OutBGRA.GetData()));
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
											bOk = SUCCEEDED(Converter->CopyPixels(nullptr, Stride, BufBytes, OutBGRA.GetData()));
										}
									}
								}

								if (bOk)
								{
									// Guarantee full opacity on 24-bit BMP/PNG conversions.
									const int32 TotalPixels = static_cast<int32>(W * H);
									uint8* Ptr = OutBGRA.GetData();
									for (int32 i = 0; i < TotalPixels; ++i)
									{
										Ptr[i * 4 + 3] = 255;
									}
									OutWidth = static_cast<int32>(W);
									OutHeight = static_cast<int32>(H);
								}
								else
								{
									OutBGRA.Reset();
								}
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
		return bOk;
#else
		return false;
#endif
	}
}

class FSharkSplashScreenModule final : public IModuleInterface
{
public:
	virtual void StartupModule() override
	{
		if (GIsEditor
			|| IsRunningCommandlet()
			|| IsRunningDedicatedServer()
			|| GIsCookerLoadingPackage
			|| GUsingNullRHI
			|| !IsMoviePlayerEnabled()
			|| FParse::Param(FCommandLine::Get(), TEXT("NOSPLASH"))
			|| FParse::Param(FCommandLine::Get(), TEXT("RenderOffScreen")))
		{
			return;
		}

		IGameMoviePlayer* MoviePlayer = GetMoviePlayer();
		if (!MoviePlayer)
		{
			return;
		}

		PrepareHandle = MoviePlayer->OnPrepareLoadingScreen().AddRaw(this, &FSharkSplashScreenModule::HandlePrepareLoadingScreen);
		FinishedHandle = MoviePlayer->OnMoviePlaybackFinished().AddRaw(this, &FSharkSplashScreenModule::HandleMoviePlaybackFinished);
	}

	virtual void ShutdownModule() override
	{
		CleanupSplashResources();
	}

private:
	void HandlePrepareLoadingScreen()
	{
		// One-shot startup splash only; never intercept in-game map transitions (BP_SharkHUD handles those).
		if (bStartupSplashShown)
		{
			return;
		}
		bStartupSplashShown = true;

		const FString SplashPath = ResolveSplashImagePath();
		if (SplashPath.IsEmpty())
		{
			UE_LOG(LogSharkSplash, Warning, TEXT("Startup splash image not found in retail_cache/splash/ or Content/Splash/."));
			return;
		}

		TArray<uint8> PixelsBGRA;
		int32 Width = 0;
		int32 Height = 0;
		if (!DecodeSplashImageBGRA8(SplashPath, PixelsBGRA, Width, Height) || Width <= 0 || Height <= 0)
		{
			UE_LOG(LogSharkSplash, Warning, TEXT("Failed to decode startup splash image '%s'."), *SplashPath);
			return;
		}

		SplashBrush = FSlateDynamicImageBrush::CreateWithImageData(
			FName(TEXT("SharkRemake_StartupSplash")),
			FVector2D(static_cast<double>(Width), static_cast<double>(Height)),
			PixelsBGRA);

		if (!SplashBrush.IsValid())
		{
			UE_LOG(LogSharkSplash, Warning, TEXT("Failed to create Slate dynamic brush for startup splash '%s'."), *SplashPath);
			return;
		}

		BackgroundBrush = MakeShared<FSlateColorBrush>(FLinearColor(0.004f, 0.018f, 0.045f, 1.0f));

		TSharedRef<SWidget> SplashWidget =
			SNew(SBorder)
			.BorderImage(BackgroundBrush.Get())
			.Padding(0.0f)
			.HAlign(HAlign_Fill)
			.VAlign(VAlign_Fill)
			[
				SNew(SScaleBox)
				.Stretch(EStretch::ScaleToFit)
				.HAlign(HAlign_Center)
				.VAlign(VAlign_Center)
				[
					SNew(SImage)
					.Image(SplashBrush.Get())
				]
			];

		FLoadingScreenAttributes LoadingScreen;
		LoadingScreen.bAutoCompleteWhenLoadingCompletes = true;
		LoadingScreen.bWaitForManualStop = false;
		LoadingScreen.bMoviesAreSkippable = false;
		LoadingScreen.MinimumLoadingScreenDisplayTime = 1.5f;
		LoadingScreen.WidgetLoadingScreen = SplashWidget;

		if (IGameMoviePlayer* MoviePlayer = GetMoviePlayer())
		{
			MoviePlayer->SetupLoadingScreen(LoadingScreen);
			UE_LOG(LogSharkSplash, Log, TEXT("Configured Shipping startup splash screen (%dx%d) from '%s'."), Width, Height, *SplashPath);
		}
	}

	void HandleMoviePlaybackFinished()
	{
		CleanupSplashResources();
	}

	void CleanupSplashResources()
	{
		if (IGameMoviePlayer* MoviePlayer = GetMoviePlayer())
		{
			if (PrepareHandle.IsValid())
			{
				MoviePlayer->OnPrepareLoadingScreen().Remove(PrepareHandle);
				PrepareHandle.Reset();
			}
			if (FinishedHandle.IsValid())
			{
				MoviePlayer->OnMoviePlaybackFinished().Remove(FinishedHandle);
				FinishedHandle.Reset();
			}
		}

		if (SplashBrush.IsValid())
		{
			SplashBrush->ReleaseResource();
			SplashBrush.Reset();
		}
		BackgroundBrush.Reset();
	}

	bool bStartupSplashShown = false;
	FDelegateHandle PrepareHandle;
	FDelegateHandle FinishedHandle;
	TSharedPtr<FSlateDynamicImageBrush> SplashBrush;
	TSharedPtr<FSlateColorBrush> BackgroundBrush;
};

IMPLEMENT_MODULE(FSharkSplashScreenModule, SharkSplashScreen)
