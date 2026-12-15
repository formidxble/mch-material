#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Genera las tablas CSV y libros XLSX sanitizados dentro de `data/` para el
repositorio público `formidxble/mch-material`, combinando:
  - Los catálogos públicos del frontend (`public/data/banco-docente.json`,
    `public/data/estandares-oa.json`, `public/data/*.csv`)
  - Los libros exportados desde la carpeta raíz de Google Drive `mch-material`
    (ID: 1Glwq7I7BMc8FINIfLqglivgJFJgKlYLl)

Reglas estrictas de privacidad (PII/NEE):
  - NUNCA exporta la hoja `cuarentena_pii` de `BD_App_Banco_Material_UTP.xlsx`.
  - NUNCA exporta filas antiguas ya depuradas fuera de `public/data/banco-docente.json`.
  - NUNCA copia `BD_App_Banco_Material_UTP.xlsx` ni `Banco-Material.xlsx` crudos.
  - Los archivos binarios pedagógicos de `archivos/` (ID: 1xw20x9I5jbkHiRSrDEIB1PMBI3KTL_tu)
    se mantienen exclusivamente en Google Drive.

Para refrescar los insumos desde Google Drive antes de ejecutar este script:
  mkdir -p /tmp/drive_inspect
  gdrive readonly export 1aQTiajC3pWCTeO4XpfolpI-PNFCaE1i7_HoxOgJnY9Q /tmp/drive_inspect/OA_por_Unidad_MINEDUC.xlsx --format xlsx
  gdrive readonly export 13Qfmdt3EF6QjjIzHOx8p_GvhS92dinFT8nuyOfa0AE0 /tmp/drive_inspect/Banco-OA.xlsx --format xlsx
  gdrive readonly export 1oSpFEPllj4Jv_Nd5mgkcIc90_ag_ODi-JVGortwY-mI /tmp/drive_inspect/Matriz_Estandares_SIMCE_OA.xlsx --format xlsx
  gdrive readonly export 1DDTgro1I_IhDNF-6WQweCpauviX5j5jdVGNBsCvfe3E /tmp/drive_inspect/BD_App_Banco_Material_UTP.xlsx --format xlsx
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
PUBLIC_DATA = REPO_ROOT / "public" / "data"
DATA_DIR = REPO_ROOT / "data"

NS = {
    "m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
}
TEXT_TAG = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t"
REL_ID_ATTR = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"


def col_to_idx(ref: str) -> int:
    letters = "".join(ch for ch in ref if ch.isalpha())
    idx = 0
    for ch in letters:
        idx = idx * 26 + (ord(ch.upper()) - ord("A") + 1)
    return idx - 1


def clean_num_str(val: str, int_only: bool = False) -> str:
    s = val.strip()
    if int_only and re.fullmatch(r"-?\d+\.0+", s):
        return s.split(".", 1)[0]
    return val


def read_xlsx_sheet(
    xlsx_path: Path,
    sheet_name: str,
    header_row_num: int = 1,
    resolve_hyperlinks: bool = False,
    int_columns: set[int] | None = None,
) -> tuple[list[str], list[list[str]]]:
    """Lee una hoja de un .xlsx usando únicamente stdlib, resolviendo celdas dispersas e hipervínculos."""
    with zipfile.ZipFile(xlsx_path, "r") as z:
        shared: list[str] = []
        if "xl/sharedStrings.xml" in z.namelist():
            s_root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in s_root.findall("m:si", NS):
                shared.append("".join(t.text or "" for t in si.iter(TEXT_TAG)))

        wb = ET.fromstring(z.read("xl/workbook.xml"))
        rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
        rel_map = {rel.attrib["Id"]: rel.attrib["Target"] for rel in rels}

        target = ""
        for sh in wb.findall(".//m:sheet", NS):
            if sh.attrib.get("name") == sheet_name:
                rid = sh.attrib[REL_ID_ATTR]
                raw_target = rel_map[rid].lstrip("/")
                target = raw_target if raw_target.startswith("xl/") else f"xl/{raw_target}"
                break
        if not target:
            raise ValueError(f"No existe la hoja '{sheet_name}' en {xlsx_path}")

        ws_root = ET.fromstring(z.read(target))

        hyperlink_by_ref: dict[str, str] = {}
        if resolve_hyperlinks:
            ws_rels_path = target.replace("worksheets/", "worksheets/_rels/") + ".rels"
            ws_rel_map: dict[str, str] = {}
            if ws_rels_path in z.namelist():
                ws_rels = ET.fromstring(z.read(ws_rels_path))
                for rel in ws_rels:
                    ws_rel_map[rel.attrib["Id"]] = rel.attrib.get("Target", "")
            for hl in ws_root.findall(".//m:hyperlinks/m:hyperlink", NS):
                cell_ref = hl.attrib.get("ref", "")
                hl_rid = hl.attrib.get(REL_ID_ATTR, "")
                if cell_ref and hl_rid in ws_rel_map:
                    hyperlink_by_ref[cell_ref] = ws_rel_map[hl_rid]

        header: list[str] = []
        data_rows: list[list[str]] = []
        int_cols = int_columns or set()

        for row in ws_root.findall(".//m:sheetData/m:row", NS):
            rnum = int(row.attrib.get("r", "0") or 0)
            if rnum < header_row_num:
                continue
            cells: dict[int, str] = {}
            max_c = -1
            for c in row.findall("m:c", NS):
                ref = c.attrib.get("r", "")
                ci = col_to_idx(ref) if ref else (max_c + 1)
                max_c = max(max_c, ci)
                ctype = c.attrib.get("t")
                v = c.find("m:v", NS)
                is_el = c.find("m:is", NS)
                val = ""
                if ctype == "s" and v is not None and v.text is not None:
                    val = shared[int(v.text)]
                elif ctype == "inlineStr" and is_el is not None:
                    val = "".join(x.text or "" for x in is_el.iter(TEXT_TAG))
                elif v is not None and v.text is not None:
                    val = v.text
                if resolve_hyperlinks and ref in hyperlink_by_ref and val.strip() in {"Ver carpeta", "Abrir en Drive", "Abrir en Docs", "Abrir en Slides", "Abrir en Sheets"}:
                    val = hyperlink_by_ref[ref]
                if ci in int_cols:
                    val = clean_num_str(val, int_only=True)
                cells[ci] = val

            if max_c < 0:
                continue
            row_vals = [cells.get(i, "") for i in range(max_c + 1)]
            if not any(x.strip() for x in row_vals):
                continue
            if rnum == header_row_num:
                header = [h.strip() for h in row_vals]
            else:
                width = len(header) if header else len(row_vals)
                padded = (row_vals + [""] * width)[:width]
                data_rows.append(padded)

        if not header:
            raise ValueError(f"No se encontró encabezado en fila {header_row_num} de {xlsx_path}::{sheet_name}")
        return header, data_rows


def write_csv(path: Path, header: list[str], rows: list[list[Any]]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(rows)
    return len(rows)


def build_drive_url(drive_id: str, kind: str) -> str:
    if kind == "doc":
        return f"https://docs.google.com/document/d/{drive_id}/edit?rtpof=true&sd=true"
    if kind == "ppt":
        return f"https://docs.google.com/presentation/d/{drive_id}/edit?rtpof=true&sd=true"
    if kind == "xls":
        return f"https://docs.google.com/spreadsheets/d/{drive_id}/edit?rtpof=true&sd=true"
    return f"https://drive.google.com/file/d/{drive_id}/view"


def export_all(drive_exports_dir: Path) -> dict[str, int]:
    req_files = [
        "OA_por_Unidad_MINEDUC.xlsx",
        "Banco-OA.xlsx",
        "Matriz_Estandares_SIMCE_OA.xlsx",
        "BD_App_Banco_Material_UTP.xlsx",
    ]
    for fn in req_files:
        p = drive_exports_dir / fn
        if not p.exists():
            raise FileNotFoundError(
                f"Falta {p}. Exporta primero desde Google Drive usando los comandos documentados en el encabezado."
            )

    xlsx_mineduc = drive_exports_dir / "OA_por_Unidad_MINEDUC.xlsx"
    xlsx_banco_oa = drive_exports_dir / "Banco-OA.xlsx"
    xlsx_matriz = drive_exports_dir / "Matriz_Estandares_SIMCE_OA.xlsx"
    xlsx_bd = drive_exports_dir / "BD_App_Banco_Material_UTP.xlsx"

    with (PUBLIC_DATA / "banco-docente.json").open("r", encoding="utf-8") as f:
        banco = json.load(f)
    with (PUBLIC_DATA / "estandares-oa.json").open("r", encoding="utf-8") as f:
        estandares = json.load(f)

    counts: dict[str, int] = {}

    # 1. data/bases/
    h, r = read_xlsx_sheet(xlsx_mineduc, "OA por unidad", header_row_num=1)
    counts["bases/oa_por_unidad_mineduc.csv"] = write_csv(DATA_DIR / "bases" / "oa_por_unidad_mineduc.csv", h, r)

    h, r = read_xlsx_sheet(xlsx_mineduc, "Ejes (Bases Curriculares)", header_row_num=1, int_columns={2, 3})
    counts["bases/ejes_bases_curriculares.csv"] = write_csv(DATA_DIR / "bases" / "ejes_bases_curriculares.csv", h, r)

    h, r = read_xlsx_sheet(xlsx_bd, "oa_electivos_hc", header_row_num=1)
    counts["bases/oa_electivos_hc.csv"] = write_csv(DATA_DIR / "bases" / "oa_electivos_hc.csv", h, r)

    h, r = read_xlsx_sheet(xlsx_banco_oa, "Todos los OA (2663)", header_row_num=4, resolve_hyperlinks=True, int_columns={8})
    counts["bases/banco_oa_todos.csv"] = write_csv(DATA_DIR / "bases" / "banco_oa_todos.csv", h, r)

    # 2. data/relaciones/
    h, r = read_xlsx_sheet(xlsx_bd, "alias_asignaturas", header_row_num=1)
    counts["relaciones/alias_asignaturas.csv"] = write_csv(DATA_DIR / "relaciones" / "alias_asignaturas.csv", h, r)

    h, r = read_xlsx_sheet(xlsx_bd, "carpetas_drive", header_row_num=1)
    counts["relaciones/carpetas_drive.csv"] = write_csv(DATA_DIR / "relaciones" / "carpetas_drive.csv", h, r)

    # Índice de enriquecimiento de BD_App_Banco_Material_UTP SOLO para drive_file_id presentes en banco-docente.json
    bd_mat_hdr, bd_mat_rows = read_xlsx_sheet(xlsx_bd, "materiales", header_row_num=1, int_columns={10})
    bd_idx = {col: i for i, col in enumerate(bd_mat_hdr)}
    bd_by_drive_id: dict[str, dict[str, str]] = {}
    for row in bd_mat_rows:
        did = row[bd_idx["drive_file_id"]]
        if did:
            bd_by_drive_id[did] = {col: row[i] for col, i in bd_idx.items()}

    moa_hdr, moa_rows = read_xlsx_sheet(xlsx_bd, "material_oas", header_row_num=1)
    moa_idx = {col: i for i, col in enumerate(moa_hdr)}
    moa_by_pair: dict[tuple[str, str], tuple[str, str, str]] = {}
    for row in moa_rows:
        did = row[moa_idx["drive_file_id"]]
        oa_cod = row[moa_idx["oa_codigo"]].strip()
        if did and oa_cod:
            moa_by_pair[(did, oa_cod)] = (
                row[moa_idx["oa_key"]],
                row[moa_idx["tipo_match"]],
                row[moa_idx["justificacion_ia"]],
            )

    folder_route_by_id = {f["id"]: f.get("ruta", "") for f in banco.get("folders", []) if f.get("id")}
    d = banco["dict"]
    ciclos = d["ciclos"]
    cursos = d["cursos"]
    asigs = d["asigs"]
    unidades = d["unidades"]
    tipos = d["tipos"]
    fuentes = d.get("fuentes", [])

    mat_out_rows: list[list[Any]] = []
    moa_out_rows: list[list[Any]] = []

    for m in banco["materials"]:
        mat_id, drive_id, name, kind, folder_id, anio, ci, cui, ai, el, ui, ti, oas, extracto, *rest = m
        fi = rest[0] if len(rest) >= 1 else 0
        vg = rest[1] if len(rest) >= 2 else ""

        ciclo = ciclos[ci] if ci < len(ciclos) else ""
        curso = cursos[cui] if cui < len(cursos) else ""
        asig = asigs[ai] if ai < len(asigs) else ""
        unidad = unidades[ui] if ui < len(unidades) else ""
        tipo = tipos[ti] if ti < len(tipos) else ""
        fuente = fuentes[fi] if isinstance(fi, int) and fi < len(fuentes) else "Docentes Colegio"
        es_electivo = "SI" if el == 1 else "NO"

        bd_info = bd_by_drive_id.get(drive_id, {})
        md5 = bd_info.get("md5_checksum", "")
        ruta_actual = bd_info.get("ruta_actual") or (
            f"{folder_route_by_id[folder_id]}/{name}" if folder_id in folder_route_by_id else ""
        )
        confianza = bd_info.get("confianza", "alta" if oas else "media")
        estado_val = bd_info.get("estado_validacion", "integrado_catalogo")
        notas_ia = bd_info.get("notas_ia_utp", "")

        mat_out_rows.append([
            mat_id,
            drive_id,
            md5,
            name,
            kind,
            build_drive_url(drive_id, kind),
            folder_id,
            ruta_actual,
            anio,
            ciclo,
            curso,
            asig,
            es_electivo,
            unidad,
            tipo,
            fuente,
            "; ".join(oas),
            vg or "",
            extracto,
            confianza,
            estado_val,
            notas_ia,
        ])

        for oa_cod in oas:
            oa_c = str(oa_cod).strip()
            pair_info = moa_by_pair.get((drive_id, oa_c))
            if pair_info:
                oa_key, tipo_match, justif = pair_info
            else:
                oa_key = f"{ciclo}|{curso}|{asig}|{unidad}|{oa_c}"
                tipo_match = "catalogo_sanitizado"
                justif = "Asociación validada en catálogo banco-docente.json"
            moa_out_rows.append([
                mat_id,
                drive_id,
                oa_key,
                ciclo,
                curso,
                asig,
                unidad,
                oa_c,
                tipo_match,
                justif,
            ])

    counts["bd/materiales.csv"] = write_csv(
        DATA_DIR / "bd" / "materiales.csv",
        [
            "material_id",
            "drive_file_id",
            "md5_checksum",
            "nombre_archivo",
            "formato",
            "url_drive",
            "folder_id",
            "ruta_actual",
            "anio",
            "ciclo",
            "curso",
            "asignatura",
            "es_electivo",
            "unidad",
            "tipo_recurso",
            "fuente_origen",
            "oas_codigos",
            "grupo_version",
            "extracto_encabezado",
            "confianza_clasif",
            "estado_validacion",
            "notas_ia_utp",
        ],
        mat_out_rows,
    )

    counts["relaciones/material_oas_actual.csv"] = write_csv(
        DATA_DIR / "relaciones" / "material_oas_actual.csv",
        [
            "material_id",
            "drive_file_id",
            "oa_key",
            "ciclo",
            "curso",
            "asignatura",
            "unidad",
            "oa_codigo",
            "tipo_match",
            "justificacion_ia",
        ],
        moa_out_rows,
    )

    cov_rows: list[list[Any]] = []
    for c in banco["coverage"]:
        cubiertos = [oa for oa, cov_flag, _ in c["oas"] if cov_flag]
        faltantes = [oa for oa, cov_flag, _ in c["oas"] if not cov_flag]
        cov_rows.append([
            c["ciclo"],
            c["curso"],
            c["asig"],
            c["unidad"],
            c["tot"],
            c["cov"],
            c["pct"],
            c["mats"],
            ", ".join(cubiertos),
            ", ".join(faltantes),
        ])
    counts["relaciones/resumen_cobertura.csv"] = write_csv(
        DATA_DIR / "relaciones" / "resumen_cobertura.csv",
        [
            "ciclo",
            "curso",
            "asignatura",
            "unidad",
            "total_oa_mineduc",
            "oas_cubiertos",
            "porcentaje_cobertura",
            "total_materiales",
            "oas_cubiertos_lista",
            "oas_faltantes_detectados",
        ],
        cov_rows,
    )

    std_rows: list[list[Any]] = []
    for doc in estandares["docs"]:
        pts = doc.get("puntajes", {})
        for ind in doc["indicadores"]:
            std_rows.append([
                doc["docId"],
                doc["titulo"],
                doc["fileName"],
                doc["driveId"],
                doc["asignatura"],
                doc["cursoEvaluado"],
                doc["cobertura"],
                pts.get("elemental", ""),
                pts.get("adecuado", ""),
                ind["code"],
                ind["eje"],
                ind["tema"],
                ind["nivelMinimo"],
                ind.get("elemental") or "",
                ind.get("adecuado") or "",
                ind.get("avanzado") or "",
            ])
    counts["relaciones/catalogo_estandares_simce.csv"] = write_csv(
        DATA_DIR / "relaciones" / "catalogo_estandares_simce.csv",
        [
            "doc_id",
            "documento",
            "archivo_pdf",
            "drive_file_id",
            "asignatura",
            "curso_evaluado",
            "cobertura_tramo",
            "puntaje_elemental",
            "puntaje_adecuado",
            "codigo_indicador",
            "eje_simce",
            "tema",
            "nivel_minimo",
            "descriptor_elemental",
            "descriptor_adecuado",
            "descriptor_sobre_adecuado",
        ],
        std_rows,
    )

    # Copias exactas de matrices CSV generadas por build_estandares_matrix.py
    (DATA_DIR / "relaciones").mkdir(parents=True, exist_ok=True)
    shutil.copy2(PUBLIC_DATA / "matriz_estandares_oa_unidad.csv", DATA_DIR / "relaciones" / "cruce_oa_estandares.csv")
    with (DATA_DIR / "relaciones" / "cruce_oa_estandares.csv").open("r", encoding="utf-8", newline="") as f:
        counts["relaciones/cruce_oa_estandares.csv"] = max(0, sum(1 for _ in csv.reader(f)) - 1)

    shutil.copy2(PUBLIC_DATA / "plan_anual_por_estandares.csv", DATA_DIR / "relaciones" / "plan_anual_por_estandares.csv")
    with (DATA_DIR / "relaciones" / "plan_anual_por_estandares.csv").open("r", encoding="utf-8", newline="") as f:
        counts["relaciones/plan_anual_por_estandares.csv"] = max(0, sum(1 for _ in csv.reader(f)) - 1)

    h, r = read_xlsx_sheet(
        xlsx_matriz,
        "Resumen por Curso y Unidad",
        header_row_num=4,
        int_columns={9, 10, 11, 12, 17},
    )
    counts["relaciones/resumen_estandares_curso_unidad.csv"] = write_csv(
        DATA_DIR / "relaciones" / "resumen_estandares_curso_unidad.csv", h, r
    )

    h, r = read_xlsx_sheet(xlsx_matriz, "Pauta Diseño Guías", header_row_num=4)
    counts["relaciones/pauta_diseno_guias.csv"] = write_csv(
        DATA_DIR / "relaciones" / "pauta_diseno_guias.csv", h, r
    )

    # 3. data/bd/log_auditoria.csv
    h, r = read_xlsx_sheet(xlsx_bd, "log_auditoria", header_row_num=1)
    counts["bd/log_auditoria.csv"] = write_csv(DATA_DIR / "bd" / "log_auditoria.csv", h, r)

    # 4. data/xlsx/ — SOLO los 3 libros curriculares puros (0 PII)
    xlsx_out = DATA_DIR / "xlsx"
    xlsx_out.mkdir(parents=True, exist_ok=True)
    for src in (xlsx_mineduc, xlsx_banco_oa, xlsx_matriz):
        shutil.copy2(src, xlsx_out / src.name)
        counts[f"xlsx/{src.name}"] = src.stat().st_size

    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description="Exporta data/ sanitizada para formidxble/mch-material")
    parser.add_argument(
        "--drive-exports-dir",
        type=Path,
        default=Path("/tmp/drive_inspect"),
        help="Directorio con los .xlsx exportados desde Google Drive (default: /tmp/drive_inspect)",
    )
    args = parser.parse_args()
    counts = export_all(args.drive_exports_dir)
    print("=== Exportación data/ completada ===")
    for k, v in sorted(counts.items()):
        unit = "bytes" if k.startswith("xlsx/") else "filas"
        print(f"  {k}: {v:,} {unit}")


if __name__ == "__main__":
    main()
