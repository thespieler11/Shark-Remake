"""Reference implementation of distance-based boundary-murk blending for Shark! Remake.

Dependency-free (Python standard library only). Models the smoothstep transition
from clear enhanced interior water to unremovable original-game boundary murk
near the playable map boundary (`PlayerBounds_Orig`), ensuring that map edges
and terrain cutoffs can never be seen and that no visibility/graphics setting,
mod (`fog_density_scale`), or DevStudio override can clear the boundary murk.

Coordinate conventions (matching UE 5.8 Shark! Remake):
  - `camera_xy`, `PlayableBounds`, and `band_width` share one linear world unit
    (canonically Unreal Engine centimetres, cm; e.g. 2500.0 cm = 25.0 m).
  - Underwater optical parameters match `M_PP_Water_Faithful`,
    `M_WaterSurface_Faithful`, `M_PP_Scatter`, and `BP_SharkGameMode`:
      * Density-like (higher = murkier): `murk_per_m` (m^-1),
        `fog_rho_per_m` (m^-1), `murk_replace` ([0, 1]), `fog_turbidity` (> 0),
        `depth_darken_per_m` (m^-1).
      * Distance-like (lower = murkier): `fog_end_m` (m), `fog_start_m` (m),
        `edge_dist_m` (m).
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Dict, Optional, Tuple


def _require_finite(name: str, value: float) -> float:
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
        raise ValueError(f"{name} must be a finite number, got {value!r}")
    return float(value)


def clamp(value: float, lo: float, hi: float) -> float:
    """Clamp `value` into the closed interval `[lo, hi]`."""
    if value < lo:
        return lo
    if value > hi:
        return hi
    return value


def lerp(a: float, b: float, t: float) -> float:
    """Linear interpolation `(1 - t) * a + t * b` (exact at endpoints)."""
    return a + (b - a) * t


def smoothstep01(u: float) -> float:
    """Cubic Hermite smoothstep on [0, 1], matching HLSL `smoothstep(0, 1, u)`."""
    c = clamp(u, 0.0, 1.0)
    return c * c * (3.0 - 2.0 * c)


@dataclass(frozen=True)
class PlayableBounds:
    """Axis-aligned XY playable boundary rectangle (canonically UE cm)."""

    min_x: float
    max_x: float
    min_y: float
    max_y: float

    def __post_init__(self) -> None:
        min_x = _require_finite("min_x", self.min_x)
        max_x = _require_finite("max_x", self.max_x)
        min_y = _require_finite("min_y", self.min_y)
        max_y = _require_finite("max_y", self.max_y)
        if not (min_x < max_x):
            raise ValueError(f"min_x ({min_x}) must be strictly less than max_x ({max_x})")
        if not (min_y < max_y):
            raise ValueError(f"min_y ({min_y}) must be strictly less than max_y ({max_y})")

    @property
    def width(self) -> float:
        return self.max_x - self.min_x

    @property
    def height(self) -> float:
        return self.max_y - self.min_y

    @property
    def center(self) -> Tuple[float, float]:
        return (0.5 * (self.min_x + self.max_x), 0.5 * (self.min_y + self.max_y))

    @property
    def half_min_extent(self) -> float:
        return 0.5 * min(self.width, self.height)

    def signed_distance_to_edge(self, x: float, y: float) -> float:
        """Signed distance from `(x, y)` to the nearest boundary edge.

        Returns:
            > 0 strictly inside bounds (exact Euclidean distance to boundary),
            = 0 on the boundary,
            < 0 outside bounds.
        """
        fx = _require_finite("camera_xy[0]", x)
        fy = _require_finite("camera_xy[1]", y)
        return min(
            fx - self.min_x,
            self.max_x - fx,
            fy - self.min_y,
            self.max_y - fy,
        )


@dataclass(frozen=True)
class VisibilityParams:
    """Underwater visibility and murk parameters matching Shark! Remake shaders.

    Density-like fields (higher value = murkier / lower visibility):
      - `murk_per_m`: `MurkPerM` (m^-1), exponential murk `1 - exp(-MurkPerM * d)`.
      - `fog_rho_per_m`: `FogRhoPerM` (m^-1), EXP2 fog density (scaled by mods).
      - `murk_replace`: `Replace` in [0, 1], scene-color replacement weight.
      - `fog_turbidity`: `FogTurbidity` (> 0), divides effective fog wall distance.
      - `depth_darken_per_m`: `DepthDarkenPerM` (m^-1), vertical depth darkening.

    Distance-like fields (lower value = murkier / lower visibility):
      - `fog_end_m`: `FogEndM` (m), spherical fog wall distance.
      - `fog_start_m`: `FogStartM` (m), fog ramp start distance (`<= fog_end_m`).
      - `edge_dist_m`: `EdgeDistM` (m), hard horizon/edge fade distance.
    """

    murk_per_m: float
    fog_rho_per_m: float
    fog_end_m: float
    murk_replace: float = 0.8
    fog_turbidity: float = 1.0
    depth_darken_per_m: float = 0.012
    fog_start_m: float = 2.0
    edge_dist_m: float = 90.0
    abyss_start_m: float = 14.0
    abyss_grad_str: float = 0.75
    surf_fog_k: float = 0.0
    cam_dark_per_m: float = 0.0054
    world_bri_k: float = 1.0

    def __post_init__(self) -> None:
        m = _require_finite("murk_per_m", self.murk_per_m)
        rho = _require_finite("fog_rho_per_m", self.fog_rho_per_m)
        fe = _require_finite("fog_end_m", self.fog_end_m)
        rep = _require_finite("murk_replace", self.murk_replace)
        turb = _require_finite("fog_turbidity", self.fog_turbidity)
        dd = _require_finite("depth_darken_per_m", self.depth_darken_per_m)
        cdk = _require_finite("cam_dark_per_m", self.cam_dark_per_m)
        fs = _require_finite("fog_start_m", self.fog_start_m)
        ed = _require_finite("edge_dist_m", self.edge_dist_m)
        ab_s = _require_finite("abyss_start_m", self.abyss_start_m)
        ab_g = _require_finite("abyss_grad_str", self.abyss_grad_str)
        sf_k = _require_finite("surf_fog_k", self.surf_fog_k)
        wb_k = _require_finite("world_bri_k", self.world_bri_k)
        if m < 0.0:
            raise ValueError(f"murk_per_m must be >= 0, got {m}")
        if rho < 0.0:
            raise ValueError(f"fog_rho_per_m must be >= 0, got {rho}")
        if fe <= 0.0:
            raise ValueError(f"fog_end_m must be > 0, got {fe}")
        if not (0.0 <= rep <= 1.0):
            raise ValueError(f"murk_replace must be in [0, 1], got {rep}")
        if turb <= 0.0:
            raise ValueError(f"fog_turbidity must be > 0, got {turb}")
        if dd < 0.0:
            raise ValueError(f"depth_darken_per_m must be >= 0, got {dd}")
        if cdk < 0.0:
            raise ValueError(f"cam_dark_per_m must be >= 0, got {cdk}")
        if fs < 0.0:
            raise ValueError(f"fog_start_m must be >= 0, got {fs}")
        if fs > fe:
            raise ValueError(f"fog_start_m ({fs}) must be <= fog_end_m ({fe})")
        if ed <= 0.0:
            raise ValueError(f"edge_dist_m must be > 0, got {ed}")
        if ab_s < 0.0:
            raise ValueError(f"abyss_start_m must be >= 0, got {ab_s}")
        if ab_g < 0.0:
            raise ValueError(f"abyss_grad_str must be >= 0, got {ab_g}")
        if not (0.0 <= sf_k <= 1.0):
            raise ValueError(f"surf_fog_k must be in [0, 1], got {sf_k}")
        if wb_k <= 0.0:
            raise ValueError(f"world_bri_k must be > 0, got {wb_k}")

    @property
    def effective_fog_wall_m(self) -> float:
        """Effective spherical fog wall distance (matches `M_PP_Scatter`)."""
        return self.fog_end_m / max(self.fog_turbidity, 0.2)

    @property
    def murk_d97_m(self) -> float:
        """97% exponential-murk extinction distance `3.5 / murk_per_m` (metres)."""
        if self.murk_per_m <= 0.0:
            return math.inf
        return 3.5 / self.murk_per_m


@dataclass(frozen=True)
class VisibilitySettings:
    """User, graphics, mod, and DevStudio settings that adjust underwater visibility."""

    style: str = "enhanced"
    user_water_bri: float = 1.0
    fog_density_scale: float = 1.0
    fog_end_scale: float = 1.0
    dev_fog_end_m: Optional[float] = None
    dev_depth_darken_per_m: Optional[float] = None
    dev_murk_replace: Optional[float] = None
    dev_fog_turbidity: Optional[float] = None

    def __post_init__(self) -> None:
        if self.style not in ("enhanced", "original"):
            raise ValueError(f"style must be 'enhanced' or 'original', got {self.style!r}")
        wb = _require_finite("user_water_bri", self.user_water_bri)
        fds = _require_finite("fog_density_scale", self.fog_density_scale)
        fes = _require_finite("fog_end_scale", self.fog_end_scale)
        if wb <= 0.0:
            raise ValueError(f"user_water_bri must be > 0, got {wb}")
        if fds < 0.0:
            raise ValueError(f"fog_density_scale must be >= 0, got {fds}")
        if fes <= 0.0:
            raise ValueError(f"fog_end_scale must be > 0, got {fes}")
        if self.dev_fog_end_m is not None:
            v = _require_finite("dev_fog_end_m", self.dev_fog_end_m)
            if v <= 0.0:
                raise ValueError(f"dev_fog_end_m must be > 0, got {v}")
        if self.dev_depth_darken_per_m is not None:
            v = _require_finite("dev_depth_darken_per_m", self.dev_depth_darken_per_m)
            if v < 0.0:
                raise ValueError(f"dev_depth_darken_per_m must be >= 0, got {v}")
        if self.dev_murk_replace is not None:
            v = _require_finite("dev_murk_replace", self.dev_murk_replace)
            if not (0.0 <= v <= 1.0):
                raise ValueError(f"dev_murk_replace must be in [0, 1], got {v}")
        if self.dev_fog_turbidity is not None:
            v = _require_finite("dev_fog_turbidity", self.dev_fog_turbidity)
            if v <= 0.0:
                raise ValueError(f"dev_fog_turbidity must be > 0, got {v}")


@dataclass(frozen=True)
class BlendResult:
    """Result of evaluating the boundary-murk blend at a camera XY position."""

    distance_to_boundary: float
    band_u: float
    t: float
    boundary_floor: VisibilityParams
    user_interior: VisibilityParams
    blended: VisibilityParams


def distance_to_boundary(camera_xy: Tuple[float, float], bounds: PlayableBounds) -> float:
    """Signed distance from `camera_xy` to the nearest edge of `bounds`."""
    if len(camera_xy) != 2:
        raise ValueError(f"camera_xy must have length 2, got {len(camera_xy)}")
    return bounds.signed_distance_to_edge(camera_xy[0], camera_xy[1])


def compute_blend_factor(
    camera_xy: Tuple[float, float],
    bounds: PlayableBounds,
    band_width: float,
) -> Tuple[float, float, float]:
    """Compute `(distance, linear_u, smoothstep_t)` purely from camera XY and bounds.

    This calculation deliberately takes NO visibility/graphics/mod settings so that
    no setting can shrink the boundary band or delay murk onset.
    """
    bw = _require_finite("band_width", band_width)
    if bw <= 0.0:
        raise ValueError(f"band_width must be > 0, got {bw}")
    d = distance_to_boundary(camera_xy, bounds)
    u = clamp((bw - d) / bw, 0.0, 1.0)
    t = smoothstep01(u)
    return (d, u, t)


def recommended_band_width(
    bounds: PlayableBounds,
    target_band_width: float = 2500.0,
    max_half_extent_fraction: float = 0.35,
) -> float:
    """Clamp `target_band_width` so small/narrow maps keep a clear `t == 0` interior."""
    tbw = _require_finite("target_band_width", target_band_width)
    frac = _require_finite("max_half_extent_fraction", max_half_extent_fraction)
    if tbw <= 0.0:
        raise ValueError(f"target_band_width must be > 0, got {tbw}")
    if not (0.0 < frac <= 0.5):
        raise ValueError(f"max_half_extent_fraction must be in (0, 0.5], got {frac}")
    return min(tbw, bounds.half_min_extent * frac)


def normalize_boundary_target(
    interior: VisibilityParams,
    original_murk: VisibilityParams,
) -> VisibilityParams:
    """Ensure the boundary target is at least as murky as the canonical interior.

    Guards against any map preset where a single field of `original_murk` is
    clearer than `interior`, preserving monotonicity toward the map boundary.
    """
    fog_end_m = min(interior.fog_end_m, original_murk.fog_end_m)
    fog_start_m = min(interior.fog_start_m, original_murk.fog_start_m, fog_end_m)
    return VisibilityParams(
        murk_per_m=max(interior.murk_per_m, original_murk.murk_per_m),
        fog_rho_per_m=max(interior.fog_rho_per_m, original_murk.fog_rho_per_m),
        fog_end_m=fog_end_m,
        murk_replace=max(interior.murk_replace, original_murk.murk_replace),
        fog_turbidity=max(interior.fog_turbidity, original_murk.fog_turbidity),
        depth_darken_per_m=max(interior.depth_darken_per_m, original_murk.depth_darken_per_m),
        cam_dark_per_m=max(interior.cam_dark_per_m, original_murk.cam_dark_per_m),
        fog_start_m=fog_start_m,
        edge_dist_m=min(interior.edge_dist_m, original_murk.edge_dist_m),
        abyss_start_m=min(interior.abyss_start_m, original_murk.abyss_start_m),
        abyss_grad_str=max(interior.abyss_grad_str, original_murk.abyss_grad_str),
        surf_fog_k=max(interior.surf_fog_k, original_murk.surf_fog_k),
        world_bri_k=max(0.05, min(interior.world_bri_k, original_murk.world_bri_k)),
    )


def _lerp_visibility(a: VisibilityParams, b: VisibilityParams, t: float) -> VisibilityParams:
    fog_end_m = lerp(a.fog_end_m, b.fog_end_m, t)
    fog_start_m = min(lerp(a.fog_start_m, b.fog_start_m, t), fog_end_m)
    return VisibilityParams(
        murk_per_m=lerp(a.murk_per_m, b.murk_per_m, t),
        fog_rho_per_m=lerp(a.fog_rho_per_m, b.fog_rho_per_m, t),
        fog_end_m=fog_end_m,
        murk_replace=clamp(lerp(a.murk_replace, b.murk_replace, t), 0.0, 1.0),
        fog_turbidity=lerp(a.fog_turbidity, b.fog_turbidity, t),
        depth_darken_per_m=lerp(a.depth_darken_per_m, b.depth_darken_per_m, t),
        cam_dark_per_m=lerp(a.cam_dark_per_m, b.cam_dark_per_m, t),
        fog_start_m=fog_start_m,
        edge_dist_m=lerp(a.edge_dist_m, b.edge_dist_m, t),
        abyss_start_m=max(0.0, lerp(a.abyss_start_m, b.abyss_start_m, t)),
        abyss_grad_str=max(0.0, lerp(a.abyss_grad_str, b.abyss_grad_str, t)),
        surf_fog_k=clamp(lerp(a.surf_fog_k, b.surf_fog_k, t), 0.0, 1.0),
        world_bri_k=max(0.05, lerp(a.world_bri_k, b.world_bri_k, t)),
    )


def apply_visibility_settings(
    interior: VisibilityParams,
    settings: VisibilitySettings,
    original_murk: Optional[VisibilityParams] = None,
) -> VisibilityParams:
    """Apply Shark! Remake user/mod/dev visibility settings to obtain user params.

    Matches the runtime scaling in `scripts/core_build/s2_test.py`:
      - `UserWaterBri` (lines 1284, 1307-1308): scales `FogEndM` by
        `clamp(0.65 + 0.35 * wb, 0.65, 1.45)` and `DepthDarkenPerM` by
        `1 / max(0.5, 0.7 * wb^2 + 0.3)`.
      - Mod `fog_density_scale` (lines 991-993): multiplies `MurkPerM` and
        `FogRhoPerM` by `fog_density_scale`.
      - DevStudio F8 overrides: directly replace `FogEndM`, `DepthDarkenPerM`,
        `Replace`, or `FogTurbidity`.
    """
    base = original_murk if (settings.style == "original" and original_murk is not None) else interior
    wb = clamp(settings.user_water_bri, 0.5, 2.0)

    murk_per_m = base.murk_per_m * settings.fog_density_scale
    fog_rho_per_m = base.fog_rho_per_m * settings.fog_density_scale

    wb_fog_mul = clamp(0.65 + 0.35 * wb, 0.65, 1.45)
    fog_end_m = base.fog_end_m * wb_fog_mul * settings.fog_end_scale
    depth_darken_per_m = base.depth_darken_per_m / max(0.5, 0.7 * wb * wb + 0.3)
    murk_replace = base.murk_replace
    fog_turbidity = base.fog_turbidity
    edge_dist_m = base.edge_dist_m * settings.fog_end_scale

    if settings.dev_fog_end_m is not None:
        fog_end_m = settings.dev_fog_end_m
    if settings.dev_depth_darken_per_m is not None:
        depth_darken_per_m = settings.dev_depth_darken_per_m
    if settings.dev_murk_replace is not None:
        murk_replace = settings.dev_murk_replace
    if settings.dev_fog_turbidity is not None:
        fog_turbidity = settings.dev_fog_turbidity

    fog_start_m = min(base.fog_start_m, fog_end_m)
    return VisibilityParams(
        murk_per_m=murk_per_m,
        fog_rho_per_m=fog_rho_per_m,
        fog_end_m=fog_end_m,
        murk_replace=murk_replace,
        fog_turbidity=fog_turbidity,
        depth_darken_per_m=depth_darken_per_m,
        cam_dark_per_m=depth_darken_per_m * 0.45,
        fog_start_m=fog_start_m,
        edge_dist_m=edge_dist_m,
        abyss_start_m=base.abyss_start_m,
        abyss_grad_str=base.abyss_grad_str,
        surf_fog_k=base.surf_fog_k,
        world_bri_k=max(0.05, base.world_bri_k * wb),
    )


def enforce_murk_floor(
    user_params: VisibilityParams,
    boundary_floor: VisibilityParams,
) -> VisibilityParams:
    """Enforce the unremovable boundary-murk floor over user parameters.

    For every parameter, the murkier value wins:
      - Density-like (higher = murkier): `max(user, boundary_floor)`.
      - Distance-like (lower = murkier): `min(user, boundary_floor)`.
    """
    fog_end_m = min(user_params.fog_end_m, boundary_floor.fog_end_m)
    fog_start_m = min(user_params.fog_start_m, boundary_floor.fog_start_m, fog_end_m)
    return VisibilityParams(
        murk_per_m=max(user_params.murk_per_m, boundary_floor.murk_per_m),
        fog_rho_per_m=max(user_params.fog_rho_per_m, boundary_floor.fog_rho_per_m),
        fog_end_m=fog_end_m,
        murk_replace=max(user_params.murk_replace, boundary_floor.murk_replace),
        fog_turbidity=max(user_params.fog_turbidity, boundary_floor.fog_turbidity),
        depth_darken_per_m=max(user_params.depth_darken_per_m, boundary_floor.depth_darken_per_m),
        cam_dark_per_m=max(user_params.cam_dark_per_m, boundary_floor.cam_dark_per_m),
        fog_start_m=fog_start_m,
        edge_dist_m=min(user_params.edge_dist_m, boundary_floor.edge_dist_m),
        abyss_start_m=min(user_params.abyss_start_m, boundary_floor.abyss_start_m),
        abyss_grad_str=max(user_params.abyss_grad_str, boundary_floor.abyss_grad_str),
        surf_fog_k=max(user_params.surf_fog_k, boundary_floor.surf_fog_k),
        world_bri_k=max(0.05, min(user_params.world_bri_k, boundary_floor.world_bri_k)),
    )


def blend_boundary_murk_color(
    interior_rgb: Tuple[float, float, float],
    pale_wall_rgb: Tuple[float, float, float],
    t: float,
    allow_pale_lift: bool = True,
    pale_mix_weight: float = 0.75,
) -> Tuple[float, float, float]:
    """Mirror of `SharkMurk::BlendBoundaryMurkColor` in `SharkBoundaryMurkMath.h`.

    Blends interior fog/murk RGB smoothly toward a Tahiti-calibrated bright, milky,
    pale cyan/white boundary murk wall on daytime maps (`allow_pale_lift=True`),
    preserving already-bright pale daytime maps (e.g. L_TahitiIsland) and leaving
    night/storm maps (`allow_pale_lift=False`) untouched.
    """
    clamped_t = clamp(t, 0.0, 1.0)
    if not allow_pale_lift or clamped_t <= 1e-6:
        return interior_rgb

    int_r = max(0.0, interior_rgb[0])
    int_g = max(0.0, interior_rgb[1])
    int_b = max(0.0, interior_rgb[2])
    pale_r = max(0.0, pale_wall_rgb[0])
    pale_g = max(0.0, pale_wall_rgb[1])
    pale_b = max(0.0, pale_wall_rgb[2])

    luma_int = 0.2126 * int_r + 0.7152 * int_g + 0.0722 * int_b
    luma_pale = 0.2126 * pale_r + 0.7152 * pale_g + 0.0722 * pale_b
    if luma_pale <= 1e-5:
        return interior_rgb

    bright_threshold = 0.90 * luma_pale
    if luma_int >= bright_threshold:
        return interior_rgb

    need_lift = clamp((bright_threshold - luma_int) / max(0.60 * luma_pale, 1e-5), 0.0, 1.0)
    mix_pale = clamp(pale_mix_weight, 0.0, 1.0)

    lifted_r, lifted_g, lifted_b = pale_r, pale_g, pale_b
    if luma_int > 1e-5:
        scale = luma_pale / luma_int
        max_chan = 2.0 * luma_pale
        lifted_r = min(int_r * scale, max_chan)
        lifted_g = min(int_g * scale, max_chan)
        lifted_b = min(int_b * scale, max_chan)

    target_r = lerp(lifted_r, pale_r, mix_pale)
    target_g = lerp(lifted_g, pale_g, mix_pale)
    target_b = lerp(lifted_b, pale_b, mix_pale)
    eff_t = clamped_t * need_lift

    return (
        max(0.0, lerp(int_r, target_r, eff_t)),
        max(0.0, lerp(int_g, target_g, eff_t)),
        max(0.0, lerp(int_b, target_b, eff_t)),
    )


def blend_dark_boundary_murk_color(
    interior_rgb: Tuple[float, float, float],
    t: float,
    target_luma_floor: float = 0.035,
    min_dark_luma: float = 0.018,
    max_gain: float = 3.2,
    soft_desat: float = 0.12,
) -> Tuple[float, float, float]:
    """Mirror of `SharkMurk::BlendDarkBoundaryMurkColor` in `SharkBoundaryMurkMath.h`."""
    clamped_t = clamp(t, 0.0, 1.0)
    if clamped_t <= 1e-6:
        return interior_rgb

    int_r = max(0.0, interior_rgb[0])
    int_g = max(0.0, interior_rgb[1])
    int_b = max(0.0, interior_rgb[2])
    luma_int = 0.2126 * int_r + 0.7152 * int_g + 0.0722 * int_b

    base_r, base_g, base_b = int_r, int_g, int_b
    target_luma = luma_int

    if luma_int <= 1e-6:
        target_luma = max(0.0, min_dark_luma)
        ref_luma = 0.2126 * 0.35 + 0.7152 * 0.65 + 0.0722 * 1.0
        scale = (target_luma / ref_luma) if ref_luma > 1e-6 else 0.0
        base_r, base_g, base_b = 0.35 * scale, 0.65 * scale, 1.00 * scale
    elif luma_int < target_luma_floor:
        target_luma = min(target_luma_floor, max(luma_int * max(max_gain, 1.0), min_dark_luma))
        scale = target_luma / luma_int
        base_r = int_r * scale
        base_g = int_g * scale
        base_b = int_b * scale

    desat = clamp(soft_desat, 0.0, 0.5)
    target_r = lerp(base_r, target_luma, desat)
    target_g = lerp(base_g, target_luma, desat)
    target_b = lerp(base_b, target_luma, desat)

    return (
        max(0.0, lerp(int_r, target_r, clamped_t)),
        max(0.0, lerp(int_g, target_g, clamped_t)),
        max(0.0, lerp(int_b, target_b, clamped_t)),
    )


def should_allow_boundary_clamping(
    dev_ready: bool,
    world_elapsed_sec: float,
    fallback_delay_sec: float = 1.5,
) -> bool:
    """Mirror of `SharkMurk::ShouldAllowBoundaryClamping` in `SharkBoundaryMurkMath.h`."""
    if dev_ready:
        return True
    return math.isfinite(world_elapsed_sec) and (world_elapsed_sec >= fallback_delay_sec)


def should_promote_non_mid_blendable(
    dev_ready: bool,
    world_elapsed_sec: float,
    has_gm_dev_mid: bool,
    fallback_delay_sec: float = 1.5,
) -> bool:
    """Mirror of `SharkMurk::ShouldPromoteNonMidBlendable` in `SharkBoundaryMurkMath.h`."""
    if has_gm_dev_mid:
        return False
    if dev_ready:
        return True
    return math.isfinite(world_elapsed_sec) and (world_elapsed_sec >= fallback_delay_sec)


def compute_effective_boundary_wall_m(
    raw_orig_d95_m: float,
    min_open_overhang_m: float = 0.0,
    max_wall_cap_m: float = 8.25,
    min_safe_wall_m: float = 6.0,
) -> float:
    """Mirror of `SharkMurk::ComputeEffectiveBoundaryWallM` in `SharkBoundaryMurkMath.h`."""
    if not math.isfinite(raw_orig_d95_m) or raw_orig_d95_m <= 0.5:
        return max_wall_cap_m
    if raw_orig_d95_m <= max_wall_cap_m:
        return raw_orig_d95_m
    eff = max_wall_cap_m
    if math.isfinite(min_open_overhang_m) and min_open_overhang_m > 1.0:
        eff = min(eff, clamp(min_open_overhang_m * 0.85, min_safe_wall_m, max_wall_cap_m))
    return max(0.5, eff)


def compute_dark_effective_boundary_wall_m(
    raw_orig_d95_m: float,
    min_open_overhang_m: float = 0.0,
    dark_max_wall_cap_m: float = 6.5,
    dark_min_safe_wall_m: float = 5.0,
) -> float:
    """Mirror of `SharkMurk::ComputeDarkEffectiveBoundaryWallM` in `SharkBoundaryMurkMath.h`."""
    eff = dark_max_wall_cap_m
    if math.isfinite(raw_orig_d95_m) and raw_orig_d95_m > 0.5:
        eff = min(eff, raw_orig_d95_m)
    if math.isfinite(min_open_overhang_m) and min_open_overhang_m > 1.0:
        eff = min(eff, clamp(min_open_overhang_m * 0.85, dark_min_safe_wall_m, dark_max_wall_cap_m))
    return max(0.5, eff)


@dataclass(frozen=True)
class QaSnapOptions:
    """Mirror of `SharkQaSnap::FQaSnapOptions` in `SharkStartMapQA.h`."""

    snap_enabled: bool = False
    x: Optional[float] = None
    y: Optional[float] = None
    z: Optional[float] = None
    pitch: Optional[float] = None
    yaw: Optional[float] = None


def parse_start_map_snap_options(opts: str) -> QaSnapOptions:
    """Mirror of `SharkQaSnap::ParseStartMapOptions` in `SharkStartMapQA.h`."""
    snap_enabled = False
    x = y = z = pitch = yaw = None
    for raw_tok in opts.replace("&", "?").split("?"):
        tok = raw_tok.strip()
        if "=" not in tok:
            continue
        k, v = tok.split("=", 1)
        key = k.strip().lower()
        val = v.strip()
        if not key or not val:
            continue
        if key == "qasnap":
            low = val.lower()
            if low in ("1", "true"):
                snap_enabled = True
            elif low in ("0", "false"):
                snap_enabled = False
            else:
                try:
                    num = float(low)
                    if math.isfinite(num):
                        snap_enabled = num >= 0.5
                except ValueError:
                    pass
        elif key in ("qax", "qay", "qaz", "qap", "qaw"):
            try:
                num = float(val)
                if math.isfinite(num):
                    if key == "qax":
                        x = num
                    elif key == "qay":
                        y = num
                    elif key == "qaz":
                        z = num
                    elif key == "qap":
                        pitch = num
                    elif key == "qaw":
                        yaw = num
            except ValueError:
                pass
    return QaSnapOptions(snap_enabled=snap_enabled, x=x, y=y, z=z, pitch=pitch, yaw=yaw)


def select_snap_pitch(requested_pitch: Optional[float]) -> float:
    """Mirror of `SharkQaSnap::SelectSnapPitch` in `SharkStartMapQA.h`."""
    if requested_pitch is None or not math.isfinite(requested_pitch):
        return 0.0
    if requested_pitch < -15.0:
        return -15.0
    if requested_pitch > 0.0:
        return 0.0
    return float(requested_pitch)


def compute_snap_placement(
    hit_z: float,
    water_surface_z: float = 37.5,
    cam_offset_z: float = 31.0,
    target_above_seabed_cm: float = 150.0,
    submerged_margin_cm: float = 25.0,
    min_clearance_cm: float = 35.0,
) -> Tuple[float, float]:
    """Mirror of `SharkQaSnap::ComputeSnapPlacement` in `SharkStartMapQA.h`. Returns `(target_cam_z, target_pawn_z)`."""
    safe_off = cam_offset_z if math.isfinite(cam_offset_z) else 31.0
    target_cam_z = hit_z + target_above_seabed_cm
    if math.isfinite(water_surface_z):
        max_submerged = water_surface_z - submerged_margin_cm
        if target_cam_z > max_submerged:
            target_cam_z = max(hit_z + min_clearance_cm, max_submerged)
    return (target_cam_z, target_cam_z - safe_off)


def is_valid_seabed_hit_z(hit_z: float, water_surface_z: float = 37.5, surface_margin_cm: float = 10.0) -> bool:
    """Mirror of `SharkQaSnap::IsValidSeabedHitZ` in `SharkStartMapQA.h`."""
    return math.isfinite(hit_z) and math.isfinite(water_surface_z) and (hit_z < (water_surface_z - surface_margin_cm))


def is_ignored_surface_or_non_seabed_name(name: str) -> bool:
    """Mirror of `SharkQaSnap::IsIgnoredSurfaceOrNonSeabedName` in `SharkStartMapQA.h`."""
    low = name.lower()
    ignored = (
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
    )
    return any(sub in low for sub in ignored)


def is_oob_coastal_backdrop_triangle(
    centroid_x: float,
    centroid_y: float,
    max_vertex_z: float,
    bounds: PlayableBounds,
    edge_margin_cm: float = 50.0,
    min_top_z_cm: float = -100.0,
) -> bool:
    """Mirror of `SharkMurk::IsOutOfBoundsCoastalBackdropTriangle` in `SharkBoundaryMurkMath.h`."""
    cx = _require_finite("centroid_x", centroid_x)
    cy = _require_finite("centroid_y", centroid_y)
    mz = _require_finite("max_vertex_z", max_vertex_z)
    return (bounds.signed_distance_to_edge(cx, cy) <= edge_margin_cm) and (mz >= min_top_z_cm)


def is_oob_terrain_backdrop_triangle(
    p0: Tuple[float, float, float],
    p1: Tuple[float, float, float],
    p2: Tuple[float, float, float],
    bounds: PlayableBounds,
    is_backdrop_slot: bool,
) -> bool:
    """Mirror of `SharkMurk::IsOutOfBoundsTerrainBackdropTriangle` in `SharkBoundaryMurkMath.h`."""
    x0, y0, z0 = (_require_finite("x0", p0[0]), _require_finite("y0", p0[1]), _require_finite("z0", p0[2]))
    x1, y1, z1 = (_require_finite("x1", p1[0]), _require_finite("y1", p1[1]), _require_finite("z1", p1[2]))
    x2, y2, z2 = (_require_finite("x2", p2[0]), _require_finite("y2", p2[1]), _require_finite("z2", p2[2]))
    cx = (x0 + x1 + x2) / 3.0
    cy = (y0 + y1 + y2) / 3.0
    max_z = max(z0, z1, z2)
    centroid_dist = bounds.signed_distance_to_edge(cx, cy)
    if is_backdrop_slot:
        min_vert_dist = min(
            bounds.signed_distance_to_edge(x0, y0),
            bounds.signed_distance_to_edge(x1, y1),
            bounds.signed_distance_to_edge(x2, y2),
        )
        return ((min_vert_dist <= 50.0) or (centroid_dist <= 100.0)) and (max_z >= -120.0)
    return (centroid_dist <= -15.0) and (max_z >= -60.0)


def is_submerged_for_oob_backdrop(
    cam_z: float,
    water_surface_z: float = 37.5,
    surface_margin_cm: float = 5.0,
) -> bool:
    """Mirror of `SharkMurk::IsSubmergedForOobBackdrop` in `SharkBoundaryMurkMath.h`."""
    if not (math.isfinite(cam_z) and math.isfinite(water_surface_z)):
        return True
    return cam_z < (water_surface_z - surface_margin_cm)


def blend_boundary_murk(
    camera_xy: Tuple[float, float],
    bounds: PlayableBounds,
    interior: VisibilityParams,
    original_murk: VisibilityParams,
    band_width: float,
    user_params: Optional[VisibilityParams] = None,
    settings: Optional[VisibilitySettings] = None,
) -> BlendResult:
    """Evaluate the boundary-murk blend at `camera_xy`."""
    if user_params is not None and settings is not None:
        raise ValueError("Provide at most one of user_params or settings, not both")

    d, u, t = compute_blend_factor(camera_xy, bounds, band_width)
    eff_orig = normalize_boundary_target(interior, original_murk)
    boundary_floor = _lerp_visibility(interior, eff_orig, t)

    if user_params is not None:
        resolved_user = user_params
    elif settings is not None:
        resolved_user = apply_visibility_settings(interior, settings, original_murk=eff_orig)
    else:
        resolved_user = interior

    blended = enforce_murk_floor(resolved_user, boundary_floor)
    return BlendResult(
        distance_to_boundary=d,
        band_u=u,
        t=t,
        boundary_floor=boundary_floor,
        user_interior=resolved_user,
        blended=blended,
    )


# Reference per-map table extracted from:
#   - scripts/levels/levels_presets.json (preset.murk, world_scale)
#   - scripts/levels/level_build.py line 309 (FAR in 2001 Prism3D cm)
#   - scripts/core_build/s2_test.py _R31_BAKED_PRESETS[lvl][13] (enhanced FogEndM, m)
# Covers all 16 active playable maps (excludes L_MainMenu / L_SunkenCity).
@dataclass(frozen=True)
class MapMurkPreset:
    key: str
    level_name: str
    world_scale: float
    preset_murk: float
    far_prism_cm: float
    enhanced_fog_end_m: float

    @property
    def far_scaled_m(self) -> float:
        return self.far_prism_cm * self.world_scale / 100.0

    @property
    def level_build_murk(self) -> float:
        return 3.5 / self.far_scaled_m


MAP_MURK_PRESETS: Dict[str, MapMurkPreset] = {
    "africa_reef": MapMurkPreset("africa_reef", "L_AfricaReef", 1.5, 0.079, 8000.0, 36.9000),
    "ajanta_temple": MapMurkPreset("ajanta_temple", "L_AjantaTemple", 1.5, 0.072, 9000.001, 28.3667),
    "australia_reef": MapMurkPreset("australia_reef", "L_AustraliaReef", 1.5, 0.093, 8000.0, 21.9667),
    "california_beach": MapMurkPreset("california_beach", "L_CaliforniaBeach", 1.5, 0.045, 12000.021, 22.7250),
    "caribic_reef": MapMurkPreset("caribic_reef", "L_CaribicReef", 1.5, 0.090, 8000.0, 63.1250),
    "caribic_wreck": MapMurkPreset("caribic_wreck", "L_CaribicWreck", 1.5, 0.074, 10000.001, 27.1667),
    "crack_canyon": MapMurkPreset("crack_canyon", "L_CrackCanyon", 1.5, 0.072, 10000.001, 28.7667),
    "cuba_caves": MapMurkPreset("cuba_caves", "L_CubaCaves", 1.5, 0.065, 8000.0, 25.3000),
    "florida_platform": MapMurkPreset("florida_platform", "L_FloridaPlatform", 1.5, 0.250, 2500.0, 11.9667),
    "hawaii_wreck": MapMurkPreset("hawaii_wreck", "L_HawaiiWreck", 1.5, 0.075, 6000.0, 23.1667),
    "monterey_reef": MapMurkPreset("monterey_reef", "L_MontereyReef", 1.5, 0.063, 8000.0, 47.3000),
    "mystery": MapMurkPreset("mystery", "L_Mystery", 1.5, 0.106, 7000.0, 22.7250),
    "palau_reef": MapMurkPreset("palau_reef", "L_PalauReef", 1.5, 0.067, 8000.0, 24.3667),
    "rhodos_temple": MapMurkPreset("rhodos_temple", "L_RhodosTemple", 1.5, 0.250, 1800.0, 22.2333),
    "rock_gate": MapMurkPreset("rock_gate", "L_RockGate", 1.5, 0.065, 8000.0, 23.8333),
    "tahiti_island": MapMurkPreset("tahiti_island", "L_TahitiIsland", 1.5, 0.080, 9000.001, 36.9000),
}
