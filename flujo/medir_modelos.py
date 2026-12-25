#!/usr/bin/env python3
"""Compara modelos con actividades cuyo OA (declarado por el documento) o clave (de la pauta) ya se conocen. No escribe nada.

  python3 flujo/medir_modelos.py haiku sonnet --n 40          usa el plan
  python3 flujo/medir_modelos.py --imprimir --n 40            texto para probar otra IA a mano
  python3 flujo/medir_modelos.py --corregir respuestas.txt --n 40
"""
import argparse
import os
import random
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from motor import ia, pasos  # noqa: E402
from nucleo import banco  # noqa: E402
from nucleo.clasificar import SugeridorOA  # noqa: E402


def muestra(n: int):
    xs = [x for x in banco.bloques(False) if x["clase"] in ("item", "actividad") and not x.get("igual_a") and x["rol"] != "pauta"
          and "sin_texto" not in x["alertas"] and not x["imagenes"]]
    con_oa = [x for x in xs if pasos.oa_de(x)["origen"] in ("declarado", "validado")]
    con_clave = [x for x in xs if x["clave"] and x["clave_origen"] != "ia" and x["formato"] == "seleccion_multiple"]
    r = random.Random(7)
    r.shuffle(con_oa); r.shuffle(con_clave)
    s = con_clave[: n // 2]
    s += [x for x in con_oa if x not in s][: n - len(s)]
    k = (s[0]["curso"], s[0]["asignatura"])
    return [x for x in s if (x["curso"], x["asignatura"]) == k], k


def texto(s, k, tarea):
    c = [f"Curso: {k[0]}. Asignatura: {k[1]}."]
    if tarea == "clasificar":
        c.append("Habilidades: " + " | ".join(ia.HABILIDADES[ia.grupo(k[1])]))
        c += [f"{o}: {ia._plano(d['desc'], 170)}" for o, d in SugeridorOA(*k).oa.items()]
    v: dict = {}
    return ia.instruccion(tarea) + "\n\n" + "\n".join(c + [""] + [ia._linea(n, x, v) for n, x in enumerate(s, 1)]) + "\n"


def corregir(s, salida, tarea, ver=False):
    d = {}
    for li in salida.splitlines():
        p = [x.strip() for x in li.strip().lstrip("[").replace("]", "", 1).split(";")]
        if p[0].isdigit():
            d[int(p[0])] = p
    oa = [0, 0]; cl = [0, 0]; vac = 0; obs = 0
    for n, x in enumerate(s, 1):
        p = d.get(n)
        if not p:
            continue
        o = pasos.oa_de(x)
        clave = p[4] if tarea == "clasificar" and len(p) > 4 else p[1] if tarea == "revisar" else ""
        if tarea == "clasificar" and o["origen"] in ("declarado", "validado"):
            oa[1] += 1; oa[0] += p[1].replace(" ", "").upper() in (o["codigo"].replace(" ", ""), o["codigo"][3:])
        if x["clave"] and x["clave_origen"] != "ia":
            if clave in ("", "?"):
                vac += 1
            else:
                cl[1] += 1; cl[0] += clave.upper() == x["clave"]
                if ver and clave.upper() != x["clave"]:
                    print("   ", x["id"], "pauta", x["clave"], "modelo", clave, "|", x["texto"][:150].replace("\n", " "))
        obs += tarea == "revisar" and len(p) > 2 and len(p[2]) > 3
    return ("NUMERACIÓN CORRIDA · " if max(d, default=0) > len(s) else "") + f"{len(d)}/{len(s)} respondidas · OA igual al declarado {oa[0]}/{oa[1]} · clave igual a la pauta {cl[0]}/{cl[1]} (sin clave: {vac})" + (f" · problemas informados: {obs}" if tarea == "revisar" else "")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("modelos", nargs="*"); ap.add_argument("--n", type=int, default=40); ap.add_argument("--tarea", default="clasificar", choices=("clasificar", "revisar"))
    ap.add_argument("--imprimir", action="store_true"); ap.add_argument("--corregir"); ap.add_argument("--ver", action="store_true")
    a = ap.parse_args()
    s, k = muestra(a.n)
    if a.imprimir:
        return print(texto(s, k, a.tarea))
    if a.corregir:
        return print(corregir(s, Path(a.corregir).read_text("utf-8"), a.tarea, a.ver))
    env = {q: v for q, v in os.environ.items() if not q.startswith("CLAUDE") or q == "CLAUDE_CONFIG_DIR"}
    for m in a.modelos:
        t = time.time()
        r = subprocess.run([c.replace("{modelo}", m) for c in ia.MOTORES[ia.ALIAS.get(m, "gemini" if m.startswith("gemini") else "claude")]],
                           input=texto(s, k, a.tarea), capture_output=True, text=True, env=env, cwd=tempfile.gettempdir())
        try:
            out, tok = ia._leer_salida(r.stdout)
        except RuntimeError as e:
            print(m, "falló:", e); continue
        print(f"{m}: {corregir(s, out, a.tarea, a.ver)} · {tok} tokens · {time.time() - t:.0f} s" if out else f"{m} falló: {r.stderr[:300]}", flush=True)


if __name__ == "__main__":
    main()
