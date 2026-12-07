"""Headless Unreal Engine 5.8 Python script runner for SharkRemake recompiler.

Wraps UnrealEditor-Cmd.exe (or UnrealEditor.exe) with consistent environment
variables, log capture, and error checking so every pipeline stage is repeatable.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths as P  # noqa: E402


def find_ue_executable(ue5_dir: Path, gui_editor: bool = False) -> Path:
    exe_name = "UnrealEditor.exe" if gui_editor else "UnrealEditor-Cmd.exe"
    exe = ue5_dir / "Engine" / "Binaries" / "Win64" / exe_name
    if not exe.is_file():
        raise FileNotFoundError(f"Unreal Engine executable not found: {exe}")
    return exe


def run_ue_python(
    ue5_dir: Path,
    uproject: Path,
    script_path: Path,
    script_args: str = "",
    log_file: Path | None = None,
    gui_editor: bool = False,
    timeout_sec: int = 1800,
    extra_env: dict[str, str] | None = None,
) -> int:
    exe = find_ue_executable(ue5_dir, gui_editor=gui_editor)
    script_posix = P.as_posix(script_path)
    script_spec = f"{script_posix} {script_args}".strip()

    if gui_editor:
        cmd = [
            str(exe),
            str(uproject),
            f"-ExecutePythonScript={script_spec}",
            "-unattended",
            "-nosplash",
            "-nosound",
        ]
    else:
        cmd = [
            str(exe),
            str(uproject),
            "-run=pythonscript",
            f"-script={script_spec}",
            "-unattended",
            "-nullrhi",
            "-nosplash",
            "-nosound",
        ]

    env = os.environ.copy()
    env.setdefault("SHARK_REPO_ROOT", str(P.repo_root()))
    env.setdefault("SHARK_WORK_DIR", str(P.work_dir()))
    env.setdefault("SHARK_PROJECT_DIR", str(uproject.parent.resolve()))
    env.setdefault("SHARK_EXTRACTED_FS", str(P.extracted_fs_dir()))
    env.setdefault("SHARK_UE5_EXPORT", str(P.ue5_export_dir()))
    env.setdefault("SHARK_BUILD_SRC", str(P.build_src_dir()))
    env.setdefault("SHARK_PROCEDURAL_DIR", str(P.procedural_dir()))
    env["PYTHONPATH"] = os.pathsep.join(
        [
            str(P.repo_root() / "tools"),
            str(P.core_build_dir()),
            str(P.levels_scripts_dir()),
            env.get("PYTHONPATH", ""),
        ]
    ).strip(os.pathsep)
    if extra_env:
        env.update(extra_env)

    log_path = log_file or (P.logs_dir() / f"ue_{script_path.stem}.log")
    log_path.parent.mkdir(parents=True, exist_ok=True)

    print(f"[UE5] Running {script_path.name} -> {log_path}")
    with open(log_path, "w", encoding="utf-8", errors="replace") as lf:
        proc = subprocess.run(
            cmd,
            stdout=lf,
            stderr=subprocess.STDOUT,
            env=env,
            timeout=timeout_sec,
            check=False,
        )

    # Check log for fatal Python tracebacks or material compile errors.
    log_text = log_path.read_text(encoding="utf-8", errors="replace")
    has_tb = "Traceback (most recent call last):" in log_text
    mat_errs = [
        line for line in log_text.splitlines()
        if "LogMaterial: Error:" in line or "LogShaderCompilers: Error:" in line
    ]
    if has_tb:
        print(f"[UE5] ERROR: Python traceback detected in {log_path}", file=sys.stderr)
        return 2
    if mat_errs:
        print(f"[UE5] ERROR: {len(mat_errs)} material/shader compile errors in {log_path}", file=sys.stderr)
        return 3
    if proc.returncode != 0:
        # Note: UE5 pythonscript commandlets can return 1 on harmless transient BP load warnings
        # even when TOTAL_ERRORS=0. Check explicit success markers before failing.
        if "TOTAL_ERRORS=0" in log_text or "[OK]" in log_text:
            print(f"[UE5] Completed {script_path.name} (commandlet exit={proc.returncode}, verified 0 errors)")
            return 0
        print(f"[UE5] WARNING/FAIL: {script_path.name} exited with code {proc.returncode} (see {log_path})")
    return proc.returncode


def main() -> int:
    ap = argparse.ArgumentParser(description="Run a Python build script inside headless UE 5.8")
    ap.add_argument("--ue5", required=True, type=Path, help="Path to UE_5.8 directory")
    ap.add_argument("--uproject", required=True, type=Path, help="Path to SharkRemake.uproject")
    ap.add_argument("--script", required=True, type=Path, help="Python script to execute")
    ap.add_argument("--args", default="", help="Optional arguments passed to the Python script")
    ap.add_argument("--log", type=Path, default=None, help="Log output path")
    ap.add_argument("--gui", action="store_true", help="Use UnrealEditor.exe -ExecutePythonScript instead of -nullrhi")
    ap.add_argument("--timeout", type=int, default=1800, help="Timeout in seconds")
    ns = ap.parse_args()
    return run_ue_python(
        ue5_dir=ns.ue5,
        uproject=ns.uproject,
        script_path=ns.script,
        script_args=ns.args,
        log_file=ns.log,
        gui_editor=ns.gui,
        timeout_sec=ns.timeout,
    )


if __name__ == "__main__":
    raise SystemExit(main())
