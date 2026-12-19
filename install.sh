#!/usr/bin/env bash
# Install the Inkscape .studio3 import extension.
set -euo pipefail
HERE="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
DEST="${XDG_CONFIG_HOME:-$HOME/.config}/inkscape/extensions"
mkdir -p "$DEST"
cp -v "$HERE/studio3_input.py" "$DEST/"
cp -v "$HERE/studio3_input.inx" "$DEST/"
echo
echo "Installed into $DEST"

# --- checks ---------------------------------------------------------------
fail=0
command -v inkscape >/dev/null 2>&1 || { echo "WARNING: inkscape not on PATH." >&2; fail=1; }
if command -v node >/dev/null 2>&1 || command -v nodejs >/dev/null 2>&1; then
  NODE=$(command -v node || command -v nodejs)
  NV=$("$NODE" -p "process.versions.node.split('.')[0]" 2>/dev/null || echo 0)
  [ "${NV:-0}" -ge 22 ] || { echo "WARNING: Node.js is v$NV; 22+ is required." >&2; fail=1; }
else
  echo "WARNING: Node.js not found; install Node.js 22+ (e.g. via your package manager or nvm)." >&2
  fail=1
fi
PYBIN=$(command -v python3 || true)
if [ -n "$PYBIN" ]; then
  "$PYBIN" -c "import numpy" 2>/dev/null || { echo "WARNING: python3-numpy missing - images will not appear (contours only)." >&2; fail=1; }
  "$PYBIN" -c "import PIL"   2>/dev/null || { echo "WARNING: python3-pil (Pillow) missing - PNG/JPEG sizes cannot be read." >&2; fail=1; }
else
  echo "WARNING: python3 not found." >&2; fail=1
fi
if [ ! -f "${STUDIO3SVG:-$HOME/.local/share/studio3svg/bin/studio3svg.js}" ]; then
  echo "WARNING: studio3svg CLI not found. Install it with:" >&2
  echo "  git clone https://github.com/zaydmulani09/studio3svg ~/.local/share/studio3svg" >&2
  echo "or point STUDIO3SVG at bin/studio3svg.js." >&2
  fail=1
fi
echo
if [ "$fail" = 0 ]; then
  echo "All dependencies found."
else
  echo "Fix the warnings above, then restart Inkscape."
fi
echo "Restart Inkscape, then File > Import / Open a .studio3 file."
