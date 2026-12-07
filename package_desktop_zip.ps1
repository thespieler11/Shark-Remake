<#
.SYNOPSIS
    Packages a finalized UE 5.8 Windows Shipping build into a clean, single-folder portable Desktop ZIP.

.DESCRIPTION
    1. Audits the packaged Windows Shipping directory to verify required binaries & IoStore paks exist
       and ZERO bloat/debug/temp/DLSS5/Streamline/SaveGame files are present.
    2. Bundles README_PLAY.txt alongside SharkRemake.exe inside a single clean top-level folder
       (SharkRemake_Remastered/) inside the ZIP archive.
    3. Uses ZIP64 with ZIP_STORED for already-compressed .ucas/.utoc/.pak archives (fast) and
       ZIP_DEFLATED for executables, DLLs, and text files, then verifies ZIP integrity (testzip)
       and prints MD5 & SHA256 hashes.

.EXAMPLE
    .\package_desktop_zip.ps1 -SourceDir "path\to\Packaged\Windows"
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$SourceDir,

    [Parameter(Mandatory = $false)]
    [string]$OutputZip = "",

    [Parameter(Mandatory = $false)]
    [string]$ReadmePath = "",

    [Parameter(Mandatory = $false)]
    [string]$RootFolderName = "SharkRemake_Remastered",

    [switch]$DryRun
)

$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path $PSScriptRoot).Path
if (-not $OutputZip) {
    $DesktopDir = [Environment]::GetFolderPath("Desktop")
    $OutputZip = Join-Path $DesktopDir "SharkRemake_Remastered_Windows.zip"
}
if (-not $ReadmePath) {
    $ReadmePath = Join-Path $RepoRoot "README_PLAY.txt"
}

$SrcResolved = (Resolve-Path $SourceDir -ErrorAction Stop).Path
if (-not (Test-Path $ReadmePath)) {
    throw "README_PLAY.txt not found at: $ReadmePath"
}

# 1. Verify required Shipping deliverables exist
$RequiredRelative = @(
    "SharkRemake.exe",
    "Engine\Binaries\Win64\UnrealGame-Win64-Shipping.exe",
    "SharkRemake\Content\Paks\global.ucas",
    "SharkRemake\Content\Paks\global.utoc",
    "SharkRemake\Content\Paks\SharkRemake-Windows.pak",
    "SharkRemake\Content\Paks\SharkRemake-Windows.ucas",
    "SharkRemake\Content\Paks\SharkRemake-Windows.utoc"
)

foreach ($rel in $RequiredRelative) {
    $full = Join-Path $SrcResolved $rel
    if (-not (Test-Path $full)) {
        throw "Required Shipping build file missing: $full"
    }
}

# 2. Audit for forbidden bloat (DLSS5/Streamline, debug PDBs, SaveGames, temp files)
$ForbiddenPatterns = @(
    '*dlss*', '*streamline*', 'sl.*.dll', 'nvngx_*',
    '*.pdb', '*.tmp', '*.bak', '*.bak*', '*.part', '*.sav', '*.log'
)
$AllFiles = Get-ChildItem -Path $SrcResolved -Recurse -File
$BadFiles = @()
foreach ($f in $AllFiles) {
    $rel = $f.FullName.Substring($SrcResolved.Length).TrimStart('\', '/')
    if ($rel -match '(^|[\\/])(Saved|Intermediate|DerivedDataCache)([\\/]|$)') {
        $BadFiles += $rel
        continue
    }
    foreach ($pat in $ForbiddenPatterns) {
        if ($f.Name -like $pat) {
            $BadFiles += $rel
            break
        }
    }
}

if ($BadFiles.Count -gt 0) {
    Write-Host "ERROR: Forbidden bloat/debug/DLSS/save files detected in $SrcResolved :" -ForegroundColor Red
    $BadFiles | ForEach-Object { Write-Host "  - $_" -ForegroundColor Red }
    throw "Refusing to package dirty build directory ($($BadFiles.Count) forbidden files)."
}

# Excluded root-level UAT build manifests (not needed at runtime)
$ExcludedNames = @("Manifest_NonUFSFiles_Win64.txt", "Manifest_UFSFiles_Win64.txt")
$IncludedFiles = $AllFiles | Where-Object { $ExcludedNames -notcontains $_.Name }
$TotalBytes = ($IncludedFiles | Measure-Object -Property Length -Sum).Sum
$TotalGB = [Math]::Round($TotalBytes / 1GB, 2)

Write-Host "========================================================================"
Write-Host " SharkRemake Portable Windows ZIP Packager"
Write-Host "========================================================================"
Write-Host " Source Dir   : $SrcResolved"
Write-Host " Output ZIP   : $OutputZip"
Write-Host " README_PLAY  : $ReadmePath"
Write-Host " Clean Audit  : PASS (0 DLSS5/debug/temp/save bloat files)"
Write-Host " Files to ZIP : $($IncludedFiles.Count) files + README_PLAY.txt ($TotalGB GB)"
Write-Host "========================================================================"

if ($DryRun) {
    Write-Host "[DryRun] Audit PASSED. Skipping ZIP creation."
    exit 0
}

# 3. Build ZIP64 cleanly via Python (fast ZIP_STORED for already-compressed IoStore paks)
$PythonCmd = Get-Command python -ErrorAction SilentlyContinue
if (-not $PythonCmd) {
    throw "Python is required for ZIP64 creation (>4 GB IoStore archive support)."
}

$PyScript = @'
import hashlib, os, sys, zipfile

src_dir, out_zip, readme_path, root_name = sys.argv[1:5]
excluded = {"Manifest_NonUFSFiles_Win64.txt", "Manifest_UFSFiles_Win64.txt"}
stored_exts = {".ucas", ".utoc", ".pak", ".zip", ".png", ".jpg", ".ogg", ".mp4"}

os.makedirs(os.path.dirname(os.path.abspath(out_zip)), exist_ok=True)
tmp_zip = out_zip + ".part"
if os.path.exists(tmp_zip):
    os.remove(tmp_zip)

count = 0
with zipfile.ZipFile(tmp_zip, "w", compression=zipfile.ZIP_DEFLATED, allowZip64=True) as zf:
    zf.write(readme_path, f"{root_name}/README_PLAY.txt", compress_type=zipfile.ZIP_DEFLATED)
    count += 1
    for dirpath, dirnames, filenames in os.walk(src_dir):
        dirnames.sort()
        for fn in sorted(filenames):
            if fn in excluded:
                continue
            full = os.path.join(dirpath, fn)
            rel = os.path.relpath(full, src_dir).replace("\\", "/")
            ext = os.path.splitext(fn)[1].lower()
            ctype = zipfile.ZIP_STORED if ext in stored_exts else zipfile.ZIP_DEFLATED
            zf.write(full, f"{root_name}/{rel}", compress_type=ctype)
            count += 1

print(f"[zip] Wrote {count} entries -> verifying ZIP integrity (testzip)...")
with zipfile.ZipFile(tmp_zip, "r") as zf:
    bad = zf.testzip()
    if bad is not None:
        raise RuntimeError(f"ZIP integrity check failed on member: {bad}")

os.replace(tmp_zip, out_zip)
size = os.path.getsize(out_zip)
md5 = hashlib.md5()
sha256 = hashlib.sha256()
with open(out_zip, "rb") as f:
    for chunk in iter(lambda: f.read(1 << 24), b""):
        md5.update(chunk)
        sha256.update(chunk)

print(f"[zip] OK: {out_zip}")
print(f"[zip] Size  : {size:,} bytes ({size / (1024**3):.2f} GB)")
print(f"[zip] MD5   : {md5.hexdigest().upper()}")
print(f"[zip] SHA256: {sha256.hexdigest().upper()}")
'@

$TempPy = Join-Path $env:TEMP "shark_mk_desktop_zip.py"
Set-Content -Path $TempPy -Value $PyScript -Encoding UTF8
try {
    & $PythonCmd.Source $TempPy $SrcResolved $OutputZip $ReadmePath $RootFolderName
    if ($LASTEXITCODE -ne 0) {
        throw "Python ZIP builder exited with code $LASTEXITCODE"
    }
} finally {
    Remove-Item -Force -ErrorAction SilentlyContinue $TempPy
}
