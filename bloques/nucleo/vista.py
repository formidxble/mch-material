"""Vista previa en HTML de un bloque: suficiente para reconocerlo, no reemplaza al Word."""
from __future__ import annotations

import base64
import html
from functools import lru_cache

from . import banco
from .armar import Fuente
from .docx_lectura import A, ETQ, M, MC, O, V, W, WP, WPS

R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


@lru_cache(maxsize=24)
def fuente(doc_id: str) -> Fuente:
    return Fuente(doc_id)


def _img(f: Fuente, rid: str, ancho: float | None, recorte=None, alto: float | None = None) -> str:
    try:
        p = f.doc.part.related_parts[rid]
    except KeyError:
        return ""
    if p.content_type not in ("image/png", "image/jpeg", "image/gif", "image/bmp", "image/svg+xml", "image/webp"):
        return '<span class="nov">[imagen en formato antiguo: se verá en el Word]</span>'
    if recorte is not None and ancho and alto:
        l, r, t, b = (int(recorte.get(k, 0) or 0) / 100000 for k in "lrtb")
        if (l or r or t or b) and l + r < 1 and t + b < 1:
            z = min(1, 640 / ancho)
            w, h = ancho * z / (1 - l - r), alto * z / (1 - t - b)
            return (f'<span class="rec" style="width:{ancho * z:.0f}px;height:{alto * z:.0f}px"><img alt="" src="data:{p.content_type};base64,{base64.b64encode(p.blob).decode()}" '
                    f'style="width:{w:.0f}px;height:{h:.0f}px;margin-left:{-l * w:.0f}px;margin-top:{-t * h:.0f}px"></span>')
    w = f' style="width:{min(ancho, 640):.0f}px"' if ancho else ""
    return f'<img alt="" src="data:{p.content_type};base64,{base64.b64encode(p.blob).decode()}"{w}>'


def _rec(f: Fuente, e) -> str:
    t = e.tag
    if not isinstance(t, str) or t == MC + "Fallback":
        return ""
    if t == W + "p":
        c = "".join(_rec(f, h) for h in e)
        et = f"{html.escape(e.get(ETQ))} " if e.get(ETQ) else ""
        jc = e.find(f"{W}pPr/{W}jc")
        al = ' class="c"' if jc is not None and jc.get(W + "val") == "center" else ""
        return f"<p{al}>{et}{c}</p>" if (c.strip() or et) else ""
    if t == W + "r":
        c = "".join(_rec(f, h) for h in e if h.tag != W + "rPr")
        rp = e.find(W + "rPr")
        if rp is not None and c.strip():
            on = lambda n: rp.find(W + n) is not None and rp.find(W + n).get(W + "val") not in ("0", "false", "none")
            for n, h in (("b", "b"), ("i", "i"), ("u", "u"), ("strike", "s")):
                if on(n):
                    c = f"<{h}>{c}</{h}>"
            va = rp.find(W + "vertAlign")
            if va is not None and va.get(W + "val") in ("superscript", "subscript"):
                h = "sup" if va.get(W + "val") == "superscript" else "sub"
                c = f"<{h}>{c}</{h}>"
        return c
    if t in (W + "t", M + "t"):
        return html.escape(e.text or "")
    if t == W + "tab":
        return "&emsp;" if e.getparent().tag == W + "r" else ""
    if t in (W + "br", W + "cr"):
        return "" if e.get(W + "type") else "<br>"
    if t == W + "tbl":
        fs = "".join("<tr>" + "".join(_celda(f, c) for c in tr.findall(W + "tc")) + "</tr>" for tr in e.findall(W + "tr"))
        return f"<table>{fs}</table>"
    if t in (WP + "inline", WP + "anchor"):
        ex = e.find(WP + "extent")
        ancho = int(ex.get("cx")) / 9525 if ex is not None else None
        bl = list(e.iter(A + "blip"))
        alto = int(ex.get("cy")) / 9525 if ex is not None else None
        s = "".join(_img(f, b.get(R + "embed"), ancho if len(bl) == 1 else None, b.getparent().find(A + "srcRect") if len(bl) == 1 else None, alto)
                    for b in bl if b.get(R + "embed"))
        cuadros = "".join(_rec(f, h) for x in e.iter(W + "txbxContent") for h in x)
        if cuadros:
            s += f'<span class="cuadro">{cuadros}</span>'
        elif not bl:
            s += '<span class="nov">[dibujo]</span>'
        return s
    if t == M + "f":
        g = lambda n: "".join(_rec(f, h) for h in e.find(M + n)) if e.find(M + n) is not None else ""
        return f'<span class="fr"><span>{g("num")}</span><span>{g("den")}</span></span>'
    if t == V + "imagedata":
        return _img(f, e.get(R + "id"), None)
    if t == O + "OLEObject":
        return ""
    if t.endswith("}pPr") or t.endswith("}tblPr"):
        return ""
    return "".join(_rec(f, h) for h in e)


def _celda(f: Fuente, c) -> str:
    g = c.find(f"{W}tcPr/{W}gridSpan")
    s = f' colspan="{g.get(W + "val")}"' if g is not None else ""
    return f"<td{s}>" + "".join(_rec(f, h) for h in c) + "</td>"


def _ver_recortes(f: Fuente, piezas: list) -> str:
    """Cada recorte, cortado en franjas por renglón para que «Dividir» sepa dónde se hizo clic."""
    from .pdf import comprimir

    out = []
    for z in piezas:
        im = f.pdf.recorte(z, 110)
        y0, y1 = z["caja"][1], z["caja"][3]
        k = im.height / (y1 - y0)
        cortes: list = []
        for p, y in sorted(z.get("lin", []), key=lambda x: x[1]):
            if not cortes:
                cortes.append((p, y0))
            elif y - 1.5 > cortes[-1][1] + 4 and y - 1.5 < y1:
                cortes.append((p, y - 1.5))
        for i, (p, desde) in enumerate(cortes or [("", y0)]):
            hasta = cortes[i + 1][1] if i + 1 < len(cortes) else y1
            trozo = im.crop((0, round((desde - y0) * k), im.width, round((hasta - y0) * k)))
            if not trozo.height:
                continue
            blob = comprimir(trozo)
            tipo = "image/png" if blob[:4] == b"\x89PNG" else "image/jpeg"
            out.append(f'<div class="u" data-pos="{p}"><img alt="" style="display:block;width:{min(im.width, 640)}px" '
                       f'src="data:{tipo};base64,{base64.b64encode(blob).decode()}"></div>')
    return "".join(out)


def ver(bloque: dict) -> str:
    f = fuente(bloque["doc"])
    if f.pdf:
        return _ver_recortes(f, bloque["piezas"])
    out = []
    for p in bloque["piezas"]:
        if "filas" in p:
            t = f.els[p["el"]]
            fs = [tr for k, tr in enumerate(t.findall(W + "tr")) if k in p["filas"]]
            pares = [(f"{p['el']}.{k}", "<table><tr>" + "".join(_celda(f, c) for c in tr.findall(W + "tc")) + "</tr></table>") for k, tr in zip(p["filas"], fs)]
        else:
            pares = [(str(i), _rec(f, f.els[i])) for i in range(p["desde"], p["hasta"] + 1)]
        out += [f'<div class="u" data-pos="{i}">{h}</div>' for i, h in pares if h]
    return "".join(out)
