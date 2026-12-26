"""Perfiles pedagógicos por categoría de material, marcos SIMCE/PAES, verificación automática y especificaciones."""
from __future__ import annotations

import json
import re
from collections import Counter
from functools import lru_cache

from nucleo.clasificar import SugeridorOA
from revisor import chequeos
from revisor.paquete import anonimizar, comprimir

from . import base

# 11 categorías pedagógicas sin romper el campo `tipo` (`tipo_recurso`) del catálogo público.
CATEGORIAS: dict[str, dict] = {
    "ensayo_simce": {
        "id": "ensayo_simce",
        "nombre": "Ensayo SIMCE",
        "tipo_defecto": "Evaluación",
        "separa": True,
        "es_estandarizada": True,
        "requiere_auditoria": True,
        "foco": "Alineación a estándares SIMCE, balance de ejes y niveles (Elemental/Adecuado/Sobre Adecuado), calidad de distractores y dependencia del estímulo.",
    },
    "ensayo_paes": {
        "id": "ensayo_paes",
        "nombre": "Ensayo PAES",
        "tipo_defecto": "Evaluación",
        "separa": True,
        "es_estandarizada": True,
        "requiere_auditoria": True,
        "foco": "Vigencia del temario PAES Regular (DEMRE), eliminación de formatos PSU/PDT obsoletos, opciones válidas (4 vs 5), habilidades y calidad psicométrica.",
    },
    "diagnostico": {
        "id": "diagnostico",
        "nombre": "Diagnóstico / DIA",
        "tipo_defecto": "Diagnóstico",
        "separa": True,
        "es_estandarizada": False,
        "requiere_auditoria": True,
        "foco": "Cobertura de prerrequisitos (admite OA de cursos anteriores), claridad de consignas y ausencia de pauta visible para el estudiante.",
    },
    "evaluacion_aula": {
        "id": "evaluacion_aula",
        "nombre": "Evaluación de aula",
        "tipo_defecto": "Evaluación",
        "separa": True,
        "es_estandarizada": False,
        "requiere_auditoria": True,
        "foco": "Coherencia entre OA/instrucciones/ítems, progresión de dificultad, consistencia de puntajes y ausencia de pauta o respuestas filtradas.",
    },
    "guia_aprendizaje": {
        "id": "guia_aprendizaje",
        "nombre": "Guía de aprendizaje",
        "tipo_defecto": "Guía",
        "separa": True,
        "es_estandarizada": False,
        "requiere_auditoria": True,
        "foco": "Exactitud conceptual de las explicaciones, presencia de ejemplos modelados, conexión entre teoría y actividades y progresión didáctica.",
    },
    "guia_ejercicios": {
        "id": "guia_ejercicios",
        "nombre": "Guía de ejercicios",
        "tipo_defecto": "Guía",
        "separa": True,
        "es_estandarizada": False,
        "requiere_auditoria": True,
        "foco": "Gradualidad de ejercicios (básico a desafiante), variedad de situaciones, precisión matemática/disciplinar y ausencia de repeticiones innecesarias.",
    },
    "autoaprendizaje": {
        "id": "autoaprendizaje",
        "nombre": "Material de autoaprendizaje",
        "tipo_defecto": "Guía",
        "separa": True,
        "es_estandarizada": False,
        "requiere_auditoria": True,
        "foco": "Autosuficiencia sin docente: meta clara, explicación paso a paso, ejemplos resueltos, solucionario/autoevaluación y ausencia de dinámicas presenciales.",
    },
    "guia_estudio": {
        "id": "guia_estudio",
        "nombre": "Guía de estudio / Lectura",
        "tipo_defecto": "Lectura",
        "separa": True,
        "es_estandarizada": False,
        "requiere_auditoria": True,
        "foco": "Exactitud disciplinar, estructura clara, adecuación léxica al curso y ausencia de errores conceptuales o citas rotas.",
    },
    "taller_proyecto": {
        "id": "taller_proyecto",
        "nombre": "Taller / Proyecto / Formativa",
        "tipo_defecto": "Taller/Actividad",
        "separa": True,
        "es_estandarizada": False,
        "requiere_auditoria": True,
        "foco": "Claridad de consignas y etapas, pertinencia de producto/ticket de salida y presencia de criterios de evaluación claros.",
    },
    "instrumento_correccion": {
        "id": "instrumento_correccion",
        "nombre": "Pauta / Rúbrica",
        "tipo_defecto": "Rúbrica",
        "separa": False,
        "es_estandarizada": False,
        "requiere_auditoria": True,
        "foco": "En rúbricas: descriptores graduados, criterios observables y coherencia de puntaje. En pautas: completitud de claves.",
    },
    "no_estudiantil": {
        "id": "no_estudiantil",
        "nombre": "Planificación / PPT / Gestión",
        "tipo_defecto": "Gestión/Transversal",
        "separa": False,
        "es_estandarizada": False,
        "requiere_auditoria": False,
        "foco": "Material docente o de gestión; no requiere auditoría de actividades estudiantiles.",
    },
}

CATALOGO_CATEGORIAS = [[k, v["nombre"]] for k, v in CATEGORIAS.items()]
ESTANDARIZADAS = {k for k, v in CATEGORIAS.items() if v["es_estandarizada"]}
CON_PAUTA_PERMITIDA = {"autoaprendizaje", "guia_ejercicios", "instrumento_correccion"}
CURSOS_SIMCE_OFICIALES = {"2° Básico", "4° Básico", "6° Básico", "8° Básico", "2° Medio"}

PAES_EJES: dict[str, dict[str, str]] = {
    "Competencia Lectora": {
        "PAES-CL-LIT": "Texto literario (narrativo, dramático o poético)",
        "PAES-CL-INF": "Texto informativo o expositivo",
        "PAES-CL-ARG": "Texto argumentativo y medios de comunicación",
        "PAES-CL-DIS": "Texto discontinuo o mixto (infografía, gráfico, tabla)",
    },
    "Matemática 1 (M1)": {
        "PAES-NUM": "Números",
        "PAES-ALG": "Álgebra y funciones",
        "PAES-GEO": "Geometría",
        "PAES-PROB": "Probabilidad y estadística",
    },
    "Matemática 2 (M2)": {
        "PAES-NUM": "Números",
        "PAES-ALG": "Álgebra y funciones",
        "PAES-GEO": "Geometría",
        "PAES-PROB": "Probabilidad y estadística",
    },
    "Ciencias": {
        "PAES-BIO": "Biología",
        "PAES-FIS": "Física",
        "PAES-QUI": "Química",
    },
    "Historia y Ciencias Sociales": {
        "PAES-HIST": "Historia: Mundo, América y Chile",
        "PAES-CIUD": "Formación ciudadana",
        "PAES-ECON": "Sistema económico",
    },
}

VEREDICTOS = ("apto", "ajustar", "rehacer")
ASPECTOS_AUDITORIA = {
    "alineacion_marco",
    "progresion_niveles",
    "cobertura_ejes",
    "calidad_distractores",
    "dependencia_estimulo",
    "vigencia_temario",
    "claridad_conceptual",
    "ejemplos_modelados",
    "gradualidad_ejercicios",
    "autosuficiencia",
    "retroalimentacion",
    "redaccion_consignas",
    "criterios_evaluacion",
    "error_disciplinar",
    "lenguaje_inclusivo",
}

RE_ENSAYO_ESCRITO = re.compile(
    r"ensayo\s+(?:literario|argumentativo|filos[oó]fico|cr[ií]tico|acad[eé]mico|hist[oó]rico|expositivo)|esbozo\s+de\s+ensayo|plantilla\s+.*ensayo",
    re.I,
)
RE_RUBRICA = re.compile(r"r[uú]brica|lista\s+de\s+cotejo|escala\s+de\s+apreciaci|pauta\s+de\s+evaluaci", re.I)
RE_PAUTA = re.compile(
    r"pauta(?:\s+de\s+(?:correcci|respuestas?|claves?))?|solucionario|\bclaves?\b|tabla\s+de\s+especificacion|hoja\s+de\s+respuestas",
    re.I,
)
RE_PAUTA_CAB = re.compile(
    r"(?im)^\W*(?:pauta\s+de\s+correcci[oó]n|solucionario|claves?\s+de\s+correcci[oó]n|tabla\s+de\s+especificaciones|hoja\s+de\s+respuestas?\s*(?:del\s+docente|$))",
)
RE_INFORME_SIMCE = re.compile(r"resultados?\s+simce|informe\s+simce|est[aá]ndares\s+de\s+aprendizaje|trayectorias?\s+simce", re.I)
RE_PAES = re.compile(
    r"\b(?:paes|demre|pdt|ptu|psu)\b|competencia\s+lectora|(?:ensayo|prueba|gu[ií]a|evaluaci[oó]n|test).{0,25}\bm[12]\b|\bm[12]\b.{0,25}(?:ensayo|paes|solucionario|prueba)",
    re.I,
)
RE_PREU = re.compile(r"\bpreu\b|pedro\s+de\s+valdivia|\bpdv\b|\bcpech\b|puntaje\s+nacional|filadd", re.I)
RE_DIAGNOSTICO = re.compile(r"diagn[oó]stic|unidad\s*0\b|\bdia\b.{0,25}(?:lectura|matem|evaluaci|diagn|cierre|monitoreo|intermedio)", re.I)
RE_AUTO = re.compile(r"autoaprend|aut[oó]nom|trabajo\s+en\s+casa|estudio\s+independiente", re.I)
RE_GUIA_APR = re.compile(r"gu[ií]a\s+(?:de\s+)?aprendizaje", re.I)
RE_GUIA_EJ = re.compile(r"gu[ií]a\s+(?:de\s+)?ejercic|ejercitaci[oó]n|gu[ií]a\s+pr[aá]ctica", re.I)
RE_GUIA_EST = re.compile(r"gu[ií]a\s+(?:de\s+)?(?:estudio|contenido|te[oó]ric|resumen|s[ií]ntesis)|\bapuntes?\b|\bresumen\b", re.I)
RE_TALLER = re.compile(
    r"taller|laboratorio|proyecto|ticket\s+de\s+salida|evaluaci[oó]n\s+formativa|maqueta|afiche|tr[ií]ptico|infograf|disertaci",
    re.I,
)
RE_EVAL_AULA = re.compile(r"prueba|evaluaci[oó]n|control\b|test\b|examen|remedial|recuperativ|sumativ", re.I)
RE_GUIA_GEN = re.compile(r"gu[ií]a|\bficha\b|cuadernillo|m[oó]dulo", re.I)

RE_SOLUCIONARIO = re.compile(r"(?i)\b(?:solucionario|autoevaluaci[oó]n|verifica\s+tus\s+respuestas|comprueba\s+tus\s+respuestas|respuestas?\s+correctas?|clave\s+de\s+respuestas|revisa\s+tus\s+respuestas)\b")
RE_EJEMPLO = re.compile(r"(?i)\b(?:ejemplo\s*(?:resuelto|\d|:)|paso\s+a\s+paso|observa\s+c[oó]mo|modelo\s+de\s+resoluci[oó]n|resuelto\s*:)\b")
RE_OBJETIVO = re.compile(r"(?i)\b(?:objetivo|meta\s+de\s+aprendizaje|prop[oó]sito|qu[eé]\s+aprender[eé]|aprendizaje\s+esperado|\bOA\s*\d)\b")
RE_AULA = re.compile(
    r"(?i)\b(?:pregunta\s+a\s+tu\s+profesor|entrega(?:r)?\s+al\s+docente|en\s+parejas|en\s+grupos\s+de|en\s+la\s+pizarra|levanta\s+la\s+mano|comenta\s+con\s+tu\s+curso)\b"
)
RE_CRITERIOS = re.compile(r"(?i)\b(?:r[uú]brica|criterios?\s+de\s+evaluaci[oó]n|indicadores?\s+de\s+logro|lista\s+de\s+cotejo|escala\s+de\s+apreciaci[oó]n|ticket\s+de\s+salida|puntaje)\b")
RE_PSU_CL = re.compile(r"(?i)\b(?:plan\s+de\s+redacci[oó]n|manejo\s+de\s+conectores|vocabulario\s+contextual)\b")
RE_PSU_M1 = re.compile(r"(?i)\b(?:n[uú]meros?\s+complejos?|unidad\s+imaginaria)\b")
RE_M2 = re.compile(r"(?i)\bm\s*2\b|matem[aá]tica\s+2|suficiencia\s+de\s+datos|\blogaritmos?\b|\bpermutaciones?\b|\bcombinatoria\b|\bvariaciones?\b")


@lru_cache(maxsize=1)
def marco_paes() -> dict:
    return json.loads((base.REPO / "bloques/marcos/paes.json").read_text("utf-8"))


def habilidades_paes(prueba: str) -> list[str]:
    info = marco_paes().get("pruebas", {}).get(prueba, {})
    return [h.lower() for h in info.get("habilidades", [])]


def codigos_paes(prueba: str) -> dict[str, str]:
    return dict(PAES_EJES.get(prueba, {}))


def opciones_paes(prueba: str) -> list[int]:
    info = marco_paes().get("pruebas", {}).get(prueba, {})
    return list(info.get("opciones", [4]))


def detectar_prueba_paes(origen: str, nombre: str, texto: str, asignatura: str = "") -> str:
    muestra = f"{origen} {nombre} {texto[:2500]}"
    asig = (asignatura or "").lower()
    if re.search(r"competencia\s+lectora|lengua|lenguaje", f"{asig} {nombre} {origen}", re.I):
        return "Competencia Lectora"
    if re.search(r"historia|ciudadan|sociales|econom", f"{asig} {nombre} {origen}", re.I):
        return "Historia y Ciencias Sociales"
    if re.search(r"ciencias|biolog|f[ií]sica|qu[ií]mica", f"{asig} {nombre} {origen}", re.I):
        return "Ciencias"
    if re.search(r"matem", f"{asig} {nombre} {origen}", re.I) or re.search(r"\bm[12]\b", muestra, re.I):
        return "Matemática 2 (M2)" if RE_M2.search(muestra) else "Matemática 1 (M1)"
    if RE_M2.search(muestra):
        return "Matemática 2 (M2)"
    return "Matemática 1 (M1)"


def nombre_categoria(cat: str) -> str:
    return CATEGORIAS.get(cat, {}).get("nombre", cat or "")


def es_ensayo_escrito(origen: str, nombre: str, texto: str = "") -> bool:
    return bool(RE_ENSAYO_ESCRITO.search(f"{origen} {nombre} {texto[:500]}"))


def _sin_ruido_paes_en_curso(curso: str) -> bool:
    return (not curso) or ("Medio" in curso) or (curso == "Electivos")


def inferir_categoria(origen: str, nombre: str, texto: str, tipo: str, asignatura: str = "", curso: str = "") -> tuple[str, dict]:
    """Determina la categoría pedagógica de revisión y su contexto (`provisional`, `marco`, `subtipo`)."""
    nom_ori = f"{origen} {nombre}"
    cab = texto[:800]
    info: dict = {"provisional": False, "marco": {}, "subtipo": ""}

    # 1. Desambiguación de ensayo literario/escrito (NO es ensayo estandarizado).
    if es_ensayo_escrito(origen, nombre, texto):
        if tipo == "Rúbrica" or RE_RUBRICA.search(nom_ori):
            info["subtipo"] = "rubrica"
            return "instrumento_correccion", info
        if RE_PAUTA.search(nom_ori) and not RE_GUIA_GEN.search(nombre):
            info["subtipo"] = "pauta"
            return "instrumento_correccion", info
        if RE_TALLER.search(nom_ori):
            return "taller_proyecto", info
        return "guia_aprendizaje", info

    # 2. Instrumentos de corrección (rúbrica o pauta independiente).
    if tipo == "Rúbrica" or RE_RUBRICA.search(nombre):
        info["subtipo"] = "rubrica"
        return "instrumento_correccion", info
    if RE_PAUTA.search(nombre) or RE_PAUTA_CAB.search(texto[:260]):
        info["subtipo"] = "pauta"
        return "instrumento_correccion", info

    # 3. Material no estudiantil explícito.
    if tipo in ("Presentación", "Planificación", "Formación Docente"):
        return "no_estudiantil", info

    # 4. Ensayo PAES / preuniversitario (Media o sin curso aún).
    if RE_PAES.search(f"{nom_ori} {cab}") or (RE_PREU.search(f"{nom_ori} {cab}") and _sin_ruido_paes_en_curso(curso)):
        prueba = detectar_prueba_paes(origen, nombre, texto, asignatura)
        info["marco"] = {"sistema": "PAES", "prueba": prueba}
        return "ensayo_paes", info

    # 5. Ensayo SIMCE (excluye informes de resultados o estándares).
    if re.search(r"\bsimce\b", f"{nom_ori} {cab}", re.I) and not RE_INFORME_SIMCE.search(f"{nom_ori} {cab}"):
        info["marco"] = {"sistema": "SIMCE", "nivel_oficial": curso in CURSOS_SIMCE_OFICIALES}
        return "ensayo_simce", info
    if re.search(r"\bensayo\b", f"{nombre} {cab[:300]}", re.I):
        if curso in ("3° Medio", "4° Medio", "Electivos"):
            prueba = detectar_prueba_paes(origen, nombre, texto, asignatura)
            info["marco"] = {"sistema": "PAES", "prueba": prueba}
            return "ensayo_paes", info
        info["marco"] = {"sistema": "SIMCE", "nivel_oficial": curso in CURSOS_SIMCE_OFICIALES}
        return "ensayo_simce", info

    # 6. Diagnóstico / DIA (excluye "día administrativo").
    if tipo == "Diagnóstico" or RE_DIAGNOSTICO.search(f"{nom_ori} {texto[:600]}"):
        return "diagnostico", info

    # 7. Autoaprendizaje / autónomo.
    if RE_AUTO.search(f"{nom_ori} {texto[:600]}"):
        return "autoaprendizaje", info

    # 8. Guía de aprendizaje explícita.
    if RE_GUIA_APR.search(f"{nom_ori} {texto[:400]}"):
        return "guia_aprendizaje", info

    # 9. Guía de ejercicios explícita.
    if RE_GUIA_EJ.search(f"{nom_ori} {texto[:400]}"):
        return "guia_ejercicios", info

    # 10. Guía de estudio / resumen / lectura.
    if tipo == "Lectura" or RE_GUIA_EST.search(f"{nom_ori} {texto[:400]}"):
        return "guia_estudio", info

    # 11. Taller / Proyecto / Formativa.
    if tipo == "Taller/Actividad" or RE_TALLER.search(nom_ori):
        return "taller_proyecto", info

    # 12. Evaluación de aula.
    if tipo == "Evaluación" or RE_EVAL_AULA.search(nombre):
        return "evaluacion_aula", info

    # 13. Guía genérica (provisional: se refina tras separar bloques).
    if tipo == "Guía" or RE_GUIA_GEN.search(nombre):
        info["provisional"] = True
        return "guia_aprendizaje", info

    return "no_estudiantil", info


def _palabras(s: str) -> int:
    return len(re.findall(r"[^\W\d_]{2,}", s or ""))


def _bloques_vivos(doc_bloques: dict | None) -> list[dict]:
    if not doc_bloques:
        return []
    return [b for b in doc_bloques.get("bloques", []) if not b.get("igual_a")]


def refinar_categoria_con_bloques(a: dict, texto: str, doc_bloques: dict | None) -> tuple[str, dict]:
    """Refina una categoría provisional usando la estructura real de bloques del documento."""
    ex = a.get("extra") or {}
    cat = a.get("categoria") or ""
    info = {
        "provisional": False,
        "marco": dict(ex.get("marco") or {}),
        "subtipo": ex.get("subtipo", ""),
    }
    if ex.get("categoria_origen") in ("persona", "ia") and cat in CATEGORIAS:
        return cat, info
    if doc_bloques and doc_bloques.get("rol") == "pauta":
        info["subtipo"] = "pauta"
        return "instrumento_correccion", info
    if not ex.get("categoria_provisional"):
        return (cat if cat in CATEGORIAS else "no_estudiantil"), info

    bs = _bloques_vivos(doc_bloques)
    items = [b for b in bs if b.get("clase") in ("item", "actividad")]
    contenidos = [b for b in bs if b.get("clase") == "contenido"]
    pal_contenido = sum(_palabras(b.get("texto", "")) for b in contenidos)
    primer_item = next((i for i, b in enumerate(bs) if b.get("clase") in ("item", "actividad")), len(bs))
    pal_antes = sum(_palabras(b.get("texto", "")) for b in bs[:primer_item] if b.get("clase") in ("contenido", "estimulo"))

    tiene_sol = bool(RE_SOLUCIONARIO.search(texto))
    tiene_ej = bool(RE_EJEMPLO.search(texto))
    dep_aula = bool(RE_AULA.search(texto))

    if tiene_sol and tiene_ej and not dep_aula and len(items) >= 1:
        return "autoaprendizaje", info
    if len(items) == 0:
        return "guia_estudio", info
    if pal_contenido >= 80 or pal_antes >= 120:
        return "guia_aprendizaje", info
    if len(items) >= 2 or (len(items) >= 1 and pal_contenido == 0 and pal_antes < 40 and not tiene_ej):
        return "guia_ejercicios", info
    return cat or "guia_aprendizaje", info


def categoria_efectiva(a: dict, texto: str = "", doc_bloques: dict | None = None) -> tuple[str, dict]:
    """Devuelve `(categoria, marco)` sin escribir en SQLite (soporta filas heredadas sin `categoria`)."""
    ex = a.get("extra") or {}
    cat_actual = a.get("categoria") or ""
    if cat_actual in CATEGORIAS:
        return cat_actual, dict(ex.get("marco") or {})
    cat, info = inferir_categoria(
        a.get("origen", ""),
        a.get("nombre", ""),
        texto,
        a.get("tipo", ""),
        a.get("asignatura", ""),
        a.get("curso", ""),
    )
    if doc_bloques and (info["provisional"] or doc_bloques.get("rol") == "pauta"):
        copia = {
            **a,
            "categoria": cat,
            "extra": {
                **ex,
                "categoria_provisional": info["provisional"],
                "marco": info["marco"],
                "subtipo": info["subtipo"],
            },
        }
        cat, info = refinar_categoria_con_bloques(copia, texto, doc_bloques)
    return cat, dict(info.get("marco") or {})


def _meta_para_chequeos(a: dict, cat: str, subtipo: str) -> dict:
    tipo = CATEGORIAS.get(cat, {}).get("tipo_defecto", a.get("tipo") or "Guía")
    if cat == "instrumento_correccion":
        tipo = "Rúbrica" if subtipo == "rubrica" else "Evaluación"
    elif cat == "diagnostico":
        tipo = "Diagnóstico"
    elif cat in ("ensayo_simce", "ensayo_paes", "evaluacion_aula"):
        tipo = "Evaluación"
    elif cat == "taller_proyecto":
        tipo = "Taller/Actividad"
    elif cat == "guia_estudio":
        tipo = "Lectura"
    elif cat == "no_estudiantil":
        tipo = a.get("tipo") or "Gestión/Transversal"
    return {
        "curso": a.get("curso") or "",
        "asignatura": a.get("asignatura") or "",
        "unidad": a.get("unidad") or "",
        "tipo": tipo,
        "anio": int((a.get("extra") or {}).get("anio") or 0),
        "fuente_curso": "carpeta" if a.get("curso") else "",
        "fuente_asig": "carpeta" if a.get("asignatura") else "",
        "asig_encabezado": [],
    }


def _agregar_h(lista: list[dict], categoria: str, severidad: str, titulo: str, evidencia: str, regla: str) -> None:
    lista.append({
        "categoria": categoria,
        "severidad": severidad,
        "titulo": titulo,
        "evidencia": evidencia[:180],
        "regla": regla,
        "confianza": "alta",
    })


def _chequear_sesgo_claves(acts: list[dict], hallazgos: list[dict]) -> dict:
    claves = [x.get("clave", "").upper() for x in acts if x.get("clave")]
    dist = dict(sorted(Counter(claves).items()))
    if len(claves) >= 10:
        letra, cnt = Counter(claves).most_common(1)[0]
        if cnt / len(claves) >= 0.45:
            _agregar_h(
                hallazgos,
                "balance_evaluacion",
                "moderado",
                f"Sesgo de claves: la alternativa {letra} concentra {cnt} de {len(claves)} respuestas ({round(100 * cnt / len(claves))}%)",
                str(dist),
                "sesgo_claves",
            )
    return dist


def verificar_documento(a: dict, texto: str, doc_bloques: dict | None, acts: list[dict] | None = None) -> dict:
    """Ejecuta chequeos deterministas adaptados a la categoría del archivo (0 tokens)."""
    ex = a.get("extra") or {}
    cat = a.get("categoria") or "no_estudiantil"
    subtipo = ex.get("subtipo", "")
    marco = ex.get("marco") or {}
    estado_lectura = ex.get("lectura") or "ok"
    if estado_lectura not in ("ok", "escaneado", "vacio"):
        estado_lectura = "ok"
    meta = _meta_para_chequeos(a, cat, subtipo)

    res = chequeos.revisar(texto, meta, a.get("nombre", ""), estado_lectura)
    hallazgos: list[dict] = []
    reglas_solo_aula = {"sin_identificacion", "sin_puntajes", "sin_instrucciones", "total_en_blanco"}
    for h in res["hallazgos"]:
        regla = h.get("regla", "")
        if h.get("severidad") == "info":
            continue
        if regla == "pauta_incrustada" and cat in CON_PAUTA_PERMITIDA:
            continue
        if regla in ("oa_otro_curso", "oa_anotado_otro_curso"):
            if cat in ("diagnostico", "ensayo_paes"):
                continue
        if regla == "oa_ausente" and cat in ("ensayo_paes", "no_estudiantil"):
            continue
        if regla in reglas_solo_aula and cat not in ("evaluacion_aula", "diagnostico"):
            continue
        if regla == "rubrica_total" and not (cat == "instrumento_correccion" and subtipo == "rubrica"):
            continue
        # En pruebas/ensayos, la pauta de corrección incrustada sigue siendo crítica.
        hallazgos.append(h)

    if acts is None:
        bs = _bloques_vivos(doc_bloques)
        acts = [b for b in bs if b.get("clase") in ("item", "actividad") and b.get("estado") != "descartado"]
    else:
        bs = _bloques_vivos(doc_bloques)

    sm = [x for x in acts if x.get("formato") == "seleccion_multiple"]
    con_img = sum(1 for x in acts if x.get("imagenes"))
    lectura = bool(re.search(r"leng|ingl|competencia\s+lectora", (a.get("asignatura") or "") + " " + (marco.get("prueba") or ""), re.I))
    tiene_sol = bool(RE_SOLUCIONARIO.search(texto))
    tiene_ej = bool(RE_EJEMPLO.search(texto))
    tiene_obj = bool(RE_OBJETIVO.search(texto[:2000]))
    dep_aula = bool(RE_AULA.search(texto))
    contenidos = [b for b in bs if b.get("clase") == "contenido"]
    pal_contenido = sum(_palabras(b.get("texto", "")) for b in contenidos)

    resumen: dict = {
        "bloques_totales": len(bs),
        "actividades": len(acts),
        "seleccion_multiple": len(sm),
        "con_imagen": con_img,
        "palabras": len((texto or "").split()),
        "tiene_solucionario": tiene_sol,
    }

    if cat == "ensayo_simce":
        no_4 = [x for x in sm if len(x.get("alternativas") or []) not in (0, 4)]
        if no_4:
            _agregar_h(
                hallazgos,
                "formato_simce",
                "moderado",
                f"{len(no_4)} pregunta(s) no tienen 4 alternativas (estándar SIMCE)",
                ", ".join(str(x.get("numero") or x.get("id")) for x in no_4[:8]),
                "opciones_no_simce",
            )
        if lectura and sm:
            sin_est = [x for x in sm if not (x.get("estimulos") or [])]
            if len(sin_est) >= max(2, int(0.4 * len(sm))):
                _agregar_h(
                    hallazgos,
                    "formato_simce",
                    "moderado",
                    f"{len(sin_est)} de {len(sm)} ítems de Lectura no tienen texto/estímulo asociado",
                    "Revisar si faltan recortes o marcadores 'Lee el texto y responde'",
                    "lectura_sin_estimulo",
                )
        resumen["claves_dist"] = _chequear_sesgo_claves(sm, hallazgos)
        resumen["nivel_simce_oficial"] = (a.get("curso") or "") in CURSOS_SIMCE_OFICIALES
        resumen["visuales_por_verificar"] = con_img

    elif cat == "ensayo_paes":
        prueba = marco.get("prueba") or detectar_prueba_paes(a.get("origen", ""), a.get("nombre", ""), texto, a.get("asignatura", ""))
        validas = opciones_paes(prueba)
        resumen["prueba_paes"] = prueba
        resumen["opciones_permitidas"] = validas
        invalidas = [x for x in sm if len(x.get("alternativas") or []) and len(x.get("alternativas") or []) not in validas]
        if invalidas:
            sev = "critico" if len(invalidas) >= 3 else "moderado"
            _agregar_h(
                hallazgos,
                "formato_paes",
                sev,
                f"{len(invalidas)} pregunta(s) tienen cantidad de alternativas incompatible con PAES {prueba} (esperado: {validas})",
                ", ".join(f"P{x.get('numero') or '?'}({len(x.get('alternativas') or [])})" for x in invalidas[:8]),
                "formato_psu_obsoleto",
            )
        if prueba == "Competencia Lectora" and RE_PSU_CL.search(texto):
            m = RE_PSU_CL.search(texto)
            _agregar_h(
                hallazgos,
                "formato_paes",
                "critico",
                f"Incluye sección PSU/PDT obsoleta en Competencia Lectora: «{m.group(0)}»",
                m.group(0),
                "formato_psu_obsoleto",
            )
        if prueba == "Matemática 1 (M1)" and RE_PSU_M1.search(texto):
            m = RE_PSU_M1.search(texto)
            _agregar_h(
                hallazgos,
                "formato_paes",
                "critico",
                f"Incluye contenido fuera de temario PAES M1: «{m.group(0)}»",
                m.group(0),
                "formato_psu_obsoleto",
            )
        if prueba == "Competencia Lectora" and sm:
            sin_est = [x for x in sm if not (x.get("estimulos") or [])]
            if len(sin_est) >= max(2, int(0.4 * len(sm))):
                _agregar_h(
                    hallazgos,
                    "formato_paes",
                    "moderado",
                    f"{len(sin_est)} de {len(sm)} ítems de Competencia Lectora sin estímulo asociado",
                    "El temario DEMRE exige estímulo de lectura",
                    "lectura_sin_estimulo",
                )
        resumen["claves_dist"] = _chequear_sesgo_claves(sm, hallazgos)
        resumen["visuales_por_verificar"] = con_img

    elif cat == "guia_aprendizaje":
        if pal_contenido < 40 and not tiene_ej and len(acts) > 0:
            _agregar_h(
                hallazgos,
                "estructura_guia",
                "moderado",
                "Guía de aprendizaje sin bloque de explicación conceptual o ejemplo modelado",
                "Parece ser solo ejercitación; evalúa recategorizarla como Guía de ejercicios.",
                "sin_explicacion",
            )
        if len(acts) == 0:
            _agregar_h(
                hallazgos,
                "estructura_guia",
                "moderado",
                "Guía de aprendizaje sin actividades prácticas detectadas",
                "Revisar si corresponde a Guía de estudio / Lectura.",
                "sin_actividades",
            )

    elif cat == "guia_ejercicios":
        if len(acts) == 0:
            _agregar_h(
                hallazgos,
                "estructura_guia",
                "moderado",
                "Guía de ejercicios sin actividades detectadas",
                "Verificar extracción del documento.",
                "sin_actividades",
            )

    elif cat == "autoaprendizaje":
        if not tiene_obj:
            _agregar_h(
                hallazgos,
                "autosuficiencia",
                "moderado",
                "Material de autoaprendizaje sin objetivo o meta explícita",
                "El estudiante necesita saber qué aprenderá sin mediación docente.",
                "sin_objetivo_claro",
            )
        if pal_contenido < 40 and not tiene_ej:
            _agregar_h(
                hallazgos,
                "autosuficiencia",
                "moderado",
                "Material de autoaprendizaje sin explicación ni ejemplo resuelto",
                "Agregar modelamiento paso a paso antes de los ejercicios.",
                "sin_ejemplo_explicacion",
            )
        if len(acts) > 0 and not tiene_sol:
            _agregar_h(
                hallazgos,
                "autosuficiencia",
                "critico",
                "Material de autoaprendizaje sin solucionario ni pauta de autoevaluación",
                "Con actividades y sin retroalimentación, el estudiante no puede verificar su avance solo.",
                "sin_autoevaluacion",
            )
        if dep_aula:
            m = RE_AULA.search(texto)
            _agregar_h(
                hallazgos,
                "autosuficiencia",
                "moderado",
                "Contiene instrucciones dependientes del aula presencial",
                f"Se encontró: «{m.group(0)}»",
                "dependiente_aula",
            )

    elif cat == "taller_proyecto":
        if resumen["palabras"] >= 150 and not RE_CRITERIOS.search(texto):
            _agregar_h(
                hallazgos,
                "criterios_taller",
                "moderado",
                "Taller/proyecto extenso sin criterios de evaluación ni ticket de cierre",
                "Conviene adjuntar lista de cotejo, rúbrica o criterios explícitos.",
                "sin_criterios_evaluacion",
            )

    elif cat == "instrumento_correccion":
        if subtipo == "pauta":
            tablas = (doc_bloques or {}).get("tablas") or []
            n_claves = sum(len(t) for t in tablas if isinstance(t, dict))
            resumen["claves_extraidas"] = n_claves
            if n_claves == 0:
                _agregar_h(
                    hallazgos,
                    "pauta",
                    "moderado",
                    "Pauta sin tabla de claves reconocible automáticamente",
                    "Verificar formato del solucionario o extraer claves manualmente.",
                    "pauta_sin_claves",
                )
        elif subtipo == "rubrica":
            if not re.search(r"(?i)\b(?:logrado|destacado|insuficiente|b[aá]sico|intermedio|avanzado|por\s+lograr|excelente|satisfactorio)\b", texto):
                _agregar_h(
                    hallazgos,
                    "rubrica",
                    "moderado",
                    "Rúbrica sin niveles de desempeño reconocibles",
                    "Verificar que incluya descriptores graduados.",
                    "rubrica_sin_niveles",
                )

    return {"hallazgos_locales": hallazgos[:15], "resumen_estructura": resumen}


def calcular_especificaciones(a: dict, acts: list[dict], doc_bloques: dict | None = None) -> dict:
    """Calcula la tabla de especificaciones y alertas de balance para el archivo."""
    ex = a.get("extra") or {}
    cat = a.get("categoria") or ""
    marco = ex.get("marco") or {}
    sm = [x for x in acts if x.get("formato") == "seleccion_multiple"]
    abiertas = len(acts) - len(sm)
    con_img = sum(1 for x in acts if x.get("imagenes"))
    vis_pend = sum(1 for x in acts if x.get("visual_pendiente"))
    con_clave = sum(1 for x in sm if x.get("clave"))
    claves_conf = sum(1 for x in sm if x.get("clave_confirmada") or (x.get("clave_origen") not in ("", "ia")))
    con_obs = sum(1 for x in acts if x.get("observacion"))

    niveles_cnt = Counter(str(x.get("nivel") or "") for x in acts if str(x.get("nivel") or "") in ("1", "2", "3"))
    tot_niv = sum(niveles_cnt.values())
    niveles_pct = {k: round(100 * niveles_cnt[k] / tot_niv, 1) for k in ("1", "2", "3")} if tot_niv else {}

    habs = Counter(x.get("habilidad", "").lower() for x in acts if x.get("habilidad"))
    claves_dist = Counter(x.get("clave", "").upper() for x in sm if x.get("clave"))

    oa_cat = SugeridorOA(a.get("curso", ""), a.get("asignatura", "")).oa
    paes_map = PAES_EJES.get(marco.get("prueba", ""), {}) if cat == "ensayo_paes" else {}
    ejes = Counter()
    refs_cnt = Counter()
    for x in acts:
        visto_eje = False
        for r in x.get("referentes") or []:
            if r.get("marco") and r.get("codigo"):
                refs_cnt[f"{r['marco']}:{r['codigo']}"] += 1
            if not visto_eje and r.get("marco") == "PAES" and r.get("codigo") in paes_map:
                ejes[paes_map[r["codigo"]]] += 1
                visto_eje = True
            elif not visto_eje and r.get("marco") == "OA" and r.get("codigo") in oa_cat:
                eje = oa_cat[r["codigo"]].get("eje") or ""
                if eje:
                    ejes[eje] += 1
                    visto_eje = True

    alertas: list[str] = []
    if cat in ESTANDARIZADAS and tot_niv >= 10:
        for k, v in niveles_cnt.items():
            if v / tot_niv > 0.70:
                alertas.append(f"Desbalance de dificultad: nivel {k} concentra {round(100 * v / tot_niv)}% de las preguntas.")
        if niveles_cnt.get("3", 0) == 0:
            alertas.append("Sin preguntas desafiantes (nivel 3 / Sobre Adecuado).")
    if cat in ESTANDARIZADAS and len(acts) >= 20 and len(ejes) >= 3:
        eje_top, n_top = ejes.most_common(1)[0]
        if n_top / sum(ejes.values()) > 0.75:
            alertas.append(f"Desbalance de ejes: «{eje_top}» concentra {round(100 * n_top / sum(ejes.values()))}%.")
    if cat in ESTANDARIZADAS and "matem" in (a.get("asignatura") or "").lower() and habs:
        tot_h = sum(habs.values())
        if habs.get("procedimiento", 0) / tot_h > 0.50:
            alertas.append("Más del 50% de ítems solo evalúan procedimiento mecánico.")
    if len(claves_dist) and sum(claves_dist.values()) >= 10:
        letra, cnt = claves_dist.most_common(1)[0]
        tot_c = sum(claves_dist.values())
        if cnt / tot_c >= 0.45:
            alertas.append(f"Sesgo de claves: alternativa {letra} ({round(100 * cnt / tot_c)}%).")

    return {
        "actividades": len(acts),
        "sm": len(sm),
        "abiertas": abiertas,
        "con_imagen": con_img,
        "visuales_pendientes": vis_pend,
        "con_clave": con_clave,
        "claves_confirmadas": claves_conf,
        "con_observacion": con_obs,
        "niveles": dict(sorted(niveles_cnt.items())),
        "niveles_pct": niveles_pct,
        "ejes": dict(ejes.most_common(8)),
        "habilidades": dict(habs.most_common(8)),
        "referentes": dict(refs_cnt.most_common(12)),
        "claves_dist": dict(sorted(claves_dist.items())),
        "alertas_balance": alertas,
    }


def ficha_auditoria(a: dict, texto: str, acts: list[dict], doc_bloques: dict | None = None, max_chars: int = 2200) -> str:
    """Construye una ficha compacta y anonimizada para la tarea `auditar` (`ia_pedagogica`)."""
    ex = a.get("extra") or {}
    cat = a.get("categoria") or "guia_aprendizaje"
    info_cat = CATEGORIAS.get(cat, CATEGORIAS["guia_aprendizaje"])
    marco = ex.get("marco") or {}
    esp = ex.get("especificaciones") or calcular_especificaciones(a, acts, doc_bloques)
    hallazgos = ex.get("hallazgos_locales") or []

    marco_txt = ""
    if marco.get("sistema") == "PAES":
        marco_txt = f" | Marco: PAES {marco.get('prueba', '')}"
    elif marco.get("sistema") == "SIMCE":
        marco_txt = f" | Marco: SIMCE ({'curso oficial' if marco.get('nivel_oficial') else 'preparatorio'})"

    lineas = [
        f"Categoría: {info_cat['nombre']} ({cat}) | {a.get('curso', '')} | {a.get('asignatura', '')}{marco_txt}",
        f"Foco de revisión: {info_cat['foco']}",
        (
            f"Estructura: {esp['actividades']} actividades ({esp['sm']} SM, {esp['abiertas']} abiertas, "
            f"{esp['con_imagen']} con imagen, {esp['visuales_pendientes']} visuales pendientes) | "
            f"Claves: {esp['con_clave']}/{esp['sm']} ({esp['claves_confirmadas']} confirmadas) | "
            f"Observaciones de ítems: {esp['con_observacion']}"
        ),
    ]
    if esp["niveles"]:
        lineas.append(f"Niveles (1/2/3): {esp['niveles']} {esp['niveles_pct']}")
    if esp["ejes"]:
        lineas.append(f"Ejes: {esp['ejes']}")
    if esp["habilidades"]:
        lineas.append(f"Habilidades: {esp['habilidades']}")
    if esp["alertas_balance"]:
        lineas.append("Alertas de balance: " + " | ".join(esp["alertas_balance"]))
    if hallazgos:
        lineas.append(
            "Hallazgos automáticos: "
            + " | ".join(f"[{h['severidad']}/{h['regla']}] {h['titulo']}" for h in hallazgos[:8])
        )
    obs_items = [x.get("observacion") for x in acts if x.get("observacion")][:5]
    if obs_items:
        lineas.append("Observaciones de ítems (muestra): " + " | ".join(anonimizar(o)[:120] for o in obs_items))

    # Extracto comprimido y anonimizado según categoría.
    if cat == "autoaprendizaje" and len(texto) > max_chars:
        cabeza = max_chars // 2
        cola = max_chars - cabeza
        muestra = texto[:cabeza] + "\n[…]\n" + texto[-cola:]
        extracto, _ = comprimir(muestra, set(), max_chars + 100)
    else:
        extracto, _ = comprimir(texto, set(), max_chars)
    lineas.append("Extracto:\n" + extracto)
    return "\n".join(lineas)
