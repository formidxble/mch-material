"""Pequeña app local para macOS: mesa de preparación + conexión directa a Google Drive (API).

Uso:
    python3 app.py [archivos_o_carpetas...]
    python3 -m revisor.app [archivos_o_carpetas...]

Corre un servidor local (127.0.0.1) y abre una interfaz con:
- Drag & drop de archivos y carpetas descargadas de internet + diálogo nativo de Finder.
- Conexión directa a la API de Google Drive (nube): explora carpetas de Drive, lee también
  Google Docs/Sheets/Slides nativos, sube archivos nuevos y mueve/renombra archivos de Drive.
- Revisión local (0 tokens), paquete compacto para IA y aplicación automática del JSONL.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import drive_api
from .cli import detectar_drive_macos
from .extraer import EXTENSIONES
from .metadatos import catalogo
from .preparador import (
    analizar_archivo,
    aplicar_decision_ia,
    aplicar_decision_ia_en_bandeja,
    exportar_paquete,
    generar_prompt_ia,
    ruta_drive_sugerida,
)
from .reporte import CAT_LABEL


def _cargar_diccionario():
    try:
        from spellchecker import SpellChecker  # type: ignore
        return SpellChecker(language="es")
    except Exception:
        return None


def _detectar_banco_drive() -> str | None:
    p = detectar_drive_macos()
    if not p:
        return None
    if os.path.basename(p) in ("archivos", "Material"):
        return os.path.dirname(p)
    return p


class EstadoApp:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.items: dict[str, dict] = {}
        self.orden: list[str] = []
        self.dic = _cargar_diccionario()
        self.inbox_dir = tempfile.mkdtemp(prefix="preparador_material_")
        self.ultimo_export: dict | None = None
        self.drive_raiz = _detectar_banco_drive()

    def _registrar(self, it: dict) -> dict:
        with self.lock:
            if it["id"] not in self.items:
                self.orden.append(it["id"])
            self.items[it["id"]] = it
        return self._publico(it)

    def agregar_rutas(self, rutas: list[str]) -> list[dict]:
        archivos: list[str] = []
        for r in rutas:
            r = os.path.abspath(os.path.expanduser(r))
            if os.path.isdir(r):
                for dp, dns, fns in os.walk(r):
                    dns[:] = [d for d in dns if not d.startswith(".")]
                    for f in sorted(fns):
                        if f.startswith(("~$", ".")):
                            continue
                        if os.path.splitext(f)[1].lower() in EXTENSIONES:
                            archivos.append(os.path.join(dp, f))
            elif os.path.isfile(r) and os.path.splitext(r)[1].lower() in EXTENSIONES:
                archivos.append(r)
        return [self._registrar(analizar_archivo(a, os.path.basename(a), self.dic)) for a in archivos]

    def agregar_subido(self, nombre: str, contenido: bytes) -> dict | None:
        ext = os.path.splitext(nombre)[1].lower()
        if ext not in EXTENSIONES:
            return None
        seguro = os.path.basename(nombre)
        dst = os.path.join(self.inbox_dir, f"{int(time.time() * 1000)}_{seguro}")
        with open(dst, "wb") as f:
            f.write(contenido)
        return self._registrar(analizar_archivo(dst, seguro, self.dic))

    def agregar_desde_drive(self, file_ids: list[str]) -> dict:
        cargados, errores = 0, []
        for fid in file_ids:
            try:
                local_path, meta = drive_api.descargar_para_analisis(fid, self.inbox_dir)
                it = analizar_archivo(
                    local_path,
                    nombre_original=meta["nombre_exportado"],
                    diccionario=self.dic,
                    drive_id=meta["id"],
                    drive_parents=meta.get("parents") or [],
                    google_nativo=meta.get("google_nativo", False),
                )
                self._registrar(it)
                cargados += 1
            except Exception as e:
                errores.append(f"{fid}: {e}")
        return {"cargados": cargados, "errores": errores}

    def _publico(self, it: dict) -> dict:
        return {k: v for k, v in it.items() if k != "_texto"}

    def lista(self) -> list[dict]:
        with self.lock:
            return [self._publico(self.items[i]) for i in self.orden if i in self.items]

    def actualizar(self, iid: str, cambios: dict) -> dict | None:
        with self.lock:
            it = self.items.get(iid)
            if not it:
                return None
            for k in ("curso", "asignatura", "unidad", "tipo", "nombre_limpio", "incluir"):
                if k in cambios:
                    it[k] = cambios[k]
            it["ruta_drive"] = ruta_drive_sugerida(it["curso"], it["asignatura"], it["unidad"])
            it["confianza"] = "alta" if (it["curso"] and it["asignatura"]) else "revisar"
            return self._publico(it)

    def quitar(self, iid: str) -> None:
        with self.lock:
            self.items.pop(iid, None)
            if iid in self.orden:
                self.orden.remove(iid)

    def limpiar(self) -> None:
        with self.lock:
            self.items.clear()
            self.orden.clear()

    def exportar(self, destino: str, copiar_archivos: bool = True) -> dict:
        with self.lock:
            todos = [self.items[i] for i in self.orden if i in self.items]
        res = exportar_paquete(todos, os.path.expanduser(destino), solo_incluidos=True, copiar_archivos=copiar_archivos)
        self.ultimo_export = res
        return res

    def prompt_ia(self) -> str:
        with self.lock:
            todos = [self.items[i] for i in self.orden if i in self.items]
        return generar_prompt_ia(todos)

    def aplicar_ia(self, jsonl: str, destino_local: str = "") -> dict:
        with self.lock:
            res_mem = aplicar_decision_ia_en_bandeja(self.items, jsonl)
        if destino_local and os.path.exists(os.path.join(destino_local, "manifiesto.json")):
            res_disk = aplicar_decision_ia(destino_local, jsonl)
            res_mem["movidos_local"] = res_disk["movidos"]
        return res_mem

    def enviar_a_drive_api(self, raiz_id: str, mover_existentes: bool = True) -> dict:
        with self.lock:
            todos = [self.items[i] for i in self.orden if i in self.items]
        return drive_api.enviar_items_a_drive(todos, raiz_id, mover_existentes=mover_existentes)


def _dialogo_macos(tipo: str) -> list[str]:
    if sys.platform != "darwin":
        return []
    if tipo == "carpeta":
        script = 'POSIX path of (choose folder with prompt "Elige la carpeta con el material descargado")'
    elif tipo == "destino":
        script = 'POSIX path of (choose folder with prompt "Elige dónde guardar la carpeta preparada para Drive")'
    else:
        script = (
            'set fs to choose file with prompt "Elige los archivos de material docente" with multiple selections allowed\n'
            'set out to ""\n'
            'repeat with f in fs\n'
            '  set out to out & (POSIX path of f) & linefeed\n'
            'end repeat\n'
            'return out'
        )
    r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
    if r.returncode != 0:
        return []
    return [l.strip() for l in r.stdout.splitlines() if l.strip()]


HTML_APP = r"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Preparador de Material Docente</title>
<style>
:root{
  --bg:#f5f6f8;--card:#ffffff;--ink:#111827;--muted:#6b7280;--line:#e5e7eb;
  --accent:#2563eb;--accent-h:#1d4ed8;--crit:#dc2626;--crit-bg:#fef2f2;
  --mod:#d97706;--mod-bg:#fffbeb;--ok:#16a34a;--ok-bg:#f0fdf4;--ia:#7c3aed;--ia-bg:#f5f3ff;
  --drv:#0f766e;--drv-bg:#f0fdfa;
}
*{box-sizing:border-box}
body{margin:0;font-family:-apple-system,BlinkMacSystemFont,"SF Pro Text","Segoe UI",sans-serif;background:var(--bg);color:var(--ink);line-height:1.45}
header{background:linear-gradient(135deg,#0f172a,#1e293b);color:#fff;padding:16px 24px;display:flex;align-items:center;justify-content:space-between;gap:16px;flex-wrap:wrap}
header h1{margin:0;font-size:18px;font-weight:700;letter-spacing:-.01em}
header .sub{font-size:12px;color:#cbd5e1;margin-top:2px}
main{max-width:1360px;margin:0 auto;padding:18px 20px 80px}
.dropzone{background:var(--card);border:2px dashed #93c5fd;border-radius:14px;padding:22px;text-align:center;transition:.15s;margin-bottom:14px}
.dropzone.over{background:#eff6ff;border-color:var(--accent);transform:scale(1.005)}
.dropzone h2{margin:0 0 6px;font-size:16px}
.dropzone p{margin:0 0 14px;font-size:13px;color:var(--muted)}
.btn-row{display:flex;gap:8px;justify-content:center;flex-wrap:wrap}
.btn{font-size:13px;font-weight:600;padding:8px 14px;border-radius:8px;border:1px solid var(--line);background:#fff;color:var(--ink);cursor:pointer;display:inline-flex;align-items:center;gap:6px}
.btn:hover{background:#f3f4f6}
.btn.primary{background:var(--accent);color:#fff;border-color:var(--accent)}
.btn.primary:hover{background:var(--accent-h)}
.btn.ia{background:var(--ia);color:#fff;border-color:var(--ia)}
.btn.ia:hover{background:#6d28d9}
.btn.ok{background:var(--ok);color:#fff;border-color:var(--ok)}
.btn.drv{background:var(--drv);color:#fff;border-color:var(--drv)}
.btn.drv:hover{background:#115e59}
.btn.sm{font-size:12px;padding:5px 10px}
.btn:disabled{opacity:.5;cursor:not-allowed}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:10px;margin-bottom:16px}
.kpi{background:var(--card);border:1px solid var(--line);border-radius:11px;padding:12px 14px}
.kpi .v{font-size:22px;font-weight:700}
.kpi .l{font-size:12px;color:var(--muted)}
.kpi.crit .v{color:var(--crit)} .kpi.mod .v{color:var(--mod)} .kpi.ok .v{color:var(--ok)} .kpi.acc .v{color:var(--accent)}
.panel{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px;margin-bottom:14px}
.panel h3{margin:0 0 10px;font-size:15px}
.drive-panel{background:var(--drv-bg);border:1px solid #99f6e4;border-radius:12px;padding:14px 16px;margin-bottom:14px}
.drive-list{background:#fff;border:1px solid var(--line);border-radius:9px;max-height:290px;overflow:auto;margin-top:10px}
.drive-row{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:7px 12px;border-bottom:1px solid #f1f5f9;font-size:13px}
.drive-row:hover{background:#f8fafc}
.drive-row.folder{cursor:pointer;font-weight:600;color:#0f172a}
.item{background:var(--card);border:1px solid var(--line);border-radius:11px;margin-bottom:10px;overflow:hidden}
.item.sev-critico{border-left:4px solid var(--crit)}
.item.sev-moderado{border-left:4px solid var(--mod)}
.item.sev-limpio{border-left:4px solid var(--ok)}
.item.excluded{opacity:.55}
.item-top{padding:10px 14px;display:grid;grid-template-columns:28px 1fr auto;gap:10px;align-items:start}
.item-grid{display:grid;grid-template-columns:1.5fr 1fr 1.2fr .9fr .9fr;gap:8px;margin-top:8px}
@media(max-width:960px){.item-grid{grid-template-columns:1fr 1fr}}
input[type=text],select,textarea{width:100%;padding:6px 8px;border:1px solid var(--line);border-radius:7px;font-size:12.5px;background:#fff;color:var(--ink);font-family:inherit}
label.lbl{display:block;font-size:10.5px;color:var(--muted);margin-bottom:2px;font-weight:600;text-transform:uppercase;letter-spacing:.02em}
.route{font-size:12px;color:#334155;background:#f1f5f9;padding:3px 8px;border-radius:6px;display:inline-block;margin-top:6px;font-family:ui-monospace,SFMono-Regular,Menlo,monospace}
.badges{display:flex;gap:5px;flex-wrap:wrap;justify-content:flex-end}
.badge{font-size:11px;font-weight:600;padding:2px 8px;border-radius:99px;white-space:nowrap}
.b-critico{background:var(--crit-bg);color:var(--crit)}
.b-moderado{background:var(--mod-bg);color:var(--mod)}
.b-limpio{background:var(--ok-bg);color:var(--ok)}
.b-revisar{background:#fef3c7;color:#92400e}
.b-alta{background:#dcfce7;color:#166534}
.b-pii{background:#991b1b;color:#fff}
.b-drv{background:#ccfbf1;color:#115e59}
.details{display:none;border-top:1px solid var(--line);padding:10px 14px;background:#fafbfc;font-size:12.5px}
.item.open .details{display:block}
.finding{padding:7px 9px;border-radius:7px;margin-bottom:6px;border:1px solid var(--line);background:#fff}
.finding.critico{border-left:3px solid var(--crit);background:var(--crit-bg)}
.finding.moderado{border-left:3px solid var(--mod);background:var(--mod-bg)}
.finding.info{border-left:3px solid #0284c7;background:#f0f9ff}
.extracto{background:#fff;border:1px solid var(--line);border-radius:7px;padding:8px;font-family:ui-monospace,Menlo,monospace;font-size:11.5px;white-space:pre-wrap;max-height:140px;overflow:auto;color:#334155;margin-top:6px}
.export-bar{display:grid;grid-template-columns:1fr auto;gap:12px;align-items:end}
@media(max-width:860px){.export-bar{grid-template-columns:1fr}}
.toast{position:fixed;bottom:20px;right:20px;background:#0f172a;color:#fff;padding:10px 16px;border-radius:10px;font-size:13px;box-shadow:0 8px 24px rgba(0,0,0,.2);display:none;z-index:99}
.hidden{display:none}
.result-box{background:var(--ok-bg);border:1px solid #bbf7d0;border-radius:10px;padding:12px 14px;margin-top:12px;font-size:13px}
.ia-box{background:var(--ia-bg);border:1px solid #ddd6fe;border-radius:12px;padding:14px 16px;margin-top:14px}
.setup-box{background:#fff;border:1px solid #99f6e4;border-radius:9px;padding:12px 14px;margin-top:10px;font-size:12.5px}
.spinner{display:inline-block;width:14px;height:14px;border:2px solid #cbd5e1;border-top-color:var(--accent);border-radius:50%;animation:sp .7s linear infinite}
@keyframes sp{to{transform:rotate(360deg)}}
</style>
</head>
<body>
<header>
  <div>
    <h1>Preparador de Material Docente</h1>
    <div class="sub">Revisa, limpia y clasifica tus descargas o archivos directo desde Google Drive (0 tokens) antes de pasar a la IA</div>
  </div>
  <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
    <span id="status" class="sub"></span>
    <span id="driveBadge" class="badge b-drv hidden"></span>
    <button class="btn sm drv" onclick="toggleDrivePanel()">☁️ Explorar Google Drive</button>
    <button class="btn sm" onclick="limpiarBandeja()">Vaciar bandeja</button>
  </div>
</header>

<main>
  <!-- Panel Explorador de Google Drive (API en la nube) -->
  <div id="drivePanel" class="drive-panel hidden">
    <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap">
      <h3 style="margin:0;color:#115e59">☁️ Google Drive en la nube (lee también Google Docs, Sheets y Slides)</h3>
      <div style="display:flex;gap:6px;align-items:center">
        <span id="driveUser" style="font-size:12px;color:#115e59"></span>
        <button class="btn sm hidden" id="btnDesconectarDrive" onclick="desconectarDrive()">Desconectar</button>
        <button class="btn sm" onclick="toggleDrivePanel(false)">Cerrar</button>
      </div>
    </div>

    <div id="driveSetup" class="setup-box hidden"></div>

    <div id="driveBrowser" class="hidden" style="margin-top:10px">
      <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
        <div id="driveShortcuts" style="display:flex;gap:6px;flex-wrap:wrap"></div>
        <div style="flex:1;min-width:220px;display:flex;gap:6px">
          <input id="driveUrlInput" type="text" placeholder="O pega un enlace / ID de carpeta de Google Drive…">
          <button class="btn sm drv" onclick="abrirCarpetaDrive(document.getElementById('driveUrlInput').value)">Abrir</button>
        </div>
      </div>
      <div style="display:flex;justify-content:space-between;align-items:center;margin-top:10px;flex-wrap:wrap;gap:8px">
        <div id="driveBreadcrumb" style="font-size:13px;font-weight:600;color:#0f172a"></div>
        <div style="display:flex;gap:6px">
          <button class="btn sm" onclick="seleccionarTodosDrive(true)">Marcar todos</button>
          <button class="btn sm" onclick="seleccionarTodosDrive(false)">Ninguno</button>
          <button class="btn sm drv" onclick="cargarSeleccionDrive()">⬇ Analizar seleccionados en la bandeja</button>
        </div>
      </div>
      <div id="driveList" class="drive-list"></div>
    </div>
  </div>

  <div id="drop" class="dropzone">
    <h2>Arrastra aquí archivos o carpetas locales, o cárgalos directo desde Google Drive</h2>
    <p>Soporta <strong>.docx, .doc, .pdf, .pptx, .xlsx, .odt</strong> y vía Drive también <strong>Google Docs, Sheets y Slides</strong></p>
    <div class="btn-row">
      <button class="btn primary" onclick="elegirArchivos()">+ Elegir archivos</button>
      <button class="btn" id="btnCarpeta" onclick="elegirCarpeta()">📁 Elegir carpeta</button>
      <button class="btn drv" onclick="toggleDrivePanel(true)">☁️ Desde Google Drive</button>
      <input id="fileInput" type="file" multiple accept=".docx,.doc,.pdf,.pptx,.xlsx,.odt" class="hidden">
      <input id="credInput" type="file" accept=".json" class="hidden">
    </div>
  </div>

  <div class="kpis" id="kpis"></div>

  <div id="lista"></div>

  <div class="panel" id="exportPanel" style="display:none">
    <h3>Paso 2: revisar con IA (opcional) y guardar / ordenar en Google Drive</h3>
    <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px">
      <button class="btn ia" onclick="copiarPromptIA()">📋 Copiar paquete compacto para IA (para_ia.md)</button>
      <button class="btn" onclick="document.getElementById('iaApply').classList.toggle('hidden')">✨ Pegar respuesta JSONL de la IA</button>
    </div>

    <div id="iaApply" class="ia-box hidden" style="margin-top:0;margin-bottom:14px">
      <h3 style="margin:0 0 6px;color:#5b21b6">Aplicar respuesta de la IA (actualiza la bandeja y reubica archivos)</h3>
      <p style="margin:0 0 8px;font-size:12.5px;color:#4c1d95">
        Pega aquí el bloque <code>jsonl</code> que devolvió la IA. La app actualizará curso, asignatura, unidad, nombre limpio y hallazgos en la bandeja (y moverá los archivos si ya exportaste una carpeta local).
      </p>
      <textarea id="jsonlInput" rows="5" placeholder='{"id":"PREP-...", "curso":"7° Básico", "asignatura":"Matemática", "unidad":"Unidad 1", ...}'></textarea>
      <div style="margin-top:8px;display:flex;gap:8px;align-items:center">
        <button class="btn ia" onclick="aplicarIA()">✨ Aplicar correcciones de la IA</button>
        <span id="iaResult" style="font-size:12.5px;color:#4c1d95"></span>
      </div>
    </div>

    <div class="export-bar">
      <div>
        <label class="lbl">Carpeta local de salida (copias ordenadas; tus originales no se tocan)</label>
        <div style="display:flex;gap:6px">
          <input id="destino" type="text">
          <button class="btn sm" id="btnElegirDest" onclick="elegirDestino()">Cambiar…</button>
        </div>
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap">
        <button class="btn primary" onclick="exportar(false)">📦 Guardar carpeta local + para_ia.md</button>
        <button class="btn ok hidden" id="btnDriveLocal" onclick="exportar(true)">💻 Copiar a Drive para escritorio</button>
        <button class="btn drv hidden" id="btnDriveApi" onclick="enviarDriveApi()">☁️ Subir / Mover directo en Google Drive</button>
      </div>
    </div>
    <div id="driveDestinoRow" class="hidden" style="margin-top:10px;font-size:12.5px;color:#115e59;display:flex;gap:8px;align-items:center;flex-wrap:wrap">
      <span>Carpeta raíz en Drive (API):</span>
      <input id="driveRaizId" type="text" value="1Glwq7I7BMc8FINIfLqglivgJFJgKlYLl" style="max-width:340px">
      <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="chkMover" checked> Mover/renombrar archivos que ya estaban en Drive (en vez de duplicar)</label>
    </div>
    <div id="exportResult" class="result-box hidden"></div>
  </div>
</main>

<div id="toast" class="toast"></div>

<script>
let CFG = {cursos:[], asignaturas:[], unidades:["Unidad 1","Unidad 2","Unidad 3","Unidad 4","Transversal"], tipos:[], cats:{}, es_mac:false, drive_raiz:null, destino_default:""};
let DRIVE = {librerias_ok:false, tiene_credentials:false, conectado:false};
let DRIVE_CUR = {carpeta:null, carpetas:[], archivos:[]};
let ITEMS = [];
let ULTIMO_DESTINO = "";

const esc = s => String(s??"").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
function toast(msg){
  const t = document.getElementById("toast");
  t.textContent = msg; t.style.display = "block";
  clearTimeout(window._tt); window._tt = setTimeout(()=>t.style.display="none", 3600);
}
function setBusy(msg){
  document.getElementById("status").innerHTML = msg ? `<span class="spinner"></span> ${esc(msg)}` : "";
}

async function init(){
  const r = await fetch("/api/config"); CFG = await r.json();
  document.getElementById("destino").value = CFG.destino_default;
  if(!CFG.es_mac){
    document.getElementById("btnCarpeta").classList.add("hidden");
    document.getElementById("btnElegirDest").classList.add("hidden");
  }
  if(CFG.drive_raiz){
    const b = document.getElementById("btnDriveLocal");
    b.classList.remove("hidden"); b.title = CFG.drive_raiz;
  }
  await refrescarDriveStatus();
  await refrescar();
}

async function refrescarDriveStatus(){
  const r = await fetch("/api/drive/status"); DRIVE = await r.json();
  const badge = document.getElementById("driveBadge");
  const btnApi = document.getElementById("btnDriveApi");
  const rowDest = document.getElementById("driveDestinoRow");
  const btnDesc = document.getElementById("btnDesconectarDrive");

  if(DRIVE.conectado){
    badge.textContent = "☁️ " + (DRIVE.email || "Drive conectado");
    badge.classList.remove("hidden");
    btnApi.classList.remove("hidden");
    rowDest.classList.remove("hidden");
    btnDesc.classList.remove("hidden");
    document.getElementById("driveUser").textContent = `${DRIVE.usuario} (${DRIVE.email})`;
    document.getElementById("driveSetup").classList.add("hidden");
    document.getElementById("driveBrowser").classList.remove("hidden");
  } else {
    badge.classList.add("hidden");
    btnApi.classList.add("hidden");
    rowDest.classList.add("hidden");
    btnDesc.classList.add("hidden");
    document.getElementById("driveUser").textContent = "";
    document.getElementById("driveBrowser").classList.add("hidden");
    const setup = document.getElementById("driveSetup");
    setup.classList.remove("hidden");
    if(!DRIVE.librerias_ok){
      setup.innerHTML = `<strong>Faltan las librerías de Google Drive.</strong><br>Ejecuta una vez en Terminal: <code>pip3 install -r requirements.txt</code> y reinicia la app.`;
    } else if(!DRIVE.tiene_credentials){
      setup.innerHTML = `
        <strong>Configuración única (2 minutos) para conectar con Google Drive en la nube:</strong>
        <ol style="margin:6px 0 10px;padding-left:20px">
          <li>Abre <a href="https://console.cloud.google.com/apis/library/drive.googleapis.com" target="_blank">Google Cloud Console</a>, crea un proyecto y habilita <strong>Google Drive API</strong>.</li>
          <li>En <strong>APIs y servicios → Pantalla de consentimiento OAuth</strong> (tipo Externo), agrega tu correo como usuario de prueba.</li>
          <li>En <strong>Credenciales → Crear credenciales → ID de cliente de OAuth</strong>, elige <strong>App de escritorio</strong> y descarga el archivo JSON.</li>
          <li>Cárgalo aquí (se guarda localmente en <code>~/.revisor-material/credentials.json</code>):</li>
        </ol>
        <button class="btn sm drv" onclick="document.getElementById('credInput').click()">📄 Cargar credentials.json</button>`;
    } else {
      setup.innerHTML = `
        <strong>credentials.json detectado.</strong> Haz clic para iniciar sesión con tu cuenta de Google (se abrirá una pestaña del navegador):<br><br>
        <button class="btn sm drv" onclick="conectarDrive()">🔐 Conectar mi cuenta de Google Drive</button>
        <button class="btn sm" onclick="document.getElementById('credInput').click()">Cambiar credentials.json</button>`;
    }
  }
}

document.getElementById("credInput").onchange = async (e) => {
  const f = e.target.files[0]; if(!f) return;
  const txt = await f.text();
  const r = await fetch("/api/drive/credentials", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({json:txt})});
  const d = await r.json();
  e.target.value = "";
  if(d.error) return toast("Error: " + d.error);
  toast("credentials.json guardado");
  await refrescarDriveStatus();
};

async function conectarDrive(){
  setBusy("Esperando inicio de sesión en Google…");
  const r = await fetch("/api/drive/connect", {method:"POST"});
  const d = await r.json();
  setBusy("");
  if(d.error) return toast("Error: " + d.error);
  toast("¡Google Drive conectado!");
  await refrescarDriveStatus();
  await cargarAccesosDrive();
}

async function desconectarDrive(){
  await fetch("/api/drive/disconnect", {method:"POST"});
  toast("Google Drive desconectado");
  await refrescarDriveStatus();
}

async function toggleDrivePanel(forzar){
  const p = document.getElementById("drivePanel");
  const abrir = forzar !== undefined ? forzar : p.classList.contains("hidden");
  p.classList.toggle("hidden", !abrir);
  if(abrir){
    await refrescarDriveStatus();
    if(DRIVE.conectado && !DRIVE_CUR.carpeta) await cargarAccesosDrive();
  }
}

async function cargarAccesosDrive(){
  const r = await fetch("/api/drive/shortcuts");
  const sc = await r.json();
  document.getElementById("driveShortcuts").innerHTML = sc.map(s=>
    `<button class="btn sm" onclick="abrirCarpetaDrive('${esc(s.id)}')">📁 ${esc(s.etiqueta)}</button>`
  ).join("");
  if(sc.length){
    const banco = sc.find(x=>x.id==="1Glwq7I7BMc8FINIfLqglivgJFJgKlYLl" || x.etiqueta==="mch-material" || x.etiqueta==="Banco Material") || sc[0];
    if(banco && banco.id !== "root") document.getElementById("driveRaizId").value = banco.id;
    const ini = sc.find(x=>x.id==="14nexQIhiE12lqVyi80LZAfl6CbHWxWCv" || x.etiqueta==="archivos x ubicar" || x.etiqueta==="Material por ubicar") || sc[0];
    await abrirCarpetaDrive(ini.id);
  }
}

async function abrirCarpetaDrive(fid){
  if(!fid) return;
  setBusy("Leyendo carpeta de Google Drive…");
  const r = await fetch("/api/drive/list?folder_id="+encodeURIComponent(fid));
  const d = await r.json();
  setBusy("");
  if(d.error) return toast("Error Drive: " + d.error);
  DRIVE_CUR = d;
  const parentBtn = (d.carpeta.parents && d.carpeta.parents.length)
    ? `<button class="btn sm" onclick="abrirCarpetaDrive('${esc(d.carpeta.parents[0])}')">⬆ Subir</button> ` : "";
  document.getElementById("driveBreadcrumb").innerHTML = `${parentBtn}📁 ${esc(d.carpeta.name)} <span style="font-weight:400;color:var(--muted)">(${d.carpetas.length} carpetas, ${d.archivos.length} archivos revisables)</span>`;
  const list = document.getElementById("driveList");
  const rowsF = d.carpetas.map(c=>`<div class="drive-row folder" onclick="abrirCarpetaDrive('${esc(c.id)}')"><span>📁 ${esc(c.name)}</span><span style="color:var(--muted);font-weight:400">Abrir →</span></div>`);
  const rowsA = d.archivos.map(a=>`<label class="drive-row" style="cursor:pointer">
    <span style="display:flex;align-items:center;gap:8px">
      <input type="checkbox" class="drv-chk" value="${esc(a.id)}">
      <span>${a.google_nativo?"📝":"📄"} ${esc(a.name)}</span>
      ${a.google_nativo?'<span class="badge b-drv">Google nativo</span>':""}
    </span>
    <span style="font-size:11.5px;color:var(--muted)">${a.size_kb?a.size_kb+" KB":"Exportable"}</span>
  </label>`);
  list.innerHTML = (rowsF.concat(rowsA)).join("") || '<div class="drive-row" style="color:var(--muted)">Carpeta vacía o sin archivos soportados.</div>';
}

function seleccionarTodosDrive(marcar){
  document.querySelectorAll(".drv-chk").forEach(c=>c.checked = marcar);
}

async function cargarSeleccionDrive(){
  const ids = [...document.querySelectorAll(".drv-chk:checked")].map(c=>c.value);
  if(!ids.length) return toast("Marca al menos un archivo de Google Drive");
  setBusy(`Descargando y analizando ${ids.length} archivo(s) de Drive…`);
  const r = await fetch("/api/drive/load", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({file_ids:ids})});
  const d = await r.json();
  setBusy("");
  if(d.error) return toast("Error: " + d.error);
  toast(`${d.cargados} archivo(s) analizado(s) desde Drive` + (d.errores?.length?` (${d.errores.length} con error)`:""));
  await refrescar();
}

async function refrescar(){
  const r = await fetch("/api/items"); ITEMS = await r.json();
  render();
}

function render(){
  const incl = ITEMS.filter(x=>x.incluir);
  const listos = incl.filter(x=>x.curso && x.asignatura).length;
  const revisar = incl.length - listos;
  const crit = incl.filter(x=>x.severity==="critico" || x.tiene_pii).length;
  const toksComp = Math.round(incl.reduce((a,x)=>a+Math.min(x.n_caracteres||0, 5000)*0.75+350,0)/4);

  document.getElementById("kpis").innerHTML = [
    ["En bandeja", ITEMS.length, ""],
    ["Listos para Drive", listos, "ok"],
    ["Por confirmar ruta", revisar, revisar?"mod":""],
    ["Alertas críticas / PII", crit, crit?"crit":""],
    ["Tokens estimados IA", incl.length ? `~${toksComp.toLocaleString()}` : "0", "acc"],
  ].map(([l,v,c])=>`<div class="kpi ${c}"><div class="v">${v}</div><div class="l">${l}</div></div>`).join("");

  document.getElementById("exportPanel").style.display = ITEMS.length ? "block" : "none";
  const cont = document.getElementById("lista");
  if(!ITEMS.length){ cont.innerHTML = ""; return; }
  const opts = (arr, val, vacio) => `<option value="">${vacio}</option>` + arr.map(x=>`<option value="${esc(x)}"${x===val?" selected":""}>${esc(x)}</option>`).join("");

  cont.innerHTML = ITEMS.map(it=>{
    const hs = (it.hallazgos||[]).filter(h=>h.severidad!=="info");
    const oas = [...new Set((it.oas_declarados||[]).map(o=>"OA "+o.num))];
    return `<div class="item sev-${it.severity} ${it.incluir?"":"excluded"}" id="card-${it.id}">
      <div class="item-top">
        <input type="checkbox" style="margin-top:4px;transform:scale(1.15)" ${it.incluir?"checked":""} onchange="upd('${it.id}',{incluir:this.checked})">
        <div>
          <div style="font-weight:600;font-size:14px">${esc(it.nombre_original)} <span style="font-weight:400;font-size:12px;color:var(--muted)">(${it.tam_kb} KB · ${it.n_caracteres.toLocaleString()} chars${oas.length?" · "+oas.slice(0,4).join(", "):""})</span></div>
          <div class="route">📁 ${esc(it.ruta_drive)}/${esc(it.nombre_limpio)}</div>
          <div class="item-grid">
            <div><label class="lbl">Nombre limpio para Drive</label><input type="text" value="${esc(it.nombre_limpio)}" onchange="upd('${it.id}',{nombre_limpio:this.value})"></div>
            <div><label class="lbl">Curso</label><select onchange="upd('${it.id}',{curso:this.value})">${opts(CFG.cursos, it.curso, "(Por ubicar)")}</select></div>
            <div><label class="lbl">Asignatura</label><select onchange="upd('${it.id}',{asignatura:this.value})">${opts(CFG.asignaturas, it.asignatura, "(Por ubicar)")}</select></div>
            <div><label class="lbl">Unidad</label><select onchange="upd('${it.id}',{unidad:this.value})">${opts(CFG.unidades, it.unidad, "Transversal")}</select></div>
            <div><label class="lbl">Tipo</label><select onchange="upd('${it.id}',{tipo:this.value})">${opts(CFG.tipos, it.tipo, "Otro")}</select></div>
          </div>
        </div>
        <div style="display:flex;flex-direction:column;align-items:flex-end;gap:6px">
          <div class="badges">
            ${it.drive_id?'<span class="badge b-drv">☁️ En Drive</span>':""}
            ${it.tiene_pii?'<span class="badge b-pii">⚠️ PII / RUT</span>':""}
            <span class="badge b-${it.confianza==="revisar"?"revisar":"alta"}">${it.confianza==="revisar"?"Revisar ruta":"Ruta sugerida"}</span>
            <span class="badge b-${it.severity}">${it.severity==="limpio"?"Limpio":`${hs.length} hallazgo(s)`}</span>
          </div>
          <div style="display:flex;gap:5px">
            <button class="btn sm" onclick="document.getElementById('card-${it.id}').classList.toggle('open')">Detalles</button>
            <button class="btn sm" onclick="quitar('${it.id}')">✕</button>
          </div>
        </div>
      </div>
      <div class="details">
        ${it.contenido_real?`<div class="finding info"><strong>IA:</strong> ${esc(it.contenido_real)}${it.recomendacion?` · <em>${esc(it.recomendacion)}</em>`:""}</div>`:""}
        ${hs.length ? hs.map(h=>`<div class="finding ${h.severidad}"><strong>[${esc(CFG.cats[h.categoria]||h.categoria)}]</strong> ${esc(h.titulo)}<div style="color:#475569;margin-top:2px">${esc(h.evidencia)}</div></div>`).join("") : '<div style="color:var(--ok);font-weight:600;margin-bottom:6px">Sin hallazgos mecánicos.</div>'}
        <label class="lbl" style="margin-top:8px">Extracto del documento (anonimizado)</label>
        <div class="extracto">${esc(it.extracto || "(Sin texto legible: " + it.estado_detalle + ")")}</div>
      </div>
    </div>`;
  }).join("");
}

async function upd(id, patch){
  const r = await fetch("/api/item/"+encodeURIComponent(id), {method:"PATCH", headers:{"Content-Type":"application/json"}, body:JSON.stringify(patch)});
  if(r.ok){
    const nuevo = await r.json();
    const idx = ITEMS.findIndex(x=>x.id===id);
    if(idx>=0) ITEMS[idx] = nuevo;
    render();
  }
}

async function quitar(id){
  await fetch("/api/item/"+encodeURIComponent(id), {method:"DELETE"});
  ITEMS = ITEMS.filter(x=>x.id!==id);
  render();
}

async function limpiarBandeja(){
  if(!ITEMS.length) return;
  await fetch("/api/clear", {method:"POST"});
  ITEMS = []; render();
  document.getElementById("exportResult").classList.add("hidden");
  toast("Bandeja vaciada");
}

function elegirArchivos(){
  if(CFG.es_mac) elegirNativo("archivos");
  else document.getElementById("fileInput").click();
}
function elegirCarpeta(){ elegirNativo("carpeta"); }

async function elegirNativo(tipo){
  setBusy("Abriendo Finder…");
  const r = await fetch("/api/pick/"+tipo, {method:"POST"});
  const d = await r.json();
  setBusy("");
  if(d.agregados){ toast(`${d.agregados} archivo(s) analizado(s)`); await refrescar(); }
}

async function elegirDestino(){
  const r = await fetch("/api/pick/destino", {method:"POST"});
  const d = await r.json();
  if(d.ruta) document.getElementById("destino").value = d.ruta;
}

document.getElementById("fileInput").onchange = async (e) => {
  await subirFiles([...e.target.files]);
  e.target.value = "";
};

async function subirFiles(files){
  let n = 0;
  for(const f of files){
    setBusy(`Analizando ${++n}/${files.length}: ${f.name}`);
    const buf = await f.arrayBuffer();
    const b64 = btoa(new Uint8Array(buf).reduce((s,b)=>s+String.fromCharCode(b), ""));
    await fetch("/api/upload", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({name:f.name, content_b64:b64})});
  }
  setBusy("");
  if(files.length){ toast(`${files.length} archivo(s) analizado(s)`); await refrescar(); }
}

const dz = document.getElementById("drop");
dz.ondragover = e => { e.preventDefault(); dz.classList.add("over"); };
dz.ondragleave = () => dz.classList.remove("over");
dz.ondrop = async e => {
  e.preventDefault(); dz.classList.remove("over");
  const files = [];
  async function leerEntrada(entry){
    if(entry.isFile){
      await new Promise(res => entry.file(f => { files.push(f); res(); }));
    } else if(entry.isDirectory){
      const rd = entry.createReader();
      await new Promise(res => {
        const leer = () => rd.readEntries(async entries => {
          if(!entries.length) return res();
          for(const en of entries) await leerEntrada(en);
          leer();
        });
        leer();
      });
    }
  }
  const items = [...(e.dataTransfer.items||[])];
  if(items.length && items[0].webkitGetAsEntry){
    for(const it of items){ const en = it.webkitGetAsEntry(); if(en) await leerEntrada(en); }
  } else {
    files.push(...e.dataTransfer.files);
  }
  await subirFiles(files);
};

async function exportar(aDriveLocal){
  const destino = aDriveLocal ? CFG.drive_raiz : document.getElementById("destino").value.trim();
  if(!destino) return toast("Indica una carpeta de destino");
  setBusy(aDriveLocal ? "Copiando a Google Drive local…" : "Preparando carpeta y paquete IA…");
  const r = await fetch("/api/export", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({destino})});
  const d = await r.json();
  setBusy("");
  if(d.error) return toast("Error: " + d.error);
  ULTIMO_DESTINO = d.destino;
  const ahorro = d.tokens_sin_filtrar ? Math.max(0, Math.round((1 - d.tokens_estimados/d.tokens_sin_filtrar)*100)) : 0;
  const box = document.getElementById("exportResult");
  box.classList.remove("hidden");
  box.innerHTML = `
    <strong>✅ ${d.copiados} archivo(s) guardado(s) en:</strong> <code>${esc(d.destino)}</code><br>
    Paquete IA: <code>para_ia.md</code> (~${d.tokens_estimados.toLocaleString()} tokens, ahorro ${ahorro}%)
    <div style="margin-top:8px;display:flex;gap:8px;flex-wrap:wrap">
      ${CFG.es_mac?`<button class="btn sm" onclick="abrirFinder('${esc(d.destino)}')">📂 Abrir en Finder</button>`:""}
      <button class="btn sm ia" onclick="copiarPromptIA()">📋 Copiar paquete IA</button>
    </div>`;
  toast("¡Carpeta preparada!");
}

async function enviarDriveApi(){
  const raiz = document.getElementById("driveRaizId").value.trim();
  const mover = document.getElementById("chkMover").checked;
  if(!raiz) return toast("Indica el ID o enlace de la carpeta raíz en Drive");
  setBusy("Subiendo / ordenando en Google Drive…");
  const r = await fetch("/api/drive/push", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({raiz_id:raiz, mover})});
  const d = await r.json();
  setBusy("");
  if(d.error) return toast("Error Drive: " + d.error);
  const box = document.getElementById("exportResult");
  box.classList.remove("hidden");
  box.innerHTML = `<strong>☁️ Google Drive actualizado:</strong> ${d.subidos} subido(s) · ${d.movidos} movido(s)/renombrado(s)` +
    (d.errores?.length ? `<br><span style="color:var(--crit)">Errores: ${esc(d.errores.join("; "))}</span>` : "");
  toast("¡Archivos ordenados en Google Drive!");
  await refrescar();
}

async function abrirFinder(ruta){
  await fetch("/api/open", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({ruta})});
}

async function copiarPromptIA(){
  const r = await fetch("/api/para_ia");
  const txt = await r.text();
  await navigator.clipboard.writeText(txt);
  toast("Paquete IA copiado — pégalo en el chat");
}

async function aplicarIA(){
  const jsonl = document.getElementById("jsonlInput").value.trim();
  if(!jsonl) return toast("Pega la respuesta JSONL de la IA");
  const r = await fetch("/api/apply_ia", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({destino:ULTIMO_DESTINO, jsonl})});
  const d = await r.json();
  if(d.error) return toast("Error: " + d.error);
  document.getElementById("iaResult").textContent = `✅ ${d.actualizados} actualizados en bandeja · ${d.descartados} descartados` +
    (d.movidos_local ? ` · ${d.movidos_local} movidos en carpeta local` : "");
  toast("Bandeja actualizada con la respuesta de la IA");
  await refrescar();
}

init();
</script>
</body>
</html>
"""


def crear_handler(estado: EstadoApp):
    cat = catalogo()
    destino_def = os.path.join(
        os.path.expanduser("~/Desktop") if os.path.isdir(os.path.expanduser("~/Desktop")) else os.getcwd(),
        f"Material_Preparado_{time.strftime('%Y-%m-%d')}",
    )

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def _json(self, obj, code=HTTPStatus.OK):
            data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _body_json(self) -> dict:
            n = int(self.headers.get("Content-Length", "0"))
            return json.loads(self.rfile.read(n).decode("utf-8")) if n else {}

        def do_GET(self):
            u = urllib.parse.urlparse(self.path)
            p = u.path
            qs = urllib.parse.parse_qs(u.query)
            if p == "/":
                data = HTML_APP.encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            elif p == "/api/config":
                self._json({
                    "cursos": cat["cursos"],
                    "asignaturas": cat["asignaturas"],
                    "unidades": ["Unidad 1", "Unidad 2", "Unidad 3", "Unidad 4", "Transversal"],
                    "tipos": cat["tipos"],
                    "cats": CAT_LABEL,
                    "es_mac": sys.platform == "darwin",
                    "drive_raiz": estado.drive_raiz,
                    "destino_default": destino_def,
                })
            elif p == "/api/items":
                self._json(estado.lista())
            elif p == "/api/para_ia":
                data = estado.prompt_ia().encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            elif p == "/api/drive/status":
                self._json(drive_api.estado_conexion())
            elif p == "/api/drive/shortcuts":
                try:
                    self._json(drive_api.accesos_rapidos())
                except Exception as e:
                    self._json({"error": str(e)}, HTTPStatus.BAD_REQUEST)
            elif p == "/api/drive/list":
                fid = (qs.get("folder_id") or ["root"])[0]
                try:
                    self._json(drive_api.listar_carpeta(fid))
                except Exception as e:
                    self._json({"error": str(e)}, HTTPStatus.BAD_REQUEST)
            else:
                self.send_error(HTTPStatus.NOT_FOUND)

        def do_POST(self):
            p = urllib.parse.urlparse(self.path).path
            if p == "/api/upload":
                b = self._body_json()
                raw = base64.b64decode(b.get("content_b64", ""))
                it = estado.agregar_subido(b.get("name", "archivo.docx"), raw)
                self._json(it or {"ignorado": True})
            elif p.startswith("/api/pick/"):
                tipo = p.rsplit("/", 1)[-1]
                rutas = _dialogo_macos(tipo)
                if tipo == "destino":
                    self._json({"ruta": rutas[0] if rutas else ""})
                else:
                    nuevos = estado.agregar_rutas(rutas) if rutas else []
                    self._json({"agregados": len(nuevos)})
            elif p == "/api/clear":
                estado.limpiar()
                self._json({"ok": True})
            elif p == "/api/export":
                b = self._body_json()
                try:
                    self._json(estado.exportar(b["destino"]))
                except Exception as e:
                    self._json({"error": str(e)}, HTTPStatus.BAD_REQUEST)
            elif p == "/api/open":
                ruta = self._body_json().get("ruta", "")
                if sys.platform == "darwin" and os.path.exists(ruta):
                    subprocess.Popen(["open", ruta])
                self._json({"ok": True})
            elif p == "/api/apply_ia":
                b = self._body_json()
                try:
                    self._json(estado.aplicar_ia(b.get("jsonl", ""), b.get("destino", "")))
                except Exception as e:
                    self._json({"error": str(e)}, HTTPStatus.BAD_REQUEST)
            elif p == "/api/drive/credentials":
                b = self._body_json()
                try:
                    drive_api.guardar_credentials(b.get("json", ""))
                    self._json({"ok": True})
                except Exception as e:
                    self._json({"error": str(e)}, HTTPStatus.BAD_REQUEST)
            elif p == "/api/drive/connect":
                try:
                    self._json(drive_api.conectar())
                except Exception as e:
                    self._json({"error": str(e)}, HTTPStatus.BAD_REQUEST)
            elif p == "/api/drive/disconnect":
                drive_api.desconectar()
                self._json({"ok": True})
            elif p == "/api/drive/load":
                b = self._body_json()
                try:
                    self._json(estado.agregar_desde_drive(b.get("file_ids") or []))
                except Exception as e:
                    self._json({"error": str(e)}, HTTPStatus.BAD_REQUEST)
            elif p == "/api/drive/push":
                b = self._body_json()
                try:
                    self._json(estado.enviar_a_drive_api(b["raiz_id"], mover_existentes=b.get("mover", True)))
                except Exception as e:
                    self._json({"error": str(e)}, HTTPStatus.BAD_REQUEST)
            else:
                self.send_error(HTTPStatus.NOT_FOUND)

        def do_PATCH(self):
            p = urllib.parse.urlparse(self.path).path
            if p.startswith("/api/item/"):
                iid = urllib.parse.unquote(p[len("/api/item/"):])
                res = estado.actualizar(iid, self._body_json())
                self._json(res or {"error": "No encontrado"}, HTTPStatus.OK if res else HTTPStatus.NOT_FOUND)
            else:
                self.send_error(HTTPStatus.NOT_FOUND)

        def do_DELETE(self):
            p = urllib.parse.urlparse(self.path).path
            if p.startswith("/api/item/"):
                iid = urllib.parse.unquote(p[len("/api/item/"):])
                estado.quitar(iid)
                self._json({"ok": True})
            else:
                self.send_error(HTTPStatus.NOT_FOUND)

    return Handler


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="App local de preparación de material docente (macOS)")
    ap.add_argument("rutas", nargs="*", help="Archivos o carpetas iniciales para cargar al abrir")
    ap.add_argument("--puerto", type=int, default=0, help="Puerto local (0 = automático)")
    ap.add_argument("--no-abrir", action="store_true", help="No abrir el navegador automáticamente")
    args = ap.parse_args(argv)

    estado = EstadoApp()
    if args.rutas:
        nuevos = estado.agregar_rutas(args.rutas)
        print(f"📂 {len(nuevos)} archivo(s) cargado(s) inicialmente.")

    srv = ThreadingHTTPServer(("127.0.0.1", args.puerto), crear_handler(estado))
    puerto = srv.server_address[1]
    url = f"http://127.0.0.1:{puerto}/"
    print(f"🚀 Preparador de Material Docente corriendo en {url}")
    print("   Presiona Ctrl+C en esta ventana para cerrar.")
    if not args.no_abrir:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n👋 Cerrando Preparador de Material Docente.")
    finally:
        srv.server_close()
        shutil.rmtree(estado.inbox_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
