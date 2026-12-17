// Standalone C++17 unit test for SharkBoundaryMurkMath.h (zero UE dependency).
// Compiles directly against the plugin's pure math header to verify exact parity
// with tests/murk_edges/murk_blend.py plus runtime adaptive-band & zero-pop invariants.
//
// Build & run (MSVC Developer Command Prompt):
//   cl /EHsc /W4 /std:c++17 /I project\Plugins\SharkRuntimeHydrator\Source\SharkRuntimeHydrator\Private tests\murk_edges\test_boundary_murk_math.cpp /Fe:test_boundary_murk_math.exe
//   .\test_boundary_murk_math.exe

#include "SharkBoundaryMurkMath.h"
#define SHARK_STARTMAP_QA_MATH_ONLY
#include "SharkStartMapQA.h"

#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <limits>

namespace
{
	int GFailures = 0;

	void CheckNear(double Actual, double Expected, double Eps, const char* Label)
	{
		if (!std::isfinite(Actual) || std::fabs(Actual - Expected) > Eps)
		{
			std::fprintf(stderr, "FAIL [%s]: actual=%.12f expected=%.12f (eps=%.3e)\n", Label, Actual, Expected, Eps);
			++GFailures;
		}
	}

	void CheckTrue(bool Cond, const char* Label)
	{
		if (!Cond)
		{
			std::fprintf(stderr, "FAIL [%s]\n", Label);
			++GFailures;
		}
	}

	struct FMapCase
	{
		const char* Name;
		SharkMurk::FPlayableBounds2D Bounds;
		double Fd2001;
		double CanonFogEndM;
		double CanonTurb;
		double PresetMurk;
	};

	const FMapCase GAll16Maps[] = {
		{ "L_AfricaReef",      { -3073.00,   2641.00,  -2041.00,   3361.00 }, 2.80, 36.9000, 1.0000, 0.079 },
		{ "L_AjantaTemple",    { -3973.00,   3097.00,  -3611.50,   1945.00 }, 2.90, 28.3667, 1.0000, 0.072 },
		{ "L_AustraliaReef",   { -1825.00,   3697.00,  -2233.00,   8521.00 }, 3.30, 21.9667, 1.0000, 0.093 },
		{ "L_CaliforniaBeach", { -4873.00,   5701.00,  -6409.00,   3385.00 }, 2.40, 22.7250, 1.0000, 0.045 },
		{ "L_CaribicReef",     { -1993.00,   5485.00,  -1177.00,   6289.00 }, 3.20, 63.1250, 1.9255, 0.090 },
		{ "L_CaribicWreck",    { -1639.00,   3049.00,  -4513.00,   3553.00 }, 3.30, 27.1667, 1.0000, 0.074 },
		{ "L_CrackCanyon",     { -5305.00,   2185.00,  -2761.00,   1249.00 }, 3.20, 28.7667, 1.0000, 0.072 },
		{ "L_CubaCaves",       { -4249.00,   3241.00,  -2521.00,   5041.00 }, 2.30, 25.3000, 1.0000, 0.065 },
		{ "L_FloridaPlatform", {  1223.00,  11113.00,   2447.00,  16129.00 }, 3.00, 11.9667, 1.0000, 0.250 },
		{ "L_HawaiiWreck",     { -1537.00,   4513.00,   -817.00,   5569.00 }, 2.00, 23.1667, 1.0000, 0.075 },
		{ "L_MontereyReef",    {  -119.35,   5484.98,    360.23,   7993.87 }, 2.25, 47.3000, 1.0000, 0.063 },
		{ "L_Mystery",         {  6551.00,  19729.00,  -8953.00,    121.00 }, 3.30, 22.7250, 1.0000, 0.106 },
		{ "L_PalauReef",       { -1513.00,   7297.00,  -1417.00,   9049.00 }, 2.40, 24.3667, 0.9682, 0.067 },
		{ "L_RhodosTemple",    { -2137.00,   2305.00,  -2431.00,   1609.00 }, 3.50, 22.2333, 1.0000, 0.250 },
		{ "L_RockGate",        { -1489.00,   3433.00,  -1441.00,   3865.00 }, 2.30, 23.8333, 1.0000, 0.065 },
		{ "L_TahitiIsland",    { -3313.00,   3841.00,    -25.00,   4081.00 }, 3.20, 36.9000, 1.0000, 0.080 },
	};

	void TestPythonReferenceParity()
	{
		using namespace SharkMurk;
		const FPlayableBounds2D Bounds{ -10000.0, 10000.0, -8000.0, 8000.0 };
		const FBandConfig StrictBand{ /*OuterMarginCm=*/0.0, /*InnerBandCm=*/2500.0, /*BoostLockT=*/0.0 };

		const FVisibilityParams Interior{ 0.075, 0.055, 0.80, 1.00, 0.012, 23.1667, 3.0, 90.0 };
		const FVisibilityParams OrigMurk{ 0.280, 0.220, 1.00, 1.35, 0.030, 10.0000, 1.0, 18.0 };

		// Interior exact 0
		const FBlendResult Center = EvaluateBoundaryMurk(0.0, 0.0, Bounds, StrictBand, Interior, OrigMurk, Interior);
		CheckNear(Center.Factor.BandU, 0.0, 1e-12, "parity_center_u");
		CheckNear(Center.Factor.T, 0.0, 1e-12, "parity_center_t");
		CheckNear(Center.Blended.FogEndM, Interior.FogEndM, 1e-9, "parity_center_fogend");

		// Quarter & midpoint smoothstep parity
		const FBlendFactor Q1 = ComputeBlendFactor(10000.0 - 1875.0, 0.0, Bounds, StrictBand);
		const FBlendFactor Mid = ComputeBlendFactor(10000.0 - 1250.0, 0.0, Bounds, StrictBand);
		const FBlendFactor Q3 = ComputeBlendFactor(10000.0 - 625.0, 0.0, Bounds, StrictBand);
		CheckNear(Q1.T, 0.15625, 1e-12, "parity_q1_t");
		CheckNear(Mid.T, 0.50000, 1e-12, "parity_mid_t");
		CheckNear(Q3.T, 0.84375, 1e-12, "parity_q3_t");

		// Edge & outside exact 1
		const FBlendResult Edge = EvaluateBoundaryMurk(10000.0, 0.0, Bounds, StrictBand, Interior, OrigMurk, Interior);
		CheckNear(Edge.Factor.T, 1.0, 1e-12, "parity_edge_t");
		CheckNear(Edge.Blended.FogEndM, OrigMurk.FogEndM, 1e-9, "parity_edge_fogend");
		CheckNear(Edge.Blended.MurkPerM, OrigMurk.MurkPerM, 1e-9, "parity_edge_murk");
		CheckNear(Edge.Blended.FogRhoPerM, OrigMurk.FogRhoPerM, 1e-9, "parity_edge_rho");
		CheckNear(Edge.Blended.MurkReplace, 1.0, 1e-9, "parity_edge_replace");

		// Ultra-clear user params defeated strictly
		const FVisibilityParams UltraClear{ 0.0, 0.0, 0.0, 0.2, 0.0, 10000.0, 5000.0, 10000.0 };
		const FBlendResult EdgeCheat = EvaluateBoundaryMurk(10000.0, 0.0, Bounds, StrictBand, Interior, OrigMurk, UltraClear);
		CheckNear(EdgeCheat.Blended.FogEndM, OrigMurk.FogEndM, 1e-9, "parity_cheat_fogend");
		CheckNear(EdgeCheat.Blended.MurkPerM, OrigMurk.MurkPerM, 1e-9, "parity_cheat_murk");
		CheckNear(EdgeCheat.Blended.FogRhoPerM, OrigMurk.FogRhoPerM, 1e-9, "parity_cheat_rho");
		CheckNear(EdgeCheat.Blended.FogTurbidity, OrigMurk.FogTurbidity, 1e-9, "parity_cheat_turb");
	}

	void TestAll16MapsAdaptiveAndUnbypassable()
	{
		using namespace SharkMurk;
		for (const FMapCase& M : GAll16Maps)
		{
			CheckTrue(M.Bounds.IsValid(), M.Name);
			const FBandConfig Band = ComputeAdaptiveBandConfig(M.Bounds);
			CheckTrue(Band.InnerBandCm > Band.OuterMarginCm + 100.0, M.Name);
			CheckTrue(Band.InnerBandCm < M.Bounds.HalfMinExtent(), M.Name);

			const double CenterX = 0.5 * (M.Bounds.MinX + M.Bounds.MaxX);
			const double CenterY = 0.5 * (M.Bounds.MinY + M.Bounds.MaxY);

			const double OrigRho = M.Fd2001 / 15.0;
			const double OrigD95M = std::sqrt(3.0) / OrigRho;
			const double OrigMurk = 3.5 / OrigD95M;
			const double CanonWall = M.CanonFogEndM / std::max(M.CanonTurb, 0.2);

			FVisibilityParams Canon;
			Canon.FogTurbidity = M.CanonTurb;
			Canon.FogEndM = CanonWall * M.CanonTurb;
			Canon.FogStartM = 2.0;
			Canon.MurkPerM = M.PresetMurk;
			Canon.FogRhoPerM = std::min(OrigRho, std::max(M.PresetMurk, 0.05));
			Canon.MurkReplace = 0.80;
			Canon.EdgeDistM = 120.0;

			FVisibilityParams Orig;
			Orig.FogTurbidity = M.CanonTurb;
			Orig.FogEndM = OrigD95M * M.CanonTurb;
			Orig.FogStartM = std::min(1.5, Orig.FogEndM * 0.25);
			Orig.MurkPerM = OrigMurk;
			Orig.FogRhoPerM = OrigRho;
			Orig.MurkReplace = 1.0;
			Orig.EdgeDistM = OrigD95M;

			// Combined cheat: GfxWaterBri=2.0 + F8 FogEndM=50m + fog_density_scale=0.25 + Replace=0
			FVisibilityParams Cheat = Canon;
			Cheat.FogEndM = 50.0 * M.CanonTurb;
			Cheat.FogRhoPerM = Canon.FogRhoPerM * 0.25;
			Cheat.MurkPerM = Canon.MurkPerM * 0.25;
			Cheat.MurkReplace = 0.0;

			// 1. Center must be strictly interior (t == 0)
			const FBlendResult CenterRes = EvaluateBoundaryMurk(CenterX, CenterY, M.Bounds, Band, Canon, Orig, Cheat);
			CheckNear(CenterRes.Factor.T, 0.0, 1e-12, M.Name);
			CheckNear(CenterRes.Blended.FogEndM, Cheat.FogEndM, 1e-9, M.Name); // Zero pop at interior

			// 2. Boundary (and OuterMarginCm inward) must enforce exact 2001 orig visibility despite cheat
			const FBlendResult EdgeRes = EvaluateBoundaryMurk(M.Bounds.MaxX - Band.OuterMarginCm, CenterY, M.Bounds, Band, Canon, Orig, Cheat);
			CheckNear(EdgeRes.Factor.T, 1.0, 1e-12, M.Name);
			CheckNear(EdgeRes.Blended.EffectiveFogWallM(), OrigD95M, 1e-6, M.Name);
			CheckTrue(EdgeRes.Blended.FogRhoPerM >= OrigRho - 1e-9, M.Name);
			CheckTrue(EdgeRes.Blended.MurkPerM >= OrigMurk - 1e-9, M.Name);
			CheckNear(EdgeRes.Blended.MurkReplace, 1.0, 1e-9, M.Name);

			// 3. Monotonicity & continuity along ray from center to +X boundary even under cheat
			double PrevWall = 1e9;
			double PrevRho = -1.0;
			double PrevT = -1.0;
			const int Steps = 300;
			for (int s = 0; s <= Steps; ++s)
			{
				const double A = static_cast<double>(s) / static_cast<double>(Steps);
				const double X = CenterX + (M.Bounds.MaxX - CenterX) * A;
				const FBlendResult Cur = EvaluateBoundaryMurk(X, CenterY, M.Bounds, Band, Canon, Orig, Cheat);
				CheckTrue(Cur.Factor.T >= PrevT - 1e-12, M.Name);
				CheckTrue(Cur.Blended.EffectiveFogWallM() <= PrevWall + 1e-9, M.Name);
				CheckTrue(Cur.Blended.FogRhoPerM >= PrevRho - 1e-9, M.Name);
				PrevT = Cur.Factor.T;
				PrevWall = Cur.Blended.EffectiveFogWallM();
				PrevRho = Cur.Blended.FogRhoPerM;
			}
		}
	}

	void TestCornerDiagonalAndMurkierSettings()
	{
		using namespace SharkMurk;
		const FPlayableBounds2D Bounds{ -4000.0, 4000.0, -4000.0, 4000.0 };
		const FBandConfig Band = ComputeAdaptiveBandConfig(Bounds);
		const FVisibilityParams Canon{ 0.075, 0.060, 0.80, 1.0, 0.012, 28.0, 2.0, 120.0 };
		const FVisibilityParams Orig{ 0.350, 0.220, 1.00, 1.0, 0.012, 9.0, 1.5, 9.0 };

		// Walk across 45-degree corner diagonal: zero discontinuities
		double PrevT = -1.0;
		const double Step = 10.0;
		const double MaxDt = (1.5 / (Band.InnerBandCm - Band.OuterMarginCm)) * Step + 1e-9;
		for (int k = 0; k <= 120; ++k)
		{
			const double X = 2600.0 + k * Step;
			const FBlendResult Cur = EvaluateBoundaryMurk(X, 3200.0, Bounds, Band, Canon, Orig, Canon);
			if (PrevT >= 0.0)
			{
				CheckTrue(std::fabs(Cur.Factor.T - PrevT) <= MaxDt, "corner_diagonal_lipschitz");
			}
			PrevT = Cur.Factor.T;
		}

		// Heavy murk mod (murkier than interior AND murkier than orig) is honored
		FVisibilityParams Heavy = Canon;
		Heavy.MurkPerM = 0.50;
		Heavy.FogEndM = 6.0;
		const FBlendResult EdgeHeavy = EvaluateBoundaryMurk(4000.0, 0.0, Bounds, Band, Canon, Orig, Heavy);
		CheckNear(EdgeHeavy.Blended.MurkPerM, 0.50, 1e-9, "heavy_murk_honored");
		CheckNear(EdgeHeavy.Blended.FogEndM, 6.0, 1e-9, "heavy_fogend_honored");
		CheckNear(EdgeHeavy.Blended.MurkReplace, 1.0, 1e-9, "heavy_replace_clamped");
	}

	void TestRockGateWallCapAndMpcAbyssBlending()
	{
		using namespace SharkMurk;

		// 1. ComputeEffectiveBoundaryWallM preserves approved Tahiti / CaribicReef / RhodosTemple exactly,
		//    caps clearer 2001 maps at 8.25 m, and tightens to 0.85 * overhang down to 6.0 m.
		const double TahitiRawD95 = std::sqrt(3.0) / (3.20 / 15.0);     // ~8.11899 m
		const double RhodosRawD95 = std::sqrt(3.0) / (3.50 / 15.0);     // ~7.42307 m
		const double RockGateRawD95 = std::sqrt(3.0) / (2.30 / 15.0);   // ~11.29598 m
		const double HawaiiRawD95 = std::sqrt(3.0) / (2.00 / 15.0);     // ~12.99038 m

		CheckNear(ComputeEffectiveBoundaryWallM(TahitiRawD95, 6.5), TahitiRawD95, 1e-9, "tahiti_unchanged");
		CheckNear(ComputeEffectiveBoundaryWallM(RhodosRawD95, 6.0), RhodosRawD95, 1e-9, "rhodos_unchanged");
		CheckNear(ComputeEffectiveBoundaryWallM(RockGateRawD95, 0.0), 8.25, 1e-9, "rockgate_uncapped_overhang_uses_825");
		CheckNear(ComputeEffectiveBoundaryWallM(RockGateRawD95, 6.95), 6.0, 1e-9, "rockgate_overhang_tightens_to_60");
		CheckNear(ComputeEffectiveBoundaryWallM(RockGateRawD95, 7.91), 7.91 * 0.85, 1e-9, "rockgate_overhang_791_safety_margin");
		CheckNear(ComputeEffectiveBoundaryWallM(HawaiiRawD95, 10.5), 8.25, 1e-9, "hawaii_capped_at_825");
		CheckNear(ComputeEffectiveBoundaryWallM(HawaiiRawD95, 3.0), 6.0, 1e-9, "hawaii_floored_at_60");

		// 2. L_RockGate seabed edge shot POS (3300, 1386, -470) -> d = 133 cm <= OuterMarginCm (200 cm) -> t == 1.0.
		//    FogEndM / FogStartM / FogRhoPerM / MurkPerM / Replace / EdgeDistM clamp strictly even under F8 cheats,
		//    while DepthDarkenPerM / CamDarkPerM / WorldBriK / AbyssStartM / AbyssGradStr remain untouched.
		const FPlayableBounds2D RockBounds{ -1489.0, 3433.0, -1441.0, 3865.0 };
		const FBandConfig RockBand = ComputeAdaptiveBandConfig(RockBounds);
		const double RockEffWall = ComputeEffectiveBoundaryWallM(RockGateRawD95, 6.95);

		FVisibilityParams RockCanon;
		RockCanon.FogEndM = 23.8333;
		RockCanon.FogStartM = 2.0;
		RockCanon.FogTurbidity = 1.0;
		RockCanon.MurkPerM = 0.065;
		RockCanon.FogRhoPerM = 0.065;
		RockCanon.DepthDarkenPerM = 0.0;
		RockCanon.CamDarkPerM = 0.0;
		RockCanon.AbyssStartM = 14.0;
		RockCanon.AbyssGradStr = 0.75;
		RockCanon.SurfFogK = 0.0;
		RockCanon.WorldBriK = 2.7926;

		FVisibilityParams RockOrig = RockCanon;
		RockOrig.FogEndM = RockEffWall;
		RockOrig.FogStartM = std::min(1.5, RockEffWall * 0.25);
		RockOrig.FogRhoPerM = std::sqrt(3.0) / RockEffWall;
		RockOrig.MurkPerM = 3.5 / RockEffWall;
		RockOrig.MurkReplace = 1.0;
		RockOrig.EdgeDistM = RockEffWall;

		// F8 DevStudio cheat trying to push FogEndM=50m, FogStartM=10m, Replace=0
		FVisibilityParams RockCheat = RockCanon;
		RockCheat.FogEndM = 50.0;
		RockCheat.FogStartM = 10.0;
		RockCheat.MurkReplace = 0.0;

		const FBlendResult RockEdge = EvaluateBoundaryMurk(3300.0, 1386.0, RockBounds, RockBand, RockCanon, RockOrig, RockCheat);
		CheckNear(RockEdge.Factor.DistanceCm, 133.0, 1e-9, "rockgate_shot_dist");
		CheckNear(RockEdge.Factor.T, 1.0, 1e-12, "rockgate_shot_t");
		CheckNear(RockEdge.Blended.FogEndM, 6.0, 1e-9, "rockgate_shot_fogend");
		CheckNear(RockEdge.Blended.FogStartM, 1.5, 1e-9, "rockgate_shot_fogstart");
		CheckNear(RockEdge.Blended.MurkReplace, 1.0, 1e-9, "rockgate_shot_replace");
		CheckNear(RockEdge.Blended.DepthDarkenPerM, 0.0, 1e-9, "rockgate_shot_dd_untouched");
		CheckNear(RockEdge.Blended.CamDarkPerM, 0.0, 1e-9, "rockgate_shot_cdk_untouched");
		CheckNear(RockEdge.Blended.AbyssStartM, 14.0, 1e-9, "rockgate_shot_abyss_start_untouched");
		CheckNear(RockEdge.Blended.AbyssGradStr, 0.75, 1e-9, "rockgate_shot_abyss_grad_untouched");
		CheckNear(RockEdge.Blended.SurfFogK, 0.0, 1e-9, "rockgate_shot_surf_fog_untouched");
		CheckNear(RockEdge.Blended.WorldBriK, 2.7926, 1e-9, "rockgate_shot_world_bri_untouched");

		// Centre of L_RockGate (972, 1212), L_AfricaReef (-216, 660), and L_CaribicReef (1746, 2556) give exact t == 0
		const FBlendResult RockCenter = EvaluateBoundaryMurk(972.0, 1212.0, RockBounds, RockBand, RockCanon, RockOrig, RockCanon);
		CheckNear(RockCenter.Factor.T, 0.0, 1e-12, "rockgate_center_t");
		CheckNear(RockCenter.Blended.FogEndM, 23.8333, 1e-9, "rockgate_center_fogend");
		CheckNear(RockCenter.Blended.DepthDarkenPerM, 0.0, 1e-9, "rockgate_center_dd");
		CheckNear(RockCenter.Blended.WorldBriK, 2.7926, 1e-9, "rockgate_center_world_bri");

		const FPlayableBounds2D AfricaBounds{ -3073.0, 2641.0, -2041.0, 3361.0 };
		const FBandConfig AfricaBand = ComputeAdaptiveBandConfig(AfricaBounds);
		CheckNear(ComputeBlendFactor(-216.0, 660.0, AfricaBounds, AfricaBand).T, 0.0, 1e-12, "africa_center_t");

		const FPlayableBounds2D CaribicBounds{ -1993.0, 5485.0, -1177.0, 6289.0 };
		const FBandConfig CaribicBand = ComputeAdaptiveBandConfig(CaribicBounds);
		CheckNear(ComputeBlendFactor(1746.0, 2556.0, CaribicBounds, CaribicBand).T, 0.0, 1e-12, "caribic_center_t");
		const FBlendFactor CaribicEdge = ComputeBlendFactor(5355.0, 2556.0, CaribicBounds, CaribicBand);
		CheckNear(CaribicEdge.DistanceCm, 130.0, 1e-9, "caribic_edge_dist");
		CheckNear(CaribicEdge.T, 1.0, 1e-12, "caribic_edge_t");

		// 3. Round 6 pale milky murk color blend:
		//    - L_RockGate dark royal blue lifts to Tahiti-bright pale milky cyan at t == 1
		//    - Approved L_TahitiIsland stays 100% unchanged
		//    - Night/storm maps (bAllowPaleLift == false) stay 100% unchanged (never brightened)
		const FLinearRgb PaleDeep{ 0.18, 0.38, 0.46 };
		const FLinearRgb PaleShallow{ 0.26, 0.58, 0.70 };
		const FLinearRgb RgDeepInt{ 0.0257, 0.0899, 0.1643 };
		const FLinearRgb RgShallowInt{ 0.0540, 0.1891, 0.3457 };
		const FLinearRgb RgCenterCol = BlendBoundaryMurkColor(RgDeepInt, PaleDeep, 0.0, true, 0.75);
		CheckNear(RgCenterCol.B, RgDeepInt.B, 1e-12, "rockgate_color_interior_exact");
		const FLinearRgb RgEdgeDp = BlendBoundaryMurkColor(RgDeepInt, PaleDeep, 1.0, true, 0.75);
		const FLinearRgb RgEdgeSh = BlendBoundaryMurkColor(RgShallowInt, PaleShallow, 1.0, true, 0.75);
		const double RgDpLuma = 0.2126 * RgEdgeDp.R + 0.7152 * RgEdgeDp.G + 0.0722 * RgEdgeDp.B;
		const double RgShLuma = 0.2126 * RgEdgeSh.R + 0.7152 * RgEdgeSh.G + 0.0722 * RgEdgeSh.B;
		CheckTrue(RgDpLuma > 0.32, "rockgate_deep_matches_tahiti_luma");
		CheckTrue(RgShLuma > 0.48, "rockgate_shallow_matches_tahiti_luma");
		CheckTrue(RgEdgeDp.R > 0.14, "rockgate_deep_milky_pale");
		CheckTrue((RgEdgeDp.B / RgEdgeDp.G) < 1.45, "rockgate_deep_pale_cyan_not_royal_blue");

		const FLinearRgb TahitiDp{ 0.0715, 0.3935, 0.5492 };
		const FLinearRgb TahitiSh{ 0.1197, 0.6588, 0.9196 };
		const FLinearRgb TahitiEdgeDp = BlendBoundaryMurkColor(TahitiDp, PaleDeep, 1.0, true, 0.75);
		const FLinearRgb TahitiEdgeSh = BlendBoundaryMurkColor(TahitiSh, PaleShallow, 1.0, true, 0.75);
		CheckNear(TahitiEdgeDp.R, TahitiDp.R, 1e-12, "tahiti_deep_preserved_r");
		CheckNear(TahitiEdgeDp.G, TahitiDp.G, 1e-12, "tahiti_deep_preserved_g");
		CheckNear(TahitiEdgeDp.B, TahitiDp.B, 1e-12, "tahiti_deep_preserved_b");
		CheckNear(TahitiEdgeSh.R, TahitiSh.R, 1e-12, "tahiti_shallow_preserved_r");
		CheckNear(TahitiEdgeSh.G, TahitiSh.G, 1e-12, "tahiti_shallow_preserved_g");
		CheckNear(TahitiEdgeSh.B, TahitiSh.B, 1e-12, "tahiti_shallow_preserved_b");

		const FLinearRgb NightInt{ 0.0012, 0.0044, 0.0080 };
		const FLinearRgb NightEdge = BlendBoundaryMurkColor(NightInt, PaleDeep, 1.0, false, 0.75);
		CheckNear(NightEdge.R, NightInt.R, 1e-12, "night_color_never_brightens_r");
		CheckNear(NightEdge.G, NightInt.G, 1e-12, "night_color_never_brightens_g");
		CheckNear(NightEdge.B, NightInt.B, 1e-12, "night_color_never_brightens_b");

		// 4. Delay(0.2) clamping & PPV promotion guards prevent racing BP_SharkGameMode::DevInit
		CheckTrue(!ShouldAllowBoundaryClamping(false, 0.01), "no_clamp_during_delay02");
		CheckTrue(!ShouldAllowBoundaryClamping(false, 0.19), "no_clamp_before_devready");
		CheckTrue(ShouldAllowBoundaryClamping(true, 0.21), "clamp_once_devready");
		CheckTrue(ShouldAllowBoundaryClamping(false, 1.50), "clamp_after_fallback_timeout");
		CheckTrue(!ShouldPromoteNonMidBlendable(false, 0.05, false), "no_promote_during_delay02");
		CheckTrue(!ShouldPromoteNonMidBlendable(false, 0.25, false), "no_promote_before_fallback");
		CheckTrue(!ShouldPromoteNonMidBlendable(true, 0.25, true), "no_promote_when_gm_owns_mid");
		CheckTrue(ShouldPromoteNonMidBlendable(true, 0.25, false), "promote_when_devready_without_gm_mid");
		CheckTrue(ShouldPromoteNonMidBlendable(false, 1.50, false), "promote_after_fallback_timeout");

		// L_TahitiIsland preserves its 8.12 m wall and bright seabed WorldBriK=3.0 untouched
		const FPlayableBounds2D TahitiBounds{ -3313.0, 3841.0, -25.0, 4081.0 };
		const FBandConfig TahitiBand = ComputeAdaptiveBandConfig(TahitiBounds);
		FVisibilityParams TahitiCanon = RockCanon;
		TahitiCanon.FogEndM = 36.9;
		TahitiCanon.DepthDarkenPerM = 0.0225;
		TahitiCanon.CamDarkPerM = 0.0225 * 0.45;
		TahitiCanon.AbyssStartM = 0.0;
		TahitiCanon.AbyssGradStr = 2.0;
		TahitiCanon.SurfFogK = 0.103623;
		TahitiCanon.WorldBriK = 3.0;
		FVisibilityParams TahitiOrig = TahitiCanon;
		TahitiOrig.FogEndM = TahitiRawD95;
		TahitiOrig.FogStartM = std::min(1.5, TahitiRawD95 * 0.25);
		const FBlendResult TahitiEdge = EvaluateBoundaryMurk(212.0, 3955.0, TahitiBounds, TahitiBand, TahitiCanon, TahitiOrig, TahitiCanon);
		CheckNear(TahitiEdge.Factor.T, 1.0, 1e-12, "tahiti_shot_t");
		CheckNear(TahitiEdge.Blended.FogEndM, TahitiRawD95, 1e-6, "tahiti_shot_fogend");
		CheckNear(TahitiEdge.Blended.WorldBriK, 3.0, 1e-9, "tahiti_shot_world_bri_preserved");
		CheckNear(TahitiEdge.Blended.AbyssGradStr, 2.0, 1e-9, "tahiti_shot_abyss_grad_preserved");
	}

	void TestAfricaReefOobCoastalBackdropClassification()
	{
		using namespace SharkMurk;
		const FPlayableBounds2D AfricaBounds{ -3073.0, 2641.0, -2041.0, 3361.0 };

		// Flagged L_AfricaReef +Y brown cliff slab: x in [-1296..-288], y in [3368..4080], z in [-57..744]
		CheckTrue(IsOutOfBoundsCoastalBackdropTriangle(-800.0, 3368.0, -57.0, AfricaBounds), "africa_slab_lower_edge");
		CheckTrue(IsOutOfBoundsCoastalBackdropTriangle(-800.0, 3720.0, 744.0, AfricaBounds), "africa_slab_upper_face");
		// Just inside +Y edge within 50 cm margin
		CheckTrue(IsOutOfBoundsCoastalBackdropTriangle(-500.0, 3320.0, 120.0, AfricaBounds), "africa_slab_within_margin");

		// Interior reef / rock well inside bounds -> must NOT be split out
		CheckTrue(!IsOutOfBoundsCoastalBackdropTriangle(-800.0, 1500.0, 200.0, AfricaBounds), "africa_interior_rock_kept");
		CheckTrue(!IsOutOfBoundsCoastalBackdropTriangle(0.0, 0.0, -20.0, AfricaBounds), "africa_center_kept");

		// Deep underwater seabed outside bounds (MaxZ < -100 cm) -> kept in main terrain, occluded naturally by fog
		CheckTrue(!IsOutOfBoundsCoastalBackdropTriangle(-800.0, 3700.0, -350.0, AfricaBounds), "africa_deep_seabed_kept");

		// 3-vertex classifier: straddling properties_stone1 quad whose centroid sits >50 cm inside bounds
		CheckTrue(IsOutOfBoundsTerrainBackdropTriangle(
			-1296.0, 3200.0, -57.0,
			-288.0, 3200.0, -57.0,
			-792.0, 3450.0, 744.0,
			AfricaBounds, true), "africa_straddling_backdrop_quad_split");

		// Non-backdrop ground/coral coastal slab strictly outside +Y=3361 rising near/above water -> split
		CheckTrue(IsOutOfBoundsTerrainBackdropTriangle(
			-1200.0, 3380.0, -120.0,
			-900.0, 3390.0, -40.0,
			-1050.0, 3650.0, 280.0,
			AfricaBounds, false), "africa_oob_ground_slab_split");

		// Non-backdrop deep seabed overhang outside +Y=3361 (MaxZ < -60 cm) -> kept in main terrain
		CheckTrue(!IsOutOfBoundsTerrainBackdropTriangle(
			-1200.0, 3400.0, -250.0,
			-900.0, 3400.0, -240.0,
			-1050.0, 3700.0, -280.0,
			AfricaBounds, false), "africa_oob_deep_seabed_kept");

		// Interior shallow rock on non-backdrop slot -> kept
		CheckTrue(!IsOutOfBoundsTerrainBackdropTriangle(
			-800.0, 1400.0, -50.0,
			-700.0, 1400.0, -50.0,
			-750.0, 1500.0, 180.0,
			AfricaBounds, false), "africa_interior_ground_kept");

		// Tightened 5 cm near-surface submerged threshold
		CheckTrue(IsSubmergedForOobBackdrop(-64.0, 37.5), "africa_cam_z_neg64_submerged");
		CheckTrue(IsSubmergedForOobBackdrop(20.0, 37.5), "shallow_underwater_z20_submerged");
		CheckTrue(!IsSubmergedForOobBackdrop(35.0, 37.5), "at_surface_z35_visible");
	}

	void TestStormNightMurkWallAndOwnTintColor()
	{
		using namespace SharkMurk;

		// 1. Dark/storm effective wall ALWAYS caps <= 6.5 m and tightens to 0.85 * overhang (floor 5.0 m),
		//    even when RawOrigD95M <= 8.25 m (fixing L_CrackCanyon overhang=6.91 m vs d95=8.12 m).
		const double CrackRawD95 = std::sqrt(3.0) / (3.20 / 15.0);     // 8.119 m
		const double AusRawD95 = std::sqrt(3.0) / (3.30 / 15.0);       // 7.873 m
		const double HawaiiRawD95 = std::sqrt(3.0) / (2.00 / 15.0);    // 12.990 m
		const double FloridaRawD95 = std::sqrt(3.0) / (3.00 / 15.0);   // 8.660 m

		CheckNear(ComputeDarkEffectiveBoundaryWallM(CrackRawD95, 6.91), 6.91 * 0.85, 1e-9, "crackcanyon_overhang_tightens_wall");
		CheckNear(ComputeDarkEffectiveBoundaryWallM(CrackRawD95, 0.0), 6.5, 1e-9, "crackcanyon_no_overhang_caps_65");
		CheckNear(ComputeDarkEffectiveBoundaryWallM(AusRawD95, 10.0), 6.5, 1e-9, "australiareef_caps_65");
		CheckNear(ComputeDarkEffectiveBoundaryWallM(HawaiiRawD95, 12.0), 6.5, 1e-9, "hawaiiwreck_dark_caps_65");
		CheckNear(ComputeDarkEffectiveBoundaryWallM(FloridaRawD95, 4.0), 5.0, 1e-9, "dark_wall_floors_at_50");

		// Daytime maps remain 100% unchanged by dark wall logic.
		const double TahitiRawD95 = std::sqrt(3.0) / (3.20 / 15.0);
		CheckNear(ComputeEffectiveBoundaryWallM(TahitiRawD95, 6.5), TahitiRawD95, 1e-9, "daytime_tahiti_unchanged_r8");

		// 2. All 6 storm/night maps: t == 0 is exact identity; t == 1 keeps own hue & dark mood
		//    (far darker than daytime pale wall luma 0.343/0.521) while lifting ultra-dark presets
		//    out of ACES black crush and never brightening HawaiiWreck.
		struct FDarkMapColorCase
		{
			const char* Name;
			FLinearRgb Shallow;
			FLinearRgb Deep;
		};
		const FDarkMapColorCase DarkMaps[] = {
			{ "L_CrackCanyon",     { 0.0080, 0.0207, 0.0455 }, { 0.0039, 0.0102, 0.0224 } },
			{ "L_AustraliaReef",   { 0.0040, 0.0257, 0.0390 }, { 0.0019, 0.0120, 0.0182 } },
			{ "L_Mystery",         { 0.0099, 0.0396, 0.0622 }, { 0.0054, 0.0215, 0.0338 } },
			{ "L_PalauReef",       { 0.0029, 0.0162, 0.0208 }, { 0.0014, 0.0080, 0.0102 } },
			{ "L_HawaiiWreck",     { 0.0213, 0.0640, 0.1383 }, { 0.0213, 0.0640, 0.1383 } },
			{ "L_FloridaPlatform", { 0.0028, 0.0104, 0.0192 }, { 0.0012, 0.0044, 0.0080 } },
		};

		auto Luma = [](const FLinearRgb& C) -> double
		{
			return 0.2126 * C.R + 0.7152 * C.G + 0.0722 * C.B;
		};

		for (const FDarkMapColorCase& Dm : DarkMaps)
		{
			// Exact interior identity at t == 0
			const FLinearRgb Sh0 = BlendDarkBoundaryMurkColor(Dm.Shallow, 0.0, 0.060, 0.030, 3.0, 0.12);
			const FLinearRgb Dp0 = BlendDarkBoundaryMurkColor(Dm.Deep, 0.0, 0.035, 0.018, 3.2, 0.12);
			CheckNear(Sh0.R, Dm.Shallow.R, 1e-12, Dm.Name);
			CheckNear(Sh0.G, Dm.Shallow.G, 1e-12, Dm.Name);
			CheckNear(Sh0.B, Dm.Shallow.B, 1e-12, Dm.Name);
			CheckNear(Dp0.R, Dm.Deep.R, 1e-12, Dm.Name);
			CheckNear(Dp0.G, Dm.Deep.G, 1e-12, Dm.Name);
			CheckNear(Dp0.B, Dm.Deep.B, 1e-12, Dm.Name);

			// Boundary t == 1: visible dark-mood murk, far below daytime pale cyan/white
			const FLinearRgb Sh1 = BlendDarkBoundaryMurkColor(Dm.Shallow, 1.0, 0.060, 0.030, 3.0, 0.12);
			const FLinearRgb Dp1 = BlendDarkBoundaryMurkColor(Dm.Deep, 1.0, 0.035, 0.018, 3.2, 0.12);
			const double ShLuma1 = Luma(Sh1);
			const double DpLuma1 = Luma(Dp1);

			CheckTrue(ShLuma1 >= 0.029 && ShLuma1 <= 0.065, Dm.Name);
			CheckTrue(DpLuma1 >= 0.017 && DpLuma1 <= 0.065, Dm.Name);
			// Own tint preserved: blue channel stays dominant over red on all 6 underwater dark maps
			CheckTrue(Sh1.B > Sh1.R && Dp1.B > Dp1.R, Dm.Name);
			// Never pale daytime white/cyan (daytime PaleWallDeep.R = 0.18, PaleWallShallow.R = 0.26)
			CheckTrue(Sh1.R < 0.08 && Dp1.R < 0.06, Dm.Name);
		}

		// HawaiiWreck keeps its exact own luminance (no brightening lift)
		const FLinearRgb HawaiiInt{ 0.0213, 0.0640, 0.1383 };
		const FLinearRgb HawaiiEdge = BlendDarkBoundaryMurkColor(HawaiiInt, 1.0, 0.035, 0.018, 3.2, 0.12);
		CheckNear(Luma(HawaiiEdge), Luma(HawaiiInt), 1e-9, "hawaiiwreck_no_brightening_lift");

		// 3. Full L_CrackCanyon edge & interior check under visibility cheats
		const FPlayableBounds2D CrackBounds{ -5305.0, 2185.0, -2761.0, 1249.0 };
		const FBandConfig CrackBand = ComputeAdaptiveBandConfig(CrackBounds);
		const double CrackWall = ComputeDarkEffectiveBoundaryWallM(CrackRawD95, 6.91);

		FVisibilityParams CrackCanon;
		CrackCanon.FogEndM = 28.7667;
		CrackCanon.FogStartM = 0.0;
		CrackCanon.FogTurbidity = 1.0;
		CrackCanon.MurkPerM = 0.072;
		CrackCanon.FogRhoPerM = 0.072;
		CrackCanon.MurkReplace = 1.0;
		CrackCanon.EdgeDistM = 150.0;

		FVisibilityParams CrackOrig = CrackCanon;
		CrackOrig.FogEndM = CrackWall;
		CrackOrig.FogStartM = std::min(1.0, CrackWall * 0.20);
		CrackOrig.FogRhoPerM = std::sqrt(3.0) / CrackWall;
		CrackOrig.MurkPerM = 3.5 / CrackWall;
		CrackOrig.MurkReplace = 1.0;
		CrackOrig.EdgeDistM = CrackWall;

		FVisibilityParams CrackCheat = CrackCanon;
		CrackCheat.FogEndM = 50.0;
		CrackCheat.FogRhoPerM = 0.01;
		CrackCheat.MurkPerM = 0.01;
		CrackCheat.MurkReplace = 0.0;

		const FBlendResult CrackCenter = EvaluateBoundaryMurk(-1560.0, -756.0, CrackBounds, CrackBand, CrackCanon, CrackOrig, CrackCanon);
		CheckNear(CrackCenter.Factor.T, 0.0, 1e-12, "crackcanyon_center_t_zero");
		CheckNear(CrackCenter.Blended.FogEndM, 28.7667, 1e-9, "crackcanyon_center_fogend_unchanged");

		const FBlendResult CrackEdge = EvaluateBoundaryMurk(-1560.0, 1119.0, CrackBounds, CrackBand, CrackCanon, CrackOrig, CrackCheat);
		CheckNear(CrackEdge.Factor.DistanceCm, 130.0, 1e-9, "crackcanyon_edge_dist");
		CheckNear(CrackEdge.Factor.T, 1.0, 1e-12, "crackcanyon_edge_t_one");
		CheckNear(CrackEdge.Blended.FogEndM, 6.91 * 0.85, 1e-9, "crackcanyon_edge_fogend_tight");
		CheckNear(CrackEdge.Blended.MurkReplace, 1.0, 1e-9, "crackcanyon_edge_replace_one");
		CheckTrue(CrackEdge.Blended.FogRhoPerM >= std::sqrt(3.0) / CrackWall - 1e-9, "crackcanyon_edge_rho_dense");
		CheckTrue(CrackEdge.Blended.MurkPerM >= 3.5 / CrackWall - 1e-9, "crackcanyon_edge_murk_dense");
	}

	void TestQaSnapOptionParsingAndPlacementMath()
	{
		using namespace SharkQaSnap;

		// 1. ParseStartMapOptions: full qasnap=1 string
		const FQaSnapOptions OnOpts = ParseStartMapOptions(
			"hunt=1?qax=-1560?qay=1119?qaz=-350?qap=-3.5?qaw=90?qafrz=1?qal=1?qasnap=1");
		CheckTrue(OnOpts.bSnapEnabled, "qasnap_enabled_1");
		CheckTrue(OnOpts.bHasX && OnOpts.bHasY && OnOpts.bHasZ && OnOpts.bHasPitch && OnOpts.bHasYaw, "qasnap_all_coords_parsed");
		CheckNear(OnOpts.X, -1560.0, 1e-9, "qasnap_x");
		CheckNear(OnOpts.Y, 1119.0, 1e-9, "qasnap_y");
		CheckNear(OnOpts.Z, -350.0, 1e-9, "qasnap_z");
		CheckNear(OnOpts.Pitch, -3.5, 1e-9, "qasnap_pitch");
		CheckNear(OnOpts.Yaw, 90.0, 1e-9, "qasnap_yaw");

		// Disabled when absent or qasnap=0
		const FQaSnapOptions AbsentOpts = ParseStartMapOptions("hunt=1?qax=100?qay=200?qaz=-350?qafrz=1");
		CheckTrue(!AbsentOpts.bSnapEnabled, "qasnap_disabled_when_absent");
		const FQaSnapOptions ZeroOpts = ParseStartMapOptions("?hunt=1?QASNAP=0?qax=100");
		CheckTrue(!ZeroOpts.bSnapEnabled, "qasnap_disabled_when_0");
		CheckTrue(ZeroOpts.bHasX, "qasnap_leading_question_mark");

		// 2. SelectSnapPitch: keep [-15, 0], clamp < -15 to -15, clamp > 0 to 0, absent/non-finite -> 0
		CheckNear(SelectSnapPitch(true, 0.0), 0.0, 1e-12, "snap_pitch_0");
		CheckNear(SelectSnapPitch(true, -2.5), -2.5, 1e-12, "snap_pitch_neg25");
		CheckNear(SelectSnapPitch(true, -5.0), -5.0, 1e-12, "snap_pitch_neg5");
		CheckNear(SelectSnapPitch(true, -8.0), -8.0, 1e-12, "snap_pitch_neg8_kept");
		CheckNear(SelectSnapPitch(true, -10.0), -10.0, 1e-12, "snap_pitch_neg10_kept");
		CheckNear(SelectSnapPitch(true, -12.0), -12.0, 1e-12, "snap_pitch_neg12_kept");
		CheckNear(SelectSnapPitch(true, -15.0), -15.0, 1e-12, "snap_pitch_neg15_kept");
		CheckNear(SelectSnapPitch(true, -15.5), -15.0, 1e-12, "snap_pitch_neg155_clamped_to_neg15");
		CheckNear(SelectSnapPitch(true, -25.0), -15.0, 1e-12, "snap_pitch_neg25_clamped_to_neg15");
		CheckNear(SelectSnapPitch(true, 4.0), 0.0, 1e-12, "snap_pitch_pos4_clamped_to_0");
		CheckNear(SelectSnapPitch(false, -3.0), 0.0, 1e-12, "snap_pitch_absent_0");
		CheckNear(SelectSnapPitch(false, -12.0), 0.0, 1e-12, "snap_pitch_absent_neg12_0");
		CheckNear(SelectSnapPitch(true, std::numeric_limits<double>::quiet_NaN()), 0.0, 1e-12, "snap_pitch_nan_0");
		CheckNear(SelectSnapPitch(true, std::numeric_limits<double>::infinity()), 0.0, 1e-12, "snap_pitch_posinf_0");
		CheckNear(SelectSnapPitch(true, -std::numeric_limits<double>::infinity()), 0.0, 1e-12, "snap_pitch_neginf_0");

		// 3. ComputeSnapPlacement: camera 150 cm above seabed, pawn 31 cm below camera
		const FSnapPlacement Deep = ComputeSnapPlacement(-900.0, 37.5, 31.0);
		CheckNear(Deep.TargetCamZ, -750.0, 1e-9, "snap_deep_cam_z");
		CheckNear(Deep.TargetPawnZ, -781.0, 1e-9, "snap_deep_pawn_z");
		CheckNear(Deep.TargetCamZ - Deep.TargetPawnZ, 31.0, 1e-9, "snap_deep_eye_offset");

		// Shallow seabed clamps camera cleanly below water surface (WaterSurfaceZ - 25 cm = 12.5 cm)
		const FSnapPlacement Shallow = ComputeSnapPlacement(-80.0, 37.5, 31.0);
		CheckNear(Shallow.TargetCamZ, 12.5, 1e-9, "snap_shallow_cam_submerged");
		CheckNear(Shallow.TargetPawnZ, -18.5, 1e-9, "snap_shallow_pawn_z");

		// 4. Seabed hit Z & actor/component name filtering
		CheckTrue(IsValidSeabedHitZ(-450.0, 37.5), "valid_hit_below_surface");
		CheckTrue(!IsValidSeabedHitZ(37.5, 37.5), "reject_hit_at_water_surface");
		CheckTrue(!IsValidSeabedHitZ(30.0, 37.5), "reject_hit_within_10cm_of_surface");
		CheckTrue(!IsValidSeabedHitZ(250.0, 37.5), "reject_hit_above_water");
		CheckTrue(IsIgnoredSurfaceOrNonSeabedName("WaterSurface"), "ignore_watersurface");
		CheckTrue(IsIgnoredSurfaceOrNonSeabedName("WaterTop_0"), "ignore_watertop");
		CheckTrue(IsIgnoredSurfaceOrNonSeabedName("SM_WaterGrid"), "ignore_watergrid");
		CheckTrue(IsIgnoredSurfaceOrNonSeabedName("EdgeMirror_Skirt"), "ignore_edgemirror");
		CheckTrue(IsIgnoredSurfaceOrNonSeabedName("PlayerBounds_Orig"), "ignore_playerbounds");
		CheckTrue(IsIgnoredSurfaceOrNonSeabedName("BP_Diver_C_2147482309"), "ignore_diver");
		CheckTrue(IsIgnoredSurfaceOrNonSeabedName("BP_Shark_C_0"), "ignore_shark");
		CheckTrue(IsIgnoredSurfaceOrNonSeabedName("AbyssPlane_0"), "ignore_abyss_plane");
		CheckTrue(IsIgnoredSurfaceOrNonSeabedName("Sky_side1"), "ignore_sky_side");
		CheckTrue(IsIgnoredSurfaceOrNonSeabedName("SharkOobBackdrop"), "ignore_oob_backdrop");
		CheckTrue(!IsIgnoredSurfaceOrNonSeabedName("StaticMeshActor_0:SM_CrackCanyon_Terrain"), "accept_terrain_hit");
		CheckTrue(!IsIgnoredSurfaceOrNonSeabedName("SM_CaribicWreck_TerrainNoHull"), "accept_caribicwreck_terrain");

		// 5. Round 8: Engine primitive / Cube rejection & hydrated terrain identification
		CheckTrue(IsEnginePrimitiveMeshNameOrPath("Cube", "/Engine/BasicShapes/Cube"), "reject_engine_basicshape_cube");
		CheckTrue(IsEnginePrimitiveMeshNameOrPath("Cube", ""), "reject_cube_by_name");
		CheckTrue(IsEnginePrimitiveMeshNameOrPath("Plane", "/Engine/BasicShapes/Plane"), "reject_engine_plane");
		CheckTrue(IsEnginePrimitiveMeshNameOrPath("EditorCube", "/Engine/EditorMeshes/EditorCube"), "reject_editor_cube");
		CheckTrue(!IsEnginePrimitiveMeshNameOrPath("SM_CubaCaves_Terrain", "/Game/Shark/Levels/CubaCaves/Terrain/SM_CubaCaves_Terrain"), "keep_cubacaves_terrain");
		CheckTrue(!IsEnginePrimitiveMeshNameOrPath("SM_AfricaReef_Terrain", "/Game/Shark/Levels/AfricaReef/Terrain/SM_AfricaReef_Terrain"), "keep_africareef_terrain");

		CheckTrue(IsHydratedTerrainMeshNameOrPath("SM_AfricaReef_Terrain", "/Game/Shark/Levels/AfricaReef/Terrain/SM_AfricaReef_Terrain"), "identify_africareef_terrain");
		CheckTrue(IsHydratedTerrainMeshNameOrPath("FMesh_B5_TerrainNoHull", "/Game/Shark/Levels/CaribicWreck/FMesh_B5_TerrainNoHull"), "identify_caribicwreck_terrainnohull");
		CheckTrue(!IsHydratedTerrainMeshNameOrPath("Cube", "/Engine/BasicShapes/Cube"), "cube_is_not_terrain");
		CheckTrue(!IsHydratedTerrainMeshNameOrPath("SM_AfricaReef_EdgeMirror", "/Game/Shark/Maps/EdgeMirrors/SM_AfricaReef_EdgeMirror"), "edgemirror_is_not_terrain");
		CheckTrue(!IsHydratedTerrainMeshNameOrPath("SM_RockProp", "/Game/Shark/Levels/AfricaReef/Props/SM_RockProp"), "prop_is_not_terrain");

		// 6. ClassifySnapHit: reproduce StaticMeshActor_494:Cube bug + hidden/tag/volume guards
		CheckTrue(
			ClassifySnapHit("StaticMeshActor_494", "StaticMeshActor", "StaticMeshComponent0", "Cube", "/Engine/BasicShapes/Cube", false, false, false) == EHitCategory::Ignored,
			"classify_staticmeshactor_494_cube_ignored");
		CheckTrue(
			ClassifySnapHit("StaticMeshActor_0", "StaticMeshActor", "StaticMeshComponent0", "SM_AfricaReef_Terrain", "/Game/Shark/Levels/AfricaReef/Terrain/SM_AfricaReef_Terrain", false, false, false) == EHitCategory::TerrainSeabed,
			"classify_visible_africareef_terrain");
		CheckTrue(
			ClassifySnapHit("StaticMeshActor_0", "StaticMeshActor", "StaticMeshComponent0", "SM_CaribicWreck_Terrain", "/Game/Shark/Levels/CaribicWreck/Terrain/SM_CaribicWreck_Terrain", false, false, true) == EHitCategory::Ignored,
			"classify_hidden_terrain_ignored");
		CheckTrue(
			ClassifySnapHit("StaticMeshActor_0", "StaticMeshActor", "StaticMeshComponent_1", "SM_AfricaReef_Terrain", "/Game/Shark/Levels/AfricaReef/Terrain/SM_AfricaReef_Terrain", true, false, false) == EHitCategory::Ignored,
			"classify_oob_backdrop_tag_on_terrain_actor_ignored");
		CheckTrue(
			ClassifySnapHit("BlockingVolume_1", "BlockingVolume", "BrushComponent0", "", "", false, true, false) == EHitCategory::Ignored,
			"classify_volume_ignored");
		CheckTrue(
			ClassifySnapHit("StaticMeshActor_12", "StaticMeshActor", "StaticMeshComponent0", "SM_CoralProp", "/Game/Shark/Levels/AfricaReef/Props/SM_CoralProp", false, false, false) == EHitCategory::OtherWorldGeo,
			"classify_non_terrain_prop_other");

		// 7. SelectBestSeabedCandidate: never lock on Cube-only or non-terrain-only; pick highest valid below-water terrain hit
		{
			const std::vector<FTraceHitCandidate> CubeOnly = {
				{ -2639.0, EHitCategory::Ignored, "StaticMeshActor_494:Cube", "StaticMeshComponent0" },
			};
			const FSeabedSelectionResult Res = SelectBestSeabedCandidate(CubeOnly, 37.5, 10.0, true);
			CheckTrue(!Res.bFound, "cube_only_never_locks");
			CheckTrue(Res.TotalCandidates == 1 && Res.IgnoredCount == 1 && Res.ValidTerrainCount == 0, "cube_only_counts");
		}
		{
			const std::vector<FTraceHitCandidate> NonTerrainOnly = {
				{ -120.0, EHitCategory::OtherWorldGeo, "StaticMeshActor_12:SM_CoralProp", "StaticMeshComponent0" },
				{ -2639.0, EHitCategory::Ignored, "StaticMeshActor_494:Cube", "StaticMeshComponent0" },
			};
			const FSeabedSelectionResult Res = SelectBestSeabedCandidate(NonTerrainOnly, 37.5, 10.0, true);
			CheckTrue(!Res.bFound, "non_terrain_only_keeps_retrying");
			CheckTrue(Res.TotalCandidates == 2 && Res.ValidBelowWaterCount == 1 && Res.ValidTerrainCount == 0 && Res.IgnoredCount == 1, "non_terrain_only_counts");
		}
		{
			const std::vector<FTraceHitCandidate> MultiHits = {
				{  220.0, EHitCategory::TerrainSeabed, "StaticMeshActor_0:SM_AfricaReef_Terrain", "StaticMeshComponent0" }, // above-water cliff (skip)
				{   37.5, EHitCategory::Ignored,       "WaterSurface:SM_WaterGrid",               "StaticMeshComponent0" }, // water plane (ignored)
				{ -420.0, EHitCategory::TerrainSeabed, "StaticMeshActor_0:SM_AfricaReef_Terrain", "StaticMeshComponent0" }, // deeper seabed
				{ -180.0, EHitCategory::TerrainSeabed, "StaticMeshActor_0:SM_AfricaReef_Terrain", "StaticMeshComponent0" }, // highest valid seabed
				{ -2639.0, EHitCategory::Ignored,      "StaticMeshActor_494:Cube",                "StaticMeshComponent0" }, // deep Cube (ignored)
			};
			const FSeabedSelectionResult Res = SelectBestSeabedCandidate(MultiHits, 37.5, 10.0, true);
			CheckTrue(Res.bFound, "multi_hits_finds_terrain");
			CheckTrue(Res.SelectedIndex == 3, "multi_hits_picks_highest_below_water_terrain");
			CheckTrue(Res.TotalCandidates == 5 && Res.ValidTerrainCount == 2 && Res.IgnoredCount == 2, "multi_hits_sanity_counts");
		}

		// 8. ShouldAttemptSeabedSnap readiness & 6.0 s retry window gating
		CheckTrue(!ShouldAttemptSeabedSnap(true, true, 0.20), "wait_until_min_settle");
		CheckTrue(!ShouldAttemptSeabedSnap(false, true, 0.36), "wait_for_dev_ready_at_036s");
		CheckTrue(!ShouldAttemptSeabedSnap(true, false, 0.36), "wait_for_terrain_collision_ready");
		CheckTrue(ShouldAttemptSeabedSnap(true, true, 0.36), "attempt_once_dev_and_terrain_ready");
		CheckTrue(ShouldAttemptSeabedSnap(false, true, 2.05), "dev_ready_fallback_after_2s_if_terrain_ready");
		CheckTrue(!ShouldAttemptSeabedSnap(false, false, 2.05), "still_wait_if_terrain_not_ready_after_2s");
		CheckTrue(ShouldAttemptSeabedSnap(true, true, 5.95), "retry_active_within_6s_window");
		CheckTrue(!ShouldAttemptSeabedSnap(true, true, 6.05), "stop_retrying_after_6s_window");

		// 9. Round 8 Fix 2: ShouldAllowOtherGeoFallback & CPU double-sided segment-triangle intersection
		CheckTrue(ShouldAllowOtherGeoFallback(true, 0.40), "other_geo_allowed_once_terrain_hydrated");
		CheckTrue(!ShouldAllowOtherGeoFallback(false, 1.50), "other_geo_deferred_before_terrain_or_3s");
		CheckTrue(ShouldAllowOtherGeoFallback(false, 3.05), "other_geo_allowed_after_3s_fallback");
		{
			const FVec3d RayStart{ -1372.0, 3207.0, 2000.0 };
			const FVec3d RayEnd{ -1372.0, 3207.0, -20000.0 };

			// Sloped seabed triangle facing upward (CCW)
			const FVec3d A{ -1500.0, 3100.0, -500.0 };
			const FVec3d B{ -1200.0, 3100.0, -600.0 };
			const FVec3d C{ -1372.0, 3400.0, -400.0 };
			double HitT = 0.0;
			FVec3d HitPt;
			CheckTrue(IntersectSegmentTriangleDoubleSided(RayStart, RayEnd, A, B, C, HitT, HitPt), "cpu_ray_tri_frontface_hit");
			CheckNear(HitPt.X, -1372.0, 1e-6, "cpu_ray_tri_hit_x");
			CheckNear(HitPt.Y, 3207.0, 1e-6, "cpu_ray_tri_hit_y");
			CheckTrue(IsValidSeabedHitZ(HitPt.Z, 37.5) && HitPt.Z < -400.0 && HitPt.Z > -600.0, "cpu_ray_tri_hit_z_in_range");

			// Reversed winding (backface) must still hit with exact same Z
			double BackT = 0.0;
			FVec3d BackPt;
			CheckTrue(IntersectSegmentTriangleDoubleSided(RayStart, RayEnd, A, C, B, BackT, BackPt), "cpu_ray_tri_backface_hit");
			CheckNear(BackPt.Z, HitPt.Z, 1e-9, "cpu_ray_tri_backface_same_z");

			// Ray landing directly on a shared triangle edge must hit (edge epsilon)
			const FVec3d EdgeStart{ -1350.0, 3100.0, 2000.0 };
			const FVec3d EdgeEnd{ -1350.0, 3100.0, -20000.0 };
			double EdgeT = 0.0;
			FVec3d EdgePt;
			CheckTrue(IntersectSegmentTriangleDoubleSided(EdgeStart, EdgeEnd, A, B, C, EdgeT, EdgePt), "cpu_ray_tri_edge_seam_hit");
			CheckNear(EdgePt.Z, -550.0, 1e-6, "cpu_ray_tri_edge_seam_z");

			// Ray missing outside triangle XY must return false
			const FVec3d MissStart{ -500.0, 3207.0, 2000.0 };
			const FVec3d MissEnd{ -500.0, 3207.0, -20000.0 };
			CheckTrue(!IntersectSegmentTriangleDoubleSided(MissStart, MissEnd, A, B, C, HitT, HitPt), "cpu_ray_tri_miss_outside");

			// Vertical / parallel triangle must return false cleanly (no NaN)
			const FVec3d V0{ -1372.0, 3100.0, -100.0 };
			const FVec3d V1{ -1372.0, 3300.0, -100.0 };
			const FVec3d V2{ -1372.0, 3200.0, -900.0 };
			CheckTrue(!IntersectSegmentTriangleDoubleSided(RayStart, RayEnd, V0, V1, V2, HitT, HitPt), "cpu_ray_tri_vertical_wall_no_hit");

			// Triangle below segment end must not hit
			const FVec3d DeepA{ -1500.0, 3100.0, -25000.0 };
			const FVec3d DeepB{ -1200.0, 3100.0, -25000.0 };
			const FVec3d DeepC{ -1372.0, 3400.0, -25000.0 };
			CheckTrue(!IntersectSegmentTriangleDoubleSided(RayStart, RayEnd, DeepA, DeepB, DeepC, HitT, HitPt), "cpu_ray_tri_below_segment_miss");
		}
		{
			// When bRequireTerrain=false (after terrain hydrated & missed at exact XY), OtherWorldGeo is accepted while Ignored is still rejected
			const std::vector<FTraceHitCandidate> WreckOverCutout = {
				{ -220.0, EHitCategory::OtherWorldGeo, "StaticMeshActor_12:SM_CaribicWreck_Hull", "StaticMeshComponent0" },
				{ -2639.0, EHitCategory::Ignored,      "StaticMeshActor_494:Cube",               "StaticMeshComponent0" },
			};
			const FSeabedSelectionResult Res = SelectBestSeabedCandidate(WreckOverCutout, 37.5, 10.0, /*bRequireTerrain=*/false);
			CheckTrue(Res.bFound && Res.SelectedIndex == 0, "other_geo_fallback_selects_wreck_not_cube");
		}
	}
}

int main()
{
	TestPythonReferenceParity();
	TestAll16MapsAdaptiveAndUnbypassable();
	TestCornerDiagonalAndMurkierSettings();
	TestRockGateWallCapAndMpcAbyssBlending();
	TestAfricaReefOobCoastalBackdropClassification();
	TestStormNightMurkWallAndOwnTintColor();
	TestQaSnapOptionParsingAndPlacementMath();

	if (GFailures == 0)
	{
		std::printf("ALL SharkBoundaryMurkMath + SharkQaSnap C++ TESTS PASSED.\n");
		return 0;
	}
	std::fprintf(stderr, "FAILED: %d check(s).\n", GFailures);
	return 1;
}
