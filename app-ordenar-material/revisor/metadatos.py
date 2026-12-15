"""Inferencia de metadatos (curso, asignatura, unidad, tipo, año, docente) sin IA.

Fuentes, en orden de confianza:
1. Ruta de carpetas (Material/7° Básico/Matemática/Unidad 2/archivo.docx)
2. Nombre del archivo (2026-04-17_Evaluacion 3.docx)
3. Encabezado del documento (Curso: 7° básico A / Asignatura: Matemática)
"""
from __future__ import annotations

import json
import os
import re
import unicodedata
from functools import lru_cache

DATA = os.path.join(os.path.dirname(__file__), "data")


def norm(s: str) -> str:
    s = unicodedata.normalize("NFD", s or "")
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", s.lower()).strip()


@lru_cache(maxsize=1)
def catalogo() -> dict:
    with open(os.path.join(DATA, "oa_catalogo.json"), encoding="utf-8") as f:
        return json.load(f)


CURSOS_BASICA = {i: f"{i}° Básico" for i in range(1, 9)}
CURSOS_MEDIA = {i: f"{i}° Medio" for i in range(1, 5)}
ORDINALES = {"primero": 1, "primer": 1, "segundo": 2, "tercero": 3, "tercer": 3, "cuarto": 4,
             "quinto": 5, "sexto": 6, "septimo": 7, "octavo": 8}

_RE_CURSO = re.compile(
    r"\b([1-8])\s*(?:°|º|o|ro|do|ero|er|to|vo|mo|no|\.)?\s*(?:anos?\s+)?(basicos?|medios?)\b"
)
_RE_CURSO_ORD = re.compile(
    r"\b(primeros?|primer|segundos?|terceros?|tercer|cuartos?|quintos?|sextos?|septimos?|octavos?)\s+(?:anos?\s+)?(basicos?|medios?)\b"
)
_RE_CURSO_PEGADO = re.compile(r"(?<![\d])([1-8])\s*(?:ro|do|ero|er|to|vo|mo|no)\b")


def cursos_en(texto: str) -> list[str]:
    """Devuelve los cursos mencionados en un texto (normalizados)."""
    t = norm(texto)
    out = []
    for m in _RE_CURSO.finditer(t):
        n = int(m.group(1))
        tipo = m.group(2)
        c = CURSOS_BASICA.get(n) if tipo.startswith("basic") else CURSOS_MEDIA.get(n)
        if c and c not in out:
            out.append(c)
    for m in _RE_CURSO_ORD.finditer(t):
        base = m.group(1).rstrip("s")
        n = ORDINALES.get(base, ORDINALES.get(base + "o", 0))
        tipo = m.group(2)
        c = CURSOS_BASICA.get(n) if tipo.startswith("basic") else CURSOS_MEDIA.get(n)
        if c and c not in out:
            out.append(c)
    if re.search(r"\b(kinder|kinter|pre-?kinder|nt1|nt2)\b", t) and "Kínder" not in out:
        out.append("Kínder")
    return out


# Palabras clave -> asignatura canónica (orden importa: lo más específico primero)
ASIG_CLAVES = [
    ("ciencias para la ciudadania", "Ciencias para la Ciudadanía"),
    ("educacion ciudadana", "Educación Ciudadana"),
    ("lengua y literatura", "Lengua y Literatura"),
    ("lenguaje y comunicacion", "Lenguaje y Comunicación"),
    ("lenguaje", "Lenguaje y Comunicación"),
    ("comprension lectora", "Lenguaje y Comunicación"),
    ("matematica", "Matemática"),
    ("historia", "Historia, Geografía y Ciencias Sociales"),
    ("ciencias sociales", "Historia, Geografía y Ciencias Sociales"),
    ("ciencias naturales", "Ciencias Naturales"),
    ("biologia", "Biología"),
    ("quimica", "Química"),
    ("fisica", "Física"),
    ("educacion fisica", "Educación Física y Salud"),
    ("artes visuales", "Artes Visuales"),
    ("artes", "Artes Visuales"),
    ("musica", "Música"),
    ("tecnologia", "Tecnología"),
    ("ingles", "Inglés"),
    ("english", "Inglés"),
    ("orientacion", "Orientación"),
    ("religion", "Religión"),
    ("filosofia", "Filosofía"),
]


def asignaturas_en(texto: str) -> list[str]:
    t = norm(texto)
    out = []
    for clave, asig in ASIG_CLAVES:
        if re.search(r"\b" + re.escape(clave) + r"\b", t):
            if asig == "Física" and "educacion fisica" in t:
                continue
            if asig == "Lenguaje y Comunicación" and "Lengua y Literatura" in out:
                continue
            if asig not in out:
                out.append(asig)
    return out


TIPOS = [
    (r"diagnostic", "Diagnóstico"),
    (r"rubrica|lista de cotejo|escala de apreciacion|pauta de evaluacion", "Rúbrica"),
    (r"evaluacion|prueba|control|test\b|examen|disertacion|interrogacion", "Evaluación"),
    (r"\bguia|guia\b", "Guía"),
    (r"planificacion|cronograma|calendarizacion", "Planificación"),
    (r"taller|actividad|ficha|trabajo|tarea|proyecto", "Taller/Actividad"),
    (r"lectura|cuento|texto|poema|fabula|leyenda", "Lectura"),
    (r"presentacion|\bppt\b", "Presentación"),
]

TIPOS_PEDAGOGICOS = {"Evaluación", "Diagnóstico", "Guía", "Taller/Actividad", "Rúbrica", "Lectura"}
TIPOS_ESTUDIANTE = {"Evaluación", "Diagnóstico", "Guía", "Taller/Actividad"}


def inferir_tipo(nombre: str, primeras_lineas: str, ext: str) -> str:
    n = norm(nombre)
    for patron, tipo in TIPOS:
        if re.search(patron, n):
            return tipo
    if ext == ".pptx":
        return "Presentación"
    t = norm(primeras_lineas)
    for patron, tipo in TIPOS:
        if re.search(patron, t):
            return tipo
    return "Gestión/Transversal"


def _match_componente(comp: str, lista: list[str]) -> str | None:
    c = norm(comp)
    for x in lista:
        if norm(x) == c:
            return x
    return None


def inferir(ruta_rel: str, texto: str) -> dict:
    partes = ruta_rel.replace("\\", "/").split("/")
    carpetas, nombre = partes[:-1], partes[-1]
    cat = catalogo()
    meta = {"curso": "", "asignatura": "", "unidad": "", "tipo": "", "anio": 0, "docente": "",
            "fuente_curso": "", "fuente_asig": "", "curso_encabezado": [], "asig_encabezado": []}

    # 1. Carpetas
    for i, comp in enumerate(carpetas):
        c = _match_componente(comp, cat["cursos"]) or (cursos_en(comp)[:1] or [None])[0]
        if c and not meta["curso"]:
            meta["curso"], meta["fuente_curso"] = c, "carpeta"
        a = _match_componente(comp, cat["asignaturas"])
        if a:
            meta["asignatura"], meta["fuente_asig"] = a, "carpeta"
        m = re.match(r"(?i)unidad\s*(\d)", comp.strip())
        if m:
            meta["unidad"] = f"Unidad {m.group(1)}"
        if norm(comp) in ("profesores", "docentes") and i + 1 < len(carpetas):
            meta["docente"] = carpetas[i + 1]

    # 2. Encabezado (primeras ~25 líneas)
    lineas = texto.split("\n")[:25]
    cabecera = "\n".join(lineas)
    meta["curso_encabezado"] = cursos_en(cabecera)
    asig_lineas = [l for l in lineas if re.search(r"(?i)asignatura|subsector|sector", l)]
    meta["asig_encabezado"] = asignaturas_en("\n".join(asig_lineas)) if asig_lineas else []

    # 3. Nombre del archivo como respaldo
    if not meta["curso"]:
        c = cursos_en(nombre)
        if c:
            meta["curso"], meta["fuente_curso"] = c[0], "nombre"
        elif meta["curso_encabezado"]:
            meta["curso"], meta["fuente_curso"] = meta["curso_encabezado"][0], "encabezado"
    if not meta["asignatura"]:
        a = asignaturas_en(nombre)
        if a:
            meta["asignatura"], meta["fuente_asig"] = a[0], "nombre"
        elif meta["asig_encabezado"]:
            meta["asignatura"], meta["fuente_asig"] = meta["asig_encabezado"][0], "encabezado"
        else:
            a = asignaturas_en(cabecera)
            if a:
                meta["asignatura"], meta["fuente_asig"] = a[0], "encabezado"

    m = re.match(r"(20\d{2})[-_.]", nombre)
    if m:
        meta["anio"] = int(m.group(1))
    if not meta["unidad"]:
        m = re.search(r"(?i)unidad\s*(?:n[°º.]?\s*)?(\d)", nombre)
        meta["unidad"] = f"Unidad {m.group(1)}" if m else "Transversal"

    if not meta["docente"]:
        m = re.search(r"(?im)^\s*(?:profesor(?:a)?(?:\(a\)|/a|es|as)?|docentes?)\s*[:\-]\s*([A-ZÁÉÍÓÚÑ][^\n|(,–-]{3,60})", texto[:3000])
        if m:
            meta["docente"] = m.group(1).strip()

    ext = os.path.splitext(nombre)[1].lower()
    meta["tipo"] = inferir_tipo(nombre, cabecera, ext)
    return meta
