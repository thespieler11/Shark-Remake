#pragma once

#include "CoreMinimal.h"

class UWorld;

/**
 * Optional snapshot provided by FSharkBoundaryMurkController (when present on the lane branch).
 * Left null on a v1.0.12 (5f513b8) "before" scratch build so this QA logger drops in cleanly
 * with zero dependency on SharkBoundaryMurk.h.
 */
struct FSharkMurkQaTelemetry
{
	bool bControllerActive = false;
	bool bBoundsValid = false;
	FString BoundsSource;
	double MinX = 0.0;
	double MaxX = 0.0;
	double MinY = 0.0;
	double MaxY = 0.0;
	double DistanceCm = 0.0;
	double BandU = 0.0;
	double EdgeT = 0.0;
	bool bClamping = false;
	double EffectiveWallM = 0.0;
	double OverhangM = 0.0;
};

/**
 * Scratch-only CLI direct-map launch hook (-StartMap= / -StartMapOpts=) and 1 Hz file telemetry
 * logger (<ProjectSavedDir>/QA/murk_qa.txt) for UE 5.8 Win64 Shipping QA captures.
 *
 * Strictly gated on -StartMap=<PlayableMap>: completely inert (zero file I/O, zero overrides,
 * zero PPV scans, zero UI/menu touches) when -StartMap= is not passed on the command line.
 *
 * Also supports scratch-only brightness/exposure QA overrides strictly gated on -StartMap=:
 *   -StartMapGamma=<float>        (clamped [1.0, 5.0], enforces GEngine->DisplayGamma)
 *   -StartMapExposureBias=<float> (clamped [-4.0, 6.0], overrides PPV AutoExposureBias)
 */
class FSharkStartMapQA
{
public:
	FSharkStartMapQA() = default;
	~FSharkStartMapQA() = default;

	/** Parse -StartMap=, -StartMapOpts=, and gated QA overrides from FCommandLine::Get(). */
	void InitializeFromCommandLine();

	/** Reset all state on module shutdown. */
	void Shutdown();

	/** True only when -StartMap= matched one of the 16 playable maps. */
	bool IsActive() const { return bStartMapSessionActive; }

	/** Normalize raw package/world name ("/Game/Shark/Maps/UEDPIE_0_L_RockGate.L_RockGate" -> "L_RockGate"). */
	static FString NormalizeMapName(const FString& RawName);

	/** Called from FWorldDelegates::OnWorldPostActorTick (after Blueprint & boundary-murk ticks). */
	void OnWorldPostActorTick(UWorld* World, float DeltaSeconds, const FSharkMurkQaTelemetry* MurkTelemetry);

public:
	struct FPlayableMapBoundsEntry
	{
		const TCHAR* MapName;
		double MinX;
		double MaxX;
		double MinY;
		double MaxY;
	};

private:
	static const FPlayableMapBoundsEntry* FindPlayableMapEntry(const FString& NormalizedMapName);
	static FString ResolveWorldMapName(UWorld* World);
	static FString GetQaLogFilePath();
	void AppendQaLogLine(const FString& Line);

	void TryTriggerStartMapRedirect(UWorld* World);
	void ApplyQaBrightnessOverrides(UWorld* World);
	void EmitTelemetryLine(UWorld* World, const FString& NormMapName, const FPlayableMapBoundsEntry* MapEntry, const FSharkMurkQaTelemetry* MurkTelemetry);

	bool bStartMapSessionActive = false;
	bool bStartMapPending = false;
	bool bStartMapTriggered = false;
	int32 StartMapMenuTickCount = 0;

	FString StartMapPackagePath;
	FString StartMapNormalizedName;
	FString StartMapOptions;

	// Optional scratch-only brightness overrides (ONLY parsed when -StartMap= is active).
	bool bHasGammaOverride = false;
	float GammaOverride = 2.2f;
	bool bHasExposureBiasOverride = false;
	float ExposureBiasOverride = 0.0f;

	// Per-world 1 Hz QA log timer.
	TWeakObjectPtr<UWorld> TrackedWorld;
	double WorldElapsedSec = 0.0;
	double LastLogElapsedSec = -10.0;
	bool bQaDirCreated = false;
};
