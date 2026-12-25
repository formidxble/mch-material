"""Lee los informes DIA (PDF) sin IA: niveles de logro, resultado por pregunta, por OA y por eje.

Sólo toma datos del curso completo. Las páginas «Resultados por estudiante» traen nombres y NO se leen.

  python3 evaluaciones/leer_dia.py "<carpeta con los informes>"   ->  <banco privado>/evaluaciones/dia.json
"""
from __future__ import annotations

import json
import re
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

import pypdfium2 as pdfium
from pypdf import PdfReader

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "bloques"))
ASIG = {"LECTURA": "Lenguaje y Comunicación", "MATEMATICA": "Matemática", "CIENCIAS NATURALES": "Ciencias Naturales",
        "HISTORIA, GEOGRAFIA Y CIENCIAS SOCIALES": "Historia, Geografía y Ciencias Sociales",
        "INGLES (LISTENING, READING, WRITING)": "Inglés"}
RE_NOMBRE = re.compile(r"RBD\d+_DIA_(.+)_(\d|I{1,3}|IV)_([A-Z])(?: \(.*?\))?_(\w+)_(\d{4})")
RE_RESP = re.compile(r"^(RC|RPC|RI|[A-E]|V|F|N): ?(\d+(?:[.,]\d+)?)%$")
ESTUDIANTES = re.compile(r"Resultados (?:por|de cada) estudiante|Figura \d|Estudiantes que muestran|según logro en")


def curso(n: str) -> str:
    return f"{n}° Básico" if n.isdigit() else {"I": "1° Medio", "II": "2° Medio", "III": "3° Medio", "IV": "4° Medio"}[n]


def lineas(pag) -> list[tuple[float, float, str]]:
    """(x, y desde arriba, texto) de cada trozo de la página."""
    tp, alto = pag.get_textpage(), pag.get_height()
    out = []
    for k in range(tp.count_rects()):
        l, b, r, t = tp.get_rect(k)
        s = tp.get_text_bounded(l, b, r, t).strip()
        if s:
            out.append((l, alto - t, re.sub(r"\s+", " ", s)))
    return out


def correctas(pagina) -> list[tuple[float, str]]:
    """El informe destaca en negrita la alternativa correcta: en el PDF es el texto dibujado con «2 Tr»."""
    c = pagina.get_contents().get_data().decode("latin1")
    alto = float(pagina.mediabox.height)
    out = []
    for m in re.finditer(r"1 0 0 1 (\d+(?:\.\d+)?) (\d+(?:\.\d+)?) Tm(.{0,90}?)\(([A-Z]{1,3}): ?[\d.]+%\) ?Tj", c, re.S):
        if "2 Tr" in m[3]:
            out.append((alto - float(m[2]), m[4]))
    return out


def preguntas(doc, lector) -> list[dict]:
    """La última página de la tabla mezcla filas y «Preguntas guía»; se usa la posición, no el orden del texto."""
    out: list[dict] = []
    for i in range(len(doc)):
        ls = lineas(doc[i])
        todo = " ".join(t for _, _, t in ls)
        resp = [(x, y, RE_RESP.match(t)) for x, y, t in ls if RE_RESP.match(t)]
        if not resp or re.search(r"Resultados por estudiante|Tabla \d+\. Resultados de cada", todo):
            continue
        filas = sorted((y, t) for x, y, t in ls if 38 <= x <= 60 and re.fullmatch(r"\d{1,2}(?:\.\d)?", t) and y < 755)
        if not filas:
            continue
        neg = correctas(lector.pages[i])
        bordes = [f[0] - 4 for f in filas] + [10_000]
        for k, (y0, num) in enumerate(filas):
            y1 = min(bordes[k + 1], y0 + 100)
            f = [(x, y, t) for x, y, t in ls if y0 - 4 <= y < y1 and x > 80 and not RE_RESP.match(t) and "[Contin" not in t]
            oa = " ".join(t for x, y, t in f if x <= 135 and re.search(r"\d", t))
            resto = [(x, y, t) for x, y, t in f if x > 135]
            cols: list[list] = []
            for x, y, t in sorted(resto):
                if cols and x - cols[-1][0] <= 6:
                    cols[-1][1].append((y, t))
                else:
                    cols.append([x, [(y, t)]])
            textos = [" ".join(t for _, t in sorted(c[1])) for c in cols]
            r = {m[1]: float(m[2].replace(",", ".")) for x, y, m in resp if y0 - 6 <= y < y1 + 6 and y < (bordes[k + 1] + 6)}
            ok = [l for y, l in neg if y0 - 6 <= y < bordes[k + 1] + 6]
            if not r:
                continue
            clave = ok[0] if len(ok) == 1 else ""
            logro = r.get("RC") if "RC" in r else r.get(clave) if clave else None
            if logro is not None and r.get("RPC"):              # el informe cuenta la parcialmente correcta como media
                logro = round(logro + r["RPC"] / 2, 2)
            out.append({"n": num, "oa": [f"OA {int(o)}" for o in re.findall(r"\d+", oa)], "columnas": textos[:-1],
                        "indicador": textos[-1] if textos else "", "clave": clave, "logro": logro, "parcial": r.get("RPC"), "respuestas": r})
    return out


def _ocr(doc, i: int) -> list[dict]:
    from nucleo.pdf import ocr_imagen
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "p.png"
        doc[i].render(scale=3).to_pil().save(p)
        return ocr_imagen(p)


def niveles(doc) -> dict | None:
    """El gráfico circular es una imagen: se lee con el reconocimiento de texto del propio Mac."""
    for i in range(min(4, len(doc))):
        if "según niveles de logro en los OA" not in doc[i].get_textpage().get_text_range().replace("\r\n", " "):
            continue
        ls = _ocr(doc, i)
        # Cada porcentaje está justo debajo de su rótulo. «nivel I» suele leerse «nivel l» o «nivel | /».
        zona = [l for l in ls if 0.36 < l["y0"] < 0.72]
        rot = [l for l in zona if re.match(r"[\W_]*nivel\s*\S", l["texto"])]
        out: dict = {}
        for l in zona:
            m = re.fullmatch(r"\W*(\d{1,3}(?:[.,]\d+)?)\s*%", l["texto"].strip())
            sobre = [r for r in rot if 0.004 < l["y0"] - r["y0"] < 0.022 and abs(l["x0"] + l["x1"] - r["x0"] - r["x1"]) < 0.06]
            if m and len(sobre) == 1:
                n = len(re.sub(r"[^Il1|]", "", sobre[0]["texto"].split("nivel", 1)[1]))
                out["I" * min(n, 3) if n else "?"] = float(m[1].replace(",", "."))
        return out if set(out) == {"I", "II", "III"} and abs(sum(out.values()) - 100) < 0.1 else {"_dudoso": out}
    return None


def leer(ruta: Path) -> dict | None:
    m = RE_NOMBRE.search(ruta.name)
    if not m or m[1] not in ASIG:
        return None
    doc, lector = pdfium.PdfDocument(str(ruta)), PdfReader(str(ruta))
    c = curso(m[2])
    asig = "Lengua y Literatura" if m[1] == "LECTURA" and (m[2] in "78" or not m[2].isdigit()) else ASIG[m[1]]
    ps = preguntas(doc, lector)
    cab = doc[0].get_textpage().get_text_range()
    n = re.search(rf"\b{m[2]} ?{m[3]}\b[^\n]*\r?\n\s*(\d{{1,2}})\s*\r?\n", cab)
    av = None
    for i in range(len(doc)):
        t = doc[i].get_textpage().get_text_range()
        if "avanza a otro" in t and "Porcentaje de estudiantes del curso que avanza" in t:
            a = re.findall(r"(\d+(?:\.\d+)?)\s*%", t)
            av = float(a[-1]) if a else None
            break
    por_oa, por_eje = defaultdict(list), defaultdict(list)
    for p in ps:
        if p["logro"] is None:
            continue
        for o in p["oa"]:
            por_oa[o].append(p)
    lect = m[1] == "LECTURA"
    for p in ps:
        cols = p["columnas"]
        eje = (cols[1] if len(cols) > 1 else "") if lect else (cols[0] if cols else "")
        eje = eje[:1].upper() + eje[1:]
        p["eje"] = eje
        if p["logro"] is not None and eje:
            por_eje[eje].append(p["logro"])
    return {
        "curso": c, "letra": m[3], "asignatura": asig, "periodo": m[4], "anio": int(m[5]), "estudiantes": int(n[1]) if n else None,
        "niveles": niveles(doc) if m[1] != "INGLES (LISTENING, READING, WRITING)" else None, "avanza": av,
        "ejes": [{"eje": e, "logro": round(sum(v) / len(v), 1)} for e, v in por_eje.items()],
        "oa": [{"oa": o, "logro": round(sum(p["logro"] for p in v) / len(v), 1), "preguntas": len(v)} for o, v in
               sorted(por_oa.items(), key=lambda x: int(x[0][3:]))],
        "preguntas": [{k: p[k] for k in ("n", "oa", "eje", "indicador", "clave", "logro", "parcial")} for p in ps],
    }


def principal(carpeta: str) -> None:
    from nucleo import banco
    out, sin = [], []
    for r in sorted(Path(carpeta).rglob("*.pdf")):
        try:
            d = leer(r)
        except Exception as e:
            sin.append(f"{r.name}: {type(e).__name__} {e}")
            continue
        (out.append(d) if d else sin.append(r.name))
    banco.escribir(banco.RAIZ / "evaluaciones" / "dia.json", out)
    print(len(out), "informes leídos;", sum(len(d["preguntas"]) for d in out), "preguntas")
    for s in sin:
        print("  no usado:", s)


if __name__ == "__main__":
    principal(sys.argv[1])
