<#
.SYNOPSIS
    Builds standalone zero-Python, zero-dependency Windows x64 shark_extract.exe using MSVC 2022.
#>
[CmdletBinding()]
param(
    [string]$OutExe = ""
)

$ErrorActionPreference = "Stop"
$Root = (Resolve-Path $PSScriptRoot).Path
if (-not $OutExe) { $OutExe = Join-Path $Root "shark_extract.exe" }
$SrcMain = Join-Path $Root "src\main.cpp"
$ObjDir = Join-Path $Root "obj"
New-Item -ItemType Directory -Force -Path $ObjDir | Out-Null

$VcVarsCandidates = @(
    "C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat",
    "C:\Program Files\Microsoft Visual Studio\2022\Enterprise\VC\Auxiliary\Build\vcvars64.bat",
    "C:\Program Files\Microsoft Visual Studio\2022\Professional\VC\Auxiliary\Build\vcvars64.bat",
    "C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat"
)
$VcVars = $VcVarsCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $VcVars) {
    throw "VS 2022 vcvars64.bat not found."
}

$cmd = "`"$VcVars`" >nul && cl.exe /nologo /O2 /GL /MT /std:c++20 /EHsc /W3 /DUNICODE /D_UNICODE `"$SrcMain`" /Fo:`"$ObjDir\\`" /Fe:`"$OutExe`" /link /LTCG /OPT:REF /OPT:ICF"
cmd /c $cmd
if ($LASTEXITCODE -ne 0) {
    throw "MSVC build failed with exit code $LASTEXITCODE"
}

$fi = Get-Item $OutExe
Write-Host "[build_extractor] OK: $($fi.FullName) ($([math]::Round($fi.Length / 1KB, 1)) KB)"
