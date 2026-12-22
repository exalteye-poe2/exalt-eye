#!/usr/bin/env bash
# Exalt Eye — Linux alpha launcher.
# First launch (or whenever dependencies are missing) it runs the
# same venv + pip setup as install.sh, then starts the overlay.
# Later launches go straight to the overlay when everything imports.
set -euo pipefail
cd "$(dirname "$0")"

deps_ok() {
  [ -x ".venv/bin/python" ] || return 1
  .venv/bin/python -c "import PIL, numpy, mss, pynput, Xlib, pytesseract" 2>/dev/null
}

if ! deps_ok; then
  echo "First launch: installing what's needed, this can take a minute..."
  echo "(This only happens once. System packages like Tkinter/Tesseract"
  echo "are checked by the installer — it prints what to install if any"
  echo "are missing, and never runs sudo itself.)"
  echo
  ./install.sh
  if ! deps_ok; then
    echo
    echo "Dependencies still missing after install. Re-run ./install.sh"
    echo "and read its messages, or send a screenshot of this window to"
    echo "exalteye@muse.ai"
    exit 1
  fi
fi
exec .venv/bin/python overlay.py "$@"
