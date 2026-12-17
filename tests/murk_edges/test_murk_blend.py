"""Unit tests for the Shark! Remake boundary-murk blend reference implementation.

Run from repository root with:
    python -m unittest discover -s tests/murk_edges -v
"""

from __future__ import annotations

import math
import unittest

from murk_blend import (
    MAP_MURK_PRESETS,
    PlayableBounds,
    VisibilityParams,
    VisibilitySettings,
    apply_visibility_settings,
    blend_boundary_murk,
    blend_boundary_murk_color,
    blend_dark_boundary_murk_color,
    compute_blend_factor,
    compute_dark_effective_boundary_wall_m,
    compute_effective_boundary_wall_m,
    compute_snap_placement,
    distance_to_boundary,
    enforce_murk_floor,
    is_ignored_surface_or_non_seabed_name,
    is_oob_coastal_backdrop_triangle,
    is_oob_terrain_backdrop_triangle,
    is_submerged_for_oob_backdrop,
    is_valid_seabed_hit_z,
    normalize_boundary_target,
    parse_start_map_snap_options,
    recommended_band_width,
    select_snap_pitch,
    should_allow_boundary_clamping,
    should_promote_non_mid_blendable,
    smoothstep01,
)


class TestBoundaryMurkBlend(unittest.TestCase):
    def setUp(self) -> None:
        # Representative playable bounds (200 m x 160 m in UE cm).
        self.bounds = PlayableBounds(min_x=-10000.0, max_x=10000.0, min_y=-8000.0, max_y=8000.0)
        self.band_width = 2500.0  # 25 m transition band

        # Enhanced interior (clear, readable, e.g. HawaiiWreck-like)
        self.interior = VisibilityParams(
            murk_per_m=0.075,
            fog_rho_per_m=0.055,
            fog_end_m=23.1667,
            murk_replace=0.80,
            fog_turbidity=1.00,
            depth_darken_per_m=0.012,
            fog_start_m=3.0,
            edge_dist_m=90.0,
        )

        # Original-game boundary murk target (dense, edge-hiding)
        self.original_murk = VisibilityParams(
            murk_per_m=0.28,
            fog_rho_per_m=0.22,
            fog_end_m=10.0,
            murk_replace=1.00,
            fog_turbidity=1.35,
            depth_darken_per_m=0.030,
            fog_start_m=1.0,
            edge_dist_m=18.0,
        )

    def _assert_params_close(
        self,
        actual: VisibilityParams,
        expected: VisibilityParams,
        places: int = 9,
    ) -> None:
        self.assertAlmostEqual(actual.murk_per_m, expected.murk_per_m, places=places)
        self.assertAlmostEqual(actual.fog_rho_per_m, expected.fog_rho_per_m, places=places)
        self.assertAlmostEqual(actual.fog_end_m, expected.fog_end_m, places=places)
        self.assertAlmostEqual(actual.murk_replace, expected.murk_replace, places=places)
        self.assertAlmostEqual(actual.fog_turbidity, expected.fog_turbidity, places=places)
        self.assertAlmostEqual(actual.depth_darken_per_m, expected.depth_darken_per_m, places=places)
        self.assertAlmostEqual(actual.fog_start_m, expected.fog_start_m, places=places)
        self.assertAlmostEqual(actual.edge_dist_m, expected.edge_dist_m, places=places)

    def test_interior_gives_zero_blend_and_interior_params(self) -> None:
        interior_points = [
            (0.0, 0.0),
            (5000.0, 3000.0),
            (-7499.0, 0.0),
            (7500.0, 0.0),
            (0.0, -5500.0),
            (7500.0, 5500.0),
        ]
        for pt in interior_points:
            with self.subTest(point=pt):
                res = blend_boundary_murk(
                    pt, self.bounds, self.interior, self.original_murk, self.band_width
                )
                self.assertEqual(res.band_u, 0.0)
                self.assertEqual(res.t, 0.0)
                self._assert_params_close(res.blended, self.interior)
                self._assert_params_close(res.boundary_floor, self.interior)

    def test_at_and_beyond_boundary_gives_one_blend_and_original_murk(self) -> None:
        edge_and_outside_points = [
            (10000.0, 0.0),
            (-10000.0, 0.0),
            (0.0, 8000.0),
            (0.0, -8000.0),
            (10000.0, 8000.0),
            (-10000.0, -8000.0),
            (10000.0, -8000.0),
            (-10000.0, 8000.0),
            (10001.0, 0.0),
            (15000.0, 0.0),
            (-12500.0, 200.0),
            (0.0, 9500.0),
            (0.0, -14000.0),
            (13000.0, 11000.0),
            (-13000.0, -11000.0),
        ]
        for pt in edge_and_outside_points:
            with self.subTest(point=pt):
                res = blend_boundary_murk(
                    pt, self.bounds, self.interior, self.original_murk, self.band_width
                )
                self.assertLessEqual(res.distance_to_boundary, 0.0)
                self.assertEqual(res.band_u, 1.0)
                self.assertEqual(res.t, 1.0)
                self._assert_params_close(res.blended, self.original_murk)
                self._assert_params_close(res.boundary_floor, self.original_murk)

    def test_smoothstep_exact_values_and_edge_symmetry(self) -> None:
        mid_points = [
            (10000.0 - 1250.0, 0.0),
            (-10000.0 + 1250.0, 0.0),
            (0.0, 8000.0 - 1250.0),
            (0.0, -8000.0 + 1250.0),
        ]
        for pt in mid_points:
            d, u, t = compute_blend_factor(pt, self.bounds, self.band_width)
            self.assertAlmostEqual(d, 1250.0, places=9)
            self.assertAlmostEqual(u, 0.5, places=9)
            self.assertAlmostEqual(t, 0.5, places=9)

        _, u_q1, t_q1 = compute_blend_factor((10000.0 - 1875.0, 0.0), self.bounds, self.band_width)
        _, u_q3, t_q3 = compute_blend_factor((10000.0 - 625.0, 0.0), self.bounds, self.band_width)
        self.assertAlmostEqual(u_q1, 0.25, places=9)
        self.assertAlmostEqual(t_q1, 0.15625, places=9)
        self.assertAlmostEqual(u_q3, 0.75, places=9)
        self.assertAlmostEqual(t_q3, 0.84375, places=9)
        self.assertAlmostEqual(t_q1 + t_q3, 1.0, places=12)

        self.assertEqual(smoothstep01(-0.5), 0.0)
        self.assertEqual(smoothstep01(0.0), 0.0)
        self.assertEqual(smoothstep01(1.0), 1.0)
        self.assertEqual(smoothstep01(1.5), 1.0)

    def test_monotonic_non_decreasing_as_distance_shrinks(self) -> None:
        rays = [
            ("east", (0.0, 0.0), (11000.0, 0.0)),
            ("west", (0.0, 0.0), (-11000.0, 0.0)),
            ("north", (0.0, 0.0), (0.0, 9000.0)),
            ("south", (0.0, 0.0), (0.0, -9000.0)),
            ("northeast_corner", (0.0, 0.0), (11000.0, 9000.0)),
        ]
        setting_cases = [
            ("default", None),
            ("clear_mod", VisibilitySettings(fog_density_scale=0.25, user_water_bri=2.0, dev_fog_end_m=150.0)),
            ("murkier_mod", VisibilitySettings(fog_density_scale=2.5, user_water_bri=0.6)),
        ]
        steps = 400
        eps = 1e-12

        for ray_name, p0, p1 in rays:
            for cfg_name, cfg in setting_cases:
                with self.subTest(ray=ray_name, config=cfg_name):
                    prev = None
                    for i in range(steps + 1):
                        alpha = i / steps
                        pt = (p0[0] + (p1[0] - p0[0]) * alpha, p0[1] + (p1[1] - p0[1]) * alpha)
                        cur = blend_boundary_murk(
                            pt,
                            self.bounds,
                            self.interior,
                            self.original_murk,
                            self.band_width,
                            settings=cfg,
                        )
                        if prev is not None:
                            self.assertLessEqual(cur.distance_to_boundary, prev.distance_to_boundary + eps)
                            self.assertGreaterEqual(cur.t, prev.t - eps)
                            self.assertGreaterEqual(cur.blended.murk_per_m, prev.blended.murk_per_m - eps)
                            self.assertGreaterEqual(cur.blended.fog_rho_per_m, prev.blended.fog_rho_per_m - eps)
                            self.assertGreaterEqual(cur.blended.murk_replace, prev.blended.murk_replace - eps)
                            self.assertGreaterEqual(cur.blended.fog_turbidity, prev.blended.fog_turbidity - eps)
                            self.assertGreaterEqual(
                                cur.blended.depth_darken_per_m, prev.blended.depth_darken_per_m - eps
                            )
                            self.assertLessEqual(cur.blended.fog_end_m, prev.blended.fog_end_m + eps)
                            self.assertLessEqual(cur.blended.fog_start_m, prev.blended.fog_start_m + eps)
                            self.assertLessEqual(cur.blended.edge_dist_m, prev.blended.edge_dist_m + eps)
                            self.assertLessEqual(
                                cur.blended.effective_fog_wall_m, prev.blended.effective_fog_wall_m + eps
                            )
                        prev = cur

    def test_continuity_small_steps_no_pops_including_corner_diagonal(self) -> None:
        step = 10.0
        max_dt = (1.5 / self.band_width) * step + 1e-12
        dmurk_bound = max_dt * abs(self.original_murk.murk_per_m - self.interior.murk_per_m) + 1e-12
        dfog_end_bound = max_dt * abs(self.original_murk.fog_end_m - self.interior.fog_end_m) + 1e-12
        drep_bound = max_dt * abs(self.original_murk.murk_replace - self.interior.murk_replace) + 1e-12

        prev = None
        for k in range(320):
            x = 7000.0 + k * step
            cur = blend_boundary_murk(
                (x, 0.0), self.bounds, self.interior, self.original_murk, self.band_width
            )
            if prev is not None:
                self.assertLessEqual(abs(cur.t - prev.t), max_dt)
                self.assertLessEqual(abs(cur.blended.murk_per_m - prev.blended.murk_per_m), dmurk_bound)
                self.assertLessEqual(abs(cur.blended.fog_end_m - prev.blended.fog_end_m), dfog_end_bound)
                self.assertLessEqual(abs(cur.blended.murk_replace - prev.blended.murk_replace), drep_bound)
            prev = cur

        prev = None
        for k in range(101):
            x = 8500.0 + k * step
            cur = blend_boundary_murk(
                (x, 7000.0), self.bounds, self.interior, self.original_murk, self.band_width
            )
            if prev is not None:
                self.assertLessEqual(abs(cur.t - prev.t), max_dt)
                self.assertLessEqual(abs(cur.blended.murk_per_m - prev.blended.murk_per_m), dmurk_bound)
                self.assertLessEqual(abs(cur.blended.fog_end_m - prev.blended.fog_end_m), dfog_end_bound)
            prev = cur

    def test_settings_raising_visibility_never_reduce_boundary_murk(self) -> None:
        visibility_boost_configs = [
            ("mod_fog_density_scale_0.25", VisibilitySettings(fog_density_scale=0.25)),
            ("mod_fog_density_scale_0.0", VisibilitySettings(fog_density_scale=0.0)),
            ("max_user_water_bri", VisibilitySettings(user_water_bri=2.0)),
            ("fog_end_scale_5x", VisibilitySettings(fog_end_scale=5.0)),
            ("dev_fog_end_500m", VisibilitySettings(dev_fog_end_m=500.0)),
            ("dev_zero_depth_darken", VisibilitySettings(dev_depth_darken_per_m=0.0)),
            ("dev_zero_replace", VisibilitySettings(dev_murk_replace=0.0)),
            ("dev_low_turbidity", VisibilitySettings(dev_fog_turbidity=0.2)),
            (
                "combined_all_clear_cheats",
                VisibilitySettings(
                    style="enhanced",
                    user_water_bri=2.0,
                    fog_density_scale=0.01,
                    fog_end_scale=10.0,
                    dev_fog_end_m=2000.0,
                    dev_depth_darken_per_m=0.0,
                    dev_murk_replace=0.0,
                    dev_fog_turbidity=0.2,
                ),
            ),
            (
                "original_style_plus_clear_cheats",
                VisibilitySettings(
                    style="original",
                    user_water_bri=2.0,
                    fog_density_scale=0.01,
                    dev_fog_end_m=2000.0,
                    dev_murk_replace=0.0,
                    dev_fog_turbidity=0.2,
                ),
            ),
        ]

        ultra_clear_params = VisibilityParams(
            murk_per_m=0.0,
            fog_rho_per_m=0.0,
            fog_end_m=10000.0,
            murk_replace=0.0,
            fog_turbidity=0.2,
            depth_darken_per_m=0.0,
            fog_start_m=5000.0,
            edge_dist_m=10000.0,
        )

        probe_distances = [2400.0, 2000.0, 1250.0, 500.0, 100.0, 0.0, -500.0]

        for d in probe_distances:
            pt = (self.bounds.max_x - d, 0.0)
            baseline = blend_boundary_murk(
                pt, self.bounds, self.interior, self.original_murk, self.band_width
            )

            for label, cfg in visibility_boost_configs:
                with self.subTest(distance=d, config=label):
                    boosted = blend_boundary_murk(
                        pt,
                        self.bounds,
                        self.interior,
                        self.original_murk,
                        self.band_width,
                        settings=cfg,
                    )
                    self.assertEqual(boosted.t, baseline.t)
                    self.assertGreaterEqual(boosted.blended.murk_per_m, baseline.blended.murk_per_m)
                    self.assertGreaterEqual(boosted.blended.fog_rho_per_m, baseline.blended.fog_rho_per_m)
                    self.assertGreaterEqual(boosted.blended.murk_replace, baseline.blended.murk_replace)
                    self.assertGreaterEqual(boosted.blended.fog_turbidity, baseline.blended.fog_turbidity)
                    self.assertGreaterEqual(
                        boosted.blended.depth_darken_per_m, baseline.blended.depth_darken_per_m
                    )
                    self.assertLessEqual(boosted.blended.fog_end_m, baseline.blended.fog_end_m)
                    self.assertLessEqual(boosted.blended.fog_start_m, baseline.blended.fog_start_m)
                    self.assertLessEqual(boosted.blended.edge_dist_m, baseline.blended.edge_dist_m)
                    self.assertLessEqual(
                        boosted.blended.effective_fog_wall_m, baseline.blended.effective_fog_wall_m
                    )

            with self.subTest(distance=d, config="direct_ultra_clear_user_params"):
                boosted = blend_boundary_murk(
                    pt,
                    self.bounds,
                    self.interior,
                    self.original_murk,
                    self.band_width,
                    user_params=ultra_clear_params,
                )
                self.assertEqual(boosted.t, baseline.t)
                self._assert_params_close(boosted.blended, baseline.boundary_floor)

        edge_boosted = blend_boundary_murk(
            (self.bounds.max_x, 0.0),
            self.bounds,
            self.interior,
            self.original_murk,
            self.band_width,
            user_params=ultra_clear_params,
        )
        self.assertEqual(edge_boosted.t, 1.0)
        self._assert_params_close(edge_boosted.blended, self.original_murk)

    def test_murk_increasing_settings_honored_without_clearing_edge(self) -> None:
        heavy_murk = VisibilitySettings(fog_density_scale=4.0, user_water_bri=0.5)

        center_res = blend_boundary_murk(
            (0.0, 0.0), self.bounds, self.interior, self.original_murk, self.band_width, settings=heavy_murk
        )
        self.assertEqual(center_res.t, 0.0)
        self.assertAlmostEqual(center_res.blended.murk_per_m, 0.30, places=9)
        self.assertLess(center_res.blended.fog_end_m, self.interior.fog_end_m)

        edge_res = blend_boundary_murk(
            (self.bounds.max_x, 0.0),
            self.bounds,
            self.interior,
            self.original_murk,
            self.band_width,
            settings=heavy_murk,
        )
        self.assertEqual(edge_res.t, 1.0)
        self.assertAlmostEqual(edge_res.blended.murk_per_m, 0.30, places=9)
        self.assertAlmostEqual(edge_res.blended.fog_end_m, self.original_murk.fog_end_m, places=9)
        self.assertAlmostEqual(edge_res.blended.murk_replace, self.original_murk.murk_replace, places=9)

    def test_misconfigured_clearer_original_target_never_clears_boundary(self) -> None:
        bad_orig = VisibilityParams(
            murk_per_m=0.02,
            fog_rho_per_m=0.22,
            fog_end_m=60.0,
            murk_replace=0.50,
            fog_turbidity=0.80,
            depth_darken_per_m=0.005,
            fog_start_m=5.0,
            edge_dist_m=150.0,
        )
        norm = normalize_boundary_target(self.interior, bad_orig)
        self.assertEqual(norm.murk_per_m, self.interior.murk_per_m)
        self.assertEqual(norm.fog_rho_per_m, bad_orig.fog_rho_per_m)
        self.assertEqual(norm.fog_end_m, self.interior.fog_end_m)
        self.assertEqual(norm.murk_replace, self.interior.murk_replace)
        self.assertEqual(norm.fog_turbidity, self.interior.fog_turbidity)
        self.assertEqual(norm.depth_darken_per_m, self.interior.depth_darken_per_m)
        self.assertEqual(norm.fog_start_m, self.interior.fog_start_m)
        self.assertEqual(norm.edge_dist_m, self.interior.edge_dist_m)

        edge_res = blend_boundary_murk(
            (self.bounds.max_x, 0.0), self.bounds, self.interior, bad_orig, self.band_width
        )
        self._assert_params_close(edge_res.blended, norm)

    def test_input_validation_and_recommended_band_width(self) -> None:
        with self.assertRaises(ValueError):
            PlayableBounds(min_x=100.0, max_x=100.0, min_y=0.0, max_y=100.0)
        with self.assertRaises(ValueError):
            PlayableBounds(min_x=0.0, max_x=100.0, min_y=200.0, max_y=100.0)
        with self.assertRaises(ValueError):
            compute_blend_factor((0.0, 0.0), self.bounds, 0.0)
        with self.assertRaises(ValueError):
            compute_blend_factor((0.0, 0.0), self.bounds, -100.0)
        with self.assertRaises(ValueError):
            compute_blend_factor((math.nan, 0.0), self.bounds, 1000.0)
        with self.assertRaises(ValueError):
            distance_to_boundary((0.0, math.inf), self.bounds)
        with self.assertRaises(ValueError):
            VisibilitySettings(style="invalid")
        with self.assertRaises(ValueError):
            VisibilityParams(murk_per_m=0.1, fog_rho_per_m=0.1, fog_end_m=10.0, fog_start_m=12.0)
        with self.assertRaises(ValueError):
            blend_boundary_murk(
                (0.0, 0.0),
                self.bounds,
                self.interior,
                self.original_murk,
                self.band_width,
                user_params=self.interior,
                settings=VisibilitySettings(),
            )

        narrow = PlayableBounds(min_x=-2000.0, max_x=2000.0, min_y=-2000.0, max_y=2000.0)
        bw = recommended_band_width(narrow, target_band_width=2500.0, max_half_extent_fraction=0.35)
        self.assertAlmostEqual(bw, 700.0, places=9)
        _, _, t_center = compute_blend_factor(narrow.center, narrow, bw)
        self.assertEqual(t_center, 0.0)

    def test_all_16_active_map_presets_blend_and_resist_clear_settings(self) -> None:
        self.assertEqual(len(MAP_MURK_PRESETS), 16)
        cheat = VisibilitySettings(
            fog_density_scale=0.25,
            user_water_bri=2.0,
            dev_fog_end_m=500.0,
            dev_murk_replace=0.0,
        )
        for key, mp in MAP_MURK_PRESETS.items():
            with self.subTest(map_key=key):
                interior = VisibilityParams(
                    murk_per_m=mp.preset_murk,
                    fog_rho_per_m=mp.level_build_murk,
                    fog_end_m=mp.enhanced_fog_end_m,
                    murk_replace=0.80,
                    fog_turbidity=1.0,
                    depth_darken_per_m=0.012,
                    fog_start_m=2.0,
                    edge_dist_m=mp.far_scaled_m,
                )
                boundary_target = VisibilityParams(
                    murk_per_m=max(mp.preset_murk * 2.5, 0.25),
                    fog_rho_per_m=max(mp.level_build_murk * 2.5, 0.20),
                    fog_end_m=min(mp.enhanced_fog_end_m * 0.45, 14.0),
                    murk_replace=1.0,
                    fog_turbidity=1.25,
                    depth_darken_per_m=0.025,
                    fog_start_m=1.0,
                    edge_dist_m=min(mp.far_scaled_m, 18.0),
                )

                res_center = blend_boundary_murk(
                    self.bounds.center, self.bounds, interior, boundary_target, self.band_width
                )
                res_edge_default = blend_boundary_murk(
                    (self.bounds.max_x, 0.0), self.bounds, interior, boundary_target, self.band_width
                )
                res_edge_cheat = blend_boundary_murk(
                    (self.bounds.max_x, 0.0),
                    self.bounds,
                    interior,
                    boundary_target,
                    self.band_width,
                    settings=cheat,
                )

                self.assertEqual(res_center.t, 0.0)
                self.assertEqual(res_edge_default.t, 1.0)
                self.assertEqual(res_edge_cheat.t, 1.0)
                self._assert_params_close(res_edge_cheat.blended, res_edge_default.blended)
                self.assertLessEqual(res_edge_cheat.blended.fog_end_m, 14.0)
                self.assertGreaterEqual(res_edge_cheat.blended.murk_per_m, 0.25)

    def test_helpers_direct_api(self) -> None:
        user = apply_visibility_settings(
            self.interior,
            VisibilitySettings(fog_density_scale=0.5, user_water_bri=2.0),
        )
        self.assertAlmostEqual(user.murk_per_m, self.interior.murk_per_m * 0.5, places=9)
        self.assertAlmostEqual(user.fog_end_m, self.interior.fog_end_m * 1.35, places=9)

        clamped = enforce_murk_floor(user, self.original_murk)
        self._assert_params_close(clamped, self.original_murk)

    def test_effective_boundary_wall_cap_and_rockgate_mpc(self) -> None:
        tahiti_d95 = math.sqrt(3.0) / (3.20 / 15.0)
        rockgate_d95 = math.sqrt(3.0) / (2.30 / 15.0)
        hawaii_d95 = math.sqrt(3.0) / (2.00 / 15.0)

        self.assertAlmostEqual(compute_effective_boundary_wall_m(tahiti_d95, 6.5), tahiti_d95, places=9)
        self.assertAlmostEqual(compute_effective_boundary_wall_m(rockgate_d95, 0.0), 8.25, places=9)
        # 6.95 * 0.85 = 5.9075 -> floored at min_safe_wall_m = 6.0 m; 7.91 * 0.85 = 6.7235 m
        self.assertAlmostEqual(compute_effective_boundary_wall_m(rockgate_d95, 6.95), 6.0, places=9)
        self.assertAlmostEqual(compute_effective_boundary_wall_m(rockgate_d95, 7.91), 7.91 * 0.85, places=9)
        self.assertAlmostEqual(compute_effective_boundary_wall_m(hawaii_d95, 11.0), 8.25, places=9)

        rock_interior = VisibilityParams(
            murk_per_m=0.065,
            fog_rho_per_m=0.065,
            fog_end_m=23.8333,
            depth_darken_per_m=0.0,
            cam_dark_per_m=0.0,
            abyss_start_m=14.0,
            abyss_grad_str=0.75,
            surf_fog_k=0.0,
            world_bri_k=2.7926,
        )
        rock_orig = VisibilityParams(
            murk_per_m=3.5 / 6.0,
            fog_rho_per_m=math.sqrt(3.0) / 6.0,
            fog_end_m=6.0,
            fog_start_m=1.5,
            murk_replace=1.0,
            depth_darken_per_m=0.0,
            cam_dark_per_m=0.0,
            edge_dist_m=6.0,
            abyss_start_m=14.0,
            abyss_grad_str=0.75,
            surf_fog_k=0.0,
            world_bri_k=2.7926,
        )
        rock_cheat = VisibilityParams(
            murk_per_m=0.01,
            fog_rho_per_m=0.01,
            fog_end_m=50.0,
            fog_start_m=10.0,
            depth_darken_per_m=0.0,
            cam_dark_per_m=0.0,
            abyss_start_m=14.0,
            abyss_grad_str=0.75,
            surf_fog_k=0.0,
            world_bri_k=2.7926,
        )
        rock_bounds = PlayableBounds(-1489.0, 3433.0, -1441.0, 3865.0)
        # Seabed edge shot POS (3300, 1386, -470): d = 133 cm from +X bound 3433
        edge = blend_boundary_murk(
            (3433.0, 1386.0), rock_bounds, rock_interior, rock_orig, 1600.0, user_params=rock_cheat
        )
        self.assertAlmostEqual(edge.blended.fog_end_m, 6.0, places=9)
        self.assertAlmostEqual(edge.blended.fog_start_m, 1.5, places=9)
        self.assertAlmostEqual(edge.blended.murk_replace, 1.0, places=9)
        # Darkening & seabed brightness stay completely untouched at the edge
        self.assertAlmostEqual(edge.blended.depth_darken_per_m, 0.0, places=9)
        self.assertAlmostEqual(edge.blended.cam_dark_per_m, 0.0, places=9)
        self.assertAlmostEqual(edge.blended.abyss_start_m, 14.0, places=9)
        self.assertAlmostEqual(edge.blended.abyss_grad_str, 0.75, places=9)
        self.assertAlmostEqual(edge.blended.surf_fog_k, 0.0, places=9)
        self.assertAlmostEqual(edge.blended.world_bri_k, 2.7926, places=9)

        # Round 6 bright milky pale cyan/white murk color lift:
        #   - RockGate dark royal-blue deep/shallow lifts to Tahiti-bright pale milky cyan
        #   - Approved TahitiIsland stays 100% unchanged
        #   - Night/storm maps (allow_pale_lift=False) stay 100% unchanged (never brightened)
        pale_deep = (0.18, 0.38, 0.46)
        pale_shallow = (0.26, 0.58, 0.70)
        rg_deep_int = (0.0257, 0.0899, 0.1643)
        rg_shallow_int = (0.0540, 0.1891, 0.3457)
        self.assertEqual(blend_boundary_murk_color(rg_deep_int, pale_deep, 0.0, True), rg_deep_int)
        rg_edge_dp = blend_boundary_murk_color(rg_deep_int, pale_deep, 1.0, True, 0.75)
        rg_edge_sh = blend_boundary_murk_color(rg_shallow_int, pale_shallow, 1.0, True, 0.75)
        rg_edge_dp_luma = 0.2126 * rg_edge_dp[0] + 0.7152 * rg_edge_dp[1] + 0.0722 * rg_edge_dp[2]
        rg_edge_sh_luma = 0.2126 * rg_edge_sh[0] + 0.7152 * rg_edge_sh[1] + 0.0722 * rg_edge_sh[2]
        self.assertGreater(rg_edge_dp_luma, 0.32)   # Matches Tahiti deep murk brightness (~0.336)
        self.assertGreater(rg_edge_sh_luma, 0.48)   # Matches Tahiti shallow murk brightness (~0.563)
        self.assertGreater(rg_edge_dp[0], 0.14)     # Milky pale desaturation (not dark saturated blue)
        self.assertLess(rg_edge_dp[2] / rg_edge_dp[1], 1.45)  # Pale cyan (~Tahiti 1.40), not royal blue (1.83)

        # Approved TahitiIsland is already bright pale cyan -> exact identity
        tahiti_dp = (0.0715, 0.3935, 0.5492)
        tahiti_sh = (0.1197, 0.6588, 0.9196)
        self.assertEqual(blend_boundary_murk_color(tahiti_dp, pale_deep, 1.0, True, 0.75), tahiti_dp)
        self.assertEqual(blend_boundary_murk_color(tahiti_sh, pale_shallow, 1.0, True, 0.75), tahiti_sh)

        # Night/storm map (FloridaPlatform) -> exact identity, never brightened
        night_col = (0.0012, 0.0044, 0.0080)
        self.assertEqual(blend_boundary_murk_color(night_col, pale_deep, 1.0, False, 0.75), night_col)

        # Centre interior QA points give exact t == 0 on RockGate, AfricaReef, CaribicReef
        africa_bounds = PlayableBounds(-3073.0, 2641.0, -2041.0, 3361.0)
        caribic_bounds = PlayableBounds(-1993.0, 5485.0, -1177.0, 6289.0)
        self.assertEqual(compute_blend_factor((972.0, 1212.0), rock_bounds, 1600.0)[2], 0.0)
        self.assertEqual(compute_blend_factor((-216.0, 660.0), africa_bounds, 1756.0)[2], 0.0)
        self.assertEqual(compute_blend_factor((1746.0, 2556.0), caribic_bounds, 2200.0)[2], 0.0)
        # CaribicReef edge shot (5355, 2556) is 130 cm inside +X bound 5485
        d_cr, _, _ = compute_blend_factor((5355.0, 2556.0), caribic_bounds, 2200.0)
        self.assertAlmostEqual(d_cr, 130.0, places=9)

        # Delay(0.2) clamping & PPV promotion guards prevent racing BP_SharkGameMode::DevInit
        self.assertFalse(should_allow_boundary_clamping(False, 0.01))  # Tick 1 during Delay(0.2)
        self.assertFalse(should_allow_boundary_clamping(False, 0.19))
        self.assertTrue(should_allow_boundary_clamping(True, 0.21))    # DevInit complete
        self.assertTrue(should_allow_boundary_clamping(False, 1.50))   # Fallback timeout reached
        self.assertFalse(should_promote_non_mid_blendable(False, 0.05, False))  # Tick 4 during Delay(0.2)
        self.assertFalse(should_promote_non_mid_blendable(False, 0.25, False))  # Still < 1.5s fallback
        self.assertFalse(should_promote_non_mid_blendable(True, 0.25, True))    # GM owns DevPPMid
        self.assertTrue(should_promote_non_mid_blendable(True, 0.25, False))  # DevReady without GM MID
        self.assertTrue(should_promote_non_mid_blendable(False, 1.50, False))   # Fallback timeout reached

    def test_africa_reef_oob_coastal_backdrop_classification(self) -> None:
        africa = PlayableBounds(-3073.0, 2641.0, -2041.0, 3361.0)
        self.assertTrue(is_oob_coastal_backdrop_triangle(-800.0, 3368.0, -57.0, africa))
        self.assertTrue(is_oob_coastal_backdrop_triangle(-800.0, 3720.0, 744.0, africa))
        self.assertFalse(is_oob_coastal_backdrop_triangle(-800.0, 1500.0, 200.0, africa))
        self.assertFalse(is_oob_coastal_backdrop_triangle(-800.0, 3700.0, -350.0, africa))

        # 3-vertex classifier catches straddling properties_stone1 quads whose centroid sits >50 cm inside bounds
        self.assertTrue(
            is_oob_terrain_backdrop_triangle(
                (-1296.0, 3200.0, -57.0),
                (-288.0, 3200.0, -57.0),
                (-792.0, 3450.0, 744.0),
                africa,
                is_backdrop_slot=True,
            )
        )
        # Ground/coral slot coastal slab strictly outside +Y=3361 rising near/above surface is split
        self.assertTrue(
            is_oob_terrain_backdrop_triangle(
                (-1200.0, 3380.0, -120.0),
                (-900.0, 3390.0, -40.0),
                (-1050.0, 3650.0, 280.0),
                africa,
                is_backdrop_slot=False,
            )
        )
        # Ground/coral slot deep seabed overhang outside +Y=3361 (MaxZ < -60 cm) stays intact
        self.assertFalse(
            is_oob_terrain_backdrop_triangle(
                (-1200.0, 3400.0, -250.0),
                (-900.0, 3400.0, -240.0),
                (-1050.0, 3700.0, -280.0),
                africa,
                is_backdrop_slot=False,
            )
        )
        # Interior shallow rock inside bounds stays intact on both slot types
        self.assertFalse(
            is_oob_terrain_backdrop_triangle(
                (-800.0, 1400.0, -50.0),
                (-700.0, 1400.0, -50.0),
                (-750.0, 1500.0, 180.0),
                africa,
                is_backdrop_slot=False,
            )
        )

        # Near-surface submerged threshold (tight 5 cm below WaterSurfaceZ=37.5 -> 32.5 cm)
        self.assertTrue(is_submerged_for_oob_backdrop(-64.0, 37.5))  # AfricaReef POS Z=-95 -> CamZ=-64
        self.assertTrue(is_submerged_for_oob_backdrop(20.0, 37.5))   # Shallow underwater (previously popped in!)
        self.assertFalse(is_submerged_for_oob_backdrop(35.0, 37.5))  # At/above surface -> show coastline

    def test_storm_night_murk_wall_and_own_tint_color(self) -> None:
        crack_d95 = math.sqrt(3.0) / (3.20 / 15.0)
        aus_d95 = math.sqrt(3.0) / (3.30 / 15.0)
        hawaii_d95 = math.sqrt(3.0) / (2.00 / 15.0)
        florida_d95 = math.sqrt(3.0) / (3.00 / 15.0)

        # Dark/storm effective wall always caps <= 6.5 m and tightens to 0.85 * overhang (floor 5.0 m)
        self.assertAlmostEqual(compute_dark_effective_boundary_wall_m(crack_d95, 6.91), 6.91 * 0.85, places=9)
        self.assertAlmostEqual(compute_dark_effective_boundary_wall_m(crack_d95, 0.0), 6.5, places=9)
        self.assertAlmostEqual(compute_dark_effective_boundary_wall_m(aus_d95, 10.0), 6.5, places=9)
        self.assertAlmostEqual(compute_dark_effective_boundary_wall_m(hawaii_d95, 12.0), 6.5, places=9)
        self.assertAlmostEqual(compute_dark_effective_boundary_wall_m(florida_d95, 4.0), 5.0, places=9)

        # Daytime wall logic unchanged
        self.assertAlmostEqual(compute_effective_boundary_wall_m(crack_d95, 6.5), crack_d95, places=9)

        dark_maps = [
            ("L_CrackCanyon", (0.0080, 0.0207, 0.0455), (0.0039, 0.0102, 0.0224)),
            ("L_AustraliaReef", (0.0040, 0.0257, 0.0390), (0.0019, 0.0120, 0.0182)),
            ("L_Mystery", (0.0099, 0.0396, 0.0622), (0.0054, 0.0215, 0.0338)),
            ("L_PalauReef", (0.0029, 0.0162, 0.0208), (0.0014, 0.0080, 0.0102)),
            ("L_HawaiiWreck", (0.0213, 0.0640, 0.1383), (0.0213, 0.0640, 0.1383)),
            ("L_FloridaPlatform", (0.0028, 0.0104, 0.0192), (0.0012, 0.0044, 0.0080)),
        ]
        luma = lambda c: 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
        for name, sh, dp in dark_maps:
            with self.subTest(map=name):
                self.assertEqual(blend_dark_boundary_murk_color(sh, 0.0, 0.060, 0.030, 3.0, 0.12), sh)
                self.assertEqual(blend_dark_boundary_murk_color(dp, 0.0, 0.035, 0.018, 3.2, 0.12), dp)
                sh1 = blend_dark_boundary_murk_color(sh, 1.0, 0.060, 0.030, 3.0, 0.12)
                dp1 = blend_dark_boundary_murk_color(dp, 1.0, 0.035, 0.018, 3.2, 0.12)
                self.assertGreaterEqual(luma(sh1), 0.029)
                self.assertLessEqual(luma(sh1), 0.065)
                self.assertGreaterEqual(luma(dp1), 0.017)
                self.assertLessEqual(luma(dp1), 0.065)
                self.assertGreater(sh1[2], sh1[0])
                self.assertGreater(dp1[2], dp1[0])
                self.assertLess(sh1[0], 0.08)
                self.assertLess(dp1[0], 0.06)

        hawaii_col = (0.0213, 0.0640, 0.1383)
        hawaii_edge = blend_dark_boundary_murk_color(hawaii_col, 1.0, 0.035, 0.018, 3.2, 0.12)
        self.assertAlmostEqual(luma(hawaii_edge), luma(hawaii_col), places=9)

    def test_qasnap_option_parsing_and_placement_math(self) -> None:
        opts = parse_start_map_snap_options(
            "hunt=1?qax=-1560?qay=1119?qaz=-350?qap=-3.5?qaw=90?qafrz=1?qal=1?qasnap=1"
        )
        self.assertTrue(opts.snap_enabled)
        self.assertAlmostEqual(opts.x, -1560.0)
        self.assertAlmostEqual(opts.y, 1119.0)
        self.assertAlmostEqual(opts.z, -350.0)
        self.assertAlmostEqual(opts.pitch, -3.5)
        self.assertAlmostEqual(opts.yaw, 90.0)

        self.assertFalse(parse_start_map_snap_options("hunt=1?qax=100?qay=200?qaz=-350").snap_enabled)
        self.assertFalse(parse_start_map_snap_options("?hunt=1?QASNAP=0?qax=100").snap_enabled)

        self.assertEqual(select_snap_pitch(0.0), 0.0)
        self.assertEqual(select_snap_pitch(-2.5), -2.5)
        self.assertEqual(select_snap_pitch(-5.0), -5.0)
        self.assertEqual(select_snap_pitch(-8.0), -8.0)
        self.assertEqual(select_snap_pitch(-10.0), -10.0)
        self.assertEqual(select_snap_pitch(-12.0), -12.0)
        self.assertEqual(select_snap_pitch(-15.0), -15.0)
        self.assertEqual(select_snap_pitch(-15.5), -15.0)
        self.assertEqual(select_snap_pitch(-25.0), -15.0)
        self.assertEqual(select_snap_pitch(4.0), 0.0)
        self.assertEqual(select_snap_pitch(None), 0.0)
        self.assertEqual(select_snap_pitch(math.nan), 0.0)
        self.assertEqual(select_snap_pitch(math.inf), 0.0)
        self.assertEqual(select_snap_pitch(-math.inf), 0.0)

        cam_z, pawn_z = compute_snap_placement(-900.0, 37.5, 31.0)
        self.assertAlmostEqual(cam_z, -750.0)
        self.assertAlmostEqual(pawn_z, -781.0)
        shallow_cam_z, shallow_pawn_z = compute_snap_placement(-80.0, 37.5, 31.0)
        self.assertAlmostEqual(shallow_cam_z, 12.5)
        self.assertAlmostEqual(shallow_pawn_z, -18.5)

        self.assertTrue(is_valid_seabed_hit_z(-450.0, 37.5))
        self.assertFalse(is_valid_seabed_hit_z(37.5, 37.5))
        self.assertFalse(is_valid_seabed_hit_z(30.0, 37.5))
        self.assertTrue(is_ignored_surface_or_non_seabed_name("WaterSurface"))
        self.assertTrue(is_ignored_surface_or_non_seabed_name("BP_Diver_C_1"))
        self.assertTrue(is_ignored_surface_or_non_seabed_name("EdgeMirror_Skirt"))
        self.assertFalse(is_ignored_surface_or_non_seabed_name("StaticMeshActor_0:SM_CrackCanyon_Terrain"))


if __name__ == "__main__":
    unittest.main()
