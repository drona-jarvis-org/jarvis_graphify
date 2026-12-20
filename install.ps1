# =============================================================================
# jarvis-graphify installer - Windows (PowerShell)
#
# One-liner install (downloads wheel from GitHub Releases):
#   Invoke-WebRequest -Uri "https://raw.githubusercontent.com/drona-jarvis-org/jarvis_graphify/main/install.ps1" -OutFile install.ps1; .\install.ps1
#
# From a cloned / unzipped release folder:
#   .\install.ps1                     # user install (no admin needed)
#   .\install.ps1 -Global             # system-wide (requires admin)
#   .\install.ps1 -Version 1.3.0      # pin a specific release (default: latest)
#
# NOTE: This file is intentionally ASCII-only so Windows PowerShell 5.1 parses it
# correctly regardless of file encoding. Do not add box-drawing/emoji/unicode.
# =============================================================================
param(
    [switch]$Global  = $false,
    [switch]$Force   = $false,
    [string]$Version = "latest"
)

$Tool       = "jarvis-graphify"
$Repo       = "drona-jarvis-org/jarvis_graphify"
$ScriptDir  = Split-Path -Parent $MyInvocation.MyCommand.Path
$VenvDir    = "$env:USERPROFILE\.jarvis-graphify\venv"
$UserBin    = "$env:USERPROFILE\.local\bin"
$GlobalBin  = "C:\Program Files\jarvis-graphify"

# Defined before first use: PowerShell resolves functions at run time, top to
# bottom, so a call placed above these definitions fails.
function Write-Step($msg) { Write-Host "[jarvis-graphify] $msg" -ForegroundColor Green }
function Write-Warn($msg) { Write-Host "[warning] $msg" -ForegroundColor Yellow }
function Write-Err($msg)  { Write-Host "[error] $msg" -ForegroundColor Red; exit 1 }

Write-Host ""
Write-Host "  ==========================================" -ForegroundColor Cyan
Write-Host "         jarvis-graphify installer" -ForegroundColor Cyan
Write-Host "  ==========================================" -ForegroundColor Cyan
Write-Host ""

# -- Resolve the version to install ------------------------------------------
# Asked for at run time rather than pinned in this file. A hardcoded constant
# here keeps serving the release somebody last remembered to edit: this script
# shipped v1.2.0 for the whole life of v1.3.0.
#
# pip validates the wheel filename, so the exact version must be known before
# the URL can be built -- install.sh can lean on the /releases/latest/download/
# redirect only because a raw binary has no filename contract to satisfy.
if ($Version -eq "latest") {
    try {
        $rel = Invoke-RestMethod -Uri "https://api.github.com/repos/$Repo/releases/latest" `
                                 -UseBasicParsing -ErrorAction Stop
        $Version = $rel.tag_name -replace '^v', ''
        Write-Step "Latest release is v$Version"
    } catch {
        Write-Err ("Could not reach the GitHub API to find the latest release.`n" +
                   "Pass one explicitly, e.g.  .\install.ps1 -Version 1.3.0`n" +
                   "Releases: https://github.com/$Repo/releases")
    }
}
$Version    = $Version -replace '^v', ''
$ReleaseUrl = "https://github.com/$Repo/releases/download/v${Version}/jarvis_graphify-${Version}-py3-none-any.whl"

# -- Detect Python -----------------------------------------------------------
$Python = $null
foreach ($cmd in @("python3", "python")) {
    try {
        $ver = & $cmd -c "import sys; print(sys.version_info >= (3,9))" 2>$null
        if ($ver -eq "True") { $Python = $cmd; break }
    } catch {}
}
if (-not $Python) {
    Write-Err "Python 3.9+ not found. Download from https://python.org/downloads (check 'Add to PATH')"
}
Write-Step "Using $(& $Python --version)"

# -- Create virtual environment ----------------------------------------------
Write-Step "Creating virtual environment at $VenvDir ..."
New-Item -ItemType Directory -Force -Path (Split-Path $VenvDir) | Out-Null
& $Python -m venv $VenvDir
$VenvPip = "$VenvDir\Scripts\pip.exe"
$VenvBin = "$VenvDir\Scripts\jarvis-graphify.exe"

# -- Locate or download wheel ------------------------------------------------
$WheelName = "jarvis_graphify-${Version}-py3-none-any.whl"
$WheelPath = $null
$TmpDir    = $null

# 1. Try local dist\ (when run from a cloned / unzipped release folder)
if ($ScriptDir) {
    $LocalWheel = Get-ChildItem "$ScriptDir\dist\*.whl" -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($LocalWheel) { $WheelPath = $LocalWheel.FullName }
}

# 2. Download from GitHub Releases (one-liner install)
#    IMPORTANT: pip validates the wheel filename, so it must keep its real name
#    (name-version-...-.whl). Download into a temp DIR under the correct name.
if (-not $WheelPath) {
    Write-Step "Downloading jarvis-graphify v${Version} from GitHub Releases..."
    $TmpDir = Join-Path ([System.IO.Path]::GetTempPath()) ("jarvis-graphify-dl-" + [System.Guid]::NewGuid().ToString("N"))
    New-Item -ItemType Directory -Force -Path $TmpDir | Out-Null
    $WheelPath = Join-Path $TmpDir $WheelName
    try {
        Invoke-WebRequest -Uri $ReleaseUrl -OutFile $WheelPath -UseBasicParsing -ErrorAction Stop
    } catch {
        Write-Err "Download failed: $_`nVisit https://github.com/$Repo/releases"
    }
}

Write-Step "Installing from $(Split-Path -Leaf $WheelPath) ..."
# Upgrade pip via `python -m pip` (pip cannot upgrade itself while pip.exe runs on Windows).
& "$VenvDir\Scripts\python.exe" -m pip install --upgrade pip --quiet 2>$null
& $VenvPip install --force-reinstall $WheelPath --quiet

# Clean up temp download dir
if ($TmpDir -and (Test-Path $TmpDir)) { Remove-Item $TmpDir -Recurse -Force -ErrorAction SilentlyContinue }

if (-not (Test-Path $VenvBin)) {
    Write-Err "Install failed - executable not found at $VenvBin"
}

# -- Link / add to PATH ------------------------------------------------------
if ($Global) {
    Write-Step "Installing system-wide to $GlobalBin ..."
    New-Item -ItemType Directory -Force -Path $GlobalBin | Out-Null
    Copy-Item $VenvBin "$GlobalBin\jarvis-graphify.exe" -Force
    $syspath = [System.Environment]::GetEnvironmentVariable("Path", "Machine")
    if ($syspath -notlike "*$GlobalBin*") {
        [System.Environment]::SetEnvironmentVariable("Path", "$syspath;$GlobalBin", "Machine")
        Write-Step "Added $GlobalBin to system PATH"
    }
} else {
    Write-Step "Installing to user PATH at $UserBin ..."
    New-Item -ItemType Directory -Force -Path $UserBin | Out-Null
    Copy-Item $VenvBin "$UserBin\jarvis-graphify.exe" -Force
    $userpath = [System.Environment]::GetEnvironmentVariable("Path", "User")
    if ($userpath -notlike "*$UserBin*") {
        [System.Environment]::SetEnvironmentVariable("Path", "$userpath;$UserBin", "User")
        Write-Step "Added $UserBin to user PATH"
    }
    Write-Warn "Close and reopen PowerShell for PATH changes to take effect."
}

# -- Done --------------------------------------------------------------------
$InstalledVer = & $VenvBin --version 2>&1
Write-Host ""
Write-Step "Installed: $InstalledVer"

# -- Configure (interactive) -------------------------------------------------
# Pick a mode at install time:
#   1. custom_intelligence -> then a backend:
#        jarvis_server (url + key - also becomes the scan push target)
#        litellm       (any OpenAI-style hosted model - url + key + model)
#        ollama        (local - url + key + model)
#   2-4. claude / cursor / codex -> the AI assistant performs the scan
#        (caution shown: sensitive project data goes to that provider)
if ([Environment]::UserInteractive) {
    Write-Host ""
    $ConfigureNow = Read-Host "Configure jarvis-graphify now (GLOBAL - applies to all your projects)? [Y/n]"
    if ($ConfigureNow -ne "n" -and $ConfigureNow -ne "N") {
        Write-Host ""
        & $VenvBin configure --global
        if ($LASTEXITCODE -ne 0) { Write-Warn "Configuration skipped - run later:  jarvis-graphify configure" }
        $Emb = Read-Host "Enable local semantic search? Downloads a small Ollama embedding model (needs Ollama). [y/N]"
        if ($Emb -eq "y" -or $Emb -eq "Y") {
            & $VenvBin configure --global --embedding-model nomic-embed-text
            if ($LASTEXITCODE -ne 0) { Write-Warn "Embedding setup skipped - run later:  jarvis-graphify configure --embedding-model nomic-embed-text" }
        }
    } else {
        Write-Step "Skipped. Configure any time:  jarvis-graphify configure"
    }
} else {
    Write-Warn "Non-interactive install - configure later with:"
    Write-Warn "  jarvis-graphify configure --global                           # guided, all projects"
    Write-Warn "  jarvis-graphify configure --mode ollama --url http://127.0.0.1:11434 --model_name qwen3:4b"
    Write-Warn "  jarvis-graphify configure --mode jarvis_server --url https://jarvis.example.com --key KEY"
}

Write-Host ""
Write-Host "  Next steps:" -ForegroundColor Cyan
Write-Host "    1. Restart PowerShell"
Write-Host "    2. Go to your project:     cd C:\path\to\your-project"
Write-Host "    3. Configure:              jarvis-graphify configure --global   (skip if done above)"
Write-Host "    4. Run the scan:           jarvis-graphify ."
Write-Host "    5. Open the graph:         start jarvis-graphify-out\graph.html"
Write-Host ""
Write-Host "  Push results to a Jarvis server:" -ForegroundColor Cyan
Write-Host "    jarvis-graphify server-config --url https://jarvis.example.com --api-key KEY"
Write-Host ""
Write-Host "  Docs and source:  https://github.com/$Repo" -ForegroundColor Cyan
Write-Host ""
