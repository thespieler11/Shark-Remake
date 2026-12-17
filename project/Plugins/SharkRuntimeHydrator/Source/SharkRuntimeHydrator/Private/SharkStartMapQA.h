#pragma once

#ifndef SHARK_ENABLE_STARTMAP_QA
#define SHARK_ENABLE_STARTMAP_QA 0
#endif

#if defined(SHARK_STARTMAP_QA_MATH_ONLY) || SHARK_ENABLE_STARTMAP_QA

#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <string>
#include <vector>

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
	 * Keep camera pitch within [-15.0, 0.0] degrees (allowing slight downward tilt so the seabed is in frame):
	 * when explicitly provided and finite, keep RequestedPitch in [-15.0, 0.0], clamping < -15.0 to -15.0
	 * and > 0.0 to 0.0; when absent or non-finite, return 0.0.
	 */
	inline double SelectSnapPitch(bool bHasPitch, double RequestedPitch)
	{
		if (!bHasPitch || !std::isfinite(RequestedPitch))
		{
			return 0.0;
		}
		if (RequestedPitch < -15.0)
		{
			return -15.0;
		}
		if (RequestedPitch > 0.0)
		{
			return 0.0;
		}
		return RequestedPitch;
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

	/** Reject engine primitive / basic-shape static meshes (e.g. /Engine/BasicShapes/Cube) that are never seabed terrain. */
	inline bool IsEnginePrimitiveMeshNameOrPath(const std::string& MeshName, const std::string& MeshPackagePath = std::string())
	{
		if (!MeshPackagePath.empty())
		{
			const std::string LowPkg = ToLowerAscii(TrimAscii(MeshPackagePath));
			if (LowPkg.rfind("/engine/", 0) == 0
				|| LowPkg.find("/engine/basicshapes") != std::string::npos
				|| LowPkg.find("/engine/editormeshes") != std::string::npos
				|| LowPkg.find("/engine/enginemeshes") != std::string::npos)
			{
				return true;
			}
		}

		if (!MeshName.empty())
		{
			const std::string LowMesh = ToLowerAscii(TrimAscii(MeshName));
			static const char* EnginePrimitiveNames[] = {
				"cube",
				"plane",
				"sphere",
				"cylinder",
				"cone",
				"box",
				"editorcube",
				"editorplane",
				"editorsphere",
				"editorcylinder",
				"editorcone",
				"shape_cube",
				"shape_plane",
				"shape_sphere",
				"shape_cylinder",
				"shape_cone",
				"1m_cube",
				"sm_cube",
				"sm_plane",
				"sm_sphere",
				"sm_cylinder",
				"sm_cone",
			};
			for (const char* Prim : EnginePrimitiveNames)
			{
				if (LowMesh == Prim)
				{
					return true;
				}
			}
		}

		return false;
	}

	/** Reject non-seabed water planes, skyboxes, abyss/backdrops, invisible bounds, volumes, edge mirrors, OOB geometry, and wildlife/diver actors. */
	inline bool IsIgnoredSurfaceOrNonSeabedName(const std::string& RawName)
	{
		if (RawName.empty())
		{
			return false;
		}
		const std::string Low = ToLowerAscii(TrimAscii(RawName));
		if (Low == "sky" || Low.rfind("sky_", 0) == 0)
		{
			return true;
		}
		static const char* IgnoredSubstrings[] = {
			"watersurface",
			"watertop",
			"watergrid",
			"waterplane",
			"skybox",
			"skysphere",
			"skydome",
			"stormsky",
			"bp_sky",
			"edgemirror",
			"cand75edgemirror",
			"sharkoobbackdrop",
			"oobbackdrop",
			"backdrop",
			"abyss",
			"skirt",
			"playerbounds",
			"blockingvolume",
			"postprocessvolume",
			"triggervolume",
			"physicsvolume",
			"killzvolume",
			"navmeshbounds",
			"boundsbox",
			"boundswall",
			"invisiblewall",
			"collisionbox",
			"marinesnow",
			"bubbles",
			"plankton",
			"lightshaft",
			"diverexhale",
			"bp_storm",
			"bp_shark",
			"bp_fish",
			"bp_critter",
			"bp_diver",
			"previewshark",
			"bloodcloud",
			"hiddenthirdparty",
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

	/**
	 * Positively identify hydrated seabed terrain meshes matching the hydrator / level naming conventions:
	 *   - SM_<Map>_Terrain (all 15 standard playable maps) under /Game/Shark/Levels/<Map>/Terrain/
	 *   - SM_CaribicWreck_TerrainNoHull / FMesh_B5_TerrainNoHull (L_CaribicWreck)
	 * Always rejects engine primitives (Cube/Plane/etc.) and ignored non-seabed names (EdgeMirror, OobBackdrop, etc.).
	 */
	inline bool IsHydratedTerrainMeshNameOrPath(const std::string& MeshName, const std::string& MeshPackagePath = std::string())
	{
		if (IsEnginePrimitiveMeshNameOrPath(MeshName, MeshPackagePath))
		{
			return false;
		}
		if (IsIgnoredSurfaceOrNonSeabedName(MeshName) || IsIgnoredSurfaceOrNonSeabedName(MeshPackagePath))
		{
			return false;
		}
		const std::string LowName = ToLowerAscii(TrimAscii(MeshName));
		const std::string LowPkg = ToLowerAscii(TrimAscii(MeshPackagePath));

		if (LowName.find("_terrain") != std::string::npos
			|| LowName.find("terrainnohull") != std::string::npos
			|| LowName == "terrain")
		{
			return true;
		}
		if (LowPkg.find("/terrain/") != std::string::npos)
		{
			return true;
		}
		return false;
	}

	enum class EHitCategory
	{
		Ignored = 0,
		OtherWorldGeo = 1,
		TerrainSeabed = 2,
	};

	/** Classify a downward trace hit into Ignored, OtherWorldGeo, or TerrainSeabed. */
	inline EHitCategory ClassifySnapHit(
		const std::string& ActorName,
		const std::string& ClassName,
		const std::string& CompName,
		const std::string& MeshName,
		const std::string& MeshPackagePath,
		bool bHasIgnoredTag,
		bool bIsPawnOrVolume,
		bool bIsHiddenOrInvisible,
		bool bHasTerrainTag = false)
	{
		if (bIsPawnOrVolume || bHasIgnoredTag || bIsHiddenOrInvisible)
		{
			return EHitCategory::Ignored;
		}
		if (IsEnginePrimitiveMeshNameOrPath(MeshName, MeshPackagePath))
		{
			return EHitCategory::Ignored;
		}
		if (IsIgnoredSurfaceOrNonSeabedName(ActorName)
			|| IsIgnoredSurfaceOrNonSeabedName(ClassName)
			|| IsIgnoredSurfaceOrNonSeabedName(CompName)
			|| IsIgnoredSurfaceOrNonSeabedName(MeshName)
			|| IsIgnoredSurfaceOrNonSeabedName(MeshPackagePath))
		{
			return EHitCategory::Ignored;
		}
		if (bHasTerrainTag || IsHydratedTerrainMeshNameOrPath(MeshName, MeshPackagePath))
		{
			return EHitCategory::TerrainSeabed;
		}
		return EHitCategory::OtherWorldGeo;
	}

	struct FTraceHitCandidate
	{
		double HitZ = 0.0;
		EHitCategory Category = EHitCategory::Ignored;
		std::string ActorName;
		std::string ComponentName;
	};

	struct FSeabedSelectionResult
	{
		bool bFound = false;
		int32_t SelectedIndex = -1;
		int32_t TotalCandidates = 0;
		int32_t ValidBelowWaterCount = 0;
		int32_t ValidTerrainCount = 0;
		int32_t IgnoredCount = 0;
	};

	/**
	 * Pick the highest (maximum Z) valid seabed hit strictly below WaterSurfaceZ - SurfaceMarginCm.
	 * Never selects Ignored hits (Cube, abyss, backdrop, EdgeMirror, water, sky, volumes, hidden actors).
	 * When bRequireTerrain is true (default), only accepts positively identified TerrainSeabed hits so
	 * early ticks with only non-terrain hits keep retrying until hydrated terrain collision is hit.
	 */
	inline FSeabedSelectionResult SelectBestSeabedCandidate(
		const std::vector<FTraceHitCandidate>& Candidates,
		double WaterSurfaceZ = 37.5,
		double SurfaceMarginCm = 10.0,
		bool bRequireTerrain = true)
	{
		FSeabedSelectionResult Out;
		Out.TotalCandidates = static_cast<int32_t>(Candidates.size());

		int32_t BestTerrainIdx = -1;
		double BestTerrainZ = -1e30;
		int32_t BestOtherIdx = -1;
		double BestOtherZ = -1e30;

		for (size_t i = 0; i < Candidates.size(); ++i)
		{
			const FTraceHitCandidate& C = Candidates[i];
			if (C.Category == EHitCategory::Ignored)
			{
				++Out.IgnoredCount;
				continue;
			}
			if (!IsValidSeabedHitZ(C.HitZ, WaterSurfaceZ, SurfaceMarginCm))
			{
				continue;
			}
			++Out.ValidBelowWaterCount;
			if (C.Category == EHitCategory::TerrainSeabed)
			{
				++Out.ValidTerrainCount;
				if (BestTerrainIdx < 0 || C.HitZ > BestTerrainZ)
				{
					BestTerrainIdx = static_cast<int32_t>(i);
					BestTerrainZ = C.HitZ;
				}
			}
			else if (C.Category == EHitCategory::OtherWorldGeo)
			{
				if (BestOtherIdx < 0 || C.HitZ > BestOtherZ)
				{
					BestOtherIdx = static_cast<int32_t>(i);
					BestOtherZ = C.HitZ;
				}
			}
		}

		if (BestTerrainIdx >= 0)
		{
			Out.bFound = true;
			Out.SelectedIndex = BestTerrainIdx;
		}
		else if (!bRequireTerrain && BestOtherIdx >= 0)
		{
			Out.bFound = true;
			Out.SelectedIndex = BestOtherIdx;
		}
		return Out;
	}

	/**
	 * Gate seabed trace attempts until BP_SharkGameMode::DevInit (DevReady) and hydrated terrain geometry
	 * are ready, while retrying across [MinSettleSec, MaxRetryWindowSec] (~6.0 s).
	 */
	inline bool ShouldAttemptSeabedSnap(
		bool bDevReady,
		bool bTerrainReady,
		double WorldElapsedSec,
		double MinSettleSec = 0.35,
		double DevReadyFallbackSec = 2.0,
		double MaxRetryWindowSec = 6.0)
	{
		if (!std::isfinite(WorldElapsedSec) || WorldElapsedSec < MinSettleSec || WorldElapsedSec > MaxRetryWindowSec)
		{
			return false;
		}
		if (!bDevReady && WorldElapsedSec < DevReadyFallbackSec)
		{
			return false;
		}
		if (!bTerrainReady)
		{
			return false;
		}
		return true;
	}

	/** Allow falling back to non-ignored OtherWorldGeo (e.g. shipwreck hull / reef rock) once terrain is hydrated or after FallbackSec. */
	inline bool ShouldAllowOtherGeoFallback(
		bool bHasHydratedTerrain,
		double WorldElapsedSec,
		double FallbackSec = 3.0)
	{
		if (bHasHydratedTerrain)
		{
			return true;
		}
		return std::isfinite(WorldElapsedSec) && (WorldElapsedSec >= FallbackSec);
	}

	struct FVec3d
	{
		double X = 0.0;
		double Y = 0.0;
		double Z = 0.0;
	};

	/**
	 * Double-sided Moller-Trumbore segment-triangle intersection for CPU seabed raycasts against
	 * hydrated static mesh LOD0 geometry. Handles arbitrary component transforms (local-space ray)
	 * and uses a small barycentric EdgeEps so rays landing on shared triangle seams never leak through.
	 */
	inline bool IntersectSegmentTriangleDoubleSided(
		const FVec3d& SegStart,
		const FVec3d& SegEnd,
		const FVec3d& V0,
		const FVec3d& V1,
		const FVec3d& V2,
		double& OutT,
		FVec3d& OutPoint,
		double EdgeEps = 1e-5)
	{
		const double Dx = SegEnd.X - SegStart.X;
		const double Dy = SegEnd.Y - SegStart.Y;
		const double Dz = SegEnd.Z - SegStart.Z;

		const double E1x = V1.X - V0.X;
		const double E1y = V1.Y - V0.Y;
		const double E1z = V1.Z - V0.Z;

		const double E2x = V2.X - V0.X;
		const double E2y = V2.Y - V0.Y;
		const double E2z = V2.Z - V0.Z;

		// P = D x E2
		const double Px = Dy * E2z - Dz * E2y;
		const double Py = Dz * E2x - Dx * E2z;
		const double Pz = Dx * E2y - Dy * E2x;

		const double Det = E1x * Px + E1y * Py + E1z * Pz;
		if (!std::isfinite(Det) || std::fabs(Det) < 1e-12)
		{
			return false;
		}

		const double InvDet = 1.0 / Det;

		// Tvec = SegStart - V0
		const double Tx = SegStart.X - V0.X;
		const double Ty = SegStart.Y - V0.Y;
		const double Tz = SegStart.Z - V0.Z;

		const double U = (Tx * Px + Ty * Py + Tz * Pz) * InvDet;
		if (!std::isfinite(U) || U < -EdgeEps || U > 1.0 + EdgeEps)
		{
			return false;
		}

		// Q = Tvec x E1
		const double Qx = Ty * E1z - Tz * E1y;
		const double Qy = Tz * E1x - Tx * E1z;
		const double Qz = Tx * E1y - Ty * E1x;

		const double V = (Dx * Qx + Dy * Qy + Dz * Qz) * InvDet;
		if (!std::isfinite(V) || V < -EdgeEps || (U + V) > 1.0 + EdgeEps)
		{
			return false;
		}

		const double T = (E2x * Qx + E2y * Qy + E2z * Qz) * InvDet;
		if (!std::isfinite(T) || T < -1e-7 || T > 1.0 + 1e-7)
		{
			return false;
		}

		const double ClampedT = std::max(0.0, std::min(1.0, T));
		OutT = ClampedT;
		OutPoint.X = SegStart.X + Dx * ClampedT;
		OutPoint.Y = SegStart.Y + Dy * ClampedT;
		OutPoint.Z = SegStart.Z + Dz * ClampedT;
		return true;
	}
}

#endif // defined(SHARK_STARTMAP_QA_MATH_ONLY) || SHARK_ENABLE_STARTMAP_QA

#ifndef SHARK_STARTMAP_QA_MATH_ONLY

#include "CoreMinimal.h"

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

#if SHARK_ENABLE_STARTMAP_QA

class AGameModeBase;
class APawn;
class APlayerController;
class UPrimitiveComponent;
class UStaticMeshComponent;
class UWorld;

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

	struct FQaSnapCandidateLog
	{
		double HitZ = 0.0;
		SharkQaSnap::EHitCategory Category = SharkQaSnap::EHitCategory::Ignored;
		FString ActorDesc;
		FString CompName;
		FString ChannelTag;
	};

	struct FQaEnumeratedCompLog
	{
		FString ActorCompName;
		FString ClassName;
		FString MeshName;
		SharkQaSnap::EHitCategory Category = SharkQaSnap::EHitCategory::Ignored;
		bool bTerrainLike = false;
		bool bVisible = false;
		bool bPhysicsStateCreated = false;
		bool bCpuReadable = false;
		bool bContainsTraceXY = false;
		FString CollisionEnabledStr;
		FString CollisionResponsesStr;
		FString CollisionTraceFlagStr;
		int32 TriMeshCount = -1;
		int32 AggGeomCount = -1;
		int32 NumVerts = 0;
		double MinX = 0.0;
		double MaxX = 0.0;
		double MinY = 0.0;
		double MaxY = 0.0;
		double MinZ = 0.0;
		double MaxZ = 0.0;
	};

	struct FQaSnapTraceOutput
	{
		bool bFoundSeabedHit = false;
		double HitZ = 0.0;
		FString HitActorName;
		FString HitCompName;
		FString HitChannelTag;
		SharkQaSnap::FSeabedSelectionResult Selection;
		TArray<FQaSnapCandidateLog> Candidates;
		TArray<FQaEnumeratedCompLog> EnumeratedComps;
	};

	void ResetWorldSnapState();
	void TryTriggerStartMapRedirect(UWorld* World);
	void ApplyQaBrightnessOverrides(UWorld* World);
	void UpdateSeabedSnap(UWorld* World);
	bool CheckHydrationAndTerrainReady(
		UWorld* World,
		TArray<UStaticMeshComponent*>& OutTerrainComps,
		int32& OutHydratedStaticMeshCount,
		int32& OutQueryReadyTerrainCount) const;
	bool PerformSeabedLineTrace(
		UWorld* World,
		double TraceX,
		double TraceY,
		double WaterSurfaceZ,
		APawn* IgnorePawn,
		const TArray<UStaticMeshComponent*>& TerrainComps,
		bool bAllowOtherGeoFallback,
		FQaSnapTraceOutput& OutTrace) const;
	void LogSnapCandidatesOnce(
		double TraceX,
		double TraceY,
		double WaterSurfaceZ,
		bool bDevReady,
		int32 HydratedStaticMeshCount,
		int32 ReadyTerrainCompCount,
		int32 QueryReadyTerrainCompCount,
		const FQaSnapTraceOutput& TraceOut,
		const TCHAR* StatusTag);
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
	bool bSnapCandsLogged = false;
	bool bSnappedThisTick = false;
	double SnapHitZ = 0.0;
	double SnapCamOffsetZ = 31.0;
	FString SnapHitActorName;
	FString SnapHitCompName;
	FVector SnappedPawnLoc = FVector::ZeroVector;
	FRotator SnappedControlRot = FRotator::ZeroRotator;
	double LastSnapTraceElapsedSec = -10.0;
	int32 SnapTraceAttempts = 0;
	int32 LastSnapCandidateCount = 0;
	FQaSnapTraceOutput LastRetryTraceOutput;
	bool bHasLastRetryTraceOutput = false;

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

#endif // SHARK_ENABLE_STARTMAP_QA

#endif // SHARK_STARTMAP_QA_MATH_ONLY
