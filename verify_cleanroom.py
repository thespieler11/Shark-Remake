#!/usr/bin/env python3
"""Strict Clean-Room & Legal Compliance Auditor for SharkRemake GitHub Repository.

Verifies BOTH git-tracked files (when run inside a git repo) and the working tree
to prove:
  1. ZERO copyrighted 2001 retail files (.scs, .pmd, .pmg, .gdt, .shd, .def, .scr, .sav)
  2. ZERO Unreal Engine binary assets or packages (.uasset, .umap, .uexp, .ubulk, .pak, .ucas, .utoc)
  3. ZERO compiled executables, DLLs, archives, or media binaries (.exe, .dll, .png, .jpg, .tga, .wav, .ogg, .glb, .fbx, .zip)
  4. ZERO forbidden directories (Content/, Saved/, Intermediate/, DerivedDataCache/, Packaged/, build/)
  5. ZERO hardcoded local developer paths (e.g. C:\\Users\\<name>\\) or embedded tokens/secrets
  6. ZERO verbatim copyrighted 2001 retail mission briefing strings
  7. ZERO Python syntax errors across every .py file in the repository

Exit code 0 = 100% CLEAN-ROOM PASS; non-zero = audit failure with exact file/line report.
"""
from __future__ import annotations

import argparse
import json
import py_compile
import re
import subprocess
import sys
from pathlib import Path

FORBIDDEN_EXTS = {
    # UE5 binary assets & cooked paks
    ".uasset", ".umap", ".uexp", ".ubulk", ".uptnl", ".pak", ".ucas", ".utoc", ".upk", ".bin",
    # Compiled binaries & archives
    ".exe", ".dll", ".pdb", ".lib", ".so", ".dylib", ".msi", ".zip", ".7z", ".rar", ".tar", ".tgz", ".gz",
    # 2001 Prism3D retail formats
    ".scs", ".pmd", ".pmg", ".gdt", ".shd", ".def", ".scr", ".sav",
    # Media & 3D mesh binaries (generated/extracted locally only)
    ".glb", ".gltf", ".fbx", ".obj", ".mtl", ".wav", ".ogg", ".mp3",
    ".dds", ".tga", ".bmp", ".hdr", ".exr", ".png", ".jpg", ".jpeg", ".ico",
}

FORBIDDEN_DIRS = {
    "Content", "Saved", "Intermediate", "DerivedDataCache", "Binaries",
    "Packaged", "build", "extracted_fs", "ue5_export", "texvenv",
}

# Patterns that must never appear in clean-room source files (except inside this auditor itself)
HARDCODED_PATH_RE = re.compile(r"[A-Za-z]:[/\\]+Users[/\\]+[A-Za-z0-9_.-]+", re.IGNORECASE)
SECRET_TOKEN_RE = re.compile(r"SecurityToken\s*=\s*[0-9A-Fa-f]{16,}")

# Representative phrases from 2001 retail mission briefings (must be extracted at build time, never committed)
RETAIL_TEXT_FRAGMENTS = [
    "Breathtaking underwater scenery full of fish, a tempting mixture",
    "Joy and fun have ended on a beautiful California beach when two yellow sharks",
    "Members of an underwater archaeological expedition near a recently discovered",
    "You've made a very foolish diving mistake by venturing too far from your boat",
]

TEXT_EXTS = {".py", ".ps1", ".bat", ".sh", ".md", ".txt", ".json", ".ini", ".uproject", ".yml", ".yaml", ".toml"}


def collect_files(repo: Path, tracked_only: bool) -> list[Path]:
    if tracked_only and (repo / ".git").exists():
        res = subprocess.run(
            ["git", "-C", str(repo), "ls-files", "-z"],
            capture_output=True,
            check=True,
        )
        rels = [p for p in res.stdout.decode("utf-8", errors="replace").split("\0") if p]
        return [repo / r for r in rels if (repo / r).is_file()]
    files = []
    for p in sorted(repo.rglob("*")):
        if ".git" in p.parts or "__pycache__" in p.parts:
            continue
        if p.is_file():
            files.append(p)
    return files


def audit(repo: Path, tracked_only: bool = False) -> dict:
    files = collect_files(repo, tracked_only=tracked_only)
    violations: list[dict] = []
    py_checked = 0

    for p in files:
        rel = p.relative_to(repo).as_posix()
        ext = p.suffix.lower()

        # 1. Forbidden directory segments
        bad_dir = next((part for part in p.relative_to(repo).parts[:-1] if part in FORBIDDEN_DIRS), None)
        if bad_dir:
            violations.append({"rule": "forbidden_dir", "file": rel, "detail": f"inside forbidden folder '{bad_dir}/'"})

        # 2. Forbidden binary / retail file extensions
        if ext in FORBIDDEN_EXTS:
            violations.append({"rule": "forbidden_ext", "file": rel, "detail": f"forbidden extension '{ext}'"})
            continue

        # 3. Text audits (skip self for pattern definitions)
        if ext in TEXT_EXTS and p.resolve() != Path(__file__).resolve():
            try:
                text = p.read_text(encoding="utf-8", errors="ignore")
            except OSError as ex:
                violations.append({"rule": "read_error", "file": rel, "detail": str(ex)})
                continue

            for idx, line in enumerate(text.splitlines(), 1):
                if HARDCODED_PATH_RE.search(line):
                    violations.append({"rule": "hardcoded_user_path", "file": f"{rel}:{idx}", "detail": line.strip()[:140]})
                if SECRET_TOKEN_RE.search(line):
                    violations.append({"rule": "embedded_token", "file": f"{rel}:{idx}", "detail": line.strip()[:100]})

            for frag in RETAIL_TEXT_FRAGMENTS:
                if frag in text:
                    violations.append({"rule": "retail_copyright_text", "file": rel, "detail": f"contains 2001 retail text: '{frag[:48]}...'"})

        # 4. Python syntax compilation check
        if ext == ".py":
            py_checked += 1
            try:
                py_compile.compile(str(p), doraise=True)
            except py_compile.PyCompileError as ex:
                violations.append({"rule": "py_syntax_error", "file": rel, "detail": str(ex)})

    return {
        "repo": str(repo),
        "mode": "git_tracked" if (tracked_only and (repo / ".git").exists()) else "working_tree",
        "files_scanned": len(files),
        "python_files_compiled": py_checked,
        "violations_count": len(violations),
        "clean_room_pass": len(violations) == 0,
        "violations": violations,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Verify clean-room compliance of SharkRemake GitHub repo")
    ap.add_argument("--repo", type=Path, default=Path(__file__).resolve().parent, help="Repository root path")
    ap.add_argument("--tracked-only", action="store_true", help="Audit only git-tracked files")
    ap.add_argument("--json", action="store_true", help="Print full JSON report")
    ns = ap.parse_args()

    report = audit(ns.repo.resolve(), tracked_only=ns.tracked_only)
    if ns.json:
        print(json.dumps(report, indent=2))
    else:
        status = "PASS" if report["clean_room_pass"] else "FAIL"
        print(
            f"[verify_cleanroom] {status}: scanned={report['files_scanned']} files, "
            f"py_compiled={report['python_files_compiled']}, violations={report['violations_count']} "
            f"(mode={report['mode']})"
        )
        for v in report["violations"]:
            print(f"  FAIL [{v['rule']}] {v['file']}: {v['detail']}")
    return 0 if report["clean_room_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
