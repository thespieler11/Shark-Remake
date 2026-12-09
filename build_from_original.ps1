<#
.SYNOPSIS
    One-command clean-room recompiler for Shark! Hunting the Great White - Remastered (UE 5.8).

.DESCRIPTION
    Builds a standalone Windows 64-bit Unreal Engine 5.8 Shipping remaster directly from
    your legally owned retail installation of Shark! Hunting the Great White (2001).

    ZERO copyrighted retail assets are bundled in this repository. All 2001 meshes,
    textures, audio, level geometry, and mission text are read locally from -OriginalGameDir.

.EXAMPLE
    .\build_from_original.ps1 -OriginalGameDir "C:\Games\Shark2001" -UE5Dir "C:\Program Files\Epic Games\UE_5.8"

.EXAMPLE
    .\build_from_original.ps1 -OriginalGameDir "C:\Games\Shark2001" -DryRun
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$OriginalGameDir,

    [Parameter(Mandatory = $false)]
    [string]$UE5Dir = "C:\Program Files\Epic Games\UE_5.8",

    [Parameter(Mandatory = $false)]
    [string]$WorkDir = "",

    [Parameter(Mandatory = $false)]
    [string]$OutputDir = "",

    [Parameter(Mandatory = $false)]
    [string]$PythonExe = "",

    [switch]$SkipExtract,
    [switch]$SkipCook,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path $PSScriptRoot).Path
if (-not $WorkDir)   { $WorkDir   = Join-Path $RepoRoot "build" }
if (-not $OutputDir) { $OutputDir = Join-Path $RepoRoot "Packaged" }

$OrigResolved = (Resolve-Path $OriginalGameDir -ErrorAction Stop).Path
$UE5Resolved  = (Resolve-Path $UE5Dir -ErrorAction Stop).Path

function Resolve-Python {
    param([string]$Requested)
    if ($Requested -and (Test-Path $Requested)) { return $Requested }
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    foreach ($cand in @(
        "C:\Program Files\Python311\python.exe",
        "C:\Program Files\Python312\python.exe",
        "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe",
        "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe"
    )) {
        if (Test-Path $cand) { return $cand }
    }
    throw "Python 3.10+ not found. Install Python 3.10+ or pass -PythonExe <path>."
}

$Python = Resolve-Python -Requested $PythonExe
$UECmd  = Join-Path $UE5Resolved "Engine\Binaries\Win64\UnrealEditor-Cmd.exe"
$RunUAT = Join-Path $UE5Resolved "Engine\Build\BatchFiles\RunUAT.bat"

if (-not (Test-Path $UECmd))  { throw "UnrealEditor-Cmd.exe not found at: $UECmd" }
if (-not (Test-Path $RunUAT)) { throw "RunUAT.bat not found at: $RunUAT" }

$ExtractedFS   = Join-Path $WorkDir "extracted_fs"
$UE5ExportDir  = Join-Path $WorkDir "ue5_export"
$BuildSrcDir   = Join-Path $WorkDir "src"
$ProceduralDir = Join-Path $WorkDir "procedural"
$ProjectDir    = Join-Path $WorkDir "SharkRemake"
$UProjectPath  = Join-Path $ProjectDir "SharkRemake.uproject"
$LogsDir       = Join-Path $WorkDir "logs"

# Export dynamic paths for all Python build scripts (zero hardcoded user paths)
$env:SHARK_REPO_ROOT      = $RepoRoot
$env:SHARK_WORK_DIR       = $WorkDir
$env:SHARK_ORIG_DIR       = $OrigResolved
$env:SHARK_UE5_DIR        = $UE5Resolved
$env:SHARK_EXTRACTED_FS   = $ExtractedFS
$env:SHARK_UE5_EXPORT     = $UE5ExportDir
$env:SHARK_BUILD_SRC      = $BuildSrcDir
$env:SHARK_PROCEDURAL_DIR = $ProceduralDir
$env:SHARK_PROJECT_DIR    = $ProjectDir

Write-Host "========================================================================"
Write-Host " Shark! Hunting the Great White - Remastered (Clean-Room UE 5.8 Builder)"
Write-Host "========================================================================"
Write-Host " Repo Root      : $RepoRoot"
Write-Host " Original 2001  : $OrigResolved"
Write-Host " Unreal Engine  : $UE5Resolved"
Write-Host " Python         : $Python"
Write-Host " Work Dir       : $WorkDir"
Write-Host " Output Dir     : $OutputDir"
Write-Host " Mode           : $(if ($DryRun) { 'DRY RUN' } else { 'FULL BUILD' })"
Write-Host "========================================================================"

function Invoke-Step {
    param([string]$Label, [string]$Exe, [string[]]$ArgList)
    Write-Host ""
    Write-Host ">>> [$Label]"
    if ($DryRun) {
        Write-Host "    (DryRun) $Exe $($ArgList -join ' ')"
        return
    }
    & $Exe @ArgList
    if ($LASTEXITCODE -ne 0) {
        throw "Step '$Label' failed with exit code $LASTEXITCODE."
    }
}

function Set-UProjectPythonPlugin {
    param([string]$Path, [bool]$Enabled)
    $raw = Get-Content -Path $Path -Raw -Encoding UTF8 | ConvertFrom-Json
    foreach ($p in $raw.Plugins) {
        if ($p.Name -eq "PythonScriptPlugin") {
            $p.Enabled = $Enabled
        }
    }
    $raw | ConvertTo-Json -Depth 10 | Set-Content -Path $Path -Encoding UTF8
}

# ------------------------------------------------------------------------------
# STAGE 0: Validate original 2001 files, extract Prism3D assets & generate math art
# ------------------------------------------------------------------------------
$ScsExtract = Join-Path $RepoRoot "tools\prism3d\scs_extract.py"
$ExportUE5  = Join-Path $RepoRoot "tools\prism3d\export_ue5.py"
$DataExtract= Join-Path $RepoRoot "tools\prism3d\game_data_extract.py"
$ProcGen    = Join-Path $RepoRoot "tools\generators\gen_procedural_assets.py"
$RunUEScript= Join-Path $RepoRoot "tools\run_ue_script.py"

if ($DryRun) {
    & $Python $ScsExtract --orig $OrigResolved --out $ExtractedFS --dry-run
    if ($LASTEXITCODE -ne 0) { throw "Original 2001 directory validation failed." }
} elseif (-not $SkipExtract) {
    New-Item -ItemType Directory -Force -Path $WorkDir, $LogsDir | Out-Null
    Invoke-Step "Stage 0.1 - Extract 2001 Prism3D archives" $Python @($ScsExtract, "--orig", $OrigResolved, "--out", $ExtractedFS)
    Invoke-Step "Stage 0.2 - Convert Prism3D models & levels to glTF 2.0" $Python @($ExportUE5, "--fs", $ExtractedFS, "--out", $UE5ExportDir)
    Invoke-Step "Stage 0.3 - Extract 2001 data tables & merge numeric presets" $Python @($DataExtract, "--fs", $ExtractedFS, "--out", $BuildSrcDir)
    Invoke-Step "Stage 0.4 - Generate clean-room procedural textures & UI art" $Python @($ProcGen, "--out", $ProceduralDir)
} else {
    Write-Host ">>> [Stage 0] Skipped (-SkipExtract)."
}

# ------------------------------------------------------------------------------
# STAGE 1: Initialize UE 5.8 project & import converted base assets/levels
# ------------------------------------------------------------------------------
Write-Host ""
Write-Host ">>> [Stage 1.0 - Prepare UE 5.8 project workspace]"
if (-not $DryRun) {
    New-Item -ItemType Directory -Force -Path (Join-Path $ProjectDir "Config"), (Join-Path $ProjectDir "Content"), (Join-Path $ProjectDir "Mods") | Out-Null
    Copy-Item -Force (Join-Path $RepoRoot "project\SharkRemake.uproject") $UProjectPath
    Copy-Item -Force (Join-Path $RepoRoot "project\Config\*.ini") (Join-Path $ProjectDir "Config")
    $RepoMods = Join-Path $RepoRoot "project\Mods"
    if (Test-Path $RepoMods) {
        Copy-Item -Recurse -Force (Join-Path $RepoMods "*") (Join-Path $ProjectDir "Mods") -ErrorAction SilentlyContinue
    }
    Set-UProjectPythonPlugin -Path $UProjectPath -Enabled $true
}

$Stage1Scripts = @(
    @{ Name = "Stage 1.1 - Import glTF models & base materials"; Path = "scripts\ue5\import_assets.py"; Args = "--src `"$UE5ExportDir`"" },
    @{ Name = "Stage 1.2 - Build shared water/storm & 16 levels"; Path = "scripts\levels\level_build.py"; Args = "" },
    @{ Name = "Stage 1.3 - Build instanced vegetation HISMs"; Path = "scripts\levels\veg_build.py"; Args = "" }
)

foreach ($st in $Stage1Scripts) {
    $sp = Join-Path $RepoRoot $st.Path
    if (Test-Path $sp) {
        $argArr = @($RunUEScript, "--ue5", $UE5Resolved, "--uproject", $UProjectPath, "--script", $sp)
        if ($st.Args) { $argArr += @("--args", $st.Args) }
        Invoke-Step $st.Name $Python $argArr
    } else {
        Write-Host "    (Skipping optional stage - not present: $($st.Path))"
    }
}

# ------------------------------------------------------------------------------
# STAGE 2: Generate Gameplay Blueprints, Shaders, Visual Polish & Procedural ABPs
# ------------------------------------------------------------------------------
$Stage2Scripts = @(
    @{ Name = "Stage 2.1 - Import frosted ocean-glass UI art";           Path = "scripts\stage\r32\r32_import_ui_art.py" },
    @{ Name = "Stage 2.2 - Generate & compile all Gameplay Blueprints";  Path = "scripts\stage\build_blueprints.py" },
    @{ Name = "Stage 2.3 - Bind frosted ocean-glass UI CDO textures";    Path = "scripts\stage\r32\r32_bind_ui_cdo.py" },
    @{ Name = "Stage 2.4 - Configure level GameModes & Mod propagation"; Path = "scripts\core_build\s5_gm.py" },
    @{ Name = "Stage 2.5 - Configure Main Menu GameMode";                Path = "scripts\core_build\fix_mapui_gm.py" },
    @{ Name = "Stage 2.6 - Propagate mod pools to level GameModes";      Path = "scripts\core_build\mods_post.py" },
    @{ Name = "Stage 2.7 - Apply water, boats & shader pass";            Path = "scripts\stage\apply_cand75_assets.py" },
    @{ Name = "Stage 2.8 - Apply shark skin & rig pass";                 Path = "scripts\stage\apply_cand75_sharks.py" },
    @{ Name = "Stage 2.9 - Apply weapons & post-process pass";           Path = "scripts\stage\apply_cand75_water_and_weapons.py" },
    @{ Name = "Stage 2.10 - Apply graphics zero-flicker pass (1/2)";     Path = "scripts\stage\r32\r31_fix_graphics.py" },
    @{ Name = "Stage 2.11 - Enable HISM usage flags on all materials";   Path = "scripts\stage\r32\r31_fix_hism_usage_flags.py" },
    @{ Name = "Stage 2.12 - Apply graphics zero-flicker pass (2/2)";     Path = "scripts\stage\r32\r32_fix_graphics.py" },
    @{ Name = "Stage 2.13 - Apply wildlife lighting & goggle polish";    Path = "scripts\stage\r33\r33_fix_wildlife_and_mask.py" },
    @{ Name = "Stage 2.14 - Apply level seam, HISM & light fixes";       Path = "scripts\stage\r32\r31_fix_levels.py" },
    @{ Name = "Stage 2.15 - Seat boats cleanly on water surface";        Path = "scripts\stage\r32\r31_seat_boats.py" },
    @{ Name = "Stage 2.16 - Apply level zero-flicker & border pass";     Path = "scripts\stage\r32\r32_fix_levels_zero_flicker.py" },
    @{ Name = "Stage 2.17 - Polish border-mirror material seams";        Path = "scripts\stage\r33\r33_polish_edge_seams.py" },
    @{ Name = "Stage 2.18 - Build 9/9 procedural 10-bone shark ABPs";    Path = "scripts\stage\r32\r31_procedural_abps.py" },
    @{ Name = "Stage 2.19 - Apply 20ft pre-fog underwater blur & ripple"; Path = "scripts\stage\v105_pre_fog_blur_pp.py" },
    @{ Name = "Stage 2.20 - Apply v1.0.5 material & shader fixes";       Path = "scripts\stage\v105_gfx_materials_fix.py" },
    @{ Name = "Stage 2.21 - Apply v1.0.6 water/ray/terrain/wreck/LOD";   Path = "scripts\stage\v106_gfx_materials_fix.py" },
    @{ Name = "Stage 2.22 - Apply v1.0.6 foliage culling & perf pass";   Path = "scripts\stage\v106_level_perf_fix.py" },
    @{ Name = "Stage 2.23 - Apply v1.0.7 CaribicWreck smooth rust pass"; Path = "scripts\stage\v107_caribic_wreck_mat.py" },
    @{ Name = "Stage 2.24 - Apply v1.0.8 surface clarity & moss pass";   Path = "scripts\stage\v108_surface_and_wreck_fix.py" }
)

foreach ($st in $Stage2Scripts) {
    $sp = Join-Path $RepoRoot $st.Path
    if (Test-Path $sp) {
        Invoke-Step $st.Name $Python @($RunUEScript, "--ue5", $UE5Resolved, "--uproject", $UProjectPath, "--script", $sp)
    }
}

# ------------------------------------------------------------------------------
# STAGE 3: Cook & Package Windows 64-bit Shipping Build (IoStore, Compressed)
# ------------------------------------------------------------------------------
if (-not $SkipCook) {
    Write-Host ""
    Write-Host ">>> [Stage 3.0 - Disable editor-only PythonScriptPlugin for Shipping]"
    if (-not $DryRun) {
        Set-UProjectPythonPlugin -Path $UProjectPath -Enabled $false
        New-Item -ItemType Directory -Force -Path $OutputDir | Out-Null
    }

    $UatArgs = @(
        "BuildCookRun",
        "-project=$UProjectPath",
        "-noP4",
        "-platform=Win64",
        "-clientconfig=Shipping",
        "-cook",
        "-stage",
        "-package",
        "-pak",
        "-iostore",
        "-compressed",
        "-prereqs",
        "-archive",
        "-archivedirectory=$OutputDir",
        "-nocompile",
        "-nocompileeditor",
        "-skipbuildeditor",
        "-nodebuginfo",
        "-utf8output",
        "-unattended"
    )
    Invoke-Step "Stage 3.1 - RunUAT BuildCookRun (Win64 Shipping)" $RunUAT $UatArgs

    if (-not $DryRun) {
        $WinDir = Join-Path $OutputDir "Windows"
        if (Test-Path $WinDir) {
            Copy-Item -Force (Join-Path $RepoRoot "README_PLAY.txt") (Join-Path $WinDir "README_PLAY.txt")
        }
        Write-Host ""
        Write-Host "========================================================================"
        Write-Host " BUILD COMPLETE!"
        Write-Host " Launch: $(Join-Path $WinDir 'SharkRemake.exe')"
        Write-Host "========================================================================"
    }
} else {
    Write-Host ">>> [Stage 3] Cook skipped (-SkipCook)."
}
