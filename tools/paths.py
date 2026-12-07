"""Dynamic path resolver for the SharkRemake clean-room recompiler pipeline.

All build scripts resolve repository, working, project, and extracted asset paths
through environment variables set by build_from_original.ps1 (or derived relative
to this file). ZERO developer-specific absolute paths are hardcoded anywhere.
"""
from __future__ import annotations

import os
from pathlib import Path


def repo_root() -> Path:
    env = os.environ.get("SHARK_REPO_ROOT")
    if env:
        return Path(env).resolve()
    return Path(__file__).resolve().parent.parent


def work_dir() -> Path:
    env = os.environ.get("SHARK_WORK_DIR")
    if env:
        return Path(env).resolve()
    return (repo_root() / "build").resolve()


def project_dir() -> Path:
    env = os.environ.get("SHARK_PROJECT_DIR")
    if env:
        return Path(env).resolve()
    return (work_dir() / "SharkRemake").resolve()


def uproject_path() -> Path:
    return project_dir() / "SharkRemake.uproject"


def original_game_dir() -> Path | None:
    env = os.environ.get("SHARK_ORIG_DIR")
    return Path(env).resolve() if env else None


def extracted_fs_dir() -> Path:
    env = os.environ.get("SHARK_EXTRACTED_FS")
    if env:
        return Path(env).resolve()
    return (work_dir() / "extracted_fs").resolve()


def ue5_export_dir() -> Path:
    env = os.environ.get("SHARK_UE5_EXPORT")
    if env:
        return Path(env).resolve()
    return (work_dir() / "ue5_export").resolve()


def build_src_dir() -> Path:
    env = os.environ.get("SHARK_BUILD_SRC")
    if env:
        return Path(env).resolve()
    return (work_dir() / "src").resolve()


def procedural_dir() -> Path:
    env = os.environ.get("SHARK_PROCEDURAL_DIR")
    if env:
        return Path(env).resolve()
    return (work_dir() / "procedural").resolve()


def logs_dir() -> Path:
    d = work_dir() / "logs"
    d.mkdir(parents=True, exist_ok=True)
    return d


def scripts_dir() -> Path:
    return repo_root() / "scripts"


def core_build_dir() -> Path:
    return scripts_dir() / "core_build"


def levels_scripts_dir() -> Path:
    return scripts_dir() / "levels"


def stage_scripts_dir() -> Path:
    return scripts_dir() / "stage"


def levels_cfg_path() -> Path:
    """Return the runtime-merged levels_cfg.json (or fall back to clean-room presets)."""
    merged = build_src_dir() / "levels_cfg.json"
    if merged.is_file():
        return merged
    return levels_scripts_dir() / "levels_presets.json"


def as_posix(p: Path | str) -> str:
    return str(Path(p).resolve()).replace("\\", "/")
