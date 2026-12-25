"""Genera el panel interactivo y privado de resultados DIA y SIMCE, sin usar IA.

Lee `public/data/simce-2025.json` y `<banco privado>/evaluaciones/dia.json`, los cruza con el
catálogo curricular MINEDUC, los Estándares SIMCE, los materiales en Drive y el banco local
de bloques, y escribe un HTML autónomo fuera del repositorio público.

Uso:
  python3 evaluaciones/panel.py             -> <banco privado>/evaluaciones/panel-dia-simce.html
  python3 evaluaciones/panel.py --abrir     -> genera y abre el panel en el navegador
  python3 evaluaciones/panel.py --t3        -> <banco privado>/evaluaciones/panel-resumen-t3.html
  python3 evaluaciones/panel.py --demo      -> genera usando datos sintéticos de prueba
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import re
import statistics
import sys
import webbrowser
from collections import Counter, defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PRIVADO_POR_DEFECTO = Path(os.environ.get("BLOQUES_DIR") or REPO.parent / "mch-bloques-privado")
SIMCE_POR_DEFECTO = REPO / "public" / "data" / "simce-2025.json"
PLANTILLA_COMPLETA = Path(__file__).resolve().parent / "plantilla.html"
PLANTILLA_T3 = Path(__file__).resolve().parent / "plantilla_t3.html"
MARCADOR_DATOS = "/*__DATOS_PANEL__*/{}"

ORDEN_CURSOS = [
    "1° Básico",
    "2° Básico",
    "3° Básico",
    "4° Básico",
    "5° Básico",
    "6° Básico",
    "7° Básico",
    "8° Básico",
    "1° Medio",
    "2° Medio",
]
_IDX_CURSO = {c: i for i, c in enumerate(ORDEN_CURSOS)}

ORDEN_ASIG = [
    "Lenguaje y Comunicación",
    "Lengua y Literatura",
    "Lectura",
    "Matemática",
    "Historia, Geografía y Ciencias Sociales",
    "Historia",
    "Ciencias Naturales",
    "Inglés",
]
_IDX_ASIG = {a: i for i, a in enumerate(ORDEN_ASIG)}

_PRIORIDAD_VINCULO = {
    "Directo": 0,
    "Progresión a Directo": 1,
    "Indirecto": 2,
}
_PRIORIDAD_MATERIAL = {
    "Evaluación": 0,
    "Guía": 1,
    "Diagnóstico": 2,
    "Taller/Actividad": 3,
}
_PRIORIDAD_ORIGEN_OA = {
    "validado": 0,
    "persona": 0,
    "declarado": 1,
    "ia": 2,
    "catalogo": 3,
}
_ORIGEN_OA_VALIDO = set(_PRIORIDAD_ORIGEN_OA)
_ABREV_ASIG = {
    "Lenguaje y Comunicación": "LEN",
    "Lengua y Literatura": "LEN",
    "Matemática": "MAT",
    "Historia, Geografía y Ciencias Sociales": "HIS",
    "Ciencias Naturales": "CIE",
    "Inglés": "ING",
}
_DRIVE_PREFIJO = "https://drive.google.com/"
_CLAVES_DIA = (
    "curso",
    "letra",
    "asignatura",
    "periodo",
    "anio",
    "estudiantes",
    "niveles",
    "avanza",
    "ejes",
    "oa",
    "preguntas",
)


def _ahora_iso() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def _oa_num(codigo: str) -> int:
    m = re.search(r"\d+", str(codigo))
    return int(m.group(0)) if m else 999


def _es_numero(val) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool)


def _recortar(texto: str, largo: int) -> str:
    limpio = re.sub(r"\s+", " ", str(texto or "")).strip()
    if len(limpio) <= largo:
        return limpio
    return limpio[: largo - 1].rstrip() + "…"


def _orden_curso(curso: str) -> int:
    return _IDX_CURSO.get(curso, 99)


def _orden_asig(asig: str) -> int:
    return _IDX_ASIG.get(asig, 99)


def ciclo_de(curso: str) -> str:
    if curso in ("1° Básico", "2° Básico", "3° Básico", "4° Básico"):
        return "1° Ciclo"
    if curso in ("5° Básico", "6° Básico", "7° Básico", "8° Básico"):
        return "2° Ciclo"
    return "Enseñanza Media"


def asignatura_simce_a_dia(curso: str, asig_simce: str) -> str:
    if asig_simce == "Lectura":
        if curso in ("1° Básico", "2° Básico", "3° Básico", "4° Básico", "5° Básico", "6° Básico"):
            return "Lenguaje y Comunicación"
        return "Lengua y Literatura"
    if asig_simce == "Historia":
        return "Historia, Geografía y Ciencias Sociales"
    return asig_simce


def asignatura_dia_a_simce(asig_dia: str) -> str:
    if asig_dia in ("Lenguaje y Comunicación", "Lengua y Literatura"):
        return "Lectura"
    if asig_dia == "Historia, Geografía y Ciencias Sociales":
        return "Historia"
    return asig_dia


def _abrev_curso(curso: str) -> str:
    m = re.match(r"(\d+)°\s*(Básico|Medio)", curso)
    if not m:
        return re.sub(r"\W+", "", curso)[:4].upper()
    return f"{m.group(1)}{'B' if m.group(2) == 'Básico' else 'M'}"


def _id_informe(curso: str, letra: str, asig: str) -> str:
    ab = _ABREV_ASIG.get(asig) or re.sub(r"\W+", "", asig)[:3].upper()
    return f"{_abrev_curso(curso)}-{letra}-{ab}"


def _leer_json(ruta: Path | None, defecto=None):
    if ruta is None or not ruta.exists():
        return defecto
    return json.loads(ruta.read_text(encoding="utf-8"))


def cargar_catalogo_oa(repo: Path) -> dict[tuple[str, str, str], dict]:
    ruta = repo / "data" / "bases" / "oa_por_unidad_mineduc.csv"
    if not ruta.exists():
        return {}
    out: dict[tuple[str, str, str], dict] = {}
    with ruta.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            curso = (row.get("Curso") or "").strip()
            asig = (row.get("Asignatura") or "").strip()
            oa = (row.get("OA") or "").strip()
            if not (curso and asig and oa):
                continue
            key = (curso, asig, oa)
            entry = out.setdefault(
                key,
                {
                    "desc": re.sub(r"\s+", " ", (row.get("Objetivo de Aprendizaje") or "")).strip(),
                    "eje": (row.get("Eje (Bases Curriculares)") or "").strip(),
                    "unidades": [],
                },
            )
            unidad = (row.get("Unidad") or "").strip()
            if unidad and unidad not in entry["unidades"]:
                entry["unidades"].append(unidad)
    return out


def cargar_estandares(repo: Path) -> dict[tuple[str, str, str], list[dict]]:
    ruta = repo / "data" / "relaciones" / "cruce_oa_estandares.csv"
    if not ruta.exists():
        return {}
    agrupado: dict[tuple[str, str, str], dict[str, dict]] = defaultdict(dict)
    with ruta.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            curso = (row.get("Curso") or "").strip()
            asig = (row.get("Asignatura") or "").strip()
            oa = (row.get("OA") or "").strip()
            codigo = (row.get("Código Estándar") or "").strip()
            if not (curso and asig and oa and codigo):
                continue
            key = (curso, asig, oa)
            vinculo = (row.get("Tipo de Vínculo") or "").strip()
            previo = agrupado[key].get(codigo)
            if previo and _PRIORIDAD_VINCULO.get(previo["vinculo"], 9) <= _PRIORIDAD_VINCULO.get(vinculo, 9):
                continue
            agrupado[key][codigo] = {
                "codigo": codigo,
                "doc": (row.get("Documento Estándares SIMCE") or "").strip(),
                "vinculo": vinculo,
                "eje": (row.get("Dimensión / Eje Estándar") or "").strip(),
                "tema": (row.get("Tema del Estándar") or "").strip(),
                "elemental": _recortar(row.get("Requisito Mínimo Elemental (Inicio / Nivelación)") or "", 220),
                "adecuado": _recortar(row.get("Requisito Mínimo Adecuado (Meta Guía / Evaluación)") or "", 240),
            }
    out: dict[tuple[str, str, str], list[dict]] = {}
    for key, mapa in agrupado.items():
        ordenados = sorted(
            mapa.values(),
            key=lambda e: (_PRIORIDAD_VINCULO.get(e["vinculo"], 9), e["codigo"]),
        )
        out[key] = ordenados[:4]
    return out


def cargar_materiales(repo: Path) -> dict[tuple[str, str, str], dict]:
    ruta = repo / "data" / "bd" / "materiales.csv"
    if not ruta.exists():
        return {}
    crudo: dict[tuple[str, str, str], list[dict]] = defaultdict(list)
    with ruta.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            curso = (row.get("curso") or "").strip()
            asig = (row.get("asignatura") or "").strip()
            oas = set(re.findall(r"OA \d+", row.get("oas_codigos") or ""))
            if not (curso and asig and oas):
                continue
            url = (row.get("url_drive") or "").strip()
            item = {
                "nombre": (row.get("nombre_archivo") or "").strip(),
                "tipo": (row.get("tipo_recurso") or "").strip(),
                "unidad": (row.get("unidad") or "").strip(),
                "url": url if url.startswith(_DRIVE_PREFIJO) else "",
            }
            for oa in oas:
                crudo[(curso, asig, oa)].append(item)
    out: dict[tuple[str, str, str], dict] = {}
    for key, items in crudo.items():
        muestra = sorted(
            items,
            key=lambda m: (_PRIORIDAD_MATERIAL.get(m["tipo"], 9), m["nombre"].lower()),
        )[:8]
        out[key] = {"total": len(items), "muestra": muestra}
    return out


def cargar_bloques(raiz_privada: Path) -> Counter:
    """Cuenta ítems/actividades únicos del banco local con OA no sugerido, aplicando decisiones.json."""
    conteo: Counter = Counter()
    docs_dir = raiz_privada / "documentos"
    if not docs_dir.is_dir():
        return conteo
    dec_data = _leer_json(raiz_privada / "decisiones.json", {}) or {}
    dec_bloques = dec_data.get("bloques") if isinstance(dec_data, dict) else {}
    if not isinstance(dec_bloques, dict):
        dec_bloques = {}

    for p in sorted(docs_dir.glob("*.json")):
        try:
            doc = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        curso = doc.get("curso") or ""
        asig = doc.get("asignatura") or ""
        if not (curso and asig):
            continue
        for b in doc.get("bloques") or []:
            x = dict(b)
            override = dec_bloques.get(x.get("id"))
            if isinstance(override, dict):
                for k, v in override.items():
                    if not k.startswith("_"):
                        x[k] = v
            if x.get("estado") == "descartado":
                continue
            if x.get("clase") not in ("item", "actividad") or x.get("igual_a"):
                continue
            refs_oa = [r for r in (x.get("referentes") or []) if isinstance(r, dict) and r.get("marco") == "OA"]
            if not refs_oa:
                continue
            mejor = min(refs_oa, key=lambda r: _PRIORIDAD_ORIGEN_OA.get(r.get("origen") or "", 9))
            codigo = mejor.get("codigo") or ""
            origen = mejor.get("origen") or ""
            if codigo and origen in _ORIGEN_OA_VALIDO:
                conteo[(curso, asig, codigo)] += 1
    return conteo


def sanitizar_dia(registros: list[dict]) -> list[dict]:
    """Conserva exclusivamente los campos agregados por curso permitidos (whitelist estricta)."""
    limpios: list[dict] = []
    for raw in registros:
        if not isinstance(raw, dict):
            continue
        base = {k: raw.get(k) for k in _CLAVES_DIA if k in raw}
        curso = str(base.get("curso") or "").strip()
        letra = str(base.get("letra") or "").strip()
        asig = str(base.get("asignatura") or "").strip()
        if not (curso and asig):
            continue

        niv_raw = base.get("niveles")
        niveles = None
        if isinstance(niv_raw, dict) and "_dudoso" not in niv_raw:
            if {"I", "II", "III"}.issubset(niv_raw.keys()) and all(_es_numero(niv_raw[k]) for k in ("I", "II", "III")):
                niveles = {k: round(float(niv_raw[k]), 2) for k in ("I", "II", "III")}

        ejes = []
        for e in base.get("ejes") or []:
            if isinstance(e, dict) and e.get("eje"):
                ejes.append(
                    {
                        "eje": str(e["eje"]).strip(),
                        "logro": round(float(e["logro"]), 1) if _es_numero(e.get("logro")) else None,
                    }
                )

        oas = []
        for o in base.get("oa") or []:
            if isinstance(o, dict) and o.get("oa"):
                oas.append(
                    {
                        "oa": str(o["oa"]).strip(),
                        "logro": round(float(o["logro"]), 1) if _es_numero(o.get("logro")) else None,
                        "preguntas": int(o["preguntas"]) if _es_numero(o.get("preguntas")) else 0,
                    }
                )

        preguntas = []
        for p in base.get("preguntas") or []:
            if isinstance(p, dict):
                preguntas.append(
                    {
                        "n": str(p.get("n") or ""),
                        "oa": [str(c).strip() for c in (p.get("oa") or []) if c],
                        "eje": str(p.get("eje") or "").strip(),
                        "indicador": str(p.get("indicador") or "").strip(),
                        "clave": str(p.get("clave") or "").strip(),
                        "logro": round(float(p["logro"]), 1) if _es_numero(p.get("logro")) else None,
                        "parcial": round(float(p["parcial"]), 1) if _es_numero(p.get("parcial")) else None,
                    }
                )

        est = int(base["estudiantes"]) if _es_numero(base.get("estudiantes")) else None
        av = round(float(base["avanza"]), 1) if _es_numero(base.get("avanza")) else None
        anio = int(base["anio"]) if _es_numero(base.get("anio")) else None

        limpios.append(
            {
                "curso": curso,
                "letra": letra,
                "asignatura": asig,
                "periodo": str(base.get("periodo") or "").strip(),
                "anio": anio,
                "estudiantes": est,
                "niveles": niveles,
                "avanza": av,
                "ejes": ejes,
                "oa": oas,
                "preguntas": preguntas,
            }
        )
    return limpios


def _normalizar_simce(raw_simce: dict | None) -> tuple[dict, list[dict]]:
    if not isinstance(raw_simce, dict):
        return {"fuente": "", "anio": None}, []
    meta_s = {
        "fuente": str(raw_simce.get("fuente") or "").strip(),
        "anio": int(raw_simce["anio"]) if _es_numero(raw_simce.get("anio")) else None,
    }
    resultados = []
    for r in raw_simce.get("resultados") or []:
        if not isinstance(r, dict):
            continue
        niv = r.get("niveles")
        niveles = None
        if isinstance(niv, dict) and all(_es_numero(niv.get(k)) for k in ("insuficiente", "elemental", "adecuado")):
            niveles = {k: round(float(niv[k]), 1) for k in ("insuficiente", "elemental", "adecuado")}
        historia = []
        for h in r.get("historia") or []:
            if not isinstance(h, dict) or not _es_numero(h.get("anio")):
                continue
            historia.append(
                {
                    "anio": int(h["anio"]),
                    "puntaje": float(h["puntaje"]) if _es_numero(h.get("puntaje")) else None,
                    "nacional": float(h["nacional"]) if _es_numero(h.get("nacional")) else None,
                    "insuficiente": float(h["insuficiente"]) if _es_numero(h.get("insuficiente")) else None,
                    "elemental": float(h["elemental"]) if _es_numero(h.get("elemental")) else None,
                    "adecuado": float(h["adecuado"]) if _es_numero(h.get("adecuado")) else None,
                    "no_representativo": bool(h.get("no_representativo")),
                }
            )
        historia.sort(key=lambda x: x["anio"])
        ejes = []
        for e in r.get("ejes") or []:
            if not isinstance(e, dict) or not e.get("eje"):
                continue
            ej_hist = [
                {"anio": int(eh["anio"]), "valor": float(eh["valor"])}
                for eh in (e.get("historia") or [])
                if isinstance(eh, dict) and _es_numero(eh.get("anio")) and _es_numero(eh.get("valor"))
            ]
            ej_hist.sort(key=lambda x: x["anio"])
            ejes.append(
                {
                    "eje": str(e["eje"]).strip(),
                    "valor": float(e["valor"]) if _es_numero(e.get("valor")) else None,
                    "historia": ej_hist,
                }
            )
        resultados.append(
            {
                "curso": str(r.get("curso") or "").strip(),
                "ciclo": ciclo_de(str(r.get("curso") or "").strip()),
                "asignatura": str(r.get("asignatura") or "").strip(),
                "asignatura_dia": asignatura_simce_a_dia(
                    str(r.get("curso") or "").strip(),
                    str(r.get("asignatura") or "").strip(),
                ),
                "anio": int(r["anio"]) if _es_numero(r.get("anio")) else meta_s["anio"],
                "puntaje": float(r["puntaje"]) if _es_numero(r.get("puntaje")) else None,
                "nacional": float(r["nacional"]) if _es_numero(r.get("nacional")) else None,
                "gse": float(r["gse"]) if _es_numero(r.get("gse")) else None,
                "dependencia": float(r["dependencia"]) if _es_numero(r.get("dependencia")) else None,
                "niveles": niveles,
                "historia": historia,
                "ejes": ejes,
                "vs_nacional": str(r.get("vs_nacional") or "").strip(),
                "vs_gse": str(r.get("vs_gse") or "").strip(),
                "vs_anterior": str(r.get("vs_anterior") or "").strip(),
                "nota": str(r.get("nota") or "").strip(),
            }
        )
    resultados.sort(key=lambda x: (_orden_curso(x["curso"]), _orden_asig(x["asignatura"])))
    return meta_s, resultados


def construir_datos(
    simce_path: Path | None,
    dia_path: Path | None,
    repo: Path = REPO,
    raiz_privada: Path = PRIVADO_POR_DEFECTO,
    simce_raw: dict | None = None,
    dia_raw: list[dict] | None = None,
) -> dict:
    if simce_raw is None:
        simce_raw = _leer_json(simce_path, None)
    if dia_raw is None:
        dia_raw = _leer_json(dia_path, []) or []

    meta_s, simce = _normalizar_simce(simce_raw)
    dia_limpio = sanitizar_dia(dia_raw)
    catalogo = cargar_catalogo_oa(repo)
    estandares = cargar_estandares(repo)
    materiales = cargar_materiales(repo)
    bloques = cargar_bloques(raiz_privada)

    # Orden curricular estricto: curso -> letra -> asignatura (nunca por logro ni ranking)
    dia_limpio.sort(key=lambda d: (_orden_curso(d["curso"]), d["letra"], _orden_asig(d["asignatura"])))

    simce_por_clave = {(s["curso"], s["asignatura"]): s for s in simce}

    dia_enriquecido = []
    acc_oa: dict[tuple[str, str, str], dict] = {}
    acc_matriz: dict[tuple[str, str], dict] = {}

    for d in dia_limpio:
        curso, letra, asig = d["curso"], d["letra"], d["asignatura"]
        ciclo = ciclo_de(curso)
        logros_preg = [p["logro"] for p in d["preguntas"] if _es_numero(p["logro"])]
        logro_prom = round(sum(logros_preg) / len(logros_preg), 1) if logros_preg else None

        oas_enr = []
        for o in d["oa"]:
            oa_cod = o["oa"]
            key = (curso, asig, oa_cod)
            cat = catalogo.get(key) or {}
            stds = estandares.get(key) or []
            mat = materiales.get(key) or {"total": 0, "muestra": []}
            blq_n = int(bloques.get(key, 0))
            oas_enr.append(
                {
                    "oa": oa_cod,
                    "logro": o["logro"],
                    "preguntas": o["preguntas"],
                    "desc": cat.get("desc", ""),
                    "eje": cat.get("eje", ""),
                    "unidades": cat.get("unidades", []),
                    "estandares": stds,
                    "materiales_n": mat["total"],
                    "materiales": mat["muestra"],
                    "bloques_n": blq_n,
                }
            )

            bucket = acc_oa.setdefault(
                key,
                {
                    "ciclo": ciclo,
                    "curso": curso,
                    "asignatura": asig,
                    "oa": oa_cod,
                    "desc": cat.get("desc", ""),
                    "eje": cat.get("eje", ""),
                    "unidades": cat.get("unidades", []),
                    "estandares": stds,
                    "materiales_n": mat["total"],
                    "materiales": mat["muestra"],
                    "bloques_n": blq_n,
                    "peso_sum": 0.0,
                    "pond_sum": 0.0,
                    "preguntas_max": 0,
                    "secciones": [],
                },
            )
            peso = float(d["estudiantes"]) if _es_numero(d["estudiantes"]) and d["estudiantes"] > 0 else 1.0
            if _es_numero(o["logro"]):
                bucket["pond_sum"] += float(o["logro"]) * peso
                bucket["peso_sum"] += peso
            bucket["preguntas_max"] = max(bucket["preguntas_max"], o["preguntas"])
            bucket["secciones"].append(
                {"letra": letra, "logro": o["logro"], "estudiantes": d["estudiantes"]}
            )

        dia_enriquecido.append(
            {
                "id": _id_informe(curso, letra, asig),
                "ciclo": ciclo,
                "curso": curso,
                "letra": letra,
                "asignatura": asig,
                "periodo": d["periodo"],
                "anio": d["anio"],
                "estudiantes": d["estudiantes"],
                "niveles": d["niveles"],
                "avanza": d["avanza"],
                "logro_promedio": logro_prom,
                "ejes": d["ejes"],
                "oa": sorted(oas_enr, key=lambda x: _oa_num(x["oa"])),
                "preguntas": d["preguntas"],
            }
        )

        mkey = (curso, asig)
        mb = acc_matriz.setdefault(
            mkey,
            {
                "ciclo": ciclo,
                "curso": curso,
                "asignatura": asig,
                "secciones_n": 0,
                "estudiantes_total": 0,
                "niv_sum": {"I": 0.0, "II": 0.0, "III": 0.0},
                "niv_peso": 0.0,
                "av_sum": 0.0,
                "av_peso": 0.0,
                "log_sum": 0.0,
                "log_peso": 0.0,
            },
        )
        peso = float(d["estudiantes"]) if _es_numero(d["estudiantes"]) and d["estudiantes"] > 0 else 1.0
        mb["secciones_n"] += 1
        if _es_numero(d["estudiantes"]):
            mb["estudiantes_total"] += int(d["estudiantes"])
        if d["niveles"]:
            for k in ("I", "II", "III"):
                mb["niv_sum"][k] += d["niveles"][k] * peso
            mb["niv_peso"] += peso
        if _es_numero(d["avanza"]):
            mb["av_sum"] += float(d["avanza"]) * peso
            mb["av_peso"] += peso
        if _es_numero(logro_prom):
            mb["log_sum"] += float(logro_prom) * peso
            mb["log_peso"] += peso

    prioridades = []
    for key in sorted(acc_oa.keys(), key=lambda k: (_orden_curso(k[0]), _orden_asig(k[1]), _oa_num(k[2]))):
        b = acc_oa[key]
        logro = round(b["pond_sum"] / b["peso_sum"], 1) if b["peso_sum"] > 0 else None
        secciones = sorted(b["secciones"], key=lambda s: s["letra"])
        prioridades.append(
            {
                "ciclo": b["ciclo"],
                "curso": b["curso"],
                "asignatura": b["asignatura"],
                "oa": b["oa"],
                "desc": b["desc"],
                "eje": b["eje"],
                "unidades": b["unidades"],
                "logro": logro,
                "preguntas_max": b["preguntas_max"],
                "secciones": secciones,
                "estandares": b["estandares"],
                "tiene_estandar": bool(b["estandares"]),
                "materiales_n": b["materiales_n"],
                "materiales": b["materiales"],
                "bloques_n": b["bloques_n"],
                "sin_recurso": b["materiales_n"] == 0 and b["bloques_n"] == 0,
            }
        )

    oas_por_ca: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for p in prioridades:
        oas_por_ca[(p["curso"], p["asignatura"])].append(p)

    matriz_niveles = []
    for mkey in sorted(acc_matriz.keys(), key=lambda k: (_orden_curso(k[0]), _orden_asig(k[1]))):
        mb = acc_matriz[mkey]
        curso, asig = mkey
        oas_ca = oas_por_ca.get(mkey, [])
        crit = [o for o in oas_ca if _es_numero(o["logro"]) and o["logro"] < 50]
        crit_sin = [o for o in crit if o["sin_recurso"]]
        sim = simce_por_clave.get((curso, asignatura_dia_a_simce(asig)))
        sim_res = None
        if sim:
            sim_res = {
                "anio": sim["anio"],
                "puntaje": sim["puntaje"],
                "nacional": sim["nacional"],
                "adecuado": sim["niveles"]["adecuado"] if sim["niveles"] else None,
                "insuficiente": sim["niveles"]["insuficiente"] if sim["niveles"] else None,
                "vs_nacional": sim["vs_nacional"],
                "vs_gse": sim["vs_gse"],
            }
        niv_pond = None
        if mb["niv_peso"] > 0:
            niv_pond = {k: round(mb["niv_sum"][k] / mb["niv_peso"], 1) for k in ("I", "II", "III")}
        matriz_niveles.append(
            {
                "ciclo": mb["ciclo"],
                "curso": curso,
                "asignatura": asig,
                "secciones_n": mb["secciones_n"],
                "estudiantes_total": mb["estudiantes_total"],
                "niveles_ponderados": niv_pond,
                "avanza_ponderado": round(mb["av_sum"] / mb["av_peso"], 1) if mb["av_peso"] > 0 else None,
                "logro_promedio": round(mb["log_sum"] / mb["log_peso"], 1) if mb["log_peso"] > 0 else None,
                "oa_total": len(oas_ca),
                "oa_criticos_50": len(crit),
                "oa_sin_recurso_50": len(crit_sin),
                "simce": sim_res,
            }
        )

    avanzas = [d["avanza"] for d in dia_enriquecido if _es_numero(d["avanza"])]
    periodos = Counter((d["periodo"], d["anio"]) for d in dia_enriquecido if d["periodo"] or d["anio"])
    periodo_top, anio_top = ("", None)
    if periodos:
        (periodo_top, anio_top), _ = periodos.most_common(1)[0]

    criticos = [p for p in prioridades if _es_numero(p["logro"]) and p["logro"] < 50]
    meta = {
        "generado": _ahora_iso(),
        "simce_fuente": meta_s["fuente"],
        "simce_anio": meta_s["anio"],
        "dia_periodo": periodo_top,
        "dia_anio": anio_top,
        "totales": {
            "simce_pruebas": len(simce),
            "dia_informes": len(dia_enriquecido),
            "dia_preguntas": sum(len(d["preguntas"]) for d in dia_enriquecido),
            "dia_cursos": len({d["curso"] for d in dia_enriquecido}),
            "dia_secciones": len({(d["curso"], d["letra"]) for d in dia_enriquecido}),
            "oa_unicos": len(prioridades),
            "oa_criticos_50": len(criticos),
            "oa_criticos_sin_recurso": sum(1 for p in criticos if p["sin_recurso"]),
            "avanza_mediana": round(float(statistics.median(avanzas)), 1) if avanzas else None,
            "avanza_cursos_n": len(avanzas),
        },
    }
    return {
        "meta": meta,
        "simce": simce,
        "dia": dia_enriquecido,
        "prioridades": prioridades,
        "matriz_niveles": matriz_niveles,
    }


def datos_compactos_t3(datos: dict) -> dict:
    """Versión compacta para embeber en T3 Code (< 512 KB, sin preguntas individuales ni URLs masivas)."""
    dia_corto = []
    for d in datos.get("dia") or []:
        oas_debiles = sorted(
            [o for o in d["oa"] if _es_numero(o["logro"])],
            key=lambda o: (o["logro"], _oa_num(o["oa"])),
        )[:6]
        dia_corto.append(
            {
                "id": d["id"],
                "ciclo": d["ciclo"],
                "curso": d["curso"],
                "letra": d["letra"],
                "asignatura": d["asignatura"],
                "estudiantes": d["estudiantes"],
                "niveles": d["niveles"],
                "avanza": d["avanza"],
                "logro_promedio": d["logro_promedio"],
                "ejes": d["ejes"],
                "oa": [
                    {
                        "oa": o["oa"],
                        "logro": o["logro"],
                        "preguntas": o["preguntas"],
                        "desc": _recortar(o["desc"], 120),
                        "materiales_n": o["materiales_n"],
                        "bloques_n": o["bloques_n"],
                    }
                    for o in oas_debiles
                ],
            }
        )

    pri_corto = []
    for p in datos.get("prioridades") or []:
        if not ((_es_numero(p["logro"]) and p["logro"] < 60) or p["sin_recurso"]):
            continue
        pri_corto.append(
            {
                "ciclo": p["ciclo"],
                "curso": p["curso"],
                "asignatura": p["asignatura"],
                "oa": p["oa"],
                "eje": p["eje"],
                "desc": _recortar(p["desc"], 150),
                "logro": p["logro"],
                "preguntas_max": p["preguntas_max"],
                "secciones": [{"letra": s["letra"], "logro": s["logro"]} for s in p["secciones"]],
                "estandares": [
                    {"codigo": e["codigo"], "vinculo": e["vinculo"], "tema": _recortar(e["tema"], 80)}
                    for e in p["estandares"][:2]
                ],
                "tiene_estandar": p["tiene_estandar"],
                "materiales_n": p["materiales_n"],
                "bloques_n": p["bloques_n"],
                "sin_recurso": p["sin_recurso"],
            }
        )

    return {
        "meta": datos["meta"],
        "simce": datos["simce"],
        "dia": dia_corto,
        "matriz_niveles": datos["matriz_niveles"],
        "prioridades": pri_corto,
    }


_RE_RUT = re.compile(r"\b\d{1,2}\.?\d{3}\.?\d{3}-[\dkK]\b")
_RE_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


def datos_publicos(datos: dict) -> dict:
    """Versión pública sin claves de respuestas ni campos OA duplicados; valida 0 RUTs y 0 correos."""
    pub = json.loads(json.dumps(datos))
    meta = dict(pub.get("meta") or {})
    meta["publico"] = True
    pub["meta"] = meta

    for inf in pub.get("dia") or []:
        for p in inf.get("preguntas") or []:
            p.pop("clave", None)
        for o in inf.get("oa") or []:
            for dup_key in ("desc", "unidades", "estandares", "materiales"):
                o.pop(dup_key, None)

    texto = json.dumps(pub, ensure_ascii=False, separators=(",", ":"))
    ruts = _RE_RUT.findall(texto)
    correos = _RE_EMAIL.findall(texto)
    if ruts or correos:
        raise ValueError(
            f"Datos públicos rechazados por posibles datos personales: "
            f"{len(ruts)} RUT(s), {len(correos)} correo(s)."
        )
    return pub


def publicar_web(datos: dict, repo: Path = REPO) -> tuple[Path, Path]:
    """Escribe public/data/evaluacion-dia-simce.json y public/evaluaciones/index.html."""
    pub = datos_publicos(datos)
    json_path = Path(repo) / "public" / "data" / "evaluacion-dia-simce.json"
    json_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_json = json_path.with_suffix(json_path.suffix + f".{os.getpid()}.tmp")
    tmp_json.write_text(json.dumps(pub, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    os.replace(tmp_json, json_path)

    html_path = Path(repo) / "public" / "evaluaciones" / "index.html"
    generar_html(
        {"_cargar": "../data/evaluacion-dia-simce.json"},
        PLANTILLA_COMPLETA,
        html_path,
        permitir_en_repo=True,
    )
    return json_path, html_path


def serializar_json_seguro(obj) -> str:
    """Serializa JSON seguro para incrustar dentro de una etiqueta <script>."""
    texto = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    return (
        texto.replace("<", "\\u003c")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def _esta_en_repo(ruta: Path) -> bool:
    try:
        ruta.resolve().relative_to(REPO.resolve())
        return True
    except ValueError:
        return False


def generar_html(datos: dict, plantilla: Path, salida: Path, permitir_en_repo: bool = False) -> Path:
    salida = Path(salida)
    if not permitir_en_repo and _esta_en_repo(salida):
        raise ValueError(
            f"No se permite escribir paneles con datos reales dentro del repositorio público: {salida}"
        )
    html_tpl = plantilla.read_text(encoding="utf-8")
    if MARCADOR_DATOS not in html_tpl:
        raise ValueError(f"La plantilla no contiene el marcador {MARCADOR_DATOS}: {plantilla}")
    contenido = html_tpl.replace(MARCADOR_DATOS, serializar_json_seguro(datos), 1)
    salida.parent.mkdir(parents=True, exist_ok=True)
    tmp = salida.with_suffix(salida.suffix + f".{os.getpid()}.tmp")
    tmp.write_text(contenido, encoding="utf-8")
    os.replace(tmp, salida)
    return salida


def datos_demo() -> dict:
    """Conjunto sintético para pruebas y demostración sin datos reales del colegio."""
    simce_raw = {
        "fuente": "Datos sintéticos de demostración",
        "anio": 2025,
        "resultados": [
            {
                "curso": "4° Básico",
                "asignatura": "Matemática",
                "anio": 2025,
                "puntaje": 262,
                "nacional": 260,
                "gse": 258,
                "dependencia": 252,
                "niveles": {"insuficiente": 38.0, "elemental": 36.0, "adecuado": 26.0},
                "historia": [
                    {"anio": 2022, "puntaje": 240, "nacional": 250, "insuficiente": 52.0, "elemental": 36.0, "adecuado": 12.0},
                    {"anio": 2023, "puntaje": 252, "nacional": 258, "insuficiente": 45.0, "elemental": 35.0, "adecuado": 20.0, "no_representativo": True},
                    {"anio": 2024, "puntaje": 258, "nacional": 262, "insuficiente": 40.0, "elemental": 37.0, "adecuado": 23.0},
                    {"anio": 2025, "puntaje": 262, "nacional": 260, "insuficiente": 38.0, "elemental": 36.0, "adecuado": 26.0},
                ],
                "ejes": [
                    {"eje": "Números y operaciones", "valor": 5, "historia": [{"anio": 2024, "valor": 5}, {"anio": 2025, "valor": 5}]},
                    {"eje": "Geometría", "valor": 4, "historia": [{"anio": 2024, "valor": 4}, {"anio": 2025, "valor": 4}]},
                ],
                "vs_nacional": "similar",
                "vs_gse": "similar",
                "vs_anterior": "similar",
            },
            {
                "curso": "8° Básico",
                "asignatura": "Historia",
                "anio": 2025,
                "puntaje": 245,
                "nacional": 250,
                "gse": 248,
                "dependencia": 239,
                "niveles": None,
                "historia": [
                    {"anio": 2019, "puntaje": 232, "nacional": 250, "insuficiente": None, "elemental": None, "adecuado": None},
                    {"anio": 2025, "puntaje": 245, "nacional": 250, "insuficiente": None, "elemental": None, "adecuado": None},
                ],
                "ejes": [{"eje": "Historia", "valor": 4, "historia": [{"anio": 2025, "valor": 4}]}],
                "vs_nacional": "similar",
                "vs_gse": "similar",
                "vs_anterior": "más alto",
                "nota": "Sin Estándares de Aprendizaje vigentes.",
            },
            {
                "curso": "2° Medio",
                "asignatura": "Matemática",
                "anio": 2025,
                "puntaje": 250,
                "nacional": 263,
                "gse": 265,
                "dependencia": 244,
                "niveles": {"insuficiente": 50.0, "elemental": 35.0, "adecuado": 15.0},
                "historia": [
                    {"anio": 2022, "puntaje": 235, "nacional": 252, "insuficiente": 60.0, "elemental": 30.0, "adecuado": 10.0},
                    {"anio": 2023, "puntaje": None, "nacional": None, "insuficiente": 62.0, "elemental": 28.0, "adecuado": 10.0},
                    {"anio": 2025, "puntaje": 250, "nacional": 263, "insuficiente": 50.0, "elemental": 35.0, "adecuado": 15.0},
                ],
                "ejes": [{"eje": "Álgebra y funciones", "valor": 4, "historia": [{"anio": 2025, "valor": 4}]}],
                "vs_nacional": "más bajo",
                "vs_gse": "más bajo",
                "vs_anterior": "similar",
            },
        ],
    }
    dia_raw = [
        {
            "curso": "1° Básico",
            "letra": "A",
            "asignatura": "Lenguaje y Comunicación",
            "periodo": "cierre",
            "anio": 2026,
            "estudiantes": 18,
            "niveles": None,
            "avanza": None,
            "ejes": [{"eje": "Localizar", "logro": 72.0}],
            "oa": [{"oa": "OA 1", "logro": 72.0, "preguntas": 4}],
            "preguntas": [{"n": "1", "oa": ["OA 1"], "eje": "Localizar", "indicador": "Reconoce información explícita.", "clave": "A", "logro": 72.0, "parcial": None}],
        },
        {
            "curso": "4° Básico",
            "letra": "A",
            "asignatura": "Matemática",
            "periodo": "cierre",
            "anio": 2026,
            "estudiantes": 20,
            "niveles": {"I": 25.0, "II": 45.0, "III": 30.0},
            "avanza": 28.0,
            "ejes": [{"eje": "Números y operaciones", "logro": 58.0}, {"eje": "Geometría", "logro": 41.0}],
            "oa": [{"oa": "OA 1", "logro": 58.0, "preguntas": 3}, {"oa": "OA 15", "logro": 41.0, "preguntas": 2}],
            "preguntas": [
                {"n": "1", "oa": ["OA 1"], "eje": "Números y operaciones", "indicador": "Ordena números hasta 10 000.", "clave": "B", "logro": 58.0, "parcial": None},
                {"n": "2", "oa": ["OA 15"], "eje": "Geometría", "indicador": "Identifica ángulos y figuras.", "clave": "C", "logro": 41.0, "parcial": 10.0},
            ],
        },
        {
            "curso": "4° Básico",
            "letra": "B",
            "asignatura": "Matemática",
            "periodo": "cierre",
            "anio": 2026,
            "estudiantes": 10,
            "niveles": {"I": 40.0, "II": 50.0, "III": 10.0},
            "avanza": 15.0,
            "ejes": [{"eje": "Números y operaciones", "logro": 46.0}, {"eje": "Geometría", "logro": 35.0}],
            "oa": [{"oa": "OA 1", "logro": 46.0, "preguntas": 3}, {"oa": "OA 15", "logro": 35.0, "preguntas": 2}],
            "preguntas": [
                {"n": "1", "oa": ["OA 1"], "eje": "Números y operaciones", "indicador": "Ordena números hasta 10 000.", "clave": "B", "logro": 46.0, "parcial": None},
                {"n": "2", "oa": ["OA 15"], "eje": "Geometría", "indicador": "Identifica ángulos y figuras.", "clave": "C", "logro": 35.0, "parcial": None},
            ],
        },
    ]
    return construir_datos(None, None, REPO, PRIVADO_POR_DEFECTO, simce_raw=simce_raw, dia_raw=dia_raw)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--simce", type=Path, default=SIMCE_POR_DEFECTO, help="Ruta a simce-2025.json")
    ap.add_argument("--dia", type=Path, default=PRIVADO_POR_DEFECTO / "evaluaciones" / "dia.json", help="Ruta a dia.json")
    ap.add_argument("--salida", type=Path, default=None, help="Ruta del HTML de salida (fuera del repositorio)")
    ap.add_argument("--t3", action="store_true", help="Generar versión compacta optimizada para T3 Code")
    ap.add_argument("--publico", action="store_true", help="Publicar JSON sin claves y vista HTML en public/")
    ap.add_argument("--abrir", action="store_true", help="Abrir el HTML generado en el navegador")
    ap.add_argument("--demo", action="store_true", help="Usar datos sintéticos de demostración")
    args = ap.parse_args(argv)

    if args.demo:
        datos = datos_demo()
    else:
        if not args.simce.exists() and not args.dia.exists():
            print("No se encontraron ni simce-2025.json ni dia.json.", file=sys.stderr)
            return 1
        datos = construir_datos(args.simce, args.dia, REPO, PRIVADO_POR_DEFECTO)

    t = datos["meta"]["totales"]
    if args.publico:
        json_path, html_path = publicar_web(datos, REPO)
        print(
            f"Publicado: {json_path} ({json_path.stat().st_size / 1024:.1f} KB) y "
            f"{html_path} ({html_path.stat().st_size / 1024:.1f} KB) · "
            f"{t['simce_pruebas']} SIMCE · {t['dia_informes']} informes DIA · "
            f"{t['oa_unicos']} OA únicos (sin claves)"
        )
        return 0

    if args.t3:
        datos_render = datos_compactos_t3(datos)
        plantilla = PLANTILLA_T3
        salida = args.salida or (PRIVADO_POR_DEFECTO / "evaluaciones" / "panel-resumen-t3.html")
    else:
        datos_render = datos
        plantilla = PLANTILLA_COMPLETA
        salida = args.salida or (PRIVADO_POR_DEFECTO / "evaluaciones" / "panel-dia-simce.html")

    destino = generar_html(datos_render, plantilla, salida, permitir_en_repo=False)
    tam_kb = destino.stat().st_size / 1024
    print(
        f"Generado: {destino} ({tam_kb:.1f} KB) · "
        f"{t['simce_pruebas']} SIMCE · {t['dia_informes']} informes DIA · "
        f"{t['oa_unicos']} OA únicos ({t['oa_criticos_50']} <50%, {t['oa_criticos_sin_recurso']} sin recurso)"
    )
    if args.abrir:
        webbrowser.open(destino.resolve().as_uri())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
