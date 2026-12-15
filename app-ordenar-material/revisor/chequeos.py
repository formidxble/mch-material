"""Chequeos deterministas (sin IA) sobre el texto extraído.

Cada chequeo devuelve hallazgos con el mismo esquema que `auditoria-docentes.json`
(categoria, severidad, titulo, evidencia) + `regla` y `confianza` para poder
calibrar y filtrar. Las categorías que requieren comprensión del contenido
(error_disciplinar, oa_incoherente) se dejan para la revisión semántica.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import asdict, dataclass

from .metadatos import TIPOS_ESTUDIANTE, TIPOS_PEDAGOGICOS, catalogo, cursos_en, norm

VERSION_REGLAS = "2026.12.1"


@dataclass
class Hallazgo:
    categoria: str
    severidad: str  # critico | moderado
    titulo: str
    evidencia: str
    regla: str
    confianza: str = "alta"  # alta | media | baja

    def dict(self) -> dict:
        return asdict(self)


def _cita(s: str, n: int = 160) -> str:
    s = re.sub(r"\s+", " ", s).strip()
    return f"\"{s[:n]}{'…' if len(s) > n else ''}\""


# ===================================================================== OA ===

STOP = set(
    "a al ante bajo cabe con contra de del desde durante e el en entre hacia hasta la las le les lo los "
    "mediante o para por segun sin sobre su sus tras u un una unas unos y que se como etc otros otras "
    "entre ellos ellas este esta estos estas ese esa eso cual cuales mas muy tambien".split()
)


def _tokens(s: str) -> set[str]:
    out = set()
    for w in re.findall(r"[a-zñ]{3,}", norm(s)):
        if w in STOP:
            continue
        out.add(w[:6])  # "stemming" barato: primeras 6 letras
    return out


_INDICE_OA: list[tuple[str, str, str, set[str]]] | None = None


def indice_oa() -> list[tuple[str, str, str, set[str]]]:
    global _INDICE_OA
    if _INDICE_OA is None:
        _INDICE_OA = []
        for curso, asigs in catalogo()["catalogo"].items():
            for asig, oas in asigs.items():
                for num, e in oas.items():
                    _INDICE_OA.append((curso, asig, num, _tokens(e["desc"])))
    return _INDICE_OA


def similitud(decl: set[str], ofi: set[str]) -> float:
    """Proporción del texto declarado contenido en el oficial (tolera OA truncados)."""
    if not decl or not ofi:
        return 0.0
    inter = len(decl & ofi)
    return 0.7 * inter / len(decl) + 0.3 * inter / len(ofi | decl) * 2


_RE_OA = re.compile(
    r"(?<![A-Za-z])(?:O\.?\s?A\.?|Objetivo\s+de\s+Aprendizaje)\s*(?:N[°º.]?|n[°º]|#)?\s*[:°º.\-–]?\s*(\d{1,2})(?!\d)"
)
_RE_OBJ = re.compile(r"(?i)\b(objetivos?(?:\s+de\s+(?:aprendizaje|la\s+clase|la\s+evaluaci[oó]n|la\s+gu[ií]a))?|aprendizaje\s+esperado|meta)\s*(?:\(s\))?\s*[:\-–]")


_RE_CURSO_ANOT = re.compile(r"^\s*\(?\s*((?:[1-8]\s*(?:°|º|o|ro|do|er|ero|to|vo|mo|no)?\s*(?:a[ñn]o\s*)?(?:b[aá]sico|medio)s?))\s*\)?", re.I)


def extraer_oas(texto: str) -> list[dict]:
    """Lista de OA declarados: {num, texto, pos, curso_anotado}.

    Soporta 'OA 2: texto', '(OA 2) texto', 'texto (OA 2)' (redacción ANTES del código)
    y anotaciones de nivel como 'OA 3 (7° básico): texto'.
    """
    oas = []
    convencion_previa: bool | None = None
    ms = list(_RE_OA.finditer(texto))
    for i, m in enumerate(ms):
        num = str(int(m.group(1)))
        fin = ms[i + 1].start() if i + 1 < len(ms) else min(len(texto), m.end() + 400)
        if i + 1 < len(ms) and texto[fin - 1:fin] == "(":
            fin -= 1
        despues = texto[m.end():fin]
        despues = re.split(r"\n(?:Indicador|Instruc|Habilidad|Contenido|Nombre|Curso|Fecha|Puntaje|I\.|Ítem)|INDICADOR|Indicadores?:", despues)[0]
        curso_anot = ""
        if despues.startswith(")"):
            despues = despues[1:]
        ma = _RE_CURSO_ANOT.match(despues)
        if ma:
            c = cursos_en(ma.group(1))
            curso_anot = c[0] if c else ""
            despues = despues[ma.end():]
        cand = despues.strip(" :.-–)_\t\n")
        # Formato "texto (OA 2)": la redacción está antes del paréntesis.
        # La convención se decide una vez por documento con el primer "(OA n)".
        if m.start() > 0 and texto[m.start() - 1:m.start()] == "(" and texto[m.end():m.end() + 1] == ")":
            ini = ms[i - 1].end() + 1 if i > 0 else max(0, m.start() - 400)
            antes = texto[ini:m.start() - 1]
            antes = re.split(r"\n", antes)[-1]
            antes_l = re.sub(r"(?i)^.*?objetivos?(?:\s+de\s+aprendizaje)?\s*:", "", antes).strip(" _")
            valido = bool(antes_l) and not antes.rstrip().endswith(":") and len(_tokens(antes_l)) >= 3
            if convencion_previa is None:
                convencion_previa = valido
            if convencion_previa and valido:
                cand = antes_l
        cand = re.sub(r"\s+", " ", cand).strip(" :.-–)…_")[:400]
        oas.append({"num": num, "texto": cand, "pos": m.start(), "curso_anotado": curso_anot})
    return oas


def chequear_oa(texto: str, meta: dict, oas: list[dict]) -> list[Hallazgo]:
    h: list[Hallazgo] = []
    tipo = meta["tipo"]
    if tipo not in TIPOS_PEDAGOGICOS:
        return h
    tiene_obj = bool(_RE_OBJ.search(texto[:4000])) or bool(re.search(r"(?i)\bobjetivo", texto[:2500]))
    if not oas:
        if tiene_obj:
            h.append(Hallazgo("oa_ausente", "info", "Objetivo declarado sin código oficial de OA",
                              "Declara un objetivo pero no cita ningún código 'OA n' del programa MINEDUC.",
                              "oa_sin_codigo", "media"))
        elif tipo in ("Evaluación", "Diagnóstico", "Guía"):
            h.append(Hallazgo("oa_ausente", "moderado", f"{tipo} sin Objetivo de Aprendizaje declarado",
                              "No se encontró ningún 'OA n' ni sección 'Objetivo' en el documento.",
                              "oa_ausente", "alta"))
        else:
            h.append(Hallazgo("oa_ausente", "info", f"{tipo} sin Objetivo de Aprendizaje declarado",
                              "No se encontró ningún 'OA n' ni sección 'Objetivo'.", "oa_ausente_menor", "media"))
        return h

    solo_codigo = [o for o in oas if len(_tokens(o["texto"])) < 3]
    if solo_codigo and len(solo_codigo) == len(oas):
        h.append(Hallazgo("oa_ausente", "info", "OA citado solo como código, sin enunciado",
                          "Se cita " + ", ".join(f"OA {o['num']}" for o in solo_codigo[:5]) +
                          " sin la redacción oficial del objetivo.", "oa_solo_codigo", "media"))

    curso, asig = meta.get("curso"), meta.get("asignatura")
    cat = catalogo()["catalogo"]
    idx = indice_oa()
    vistos = set()
    anotados_otro = set()
    for o in oas:
        clave = (o["num"], o["texto"][:40], o.get("curso_anotado", ""))
        if clave in vistos:
            continue
        vistos.add(clave)
        ref = o.get("curso_anotado") or curso
        es_diag = (tipo == "Diagnóstico" or "unidad 0" in norm(meta.get("unidad", "")) or
                   bool(re.search(r"diagnost|nivelaci|unidad\s*0|repaso", norm(texto[:1200]))))
        if o.get("curso_anotado") and curso and o["curso_anotado"] != curso and o["curso_anotado"] not in anotados_otro:
            anotados_otro.add(o["curso_anotado"])
            h.append(Hallazgo("desfase_curso_asig", "info" if es_diag else "moderado",
                              f"Declara OA {o['num']} de {o['curso_anotado']} en material de {curso}",
                              f"OA {o['num']} ({o['curso_anotado']}): {_cita(o['texto'], 100)}",
                              "oa_anotado_otro_curso", "media"))
        oficiales = cat.get(ref, {}).get(asig)
        if not oficiales:
            continue
        decl = _tokens(o["texto"])
        maxoa = max(int(n) for n in oficiales)
        if o["num"] not in oficiales:
            if len(decl) >= 5:
                mejor_local = max(((similitud(decl, _tokens(e["desc"])), n) for n, e in oficiales.items()), default=(0, ""))
                if mejor_local[0] >= 0.6:
                    h.append(Hallazgo("oa_numero_erroneo", "critico",
                                      f"OA {o['num']} no existe en {asig} {ref}; el texto corresponde al OA {mejor_local[1]}",
                                      f"Declara OA {o['num']}: {_cita(o['texto'])}", "oa_inexistente_texto", "alta"))
                    continue
                mejor = max(((similitud(decl, t), c, a, n) for c, a, n, t in idx), default=(0, "", "", ""))
                if mejor[0] >= 0.65:
                    h.append(Hallazgo("desfase_curso_asig", "info" if es_diag else "critico",
                                      f"OA {o['num']} declarado corresponde a OA {mejor[3]} de {mejor[2]} {mejor[1]}",
                                      f"Declara OA {o['num']}: {_cita(o['texto'])} (no existe en {asig} {ref})",
                                      "oa_otro_curso", "alta"))
                    continue
            if int(o["num"]) > maxoa:
                h.append(Hallazgo("oa_numero_erroneo", "moderado",
                                  f"OA {o['num']} no existe en el programa de {asig} {ref} (llega hasta OA {maxoa})",
                                  f"Cita OA {o['num']}" + (f": {_cita(o['texto'])}" if decl else ""),
                                  "oa_fuera_de_rango", "media"))
            else:
                h.append(Hallazgo("oa_numero_erroneo", "info",
                                  f"OA {o['num']} no figura en las unidades del programa de {asig} {ref}",
                                  f"Cita OA {o['num']}" + (f": {_cita(o['texto'], 100)}" if decl else ""),
                                  "oa_no_en_catalogo", "baja"))
            continue
        if len(decl) < 5:
            continue
        s_propio = similitud(decl, _tokens(oficiales[o["num"]]["desc"]))
        if s_propio >= 0.5:
            continue
        mejor_local = max(((similitud(decl, _tokens(e["desc"])), n) for n, e in oficiales.items()), default=(0, ""))
        if mejor_local[0] >= 0.65 and mejor_local[1] != o["num"] and mejor_local[0] - s_propio >= 0.25:
            h.append(Hallazgo("oa_numero_erroneo", "critico",
                              f"Asigna al OA {o['num']} la redacción del OA {mejor_local[1]}",
                              f"Declara OA {o['num']}: {_cita(o['texto'])}", "oa_numero_cruzado", "alta"))
            continue
        mejor = max(((similitud(decl, t), c, a, n) for c, a, n, t in idx), default=(0, "", "", ""))
        if mejor[0] >= 0.75 and (mejor[1], mejor[2]) != (ref, asig) and mejor[0] - s_propio >= 0.3:
            h.append(Hallazgo("desfase_curso_asig", "info" if es_diag else "critico",
                              f"Enunciado del OA {o['num']} corresponde a OA {mejor[3]} de {mejor[2]} {mejor[1]}",
                              f"Declara OA {o['num']}: {_cita(o['texto'])}", "oa_otro_curso", "alta"))
        elif s_propio < 0.3 and len(decl) >= 7:
            h.append(Hallazgo("oa_numero_erroneo", "info",
                              f"Redacción del OA {o['num']} difiere de la oficial de {asig} {ref}",
                              f"Declara: {_cita(o['texto'], 120)} · Oficial: {_cita(oficiales[o['num']]['desc'], 120)}",
                              "oa_redaccion_distinta", "baja"))
    return h


# ======================================================= curso/asignatura ===

def chequear_curso_asig(texto: str, meta: dict) -> list[Hallazgo]:
    h: list[Hallazgo] = []
    cab = "\n".join(texto.split("\n")[:25])
    lineas_curso = [l for l in cab.split("\n") if re.search(r"(?i)\b(curso|nivel)\b", l)]
    cursos_cab = cursos_en("\n".join(lineas_curso)) if lineas_curso else []
    curso = meta.get("curso")
    if curso and curso != "Transversal" and meta.get("fuente_curso") == "carpeta" and cursos_cab and curso not in cursos_cab:
        h.append(Hallazgo("desfase_curso_asig", "critico",
                          f"Encabezado indica {', '.join(cursos_cab)} pero el material está en {curso}",
                          _cita(lineas_curso[0]), "curso_encabezado_vs_carpeta", "alta"))
    elif len(set(cursos_cab)) > 1:
        h.append(Hallazgo("plantilla_copypaste", "moderado",
                          f"Encabezado menciona cursos distintos ({', '.join(cursos_cab)})",
                          " / ".join(_cita(l, 80) for l in lineas_curso[:2]), "curso_contradictorio", "media"))
    asig = meta.get("asignatura")
    ae = meta.get("asig_encabezado") or []
    equivalentes = {
        "Lenguaje y Comunicación": {"Lengua y Literatura"},
        "Lengua y Literatura": {"Lenguaje y Comunicación"},
        "Ciencias Naturales": {"Biología", "Química", "Física"},
        "Biología": {"Ciencias Naturales"}, "Química": {"Ciencias Naturales"}, "Física": {"Ciencias Naturales"},
    }
    if asig and meta.get("fuente_asig") == "carpeta" and ae and asig not in ae and not (set(ae) & equivalentes.get(asig, set())):
        h.append(Hallazgo("desfase_curso_asig", "critico" if len(ae) == 1 else "moderado",
                          f"Encabezado indica asignatura {ae[0]} pero el material está en {asig}",
                          "Línea 'Asignatura' del encabezado no coincide con la carpeta.",
                          "asig_encabezado_vs_carpeta", "media"))
    # Rótulo de Lenguaje según nivel (Lenguaje y Comunicación 1°-6°, Lengua y Literatura 7°-2°M)
    if curso and ae:
        n = int(curso[0]) if curso[0].isdigit() else 0
        medio = "Medio" in curso
        if "Lenguaje y Comunicación" in ae and (medio or n >= 7) and asig in ("Lengua y Literatura", "", None):
            h.append(Hallazgo("desfase_curso_asig", "moderado",
                              f"Rótulo 'Lenguaje y Comunicación' en {curso} (corresponde 'Lengua y Literatura')",
                              "La asignatura cambió de nombre desde 7° Básico.", "rotulo_lenguaje", "media"))
    return h


# ================================================================ puntaje ===

_NUM = r"(\d{1,3}(?:[.,]\d)?)"
_RE_TOTAL = re.compile(
    r"(?i)\b(?:puntaje|pje\.?|ptje\.?|ptj\.?|puntos?)\s*(?:total|ideal|m[aá]ximo|real)\b\s*(?:de\s+la\s+(?:prueba|evaluaci[oó]n))?\s*[:=]?\s*(?:\|\s*)?" + _NUM + r"?"
)
_RE_EXIG = re.compile(r"(?i)exigencia\s*(?:de|del)?\s*[:=]?\s*(?:\|\s*)?(\d{2})\s*%|(\d{2})\s*%\s*(?:de\s+)?exigencia")
_RE_APROB = re.compile(r"(?i)(?:puntaje|pje\.?|ptje\.?)?\s*(?:de\s+)?(?:aprobaci[oó]n|nota\s*4[.,]0)\s*[:=]?\s*(?:\|\s*)?" + _NUM + r"?")
_RE_PTS = re.compile(r"(?i)(\d{1,3})\s*(?:pts?|ptos?|puntos?|ptje|pje)\b\.?(\s*(?:c/u|cada\s+un[ao]|por\s+(?:pregunta|respuesta|alternativa|ítem|item)))?")
_RE_ITEM = re.compile(r"^(?:(?:[ÍI]tem|ITEM|Item|Parte|PARTE|Secci[oó]n)\s*(?:N[°º]\s*)?([IVX]{1,5}|\d{1,2})\b|([IVX]{1,5})\s*[\.\)\-–:]\s+\S)")
_RE_PREG = re.compile(r"^(\d{1,2})\s*[\.\)\-–]\s*\S")

ROM = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8, "IX": 9, "X": 10,
       "XI": 11, "XII": 12, "XIII": 13, "XIV": 14, "XV": 15}


def _num(s: str | None) -> float | None:
    if not s:
        return None
    try:
        return float(s.replace(",", "."))
    except ValueError:
        return None


def estructura_items(lineas: list[str]) -> list[dict]:
    """Detecta ítems (I., II., Ítem 3…) con sus puntajes y preguntas numeradas."""
    items: list[dict] = []
    for i, l in enumerate(lineas):
        m = _RE_ITEM.match(l)
        if m and len(l) < 400:
            et = m.group(1) or m.group(2)
            n = ROM.get(et.upper(), None) if not et.isdigit() else int(et)
            if n is None:
                continue
            pts = None
            cu = False
            mp = _RE_PTS.search(l)
            if mp:
                pts = int(mp.group(1))
                cu = bool(mp.group(2))
            items.append({"etiqueta": et, "n": n, "linea": i, "texto": l, "pts": pts, "c_u": cu, "preguntas": 0})
            continue
        if items and _RE_PREG.match(l):
            items[-1]["preguntas"] += 1
    return items


def chequear_puntaje(texto: str, lineas: list[str], meta: dict, items: list[dict]) -> list[Hallazgo]:
    h: list[Hallazgo] = []
    tipo = meta["tipo"]
    if tipo not in ("Evaluación", "Diagnóstico", "Rúbrica", "Taller/Actividad"):
        return h
    total = None
    total_txt = ""
    blanco = False
    totales = []
    for l in lineas[:60] + lineas[-15:]:
        for m in _RE_TOTAL.finditer(l):
            v = _num(m.group(1))
            if v is not None and 3 <= v <= 400:
                totales.append((v, l))
            elif v is None and re.search(r"(?i)ideal|total", m.group(0)) and re.search(r"_{2,}|:\s*$|:\s*\|?\s*$", l[m.end():m.end() + 8] or ":"):
                blanco = True
    if totales:
        total, total_txt = totales[0]
        distintos = sorted({t for t, _ in totales})
        if len(distintos) > 1:
            h.append(Hallazgo("puntaje_inconsistente", "critico",
                              f"Puntaje total declarado de forma contradictoria ({' vs '.join(str(int(x)) for x in distintos)})",
                              " / ".join(_cita(l, 70) for _, l in totales[:3]), "total_contradictorio", "media"))
    exig = None
    m = _RE_EXIG.search(texto[:5000])
    if m:
        exig = int(m.group(1) or m.group(2))
    aprob = None
    for l in lineas[:60]:
        ma = _RE_APROB.search(l)
        if ma and re.search(r"(?i)aprobaci", l):
            aprob = _num(ma.group(1))
            if aprob is not None:
                break
    if total and exig and aprob and 30 <= exig <= 80:
        esperado = total * exig / 100
        if abs(aprob - esperado) > 1.01:
            h.append(Hallazgo("puntaje_inconsistente", "critico",
                              f"Puntaje de aprobación ({aprob:g}) no corresponde al {exig}% de {total:g} puntos",
                              f"El {exig}% de {total:g} es {esperado:.1f}. Línea: {_cita(total_txt, 90)}",
                              "aprobacion_vs_exigencia", "alta"))

    # Suma de ítems
    if items and total:
        # Considerar solo la primera secuencia de ítems (Fila A) si se repite
        seq, vistos = [], set()
        for it in items:
            if it["n"] in vistos:
                break
            vistos.add(it["n"])
            seq.append(it)
        con_pts = [it for it in seq if it["pts"] is not None]
        if len(seq) >= 2 and len(con_pts) == len(seq):
            suma = 0
            calc = True
            for it in seq:
                if it["c_u"]:
                    if it["preguntas"] == 0:
                        calc = False
                        break
                    suma += it["pts"] * it["preguntas"]
                else:
                    suma += it["pts"]
            if calc and abs(suma - total) > 0.5:
                h.append(Hallazgo("puntaje_inconsistente", "critico",
                                  f"Suma de ítems ({suma:g} pts) no coincide con el puntaje total declarado ({total:g})",
                                  "; ".join(f"Ítem {it['etiqueta']}: {it['pts']}{' c/u ×' + str(it['preguntas']) if it['c_u'] else ''}" for it in seq),
                                  "suma_items", "media" if any(it["c_u"] for it in seq) else "alta"))
        elif len(seq) >= 2 and 0 < len(con_pts) < len(seq) and tipo in ("Evaluación", "Diagnóstico"):
            sin = []
            for k, it in enumerate(seq):
                if it["pts"] is not None:
                    continue
                ini_l = it["linea"] + 1
                fin_l = seq[k + 1]["linea"] if k + 1 < len(seq) else len(lineas)
                cuerpo = "\n".join(lineas[ini_l:fin_l])
                if not _RE_PTS.search(cuerpo):
                    sin.append(it["etiqueta"])
            if sin:
                h.append(Hallazgo("puntaje_inconsistente", "info",
                                  f"Ítems sin puntaje explícito ({', '.join(sin[:6])})",
                                  f"{len(con_pts)} de {len(seq)} ítems declaran puntaje en su encabezado.", "items_sin_puntaje", "media"))

    # Rúbricas: niveles (4)(3)(2)(1) × criterios vs total
    nivel_re = re.compile(r"\((\d)\s*(?:pts?|puntos?)?\)")
    for i, l in enumerate(lineas):
        if l.count("|") >= 2 and len(nivel_re.findall(l)) >= 3:
            niveles = [int(x) for x in nivel_re.findall(l)]
            criterios = 0
            for l2 in lineas[i + 1:i + 60]:
                if l2.count("|") >= 2 and not re.search(r"(?i)\btotal\b", l2[:30]):
                    criterios += 1
                elif criterios:
                    break
            maxn = max(niveles)
            if total and criterios >= 2 and abs(criterios * maxn - total) > 0.5 and tipo == "Rúbrica":
                h.append(Hallazgo("puntaje_inconsistente", "info",
                                  f"Puntaje total ({total:g}) difiere de {criterios} filas × {maxn} pts = {criterios * maxn}",
                                  _cita(l, 120), "rubrica_total", "baja"))
            break

    if not total and tipo in ("Evaluación", "Diagnóstico", "Rúbrica"):
        es_formativa = bool(re.search(r"formativ|repaso|preparaci|indicacion", norm(texto[:1200])))
        if blanco and not es_formativa:
            h.append(Hallazgo("puntaje_inconsistente", "moderado", "Puntaje ideal/total dejado en blanco",
                              "El encabezado tiene el campo de puntaje total sin completar.", "total_en_blanco", "media"))
        elif not re.search(r"(?i)\b(pts?|ptos?|puntos?|puntaje)\b", texto) and not es_formativa:
            h.append(Hallazgo("puntaje_inconsistente", "info", "Instrumento evaluativo sin puntajes",
                              "No se encontró puntaje total ni por ítem.", "sin_puntajes", "baja"))
    return h


# ============================================================= estructura ===

def chequear_estructura(lineas: list[str], meta: dict, items: list[dict], estado: str) -> list[Hallazgo]:
    h: list[Hallazgo] = []
    if estado in ("escaneado", "vacio"):
        h.append(Hallazgo("estructura_rota", "moderado",
                          "Documento sin texto legible (escaneado o solo imágenes)",
                          "No se puede revisar automáticamente; requiere revisión visual u OCR.", "sin_texto", "alta"))
        return h

    # Secuencia de ítems romanos
    if len(items) >= 2:
        problemas = []
        prev = None
        for it in items:
            n = it["n"]
            if prev is None:
                if n != 1:
                    problemas.append(f"comienza en {it['etiqueta']}")
            elif n == 1:
                pass  # reinicio (p.ej. Fila B)
            elif n == prev:
                problemas.append(f"'{it['etiqueta']}' repetido")
            elif n > prev + 1:
                problemas.append(f"salta de {prev} a {n}")
            elif n < prev:
                problemas.append(f"retrocede de {prev} a {n}")
            prev = n
        if problemas:
            h.append(Hallazgo("estructura_rota", "moderado", "Numeración de ítems rota",
                              f"Secuencia de ítems {[it['etiqueta'] for it in items][:12]}: " + "; ".join(problemas[:4]),
                              "items_secuencia", "media"))

    # Preguntas numeradas y alternativas
    saltos, alts_rotas = [], []
    prev_n = None
    total_pregs = 0
    letras: list[tuple[str, str]] = []

    def cerrar_alternativas():
        if len(letras) >= 2:
            ls = [x for x, _ in letras]
            esperado = [chr(97 + i) for i in range(len(ls))]
            if ls != esperado:
                if ls[0] != "a" and ls == [chr(ord(ls[0]) + i) for i in range(len(ls))]:
                    alts_rotas.append(f"alternativas comienzan en '{ls[0]})' ({_cita(letras[0][1], 50)})")
                elif len(set(ls)) < len(ls):
                    alts_rotas.append(f"letra repetida en {ls} ({_cita(letras[0][1], 50)})")
                elif sorted(ls) == ls:
                    alts_rotas.append(f"falta(n) letra(s) en {ls} ({_cita(letras[0][1], 50)})")
        letras.clear()

    for l in lineas:
        mp = _RE_PREG.match(l)
        if mp:
            cerrar_alternativas()
            n = int(mp.group(1))
            total_pregs += 1
            if prev_n is not None and n > prev_n + 1 and n - prev_n <= 4:
                saltos.append(f"{prev_n}→{n}")
            elif prev_n is not None and n == prev_n and n > 1:
                saltos.append(f"{n} repetido")
            prev_n = n
            continue
        ma = re.match(r"^([a-hA-H])\s*[\)\.]\s*\S", l)
        if ma and len(l) < 300:
            ch = ma.group(1).lower()
            # Si reaparece 'a)' tras un bloque completo ('a','b'...), es otra pregunta sin número
            if ch == "a" and len(letras) >= 2 and letras[0][0] == "a":
                cerrar_alternativas()
            letras.append((ch, l))
            continue
        if _RE_ITEM.match(l):
            cerrar_alternativas()
            prev_n = None
        elif letras and (l.endswith("?") or l.endswith(":")):
            cerrar_alternativas()
    cerrar_alternativas()
    if saltos and meta["tipo"] in ("Evaluación", "Diagnóstico") and total_pregs >= 4:
        h.append(Hallazgo("estructura_rota", "moderado", "Numeración de preguntas con saltos o repeticiones",
                          "Secuencias: " + ", ".join(saltos[:6]), "preguntas_secuencia", "media"))
    if alts_rotas:
        h.append(Hallazgo("estructura_rota", "moderado", "Alternativas mal rotuladas",
                          "; ".join(alts_rotas[:3]), "alternativas", "media"))

    texto = "\n".join(lineas)
    # Restos de Markdown / IA sin renderizar
    md = re.findall(r"\*\*[^*\n]{2,80}\*\*|^#{2,4}\s+\S.*$", texto, re.M)
    if len(md) >= 2:
        h.append(Hallazgo("estructura_rota", "moderado", "Código Markdown sin renderizar ('**…**', '###')",
                          ", ".join(_cita(x, 40) for x in md[:3]), "markdown", "alta"))
    # Marcadores de plantilla sin completar
    ph = re.findall(r"(?i)\[(?:insertar|completar|nombre|texto|imagen|aqu[ií])[^\]]{0,40}\]|lorem ipsum|\bX{3,}\b|\(insertar[^)]*\)", texto)
    if ph:
        h.append(Hallazgo("estructura_rota", "moderado", "Marcadores de plantilla sin completar",
                          ", ".join(_cita(x, 40) for x in ph[:3]), "placeholders", "alta"))
    fecha_rota = re.findall(r"(?i)fecha\s*:?\s*\|?\s*(/\s*\d{1,2}\s*/\s*\d{2,4})", texto[:3000])
    if fecha_rota:
        h.append(Hallazgo("estructura_rota", "moderado", "Fecha incompleta en el encabezado",
                          _cita("FECHA: " + fecha_rota[0]), "fecha_incompleta", "alta"))
    # Párrafos duplicados consecutivos (excluyendo líneas separadoras o de completación)
    dups = [a for a, b in zip(lineas, lineas[1:])
            if a == b and len(a) > 40 and len(re.findall(r"[A-Za-zÁÉÍÓÚÑáéíóúñ]{3,}", a)) >= 5]
    if dups:
        h.append(Hallazgo("estructura_rota", "moderado", "Párrafo repetido consecutivamente",
                          _cita(dups[0], 100), "parrafo_duplicado", "alta"))
    # Campos de identificación del estudiante
    if meta["tipo"] in TIPOS_ESTUDIANTE:
        cab = norm("\n".join(lineas[:40]))
        if not re.search(r"\bnombres?\b|\bestudiante\b|\balumn[oa]\b|\bname\b", cab):
            sev = "moderado" if meta["tipo"] in ("Evaluación", "Diagnóstico") else "info"
            h.append(Hallazgo("estructura_rota", sev, "Sin campos de identificación del estudiante",
                              "No se encontró 'Nombre' / 'Estudiante' en el encabezado.", "sin_identificacion", "media"))
        if meta["tipo"] in ("Evaluación", "Diagnóstico") and not re.search(r"(?i)instrucci|indicaci|directions|instructions", texto):
            h.append(Hallazgo("estructura_rota", "info", "Evaluación sin instrucciones generales",
                              "No se encontró una sección de instrucciones.", "sin_instrucciones", "baja"))
    return h


# ===================================================== plantilla / copiar ===

_IA = [
    r"¡?claro!? aqu[ií] tienes", r"aqu[ií] tienes (?:una|un|la|el)", r"aqu[ií] te dejo", r"espero que (?:esto|te sea|les sea)",
    r"si (?:quieres|deseas|lo deseas),? (?:puedo|te puedo)", r"¿(?:quieres|te gustar[ií]a) que", r"\bchat ?gpt\b",
    r"como (?:modelo|asistente) de (?:lenguaje|ia)", r"puedo ayudarte", r"simplifica m[aá]s (?:el|la) objetivo",
    r"\(t[uú] debes", r"versi[oó]n (?:mejorada|adaptada) (?:de|del)", r"¿necesitas que",
]
_EMOJI = re.compile("[\U0001F300-\U0001FAFF\u2705\u2714\u274C\u2B50\u2728\U0001F4CC]")
_RE_LINEA_META = re.compile(r"(?i)\b(fecha|a[ñn]o|colegio|escuela|evaluaci[oó]n|prueba|gu[ií]a|diagn[oó]stic|semestre|unidad|curso|nivel|r[uú]brica|control|taller)\b")


def chequear_plantilla(texto: str, lineas: list[str], meta: dict, nombre: str) -> list[Hallazgo]:
    h: list[Hallazgo] = []
    t = texto
    ia = []
    for p in _IA:
        m = re.search(p, t, re.I)
        if m:
            ini = max(0, m.start() - 20)
            ia.append(t[ini:m.end() + 60])
    if ia:
        h.append(Hallazgo("plantilla_copypaste", "critico", "Texto conversacional de IA pegado en el documento",
                          ", ".join(_cita(x, 90) for x in ia[:2]), "residuo_ia", "alta"))
    emojis = _EMOJI.findall(t)
    if len(emojis) >= 3 and meta["tipo"] in ("Evaluación", "Diagnóstico"):
        h.append(Hallazgo("plantilla_copypaste", "moderado", "Emojis en instrumento evaluativo (posible pauta de IA)",
                          f"{len(emojis)} emojis, p.ej. {' '.join(emojis[:5])}", "emojis", "media"))
    # Año desactualizado (solo en líneas de metadatos del encabezado, no en citas históricas/estudios)
    anio = meta.get("anio") or 0
    if anio:
        for l in lineas[:25]:
            if len(l) > 140 or not _RE_LINEA_META.search(l):
                continue
            l_sin_url = re.sub(r"https?://\S+", "", l)
            viejos = sorted({int(y) for y in re.findall(r"\b(20[12]\d)\b", l_sin_url) if 2018 <= int(y) < anio})
            if viejos:
                h.append(Hallazgo("plantilla_copypaste", "moderado",
                                  f"Año desactualizado ({viejos[-1]}) en material {anio}",
                                  _cita(l, 100), "anio_desactualizado", "alta"))
                break
    if re.search(r"(?i)priorizaci[oó]n curricular", t) and anio >= 2024:
        h.append(Hallazgo("plantilla_copypaste", "moderado", "Referencia a la Priorización Curricular (pandemia) obsoleta",
                          "Menciona 'Priorización Curricular' en material " + str(anio), "priorizacion", "media"))
    # Número de evaluación/guía del nombre vs título
    mn = re.search(r"(?i)(evaluaci[oó]n|prueba|gu[ií]a|control)\s*(?:n[°º.]?\s*|#\s*)?(\d{1,2})\b", nombre)
    if mn:
        clave, numf = norm(mn.group(1))[:4], mn.group(2)
        for l in lineas[:20]:
            ml = re.search(r"(?i)(evaluaci[oó]n|prueba|gu[ií]a|control)\s*(?:n[°º.]?\s*|#\s*)?(\d{1,2})\b", l)
            if ml and norm(ml.group(1))[:4] == clave and ml.group(2) != numf and not re.search(r"(?i)\bOA\b", l[:ml.start()]):
                h.append(Hallazgo("plantilla_copypaste", "moderado",
                                  f"Título dice '{ml.group(0)}' pero el archivo es '{mn.group(0)}'",
                                  _cita(l, 100), "numero_titulo", "alta"))
                break
    # Pauta/solucionario incrustado en material del estudiante
    if meta["tipo"] in ("Evaluación", "Diagnóstico"):
        mitad = len(t) // 3
        m = re.search(r"(?i)\b(pauta de correcci[oó]n|solucionario|clave de respuestas|hoja de respuestas del docente)\b", t[mitad:])
        if m:
            h.append(Hallazgo("plantilla_copypaste", "critico", "Pauta o solucionario incluido en el archivo del estudiante",
                              _cita(t[mitad + m.start():mitad + m.start() + 120]), "pauta_incrustada", "alta"))
    if re.search(r"(?i)todos los derechos reservados|©\s*\d{4}|copyright", t):
        h.append(Hallazgo("plantilla_copypaste", "info", "Crédito de derechos de autor copiado desde otra fuente",
                          "Contiene '©' / 'Todos los derechos reservados'.", "copyright", "baja"))
    return h


# ============================================================= ortografía ===

SIN_TILDE = {
    "tambien": "también", "despues": "después", "ademas": "además", "segun": "según", "pagina": "página",
    "paginas": "páginas", "linea": "línea", "lineas": "líneas", "item": "ítem", "items": "ítems",
    "matematica": "matemática", "matematicas": "matemáticas", "biologia": "biología", "quimica": "química",
    "geografia": "geografía", "musica": "música", "tecnologia": "tecnología", "ultimo": "último", "ultima": "última",
    "facil": "fácil", "dificil": "difícil", "rapido": "rápido", "codigo": "código", "circulo": "círculo",
    "triangulo": "triángulo", "angulo": "ángulo", "angulos": "ángulos", "rectangulo": "rectángulo", "numeros": "números",
    "pais": "país", "arbol": "árbol", "lapiz": "lápiz", "analisis": "análisis", "sintesis": "síntesis",
    "hipotesis": "hipótesis", "parentesis": "paréntesis", "caracteristicas": "características",
    "caracteristica": "característica", "energia": "energía", "economia": "economía", "poesia": "poesía",
    "teoria": "teoría", "categoria": "categoría", "dia": "día", "dias": "días", "aqui": "aquí", "alli": "allí",
    "basico": "básico", "basicos": "básicos", "basica": "básica", "grafico": "gráfico", "graficos": "gráficos",
    "septimo": "séptimo", "sabado": "sábado", "miercoles": "miércoles", "exito": "éxito", "util": "útil",
    "utiles": "útiles", "heroe": "héroe", "jardin": "jardín", "raton": "ratón", "camion": "camión",
    "corazon": "corazón", "razon": "razón", "balon": "balón", "leon": "león", "algun": "algún", "ningun": "ningún",
    "comun": "común", "parrafo": "párrafo", "parrafos": "párrafos", "silaba": "sílaba", "silabas": "sílabas",
    "unico": "único", "unica": "única", "telefono": "teléfono", "pelicula": "película", "musculo": "músculo",
    "musculos": "músculos", "organo": "órgano", "organos": "órganos", "oxigeno": "oxígeno", "celula": "célula",
    "celulas": "células", "atomo": "átomo", "atomos": "átomos", "molecula": "molécula", "moleculas": "moléculas",
    "fotosintesis": "fotosíntesis", "instruccion": "instrucción", "puntuacion": "puntuación",
    "metodo": "método", "logico": "lógico", "periodico": "periódico", "electrica": "eléctrica", "electrico": "eléctrico",
    "simbolo": "símbolo", "simbolos": "símbolos", "maximo": "máximo", "minimo": "mínimo",
    "geometricas": "geométricas", "geometricos": "geométricos", "geometrica": "geométrica", "decimo": "décimo",
    "tecnica": "técnica", "tecnicas": "técnicas", "pajaro": "pájaro", "arboles": "árboles", "debil": "débil",
    "lapices": "lápices", "imagenes": "imágenes", "origenes": "orígenes", "volcan": "volcán",
    "examenes": "exámenes", "jovenes": "jóvenes", "heroes": "héroes", "oceano": "océano", "oceanos": "océanos",
    "paises": "países", "raiz": "raíz", "raices": "raíces", "mayuscula": "mayúscula", "minuscula": "minúscula",
    "evaluacion": "evaluación", "fraccion": "fracción", "division": "división", "multiplicacion": "multiplicación",
    "sustraccion": "sustracción", "adicion": "adición", "comprension": "comprensión", "expresion": "expresión",
    "redaccion": "redacción", "ortografia": "ortografía", "caligrafia": "caligrafía",
}

# Palabras válidas sin tilde (verbos conjugados, plurales o formas dobles que pyspellchecker confunde)
AMBIGUAS_TILDE = {
    "practica", "publica", "critica", "fabrica", "genera", "opera", "calcula", "integra", "indica", "solicita",
    "ultima", "continua", "termino", "titulo", "capitulo", "articulo", "numero", "modulo", "formula", "circulo",
    "estimulo", "vinculo", "deposito", "proposito", "habito", "limite", "credito", "animo", "dialogo", "catalogo",
    "valido", "liquido", "solido", "sabia", "hacia", "esta", "este", "como", "para", "sobre", "entre", "aves",
    "paso", "peso", "piso", "robo", "salto", "canto", "hablo", "llamo", "tomo", "llevo", "dejo", "marco",
    "diagnostico", "grafico", "tecnico", "publico", "practico", "critico", "basico", "clasico", "fisico",
    "ejercito", "transito", "domestico", "especifico", "identifico", "clasifico", "justifico", "significo",
    "verifico", "modifico", "amplifico", "simplifico", "multiplico", "explico", "aplico", "comunico", "dedico",
    "ubicacion", "relato", "contrato", "aparato", "formato", "retrato",
}

_IMP_TU = r"\b(lee|responde|marca|encierra|escribe|completa|observa|une|pinta|dibuja|explica|subraya|resuelve|identifica|recuerda|colorea)\b"
_IMP_UD = r"\b(lea|responda|marque|encierre|escriba|complete|observe|una con|pinte|dibuje|explique|subraye|resuelva|identifique|recuerde|coloree)\b"


def _es_ingles(texto: str) -> bool:
    w = re.findall(r"[a-z]+", texto.lower()[:6000])
    if not w:
        return False
    en = sum(1 for x in w if x in {"the", "and", "is", "are", "you", "of", "to", "what", "write", "read", "with", "your", "this"})
    return en / len(w) > 0.06


def chequear_ortografia(texto: str, meta: dict, diccionario=None) -> tuple[list[Hallazgo], list[str]]:
    h: list[Hallazgo] = []
    if meta.get("asignatura") == "Inglés" or _es_ingles(texto):
        return h, []
    sin_url = re.sub(r"https?://\S+|www\.\S+|\S+@\S+", " ", texto)
    palabras = re.findall(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñòàèìù]+", sin_url)
    errores = Counter()
    for p in palabras:
        lp = p.lower()
        if lp in SIN_TILDE and not p.isupper():
            errores[f"{p}→{SIN_TILDE[lp]}"] += 1
        elif re.fullmatch(r"[a-zñ]{3,}[cs]ion", lp) and lp not in ("vision", "version", "mision", "fusion", "lesion", "sesion") and not p.isupper():
            errores[f"{p}→{p[:-3]}ión"] += 1
        elif re.search(r"[òàèìù]", lp):
            errores[f"{p} (acento grave)"] += 1
    posibles: list[str] = []
    if diccionario is not None:
        desconocidas = Counter()
        for p in palabras:
            lp = p.lower()
            if len(lp) < 5 or p[0].isupper() or lp in SIN_TILDE or lp in AMBIGUAS_TILDE or re.search(r"[cs]ion$", lp):
                continue
            desconocidas[lp] += 1
        unk = diccionario.unknown(list(desconocidas))
        for w in unk:
            variantes = [w[:i] + {"a": "á", "e": "é", "i": "í", "o": "ó", "u": "ú"}[c] + w[i + 1:]
                         for i, c in enumerate(w) if c in "aeiou"]
            ok = [v for v in variantes if v in diccionario and diccionario[v] >= 500]
            if len(ok) == 1:
                errores[f"{w}→{ok[0]}"] += desconocidas[w]
            else:
                posibles.append(w)
    if errores:
        top = [k for k, _ in errores.most_common(10)]
        h.append(Hallazgo("ortografia_redaccion", "moderado",
                          f"Errores de acentuación ({sum(errores.values())} ocurrencias)",
                          ", ".join(top), "tildes", "alta"))
    # Mezcla tú / usted en consignas
    tl = norm(texto)
    tu = set(re.findall(_IMP_TU, tl))
    ud = set(re.findall(_IMP_UD, tl))
    if len(tu) >= 2 and len(ud) >= 2:
        h.append(Hallazgo("ortografia_redaccion", "moderado", "Mezcla de trato tú/usted en las instrucciones",
                          f"Tú: {', '.join(sorted(tu)[:4])} · Usted: {', '.join(sorted(ud)[:4])}", "tu_usted", "media"))
    rep = re.findall(r"\b(de|la|el|que|en|los|las|y|a|se|un|una|por|con)\s+\1\b", texto, re.I)
    if rep:
        h.append(Hallazgo("ortografia_redaccion", "moderado", "Palabras repetidas consecutivas",
                          ", ".join(f"'{r} {r}'" for r in rep[:5]), "palabra_repetida", "alta"))
    return h, posibles[:30]


# ================================================================ PII/NEE ===

_RE_RUT = re.compile(r"\b\d{1,2}\.?\d{3}\.?\d{3}\s?-\s?[\dkK]\b")
_RE_NEE = re.compile(r"(?i)\b(TEA|TDAH|TDA|trastorno del espectro autista|asperger|diagn[oó]stico\s+(?:de|m[eé]dico)|NEE[PT]?|PIE)\b")


def chequear_pii(texto: str) -> list[Hallazgo]:
    h = []
    ruts = _RE_RUT.findall(texto)
    if ruts:
        h.append(Hallazgo("pii_nee", "critico", f"Contiene {len(ruts)} RUT(s) de personas",
                          "RUT detectados (ocultos en el reporte). No debe estar en el banco compartido.", "rut", "alta"))
    nee = Counter(m.group(1).upper() for m in _RE_NEE.finditer(texto))
    if nee and (ruts or sum(nee.values()) >= 2):
        h.append(Hallazgo("pii_nee", "critico" if ruts else "info",
                          "Menciona necesidades educativas / diagnósticos",
                          "Términos: " + ", ".join(f"{k}×{v}" for k, v in nee.most_common(4)) +
                          ". Verificar que no identifique a estudiantes.", "nee", "media"))
    return h


# ================================================================ general ===

def severidad_doc(hallazgos: list[dict]) -> str:
    sev = {x["severidad"] for x in hallazgos}
    if "critico" in sev:
        return "critico"
    if "moderado" in sev:
        return "moderado"
    return "limpio"


def revisar(texto: str, meta: dict, nombre: str, estado: str, diccionario=None) -> dict:
    lineas = texto.split("\n") if texto else []
    oas = extraer_oas(texto)
    items = estructura_items(lineas)
    hall: list[Hallazgo] = []
    posibles: list[str] = []
    hall += chequear_estructura(lineas, meta, items, estado)
    if texto and estado == "ok":
        hall += chequear_oa(texto, meta, oas)
        hall += chequear_curso_asig(texto, meta)
        hall += chequear_puntaje(texto, lineas, meta, items)
        hall += chequear_plantilla(texto, lineas, meta, nombre)
        ho, posibles = chequear_ortografia(texto, meta, diccionario)
        hall += ho
        hall += chequear_pii(texto)
    hd = [x.dict() for x in hall]
    return {
        "hallazgos": hd,
        "severity": severidad_doc(hd),
        "oas_declarados": oas[:12],
        "items": [{k: v for k, v in it.items() if k != "linea"} for it in items[:20]],
        "posibles_errores_ortograficos": posibles,
    }
