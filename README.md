# Shark! Remake

<a href="https://recomplauncher.com"><picture><source media="(prefers-color-scheme: dark)" srcset="https://recomplauncher.com/assets/press/launcher/badge-light.svg"><img alt="Get it on RecompLauncher" src="https://recomplauncher.com/assets/press/launcher/badge-dark.svg" height="48"></picture></a>

A clean-room **Unreal Engine 5.8** remake of the classic 2001 underwater hunting game ***Shark! Hunting the Great White*** (SCS Software / ValuSoft).

> **Clean-Room Legal Notice**
> This repository and its release builds contain **ZERO** copyrighted retail assets (no textures, 3D models, audio files, or mission data from the 2001 game).
> You **must own a legitimate retail copy of *Shark! Hunting the Great White* (2001)** to play. On first launch, the built-in extractor reads your local 2001 disc image or install folder and unpacks your assets locally on your PC.

---

## How to Play (No Unreal Engine or Python Required)

### What You Need
1. **Windows 10 or 11 (64-bit)** with a DirectX 12 GPU.
2. **The latest Windows Release ZIP** (`Shark-Remake-v1.0.12-Windows-x64.zip`, ~379 MB) from [**GitHub Releases**](https://github.com/thespieler11/Shark-Remake/releases) — *or install directly via [RecompLauncher](https://recomplauncher.com)*.
3. **Your legally owned 2001 copy** of *Shark! Hunting the Great White* (`Shark!.iso`, `shark_base.zipfs`, `.zip`, or 2001 install folder).

**You do NOT need to install Unreal Engine, Python, or any developer tools to play.** Everything needed is self-contained in the Release ZIP.

### Option A — [RecompLauncher](https://recomplauncher.com) (One-Click Easy Setup)
1. Open **Shark! Remake** in RecompLauncher (or add **`Shark-Remake-v1.0.12-Windows-x64.zip`**).
2. Point Easy Setup at your 2001 **`Shark!.iso`**, `shark_base.zipfs`, `.zip`, or 2001 install folder.
3. Click **Play**! Saves, logs, and `F3` screenshots stay cleanly inside `{data}\Saved\`.

### Option B — Standalone Portable (Paste `Shark!.iso` -> Play!)
1. Extract **`Shark-Remake-v1.0.12-Windows-x64.zip`** anywhere on your PC.
2. Paste your 2001 **`Shark!.iso`** (or `shark_base.zipfs` / `.zip` / install folder) right into the extracted folder — **or drag-and-drop it onto `Setup_and_Play.bat`**.
3. Double-click **`Setup_and_Play.bat`** (if nothing is pasted yet, it opens a Windows file picker). First-time setup unpacks your local 2001 assets via the bundled `shark_extract.exe` and launches `SharkRemake.exe` automatically. Every launch after that starts immediately.

> See [`THIRD_PARTY_LICENSES.md`](THIRD_PARTY_LICENSES.md) for open-licensed coral and sky attributions.

---

## Features

- **All 16 Classic Dive Locations** rebuilt in Unreal Engine 5.8 with full 4K and Ultrawide (21:9 / 32:9) support.
- **Enhanced & Original Visual Modes**:
  - Modern underwater lighting, volumetric sun shafts, seabed caustics, Snell's window surface refractions, dynamic ocean waves, dense underwater vegetation, and optional diver goggles view.
  - Switch between **Enhanced** and **Original** styles anytime in Settings.
- **Authentic Career & Random Mission Modes**:
  - Full 8-mission Career campaign with hidden secrets, equipment unlocks, and Sharkopaedia.
  - Three difficulty levels (**Easy**, **Medium**, **Hard**).
  - **Customize Sharks** menu inside Random Mission to set Min/Max shark counts, toggle individual species on/off, or pin exact counts (saved across sessions).
- **Modernized Shark Behavior & Animation**:
  - Smooth procedural swimming, banking turns, ambush grab attacks with interactive spear/knife counter-escape, and living reef wildlife.
- **Retro-Style Achievements & RecompAchievements Support**:
  - 16 built-in achievements (360 pts) covering all 8 Career missions, all 6 hidden level secrets, and 2 mastery goals, with classic slide-in popups and local persistence (`Saved\SaveGames\SharkAchievements.json`).
  - Native **RecompLauncher** (`RecompAchievements` SPEC v1) pipe integration with rich presence and official event list at [`docs/recomp_achievements.json`](docs/recomp_achievements.json).
- **Full Input & Utility Support**:
  - Complete **Keyboard + Mouse** and **Xbox Controller** support across all menus, Equipment Select, and underwater gameplay.
  - Instant **`F3`** screenshot hotkey (works in menus and underwater) saving full-resolution PNGs to `Saved\Screenshots\Windows\`.
  - Optional **Developer Settings (`F8`)** toggle under `Settings -> Performance` (off by default) for players who want to fine-tune water/lighting presets or stage shark photos.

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
| Save Instant Screenshot | `F3` (PNG saved to `Saved\Screenshots\Windows\`) |
| Resupply at Boat | Swim near the boat hull (Air, Ammo & Tools — does not heal HP) |
| Toggle Fullscreen | `F11` or `Alt+Enter` |
| Pause / Menu | `Esc` or `P` |
| Developer Settings (Optional) | Enable under `Settings -> Performance`, then press `F8` in-game (`F9` save / `Backspace` reset) |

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

## For Developers (Optional — Not Needed to Play)

<details>
<summary>Click to expand: Rebuilding the remake from source code (only if modifying the project)</summary>

Players do **not** need anything in this section — just download the pre-built Release ZIP above.

### Developer Build Requirements
1. **Windows 10 or 11 (64-bit)** with a DirectX 12 GPU.
2. **Unreal Engine 5.8** installed via Epic Games Launcher (default: `C:\Program Files\Epic Games\UE_5.8`).
3. **Python 3.10+** on `PATH` with `numpy` and `Pillow` (`pip install numpy pillow`).
4. **Legally owned retail installation** of *Shark! Hunting the Great White* (2001).

### One-Command Source Build
```powershell
git clone https://github.com/thespieler11/Shark-Remake.git
cd Shark-Remake

.\build_from_original.ps1 `
    -OriginalGameDir "C:\Games\Shark2001" `
    -UE5Dir "C:\Program Files\Epic Games\UE_5.8"
```

| Parameter | Description |
|---|---|
| `-OriginalGameDir <path>` | **(Required)** Path to your 2001 retail install folder (containing `shark_base.zipfs` / `base.scs` or unpacked directories). |
| `-UE5Dir <path>` | Path to Unreal Engine 5.8 root (auto-detects `C:\Program Files\Epic Games\UE_5.8` if omitted). |
| `-WorkDir <path>` | Working directory for intermediate extracted assets & UE project (default: `.\build`). |
| `-OutputDir <path>` | Destination folder for the cooked Windows Shipping build (default: `.\Packaged`). |
| `-SkipExtract` | Skip Stage 0 extraction if `build\extracted_fs` & `build\ue5_export` already exist. |
| `-SkipCook` | Build & verify all UE5 assets, levels, and Blueprints without running the Shipping `RunUAT` cook. |
| `-DryRun` | Validate inputs, tools, and stage plan without modifying files or launching UE5. |

### Repository Structure
```
├── build_from_original.ps1     # Clean-room source build pipeline
├── package_desktop_zip.ps1     # Portable Windows release ZIP packager
├── verify_cleanroom.py         # Automated legal/clean-room & hygiene auditor
├── README_PLAY.txt             # Player quick-start bundled with release builds
├── project/                    # Clean UE 5.8 project & runtime C++ asset hydrator
├── tools/                      # Clean-room Prism3D parsers, native extractor & generators
├── scripts/                    # Level builders, Blueprint DSL & remake polish passes
└── docs/                       # Architecture & JSON modding reference
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [docs/MODDING.md](docs/MODDING.md) for developer details.

### Verifying Clean-Room Compliance
```powershell
python verify_cleanroom.py
```

</details>

---

## License & Legal Disclaimer

All original source code, build scripts, shaders, procedural generators, and documentation in this repository are licensed under the [MIT License](LICENSE).

*Shark! Hunting the Great White* and its original 2001 game assets are the intellectual property of their respective copyright holders (SCS Software / ValuSoft). This project is an independent, non-commercial clean-room fan remake and is not affiliated with or endorsed by the original publisher or developer.
