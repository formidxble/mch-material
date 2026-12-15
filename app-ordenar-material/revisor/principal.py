"""Orquestador: recorre la carpeta, extrae (con caché), revisa, agrupa versiones y exporta."""
from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor

from .chequeos import VERSION_REGLAS, revisar, severidad_doc
from .extraer import EXTENSIONES, Documento, extraer
from .metadatos import TIPOS_PEDAGOGICOS, inferir, norm

CACHE_DIR = os.path.expanduser(os.environ.get("REVISOR_CACHE", "~/.revisor-material"))
IGNORAR_CARPETAS = {".git", "node_modules", "__pycache__", ".Trash", "salida_revisor", "_revision_semantica"}


# ------------------------------------------------------------------ caché ---

class Cache:
    def __init__(self, ruta: str):
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        self.db = sqlite3.connect(ruta)
        self.db.execute("CREATE TABLE IF NOT EXISTS extraccion (ruta TEXT PRIMARY KEY, mtime REAL, tam INTEGER, datos TEXT)")
        self.db.execute("CREATE TABLE IF NOT EXISTS semantica (huella TEXT PRIMARY KEY, datos TEXT, fecha TEXT)")
        self.db.execute("CREATE TABLE IF NOT EXISTS drive_ids (ruta TEXT PRIMARY KEY, mtime REAL, drive_id TEXT)")
        self.db.commit()

    def get(self, ruta: str, mtime: float, tam: int) -> Documento | None:
        r = self.db.execute("SELECT mtime, tam, datos FROM extraccion WHERE ruta=?", (ruta,)).fetchone()
        if r and abs(r[0] - mtime) < 1e-3 and r[1] == tam:
            return Documento.from_dict(json.loads(r[2]))
        return None

    def put(self, ruta: str, mtime: float, tam: int, doc: Documento) -> None:
        self.db.execute("REPLACE INTO extraccion VALUES (?,?,?,?)", (ruta, mtime, tam, json.dumps(doc.to_dict(), ensure_ascii=False)))

    def revisado(self, huella: str) -> bool:
        if not huella:
            return False
        return self.db.execute("SELECT 1 FROM semantica WHERE huella=?", (huella,)).fetchone() is not None

    def guardar_semantica(self, huella: str, datos: dict) -> None:
        self.db.execute("REPLACE INTO semantica VALUES (?,?,datetime('now'))", (huella, json.dumps(datos, ensure_ascii=False)))

    def obtener_semantica(self, huella: str) -> dict | None:
        if not huella:
            return None
        r = self.db.execute("SELECT datos FROM semantica WHERE huella=?", (huella,)).fetchone()
        return json.loads(r[0]) if r else None

    def drive_id(self, ruta: str, mtime: float) -> str | None:
        r = self.db.execute("SELECT mtime, drive_id FROM drive_ids WHERE ruta=?", (ruta,)).fetchone()
        return r[1] if r and abs(r[0] - mtime) < 1e-3 else None

    def put_drive_id(self, ruta: str, mtime: float, did: str) -> None:
        self.db.execute("REPLACE INTO drive_ids VALUES (?,?,?)", (ruta, mtime, did))

    def commit(self) -> None:
        self.db.commit()


# ---------------------------------------------------------------- recorrer ---

def listar_archivos(raiz: str) -> list[str]:
    out = []
    for dirpath, dirnames, files in os.walk(raiz):
        dirnames[:] = [d for d in dirnames if d not in IGNORAR_CARPETAS and not d.startswith(".")]
        for f in files:
            if f.startswith(("~$", ".")):
                continue
            ext = os.path.splitext(f)[1].lower()
            if ext in EXTENSIONES:
                out.append(os.path.join(dirpath, f))
    return sorted(out)


def _extraer_worker(ruta: str) -> tuple[str, dict]:
    return ruta, extraer(ruta).to_dict()


def leer_drive_id(ruta: str) -> str:
    """Google Drive para escritorio (macOS) guarda el ID del archivo como atributo extendido."""
    try:
        if hasattr(os, "getxattr"):
            return os.getxattr(ruta, "user.drive.id").decode()  # type: ignore[attr-defined]
    except OSError:
        pass
    if sys.platform == "darwin":
        try:
            r = subprocess.run(["xattr", "-p", "com.google.drivefs.item-id#S", ruta], capture_output=True, timeout=5)
            if r.returncode == 0:
                return r.stdout.decode().strip()
        except Exception:
            pass
    return ""


# ------------------------------------------------------------- versiones ---

def _lineas_huella(texto: str) -> set[int]:
    out = set()
    for l in texto.split("\n"):
        n = re.sub(r"[\W\d_]+", " ", norm(l)).strip()
        if len(n) >= 25:
            out.add(hash(n))
    return out


def agrupar_versiones(docs: list[dict]) -> None:
    """Asigna grupo_version a documentos casi idénticos (Jaccard de líneas ≥ 0.8).

    Usa un índice invertido por línea, así que escala a miles de documentos sin
    comparar todos contra todos.
    """
    huellas = [_lineas_huella(d["_texto"]) for d in docs]
    frec = Counter(h for hs in huellas for h in hs)
    n = len(docs)
    limite = max(5, n // 50)  # líneas que aparecen en muchos docs = plantilla institucional
    indice: dict[int, list[int]] = defaultdict(list)
    for i, hs in enumerate(huellas):
        for h in hs:
            if frec[h] <= limite:
                indice[h].append(i)
    padre = list(range(n))

    def raiz(x: int) -> int:
        while padre[x] != x:
            padre[x] = padre[padre[x]]
            x = padre[x]
        return x

    candidatos: dict[tuple[int, int], int] = Counter()
    for lst in indice.values():
        if len(lst) < 2:
            continue
        for a in range(len(lst)):
            for b in range(a + 1, len(lst)):
                candidatos[(lst[a], lst[b])] += 1
    for (a, b), comunes in candidatos.items():
        ha, hb = huellas[a], huellas[b]
        if not ha or not hb:
            continue
        j = len(ha & hb) / len(ha | hb)
        if j >= 0.8:
            padre[raiz(a)] = raiz(b)
    grupos: dict[int, list[int]] = defaultdict(list)
    for i in range(n):
        grupos[raiz(i)].append(i)
    gid = 0
    for miembros in grupos.values():
        if len(miembros) < 2:
            continue
        gid += 1
        # Representante: el más reciente
        miembros.sort(key=lambda i: (docs[i]["anio"], docs[i]["mtime"]), reverse=True)
        for k, i in enumerate(miembros):
            docs[i]["grupo_version"] = f"V{gid:04d}"
            docs[i]["version_representante"] = docs[miembros[0]]["id"]
            docs[i]["n_versiones"] = len(miembros)


# ------------------------------------------------------------------ main ---

def ejecutar(raiz: str, salida: str, procesos: int = 0, drive_ids: bool = False,
             lote_tamano: int = 12, max_chars: int = 6000, reenviar: bool = False,
             incluir_gestion: bool = False, abrir: bool = True) -> dict:
    from . import paquete, reporte

    t0 = time.time()
    raiz = os.path.abspath(raiz)
    os.makedirs(salida, exist_ok=True)
    cache = Cache(os.path.join(CACHE_DIR, "cache.sqlite"))
    archivos = listar_archivos(raiz)
    print(f"📂 {len(archivos)} archivos encontrados en {raiz}")

    pendientes, extraidos = [], {}
    for r in archivos:
        st = os.stat(r)
        d = cache.get(r, st.st_mtime, st.st_size)
        if d is None:
            pendientes.append(r)
        else:
            extraidos[r] = d
    print(f"⚡ {len(extraidos)} desde caché, {len(pendientes)} por leer")
    if pendientes:
        procesos = procesos or max(1, (os.cpu_count() or 2) - 1)
        hechos = 0
        with ProcessPoolExecutor(max_workers=procesos) as ex:
            for ruta, dd in ex.map(_extraer_worker, pendientes, chunksize=4):
                doc = Documento.from_dict(dd)
                st = os.stat(ruta)
                cache.put(ruta, st.st_mtime, st.st_size, doc)
                extraidos[ruta] = doc
                hechos += 1
                if hechos % 50 == 0:
                    cache.commit()
                    print(f"   … {hechos}/{len(pendientes)}")
        cache.commit()

    try:
        from spellchecker import SpellChecker  # type: ignore
        dic = SpellChecker(language="es")
    except Exception:
        dic = None
        print("ℹ️  'pyspellchecker' no instalado: se usa solo la lista interna de tildes.")

    docs = []
    for i, ruta in enumerate(archivos, 1):
        doc = extraidos[ruta]
        rel = os.path.relpath(ruta, raiz)
        meta = inferir(rel, doc.texto)
        nombre = os.path.basename(ruta)
        res = revisar(doc.texto, meta, nombre, doc.estado, dic)
        st = os.stat(ruta)
        did = ""
        if drive_ids:
            did = cache.drive_id(ruta, st.st_mtime) or leer_drive_id(ruta)
            if did:
                cache.put_drive_id(ruta, st.st_mtime, did)
        if doc.estado == "google_nativo":
            did = did or doc.detalle
        huella = hashlib.sha1(re.sub(r"\s+", " ", norm(doc.texto)).encode()).hexdigest()[:16] if doc.texto else ""
        sem = cache.obtener_semantica(huella)
        contenido_real, recomendacion = "", ""
        if sem:
            descartar = set(sem.get("descartar_locales") or [])
            locales = [h for h in res["hallazgos"] if h.get("regla") not in descartar]
            res["hallazgos"] = locales + list(sem.get("hallazgos") or [])
            res["severity"] = severidad_doc(res["hallazgos"])
            contenido_real = sem.get("contenido_real", "")
            recomendacion = sem.get("recomendacion", "")
        docs.append({
            "id": f"DOC-{hashlib.sha1(rel.encode()).hexdigest()[:8]}",
            "ruta": rel, "ruta_abs": ruta, "name": nombre,
            "ext": os.path.splitext(nombre)[1].lower(), "tam_kb": round(st.st_size / 1024, 1),
            "mtime": st.st_mtime, "drive_id": did,
            "anio": meta["anio"] or time.localtime(st.st_mtime).tm_year,
            "curso": meta["curso"], "asignatura": meta["asignatura"], "unidad": meta["unidad"],
            "tipo": meta["tipo"], "docente": meta["docente"], "autor_archivo": doc.autor,
            "estado": doc.estado, "estado_detalle": doc.detalle,
            "n_caracteres": len(doc.texto), "imagenes": doc.imagenes, "paginas": doc.paginas,
            "huella": huella, "grupo_version": "", "version_representante": "", "n_versiones": 1,
            "revisado_semantica": bool(sem), "contenido_real": contenido_real, "recomendacion": recomendacion,
            **res,
            "_texto": doc.texto,
        })
    cache.commit()

    # Duplicados exactos y versiones
    por_huella = defaultdict(list)
    for d in docs:
        if d["huella"]:
            por_huella[d["huella"]].append(d)
    agrupar_versiones([d for d in docs if d["_texto"]])
    dup_exactos = sum(len(v) - 1 for v in por_huella.values() if len(v) > 1)

    # Prioridad para revisión semántica
    for d in docs:
        d["requiere_semantica"] = (
            d["estado"] == "ok" and (d["tipo"] in TIPOS_PEDAGOGICOS or incluir_gestion)
            and (not d["version_representante"] or d["version_representante"] == d["id"])
        )

    resumen = {
        "generado": time.strftime("%Y-%m-%d %H:%M"),
        "carpeta": raiz, "version_reglas": VERSION_REGLAS,
        "total": len(docs),
        "por_severidad": dict(Counter(d["severity"] for d in docs)),
        "por_estado": dict(Counter(d["estado"] for d in docs)),
        "por_categoria": dict(Counter(h["categoria"] for d in docs for h in d["hallazgos"] if h.get("severidad") != "info")),
        "duplicados_exactos": dup_exactos,
        "grupos_version": len({d["grupo_version"] for d in docs if d["grupo_version"]}),
        "requieren_semantica": sum(1 for d in docs if d["requiere_semantica"]),
        "revisados_semantica": sum(1 for d in docs if d["revisado_semantica"]),
    }
    pq = paquete.generar(docs, salida, cache, lote_tamano=lote_tamano, max_chars=max_chars, reenviar=reenviar)
    resumen["paquete"] = pq
    resumen["segundos"] = round(time.time() - t0, 1)
    cache.commit()

    archivos_salida = reporte.exportar(docs, resumen, salida)
    print(f"\n✅ Listo en {resumen['segundos']} s")
    print(f"   Severidad: {resumen['por_severidad']}")
    print(f"   Versiones/duplicados: {resumen['grupos_version']} grupos, {dup_exactos} copias exactas")
    print(f"   Revisión semántica: {pq['docs_en_paquete']} docs nuevos en {pq['lotes']} lotes "
          f"(~{pq['tokens_estimados']:,} tokens vs ~{pq['tokens_sin_filtrar']:,} enviando todo)")
    for f in archivos_salida:
        print(f"   → {f}")
    if abrir and sys.platform == "darwin":
        subprocess.run(["open", archivos_salida[0]])
    return resumen
