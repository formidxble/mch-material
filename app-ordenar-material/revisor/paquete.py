"""Genera el paquete compacto para la revisión semántica (con IA) y lo integra de vuelta.

Ahorro de tokens:
1. Solo documentos pedagógicos con texto legible.
2. Solo un representante por grupo de versiones (Fila A/B, copias 2025→2026).
3. Solo documentos aún no revisados (memoria por huella de contenido: incremental).
4. Texto comprimido: sin plantilla institucional repetida, sin líneas vacías de tabla,
   sin guiones bajos, con la Fila B omitida si es casi idéntica a la Fila A.
5. La IA recibe los hallazgos mecánicos ya resueltos y solo debe revisar lo semántico.
"""
from __future__ import annotations

import json
import os
import re
from collections import Counter

from .chequeos import _tokens
from .metadatos import catalogo, norm

INSTRUCCIONES = """# Revisión semántica de material docente — {lote}

Eres revisor/a de UTP. Cada ficha trae un documento ya revisado por reglas automáticas
(puntajes, numeración, OA vs catálogo, tildes, restos de IA, etc.). **No repitas** esos
hallazgos mecánicos: concéntrate en lo que requiere comprensión del contenido:

- `error_disciplinar`: errores conceptuales, alternativas con más de una respuesta correcta
  o ninguna, datos falsos, pautas con respuestas erróneas, enunciados ambiguos.
- `oa_incoherente`: las actividades/preguntas no evalúan el OA declarado, o evalúan
  contenidos de otro nivel/asignatura.
- Cualquier otra categoría (`plantilla_copypaste`, `estructura_rota`, `ortografia_redaccion`,
  `puntaje_inconsistente`) solo si es algo que las reglas claramente no detectaron.
- Si un hallazgo automático es un falso positivo, indica su `regla` en `descartar_locales`.

Severidad: `critico` si invalida el instrumento o enseña algo erróneo; `moderado` si
afecta la calidad pero el material es usable.

**Responde SOLO con un bloque ```jsonl``` con una línea JSON por ficha**, en este formato:

```jsonl
{{"id": "DOC-xxxxxxxx", "contenido_real": "1 frase que describe qué es realmente el documento", "hallazgos": [{{"categoria": "error_disciplinar", "severidad": "critico", "titulo": "…", "evidencia": "cita textual breve"}}], "descartar_locales": [], "recomendacion": "1-2 frases accionables"}}
```

Si el documento está bien, usa `"hallazgos": []`.

---
"""


def _ciclo(curso: str) -> str:
    if not curso:
        return ""
    if "Medio" in curso or curso == "Electivos":
        return "Enseñanza Media"
    if curso[0].isdigit():
        return "1° Ciclo" if int(curso[0]) <= 4 else "2° Ciclo"
    return curso


_RE_RUT = re.compile(r"\b\d{1,2}\.?\d{3}\.?\d{3}\s?-\s?[\dkK]\b")
_RE_MAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
_RE_FONO = re.compile(r"(?<!\d)(?:\+?56\s?)?9\s?\d{4}\s?\d{4}(?!\d)")


def anonimizar(s: str) -> str:
    s = _RE_RUT.sub("[RUT]", s)
    s = _RE_MAIL.sub("[correo]", s)
    return _RE_FONO.sub("[teléfono]", s)


def lineas_plantilla(docs: list[dict]) -> set[str]:
    """Líneas que se repiten en muchos documentos (logo, colegio, Nombre/Curso/Fecha…)."""
    frec = Counter()
    for d in docs:
        vistos = {norm(l) for l in d["_texto"].split("\n")[:40]}
        frec.update(vistos)
    umbral = max(3, int(len(docs) * 0.015))
    return {l for l, n in frec.items() if n >= umbral and not re.search(r"\boa\s*\d", l)}


def comprimir(texto: str, plantilla: set[str], max_chars: int) -> tuple[str, str]:
    notas = []
    out, prev = [], None
    for l in texto.split("\n"):
        s = l.strip()
        if not s or re.fullmatch(r"[|\s_.\-–—…•□]*", s):
            continue
        if norm(s) in plantilla:
            continue
        s = re.sub(r"_{3,}", "___", s)
        s = re.sub(r"\.{4,}", "…", s)
        s = re.sub(r"(\|\s*){2,}", "| ", s)
        if s == prev:
            continue
        out.append(s)
        prev = s
    # Fila B casi idéntica a Fila A → omitir
    idx = [i for i, l in enumerate(out) if re.match(r"(?i)^(fila|forma)\s*b\b", l) or re.search(r"(?i)\bfila\s*b\b", l[:60])]
    if idx and idx[0] > 10:
        a, b = out[:idx[0]], out[idx[0]:]
        sa = {norm(x) for x in a}
        sb = {norm(x) for x in b}
        if sb and len(sa & sb) / len(sb) > 0.5:
            notas.append(f"Fila B omitida ({len(b)} líneas, {len(sa & sb) * 100 // len(sb)}% idéntica a Fila A)")
            out = a
    txt = anonimizar("\n".join(out))
    if len(txt) > max_chars:
        cabeza = int(max_chars * 0.8)
        cola = max_chars - cabeza
        omit = len(txt) - max_chars
        txt = txt[:cabeza] + f"\n[… {omit} caracteres omitidos …]\n" + txt[-cola:]
        notas.append(f"texto recortado ({omit} caracteres omitidos del medio)")
    return txt, "; ".join(notas)


def ficha(d: dict, plantilla: set[str], max_chars: int) -> str:
    cat = catalogo()["catalogo"]
    ofi = cat.get(d["curso"], {}).get(d["asignatura"], {})
    oas_txt = []
    vistos = set()
    for o in d.get("oas_declarados", []):
        n = o["num"]
        if n in vistos:
            continue
        vistos.add(n)
        ref = cat.get(o.get("curso_anotado") or d["curso"], {}).get(d["asignatura"], {})
        if n in ref:
            oas_txt.append(f"- OA {n} oficial: {ref[n]['desc'][:260]}")
    texto, notas = comprimir(d["_texto"], plantilla, max_chars)
    loc = [h for h in d["hallazgos"] if h["severidad"] != "info"]
    partes = [
        f"### {d['id']} · {d['name']}",
        f"{d['curso'] or '¿curso?'} | {d['asignatura'] or '¿asignatura?'} | {d['unidad']} | {d['tipo']} | {d['anio']}"
        + (f" | {d['n_versiones']} versiones casi idénticas" if d.get("n_versiones", 1) > 1 else ""),
    ]
    if oas_txt:
        partes.append("OA citados (redacción oficial):\n" + "\n".join(oas_txt))
    elif not ofi:
        partes.append("(Sin catálogo de OA para este curso/asignatura)")
    if loc:
        partes.append("Ya detectado automáticamente (no repetir):\n" + "\n".join(
            f"- [{h['regla']}] {h['categoria']}/{h['severidad']}: {h['titulo']}" for h in loc))
    partes.append(f"Texto{' (' + notas + ')' if notas else ''}:\n```text\n{texto}\n```")
    return "\n".join(partes) + "\n"


def generar(docs: list[dict], salida: str, cache, lote_tamano: int = 12, max_chars: int = 6000,
            reenviar: bool = False) -> dict:
    carpeta = os.path.join(salida, "revision_semantica")
    os.makedirs(carpeta, exist_ok=True)
    for f in os.listdir(carpeta):
        if f.startswith("lote_") and f.endswith(".md"):
            os.remove(os.path.join(carpeta, f))
    con_texto = [d for d in docs if d["_texto"]]
    plantilla = lineas_plantilla(con_texto)
    candidatos = [d for d in docs if d["requiere_semantica"] and (reenviar or not cache.revisado(d["huella"]))]
    prioridad = {"Evaluación": 0, "Diagnóstico": 1, "Guía": 2, "Rúbrica": 3, "Taller/Actividad": 4, "Lectura": 5}
    sev = {"critico": 0, "moderado": 1, "limpio": 2}
    candidatos.sort(key=lambda d: (prioridad.get(d["tipo"], 9), sev[d["severity"]], -d["anio"], d["ruta"]))

    lotes, indice = [], {}
    chars_total = 0
    for i in range(0, len(candidatos), lote_tamano):
        grupo = candidatos[i:i + lote_tamano]
        nombre = f"lote_{len(lotes) + 1:03d}"
        cuerpo = INSTRUCCIONES.format(lote=nombre) + "\n".join(ficha(d, plantilla, max_chars) for d in grupo)
        with open(os.path.join(carpeta, nombre + ".md"), "w", encoding="utf-8") as f:
            f.write(cuerpo)
        chars_total += len(cuerpo)
        lotes.append(nombre)
        for d in grupo:
            indice[d["id"]] = {"lote": nombre, "huella": d["huella"], "ruta": d["ruta"]}
    with open(os.path.join(carpeta, "indice.json"), "w", encoding="utf-8") as f:
        json.dump(indice, f, ensure_ascii=False, indent=1)
    os.makedirs(os.path.join(carpeta, "respuestas"), exist_ok=True)
    sin_filtrar = sum(len(d["_texto"]) for d in con_texto) + 1200 * len(con_texto)
    return {
        "carpeta": carpeta, "lotes": len(lotes), "docs_en_paquete": len(candidatos),
        "tokens_estimados": chars_total // 4, "tokens_sin_filtrar": sin_filtrar // 4,
        "lineas_plantilla_omitidas": len(plantilla),
    }


# ----------------------------------------------------------- integración ---

def leer_respuestas(rutas: list[str]) -> list[dict]:
    out = []
    for r in rutas:
        archivos = [os.path.join(r, f) for f in sorted(os.listdir(r))] if os.path.isdir(r) else [r]
        for a in archivos:
            if not a.endswith((".jsonl", ".json", ".md", ".txt")):
                continue
            with open(a, encoding="utf-8") as f:
                for linea in f:
                    linea = linea.strip().rstrip(",")
                    if linea.startswith("{") and '"id"' in linea:
                        try:
                            out.append(json.loads(linea))
                        except json.JSONDecodeError:
                            print(f"⚠️  Línea inválida en {os.path.basename(a)}: {linea[:80]}…")
    return out


def integrar(salida: str, rutas: list[str], cache) -> int:
    indice_path = os.path.join(salida, "revision_semantica", "indice.json")
    if not os.path.exists(indice_path):
        raise SystemExit("No existe revision_semantica/indice.json; ejecuta primero 'revisar'.")
    indice = json.load(open(indice_path, encoding="utf-8"))
    n = 0
    for r in leer_respuestas(rutas):
        info = indice.get(r.get("id"))
        if not info:
            print(f"⚠️  ID desconocido: {r.get('id')}")
            continue
        for h in r.get("hallazgos", []):
            h.setdefault("severidad", "moderado")
            h["regla"] = "semantica"
            h["confianza"] = "ia"
        cache.guardar_semantica(info["huella"], r)
        n += 1
    cache.commit()
    return n
