"""Página local para revisar bloques y armar guías. Sólo responde en este computador."""
from __future__ import annotations

import json
import re
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse

from . import banco
from .armar import armar_guia
from .clasificar import SugeridorOA
from .procesar import separar_lista
from .vista import ver

WEB = Path(__file__).resolve().parents[1] / "web" / "index.html"
MARCOS = Path(__file__).resolve().parents[1] / "marcos"
CAMPOS = {"estado", "referentes", "clave", "clave_origen", "habilidad", "nivel", "puntaje", "clase"}


def material(doc_id: str) -> dict:
    """La fila del catálogo; si el documento aún no está ahí, se arma con lo que se guardó al separarlo."""
    for m in banco.materiales():
        if banco.limpia_id(m["material_id"]) == doc_id:
            return m
    d = banco.documento(doc_id)
    return {"material_id": d["id"], "nombre_archivo": d["nombre"], "curso": d["curso"], "asignatura": d["asignatura"],
            "unidad": d["unidad"], "anio": d["anio"], "tipo_recurso": d["tipo"], "fuente_origen": d["fuente"],
            "url_drive": d["drive"], "oas_codigos": " ".join(d["oas"])}


def hacer(puerto: int):
    propios = {f"127.0.0.1:{puerto}", f"localhost:{puerto}"}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _env(self, cuerpo, tipo="application/json", cod=200, extra=None):
            if not isinstance(cuerpo, bytes):
                cuerpo = json.dumps(cuerpo, ensure_ascii=False).encode()
            self.send_response(cod)
            self.send_header("Content-Type", tipo + ("; charset=utf-8" if "json" in tipo or "html" in tipo else ""))
            self.send_header("Content-Length", str(len(cuerpo)))
            self.send_header("Cache-Control", "no-store")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(cuerpo)

        def _ok(self):
            """Otra página web abierta en el navegador no puede leer ni cambiar el banco."""
            o = self.headers.get("Origin")
            if self.headers.get("Host") not in propios or (o and urlparse(o).netloc not in propios):
                self._env({"error": "origen no permitido"}, cod=403)
                return False
            return True

        def do_GET(self):
            if not self._ok():
                return
            u = urlparse(self.path)
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            try:
                if u.path == "/":
                    return self._env(WEB.read_bytes(), "text/html")
                if u.path == "/api/bloques":
                    return self._env([{k: v for k, v in b.items() if k not in ("huella", "piezas", "cortes", "alternativas")} | {"texto": b["texto"][:700]} for b in banco.bloques()])
                if u.path == "/api/ver":
                    b = next(b for b in banco.bloques() if b["id"] == q["id"])
                    return self._env({"html": ver(b), "alternativas": [a[0] for a in b["alternativas"]]})
                if u.path == "/api/oas":
                    s = SugeridorOA(q["curso"], q["asignatura"])
                    return self._env([{"codigo": k, "desc": re.sub(r"\s+", " ", v["desc"]), "eje": v["eje"], "simce": s.simce.get(k, [])} for k, v in s.oa.items()])
                if u.path == "/api/marcos":
                    return self._env({p.stem: banco.leer(p) for p in MARCOS.glob("*.json")})
                if u.path.startswith("/guias/"):
                    p = banco.RAIZ / "guias" / Path(unquote(u.path[7:])).name
                    return self._env(p.read_bytes(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                                     extra={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(p.name)}"})
                self._env({"error": "no existe"}, cod=404)
            except (KeyError, StopIteration, FileNotFoundError):
                self._env({"error": "no encontrado"}, cod=404)
            except Exception as e:
                self._env({"error": f"{type(e).__name__}: {e}"}, cod=500)

        def do_POST(self):
            if not self._ok():
                return
            try:
                d = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
                if self.path == "/api/decidir":
                    c = {k: v for k, v in d["cambios"].items() if k in CAMPOS}
                    banco.decidir({i: c for i in d["ids"]})
                    return self._env({"ok": True})
                if self.path == "/api/cortar":
                    banco.cortar(d["doc"], str(d["pos"]), "unir" if d["accion"] == "unir" else "cortar")
                    r = separar_lista([material(d["doc"])])
                    return self._env({"ok": not r["malos"]})
                if self.path == "/api/guia":
                    g, p, r = armar_guia(d["ids"], d["titulo"], d.get("opciones"))
                    base = re.sub(r"[^\w°\- ]", "", d["titulo"]).strip()[:80] or "Guía"
                    c = banco.RAIZ / "guias"
                    c.mkdir(parents=True, exist_ok=True)
                    n, nombre = 1, base
                    while (c / f"{nombre}.docx").exists():
                        n += 1
                        nombre = f"{base} ({n})"
                    (c / f"{nombre}.docx").write_bytes(g)
                    (c / f"{nombre} - pauta.docx").write_bytes(p)
                    banco.escribir(c / f"{nombre}.json", {"titulo": d["titulo"], "bloques": d["ids"]})
                    return self._env({"guia": f"{nombre}.docx", "pauta": f"{nombre} - pauta.docx", **r})
                self._env({"error": "no existe"}, cod=404)
            except ValueError as e:
                self._env({"error": str(e)}, cod=400)
            except Exception as e:
                self._env({"error": f"{type(e).__name__}: {e}"}, cod=500)

    return ThreadingHTTPServer(("127.0.0.1", puerto), H)


def servir(puerto: int, abrir: bool = True) -> None:
    s = hacer(puerto)
    print(f"Banco de bloques en http://localhost:{puerto}  (Control+C para cerrar)")
    if abrir:
        webbrowser.open(f"http://localhost:{puerto}")
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        pass
