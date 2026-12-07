@echo off
setlocal EnableExtensions DisableDelayedExpansion

title Shark! Hunting the Great White - Remastered (Setup ^& Play)

rem Resolve folder containing Setup_and_Play.bat (DisableDelayedExpansion preserves "!" in Shark!.iso!)
set "BASE=%~dp0"
if "%BASE:~-1%"=="\" set "BASE=%BASE:~0,-1%"

set "EXTRACTOR=%BASE%\shark_extract.exe"
set "GAME_EXE=%BASE%\SharkRemake.exe"
set "CACHE_DIR=%BASE%\retail_cache"
set "MANIFEST=%BASE%\SharkRemake\Content\Hydrator\hydrator_manifest.json"
set "GAME_INPUT=%~1"
set "PICKER_TRIED="

if not exist "%EXTRACTOR%" (
    echo [ERROR] shark_extract.exe was not found in:
    echo         %BASE%
    echo Make sure you extracted the entire Shark-Remake ZIP before running Setup_and_Play.bat.
    pause
    exit /b 1
)

if not exist "%GAME_EXE%" (
    echo [ERROR] SharkRemake.exe was not found in:
    echo         %BASE%
    echo Make sure you extracted the entire Shark-Remake ZIP before running Setup_and_Play.bat.
    pause
    exit /b 1
)

echo.
echo  ==============================================================
echo   Shark! Hunting the Great White - Remastered
echo  ==============================================================
echo.

:RUN_EXTRACT
if defined GAME_INPUT (
    "%EXTRACTOR%" --game="%GAME_INPUT%" --data="%BASE%" --install="%BASE%" --out="%CACHE_DIR%" --manifest="%MANIFEST%"
) else (
    "%EXTRACTOR%" --data="%BASE%" --install="%BASE%" --out="%CACHE_DIR%" --manifest="%MANIFEST%"
)
set "EC=%ERRORLEVEL%"

if "%EC%"=="0" goto LAUNCH_GAME
if "%EC%"=="2" if not defined PICKER_TRIED goto PICK_FILE
goto EXTRACT_FAILED

:PICK_FILE
set "PICKER_TRIED=1"
echo.
echo  No Shark! ^(2001^) copy found in this folder yet.
echo  Opening file picker - select your Shark!.iso, shark_base.zipfs, or .zip copy...
echo.
set "PICKED="
for /f "usebackq delims=" %%F in (`powershell -NoProfile -STA -Command "Add-Type -AssemblyName System.Windows.Forms; $d = New-Object System.Windows.Forms.OpenFileDialog; $d.Title = 'Select Shark! Hunting the Great White (2001) - Shark!.iso or shark_base.zipfs'; $d.Filter = 'Shark! (2001) Game Copy (*.iso;*.zipfs;*.scs;*.zip)|*.iso;*.zipfs;*.scs;*.zip|All Files (*.*)|*.*'; if ($d.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) { Write-Output $d.FileName }"`) do set "PICKED=%%F"

if not defined PICKED goto USER_CANCELLED
set "GAME_INPUT=%PICKED%"
goto RUN_EXTRACT

:USER_CANCELLED
echo.
echo  Setup cancelled.
echo  TIP: You can also simply paste Shark!.iso ^(or shark_base.zipfs^) into this
echo       folder and double-click Setup_and_Play.bat, or drag-and-drop it onto
echo       Setup_and_Play.bat!
echo.
pause
exit /b 2

:EXTRACT_FAILED
echo.
echo  [ERROR] Asset setup failed ^(exit code %EC%^).
echo  Please ensure you selected a valid copy of Shark! Hunting the Great White ^(2001^)
echo  ^(Shark!.iso, shark_base.zipfs, .zip, or your 2001 install folder^).
echo.
pause
exit /b %EC%

:LAUNCH_GAME
echo.
echo  Launching Shark! Hunting the Great White - Remastered...
start "" "%GAME_EXE%" -SharkRetailCache="%CACHE_DIR%" -UserDir="%BASE%"
exit /b 0
