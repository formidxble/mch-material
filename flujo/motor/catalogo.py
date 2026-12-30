"""Agrega al catálogo de la página los archivos nuevos que ya están en su carpeta definitiva."""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

from nucleo import banco
from revisor.principal import leer_drive_id

from . import base, pasos
from .base import Base

JSON = base.REPO / "public/data/banco-docente.json"
CSV = base.REPO / "data/bd/materiales.csv"
TIPO = {".docx": "doc", ".doc": "doc", ".odt": "doc", ".pptx": "ppt", ".xlsx": "xls", ".pdf": "pdf"}
CICLOS = [("Profesores", {"Profesores", "Transversal"}), ("1° Ciclo", {"Kínder", "1° Básico", "2° Básico", "3° Básico", "4° Básico"}),
          ("2° Ciclo", {"5° Básico", "6° Básico", "7° Básico", "8° Básico"}), ("Enseñanza Media", set())]


def catalogar(b: Base) -> tuple[int, int]:
    """Devuelve (agregados, sin enlace de Drive todavía). No guarda extractos del texto: suelen traer nombres de docentes."""
    d = json.loads(JSON.read_text("utf-8"))
    with open(CSV, encoding="utf-8", newline="") as f:
        lector = csv.DictReader(f)
        campos, filas = lector.fieldnames, list(lector)
    hay = {m[0] for m in d["materials"]}
    mat_idx = {m[0]: m for m in d["materials"]}
    csv_idx = {row["material_id"]: row for row in filas}
    archivos_dir = (base.drive() / "archivos").resolve()
    dic, n, actualizados, sin = d["dict"], 0, 0, 0

    def idx(k: str, v: str) -> int:
        if v not in dic[k]:
            dic[k].append(v)
        return dic[k].index(v)

    def fuente(a: dict) -> str:
        if re.search(r"marina de chile", base.texto_de(a["id"])[:3000], re.I):
            return "Docentes Colegio"
        if re.search(r"mineduc|agencia|deg_|escuelasarriba|aprendosinparar|bicentenario|piap", a["origen"], re.I):
            return "MINEDUC / Agencia"
        return "Preu / Ensayos" if re.search(r"ensayo|simce|paes|preu", a["origen"], re.I) else "Otra Organización"

    cob = {(c["curso"], c["asig"], c["unidad"]): c for c in d["coverage"]}
    for a in b.archivos("paso IN ('persona','listo') AND estado='ok'"):
        p = Path(a["ruta"])
        if not p.exists():
            continue
        if a["id"] in hay:
            try:
                p_res = p.resolve()
                nueva_ruta = "Material/" + str(p_res.relative_to(archivos_dir))
            except (OSError, ValueError):
                continue
            nueva_carpeta = leer_drive_id(str(p.parent)) or ""
            cambio = False
            row = csv_idx.get(a["id"])
            if row and row.get("ruta_actual") != nueva_ruta:
                row["ruta_actual"] = nueva_ruta
                cambio = True
            if nueva_carpeta and not nueva_carpeta.startswith("local"):
                if row and row.get("folder_id") != nueva_carpeta:
                    row["folder_id"] = nueva_carpeta
                    cambio = True
                mrow = mat_idx.get(a["id"])
                if mrow and mrow[4] != nueva_carpeta:
                    mrow[4] = nueva_carpeta
                    cambio = True
            if cambio:
                actualizados += 1
            continue
        if archivos_dir not in p.resolve().parents:         # aún no está en su carpeta definitiva: entra la próxima vez
            continue
        did, carpeta = leer_drive_id(str(p)), leer_drive_id(str(p.parent))
        if not did or did.startswith("local"):
            sin += 1
            continue
        oas = set(a["extra"].get("oas", []))
        if (banco.RAIZ / "documentos" / f"{a['id']}.json").exists():
            for x in pasos.actividades(a["id"]):
                o = pasos.oa_de(x)
                if o["origen"] not in ("", "sugerido") and not x.get("duda"):
                    oas.add(o["codigo"])
        oas = sorted(oas, key=lambda o: int(re.sub(r"\D", "", o) or 0))
        ciclo = next((c for c, s in CICLOS if a["curso"] in s), "Enseñanza Media")
        unidad, anio = a["unidad"] or "Transversal", int(a["extra"].get("anio") or a["actualizado"][:4])
        elect = a["curso"] == "Electivos"
        d["materials"].append([a["id"], did, p.name, TIPO.get(p.suffix.lower(), "pdf"), carpeta, anio, idx("ciclos", ciclo), idx("cursos", a["curso"]),
                               idx("asigs", a["asignatura"]), int(elect), idx("unidades", unidad), idx("tipos", a["tipo"]), oas, "", idx("fuentes", fuente(a)), ""])
        filas.append({**dict.fromkeys(campos, ""), "material_id": a["id"], "drive_file_id": did, "md5_checksum": a["md5"], "nombre_archivo": p.name,
                      "formato": TIPO.get(p.suffix.lower(), "pdf"), "url_drive": f"https://drive.google.com/file/d/{did}/view", "folder_id": carpeta,
                      "ruta_actual": "Material/" + str(p.resolve().relative_to(archivos_dir)), "anio": anio, "ciclo": ciclo, "curso": a["curso"],
                      "asignatura": a["asignatura"], "es_electivo": "SI" if elect else "NO", "unidad": unidad, "tipo_recurso": a["tipo"],
                      "fuente_origen": fuente(a), "oas_codigos": "; ".join(oas), "confianza_clasif": "alta", "estado_validacion": "importador"})
        c = cob.get((a["curso"], a["asignatura"], unidad))
        if c:
            c["mats"] += 1
            for o in c["oas"]:
                if o[0] in oas:
                    o[1], o[2] = 1, o[2] + 1
            c["cov"] = sum(o[1] for o in c["oas"])
            c["pct"] = round(100 * c["cov"] / c["tot"], 1) if c["tot"] else c["pct"]
        n += 1
    if n or actualizados:
        d["meta"]["totals"]["materiales"] = len(d["materials"])
        JSON.write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")), "utf-8")
        with open(CSV, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, campos, lineterminator="\r\n")
            w.writeheader()
            w.writerows(filas)
        if n:
            pasos._CAT.clear()
    return n, sin
