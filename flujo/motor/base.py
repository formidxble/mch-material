"""Base del proceso: qué archivo va en qué paso. Vive sólo en este computador, fuera de iCloud y de GitHub."""
from __future__ import annotations

import glob
import hashlib
import json
import os
import re
import sqlite3
import time
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CASA = Path(os.environ.get("FLUJO_DIR") or Path.home() / "Library/Application Support/mch-flujo")

PASOS = [("registrado", "Recibido", "computador"), ("leido", "Texto extraído", "computador"),
         ("clasificado", "Curso y asignatura", "computador"), ("separado", "Separado en actividades", "computador"),
         ("ia_clasifica", "OA y habilidad", "ia"), ("ia_revisa", "Revisión de contenido", "ia"),
         ("persona", "Aprobación docente", "persona"), ("listo", "En el banco", "computador")]
CARPETAS = {"entrada": "1 Por revisar", "proceso": "2 En proceso", "persona": "3 Necesita revisión", "error": "Errores",
            "duplicado": "Duplicados", "privado": "Datos personales", "descartado": "Descartados",
            "sistema": "_sistema"}
EXT = {".pdf", ".docx", ".doc", ".pptx", ".xlsx", ".odt"}

ESQUEMA = """
CREATE TABLE IF NOT EXISTS archivos(id TEXT PRIMARY KEY, md5 TEXT, nombre TEXT, ruta TEXT, origen TEXT, curso TEXT DEFAULT '',
  asignatura TEXT DEFAULT '', unidad TEXT DEFAULT '', tipo TEXT DEFAULT '', paso TEXT, estado TEXT DEFAULT 'ok', detalle TEXT DEFAULT '',
  actualizado TEXT, drive_id TEXT DEFAULT '', extra TEXT DEFAULT '{}');
CREATE INDEX IF NOT EXISTS por_md5 ON archivos(md5);
CREATE TABLE IF NOT EXISTS historial(archivo TEXT, fecha TEXT, quien TEXT, texto TEXT);
CREATE TABLE IF NOT EXISTS lotes(id TEXT PRIMARY KEY, tarea TEXT, modelo TEXT, ids TEXT, creado REAL, vence REAL, estado TEXT,
  tokens INTEGER DEFAULT 0, aceptadas INTEGER DEFAULT 0, rechazadas INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS hechos(actividad TEXT, tarea TEXT, modelo TEXT, intentos INTEGER DEFAULT 0, listo INTEGER DEFAULT 0, nota TEXT DEFAULT '',
  PRIMARY KEY(actividad, tarea));
CREATE TABLE IF NOT EXISTS movimientos(n INTEGER PRIMARY KEY, archivo TEXT, de TEXT, a TEXT, fecha TEXT, deshecho INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS acciones(id TEXT PRIMARY KEY, fecha TEXT, usuario TEXT, resultado TEXT);
"""


def ahora() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def config() -> dict:
    p = CASA / "config.json"
    c = json.loads(p.read_text("utf-8")) if p.exists() else {}
    if not c.get("drive") or not Path(c["drive"]).is_dir():
        # La carpeta raíz se ha llamado «Banco Material» y «mch-material».
        g = [d for n in ("mch-material", "Banco Material") for d in glob.glob(os.path.expanduser(f"~/Library/CloudStorage/GoogleDrive-*/Mi unidad/{n}"))
             if os.path.isdir(os.path.join(d, "archivos"))]
        if g:
            if c.get("drive"):
                c["drive_antes"] = c["drive"]
            c["drive"] = g[0]
            guardar_config(c)
    return c


def guardar_config(c: dict) -> None:
    CASA.mkdir(parents=True, exist_ok=True)
    (CASA / "config.json").write_text(json.dumps(c, ensure_ascii=False, indent=1), "utf-8")


def drive() -> Path:
    d = config().get("drive")
    if not d or not Path(d).is_dir():
        raise SystemExit(f"No encuentro la carpeta del banco en Google Drive. Abre Google Drive o corrige la ruta en {CASA / 'config.json'}")
    return Path(d)


def carpeta(cual: str) -> Path:
    p = drive() / "Importación" / CARPETAS[cual]
    p.mkdir(parents=True, exist_ok=True)
    return p


class Base:
    def __init__(self):
        CASA.mkdir(parents=True, exist_ok=True)
        self.c = sqlite3.connect(CASA / "flujo.sqlite", timeout=60)
        self.c.row_factory = sqlite3.Row
        self.c.execute("PRAGMA journal_mode=WAL")
        self.c.executescript(ESQUEMA)
        c = config()
        if c.get("drive_antes"):                                # cambiaron el nombre de la carpeta raíz
            with self.c:
                self.c.execute("UPDATE archivos SET ruta=replace(ruta,?,?)", (c["drive_antes"] + "/", c["drive"] + "/"))
                self.c.execute("UPDATE movimientos SET de=replace(de,?,?), a=replace(a,?,?)", (c["drive_antes"] + "/", c["drive"] + "/") * 2)
            del c["drive_antes"]
            guardar_config(c)

    def archivos(self, donde: str = "1", *p) -> list[dict]:
        return [self._fila(r) for r in self.c.execute(f"SELECT * FROM archivos WHERE {donde}", p)]

    @staticmethod
    def _fila(r) -> dict:
        d = dict(r)
        d["extra"] = json.loads(d["extra"] or "{}")
        return d

    def archivo(self, i: str) -> dict | None:
        a = self.archivos("id=?", i)
        return a[0] if a else None

    def crear(self, **k) -> None:
        k = {"actualizado": ahora(), **k, "extra": json.dumps(k.get("extra", {}), ensure_ascii=False)}
        with self.c:
            self.c.execute(f"INSERT INTO archivos({','.join(k)}) VALUES({','.join('?' * len(k))})", list(k.values()))

    def cambiar(self, i: str, nota: str = "", quien: str = "computador", **k) -> None:
        """Todo cambio de paso queda en el historial."""
        if "extra" in k:
            k["extra"] = json.dumps(k["extra"], ensure_ascii=False)
        k["actualizado"] = ahora()
        with self.c:
            self.c.execute(f"UPDATE archivos SET {','.join(x + '=?' for x in k)} WHERE id=?", [*k.values(), i])
            if nota:
                self.c.execute("INSERT INTO historial VALUES(?,?,?,?)", (i, ahora(), quien, nota))

    def historial(self, i: str) -> list[list[str]]:
        return [list(r) for r in self.c.execute("SELECT fecha,quien,texto FROM historial WHERE archivo=? ORDER BY rowid", (i,))]

    # ------------------------------------------------------------------ mover: siempre con registro
    def mover(self, a: dict, destino: Path, simular: bool = False) -> Path:
        de = Path(a["ruta"])
        if de.parent == destino:
            return de
        n = destino / de.name
        k = 2
        while n.exists():
            n = destino / f"{de.stem} ({k}){de.suffix}"
            k += 1
        if simular:
            return n
        destino.mkdir(parents=True, exist_ok=True)
        os.rename(de, n)                                        # mismo Drive: conserva el enlace del archivo
        with self.c:
            self.c.execute("INSERT INTO movimientos(archivo,de,a,fecha) VALUES(?,?,?,?)", (a["id"], str(de), str(n), ahora()))
            self.c.execute("UPDATE archivos SET ruta=? WHERE id=?", (str(n), a["id"]))
        a["ruta"] = str(n)
        return n

    def deshacer(self, cuantos: int) -> list[str]:
        out = []
        for m in self.c.execute("SELECT * FROM movimientos WHERE deshecho=0 ORDER BY n DESC LIMIT ?", (cuantos,)).fetchall():
            de, a = Path(m["de"]), Path(m["a"])
            if a.exists() and not de.exists():
                de.parent.mkdir(parents=True, exist_ok=True)
                os.rename(a, de)
                with self.c:
                    self.c.execute("UPDATE movimientos SET deshecho=1 WHERE n=?", (m["n"],))
                    self.c.execute("UPDATE archivos SET ruta=? WHERE id=?", (str(de), m["archivo"]))
                out.append(f"{a.name} → {de.parent.name}")
            else:
                out.append(f"no se pudo: {a.name}")
        return out


def md5(p: Path) -> str:
    h = hashlib.md5()
    with open(p, "rb") as f:
        while b := f.read(1 << 20):
            h.update(b)
    return h.hexdigest()


def texto_de(i: str) -> str:
    p = CASA / "textos" / f"{i}.txt"
    return p.read_text("utf-8") if p.exists() else ""


def quieto(p: Path, seg: int = 20) -> bool:
    """Un archivo que aún se está copiando cambia de tamaño o es muy reciente."""
    s = p.stat()
    return s.st_size > 0 and time.time() - max(s.st_ctime, min(s.st_mtime, time.time())) > seg


def nombre_seguro(s: str) -> str:
    return re.sub(r"[/\\:]", "-", s).strip()
