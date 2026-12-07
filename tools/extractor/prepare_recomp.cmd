@echo off
setlocal EnableExtensions DisableDelayedExpansion

set "SCRIPT_DIR=%~dp0"
set "EXTRACTOR=%SCRIPT_DIR%shark_extract.exe"

if not exist "%EXTRACTOR%" (
    echo Error: shark_extract.exe not found next to prepare_recomp.cmd.
    exit /b 1
)

rem Clean up any leftover temp directories from an interrupted/cancelled run
if defined TEMP (
    for /d %%D in ("%TEMP%\shark_extract_stage_*") do rd /s /q "%%~fD" 2>nul
)

rem Run standalone zero-Python native extractor (emits progress / wrong-input lines directly)
"%EXTRACTOR%" %*
set "EC=%ERRORLEVEL%"

exit /b %EC%
