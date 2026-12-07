"""Clean-room parametrized Blueprint builder & verifier for SharkRemake UE 5.8.

Executes scripts/core_build/s2_test.py against the active SHARK_PROJECT_DIR,
compiles and verifies every gameplay Blueprint (asserting TOTAL_ERRORS=0),
and saves all Blueprint assets cleanly.
"""
from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path

import unreal

REPO_ROOT = Path(os.environ.get("SHARK_REPO_ROOT", Path(__file__).resolve().parents[2])).resolve()
CB_DIR = REPO_ROOT / "scripts" / "core_build"
LOGS_DIR = Path(os.environ.get("SHARK_WORK_DIR", REPO_ROOT / "build")).resolve() / "logs"
LOGS_DIR.mkdir(parents=True, exist_ok=True)
OUT_LOG = LOGS_DIR / "build_blueprints.txt"

pd = unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()).replace("\\", "/")
R = [f"project_dir={pd}"]

sys.path.insert(0, str(REPO_ROOT / "tools"))
sys.path.insert(0, str(CB_DIR))

s2_path = CB_DIR / "s2_test.py"
try:
    exec(compile(s2_path.read_text(encoding="utf-8"), str(s2_path), "exec"), {"__name__": "s2_cleanroom"})
    R.append("s2_test: OK")
except BaseException:
    R.append("s2_test: EXCEPTION\n" + traceback.format_exc())

BLUEPRINTS = (
    "BP_Shark",
    "BP_SharkGameMode",
    "BP_SharkHUD",
    "BP_Diver",
    "BP_Spear",
    "BP_ResupplyBoat",
    "BP_SharkSave",
    "BP_CareerSave",
    "BP_ControlsSave",
    "BP_DevTuneSave",
    "BP_BugReportSave",
    "BP_Fish",
    "BP_FishSchool",
    "BP_Critter",
    "BP_Blood",
    "BP_CareerArea",
)

tot = 0
try:
    from dsl import errors

    BPD = "/Game/Shark/Core/Blueprints"
    for name in BLUEPRINTS:
        asset_path = f"{BPD}/{name}"
        bp = unreal.load_asset(asset_path)
        if bp is None:
            R.append(f"MISSING {asset_path}")
            tot += 1
            continue
        unreal.BlueprintEditorLibrary.compile_blueprint(bp)
        errs = errors(bp)
        R.append(f"compile {name} errors={errs}")
        try:
            tot += len(errs) if hasattr(errs, "__len__") else int(errs)
        except Exception:
            tot += 1

    if tot == 0:
        for name in BLUEPRINTS:
            unreal.EditorAssetLibrary.save_asset(f"{BPD}/{name}", only_if_is_dirty=False)
        R.append("saved all gameplay BPs")
    R.append(f"TOTAL_ERRORS={tot}")
except BaseException:
    R.append("compile: EXCEPTION\n" + traceback.format_exc())
    tot += 1

OUT_LOG.write_text("\n".join(R), encoding="utf-8")
unreal.log(f"[build_blueprints] TOTAL_ERRORS={tot} -> {OUT_LOG}")
if tot != 0:
    raise SystemExit(1)
