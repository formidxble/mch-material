"""PDF → bloques. Un bloque de PDF es un RECORTE de la página más su texto (para buscar y clasificar).

Las líneas del PDF (o del OCR, si está escaneado) se ordenan por columnas, se juntan en párrafos y se
entregan como `Unidad` a `segmentar.separar`, el mismo separador que usa Word. Aquí sólo está lo que es
propio de una página: columnas, encabezados, figuras, número de pregunta y dónde cortar.

Coordenadas: puntos PDF sobre la página tal como se ve, origen arriba a la izquierda. Páginas desde 1.
Sin IA y sin internet.
"""
from __future__ import annotations

import ctypes
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from xml.etree import ElementTree

from .docx_lectura import Unidad
from .segmentar import Bloque, RE_ALT, RE_ESTIM, RE_LETRA, RE_ORDINAL, RE_PREG, RE_RANGO, RE_ROM, RE_SECC, alternativas, norm, palabras, separar

# pdfium no admite llamadas desde dos hilos a la vez (el servidor atiende en varios).
CANDADO = threading.RLock()
DPI = 100                 # resolución con que se mira la página para hallar figuras y cortes
E = DPI / 72              # píxeles por punto
TINTA = 225               # gris bajo el cual un píxel cuenta como contenido
CACHE_OCR = Path(os.path.expanduser("~/Library/Caches/mch-ocr"))
_NODO = ElementTree.Element("linea")      # las reglas de Word preguntan por nodos XML: aquí no hay ninguno

# "marca la respuesta correcta" es una consigna; "respuesta correcta: B" es la solución escrita.
RE_RESPUESTA = re.compile(r"(?:respuesta|alternativa)\s+correcta\s*(?::|es\s+(?:la\s+)?(?:letra\s+|alternativa\s+)?[a-e]\b)|\bclave\s*:\s*[a-e]\b", re.I)
RE_FILA_CLAVE = re.compile(r"^\s*(\d{1,2})\s*[.)]?\s+([A-Ea-e])(?![\w.)])\s*(?:\d\s+)?(.*)$")
# En PDF hay cuadernillos con más de cien preguntas: hasta tres cifras.
RE_PAR_CLAVE = re.compile(r"(?<![\w.,])(\d{1,3})\s*[.)\-]?\s+([A-Ea-e])(?![\w)])")
RE_NUM_PUNTO = re.compile(r"^\W{0,3}(?:pregunta\s+(?:n[°º]\s*)?)?(\d{1,3})\s*[.)°º:]+[-–.)]*(?!\d)", re.I)
RE_NUM_SOLO = re.compile(r"^\s*(\d{1,3})\s*[.)]?\s*$")
RE_NUM_HUECO = re.compile(r"^\s*(\d{1,3})\s+(?=[¿¡\"“«A-ZÁÉÍÓÚ])")
RE_PIE = re.compile(r"^\W*(?:p[áa]g(?:ina|\.)?\s*)?\d{1,3}(?:\s*(?:de|/)\s*\d{1,3})?\W*$", re.I)
RE_INSTRUCCIONES = re.compile(r"^\W*(?:[IVX]+\W+)?instrucciones\b(?:\s+generales)?\W*$", re.I)


# ------------------------------------------------------------------ OCR (Vision de macOS)

def compilar_ocr() -> Path | None:
    """Compila ocr.swift una vez a ~/Library/Caches/mch-ocr/. None si no hay swiftc."""
    fuente = Path(__file__).with_name("ocr.swift")
    binario = CACHE_OCR / f"mch-ocr-{hashlib.sha256(fuente.read_bytes()).hexdigest()[:10]}"
    if binario.exists():
        return binario
    if not shutil.which("swiftc"):
        return None
    CACHE_OCR.mkdir(parents=True, exist_ok=True)
    temporal = binario.with_suffix(f".{os.getpid()}.tmp")
    r = subprocess.run(["swiftc", "-O", str(fuente), "-o", str(temporal)], capture_output=True, text=True, timeout=600)
    if r.returncode:
        temporal.unlink(missing_ok=True)
        return None
    os.replace(temporal, binario)
    return binario


def ocr_imagen(ruta_png, limite: int = 60) -> list[dict]:
    """Lee el texto de una imagen: [{"texto","x0","y0","x1","y1","confianza"}].

    Cajas de 0 a 1 (fracción del ancho y del alto), origen arriba a la izquierda, en el orden de Vision.
    Lanza RuntimeError si no se puede compilar o ejecutar el OCR."""
    b = compilar_ocr()
    if b is None:
        raise RuntimeError("No hay OCR: falta swiftc (instala las herramientas de línea de comandos de Xcode).")
    try:
        r = subprocess.run([str(b), str(ruta_png)], capture_output=True, timeout=limite)
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"El OCR no respondió en {limite} segundos.") from None
    if r.returncode:
        raise RuntimeError("El OCR falló: " + r.stderr.decode("utf-8", "replace")[:200])
    return json.loads(r.stdout or b"[]")


# ------------------------------------------------------------------ lectura de la página

@dataclass
class Linea:
    x0: float
    y0: float
    x1: float
    y1: float
    texto: str
    chars: list = field(default_factory=list)     # [(c, x0, y0, x1, y1)]
    primero: str = ""                             # primer trozo, si va separado del resto por un hueco
    ocr: bool = False
    num: int | None = None                        # número de pregunta que podría abrir esta línea
    caja_num: list | None = None
    es_figura: bool = False

    @property
    def alto(self) -> float:
        return self.y1 - self.y0

    @property
    def cy(self) -> float:
        return (self.y0 + self.y1) / 2


def _chars(page) -> list[tuple]:
    import pypdfium2.raw as raw

    w, h = page.get_size()

    def dev(x, y):
        dx, dy = ctypes.c_int(), ctypes.c_int()
        raw.FPDF_PageToDevice(page.raw, 0, 0, int(w * 100), int(h * 100), 0, x, y, dx, dy)
        return dx.value / 100, dy.value / 100

    o, ux, uy = dev(0, 0), dev(1000, 0), dev(0, 1000)
    a, b, c, d = (ux[0] - o[0]) / 1000, (ux[1] - o[1]) / 1000, (uy[0] - o[0]) / 1000, (uy[1] - o[1]) / 1000
    tp = page.get_textpage()
    out: list = []
    caja, matriz = raw.FS_RECTF(), raw.FS_MATRIX()
    l, r, ab, ar = (ctypes.c_double() for _ in range(4))
    for i in range(raw.FPDFText_CountChars(tp.raw)):
        cod = raw.FPDFText_GetUnicode(tp.raw, i)
        ch = "-" if cod == 2 else chr(cod) if 0 < cod < 0x110000 and cod not in (0xFFFE, 0xFFFF) and not 0xD800 <= cod < 0xE000 else ""
        if not ch or ch.isspace() or (ch != "-" and unicodedata.category(ch) == "Cc"):
            if out:
                out[-1][5] = True          # hubo un espacio después del carácter anterior
            continue
        if 0xF000 <= cod <= 0xF0FF:
            ch = "•"
        if raw.FPDFText_GetLooseCharBox(tp.raw, i, caja):
            x0, x1, y0, y1 = caja.left, caja.right, caja.bottom, caja.top
        else:
            continue
        if x1 - x0 < 0.3 or y1 - y0 < 1:
            if not raw.FPDFText_GetCharBox(tp.raw, i, l, r, ab, ar):
                continue
            x0, x1, y0, y1 = l.value, r.value, ab.value, ar.value
        cuerpo = raw.FPDFText_GetFontSize(tp.raw, i)
        if raw.FPDFText_GetMatrix(tp.raw, i, matriz):
            cuerpo *= (matriz.c ** 2 + matriz.d ** 2) ** 0.5 or 1
        # Las fuentes de fórmulas declaran cajas tres o cuatro veces más altas que la letra.
        if cuerpo > 3 and y1 - y0 > 1.8 * cuerpo and raw.FPDFText_GetCharOrigin(tp.raw, i, l, r):
            y0, y1 = r.value - 0.25 * cuerpo, r.value + 0.85 * cuerpo
        p, q = (o[0] + a * x0 + c * y0, o[1] + b * x0 + d * y0), (o[0] + a * x1 + c * y1, o[1] + b * x1 + d * y1)
        X0, X1, Y0, Y1 = min(p[0], q[0]), max(p[0], q[0]), min(p[1], q[1]), max(p[1], q[1])
        if X1 < 0 or Y1 < 0 or X0 > w or Y0 > h or Y1 - Y0 > h / 6:      # fuera de la hoja o marca de agua gigante
            continue
        out.append([ch, X0, Y0, X1, Y1, False])
    tp.close()
    return out


def _lineas(chars: list) -> list[Linea]:
    """Junta caracteres en trozos de línea; un hueco grande (columna, casilla, tabulación) separa trozos."""
    filas: list = []
    for c in sorted(chars, key=lambda c: (c[2] + c[4]) / 2):
        cy, h = (c[2] + c[4]) / 2, c[4] - c[2]
        for f in filas[-4:][::-1]:
            if abs(cy - f[0]) <= 0.4 * max(h, f[1]):
                f[2].append(c)
                break
        else:
            filas.append([cy, h, [c]])
    out = []
    for _, _, f in filas:
        f.sort(key=lambda c: c[1])
        trozo: list = []
        for c in f:
            if trozo:
                p = trozo[-1]
                if c[0] == p[0] and abs(c[1] - p[1]) < 1.2 and abs(c[2] - p[2]) < 1.2:       # negrita falsa: doble impresión
                    continue
                if c[1] - p[3] > max(0.8 * max(c[4] - c[2], p[4] - p[2]), 7):
                    out.append(_linea(trozo))
                    trozo = []
            trozo.append(c)
        if trozo:
            out.append(_linea(trozo))
    return out


def _linea(cs: list) -> Linea:
    t = cs[0][0]
    for p, c in zip(cs, cs[1:]):
        if p[5] or c[1] - p[3] > 0.2 * (p[4] - p[2]):
            t += " "
        t += c[0]
    return Linea(min(c[1] for c in cs), min(c[2] for c in cs), max(c[3] for c in cs), max(c[4] for c in cs),
                 unicodedata.normalize("NFKC", t).strip(), [tuple(c[:5]) for c in cs])


def _ilegible(ls: list[Linea]) -> bool:
    """Fuentes sin tabla de caracteres: el texto sale como basura y hay que leer la imagen."""
    t = "".join(l.texto for l in ls).replace(" ", "")
    if len(t) < 30:
        return False
    buenos = sum(c.isascii() and c.isprintable() or c in "áéíóúÁÉÍÓÚñÑüÜ¿¡°ºª•–—“”‘’«»×÷≤≥±·…€√π²³½¼¾→←↑↓△□○●■▲✓" for c in t)
    letras = sum(c.isalpha() for c in t)
    return buenos < 0.8 * len(t) or letras < 0.25 * len(t)


def _foto_entera(page, w: float, h: float) -> bool:
    """¿Una sola imagen cubre casi toda la hoja? (escaneo con apenas un folio o un sello en texto)"""
    import pypdfium2.raw as raw

    for o in page.get_objects(filter=[raw.FPDF_PAGEOBJ_IMAGE], max_depth=3):
        x0, y0, x1, y1 = o.get_bounds() if hasattr(o, "get_bounds") else o.get_pos()
        if (x1 - x0) * (y1 - y0) > 0.6 * w * h:
            return True
    return False


def _render(page, escala: float):
    return page.render(scale=escala).to_pil()


def _numeros_sueltos(im, datos: list, ancho: float) -> list[dict]:
    """El Vision suele saltarse un número solo (el de cada pregunta, en su casilla). Los dibujos chicos y oscuros
    del margen izquierdo se le vuelven a mostrar, cada uno después de la palabra «Número»."""
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont

    k = im.width / ancho
    largas = sorted(d["x0"] for d in datos if len(d["texto"]) >= 25)
    if not largas:
        return []
    borde = int(largas[len(largas) // 4] * im.width - 3 * k)
    if borde < 10 * k:
        return []
    m = np.asarray(im)[:, :borde] < 110
    m = m & ~_abrir_h(m, int(18 * k)) & ~_abrir_h(m.T, int(18 * k)).T
    for d in datos:      # lo ya leído no se repite
        a, b = int(d["x0"] * im.width) - 2, int(d["y0"] * im.height) - 2
        if a < borde:
            m[max(0, b):int(d["y1"] * im.height) + 3, max(0, a):int(d["x1"] * im.width) + 3] = False
    cajas = []
    for y0, y1 in _rachas(m.any(axis=1)):
        if not 6 * k <= y1 - y0 <= 26 * k:
            continue
        cols = np.flatnonzero(m[y0:y1].any(axis=0))
        if 2 * k <= cols[-1] - cols[0] <= 32 * k:
            cajas.append((int(cols[0]), y0, int(cols[-1]) + 1, y1))
    if not cajas or len(cajas) > 60:
        return []
    paso, letra = 100, ImageFont.load_default(size=48)
    hoja = Image.new("L", (900, paso * len(cajas) + 40), 255)
    for i, (x0, y0, x1, y1) in enumerate(cajas):
        dibujo = Image.fromarray(np.where(m[y0:y1, x0:x1], 0, 255).astype(np.uint8))
        dibujo = dibujo.resize((max(1, round(dibujo.width * 38 / dibujo.height)), 38))
        ImageDraw.Draw(hoja).text((30, 20 + i * paso), "Número", font=letra, fill=0)
        hoja.paste(dibujo, (250, 29 + i * paso))
    with tempfile.TemporaryDirectory() as tmp:
        png = Path(tmp) / "n.png"
        hoja.save(png)
        leidas = ocr_imagen(png)
    out = []
    for d in leidas:
        hallado = re.search(r"mero\D{0,3}(\d{1,3})\b", d["texto"])
        i = int(((d["y0"] + d["y1"]) / 2 * hoja.height - 20) // paso)
        if hallado and 0 <= i < len(cajas):
            x0, y0, x1, y1 = cajas[i]
            out.append({"texto": hallado[1], "x0": x0 / im.width, "y0": y0 / im.height, "x1": x1 / im.width, "y1": y1 / im.height, "confianza": d["confianza"]})
    return out


def _leer_ocr(page, sha: str, n: int) -> list[Linea]:
    w, h = page.get_size()
    cache = CACHE_OCR / "res" / f"{sha}-p{n}.json"
    if cache.exists():
        datos = json.loads(cache.read_text("utf-8"))
    else:
        with tempfile.TemporaryDirectory() as tmp:
            png = Path(tmp) / "p.png"
            im = _render(page, min(220 / 72, 3000 / max(w, h))).convert("L")
            im.save(png)
            datos = ocr_imagen(png)
            datos += _numeros_sueltos(im, datos, w)
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(datos, ensure_ascii=False), "utf-8")
    return [Linea(d["x0"] * w, d["y0"] * h, d["x1"] * w, d["y1"] * h, d["texto"].strip(), ocr=True) for d in datos if d["texto"].strip()]


# ------------------------------------------------------------------ píxeles

def _abrir_h(m, largo: int):
    """Píxeles que pertenecen a una racha horizontal de al menos `largo`."""
    import numpy as np

    h, w = m.shape
    if w <= largo:
        return np.zeros_like(m)
    c = np.zeros((h, w + 1), np.int32)
    np.cumsum(m, axis=1, out=c[:, 1:], dtype=np.int32)
    ini = (c[:, largo:] - c[:, :-largo]) == largo
    d = np.zeros((h, ini.shape[1] + 1), np.int32)
    np.cumsum(ini, axis=1, out=d[:, 1:], dtype=np.int32)
    j = np.arange(w)
    return (d[:, np.minimum(j + 1, ini.shape[1])] - d[:, np.maximum(j - largo + 1, 0)]) > 0


def _filetes(m):
    """Líneas rectas largas y delgadas (bordes de recuadros y tablas): no son figuras."""
    largo, grueso = round(40 * E), round(3.5 * E) + 1
    h = _abrir_h(m, largo)
    h &= ~_abrir_h(h.T, grueso).T
    v = _abrir_h(m.T, largo).T
    v &= ~_abrir_h(v, grueso)
    return h, v


def _rachas(filas) -> list[tuple[int, int]]:
    """[(desde, hasta_excluido)] de los True seguidos."""
    import numpy as np

    d = np.diff(np.concatenate(([0], filas.view(np.int8), [0])))
    return list(zip(np.flatnonzero(d == 1).tolist(), np.flatnonzero(d == -1).tolist()))


def _borrar(m, l) -> None:
    """Saca de la máscara la caja de una línea de texto."""
    m[max(0, int((l.y0 - 1.5) * E)):int((l.y1 + 1.5) * E) + 1, max(0, int((l.x0 - 1.5) * E)):int((l.x1 + 1.5) * E) + 1] = False


@dataclass
class Pagina:
    n: int
    w: float
    h: float
    lineas: list
    _m: bytes = b""
    forma: tuple = (0, 0)
    ocr: bool = False
    sin_ocr: bool = False
    arriba: float = 0
    abajo: float = 0
    bandas: list = field(default_factory=list)      # zonas en orden de lectura: (x0, y0, x1, y1)
    medianil: float | None = None
    dudosa: bool = False

    def tinta(self):
        import numpy as np

        return np.unpackbits(np.frombuffer(self._m, np.uint8), count=self.forma[0] * self.forma[1]).reshape(self.forma).astype(bool)

    def guardar_tinta(self, m):
        import numpy as np

        self._m, self.forma = np.packbits(m).tobytes(), m.shape


# ------------------------------------------------------------------ columnas

def _califica(izq: list, der: list, W: float, H: float) -> bool:
    if len(izq) < 3 or len(der) < 3:
        return False
    li, ld = (min(l.y0 for l in izq), max(l.y1 for l in izq)), (min(l.y0 for l in der), max(l.y1 for l in der))
    comun = min(li[1], ld[1]) - max(li[0], ld[0])
    if comun < 40 or comun < 0.4 * min(li[1] - li[0], ld[1] - ld[0]):
        return False
    margen = min(l.x0 for l in der)
    if sum(l.x0 - margen < 35 for l in der) < 0.45 * len(der):
        return False
    # Alternativas o celdas en dos columnas son cortas; el texto de una columna llena su ancho.
    if max(l.x1 - l.x0 for l in izq) < 0.24 * W or max(l.x1 - l.x0 for l in der) < 0.24 * W:
        return False
    numerada = any(RE_NUM_PUNTO.match(l.texto) or RE_NUM_SOLO.match(l.texto) for l in der)
    # A la derecha sólo alternativas (y ninguna pregunta numerada): son las alternativas puestas en dos columnas.
    if sum(bool(re.match(r"\s*[b-eB-E]\s*[).]", l.texto)) for l in der) >= 0.5 * len(der) and not any(RE_NUM_PUNTO.match(l.texto) for l in der):
        return False
    if comun < 0.18 * H and not numerada:
        return False
    return len(izq) >= 6 and len(der) >= 6 or numerada


def _columnas(ls: list[Linea], W: float, H: float, previo: float | None = None):
    """(medianil, [(y0, y1) de las zonas a dos columnas], dudosa) o (None, [], False)."""
    mejor = None
    g = 0.36 * W
    while g <= 0.64 * W:
        cruza = sorted((l for l in ls if l.x0 < g - 3 and l.x1 > g + 3), key=lambda l: l.y0)
        cortes, ult = [], 0.0
        for c in cruza:
            if c.y0 > ult:
                cortes.append((ult, c.y0))
            ult = max(ult, c.y1)
        cortes.append((ult, H))
        zonas, total, holgura = [], 0, W
        for ya, yb in cortes:
            izq = [l for l in ls if l.x1 <= g + 3 and ya <= l.cy < yb]
            der = [l for l in ls if l.x0 >= g - 3 and ya <= l.cy < yb]
            sirve = _califica(izq, der, W, H)
            if not sirve and previo and abs(g - previo) < 6 and izq and der:      # última hoja de un cuadernillo a dos columnas
                sirve = any(RE_NUM_PUNTO.match(l.texto) for l in der) and any(l.x1 - l.x0 > 0.24 * W for l in der)
            if sirve:
                zonas.append((ya, yb))
                total += len(izq) + len(der)
                holgura = min(holgura, min(l.x0 for l in der) - max(l.x1 for l in izq))
        if zonas and holgura >= 4 and (mejor is None or (total, holgura) > mejor[0]):
            mejor = ((total, holgura), g, zonas)
        g += 2
    if not mejor:
        return None, [], False
    (total, holgura), g, zonas = mejor
    # Se centra el medianil en el hueco real.
    en = [l for l in ls if any(a <= l.cy < b for a, b in zonas)]
    izq = max((l.x1 for l in en if l.x1 <= g + 3), default=g)
    der = min((l.x0 for l in en if l.x0 >= g - 3), default=g)
    return (izq + der) / 2, zonas, holgura < 9 or total < 0.5 * len(ls)


# ------------------------------------------------------------------ documento

class PDF:
    """Un PDF abierto. `separar` entrega (cabecera, bloques, claves) como `segmentar.separar`."""

    def __init__(self, ruta):
        import pypdfium2 as pdfium

        self.ruta = str(ruta)
        datos = Path(ruta).read_bytes()
        self.sha = hashlib.sha256(datos).hexdigest()[:16]
        with CANDADO:
            self.doc = pdfium.PdfDocument(datos)
            self.n = len(self.doc)
        self.pags: list[Pagina] = []
        self._img: tuple = (None, None)

    def tamano(self, pag: int) -> tuple[float, float]:
        with CANDADO:
            return self.doc[pag - 1].get_size()

    # -------------------------------------------------------- páginas
    def _leer(self) -> None:
        import numpy as np

        with CANDADO:
            for i in range(self.n):
                page = self.doc[i]
                w, h = page.get_size()
                ls = _lineas(_chars(page))
                m = np.asarray(_render(page, E).convert("L")) < TINTA
                p = Pagina(i + 1, w, h, ls)
                largo = sum(len(l.texto) for l in ls)
                if _ilegible(ls) or (largo < 25 and m.mean() > 0.004) or (largo < 200 and _foto_entera(page, w, h)):
                    if compilar_ocr() is None:
                        p.sin_ocr = True
                    else:
                        try:
                            leidas = _leer_ocr(page, self.sha, i + 1)
                            if len("".join(l.texto for l in leidas)) > 1.3 * largo or _ilegible(ls):
                                p.lineas, p.ocr = leidas, True
                        except (RuntimeError, subprocess.TimeoutExpired):
                            p.sin_ocr = True
                p.guardar_tinta(m)
                self.pags.append(p)
                page.close()

    def _margenes(self) -> None:
        """Quita encabezados y pies: texto o dibujos que se repiten en la misma altura de casi todas las hojas."""
        import numpy as np

        n = len(self.pags)
        minimo = max(3, round(0.35 * n)) if n >= 6 else max(2, round(0.5 * n))      # los de hojas pares e impares alternan
        veces: Counter = Counter()
        clave = lambda p, l: (re.sub(r"\d+", "#", norm(l.texto)), round(l.y0 / p.h * 120))
        for p in self.pags:
            vistas = set()
            for l in p.lineas:
                if l.cy < 0.12 * p.h or l.cy > 0.87 * p.h:
                    k = clave(p, l)
                    vistas |= {k, (k[0], k[1] - 1), (k[0], k[1] + 1)}
            veces.update(vistas)
        # Dibujos repetidos (logos, franjas): píxeles con tinta en la mayoría de las hojas del mismo tamaño.
        comun = {}
        for forma in {p.forma for p in self.pags}:
            iguales = [p for p in self.pags if p.forma == forma]
            if len(iguales) >= 3:
                suma = np.zeros(forma, np.int32)
                for p in iguales:
                    m = p.tinta()
                    h, v = _filetes(m)
                    m = m & ~h & ~v
                    if not p.ocr:      # el texto repetido se trata aparte; aquí sólo logos y franjas
                        for l in p.lineas:
                            _borrar(m, l)
                    suma += m
                comun[forma] = suma >= max(3, round(0.6 * len(iguales)))
        for p in self.pags:
            p.arriba, p.abajo = 0.0, p.h
            fuera = []
            # Texto que se repite pero va en la misma fila que un enunciado ("(1 pto.)") no es un encabezado.
            propio = [x for x in p.lineas if veces[clave(p, x)] < minimo and len(re.findall(r"[^\W\d_]", x.texto)) >= 3 and not RE_PIE.match(x.texto)]
            for l in p.lineas:
                alto, bajo = l.cy < 0.12 * p.h, l.cy > 0.87 * p.h
                if not (alto or bajo):
                    continue
                # Un número suelto arriba puede ser el de la pregunta que abre cada hoja: no cuenta como repetido.
                repetida = veces[clave(p, l)] >= minimo and not (RE_ALT.match(l.texto) or RE_NUM_SOLO.match(l.texto))
                if repetida and any(x is not l and x.y0 < l.y1 - 3 and x.y1 > l.y0 + 3 for x in propio):
                    continue
                sola = not any(x is not l and x.y0 < l.y1 and x.y1 > l.y0 for x in p.lineas)      # si no, puede ser un numerador
                pie = RE_PIE.match(l.texto) and (l.cy > 0.91 * p.h or l.cy < 0.05 * p.h or (sola and l.cy < 0.09 * p.h and l.x0 > 0.4 * p.w))
                if repetida or pie:
                    fuera.append(l)
                    if alto:
                        p.arriba = max(p.arriba, l.y1 + 1)
                    else:
                        p.abajo = min(p.abajo, l.y0 - 1)
            quedan = [l for l in p.lineas if l not in fuera and (veces[clave(p, l)] < minimo or RE_NUM_SOLO.match(l.texto)) and p.arriba <= l.cy <= p.abajo]
            # Una casilla o un borde que se repite no puede comerse el texto de la hoja.
            techo, piso = min((l.y0 for l in quedan), default=p.h), max((l.y1 for l in quedan), default=0)
            c = comun.get(p.forma)
            if c is not None and p.ocr:      # el OCR también lee el logo: no es contenido
                sobre = lambda l: c[int(l.y0 * E):int(l.y1 * E) + 1, int(l.x0 * E):int(l.x1 * E) + 1]
                logo = [l for l in quedan if (l.cy < 0.14 * p.h or l.cy > 0.86 * p.h) and not RE_NUM_SOLO.match(l.texto) and sobre(l).size and sobre(l).mean() > 0.08]
                fuera += logo
                quedan = [l for l in quedan if l not in logo]
                techo, piso = min((l.y0 for l in quedan), default=p.h), max((l.y1 for l in quedan), default=0)
            if c is not None:
                filas = c.sum(axis=1) >= 6
                for a, b in _rachas(filas):
                    ya, yb = a / E, b / E
                    # Sólo si queda claramente aparte: una casilla pegada al texto es parte de la pregunta.
                    if yb < 0.14 * p.h and yb < techo - 6:
                        p.arriba = max(p.arriba, yb + 1)
                    elif ya > 0.86 * p.h and ya > piso + 6:
                        p.abajo = min(p.abajo, ya - 1)
            # Lo que quedó entero dentro del margen tampoco es contenido.
            p.lineas = [l for l in p.lineas if l not in fuera and p.arriba - 1 <= l.cy <= p.abajo + 1]

    def _zonas(self) -> None:
        import numpy as np

        dobles = []
        for p in self.pags:
            p.medianil, zonas, p.dudosa = _columnas(p.lineas, p.w, p.h)
            p._zonas2 = zonas
            if p.medianil:
                dobles.append(p.medianil)
        if dobles:
            tipico = sorted(dobles)[len(dobles) // 2]
            for p in self.pags:
                if not p.medianil:
                    p.medianil, p._zonas2, p.dudosa = _columnas(p.lineas, p.w, p.h, tipico)
        # Márgenes laterales: hasta donde llega la tinta (incluye recuadros).
        lados = []
        for p in self.pags:
            m = p.tinta()[round(p.arriba * E):round(p.abajo * E)]
            cols = np.flatnonzero(m.sum(axis=0) >= 3) if m.size else []
            borde = round(8 * E)
            cols = [c for c in cols if borde < c < p.forma[1] - borde]
            lados.append((cols[0] / E, (cols[-1] + 1) / E) if cols else (0.08 * p.w, 0.92 * p.w))
        izq = sorted(a / p.w for (a, _), p in zip(lados, self.pags))[len(lados) // 4]
        der = sorted(b / p.w for (_, b), p in zip(lados, self.pags))[3 * len(lados) // 4]
        for (a, b), p in zip(lados, self.pags):
            x0, x1 = max(0, min(a, izq * p.w) - 4), min(p.w, max(b, der * p.w) + 4)
            y, fin = p.arriba, p.abajo
            p.bandas = []
            for ya, yb in p._zonas2 if p.medianil else []:
                ya, yb = max(ya, p.arriba), min(yb, fin)
                if ya > y + 1:
                    p.bandas.append((x0, y, x1, ya))
                p.bandas += [(x0, ya, p.medianil - 2, yb), (p.medianil + 2, ya, x1, yb)]
                y = yb
            if fin > y + 1:
                p.bandas.append((x0, y, x1, fin))

    # -------------------------------------------------------- líneas por zona
    def _zona_de(self, p: Pagina, l: Linea) -> int:
        mejor, d = 0, 1e9
        for k, (x0, y0, x1, y1) in enumerate(p.bandas):
            cx = (l.x0 + l.x1) / 2
            dist = max(y0 - l.cy, 0, l.cy - y1) * 10 + max(x0 - cx, 0, cx - x1)
            if dist < d:
                mejor, d = k, dist
        return mejor

    def _renglones(self, p: Pagina) -> list[list[Linea]]:
        """Por zona, renglones completos (los trozos de una misma fila se juntan) de arriba hacia abajo."""
        zonas: list = [[] for _ in p.bandas]
        for l in p.lineas:
            zonas[self._zona_de(p, l)].append(l)
        out = []
        for k, ls in enumerate(zonas):
            x_izq = p.bandas[k][0]
            ls.sort(key=lambda l: (l.cy, l.x0))
            filas: list = []
            for l in ls:
                f = filas[-1] if filas else None
                comun = min(l.y1, max(x.y1 for x in f)) - max(l.y0, min(x.y0 for x in f)) if f else 0
                chico = min(l.alto, min(x.alto for x in f)) if f else 1
                # Un exponente o una fracción sobresalen del renglón, pero no se montan sobre su texto.
                if f and (comun > 0.5 * chico or comun > 0.15 * chico and all(l.x1 <= x.x0 + 1 or l.x0 >= x.x1 - 1 for x in f)):
                    f.append(l)
                else:
                    filas.append([l])
            juntas = [self._juntar(f) for f in filas]
            # Un número solo en una casilla puede quedar más abajo que la primera línea del enunciado.
            for x in list(juntas):
                m = RE_NUM_SOLO.match(x.texto)
                if not m or x.x0 - x_izq > 60:
                    continue
                al_lado = [y for y in juntas if y is not x and y.x0 > x.x1 - 1 and x.y0 - 1.7 * y.alto < y.y0 < x.y1 + 0.9 * y.alto and not RE_NUM_SOLO.match(y.texto)
                           and not RE_NUM_PUNTO.match(y.texto)]
                if al_lado:
                    y = min(al_lado, key=lambda y: y.y0)
                    y.num, y.caja_num = int(m[1]), x.caja_num or [x.x0, x.y0, x.x1, x.y1]
                    y.primero = x.texto
                    y.texto = f"{y.num}. {y.texto}"
                    y.x0, y.y0, y.y1 = x.x0, min(x.y0, y.y0), max(x.y1, y.y1)
                    y.chars += x.chars
                    juntas.remove(x)
            out.append(sorted(juntas, key=lambda l: l.y0))
        return out

    def _juntar(self, f: list[Linea]) -> Linea:
        f.sort(key=lambda l: l.x0)
        t = f[0].texto
        for a, b in zip(f, f[1:]):
            t += ("   " if b.x0 - a.x1 > a.alto else " ") + b.texto
        l = Linea(min(x.x0 for x in f), min(x.y0 for x in f), max(x.x1 for x in f), max(x.y1 for x in f), t,
                  [c for x in f for c in x.chars], f[0].texto if len(f) > 1 else "", any(x.ocr for x in f))
        if RE_NUM_SOLO.match(f[0].texto):
            l.caja_num = [f[0].x0, f[0].y0, f[0].x1, f[0].y1]
        return l

    # -------------------------------------------------------- números de pregunta y alternativas
    def _numerar(self, todas: list) -> None:
        """Marca en cada renglón el número de pregunta que abre. `todas`: [(pagina, zona, linea)] en orden de lectura."""
        cands, fuertes = [], set()
        # La sangría se mide contra lo más a la izquierda de cada columna: en los cuadernillos el margen cambia en hojas pares.
        orilla: dict = {}
        for p, k, l in todas:
            orilla[p.n, k] = min(orilla.get((p.n, k), p.w), l.x0)
        sueltos = [(p.n, l) for p, _, l in todas if RE_NUM_SOLO.match(l.texto)]
        # Dos números solos uno sobre otro son una fracción, no preguntas.
        fraccion = {id(a) for i, (pa, a) in enumerate(sueltos) for pb, b in sueltos[max(0, i - 2):i + 3]
                    if b is not a and pa == pb and abs((a.x0 + a.x1) - (b.x0 + b.x1)) < 14 and -3 < max(b.y0 - a.y1, a.y0 - b.y1) < 9}
        for p, k, l in todas:
            n = l.num
            if id(l) in fraccion:
                continue
            if n is not None:
                fuertes.add(id(l))
            else:
                t = l.texto
                m = RE_NUM_PUNTO.match(t)
                if m and not RE_ORDINAL.match(t):
                    n = int(m[1])
                    fuertes.add(id(l))
                elif RE_NUM_SOLO.match(t):
                    n = int(RE_NUM_SOLO.match(t)[1])
                elif l.primero and RE_NUM_SOLO.match(l.primero):
                    n = int(RE_NUM_SOLO.match(l.primero)[1])
                elif RE_NUM_HUECO.match(t):
                    n = int(RE_NUM_HUECO.match(t)[1])
                    if l.ocr is False and len(l.chars) > len(RE_NUM_HUECO.match(t)[1]):      # exige un hueco visible tras el número
                        cs = sorted(l.chars, key=lambda c: c[1])
                        d = len(str(n))
                        if cs[d][1] - cs[d - 1][3] < 0.4 * l.alto:
                            n = None
            l.num = None
            if n and 0 < n < 1000:
                cands.append((p, k, l, n, l.x0 - orilla[p.n, k]))
        if not cands:
            return
        posicion = {id(t[2]): i for i, t in enumerate(todas)}
        def agrupar(sangria):
            gs: list = []
            for c in sorted(cands, key=sangria):
                if gs and sangria(c) - sangria(gs[-1][-1]) <= 7:
                    gs[-1].append(c)
                else:
                    gs.append([c])
            return gs

        # Dos maneras de mirar la sangría: contra el texto de la columna (márgenes que cambian) o contra la hoja.
        grupos = agrupar(lambda c: c[4]) + agrupar(lambda c: c[2].x0 - c[0].bandas[c[1]][0])
        orden = {id(c[2]): i for i, c in enumerate(cands)}

        def cadena(g):
            g = sorted(g, key=lambda c: orden[id(c[2])])
            out, ult, antes = [], 0, None
            for i, c in enumerate(g):
                n = c[3]
                # Una lista 1, 2, 3 dentro de un texto (pasos, acciones) se descarta si luego sigue la numeración de antes.
                if antes and n == antes[1] + 1 and n != ult + 1 and ult < antes[1]:
                    out, ult, antes = out[:antes[0]] + [c], n, None
                    continue
                sig = [x[3] for x in g[i + 1:i + 5]]
                if n == ult + 1 and (ult or n == 1 or n + 1 in sig) or (n == 1 and (2 in sig or not ult)) \
                        or (ult < n <= ult + 4 and n + 1 in sig) or (ult and n == ult + 2) or (not ult and n + 1 in sig and n + 2 in [x[3] for x in g[i + 1:i + 9]]):
                    if n == 1 and ult >= 3:
                        antes = (len(out), ult)
                    out.append(c)
                    ult = n
            return out

        peso = lambda c: sum(2 if id(x[2]) in fuertes else 1 for x in c)      # "12." vale más que un "12" suelto
        cadenas = sorted((cadena(g) for g in grupos), key=lambda c: (-peso(c), c[0][4] if c else 0))
        elegidas = list(cadenas[0])
        for otra in cadenas[1:] + [[c for c in cands if id(c[2]) in fuertes]]:
            for c in otra:
                i = orden[id(c[2])]
                antes = [x[3] for x in elegidas if orden[id(x[2])] < i]
                despues = [x[3] for x in elegidas if orden[id(x[2])] > i]
                a, b = antes[-1] if antes else 0, despues[0] if despues else 100
                if c not in elegidas and c[3] not in {x[3] for x in elegidas if abs(x[0].n - c[0].n) <= 2} and (a < c[3] < b or (b <= a and c[3] == a + 1)):
                    elegidas.append(c)
                    elegidas.sort(key=lambda x: orden[id(x[2])])
        # Un número que falta entre dos seguidos, escrito sin punto ("20 ¿Para qué...").
        for a, b in list(zip(elegidas, elegidas[1:])):
            if b[3] != a[3] + 2:
                continue
            for p, k, l in todas[posicion[id(a[2])] + 1:posicion[id(b[2])]]:
                m = re.match(rf"^\s*{a[3] + 1}(?:\s+(?=[¿¡\"“«A-ZÁÉÍÓÚ])|\s*$)", l.texto)
                if m and abs(l.x0 - orilla[p.n, k] - a[4]) <= 12:
                    elegidas.insert(elegidas.index(b), (p, k, l, a[3] + 1, a[4]))
                    break
        # Numeración de las instrucciones o del ejemplo de la portada: si más adelante vuelve a partir en 1, no eran preguntas.
        con_instr = {p.n for p, _, l in todas if RE_INSTRUCCIONES.match(l.texto) or re.match(r"^\W*instrucciones\b", l.texto, re.I)}
        unos = [i for i, c in enumerate(elegidas) if c[3] == 1]
        fuera = set()
        for a, b in zip(unos, unos[1:]):
            tramo = elegidas[a:b]
            if all(c[0].n in con_instr for c in tramo) and elegidas[b][0].n > tramo[-1][0].n:
                fuera |= set(range(a, b))
        for i, (p, k, l, n, _) in enumerate(elegidas):
            if i in fuera:
                continue
            l.num = n
            resto = RE_NUM_PUNTO.sub("", l.texto, 1) if RE_NUM_PUNTO.match(l.texto) else re.sub(r"^\s*\d{1,3}\s*[.)]?\s*", "", l.texto)
            l.texto = f"{n}. {resto}".strip()
            if not l.caja_num and not l.ocr:
                l.caja_num = self._caja_numero(l, n)

    @staticmethod
    def _caja_numero(l: Linea, n: int) -> list | None:
        cs = sorted(l.chars, key=lambda c: c[1])
        t = "".join(c[0] for c in cs[:14])
        m = re.match(rf"\W{{0,3}}(?:pregunta)?(?:n[°º])?{n}[.)°º:\-]*", t, re.I)
        if not m or t.lower().startswith("pregunta"):
            return None
        parte = cs[:m.end()]
        return [min(c[1] for c in parte), min(c[2] for c in parte), max(c[3] for c in parte), max(c[4] for c in parte)]

    @staticmethod
    def _letras(todas: list) -> None:
        """'A  texto' (letra en una casilla o sin signo) pasa a 'A) texto' cuando forma una serie."""
        serie: list = []

        def cerrar():
            if len(serie) >= 3:
                for l, m in serie:
                    l.texto = f"{m[1].upper()}) {l.texto[m.end():].strip()}"
            serie.clear()

        for p, k, l in todas:
            m = re.match(r"^\s*([A-Ea-e])(?:\s+|$)", l.texto)
            suelta = m and (l.primero.strip().lower() == m[1].lower() or not l.primero and l.texto.strip() == m[1] or m[1].isupper() and re.match(r"^[A-E]\s+[A-ZÁÉÍÓÚ¿\d]", l.texto))
            if not suelta:
                continue
            le = m[1].upper()
            if serie and (ord(le) - ord(serie[-1][1][1].upper()) != 1 or abs(l.x0 - serie[-1][0].x0) > 250):
                cerrar()
            if serie or le == "A":
                serie.append((l, m))
        cerrar()

    # -------------------------------------------------------- figuras
    def _figuras(self, p: Pagina, renglones: list) -> None:
        import numpy as np

        m = p.tinta()
        h, v = _filetes(m)
        resto = m & ~h & ~v
        for l in p.lineas:
            _borrar(resto, l)
        for zona in renglones:      # la casilla del número no es una figura (y si no, se pega con la de arriba)
            for l in zona:
                if l.num and l.caja_num:
                    a, b, c, d = self._tapar_numero(p, m, l.caja_num) or l.caja_num
                    resto[max(0, int((b - 4) * E)):int((d + 4) * E) + 1, max(0, int((a - 4) * E)):int((c + 4) * E) + 1] = False
        for k, (x0, y0, x1, y1) in enumerate(p.bandas):
            a, b, c, d = int(x0 * E), int(y0 * E), int(x1 * E) + 1, int(y1 * E) + 1
            z = resto[b:d, a:c]
            if not z.size:
                continue
            juntas: list = []
            bordes = h[b:d, a:c].sum(axis=1) > 0.6 * z.shape[1]       # un borde de recuadro separa figuras
            for i, j in _rachas(z.sum(axis=1) > 1):
                if juntas and i - juntas[-1][1] < 6 * E and not bordes[juntas[-1][1]:i].any():
                    juntas[-1][1] = j
                else:
                    juntas.append([i, j])
            for i, j in juntas:
                cols = np.flatnonzero(z[i:j].any(axis=0))
                if j - i < 14 * E or not len(cols) or cols[-1] - cols[0] < 14 * E or z[i:j].sum() < 80:
                    continue
                f = Linea(x0 + cols[0] / E, y0 + i / E, x0 + (cols[-1] + 1) / E, y0 + j / E, "", es_figura=True)
                renglones[k].append(f)
            renglones[k].sort(key=lambda l: l.cy if l.es_figura else l.y0 + 0.1)

    # -------------------------------------------------------- párrafos
    def _unidades(self, cortes: set, unir: set) -> list[Unidad]:
        self._leer()
        self._margenes()
        self._zonas()
        por_pag = [self._renglones(p) for p in self.pags]
        todas = [(p, k, l) for p, zs in zip(self.pags, por_pag) for k, ls in enumerate(zs) for l in ls]
        self._claves = self._tabla_claves(todas)
        self._numerar([t for t in todas if not getattr(t[2], "clave", False)])
        self._letras(todas)
        for p, zs in zip(self.pags, por_pag):
            self._figuras(p, zs)

        usados: Counter = Counter()
        us: list[Unidad] = []
        for p, zs in zip(self.pags, por_pag):
            for k, ls in enumerate(zs):
                x0, _, x1, _ = p.bandas[k]
                actual: Unidad | None = None
                previa: Linea | None = None
                for l in ls:
                    pos = f"p{p.n}.{round(l.y0)}" + ("d" if l.x0 >= p.w / 2 else "")
                    usados[pos] += 1
                    if usados[pos] > 1:
                        pos += "bcdefghij"[min(usados[pos] - 2, 8)]
                    linea = [pos, round(l.y0, 1), l]
                    sigue = (actual is not None and previa is not None and not l.es_figura and not previa.es_figura
                             and l.num is None and pos not in cortes and pos not in unir
                             and l.y0 - previa.y1 < 0.6 * previa.alto and abs(l.alto - previa.alto) < 0.3 * previa.alto
                             and not (RE_ALT.match(l.texto) or RE_LETRA.match(l.texto) or RE_ROM.match(l.texto) or RE_SECC.match(l.texto) or RE_RANGO.search(l.texto)
                                      or re.match(r"^\s*[•▪■●\-–]", l.texto))
                             and (previa.x1 > x1 - 0.2 * (x1 - x0) or not re.search(r"[.?:!]\s*$", previa.texto)))
                    if sigue:
                        t = actual.texto
                        actual.texto = (t[:-1] if t.endswith("-") and l.texto[:1].islower() else t + " ") + l.texto
                        actual.extra["lineas"].append(linea)
                    else:
                        actual = Unidad(len(us), None, _NODO, texto=l.texto, imagenes=int(l.es_figura),
                                        extra={"pos": pos, "pag": p.n, "zona": k, "preg": l.num or 0, "lineas": [linea]})
                        us.append(actual)
                    previa = l
        for u in us:
            t = u.texto
            if not u.extra["preg"] and RE_RANGO.search(t) and palabras(t) <= 45 and re.search(r"\b(?:lee|lea|observ|analiz|responde|responda|contesta|conteste|utiliza|usa|con la|seg[uú]n)", norm(t)):
                u.extra["estimulo"] = True
        return us

    def _tabla_claves(self, todas: list) -> list:
        """Filas 'N°  letra  puntos  eje' de una pauta: se leen como claves, no como preguntas."""
        if not any(re.search(r"pauta|solucionario|clave|tabla de especificaciones|respuestas", norm(l.texto)) for _, _, l in todas):
            return []
        filas: dict = {}
        tabla: dict = {}
        for p, k, l in todas:
            # Pauta en varias columnas: "1 B   51 C   101 B".
            if len(pares := RE_PAR_CLAVE.findall(l.texto)) >= 2 and not RE_PAR_CLAVE.sub("", l.texto).strip(" .|"):
                l.clave = True
                tabla.update({int(n): {"clave": c.upper()} for n, c in pares})
                continue
            m = RE_FILA_CLAVE.match(l.texto)
            if m and l.x1 - l.x0 < 0.85 * p.w:
                # "1  A B C D" es la hoja de respuestas en blanco: ni clave ni pregunta.
                if re.match(r"^\s*[B-E]\b(?:\W+[A-E]\b)+", m[3]):
                    l.clave = True
                    continue
                filas.setdefault(p.n, []).append((l, int(m[1]), m[2].upper(), m[3].strip(" .|")))
        for fs in filas.values():
            if sum(b[1] - a[1] == 1 for a, b in zip(fs, fs[1:])) < 4:
                continue
            for l, n, c, eje in fs:
                l.clave = True
                tabla[n] = {"clave": c, **({"eje": eje[:300]} if len(eje) > 3 else {})}
        return [(10 ** 9, tabla)] if tabla else []

    def separar(self, cortes: dict | None = None, lectura: bool = False):
        cortar = {str(x) for x in (cortes or {}).get("cortar", [])}
        unir = {str(x) for x in (cortes or {}).get("unir", [])}
        self.us = self._unidades(cortar, unir)
        utiles = [u for u in self.us if not any(getattr(l[2], "clave", False) for l in u.extra["lineas"])]
        cab, bs, _ = separar(utiles, cortes, lectura=lectura)
        self._repasar(bs)
        return cab, [b for b in bs if b.unidades], self._claves

    def _repasar(self, bs: list) -> None:
        """Ajustes propios de la página."""
        primero = next((i for i, b in enumerate(bs) if b.clase == "item"), len(bs))
        portada = {u.extra["pag"] for u in self.us if re.match(r"^\W*instrucciones\b", u.texto, re.I)}
        for b in bs[:primero]:
            if b.clase in ("actividad", "contenido") and b.unidades and b.unidades[0].extra["pag"] in portada \
                    and not (RE_ESTIM.match(b.texto) or RE_RANGO.search(b.texto)):
                b.clase = "instruccion"
        # El título de la lectura siguiente queda pegado a la última alternativa: se devuelve a la lectura.
        for a, b in zip(bs, bs[1:]):
            if a.clase != "item" or b.clase != "estimulo" or len(a.unidades) < 2:
                continue
            alts = [i for i, u in enumerate(a.unidades) if RE_ALT.match(u.texto)]
            if len(alts) < 3:
                continue
            for i in range(alts[-1] + 1, len(a.unidades)):
                u, ant = a.unidades[i], a.unidades[i - 1]
                alto = ant.extra["lineas"][-1][2].alto
                nuevo = u.extra["zona"] == ant.extra["zona"] and u.extra["pag"] == ant.extra["pag"] and u.extra["lineas"][0][2].y0 - ant.extra["lineas"][-1][2].y1 > 1.6 * alto
                if nuevo and not u.imagenes:
                    b.unidades[:0] = a.unidades[i:]
                    del a.unidades[i:]
                    break

        # Un rótulo suelto ("LECTURA:") que quedó al final de una pregunta abre lo que viene después.
        for a, b in zip(bs, bs[1:]):
            if len(a.unidades) < 2 or not b.unidades:
                continue
            u, ant = a.unidades[-1], a.unidades[-2]
            t = u.texto.strip()
            if not (RE_ALT.match(ant.texto) and not RE_ALT.match(t) and len(t.split()) <= 4 and (t.endswith(":") and len(t) > 3 or t.isupper() and len(t) > 5)):
                continue
            if u.extra["pag"] != ant.extra["pag"] or u.extra["lineas"][0][2].y0 - ant.extra["lineas"][-1][2].y1 > 1.6 * ant.extra["lineas"][-1][2].alto:
                b.unidades.insert(0, a.unidades.pop())

        # Actividad con letra en una casilla ("A   Observa…") que abre hoja después de la última pregunta.
        nuevos, mapa = [], {}
        for i, b in enumerate(bs):
            mapa[i] = len(nuevos)
            nuevos.append(b)
            alts = [j for j, u in enumerate(b.unidades) if RE_ALT.match(u.texto)] if b.clase == "item" else []
            for j in range(alts[-1] + 1, len(b.unidades)) if len(alts) >= 3 else ():
                u = b.unidades[j]
                if u.extra["pag"] != b.unidades[alts[-1]].extra["pag"] and u.extra["lineas"][0][2].primero in tuple("ABCDE") \
                        and re.match(r"^[A-E]\s{2,}[A-ZÁÉÍÓÚ¿]", u.texto):
                    nuevos.append(Bloque(b.unidades[j:], "actividad", prueba=b.prueba, seccion=b.seccion))
                    del b.unidades[j:]
                    break
        for b in nuevos:
            b.estimulos = [mapa[e] for e in b.estimulos]
        bs[:] = nuevos

    # -------------------------------------------------------- recortes
    def piezas(self, b) -> list[dict]:
        import numpy as np

        mias = {id(u) for u in b.unidades}
        grupos: dict = {}
        for u in b.unidades:
            grupos.setdefault((u.extra["pag"], u.extra["zona"]), []).append(u)
        caja = lambda u: (min(l[2].y0 for l in u.extra["lineas"]), max(l[2].y1 for l in u.extra["lineas"]))
        out = []
        for (pag, zona), us in grupos.items():
            p = self.pags[pag - 1]
            x0, z0, x1, z1 = p.bandas[zona]
            m = p.tinta()
            filetes = _filetes(m)[0]
            a, c = int(x0 * E), int(x1 * E) + 1
            otras = [u for u in self.us if (u.extra["pag"], u.extra["zona"]) == (pag, zona) and id(u) not in mias]
            antes = [u for u in otras if u.el < us[0].el]
            despues = [u for u in otras if u.el > us[-1].el]
            arriba, abajo = min(caja(u)[0] for u in us), max(caja(u)[1] for u in us)

            def corte(ya: float, yb: float) -> tuple[float, float]:
                """(fin del de arriba, inicio del de abajo) entre dos contenidos vecinos."""
                if yb <= ya + 1:      # se enciman (un afiche, una fórmula): la última franja en blanco antes del que sigue
                    i = int(max(0, yb - 12) * E)
                    bl = _rachas(~m[i:int((yb + 2) * E), a:c].any(axis=1))
                    y = (i + sum(bl[-1]) / 2) / E if bl else (ya + yb) / 2
                    return y, y
                # La caja de una letra sobresale un poco: el borde de su recuadro puede quedar apenas dentro.
                i, j = int(ya * E), int((yb + 4) * E)
                fil = [(i + r, i + s) for r, s in _rachas(filetes[i:j, a:c].sum(axis=1) > 0.4 * (c - a))]
                if len(fil) >= 2:
                    y = (fil[-2][1] + fil[-1][0]) / 2 / E
                    return y, y
                fil = [f for f in fil if f[0] / E < yb + 4]
                if len(fil) == 1:
                    r, s = fil[0]
                    if (r + s) / 2 - i < j - (r + s) / 2:
                        return (s + 1) / E, (s + 1) / E
                    return (r - 1) / E, (r - 1) / E
                j = int(yb * E)
                blancos = _rachas(~m[i:j, a:c].any(axis=1))
                if not blancos:
                    return (ya + yb) / 2, (ya + yb) / 2
                r, s = max(blancos, key=lambda t: (t[1] - t[0], t[0]))
                y = (i + (r + s) / 2) / E
                return y, y

            y0 = corte(max(caja(u)[1] for u in antes), arriba)[1] if antes else z0
            y1 = corte(abajo, min(caja(u)[0] for u in despues))[0] if despues else z1
            y0, y1 = max(z0, y0), min(z1, max(y1, y0 + 2))
            i, j = int(y0 * E), int(np.ceil(y1 * E))
            filas = np.flatnonzero(m[i:j, a:c].any(axis=1))
            if not len(filas):
                continue
            y0, y1 = max(y0, (i + filas[0]) / E - 2), min(y1, (i + filas[-1] + 1) / E + 2)
            pz = {"pag": pag, "caja": [round(x0, 1), round(y0, 1), round(x1, 1), round(y1, 1)]}
            lin = [[l[0], l[1]] for u in us for l in u.extra["lineas"] if not l[2].es_figura]
            if lin:
                pz["lin"] = lin
            pl = us[0].extra["lineas"][0][2]
            if us[0] is b.unidades[0] and pl.caja_num and us[0].extra["preg"]:
                n = self._tapar_numero(p, m, pl.caja_num)
                if n:
                    pz["num"] = n
            if b.clase == "estimulo":
                tapar = [[round(l[2].x0 - 1, 1), round(l[2].y0, 1), round(l[2].x1 + 1, 1), round(l[2].y1, 1)]
                         for u in us if u.extra.get("estimulo") and palabras(u.texto) <= 30 for l in u.extra["lineas"]]
                if tapar:
                    pz["tapar"] = tapar
            out.append(pz)
        return out

    def _tapar_numero(self, p: Pagina, m, caja: list) -> list | None:
        """La caja a pintar de blanco: el número o la casilla de color que lo contiene, sin tocar nada más."""
        import numpy as np

        x0, y0, x1, y1 = caja
        W, H = m.shape[1], m.shape[0]
        # Casilla rellena: se expande mientras el borde siga mayormente entintado.
        a, b, c, d = max(0, int(x0 * E)), max(0, int(y0 * E)), min(W, int(x1 * E) + 1), min(H, int(y1 * E) + 1)
        nucleo = m[b:d, a:c]
        if nucleo.size and nucleo.mean() > 0.45:
            lim = round(30 * E)
            A_, B_, C_, D_ = a, b, c, d
            while A_ > 0 and a - A_ < lim and m[b:d, A_ - 1].mean() > 0.5:
                A_ -= 1
            while C_ < W and C_ - c < lim and m[b:d, C_].mean() > 0.5:
                C_ += 1
            while B_ > 0 and b - B_ < lim and m[B_ - 1, A_:C_].mean() > 0.5:
                B_ -= 1
            while D_ < H and D_ - d < lim and m[D_, A_:C_].mean() > 0.5:
                D_ += 1
            if C_ - A_ < 55 * E and D_ - B_ < 45 * E:
                # El borde del recuadro sigue más allá de la casilla: se respeta y sólo se pinta su interior.
                h, v = _filetes(m)
                arriba, izq = B_, A_
                for f in range(B_, min(D_, B_ + 6)):
                    if h[f, min(W - 1, C_ + 4):C_ + 60].mean() > 0.9:
                        B_ = f + 1
                for f in range(A_, min(C_, A_ + 6)):
                    if v[min(H - 1, D_ + 4):D_ + 45, f].mean() > 0.9:
                        A_ = f + 1
                x0, y0 = A_ / E + (1.3 if A_ > izq else -0.5), B_ / E + (1.3 if B_ > arriba else -0.5)
                x1, y1 = C_ / E + 0.5, D_ / E + 0.5
        dentro = 0
        for l in p.lineas:
            for ch in l.chars:
                cx, cy = (ch[1] + ch[3]) / 2, (ch[2] + ch[4]) / 2
                if x0 - 1 <= cx <= x1 + 1 and y0 - 1 <= cy <= y1 + 1 and not (ch[0].isdigit() or ch[0] in ".)°º:-"):
                    dentro += 1
        if dentro or x1 - x0 > 60 or y1 - y0 > 45:
            return None
        return [round(x0 - 0.3, 1), round(y0, 1), round(x1 + 0.3, 1), round(y1, 1)]

    # -------------------------------------------------------- para procesar
    def huellas_imagen(self, b) -> list[bytes]:
        out = []
        for u in b.unidades:
            if not u.imagenes:
                continue
            l = u.extra["lineas"][0][2]
            m = self.pags[u.extra["pag"] - 1].tinta()[int(l.y0 * E):int(l.y1 * E), int(l.x0 * E):int(l.x1 * E)]
            if m.size:
                out.append(hashlib.md5(bytes(str(m.shape), "ascii") + m.tobytes()).digest())
        return out

    def alertas_de(self, b, piezas: list, previas: list) -> list[str]:
        """Suma y quita alertas propias de PDF sobre las que ya calculó `clasificar.alertas`."""
        al = set(previas)
        pags = [self.pags[u.extra["pag"] - 1] for u in b.unidades]
        if any(p.ocr or p.sin_ocr for p in pags):
            al.add("escaneado")
        if any(p.dudosa for p in pags):
            al.add("columnas_dudosas")
        t = b.texto
        if b.clase == "item" and len(re.findall(r"(?:^|\n)\s*[Aa]\s*[.)]", t)) >= 2:
            al.add("varias_preguntas")
        if RE_RESPUESTA.search(t):
            al.add("respondida")
        if any(u.imagenes for u in b.unidades):
            al.discard("falta_imagen")
            al.discard("sin_texto")
        if sum(z["caja"][3] - z["caja"][1] for z in piezas) > max(p.h for p in pags) and b.clase == "item":
            al.add("muy_largo")
        if not piezas:
            al.add("sin_recorte")
        return sorted(al)

    # -------------------------------------------------------- imagen
    def pagina_imagen(self, pag: int, dpi: float):
        with CANDADO:
            if self._img[0] != (pag, dpi):
                page = self.doc[pag - 1]
                w, h = page.get_size()
                k = min(dpi / 72, 4000 / max(w, h))
                self._img = ((pag, dpi), (_render(page, k).convert("RGB"), k))
                page.close()
            return self._img[1]

    def recorte(self, pieza: dict, dpi: float = 200, blanco: list = ()):
        """Imagen PIL del recorte. `blanco`: cajas (en puntos) que se pintan de blanco antes de cortar."""
        from PIL import Image, ImageChops, ImageDraw

        im, k = self.pagina_imagen(pieza["pag"], dpi)
        x0, y0, x1, y1 = pieza["caja"]
        if blanco:
            im = im.copy()
            d = ImageDraw.Draw(im)
            for a, b, c, e in blanco:
                d.rectangle([a * k, b * k, c * k, e * k], fill=(255, 255, 255))
        out = im.crop((int(x0 * k), int(y0 * k), int(round(x1 * k)), int(round(y1 * k))))
        if blanco:      # si lo tapado estaba en una orilla, no dejar la franja vacía
            caja = ImageChops.difference(out, Image.new("RGB", out.size, (255, 255, 255))).convert("L").point(lambda v: 255 if v > 30 else 0).getbbox()
            if caja:
                out = out.crop((0, max(0, caja[1] - 4), out.width, min(out.height, caja[3] + 4)))
        return out


def comprimir(im) -> bytes:
    """PNG (en grises si no hay color); JPEG si pesa claramente menos (fotos y escaneos)."""
    from PIL import ImageChops

    r, g, b = im.split()
    if max(ImageChops.difference(r, g).getextrema()[1], ImageChops.difference(g, b).getextrema()[1]) < 24:
        im = im.convert("L")
    png = io.BytesIO()
    im.save(png, "PNG", optimize=True)
    if png.tell() > 120_000:
        jpg = io.BytesIO()
        im.save(jpg, "JPEG", quality=85)
        if jpg.tell() < 0.6 * png.tell():
            return jpg.getvalue()
    return png.getvalue()
