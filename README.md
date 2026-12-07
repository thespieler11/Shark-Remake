# Shark! Remake — Clean-Room UE 5.8 Recompiler

<a href="https://recomplauncher.com"><picture><source media="(prefers-color-scheme: dark)" srcset="https://recomplauncher.com/assets/press/launcher/badge-light.svg"><img alt="Get it on RecompLauncher" src="https://recomplauncher.com/assets/press/launcher/badge-dark.svg" height="48"></picture></a>

A public, clean-room **Unreal Engine 5.8** remaster & automated recompiler for the classic 2001 underwater hunting game ***Shark! Hunting the Great White*** (SCS Software / ValuSoft).

- **Display Title**: `Shark! Remake`
- **GitHub Repository Slug**: `Shark-Remake` (Public)

> **Clean-Room Legal Notice**
> This repository contains **ZERO** copyrighted retail assets, textures, 3D models, audio files, `.uasset`/`.umap` binaries, `.pak` archives, mission text, or compiled executables from the 2001 game.
> You **must own a legitimate retail copy of *Shark! Hunting the Great White* (2001)** to build and play this remaster. The build pipeline reads your local 2001 installation directory, converts its Prism3D assets into Unreal Engine 5.8, generates all gameplay Blueprints, shaders, levels, and procedural Animation Blueprints from source, and cooks a standalone Windows 64-bit Shipping build.

---

## Features

- **16 Classic Levels + Sunken City** rebuilt in Unreal Engine 5.8 (DirectX 12 SM6, 4K & Ultrawide 21:9/32:9 support).
- **AAA Ocean & Underwater Rendering**:
  - Above-water multi-scale capillary ocean surface with GGX sun specular, wave-crest subsurface scattering, and contact foam.
  - Underwater Snell's window ceiling with RGB chromatic dispersion, volumetric Voronoi sun shafts, band-limited zero-flicker seabed caustics, physical depth darkening, and deterministic Cascaded Shadow Maps.
- **9 Shark Species with Procedural 10-Bone Spine Swimming (`ABP_Spine54_*`)**:
  - Lemon, Blue, Oceanic Whitetip, Mako, Bull, Great Hammerhead, Tiger, Great White, and Megalodon.
  - Travelling sinusoidal tail waves, head-led steering, banking turns, ambush-only jaws grab attacks with interactive knife/spear counter-escape, and whale avoidance.
- **Native Frosted Ocean-Glass UI & Instant Screenshots**:
  - Three tuned difficulty levels (**Easy**, **Medium**, **Hard**).
  - Native frosted ocean-glass **Customize Sharks** selector inside Random Mission (global Min/Max + per-species ON/OFF & exact quantity).
  - Optional **Developer Settings (`F8`)** toggle in `Settings -> Performance` (disabled by default) allowing players to tune and save their own custom per-map presets while defaults preserve the author-tuned map presets.
  - Standalone **`F12`** instant screenshot hotkey (menus & gameplay) saving full-resolution PNGs directly to `%LOCALAPPDATA%\SharkRemake\Saved\Screenshots\Windows\`.
  - Full **Keyboard + Mouse** and **Xbox Controller** support across all menus, Equipment Select, and underwater gameplay.
- **100% Python-Generated Blueprints (Zero C++ Game Module)**:
  - All gameplay systems (`BP_SharkGameMode`, `BP_Diver`, `BP_Shark`, `BP_Spear`, `BP_ResupplyBoat`, `BP_Fish`, `BP_Critter`, `BP_SharkHUD`) are generated cleanly from readable Python DSL scripts (`scripts/core_build/s2_test.py`).
- **Built-In Mod Support**: Drop JSON mods in `project/Mods/<YourMod>/` and validate offline with `python scripts/core_build/mod_validate.py`. See [docs/MODDING.md](docs/MODDING.md).

---

## Effortless Play — Paste `Shark!.iso` -> Play! (Zero UE5 / Zero Python)

Want to play immediately **without installing Unreal Engine 5.8 or Python**? Download **`Shark-Remake-v1.0.2-Windows-x64.zip`** (~379 MB — contains ZERO copyrighted 2001 retail assets) from [**GitHub Releases**](https://github.com/thespieler11/Shark-Remake/releases):

### Option A — Standalone Portable (Paste `Shark!.iso` -> Double-Click `Setup_and_Play.bat`)
1. Extract **`Shark-Remake-v1.0.2-Windows-x64.zip`** anywhere on your PC.
2. Paste your legally owned 2001 **`Shark!.iso`** / **`Shark!.ISO`** CD image (or `shark_base.zipfs` / `.zip` / install folder) right into the extracted folder — **or drag-and-drop it onto `Setup_and_Play.bat`**!
3. Double-click **`Setup_and_Play.bat`** (if nothing is pasted yet, it opens a native Windows file picker). First-time setup runs our native C++20 `shark_extract.exe` (~10 seconds, zero Python) and launches `SharkRemake.exe` immediately! Every launch after that starts instantly.

### Option B — [RecompLauncher](https://recomplauncher.com) One-Click Easy Setup
1. Add **`Shark-Remake-v1.0.2-Windows-x64.zip`** in RecompLauncher.
2. Point Easy Setup at your 2001 **`Shark!.ISO`** (`143.2 MB`, CRC32 `108c75eb`), `shark_base.zipfs` (`107.7 MB`, CRC32 `1df904cf`), `.zip`, or 2001 install folder.
3. Click **Play**! Saves, logs, and `F12` instant screenshots stay cleanly inside `{data}\Saved\`.

> See [`THIRD_PARTY_LICENSES.md`](THIRD_PARTY_LICENSES.md) for open-licensed coral/sky attributions.

---

## Building From Source (UE 5.8 + Python)

### Prerequisites

1. **Windows 10 or 11 (64-bit)** with a DirectX 12 GPU.
2. **Unreal Engine 5.8** installed via Epic Games Launcher (default: `C:\Program Files\Epic Games\UE_5.8`).
3. **Python 3.10+** on `PATH` with `numpy` and `Pillow` installed:
   ```powershell
   pip install numpy pillow
   ```
4. **Legally owned retail installation** of *Shark! Hunting the Great White* (2001), containing `shark_base.zipfs` / `base.scs` (or unpacked `maps/`, `models/`, `textures/`, `sound/`, `scripts/` folders).

---

## Quick Start (One-Command Build)

Clone **`Shark-Remake`** and run `build_from_original.ps1` pointing to your legally owned 2001 game folder and UE 5.8 installation:

```powershell
git clone https://github.com/thespieler11/Shark-Remake.git
cd Shark-Remake

.\build_from_original.ps1 `
    -OriginalGameDir "C:\Games\Shark2001" `
    -UE5Dir "C:\Program Files\Epic Games\UE_5.8"
```

### Optional Flags

| Parameter | Description |
|---|---|
| `-OriginalGameDir <path>` | **(Required)** Path to your 2001 retail install folder (containing `base.scs` or unpacked Prism3D directories). |
| `-UE5Dir <path>` | Path to Unreal Engine 5.8 root (auto-detects `C:\Program Files\Epic Games\UE_5.8` if omitted). |
| `-WorkDir <path>` | Working directory for intermediate extracted assets & UE project (default: `.\build`). |
| `-OutputDir <path>` | Destination folder for the cooked Windows Shipping build (default: `.\Packaged`). |
| `-SkipExtract` | Skip Stage 0 extraction if `build\extracted_fs` & `build\ue5_export` already exist. |
| `-SkipCook` | Build & verify all UE5 assets, levels, and Blueprints without running the Shipping `RunUAT` cook. |
| `-DryRun` | Validate inputs, tools, and stage plan without modifying files or launching UE5. |

When finished, launch your newly compiled game from:
```
Packaged\Windows\SharkRemake.exe
```

---

## Controls

### Keyboard & Mouse
| Action | Key |
|---|---|
| Swim Forward / Back / Strafe | `W` `A` `S` `D` |
| Ascend / Descend | `Space` / `C` (or `Ctrl`) |
| Sprint Fins | `Shift` |
| Fire Weapon / Counter-Escape Grab | `Left Mouse Button` (auto-reloads between shots) |
| Aim Zoom / Knife Counter-Escape Grab | `Right Mouse Button` |
| Use Equipped Tool / Bait | `B` |
| Toggle Dive Flashlight | `F` (rebindable in Controls) |
| Show Mission Objectives (Career) | `F1` |
| Save Instant Screenshot | `F12` (PNG saved to `%LOCALAPPDATA%\SharkRemake\Saved\Screenshots\Windows\`) |
| Resupply at Boat | Swim near the boat hull (Air, Ammo & Tools — never heals HP) |
| Toggle Fullscreen | `F11` or `Alt+Enter` |
| Pause / Menu | `Esc` or `P` |
| Developer Settings (Optional) | Enable under `Settings -> Performance`, then press `F8` in-game (`F9` save preset / `Backspace` reset) |

### Xbox Controller
| Action | Button |
|---|---|
| Move / Look | `Left Stick` / `Right Stick` |
| Ascend / Descend | `A` / `B` (or `LB` / `RB`) |
| Sprint Fins | `Left Stick Click (LS)` |
| Fire Weapon / Counter-Escape | `RT` |
| Aim Zoom | `LT` |
| Switch Diving Knife / Counter-Escape | `Y` |
| Use Equipped Tool / Bait | `X` |
| Toggle Dive Flashlight | `Right Stick Click (RS)` |
| Show Mission Objectives (Career) | `View` |
| Menu Navigation / Confirm / Back | `D-Pad` or `Left Stick` / `A` / `B` |

---

## Repository Structure

```
├── build_from_original.ps1     # 1-command clean-room recompiler pipeline
├── package_desktop_zip.ps1     # Portable Windows release ZIP packager
├── verify_cleanroom.py         # Automated legal/clean-room & hygiene auditor
├── README_PLAY.txt             # Concise player quick-start bundled with release builds
├── project/
│   ├── SharkRemake.uproject    # Clean UE 5.8 project descriptor (no C++, no DLSS bloat)
│   └── Config/*.ini            # Deterministic DX12/SM6 rendering, input & scalability configs
├── tools/
│   ├── paths.py                # Dynamic environment-driven path resolver (zero hardcoded user paths)
│   ├── run_ue_script.py        # Headless UE 5.8 Python script runner
│   ├── prism3d/                # Clean-room .scs, .pmd, .gdt parsers & glTF 2.0 exporter
│   └── generators/             # Clean-room procedural textures (denticles, bubbles, frosted ocean-glass UI)
├── scripts/
│   ├── ue5/                    # Base glTF & material importers
│   ├── levels/                 # Batch level, water, storm & vegetation builders + numeric presets
│   ├── core_build/             # Blueprint DSL, s2_test.py gameplay generator & mod system
│   └── stage/                  # Remaster polish passes (water, shaders, level seams, wildlife, 9x ABPs & UI)
└── docs/
    ├── ARCHITECTURE.md         # Technical breakdown of the Prism3D -> UE 5.8 pipeline
    └── MODDING.md              # JSON modding reference
```

---

## Verifying Clean-Room Compliance

Before committing or pushing any changes, run:

```powershell
python verify_cleanroom.py
```

It verifies:
- `0` copyrighted retail formats (`.scs`, `.pmd`, `.gdt`, `.uasset`, `.umap`, `.pak`, `.ucas`, `.utoc`, `.exe`, `.dll`, media binaries)
- `0` hardcoded local developer home paths or personal directories
- `0` embedded secrets/tokens or verbatim 2001 mission text strings
- `0` Python syntax errors across the entire repository

---

## License & Legal Disclaimer

All original source code, build scripts, shaders, procedural generators, and documentation in this repository are licensed under the [MIT License](LICENSE).

*Shark! Hunting the Great White* and its original 2001 game assets are the intellectual property of their respective copyright holders (SCS Software / ValuSoft). This project is an independent, non-commercial clean-room fan remaster tool and is not affiliated with or endorsed by the original publisher or developer.
