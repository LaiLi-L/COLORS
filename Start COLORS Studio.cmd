@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
if not defined COLORS_PYTHON if defined UV_PROJECT_ENVIRONMENT set "COLORS_PYTHON=%UV_PROJECT_ENVIRONMENT%\Scripts\python.exe"
if not defined COLORS_PYTHON if exist ".venv-windows\" set "COLORS_PYTHON=.venv-windows\Scripts\python.exe"
if not defined COLORS_PYTHON if not exist ".venv\bin\" set "COLORS_PYTHON=.venv\Scripts\python.exe"
if not defined COLORS_PYTHON (
    echo This checkout has a POSIX environment. Run setup.ps1 to add a Windows environment.
    exit /b 1
)
if not exist "%COLORS_PYTHON%" where /q "%COLORS_PYTHON%" 2>nul
if errorlevel 1 (
    echo Run setup.ps1 in the project folder first.
    echo For the offline editor, open docs\downloads\COLORS-Studio-1.0.0.html.
    pause
    exit /b 1
)
set "PYTHONUTF8=1"
set "OPENBLAS_NUM_THREADS=1"
set "OMP_NUM_THREADS=1"
if not defined COLORS_MATCHED_DATA if not defined COLORS_DATA if exist "data\matched-index.json" set "COLORS_MATCHED_DATA=%CD%\data"
if not defined COLORS_MATCHED_DATA if not defined COLORS_DATA if exist "..\data\matched-index.json" set "COLORS_MATCHED_DATA=%CD%\..\data"
"%COLORS_PYTHON%" -m colors studio --open %*
if errorlevel 1 (
    echo Studio could not start. Check the message above or open docs\downloads\COLORS-Studio-1.0.0.html.
    pause
    exit /b 1
)
