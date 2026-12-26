"""Interfaz local de Preparador de Material conectada al motor flujo/ y bloques/.

Uso:
    python3 app.py [archivos_o_carpetas...]
    python3 -m revisor.app [archivos_o_carpetas...]

Al agregar archivos o carpetas (drag & drop, Finder o arrastrando sobre la app):
- Valida extensión, tamaño y duplicados (MD5) sin tocar los originales.
- Extrae texto localmente (y OCR si es un PDF escaneado).
- Revisa datos personales ANTES de subir nada a Google Drive (cuarentena local).
- Detecta curso, asignatura, unidad, tipo y OA, y separa actividades con bloques/.
- Copia y sincroniza automáticamente con Google Drive (Importación/ y _sistema/*.json).
"""
from __future__ import annotations

import argparse
import json
import os
import queue
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
WEB = REPO / "app-ordenar-material" / "web" / "index.html"
FLUJO_DIR = REPO / "flujo"
if str(FLUJO_DIR) not in sys.path:
    sys.path.insert(0, str(FLUJO_DIR))

from motor import base, catalogo, ia, pasos, sincronizar  # noqa: E402
from nucleo import banco, vista  # noqa: E402
from revisor import metadatos  # noqa: E402

PUERTO_DEFECTO = 8766
MAX_BYTES_SUBIDA = 200 * 1024 * 1024
MAX_TRABAJOS = 20
RE_ID = re.compile(r"^[A-Za-z0-9._-]+$")
RE_LOTE = re.compile(r"^[A-Za-z0-9_-]{4,40}$")
UNIDADES = ["Unidad 1", "Unidad 2", "Unidad 3", "Unidad 4"]


def _validar_id(valor: str, patron: re.Pattern[str] = RE_ID) -> str:
    if not valor or ".." in valor or not patron.fullmatch(valor):
        raise ValueError("Identificador no válido.")
    return valor


def _limpiar_relpath(rel: str, fallback: str) -> str:
    raw = (rel or fallback).replace("\\", "/")
    partes = [p.strip() for p in raw.split("/") if p.strip() and p.strip() not in (".", "..")]
    if not partes:
        return fallback
    partes[-1] = pasos._limpiar_nombre_entrada(partes[-1])
    return "/".join(partes)


def _recolectar_rutas(rutas: list[str]) -> tuple[list[tuple[Path, str]], int]:
    """Devuelve ([(ruta_absoluta, origen_relativo)], omitidos_por_extension)."""
    entradas: list[tuple[Path, str]] = []
    omitidos = 0
    vistos: set[Path] = set()
    for r in rutas:
        p = Path(r).expanduser()
        try:
            p = p.resolve()
        except OSError:
            continue
        if p.is_file():
            if p not in vistos:
                vistos.add(p)
                entradas.append((p, p.name))
        elif p.is_dir():
            for dp, dns, fns in os.walk(p):
                dns[:] = sorted(d for d in dns if not d.startswith("."))
                for fn in sorted(fns):
                    if fn.startswith((".", "~$")):
                        continue
                    fp = Path(dp) / fn
                    if fp.suffix.lower() not in base.EXT:
                        omitidos += 1
                        continue
                    if fp not in vistos:
                        vistos.add(fp)
                        entradas.append((fp, str(fp.relative_to(p.parent))))
    return entradas, omitidos


def _dialogo_macos(tipo: str) -> list[str]:
    if sys.platform != "darwin":
        return []
    if tipo == "carpeta":
        script = 'POSIX path of (choose folder with prompt "Elige la carpeta con el material docente")'
    elif tipo == "drive":
        script = 'POSIX path of (choose folder with prompt "Elige la carpeta principal del banco en Google Drive (mch-material o Banco Material)")'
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
    return [line.strip() for line in r.stdout.splitlines() if line.strip()]


class MotorLocal:
    """Coordina la cola de ingreso inmediato, acciones sobre archivos y vigilancia de Drive."""

    def __init__(self, iniciar_vigilante: bool = True) -> None:
        self.op_lock = threading.Lock()
        self.jobs_lock = threading.Lock()
        self.lotes_lock = threading.Lock()
        self.jobs: dict[str, dict] = {}
        self.jobs_order: list[str] = []
        self.lotes: dict[str, dict] = {}
        self.cola: queue.Queue[dict | None] = queue.Queue()
        self.staging_root = Path(tempfile.mkdtemp(prefix="preparador_flujo_"))
        self.vigilancia_activa = bool(iniciar_vigilante)
        self._detener = threading.Event()
        self._worker = threading.Thread(target=self._bucle_worker, daemon=True)
        self._worker.start()
        self._vigilante = None
        if iniciar_vigilante:
            self._vigilante = threading.Thread(target=self._bucle_vigilante, daemon=True)
            self._vigilante.start()

    def cerrar(self) -> None:
        self._detener.set()
        self.cola.put(None)
        if self._worker.is_alive():
            self._worker.join(timeout=2)
        if self._vigilante and self._vigilante.is_alive():
            self._vigilante.join(timeout=1)
        shutil.rmtree(self.staging_root, ignore_errors=True)

    # ------------------------------------------------------------------ staging HTTP binario

    def crear_lote(self) -> str:
        lid = secrets.token_hex(8)
        carpeta = self.staging_root / lid
        carpeta.mkdir(parents=True, exist_ok=True)
        with self.lotes_lock:
            self.lotes[lid] = {"dir": carpeta, "entradas": [], "seq": 0, "creado": time.time()}
        return lid

    def guardar_archivo_lote(self, lid: str, nombre: str, relpath: str, stream, largo: int) -> dict:
        _validar_id(lid, RE_LOTE)
        if largo < 0:
            raise ValueError("Tamaño de archivo inválido.")
        if largo > MAX_BYTES_SUBIDA:
            raise OverflowError("El archivo supera el límite de 200 MB.")
        with self.lotes_lock:
            lote = self.lotes.get(lid)
            if not lote:
                raise KeyError("Lote no encontrado.")
            lote["seq"] += 1
            seq = lote["seq"]
            carpeta = lote["dir"] / f"{seq:04d}"
        carpeta.mkdir(parents=True, exist_ok=True)
        seguro = pasos._limpiar_nombre_entrada(nombre or Path(relpath).name)
        rel = _limpiar_relpath(relpath, seguro)
        dst = carpeta / seguro
        leido = 0
        try:
            with open(dst, "wb") as fh:
                restante = largo
                while restante > 0:
                    trozo = stream.read(min(65536, restante))
                    if not trozo:
                        break
                    leido += len(trozo)
                    if leido > MAX_BYTES_SUBIDA:
                        raise OverflowError("El archivo supera el límite de 200 MB.")
                    fh.write(trozo)
                    restante -= len(trozo)
        except Exception:
            dst.unlink(missing_ok=True)
            raise
        with self.lotes_lock:
            lote["entradas"].append((dst, rel))
        return {"ok": True, "nombre": seguro, "bytes": leido, "origen": rel}

    def ejecutar_lote(self, lid: str) -> dict:
        _validar_id(lid, RE_LOTE)
        with self.lotes_lock:
            lote = self.lotes.pop(lid, None)
        if not lote:
            raise KeyError("Lote no encontrado.")
        entradas = lote["entradas"]
        if not entradas:
            shutil.rmtree(lote["dir"], ignore_errors=True)
            raise ValueError("No se recibió ningún archivo en el lote.")
        return self.encolar_entradas(entradas, limpiar_dir=lote["dir"])

    # ------------------------------------------------------------------ cola y trabajos

    def encolar_entradas(self, entradas: list[tuple[Path, str]], omitidos: int = 0, limpiar_dir: Path | None = None) -> dict:
        jid = f"T-{secrets.token_hex(4)}"
        job = {
            "id": jid,
            "estado": "en_cola",
            "total": len(entradas),
            "actual": 0,
            "archivo_actual": "",
            "etapa_actual": "en_cola",
            "detalle_actual": "Esperando turno…",
            "resultados": [],
            "omitidos": omitidos,
            "sincronizado": False,
            "error": "",
            "creado": base.ahora(),
            "terminado": "",
        }
        with self.jobs_lock:
            self.jobs[jid] = job
            self.jobs_order.append(jid)
            while len(self.jobs_order) > MAX_TRABAJOS:
                viejo = self.jobs_order.pop(0)
                if self.jobs.get(viejo, {}).get("estado") in ("listo", "error"):
                    self.jobs.pop(viejo, None)
        self.cola.put({"id": jid, "entradas": entradas, "limpiar_dir": limpiar_dir})
        return self._copia_job(job)

    def _copia_job(self, job: dict) -> dict:
        return {**job, "resultados": list(job["resultados"])}

    def obtener_trabajo(self, jid: str) -> dict | None:
        with self.jobs_lock:
            job = self.jobs.get(jid)
            return self._copia_job(job) if job else None

    def ultimos_trabajos(self, n: int = 10) -> list[dict]:
        with self.jobs_lock:
            return [self._copia_job(self.jobs[j]) for j in reversed(self.jobs_order[-n:]) if j in self.jobs]

    def _actualizar_job(self, jid: str, **campos) -> None:
        with self.jobs_lock:
            if jid in self.jobs:
                self.jobs[jid].update(campos)

    def _bucle_worker(self) -> None:
        while True:
            item = self.cola.get()
            if item is None:
                return
            jid = item["id"]
            limpiar_dir = item.get("limpiar_dir")
            try:
                self._actualizar_job(jid, estado="procesando", etapa_actual="iniciando",
                                     detalle_actual="Iniciando análisis local…")

                def on_progreso(idx: int, total: int, nombre: str, etapa: str, detalle: str) -> None:
                    self._actualizar_job(jid, actual=idx, total=total, archivo_actual=nombre,
                                         etapa_actual=etapa, detalle_actual=detalle)

                with self.op_lock:
                    candado = base.candado()
                    try:
                        with base.Base() as b:
                            resultados = pasos.ingresar_local(b, item["entradas"], on_progreso=on_progreso)
                            self._actualizar_job(jid, etapa_actual="sincronizando",
                                                 archivo_actual="Google Drive",
                                                 detalle_actual="Actualizando estado y actividades en Drive…")
                            sincronizar.sincronizar(b)
                    finally:
                        candado.close()
                self._actualizar_job(
                    jid,
                    estado="listo",
                    actual=item["entradas"] and len(item["entradas"]) or 0,
                    etapa_actual="listo",
                    archivo_actual="",
                    detalle_actual="Proceso local completado y sincronizado con Google Drive.",
                    resultados=resultados,
                    sincronizado=True,
                    terminado=base.ahora(),
                )
            except (Exception, SystemExit) as e:
                self._actualizar_job(
                    jid,
                    estado="error",
                    etapa_actual="error",
                    archivo_actual="",
                    detalle_actual=str(e)[:240],
                    error=str(e)[:240],
                    terminado=base.ahora(),
                )
            finally:
                if limpiar_dir:
                    shutil.rmtree(limpiar_dir, ignore_errors=True)
                self.cola.task_done()

    def _bucle_vigilante(self) -> None:
        while not self._detener.wait(60):
            if not self.vigilancia_activa:
                continue
            if not self.op_lock.acquire(blocking=False):
                continue
            try:
                if not base.drive_disponible():
                    continue
                candado = base.candado()
                try:
                    with base.Base() as b:
                        pasos.rutas_vivas(b)
                        pasos.registrar(b)
                        pasos.avanzar(b)
                        sincronizar.sincronizar(b)
                finally:
                    candado.close()
            except (Exception, SystemExit):
                pass
            finally:
                self.op_lock.release()

    # ------------------------------------------------------------------ operaciones directas

    def con_base(self, fn):
        with self.op_lock:
            candado = base.candado()
            try:
                with base.Base() as b:
                    return fn(b)
            finally:
                candado.close()

    def estado_completo(self) -> dict:
        drv = base.drive_disponible()
        cfg = base.config()
        cat = metadatos.catalogo()
        with base.Base() as b:
            est = sincronizar.estado(b, incluir_solo_local=True)
            pend = {t: len(ia.pendientes(b, t)) for t in ia.TAREAS}
        est["catalogo"]["unidades"] = UNIDADES
        est["catalogo"]["tipos"] = cat["tipos"]
        return {
            "drive": {
                "disponible": drv is not None,
                "ruta": str(drv) if drv else str(cfg.get("drive") or ""),
                "nombre": drv.name if drv else "",
                "panel_url": str(cfg.get("panel_url") or ""),
            },
            "es_mac": sys.platform == "darwin",
            "vigilancia": self.vigilancia_activa,
            "estado": est,
            "pendientes_ia": pend,
            "trabajos": self.ultimos_trabajos(10),
        }

    def sincronizar_ahora(self) -> dict:
        if not base.drive_disponible():
            raise RuntimeError("Google Drive no está disponible en este computador.")

        def _run(b: base.Base) -> dict:
            r = pasos.rutas_vivas(b)
            c = pasos.registrar(b)
            c += pasos.avanzar(b)
            c += sincronizar.sincronizar(b)
            return {"rutas_perdidas": r, "resumen": dict(c)}

        return self.con_base(_run)

    def aplicar_accion(self, payload: dict) -> dict:
        def _run(b: base.Base) -> dict:
            res = sincronizar.accion_local(b, payload)
            if res != "ok":
                return {"ok": False, "error": res}
            arch_id = str(payload.get("archivo") or "")
            archivo = None
            if arch_id:
                est = sincronizar.estado(b, incluir_solo_local=True)
                archivo = next((a for a in est["archivos"] if a["id"] == arch_id), None)
            return {"ok": True, "archivo": archivo}

        return self.con_base(_run)

    def actividades_de(self, doc_id: str) -> dict:
        _validar_id(doc_id)
        if not (banco.RAIZ / "documentos" / f"{doc_id}.json").exists():
            raise FileNotFoundError("Este archivo no tiene actividades separadas.")
        d = banco.documento(doc_id)
        acts = pasos.actividades(doc_id)
        salida = []
        for x in acts:
            oa = pasos.referente_principal(x)
            refs_extra = [f"{r['marco']}: {r['codigo']}" for r in x.get("referentes") or [] if not (r["marco"] == oa.get("marco") and r["codigo"] == oa.get("codigo"))] if oa.get("codigo") else [f"{r['marco']}: {r['codigo']}" for r in x.get("referentes") or []]
            salida.append({
                "id": x["id"],
                "numero": x.get("numero"),
                "clase": x.get("clase", ""),
                "formato": x.get("formato", ""),
                "texto": (x.get("texto") or "")[:500],
                "alternativas": x.get("alternativas") or [],
                "oa": oa["codigo"],
                "oa_origen": oa["origen"],
                "referentes_extra": refs_extra,
                "visual_pendiente": bool(x.get("visual_pendiente")),
                "habilidad": x.get("habilidad", ""),
                "nivel": str(x.get("nivel") or ""),
                "clave": x.get("clave", ""),
                "clave_origen": x.get("clave_origen", ""),
                "estado": x.get("estado", "propuesto"),
                "alertas": x.get("alertas") or [],
                "observacion": x.get("observacion") or "",
                "estimulos": x.get("estimulos") or [],
            })
        return {
            "documento": {
                "id": d["id"],
                "nombre": d.get("nombre", ""),
                "curso": d.get("curso", ""),
                "asignatura": d.get("asignatura", ""),
                "unidad": d.get("unidad", ""),
                "tipo": d.get("tipo", ""),
                "rol": d.get("rol", ""),
                "formato_origen": d.get("formato_origen", "docx"),
            },
            "actividades": salida,
        }

    def vista_de(self, doc_id: str, bloque_id: str) -> dict:
        _validar_id(doc_id)
        _validar_id(bloque_id)
        if not (banco.RAIZ / "documentos" / f"{doc_id}.json").exists():
            raise FileNotFoundError("Documento no encontrado.")
        doc = banco.documento(doc_id)
        bloques_doc = {e["id"]: e for e in doc["bloques"]}
        b = bloques_doc.get(bloque_id)
        if not b:
            raise FileNotFoundError("Actividad no encontrada.")
        html = "".join(
            vista.ver({"doc": doc_id, **bloques_doc[e]})
            for e in (b.get("estimulos") or [])
            if e in bloques_doc
        ) + vista.ver({"doc": doc_id, **b})
        return {"id": bloque_id, "html": html}

    def abrir_en_finder(self, arch_id: str) -> dict:
        if sys.platform != "darwin":
            return {"ok": False, "error": "Disponible sólo en macOS."}
        _validar_id(arch_id)
        with base.Base() as b:
            a = b.archivo(arch_id)
        if not a or not a.get("ruta"):
            raise FileNotFoundError("Archivo no encontrado.")
        p = Path(a["ruta"]).resolve()
        permitidas = [(base.CASA / "cuarentena").resolve()]
        drv = base.drive_disponible()
        if drv:
            permitidas.append(drv.resolve())
        if not any(raiz in p.parents or p == raiz for raiz in permitidas):
            raise PermissionError("Ruta fuera de las carpetas permitidas.")
        if not p.exists():
            raise FileNotFoundError("El archivo ya no está en esa ubicación.")
        subprocess.Popen(["open", "-R", str(p)])
        return {"ok": True}


def crear_handler(motor: MotorLocal, propios: set[str]):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def _env(self, cuerpo, tipo: str = "application/json", code: int = HTTPStatus.OK) -> None:
            if not isinstance(cuerpo, bytes):
                cuerpo = json.dumps(cuerpo, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            charset = "; charset=utf-8" if ("json" in tipo or "html" in tipo or "text" in tipo) else ""
            self.send_header("Content-Type", tipo + charset)
            self.send_header("Content-Length", str(len(cuerpo)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(cuerpo)

        def _ok(self) -> bool:
            host = self.headers.get("Host") or ""
            origin = self.headers.get("Origin") or ""
            if host not in propios or (origin and urllib.parse.urlparse(origin).netloc not in propios):
                self._env({"error": "Origen no permitido."}, code=HTTPStatus.FORBIDDEN)
                return False
            return True

        def _body_json(self) -> dict:
            n = int(self.headers.get("Content-Length") or "0")
            if not n:
                return {}
            if n > 10 * 1024 * 1024:
                raise OverflowError("Solicitud demasiado grande.")
            return json.loads(self.rfile.read(n).decode("utf-8"))

        def do_GET(self):
            if not self._ok():
                return
            u = urllib.parse.urlparse(self.path)
            p = u.path
            qs = urllib.parse.parse_qs(u.query)
            try:
                if p == "/":
                    return self._env(WEB.read_bytes(), "text/html")
                if p == "/api/ping":
                    return self._env({"app": "preparador-flujo", "pid": os.getpid()})
                if p == "/api/estado":
                    return self._env(motor.estado_completo())
                if p.startswith("/api/trabajo/"):
                    jid = urllib.parse.unquote(p[len("/api/trabajo/"):])
                    job = motor.obtener_trabajo(jid)
                    if not job:
                        return self._env({"error": "Trabajo no encontrado."}, code=HTTPStatus.NOT_FOUND)
                    return self._env(job)
                m_act = re.fullmatch(r"/api/archivo/([^/]+)/actividades", p)
                if m_act:
                    doc_id = urllib.parse.unquote(m_act.group(1))
                    return self._env(motor.actividades_de(doc_id))
                m_vis = re.fullmatch(r"/api/archivo/([^/]+)/vista", p)
                if m_vis:
                    doc_id = urllib.parse.unquote(m_vis.group(1))
                    bloque_id = (qs.get("bloque") or [""])[0]
                    return self._env(motor.vista_de(doc_id, bloque_id))
                self._env({"error": "Ruta no encontrada."}, code=HTTPStatus.NOT_FOUND)
            except ValueError as e:
                self._env({"error": str(e)}, code=HTTPStatus.BAD_REQUEST)
            except FileNotFoundError as e:
                self._env({"error": str(e)}, code=HTTPStatus.NOT_FOUND)
            except (Exception, SystemExit) as e:
                self._env({"error": f"{type(e).__name__}: {e}"}, code=HTTPStatus.INTERNAL_SERVER_ERROR)

        def do_POST(self):
            if not self._ok():
                return
            p = urllib.parse.urlparse(self.path).path
            try:
                if p == "/api/lote/nuevo":
                    return self._env({"lote_id": motor.crear_lote()})
                m_sub = re.fullmatch(r"/api/lote/([^/]+)/archivo", p)
                if m_sub:
                    lid = urllib.parse.unquote(m_sub.group(1))
                    nombre = urllib.parse.unquote(self.headers.get("X-Filename") or "archivo")
                    rel = urllib.parse.unquote(self.headers.get("X-Relpath") or nombre)
                    largo = int(self.headers.get("Content-Length") or "0")
                    return self._env(motor.guardar_archivo_lote(lid, nombre, rel, self.rfile, largo))
                m_eje = re.fullmatch(r"/api/lote/([^/]+)/ejecutar", p)
                if m_eje:
                    lid = urllib.parse.unquote(m_eje.group(1))
                    return self._env(motor.ejecutar_lote(lid))
                if p == "/api/ingresar/rutas":
                    d = self._body_json()
                    rutas = d.get("rutas") or []
                    if not isinstance(rutas, list):
                        raise ValueError("La lista de rutas no es válida.")
                    entradas, omitidos = _recolectar_rutas([str(r) for r in rutas])
                    if not entradas:
                        return self._env({"error": "No se encontraron archivos compatibles en la selección.", "omitidos": omitidos},
                                         code=HTTPStatus.BAD_REQUEST)
                    return self._env(motor.encolar_entradas(entradas, omitidos=omitidos))
                if p in ("/api/elegir/archivos", "/api/elegir/carpeta"):
                    tipo = p.rsplit("/", 1)[-1]
                    rutas = _dialogo_macos(tipo)
                    if not rutas:
                        return self._env({"cancelado": True})
                    entradas, omitidos = _recolectar_rutas(rutas)
                    if not entradas:
                        return self._env({"error": "No se encontraron archivos compatibles en la selección.", "omitidos": omitidos},
                                         code=HTTPStatus.BAD_REQUEST)
                    return self._env(motor.encolar_entradas(entradas, omitidos=omitidos))
                if p == "/api/elegir/drive":
                    rutas = _dialogo_macos("drive")
                    if not rutas:
                        return self._env({"cancelado": True})
                    carpeta = Path(rutas[0]).expanduser().resolve()
                    base.guardar_config({**base.config(), "drive": str(carpeta)})
                    return self._env({"ok": True, "ruta": str(carpeta)})
                if p == "/api/config/drive":
                    d = self._body_json()
                    ruta = Path(str(d.get("ruta") or "")).expanduser().resolve()
                    if not ruta.is_dir():
                        raise ValueError(f"La carpeta no existe: {ruta}")
                    base.guardar_config({**base.config(), "drive": str(ruta)})
                    return self._env({"ok": True, "ruta": str(ruta)})
                if p == "/api/sincronizar":
                    return self._env(motor.sincronizar_ahora())
                if p == "/api/vigilancia":
                    d = self._body_json()
                    motor.vigilancia_activa = bool(d.get("activa"))
                    return self._env({"ok": True, "vigilancia": motor.vigilancia_activa})
                if p == "/api/archivo/accion":
                    res = motor.aplicar_accion(self._body_json())
                    return self._env(res, code=HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST)
                if p == "/api/archivo/abrir_finder":
                    d = self._body_json()
                    res = motor.abrir_en_finder(str(d.get("archivo") or ""))
                    return self._env(res, code=HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST)
                if p == "/api/ia/pedir":
                    d = self._body_json()
                    tarea = str(d.get("tarea") or "")
                    modelo = str(d.get("modelo") or "manual").strip() or "manual"
                    maximo = int(d.get("maximo") or 0)
                    if tarea not in ia.TAREAS:
                        raise ValueError("Tarea de IA no válida.")
                    res = motor.con_base(lambda b: ia.pedir(b, tarea, modelo, maximo))
                    if not res:
                        return self._env({"lote": "", "texto": ""})
                    return self._env({"lote": res[0], "texto": res[1]})
                if p == "/api/ia/entregar":
                    d = self._body_json()
                    lid = _validar_id(str(d.get("lote") or ""), RE_LOTE)
                    respuesta = str(d.get("respuesta") or "")
                    tokens = int(d.get("tokens") or 0)

                    def _ent(b: base.Base):
                        r = ia.entregar(b, lid, respuesta, tokens)
                        if base.drive_disponible():
                            sincronizar.sincronizar(b)
                        return r

                    return self._env(motor.con_base(_ent))
                if p == "/api/ia/soltar":
                    d = self._body_json()
                    lid = _validar_id(str(d.get("lote") or ""), RE_LOTE)
                    motor.con_base(lambda b: ia.soltar(b, lid))
                    return self._env({"ok": True})
                if p == "/api/deshacer":
                    d = self._body_json()
                    cuantos = max(1, min(50, int(d.get("cuantos") or 1)))

                    def _des(b: base.Base):
                        movs = b.deshacer(cuantos)
                        if base.drive_disponible():
                            sincronizar.sincronizar(b)
                        return movs

                    return self._env({"movimientos": motor.con_base(_des)})
                if p == "/api/catalogar":
                    n, sin = motor.con_base(catalogo.catalogar)
                    return self._env({"agregados": n, "esperando_drive": sin})
                if p == "/api/publicar":
                    ruta = motor.con_base(sincronizar.publicar)
                    return self._env({"ok": True, "archivo": str(ruta)})
                self._env({"error": "Ruta no encontrada."}, code=HTTPStatus.NOT_FOUND)
            except KeyError as e:
                self._env({"error": str(e)}, code=HTTPStatus.NOT_FOUND)
            except FileNotFoundError as e:
                self._env({"error": str(e)}, code=HTTPStatus.NOT_FOUND)
            except PermissionError as e:
                self._env({"error": str(e)}, code=HTTPStatus.FORBIDDEN)
            except OverflowError as e:
                self._env({"error": str(e)}, code=HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
            except (ValueError, json.JSONDecodeError) as e:
                self._env({"error": str(e)}, code=HTTPStatus.BAD_REQUEST)
            except (Exception, SystemExit) as e:
                self._env({"error": str(e)[:240]}, code=HTTPStatus.INTERNAL_SERVER_ERROR)

    return Handler


def crear_servidor(puerto: int = PUERTO_DEFECTO, iniciar_vigilante: bool = True) -> tuple[ThreadingHTTPServer, MotorLocal]:
    motor = MotorLocal(iniciar_vigilante=iniciar_vigilante)
    propios: set[str] = set()
    handler = crear_handler(motor, propios)
    try:
        srv = ThreadingHTTPServer(("127.0.0.1", puerto), handler)
    except OSError:
        if puerto == 0:
            motor.cerrar()
            raise
        srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    real = srv.server_address[1]
    propios.update({f"127.0.0.1:{real}", f"localhost:{real}"})
    return srv, motor


def _instancia_activa(puerto: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{puerto}/api/ping", timeout=0.6) as r:
            d = json.loads(r.read().decode("utf-8"))
            return d.get("app") == "preparador-flujo"
    except (urllib.error.URLError, OSError, ValueError):
        return False


def _reenviar_rutas(puerto: int, rutas: list[str]) -> None:
    payload = json.dumps({"rutas": [str(Path(r).expanduser().resolve()) for r in rutas]}).encode("utf-8")
    req = urllib.request.Request(
        f"http://127.0.0.1:{puerto}/api/ingresar/rutas",
        data=payload,
        headers={"Content-Type": "application/json", "Host": f"127.0.0.1:{puerto}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=5):
        pass


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="Preparador de Material Docente conectado a flujo/ y bloques/")
    ap.add_argument("rutas", nargs="*", help="Archivos o carpetas iniciales para ingresar al abrir")
    ap.add_argument("--puerto", type=int, default=PUERTO_DEFECTO, help=f"Puerto local (default: {PUERTO_DEFECTO})")
    ap.add_argument("--no-abrir", action="store_true", help="No abrir el navegador automáticamente")
    args = ap.parse_args(argv)

    if _instancia_activa(args.puerto):
        url = f"http://127.0.0.1:{args.puerto}/"
        if args.rutas:
            _reenviar_rutas(args.puerto, args.rutas)
        if not args.no_abrir:
            webbrowser.open(url)
        return

    srv, motor = crear_servidor(puerto=args.puerto, iniciar_vigilante=True)
    puerto = srv.server_address[1]
    url = f"http://127.0.0.1:{puerto}/"
    if args.rutas:
        entradas, omitidos = _recolectar_rutas(args.rutas)
        if entradas:
            motor.encolar_entradas(entradas, omitidos=omitidos)
            print(f"📂 {len(entradas)} archivo(s) en cola de procesamiento inmediato.")
    print(f"🚀 Preparador de Material corriendo en {url}")
    print("   Presiona Ctrl+C en esta ventana para cerrar.")
    if not args.no_abrir:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n👋 Cerrando Preparador de Material.")
    finally:
        srv.server_close()
        motor.cerrar()


if __name__ == "__main__":
    main()
