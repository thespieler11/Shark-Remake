#pragma once

#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstdlib>
#include <string>

/**
 * Pure, dependency-free QA seabed-snap option parsing, pitch selection, hit filtering,
 * and placement math. Kept free of Unreal headers so standalone C++17 unit tests can
 * include this header directly with SHARK_STARTMAP_QA_MATH_ONLY defined.
 */
namespace SharkQaSnap
{
	struct FQaSnapOptions
	{
		bool bSnapEnabled = false;
		bool bHasX = false;
		bool bHasY = false;
		bool bHasZ = false;
		bool bHasPitch = false;
		bool bHasYaw = false;
		double X = 0.0;
		double Y = 0.0;
		double Z = 0.0;
		double Pitch = 0.0;
		double Yaw = 0.0;
	};

	struct FSnapPlacement
	{
		double TargetCamZ = 0.0;
		double TargetPawnZ = 0.0;
	};

	inline std::string TrimAscii(const std::string& S)
	{
		size_t Start = 0;
		while (Start < S.size() && std::isspace(static_cast<unsigned char>(S[Start])))
		{
			++Start;
		}
		size_t End = S.size();
		while (End > Start && std::isspace(static_cast<unsigned char>(S[End - 1])))
		{
			--End;
		}
		return S.substr(Start, End - Start);
	}

	inline std::string ToLowerAscii(const std::string& S)
	{
		std::string Out;
		Out.reserve(S.size());
		for (unsigned char Ch : S)
		{
			Out.push_back(static_cast<char>(std::tolower(Ch)));
		}
		return Out;
	}

	inline bool TryParseFiniteDouble(const std::string& Raw, double& OutVal)
	{
		const std::string Trimmed = TrimAscii(Raw);
		if (Trimmed.empty())
		{
			return false;
		}
		char* EndPtr = nullptr;
		const double Parsed = std::strtod(Trimmed.c_str(), &EndPtr);
		if (EndPtr == Trimmed.c_str() || !std::isfinite(Parsed))
		{
			return false;
		}
		while (EndPtr && *EndPtr != '\0')
		{
			if (!std::isspace(static_cast<unsigned char>(*EndPtr)))
			{
				return false;
			}
			++EndPtr;
		}
		OutVal = Parsed;
		return true;
	}

	/**
	 * Parse ?-separated (or &-separated) StartMapOpts tokens for qasnap=1 and qax/qay/qaz/qap/qaw.
	 * qasnap is enabled strictly when qasnap=1 (or qasnap=true); absent or qasnap=0 keeps it disabled.
	 */
	inline FQaSnapOptions ParseStartMapOptions(const std::string& Opts)
	{
		FQaSnapOptions Out;
		size_t Pos = 0;
		while (Pos < Opts.size())
		{
			size_t Next = Opts.find_first_of("?&", Pos);
			if (Next == std::string::npos)
			{
				Next = Opts.size();
			}
			const std::string Token = TrimAscii(Opts.substr(Pos, Next - Pos));
			Pos = (Next < Opts.size()) ? (Next + 1) : Opts.size();
			if (Token.empty())
			{
				continue;
			}

			const size_t Eq = Token.find('=');
			if (Eq == std::string::npos)
			{
				continue;
			}
			const std::string Key = ToLowerAscii(TrimAscii(Token.substr(0, Eq)));
			const std::string Val = TrimAscii(Token.substr(Eq + 1));
			if (Key.empty() || Val.empty())
			{
				continue;
			}

			if (Key == "qasnap")
			{
				const std::string LowVal = ToLowerAscii(Val);
				double Num = 0.0;
				if (LowVal == "1" || LowVal == "true")
				{
					Out.bSnapEnabled = true;
				}
				else if (LowVal == "0" || LowVal == "false")
				{
					Out.bSnapEnabled = false;
				}
				else if (TryParseFiniteDouble(LowVal, Num))
				{
					Out.bSnapEnabled = (Num >= 0.5);
				}
			}
			else if (Key == "qax")
			{
				double V = 0.0;
				if (TryParseFiniteDouble(Val, V))
				{
					Out.bHasX = true;
					Out.X = V;
				}
			}
			else if (Key == "qay")
			{
				double V = 0.0;
				if (TryParseFiniteDouble(Val, V))
				{
					Out.bHasY = true;
					Out.Y = V;
				}
			}
			else if (Key == "qaz")
			{
				double V = 0.0;
				if (TryParseFiniteDouble(Val, V))
				{
					Out.bHasZ = true;
					Out.Z = V;
				}
			}
			else if (Key == "qap")
			{
				double V = 0.0;
				if (TryParseFiniteDouble(Val, V))
				{
					Out.bHasPitch = true;
					Out.Pitch = V;
				}
			}
			else if (Key == "qaw")
			{
				double V = 0.0;
				if (TryParseFiniteDouble(Val, V))
				{
					Out.bHasYaw = true;
					Out.Yaw = V;
				}
			}
		}
		return Out;
	}

	/**
	 * Keep camera pitch level within [-5.0, 0.0] degrees:
	 * use RequestedPitch when explicitly provided and within [-5, 0], otherwise 0.0.
	 */
	inline double SelectSnapPitch(bool bHasPitch, double RequestedPitch)
	{
		if (bHasPitch && std::isfinite(RequestedPitch) && RequestedPitch >= -5.0 && RequestedPitch <= 0.0)
		{
			return RequestedPitch;
		}
		return 0.0;
	}

	/**
	 * Place the camera TargetAboveSeabedCm (default 150 cm = 1.5 m) above seabed HitZ,
	 * subtracting CamOffsetZ (31 cm on BP_Diver) to obtain Pawn Z.
	 * On ultra-shallow seabeds where HitZ + 150 cm would approach/breach the water surface
	 * (or BP_Diver's WaterZ - 22 cm buoyancy deadzone), clamp TargetCamZ to WaterSurfaceZ - 25 cm
	 * (keeping at least MinClearanceCm = 35 cm above HitZ).
	 */
	inline FSnapPlacement ComputeSnapPlacement(
		double HitZ,
		double WaterSurfaceZ = 37.5,
		double CamOffsetZ = 31.0,
		double TargetAboveSeabedCm = 150.0,
		double SubmergedMarginCm = 25.0,
		double MinClearanceCm = 35.0)
	{
		const double SafeCamOffset = std::isfinite(CamOffsetZ) ? CamOffsetZ : 31.0;
		const double DesiredCamZ = HitZ + TargetAboveSeabedCm;
		double TargetCamZ = DesiredCamZ;
		if (std::isfinite(WaterSurfaceZ))
		{
			const double MaxSubmergedCamZ = WaterSurfaceZ - SubmergedMarginCm;
			if (TargetCamZ > MaxSubmergedCamZ)
			{
				TargetCamZ = std::max(HitZ + MinClearanceCm, MaxSubmergedCamZ);
			}
		}
		return { TargetCamZ, TargetCamZ - SafeCamOffset };
	}

	/** True only when HitZ is finite and strictly below WaterSurfaceZ - SurfaceMarginCm (default 10 cm). */
	inline bool IsValidSeabedHitZ(double HitZ, double WaterSurfaceZ = 37.5, double SurfaceMarginCm = 10.0)
	{
		return std::isfinite(HitZ) && std::isfinite(WaterSurfaceZ) && (HitZ < (WaterSurfaceZ - SurfaceMarginCm));
	}

	/** Reject non-seabed water planes, skyboxes, invisible bounds, edge mirrors, OOB backdrops, and wildlife/diver actors. */
	inline bool IsIgnoredSurfaceOrNonSeabedName(const std::string& RawName)
	{
		if (RawName.empty())
		{
			return false;
		}
		const std::string Low = ToLowerAscii(RawName);
		static const char* IgnoredSubstrings[] = {
			"watersurface",
			"watertop",
			"watergrid",
			"waterplane",
			"skybox",
			"skysphere",
			"edgemirror",
			"sharkoobbackdrop",
			"playerbounds",
			"blockingvolume",
			"marinesnow",
			"bubbles",
			"plankton",
			"lightshaft",
			"bp_shark",
			"bp_fish",
			"bp_diver",
		};
		for (const char* Sub : IgnoredSubstrings)
		{
			if (Low.find(Sub) != std::string::npos)
			{
				return true;
			}
		}
		return false;
	}
}

#ifndef SHARK_STARTMAP_QA_MATH_ONLY

#include "CoreMinimal.h"

class AGameModeBase;
class APawn;
class APlayerController;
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
 * zero PPV scans, zero line traces, zero UI/menu touches) when -StartMap= is not passed.
 *
 * Also supports scratch-only QA options strictly gated on -StartMap=:
 *   -StartMapOpts="...qasnap=1..." (downward seabed line-trace snap; camera 1.5 m above seabed)
 *   -StartMapGamma=<float>         (clamped [1.0, 5.0], enforces GEngine->DisplayGamma)
 *   -StartMapExposureBias=<float>  (clamped [-4.0, 6.0], overrides PPV AutoExposureBias)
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

	void ResetWorldSnapState();
	void TryTriggerStartMapRedirect(UWorld* World);
	void ApplyQaBrightnessOverrides(UWorld* World);
	void UpdateSeabedSnap(UWorld* World);
	bool PerformSeabedLineTrace(
		UWorld* World,
		double TraceX,
		double TraceY,
		double WaterSurfaceZ,
		APawn* IgnorePawn,
		double& OutHitZ,
		FString& OutHitActorName) const;
	void HoldSnappedPawn(APlayerController* PC, APawn* Pawn);
	void EmitTelemetryLine(UWorld* World, const FString& NormMapName, const FPlayableMapBoundsEntry* MapEntry, const FSharkMurkQaTelemetry* MurkTelemetry);

	bool bStartMapSessionActive = false;
	bool bStartMapPending = false;
	bool bStartMapTriggered = false;
	int32 StartMapMenuTickCount = 0;

	FString StartMapPackagePath;
	FString StartMapNormalizedName;
	FString StartMapOptions;

	// Optional scratch-only seabed snap options & per-world runtime state (ONLY active when -StartMap= AND qasnap=1).
	SharkQaSnap::FQaSnapOptions SnapOpts;
	bool bSnapHit = false;
	bool bSnapLogged = false;
	bool bSnappedThisTick = false;
	double SnapHitZ = 0.0;
	double SnapCamOffsetZ = 31.0;
	FString SnapHitActorName;
	FVector SnappedPawnLoc = FVector::ZeroVector;
	FRotator SnappedControlRot = FRotator::ZeroRotator;
	double LastSnapTraceElapsedSec = -10.0;
	int32 SnapTraceAttempts = 0;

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

#endif // SHARK_STARTMAP_QA_MATH_ONLY
