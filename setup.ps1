param([switch]$DataOnly)
$ErrorActionPreference = "Stop"
$oldTemp = $env:TEMP
$oldTmp = $env:TMP
$oldTmpDir = $env:TMPDIR
Push-Location $PSScriptRoot
try {
    # Some managed Windows profiles have {GUID} in the temporary path.
    # setuptools treats braces in its editable-build directory as format fields.
    if ("$oldTemp$oldTmp$oldTmpDir" -match '[{}]') {
        $buildTemp = Join-Path $PSScriptRoot ".cache/build-temp"
        New-Item -ItemType Directory -Force -Path $buildTemp | Out-Null
        $env:TEMP = $env:TMP = $env:TMPDIR = $buildTemp
    }
    if ($DataOnly) {
        # A read-only training machine does not need the simulation stack.
        uv sync --frozen --python 3.11 --extra data --inexact
        if ($LASTEXITCODE -ne 0) { throw "Dataset dependency installation failed" }
        uv run --no-sync python -c "import colors, h5py, numpy"
        if ($LASTEXITCODE -ne 0) { throw "Dataset import failed" }
        return
    }
    uv sync --frozen --python 3.11 --extra sim --extra test
    if ($LASTEXITCODE -ne 0) { throw "uv sync failed" }
    & .venv/Scripts/python.exe -m colors doctor --prepare-windows
    if ($LASTEXITCODE -ne 0) { throw "MuJoCo DLL preparation failed" }
    & .venv/Scripts/python.exe -c "from colors.world import World"
    if ($LASTEXITCODE -ne 0) { throw "Simulator import failed" }
} finally {
    $env:TEMP = $oldTemp
    $env:TMP = $oldTmp
    $env:TMPDIR = $oldTmpDir
    Pop-Location
}
