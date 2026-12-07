# Modding Shark! Hunting the Great White (UE 5.8 remake)

> **Legal.** The original game assets (models, textures, sounds, maps, texts) are **not redistributable**.
> They stay inside this project and are used here only for private play. A mod may *reference*
> built-in assets by path, but it must never contain copies of original files. Do not upload or share
> the project, the original install, or any mod that bundles original content. Only share your own
> JSON files and your own new art.

## How it works

At build time, `core_build/s2_test.py` loads the registry in `core_build/mod_registry.py`.
The registry:

1. reads the built-in definitions (exported each build to `core_build/registry/builtin/*.json` in the same format mods use),
2. scans `SharkRemake/Mods/<ModName>/mod.json`,
3. validates every mod, and
4. merges the valid ones into the game tables: the Random Mission list, the equipment screen, the Sharkopaedia, the weapon list and the shark pool.

A mod with any error is **skipped as a whole**. The error is logged with its file and entry, for example
`BadMod/weapons.json[0]: base weapon "weapon99_laser" unknown (built-in: ...)`. You can find it in:

* `SharkRemake/Saved/Logs/ModRegistry.log`
* the `MODS` lines in `core_build/s2.txt`
* the output of `python core_build/mod_validate.py [ModsDir]`, which checks mods without the editor

Folders that start with `_` or `.`, and mods with `"enabled": false`, are ignored.

The merge happens at **build time**. After you add, remove or change a mod, rebuild:

```
core_build/build_fix36_37.ps1
```

This runs gm_snap save, s2_test, gm_snap restore, s5_gm, fix_mapui_gm, mods_post and veg_build. Run only one Unreal editor at a time.

Built-in indices never change. Mod weapons, gear, sharks and missions are always added **after** the originals, so the gameplay numbers and save records of the original content stay the same.

## Folder layout

```
SharkRemake/Mods/MyMod/
  mod.json          required
  weapons.json      optional, a JSON array
  equipment.json    optional (tanks, suits, fins)
  sharks.json       optional
  levels.json       optional (Random Mission entries on an existing map)
  missions.json     optional (same schema as levels.json, also listed in Random Mission)
  vegetation.json   optional (per-level vegetation scatter rules)
```

`mod.json`:

```json
{ "schema": 1, "id": "mymod", "name": "My Mod", "version": "1.0.0", "author": "me",
  "load_order": 100, "enabled": true,
  "files": { "weapons": "weapons.json" },
  "content_plugin": "" }
```

* `id`: lower case, `[a-z][a-z0-9_]{1,31}`, unique. Each entry id is namespaced as `<modid>.<entryid>`.
* `files`: optional. Use it only to rename a type's file. The default file name is `<type>.json`.
* `load_order`: lower loads first, so it is listed earlier. It doesn't matter for cross-references.

## Content types

**weapons.json**: a variant of a built-in weapon (`weapon00_co2stick` … `weapon08_pneuspear2`).

```json
[{ "id": "bandspear_lr", "base": "weapon04_bandspear2", "name": "Long Reach Band Speargun",
   "short_name": "Long Reach Gun", "icon": "bandspear2", "desc": "…",
   "stats": { "RangeCm": 5200, "ProjectileSpeedCmS": 700, "Ammo": 5 } }]
```

Allowed stats: Ammo, RangeCm, ReloadTimeSec, FireCooldownSec, Ranged, ProjectileSpeedCmS, MuzzleOffsetCm, ImpactDamage, DotDamagePerSec, PoisonDurationSec, PoisonDelaySec, DepthAffectsDamage, DistanceFalloff, HitZoneMultipliers, LeavesDart, DisplayName, ShortName. Stats you leave out keep the base weapon's values. The build creates `/Game/Shark/Mods/<modid>/DA_W_mod_<modid>_<id>` as a data-only copy of the base data asset. The mesh, sounds and HUD icon are referenced from the base weapon, not copied. The weapon is shown on page 2 of the equipment WEAPONS tab. Click the active tab again to change page.

**equipment.json**: tanks, suits and fins.

```json
[{ "id": "fins_reefrunner", "category": "fins", "name": "Reef Runner Fins", "icon": "fins2",
   "o2_modif": -0.05, "speed_modif": 0.12, "desc": "…" }]
```

* `category`: `tank` | `suit` | `fins`.
* Tanks need `oxygen_seconds` (60..3600).
* `o2_modif` must be within -0.5..0.5 and `speed_modif` within -0.5..1.0 (fins up to x2 swim speed). They add up over the loadout, just like the originals.
* Oxygen is modelled as tank size, not drain rate: `O2Max = TankSeconds * (1 + sum of o2_modif)`, and the air still drains 1 per second. So "burns air 50% faster" means the air lasts 2/3 as long: `o2_modif` -0.333. Swim speed is `SwimSpeed * (1 + sum of speed_modif)`.
* Example: `Mods/UberFins` (Uber Fins: `speed_modif` 0.61 = 1.15 x 1.4, i.e. 40% faster than Hightech Fins; `o2_modif` -0.333).
* `icon`: any `T_icons_<name>` under `/Game/Shark/Core/UI/icons`.
* Each tab holds 18 items (2 pages).

**sharks.json**: a variant of a built-in shark data asset (`white_var`, `tiger_var`, `bull_var`, `mako_var`, …).

```json
[{ "id": "pale_tiger", "base": "tiger_var", "name": "Pale Tiger Shark", "latin": "…", "aggressivity": 3,
   "desc": "…", "stats": { "ScaleMin": 1.1, "ScaleMax": 1.25, "HitPointsMin": 160, "HitPointsMax": 190 } }]
```

Allowed stats: Species, Length/Weight/Score/Scale/Speed/HitPoints/BiteDamage Min/Max, PitchRateDegPerSec, YawRateDegPerSec, AttackDistanceCm, AvoidRadiusCm. The mesh, rig, animation and materials come from the base shark and are never copied or modified. The shark is added to the Sharkopaedia after the 8 originals, and to the shark pool that levels can use.

**levels.json / missions.json**: a Random Mission entry on an existing map.

```json
[{ "id": "caribic_storm", "base_level": "caribic_reef", "title": "Caribic Reef - After the Storm",
   "sharks": ["paletiger.pale_tiger", "bull_var"], "max_sharks": 2, "fog_density_scale": 1.8 }]
```

* `base_level`: one of the 16 built-in keys (`tahiti_island`, `hawaii_wreck`, `rock_gate`, `africa_reef`, `caribic_reef`, `monterey_reef`, `palau_reef`, `crack_canyon`, `ajanta_temple`, `australia_reef`, `california_beach`, `caribic_wreck`, `cuba_caves`, `florida_platform`, `mystery`, `rhodos_temple`).
* `sharks`: built-in DA names or mod shark ids (`<modid>.<id>`). An empty list keeps the level's sharks.
* `max_sharks`: 0 keeps the level default.
* `fog_density_scale`: 0.25..4. At runtime it scales FogRhoPerM and MurkPerM on a *dynamic instance* of the level's underwater post-process material. The fog material assets themselves are never edited. Shark materials keep the level's own fog value.

The entry is passed to the map as URL options (`?mod=…?sh=…?mxs=…?fogm=…?fogk=…`), so RETRY repeats the same variant. Hunt records are saved under the base level.

**vegetation.json**: overrides to `levels/vegetation_rules.json` for one built-in level.

```json
[{ "id": "lush_palau", "level": "palau_reef", "rules": { "dense": 2.5, "more_dense": 5.0, "include": ["coral", "anemone"] } }]
```

Rule keys: `dense`, `more_dense` (total multipliers, 1..8), `include`, `exclude`, `extra_meshes`, `radius_cm`, `max_dz_cm`, `max_slope_deg`, `min_depth_cm`, `keep_out_player_start_cm`, `keep_out_shark_spawn_cm`, `keep_out_boat_cm`, `scale`, `sink_cm`, `max_per_tier`. The matching props must be the level's own props (`/Game/Shark/Levels/<Map>/Props/…`). You can add more through `extra_meshes`, given as asset paths. Rebuild with `veg_build.py` afterwards.

## New art (meshes, textures, maps)

Put new art in a **content-only plugin per mod**: `SharkRemake/Plugins/Mods/<ModName>/<ModName>.uplugin`, with `"CanContainContent": true`. A Game Feature plugin also works when you need runtime activation. Then reference its assets by their `/<ModName>/…` paths, for example in `extra_meshes`, or with a new `base_level` path that starts with `/`. Package it as its own pak/IoStore chunk. Set `content_plugin` in `mod.json` to record the dependency. JSON keeps all the stats. Plugin content must be your own work.

## Examples (in `SharkRemake/Mods`)

| Mod | Type | What it shows |
|---|---|---|
| LongReachSpeargun | weapon | band speargun variant, page 2 of WEAPONS |
| ReefRunnerFins | gear | extra fins in the FINS tab |
| PaleTigerShark | shark | Sharkopaedia entry 9, used by the level variant |
| MurkyCaribic | level | Random Mission entry 17: Caribic Reef map, pale tigers + bulls, max 2, fog x1.8 |

`core_build/mod_tests/` has a broken fixture (`BadMod`) and a valid one (`GoodMod`) for `mod_validate.py`.

## Graphics > VEGETATION (fix37, first pass)

* `DEFAULT`: the original layout, with no extra actors shown.
* `DENSE`: 2x the level's own plants, corals and stones.
* `MORE DENSE`: 4x.

The setting is saved in the `SharkSave` slot (`GfxVeg`) and applied on every level load, and immediately when you change it.

`levels/veg_build.py` places the extra copies ahead of time:

* traced onto the seabed and sunk a few cm,
* within ±`max_dz_cm` of the source plant's depth and below `min_depth_cm`,
* slope-limited,
* outside the keep-out radius around player starts, shark spawns and the boat,
* with no collision, hidden by default, and tagged `Veg1` / `Veg2`.

Movement, texture work and smarter density come later. Stones get no collision in this first pass.
