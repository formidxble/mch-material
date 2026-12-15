"""Extracción de texto local, liviana y sin IA.

- DOCX / PPTX / XLSX / ODT: se leen directamente del ZIP + XML (solo biblioteca estándar).
  En DOCX se reconstruye la numeración automática de Word (a), b), 1., I.) para que
  los chequeos de estructura no den falsos positivos.
- PDF: usa `pypdf` si está instalado. Si el PDF no tiene texto se marca como escaneado.
- DOC (Word 97-2003): en macOS usa `textutil` (incluido en el sistema); si no, `antiword`.
- .gdoc/.gsheet/.gslides (accesos directos de Google Drive para escritorio): no tienen
  contenido local; se registran con su ID para revisarlos aparte.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import zipfile
from dataclasses import dataclass, field
from xml.etree import ElementTree as ET

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
TEXT_NS = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
DC = "{http://purl.org/dc/elements/1.1/}"
CP = "{http://schemas.openxmlformats.org/package/2006/metadata/core-properties}"

EXTENSIONES = {".docx", ".doc", ".pdf", ".pptx", ".xlsx", ".odt", ".gdoc", ".gsheet", ".gslides"}


@dataclass
class Documento:
    texto: str = ""
    lineas: list[str] = field(default_factory=list)
    imagenes: int = 0
    paginas: int = 0
    autor: str = ""
    modificado_por: str = ""
    estado: str = "ok"  # ok | escaneado | sin_soporte | error | google_nativo | vacio
    detalle: str = ""

    def to_dict(self) -> dict:
        return {
            "texto": self.texto,
            "imagenes": self.imagenes,
            "paginas": self.paginas,
            "autor": self.autor,
            "modificado_por": self.modificado_por,
            "estado": self.estado,
            "detalle": self.detalle,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Documento":
        doc = cls(**{k: d.get(k, v) for k, v in cls().to_dict().items()})
        doc.lineas = doc.texto.split("\n") if doc.texto else []
        return doc


# ---------------------------------------------------------------- DOCX ----

_ROMAN = [(1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"),
          (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]


def _roman(n: int) -> str:
    out = ""
    for v, s in _ROMAN:
        while n >= v:
            out += s
            n -= v
    return out


def _letter(n: int) -> str:
    s = ""
    while n > 0:
        n, r = divmod(n - 1, 26)
        s = chr(97 + r) + s
    return s


def _fmt_num(fmt: str, n: int) -> str:
    if fmt == "lowerLetter":
        return _letter(n)
    if fmt == "upperLetter":
        return _letter(n).upper()
    if fmt == "lowerRoman":
        return _roman(n).lower()
    if fmt == "upperRoman":
        return _roman(n)
    if fmt in ("bullet", "none"):
        return ""
    return str(n)


class _Numerador:
    """Reconstruye (aproximadamente) la numeración automática de Word."""

    def __init__(self, xml: bytes | None):
        self.num_to_abs: dict[str, str] = {}
        self.niveles: dict[str, dict[str, tuple[str, str, int]]] = {}
        self.overrides: dict[str, dict[str, int]] = {}
        self.contadores: dict[str, dict[int, int]] = {}
        if not xml:
            return
        root = ET.fromstring(xml)
        for absn in root.findall(f"{W}abstractNum"):
            aid = absn.get(f"{W}abstractNumId")
            lv = {}
            for l in absn.findall(f"{W}lvl"):
                il = l.get(f"{W}ilvl")
                fmt = l.find(f"{W}numFmt")
                txt = l.find(f"{W}lvlText")
                start = l.find(f"{W}start")
                lv[il] = (
                    fmt.get(f"{W}val") if fmt is not None else "decimal",
                    txt.get(f"{W}val") if txt is not None else "%1.",
                    int(start.get(f"{W}val")) if start is not None else 1,
                )
            self.niveles[aid] = lv
        for num in root.findall(f"{W}num"):
            nid = num.get(f"{W}numId")
            a = num.find(f"{W}abstractNumId")
            if a is not None:
                self.num_to_abs[nid] = a.get(f"{W}val")
            for ov in num.findall(f"{W}lvlOverride"):
                so = ov.find(f"{W}startOverride")
                if so is not None:
                    self.overrides.setdefault(nid, {})[ov.get(f"{W}ilvl")] = int(so.get(f"{W}val"))

    def etiqueta(self, num_id: str, ilvl: str) -> str:
        aid = self.num_to_abs.get(num_id)
        if aid is None or num_id == "0":
            return ""
        lv = self.niveles.get(aid, {})
        il = int(ilvl or 0)
        cont = self.contadores.setdefault(num_id, {})
        fmt, txt, start = lv.get(str(il), ("decimal", "%1.", 1))
        start = self.overrides.get(num_id, {}).get(str(il), start)
        cont[il] = cont.get(il, start - 1) + 1
        for k in list(cont):
            if k > il:
                del cont[k]
        if fmt == "bullet":
            return "•"
        if fmt == "none":
            return ""

        def rep(m: re.Match) -> str:
            k = int(m.group(1)) - 1
            f, _, s = lv.get(str(k), ("decimal", "", 1))
            return _fmt_num(f, cont.get(k, s))

        return re.sub(r"%(\d)", rep, txt)


def _parrafo_docx(p: ET.Element, numerador: _Numerador) -> str:
    partes = []
    for el in p.iter():
        tag = el.tag
        if tag == f"{W}t":
            partes.append(el.text or "")
        elif tag == f"{W}tab":
            partes.append("\t")
        elif tag in (f"{W}br", f"{W}cr"):
            partes.append("\n")
        elif tag == f"{W}sym":
            partes.append("□")
    texto = "".join(partes)
    ppr = p.find(f"{W}pPr")
    if ppr is not None:
        numpr = ppr.find(f"{W}numPr")
        if numpr is not None:
            nid = numpr.find(f"{W}numId")
            il = numpr.find(f"{W}ilvl")
            et = numerador.etiqueta(
                nid.get(f"{W}val") if nid is not None else "0",
                il.get(f"{W}val") if il is not None else "0",
            )
            if et and texto.strip():
                texto = f"{et} {texto}"
    return texto


def _bloques_docx(body: ET.Element, numerador: _Numerador) -> list[str]:
    lineas: list[str] = []
    for el in body:
        if el.tag == f"{W}p":
            lineas.append(_parrafo_docx(el, numerador))
        elif el.tag == f"{W}tbl":
            for tr in el.iter(f"{W}tr"):
                celdas = []
                for tc in tr.findall(f"{W}tc"):
                    sub = _bloques_docx(tc, numerador)
                    celdas.append(" ".join(s.strip() for s in sub if s.strip()))
                fila = " | ".join(c for c in celdas if c)
                if fila:
                    lineas.append(fila)
        elif el.tag == f"{W}sdt":
            cont = el.find(f"{W}sdtContent")
            if cont is not None:
                lineas.extend(_bloques_docx(cont, numerador))
    return lineas


def _core_props(z: zipfile.ZipFile, doc: Documento) -> None:
    try:
        root = ET.fromstring(z.read("docProps/core.xml"))
        c = root.find(f"{DC}creator")
        m = root.find(f"{CP}lastModifiedBy")
        doc.autor = (c.text or "") if c is not None else ""
        doc.modificado_por = (m.text or "") if m is not None else ""
    except Exception:
        pass


def _docx(path: str) -> Documento:
    doc = Documento()
    with zipfile.ZipFile(path) as z:
        nombres = z.namelist()
        numerador = _Numerador(z.read("word/numbering.xml") if "word/numbering.xml" in nombres else None)
        lineas: list[str] = []
        # Encabezados primero (suelen traer colegio, curso, asignatura)
        for n in sorted(x for x in nombres if re.match(r"word/header\d*\.xml", x)):
            root = ET.fromstring(z.read(n))
            lineas.extend(_bloques_docx(root, numerador))
        body = ET.fromstring(z.read("word/document.xml")).find(f"{W}body")
        if body is not None:
            lineas.extend(_bloques_docx(body, numerador))
        for n in sorted(x for x in nombres if re.match(r"word/(footnotes|endnotes)\.xml", x)):
            root = ET.fromstring(z.read(n))
            for p in root.iter(f"{W}p"):
                lineas.append(_parrafo_docx(p, numerador))
        doc.imagenes = sum(1 for x in nombres if x.startswith("word/media/"))
        _core_props(z, doc)
    doc.lineas = _limpiar_lineas(lineas)
    doc.texto = "\n".join(doc.lineas)
    return doc


# ---------------------------------------------------------- PPTX / XLSX / ODT

def _pptx(path: str) -> Documento:
    doc = Documento()
    with zipfile.ZipFile(path) as z:
        slides = sorted(
            (x for x in z.namelist() if re.match(r"ppt/slides/slide\d+\.xml", x)),
            key=lambda s: int(re.findall(r"\d+", s)[-1]),
        )
        lineas = []
        for i, s in enumerate(slides, 1):
            lineas.append(f"[Diapositiva {i}]")
            root = ET.fromstring(z.read(s))
            for p in root.iter(f"{A}p"):
                t = "".join(x.text or "" for x in p.iter(f"{A}t"))
                if t.strip():
                    lineas.append(t)
        doc.paginas = len(slides)
        doc.imagenes = sum(1 for x in z.namelist() if x.startswith("ppt/media/"))
        _core_props(z, doc)
    doc.lineas = _limpiar_lineas(lineas)
    doc.texto = "\n".join(doc.lineas)
    return doc


def _xlsx(path: str) -> Documento:
    doc = Documento()
    with zipfile.ZipFile(path) as z:
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in root.findall(f"{S}si"):
                shared.append("".join(t.text or "" for t in si.iter(f"{S}t")))
        lineas = []
        for s in sorted(x for x in z.namelist() if re.match(r"xl/worksheets/sheet\d+\.xml", x)):
            root = ET.fromstring(z.read(s))
            for row in root.iter(f"{S}row"):
                vals = []
                for c in row.findall(f"{S}c"):
                    v = c.find(f"{S}v")
                    if v is None:
                        isel = c.find(f"{S}is")
                        if isel is not None:
                            vals.append("".join(t.text or "" for t in isel.iter(f"{S}t")))
                        continue
                    if c.get("t") == "s":
                        try:
                            vals.append(shared[int(v.text)])
                        except (ValueError, IndexError):
                            pass
                    else:
                        vals.append(v.text or "")
                if any(x.strip() for x in vals):
                    lineas.append(" | ".join(x for x in vals if x.strip()))
        _core_props(z, doc)
    doc.lineas = _limpiar_lineas(lineas)
    doc.texto = "\n".join(doc.lineas)
    return doc


def _odt(path: str) -> Documento:
    doc = Documento()
    with zipfile.ZipFile(path) as z:
        root = ET.fromstring(z.read("content.xml"))
        lineas = []
        for el in root.iter():
            if el.tag in (f"{TEXT_NS}p", f"{TEXT_NS}h"):
                lineas.append("".join(el.itertext()))
        doc.imagenes = sum(1 for x in z.namelist() if x.startswith("Pictures/"))
    doc.lineas = _limpiar_lineas(lineas)
    doc.texto = "\n".join(doc.lineas)
    return doc


# ---------------------------------------------------------------- PDF ----

def _pdf(path: str) -> Documento:
    doc = Documento()
    try:
        from pypdf import PdfReader  # type: ignore
    except ImportError:
        doc.estado = "sin_soporte"
        doc.detalle = "Instala 'pypdf' para leer PDF (pip3 install pypdf)"
        return doc
    import logging

    logging.getLogger("pypdf").setLevel(logging.ERROR)
    r = PdfReader(path)
    doc.paginas = len(r.pages)
    lineas = []
    for p in r.pages:
        try:
            lineas.extend((p.extract_text() or "").split("\n"))
        except Exception:
            continue
    try:
        meta = r.metadata or {}
        doc.autor = str(meta.get("/Author", "") or "")
    except Exception:
        pass
    doc.lineas = _limpiar_lineas(lineas)
    doc.texto = "\n".join(doc.lineas)
    if len(doc.texto.strip()) < 40 * max(1, doc.paginas) // 2:
        doc.estado = "escaneado"
        doc.detalle = "PDF sin capa de texto (probablemente escaneado). Requiere OCR o revisión visual."
    return doc


# ---------------------------------------------------------------- DOC ----

def _doc(path: str) -> Documento:
    doc = Documento()
    salida = None
    if shutil.which("textutil"):  # macOS
        r = subprocess.run(["textutil", "-convert", "txt", "-stdout", path],
                           capture_output=True, timeout=60)
        if r.returncode == 0:
            salida = r.stdout.decode("utf-8", "replace")
    if salida is None and shutil.which("antiword"):
        r = subprocess.run(["antiword", "-w", "0", path], capture_output=True, timeout=60)
        if r.returncode == 0:
            salida = r.stdout.decode("utf-8", "replace")
    if salida is None:
        doc.estado = "sin_soporte"
        doc.detalle = "No se pudo leer .doc (en macOS se usa 'textutil'; en Linux instala 'antiword')"
        return doc
    doc.lineas = _limpiar_lineas(salida.split("\n"))
    doc.texto = "\n".join(doc.lineas)
    return doc


def _google_nativo(path: str) -> Documento:
    doc = Documento(estado="google_nativo")
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        doc.detalle = data.get("doc_id") or data.get("resource_id", "") or ""
    except Exception:
        doc.detalle = ""
    return doc


# ------------------------------------------------------------- común ----

def _limpiar_lineas(lineas: list[str]) -> list[str]:
    out = []
    for l in lineas:
        for sub in l.split("\n"):
            s = sub.replace("\u00a0", " ").replace("\u200b", "").rstrip()
            s = re.sub(r"[ \t]{2,}", " ", s)
            if s.strip():
                out.append(s.strip())
    return out


def extraer(path: str) -> Documento:
    ext = ("." + path.rsplit(".", 1)[-1].lower()) if "." in path else ""
    try:
        if ext == ".docx":
            doc = _docx(path)
        elif ext == ".pptx":
            doc = _pptx(path)
        elif ext == ".xlsx":
            doc = _xlsx(path)
        elif ext == ".odt":
            doc = _odt(path)
        elif ext == ".pdf":
            doc = _pdf(path)
        elif ext == ".doc":
            doc = _doc(path)
        elif ext in (".gdoc", ".gsheet", ".gslides"):
            doc = _google_nativo(path)
        else:
            doc = Documento(estado="sin_soporte", detalle=f"Extensión {ext} no soportada")
    except zipfile.BadZipFile:
        doc = Documento(estado="error", detalle="Archivo dañado o no es un Office válido")
    except Exception as e:  # noqa: BLE001
        doc = Documento(estado="error", detalle=f"{type(e).__name__}: {e}")
    if doc.estado == "ok" and len(doc.texto.strip()) < 20:
        doc.estado = "vacio"
        doc.detalle = "El documento casi no tiene texto (¿solo imágenes?)"
    return doc
