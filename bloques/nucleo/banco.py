"""El banco: carpeta privada con un archivo por documento y las decisiones humanas aparte.

  mch-bloques-privado/
    config.json          ruta de los originales
    originales/<id>.docx copia congelada del documento, .docx o .pdf (así el bloque no cambia si mueven el original)
    documentos/<id>.json bloques propuestos por el separador (se puede regenerar)
    decisiones.json      todo lo que corrigió una persona o la IA (nunca se sobrescribe al regenerar)
    guias/               guías generadas
"""
from __future__ import annotations

import csv
import glob
import hashlib
import json
import os
import re
import shutil
import threading
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
RAIZ = Path(os.environ.get("BLOQUES_DIR") or REPO.parent / "mch-bloques-privado")
_CANDADO = threading.RLock()


def leer(p: Path, defecto=None):
    try:
        return json.loads(Path(p).read_text("utf-8"))
    except FileNotFoundError:
        return defecto


def escribir(p: Path, dato) -> None:
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    t = p.with_suffix(p.suffix + f".{os.getpid()}.tmp")
    t.write_text(json.dumps(dato, ensure_ascii=False, indent=1), "utf-8")
    os.replace(t, p)


def filas(rel: str) -> list[dict]:
    with open(REPO / "data" / rel, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def materiales() -> list[dict]:
    return filas("bd/materiales.csv")


def carpeta_originales() -> Path:
    c = leer(RAIZ / "config.json", {}) or {}
    if c.get("originales") and Path(c["originales"]).is_dir():
        return Path(c["originales"])
    for g in glob.glob(os.path.expanduser("~/Library/CloudStorage/GoogleDrive-*/Mi unidad/Banco Material/archivos")):
        escribir(RAIZ / "config.json", {"originales": g})
        return Path(g)
    raise SystemExit("No encuentro la carpeta de originales. Escríbela en " + str(RAIZ / "config.json"))


def ruta_original(m: dict) -> Path | None:
    base = carpeta_originales() / m["ruta_actual"].split("/", 1)[1]
    for r in [str(base)] + [str(base) + e for e in (".docx", ".pdf", ".doc")]:
        if os.path.isfile(r):
            return Path(r)
    return None


def original(doc_id: str) -> Path | None:
    """La copia congelada del documento, si ya existe."""
    for e in (".docx", ".pdf"):
        p = RAIZ / "originales" / f"{doc_id}{e}"
        if p.exists():
            return p
    return None


def congelado(doc_id: str) -> bool:
    return original(doc_id) is not None


def congelar(doc_id: str, origen: Path | None) -> tuple[Path, str]:
    """Copia el original a `originales/<id>.docx` o `.pdf` (una sola vez) y devuelve (copia, huella)."""
    dst = original(doc_id)
    if dst is None:
        e = ".pdf" if Path(origen).suffix.lower() == ".pdf" else ".docx"
        dst = RAIZ / "originales" / f"{doc_id}{e}"
        dst.parent.mkdir(parents=True, exist_ok=True)
        t = dst.with_suffix(f".{os.getpid()}.tmp")      # una copia a medias (Drive lento) no debe quedar congelada
        shutil.copyfile(origen, t)
        os.replace(t, dst)
    return dst, hashlib.sha256(dst.read_bytes()).hexdigest()[:16]


# ------------------------------------------------------------------ decisiones

def decisiones() -> dict:
    d = leer(RAIZ / "decisiones.json", {}) or {}
    d.setdefault("bloques", {})
    d.setdefault("cortes", {})
    return d


_DECISIONES: tuple[tuple, dict] | None = None


def decisiones_leidas() -> dict:
    """Sólo para consultar, nunca para modificar: no relee el archivo mientras no cambie en el disco."""
    global _DECISIONES
    p = RAIZ / "decisiones.json"
    try:
        s = p.stat()
    except FileNotFoundError:
        return decisiones()
    huella = (str(p), s.st_ino, s.st_mtime_ns, s.st_size)
    previo = _DECISIONES
    if previo is None or previo[0] != huella:
        previo = _DECISIONES = (huella, decisiones())     # la huella se toma antes de leer: si cambia entremedio, se relee
    return previo[1]


def decidir(cambios: dict[str, dict], quien: str = "persona") -> None:
    """Guarda cambios por bloque. Lo que decide una persona no lo pisa la IA."""
    with _CANDADO:
        d = decisiones()
        for i, c in cambios.items():
            b = d["bloques"].setdefault(i, {})
            for k, v in c.items():
                previo = b.get("_por", {}).get(k)
                if quien == "ia" and previo == "persona":
                    continue
                b[k] = v
                b.setdefault("_por", {})[k] = quien
            b["_fecha"] = time.strftime("%Y-%m-%d")
        escribir(RAIZ / "decisiones.json", d)


def cortar(doc_id: str, pos: str, accion: str) -> None:
    """accion: 'unir' (pegar al bloque anterior) o 'cortar' (empezar un bloque aquí)."""
    with _CANDADO:
        d = decisiones()
        c = d["cortes"].setdefault(doc_id, {"unir": [], "cortar": []})
        otra = "cortar" if accion == "unir" else "unir"
        c[otra] = [p for p in c[otra] if p != pos]
        if pos not in c[accion]:
            c[accion].append(pos)
        escribir(RAIZ / "decisiones.json", d)


_CACHE: dict[str, tuple[float, dict]] = {}


def documento(doc_id: str) -> dict:
    p = RAIZ / "documentos" / f"{doc_id}.json"
    t = p.stat().st_mtime
    if doc_id not in _CACHE or _CACHE[doc_id][0] != t:
        _CACHE[doc_id] = (t, leer(p))
    return _CACHE[doc_id][1]


def documentos() -> list[dict]:
    return [documento(Path(p).stem) for p in sorted(glob.glob(str(RAIZ / "documentos" / "*.json")))]


def bloques(con_descartados: bool = True) -> list[dict]:
    """Todos los bloques, con las decisiones ya aplicadas."""
    dec = decisiones()["bloques"]
    out = []
    for d in documentos():
        meta = {k: d[k] for k in ("curso", "asignatura", "unidad", "anio", "fuente", "nombre", "rol", "drive", "auditoria")}
        meta["formato_origen"] = d.get("formato_origen", "docx")
        for b in d["bloques"]:
            x = {**meta, "doc": d["id"], **b}
            c = dec.get(b["id"])
            if c:
                x.update({k: v for k, v in c.items() if not k.startswith("_")})
                x["_por"] = c.get("_por", {})
            if con_descartados or x.get("estado") != "descartado":
                out.append(x)
    return out


def limpia_id(material_id: str) -> str:
    return re.sub(r"^MAT-", "", material_id)
