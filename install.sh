#!/usr/bin/env bash
#
# Installs FocusReader into ~/.local/share and registers a desktop entry.
# Re-running performs a clean reinstall. Settings and bookmarks live in
# ~/.config/focus-reader and are never touched.

set -euo pipefail

APP_NAME="Focus Reader"
APP_ID="focus-reader"
SOURCE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INSTALL_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/$APP_ID"
DESKTOP_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
DESKTOP_FILE="$DESKTOP_DIR/$APP_ID.desktop"

GREEN='\033[0;32m'
RED='\033[0;31m'
NC='\033[0m'

info() { echo -e "${GREEN}==>${NC} $1"; }
fail() { echo -e "${RED}Error:${NC} $1" >&2; exit 1; }

# --- Preflight ---------------------------------------------------------
command -v python3 >/dev/null 2>&1 || fail "python3 is required but not installed."

python3 -c "import tkinter" 2>/dev/null || fail \
"Python's tkinter module is missing.
  Debian/Ubuntu: sudo apt install python3-tk
  Fedora:        sudo dnf install python3-tkinter
  Arch:          sudo pacman -S tk"

python3 -m venv --help >/dev/null 2>&1 || fail \
"Python's venv module is missing (Debian/Ubuntu: sudo apt install python3-venv)."

info "Installing $APP_NAME to $INSTALL_DIR"

# --- Copy application files -------------------------------------------
# Explicit allowlist: a bare `cp -r *` drags the source venv, __pycache__
# directories and local settings into the install.
rm -rf "$INSTALL_DIR"
mkdir -p "$INSTALL_DIR"

for item in main.py requirements.txt README.md core ui config assets; do
    [ -e "$SOURCE_DIR/$item" ] || fail "Missing required file: $item"
    cp -r "$SOURCE_DIR/$item" "$INSTALL_DIR/"
done
find "$INSTALL_DIR" -name '__pycache__' -type d -prune -exec rm -rf {} + 2>/dev/null || true

# --- Virtual environment ----------------------------------------------
info "Creating virtual environment..."
python3 -m venv "$INSTALL_DIR/venv"

VENV_PY="$INSTALL_DIR/venv/bin/python"
SITE_PACKAGES="$("$VENV_PY" -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')"

info "Installing dependencies..."
export PIP_DISABLE_PIP_VERSION_CHECK=1
"$INSTALL_DIR/venv/bin/pip" install --quiet --no-cache-dir \
    -r "$INSTALL_DIR/requirements.txt" || fail "Dependency installation failed."

SIZE_BEFORE="$(du -sm "$INSTALL_DIR" | cut -f1)"

# --- Slim the installation --------------------------------------------
# A stock venv is ~28MB, but almost none of that is the application (the
# source is ~84KB) -- the dependencies dominate. Only two kinds of thing are
# removed here, both safe by construction rather than by inspection:
#
#   1. Whole packages nothing imports at runtime (pip, setuptools).
#   2. Files that cannot be imported at all -- C headers, Cython sources and
#      type stubs, which exist to build against a library, never to run it.
#
# Deliberately NOT done, because stability beats the extra megabytes:
#   * Deleting parts of lxml (objectify, isoschematron) would save ~3.4MB,
#     but reaching inside a dependency only holds until EbookLib changes
#     which submodules it touches -- and it would fail at runtime, on a
#     reader's book, not here.
#   * Compiling with -OO would save ~0.2MB by stripping docstrings, but it
#     also disables assert statements throughout lxml and bs4, which can
#     turn a loud failure into a silently wrong one. Not worth 0.2MB.
if [ "${FOCUSREADER_NO_SLIM:-}" = "1" ]; then
    info "Skipping slimming (FOCUSREADER_NO_SLIM=1)."
else
    info "Slimming installation..."

    # Build-time tooling; nothing imports it at runtime. Over half the
    # footprint on its own, and removing a package we never import cannot
    # change how the app behaves.
    rm -rf "$SITE_PACKAGES"/pip "$SITE_PACKAGES"/pip-*.dist-info \
           "$SITE_PACKAGES"/pkg_resources \
           "$SITE_PACKAGES"/setuptools "$SITE_PACKAGES"/setuptools-*.dist-info \
           "$INSTALL_DIR"/venv/bin/pip*

    # Not Python: headers and Cython sources are for compiling against lxml,
    # and .pyi stubs are for editors. None can be imported.
    find "$SITE_PACKAGES" \
        \( -name '*.pxd' -o -name '*.pxi' -o -name '*.pyx' \
           -o -name '*.h' -o -name '*.c' -o -name '*.pyi' \) -delete

    # Precompile so the first launch is not spent compiling. Plain bytecode,
    # matching how the launcher runs, so nothing is regenerated later.
    "$VENV_PY" -m compileall -q "$SITE_PACKAGES" >/dev/null 2>&1 || true
    "$VENV_PY" -m compileall -q "$INSTALL_DIR/core" "$INSTALL_DIR/ui" \
        "$INSTALL_DIR/config" "$INSTALL_DIR/main.py" >/dev/null 2>&1 || true
fi

# --- Verify the slimmed tree ------------------------------------------
# Pruning a dependency's internals is the kind of change that breaks at
# runtime rather than at install time, so prove the app still imports and
# can parse a book before we hand the user a launcher.
info "Verifying installation..."
( cd "$INSTALL_DIR" && "$VENV_PY" -W error::UserWarning -c "
import sys
from lxml import etree, html          # EbookLib's hard requirements
from ebooklib import epub
from bs4 import BeautifulSoup
import soupsieve
assert BeautifulSoup('<p class=x>hi</p>', 'html.parser').select('p.x')
import core.parser, core.engine, config.settings   # noqa: F401
print('   dependencies and application import cleanly')
" ) || fail "Post-install verification failed. The installation is not usable.
  Re-run with FOCUSREADER_NO_SLIM=1 to install without slimming."

SIZE_AFTER="$(du -sm "$INSTALL_DIR" | cut -f1)"
info "Installed size: ${SIZE_AFTER}MB (from ${SIZE_BEFORE}MB before slimming)."

# --- Desktop entry -----------------------------------------------------
info "Creating desktop entry..."
mkdir -p "$DESKTOP_DIR"
cat > "$DESKTOP_FILE" << EOF
[Desktop Entry]
Version=1.0
Type=Application
Name=$APP_NAME
GenericName=Speed Reader
Comment=Read books word-by-word with RSVP speed reading
Exec=$INSTALL_DIR/venv/bin/python $INSTALL_DIR/main.py %f
Icon=$INSTALL_DIR/assets/logo.png
Terminal=false
Categories=Education;Utility;Viewer;
MimeType=application/epub+zip;text/html;text/plain;
StartupNotify=true
EOF
chmod +x "$DESKTOP_FILE"

if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$DESKTOP_DIR" 2>/dev/null || true
fi

info "Success! Search for '$APP_NAME' in your applications menu."
echo "    Uninstall with: rm -rf '$INSTALL_DIR' '$DESKTOP_FILE'"
