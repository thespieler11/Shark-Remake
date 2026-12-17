#pragma once

#include "CoreMinimal.h"

class UWorld;
class SSharkAchievementOverlay;

struct FSharkAchievementDef
{
	int32 Id;
	const TCHAR* EventName;
	const TCHAR* Title;
	const TCHAR* Description;
	int32 Points;
	bool bIsSecret;
	bool bIsMastery;
};

/**
 * Self-contained, zero-interference RetroAchievements / RecompAchievements manager.
 *
 * - Read-only reflection observer on BP_SharkGameMode (CareerIdx, Success, BonusFound)
 *   and BP_SharkHUD (CarLvl, CarBon). Never mutates gameplay actors, Blueprints, or saves.
 * - Speaks RecompAchievements SPEC v1 JSON-lines over RL_SESSION local pipe when launched
 *   via RecompLauncher (silently dormant when launched standalone).
 * - Renders a click-through (HitTestInvisible) RetroAchievements-style Slate slide-in toast
 *   in the top-right corner unless RecompLauncher sends {"t":"quiet"}.
 * - Persists unlocked achievements cleanly in Saved/SaveGames/SharkAchievements.json.
 */
class FSharkAchievementManager
{
public:
	FSharkAchievementManager();
	~FSharkAchievementManager();

	void Initialize(const FString& InVersion);
	void Shutdown();

	void OnWorldReady(UWorld* World);
	void Tick(float DeltaTime);

private:
	// Persistence (Saved/SaveGames/SharkAchievements.json)
	FString GetSaveFilePath() const;
	void LoadLocalUnlocks();
	void SaveLocalUnlocks() const;

	// RecompAchievements SPEC v1 local pipe client (RL_SESSION)
	void TryConnectPipe();
	void ClosePipe();
	void SendPipeLine(const FString& JsonLine, bool bReliable);
	void FlushPipeOutgoing();
	void PollPipeIncoming();
	void SendHello();
	void SendPresenceIfChanged(const FString& NewPresence);

	// Game state polling (read-only reflection)
	void PollWorldState(UWorld* World);
	void UnlockAchievement(int32 AchievementId, bool bFromSave);
	void CheckMasteryUnlocks(bool bFromSave);
	const FSharkAchievementDef* FindDefById(int32 AchievementId) const;
	const FSharkAchievementDef* FindDefByEvent(const FString& EventName) const;

	// Slate click-through toast overlay
	void EnsureOverlayAttached();
	void RemoveOverlay();
	void EnqueueToast(const FSharkAchievementDef& Def);

	// Helper reflection readers
	static bool ReadIntProp(const UObject* Obj, FName PropName, int32& OutVal);
	static bool ReadBoolProp(const UObject* Obj, FName PropName, bool& OutVal);

private:
	bool bInitialized = false;
	FString GameVersion = TEXT("1.0.13");
	uint64 FrameCounter = 0;

	// Local unlocked IDs
	TSet<int32> UnlockedIds;
	bool bSaveDirty = false;

	// Session state tracking (read-only change detection)
	TWeakObjectPtr<UWorld> ActiveWorld;
	int32 LastCareerIdx = -1;
	bool bPrevSuccess = false;
	bool bPrevBonusFound = false;
	int32 LastSeenCarLvl = -1;
	int32 LastSeenCarBon = -1;
	bool bInitialCareerSaveSynced = false;
	float PollAccumSec = 0.0f;

	// RecompLauncher pipe state
	FString PipePath;
	void* PipeHandle = nullptr; // HANDLE on Windows (INVALID_HANDLE_VALUE / nullptr when closed)
	bool bPipeConnected = false;
	bool bQuietToasts = false;
	double LastPipeRetryTime = -100.0;
	double LastPresenceTime = -100.0;
	FString LastPresenceText;
	TArray<FString> PendingReliableLines;
	FString PipeReadBuffer;

	// Slate toast widget
	TSharedPtr<SSharkAchievementOverlay> OverlayWidget;
	bool bOverlayAdded = false;
};
