#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
# build_release.sh — rebuild the jarvis-graphify wheel and copy to release/dist/
#
# Run this from the repo root after making code changes:
#   bash release/build_release.sh
# ─────────────────────────────────────────────────────────────────────────────
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
PKG_DIR="$REPO_ROOT/jarvis_graphify"   # folder containing pyproject.toml
OUT_DIR="$SCRIPT_DIR/dist"

GREEN='\033[0;32m'; RED='\033[0;31m'; NC='\033[0m'
info()  { echo -e "${GREEN}[build]${NC} $*"; }
error() { echo -e "${RED}[error]${NC} $*"; exit 1; }

# ── Sanity checks ─────────────────────────────────────────────────────────
[ -f "$PKG_DIR/pyproject.toml" ] \
  || error "pyproject.toml not found at $PKG_DIR — are you running from the repo root?"

# ── Detect Python ─────────────────────────────────────────────────────────
PYTHON=""
for cmd in python3.12 python3.11 python3.10 python3.9 python3 python; do
    if command -v "$cmd" &>/dev/null; then
        ver=$("$cmd" -c "import sys; print(sys.version_info >= (3,9))" 2>/dev/null)
        if [ "$ver" = "True" ]; then PYTHON="$cmd"; break; fi
    fi
done
[ -z "$PYTHON" ] && error "Python 3.9+ not found."
info "Using $($PYTHON --version)"

# ── Ensure build tool is available (use a temp venv to avoid externally-managed-env errors) ──
BUILD_VENV="$REPO_ROOT/.build-venv"
if [ ! -f "$BUILD_VENV/bin/python" ]; then
    info "Creating build venv at $BUILD_VENV …"
    "$PYTHON" -m venv "$BUILD_VENV"
fi
BUILD_PY="$BUILD_VENV/bin/python"
"$BUILD_VENV/bin/pip" install --upgrade pip build --quiet

# ── Clean old wheels ──────────────────────────────────────────────────────
mkdir -p "$OUT_DIR"
rm -f "$OUT_DIR"/*.whl
info "Cleaned $OUT_DIR"

# ── Build ─────────────────────────────────────────────────────────────────
info "Building wheel from $PKG_DIR …"
"$BUILD_PY" -m build --wheel --outdir "$OUT_DIR" "$PKG_DIR"

WHEEL=$(ls "$OUT_DIR"/*.whl 2>/dev/null | head -1)
[ -z "$WHEEL" ] && error "Build succeeded but no wheel found in $OUT_DIR"

info "✓ Wheel ready: $WHEEL"
echo ""
echo "  Install it locally:   pip install \"$WHEEL\""
echo "  Ship it offline:      copy the wheel next to install.ps1 in a dist/"
echo "                        folder; the installer prefers a local wheel."
echo "  Publish it:           see docs/DISTRIBUTION.md"
echo ""
