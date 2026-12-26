#!/bin/bash
# Instala en ~/Applications/ las apps nativas de macOS para las herramientas locales de mch-material.
set -euo pipefail

REPO_DIR="$(cd "$(dirname "$0")/.." && pwd)"
APPS_DIR="${1:-$HOME/Applications}"
mkdir -p "$APPS_DIR"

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
  for cand in "${candidatos[@]}"; do
    [ -n "$cand" ] && [ -x "$cand" ] || continue
    if "$cand" -c 'import sys, docx; sys.exit(0 if sys.version_info >= (3, 10) else 1)' >/dev/null 2>&1; then
      echo "$cand"
      return 0
    fi
  done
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

# 1. Preparador Material.app
"$REPO_DIR/app-ordenar-material/instalar_app_macos.sh" "$APPS_DIR/Preparador Material.app"

# 2. Banco de Bloques.app
BLOQUES_APP="$APPS_DIR/Banco de Bloques.app"
rm -rf "$BLOQUES_APP"
TMP_BLOQUES="$(mktemp /tmp/bloques_XXXXXX.applescript)"
cat > "$TMP_BLOQUES" <<EOF
on run
  set logFile to "/tmp/banco_bloques.log"
  set cmd to "export PATH=" & quoted form of "$PATH_AS" & ":\$PATH; " & ¬
    "if /usr/bin/curl -sf --max-time 1 http://127.0.0.1:8765/ >/dev/null 2>&1; then " & ¬
    "/usr/bin/open http://localhost:8765 && echo OK; " & ¬
    "else cd " & quoted form of "$REPO_AS" & " && " & ¬
    "(" & quoted form of "$PY_AS" & " bloques/bloques.py abrir </dev/null >" & quoted form of logFile & " 2>&1 & pid=\$!; " & ¬
    "sleep 0.8; " & ¬
    "if kill -0 \$pid 2>/dev/null || /usr/bin/curl -sf --max-time 1 http://127.0.0.1:8765/ >/dev/null 2>&1; then " & ¬
    "echo OK; else tail -n 15 " & quoted form of logFile & " 2>/dev/null || echo 'Error al iniciar.'; fi); fi"
  try
    set res to do shell script cmd
  on error errMsg
    display alert "No se pudo abrir Banco de Bloques" message errMsg as critical
    return
  end try
  if res is not "OK" then
    display alert "No se pudo abrir Banco de Bloques" message res as critical
  end if
end run
EOF
osacompile -o "$BLOQUES_APP" "$TMP_BLOQUES"
rm -f "$TMP_BLOQUES"
codesign --force --deep --sign - "$BLOQUES_APP" >/dev/null 2>&1 || true
echo "✅ App creada en: $BLOQUES_APP (Python: $PYTHON_BIN)"

# 3. Panel Evaluaciones.app (si existe evaluaciones/panel.py)
if [ -f "$REPO_DIR/evaluaciones/panel.py" ]; then
  PANEL_APP="$APPS_DIR/Panel Evaluaciones.app"
  rm -rf "$PANEL_APP"
  TMP_PANEL="$(mktemp /tmp/panel_eval_XXXXXX.applescript)"
  cat > "$TMP_PANEL" <<EOF
on run
  set logFile to "/tmp/panel_evaluaciones.log"
  set cmd to "export PATH=" & quoted form of "$PATH_AS" & ":\$PATH; " & ¬
    "cd " & quoted form of "$REPO_AS" & " && " & ¬
    quoted form of "$PY_AS" & " evaluaciones/panel.py --abrir </dev/null >" & quoted form of logFile & " 2>&1"
  try
    do shell script cmd
  on error errMsg
    set detalle to errMsg
    try
      set detalle to do shell script "tail -n 15 " & quoted form of logFile & " 2>/dev/null"
    end try
    if detalle is "" then set detalle to errMsg
    display alert "No se pudo abrir Panel Evaluaciones" message detalle as critical
  end try
end run
EOF
  osacompile -o "$PANEL_APP" "$TMP_PANEL"
  rm -f "$TMP_PANEL"
  codesign --force --deep --sign - "$PANEL_APP" >/dev/null 2>&1 || true
  echo "✅ App creada en: $PANEL_APP (Python: $PYTHON_BIN)"
fi
