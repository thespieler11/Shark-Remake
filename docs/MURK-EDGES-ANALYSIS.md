# Murk-Edges Analysis & Runtime Design Spec

Branch: `lane/shark-murk-edges` (from v1.0.12 `5f513b8`). Goal: replace mirrored terrain skirts at map edges with smooth, un-bypassable boundary murk that preserves clear interior water and leaves menus/UI untouched.

## 1. Current Map Edges & Playable Boundaries
- **Editor skirt builders**: `scripts/stage/r32/r32_fix_levels_zero_flicker.py:72-96,297-1008` and `scripts/stage/r33/r33_polish_edge_seams.py:992-1022` (invoked by `build_from_original.ps1:202-203`) sample terrain inside `PlayerBounds_Orig` across all 16 playable maps (`ALL_16_MAPS`, excluding `L_MainMenu`/`L_SunkenCity`) and generate an 85 m outward skirt mesh `/Game/Shark/Maps/EdgeMirrors/SM_<Base>_EdgeMirror` (`CELL=180`, `EXTEND=8500` cm). Each map places a `StaticMeshActor` with label **`EdgeMirror_Skirt`** and actor tag **`Cand75EdgeMirror`** (`NoCollision`, `CastShadow=False`, `Nanite=False`). F8 DevAction #6 already toggles these by tag (`scripts/core_build/s2_test.py:1425-1431`).
- **Runtime extractor builds skirts on the player's machine**: Yes. `tools/extractor/src/main.cpp` schedules `recipe = "gdt_edge_mirror"` (`meshes/edgemirror_<map>.srmesh`) in both `build_standalone_tasks` (`:964-985`) and `load_tasks_from_manifest` (`:1056-1139`, parsing `pb_world_xy`/`player_bounds_xy` at `:1081-1134`), then executes `shark::build_gdt_mesh` + `shark::build_edge_mirror_mesh` (`:1277-1299`, implemented in `tools/extractor/src/mesh_builders_v2.h:617-1120`). At game runtime, `SharkRuntimeHydrator` hydrates `SM_<Base>_EdgeMirror` from `retail_cache/meshes/edgemirror_<map>.srmesh` (`project/Plugins/SharkRuntimeHydrator/Source/SharkRuntimeHydrator/Private/SharkRuntimeHydratorModule.cpp:443-458`).
- **`PlayerBounds_Orig` & per-map bounds**: In the 2001 game (`maps/<map>/mesh.gdt`), invisible perimeter walls use `shaders/helpers/invis.shd` (filtered from visible meshes in `tools/prism3d/export_ue5.py:349`, `mesh_builders_v2.h:372-375`). In UE `.umap` levels, the actor labeled `PlayerBounds_Orig` defines the playable XY box (`r32_fix_levels_zero_flicker.py:1180-1182`, `r33_polish_edge_seams.py:1051-1053`). **Shipping gotcha**: `AActor::GetActorLabel()` is editor-only (`WITH_EDITORONLY_DATA`). However, `Content/Hydrator/hydrator_manifest.json` (NonUFS, already parsed at startup by `FSharkHydratorManifest::LoadFromFile`, `SharkHydratorManifest.cpp:275-537`) stores exact `recipe_params.pb_world_xy: [bx0, bx1, by0, by1]` and `ue_map` for all 16 maps (verified in clean-room manifest `:36283-38752`). Playable XY spans range from **40.1 m** (`L_CrackCanyon` Y, `L_RhodosTemple` 40.4 m, `L_TahitiIsland` 41.1 m → min half-width ~20 m) up to **136.8 m** (`L_FloridaPlatform`).

## 2. Underwater Murk/Fog Pipeline, 2001 Values & Settings
- **Materials**: Underwater fog is rendered by `M_PP_Water_Faithful` (`scripts/levels/faithful_build.py:96-122`, `BL_SCENE_COLOR_BEFORE_DOF`) / cand75 `M_PP_Water_Stack` (`scripts/stage/apply_cand75_water_and_weapons.py:175`) instanced as `/Game/Shark/Levels/<Map>/Water/MI_PP_Water` on `PPV_Underwater` (`unbound=True`), paired with `M_PP_Scatter` pre-fog blur (`MI_PP_Scatter_<Map>`, `scripts/stage/v105_pre_fog_blur_pp.py:68-166`) and `M_WaterSurface_Faithful` underside (`MI_WaterSurface`, `apply_cand75_water_and_weapons.py:50-85`).
- **Fog parameters**: Base `faithful_build.py:108-115` uses `m = 1 - exp(-MurkPerM * d)`. `scripts/levels/level_build.py:309-336` adds `EdgeDistM` (`m = max(m, smoothstep(0.55*E, E, d))`) from `FAR[key] * 1.5 / 100`. `<original-levels-dir>/fog_pass.py:79-85` adds Prism3D EXP2 (`1 - exp(-(FogRhoPerM * d)^2)`). The shipped cand75/v1.0.5+ shader uses **`FogEndM`** and **`FogTurbidity`** with effective fog wall **`EffWallM = FogEndM / max(FogTurbidity, 0.2)`** (`v105_pre_fog_blur_pp.py:85`, `apply_cand75_water_and_weapons.py:81`).
- **Original 2001 visibility data**:
  - `scripts/levels/levels_presets.json` stores per-map `surf_z` and remake `preset.fog_density`/`fog_color` (not `FAR`); 2001 Prism3D far clip `FAR` lives in `scripts/levels/level_build.py:309-310` (`WS=1.5` cm/unit → 27 m `rhodos_temple` to 180 m `california_beach`).
  - Original 2001 `world.scr` `water_bell` `fog_density` (`fd`, recorded verbatim in `<original-levels-dir>/fog_pass.py:8-11,37-43`, parsed by `export_ue5.py:456-458`): GL_EXP2 `rho = fd / 15.0` m⁻¹, 95% opaque distance **`d95 = sqrt(3)/rho` = 7.42 m – 12.99 m** (`rhodos_temple` 7.42 m, `australia_reef`/`caribic_wreck`/`mystery` 7.87 m, `caribic_reef`/`crack_canyon`/`tahiti_island` 8.12 m, `florida_platform` 8.66 m, `ajanta_temple` 8.96 m, `africa_reef` 9.28 m, `california_beach`/`palau_reef` 10.83 m, `cuba_caves`/`rock_gate` 11.30 m, `monterey_reef` 11.55 m, `hawaii_wreck` 12.99 m).
  - By contrast, remake baked presets (`_R31_BAKED_PRESETS[lvl][13]`, `s2_test.py:6742-6758`) give `EffWallM` = **21.97 m – 47.30 m** (except `L_FloridaPlatform` 11.97 m; `L_CaribicReef` 63.125/1.9255 = 32.78 m) — **2×–4× clearer** than 2001.
- **Settings/mods affecting fog**:
  1. **Enhanced vs Original mode** (`s2_test.py:881,4860-4871`): toggles `EnhOn` (gameplay/props/ecology), not fog shaders today.
  2. **Settings Underwater Brightness/Visibility (`GfxWaterBri`, 0.5–2.0)** (`s2_test.py:1281-1334`, `ApplyUserBri`): scales `DevPPMid`/`DevScatMid` `FogEndM` by `clamp(0.65 + 0.35*WBri, 0.65, 1.45)` (up to +35%) and updates `DevVals[13]`.
  3. **F8 Dev Studio** (`s2_test.py:1100-1279`, `DevInit`/`DevApply`): creates `DevPPMid`/`DevSFMid`/`DevScatMid` from `MI_PP_Water`/`MI_WaterSurface`/`MI_PP_Scatter_*` and writes `DevVals[13]` (4–50 m) → `FogEndM`.
  4. **Mods `fog_density_scale` (0.25–4.0)** (`docs/MODDING.md:107`, `s2_test.py:987-1001,6812-6817`): `?fogm=&?fogk=` creates `ModMID` from `MI_PP_Water`, multiplies `FogRhoPerM` and `MurkPerM` by `fogk`, and attaches it to every `PostProcessVolume` at weight `1.0` before `DevInit`.
- **Missing `scripts/levels/water_fix.py`**: Referenced by `scripts/core_build/water_real.py:22-24` (copy at `<original-levels-dir>/water_fix.py`). **Not needed for builds**: `build_from_original.ps1:166-211` never runs `water_real.py`, and the C++ runtime approach below needs no Python rebuild or asset recook. (Note: `level_build.py:337` also imports missing `fog_pass.py` if ever re-run from scratch.)

## 3. Proposed Runtime Design (Zero Cooked-Asset Regeneration)
Implement a C++ **`FSharkBoundaryMurkController`** inside `SharkRuntimeHydrator` (shipping builds cannot compile new HLSL materials at runtime, so zero-cook control drives the existing cooked MIDs).

1. **Lifecycle & Menu Safety**:
   - Parse `pb_world_xy` + `ue_map` from `hydrator_manifest.json` inside `FSharkHydratorManifest::LoadFromFile` into a `TMap<FString, FBox2D>` (fallback: compile-time table of the 16 maps; never rely on editor-only `GetActorLabel()`).
   - Hook `OnWorldReady(UWorld*)` (`SharkRuntimeHydratorModule.cpp:804-855`): **immediately early-out** on `L_MainMenu` or any map not in the 16-map playable bounds map (guarantees Requirement #5: menus/title/UI untouched).
   - Register a `FWorldDelegates::OnWorldPostActorTick` callback so C++ runs **after** all Blueprint `Tick`, `ApplyUserBri`, `DevApply`, and `DevAction` calls every frame.
2. **Disabling EdgeMirrors (Default OFF, Behind Flag)**:
   - Add CVar `shark.EdgeMirror` (default `0`) + CLI `-EnableEdgeMirrors`. When `0`, on `OnWorldReady` (and enforced if F8 DevAction #6 tries to re-enable), iterate `TActorIterator<AActor>(World)`, match `Actor->ActorHasTag(FName("Cand75EdgeMirror"))` (plus mesh name containing `"EdgeMirror"` as fallback), and call `SetActorHiddenInGame(true)` + `SetVisibility(false, true)`.
   - Optionally gate `gdt_edge_mirror` generation in `tools/extractor/src/main.cpp` and `r32`/`r33` build scripts behind the same opt-in flag (`SHARK_ENABLE_EDGE_MIRRORS=1`) so fresh extractions skip unused skirt meshes.
3. **Distance-to-Boundary Blend Formula & Band Width**:
   - Read camera XY `(cx, cy)` from `APlayerController::PlayerCameraManager->GetCameraLocation()`. Skip clamping if camera Z is above water surface (`cz > WaterSurfaceZ + 30 cm`) so above-water vistas stay clean.
   - Horizontal distance inside `pb_world_xy = [bx0, bx1, by0, by1]`:
     - `d_m = max(min(min(cx - bx0, bx1 - cx), min(cy - by0, by1 - cy)), 0.0f) / 100.0f`
   - Adaptive transition band (keeps small 40 m maps clear in the center while staying wide and pop-free):
     - `minHalfM = 0.5f * min(bx1 - bx0, by1 - by0) / 100.0f`
     - `D_outer = 2.0f` m (full 2001 murk reached 2 m inside `PlayerBounds_Orig`)
     - `D_inner = clamp(0.65f * minHalfM, 12.0f, 22.0f)` m (11–20 m wide blend band)
     - `u = clamp((d_m - D_outer) / max(D_inner - D_outer, 1.0f), 0.0f, 1.0f)`
     - `alpha = u * u * (3.0f - 2.0f * u)` (`0` at edge, `1` in interior)
4. **Reproducing 2001 Murk & Preventing Setting/Mod Bypass**:
   - Store the 16-map 2001 `OrigD95M` (`7.42–12.99` m) and `OrigRho` (`fd / 15.0`) table in C++ (optionally capped per map by verified terrain overhang outside `pb_world_xy`).
   - Read the user's desired interior `UserFogEndM` from `BP_SharkGameMode::DevVals[13]` via UProperty reflection (same pattern as `SharkAchievements.cpp`) without mutating `DevVals[13]`, so swimming back to the interior seamlessly restores interior visibility.
   - Compute `UserWallM = UserFogEndM / max(Turbidity, 0.2f)` and enforce an **un-bypassable geometric ceiling**:
     - `HardEdgeLimitM = OrigWallM + max(0.0f, d_m - D_outer) * 0.90f`
     - `TargetWallM = min(lerp(OrigWallM, UserWallM, alpha), HardEdgeLimitM)`
   - **Why no setting can defeat it**: Even if a user sets `GfxWaterBri=2.0`, cranks F8 `FogEndM=50 m`, or loads a `fog_density_scale=0.25` mod, `HardEdgeLimitM` guarantees the eye can never see more than `OrigWallM` beyond `PlayerBounds_Orig`, and `OnWorldPostActorTick` overwrites every active underwater MID (`DevPPMid`, `ModMID`, `DevSFMid`, `DevScatMid`, discovered via `APostProcessVolume::Settings.WeightedBlendables` + `BP_SharkGameMode` refs) with:
     - `FogEndM = TargetWallM * max(Turbidity, 0.2f)`
     - `FogRhoPerM = max(CurrentRho, lerp(OrigRho, CurrentRho, alpha))` and `MurkPerM = max(CurrentMurk, lerp(OrigMurk, CurrentMurk, alpha))` (neutralizes `ModMID` `fog_density_scale < 1.0` near the edge)
     - `EdgeDistM = min(CurrentEdgeM, TargetWallM)` (legacy `M_PP_Water_Faithful` fallback).
   - *(Optional Option 2 if a future cook is acceptable)*: Cook one small standalone `M_PP_BoundaryMurk` PP material and attach a private MID on a C++-spawned unbound `APostProcessVolume` (`Priority=100`), decoupling boundary murk completely from `DevPPMid`/`ModMID`.

## 4. Files to Change
- **Required (Zero-Cook C++ Runtime)**:
  - `project/Plugins/SharkRuntimeHydrator/Private/SharkHydratorManifest.h` & `.cpp`: parse `recipe_params.pb_world_xy` & `ue_map` into manifest map-bounds lookup.
  - `project/Plugins/SharkRuntimeHydrator/Private/SharkBoundaryMurk.h` & `.cpp` *(new)*: `FSharkBoundaryMurkController` (16-map 2001 murk table, `shark.EdgeMirror` CVar, EdgeMirror tag hiding, `OnWorldPostActorTick` distance-to-bounds clamp on `DevPPMid`/`ModMID`/`DevSFMid`/`DevScatMid`).
  - `project/Plugins/SharkRuntimeHydrator/Private/SharkRuntimeHydratorModule.cpp`: own controller, wire `OnWorldReady` and `FWorldDelegates::OnWorldPostActorTick`.
- **Optional (Build/Extractor Cleanliness, Default-OFF Flag)**:
  - `tools/extractor/src/main.cpp`: skip `gdt_edge_mirror` tasks unless `--enable-edge-mirrors` is passed (keeps retail cache smaller; keep manifest entries compatible).
  - `scripts/stage/r32/r32_fix_levels_zero_flicker.py` & `scripts/stage/r33/r33_polish_edge_seams.py`: skip skirt rebuild unless `SHARK_ENABLE_EDGE_MIRRORS=1`.

## 5. Risks & Edge Cases
- **Terrain overhang outside `PlayerBounds_Orig`**: Once EdgeMirrors are hidden, if any map's `SM_<Map>_Terrain` ends closer than `OrigD95M` (7.4–13.0 m) beyond `pb_world_xy`, the raw terrain edge could peek through at `d_m = 0`. **Mitigation**: measure actual `Terrain` vs `pb_world_xy` margin per map during verification and tighten `OrigWallM` (or widen `D_outer` to 3–4 m) for any map with tight overhang.
- **Small maps (`L_CrackCanyon`, `L_RhodosTemple`, `L_TahitiIsland`, ~40 m narrow axis)**: A fixed 20 m band would murk the entire map. The adaptive `D_inner = clamp(0.65 * minHalfM, 12, 22)` preserves a clear central arena (~14–16 m wide even on the narrowest axis).
- **`L_CaribicReef` `FogTurbidity = 1.9255`**: Writing raw `OrigWallM` into `FogEndM` without multiplying by `FogTurbidity` would make `CaribicReef` nearly 2× denser than intended; multiplying by `max(FogTurbidity, 0.2f)` keeps effective fog wall exact.
- **Above-water camera & `M_WaterSurface_Faithful`**: Updating `DevSFMid.FogEndM` together with `DevPPMid`/`DevScatMid` prevents a bright water-ceiling silhouette from revealing the map cutoff underwater; skipping clamp when camera is in air prevents darkening surface vistas.
- **F8 Dev Studio & `ModMID` interaction**: Reading `DevVals[13]` without mutating it preserves F8 slider UX in the interior; clamping all PP blendables (`DevPPMid` AND `ModMID`) in `PostActorTick` prevents `fog_density_scale=0.25` from bypassing murk.

## 6. Verification Plan
1. Compile `SharkRuntimeHydrator` plugin (`Build.bat` / UBT) against the staged UE 5.8 project and verify zero warnings/errors.
2. Boot `L_MainMenu` → confirm menus, title card, backgrounds, and UI are 100% unchanged and controller logs skip.
3. Test small (`L_RhodosTemple`, `L_CrackCanyon`), high-turbidity (`L_CaribicReef`), high-clarity (`L_MontereyReef`), and large (`L_FloridaPlatform`, `L_Mystery`) maps:
   - Confirm `Cand75EdgeMirror` actors are hidden by default and restored only with `-EnableEdgeMirrors` / `shark.EdgeMirror 1`.
   - Swim from center → `PlayerBounds_Orig` → center: verify clear interior, smooth pop-free murk ramp, and zero visible terrain cutoff/void at every compass heading and pitch.
   - Verify un-bypassability: set Settings `GfxWaterBri=2.0`, set F8 `FogEndM=50.0`, toggle F8 DevAction #6 (`HideBorders`), switch Original vs Enhanced mode, and launch with `?fogm=0?fogk=0.25` — boundary murk must remain opaque and edge must remain invisible.
