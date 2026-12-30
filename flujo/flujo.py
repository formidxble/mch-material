#!/usr/bin/env python3
"""Importador de material: lleva cada archivo desde «1 Por revisar» hasta el banco.

  python3 flujo/flujo.py avanzar                 registra lo nuevo y hace todo lo que no necesita IA
  python3 flujo/flujo.py vigilar                 lo anterior cada minuto, y actualiza el panel
  python3 flujo/flujo.py estado                  cuánto hay en cada paso y qué falta para la IA
  python3 flujo/flujo.py traer "<carpeta>"       copia material de una carpeta del computador (el original no se toca)

  python3 flujo/flujo.py ia clasificar --modelo haiku --lotes 3      la IA trabaja sola con tu plan
  python3 flujo/flujo.py lote pedir clasificar --modelo gemini       para cualquier otra IA: entrega el texto
  python3 flujo/flujo.py lote entregar L-3fa91c respuestas.txt       valida y guarda lo que respondió
  python3 flujo/flujo.py lote soltar L-3fa91c

  python3 flujo/flujo.py catalogar               suma los archivos terminados al buscador de la página
  python3 flujo/flujo.py publicar                actualiza el resumen de la página (sólo totales)
  python3 flujo/flujo.py deshacer 3              devuelve los últimos 3 archivos movidos a donde estaban
"""
from __future__ import annotations

import argparse
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from motor import base, catalogo, ia, pasos, sincronizar  # noqa: E402


def candado():
    """Un solo proceso a la vez toca los archivos."""
    return base.candado()


def vuelta(b, carpetas=None, copiar=False, limite=0) -> Counter:
    pasos.rutas_vivas(b)
    r = pasos.registrar(b, carpetas, copiar, limite)
    r += pasos.avanzar(b)
    return r


def estado(b) -> None:
    fs = b.archivos()
    print(f"{len(fs)} archivos")
    for i, nombre, quien in base.PASOS:
        n = Counter(a["estado"] for a in fs if a["paso"] == i)
        if n:
            print(f"  {nombre:26} {sum(n.values()):5}  " + ", ".join(f"{k}: {v}" for k, v in n.items() if k != "ok"))
    print("Pendiente para la IA: " + ", ".join(f"{t}: {len(ia.pendientes(b, t))}" for t in ia.TAREAS))
    for u in ia.uso(b):
        print(f"  {u['modelo']} · {u['tarea']}: {u['actividades']} aceptadas, {u['rechazadas']} sin aceptar, {u['tokens']} tokens")


def simular(b, carpetas) -> None:
    for raiz in carpetas or [base.carpeta("entrada")]:
        for p in sorted(Path(raiz).rglob("*")):
            if p.is_file() and p.suffix.lower() in base.EXT and not p.name.startswith((".", "~$")):
                h = base.md5(p)
                ya = pasos.catalogo_md5().get(h) or next(iter(b.archivos("md5=?", h)), None)
                m = ia.metadatos.inferir(str(p.relative_to(raiz)), "")
                print(("DUPLICADO  " if ya else "NUEVO      ") + f"{p.name}  →  {m['curso'] or '¿curso?'} / {m['asignatura'] or '¿asignatura?'}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = ap.add_subparsers(dest="orden", required=True)
    x = s.add_parser("avanzar"); x.add_argument("--simular", action="store_true")
    x = s.add_parser("traer"); x.add_argument("carpeta"); x.add_argument("--limite", type=int, default=0); x.add_argument("--simular", action="store_true")
    x = s.add_parser("vigilar"); x.add_argument("--cada", type=int, default=60)
    s.add_parser("estado"); s.add_parser("sincronizar"); s.add_parser("publicar"); s.add_parser("catalogar")
    x = s.add_parser("reubicar"); x.add_argument("--simular", action="store_true")
    x = s.add_parser("reformatear"); x.add_argument("--simular", action="store_true")
    x = s.add_parser("claves-fichas"); x.add_argument("--simular", action="store_true")
    x = s.add_parser("rehacer-fichas"); x.add_argument("--simular", action="store_true")
    x = s.add_parser("ia"); x.add_argument("tarea", choices=ia.TAREAS); x.add_argument("--modelo", default="haiku"); x.add_argument("--lotes", type=int, default=3)
    x = s.add_parser("deshacer"); x.add_argument("cuantos", type=int)
    x = s.add_parser("lote"); y = x.add_subparsers(dest="que", required=True)
    z = y.add_parser("pedir"); z.add_argument("tarea", choices=ia.TAREAS); z.add_argument("--modelo", required=True); z.add_argument("--maximo", type=int, default=0)
    z = y.add_parser("entregar"); z.add_argument("lote"); z.add_argument("archivo", help="archivo con las líneas, o - para leerlas de la entrada"); z.add_argument("--tokens", type=int, default=0)
    z = y.add_parser("soltar"); z.add_argument("lote")
    a = ap.parse_args()
    b = base.Base()

    if a.orden == "estado":
        return estado(b)
    if a.orden == "vigilar":
        print("Vigilando «1 Por revisar». Deja esta ventana abierta; ciérrala para detener.")
        while True:
            c = candado()
            try:
                r = vuelta(b)
                auto = base.config().get("ia") or {}
                for t, modelo in auto.get("tareas", {}).items():
                    ia.correr(b, t, modelo, auto.get("lotes_por_vuelta", 1))
                r += sincronizar.sincronizar(b)
                hecho = {k: v for k, v in r.items() if k not in ("vistas", "revision", "evaluacion")}
                if hecho:
                    print(time.strftime("%H:%M"), ", ".join(f"{k}: {v}" for k, v in hecho.items()))
            except (OSError, SystemExit) as e:                # Drive cerrado o sin conexión: se sigue intentando
                print(time.strftime("%H:%M"), "Google Drive no responde:", e)
            finally:
                c.close()
            time.sleep(a.cada)
    c = candado()
    if a.orden == "avanzar":
        simular(b, None) if a.simular else print(dict(vuelta(b)) or "Nada nuevo")
    elif a.orden == "traer":
        d = [Path(a.carpeta).expanduser()]
        if not d[0].is_dir():
            raise SystemExit(f"No existe la carpeta {d[0]}")
        simular(b, d) if a.simular else print(dict(vuelta(b, d, copiar=True, limite=a.limite)))
    elif a.orden == "sincronizar":
        print(dict(sincronizar.sincronizar(b)) or "Sin cambios")
    elif a.orden == "catalogar":
        n, sin = catalogo.catalogar(b)
        print(f"{n} archivos agregados al catálogo de la página." + (f" {sin} esperan que Drive termine de subirlos." if sin else ""))
    elif a.orden == "reubicar":
        if a.simular:
            print(dict(pasos.reubicar_archivados(b, simular=True)) or "Nada que reubicar")
        else:
            r = pasos.reubicar_archivados(b, simular=False)
            n, sin = catalogo.catalogar(b)
            sincronizar.sincronizar(b)
            print(f"Reubicados: {dict(r) or 'ninguno'} | Nuevos en catálogo: {n}" + (f" ({sin} esperando Drive)" if sin else ""))
    elif a.orden in ("reformatear", "rehacer-fichas", "claves-fichas"):
        r = {"reformatear": pasos.reformatear, "rehacer-fichas": pasos.rehacer_fichas, "claves-fichas": pasos.claves_fichas}[a.orden](b, a.simular)
        print("\n".join(f"  {k}: {v}" for k, v in r.items()))
        if not a.simular:
            print("Avance:", dict(pasos.avanzar(b)) or "sin cambios")
    elif a.orden == "publicar":
        print("Resumen listo en", sincronizar.publicar(b), "\nPara que se vea en la página hay que subirlo a GitHub.")
    elif a.orden == "deshacer":
        print("\n".join(b.deshacer(a.cuantos)) or "No hay movimientos que deshacer")
    elif a.orden == "ia":
        print(dict(ia.correr(b, a.tarea, a.modelo, a.lotes)) or "No hay nada pendiente para esta tarea")
    elif a.que == "pedir":
        p = ia.pedir(b, a.tarea, a.modelo, a.maximo)
        print(f"LOTE {p[0]}\n{p[1]}" if p else "NADA PENDIENTE")
    elif a.que == "entregar":
        r = ia.entregar(b, a.lote, sys.stdin.read() if a.archivo == "-" else Path(a.archivo).read_text("utf-8"), a.tokens)
        print(r)
    else:
        ia.soltar(b, a.lote)
        print("Lote liberado")
    c.close()


if __name__ == "__main__":
    main()
