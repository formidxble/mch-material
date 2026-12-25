#!/usr/bin/env python3
"""Banco de bloques: separa guías y pruebas en actividades y arma guías nuevas.

  python3 bloques/bloques.py separar --curso "4° Básico" --asignatura "Matemática"
  python3 bloques/bloques.py abrir                  página local para revisar y armar guías
  python3 bloques/bloques.py resumen
  python3 bloques/bloques.py dudas --curso ... --asignatura ... > dudas.txt      (para pedir ayuda a la IA)
  python3 bloques/bloques.py aplicar respuestas.txt
  python3 bloques/bloques.py armar --titulo "Guía OA 3" --oa "OA 3" --curso ... --asignatura ... --cantidad 10
"""
import argparse
import re
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from nucleo import banco  # noqa: E402

TIPOS = {"Evaluación", "Guía", "Diagnóstico", "Taller/Actividad"}


def separar(a):
    from nucleo.procesar import separar_lista
    if not (a.curso or a.asignatura or a.id):
        raise SystemExit("Indica --curso, --asignatura o --id: conviene avanzar por partes.")
    t0 = time.time()
    r = separar_lista([m for m in banco.materiales() if m["tipo_recurso"] in TIPOS
                       and (not a.curso or m["curso"] == a.curso) and (not a.asignatura or m["asignatura"] == a.asignatura)
                       and (not a.id or banco.limpia_id(m["material_id"]) in a.id)])
    print(f"{r['ok']} documentos separados en {time.time() - t0:.0f} s. Pendientes por formato: {r['formatos']}")
    for i, e in r["malos"]:
        print("  no se pudo abrir", i, e)
    print("Pautas unidas a su prueba:", r["pautas"] or "ninguna", "| repetidos:", r["repetidos"])
    resumen(a)


def _filtra(a, bs):
    return [b for b in bs if (not getattr(a, "curso", None) or b["curso"] == a.curso)
            and (not getattr(a, "asignatura", None) or b["asignatura"] == a.asignatura)]


def resumen(a):
    bs = _filtra(a, banco.bloques())
    print("\nBloques:", len(bs), dict(Counter(b["clase"] for b in bs)))
    it = [b for b in bs if b["clase"] in ("item", "actividad")]
    un = [b for b in it if not b.get("igual_a")]
    print("Preguntas y actividades:", len(it), "| distintas:", len(un))
    print("Formato:", dict(Counter(b["formato"] for b in un)))
    print("Con clave:", sum(bool(b["clave"]) for b in un), "| estado:", dict(Counter(b["estado"] for b in un)))
    print("Origen del OA:", dict(Counter(b["referentes"][0]["origen"] if b["referentes"] else "sin OA" for b in un)))
    print("Alertas:", dict(Counter(x for b in un for x in b["alertas"])))


def dudas(a):
    """Texto compacto sólo con lo que las reglas no pudieron resolver."""
    from nucleo.clasificar import SugeridorOA
    bs = _filtra(a, banco.bloques(False))
    est = {b["id"]: b for b in bs}
    q = [b for b in bs if b["rol"] != "pauta" and b["clase"] in ("item", "actividad") and not b.get("igual_a") and "sin_texto" not in b["alertas"]
         and (not b["referentes"] or b["referentes"][0]["origen"] in ("sugerido", "catalogo"))][: a.limite]
    for (c, s) in sorted({(b["curso"], b["asignatura"]) for b in q}):
        oa = SugeridorOA(c, s).oa
        print(f"# {c} · {s}\nClasifica cada actividad. Responde una línea por actividad, sin explicar: id;OA;habilidad;nivel;clave")
        print("habilidad: " + "/".join(HABILIDADES.get(grupo(s), ["—"])) + " · nivel: 1 básico, 2 medio, 3 desafiante · clave: letra correcta si hay alternativas y estás seguro; si no, vacío")
        for k, v in oa.items():
            desc = re.sub(r"\s+", " ", v["desc"])
            print(f"{k}: {desc[:170]}")
        for b in q:
            if (b["curso"], b["asignatura"]) == (c, s):
                e = " ".join(re.sub(r"\s+", " ", est[i]["texto"])[:250] for i in b["estimulos"] if i in est)
                t = re.sub(r"\s+", " ", (b["instruccion"][:90] + " " if b["instruccion"] else "") + b["texto"])[:420]
                print(f"[{b['id']}] {'{' + e + '} ' if e else ''}{t}{' (con imagen)' if b['imagenes'] else ''}")


HABILIDADES = {
    "Matemática": ["resolver problemas", "representar", "modelar", "argumentar", "procedimiento"],
    "Lectura": ["localizar", "interpretar", "evaluar"],
    "Historia": ["pensamiento temporal y espacial", "análisis de fuentes", "pensamiento crítico"],
    "Ciencias": ["observar y preguntar", "planificar", "analizar evidencia", "evaluar", "comunicar"],
}


def grupo(asig):
    return "Matemática" if "Matem" in asig else "Lectura" if re.search("Leng|Ingl", asig) else "Historia" if "Hist" in asig else "Ciencias" if re.search("Cien|Biol|Quím|Fís", asig) else ""


def aplicar(a):
    ids = {b["id"]: b for b in banco.bloques()}
    cambios, malas = {}, 0
    for li in Path(a.archivo).read_text("utf-8").splitlines():
        p = [x.strip() for x in li.strip().strip("[]").split(";")]
        if len(p) < 2 or p[0].strip("[]") not in ids:
            malas += bool(li.strip())
            continue
        b, c = ids[p[0].strip("[]")], {}
        m = re.search(r"\d+", p[1])
        if m:
            c["referentes"] = [r for r in b["referentes"] if r["marco"] != "OA"] + [{"marco": "OA", "codigo": f"OA {int(m[0])}", "origen": "ia"}]
        if len(p) > 2 and p[2]:
            c["habilidad"] = p[2]
        if len(p) > 3 and p[3] in "123" and p[3]:
            c["nivel"] = p[3]
        if len(p) > 4 and p[4].upper() in {x[0] for x in b["alternativas"]} and not b["clave"]:
            c["clave"], c["clave_origen"] = p[4].upper(), "ia"
        cambios[b["id"]] = c
    banco.decidir(cambios, "ia")
    print(len(cambios), "bloques actualizados;", malas, "líneas ignoradas")


def armar(a):
    from nucleo.armar import armar_guia
    bs = [b for b in _filtra(a, banco.bloques(False)) if b["clase"] in ("item", "actividad") and not b.get("igual_a")]
    if a.ids:
        ids = a.ids.split(",")
    else:
        pide = {f"OA {int(n)}" for n in re.findall(r"\d+", a.oa or "")}
        c = [b for b in bs if not pide or any(r["codigo"] in pide and (a.dudosos or r["origen"] != "sugerido") for r in b["referentes"])]
        c = [b for b in c if not (set(b["alertas"]) & {"sin_texto", "falta_imagen", "alternativas_incompletas", "muy_largo", "respondida", "varias_preguntas", "columnas_dudosas", "sin_recorte"})]
        c.sort(key=lambda b: (b["estado"] != "aprobado", str(b["nivel"] or 2), not b["clave"]))
        ids = [b["id"] for b in c[: a.cantidad]]
    g, p, r = armar_guia(ids, a.titulo, {"tamano": a.tamano})
    dst = banco.RAIZ / "guias"
    dst.mkdir(parents=True, exist_ok=True)
    base = re.sub(r"[^\w°\- ]", "", a.titulo).strip() or "Guía"
    (dst / f"{base}.docx").write_bytes(g)
    (dst / f"{base} - pauta.docx").write_bytes(p)
    print(dst / f"{base}.docx", r)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = ap.add_subparsers(dest="orden", required=True)
    for n in ("separar", "resumen", "dudas", "armar"):
        x = s.add_parser(n)
        x.add_argument("--curso"); x.add_argument("--asignatura")
        if n == "separar":
            x.add_argument("--id", nargs="*")
        if n == "dudas":
            x.add_argument("--limite", type=int, default=400)
        if n == "armar":
            x.add_argument("--titulo", default="Guía de ejercicios"); x.add_argument("--oa"); x.add_argument("--ids")
            x.add_argument("--dudosos", action="store_true", help="incluir OA sugeridos sin confirmar"); x.add_argument("--cantidad", type=int, default=10); x.add_argument("--tamano", type=float, default=11)
    s.add_parser("aplicar").add_argument("archivo")
    s.add_parser("abrir").add_argument("--puerto", type=int, default=8765)
    a = ap.parse_args()
    if a.orden == "abrir":
        from nucleo.servidor import servir
        return servir(a.puerto)
    {"separar": separar, "resumen": resumen, "dudas": dudas, "aplicar": aplicar, "armar": armar}[a.orden](a)


if __name__ == "__main__":
    main()
