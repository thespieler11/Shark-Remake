#include "SharkAchievements.h"
#include "SharkRuntimeHydratorModule.h"

#include "Dom/JsonObject.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"
#include "Framework/Application/SlateApplication.h"
#include "GameFramework/GameModeBase.h"
#include "GameFramework/HUD.h"
#include "GameFramework/PlayerController.h"
#include "HAL/FileManager.h"
#include "HAL/PlatformMisc.h"
#include "HAL/PlatformTime.h"
#include "Misc/DateTime.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Serialization/JsonWriter.h"
#include "Styling/CoreStyle.h"
#include "UObject/UnrealType.h"
#include "Widgets/Layout/SBorder.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/SBoxPanel.h"
#include "Widgets/SCompoundWidget.h"
#include "Widgets/SOverlay.h"
#include "Widgets/Text/STextBlock.h"

#if PLATFORM_WINDOWS
#include "Windows/AllowWindowsPlatformTypes.h"
#include <Windows.h>
#include "Windows/HideWindowsPlatformTypes.h"
#endif

namespace
{
	// 16 clean-room achievements: 8 Career Missions + 6 Hidden Secrets + 2 Mastery (360 pts total)
	// Point values strictly follow RecompAchievements SPEC v1 (5, 10, 25, or 50).
	static const FSharkAchievementDef GSharkAchievements[] =
	{
		// Career Missions (indices 0..7 -> CareerIdx 0..7, CarLvl >= idx+1)
		{  1, TEXT("career_m1_california"),    TEXT("Beach Patrol"),        TEXT("Complete Career Mission 1: California Beach"),       10, false, false },
		{  2, TEXT("career_m2_ajanta"),        TEXT("Temple Guardian"),     TEXT("Complete Career Mission 2: Ajanta Temple"),          10, false, false },
		{  3, TEXT("career_m3_cuba"),          TEXT("Cave Diver"),          TEXT("Complete Career Mission 3: Cuba Caves"),             10, false, false },
		{  4, TEXT("career_m4_caribic_wreck"), TEXT("Wreck Explorer"),      TEXT("Complete Career Mission 4: Caribbean Wreck"),        10, false, false },
		{  5, TEXT("career_m5_rhodos"),        TEXT("Reel Hero"),           TEXT("Complete Career Mission 5: Rhodos Temple"),          25, false, false },
		{  6, TEXT("career_m6_australia"),     TEXT("Against the Current"), TEXT("Complete Career Mission 6: Australia Reef"),         25, false, false },
		{  7, TEXT("career_m7_florida"),       TEXT("Deep Recovery"),       TEXT("Complete Career Mission 7: Florida Platform"),       25, false, false },
		{  8, TEXT("career_m8_mystery"),       TEXT("Apex Legend"),         TEXT("Complete Career Mission 8: Mystery"),                50, false, false },

		// Hidden Level Secrets (bits 0..5 of CarBon / BonusFound in CareerIdx 0..5)
		{  9, TEXT("secret_m1_california"),    TEXT("Lost Glamour"),        TEXT("Find the hidden secret in California Beach"),        10, true,  false },
		{ 10, TEXT("secret_m2_ajanta"),        TEXT("Relic Hunter"),        TEXT("Find the hidden secret in Ajanta Temple"),           10, true,  false },
		{ 11, TEXT("secret_m3_cuba"),          TEXT("Pirate's Hoard"),      TEXT("Find the hidden secret in Cuba Caves"),              10, true,  false },
		{ 12, TEXT("secret_m4_caribic_wreck"), TEXT("Final Rest"),          TEXT("Find the hidden secret inside the Caribbean Wreck"), 25, true,  false },
		{ 13, TEXT("secret_m5_rhodos"),        TEXT("Sunken Amphoras"),     TEXT("Find the hidden secret in Rhodos Temple"),           25, true,  false },
		{ 14, TEXT("secret_m6_australia"),     TEXT("Shutterbug"),          TEXT("Find the hidden secret in Australia Reef"),          25, true,  false },

		// Mastery Achievements
		{ 15, TEXT("career_master"),           TEXT("Master Diver"),        TEXT("Complete all 8 Career missions"),                    50, false, true  },
		{ 16, TEXT("secrets_master"),          TEXT("Treasure Seeker"),     TEXT("Collect all 6 hidden Career secrets"),               50, true,  true  },
	};

	static constexpr int32 GSharkAchievementCount = UE_ARRAY_COUNT(GSharkAchievements);

	static FString SharkEscapeJsonStr(const FString& In)
	{
		FString Out;
		Out.Reserve(In.Len() + 8);
		for (TCHAR C : In)
		{
			switch (C)
			{
			case TEXT('"'):  Out += TEXT("\\\""); break;
			case TEXT('\\'): Out += TEXT("\\\\"); break;
			case TEXT('\n'): Out += TEXT("\\n");  break;
			case TEXT('\r'): Out += TEXT("\\r");  break;
			case TEXT('\t'): Out += TEXT("\\t");  break;
			default:
				if (C >= 0x20)
				{
					Out.AppendChar(C);
				}
				break;
			}
		}
		return Out;
	}

	static FString PrettyMapTitle(const FString& RawWorldName)
	{
		FString Clean = RawWorldName;
		if (Clean.StartsWith(TEXT("L_")))
		{
			Clean.RightChopInline(2);
		}
		if (Clean.Equals(TEXT("MainMenu"), ESearchCase::IgnoreCase))
		{
			return TEXT("Main Menu");
		}
		// Insert spaces before uppercase letters (e.g. CaliforniaBeach -> California Beach)
		FString Spaced;
		for (int32 i = 0; i < Clean.Len(); ++i)
		{
			if (i > 0 && FChar::IsUpper(Clean[i]) && FChar::IsLower(Clean[i - 1]))
			{
				Spaced.AppendChar(TEXT(' '));
			}
			Spaced.AppendChar(Clean[i]);
		}
		return Spaced;
	}

	static FString BadgeCodeForDef(const FSharkAchievementDef& Def)
	{
		if (Def.Id == 15) return TEXT("8/8");
		if (Def.Id == 16) return TEXT("6/6");
		if (Def.Id >= 1 && Def.Id <= 8) return FString::Printf(TEXT("M%d"), Def.Id);
		if (Def.Id >= 9 && Def.Id <= 14) return FString::Printf(TEXT("S%d"), Def.Id - 8);
		return TEXT("RA");
	}
}

/**
 * Click-through RetroAchievements-style slide-in toast overlay.
 * Completely collapsed when idle (0 cost) and HitTestInvisible when shown (never blocks input).
 */
class SSharkAchievementOverlay final : public SCompoundWidget
{
public:
	struct FToastItem
	{
		FString BadgeCode;
		FString CategoryTag;
		FString Title;
		FString Description;
		int32 Points = 10;
		int32 UnlockedTotal = 1;
		int32 TotalCount = GSharkAchievementCount;
		bool bIsSecret = false;
		bool bIsMastery = false;
	};

	SLATE_BEGIN_ARGS(SSharkAchievementOverlay) {}
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs)
	{
		const FSlateBrush* WhiteBrush = FCoreStyle::Get().GetBrush(TEXT("GenericWhiteBox"));

		ChildSlot
		[
			SNew(SOverlay)
			.Visibility(EVisibility::HitTestInvisible)
			+ SOverlay::Slot()
			.HAlign(HAlign_Right)
			.VAlign(VAlign_Top)
			.Padding(FMargin(0.0f, 26.0f, 26.0f, 0.0f))
			[
				SAssignNew(ToastContainer, SBox)
				.WidthOverride(430.0f)
				.Visibility(EVisibility::Collapsed)
				[
					// Outer gold / cyan RetroAchievements border
					SAssignNew(OuterBorder, SBorder)
					.BorderImage(WhiteBrush)
					.BorderBackgroundColor(FLinearColor(0.92f, 0.70f, 0.08f, 0.98f))
					.Padding(FMargin(2.0f))
					.Visibility(EVisibility::HitTestInvisible)
					[
						// Deep ocean-navy inner card
						SNew(SBorder)
						.BorderImage(WhiteBrush)
						.BorderBackgroundColor(FLinearColor(0.04f, 0.08f, 0.15f, 0.94f))
						.Padding(FMargin(12.0f, 10.0f))
						.Visibility(EVisibility::HitTestInvisible)
						[
							SNew(SHorizontalBox)
							.Visibility(EVisibility::HitTestInvisible)

							// Left Retro-style square medal badge
							+ SHorizontalBox::Slot()
							.AutoWidth()
							.VAlign(VAlign_Center)
							.Padding(FMargin(0.0f, 0.0f, 12.0f, 0.0f))
							[
								SAssignNew(BadgeOuterBorder, SBorder)
								.BorderImage(WhiteBrush)
								.BorderBackgroundColor(FLinearColor(0.96f, 0.76f, 0.14f, 1.0f))
								.Padding(FMargin(2.0f))
								.Visibility(EVisibility::HitTestInvisible)
								[
									SNew(SBox)
									.WidthOverride(54.0f)
									.HeightOverride(54.0f)
									[
										SAssignNew(BadgeInnerBorder, SBorder)
										.BorderImage(WhiteBrush)
										.BorderBackgroundColor(FLinearColor(0.08f, 0.16f, 0.28f, 1.0f))
										.HAlign(HAlign_Center)
										.VAlign(VAlign_Center)
										.Visibility(EVisibility::HitTestInvisible)
										[
											SAssignNew(BadgeText, STextBlock)
											.Text(FText::FromString(TEXT("M1")))
											.Font(FCoreStyle::GetDefaultFontStyle("Bold", 17))
											.ColorAndOpacity(FSlateColor(FLinearColor(1.0f, 0.86f, 0.28f, 1.0f)))
											.Visibility(EVisibility::HitTestInvisible)
										]
									]
								]
							]

							// Right text stack
							+ SHorizontalBox::Slot()
							.FillWidth(1.0f)
							.VAlign(VAlign_Center)
							[
								SNew(SVerticalBox)
								.Visibility(EVisibility::HitTestInvisible)

								// Header row: ACHIEVEMENT UNLOCKED + (+10 PTS)
								+ SVerticalBox::Slot()
								.AutoHeight()
								.Padding(FMargin(0.0f, 0.0f, 0.0f, 2.0f))
								[
									SNew(SHorizontalBox)
									.Visibility(EVisibility::HitTestInvisible)
									+ SHorizontalBox::Slot()
									.FillWidth(1.0f)
									.VAlign(VAlign_Center)
									[
										SAssignNew(HeaderText, STextBlock)
										.Text(FText::FromString(TEXT("ACHIEVEMENT UNLOCKED")))
										.Font(FCoreStyle::GetDefaultFontStyle("Bold", 10))
										.ColorAndOpacity(FSlateColor(FLinearColor(0.98f, 0.78f, 0.18f, 1.0f)))
										.Visibility(EVisibility::HitTestInvisible)
									]
									+ SHorizontalBox::Slot()
									.AutoWidth()
									.VAlign(VAlign_Center)
									[
										SAssignNew(PointsText, STextBlock)
										.Text(FText::FromString(TEXT("+10 PTS")))
										.Font(FCoreStyle::GetDefaultFontStyle("Bold", 10))
										.ColorAndOpacity(FSlateColor(FLinearColor(1.0f, 0.90f, 0.42f, 1.0f)))
										.Visibility(EVisibility::HitTestInvisible)
									]
								]

								// Achievement Title
								+ SVerticalBox::Slot()
								.AutoHeight()
								.Padding(FMargin(0.0f, 0.0f, 0.0f, 2.0f))
								[
									SAssignNew(TitleText, STextBlock)
									.Text(FText::GetEmpty())
									.Font(FCoreStyle::GetDefaultFontStyle("Bold", 15))
									.ColorAndOpacity(FSlateColor(FLinearColor(1.0f, 1.0f, 1.0f, 1.0f)))
									.Visibility(EVisibility::HitTestInvisible)
								]

								// Achievement Description
								+ SVerticalBox::Slot()
								.AutoHeight()
								.Padding(FMargin(0.0f, 0.0f, 0.0f, 4.0f))
								[
									SAssignNew(DescText, STextBlock)
									.Text(FText::GetEmpty())
									.Font(FCoreStyle::GetDefaultFontStyle("Regular", 10))
									.ColorAndOpacity(FSlateColor(FLinearColor(0.76f, 0.89f, 0.98f, 0.96f)))
									.AutoWrapText(true)
									.Visibility(EVisibility::HitTestInvisible)
								]

								// Subtle progress footer
								+ SVerticalBox::Slot()
								.AutoHeight()
								[
									SAssignNew(FooterText, STextBlock)
									.Text(FText::GetEmpty())
									.Font(FCoreStyle::GetDefaultFontStyle("Regular", 9))
									.ColorAndOpacity(FSlateColor(FLinearColor(0.55f, 0.70f, 0.84f, 0.90f)))
									.Visibility(EVisibility::HitTestInvisible)
								]
							]
						]
					]
				]
			]
		];
	}

	void Enqueue(const FToastItem& Item)
	{
		Queue.Add(Item);
	}

	void AdvanceAnimation(float DeltaTime)
	{
		if (!bShowing)
		{
			if (Queue.Num() == 0)
			{
				if (ToastContainer.IsValid() && ToastContainer->GetVisibility() != EVisibility::Collapsed)
				{
					ToastContainer->SetVisibility(EVisibility::Collapsed);
				}
				return;
			}

			ActiveItem = Queue[0];
			Queue.RemoveAt(0);
			bShowing = true;
			Elapsed = 0.0f;
			ApplyItemVisuals(ActiveItem);
			if (ToastContainer.IsValid())
			{
				ToastContainer->SetVisibility(EVisibility::HitTestInvisible);
			}
		}

		Elapsed += FMath::Clamp(DeltaTime, 0.0f, 0.1f);

		constexpr float SlideInSec  = 0.35f;
		constexpr float HoldSec     = 4.50f;
		constexpr float SlideOutSec = 0.45f;
		constexpr float TotalSec    = SlideInSec + HoldSec + SlideOutSec;

		float Alpha = 1.0f;
		float OffsetX = 0.0f;

		if (Elapsed < SlideInSec)
		{
			const float T = Elapsed / SlideInSec;
			const float EaseOut = 1.0f - FMath::Pow(1.0f - T, 3.0f);
			Alpha = FMath::Clamp(T * 1.4f, 0.0f, 1.0f);
			OffsetX = (1.0f - EaseOut) * 140.0f;
		}
		else if (Elapsed < SlideInSec + HoldSec)
		{
			Alpha = 1.0f;
			OffsetX = 0.0f;
		}
		else if (Elapsed < TotalSec)
		{
			const float T = (Elapsed - SlideInSec - HoldSec) / SlideOutSec;
			const float EaseIn = T * T;
			Alpha = FMath::Clamp(1.0f - T, 0.0f, 1.0f);
			OffsetX = EaseIn * 110.0f;
		}
		else
		{
			bShowing = false;
			if (ToastContainer.IsValid())
			{
				ToastContainer->SetVisibility(EVisibility::Collapsed);
			}
			return;
		}

		if (ToastContainer.IsValid())
		{
			ToastContainer->SetRenderOpacity(Alpha);
			ToastContainer->SetRenderTransform(FSlateRenderTransform(FVector2D(OffsetX, 0.0)));
		}
	}

private:
	void ApplyItemVisuals(const FToastItem& Item)
	{
		const FLinearColor AccentColor = Item.bIsMastery
			? FLinearColor(1.00f, 0.84f, 0.22f, 1.0f)   // Bright Mastery Gold
			: (Item.bIsSecret
				? FLinearColor(0.20f, 0.85f, 0.96f, 1.0f) // Secret Deep-Sea Cyan
				: FLinearColor(0.92f, 0.70f, 0.08f, 1.0f)); // Classic Retro Gold

		const FLinearColor BadgeBg = Item.bIsMastery
			? FLinearColor(0.24f, 0.16f, 0.03f, 1.0f)
			: (Item.bIsSecret
				? FLinearColor(0.04f, 0.19f, 0.26f, 1.0f)
				: FLinearColor(0.10f, 0.15f, 0.26f, 1.0f));

		if (OuterBorder.IsValid())      OuterBorder->SetBorderBackgroundColor(AccentColor);
		if (BadgeOuterBorder.IsValid()) BadgeOuterBorder->SetBorderBackgroundColor(AccentColor);
		if (BadgeInnerBorder.IsValid()) BadgeInnerBorder->SetBorderBackgroundColor(BadgeBg);
		if (BadgeText.IsValid())
		{
			BadgeText->SetText(FText::FromString(Item.BadgeCode));
			BadgeText->SetColorAndOpacity(FSlateColor(AccentColor));
		}
		if (HeaderText.IsValid())
		{
			HeaderText->SetText(FText::FromString(Item.CategoryTag));
			HeaderText->SetColorAndOpacity(FSlateColor(AccentColor));
		}
		if (PointsText.IsValid())
		{
			PointsText->SetText(FText::FromString(FString::Printf(TEXT("+%d PTS"), Item.Points)));
			PointsText->SetColorAndOpacity(FSlateColor(AccentColor));
		}
		if (TitleText.IsValid())  TitleText->SetText(FText::FromString(Item.Title));
		if (DescText.IsValid())   DescText->SetText(FText::FromString(Item.Description));
		if (FooterText.IsValid())
		{
			FooterText->SetText(FText::FromString(FString::Printf(
				TEXT("SHARK! REMAKE  |  %d / %d UNLOCKED"),
				Item.UnlockedTotal, Item.TotalCount)));
		}
	}

private:
	TSharedPtr<SBox> ToastContainer;
	TSharedPtr<SBorder> OuterBorder;
	TSharedPtr<SBorder> BadgeOuterBorder;
	TSharedPtr<SBorder> BadgeInnerBorder;
	TSharedPtr<STextBlock> BadgeText;
	TSharedPtr<STextBlock> HeaderText;
	TSharedPtr<STextBlock> PointsText;
	TSharedPtr<STextBlock> TitleText;
	TSharedPtr<STextBlock> DescText;
	TSharedPtr<STextBlock> FooterText;

	TArray<FToastItem> Queue;
	FToastItem ActiveItem;
	bool bShowing = false;
	float Elapsed = 0.0f;
};

// ============================================================================
// FSharkAchievementManager
// ============================================================================

FSharkAchievementManager::FSharkAchievementManager() = default;

FSharkAchievementManager::~FSharkAchievementManager()
{
	Shutdown();
}

void FSharkAchievementManager::Initialize(const FString& InVersion)
{
	if (bInitialized)
	{
		return;
	}
	bInitialized = true;
	GameVersion = InVersion.IsEmpty() ? TEXT("1.0.12") : InVersion;
	FrameCounter = 0;

	LoadLocalUnlocks();

	// Discover optional RecompLauncher local achievement pipe (RL_SESSION)
	PipePath = FPlatformMisc::GetEnvironmentVariable(TEXT("RL_SESSION")).TrimStartAndEnd();
	if (!PipePath.IsEmpty())
	{
		TryConnectPipe();
	}

	UE_LOG(LogSharkHydrator, Log,
		TEXT("[SharkAchievements] Initialized (ver=%s, local_unlocked=%d/%d, pipe=%s)"),
		*GameVersion, UnlockedIds.Num(), GSharkAchievementCount,
		PipePath.IsEmpty() ? TEXT("standalone") : TEXT("RL_SESSION"));
}

void FSharkAchievementManager::Shutdown()
{
	if (!bInitialized)
	{
		return;
	}
	if (bSaveDirty)
	{
		SaveLocalUnlocks();
	}
	FlushPipeOutgoing();
	ClosePipe();
	RemoveOverlay();
	ActiveWorld.Reset();
	bInitialized = false;
}

FString FSharkAchievementManager::GetSaveFilePath() const
{
	return FPaths::Combine(FPaths::ProjectSavedDir(), TEXT("SaveGames"), TEXT("SharkAchievements.json"));
}

void FSharkAchievementManager::LoadLocalUnlocks()
{
	UnlockedIds.Reset();
	const FString SavePath = GetSaveFilePath();
	FString JsonStr;
	if (!FFileHelper::LoadFileToString(JsonStr, *SavePath))
	{
		return;
	}

	TSharedPtr<FJsonObject> RootObj;
	TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(JsonStr);
	if (!FJsonSerializer::Deserialize(Reader, RootObj) || !RootObj.IsValid())
	{
		return;
	}

	const TArray<TSharedPtr<FJsonValue>>* Arr = nullptr;
	if (RootObj->TryGetArrayField(TEXT("unlocked"), Arr) && Arr)
	{
		for (const TSharedPtr<FJsonValue>& Val : *Arr)
		{
			int32 Id = 0;
			if (Val.IsValid() && Val->TryGetNumber(Id) && FindDefById(Id) != nullptr)
			{
				UnlockedIds.Add(Id);
			}
		}
	}
}

void FSharkAchievementManager::SaveLocalUnlocks() const
{
	const FString SavePath = GetSaveFilePath();
	IFileManager::Get().MakeDirectory(*FPaths::GetPath(SavePath), true);

	TArray<int32> Sorted = UnlockedIds.Array();
	Sorted.Sort();

	TArray<TSharedPtr<FJsonValue>> IdVals;
	TArray<TSharedPtr<FJsonValue>> EventVals;
	int32 TotalPts = 0;
	for (int32 Id : Sorted)
	{
		IdVals.Add(MakeShared<FJsonValueNumber>(Id));
		if (const FSharkAchievementDef* Def = FindDefById(Id))
		{
			EventVals.Add(MakeShared<FJsonValueString>(Def->EventName));
			TotalPts += Def->Points;
		}
	}

	TSharedRef<FJsonObject> Root = MakeShared<FJsonObject>();
	Root->SetNumberField(TEXT("format"), 1);
	Root->SetStringField(TEXT("game"), TEXT("shark-remake"));
	Root->SetNumberField(TEXT("points"), TotalPts);
	Root->SetArrayField(TEXT("unlocked"), IdVals);
	Root->SetArrayField(TEXT("events"), EventVals);
	Root->SetStringField(TEXT("updated_utc"), FDateTime::UtcNow().ToIso8601());

	FString OutJson;
	TSharedRef<TJsonWriter<>> Writer = TJsonWriterFactory<>::Create(&OutJson);
	if (FJsonSerializer::Serialize(Root, Writer))
	{
		FFileHelper::SaveStringToFile(OutJson, *SavePath, FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
	}
}

const FSharkAchievementDef* FSharkAchievementManager::FindDefById(int32 AchievementId) const
{
	for (int32 i = 0; i < GSharkAchievementCount; ++i)
	{
		if (GSharkAchievements[i].Id == AchievementId)
		{
			return &GSharkAchievements[i];
		}
	}
	return nullptr;
}

const FSharkAchievementDef* FSharkAchievementManager::FindDefByEvent(const FString& EventName) const
{
	for (int32 i = 0; i < GSharkAchievementCount; ++i)
	{
		if (EventName.Equals(GSharkAchievements[i].EventName, ESearchCase::IgnoreCase))
		{
			return &GSharkAchievements[i];
		}
	}
	return nullptr;
}

// ----------------------------------------------------------------------------
// RecompAchievements SPEC v1 Local Named Pipe Client (Non-Blocking, Windows)
// ----------------------------------------------------------------------------

void FSharkAchievementManager::TryConnectPipe()
{
#if PLATFORM_WINDOWS
	if (PipePath.IsEmpty() || bPipeConnected)
	{
		return;
	}

	const double Now = FPlatformTime::Seconds();
	if (Now - LastPipeRetryTime < 2.0)
	{
		return;
	}
	LastPipeRetryTime = Now;

	HANDLE H = ::CreateFileW(
		*PipePath,
		GENERIC_READ | GENERIC_WRITE,
		0,
		nullptr,
		OPEN_EXISTING,
		0,
		nullptr);

	if (H == INVALID_HANDLE_VALUE)
	{
		return;
	}

	DWORD Mode = PIPE_READMODE_BYTE | PIPE_NOWAIT;
	::SetNamedPipeHandleState(H, &Mode, nullptr, nullptr);

	PipeHandle = static_cast<void*>(H);
	bPipeConnected = true;
	PipeReadBuffer.Reset();

	SendHello();
	FlushPipeOutgoing();
#endif
}

void FSharkAchievementManager::ClosePipe()
{
#if PLATFORM_WINDOWS
	if (PipeHandle != nullptr)
	{
		::CloseHandle(static_cast<HANDLE>(PipeHandle));
		PipeHandle = nullptr;
	}
#endif
	bPipeConnected = false;
}

void FSharkAchievementManager::SendHello()
{
	const FString HelloLine = FString::Printf(
		TEXT("{\"t\":\"hello\",\"sdk\":1,\"console\":\"\",\"memory\":false,\"game\":\"shark-remake\",\"version\":\"%s\"}\n"),
		*SharkEscapeJsonStr(GameVersion));
	// Put hello at the front so the launcher always sees it first on connect/reconnect
	PendingReliableLines.Insert(HelloLine, 0);

	// Report any previously unlocked local achievements as earlier=true
	if (UnlockedIds.Num() > 0)
	{
		TArray<int32> Sorted = UnlockedIds.Array();
		Sorted.Sort();
		for (int32 Id : Sorted)
		{
			if (const FSharkAchievementDef* Def = FindDefById(Id))
			{
				const FString EvLine = FString::Printf(
					TEXT("{\"t\":\"event\",\"name\":\"%s\",\"frame\":%llu,\"earlier\":true}\n"),
					*SharkEscapeJsonStr(Def->EventName), FrameCounter);
				PendingReliableLines.Add(EvLine);
			}
		}
	}
}

void FSharkAchievementManager::SendPipeLine(const FString& JsonLine, bool bReliable)
{
	if (PipePath.IsEmpty())
	{
		return;
	}
	if (bReliable)
	{
		if (PendingReliableLines.Num() < 256)
		{
			PendingReliableLines.Add(JsonLine);
		}
		FlushPipeOutgoing();
	}
	else if (bPipeConnected)
	{
#if PLATFORM_WINDOWS
		FTCHARToUTF8 Utf8(*JsonLine);
		DWORD Written = 0;
		if (!::WriteFile(static_cast<HANDLE>(PipeHandle), Utf8.Get(), static_cast<DWORD>(Utf8.Length()), &Written, nullptr))
		{
			const DWORD Err = ::GetLastError();
			if (Err == ERROR_BROKEN_PIPE || Err == ERROR_NO_DATA || Err == ERROR_PIPE_NOT_CONNECTED)
			{
				ClosePipe();
			}
		}
#endif
	}
}

void FSharkAchievementManager::FlushPipeOutgoing()
{
#if PLATFORM_WINDOWS
	if (!bPipeConnected || PipeHandle == nullptr || PendingReliableLines.Num() == 0)
	{
		return;
	}

	while (PendingReliableLines.Num() > 0)
	{
		const FString& Line = PendingReliableLines[0];
		FTCHARToUTF8 Utf8(*Line);
		const DWORD Len = static_cast<DWORD>(Utf8.Length());
		DWORD Written = 0;
		const BOOL bOk = ::WriteFile(static_cast<HANDLE>(PipeHandle), Utf8.Get(), Len, &Written, nullptr);
		if (bOk && Written == Len)
		{
			PendingReliableLines.RemoveAt(0);
		}
		else
		{
			const DWORD Err = ::GetLastError();
			if (Err == ERROR_NO_DATA || Err == ERROR_PIPE_BUSY)
			{
				// Pipe buffer temporarily full; retry next tick without blocking!
				break;
			}
			// Broken pipe: keep message queued and reconnect later
			ClosePipe();
			break;
		}
	}
#endif
}

void FSharkAchievementManager::PollPipeIncoming()
{
#if PLATFORM_WINDOWS
	if (!bPipeConnected || PipeHandle == nullptr)
	{
		return;
	}

	DWORD BytesAvail = 0;
	if (!::PeekNamedPipe(static_cast<HANDLE>(PipeHandle), nullptr, 0, nullptr, &BytesAvail, nullptr))
	{
		const DWORD Err = ::GetLastError();
		if (Err == ERROR_BROKEN_PIPE || Err == ERROR_PIPE_NOT_CONNECTED)
		{
			ClosePipe();
		}
		return;
	}

	while (BytesAvail > 0)
	{
		char Buf[1024];
		const DWORD ToRead = FMath::Min<DWORD>(BytesAvail, sizeof(Buf) - 1);
		DWORD ReadBytes = 0;
		if (!::ReadFile(static_cast<HANDLE>(PipeHandle), Buf, ToRead, &ReadBytes, nullptr) || ReadBytes == 0)
		{
			break;
		}
		Buf[ReadBytes] = '\0';
		PipeReadBuffer += UTF8_TO_TCHAR(Buf);

		int32 NewlineIdx = INDEX_NONE;
		while (PipeReadBuffer.FindChar(TEXT('\n'), NewlineIdx))
		{
			const FString OneLine = PipeReadBuffer.Left(NewlineIdx).TrimStartAndEnd();
			PipeReadBuffer.RightChopInline(NewlineIdx + 1);
			if (OneLine.IsEmpty())
			{
				continue;
			}

			TSharedPtr<FJsonObject> Msg;
			TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(OneLine);
			if (FJsonSerializer::Deserialize(Reader, Msg) && Msg.IsValid())
			{
				FString Type;
				if (Msg->TryGetStringField(TEXT("t"), Type) && Type.Equals(TEXT("quiet"), ESearchCase::IgnoreCase))
				{
					bQuietToasts = true;
				}
			}
		}

		BytesAvail = 0;
		if (!::PeekNamedPipe(static_cast<HANDLE>(PipeHandle), nullptr, 0, nullptr, &BytesAvail, nullptr))
		{
			break;
		}
	}
#endif
}

void FSharkAchievementManager::SendPresenceIfChanged(const FString& NewPresence)
{
	if (PipePath.IsEmpty() || NewPresence.IsEmpty() || NewPresence == LastPresenceText)
	{
		return;
	}
	const double Now = FPlatformTime::Seconds();
	if (Now - LastPresenceTime < 5.0)
	{
		return;
	}
	LastPresenceText = NewPresence;
	LastPresenceTime = Now;
	const FString Line = FString::Printf(
		TEXT("{\"t\":\"presence\",\"text\":\"%s\"}\n"),
		*SharkEscapeJsonStr(NewPresence));
	SendPipeLine(Line, /*bReliable=*/false);
}

// ----------------------------------------------------------------------------
// Game State Observation (Read-Only Reflection, Zero Gameplay Interference)
// ----------------------------------------------------------------------------

bool FSharkAchievementManager::ReadIntProp(const UObject* Obj, FName PropName, int32& OutVal)
{
	if (!IsValid(Obj))
	{
		return false;
	}
	if (const FIntProperty* P = FindFProperty<FIntProperty>(Obj->GetClass(), PropName))
	{
		OutVal = P->GetPropertyValue_InContainer(Obj);
		return true;
	}
	return false;
}

bool FSharkAchievementManager::ReadBoolProp(const UObject* Obj, FName PropName, bool& OutVal)
{
	if (!IsValid(Obj))
	{
		return false;
	}
	if (const FBoolProperty* P = FindFProperty<FBoolProperty>(Obj->GetClass(), PropName))
	{
		OutVal = P->GetPropertyValue_InContainer(Obj);
		return true;
	}
	return false;
}

void FSharkAchievementManager::OnWorldReady(UWorld* World)
{
	if (!bInitialized || !IsValid(World) || !World->IsGameWorld())
	{
		return;
	}

	ActiveWorld = World;
	LastCareerIdx = -1;
	bPrevSuccess = false;
	bPrevBonusFound = false;
	PollAccumSec = 0.0f;

	EnsureOverlayAttached();
}

void FSharkAchievementManager::Tick(float DeltaTime)
{
	if (!bInitialized)
	{
		return;
	}

	++FrameCounter;

	// Optional QA env test trigger (100% inactive during normal play)
	static bool bTestChecked = false;
	static double TestStartSec = -1.0;
	static FString PendingTestEv;
	if (!bTestChecked)
	{
		bTestChecked = true;
		PendingTestEv = FPlatformMisc::GetEnvironmentVariable(TEXT("SHARK_TEST_ACHIEVEMENT")).TrimStartAndEnd();
		if (!PendingTestEv.IsEmpty())
		{
			TestStartSec = FPlatformTime::Seconds();
		}
	}
	else if (!PendingTestEv.IsEmpty() && bOverlayAdded && (FPlatformTime::Seconds() - TestStartSec) >= 2.5)
	{
		const FString CopyEv = PendingTestEv;
		PendingTestEv.Reset();
		TArray<FString> Parts;
		CopyEv.ParseIntoArray(Parts, TEXT(","), true);
		for (const FString& Part : Parts)
		{
			if (const FSharkAchievementDef* Def = FindDefByEvent(Part.TrimStartAndEnd()))
			{
				SendPipeLine(FString::Printf(
					TEXT("{\"t\":\"event\",\"name\":\"%s\",\"frame\":%llu}\n"),
					*SharkEscapeJsonStr(Def->EventName), FrameCounter), true);
				EnqueueToast(*Def);
			}
		}
	}

	// RecompLauncher pipe housekeeping (cheap / non-blocking)
	if (!PipePath.IsEmpty())
	{
		if (!bPipeConnected)
		{
			TryConnectPipe();
		}
		if (bPipeConnected)
		{
			PollPipeIncoming();
			FlushPipeOutgoing();
		}
	}

	// Keep Slate toast animation smooth at full framerate when active
	if (OverlayWidget.IsValid())
	{
		OverlayWidget->AdvanceAnimation(DeltaTime);
	}

	// Poll read-only game state at 5 Hz (every 0.20s — negligible CPU)
	PollAccumSec += DeltaTime;
	if (PollAccumSec < 0.20f)
	{
		return;
	}
	PollAccumSec = 0.0f;

	UWorld* World = ActiveWorld.Get();
	if (!IsValid(World) && GEngine)
	{
		for (const FWorldContext& Ctx : GEngine->GetWorldContexts())
		{
			if (Ctx.WorldType == EWorldType::Game && IsValid(Ctx.World()))
			{
				World = Ctx.World();
				ActiveWorld = World;
				break;
			}
		}
	}

	if (IsValid(World))
	{
		EnsureOverlayAttached();
		PollWorldState(World);
	}

	if (bSaveDirty)
	{
		SaveLocalUnlocks();
		bSaveDirty = false;
	}
}

void FSharkAchievementManager::PollWorldState(UWorld* World)
{
	if (!IsValid(World))
	{
		return;
	}

	const FString WorldName = World->GetName();
	const bool bIsMainMenu = WorldName.Contains(TEXT("MainMenu"));

	// 1. Read BP_SharkGameMode career mission state (live underwater triggers!)
	int32 CareerIdx = -1;
	bool bSuccess = false;
	bool bBonusFound = false;
	if (const AGameModeBase* GM = World->GetAuthGameMode())
	{
		ReadIntProp(GM, FName(TEXT("CareerIdx")), CareerIdx);
		ReadBoolProp(GM, FName(TEXT("Success")), bSuccess);
		ReadBoolProp(GM, FName(TEXT("BonusFound")), bBonusFound);
	}

	if (!bIsMainMenu)
	{
		LastCareerIdx = CareerIdx;

		// Update RecompLauncher Rich Presence
		if (CareerIdx >= 0 && CareerIdx <= 7)
		{
			SendPresenceIfChanged(FString::Printf(TEXT("Career Mission %d: %s"), CareerIdx + 1, *PrettyMapTitle(WorldName)));
		}
		else
		{
			SendPresenceIfChanged(FString::Printf(TEXT("Free Dive: %s"), *PrettyMapTitle(WorldName)));
		}

		// Live Secret Found trigger (instant popup underwater the moment diver grabs the secret!)
		if (CareerIdx >= 0 && CareerIdx <= 5 && bBonusFound && !bPrevBonusFound)
		{
			const int32 SecretAchId = 9 + CareerIdx; // IDs 9..14 map to CareerIdx 0..5
			UnlockAchievement(SecretAchId, /*bFromSave=*/false);
		}
		bPrevBonusFound = bBonusFound;

		// Live Career Mission Completed trigger (instant popup when mission succeeds!)
		if (CareerIdx >= 0 && CareerIdx <= 7 && bSuccess && !bPrevSuccess)
		{
			const int32 MissionAchId = 1 + CareerIdx; // IDs 1..8 map to CareerIdx 0..7
			UnlockAchievement(MissionAchId, /*bFromSave=*/false);
		}
		bPrevSuccess = bSuccess;
	}
	else
	{
		SendPresenceIfChanged(TEXT("Main Menu"));
	}

	// 2. Read BP_SharkHUD persistent career progress (CarLvl, CarBon) to sync existing saves
	//    and catch any mission/secret persisted across map transitions!
	if (APlayerController* PC = World->GetFirstPlayerController())
	{
		if (const AHUD* HUD = PC->GetHUD())
		{
			int32 CarLvl = -1;
			int32 CarBon = -1;
			if (ReadIntProp(HUD, FName(TEXT("CarLvl")), CarLvl) && ReadIntProp(HUD, FName(TEXT("CarBon")), CarBon))
			{
				if (!bInitialCareerSaveSynced)
				{
					bInitialCareerSaveSynced = true;
					LastSeenCarLvl = CarLvl;
					LastSeenCarBon = CarBon;

					// Existing career save loaded at startup -> sync silently (no toast spam; Casual/earlier on pipe)
					if (CarLvl > 0 || CarBon > 0)
					{
						SendPipeLine(FString::Printf(TEXT("{\"t\":\"save_loaded\",\"frame\":%llu}\n"), FrameCounter), true);
						for (int32 m = 0; m < FMath::Clamp(CarLvl, 0, 8); ++m)
						{
							UnlockAchievement(1 + m, /*bFromSave=*/true);
						}
						for (int32 b = 0; b < 6; ++b)
						{
							if ((CarBon & (1 << b)) != 0)
							{
								UnlockAchievement(9 + b, /*bFromSave=*/true);
							}
						}
						CheckMasteryUnlocks(/*bFromSave=*/true);
					}
				}
				else
				{
					// Detect live increments in CarLvl / CarBon (backup catch if player returned to menu quickly)
					if (CarLvl > LastSeenCarLvl)
					{
						for (int32 m = FMath::Max(0, LastSeenCarLvl); m < FMath::Clamp(CarLvl, 0, 8); ++m)
						{
							UnlockAchievement(1 + m, /*bFromSave=*/false);
						}
						LastSeenCarLvl = CarLvl;
					}
					else if (CarLvl < LastSeenCarLvl)
					{
						// Player clicked Reset Career: update watermark without revoking unlocked achievements
						LastSeenCarLvl = CarLvl;
					}

					const int32 NewBits = (CarBon & ~FMath::Max(0, LastSeenCarBon)) & 0x3F;
					if (NewBits != 0)
					{
						for (int32 b = 0; b < 6; ++b)
						{
							if ((NewBits & (1 << b)) != 0)
							{
								UnlockAchievement(9 + b, /*bFromSave=*/false);
							}
						}
					}
					LastSeenCarBon = CarBon;
				}
			}
		}
	}
}

void FSharkAchievementManager::UnlockAchievement(int32 AchievementId, bool bFromSave)
{
	const FSharkAchievementDef* Def = FindDefById(AchievementId);
	if (!Def)
	{
		return;
	}

	const bool bAlreadyUnlocked = UnlockedIds.Contains(AchievementId);

	// Always emit live event on RecompLauncher pipe (SPEC: re-earning live upgrades Casual -> Ranked; duplicate unlocks are idempotent)
	if (bFromSave)
	{
		if (!bAlreadyUnlocked)
		{
			SendPipeLine(FString::Printf(
				TEXT("{\"t\":\"event\",\"name\":\"%s\",\"frame\":%llu,\"earlier\":true}\n"),
				*SharkEscapeJsonStr(Def->EventName), FrameCounter), /*bReliable=*/true);
		}
	}
	else
	{
		SendPipeLine(FString::Printf(
			TEXT("{\"t\":\"event\",\"name\":\"%s\",\"frame\":%llu}\n"),
			*SharkEscapeJsonStr(Def->EventName), FrameCounter), /*bReliable=*/true);
	}

	if (bAlreadyUnlocked)
	{
		return;
	}

	UnlockedIds.Add(AchievementId);
	bSaveDirty = true;

	UE_LOG(LogSharkHydrator, Log, TEXT("[SharkAchievements] UNLOCKED #%d '%s' (%d pts, fromSave=%d)"),
		Def->Id, Def->Title, Def->Points, bFromSave ? 1 : 0);

	if (!bFromSave)
	{
		EnqueueToast(*Def);
	}

	if (!Def->bIsMastery)
	{
		CheckMasteryUnlocks(bFromSave);
	}
}

void FSharkAchievementManager::CheckMasteryUnlocks(bool bFromSave)
{
	// ID 15: Master Diver — all 8 career missions (IDs 1..8)
	if (!UnlockedIds.Contains(15))
	{
		bool bAllMissions = true;
		for (int32 id = 1; id <= 8; ++id)
		{
			if (!UnlockedIds.Contains(id))
			{
				bAllMissions = false;
				break;
			}
		}
		if (bAllMissions)
		{
			UnlockAchievement(15, bFromSave);
		}
	}

	// ID 16: Treasure Seeker — all 6 hidden career secrets (IDs 9..14)
	if (!UnlockedIds.Contains(16))
	{
		bool bAllSecrets = true;
		for (int32 id = 9; id <= 14; ++id)
		{
			if (!UnlockedIds.Contains(id))
			{
				bAllSecrets = false;
				break;
			}
		}
		if (bAllSecrets)
		{
			UnlockAchievement(16, bFromSave);
		}
	}
}

// ----------------------------------------------------------------------------
// Slate Viewport Overlay
// ----------------------------------------------------------------------------

void FSharkAchievementManager::EnsureOverlayAttached()
{
	if (bOverlayAdded || !GEngine || !GEngine->GameViewport || !FSlateApplication::IsInitialized())
	{
		return;
	}

	if (!OverlayWidget.IsValid())
	{
		OverlayWidget = SNew(SSharkAchievementOverlay);
	}

	GEngine->GameViewport->AddViewportWidgetContent(OverlayWidget.ToSharedRef(), 250);
	bOverlayAdded = true;
}

void FSharkAchievementManager::RemoveOverlay()
{
	if (bOverlayAdded && OverlayWidget.IsValid() && GEngine && GEngine->GameViewport)
	{
		GEngine->GameViewport->RemoveViewportWidgetContent(OverlayWidget.ToSharedRef());
	}
	bOverlayAdded = false;
	OverlayWidget.Reset();
}

void FSharkAchievementManager::EnqueueToast(const FSharkAchievementDef& Def)
{
	if (bQuietToasts)
	{
		return;
	}
	EnsureOverlayAttached();
	if (!OverlayWidget.IsValid())
	{
		return;
	}

	SSharkAchievementOverlay::FToastItem Item;
	Item.BadgeCode = BadgeCodeForDef(Def);
	Item.CategoryTag = Def.bIsMastery
		? TEXT("MASTERY ACHIEVEMENT UNLOCKED")
		: (Def.bIsSecret ? TEXT("SECRET ACHIEVEMENT UNLOCKED") : TEXT("ACHIEVEMENT UNLOCKED"));
	Item.Title = Def.Title;
	Item.Description = Def.Description;
	Item.Points = Def.Points;
	Item.UnlockedTotal = FMath::Max(1, UnlockedIds.Num());
	Item.TotalCount = GSharkAchievementCount;
	Item.bIsSecret = Def.bIsSecret;
	Item.bIsMastery = Def.bIsMastery;

	OverlayWidget->Enqueue(Item);
}
