"""Arma un Word nuevo copiando los bloques tal como están en sus documentos de origen:
texto, tablas, fórmulas, dibujos e imágenes. Sólo cambia la numeración y unifica la letra.
De un PDF no se puede copiar texto editable: se inserta el recorte de la hoja como imagen."""
from __future__ import annotations

import copy
import re
import zipfile
from io import BytesIO

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.opc.packuri import PackURI
from docx.opc.part import Part
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Emu, Pt

from . import banco
from .docx_lectura import ETQ, FMT, MC, NIV, SANG, W, WP, abrir, texto_de
from .segmentar import RE_LETRA, RE_PREG, RE_RANGO, RE_ROM

RNS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
SIMBOLOS = re.compile(r"symbol|wingding|webding|dings", re.I)
PUNTO = 12700          # EMU por punto PDF
DPI = 200


class Fuente:
    """Documento de origen abierto una sola vez."""

    def __init__(self, doc_id: str):
        ruta = banco.original(doc_id)
        self.pdf = None
        if ruta is not None and ruta.suffix == ".pdf":
            from .pdf import PDF

            self.pdf = PDF(ruta)
            return
        self.doc, self.els = abrir(str(banco.RAIZ / "originales" / f"{doc_id}.docx"))
        self.estilos = {s.get(W + "styleId"): s for s in self.doc.styles.element.findall(W + "style")}
        self.clave = re.sub(r"\W", "", doc_id)

    def nodos(self, piezas: list) -> list:
        out = []
        for p in piezas:
            if "filas" in p:
                t = copy.deepcopy(self.els[p["el"]])
                for k, tr in enumerate(t.findall(W + "tr")):
                    if k not in p["filas"]:
                        t.remove(tr)
                out.append(t)
            else:
                out += [copy.deepcopy(e) for e in self.els[p["desde"]:p["hasta"] + 1]]
        return out


class Armador:
    def __init__(self, tamano: float = 11, letra: str = "Calibri"):
        self.doc = Document()
        self.tamano, self.letra = tamano, letra
        s = self.doc.sections[0]
        s.page_width, s.page_height = Cm(21.59), Cm(27.94)
        s.left_margin = s.right_margin = Cm(2)
        s.top_margin = s.bottom_margin = Cm(1.8)
        n = self.doc.styles["Normal"]
        n.font.name, n.font.size = letra, Pt(tamano)
        n.element.rPr.rFonts.set(qn("w:eastAsia"), letra)
        n.paragraph_format.space_after = Pt(3)
        self.ancho = int(s.page_width - s.left_margin - s.right_margin)
        self.fuentes: dict[str, Fuente] = {}
        self.partes: dict[tuple, Part] = {}
        self.n_parte = self.n_id = 0
        self.perdidas: list[str] = []

    def fuente(self, doc_id: str) -> Fuente:
        if doc_id not in self.fuentes:
            self.fuentes[doc_id] = Fuente(doc_id)
        return self.fuentes[doc_id]

    # -------------------------------------------------------------- partes (imágenes, gráficos...)
    def _parte(self, f: Fuente, orig) -> Part:
        k = (f.clave, str(orig.partname))
        if k in self.partes:
            return self.partes[k]
        self.n_parte += 1
        carpeta = "media" if orig.content_type.startswith("image/") else "embeddings"
        nueva = Part(PackURI(f"/word/{carpeta}/b{self.n_parte}.{orig.partname.ext}"), orig.content_type, orig.blob, self.doc.part.package)
        self.partes[k] = nueva
        for rid, rel in orig.rels.items():     # gráficos y SmartArt tienen sus propias partes
            nueva.rels.load(rel.reltype, rel.target_ref if rel.is_external else self._parte(f, rel.target_part), rid, rel.is_external) \
                if hasattr(nueva.rels, "load") else nueva.rels._add_relationship(rel.reltype, rel.target_ref if rel.is_external else self._parte(f, rel.target_part), rid, rel.is_external)
        return nueva

    def _relaciones(self, f: Fuente, el) -> None:
        for e in list(el.iter()):
            if not isinstance(e.tag, str):
                continue
            for a in [a for a in e.attrib if a.startswith(RNS)]:
                rel = f.doc.part.rels.get(e.get(a))
                if rel is None:
                    if e.get(a):
                        del e.attrib[a]
                    continue
                if rel.is_external:
                    e.set(a, self.doc.part.relate_to(rel.target_ref, rel.reltype, is_external=True))
                else:
                    e.set(a, self.doc.part.relate_to(self._parte(f, rel.target_part), rel.reltype))

    # -------------------------------------------------------------- estilos y limpieza
    def _estilo_tabla(self, f: Fuente, sid: str, prof: int = 0) -> str | None:
        s = f.estilos.get(sid)
        if s is None or prof > 8:
            return None
        nid = f"{f.clave}_{sid}"
        raiz = self.doc.styles.element
        if any(x.get(W + "styleId") == nid for x in raiz.findall(W + "style")):
            return nid
        c = copy.deepcopy(s)
        c.set(W + "styleId", nid)
        c.attrib.pop(W + "default", None)
        nombre = c.find(W + "name")
        if nombre is None:                    # hay documentos convertidos cuyos estilos no traen nombre
            nombre = OxmlElement("w:name")
            c.insert(0, nombre)
        nombre.set(W + "val", nid)
        for t in ("link", "next", "aliases"):
            for x in c.findall(W + t):
                c.remove(x)
        for x in c.iter(W + "rFonts"):
            x.attrib.clear()
        b = c.find(W + "basedOn")
        if b is not None:
            padre = self._estilo_tabla(f, b.get(W + "val"), prof + 1)
            if padre:
                b.set(W + "val", padre)
            else:
                c.remove(b)
        raiz.append(c)
        return nid

    def _limpiar(self, f: Fuente, el) -> None:
        for t in ("sectPr", "bookmarkStart", "bookmarkEnd", "proofErr", "commentRangeStart", "commentRangeEnd", "commentReference",
                  "lastRenderedPageBreak", "footnoteReference", "endnoteReference", "pageBreakBefore", "rPrChange", "pPrChange", "tblPrChange", "framePr"):
            for x in list(el.iter(W + t)):
                x.getparent().remove(x)
        for x in list(el.iter(W + "br")):
            if x.get(W + "type") in ("page", "column"):
                x.getparent().remove(x)
        for p in el.iter(W + "p"):
            self._numeracion(p)
            ppr = p.find(W + "pPr")
            est = ppr.find(W + "pStyle") if ppr is not None else None
            if est is not None:
                self._heredar(f, p, est.get(W + "val"))
                ppr.remove(est)
        dentro = lambda x: any(a.tag == W + "txbxContent" for a in x.iterancestors())
        for r in el.iter(W + "rPr"):
            cuadro = dentro(r)
            for x in list(r):
                if x.tag == W + "rStyle" or (x.tag in (W + "sz", W + "szCs") and not cuadro):
                    r.remove(x)
                elif x.tag == W + "rFonts" and not SIMBOLOS.search(" ".join(x.attrib.values())):
                    r.remove(x)
        for t in el.iter(W + "tblStyle"):
            nid = self._estilo_tabla(f, t.get(W + "val"))
            if nid:
                t.set(W + "val", nid)
            else:
                t.set(W + "val", "TableNormal")
        for x in el.iter():
            if not isinstance(x.tag, str):
                continue
            if x.tag in (WP + "docPr",):
                self.n_id += 1
                x.set("id", str(self.n_id))
            for a in (ETQ, FMT, NIV, SANG):
                x.attrib.pop(a, None)
            for a in [a for a in x.attrib if a.startswith(W + "rsid") or a.endswith("}paraId") or a.endswith("}textId")]:
                del x.attrib[a]
        # Imágenes ancladas a la página: en otra página quedarían fuera de lugar, se pasan a la línea.
        for an in list(el.iter(WP + "anchor")):
            v = an.find(WP + "positionV")
            es_foto = an.find(".//{http://schemas.openxmlformats.org/drawingml/2006/picture}pic") is not None
            if v is not None and v.get("relativeFrom") not in ("paragraph", "line"):
                if es_foto:
                    an.tag = WP + "inline"
                    for t in ("simplePos", "positionH", "positionV", "wrapNone", "wrapSquare", "wrapTight", "wrapThrough", "wrapTopAndBottom"):
                        for x in an.findall(WP + t):
                            an.remove(x)
                    for a in list(an.attrib):
                        if a not in ("distT", "distB", "distL", "distR"):
                            del an.attrib[a]
                    for x in list(an):
                        if x.tag.endswith("sizeRelH") or x.tag.endswith("sizeRelV"):
                            an.remove(x)
                else:
                    v.set("relativeFrom", "paragraph")
                    o = v.find(WP + "posOffset")
                    if o is not None:
                        o.text = "0"

    def _heredar(self, f: Fuente, p, sid: str) -> None:
        """Conserva negrita/cursiva/centrado que venían del estilo de párrafo."""
        k, b, i, jc = 0, None, None, None
        while sid and k < 8:
            s = f.estilos.get(sid)
            if s is None:
                break
            for nom in ("b", "i"):
                e = s.find(f"{W}rPr/{W}{nom}")
                if e is not None and (b if nom == "b" else i) is None:
                    v = e.get(W + "val") not in ("0", "false")
                    if nom == "b": b = v
                    else: i = v
            if jc is None and s.find(f"{W}pPr/{W}jc") is not None:
                jc = s.find(f"{W}pPr/{W}jc").get(W + "val")
            o = s.find(W + "basedOn")
            sid, k = (o.get(W + "val") if o is not None else None), k + 1
        if jc and p.find(f"{W}pPr/{W}jc") is None:
            p.get_or_add_pPr().get_or_add_jc().set(W + "val", jc)
        for r in p.findall(W + "r"):
            for nom, v in (("b", b), ("i", i)):
                if v:
                    rp = r.get_or_add_rPr()
                    if rp.find(W + nom) is None:
                        (rp._add_b if nom == "b" else rp._add_i)()

    def _numeracion(self, p) -> None:
        """La numeración automática se escribe como texto: así 'a)' sigue siendo 'a)' en la guía nueva."""
        ppr = p.find(W + "pPr")
        if ppr is not None and ppr.find(W + "numPr") is not None:
            ppr.remove(ppr.find(W + "numPr"))
        et = p.get(ETQ)
        if not et:
            return
        r = _corrida(et + " ")
        ppr = p.get_or_add_pPr()
        ppr.addnext(r)
        ind = ppr.find(W + "ind")
        if ind is None and p.get(SANG):
            ind = ppr.get_or_add_ind()
            ind.set(W + "left", str(min(int(p.get(SANG) or 0), 1000)))
        elif ind is not None:
            ind.attrib.pop(W + "hanging", None)

    # -------------------------------------------------------------- insertar
    def _renumerar(self, nodos: list, n: int | None) -> None:
        """Quita el número antiguo y pone el nuevo en el primer párrafo con texto."""
        ps = [p for e in nodos for p in ([e] if e.tag == W + "p" else e.iter(W + "p"))
              if not any(a.tag in (W + "txbxContent", MC + "Fallback") for a in p.iterancestors())]
        ini = next((p for p in ps if texto_de(p, etiqueta=False)), None)
        rot = f"{n}. " if n else ""
        if ini is not None:
            t = "".join(x.text or "" for x in _textos(ini))
            m = RE_PREG.match(t.replace("\u00a0", " "))
            solo = m or (None if RE_ROM.match(t) else RE_LETRA.match(t))
            # "II.- Lee y responde" pierde el II; "I. ... II. ... III. ..." son afirmaciones y se quedan.
            if solo is None and sum(bool(RE_ROM.match(texto_de(p, etiqueta=False))) for p in ps) == 1:
                solo = RE_ROM.match(t)
            if n is None:                     # texto compartido: sólo pierde un número suelto, no una lista ni una tabla
                otros = sum(bool(RE_PREG.match(texto_de(p, etiqueta=False))) for p in ps)
                solo = m if m and otros == 1 and ini in nodos else None
            elif solo is None and re.fullmatch(r"\s*\d{1,2}\s*", t):
                solo = re.match(r"\s*\d{1,2}\s*", t)
            if solo:
                quita = solo.end()
                while quita < len(t) and t[quita] in " \t\u00a0":
                    quita += 1
                for x in _textos(ini):
                    c = min(quita, len(x.text or ""))
                    x.text, quita = (x.text or "")[c:], quita - c
                    if quita <= 0:
                        break
                primero = next(_textos(ini), None)
                r = primero.getparent() if primero is not None else None
                while r is not None and r.getprevious() is not None and r.getprevious().tag == W + "r" \
                        and [x.tag for x in r.getprevious() if x.tag != W + "rPr"] == [W + "tab"]:
                    r.getparent().remove(r.getprevious())
        if not rot:
            return
        if ini is None or (ini is not (ps[0] if ps else None) and nodos[0].tag != W + "tbl"):
            p = OxmlElement("w:p")
            p.append(_corrida(rot, True))
            nodos.insert(0, p)
        else:
            ppr = ini.find(W + "pPr")
            r = _corrida(rot, True)
            ppr.addnext(r) if ppr is not None else ini.insert(0, r)

    def _achicar(self, el) -> None:
        """Ninguna imagen puede ser más ancha que la hoja."""
        for d in list(el.iter(WP + "inline")) + list(el.iter(WP + "anchor")):
            e = d.find(WP + "extent")
            if e is None or int(e.get("cx", 0)) <= self.ancho:
                continue
            k = self.ancho / int(e.get("cx"))
            for x in d.iter():
                if isinstance(x.tag, str) and (x is e or x.tag.endswith("}ext")) and x.get("cx") and x.get("cy"):
                    x.set("cx", str(int(int(x.get("cx")) * k))); x.set("cy", str(int(int(x.get("cy")) * k)))

    @staticmethod
    def _rango(nodos: list, m: int, usan: int) -> bool:
        """'responde las preguntas 6, 7 y 8' pasa a citar los números de la guía nueva."""
        for e in nodos:
            for p in ([e] if e.tag == W + "p" else e.iter(W + "p")):
                ts = list(_textos(p))
                junto = "".join(x.text or "" for x in ts)
                r = RE_RANGO.search(junto)
                if not r:
                    continue
                nuevo = f"pregunta {m}" if usan == 1 else f"preguntas {m} {'y' if usan == 2 else 'a'} {m + usan - 1}"
                ini, fin = r.span()
                if usan == 1 and junto[:ini].lower().endswith("las "):
                    ini, nuevo = ini - 4, "la " + nuevo
                k = 0
                for x in ts:
                    t = x.text or ""
                    a, b = max(ini - k, 0), min(fin - k, len(t))
                    if a < b:
                        x.text = t[:a] + nuevo + t[b:]
                        nuevo = ""
                    k += len(t)
                return True
        return False

    def poner(self, doc_id: str, piezas: list, numero: int | None = None, renumerar: bool = True, rango: tuple | None = None) -> None:
        f = self.fuente(doc_id)
        if f.pdf:
            return self._poner_recortes(f.pdf, piezas, numero if renumerar else None, rango)
        nodos = f.nodos(piezas)
        if rango and not self._rango(nodos, *rango):
            self._encabezar(*rango)
        for e in nodos:
            self._limpiar(f, e)
            self._relaciones(f, e)
            self._achicar(e)
        if renumerar:
            self._renumerar(nodos, numero)
        # Mantener junta cada pregunta: que no se corte entre dos hojas.
        ps = [e for e in nodos if e.tag == W + "p"]
        if len(nodos) <= 14:
            for p in ps[:-1]:
                p.get_or_add_pPr().get_or_add_keepNext()
        fin = self.doc.element.body.sectPr
        for e in nodos:
            fin.addprevious(e)
        if nodos and nodos[-1].tag == W + "tbl":
            self.texto("")

    def _encabezar(self, m: int, usan: int) -> None:
        cuales = f"la pregunta {m}" if usan == 1 else f"las preguntas {m} {'y' if usan == 2 else 'a'} {m + usan - 1}"
        self.texto(f"Usa la siguiente información para responder {cuales}.", True, junto=True)

    def _poner_recortes(self, pdf, piezas: list, numero: int | None, rango: tuple | None) -> None:
        """El número nuevo va como texto y debajo el recorte, sin el número antiguo si se pudo ubicar."""
        from .pdf import comprimir

        if rango:
            self._encabezar(*rango)
        if numero:
            self.texto(f"{numero}.", True, junto=True).paragraph_format.space_after = 0
        s = self.doc.sections[0]
        alto_max = int(s.page_height - s.top_margin - s.bottom_margin) - Cm(1.6)      # deja lugar al número
        for k, z in enumerate(piezas):
            x0, _, x1, _ = z["caja"]
            ancho = min(self.ancho, int((x1 - x0) * PUNTO))
            blanco = ([z["num"]] if numero and "num" in z else []) + (z.get("tapar", []) if rango else [])
            im = pdf.recorte(z, DPI * min(1.0, ancho / ((x1 - x0) * PUNTO)), blanco)
            alto = int(ancho * im.height / im.width)
            if alto > alto_max:
                ancho, alto = int(ancho * alto_max / alto), int(alto_max)
            self.doc.add_picture(BytesIO(comprimir(im)), width=Emu(ancho), height=Emu(alto))
            f = self.doc.paragraphs[-1].paragraph_format
            f.space_after = Pt(2)
            f.keep_with_next = k < len(piezas) - 1 and len(piezas) <= 4

    def texto(self, t: str, negrita: bool = False, tam: float | None = None, centro: bool = False, junto: bool = False):
        p = self.doc.add_paragraph()
        r = p.add_run(t)
        r.bold = negrita
        if tam:
            r.font.size = Pt(tam)
        if centro:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.keep_with_next = junto
        return p

    def guardar(self) -> bytes:
        b = BytesIO()
        self.doc.save(b)
        return _declarar_espacios(b.getvalue())


ESPACIOS = {
    "mc": "http://schemas.openxmlformats.org/markup-compatibility/2006",
    "wps": "http://schemas.microsoft.com/office/word/2010/wordprocessingShape",
    "wpg": "http://schemas.microsoft.com/office/word/2010/wordprocessingGroup",
    "wpc": "http://schemas.microsoft.com/office/word/2010/wordprocessingCanvas",
    "wpi": "http://schemas.microsoft.com/office/word/2010/wordprocessingInk",
    "wp14": "http://schemas.microsoft.com/office/word/2010/wordprocessingDrawing",
    "w14": "http://schemas.microsoft.com/office/word/2010/wordml",
    "w15": "http://schemas.microsoft.com/office/word/2012/wordml",
    "a14": "http://schemas.microsoft.com/office/drawing/2010/main",
    "aink": "http://schemas.microsoft.com/office/drawing/2016/ink",
    "am3d": "http://schemas.microsoft.com/office/drawing/2017/model3d",
    "cx1": "http://schemas.microsoft.com/office/drawing/2015/9/8/chartex",
}


def _declarar_espacios(blob: bytes) -> bytes:
    """Los dibujos dicen Requires="wps": ese prefijo debe estar declarado en la raíz o Word da el archivo por dañado."""
    ent, sal = zipfile.ZipFile(BytesIO(blob)), BytesIO()
    with zipfile.ZipFile(sal, "w", zipfile.ZIP_DEFLATED) as z:
        for i in ent.infolist():
            d = ent.read(i.filename)
            if i.filename == "word/document.xml":
                x = d.decode("utf-8")
                fin = x.index(">", x.index("<w:document"))
                raiz = x[x.index("<w:document"):fin]
                falta = "".join(f' xmlns:{p}="{u}"' for p, u in ESPACIOS.items() if f"xmlns:{p}=" not in raiz)
                if "mc:Ignorable" not in raiz:
                    falta += ' mc:Ignorable="w14 w15 wp14"'
                d = (x[:fin] + falta + x[fin:]).encode("utf-8")
            z.writestr(i, d)
    return sal.getvalue()


def _textos(p):
    for x in p.iter(W + "t"):
        if not any(a.tag in (W + "txbxContent", MC + "Fallback") for a in x.iterancestors()):
            yield x


def _corrida(t: str, negrita: bool = False):
    r = OxmlElement("w:r")
    if negrita:
        rp = OxmlElement("w:rPr"); rp.append(OxmlElement("w:b")); r.append(rp)
    x = OxmlElement("w:t")
    x.text = t
    x.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    r.append(x)
    return r


def _limpia_instr(t: str) -> str:
    t = re.sub(r"^\s*(?:[íi]tem\s*)?(?:[IVX]+\s*[.)\-:°]+\s*[-–]*|[íi]tem\s+[IVX\d]+\s*[:.\-]*)\s*", "", t, flags=re.I)
    return re.sub(r"\(?\s*(?:puntaje\s*:?\s*)?\d+(?:[.,]\d)?\s*(?:pts?|puntos?|ptos?)\b\.?\s*(?:\(?\s*\d*\s*(?:puntos?|pts?)?\s*c/u\s*\)?)?\s*\)*", "", t, flags=re.I).strip(" .:-") + ("." if t else "")


def armar_guia(ids: list[str], titulo: str, opciones: dict | None = None) -> tuple[bytes, bytes, dict]:
    """Devuelve (guía, pauta, resumen)."""
    op = opciones or {}
    todos = {b["id"]: b for b in banco.bloques()}
    sel = [todos[i] for i in ids if i in todos]
    if not sel:
        raise ValueError("No hay bloques elegidos.")
    a = Armador(float(op.get("tamano", 11)))
    if op.get("colegio"):
        a.texto(op["colegio"], tam=9)
    a.texto(titulo or "Guía de ejercicios", True, a.tamano + 5, True)
    t = a.doc.add_table(rows=1, cols=3)
    t.style = "Table Grid"
    for c, x in zip(t.rows[0].cells, ("Nombre:", "Curso:", "Fecha:")):
        c.text = x
    total = sum((b.get("puntaje") or 0) for b in sel if b["clase"] in ("item", "actividad"))
    oas = sorted({r["codigo"] for b in sel for r in b["referentes"] if r["marco"] == "OA"}, key=lambda s: int(re.search(r"\d+", s)[0]))
    if op.get("mostrar_oa", True) and oas:
        a.texto("Objetivos: " + ", ".join(oas), tam=a.tamano - 1)
    a.texto("")
    puestos: set[str] = set()
    ult_instr, n, resp = "", 0, []
    for k, b in enumerate(sel):
        for e in b["estimulos"]:              # el texto o imagen común se pone una vez, antes de la primera pregunta
            if e in todos and e not in puestos:
                puestos.add(e)
                m = n + 1
                usan = 0
                for x in sel[k:]:
                    if e in x["estimulos"]:
                        usan += 1
                    else:
                        break
                a.poner(todos[e]["doc"], todos[e]["piezas"], rango=(m, usan))
                a.texto("")
        if b["id"] in puestos:
            continue
        puestos.add(b["id"])
        ins = _limpia_instr(b["instruccion"]) if b["instruccion"] else ""
        if ins and ins != ult_instr and len(ins) > 8:
            a.texto(ins, True, junto=True)
        ult_instr = ins
        if b["clase"] in ("item", "actividad"):
            n += 1
            a.poner(b["doc"], b["piezas"], n)
            refs = ", ".join(r["codigo"] for r in b["referentes"])
            resp.append((n, b.get("clave") or "", b.get("puntaje"), refs, b.get("habilidad") or "", b["id"]))
        else:
            a.poner(b["doc"], b["piezas"], renumerar=False)
        a.texto("")
    p = Armador(11)
    p.texto("Pauta: " + (titulo or "Guía"), True, 14)
    t = p.doc.add_table(rows=1, cols=6)
    t.style = "Table Grid"
    for c, x in zip(t.rows[0].cells, ("N°", "Clave", "Puntos", "Objetivo", "Habilidad", "Origen")):
        c.text = x
        c.paragraphs[0].runs[0].bold = True
    for f in resp:
        for c, x in zip(t.add_row().cells, f):
            c.text = "" if x is None else (f"{x:g}" if isinstance(x, float) else str(x))
    sin = [f[0] for f in resp if not f[1]]
    if sin:
        p.texto("")
        p.texto("Sin clave registrada: " + ", ".join(map(str, sin)) + ".")
    return a.guardar(), p.guardar(), {"preguntas": n, "sin_clave": len(sin), "puntaje": total}
