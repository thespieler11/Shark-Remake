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

	void TestRockGateWallCapAndMpcAbyssBlending()
	{
		using namespace SharkMurk;

		// 1. ComputeEffectiveBoundaryWallM preserves approved Tahiti / CaribicReef / RhodosTemple exactly,
		//    caps clearer 2001 maps at 8.25 m, and tightens to terrain overhang down to 7.0 m.
		const double TahitiRawD95 = std::sqrt(3.0) / (3.20 / 15.0);     // ~8.11899 m
		const double RhodosRawD95 = std::sqrt(3.0) / (3.50 / 15.0);     // ~7.42307 m
		const double RockGateRawD95 = std::sqrt(3.0) / (2.30 / 15.0);   // ~11.29598 m
		const double HawaiiRawD95 = std::sqrt(3.0) / (2.00 / 15.0);     // ~12.99038 m

		CheckNear(ComputeEffectiveBoundaryWallM(TahitiRawD95, 6.5), TahitiRawD95, 1e-9, "tahiti_unchanged");
		CheckNear(ComputeEffectiveBoundaryWallM(RhodosRawD95, 6.0), RhodosRawD95, 1e-9, "rhodos_unchanged");
		CheckNear(ComputeEffectiveBoundaryWallM(RockGateRawD95, 0.0), 8.25, 1e-9, "rockgate_uncapped_overhang_uses_825");
		CheckNear(ComputeEffectiveBoundaryWallM(RockGateRawD95, 6.95), 7.0, 1e-9, "rockgate_overhang_tightens_to_70");
		CheckNear(ComputeEffectiveBoundaryWallM(RockGateRawD95, 7.91), 7.91, 1e-9, "rockgate_overhang_791");
		CheckNear(ComputeEffectiveBoundaryWallM(HawaiiRawD95, 10.5), 8.25, 1e-9, "hawaii_capped_at_825");
		CheckNear(ComputeEffectiveBoundaryWallM(HawaiiRawD95, 3.0), 7.0, 1e-9, "hawaii_floored_at_70");

		// 2. L_RockGate exact flagged camera pos (3332, 1695) -> d = 101 cm <= OuterMarginCm (200 cm) -> t == 1.0,
		//    and MPC_DiveLight AbyssStartM / AbyssGradStr / SurfFogK ramp to boundary target even under F8 cheats.
		const FPlayableBounds2D RockBounds{ -1489.0, 3433.0, -1441.0, 3865.0 };
		const FBandConfig RockBand = ComputeAdaptiveBandConfig(RockBounds);
		const double RockEffWall = ComputeEffectiveBoundaryWallM(RockGateRawD95, 6.95);

		FVisibilityParams RockCanon;
		RockCanon.FogEndM = 23.8333;
		RockCanon.FogTurbidity = 1.0;
		RockCanon.MurkPerM = 0.065;
		RockCanon.FogRhoPerM = 0.065;
		RockCanon.AbyssStartM = 14.0;
		RockCanon.AbyssGradStr = 0.75;
		RockCanon.SurfFogK = 0.0;

		FVisibilityParams RockOrig = RockCanon;
		RockOrig.FogEndM = RockEffWall;
		RockOrig.FogRhoPerM = std::sqrt(3.0) / RockEffWall;
		RockOrig.MurkPerM = 3.5 / RockEffWall;
		RockOrig.MurkReplace = 1.0;
		RockOrig.EdgeDistM = RockEffWall;
		RockOrig.AbyssStartM = 0.0;
		RockOrig.AbyssGradStr = 1.65;
		RockOrig.SurfFogK = 0.15;

		// F8 DevStudio cheat trying to push AbyssStartM=60m, AbyssGradStr=0, FogEndM=50m
		FVisibilityParams RockCheat = RockCanon;
		RockCheat.FogEndM = 50.0;
		RockCheat.AbyssStartM = 60.0;
		RockCheat.AbyssGradStr = 0.0;
		RockCheat.SurfFogK = 0.0;

		const FBlendResult RockEdge = EvaluateBoundaryMurk(3332.0, 1695.0, RockBounds, RockBand, RockCanon, RockOrig, RockCheat);
		CheckNear(RockEdge.Factor.DistanceCm, 101.0, 1e-9, "rockgate_shot_dist");
		CheckNear(RockEdge.Factor.T, 1.0, 1e-12, "rockgate_shot_t");
		CheckNear(RockEdge.Blended.FogEndM, 7.0, 1e-9, "rockgate_shot_fogend");
		CheckNear(RockEdge.Blended.AbyssStartM, 0.0, 1e-9, "rockgate_shot_abyss_start");
		CheckNear(RockEdge.Blended.AbyssGradStr, 1.65, 1e-9, "rockgate_shot_abyss_grad");
		CheckNear(RockEdge.Blended.SurfFogK, 0.15, 1e-9, "rockgate_shot_surf_fog");

		// Center of L_RockGate remains completely untouched
		const FBlendResult RockCenter = EvaluateBoundaryMurk(972.0, 1212.0, RockBounds, RockBand, RockCanon, RockOrig, RockCanon);
		CheckNear(RockCenter.Factor.T, 0.0, 1e-12, "rockgate_center_t");
		CheckNear(RockCenter.Blended.AbyssStartM, 14.0, 1e-9, "rockgate_center_abyss_start");
		CheckNear(RockCenter.Blended.AbyssGradStr, 0.75, 1e-9, "rockgate_center_abyss_grad");

		// L_TahitiIsland preserves AbyssGradStr=2.0 (murkier than 1.65 floor)
		const FPlayableBounds2D TahitiBounds{ -3313.0, 3841.0, -25.0, 4081.0 };
		const FBandConfig TahitiBand = ComputeAdaptiveBandConfig(TahitiBounds);
		FVisibilityParams TahitiCanon = RockCanon;
		TahitiCanon.FogEndM = 36.9;
		TahitiCanon.AbyssStartM = 0.0;
		TahitiCanon.AbyssGradStr = 2.0;
		TahitiCanon.SurfFogK = 0.103623;
		FVisibilityParams TahitiOrig = TahitiCanon;
		TahitiOrig.FogEndM = TahitiRawD95;
		TahitiOrig.AbyssStartM = 0.0;
		TahitiOrig.AbyssGradStr = 1.65;
		TahitiOrig.SurfFogK = 0.15;
		const FBlendResult TahitiEdge = EvaluateBoundaryMurk(212.0, 3955.0, TahitiBounds, TahitiBand, TahitiCanon, TahitiOrig, TahitiCanon);
		CheckNear(TahitiEdge.Factor.T, 1.0, 1e-12, "tahiti_shot_t");
		CheckNear(TahitiEdge.Blended.FogEndM, TahitiRawD95, 1e-6, "tahiti_shot_fogend");
		CheckNear(TahitiEdge.Blended.AbyssStartM, 0.0, 1e-9, "tahiti_shot_abyss_start");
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
	}
}

int main()
{
	TestPythonReferenceParity();
	TestAll16MapsAdaptiveAndUnbypassable();
	TestCornerDiagonalAndMurkierSettings();
	TestRockGateWallCapAndMpcAbyssBlending();
	TestAfricaReefOobCoastalBackdropClassification();

	if (GFailures == 0)
	{
		std::printf("ALL SharkBoundaryMurkMath C++ TESTS PASSED (16/16 maps + parity + corner continuity + RockGate wall/MPC + AfricaReef OOB backdrop).\n");
		return 0;
	}
	std::fprintf(stderr, "FAILED: %d check(s).\n", GFailures);
	return 1;
}
