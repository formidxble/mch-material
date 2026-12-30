"""Pone etiquetas a los bloques sin gastar tokens: formato, puntaje, clave, OA probable, alertas.

Cada etiqueta curricular guarda su ORIGEN, para saber cuánto confiar en ella:
  validado   la confirmó una persona
  tabla      viene de una tabla de especificaciones o pauta
  declarado  es el único OA que declara el documento
  ia         la propuso la IA
  sugerido   se eligió por parecido de palabras
"""
from __future__ import annotations

import hashlib
import math
import re
from collections import Counter, defaultdict

from . import banco
from .docx_lectura import A, O, V, WPS, W, M, cuenta
from .segmentar import RE_PREG, Bloque, alternativas, norm, palabras

VACIAS = set("""el la los las un una unos unas de del al a en con por para que y o u e es son se su sus lo le les como cual cuales
donde cuando este esta estos estas ese esa si no mas menos muy ya hay ser cada siguiente siguientes segun entre sobre sin
observa responde pregunta alternativa correcta marca encierra indica escribe completa resuelve lee puntos punto cada datos operatoria
respuesta usando manera forma traves otros otras demostrar comprenden comprende incluyen ejemplo mediante""".split())


def raices(t: str) -> list[str]:
    out = []
    for w in re.findall(r"[a-zñ]{3,}|\d+/\d+|[%°]", norm(t)):
        if w in VACIAS:
            continue
        out.append(re.sub(r"(ciones|cion|mente|ando|iendo|ados|adas|ado|ada|idos|idas|ido|ida|ares|ar|er|ir|es|s|a|o|e)$", "", w) if len(w) > 5 else w.rstrip("s"))
    return out


class SugeridorOA:
    """Compara el bloque con la descripción de cada OA y con bloques ya validados del mismo curso."""

    @staticmethod
    def _cursos_fg(curso: str) -> tuple[str, ...]:
        if curso == "3° Medio":
            return ("3° Medio (FG)", "3° y 4° Medio (FG)")
        if curso == "4° Medio":
            return ("4° Medio (FG)", "3° y 4° Medio (FG)")
        return ()

    def _agregar(self, codigo: str, eje: str, desc: str, unidad: str) -> None:
        if not codigo:
            return
        d = self.oa.setdefault(codigo, {"eje": eje, "desc": desc, "unidades": []})
        if unidad and unidad not in d["unidades"]:
            d["unidades"].append(unidad)

    def __init__(self, curso: str, asignatura: str, ejemplos: list[tuple[str, str]] = ()):
        self.oa: dict[str, dict] = {}
        mineduc = banco.filas("bases/oa_por_unidad_mineduc.csv")
        for f in mineduc:
            if f["Curso"] == curso and f["Asignatura"] == asignatura:
                self._agregar(f["OA"], f["Eje (Bases Curriculares)"], f["Objetivo de Aprendizaje"], f["Unidad"])

        # Complementa con banco_oa_todos.csv (3°/4° Medio, Electivos, Biología/Física/Química en 1°/2° Medio).
        todos = banco.filas("bases/banco_oa_todos.csv")
        for f in todos:
            if f["Curso"] == curso and f["Asignatura"] == asignatura and f["OA"] not in self.oa:
                self._agregar(f["OA"], f["Eje Curricular"], f["Descripción del Objetivo de Aprendizaje (MINEDUC)"], f["Unidad"])

        if not self.oa:
            cursos_alt = self._cursos_fg(curso)
            asig_hist = asignatura == "Historia, Geografía y Ciencias Sociales"
            for f in mineduc:
                if f["Curso"] in cursos_alt and (
                    f["Asignatura"] == asignatura
                    or f["Asignatura"].startswith(asignatura + ":")
                    or (asig_hist and f["Asignatura"].startswith("Historia"))
                ):
                    self._agregar(f["OA"], f["Eje (Bases Curriculares)"], f["Objetivo de Aprendizaje"], f["Unidad"])

        if not self.oa:
            asig_hist = asignatura == "Historia, Geografía y Ciencias Sociales"
            for f in todos:
                if f["Curso"] == curso and (
                    f["Asignatura"].startswith(asignatura + ":")
                    or (asig_hist and f["Asignatura"] == "Historia")
                ):
                    self._agregar(f["OA"], f["Eje Curricular"], f["Descripción del Objetivo de Aprendizaje (MINEDUC)"], f["Unidad"])

        self.simce = defaultdict(list)
        for f in banco.filas("relaciones/cruce_oa_estandares.csv"):
            if f["Curso"] == curso and f["Asignatura"] == asignatura and f["Tipo de Vínculo"] != "Indirecto":
                if f["Código Estándar"] and f["Código Estándar"] not in self.simce[f["OA"]]:
                    self.simce[f["OA"]].append(f["Código Estándar"])
        docs = {k: Counter(raices(v["desc"] + " " + v["eje"])) for k, v in self.oa.items()}
        for texto, oa in ejemplos:
            if oa in docs:
                for w, n in Counter(raices(texto)).items():
                    docs[oa][w] += min(n, 1)
        self.docs = docs
        df = Counter(w for c in docs.values() for w in c)
        self.idf = {w: math.log(1 + len(docs) / n) for w, n in df.items()}

    def puntuar(self, texto: str, solo: list[str] | None = None) -> list[tuple[str, float]]:
        q = Counter(raices(texto))
        res = []
        for oa, d in self.docs.items():
            if solo and oa not in solo:
                continue
            v = {w: (1 + math.log(n)) * self.idf[w] for w, n in d.items()}
            nv = math.sqrt(sum(x * x for x in v.values())) or 1
            nq = math.sqrt(sum((self.idf.get(w, 0) * n) ** 2 for w, n in q.items())) or 1
            res.append((oa, sum(self.idf[w] * n * v[w] for w, n in q.items() if w in v) / nv / nq))
        return sorted(res, key=lambda x: -x[1])


def oas_declarados(texto: str) -> list[str]:
    out = []
    for m in re.finditer(r"\bO\.?\s?A\.?\s*[-_:n°º]*\s*((?:\d{1,2}\s*(?:[,/\-–y]|\s)*\s*)+)", texto, re.I):
        for n in re.findall(r"\d{1,2}", m[1]):
            o = f"OA {int(n)}"
            if 0 < int(n) < 40 and o not in out:
                out.append(o)
    return out


# Señales de que a), b), c) son partes del ejercicio y no alternativas para elegir.
RE_ELEGIR = re.compile(r"\bcual(?:es)?\b|\bwhich\b|alternativa|opcion correcta|correct (?:answer|option|alternative)|\b(?:elige|selecciona|seleccione|choose|select)\b")
RE_VF = re.compile(r"verdader[oa]s?\W.{0,40}\bfals[oa]s?|\bfals[oa]s?\W.{0,40}\bverdader[oa]s?|\btrue\b.{0,20}\bfalse\b|\bv\s*(?:o|u|/|y)\s*f\b", re.S)
RE_PAREAR = re.compile(r"terminos pareados|columna a\b|ambas columnas|(?:^|[.:;)•\n]|\by|\band)\s*(?:une|relacion[ae]|empareja|asocia|match(?:ing)?)\b|letra (?:que )?correspond|corresponding letter")
RE_HACER = re.compile(r"^\W*(?:calcul|determin|complet|escrib|represent|plante|verific|identific|explic|justific|dibuj|constru|resuelv|grafic|describ|realiz|encuentr|compar|define|usa\b|aplic|encierr|marc[ae]\b|observ|responde)(?:[ae]n?|)\b")
RE_ORDEN = r"(?:resuelv[ae]|calcul[ae]|determin[ae]|complet[ae]|aproxim[ae]|identific[ae]|clasific[ae]|escrib[ea]|express?[ae]|represent[ae]|constru(?:ye|ya)|respond[ea]|encierr[ae]|encuentr[ae]|answer|complete|circle|underline|write|put|solve|señal[ae]|senal[ae]|reduce|factoriza|desarrolla|convierte|transforma|realiza|estima)"
RE_VARIAS = re.compile(r"(?:^|[.:;)•\n]|\by|\band|\bluego,?)\s*" + RE_ORDEN + r"\b[^.?:]{0,70}\b(?:siguientes|cada|following|these|each)\b")
RE_MANDA = re.compile(r"(?:^|[.:;)•\n])\s*" + RE_ORDEN + r"\b")
RE_WH = re.compile(r"\W*(?:what|which|how|why|who|where|when|do|does|did|is|are|can|could|would|have)\b[^?]*\?")
RE_HUECO = re.compile(r"_{3,}|\.{6,}|…{2,}")
RE_MARCA = re.compile(r"(?:^|\n|\||\t|\s{2,})\s*([A-Ha-h])\s*(?:[.)]+|[-–](?=\s))\s*(?=\S)")


def partes(b_texto: str, instruccion: str, alts: list) -> str:
    """Por qué a), b), c) no son alternativas: 'vf', 'pareados', 'completar', 'partes' o 'varias'. Vacío si se elige una.
    Ante la duda se deja como alternativas: es peor perder una pregunta buena que mandar un ejercicio a revisión."""
    m = re.search(r"(?:(?<=\s)|^)a\s*(?:[.)]+|[-–](?=\s))\s*" + re.escape(alts[0][1][:25]), b_texto, re.I)
    antes = b_texto[:m.start()] if m else b_texto[:400]
    enun = norm(RE_PREG.sub("", antes, 1))
    todo = norm(instruccion) + " " + enun
    ts = [norm(t) for _, t in alts]
    mitad = lambda f: sum(bool(f(t)) for t in ts) >= max(2, len(ts) / 2)
    huecos = mitad(RE_HUECO.search)
    elegir = bool(RE_ELEGIR.search(enun))
    fin = enun.rstrip(" \"”»|\n")
    pregunta = elegir or fin.endswith("?")             # el enunciado ya pregunta algo: lo que sigue son sus alternativas
    marcas = RE_MARCA.findall(b_texto)
    minus = "a" in marcas
    # Varias preguntas completas en un mismo bloque: 1. … a) b) c)   2. … a) b) c)
    series = len(re.findall(r"a(?=b+c)", "".join(marcas).lower()))
    numeradas = len(re.findall(r"(?:^|\n|\|)\s*\d{1,2}\s*[.)]\s*\S[^\n]*(?:\n[^\n]*){0,3}?(?:\n|\|)\s*a\s*[.)]", b_texto, re.I))
    if series >= 3 or series >= 2 and numeradas >= 2:
        return "varias"
    if RE_VF.search(todo) and (huecos or not elegir) and not mitad(lambda t: re.fullmatch(r"[\W\dvf]*", t)):
        return "vf"
    if RE_PAREAR.search(todo) and (huecos or not pregunta):
        return "pareados"
    if huecos and not (re.search(r"\b(?:best|mejor)\b", enun) and mitad(lambda t: re.match(r"\W*_{3,}", t))):
        return "completar"
    if marcas.count("a" if minus else "A") == 1 and all(x in marcas for x in ("abcdef" if minus else "ABCDEFG")):
        return "partes"                                # la lista sigue más allá de la E, a veces en dos columnas
    if RE_MANDA.search(enun) and mitad(lambda t: re.search(r"=\s*(?:\||$)", t)):
        return "partes"
    if re.search(r"(?:lo siguiente|indicaciones|siguientes pasos)\W*$", fin):
        return "partes"
    abiertas = [t.lstrip(" \"“").startswith("¿") or bool(RE_WH.match(t)) for t in ts]
    ordenes = [bool(RE_HACER.search(t)) for t in ts]
    if sum(abiertas) >= 1 and sum(ordenes) >= 1 and sum(a or o for a, o in zip(abiertas, ordenes)) >= max(3, 0.75 * len(ts)):
        return "partes"                                # a) Completa la tabla.  b) ¿Cuál es la moda?  c) Compara…
    if sum(abiertas) >= max(3, 0.75 * len(ts)) and not re.search(r"pregunta|interrogante|\bidea|\bduda|titul|problema|question|hipotesis|choose|elige|selecciona|alternativa", enun):
        return "partes"
    if pregunta:
        return ""
    # «Define…», «Explica…» también son alternativas de «¿qué función cumple el fragmento?»: ahí no cuentan como orden.
    if sum(a or o and "?" not in enun for a, o in zip(abiertas, ordenes)) >= max(2, len(ts) / 2):
        return "partes"
    m = RE_VARIAS.search(enun)
    if m and not re.search(r":\s*[^\s|]|\n\s*\d{1,2}\s*[.)]", enun[m.end():]):   # «Ordena los siguientes números: 5, 3, 8» ya trae su lista: se elige el resultado
        return "partes"
    return ""


def formato(b: Bloque, alts: list) -> str:
    t = norm(b.instruccion + " " + b.texto)
    if len(alts) >= 3:
        p = partes(b.texto, b.instruccion, alts)
        if not p:
            return "seleccion_multiple"
        if p in ("vf", "pareados", "completar"):
            return {"vf": "verdadero_falso"}.get(p, p)
    if re.search(r"verdadero|falso|\bv o f\b|true or false", t):
        return "verdadero_falso"
    if re.search(r"terminos pareados|columna a|\bune\b|unir con|relaciona (?:con|la|los|cada)|match\b", t):
        return "pareados"
    if re.search(r"\bdibuj|colorea|pinta\b|recorta|\bdraw\b", t):
        return "dibujo"
    if re.search(r"complet|rellena|_{3,}|fill in", t) and not re.search(r"\?", t):
        return "completar"
    if re.search(r"operatoria|problema", t):
        return "problema"
    return "respuesta_abierta" if "?" in t else "ejercicio"


def puntaje(t: str) -> float | None:
    m = re.search(r"\(?\s*(\d{1,2}(?:[.,]5)?)\s*(?:pts?|puntos?|ptos?)\b\.?", t, re.I)
    return float(m[1].replace(",", ".")) if m else None


def huella(texto: str, imagenes: list[bytes], alts: list = ()) -> str:
    """Igual huella = misma pregunta. Con alternativas escritas y texto largo se ignora la imagen:
    la misma foto guardada con otra calidad no la convierte en otra pregunta."""
    t = re.sub(r"[^a-z0-9ñ]+", "", norm(RE_PREG.sub("", texto, 1)))
    if len(t) >= 60 and len(alts) >= 3 and all(len(a[1].strip()) > 0 for a in alts):
        imagenes = []
    if len(t) < 25 and not imagenes:
        return ""
    return hashlib.md5((t + "".join(sorted(hashlib.md5(i).hexdigest() for i in imagenes))).encode()).hexdigest()[:12]


def alertas(b: Bloque, alts: list, fmt: str) -> list[str]:
    al = set(b.alertas)
    nodos = [u.nodo for u in b.unidades]
    t = b.texto
    if any(cuenta(n, WPS + "wsp", V + "shape", V + "rect", V + "oval", V + "line") for n in nodos):
        al.add("dibujos_word")
    if any(cuenta(n, O + "OLEObject") for n in nodos):
        al.add("formula_incrustada")
    if palabras(b.instruccion + t) < 4 and b.clase != "estimulo":
        al.add("sin_texto")
    if not any(u.imagenes or u.tabla or u.dibujos for u in b.unidades) and not b.estimulos and b.clase in ("item", "actividad") \
            and re.search(r"(?:siguiente|observa (?:la|el|las|los)|esta|este)\s+(?:imagen|figura|gr[áa]fico|dibujo|tabla|mapa|recta|pictograma|reloj|cuadr[íi]cula|fotograf[íi]a)", t, re.I):
        al.add("falta_imagen")
    letras = re.findall(r"(?:(?<=\s)|^)([A-E])\s*[.)]", t)
    if fmt != "seleccion_multiple" and not alts and len(set(letras)) >= 2 and b.clase == "item":
        al.add("alternativas_incompletas")
    if fmt == "seleccion_multiple" and any(not x[1] for x in alts) and not any(u.imagenes or u.dibujos for u in b.unidades):
        al.add("alternativas_incompletas")
    if fmt != "seleccion_multiple" and alts and partes(t, b.instruccion, alts) == "varias":
        al.add("varias_preguntas")
    if b.numero and re.search(rf"(?:^|[\n|])\s*{b.numero + 1}\s*[.)°-]+[^\d].{{15,}}", t):
        al.add("varias_preguntas")
    if len([u for u in b.unidades if not u.vacia]) > 40 or palabras(t) > 900:
        al.add("muy_largo")
    return sorted(al)
