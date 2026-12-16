# Murk Edges — Runtime Boundary-Murk Replacement for Mirrored Terrain Skirts

This document describes the `murk-edges` implementation for *Shark! Hunting the Great White* Remake (UE 5.8). Instead of extending maps outward with mirrored terrain skirts (`EdgeMirror_Skirt` / `SM_<Map>_EdgeMirror`), map edges smoothly transition back to each level's original 2001 underwater murk inside a wide boundary band while preserving the remake's clear, readable interior water.

The implementation lives purely in C++ inside the `SharkRuntimeHydrator` plugin and requires **zero cooked-asset regeneration** and **zero changes to menus, title cards, HUD, or UI**.

---

## 1. Summary of Changes

1. **Manifest Map-Bounds Parsing (`SharkHydratorManifest`)**
   - Extended `FSharkHydratorManifest::LoadFromFile` to parse `recipe_params.pb_world_xy` (with fallbacks `player_bounds_xy`, `player_bounds`, or `bx0..by1`) and `recipe_params.ue_map` from `Content/Hydrator/hydrator_manifest.json` into a `TMap<FName, FBox2D>` (`MapPlayableBounds`).
   - Works cleanly in Shipping builds without relying on editor-only `AActor::GetActorLabel()`.
   - Also backed by a compiled-in 16-map fallback table so boundary murk still functions even if `hydrator_manifest.json` is absent.

2. **Pure, Testable Boundary-Murk Blend Math (`SharkBoundaryMurkMath.h`)**
   - Header-only, zero-UE-dependency C++ math implementing signed distance to `PlayerBounds_Orig`, adaptive band sizing, cubic Hermite smoothstep (`u^2 * (3 - 2u)`), polarity-aware parameter blending, and an un-bypassable boundary murk floor.
   - Shared directly by `SharkRuntimeHydrator` and the standalone C++ unit test suite.

3. **Runtime Boundary-Murk & Edge-Mirror Controller (`SharkBoundaryMurk.h/.cpp`)**
   - Strict **16-map allow-list**: activates only on the 16 playable maps (`L_AfricaReef` through `L_TahitiIsland`); immediately skips `L_MainMenu`, `L_SunkenCity`, and any unrecognized world so menus, title cards, backgrounds, and UI are never touched.
   - Strips package prefixes and PIE/streaming prefixes (`UEDPIE_<N>_`, `UEDPC_<N>_`, `UEDSRV_<N>_`) when matching the active world name.
   - Runs in `FWorldDelegates::OnWorldPostActorTick` (including while paused in F8 Dev Studio) **after** all Blueprint `Tick`, `ApplyUserBri`, `DevApply`, `DevAction`, and mod hooks so no visibility setting or mod can defeat boundary murk.
   - Drives **only parameters that exist** on the existing cooked underwater dynamic material instances (`DevPPMid`, `ModMID`, `DevSFMid`, `DevScatMid`, and any active `APostProcessVolume` underwater blendable MID) — terrain, objects, horizon, water underside ceiling, and pre-fog scatter blur move together in lockstep.
   - Leaves interior water (`t == 0`) completely untouched: does not modify any MID parameter while the camera is farther than the transition band from every boundary (performs a clean one-time restore when swimming back from the boundary band into the interior or rising well above the water surface).
   - Hides legacy `Cand75EdgeMirror` / `EdgeMirror` skirt actors by default and continuously re-enforces hiding if anything (such as F8 DevAction #6 "Hide/Show Map Borders") attempts to unhide them, unless explicitly re-enabled by flag.
   - Emits a single lightweight `LogSharkHydrator` activation log line per playable map with map name, bounds, source (`manifest` or `fallback`), band range, 2001 `d95`/`rho`, interior fog wall, and EdgeMirror actor status.

4. **Module Wiring (`SharkRuntimeHydratorModule.h/.cpp`)**
   - Owns `FSharkBoundaryMurkController`, binds `FWorldDelegates::OnWorldPostActorTick`, notifies the controller from `OnWorldReady` (even if `retail_cache` is absent, via the compiled-in fallback bounds) and `HandleActorSpawned`, and cleans up all delegates on `ShutdownModule`.

5. **Unit Tests (`tests/murk_edges/`)**
   - Committed the dependency-free Python reference implementation and 11-test `unittest` suite (`murk_blend.py`, `test_murk_blend.py`).
   - Added a standalone C++17 unit test (`test_boundary_murk_math.cpp`) that compiles directly against `SharkBoundaryMurkMath.h` to verify Python parity, all 16 map presets, corner-diagonal continuity, and un-bypassability against combined visibility cheats.

---

## 2. Files Added & Modified

| Status | Path | Purpose |
|---|---|---|
| Modified | `project/Plugins/SharkRuntimeHydrator/Source/SharkRuntimeHydrator/Private/SharkHydratorManifest.h` | Declare `MapPlayableBounds` map and `FindMapPlayableBounds` / `GetMapPlayableBounds` accessors. |
| Modified | `project/Plugins/SharkRuntimeHydrator/Source/SharkRuntimeHydrator/Private/SharkHydratorManifest.cpp` | Parse `recipe_params.pb_world_xy` & `ue_map` from `hydrator_manifest.json` during manifest load. |
| Added | `project/Plugins/SharkRuntimeHydrator/Source/SharkRuntimeHydrator/Private/SharkBoundaryMurkMath.h` | Pure, dependency-free C++ boundary-murk distance/smoothstep/floor math. |
| Added | `project/Plugins/SharkRuntimeHydrator/Source/SharkRuntimeHydrator/Private/SharkBoundaryMurk.h` | `FSharkBoundaryMurkController` declaration and 16-map preset struct. |
| Added | `project/Plugins/SharkRuntimeHydrator/Source/SharkRuntimeHydrator/Private/SharkBoundaryMurk.cpp` | `FSharkBoundaryMurkController` implementation, 16-map fallback & 2001 murk table, CVar/CLI flag, MID clamping, and EdgeMirror hiding. |
| Modified | `project/Plugins/SharkRuntimeHydrator/Source/SharkRuntimeHydrator/Public/SharkRuntimeHydratorModule.h` | Own `TUniquePtr<FSharkBoundaryMurkController>` and `PostActorTickHandle`. |
| Modified | `project/Plugins/SharkRuntimeHydrator/Source/SharkRuntimeHydrator/Private/SharkRuntimeHydratorModule.cpp` | Initialize/shutdown controller, bind `OnWorldPostActorTick`, forward `OnWorldReady` and `HandleActorSpawned`. |
| Added | `tests/murk_edges/murk_blend.py` | Dependency-free Python reference blend math. |
| Added | `tests/murk_edges/test_murk_blend.py` | 11 Python `unittest` tests for blend math invariants. |
| Added | `tests/murk_edges/test_boundary_murk_math.cpp` | Standalone C++17 test suite directly validating `SharkBoundaryMurkMath.h`. |
| Added | `docs/MURK-EDGES.md` | This design, build, and verification guide. |

---

## 3. Flags & Controls

| Flag / CVar | Default | Effect |
|---|---|---|
| CVar `shark.EdgeMirror` | `0` | `0` = legacy `EdgeMirror_Skirt` (`Cand75EdgeMirror`) actors hidden and enforced hidden (murk-edges mode). `1` = re-enables legacy mirrored terrain skirts live at runtime. |
| CLI `-EnableEdgeMirrors` | Off | Sets `shark.EdgeMirror` to `1` (`ECVF_SetByCommandline`) at startup to re-enable legacy mirrored skirts. Can still be toggled live via console `shark.EdgeMirror 0/1`. |

Boundary murk itself has **no disable switch** in graphics settings, Dev Studio, or mods so map cutoffs can never be revealed.

---

## 4. Blend Formula & Parameter Mapping

### 4.1 Signed Distance & Adaptive Band

Given camera XY $(x, y)$ in UE centimetres and playable bounds $[x_{\min}, x_{\max}] \times [y_{\min}, y_{\max}]$ (`PlayerBounds_Orig` / `pb_world_xy`):

$$d(x, y) = \min(x - x_{\min},\; x_{\max} - x,\; y - y_{\min},\; y_{\max} - y)$$

With $\text{minHalf} = \frac{1}{2}\min(x_{\max} - x_{\min},\; y_{\max} - y_{\min})$:

- $D_{\text{outer}} = \min(200\text{ cm},\; 0.15 \cdot \text{minHalf})$ (2.0 m inside `PlayerBounds_Orig` on all 16 maps, ensuring full 2001 opacity before reaching the perimeter wall)
- $D_{\text{inner}} = \operatorname{clamp}(0.65 \cdot \text{minHalf},\; 1200\text{ cm},\; 2200\text{ cm})$ (11.0–20.0 m transition band; preserves a clear $t = 0$ central arena even on the narrowest 40 m maps)
- Linear progress: $u = \operatorname{clamp}\!\left(\frac{D_{\text{inner}} - d}{\max(D_{\text{inner}} - D_{\text{outer}},\; 1)},\; 0,\; 1\right)$
- Cubic Hermite smoothstep: $t = u^2(3 - 2u) \in [0, 1]$ ($C^1$ zero-pop entry and exit, settings-independent)

### 4.2 Un-Bypassable Boundary Floor & Zero-Pop Entry

1. **Interior invariance ($d \ge D_{\text{inner}} \implies t = 0$)**:
   - While the camera stays outside the band (or well above water, $z > \text{WaterSurfaceZ} + 60\text{ cm}$), **zero MID parameters are written**.
   - On leaving the band back into the interior, tracked MIDs are restored once from their snapshotted pre-band values and live `BP_SharkGameMode::DevVals[13]`.

2. **Inside the band ($t > 0$)**:
   - Canonical boundary floor (distance-only):
     - Density-like (`MurkPerM`, `FogRhoPerM`, `Replace`, `FogTurbidity`): $p_{\text{floor}}(t) = \operatorname{lerp}(p_{\text{canon}}, \max(p_{\text{canon}}, p_{\text{orig}}), t)$
     - Distance-like (`FogEndM`, `FogStartM`, `EdgeDistM`): $r_{\text{floor}}(t) = \operatorname{lerp}(r_{\text{canon}}, \min(r_{\text{canon}}, r_{\text{orig}}), t)$
   - If the player raised interior visibility via `GfxWaterBri > 1.0`, F8 `FogEndM`, or a `fog_density_scale < 1.0` mod, that interior boost delta fades smoothly to **exact zero** by $t_{\text{lock}} = 0.45$ via $w(t) = 1 - \operatorname{smoothstep}(0, 0.45, t)$:
     - Density-like: $p_{\text{final}} = \max\!\big(p_{\text{user}},\; p_{\text{floor}}(t) - \max(0, p_{\text{canon}} - p_{\text{user}}) \cdot w(t)\big)$
     - Distance-like: $r_{\text{final}} = \min\!\big(r_{\text{user}},\; r_{\text{floor}}(t) + \max(0, r_{\text{user}} - r_{\text{canon}}) \cdot w(t)\big)$
   - This guarantees **$C^1$ zero-pop entry** at $d = D_{\text{inner}}$ even with boosted interior settings, while making the outer 55% of the band and the boundary itself ($t \ge 0.45$, reaching exact 2001 murk at $t = 1$) **100% un-bypassable**.
   - Settings that make water *murkier* (`GfxWaterBri < 1.0`, `fog_density_scale > 1.0`) are honored cleanly without ever clearing the edge.

### 4.3 Driven Cooked Material Parameters

Each tracked MID (`DevPPMid`, `ModMID`, `DevSFMid`, `DevScatMid`, plus any active underwater `APostProcessVolume` MID) is probed once via `GetScalarParameterValue`; only parameters that exist on that material are written:

| Parameter | Polarity | Boundary Target ($t = 1$) | Driven MIDs (when present) |
|---|---|---|---|
| `FogEndM` | Distance | `OrigD95M * max(FogTurbidity, 0.2)` | `DevPPMid`, `ModMID`, `DevSFMid`, `DevScatMid` |
| `FogTurbidity` | Density | `>= CanonicalTurbidity` | `DevPPMid`, `ModMID`, `DevSFMid`, `DevScatMid` |
| `FogStartM` | Distance | `min(1.5, 0.25 * OrigFogEndM)` (clamped `< FogEndM - 0.5`) | `DevPPMid`, `ModMID`, `DevSFMid` |
| `FogRhoPerM` | Density | `OrigRho = fd / 15.0` m⁻¹ | `DevPPMid`, `ModMID`, `DevSFMid` |
| `MurkPerM` | Density | `3.5 / OrigD95M` m⁻¹ | `DevPPMid`, `ModMID`, `DevSFMid` |
| `Replace` | Density | `1.0` (100% murk replacement) | `DevPPMid`, `ModMID` |
| `EdgeDistM` | Distance | `OrigD95M` m | `DevPPMid`, `ModMID`, `DevSFMid` |

Preserving each map's `FogTurbidity` multiplier (notably `L_CaribicReef` at `1.9255` and `L_PalauReef` at `0.9682`) guarantees that `EffectiveFogWallM = FogEndM / max(FogTurbidity, 0.2)` equals `OrigD95M` accurately across `M_PP_Water_Stack`, `M_WaterSurface_Faithful`, and `M_PP_Scatter`.

---

## 5. Original 2001 Murk Data Source

Per-map boundary targets use the original 2001 *Shark! Hunting the Great White* `world.scr` `water_bell` `fog_density` (`fd`) values (parsed from retail `maps/<map>/world.scr` by `tools/prism3d/export_ue5.py` and recorded in the remake's `fog_pass.py`).

In Prism3D (OpenGL `GL_EXP2` underwater fog) at the remake's `world_scale = 1.5` cm/unit (`0.015` m/unit):

$$\rho = \frac{\text{fd}}{1000 \times 0.015} = \frac{\text{fd}}{15.0}\;\text{m}^{-1}, \qquad d_{95} = \frac{\sqrt{3}}{\rho}\;\text{m}$$

| Map | `pb_world_xy` [X0, X1, Y0, Y1] (cm) | Adaptive Band (m) | 2001 `fd` | 2001 $\rho$ (m⁻¹) | 2001 $d_{95}$ (m) | Interior `FogEndM` | `FogTurbidity` | Interior EffWall (m) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `L_AfricaReef` | `[-3073, 2641, -2041, 3361]` | 2.0–17.6 | 2.80 | 0.1867 | 9.28 | 36.9000 | 1.0000 | 36.90 |
| `L_AjantaTemple` | `[-3973, 3097, -3611.5, 1945]` | 2.0–18.1 | 2.90 | 0.1933 | 8.96 | 28.3667 | 1.0000 | 28.37 |
| `L_AustraliaReef` | `[-1825, 3697, -2233, 8521]` | 2.0–17.9 | 3.30 | 0.2200 | 7.87 | 21.9667 | 1.0000 | 21.97 |
| `L_CaliforniaBeach` | `[-4873, 5701, -6409, 3385]` | 2.0–22.0 | 2.40 | 0.1600 | 10.83 | 22.7250 | 1.0000 | 22.73 |
| `L_CaribicReef` | `[-1993, 5485, -1177, 6289]` | 2.0–22.0 | 3.20 | 0.2133 | 8.12 | 63.1250 | 1.9255 | 32.78 |
| `L_CaribicWreck` | `[-1639, 3049, -4513, 3553]` | 2.0–15.2 | 3.30 | 0.2200 | 7.87 | 27.1667 | 1.0000 | 27.17 |
| `L_CrackCanyon` | `[-5305, 2185, -2761, 1249]` | 2.0–13.0 | 3.20 | 0.2133 | 8.12 | 28.7667 | 1.0000 | 28.77 |
| `L_CubaCaves` | `[-4249, 3241, -2521, 5041]` | 2.0–22.0 | 2.30 | 0.1533 | 11.30 | 25.3000 | 1.0000 | 25.30 |
| `L_FloridaPlatform` | `[1223, 11113, 2447, 16129]` | 2.0–22.0 | 3.00 | 0.2000 | 8.66 | 11.9667 | 1.0000 | 11.97 |
| `L_HawaiiWreck` | `[-1537, 4513, -817, 5569]` | 2.0–19.7 | 2.00 | 0.1333 | 12.99 | 23.1667 | 1.0000 | 23.17 |
| `L_MontereyReef` | `[-119.35, 5484.98, 360.23, 7993.87]` | 2.0–18.2 | 2.25 | 0.1500 | 11.55 | 47.3000 | 1.0000 | 47.30 |
| `L_Mystery` | `[6551, 19729, -8953, 121]` | 2.0–22.0 | 3.30 | 0.2200 | 7.87 | 22.7250 | 1.0000 | 22.73 |
| `L_PalauReef` | `[-1513, 7297, -1417, 9049]` | 2.0–22.0 | 2.40 | 0.1600 | 10.83 | 24.3667 | 0.9682 | 25.17 |
| `L_RhodosTemple` | `[-2137, 2305, -2431, 1609]` | 2.0–13.1 | 3.50 | 0.2333 | 7.42 | 22.2333 | 1.0000 | 22.23 |
| `L_RockGate` | `[-1489, 3433, -1441, 3865]` | 2.0–16.0 | 2.30 | 0.1533 | 11.30 | 23.8333 | 1.0000 | 23.83 |
| `L_TahitiIsland` | `[-3313, 3841, -25, 4081]` | 2.0–13.4 | 3.20 | 0.2133 | 8.12 | 36.9000 | 1.0000 | 36.90 |

Excluded maps: `L_MainMenu` (`map_ui`), `L_SunkenCity` (cut/hidden map).

---

## 6. How to Build

1. **Automated Unit & Clean-Room Checks** (from repository root):
   ```powershell
   python verify_cleanroom.py
   python -m unittest discover -s tests/murk_edges -v
   ```

2. **Standalone C++ Math Unit Test** (from VS x64 Native Tools Command Prompt at repository root):
   ```powershell
   cl /EHsc /W4 /std:c++17 /I project\Plugins\SharkRuntimeHydrator\Source\SharkRuntimeHydrator\Private tests\murk_edges\test_boundary_murk_math.cpp /Fe:test_boundary_murk_math.exe
   .\test_boundary_murk_math.exe
   del test_boundary_murk_math.exe test_boundary_murk_math.obj
   ```

3. **Compile `SharkRuntimeHydrator` Plugin with UnrealBuildTool (UE 5.8)** (staged project copy containing `project/Plugins/SharkRuntimeHydrator`):
   ```powershell
   # Development / Editor verification compile:
   & "<UE5_ROOT>\Engine\Build\BatchFiles\Build.bat" SharkRemake Win64 Development -Project="<STAGED_PROJECT>\SharkRemake.uproject" -WaitMutex -FromMsBuild

   # Shipping binary compile (zero-cook update against existing cooked shell):
   & "<UE5_ROOT>\Engine\Build\BatchFiles\Build.bat" SharkRemake Win64 Shipping -Project="<STAGED_PROJECT>\SharkRemake.uproject" -WaitMutex -FromMsBuild
   ```
   Copy the compiled `SharkRemake-Win64-Shipping.exe` (or run `RunUAT.bat BuildCookRun -skipcook -stage -package` if staging into a clean-room runtime folder).

---

## 7. How to Verify In-Game

1. **Menu & UI Safety (`L_MainMenu`)**:
   - Launch the game into the Main Menu, open Sharkopaedia, Career, Settings, and Loadout.
   - Verify log contains `[SharkBoundaryMurk] Skipping non-playable map 'L_MainMenu'` and confirm menus, title card, backgrounds, and HUD/UI are 100% unchanged.
2. **Activation & EdgeMirror Default-OFF**:
   - Load representative maps: narrow (`L_RhodosTemple`, `L_CrackCanyon`), high-turbidity (`L_CaribicReef`), high-clarity (`L_MontereyReef`), large (`L_FloridaPlatform`, `L_Mystery`), and classic (`L_HawaiiWreck`).
   - Verify log prints `[SharkBoundaryMurk] Activated on 'L_...': bounds=[...] (manifest|fallback), ..., edge_mirrors=HIDDEN (actors=1)`.
   - Confirm mirrored terrain skirts are hidden.
3. **Clear Interior & Smooth Pop-Free Boundary Ramp**:
   - Swim around the map center: verify interior visibility matches v1.0.12 unchanged.
   - Swim slowly from center toward each of the 4 edges and a corner diagonal, looking horizontally, down at the seabed, and up toward the water surface: verify murk ramps smoothly with zero popping and the terrain edge/void is never visible.
   - Swim back toward the center: verify interior visibility smoothly restores.
   - Surface above water near the edge: verify air vista remains clean and unobstructed.
4. **Un-Bypassability Checks (at the map edge)**:
   - Settings → Underwater Visibility/Brightness (`GfxWaterBri`) = `2.0` (maximum): edge remains hidden in original murk.
   - Toggle Original vs Enhanced mode: edge remains hidden in original murk.
   - Open F8 Dev Studio (paused and unpaused): drag `FogEndM` to `50.0`: edge remains hidden in original murk.
   - Trigger F8 DevAction #6 ("Hide/Show Map Borders"): EdgeMirror skirts remain hidden while `shark.EdgeMirror == 0`.
   - Launch with mod fog clearing (`?fogm=0?fogk=0.25`): edge remains hidden in original murk.
5. **Re-Enable Flag Check**:
   - Launch with `-EnableEdgeMirrors` (or run console `shark.EdgeMirror 1`): verify `EdgeMirror_Skirt` actors become visible again; run `shark.EdgeMirror 0` to hide them again.

---

## 8. Known Risks & Mitigations

- **Terrain Overhang Margin Past `PlayerBounds_Orig`**: Once `EdgeMirror_Skirt` is hidden, if any map's `SM_<Map>_Terrain` mesh terminates closer than `OrigD95M` (`7.42–12.99 m`) beyond `pb_world_xy`, a raw terrain cutoff could peek through at `d = 0` on flat headings.
  - *Mitigation*: `OuterMarginCm = 200 cm` (2.0 m) already pulls full 2001 murk 2 m inward from `PlayerBounds_Orig`. During in-game verification across all 16 maps, if any specific map shows a tight terrain overhang, tighten `OuterMarginCm` (e.g. 300–400 cm) or add a per-map `MaxOrigWallM` cap in `GPlayableMapPresets`.
- **Small 40 m Maps (`L_CrackCanyon`, `L_RhodosTemple`, `L_TahitiIsland`)**: A fixed 22 m band would overlap the center.
  - *Mitigation*: `ComputeAdaptiveBandConfig` scales `InnerBandCm = clamp(0.65 * minHalf, 1200, 2200)`, preserving a 14–18 m untouched clear center even on the narrowest axis.
- **High-Turbidity Maps (`L_CaribicReef` `1.9255`, `L_PalauReef` `0.9682`)**: Writing raw `OrigD95M` to `FogEndM` without scaling by `FogTurbidity` would distort the fog wall by nearly 2x.
  - *Mitigation*: Target `FogEndM` is always scaled by `max(FogTurbidity, 0.2)` so `EffectiveFogWallM = FogEndM / max(FogTurbidity, 0.2)` matches `OrigD95M` exactly.
- **Water Surface Underside (`M_WaterSurface_Faithful`) & Pre-Fog Blur (`M_PP_Scatter`)**: Clamping only `DevPPMid` could leave a bright water-ceiling silhouette or misaligned blur band.
  - *Mitigation*: `DevPPMid`, `ModMID`, `DevSFMid`, and `DevScatMid` are all updated together in `OnWorldPostActorTick`, and `FogStartM` is clamped `< FogEndM - 0.5` so HLSL `smoothstep(FgS, FgE, ...)` never degenerates.
