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

EXTRA_PATH="/Library/Frameworks/Python.framework/Versions/3.11/bin:/opt/homebrew/bin:/usr/local/bin"

elegir_python() {
  local cand
  local candidatos=(
    "/Library/Frameworks/Python.framework/Versions/3.11/bin/python3"
    "/opt/homebrew/bin/python3"
    "/usr/local/bin/python3"
    "$(command -v python3 2>/dev/null || true)"
  )
  # Priorizar Python >= 3.10 con python-docx instalado
  for cand in "${candidatos[@]}"; do
    [ -n "$cand" ] && [ -x "$cand" ] || continue
    if "$cand" -c 'import sys, docx; sys.exit(0 if sys.version_info >= (3, 10) else 1)' >/dev/null 2>&1; then
      echo "$cand"
      return 0
    fi
  done
  # Respaldo: cualquier Python >= 3.10
  for cand in "${candidatos[@]}"; do
    [ -n "$cand" ] && [ -x "$cand" ] || continue
    if "$cand" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' >/dev/null 2>&1; then
      echo "$cand"
      return 0
    fi
  done
  command -v python3
}

PYTHON_BIN="$(elegir_python)"
if [ -z "$PYTHON_BIN" ]; then
  echo "No se encontró python3." >&2
  exit 1
fi

as_escape() {
  local s="$1"
  s="${s//\\/\\\\}"
  s="${s//\"/\\\"}"
  printf '%s' "$s"
}

REPO_AS="$(as_escape "$REPO_DIR")"
PY_AS="$(as_escape "$PYTHON_BIN")"
PATH_AS="$(as_escape "$EXTRA_PATH")"

TMP_SCPT="$(mktemp /tmp/preparador_XXXXXX.applescript)"
cat > "$TMP_SCPT" <<EOF
on lanzarApp(argsTexto)
  set logFile to "/tmp/preparador_material.log"
  set cmd to "export PATH=" & quoted form of "$PATH_AS" & ":\$PATH; " & ¬
    "cd " & quoted form of "$REPO_AS" & " && " & ¬
    "(" & quoted form of "$PY_AS" & " app.py" & argsTexto & " </dev/null >" & quoted form of logFile & " 2>&1 & pid=\$!; " & ¬
    "sleep 0.8; " & ¬
    "if kill -0 \$pid 2>/dev/null || /usr/bin/curl -sf --max-time 1 http://127.0.0.1:8766/api/ping >/dev/null 2>&1; then " & ¬
    "echo OK; else tail -n 15 " & quoted form of logFile & " 2>/dev/null || echo 'Error al iniciar.'; fi)"
  try
    set res to do shell script cmd
  on error errMsg
    display alert "No se pudo abrir Preparador Material" message errMsg as critical
    return
  end try
  if res is not "OK" then
    display alert "No se pudo abrir Preparador Material" message res as critical
  end if
end lanzarApp

on run
  lanzarApp("")
end run

on open droppedItems
  set args to ""
  repeat with anItem in droppedItems
    set args to args & " " & quoted form of (POSIX path of anItem)
  end repeat
  lanzarApp(args)
end open
EOF

osacompile -o "$DEST" "$TMP_SCPT"
rm -f "$TMP_SCPT"
codesign --force --deep --sign - "$DEST" >/dev/null 2>&1 || true

echo "✅ App creada en: $DEST (Python: $PYTHON_BIN)"
echo "   Puedes arrastrarla al Dock o abrirla con doble clic (también acepta soltar archivos/carpetas encima)."
