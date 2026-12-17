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
   - Header-only, zero-UE-dependency C++ math implementing signed distance to `PlayerBounds_Orig`, adaptive band sizing, cubic Hermite smoothstep (`u^2 * (3 - 2u)`), polarity-aware parameter blending (including `MPC_DiveLight` `AbyssStartM`, `AbyssGradStr`, `SurfFogK`), overhang-aware effective boundary wall capping (`ComputeEffectiveBoundaryWallM`), out-of-bounds coastal backdrop triangle classification (`IsOutOfBoundsCoastalBackdropTriangle`), and an un-bypassable boundary murk floor.
   - Shared directly by `SharkRuntimeHydrator` and the standalone C++ unit test suite.

3. **Runtime Boundary-Murk & Edge-Mirror Controller (`SharkBoundaryMurk.h/.cpp`)**
   - Strict **16-map allow-list**: activates only on the 16 playable maps (`L_AfricaReef` through `L_TahitiIsland`); immediately skips `L_MainMenu`, `L_SunkenCity`, and any unrecognized world so menus, title cards, backgrounds, and UI are never touched.
   - Strips package prefixes and PIE/streaming prefixes (`UEDPIE_<N>_`, `UEDPC_<N>_`, `UEDSRV_<N>_`) when matching the active world name.
   - Runs in `FWorldDelegates::OnWorldPostActorTick` (including while paused in F8 Dev Studio) **after** all Blueprint `Tick`, `ApplyUserBri`, `DevApply`, `DevAction`, and mod hooks so no visibility setting or mod can defeat boundary murk.
   - Drives **only parameters that exist** on the existing cooked underwater dynamic material instances (`DevPPMid`, `ModMID`, `DevSFMid`, `DevScatMid`, and any active `APostProcessVolume` or player `UCameraComponent` underwater blendable — promoting leftover non-MID fog blendables in-place after `DevInit`) **plus** `MPC_DiveLight` (`AbyssStartM`, `AbyssGradStr`, `SurfFogK`) so maps with un-tuned abyss defaults (such as `L_RockGate`) match `L_TahitiIsland`'s near-field boundary murk.
   - Caps clearer 2001 maps (`d95 > 8.25 m`) to `<= 8.25 m` and tightens down to `[7.0 m, 8.25 m]` against each map's measured hydrated terrain overhang past `PlayerBounds_Orig` (`ComputeEffectiveBoundaryWallM`), while keeping maps with `d95 <= 8.25 m` (including approved `L_TahitiIsland` `8.12 m` and `L_CaribicReef` `8.12 m`) unchanged.
   - Leaves interior water (`t == 0`) completely untouched: does not modify any MID or MPC parameter while the camera is farther than the transition band from every boundary (performs a clean one-time restore when swimming back from the boundary band into the interior or rising well above the water surface).
   - Hardened EdgeMirror hiding across both `AActor` and `UPrimitiveComponent` (including ISM/HISM, untagged components, post-hydration render-state refreshes via `OnWorldHydrated`, and streamed sublevels via `LevelAddedToWorld`), setting `SetActorHiddenInGame(true)`, `SetHiddenInGame(true, true)`, `SetVisibility(false, true)`, `SetCastShadow(false)`, and `MarkRenderStateDirty()`.
   - Toggles split out-of-bounds coastal backdrop components (`SharkOobBackdrop`) hidden while submerged (`CamLoc.Z < WaterSurfaceZ - 35 cm`) and visible near/above water so floating boundary cliff slabs (such as `L_AfricaReef` `+Y`) never appear underwater while coastal vistas above water stay intact.
   - Emits lightweight `LogSharkHydrator` activation, post-hydration, and tracked-MID summary logs per playable map.

4. **Out-of-Bounds Coastal Backdrop Split (`SharkStaticMeshHydrator.h/.cpp`)**
   - During parallel `gdt_terrain` hydration on the 16 playable maps (never menus/UI), preserves 100% of original triangles in the Chaos BVH collision mesh, while splitting triangles in non-ground coastal backdrop slots (`properties_stone*` / `properties_trees*`) whose centroid lies outside/within 50 cm of `PlayerBounds_Orig` and `MaxZ >= -100 cm` into a transient `UStaticMesh` attached as a `Movable`, `NoCollision`, `CastShadow=false` component tagged `SharkOobBackdrop`.

5. **Module Wiring (`SharkRuntimeHydratorModule.h/.cpp`)**
   - Owns `FSharkBoundaryMurkController`, binds `FWorldDelegates::OnWorldPostActorTick` and `FWorldDelegates::LevelAddedToWorld`, passes manifest `MapPlayableBounds` into `FSharkStaticMeshHydrator`, invokes `BoundaryMurkController->OnWorldHydrated(World)` immediately after `SweepLoadedAssets()` and `RefreshWorldMeshComponents()`, forwards `HandleActorSpawned`, and cleans up all delegates on `ShutdownModule`.

6. **Unit Tests (`tests/murk_edges/`)**
   - Committed the dependency-free Python reference implementation and `unittest` suite (`murk_blend.py`, `test_murk_blend.py`), covering blend math, `ComputeEffectiveBoundaryWallM`, `MPC_DiveLight` abyss/surface fog channels, and out-of-bounds coastal backdrop classification.
   - Standalone C++17 unit test (`test_boundary_murk_math.cpp`) compiles directly against `SharkBoundaryMurkMath.h` to verify Python parity, all 16 map presets, corner-diagonal continuity, `L_RockGate` wall-cap + MPC blending, `L_AfricaReef` OOB cliff classification, and un-bypassability against combined visibility cheats.

---

## 2. Files Added & Modified

| Status | Path | Purpose |
|---|---|---|
| Modified | `project/Plugins/SharkRuntimeHydrator/Source/SharkRuntimeHydrator/Private/SharkHydratorManifest.h` | Declare `MapPlayableBounds` map and `FindMapPlayableBounds` / `GetMapPlayableBounds` accessors. |
| Modified | `project/Plugins/SharkRuntimeHydrator/Source/SharkRuntimeHydrator/Private/SharkHydratorManifest.cpp` | Parse `recipe_params.pb_world_xy` & `ue_map` from `hydrator_manifest.json` during manifest load. |
| Added | `project/Plugins/SharkRuntimeHydrator/Source/SharkRuntimeHydrator/Private/SharkBoundaryMurkMath.h` | Pure, dependency-free C++ boundary-murk distance/smoothstep/floor math. |
| Added | `project/Plugins/SharkRuntimeHydrator/Source/SharkRuntimeHydrator/Private/SharkBoundaryMurk.h` | `FSharkBoundaryMurkController` declaration and 16-map preset struct. |
| Added | `project/Plugins/SharkRuntimeHydrator/Source/SharkRuntimeHydrator/Private/SharkBoundaryMurk.cpp` | `FSharkBoundaryMurkController` implementation, 16-map fallback & 2001/MPC table, CVar/CLI flag, MID+MPC clamping, overhang wall cap, hardened EdgeMirror hiding, and underwater OOB backdrop toggling. |
| Modified | `project/Plugins/SharkRuntimeHydrator/Source/SharkRuntimeHydrator/Private/SharkStaticMeshHydrator.h` | Accept optional `MapPlayableBounds` for terrain hydration. |
| Modified | `project/Plugins/SharkRuntimeHydrator/Source/SharkRuntimeHydrator/Private/SharkStaticMeshHydrator.cpp` | Split out-of-bounds `properties_stone*`/`properties_trees*` coastal backdrop tris into underwater-toggleable `SharkOobBackdrop` components while preserving full Chaos collision. |
| Modified | `project/Plugins/SharkRuntimeHydrator/Source/SharkRuntimeHydrator/Public/SharkRuntimeHydratorModule.h` | Own `TUniquePtr<FSharkBoundaryMurkController>`, `PostActorTickHandle`, and `LevelAddedToWorldHandle`. |
| Modified | `project/Plugins/SharkRuntimeHydrator/Source/SharkRuntimeHydrator/Private/SharkRuntimeHydratorModule.cpp` | Initialize/shutdown controller, bind `OnWorldPostActorTick` & `LevelAddedToWorld`, pass `MapPlayableBounds` to static mesh hydrator, call `OnWorldHydrated`, and forward `HandleActorSpawned`. |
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
| CLI `-StartMap=<Map>` | Off | Optional scratch/QA one-shot direct-map launch hook in `SharkStartMapQA` for UE 5.8 Shipping builds (which ignore positional map args). Strictly allow-listed to the 16 playable maps (e.g. `L_RockGate` or `/Game/Shark/Maps/L_RockGate`); completely inactive when absent, and makes zero UI/menu changes. When active, also appends 1 Hz QA telemetry to `<ProjectSavedDir>/QA/murk_qa.txt`. Defaults options to `hunt=1`. |
| CLI `-StartMapOpts=<Opts>` | `hunt=1` | Optional `?`-separated URL options passed to `UGameplayStatics::OpenLevel` alongside `-StartMap=` (e.g. `hunt=1?qax=3300?qay=1386?qaz=-470?qap=4?qaw=0?qafrz=1?qal=1`; pass `none` for empty options). Ignored when `-StartMap=` is absent. |
| CLI `-StartMapGamma=<val>` | Off | Optional scratch/QA display gamma override (`[1.0..5.0]`, sets `GEngine->DisplayGamma` after `DevApply`). Strictly gated on `-StartMap=`; completely inactive otherwise. |
| CLI `-StartMapExposureBias=<ev>` | Off | Optional scratch/QA PPV `AutoExposureBias` override (`[-4.0..6.0]`). Strictly gated on `-StartMap=`; completely inactive otherwise. |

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

| Parameter | Polarity | Boundary Target ($t = 1$) | Driven Target (when present) |
|---|---|---|---|
| `FogEndM` | Distance | `EffectiveWallM * max(FogTurbidity, 0.2)` | `DevPPMid`, `ModMID`, `DevSFMid`, `DevScatMid`, PPV/camera MIDs |
| `FogTurbidity` | Density | `>= CanonicalTurbidity` | `DevPPMid`, `ModMID`, `DevSFMid`, `DevScatMid`, PPV/camera MIDs |
| `FogStartM` | Distance | `min(1.5 * CanonTurb, 0.25 * OrigFogEndM)` (clamped `< FogEndM - 0.5`) | `DevPPMid`, `ModMID`, `DevSFMid` |
| `FogRhoPerM` | Density | `sqrt(3) / EffectiveWallM` m⁻¹ | `DevPPMid`, `ModMID`, `DevSFMid` |
| `MurkPerM` | Density | `3.5 / EffectiveWallM` m⁻¹ | `DevPPMid`, `ModMID`, `DevSFMid` |
| `Replace` | Density | `1.0` (100% murk replacement) | `DevPPMid`, `ModMID` |
| `EdgeDistM` | Distance | `EffectiveWallM` m | `DevPPMid`, `ModMID`, `DevSFMid` |
| `MurkShallow` / `MurkDeep` | Color | Tahiti-matched bright milky pale cyan/white lift on daytime maps (`PaleWallShallow=(0.26,0.58,0.70)`, `PaleWallDeep=(0.18,0.38,0.46)`); untouched on `L_TahitiIsland` and night/storm maps | `DevPPMid`, `ModMID`, `DevSFMid` |

*(Not driven at the boundary: `DepthDarkenPerM`, `CamDarkPerM`, and all `MPC_DiveLight` parameters — `WorldBriK`, `AbyssStartM`, `AbyssGradStr`, `SurfFogK` — remain 100% untouched so nearby seabed brightness and interior lighting never darken.)*

Where `EffectiveWallM = ComputeEffectiveBoundaryWallM(RawOrigD95M, MeasuredMinOpenOverhangM, 8.25, 7.0)` keeps maps with `RawOrigD95M <= 8.25 m` (including `L_TahitiIsland` `8.12 m` and `L_CaribicReef` `8.12 m`) unchanged, caps clearer 2001 maps (`RawOrigD95M > 8.25 m`) at `8.25 m`, and tightens further down to `[7.0 m, 8.25 m]` when hydrated terrain overhang past `PlayerBounds_Orig` is narrower than `8.25 m` (e.g. `L_RockGate` `6.95 m` overhang -> `7.00 m` wall).

Preserving each map's `FogTurbidity` multiplier (notably `L_CaribicReef` at `1.9255` and `L_PalauReef` at `0.9682`) guarantees that `EffectiveFogWallM = FogEndM / max(FogTurbidity, 0.2)` equals `EffectiveWallM` accurately across `M_PP_Water_Faithful`, `M_WaterSurface_Faithful`, and `M_PP_Scatter`.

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

## 8. Follow-Up Review Fixes (`L_RockGate` & `L_AfricaReef`)

### 8.1 Issue 1 — `L_RockGate` Clear Edge (and Clearer 2001 Maps)

- **Observed**: At `(3332, 1695, -330)`, yaw `359` (`d = 101 cm` from `+X = 3433`, where `t == 1.0`), and earlier frames at `x = 3392` (`d = 41 cm`), the far ridge, fish, and reef remained nearly clear compared with approved `L_TahitiIsland` (`pos 212, 3955`, `d = 126 cm`) and `L_CaribicReef`.
- **Root Causes**:
  1. **Un-driven `MPC_DiveLight` (`AbyssStartM`, `AbyssGradStr`, `SurfFogK`)**: In `scripts/core_build/s2_test.py:6742-6758`, `L_TahitiIsland`, `L_CaribicReef`, `L_AfricaReef`, and `L_HawaiiWreck` all bake `AbyssStartM = 0.0 m` and `AbyssGradStr = 1.042..2.0`, whereas `L_RockGate` (along with `L_CubaCaves`, `L_PalauReef`, `L_AustraliaReef`, `L_FloridaPlatform`, `L_RhodosTemple`) stayed at the default `AbyssStartM = 14.0 m`, `AbyssGradStr = 0.75` (`divelight_g.py:84,100`). Because `SharkBoundaryMurk.cpp` did not drive `DevMPC` (`MPC_DiveLight`), RockGate's abyssal/atmospheric murk gradient never began until 14 m — past its entire `+X` terrain extent (`8.92 m` from camera).
  2. **Unclamped `OrigD95M = 11.30 m` exceeding terrain overhang**: RockGate's 2001 `fd = 2.30` gave `OrigD95M = 11.30 m` (+39% farther than Tahiti's `8.12 m`, with `M_PP_Scatter` pre-fog blur not starting until `5.20 m` vs `2.20 m` on Tahiti), while `terrain_rock_gate` only overhangs `pb_world_xy` by `7.91 m` on `+X` and `6.95 m` on `-Y`. The same `d95 > 8.25 m` weakness affected 8 other maps (`L_HawaiiWreck` `12.99 m`, `L_MontereyReef` `11.55 m`, `L_CubaCaves` `11.30 m`, `L_CaliforniaBeach`/`L_PalauReef` `10.83 m`, `L_AfricaReef` `9.28 m`, `L_AjantaTemple` `8.96 m`, `L_FloridaPlatform` `8.66 m`).
  3. **Non-MID PPV / Camera blendable hardening**: `RefreshTrackedMids` previously only checked `UMaterialInstanceDynamic` entries on `APostProcessVolume` and did not inspect `UCameraComponent::PostProcessSettings.WeightedBlendables` or promote active non-MID fog materials.
- **General Fix**:
  - Added `ComputeEffectiveBoundaryWallM(RawOrigD95M, MinOpenOverhangM, 8.25, 7.0)` in `SharkBoundaryMurkMath.h` and terrain overhang measurement (`MeasureTerrainOverhangBounds`) in `SharkBoundaryMurk.cpp`. Keeps approved `L_TahitiIsland` (`8.12 m`) and `L_CaribicReef` (`8.12 m`) unchanged, caps clearer 2001 maps at `8.25 m`, and tightens `L_RockGate` to `7.00 m` (with synchronized `FogEndM`, `FogRhoPerM`, `MurkPerM`, `EdgeDistM`, and `M_PP_Scatter` blur starting at `2.2 m`).
  - Added `MPC_DiveLight` (`DevMPC`) tracking, snapshotting, blending (`AbyssStartM -> 0.0`, `AbyssGradStr -> >= 1.65`, `SurfFogK -> >= 0.15`), and clean interior restoration in `SharkBoundaryMurk.cpp`.
  - Extended `RefreshTrackedMids` to inspect `UCameraComponent::PostProcessSettings.WeightedBlendables` and promote active non-MID fog blendables in-place after `DevInit`.

### 8.2 Issue 2 — `L_AfricaReef` Floating Brown Slab + Thin Dark Vertical Line

- **Observed**: At `(-1372, 3207, -95)`, yaw `91`, pitch `26` (`d = 154 cm` from `+Y = 3361`), a brown textured flat polygon floated in the upper-left viewport with a thin dark vertical line dropping from its lower corner to the seabed.
- **Root Causes**:
  1. **Floating brown slab = out-of-bounds coastal backdrop geometry in `SM_AfricaReef_Terrain` (`terrain_africa_reef.srmesh`, slots 30/31/32)**: In `hydrator_manifest.json:33339-33342, 36334-36336`, slots 30–32 are `M_properties_stone1`, `M_properties_trees2`, `M_properties_trees2a` (all flagged `slot_ground = false`). Their cliff faces sit at `x = -1296..-288, y = 3368..4080, z = -57..744` — starting only 7 cm past `+Y = 3361` and only ~1.82 m from the camera, with their bottom edge hanging at `z = -57` in mid-water and attenuated by `M_PP_Water_Faithful`'s upward Snell-disc fog reduction (`m *= lerp(1.0, 0.25, ...)`). Eight maps share these `properties_stone*`/`properties_trees*` coastal backdrop slots (0 on `L_TahitiIsland`).
  2. **Thin dark sliver & EdgeMirror visibility lifecycle gap**: `SharkRuntimeHydratorModule::OnWorldReady` previously invoked `BoundaryMurkController->OnWorldReady` (hiding EdgeMirrors) *before* `SweepLoadedAssets()` hydrated `SM_*_EdgeMirror` and `RefreshWorldMeshComponents` recreated render states. Additionally, `SetActorEdgeMirrorHidden` did not call `PC->SetHiddenInGame(true, true)` or `PC->MarkRenderStateDirty()`, and `EnforceEdgeMirrorVisibility` only checked `!Actor->IsHidden()`, never component `IsVisible()` / `bHiddenInGame` or `TObjectIterator<UPrimitiveComponent>` (for ISM/HISM/child/untagged components).
- **General Fix**:
  - In `SharkStaticMeshHydrator.cpp`, split out-of-bounds `properties_stone*`/`properties_trees*` triangles (`SignedDistanceToEdge <= 50 cm` and `MaxZ >= -100 cm`) on the 16 playable maps into a transient `UStaticMesh` attached as a `Movable`, `NoCollision`, `CastShadow=false` component tagged `SharkOobBackdrop`, while keeping 100% of original triangles in the Chaos BVH collision mesh. `FSharkBoundaryMurkController` hides `SharkOobBackdrop` components while submerged (`CamLoc.Z < WaterSurfaceZ - 35 cm`) and shows them when near/above `WaterSurfaceZ`.
  - Added `BoundaryMurkController->OnWorldHydrated(World)` after `SweepLoadedAssets()` + `RefreshWorldMeshComponents()`, bound `FWorldDelegates::LevelAddedToWorld`, and hardened EdgeMirror discovery & enforcement across both `AActor` and `UPrimitiveComponent` (`SetHiddenInGame`, `SetVisibility`, `SetCastShadow(false)`, `MarkRenderStateDirty`, plus periodic component re-verification).

### 8.3 Round 3 Fixes (`L_RockGate` Clear Blue Edge & `L_AfricaReef` Persistent Brown Slab)

- **`L_RockGate` Clear Blue Far Water at `POS (3300, 1386, -470)` (`d = 133 cm`, `t = 1.0`)**:
  1. **Premature PPV promotion race with `BP_SharkGameMode::hunt()`'s `Delay(0.2)` -> `DevInit`**: `SharkBoundaryMurk.cpp` previously set `bCanPromoteNonMids = bDevReady || (TickCounter > 3)`, promoting `MI_PP_Water` and `MI_PP_Scatter_RockGate` on Tick 4 (~50 ms) before `DevInit` ran at `t = 0.2 s`. When `DevInit` ran `PPV->AddOrUpdateBlendable(MI_PP_Water, 0.0)`, the asset reference had already been overwritten by `PromotedMid_PP`, leaving duplicate weight-1.0 post-process passes stacked on `PPV_Underwater`. Fixed via `SharkMurk::ShouldPromoteNonMidBlendable(bDevReady, WorldElapsedSec, bHasGmDevMid, 1.5)` + `DisableMurkPromotedDuplicates` + post-`DevReady` baseline re-snapshot when entering the map inside the band.
  2. **Clear-blue `MurkDeep`/`MurkShallow`, zero `DepthDarkenPerM`/`CamDarkPerM`, bright `WorldBriK`, and wide `7.0 m` wall**: Unlike `L_TahitiIsland` (opaque milky cyan-teal murk, `DD = 0.0225`, `CDK = 0.0101`), `L_RockGate`'s baked preset sets clear royal-blue `MurkShallow = (0.054, 0.189, 0.346)` / `MurkDeep = (0.026, 0.090, 0.164)` with `DepthDarkenPerM = 0.0`, `CamDarkPerM = 0.0`, and `WorldBriK = 2.7926` — and `SharkBoundaryMurk.cpp` previously never wrote `DepthDarkenPerM`, `CamDarkPerM`, `MurkShallow`, `MurkDeep`, or `WorldBriK`. Fixed by:
     - Driving `DepthDarkenPerM` (`>= 0.045`) and `CamDarkPerM` (`>= 0.020`) on tracked MIDs.
     - Blending `MurkShallow` & `MurkDeep` via `BlendBoundaryMurkColor` (60% max weight) toward each map's authentic 2001 `world.scr` `water_bell` linear `fog_color` (`L_RockGate`: `(0.0000, 0.0343, 0.0423)` murky teal, never brightening dark night maps) and restoring exact `DevVals[8..12]` colors at `t == 0`.
     - Damping `MPC_DiveLight::WorldBriK` toward `<= 1.15` in the boundary band (never brightening dark maps) and tightening `ComputeEffectiveBoundaryWallM` overhang margin to `clamp(0.85 * overhang, 6.0, 8.25)` (`6.00 m` on `L_RockGate`, `8.12 m` unchanged on `L_TahitiIsland`), with `FogStartM <= 0.5 m` and a one-time active-edge clamp log.
- **`L_AfricaReef` Persistent Brown Slab at `POS (-1372, 3207, -95)` (`d = 154 cm`, near surface)**:
  - `SharkStaticMeshHydrator.cpp` previously skipped 100% of non-`properties_*` terrain slots (`if (!bIsBackdropSlot) continue;`) and only tested triangle centroids (`SignedDistanceToEdge <= 50 cm`) on `properties_stone*`/`properties_trees*` slots, missing both straddling coastal backdrop quads and out-of-bounds coastal island/bank slabs built on ground/coral/sand slots (`0..29`, rising above `-60 cm` outside `+Y = 3361`).
  - Upgraded to `SharkMurk::IsOutOfBoundsTerrainBackdropTriangle` (3-vertex straddling test for `properties_stone*`/`properties_trees*` slots + strictly OOB `CentroidDist <= -15 cm && MaxZ >= -60 cm` coastal slab split for non-backdrop terrain slots while preserving all underwater seabed overhang and interior geometry), added `.gdt` empty-recipe & `material_interfaces` manifest fallbacks matching `tools/extractor/src/main.cpp`, tightened the underwater backdrop hide threshold from `WaterSurfaceZ - 35 cm` to `WaterSurfaceZ - 5 cm` (`IsSubmergedForOobBackdrop`), and added per-terrain OOB split diagnostic logs.

### 8.4 Round 6 Fixes (Tahiti-Matched Bright Milky Pale Edge Wall & Strict Interior Invariance)

- **`L_RockGate` Dark Blue & Dark Overall Edge (`POS (3300, 1386, -470)`, `edge_t=1.000`)**:
  - Round 3/5 drove `WorldBriK` down from `2.7926` to `1.1500` (cutting seabed albedo 59% and `M_LvlMaster_Ground` emissive lift 91.6%), raised `DepthDarkenPerM`/`CamDarkPerM` (`0 -> 0.015/0.007`), turned on `AbyssStartM=0/AbyssGradStr=1.65`, pulled `FogStartM` to `0.50 m`, and darkened `MurkDeep` to `(0.0064, 0.0758, 0.1068)` (5.3× darker than approved `L_TahitiIsland`'s `(0.0715, 0.3935, 0.5492)`).
  - **Fix**: Stopped driving `DepthDarkenPerM`, `CamDarkPerM`, and all `MPC_DiveLight` channels (`WorldBriK`, `AbyssStartM`, `AbyssGradStr`, `SurfFogK`); restored `FogStartM` to `min(1.5 * CanonTurb, 0.25 * OrigFogEndM)` (`1.50 m` on `L_RockGate`); and replaced `BlendBoundaryMurkColor` with a Tahiti-calibrated bright milky pale cyan/white wall lift on daytime maps (`PaleWallDeep=(0.18,0.38,0.46)`, `PaleWallShallow=(0.26,0.58,0.70)`), preserving approved `L_TahitiIsland` and all 5 night/storm maps unchanged.
- **Strict Interior (`t == 0`) Invariance**:
  - Deferred boundary clamping until `BP_SharkGameMode::DevReady` (`ShouldAllowBoundaryClamping`, with `1.5 s` fallback) so pre-`DevInit` ticks never clamp stale cross-level values or race with `?qax/?qay/?qaz` centre teleports; removed all `MPC_DiveLight` writes; gated non-MID PPV/camera blendable promotion strictly on `bShouldClamp` (zero promotions in the interior); and prevented `DevReady` transitions from re-snapshotting already-clamped MIDs.

---

## 9. Known Risks & Mitigations

- **Terrain Overhang Margin Past `PlayerBounds_Orig`**: Once `EdgeMirror_Skirt` is hidden, if any map's `SM_<Map>_Terrain` mesh terminates closer than `RawOrigD95M` (`7.42–12.99 m`) beyond `pb_world_xy`, a raw terrain cutoff could peek through at `d = 0` on flat headings.
  - *Mitigation*: `OuterMarginCm = 200 cm` (2.0 m) pulls full boundary murk 2 m inward from `PlayerBounds_Orig`, and `ComputeEffectiveBoundaryWallM` caps clearer 2001 maps at `<= 8.25 m` and tightens to `0.85 * overhang` down to `6.0 m`.
- **Small 40 m Maps (`L_CrackCanyon`, `L_RhodosTemple`, `L_TahitiIsland`)**: A fixed 22 m band would overlap the center.
  - *Mitigation*: `ComputeAdaptiveBandConfig` scales `InnerBandCm = clamp(0.65 * minHalf, 1200, 2200)`, preserving a 14–18 m untouched clear center even on the narrowest axis.
- **High-Turbidity Maps (`L_CaribicReef` `1.9255`, `L_PalauReef` `0.9682`)**: Writing raw `EffectiveWallM` to `FogEndM` without scaling by `FogTurbidity` would distort the fog wall by nearly 2x.
  - *Mitigation*: Target `FogEndM` is always scaled by `max(FogTurbidity, 0.2)` so `EffectiveFogWallM = FogEndM / max(FogTurbidity, 0.2)` matches `EffectiveWallM` exactly.
- **Water Surface Underside (`M_WaterSurface_Faithful`) & Pre-Fog Blur (`M_PP_Scatter`)**: Clamping only `DevPPMid` could leave a bright water-ceiling silhouette or misaligned blur band.
  - *Mitigation*: `DevPPMid`, `ModMID`, `DevSFMid`, `DevScatMid`, any PPV/camera fog MID, and `MPC_DiveLight` (`DevMPC`) are all updated together in `OnWorldPostActorTick`, and `FogStartM` is clamped `< FogEndM - 0.5` so HLSL `smoothstep(FgS, FgE, ...)` never degenerates.
