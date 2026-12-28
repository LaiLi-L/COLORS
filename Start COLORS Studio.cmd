@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
    echo Run setup.ps1 in the project folder first.
    echo For the offline editor, open docs\downloads\COLORS-Studio-0.3.0.html.
    pause
    exit /b 1
)
set "PYTHONUTF8=1"
set "OPENBLAS_NUM_THREADS=1"
set "OMP_NUM_THREADS=1"
".venv\Scripts\python.exe" -m colors studio --open %*
if errorlevel 1 (
    echo Studio could not start. Check the message above or open docs\downloads\COLORS-Studio-0.3.0.html.
    pause
    exit /b 1
)
