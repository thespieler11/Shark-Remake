# Boundary-Murk Blend Math Reference (`murk-edges`)

This document specifies the distance-based boundary-murk blend formula, parameter polarity rules, visibility-setting floor enforcement, parameter selection guidance, and per-map `murk`/`FAR` reference table for the `murk-edges` lane of *Shark! Hunting the Great White* Remake (UE 5.8).

A dependency-free Python reference implementation (standard library only) and `unittest` suite live in scratch space alongside this lane:
- `tests/murk_edges/murk_blend.py`
- `tests/murk_edges/test_murk_blend.py`

> **Scope note:** Boundary murk applies only to the **16 active playable maps**. In-game screens (`L_MainMenu` / `map_ui`, title card, Sharkopaedia, menus, HUD/UI) are never modified.

---

## 1. Coordinate System & Inputs

| Symbol | Name | Units (UE 5.8) | Source in Repo |
|---|---|---|---|
| $(x, y)$ | `camera_xy` | cm | `CameraPositionWS.xy` (or diver eye XY) |
| $[x_{\min}, x_{\max}] \times [y_{\min}, y_{\max}]$ | `bounds` (`PlayableBounds`) | cm | `PlayerBounds_Orig` actor bounds (`o.x - e.x`, `o.x + e.x`, `o.y - e.y`, `o.y + e.y`), fallback to `Terrain` XY bounds (cf. `scripts/stage/r32/r32_fix_levels_zero_flicker.py:407,1180`) |
| $W$ | `band_width` | cm (`> 0`) | Width of the transition band inward from the boundary (recommended `2000–3500 cm`, clamped on narrow maps) |
| $P_{\text{int}}$ | `interior` | Shader units (m, m⁻¹) | Canonical remake Enhanced interior visibility parameters |
| $P_{\text{orig}}$ | `original_murk` | Shader units (m, m⁻¹) | Per-map original-game murk target at the boundary (`t = 1`) |
| $P_{\text{user}}$ | `user_params` (optional) | Shader units (m, m⁻¹) | User/graphics/mod/DevStudio-adjusted parameters before boundary floor enforcement |

---

## 2. Blend Factor Formula (`t` from Distance Only)

### 2.1 Signed Distance to Playable Boundary

For an axis-aligned playable boundary rectangle $R = [x_{\min}, x_{\max}] \times [y_{\min}, y_{\max}]$ with $x_{\min} < x_{\max}$ and $y_{\min} < y_{\max}$, define the signed distance from the camera $(x, y)$ to the nearest boundary edge:

$$d(x, y) = \min(x - x_{\min},\; x_{\max} - x,\; y - y_{\min},\; y_{\max} - y)$$

- **$d > 0$**: strictly inside $R$; because the four edges are axis-aligned, every interior point's perpendicular projection lands inside each edge segment, so $d(x, y)$ is the **exact Euclidean distance** to $\partial R$.
- **$d = 0$**: on any edge or corner of $\partial R$.
- **$d < 0$**: outside $R$.
- **Corner continuity**: as the minimum of four $1$-Lipschitz linear functions, $d(x, y)$ is globally $1$-Lipschitz ($|d(p_2) - d(p_1)| \le \|p_2 - p_1\|_2$) everywhere in $\mathbb{R}^2$, including across the $45^\circ$ corner diagonals where the nearest edge switches between X and Y.

### 2.2 Smoothstep Transition Over the Band

Given band width $W > 0$:

$$u = \operatorname{clamp}\!\left(\frac{W - d}{W},\; 0,\; 1\right)$$

$$t = \operatorname{smoothstep}(0, 1, u) = u^2 (3 - 2u) \in [0, 1]$$

**Why cubic Hermite smoothstep?**
1. **Exact UE parity**: $u^2(3 - 2u)$ matches HLSL `smoothstep(0.0, 1.0, u)` and Unreal `FMath::SmoothStep` bit-for-bit.
2. **Exact endpoints**:
   - Interior ($d \ge W$): $u = 0 \implies t = 0$.
   - At or beyond boundary ($d \le 0$): $u = 1 \implies t = 1$.
3. **Zero-pop $C^1$ entry and exit**: $t'(u) = 6u(1 - u)$ vanishes at both $u = 0$ and $u = 1$, eliminating abrupt murk onset as the diver enters the band or reaches the boundary.
4. **Global Lipschitz continuity**: $\max_{u \in [0,1]} t'(u) = t'(0.5) = 1.5$, so for any camera displacement $\Delta s = \|p_2 - p_1\|_2$:
   $$|t(p_2) - t(p_1)| \le \frac{1.5}{W}\,\Delta s$$
   For $W = 2500\text{ cm}$ ($25\text{ m}$) and a $10\text{ cm}$ step, $|\Delta t| \le 0.006$.
5. **Settings-independence**: $d$, $u$, and $t$ depend **only** on `camera_xy`, `bounds`, and `band_width`. No graphics mode, slider, mod, or DevStudio setting is an input to $t$.

---

## 3. Parameter Blending & Non-Removable Boundary Murk Floor

### 3.1 Parameter Polarity in Shark! Remake Shaders

Underwater visibility in v1.0.12 is governed across `M_PP_Water_Faithful`, `M_WaterSurface_Faithful`, `M_PP_Scatter`, and `BP_SharkGameMode` by two opposite parameter polarities:

| Polarity | Parameters (Python / UE Name) | Units | Murkier Direction | Floor Operator |
|---|---|---|---|---|
| **Density-like** | `murk_per_m` (`MurkPerM`), `fog_rho_per_m` (`FogRhoPerM`), `murk_replace` (`Replace`), `fog_turbidity` (`FogTurbidity`), `depth_darken_per_m` (`DepthDarkenPerM`) | m⁻¹, `[0,1]`, scalar | **Higher** | `max(user, floor)` |
| **Distance-like** | `fog_end_m` (`FogEndM`), `fog_start_m` (`FogStartM`), `edge_dist_m` (`EdgeDistM`) | m | **Lower** | `min(user, floor)` |

Derived metrics tracked for consistency:
- **Effective fog wall** (`scripts/stage/v105_pre_fog_blur_pp.py:86`):
  $$\text{FogWall}_{\text{eff}} = \frac{\text{FogEndM}}{\max(\text{FogTurbidity},\, 0.2)}$$
  Because `FogEndM` is non-increasing and `FogTurbidity` is non-decreasing toward the edge, $\text{FogWall}_{\text{eff}}$ is guaranteed non-increasing toward the boundary and cannot be extended by any setting.
- **97% exponential-murk extinction distance** (`scripts/levels/level_build.py:310`):
  $$D_{97\%} = \frac{3.5}{\text{MurkPerM}} \qquad \big(1 - e^{-3.5} \approx 0.9698\big)$$

### 3.2 Target Normalization

Before blending, normalize $P_{\text{orig}}$ against $P_{\text{int}}$ so a misconfigured preset can never make the boundary clearer than the interior:
- Density-like fields: $p_{\text{orig}}^* = \max(p_{\text{int}},\, p_{\text{orig}})$
- Distance-like fields: $r_{\text{orig}}^* = \min(r_{\text{int}},\, r_{\text{orig}})$ (with $r_{\text{start,orig}}^* \le r_{\text{end,orig}}^*$)

### 3.3 Canonical Boundary Floor & Setting-Override Precedence

1. Compute the **canonical distance-only boundary floor** (independent of user settings):
   $$p_{\text{floor}}(t) = \operatorname{lerp}(p_{\text{int}},\, p_{\text{orig}}^*,\, t), \qquad r_{\text{floor}}(t) = \operatorname{lerp}(r_{\text{int}},\, r_{\text{orig}}^*,\, t)$$
2. Enforce the boundary floor over the user/setting-adjusted parameters $P_{\text{user}}$:
   $$p_{\text{final}} = \max(p_{\text{user}},\, p_{\text{floor}}(t)) \quad (\text{density-like})$$
   $$r_{\text{final}} = \min(r_{\text{user}},\, r_{\text{floor}}(t)) \quad (\text{distance-like, with } r_{\text{start,final}} \le r_{\text{end,final}})$$

### 3.4 Behavior Across All Visibility Setting Vectors in v1.0.12

| Setting / Mod / Dev Vector | Where in v1.0.12 | Effect on $P_{\text{user}}$ | Result After Floor Enforcement |
|---|---|---|---|
| **Default Enhanced** | `_R31_BAKED_PRESETS` (`s2_test.py:6742`) | $P_{\text{user}} = P_{\text{int}}$ | Exact smoothstep $P_{\text{int}} \to P_{\text{orig}}^*$ over $[0, W]$. |
| **Original mode (`EnhOn = false`)** | `s2_test.py:881` | Murkier or equal interior | Honored where murkier; edge still $\ge P_{\text{orig}}^*$. |
| **`UserWaterBri` slider (`0.5..2.0`)** | `s2_test.py:1307-1308` (`FogEndM *= clamp(0.65 + 0.35*wb, 0.65, 1.45)`) | Raises `FogEndM` & lowers `DepthDarkenPerM` when `wb > 1` | Visibility-raising component is clamped by $P_{\text{floor}}(t)$ (`WorldBriK`/`VegBriK`/`SharkBriK`/`FishBriK` albedo luminance still works); `wb < 1` (murkier) is honored. |
| **Mod `fog_density_scale` (`0.25..4.0`)** | `mod_registry.py:145-146`, `s2_test.py:991-993` | Scales `MurkPerM` and `FogRhoPerM` | Scales `< 1.0` cannot clear below $P_{\text{floor}}(t)$; scales `> 1.0` add extra murk smoothly and monotonically. |
| **DevStudio F8 (`DevVals[13..14]`)** | `s2_test.py:1114-1135` | Direct overrides of `FogEndM`, `DepthDarkenPerM` | Cannot clear boundary murk at any $t \in [0, 1]$, even with extreme values like `FogEndM = 2000 m`. |

> **Design note (strict floor vs. interior-permissive trade-off):** Applying `max(user, lerp(interior, orig, t))` / `min(user, lerp(interior, orig, t))` directly guarantees zero seam peek even from $d = W$ (a player cannot stand just inside the band with `FogEndM = 500 m` and look across the band to see the terrain cutoff) and keeps the Lipschitz constant strictly bounded by $\frac{1.5}{W}|P_{\text{orig}}^* - P_{\text{int}}|$ regardless of how extreme a dev/mod override is. If a future design explicitly permits small bounded visibility boosts (`UserWaterBri > 1.0`) in the deep interior ($d \ge W$), the interior boost delta $\Delta = \max(0, r_{\text{user}} - r_{\text{int}})$ must be faded out by `1 - smoothstep(0, t_lock, t)` (with `t_lock <= 0.5`) **and** $W$ must exceed the maximum boosted visibility distance so the cutoff stays hidden.

### 3.5 Equivalent HLSL Snippet (for `M_PP_Water_Faithful` / `M_PP_Scatter`)

```hlsl
// Inputs from locked per-map MPC/constants (never written by DevApply, ApplyUserBri, or _m_fog):
//   BdrMinXY, BdrMaxXY, BdrBandCm
//   IntMurk, IntRho, IntRep, IntTurb, IntDD, IntFogEndM, IntFogStartM, IntEdgeM
//   OrigMurk, OrigRho, OrigRep, OrigTurb, OrigDD, OrigFogEndM, OrigFogStartM, OrigEdgeM
// Inputs from user/MID parameters:
//   UserMurk, UserRho, UserRep, UserTurb, UserDD, UserFogEndM, UserFogStartM, UserEdgeM

float dX = min(P.x - BdrMinXY.x, BdrMaxXY.x - P.x);
float dY = min(P.y - BdrMinXY.y, BdrMaxXY.y - P.y);
float dEdge = min(dX, dY);
float u = saturate((BdrBandCm - dEdge) / max(BdrBandCm, 1.0));
float t = u * u * (3.0 - 2.0 * u);

float floorMurk = lerp(IntMurk, max(IntMurk, OrigMurk), t);
float floorRho  = lerp(IntRho,  max(IntRho,  OrigRho),  t);
float floorRep  = lerp(IntRep,  max(IntRep,  OrigRep),  t);
float floorTurb = lerp(IntTurb, max(IntTurb, OrigTurb), t);
float floorDD   = lerp(IntDD,   max(IntDD,   OrigDD),   t);

float floorFogEnd   = lerp(IntFogEndM,   min(IntFogEndM,   OrigFogEndM),   t);
float floorFogStart = min(lerp(IntFogStartM, min(IntFogStartM, OrigFogStartM), t), floorFogEnd);
float floorEdge     = lerp(IntEdgeM,     min(IntEdgeM,     OrigEdgeM),     t);

// Boundary murk floor always wins:
float effMurk     = max(UserMurk, floorMurk);
float effRho      = max(UserRho,  floorRho);
float effRep      = max(UserRep,  floorRep);
float effTurb     = max(UserTurb, floorTurb);
float effDD       = max(UserDD,   floorDD);
float effFogEnd   = min(UserFogEndM,   floorFogEnd);
float effFogStart = min(min(UserFogStartM, floorFogStart), effFogEnd);
float effEdge     = min(UserEdgeM,     floorEdge);
```

---

## 4. Parameter Selection Guidance

1. **Band width $W$**:
   - **Recommended default**: $W = 2500\text{ cm}$ ($25\text{ m}$), tunable per map in `2000–3500 cm` (`20–35 m`).
   - **Clear-interior guard**: Clamp $W \le 0.35 \cdot \frac{1}{2}\min(x_{\max} - x_{\min},\; y_{\max} - y_{\min})$ (implemented in `recommended_band_width`) so at least the central $30\%$ of each axis stays strictly at $t = 0$, honoring Requirement 1 ("Interior water stays clear and readable").
   - **Seam-hiding geometry**: When `EdgeMirror_Skirt` is disabled, a diver standing at `PlayerBounds_Orig` ($d = 0$, $t = 1$) looking outward sees only the terrain overhang margin $M_{\text{overhang}}$ past `PlayerBounds_Orig` before the terrain mesh ends. To guarantee the cutoff is never visible at $d = 0$, choose $P_{\text{orig}}$ such that $\text{FogWall}_{\text{eff}}(t=1) \le M_{\text{overhang}}$ and `Replace = 1.0` at $t = 1$.
2. **Boundary original-murk target $P_{\text{orig}}$**:
   - `levels_presets.json` `preset.murk` and `level_build.py` `FAR` capture each map's relative historical murkiness, **but** on bright clear maps (`CaliforniaBeach`, `CaribicReef`, `MontereyReef`, `TahitiIsland`), `FAR * 1.5 / 100` is `120–180 m` and `preset.murk` is `0.045–0.090 m⁻¹` ($D_{97\%} \approx 39–78\text{ m}$), which is far too clear on its own to hide an unskirted terrain cutoff!
   - Therefore, per-map boundary targets should combine each map's relative original atmosphere (hue/color from `MurkDeep`/`MurkShallow`, relative murk ranking from the table below) with a **seam-hiding murk floor** at $t = 1$, e.g.:
     - `murk_replace = 1.0` (100% replacement at the fog wall, matching `level_build.py:310`),
     - `fog_end_m <= min(enhanced_fog_end_m * 0.45, 14.0)` (tighter on maps with small terrain overhang past `PlayerBounds_Orig`),
     - `murk_per_m >= max(preset_murk * 2.5, 0.25)` ($D_{97\%} \le 14\text{ m}$).

---

## 5. Per-Map `murk` and `FAR` Table

Data provenance:
- **`preset.murk`** and **`world_scale`**: `scripts/levels/levels_presets.json` (all 18 entries have `world_scale = 1.5`, `fog_density = 0.06`, `murk_replace = 0.8`, `depth_darken = 0.012`).
- **`FAR` (2001 Prism3D cm)** and **`level_build` derived `murk`**: `scripts/levels/level_build.py:309-310`, which computes `FAR_m = FAR * world_scale / 100.0` and `murk = 3.5 / FAR_m` with `murk_replace = 1.0`. (`FAR` is not stored directly inside `levels_presets.json`; it lives in `level_build.py`.)
- **Enhanced Interior `FogEndM`**: `scripts/core_build/s2_test.py:6742-6759` (`_R31_BAKED_PRESETS[lvl][13]`, mirrored in `scripts/stage/v105_pre_fog_blur_pp.py:41-58`).

### 5.1 Active Playable Maps (16 Maps)

| Map Key (`levels_presets.json`) | Level Asset | `world_scale` | `preset.murk` (m⁻¹) | Preset $D_{97\%} = 3.5/\text{murk}$ (m) | `level_build.py` `FAR` (Prism3D cm) | Scaled `FAR` = `FAR*1.5/100` (m) | `level_build` `murk` = `3.5/FAR_m` (m⁻¹) | Enhanced Interior `FogEndM` (m) | Weather |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| `africa_reef` | `L_AfricaReef` | 1.5 | `0.079` | 44.30 | `8000.0` | 120.00 | 0.0292 | 36.9000 | `clear_sunset` |
| `ajanta_temple` | `L_AjantaTemple` | 1.5 | `0.072` | 48.61 | `9000.001` | 135.00 | 0.0259 | 28.3667 | `clear` |
| `australia_reef` | `L_AustraliaReef` | 1.5 | `0.093` | 37.63 | `8000.0` | 120.00 | 0.0292 | 21.9667 | `clear_night` |
| `california_beach` | `L_CaliforniaBeach` | 1.5 | `0.045` | 77.78 | `12000.021` | 180.00 | 0.0194 | 22.7250 | `clear` |
| `caribic_reef` | `L_CaribicReef` | 1.5 | `0.090` | 38.89 | `8000.0` | 120.00 | 0.0292 | 63.1250 | `clear` |
| `caribic_wreck` | `L_CaribicWreck` | 1.5 | `0.074` | 47.30 | `10000.001` | 150.00 | 0.0233 | 27.1667 | `clear` |
| `crack_canyon` | `L_CrackCanyon` | 1.5 | `0.072` | 48.61 | `10000.001` | 150.00 | 0.0233 | 28.7667 | `storm` |
| `cuba_caves` | `L_CubaCaves` | 1.5 | `0.065` | 53.85 | `8000.0` | 120.00 | 0.0292 | 25.3000 | `clear` |
| `florida_platform` | `L_FloridaPlatform` | 1.5 | `0.250` | 14.00 | `2500.0` | 37.50 | 0.0933 | 11.9667 | `clear_night` |
| `hawaii_wreck` | `L_HawaiiWreck` | 1.5 | `0.075` | 46.67 | `6000.0` | 90.00 | 0.0389 | 23.1667 | `clear` |
| `monterey_reef` | `L_MontereyReef` | 1.5 | `0.063` | 55.56 | `8000.0` | 120.00 | 0.0292 | 47.3000 | `clear` |
| `mystery` | `L_Mystery` | 1.5 | `0.106` | 33.02 | `7000.0` | 105.00 | 0.0333 | 22.7250 | `clear_night` |
| `palau_reef` | `L_PalauReef` | 1.5 | `0.067` | 52.24 | `8000.0` | 120.00 | 0.0292 | 24.3667 | `clear_night` |
| `rhodos_temple` | `L_RhodosTemple` | 1.5 | `0.250` | 14.00 | `1800.0` | 27.00 | 0.1296 | 22.2333 | `overcast_haze` |
| `rock_gate` | `L_RockGate` | 1.5 | `0.065` | 53.85 | `8000.0` | 120.00 | 0.0292 | 23.8333 | `clear` |
| `tahiti_island` | `L_TahitiIsland` | 1.5 | `0.080` | 43.75 | `9000.001` | 135.00 | 0.0259 | 36.9000 | `clear` |

### 5.2 Non-Active / Excluded Entries (Do Not Modify)

| Key | Level / Context | `preset.murk` (m⁻¹) | `level_build.py` `FAR` (Prism3D cm) | Scaled `FAR` (m) | Notes |
|---|---|---:|---:|---:|---|
| `map_ui` | `L_MainMenu` | `0.090` | `1750.0` | 26.25 | Main menu scene — **MUST NOT BE TOUCHED** (Requirement 5). |
| `sunken_city` | `L_SunkenCity` | `0.072` | *(not in `FAR`; fallback `8000.0`)* | *(120.00)* | Hidden/cut map; excluded from `ALL_16_MAPS` and random-mission lists. |
| `profile` | *(non-map key in `level_build.py`)* | — | `8000.0` | 120.00 | Not in `levels_presets.json`; UI/profile context. |
| `sharkopedia` | *(non-map key in `level_build.py`)* | — | `2050000.25` | 30750.00 | Not in `levels_presets.json`; Sharkopaedia UI screen — **MUST NOT BE TOUCHED**. |

---

## 6. Verification

Run the reference unit tests (Python 3 standard library only, zero external dependencies):

```powershell
python -m unittest discover -s H:\Shark-scratch\murk-edges\blend-ref -v
```

Covered invariants in `test_murk_blend.py`:
1. **Interior invariance**: $d \ge W \implies u = 0, t = 0$, blended parameters equal canonical interior.
2. **Boundary clamping**: $d \le 0$ (all 4 edges, all 4 corners, outside bounds) $\implies u = 1, t = 1$, blended parameters equal normalized original murk.
3. **Smoothstep accuracy & symmetry**: exact values at $u \in \{0, 0.25, 0.5, 0.75, 1\}$ and identical response across all 4 edges.
4. **Monotonicity**: as $d$ shrinks along cardinal and corner rays (under default, visibility-boosted, and murkier settings), $t$ and all density-like params are monotonic non-decreasing while all distance-like params and $\text{FogWall}_{\text{eff}}$ are monotonic non-increasing.
5. **Continuity**: small steps ($10\text{ cm}$) across the band, both band boundaries, and the $45^\circ$ corner diagonal obey the exact Lipschitz bound $|\Delta t| \le \frac{1.5}{W}\Delta s$ with zero pops.
6. **Non-removable floor**: `fog_density_scale` (`0.25`, `0.0`), `UserWaterBri = 2.0`, `fog_end_scale = 5.0`, DevStudio `FogEndM = 500–2000 m`, `Replace = 0.0`, `FogTurbidity = 0.2`, combined cheats, and direct ultra-clear `user_params` never change $t$ and never reduce murk below the canonical boundary floor.
7. **All 16 active map presets**: verified end-to-end against visibility-clearing cheats.
