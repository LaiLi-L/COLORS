param(
    [switch]$DataOnly,
    [switch]$BaseOnly,
    [ValidatePattern('^3\.1[0-9]$')][string]$Python
)
$ErrorActionPreference = "Stop"
$oldEnvironment = $env:UV_PROJECT_ENVIRONMENT
$oldEncoding = $env:PYTHONUTF8
$oldTemp = $env:TEMP
$oldTmp = $env:TMP
$oldTmpDir = $env:TMPDIR
Push-Location $PSScriptRoot
try {
    if ($DataOnly -and $BaseOnly) { throw "Choose either -BaseOnly or -DataOnly." }
    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
        throw "Install uv or use the pip instructions in docs/installation.md."
    }
    $env:PYTHONUTF8 = "1"
    $environment = $oldEnvironment
    if (-not $environment) {
        $environment = ".venv"
        if ((Test-Path -LiteralPath ".venv-windows") -or (Test-Path -LiteralPath ".venv/bin")) {
            $environment = ".venv-windows"
        }
    }
    $env:UV_PROJECT_ENVIRONMENT = $environment
    $interpreter = Join-Path $environment "Scripts/python.exe"
    if (Test-Path -LiteralPath $environment) {
        if (-not (Test-Path -LiteralPath (Join-Path $environment "pyvenv.cfg") -PathType Leaf) -or
            -not (Test-Path -LiteralPath $interpreter -PathType Leaf) -or
            (Test-Path -LiteralPath (Join-Path $environment "bin"))) {
            throw "$environment is not a usable Windows venv. Choose a new UV_PROJECT_ENVIRONMENT."
        }
        $installed = & $interpreter -c "import sys; print('%d.%d' % sys.version_info[:2])"
        if ($LASTEXITCODE -ne 0 -or $installed -notmatch '^3\.1[0-9]$') {
            throw "Cannot use $interpreter. Select a new UV_PROJECT_ENVIRONMENT with Python 3.10 or later."
        }
        if ($Python -and $installed -ne $Python) {
            throw "$environment already uses Python $installed. Choose a new UV_PROJECT_ENVIRONMENT for Python $Python."
        }
        $Python = $installed
    }
    if (-not $Python) { $Python = "3.11" }
    if (-not $BaseOnly -and $Python -notin @("3.10", "3.11", "3.12")) {
        throw "Choose Python 3.10 to 3.12 for the pinned NumPy."
    }
    # Some managed Windows profiles have {GUID} in the temporary path.
    # setuptools treats braces in its editable-build directory as format fields.
    if ("$oldTemp$oldTmp$oldTmpDir" -match '[{}]') {
        $buildTemp = Join-Path $PSScriptRoot ".cache/build-temp"
        New-Item -ItemType Directory -Force -Path $buildTemp | Out-Null
        $env:TEMP = $env:TMP = $env:TMPDIR = $buildTemp
    }
    $syncArgs = @("sync", "--frozen", "--inexact", "--python", $Python)
    $checks = @("-m", "colors", "doctor")
    if (-not $BaseOnly) {
        $checks += "--data"
        if ($DataOnly) {
            $syncArgs += @("--extra", "data")
        } else {
            $syncArgs += @("--extra", "sim", "--extra", "test")
            $checks += "--prepare-windows"
        }
    }
    Write-Host "COLORS   $environment   Python $Python"
    & uv @syncArgs
    if ($LASTEXITCODE -ne 0) { throw "uv sync failed" }
    & $interpreter @checks
    if ($LASTEXITCODE -ne 0) { throw "Installation check failed" }
    if (-not $BaseOnly -and -not $DataOnly) {
        & $interpreter -c "from colors.world import World"
        if ($LASTEXITCODE -ne 0) { throw "Simulator import failed" }
        Write-Host "Test the renderer with & '$interpreter' -m colors doctor --sim"
    }
} finally {
    $env:UV_PROJECT_ENVIRONMENT = $oldEnvironment
    $env:PYTHONUTF8 = $oldEncoding
    $env:TEMP = $oldTemp
    $env:TMP = $oldTmp
    $env:TMPDIR = $oldTmpDir
    Pop-Location
}
