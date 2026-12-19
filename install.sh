#!/bin/sh
# Инсталира Silhouette Studio (.studio3) добавката за Inkscape.
# Трябва: Inkscape 1.x, python3, numpy, Pillow. (Node.js вече НЕ е нужен.)
set -e

HERE=$(cd "$(dirname "$0")" && pwd)
DEST="${XDG_CONFIG_HOME:-$HOME/.config}/inkscape/extensions"

echo "1) Проверки..."
fail=0
command -v inkscape >/dev/null 2>&1 || { echo "  ! Inkscape не е намерен в PATH"; fail=1; }
command -v python3  >/dev/null 2>&1 || { echo "  ! python3 липсва"; fail=1; }
python3 -c "import numpy" 2>/dev/null || { echo "  ! python3-numpy липсва — инсталирай: sudo apt install python3-numpy"; fail=1; }
python3 -c "import PIL"   2>/dev/null || { echo "  ! python3-pil (Pillow) липсва — инсталирай: sudo apt install python3-pil"; fail=1; }
python3 -c "import inkex" 2>/dev/null || echo "  (inkex не се вижда от системния python — Inkscape си има свой)"

echo "2) Добавка..."
mkdir -p "$DEST"
cp "$HERE/studio3_input.py" "$HERE/studio3_input.inx" "$DEST/"
echo "   инсталирано в $DEST"

echo "3) Проверка..."
if [ "$fail" = 0 ]; then echo "   всичко е налице"; else echo "   оправи горните забележки"; fi
echo "Готово. Затвори и отвори Inkscape; Файл > Отвори .studio3."
