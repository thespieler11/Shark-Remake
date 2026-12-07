# Third-Party Licenses & Attributions — Shark! Remake

This clean-room Unreal Engine 5.8 runtime release contains **ZERO** copyrighted
game assets from *Shark! Hunting the Great White* (2001). All 2001 retail
textures, 3D meshes, audio, and mission text are extracted locally at setup time
from the player's own legally owned retail copy (`shark_base.zipfs`).

The following third-party open-licensed assets and components are included in
the clean-room runtime shell:

---

## 1. Soft Coral Set (CC-BY-4.0)
- **Title**: Soft Coral Set
- **Author**: Kanna-Nakajima (https://sketchfab.com/Kanna-nakajima)
- **Source**: https://sketchfab.com/3d-models/soft-coral-set-256355f15fcb4095af17b75ae572bff0
- **License**: Creative Commons Attribution 4.0 International (CC-BY-4.0)
  https://creativecommons.org/licenses/by/4.0/
- **Modifications**: Converted for Unreal Engine 5.8 underwater material rendering
  and instanced reef placement (`Content/Shark/ThirdParty/SoftCoral/`).

---

## 2. Public Domain / CC0 Sky & Atmospheric Reference Textures
- Enhanced sky domes (`Content/Shark/Test29/Fidelity/Enh/`) utilize CC0 / NASA
  public-domain astronomical and atmospheric imagery.

---

## 3. Unreal Engine 5.8 Runtime
- Built with Unreal Engine 5.8 (Epic Games, Inc.). See `NOTICES.txt` in the
  release directory for Unreal Engine third-party library notices.

---

## 4. Clean-Room Project Code & Procedural Assets (MIT License)
- All original Shark! Remake C++ plugin code (`SharkRuntimeHydrator`), native
  extractor (`shark_extract.exe`), Python Blueprint/shader/level generators,
  procedural underwater shaders, 16-bone `ABP_Spine54_*` Animation Blueprints,
  and frosted ocean-glass UI art (`T_R32_*`) are licensed under the MIT License.
