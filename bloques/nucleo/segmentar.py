"""Separa un documento en bloques con reglas fijas (sin IA).

Un bloque es un conjunto de unidades seguidas. Clases:
  item       pregunta o ejercicio con enunciado propio (sirve para guía, SIMCE o PAES)
  actividad  consigna con varias partes que no conviene separar
  estimulo   texto, tabla o imagen del que dependen una o más preguntas
  contenido  explicación o ejemplo
  instruccion  indicaciones generales ("lee atentamente...")
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from .docx_lectura import W, Unidad, texto_de, unidad

RE_PREG = re.compile(r"^\W{0,3}(?:pregunta\s+(?:n[°º]\s*)?)?(\d{1,2})\s*(?:[.)°º:]+[-–.)]*(?!\d)|[-–]\s*(?=[¿A-Za-zÁÉÍÓÚáéíóúñ])|\|)", re.I)
RE_ORDINAL = re.compile(r"^\W{0,3}\d{1,2}\s*[°º]\s*[a-záéíóú]")   # "1° semestre", "4° básico" no son preguntas
RE_ROM = re.compile(r"^\s*(I{1,3}|IV|VI{0,3}|IX|X)\s*(?:[.)°:]+\s*[-–]*|[-–])\s*(?=[^\s\d\-–])")
RE_SECC = re.compile(r"^\s*(?:[ÍIíi]tems?\b|parte\s+(?:[ivx\d]+)\b|secci[óo]n\s+[ivx\d]+|actividad(?:es)?\s*(?:n[°º]?\s*)?\d*\s*[:.\-]|actividad(?:es)?\s*\d*\s*$|ejercicios?\s*\d*\s*[:.]?\s*$|desaf[íi]os?\s*\d*\s*[:.]?\s*$)", re.I)
RE_ALT = re.compile(r"^\s*([A-Ea-e])\s*(?:[.)]+\s*[-–]?|[-–])\s*")
RE_LETRA = re.compile(r"^\s*([a-zñ])\s*(?:[.)]+\s*[-–]?|[-–])\s*(?=\S)", re.I)
RE_ESTIM = re.compile(r"^\s*(?:lee|lea|observa|observe|analiza|analice|considera|seg[úu]n|a partir de|con la informaci[óo]n|texto\b|lectura\b|utiliza|examina|escucha|en base a|de acuerdo)", re.I)
RE_RANGO = re.compile(r"(?:preguntas?|[íi]tems?|ejercicios?)\s+(?:n[°º]\s*)?(?:de la\s+|desde la\s+)?(\d{1,2})\s*(?:,\s*\d{1,2}\s*)*(?:,|a|al|y|hasta(?: la)?|-|–)\s*(?:la\s+)?(\d{1,2})\b", re.I)
RE_VARIAS = re.compile(r"preguntas", re.I)
RE_CONSIGNA = re.compile(r"^\s*(?:instrucci[óo]n(?:es)?\s*:|observa|completa|complete|resuelve|resuelva|escrib[ea]|dibuj[ae]|colorea|une\b|unir|encierra|encierre|lee\b|lea\b|responde|marca|ordena|calcula|calcule|pinta|identifica|identifique|relaciona|clasifica|descompon|recorta|representa|utilizando|a continuaci[óo]n|explica|define|investiga|compara|señala|indica|crea\b|elige|redacta|selecciona|transforma|traduce|look\b|read\b|write\b|complete\b|match\b|circle\b|choose\b|answer\b)", re.I)
RE_GENERAL = re.compile(r"atentamente|con calma|en silencio|l[áa]piz|celular|corrector|tiempo (?:para|de)|minutos para|buena suerte|que te vaya|[ée]xito|marca solo|una sola alternativa|hoja de respuesta|revisa (?:bien|tus)|levanta la mano|consultas?\b", re.I)
RE_CABECERA = re.compile(r"nombre\s*:?|curso\s*:|fecha\s*:|objetivos?\b|puntaje|colegio|liceo|escuela|profesor|docente|departamento|\bdep\.|indicadores?|calificaci[óo]n|\bnota\b|asignatura|\bOA\s*\d|unidad\s*\d?|habilidad|exigencia|\bforma\s+[a-z]\b|b[áa]sicos?\b|medios?\b|gu[íi]a\b|evaluaci[óo]n\b|prueba\b|test\b|ensayo\b", re.I)
RE_PAUTA = re.compile(r"solucionario|pauta de correcci|hoja de respuestas?|tabla de especificaciones|clave de correcci|alternativa correcta", re.I)
RE_ANEXO = re.compile(r"^\W*(?:solucionario|pauta de correcci|hoja de respuestas?|tabla de especificaciones|r[úu]brica|escala de apreciaci|lista de cotejo)", re.I)
RE_FIN = re.compile(r"^\W*(?:¡?\s*(?:mucho|muchos)?\s*[ée]xitos?|fin\b|buen trabajo|felicitaciones|excelente trabajo|que te vaya)", re.I)

# Ficha de ítem: «I. Descripción» (tabla con la clave), «II. Ítem» (la pregunta) y «III. Fundamentación» (por qué cada alternativa es o no correcta).
_ROM = r"^\W*(?:[IVX]+\b\W*)?"
RE_FICHA_TIT = re.compile(_ROM + r"descripci[óo]n(?:\s+(?:del\s+)?[íi]tem\W*\d*)?\W*$", re.I)
RE_FICHA_ITEM = re.compile(_ROM + r"[íi]tem\W*$", re.I)
RE_FUND = re.compile(_ROM + r"(?:fundamentaci[óo]n|justificaci[óo]n)(?:\s+de\s+(?:las?\s+)?(?:alternativas?|respuestas?))?\W*$", re.I)
RE_RAZON = re.compile(r"^\W*(?:alternativa\s+)?[A-E]\s*[).:-]+\s*(?:\(clave\)|(?:(?:no\s+es|es|esta\s+es|esta)\s+)?(?:la\s+)?(?:(?:alternativa|respuesta|opci[óo]n)\s+)?(?:(?:no\s+)?es\s+)?(?:la\s+)?(?:respuesta\s+)?(?:in)?correct[ao]\b)", re.I)
RE_EXPLICA = re.compile(r"\(clave\)|\b(?:in)?correct[ao]\b|justificaci[óo]n de|\b(?:este|esta)\s+(?:[íi]tem|pregunta|tipo de)|\bgu[íi]a\s*(?:n[°º]?\s*)?\d", re.I)
RE_TEXTO_NUEVO = re.compile(r"^\W*(?:texto|lectura)\s*(?:n\s*[°º]?\s*)?\d+\W*$|^\W*(?:lee|lea|observa|observe)\b.*\b(?:siguientes?|responde|preguntas?)\b", re.I)


def es_ficha(t: str) -> bool:
    """Tabla que describe una pregunta: N°, nivel, eje, clave, habilidad, OA e indicador."""
    n = norm(t)
    return bool(re.search(r"\bclave\s*\|", n)) and sum(bool(re.search(p, n)) for p in (r"\bnivel\s*\|", r"\beje\s*\|", r"\b(?:habilidad|dimension cognitiva)\s*\|", r"\boa relacionado", r"\bindicador")) >= 3


def rotulo_item(t: str) -> bool:
    return bool(RE_FICHA_ITEM.match(t.strip().split("\n")[0]))


def norm(s: str) -> str:
    s = "".join(c for c in unicodedata.normalize("NFD", s or "") if unicodedata.category(c) != "Mn")
    return s.lower()


def palabras(s: str) -> int:
    return len(re.findall(r"[^\W\d_]{2,}", s))


@dataclass
class Bloque:
    unidades: list[Unidad]
    clase: str = "actividad"
    numero: int | None = None
    prueba: int = 0              # cuántas veces reinició la numeración (libros con varias pruebas)
    instruccion: str = ""
    estimulos: list[int] = field(default_factory=list)   # índices de bloques estímulo
    rango: tuple[int, int] | None = None
    alertas: set = field(default_factory=set)
    seccion: int = 0
    letra: str = ""
    ficha: bool = False          # abierto por el rótulo «II. Ítem» de una ficha

    @property
    def texto(self) -> str:
        return "\n".join(u.texto for u in self.unidades if u.texto.strip())


# ------------------------------------------------------------------ claves y tablas

def leer_claves(nodo) -> dict[int, dict]:
    """Lee una tabla 'N° | correcta | puntos | eje...'. Devuelve {n: {clave, puntaje, eje, habilidad, objetivo}}."""
    filas = [[re.sub(r"\s+", " ", texto_de(c)).strip() for c in tr.findall(W + "tc")] for tr in nodo.findall(W + "tr")]
    if len(filas) < 3:
        return {}
    campos: dict[int, str] = {}
    for f in filas[:2]:
        for j, c in enumerate(f):
            n = norm(c)
            for clave, pat in (("clave", r"correct|clave|respuesta|alternativa"), ("eje", r"\beje"), ("habilidad", r"habilidad"),
                               ("puntaje", r"ptje|puntaje|puntos"), ("objetivo", r"objetivo|descripcion|indicador|contenido|^oa")):
                if len(n) < 45 and re.search(pat, n) and clave not in campos.values():
                    campos[j] = clave
    out = {}
    for f in filas:
        if not f or not re.fullmatch(r"(?:pregunta\s*)?\d{1,3}\s*[.)°-]*", f[0], re.I):
            continue
        d = {}
        for j, c in enumerate(f[1:], 1):
            k = campos.get(j)
            if k == "clave" or (k is None and "clave" not in campos.values() and re.fullmatch(r"[A-Ea-eVF]", c)):
                m = re.fullmatch(r"([A-Ea-eVF])\W*", c)
                if m:
                    d["clave"] = m[1].upper()
            elif k and c:
                d[k] = c[:300]
        if d:
            out[int(re.search(r"\d+", f[0])[0])] = d
    return out if len(out) >= 3 else {}


# ------------------------------------------------------------------ unidades

def _numero(u: Unidad) -> int | None:
    if "preg" in u.extra:                  # el lector de PDF ya decidió mirando la página
        return u.extra["preg"] or None
    m = RE_PREG.match(u.texto)
    if not m or RE_ORDINAL.match(u.texto):
        return None
    if u.fmt and u.fmt != "decimal":
        return None
    n = int(m[1])
    return n if 0 < n < 100 else None


def unidades_de(elementos: list) -> list[Unidad]:
    out = []
    for i, e in enumerate(elementos):
        if e.tag == W + "p":
            out.append(unidad(i, None, e))
        elif e.tag == W + "tbl":
            u = unidad(i, None, e)
            filas = e.findall(W + "tr")
            claves = leer_claves(e)
            if claves and sum("clave" in d or "eje" in d or "habilidad" in d for d in claves.values()) >= 0.6 * len(claves):
                u.extra["claves"] = claves
                out.append(u)
                continue
            sub = [unidad(i, k, f) for k, f in enumerate(filas)]
            nums = [_numero(s) for s in sub]
            con = [n for n in nums if n]
            largos = [palabras(s.texto) for s, n in zip(sub, nums) if n]
            seguidos = sum(b - a == 1 for a, b in zip(con, con[1:]))
            unidas = any(x.get(W + "val") != "restart" for x in e.iter(W + "vMerge"))
            if es_ficha(u.texto) and any(rotulo_item(x.texto) or RE_FUND.match(x.texto) for x in sub):
                out.extend(sub)                        # la ficha completa (descripción, ítem y fundamentación) en una sola tabla
                continue
            if len(con) >= 2 and seguidos >= 0.8 * (len(con) - 1) and sum(largos) / len(largos) >= 6 and not unidas:
                out.extend(sub)
            else:
                out.append(u)
    return out


def _fin_cabecera(us: list[Unidad]) -> int:
    fin = 0
    vistos = 0
    for k, u in enumerate(us[:45]):
        if u.vacia:
            continue
        vistos += 1
        t = u.texto
        if vistos > 22:
            break
        if (RE_ROM.match(t) or RE_SECC.match(t) or u.fmt == "upperRoman") and not re.search(r"nombre|curso\s*:", t[:80], re.I):
            break
        n = _numero(u)
        if n and not (u.tabla and re.search(r"nombre\s*:|objetivo", t, re.I)) and not RE_GENERAL.search(t) and not re.match(r"^\W*\d+\W*\s*(?:OA\b|objetivo)", t, re.I):
            break
        if u.tabla and re.search(r"nombre|puntaje|objetivo|calificaci", t, re.I) and "?" not in t:
            fin = k + 1
        elif not u.tabla and palabras(t) < 60 and RE_CABECERA.search(t) and not RE_CONSIGNA.match(t) and "?" not in t:
            fin = k + 1
        elif not t.strip() and k <= fin + 1:   # logo o membrete sin texto
            fin = max(fin, k + 1) if vistos <= 2 else fin
    return fin


def _romano_es_afirmacion(us, k) -> bool:
    """'I. ... II. ... III. ...' seguido de 'Solo I' es parte de la pregunta (típico PAES)."""
    cola = " ".join(u.texto for u in us[k:k + 12])
    return bool(re.search(r"s[óo]lo\s+I\b|\bI\s*(?:y|,)\s*II\b", cola))


def separar(elementos: list, cortes: dict | None = None, lectura: bool = False):
    """Devuelve (cabecera, bloques, claves). `cortes` guarda ajustes humanos:
    {'unir': [pos...], 'cortar': [pos...]} con pos = 'el' o 'el.fila'.
    `elementos` son elementos de Word, o unidades ya armadas (PDF) con su posición en extra['pos']."""
    us = elementos if elementos and isinstance(elementos[0], Unidad) else unidades_de(elementos)
    unir = {str(p) for p in (cortes or {}).get("unir", [])}
    cortar = {str(p) for p in (cortes or {}).get("cortar", [])}
    clave_pos = lambda u: u.extra.get("pos") or (f"{u.el}" if u.fila is None else f"{u.el}.{u.fila}")
    fin = _fin_cabecera(us)
    cabecera = us[:fin]
    claves: list[tuple[int, dict]] = [(0, u.extra["claves"]) for u in cabecera if "claves" in u.extra]
    bloques: list[Bloque] = []
    act: Bloque | None = None
    ultimo, prueba, seccion = 0, 0, 0
    letras_modo = ""          # última letra cuando los ejercicios van con a), b), c)
    anexo = False
    alt = ""                  # última alternativa vista en la pregunta actual
    en_item = False           # dentro del «II. Ítem» de una ficha
    modo = ""                 # "ficha" o "fundamento": lo que sigue explica una pregunta, no es otra pregunta

    def siguientes(k, n):
        return [x for x in us[k + 1:k + 4 * n] if x.texto.strip()][:n]

    def abre_solucion(k):
        """'ficha' o 'fundamento' si aquí empieza la descripción o la explicación de una pregunta."""
        t, sig = us[k].texto, siguientes(k, 6)
        tabla = [x for x in ([us[k]] if us[k].tabla else []) + sig if x.tabla]
        junta = "\n".join(x.texto for x in tabla if x.el == tabla[0].el)     # la tabla puede venir fila por fila
        if (us[k].tabla and re.match(r"^\W*n\s*[°º]?\W*\|", t, re.I) or RE_FICHA_TIT.match(t) and sig and sig[0].tabla) and es_ficha(junta):
            return "ficha"
        if RE_FUND.match(t) and any(RE_EXPLICA.search(x.texto) for x in sig):
            return "fundamento"
        if alt >= "C" and re.match(r"^\W*a\b", t, re.I) and RE_RAZON.match(t) and any(RE_RAZON.match(x.texto) for x in sig[:3]):
            return "fundamento"                        # sin título, justo después de las alternativas
        return ""

    def nuevo(u, **kw):
        nonlocal act, alt
        act = Bloque([u], prueba=prueba, seccion=seccion, **kw)
        bloques.append(act)
        alt = ""

    def ver_alt(u):
        nonlocal alt
        for li in (u.texto.split("\n") if u.tabla or "\n" in u.texto else [u.texto]):
            for trozo in re.split(r"\s\|\s|\t+|\s{2,}", li):
                m = RE_ALT.match(trozo)
                if m and (m[1].upper() == "A" or (alt and ord(m[1].upper()) - ord(alt) in (1, 2))):
                    alt = m[1].upper()

    for k in range(fin, len(us)):
        u = us[k]
        t = u.texto
        cp = clave_pos(u)
        if "claves" in u.extra:
            claves.append((u.el, u.extra["claves"]))
            continue
        if RE_ANEXO.match(t) and palabras(t) < 14:
            anexo, act = True, None
            continue
        n = _numero(u)
        es_rom = (RE_ROM.match(t) or u.fmt == "upperRoman") and not (act and act.numero and _romano_es_afirmacion(us, k))
        es_secc = bool(es_rom or RE_SECC.match(t))
        if anexo:
            if es_secc or n == 1 and palabras(t) >= 4:
                anexo = False
            else:
                continue
        if u.vacia:
            if act:
                act.unidades.append(u)
            continue
        if RE_FIN.match(t) and palabras(t) < 12 and not u.imagenes:
            continue
        if cp in unir and act:
            act.unidades.append(u)
            ver_alt(u)
            continue
        if cp in cortar:
            modo = ""
            nuevo(u, clase="item" if n or "?" in t else "actividad", numero=n)
            if n:
                ultimo = n
            continue
        if modo == "fundamento" and RE_FUND.match(t):  # «Fundamentación» y luego «Justificación de alternativas»
            act.unidades.append(u)
            continue
        abre = abre_solucion(k)
        if abre:
            if not (modo == "ficha" and abre == "ficha"):
                nuevo(u, clase="solucion")
            else:
                act.unidades.append(u)
            modo, letras_modo, en_item = abre, "", False
            continue
        if en_item and act and act.numero and not alt and (n or es_secc) and not RE_TEXTO_NUEVO.match(t):
            act.unidades.append(u)                     # afirmaciones I, II, III o lista numerada: son parte de la pregunta de la ficha
            ver_alt(u)
            continue
        if modo == "ficha" and u.tabla and u.fila is not None and act.unidades[-1].el == u.el and not rotulo_item(t):
            act.unidades.append(u)
            continue
        if modo == "ficha" and not rotulo_item(t) and not es_secc and not n:
            act, modo = None, ""                       # la ficha termina con su tabla
        if modo == "fundamento":
            otra = n and (n == 1 or ultimo < n <= ultimo + 3) and ("?" in t or palabras(t) >= 4)
            if not (otra or rotulo_item(t) or RE_TEXTO_NUEVO.match(t) or RE_RANGO.search(t) or u.extra.get("estimulo")
                    or es_secc and not RE_EXPLICA.search(t) and RE_SECC.match(t)):
                act.unidades.append(u)
                continue
            if not otra and not es_secc and not rotulo_item(t):
                act = None
        modo = ""
        if rotulo_item(t) and any(b.clase == "solucion" for b in bloques[-3:]):
            letras_modo = ""
            nuevo(u, clase="seccion")
            act.ficha = en_item = True
            continue
        if es_secc:
            seccion += 1
            letras_modo = ""
            nuevo(u, clase="seccion")
            continue
        if u.extra.get("estimulo"):
            nuevo(u, clase="estimulo")
            continue
        # --- pregunta numerada
        tras_ficha = bool(act and act.ficha and "?" not in act.texto)     # «II. Ítem» anuncia la pregunta, tenga el número que tenga
        if n and (n == 1 or ultimo <= n <= ultimo + 3 or u.extra.get("preg") or tras_ficha) and not (act and act.numero and n == 1 and u.fmt and not alt and "?" not in t and palabras(t) < 9):
            if n == 1 and ultimo:
                prueba += 1
            if n == ultimo:
                pass
            ultimo, letras_modo = n, ""
            nuevo(u, clase="item", numero=n)
            ver_alt(Unidad(0, None, None, texto=RE_PREG.sub("", t, 1), tabla=u.tabla))
            continue
        # --- ejercicios con letra dentro de una sección: a) problema, b) problema...
        ml = RE_LETRA.match(t)
        if ml and not u.tabla:
            le = ml[1].lower()
            sig = " ".join(x.texto for x in us[k + 1:k + 3] if not RE_LETRA.match(x.texto))
            largo = palabras(t) >= 12 or "?" in t or (palabras(t) >= 5 and "?" in sig)
            if letras_modo and ord(le) - ord(letras_modo) == 1:
                letras_modo = le
                nuevo(u, clase="item", letra=le)
                continue
            if le == "a" and largo and act and act.clase == "seccion" and not act.ficha:
                letras_modo = "a"
                nuevo(u, clase="item", letra=le)
                continue
        # --- estímulo que aparece después de una pregunta ya completa
        if act and act.clase == "item" and alt >= "C" and not RE_ALT.match(t):
            if (RE_ESTIM.match(t) or RE_RANGO.search(t) or palabras(t) >= 25) and palabras(t) >= 4:
                nuevo(u, clase="estimulo")
                continue
            if u.imagenes and not t.strip():
                act.alertas.add("imagen_entre_preguntas")
        # --- sin numeración: cada consigna abre una actividad
        if act is None:
            nuevo(u, clase="actividad" if RE_CONSIGNA.match(t) or "?" in t else "contenido")
            continue
        if act.clase in ("actividad", "contenido") and RE_CONSIGNA.match(t) and not u.tabla and any(palabras(x.texto) >= 5 or x.imagenes for x in act.unidades):
            nuevo(u, clase="actividad")
            continue
        if act.clase == "seccion" and re.match(r"^\s*instrucci[óo]n", t, re.I) and any(x.imagenes or x.tabla for x in act.unidades):
            nuevo(u, clase="actividad")
            continue
        act.unidades.append(u)
        ver_alt(u)

    return cabecera, _ordenar(_soltar_colas(bloques, unir, clave_pos), lectura), claves


def _ultima_alt(b: Bloque) -> str:
    return max((x[0] for x in alternativas(b.texto)), default="")


def alternativas(texto: str) -> list[tuple[str, str]]:
    """[(A, texto), (B, texto)...] si el texto trae alternativas en orden; si no, []."""
    marcas = [(m.start(), m.end(), m[1].upper()) for m in re.finditer(r"(?:(?<=\s)|^)([A-Ea-e])\s*(?:[.)]+\s*[-–]?|[-–](?=\s))", texto)]
    mejor: list = []
    for i, m in enumerate(marcas):
        if m[2] != "A":
            continue
        sec = [m]
        for x in marcas[i + 1:]:
            if ord(x[2]) - ord(sec[-1][2]) == 1:
                sec.append(x)
        if len(sec) >= 3 and len(sec) >= len(mejor):
            mejor = sec
    return [(m[2], texto[m[1]:(mejor[i + 1][0] if i + 1 < len(mejor) else len(texto))].strip(" \t\n|")) for i, m in enumerate(mejor)]


def _soltar_colas(bs: list[Bloque], unir: set, clave_pos) -> list[Bloque]:
    """Un texto largo pegado al final de una pregunta ya completa es el estímulo de las siguientes."""
    out = []
    for b in bs:
        out.append(b)
        if b.clase != "item" or len(b.unidades) < 2:
            continue
        us = b.unidades
        ult, corte, minimo = _ultima_alt(b), None, 25
        if ult:
            pos = [k for k, u in enumerate(us) if any(m[1].upper() == ult for m in re.finditer(r"(?:(?<=\s)|^)([A-Ea-e])\s*(?:[.)]+|[-–](?=\s))", u.texto))]
            corte = pos[-1] + 1 if pos else None
        elif not RE_ESTIM.match(RE_PREG.sub("", us[0].texto, 1)) and "?" in us[0].texto:
            corte, minimo = 1, 60
        if corte is None:
            continue
        while corte < len(us) and (us[corte].vacia or re.fullmatch(r"[\W_]*", us[corte].texto) and not us[corte].imagenes):
            corte += 1
        cola = us[corte:]
        if palabras(" ".join(u.texto for u in cola)) >= minimo and not any(clave_pos(u) in unir for u in cola):
            b.unidades = us[:corte]
            out.append(Bloque(cola, clase="estimulo", prueba=b.prueba, seccion=b.seccion))
    return out


def _ordenar(bs: list[Bloque], lectura: bool = False) -> list[Bloque]:
    """Segunda pasada: decide qué secciones son encabezado, estímulo o actividad y junta listas cortas."""
    # Listas numeradas de líneas muy cortas son partes de una misma actividad.
    out: list[Bloque] = []
    i = 0
    corto = lambda b: b.clase == "item" and not b.letra and not b.unidades[0].extra.get("preg") and palabras(b.texto) <= 7 and "?" not in b.texto and not any(u.tabla for u in b.unidades) and sum(u.imagenes for u in b.unidades) <= 1 and sum(not u.vacia for u in b.unidades) == 1
    while i < len(bs):
        j = i
        while j < len(bs) and corto(bs[j]):
            j += 1
        if j - i >= 3:
            grupo = [u for b in bs[i:j] for u in b.unidades]
            if out and out[-1].clase in ("seccion", "actividad", "contenido") and not out[-1].numero:
                out[-1].unidades += grupo
                if out[-1].clase == "contenido":
                    out[-1].clase = "actividad"
            else:
                out.append(Bloque(grupo, clase="actividad", prueba=bs[i].prueba, seccion=bs[i].seccion))
            i = j
        else:
            out.append(bs[i])
            i += 1
    bs, res = out, []
    encabezado, enc_secc = "", -1
    for k, b in enumerate(bs):
        prox = next((x for x in bs[k + 1:k + 4] if x.clase != "solucion" and not (x.ficha and palabras(x.texto) < 3)), None)
        sigue_item = prox is not None and prox.clase == "item" and prox.seccion == b.seccion
        pal, img = palabras(b.texto), sum(u.imagenes for u in b.unidades)
        if b.clase == "solucion":
            res.append(b)
            continue
        if b.clase == "seccion":
            if sigue_item and pal <= 60 and not img and not any(u.tabla for u in b.unidades):
                encabezado, enc_secc = "" if b.ficha and palabras(b.texto) < 3 else re.sub(r"\s+", " ", b.texto), b.seccion
                continue
            b.clase = "estimulo" if sigue_item else ("actividad" if pal or img else "vacio")
            if pal < 4 and not img:
                continue
        elif b.clase in ("contenido", "actividad") and not b.numero:
            if RE_GENERAL.search(b.texto) and pal <= 70 and not img and "?" not in b.texto and (sigue_item or not any(x.clase == "item" for x in res)):
                b.clase = "instruccion"
            elif (sigue_item or pal >= 60 and k + 2 < len(bs) and bs[k + 2].clase == "item") and (RE_RANGO.search(b.texto) or RE_ESTIM.match(b.texto) or pal >= 60):
                b.clase = "estimulo"
            elif sigue_item and pal <= 45 and not img and RE_CONSIGNA.match(b.texto):
                encabezado, enc_secc = re.sub(r"\s+", " ", b.texto), b.seccion
                continue
            elif b.clase == "contenido" and pal < 5 and not img:
                continue
        elif b.clase == "estimulo" and not sigue_item:
            b.clase = "actividad" if RE_CONSIGNA.match(b.texto) else "contenido"
        if b.clase in ("item", "actividad") and enc_secc == b.seccion:
            b.instruccion = encabezado
        res.append(b)
    for k, b in enumerate(res):
        if b.clase != "item":
            continue
        ult = _ultima_alt(b)
        sig = res[k + 1] if k + 1 < len(res) else None
        # "10. A partir de la información responde las preguntas 10 y 11" es un estímulo numerado.
        if not ult and sig is not None and sig.clase == "item" and RE_RANGO.search(b.texto):
            b.clase, b.numero = "estimulo", None
        # Tabla con varios ejercicios en sus celdas: se conserva entera.
        elif any(u.tabla and u.fila is None and sum(bool(RE_PREG.match(c.strip())) for c in re.split(r"\s\|\s|\n", u.texto)) >= 2 for u in b.unidades):
            b.clase = "actividad"
        # Definiciones numeradas, sin nada que responder.
        elif not ult and not b.unidades[0].extra.get("preg") and not b.instruccion and "?" not in b.texto and "__" not in b.texto and palabras(b.texto) >= 12 and not b.letra \
                and not RE_CONSIGNA.search(RE_PREG.sub("", b.texto, 1)) and not any(u.imagenes or u.tabla for u in b.unidades):
            b.clase = "contenido"
    # Preguntas numeradas que en realidad son indicaciones ("1. Lee atentamente")
    vistos = False
    for b in res:
        if b.clase == "item" and not vistos and not b.unidades[0].extra.get("preg") and RE_GENERAL.search(b.texto) and "?" not in b.texto and palabras(b.texto) < 40:
            b.clase = "instruccion"
        elif b.clase == "item":
            vistos = True
    # Cada pregunta queda unida al estímulo del que depende.
    est, rango = None, None
    for k, b in enumerate(res):
        if b.clase == "estimulo":
            m = RE_RANGO.search(b.texto)
            est, rango = k, (int(m[1]), int(m[2])) if m else None
            b.rango = rango
            quedan = 1
            if rango:
                quedan = max(1, rango[1] - rango[0] + 1)
            elif palabras(b.texto) >= (45 if lectura else 150) or RE_VARIAS.search(b.texto):
                quedan = 99
                b.alertas.add("alcance_estimulo")   # el documento no dice a qué preguntas corresponde
        elif b.clase == "item" and est is not None:
            e = res[est]
            if e.seccion != b.seccion or (e.prueba != b.prueba and res[k - 1] is not e) or quedan < 1:
                est = None
            else:
                b.estimulos.append(est)
                quedan -= 1
        elif b.clase in ("actividad", "contenido") or b.clase == "solucion" and not rango:
            est = None
    # Los espacios vacíos del final sobran, salvo que sostengan una imagen flotante.
    for b in res:
        flota = any(True for u in b.unidades for _ in u.nodo.iter("{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}anchor"))
        vac = 0
        for u in reversed(b.unidades):
            if not u.vacia:
                break
            vac += 1
        sobra = max(0, vac - 12) if flota else vac
        if sobra:
            del b.unidades[len(b.unidades) - sobra:]
    for b in res:
        if b.clase == "solucion":                      # se guarda como contenido: trae la respuesta, no se clasifica ni va en guías
            b.clase = "contenido"
            b.alertas.add("respondida")
    return res
