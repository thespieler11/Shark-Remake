# Architecture: Clean-Room 2001 Prism3D -> Unreal Engine 5.8 Recompiler

This document explains how `build_from_original.ps1` transforms a user's legally owned retail installation of ***Shark! Hunting the Great White* (2001)** into a standalone Unreal Engine 5.8 Windows Shipping remaster without redistributing a single copyrighted retail asset.

## Pipeline Overview

```
User's 2001 Retail Folder (-OriginalGameDir)
   │  (base.scs / maps / models / textures / sound / scripts)
   ▼
Stage 0 — Clean-Room Extraction & Conversion (Pure Python, offline)
   ├── tools/prism3d/scs_extract.py       -> build/extracted_fs/
   ├── tools/prism3d/export_ue5.py        -> build/ue5_export/ (*.glb + L_*_Layout.json)
   ├── tools/prism3d/game_data_extract.py -> build/src/ (DT_SharkSpecies, career, merged levels_cfg, ui.def)
   └── tools/generators/gen_procedural_assets.py -> build/procedural/ (denticle normals, bubbles, frosted glass UI)
   ▼
Stage 1 — UE 5.8 Project Initialization & Base Import (Headless UE 5.8)
   ├── Copies project/SharkRemake.uproject + project/Config/*.ini -> build/SharkRemake/
   ├── scripts/ue5/import_assets.py       -> Imports glTF meshes, textures, base materials
   ├── scripts/levels/level_build.py      -> Builds shared water/storm assets + all 16 levels
   └── scripts/levels/veg_build.py        -> Builds instanced vegetation HISMs
   ▼
Stage 2 — Gameplay Blueprints & Remaster Polish (Headless UE 5.8)
   ├── scripts/core_build/s2_test.py (+ dsl.py, divelight*, mod_registry*) -> Generates all Gameplay BPs
   ├── scripts/core_build/s5_gm.py, fix_mapui_gm.py, mods_post.py          -> Level GameModes & Mod propagation
   ├── scripts/stage/apply_cand75_*.py & finish_bangsticks_and_pp.py       -> Ocean surface, boats, shark PBR, weapons
   └── scripts/stage/r32/* & scripts/stage/r33/*                           -> Zero-flicker GFX, level/border seams,
                                                                              wildlife/goggles, frosted UI & 9x ABPs
   ▼
Stage 3 — Windows 64-bit Shipping Cook & Package (RunUAT.bat)
   ├── Disables editor-only PythonScriptPlugin in build/SharkRemake/SharkRemake.uproject
   ├── Runs RunUAT.bat BuildCookRun (Win64, Shipping, IoStore, Compressed, NoDebugInfo)
   └── Outputs standalone Packaged/Windows/SharkRemake.exe + README_PLAY.txt
```

## Key Design Decisions

1. **Zero C++ Game Module**: All gameplay logic lives in Python Blueprint generators (`scripts/core_build/s2_test.py` built over `dsl.py` and UE 5.8's `BlueprintGraphEditor` Python API). No Visual Studio C++ toolchain is required to rebuild!
2. **Coordinate System Conversion**: Prism3D (2001) uses right-handed Y-up centimetres. `export_ue5.py` writes spec-correct glTF 2.0 (right-handed Y-up metres) so UE 5.8's Interchange glTF importer converts once to left-handed Z-up centimetres at 1:1 true scale.
3. **Morph-Target & 10-Bone Procedural Spine Rigging**: Base 2001 vertex-keyframed `.pmd` meshes export as single-root skinned glTF meshes with morph targets, and the remaster stage upgrades all 9 shark species with procedural 10-bone spine Animation Blueprints (`ABP_Spine54_*`).
4. **Deterministic Zero-Flicker Rendering**: `DefaultEngine.ini` and `DefaultScalability.ini` lock DX12 SM6 with deterministic Cascaded Shadow Maps (`r.Shadow.Virtual.Enable=0`, `r.ContactShadows=0`, `r.DistanceFieldShadowing=0`), Lumen disabled (`r.DynamicGlobalIlluminationMethod=0`, `r.ReflectionMethod=0`), and `r.DefaultBackBufferPixelFormat=0` for rock-solid 4K borderless/fullscreen stability.
5. **Strict Clean-Room Isolation**: Every path is resolved dynamically via `tools/paths.py` and environment variables (`SHARK_REPO_ROOT`, `SHARK_WORK_DIR`, `SHARK_PROJECT_DIR`, `SHARK_ORIG_DIR`). `verify_cleanroom.py` enforces zero retail files, zero UE binary assets, zero hardcoded developer paths, and zero copyrighted 2001 strings in Git.
