"""Calibra las reglas locales contra una auditoría previa hecha con IA.

Uso:
    python3 -m revisor.calibrar --auditoria auditoria-docentes.json --archivos CARPETA

CARPETA contiene archivos nombrados <drive_id>.<ext> (descargados del banco).
Para cada categoría imprime precisión y cobertura (recall) a nivel de documento:
- precisión: de los documentos que la regla marca, cuántos también marcó la IA
- cobertura: de los documentos que marcó la IA, cuántos detecta la regla
"""
from __future__ import annotations

import argparse
import glob
import json
import os
from collections import Counter, defaultdict

from .chequeos import revisar
from .extraer import extraer
from .metadatos import inferir


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--auditoria", required=True)
    ap.add_argument("--archivos", required=True)
    ap.add_argument("--detalle", help="Categoría para listar falsos positivos/negativos")
    ap.add_argument("--inferir", action="store_true", help="Inferir curso/asignatura del texto en vez de usar la auditoría")
    args = ap.parse_args()

    aud = {i["drive_id"]: i for i in json.load(open(args.auditoria, encoding="utf-8"))["items"]}
    cache_path = os.path.join(args.archivos, ".textos_cache.json")
    cache = json.load(open(cache_path)) if os.path.exists(cache_path) else {}
    try:
        from spellchecker import SpellChecker  # type: ignore
        dic = SpellChecker(language="es")
    except Exception:
        dic = None

    tp, fp, fn = Counter(), Counter(), Counter()
    sev = Counter()
    ejemplos = defaultdict(list)
    for f in sorted(glob.glob(os.path.join(args.archivos, "*.*"))):
        did = os.path.basename(f).split(".")[0]
        if did not in aud:
            continue
        a = aud[did]
        if did not in cache:
            d = extraer(f)
            cache[did] = {"texto": d.texto, "estado": d.estado}
        texto, estado = cache[did]["texto"], cache[did]["estado"]
        ruta = f"{a['curso']}/{a['asignatura']}/{a['unidad']}/{a['name']}"
        meta = inferir(a["name"] if args.inferir else ruta, texto)
        if not args.inferir:
            meta["fuente_curso"] = meta["fuente_asig"] = "carpeta"
        r = revisar(texto, meta, a["name"], estado, dic)
        loc = {h["categoria"] for h in r["hallazgos"] if h["severidad"] != "info"}
        ia = {h["categoria"] for h in a["hallazgos"]}
        for c in loc | ia:
            if c in loc and c in ia:
                tp[c] += 1
            elif c in loc:
                fp[c] += 1
                ejemplos[c].append(("FP", a["name"], [h["titulo"] + " {" + h["evidencia"][:120] + "}" for h in r["hallazgos"] if h["categoria"] == c and h["severidad"] != "info"]))
            else:
                fn[c] += 1
                ejemplos[c].append(("FN", a["name"], [h["titulo"] for h in a["hallazgos"] if h["categoria"] == c]))
        sev[(a["severity"], r["severity"])] += 1
    json.dump(cache, open(cache_path, "w"))

    print(f"{'categoría':24} {'TP':>4} {'FP':>4} {'FN':>4} {'precisión':>10} {'cobertura':>10}")
    for c in sorted(set(tp) | set(fp) | set(fn)):
        p = tp[c] / (tp[c] + fp[c]) if tp[c] + fp[c] else 0
        rc = tp[c] / (tp[c] + fn[c]) if tp[c] + fn[c] else 0
        print(f"{c:24} {tp[c]:4} {fp[c]:4} {fn[c]:4} {p:10.0%} {rc:10.0%}")
    print("\nSeveridad (IA → local):")
    for (ia_s, lo_s), n in sorted(sev.items()):
        print(f"  {ia_s:9} → {lo_s:9} {n}")
    if args.detalle:
        for tipo, nombre, t in ejemplos[args.detalle][:40]:
            print(tipo, nombre, "|", " // ".join(x[:110] for x in t))


if __name__ == "__main__":
    main()
