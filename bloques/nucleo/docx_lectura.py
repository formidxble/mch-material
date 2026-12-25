"""Lee un .docx sin perder nada: devuelve sus elementos en orden, con la numeración
automática de Word ya calculada. No usa IA ni internet."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from docx import Document

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
M = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
WP = "{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}"
WPS = "{http://schemas.microsoft.com/office/word/2010/wordprocessingShape}"
V = "{urn:schemas-microsoft-com:vml}"
O = "{urn:schemas-microsoft-com:office:office}"
# Atributos propios con los que se anota la numeración calculada en cada párrafo.
ETQ, FMT, NIV, SANG = "mch_etq", "mch_fmt", "mch_niv", "mch_sang"

_ROM = [(10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]


def romano(n: int) -> str:
    s = ""
    for v, r in _ROM:
        while n >= v:
            s, n = s + r, n - v
    return s


def _num(fmt: str, n: int) -> str:
    if fmt in ("lowerLetter", "upperLetter"):
        s = ""
        while n > 0:
            n, r = divmod(n - 1, 26)
            s = chr(97 + r) + s
        return s.upper() if fmt == "upperLetter" else s
    if fmt in ("lowerRoman", "upperRoman"):
        return romano(n) if fmt == "upperRoman" else romano(n).lower()
    return str(n)


class _Numerador:
    def __init__(self, doc):
        self.abs, self.nums, self.over = {}, {}, {}
        self.cont: dict[str, dict[int, int]] = {}
        self.vistos: set[str] = set()
        try:
            raiz = doc.part.numbering_part.element
        except Exception:
            return
        for a in raiz.findall(W + "abstractNum"):
            niveles = {}
            for l in a.findall(W + "lvl"):
                g = lambda t, d: (l.find(W + t).get(W + "val") if l.find(W + t) is not None else d)
                ind = l.find(f"{W}pPr/{W}ind")
                izq = (ind.get(W + "left") or ind.get(W + "start") or "") if ind is not None else ""
                niveles[int(l.get(W + "ilvl"))] = (g("numFmt", "decimal"), g("lvlText", "%1."), int(g("start", "1") or 1), izq)
            self.abs[a.get(W + "abstractNumId")] = niveles
        for n in raiz.findall(W + "num"):
            i, a = n.get(W + "numId"), n.find(W + "abstractNumId")
            self.nums[i] = a.get(W + "val") if a is not None else None
            for o in n.findall(W + "lvlOverride"):
                s = o.find(W + "startOverride")
                if s is not None:
                    self.over.setdefault(i, {})[int(o.get(W + "ilvl"))] = int(s.get(W + "val"))

    def etiqueta(self, num: str, niv: int):
        a = self.nums.get(num)
        niveles = self.abs.get(a)
        if not niveles or num == "0" or niv not in niveles:
            return None
        c = self.cont.setdefault(a, {})
        if num not in self.vistos:
            self.vistos.add(num)
            for k, v in self.over.get(num, {}).items():
                c[k] = v - 1
        fmt, plantilla, ini, sang = niveles[niv]
        c[niv] = c.get(niv, ini - 1) + 1
        for k in [k for k in c if k > niv]:
            del c[k]
        if fmt == "bullet":
            return "•", fmt, sang
        if fmt == "none":
            return None
        txt = re.sub(r"%(\d)", lambda m: _num(niveles.get(int(m[1]) - 1, ("decimal",))[0], c.get(int(m[1]) - 1, 1)), plantilla)
        return txt.strip(), fmt, sang


def _estilos_num(doc) -> dict[str, tuple[str, int]]:
    est, base = {}, {}
    for s in doc.styles.element.findall(W + "style"):
        i = s.get(W + "styleId")
        b = s.find(W + "basedOn")
        base[i] = b.get(W + "val") if b is not None else None
        n = s.find(f"{W}pPr/{W}numPr")
        if n is not None and n.find(W + "numId") is not None:
            nv = n.find(W + "ilvl")
            est[i] = (n.find(W + "numId").get(W + "val"), int(nv.get(W + "val")) if nv is not None else 0)
    out = {}
    for i in base:
        j, k = i, 0
        while j and k < 12:
            if j in est:
                out[i] = est[j]
                break
            j, k = base.get(j), k + 1
    return out


def _desenvolver(cuerpo):
    """Quita envoltorios (controles de contenido, control de cambios) dejando lo que contienen."""
    for t in (W + "del", W + "moveFrom"):
        for e in list(cuerpo.iter(t)):
            if e.getparent() is not None and e.getparent().tag != W + "rPr":
                e.getparent().remove(e)
    for t in (W + "sdt", W + "ins", W + "moveTo", W + "smartTag", W + "customXml"):
        for e in list(cuerpo.iter(t)):
            p = e.getparent()
            if p is None or p.tag in (W + "rPr", W + "trPr"):
                continue
            src = e.find(W + "sdtContent") if t.endswith("}sdt") else e
            pos = p.index(e)
            for h in list(src) if src is not None else []:
                p.insert(pos, h)
                pos += 1
            p.remove(e)


def texto_de(el, con_cuadros: bool = False, etiqueta: bool = True) -> str:
    """Texto de un párrafo o tabla. Las celdas se separan con ' | ' y los párrafos con salto."""
    out: list[str] = []

    def rec(e):
        t = e.tag
        if t == MC + "Fallback" or (t == W + "txbxContent" and not con_cuadros):
            return
        if t == W + "p":
            if etiqueta and e.get(ETQ):
                out.append(e.get(ETQ) + " ")
        elif t in (W + "t", M + "t"):
            out.append(e.text or "")
        elif t == W + "tab" and e.getparent().tag == W + "r":
            out.append("\t")
        elif t in (W + "br", W + "cr"):
            out.append("\n")
        if t == M + "f":
            rec_h(e.find(M + "num")); out.append("/"); rec_h(e.find(M + "den"))
            return
        for h in e:
            if isinstance(h.tag, str):
                rec(h)
        if t == W + "p":
            out.append("\n")
        elif t == W + "tc" and e is not el:
            while out and out[-1] == "\n":
                out.pop()
            out.append(" | ")
        elif t == W + "tr":
            if out and out[-1] == " | ":
                out.pop()
            out.append("\n")

    def rec_h(e):
        if e is not None:
            for h in e:
                rec(h)

    rec(el)
    return re.sub(r"[ \u00a0]+", " ", "".join(out)).strip()


def cuenta(el, *tags) -> int:
    n = 0
    for t in tags:
        for e in el.iter(t):
            if not any(a.tag == MC + "Fallback" for a in e.iterancestors()):
                n += 1
    return n


@dataclass
class Unidad:
    """Trozo mínimo que se puede mover: un párrafo, una tabla o una fila de tabla."""
    el: int                      # posición en el cuerpo del documento
    fila: int | None             # fila, si la tabla se separa por filas
    nodo: object
    texto: str = ""
    fmt: str = ""                # numeración automática: decimal, lowerLetter, upperRoman...
    imagenes: int = 0
    dibujos: int = 0
    tabla: bool = False
    extra: dict = field(default_factory=dict)

    @property
    def pos(self):
        return (self.el, self.fila if self.fila is not None else -1)

    @property
    def vacia(self):
        return not (self.texto.strip() or self.imagenes or self.dibujos)


def abrir(ruta: str):
    """Abre y anota. Devuelve (documento, lista de elementos del cuerpo)."""
    doc = Document(ruta)
    cuerpo = doc.element.body
    _desenvolver(cuerpo)
    num, est = _Numerador(doc), _estilos_num(doc)
    defecto = next((s.get(W + "styleId") for s in doc.styles.element.findall(W + "style")
                    if s.get(W + "type") == "paragraph" and s.get(W + "default") == "1"), None)
    for p in cuerpo.iter(W + "p"):
        if any(a.tag == MC + "Fallback" for a in p.iterancestors()):
            continue
        np = p.find(f"{W}pPr/{W}numPr")
        if np is not None and np.find(W + "numId") is not None:
            nv = np.find(W + "ilvl")
            par = (np.find(W + "numId").get(W + "val"), int(nv.get(W + "val")) if nv is not None else 0)
        else:
            ps = p.find(f"{W}pPr/{W}pStyle")
            par = est.get(ps.get(W + "val") if ps is not None else defecto)
        if not par:
            continue
        # Word numera también párrafos vacíos; sólo se ignoran los que no muestran nada.
        r = num.etiqueta(*par)
        if r:
            p.set(ETQ, r[0]); p.set(FMT, r[1]); p.set(NIV, str(par[1])); p.set(SANG, r[2])
    return doc, [e for e in cuerpo if isinstance(e.tag, str)]


def unidad(i: int, fila: int | None, nodo) -> Unidad:
    return Unidad(
        el=i, fila=fila, nodo=nodo, texto=texto_de(nodo), fmt=nodo.get(FMT, ""),
        imagenes=cuenta(nodo, A + "blip", V + "imagedata"),
        dibujos=cuenta(nodo, WPS + "wsp", V + "shape", V + "rect", V + "oval", V + "line"),
        tabla=nodo.tag in (W + "tbl", W + "tr"),
    )
