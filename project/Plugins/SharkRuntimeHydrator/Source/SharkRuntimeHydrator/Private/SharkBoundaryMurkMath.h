#pragma once

// Pure, dependency-free boundary-murk blend math for Shark! Remake (UE 5.8).
// Kept free of Unreal headers so both SharkRuntimeHydrator and standalone C++
// unit tests compile and verify the exact same implementation.
//
// Matches the Python reference implementation in tests/murk_edges/murk_blend.py
// and docs/MURK-EDGES-BLEND-REFERENCE.md:
//   - Signed distance d(x, y) to axis-aligned playable bounds [MinX, MaxX] x [MinY, MaxY] (cm).
//   - Cubic Hermite smoothstep t = u^2 * (3 - 2u) over the transition band.
//   - Polarity-aware blending:
//       * Density-like (higher = murkier): MurkPerM, FogRhoPerM, MurkReplace, FogTurbidity, DepthDarkenPerM, CamDarkPerM, AbyssGradStr, SurfFogK
//       * Distance-like (lower = murkier): FogEndM, FogStartM, EdgeDistM, AbyssStartM, WorldBriK
//   - Un-bypassable boundary murk floor so visibility-raising settings, sliders,
//     mods (fog_density_scale), or DevStudio overrides cannot reveal map edges.

#include <algorithm>
#include <cmath>

namespace SharkMurk
{
	struct FPlayableBounds2D
	{
		double MinX = 0.0;
		double MaxX = 0.0;
		double MinY = 0.0;
		double MaxY = 0.0;

		bool IsValid() const
		{
			return std::isfinite(MinX) && std::isfinite(MaxX)
				&& std::isfinite(MinY) && std::isfinite(MaxY)
				&& (MinX < MaxX) && (MinY < MaxY);
		}

		double Width() const { return MaxX - MinX; }
		double Height() const { return MaxY - MinY; }
		double HalfMinExtent() const { return 0.5 * std::min(Width(), Height()); }

		// Signed distance from (X, Y) to nearest edge of the playable rectangle.
		//   > 0: strictly inside (exact Euclidean distance to nearest boundary edge)
		//   = 0: on an edge or corner
		//   < 0: outside bounds
		double SignedDistanceToEdge(double X, double Y) const
		{
			return std::min(
				std::min(X - MinX, MaxX - X),
				std::min(Y - MinY, MaxY - Y));
		}
	};

	struct FBandConfig
	{
		// Distance inward from PlayerBounds_Orig where full 2001 murk (t == 1) is reached (cm).
		// Default 200 cm (2.0 m) ensures full opacity before the diver reaches the invisible wall.
		// Set to 0.0 for exact [0, InnerBandCm] band parity with murk_blend.py.
		double OuterMarginCm = 200.0;

		// Distance inward from PlayerBounds_Orig where the boundary murk ramp begins (cm).
		// For d >= InnerBandCm, t == 0 (interior completely untouched).
		double InnerBandCm = 1800.0;

		// Smoothstep lock point in t-space [0, 1] by which any user interior visibility boost
		// (e.g. UserWaterBri > 1.0, F8 FogEndM override, or fog_density_scale < 1.0) has faded
		// completely to zero.
		//   - > 0 (default 0.45): C1-smooth zero-pop entry at d == InnerBandCm while keeping
		//     the outer 55% of the band and the boundary itself 100% un-bypassable.
		//   - <= 0: strict immediate floor at all t (matches murk_blend.py directly).
		double BoostLockT = 0.45;
	};

	struct FLinearRgb
	{
		double R = 0.0;
		double G = 0.0;
		double B = 0.0;
	};

	struct FVisibilityParams
	{
		// Density-like (higher = murkier)
		double MurkPerM = 0.075;
		double FogRhoPerM = 0.06;
		double MurkReplace = 0.80;
		double FogTurbidity = 1.0;
		double DepthDarkenPerM = 0.012;

		// Distance-like (lower = murkier)
		double FogEndM = 24.0;
		double FogStartM = 2.0;
		double EdgeDistM = 90.0;

		// MPC_DiveLight atmospheric/abyssal & brightness parameters (appended to preserve aggregate-init order):
		//   - AbyssStartM: distance-like (lower = murkier; 0 m on Tahiti/CaribicReef, 14 m default on RockGate)
		//   - AbyssGradStr: density-like (higher = murkier; 1.04..2.0 on Tahiti/CaribicReef, 0.75 default on RockGate)
		//   - SurfFogK: density-like (higher = murkier surface-view fog, [0..1])
		//   - CamDarkPerM: density-like (higher = murkier; M_PP_Water_Faithful camera depth darkening)
		//   - WorldBriK: distance-like (lower = darker/murkier seabed near boundary; never brightens dark night maps)
		double AbyssStartM = 14.0;
		double AbyssGradStr = 0.75;
		double SurfFogK = 0.0;
		double CamDarkPerM = 0.0054;
		double WorldBriK = 1.0;

		double EffectiveFogWallM() const
		{
			return FogEndM / std::max(FogTurbidity, 0.2);
		}
	};

	struct FBlendFactor
	{
		double DistanceCm = 0.0;
		double BandU = 0.0;
		double T = 0.0;
	};

	struct FBlendResult
	{
		FBlendFactor Factor;
		FVisibilityParams BoundaryFloor;
		FVisibilityParams Blended;
	};

	inline double Clamp(double Value, double Lo, double Hi)
	{
		if (Value < Lo) return Lo;
		if (Value > Hi) return Hi;
		return Value;
	}

	inline double Lerp(double A, double B, double T)
	{
		return A + (B - A) * T;
	}

	// Cubic Hermite smoothstep on [0, 1], matching HLSL smoothstep(0, 1, u) and FMath::SmoothStep.
	inline double SmoothStep01(double U)
	{
		const double C = Clamp(U, 0.0, 1.0);
		return C * C * (3.0 - 2.0 * C);
	}

	// Compute adaptive transition band for a playable map box (cm).
	// Preserves a clear t == 0 interior arena even on the narrowest 40 m maps
	// (L_CrackCanyon, L_RhodosTemple, L_TahitiIsland) while keeping a wide,
	// pop-free 11-20 m ramp on every map.
	inline FBandConfig ComputeAdaptiveBandConfig(const FPlayableBounds2D& Bounds)
	{
		FBandConfig Cfg;
		if (!Bounds.IsValid())
		{
			return Cfg;
		}
		const double MinHalfCm = Bounds.HalfMinExtent();
		Cfg.OuterMarginCm = std::min(200.0, 0.15 * MinHalfCm);
		const double RawInner = Clamp(0.65 * MinHalfCm, 1200.0, 2200.0);
		const double SafeMaxInner = std::max(Cfg.OuterMarginCm + 100.0, 0.80 * MinHalfCm);
		Cfg.InnerBandCm = std::min(RawInner, SafeMaxInner);
		Cfg.BoostLockT = 0.45;
		return Cfg;
	}

	// Compute (DistanceCm, BandU, SmoothstepT) purely from camera XY and bounds.
	// Deliberately takes NO graphics, visibility, mod, or DevStudio settings.
	inline FBlendFactor ComputeBlendFactor(
		double CamX,
		double CamY,
		const FPlayableBounds2D& Bounds,
		const FBandConfig& Band)
	{
		FBlendFactor Out;
		if (!Bounds.IsValid() || !std::isfinite(CamX) || !std::isfinite(CamY))
		{
			return Out;
		}

		Out.DistanceCm = Bounds.SignedDistanceToEdge(CamX, CamY);
		const double SpanCm = std::max(Band.InnerBandCm - Band.OuterMarginCm, 1.0);
		Out.BandU = Clamp((Band.InnerBandCm - Out.DistanceCm) / SpanCm, 0.0, 1.0);
		Out.T = SmoothStep01(Out.BandU);
		return Out;
	}

	// Ensure the boundary target is at least as murky as the canonical interior on every channel.
	inline FVisibilityParams NormalizeBoundaryTarget(
		const FVisibilityParams& Interior,
		const FVisibilityParams& OriginalMurk)
	{
		FVisibilityParams Norm;
		Norm.MurkPerM = std::max(Interior.MurkPerM, OriginalMurk.MurkPerM);
		Norm.FogRhoPerM = std::max(Interior.FogRhoPerM, OriginalMurk.FogRhoPerM);
		Norm.MurkReplace = Clamp(std::max(Interior.MurkReplace, OriginalMurk.MurkReplace), 0.0, 1.0);
		Norm.FogTurbidity = std::max(std::max(Interior.FogTurbidity, OriginalMurk.FogTurbidity), 0.2);
		Norm.DepthDarkenPerM = std::max(Interior.DepthDarkenPerM, OriginalMurk.DepthDarkenPerM);
		Norm.CamDarkPerM = std::max(Interior.CamDarkPerM, OriginalMurk.CamDarkPerM);
		Norm.FogEndM = std::max(0.5, std::min(Interior.FogEndM, OriginalMurk.FogEndM));
		Norm.FogStartM = std::max(0.0, std::min(std::min(Interior.FogStartM, OriginalMurk.FogStartM), Norm.FogEndM));
		Norm.EdgeDistM = std::max(0.5, std::min(Interior.EdgeDistM, OriginalMurk.EdgeDistM));
		Norm.AbyssStartM = std::max(0.0, std::min(Interior.AbyssStartM, OriginalMurk.AbyssStartM));
		Norm.AbyssGradStr = std::max(0.0, std::max(Interior.AbyssGradStr, OriginalMurk.AbyssGradStr));
		Norm.SurfFogK = Clamp(std::max(Interior.SurfFogK, OriginalMurk.SurfFogK), 0.0, 1.0);
		Norm.WorldBriK = std::max(0.05, std::min(Interior.WorldBriK, OriginalMurk.WorldBriK));
		return Norm;
	}

	inline FVisibilityParams LerpVisibilityParams(
		const FVisibilityParams& A,
		const FVisibilityParams& B,
		double T)
	{
		FVisibilityParams Out;
		Out.MurkPerM = Lerp(A.MurkPerM, B.MurkPerM, T);
		Out.FogRhoPerM = Lerp(A.FogRhoPerM, B.FogRhoPerM, T);
		Out.MurkReplace = Clamp(Lerp(A.MurkReplace, B.MurkReplace, T), 0.0, 1.0);
		Out.FogTurbidity = std::max(0.2, Lerp(A.FogTurbidity, B.FogTurbidity, T));
		Out.DepthDarkenPerM = Lerp(A.DepthDarkenPerM, B.DepthDarkenPerM, T);
		Out.CamDarkPerM = Lerp(A.CamDarkPerM, B.CamDarkPerM, T);
		Out.FogEndM = std::max(0.5, Lerp(A.FogEndM, B.FogEndM, T));
		Out.FogStartM = std::max(0.0, std::min(Lerp(A.FogStartM, B.FogStartM, T), Out.FogEndM));
		Out.EdgeDistM = std::max(0.5, Lerp(A.EdgeDistM, B.EdgeDistM, T));
		Out.AbyssStartM = std::max(0.0, Lerp(A.AbyssStartM, B.AbyssStartM, T));
		Out.AbyssGradStr = std::max(0.0, Lerp(A.AbyssGradStr, B.AbyssGradStr, T));
		Out.SurfFogK = Clamp(Lerp(A.SurfFogK, B.SurfFogK, T), 0.0, 1.0);
		Out.WorldBriK = std::max(0.05, Lerp(A.WorldBriK, B.WorldBriK, T));
		return Out;
	}

	// Enforce un-bypassable boundary murk floor over user/setting/mod-adjusted parameters.
	// When BoostWeight == 0 (strict floor or T >= BoostLockT), the canonical boundary floor
	// strictly wins on every channel:
	//   - Density-like: max(User, Floor)
	//   - Distance-like: min(User, Floor)
	// When BoostWeight in (0, 1] (only during initial band entry 0 < T < BoostLockT), any
	// user interior visibility boost fades smoothly with C1 continuity to zero by BoostLockT,
	// preventing any sudden pop when stepping across d == InnerBandCm while keeping the
	// boundary itself 100% un-bypassable.
	inline FVisibilityParams EnforceBoundaryFloor(
		const FVisibilityParams& CanonicalInterior,
		const FVisibilityParams& BoundaryFloor,
		const FVisibilityParams& UserParams,
		double BoostWeight)
	{
		const double BW = Clamp(BoostWeight, 0.0, 1.0);

		auto FloorDensity = [BW](double UserVal, double CanonVal, double FloorVal) -> double
		{
			const double ClearDelta = std::max(0.0, CanonVal - UserVal);
			const double EffFloor = FloorVal - ClearDelta * BW;
			return std::max(UserVal, EffFloor);
		};

		auto FloorDistance = [BW](double UserVal, double CanonVal, double FloorVal) -> double
		{
			const double BoostDelta = std::max(0.0, UserVal - CanonVal);
			const double EffFloor = FloorVal + BoostDelta * BW;
			return std::min(UserVal, EffFloor);
		};

		FVisibilityParams Out;
		Out.MurkPerM = std::max(0.0, FloorDensity(UserParams.MurkPerM, CanonicalInterior.MurkPerM, BoundaryFloor.MurkPerM));
		Out.FogRhoPerM = std::max(0.0, FloorDensity(UserParams.FogRhoPerM, CanonicalInterior.FogRhoPerM, BoundaryFloor.FogRhoPerM));
		Out.MurkReplace = Clamp(FloorDensity(UserParams.MurkReplace, CanonicalInterior.MurkReplace, BoundaryFloor.MurkReplace), 0.0, 1.0);
		Out.FogTurbidity = std::max(0.2, FloorDensity(UserParams.FogTurbidity, CanonicalInterior.FogTurbidity, BoundaryFloor.FogTurbidity));
		Out.DepthDarkenPerM = std::max(0.0, FloorDensity(UserParams.DepthDarkenPerM, CanonicalInterior.DepthDarkenPerM, BoundaryFloor.DepthDarkenPerM));
		Out.CamDarkPerM = std::max(0.0, FloorDensity(UserParams.CamDarkPerM, CanonicalInterior.CamDarkPerM, BoundaryFloor.CamDarkPerM));
		Out.FogEndM = std::max(0.5, FloorDistance(UserParams.FogEndM, CanonicalInterior.FogEndM, BoundaryFloor.FogEndM));
		Out.EdgeDistM = std::max(0.5, FloorDistance(UserParams.EdgeDistM, CanonicalInterior.EdgeDistM, BoundaryFloor.EdgeDistM));

		// Also guarantee effective fog wall (FogEndM / max(FogTurbidity, 0.2)) never exceeds floor wall.
		const double FloorWall = FloorDistance(
			UserParams.EffectiveFogWallM(),
			CanonicalInterior.EffectiveFogWallM(),
			BoundaryFloor.EffectiveFogWallM());
		if (Out.EffectiveFogWallM() > FloorWall)
		{
			Out.FogEndM = std::max(0.5, FloorWall * std::max(Out.FogTurbidity, 0.2));
		}

		const double RawFogStart = FloorDistance(UserParams.FogStartM, CanonicalInterior.FogStartM, BoundaryFloor.FogStartM);
		Out.FogStartM = std::max(0.0, std::min(RawFogStart, Out.FogEndM));
		Out.AbyssStartM = std::max(0.0, FloorDistance(UserParams.AbyssStartM, CanonicalInterior.AbyssStartM, BoundaryFloor.AbyssStartM));
		Out.AbyssGradStr = std::max(0.0, FloorDensity(UserParams.AbyssGradStr, CanonicalInterior.AbyssGradStr, BoundaryFloor.AbyssGradStr));
		Out.SurfFogK = Clamp(FloorDensity(UserParams.SurfFogK, CanonicalInterior.SurfFogK, BoundaryFloor.SurfFogK), 0.0, 1.0);
		Out.WorldBriK = std::max(0.05, FloorDistance(UserParams.WorldBriK, CanonicalInterior.WorldBriK, BoundaryFloor.WorldBriK));
		return Out;
	}

	// Blend interior fog/murk RGB smoothly toward a bright, milky, pale cyan/white
	// boundary murk wall (matching approved L_TahitiIsland) on daytime maps as T -> 1,
	// without darkening the water and without brightening dark night/storm maps.
	//
	// - Night / storm maps (bAllowPaleLift == false): returns InteriorColor unchanged
	//   so dark maps never glow white at the boundary.
	// - Already-bright pale daytime maps (e.g. L_TahitiIsland, LumaInt >= 0.90 * LumaPale):
	//   returns InteriorColor unchanged so approved Tahiti stays identical.
	// - Deeper-blue / dimmer daytime maps (e.g. L_RockGate, L_CaribicReef, L_AfricaReef):
	//   smoothly lifts luminance to the pale milky wall target and mixes PaleMixWeight
	//   of PaleWallColor with (1 - PaleMixWeight) of luminance-lifted map hue so far water
	//   fades into an opaque, bright milky pale cyan/white murk wall rather than dark blue.
	inline FLinearRgb BlendBoundaryMurkColor(
		const FLinearRgb& InteriorColor,
		const FLinearRgb& PaleWallColor,
		double T,
		bool bAllowPaleLift = true,
		double PaleMixWeight = 0.75)
	{
		const double ClampedT = Clamp(T, 0.0, 1.0);
		if (!bAllowPaleLift || ClampedT <= 1e-6)
		{
			return InteriorColor;
		}

		const double IntR = std::max(0.0, InteriorColor.R);
		const double IntG = std::max(0.0, InteriorColor.G);
		const double IntB = std::max(0.0, InteriorColor.B);
		const double PaleR = std::max(0.0, PaleWallColor.R);
		const double PaleG = std::max(0.0, PaleWallColor.G);
		const double PaleB = std::max(0.0, PaleWallColor.B);

		const double LumaInt = 0.2126 * IntR + 0.7152 * IntG + 0.0722 * IntB;
		const double LumaPale = 0.2126 * PaleR + 0.7152 * PaleG + 0.0722 * PaleB;
		if (LumaPale <= 1e-5)
		{
			return InteriorColor;
		}

		// Preserve already-bright pale daytime water (e.g. L_TahitiIsland) unchanged.
		const double BrightThreshold = 0.90 * LumaPale;
		if (LumaInt >= BrightThreshold)
		{
			return InteriorColor;
		}

		const double NeedLift = Clamp((BrightThreshold - LumaInt) / std::max(0.60 * LumaPale, 1e-5), 0.0, 1.0);
		const double MixPale = Clamp(PaleMixWeight, 0.0, 1.0);

		double LiftedR = PaleR;
		double LiftedG = PaleG;
		double LiftedB = PaleB;
		if (LumaInt > 1e-5)
		{
			const double Scale = LumaPale / LumaInt;
			const double MaxChan = 2.0 * LumaPale;
			LiftedR = std::min(IntR * Scale, MaxChan);
			LiftedG = std::min(IntG * Scale, MaxChan);
			LiftedB = std::min(IntB * Scale, MaxChan);
		}

		const double TargetR = Lerp(LiftedR, PaleR, MixPale);
		const double TargetG = Lerp(LiftedG, PaleG, MixPale);
		const double TargetB = Lerp(LiftedB, PaleB, MixPale);
		const double EffT = ClampedT * NeedLift;

		return {
			std::max(0.0, Lerp(IntR, TargetR, EffT)),
			std::max(0.0, Lerp(IntG, TargetG, EffT)),
			std::max(0.0, Lerp(IntB, TargetB, EffT))
		};
	}

	// Blend interior fog/murk RGB on storm/night/dark-mood maps (L_CrackCanyon, L_AustraliaReef,
	// L_Mystery, L_PalauReef, L_HawaiiWreck, L_FloridaPlatform) toward a dense, visible dark-mood
	// boundary murk tinted from each map's OWN baked/live color as T -> 1.
	//
	// - At T == 0: returns InteriorColor identically (strict interior invariance).
	// - Preserves each map's own hue ratios (R:G:B) and dark mood (never pale daytime cyan/white).
	// - Ultra-dark ACES-crushed presets (e.g. CrackCanyon, FloridaPlatform, PalauReef) gently lift
	//   along their own hue vector into a dark-mood visibility floor (TargetLumaFloor ~0.035..0.060,
	//   ~10x darker than daytime pale walls) with subtle neutral dark turbidity (SoftDesat = 0.12)
	//   so the dense boundary murk reads as moody dark fog rather than transparent/crushed black.
	// - Already-visible deep-blue dark maps (e.g. HawaiiWreck luma ~0.060) keep their own luminance
	//   without brightening.
	inline FLinearRgb BlendDarkBoundaryMurkColor(
		const FLinearRgb& InteriorColor,
		double T,
		double TargetLumaFloor = 0.035,
		double MinDarkLuma = 0.018,
		double MaxGain = 3.2,
		double SoftDesat = 0.12)
	{
		const double ClampedT = Clamp(T, 0.0, 1.0);
		if (ClampedT <= 1e-6)
		{
			return InteriorColor;
		}

		const double IntR = std::max(0.0, InteriorColor.R);
		const double IntG = std::max(0.0, InteriorColor.G);
		const double IntB = std::max(0.0, InteriorColor.B);
		const double LumaInt = 0.2126 * IntR + 0.7152 * IntG + 0.0722 * IntB;

		double BaseR = IntR;
		double BaseG = IntG;
		double BaseB = IntB;
		double TargetLuma = LumaInt;

		if (LumaInt <= 1e-6)
		{
			// Fallback deep slate-blue tint only if baked color is literally zero.
			TargetLuma = std::max(0.0, MinDarkLuma);
			const double RefLuma = 0.2126 * 0.35 + 0.7152 * 0.65 + 0.0722 * 1.0;
			const double Scale = (RefLuma > 1e-6) ? (TargetLuma / RefLuma) : 0.0;
			BaseR = 0.35 * Scale;
			BaseG = 0.65 * Scale;
			BaseB = 1.00 * Scale;
		}
		else if (LumaInt < TargetLumaFloor)
		{
			TargetLuma = std::min(TargetLumaFloor, std::max(LumaInt * std::max(MaxGain, 1.0), MinDarkLuma));
			const double Scale = TargetLuma / LumaInt;
			BaseR = IntR * Scale;
			BaseG = IntG * Scale;
			BaseB = IntB * Scale;
		}

		const double Desat = Clamp(SoftDesat, 0.0, 0.5);
		const double TargetR = Lerp(BaseR, TargetLuma, Desat);
		const double TargetG = Lerp(BaseG, TargetLuma, Desat);
		const double TargetB = Lerp(BaseB, TargetLuma, Desat);

		return {
			std::max(0.0, Lerp(IntR, TargetR, ClampedT)),
			std::max(0.0, Lerp(IntG, TargetG, ClampedT)),
			std::max(0.0, Lerp(IntB, TargetB, ClampedT))
		};
	}

	// Defer boundary murk clamping until BP_SharkGameMode::DevInit finishes (bDevReady == true)
	// or the fallback timeout elapses (default 1.5 s), so pre-DevInit ticks never clamp stale
	// cross-level parameters, corrupt pre-band snapshots, or race with ?qax/?qay/?qaz interior teleports.
	inline bool ShouldAllowBoundaryClamping(
		bool bDevReady,
		double WorldElapsedSec,
		double FallbackDelaySec = 1.5)
	{
		if (bDevReady)
		{
			return true;
		}
		return std::isfinite(WorldElapsedSec) && (WorldElapsedSec >= FallbackDelaySec);
	}

	// Guard PPV/camera non-MID promotion against BP_SharkGameMode::hunt()'s Delay(0.2) -> DevInit race.
	// Never promote raw MI_PP_Water / MI_PP_Scatter blendables while DevInit is pending (< FallbackDelaySec)
	// or once GM already owns DevPPMid, preventing duplicate weight-1.0 post-process passes.
	inline bool ShouldPromoteNonMidBlendable(
		bool bDevReady,
		double WorldElapsedSec,
		bool bHasGmDevMid,
		double FallbackDelaySec = 1.5)
	{
		if (bHasGmDevMid)
		{
			return false;
		}
		if (bDevReady)
		{
			return true;
		}
		return std::isfinite(WorldElapsedSec) && (WorldElapsedSec >= FallbackDelaySec);
	}

	// Compute the effective boundary fog wall distance (m) for a playable map.
	// - Maps whose 2001 GL_EXP2 d95 is already <= MaxWallCapM (e.g. L_TahitiIsland 8.12 m,
	//   L_CaribicReef 8.12 m, L_RhodosTemple 7.42 m) keep their exact 2001 d95 unchanged.
	// - Clearer 2001 maps (d95 > MaxWallCapM, e.g. L_RockGate 11.30 m, L_HawaiiWreck 12.99 m,
	//   L_MontereyReef 11.55 m, L_CubaCaves 11.30 m) are capped to MaxWallCapM (8.25 m) and,
	//   when actual terrain overhang past PlayerBounds_Orig is known (> 1.0 m), tightened to
	//   0.85 * MinOpenOverhangM (floored at MinSafeWallM = 6.0 m) so boundary murk reaches
	//   95% opacity well before the terrain mesh ends.
	inline double ComputeEffectiveBoundaryWallM(
		double RawOrigD95M,
		double MinOpenOverhangM = 0.0,
		double MaxWallCapM = 8.25,
		double MinSafeWallM = 6.0)
	{
		if (!std::isfinite(RawOrigD95M) || RawOrigD95M <= 0.5)
		{
			return MaxWallCapM;
		}
		if (RawOrigD95M <= MaxWallCapM)
		{
			return RawOrigD95M;
		}
		double EffectiveM = MaxWallCapM;
		if (std::isfinite(MinOpenOverhangM) && MinOpenOverhangM > 1.0)
		{
			EffectiveM = std::min(EffectiveM, Clamp(MinOpenOverhangM * 0.85, MinSafeWallM, MaxWallCapM));
		}
		return std::max(0.5, EffectiveM);
	}

	// Effective boundary fog wall distance (m) for storm/night/dark-mood maps.
	// Unlike daytime maps (where approved Tahiti/CaribicReef keep RawOrigD95M unchanged),
	// dark/storm maps always cap to DarkMaxWallCapM (6.5 m) and tighten to 0.85 * MinOpenOverhangM
	// (floored at DarkMinSafeWallM = 5.0 m) whenever hydrated terrain overhang is known (> 1.0 m),
	// guaranteeing boundary terrain and OOB geometry vanish inside dense dark murk before the mesh ends.
	inline double ComputeDarkEffectiveBoundaryWallM(
		double RawOrigD95M,
		double MinOpenOverhangM = 0.0,
		double DarkMaxWallCapM = 6.5,
		double DarkMinSafeWallM = 5.0)
	{
		double EffectiveM = DarkMaxWallCapM;
		if (std::isfinite(RawOrigD95M) && RawOrigD95M > 0.5)
		{
			EffectiveM = std::min(EffectiveM, RawOrigD95M);
		}
		if (std::isfinite(MinOpenOverhangM) && MinOpenOverhangM > 1.0)
		{
			EffectiveM = std::min(EffectiveM, Clamp(MinOpenOverhangM * 0.85, DarkMinSafeWallM, DarkMaxWallCapM));
		}
		return std::max(0.5, EffectiveM);
	}

	// Classify whether a coastal backdrop triangle centroid (from a non-ground properties_stone*/properties_trees*
	// terrain slot) sits at or outside PlayerBounds_Orig and rises into the upper-water / above-water
	// cliff zone where it can float unnaturally in underwater boundary views (e.g. L_AfricaReef +Y).
	inline bool IsOutOfBoundsCoastalBackdropTriangle(
		double CentroidX,
		double CentroidY,
		double MaxVertexZ,
		const FPlayableBounds2D& Bounds,
		double EdgeMarginCm = 50.0,
		double MinTopZCm = -100.0)
	{
		if (!Bounds.IsValid() || !std::isfinite(CentroidX) || !std::isfinite(CentroidY) || !std::isfinite(MaxVertexZ))
		{
			return false;
		}
		return (Bounds.SignedDistanceToEdge(CentroidX, CentroidY) <= EdgeMarginCm)
			&& (MaxVertexZ >= MinTopZCm);
	}

	// Full 3-vertex classifier for splitting out-of-bounds coastal slabs from playable gdt_terrain meshes:
	// - Backdrop material slots (properties_stone* / properties_trees*, bIsBackdropSlot == true):
	//   Split if ANY vertex is within 50 cm of/outside PlayableBounds OR centroid is within 100 cm,
	//   and MaxVertexZ >= -120 cm (catches large cliff quads straddling the boundary).
	// - Non-backdrop ground/coral/sand slots (bIsBackdropSlot == false):
	//   Split ONLY when centroid is strictly outside PlayableBounds (<= -15 cm) AND MaxVertexZ >= -60 cm
	//   (catches OOB coastal rock/island slabs protruding into the near-surface / above-water zone
	//   without touching interior terrain or deeper underwater seabed overhangs).
	inline bool IsOutOfBoundsTerrainBackdropTriangle(
		double X0, double Y0, double Z0,
		double X1, double Y1, double Z1,
		double X2, double Y2, double Z2,
		const FPlayableBounds2D& Bounds,
		bool bIsBackdropSlot)
	{
		if (!Bounds.IsValid()
			|| !std::isfinite(X0) || !std::isfinite(Y0) || !std::isfinite(Z0)
			|| !std::isfinite(X1) || !std::isfinite(Y1) || !std::isfinite(Z1)
			|| !std::isfinite(X2) || !std::isfinite(Y2) || !std::isfinite(Z2))
		{
			return false;
		}

		const double Cx = (X0 + X1 + X2) / 3.0;
		const double Cy = (Y0 + Y1 + Y2) / 3.0;
		const double MaxZ = std::max(Z0, std::max(Z1, Z2));
		const double CentroidDist = Bounds.SignedDistanceToEdge(Cx, Cy);

		if (bIsBackdropSlot)
		{
			const double MinVertDist = std::min(
				Bounds.SignedDistanceToEdge(X0, Y0),
				std::min(Bounds.SignedDistanceToEdge(X1, Y1), Bounds.SignedDistanceToEdge(X2, Y2)));
			return ((MinVertDist <= 50.0) || (CentroidDist <= 100.0)) && (MaxZ >= -120.0);
		}

		return (CentroidDist <= -15.0) && (MaxZ >= -60.0);
	}

	// Hide split out-of-bounds coastal backdrops whenever the camera is submerged (tight 5 cm margin
	// below WaterSurfaceZ, matching BP_Diver::CamAbove so near-surface underwater views never pop in slabs).
	inline bool IsSubmergedForOobBackdrop(double CamZ, double WaterSurfaceZ, double SurfaceMarginCm = 5.0)
	{
		if (!std::isfinite(CamZ) || !std::isfinite(WaterSurfaceZ))
		{
			return true;
		}
		return CamZ < (WaterSurfaceZ - SurfaceMarginCm);
	}

	inline FBlendResult EvaluateBoundaryMurk(
		double CamX,
		double CamY,
		const FPlayableBounds2D& Bounds,
		const FBandConfig& Band,
		const FVisibilityParams& CanonicalInterior,
		const FVisibilityParams& OriginalMurk,
		const FVisibilityParams& UserParams)
	{
		FBlendResult Res;
		Res.Factor = ComputeBlendFactor(CamX, CamY, Bounds, Band);

		const FVisibilityParams EffOrig = NormalizeBoundaryTarget(CanonicalInterior, OriginalMurk);
		Res.BoundaryFloor = LerpVisibilityParams(CanonicalInterior, EffOrig, Res.Factor.T);

		const double BoostWeight = (Band.BoostLockT > 0.0)
			? (1.0 - SmoothStep01(Res.Factor.T / Band.BoostLockT))
			: 0.0;

		Res.Blended = EnforceBoundaryFloor(CanonicalInterior, Res.BoundaryFloor, UserParams, BoostWeight);
		return Res;
	}
}
