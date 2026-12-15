#!/bin/bash
# Crea una app nativa "Preparador Material.app" para macOS (doble clic o arrastrar archivos/carpetas al ícono).
set -euo pipefail

REPO_DIR="$(cd "$(dirname "$0")" && pwd)"
DEST="${1:-$HOME/Applications/Preparador Material.app}"
mkdir -p "$(dirname "$DEST")"
rm -rf "$DEST"

if ! command -v osacompile >/dev/null 2>&1; then
  echo "Este instalador solo corre en macOS (requiere osacompile)." >&2
  exit 1
fi

TMP_SCPT="$(mktemp /tmp/preparador_XXXXXX.applescript)"
cat > "$TMP_SCPT" <<EOF
on run
  do shell script "cd " & quoted form of "$REPO_DIR" & " && (python3 app.py >/tmp/preparador_material.log 2>&1 &)"
end run

on open droppedItems
  set args to ""
  repeat with anItem in droppedItems
    set args to args & " " & quoted form of (POSIX path of anItem)
  end repeat
  do shell script "cd " & quoted form of "$REPO_DIR" & " && (python3 app.py" & args & " >/tmp/preparador_material.log 2>&1 &)"
end open
EOF

osacompile -o "$DEST" "$TMP_SCPT"
rm -f "$TMP_SCPT"

echo "✅ App creada en: $DEST"
echo "   Puedes arrastrarla al Dock o abrirla con doble clic (también acepta soltar archivos/carpetas encima)."
