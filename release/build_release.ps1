# ─────────────────────────────────────────────────────────────────────────────
# build_release.ps1 — rebuild the jarvis-graphify wheel and copy to release\dist\
#
# Run this from the repo root after making code changes:
#   .\release\build_release.ps1
# ─────────────────────────────────────────────────────────────────────────────

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot  = Split-Path -Parent $ScriptDir
$PkgDir    = Join-Path $RepoRoot "jarvis_graphify"   # folder with pyproject.toml
$OutDir    = Join-Path $ScriptDir "dist"

function Write-Step($msg) { Write-Host "[build] $msg" -ForegroundColor Green }
function Write-Err($msg)  { Write-Host "[error] $msg" -ForegroundColor Red; exit 1 }

# ── Sanity check ──────────────────────────────────────────────────────────
if (-not (Test-Path "$PkgDir\pyproject.toml")) {
    Write-Err "pyproject.toml not found at $PkgDir — run from the repo root."
}

# ── Detect Python ─────────────────────────────────────────────────────────
$Python = $null
foreach ($cmd in @("python3", "python")) {
    try {
        $ver = & $cmd -c "import sys; print(sys.version_info >= (3,9))" 2>$null
        if ($ver -eq "True") { $Python = $cmd; break }
    } catch {}
}
if (-not $Python) { Write-Err "Python 3.9+ not found. Download from https://python.org/downloads" }
Write-Step "Using $(& $Python --version)"

# ── Ensure build tool ─────────────────────────────────────────────────────
try { & $Python -m build --version | Out-Null } catch {
    Write-Step "Installing build tool..."
    & $Python -m pip install build --quiet
}

# ── Clean old wheels ──────────────────────────────────────────────────────
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
Remove-Item "$OutDir\*.whl" -ErrorAction SilentlyContinue
Write-Step "Cleaned $OutDir"

# ── Build ─────────────────────────────────────────────────────────────────
Write-Step "Building wheel from $PkgDir ..."
& $Python -m build --wheel --outdir $OutDir $PkgDir

$Wheel = Get-ChildItem "$OutDir\*.whl" -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $Wheel) { Write-Err "Build succeeded but no wheel found in $OutDir" }

Write-Step "Wheel ready: $($Wheel.FullName)"
Write-Host ""
Write-Host "  Install it locally:   pip install $($Wheel.FullName)" -ForegroundColor Cyan
Write-Host "  Ship it offline:      copy the wheel into a dist\ folder next to"
Write-Host "                        install.ps1; the installer prefers a local wheel."
Write-Host "  Publish it:           see docs/DISTRIBUTION.md"
Write-Host ""
