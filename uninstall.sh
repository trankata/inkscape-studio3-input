#!/usr/bin/env bash
set -euo pipefail
DEST="${XDG_CONFIG_HOME:-$HOME/.config}/inkscape/extensions"
rm -f "$DEST/studio3_input.py" "$DEST/studio3_input.inx"
echo "Removed the .studio3 input extension from $DEST"
