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
echo "Restart Inkscape, then File > Import / Open a .studio3 file."
if ! command -v node >/dev/null 2>&1 && ! command -v nodejs >/dev/null 2>&1; then
  echo "WARNING: node is not on PATH; studio3svg needs Node.js 22+." >&2
fi
if [ ! -f "${STUDIO3SVG:-$HOME/.local/share/studio3svg/bin/studio3svg.js}" ]; then
  echo "WARNING: studio3svg CLI not found. Set STUDIO3SVG or install it:" >&2
  echo "  git clone https://github.com/zaydmulani09/studio3svg ~/.local/share/studio3svg" >&2
fi
