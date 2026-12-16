// Standalone C++17 unit test for SharkBoundaryMurkMath.h (zero UE dependency).
// Compiles directly against the plugin's pure math header to verify exact parity
// with tests/murk_edges/murk_blend.py plus runtime adaptive-band & zero-pop invariants.
//
// Build & run (MSVC Developer Command Prompt):
//   cl /EHsc /W4 /std:c++17 /I project\Plugins\SharkRuntimeHydrator\Source\SharkRuntimeHydrator\Private tests\murk_edges\test_boundary_murk_math.cpp /Fe:test_boundary_murk_math.exe
//   .\test_boundary_murk_math.exe

#include "SharkBoundaryMurkMath.h"

#include <cmath>
#include <cstdio>
#include <cstdlib>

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
}

int main()
{
	TestPythonReferenceParity();
	TestAll16MapsAdaptiveAndUnbypassable();
	TestCornerDiagonalAndMurkierSettings();

	if (GFailures == 0)
	{
		std::printf("ALL SharkBoundaryMurkMath C++ TESTS PASSED (16/16 maps + parity + corner continuity).\n");
		return 0;
	}
	std::fprintf(stderr, "FAILED: %d check(s).\n", GFailures);
	return 1;
}
