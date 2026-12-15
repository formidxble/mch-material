"""Mesa de preparación de material descargado de internet antes de subir a Google Drive.

Toma archivos sueltos (sin estructura de carpetas), los analiza localmente sin tokens de IA,
propone clasificación (curso, asignatura, unidad, tipo, nombre limpio y ruta destino en Drive),
genera la carpeta ordenada + un paquete compacto `para_ia.md` para que una IA confirme la
ubicación y haga la revisión semántica, y permite aplicar la respuesta JSONL de la IA para
reubicar/renombrar automáticamente los archivos locales.
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import shutil
import time
from collections import Counter

from .chequeos import revisar, severidad_doc
from .extraer import EXTENSIONES, extraer
from .metadatos import catalogo, inferir, norm
from .paquete import anonimizar, comprimir, lineas_plantilla

PROMPT_ORDENAR_IA = """# Preparación y revisión semántica de material nuevo para Google Drive

Estos archivos fueron descargados de internet y pre-procesados localmente (sin IA).
Para cada ficha te entrego:
- La clasificación propuesta automáticamente (curso, asignatura, unidad, tipo, ruta en Drive y nombre limpio).
- Los OA detectados y los hallazgos mecánicos ya encontrados (puntajes, estructura, tildes, etc.).
- El texto comprimido y anonimizado del documento.

Tu tarea por cada ficha:
1. **Confirmar o corregir la clasificación** (`curso`, `asignatura`, `unidad`, `tipo`, `nombre_sugerido` en formato `YYYY-MM-DD_Tema claro.ext`).
   - Usa nombres oficiales de curso (`1° Básico`..`8° Básico`, `1° Medio`..`4° Medio`, `Kínder`, `Electivos`, `Transversal`) y unidad (`Unidad 1`..`Unidad 4` o `Transversal`).
2. **Revisión semántica breve** (no repitas hallazgos mecánicos ya listados):
   - `error_disciplinar`: errores conceptuales, alternativas ambiguas/dobles, datos falsos.
   - `oa_incoherente`: el contenido no evalúa el OA declarado o corresponde a otro nivel.
   - `apto_drive`: `true` si el material sirve para el banco (aunque requiera ajustes menores), `false` si conviene descartarlo (basura, incompleto, PII grave, inservible).

**Responde SOLO con un bloque ```jsonl``` con una línea JSON por archivo:**

```jsonl
{{"id": "PREP-xxxxxxxx", "curso": "7° Básico", "asignatura": "Matemática", "unidad": "Unidad 1", "tipo": "Guía", "nombre_sugerido": "2026-12-08_Guia Fracciones y Decimales.docx", "apto_drive": true, "contenido_real": "1 frase describiendo el material", "hallazgos": [{{"categoria": "error_disciplinar", "severidad": "critico", "titulo": "…", "evidencia": "cita breve"}}], "recomendacion": "1 frase accionable"}}
```

---
"""


def limpiar_nombre(nombre: str, tipo: str = "", fecha_str: str = "") -> str:
    """Normaliza un nombre de archivo descargado de internet a `YYYY-MM-DD_Nombre limpio.ext`."""
    base, ext = os.path.splitext(nombre)
    ext = ext.lower()
    # Extraer fecha si ya trae una al principio
    m = re.match(r"^(20\d{2}[-_.]\d{2}[-_.]\d{2})[\s_\-.]+(.*)$", base)
    if m:
        fecha = m.group(1).replace("_", "-").replace(".", "-")
        cuerpo = m.group(2)
    else:
        fecha = fecha_str or time.strftime("%Y-%m-%d")
        cuerpo = base
    # Quitar basura típica de descargas de internet
    cuerpo = re.sub(r"\(\s*\d+\s*\)$", "", cuerpo)  # " (1)", " (2)"
    cuerpo = re.sub(r"(?i)^(copia\s+de\s+|copy\s+of\s+|descarga\s*[-_]?\s*)", "", cuerpo)
    cuerpo = re.sub(r"(?i)\.(docx|doc|pdf|pptx)$", "", cuerpo)  # doble extensión ".docx.pdf"
    cuerpo = re.sub(r"[_]+", " ", cuerpo)
    cuerpo = re.sub(r"[/\\:*?\"<>|]", " ", cuerpo)
    cuerpo = re.sub(r"\s{2,}", " ", cuerpo).strip(" -._")
    if not cuerpo:
        cuerpo = tipo or "Material"
    # Limitar longitud razonable
    if len(cuerpo) > 95:
        cuerpo = cuerpo[:95].rstrip(" -._")
    return f"{fecha}_{cuerpo}{ext}"


def ruta_drive_sugerida(curso: str, asignatura: str, unidad: str) -> str:
    """Devuelve la ruta relativa exacta dentro de `mch-material/`."""
    if not curso or not asignatura:
        return "archivos x ubicar"
    if curso == "Transversal":
        return os.path.join("archivos", "Transversal y Gestión", asignatura)
    if unidad and unidad != "Transversal":
        return os.path.join("archivos", curso, asignatura, unidad)
    return os.path.join("archivos", curso, asignatura)


def inferir_unidad_por_oa(curso: str, asignatura: str, oas: list[dict]) -> str:
    """Si los OA declarados existen en el catálogo MINEDUC, deduce la unidad más frecuente."""
    if not curso or not asignatura or not oas:
        return ""
    ofi = catalogo()["catalogo"].get(curso, {}).get(asignatura, {})
    if not ofi:
        return ""
    cont = Counter()
    for o in oas:
        e = ofi.get(o["num"])
        if e:
            for u in e.get("unidades", []):
                cont[u] += 1
    if not cont:
        return ""
    return cont.most_common(1)[0][0]


def analizar_archivo(path: str, nombre_original: str | None = None, diccionario=None,
                     drive_id: str = "", drive_parents: list[str] | None = None,
                     google_nativo: bool = False) -> dict:
    """Analiza un archivo individual (local o descargado desde Drive) sin usar IA."""
    nombre = nombre_original or os.path.basename(path)
    doc = extraer(path)
    meta = inferir(nombre, doc.texto)
    res = revisar(doc.texto, meta, nombre, doc.estado, diccionario)

    # Si no se detectó unidad desde el nombre, intentar deducirla por los OA MINEDUC
    if (not meta["unidad"] or meta["unidad"] == "Transversal") and res["oas_declarados"]:
        u_oa = inferir_unidad_por_oa(meta["curso"], meta["asignatura"], res["oas_declarados"])
        if u_oa:
            meta["unidad"] = u_oa

    st = os.stat(path)
    fecha_str = time.strftime("%Y-%m-%d")
    nombre_limpio = limpiar_nombre(nombre, meta["tipo"], fecha_str)
    ruta_dest = ruta_drive_sugerida(meta["curso"], meta["asignatura"], meta["unidad"])

    # Confianza de clasificación automática
    if meta["curso"] and meta["asignatura"] and doc.estado == "ok":
        confianza = "alta" if meta["unidad"] != "Transversal" else "media"
    else:
        confianza = "revisar"

    # Detectar si tiene PII crítico para alertar antes de subir a Drive
    tiene_pii = any(h["categoria"] == "pii_nee" and h["severidad"] == "critico" for h in res["hallazgos"])

    clave_id = f"drive:{drive_id}" if drive_id else f"{path}:{st.st_size}:{st.st_mtime}"
    uid = hashlib.sha1(clave_id.encode()).hexdigest()[:8]
    return {
        "id": f"PREP-{uid}",
        "origen": os.path.abspath(path),
        "drive_id": drive_id,
        "drive_parents": list(drive_parents or []),
        "google_nativo": google_nativo,
        "nombre_original": nombre,
        "nombre_limpio": nombre_limpio,
        "ext": os.path.splitext(nombre)[1].lower(),
        "tam_kb": round(st.st_size / 1024, 1),
        "curso": meta["curso"],
        "asignatura": meta["asignatura"],
        "unidad": meta["unidad"] or "Transversal",
        "tipo": meta["tipo"],
        "anio": meta["anio"] or int(time.strftime("%Y")),
        "docente": meta["docente"],
        "ruta_drive": ruta_dest,
        "confianza": confianza,
        "estado": doc.estado,
        "estado_detalle": doc.detalle,
        "n_caracteres": len(doc.texto),
        "imagenes": doc.imagenes,
        "paginas": doc.paginas,
        "tiene_pii": tiene_pii,
        "incluir": not tiene_pii and doc.estado not in ("error", "sin_soporte"),
        "extracto": anonimizar(doc.texto[:900]),
        **res,
        "_texto": doc.texto,
    }


def _ficha_preparacion(item: dict, plantilla: set[str], max_chars: int) -> str:
    cat = catalogo()["catalogo"]
    oas_txt = []
    vistos = set()
    for o in item.get("oas_declarados", []):
        n = o["num"]
        if n in vistos:
            continue
        vistos.add(n)
        ref = cat.get(item["curso"], {}).get(item["asignatura"], {})
        if n in ref:
            oas_txt.append(f"- OA {n} oficial: {ref[n]['desc'][:240]}")
    texto, notas = comprimir(item.get("_texto", ""), plantilla, max_chars)
    loc = [h for h in item.get("hallazgos", []) if h.get("severidad") != "info"]
    partes = [
        f"### {item['id']} · {item['nombre_original']}",
        f"- Propuesta local ({item['confianza']}): `{item['ruta_drive']}/{item['nombre_limpio']}`",
        f"- Metadatos propuestos: Curso={item['curso'] or '(sin detectar)'} | Asignatura={item['asignatura'] or '(sin detectar)'} | Unidad={item['unidad']} | Tipo={item['tipo']}",
    ]
    if oas_txt:
        partes.append("- OA citados:\n" + "\n".join(oas_txt))
    if loc:
        partes.append("- Ya detectado localmente (no repetir):\n" + "\n".join(
            f"  - [{h['regla']}] {h['categoria']}/{h['severidad']}: {h['titulo']}" for h in loc))
    partes.append(f"Texto{' (' + notas + ')' if notas else ''}:\n```text\n{texto}\n```")
    return "\n".join(partes) + "\n"


def _evitar_colision(path: str) -> str:
    if not os.path.exists(path):
        return path
    base, ext = os.path.splitext(path)
    i = 2
    while os.path.exists(f"{base}_{i}{ext}"):
        i += 1
    return f"{base}_{i}{ext}"


def exportar_paquete(items: list[dict], destino: str, solo_incluidos: bool = True,
                     max_chars: int = 5000, copiar_archivos: bool = True) -> dict:
    """Crea la carpeta ordenada lista para subir a Drive + `para_ia.md` + `manifiesto.json` + CSV."""
    elegidos = [it for it in items if (it.get("incluir", True) or not solo_incluidos)]
    os.makedirs(destino, exist_ok=True)
    con_texto = [it for it in elegidos if it.get("_texto")]
    plantilla = lineas_plantilla(con_texto) if len(con_texto) >= 4 else set()

    manifiesto = []
    fichas = []
    chars_bruto = 0
    copiados = 0

    for it in elegidos:
        ruta_rel_dir = ruta_drive_sugerida(it.get("curso", ""), it.get("asignatura", ""), it.get("unidad", "Transversal"))
        nombre_dest = it.get("nombre_limpio") or it["nombre_original"]
        # Asegurar extensión correcta
        ext_orig = os.path.splitext(it["nombre_original"])[1].lower()
        if ext_orig and not nombre_dest.lower().endswith(ext_orig):
            nombre_dest += ext_orig
        it["ruta_drive"] = ruta_rel_dir
        dest_dir = os.path.join(destino, ruta_rel_dir)
        dest_abs = os.path.join(dest_dir, nombre_dest)
        if copiar_archivos and os.path.exists(it["origen"]):
            os.makedirs(dest_dir, exist_ok=True)
            dest_abs = _evitar_colision(dest_abs)
            shutil.copy2(it["origen"], dest_abs)
            copiados += 1
        rel_final = os.path.relpath(dest_abs, destino)
        manifiesto.append({
            "id": it["id"],
            "archivo_preparado": rel_final,
            "nombre_original": it["nombre_original"],
            "nombre_limpio": os.path.basename(dest_abs),
            "ruta_drive": ruta_rel_dir,
            "curso": it.get("curso", ""),
            "asignatura": it.get("asignatura", ""),
            "unidad": it.get("unidad", "Transversal"),
            "tipo": it.get("tipo", ""),
            "confianza": it.get("confianza", "revisar"),
            "severity": it.get("severity", "limpio"),
            "estado": it.get("estado", "ok"),
            "oas": sorted({f"OA {o['num']}" for o in it.get("oas_declarados", [])}),
            "hallazgos": it.get("hallazgos", []),
        })
        if it.get("_texto"):
            chars_bruto += len(it["_texto"]) + 1000
            fichas.append(_ficha_preparacion(it, plantilla, max_chars))

    paquete_md = PROMPT_ORDENAR_IA + "\n".join(fichas)
    md_path = os.path.join(destino, "para_ia.md")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(paquete_md)

    man_path = os.path.join(destino, "manifiesto.json")
    with open(man_path, "w", encoding="utf-8") as f:
        json.dump({"generado": time.strftime("%Y-%m-%d %H:%M"), "destino": destino, "items": manifiesto},
                  f, ensure_ascii=False, indent=2)

    csv_path = os.path.join(destino, "resumen_preparacion.csv")
    with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
        campos = ["id", "confianza", "severity", "curso", "asignatura", "unidad", "tipo",
                  "nombre_original", "archivo_preparado", "oas", "hallazgos_resumen"]
        w = csv.DictWriter(f, fieldnames=campos)
        w.writeheader()
        for m in manifiesto:
            hs = [h for h in m["hallazgos"] if h.get("severidad") != "info"]
            w.writerow({
                "id": m["id"], "confianza": m["confianza"], "severity": m["severity"],
                "curso": m["curso"], "asignatura": m["asignatura"], "unidad": m["unidad"],
                "tipo": m["tipo"], "nombre_original": m["nombre_original"],
                "archivo_preparado": m["archivo_preparado"], "oas": ", ".join(m["oas"]),
                "hallazgos_resumen": " | ".join(f"[{h['severidad'].upper()}] {h['titulo']}" for h in hs),
            })

    return {
        "destino": destino,
        "total_preparados": len(manifiesto),
        "copiados": copiados,
        "para_ia": md_path,
        "manifiesto": man_path,
        "csv": csv_path,
        "tokens_estimados": len(paquete_md) // 4,
        "tokens_sin_filtrar": chars_bruto // 4,
    }


def aplicar_decision_ia(carpeta_preparada: str, texto_jsonl: str) -> dict:
    """Lee la respuesta JSONL de la IA y reubica/renombra los archivos en `carpeta_preparada`."""
    man_path = os.path.join(carpeta_preparada, "manifiesto.json")
    if not os.path.exists(man_path):
        raise FileNotFoundError(f"No se encontró manifiesto.json en {carpeta_preparada}")
    man = json.load(open(man_path, encoding="utf-8"))
    por_id = {m["id"]: m for m in man["items"]}

    movidos, descartados, actualizados, errores = 0, 0, 0, []
    for linea in texto_jsonl.splitlines():
        linea = linea.strip().rstrip(",")
        if not (linea.startswith("{") and '"id"' in linea):
            continue
        try:
            r = json.loads(linea)
        except json.JSONDecodeError:
            errores.append(f"Línea JSON inválida: {linea[:60]}…")
            continue
        m = por_id.get(r.get("id"))
        if not m:
            errores.append(f"ID no encontrado en manifiesto: {r.get('id')}")
            continue
        actualizados += 1
        src = os.path.join(carpeta_preparada, m["archivo_preparado"])
        apto = r.get("apto_drive", True)
        curso = r.get("curso") or m["curso"]
        asig = r.get("asignatura") or m["asignatura"]
        unidad = r.get("unidad") or m["unidad"]
        tipo = r.get("tipo") or m["tipo"]
        nombre = r.get("nombre_sugerido") or m["nombre_limpio"]
        ext = os.path.splitext(m["nombre_limpio"])[1]
        if ext and not nombre.lower().endswith(ext.lower()):
            nombre += ext
        nombre = re.sub(r"[/\\:*?\"<>|]", " ", nombre).strip()

        nueva_dir = "_descartados_por_IA" if not apto else ruta_drive_sugerida(curso, asig, unidad)
        dst_dir = os.path.join(carpeta_preparada, nueva_dir)
        dst = os.path.join(dst_dir, nombre)
        if os.path.exists(src) and os.path.abspath(src) != os.path.abspath(dst):
            os.makedirs(dst_dir, exist_ok=True)
            dst = _evitar_colision(dst)
            shutil.move(src, dst)
            m["archivo_preparado"] = os.path.relpath(dst, carpeta_preparada)
            if not apto:
                descartados += 1
            else:
                movidos += 1
        m["curso"], m["asignatura"], m["unidad"], m["tipo"] = curso, asig, unidad, tipo
        m["nombre_limpio"] = os.path.basename(m["archivo_preparado"])
        m["ruta_drive"] = nueva_dir
        m["apto_drive"] = apto
        m["contenido_real"] = r.get("contenido_real", "")
        m["recomendacion"] = r.get("recomendacion", "")
        if r.get("hallazgos"):
            for h in r["hallazgos"]:
                h.setdefault("severidad", "moderado")
                h["regla"] = "semantica"
                h["confianza"] = "ia"
            m["hallazgos"] = [h for h in m["hallazgos"] if h.get("confianza") != "ia"] + r["hallazgos"]
            m["severity"] = severidad_doc(m["hallazgos"])

    with open(man_path, "w", encoding="utf-8") as f:
        json.dump(man, f, ensure_ascii=False, indent=2)
    return {"actualizados": actualizados, "movidos": movidos, "descartados": descartados, "errores": errores}


def generar_prompt_ia(items: list[dict], max_chars: int = 5000) -> str:
    """Genera el texto compacto `para_ia.md` directo desde la bandeja en memoria."""
    elegidos = [it for it in items if it.get("incluir", True) and it.get("_texto")]
    plantilla = lineas_plantilla(elegidos) if len(elegidos) >= 4 else set()
    return PROMPT_ORDENAR_IA + "\n".join(_ficha_preparacion(it, plantilla, max_chars) for it in elegidos)


def aplicar_decision_ia_en_bandeja(items_por_id: dict[str, dict], texto_jsonl: str) -> dict:
    """Aplica las correcciones JSONL de la IA directamente sobre los items de la bandeja."""
    actualizados, descartados, errores = 0, 0, []
    for linea in texto_jsonl.splitlines():
        linea = linea.strip().rstrip(",")
        if not (linea.startswith("{") and '"id"' in linea):
            continue
        try:
            r = json.loads(linea)
        except json.JSONDecodeError:
            errores.append(f"Línea JSON inválida: {linea[:60]}…")
            continue
        it = items_por_id.get(r.get("id"))
        if not it:
            continue
        actualizados += 1
        if r.get("curso"):
            it["curso"] = r["curso"]
        if r.get("asignatura"):
            it["asignatura"] = r["asignatura"]
        if r.get("unidad"):
            it["unidad"] = r["unidad"]
        if r.get("tipo"):
            it["tipo"] = r["tipo"]
        if r.get("nombre_sugerido"):
            nombre = re.sub(r"[/\\:*?\"<>|]", " ", r["nombre_sugerido"]).strip()
            ext = os.path.splitext(it["nombre_limpio"])[1]
            if ext and not nombre.lower().endswith(ext.lower()):
                nombre += ext
            it["nombre_limpio"] = nombre
        if "apto_drive" in r and not r["apto_drive"]:
            it["incluir"] = False
            descartados += 1
        it["ruta_drive"] = ruta_drive_sugerida(it["curso"], it["asignatura"], it["unidad"])
        it["confianza"] = "alta" if (it["curso"] and it["asignatura"]) else "revisar"
        it["contenido_real"] = r.get("contenido_real", "")
        it["recomendacion"] = r.get("recomendacion", "")
        if r.get("hallazgos"):
            for h in r["hallazgos"]:
                h.setdefault("severidad", "moderado")
                h["regla"] = "semantica"
                h["confianza"] = "ia"
            it["hallazgos"] = [h for h in it["hallazgos"] if h.get("confianza") != "ia"] + r["hallazgos"]
            it["severity"] = severidad_doc(it["hallazgos"])
    return {"actualizados": actualizados, "descartados": descartados, "errores": errores}

