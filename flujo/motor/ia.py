"""Lotes para la IA. Cualquier modelo sirve: pide un lote (texto), responde líneas y `entregar` las valida.
La IA nunca escribe en la base ni ve archivos con datos personales."""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import subprocess
import tempfile
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

from bloques import HABILIDADES, grupo
from nucleo import banco
from nucleo.clasificar import SugeridorOA
from revisor import metadatos
from revisor.paquete import anonimizar

from . import base, pasos
from .base import Base

TAREAS = {"ubicar": 25, "clasificar": 40, "revisar": 30}      # actividades por lote
PASO = {"clasificar": "ia_clasifica", "revisar": "ia_revisa"}
VENCE = 2 * 3600
INTENTOS = 2
A_LA_VEZ = 3
# {modelo} se reemplaza. El texto del lote entra por la entrada estándar. Se puede cambiar en config.json → "motores".
MOTORES = {
    "claude": ["claude", "-p", "--model", "{modelo}", "--tools", "", "--output-format", "json", "--no-session-persistence",
               "--strict-mcp-config", "--setting-sources", "", "--effort", "low", "--system-prompt", "Respondes sólo con las líneas pedidas."],
    "gemini": ["gemini", "-m", "{modelo}", "-p", "Sigue las instrucciones del texto recibido."],
}
ALIAS = {"haiku": "claude", "sonnet": "claude", "opus": "claude"}


def instruccion(tarea: str) -> str:
    return (base.REPO / "flujo/tareas" / f"{tarea}.md").read_text("utf-8").split("## Instrucción", 1)[1].strip()


def _plano(t: str, n: int) -> str:
    t = re.sub(r"\s+", " ", anonimizar(t)).strip()
    return t if len(t) <= n else t[:n] + "…"


# ------------------------------------------------------------------ qué falta

def pendientes(b: Base, tarea: str) -> list[dict]:
    """Lo que la IA debe mirar y nadie tiene tomado ahora."""
    tomado = {i for r in b.c.execute("SELECT ids FROM lotes WHERE estado='abierto' AND vence>? AND tarea=?", (time.time(), tarea)) for i in json.loads(r[0])}
    hechos = {r[0] for r in b.c.execute("SELECT actividad FROM hechos WHERE tarea=? AND (listo=1 OR intentos>=?)", (tarea, INTENTOS))}
    fuera = tomado | hechos
    if tarea == "ubicar":
        return [a for a in b.archivos("paso='leido' AND estado='ok'") if a["extra"].get("pide_ubicar") and not a["extra"].get("ubicar_ia") and a["id"] not in fuera]
    out = []
    for a in b.archivos("paso=? AND estado='ok'", PASO[tarea]):
        out += [x for x in pasos.actividades(a["id"]) if x["id"] not in fuera and pasos.necesita(x, tarea)]
    return out


@lru_cache(maxsize=512)
def _leido(doc: str, bloque: str) -> str:
    """Texto que está dentro de una imagen (afiches, recetas, cuentos escaneados), leído en el propio Mac."""
    p = banco.original(doc)
    if not p or p.suffix != ".pdf":
        return ""
    x = next(e for e in banco.documento(doc)["bloques"] if e["id"] == bloque)
    # Cada lote vuelve a pedir la misma lectura: queda guardada, y cambia de nombre si cambia el recorte.
    clave = hashlib.sha256(json.dumps([doc, x["piezas"]], sort_keys=True).encode()).hexdigest()[:24]
    guardado = base.CASA / "leido" / f"{clave}.txt"
    if guardado.exists():
        return guardado.read_text("utf-8")
    try:
        from nucleo.pdf import PDF, ocr_imagen
        out, hoja = [], PDF(p)
        with tempfile.TemporaryDirectory() as t:
            for k, z in enumerate(x["piezas"]):
                f = os.path.join(t, f"{k}.png")
                hoja.recorte(z, 150).convert("L").save(f, compress_level=1)
                out += [l["texto"] for l in ocr_imagen(f)]
    except Exception:
        return ""       # no se guarda: se intenta de nuevo en el próximo lote
    guardado.parent.mkdir(parents=True, exist_ok=True)
    guardado.write_text(" ".join(out), "utf-8")
    return " ".join(out)


def _estimulo(doc: str, e: dict, largo: int) -> str:
    t = e["texto"]
    if e["imagenes"]:
        o = _leido(doc, e["id"])
        # Lo leído dentro de una imagen no estaba en el texto que se revisó al entrar: se controla aquí.
        if len(o.split()) > len(t.split()) + 6 and not pasos.datos_personales(o):
            t = o
    return _plano(t, largo) + (" (con imagen)" if e["imagenes"] else "")


def _linea(n: int, x: dict, vistos: dict, largo: int = 900) -> str:
    """Una actividad por línea. La lectura que comparten varias preguntas va una sola vez: {T1: texto} y después {T1}."""
    d = {e["id"]: e for e in banco.documento(x["doc"])["bloques"]}
    est = []
    for e in x["estimulos"]:
        if e in vistos:
            est.append("{" + vistos[e] + "}")
        elif e in d:
            vistos[e] = f"T{len(vistos) + 1}"
            est.append("{" + vistos[e] + ": " + _estimulo(x["doc"], d[e], 2500 if "Leng" in x["asignatura"] else 700) + "}")
    # Sin el número propio de la pregunta: con dos números por línea, los modelos a veces responden con el equivocado.
    t = (x["instruccion"][:160] + " " if x["instruccion"] else "") + re.sub(r"^\W*\d{1,3}\s*[.)°º\-–:|]+\s*", "", x["texto"])
    return f"[{n}] {' '.join(est)}{' ' if est else ''}{_plano(t, largo)}{' (con imagen)' if x['imagenes'] else ''}"


def pedir(b: Base, tarea: str, modelo: str, maximo: int = 0) -> tuple[str, str] | None:
    """Reserva un lote por dos horas. Devuelve (id del lote, texto para la IA) o None si no queda nada."""
    if tarea not in TAREAS:
        raise SystemExit("La tarea debe ser: " + ", ".join(TAREAS))
    p = pendientes(b, tarea)
    if tarea == "revisar":                                     # la segunda opinión la da otro modelo
        propio = {r[0] for r in b.c.execute("SELECT actividad FROM hechos WHERE tarea='clasificar' AND modelo=?", (modelo,))}
        p = [x for x in p if x["id"] not in propio]
    if not p:
        return None
    maximo = min(maximo or TAREAS[tarea], TAREAS[tarea])
    if tarea == "ubicar":
        lote = p[:maximo]
        c = metadatos.catalogo()
        cuerpo = ["Cursos: " + " | ".join(c["cursos"]), "Asignaturas: " + " | ".join(c["asignaturas"]), ""]
        cuerpo += [f"[{n}] {_plano(a['origen'], 200)} — {_plano(base.texto_de(a['id']), 500)}" for n, a in enumerate(lote, 1)]
    else:
        # Un lote = un curso y una asignatura: así el catálogo de OA se manda una sola vez.
        g = defaultdict(list)
        for x in p:
            g[x["curso"], x["asignatura"]].append(x)
        (curso, asig), xs = max(g.items(), key=lambda kv: len(kv[1]))
        lote = xs[:maximo]
        cuerpo = [f"Curso: {curso}. Asignatura: {asig}."]
        if tarea == "clasificar":
            cuerpo.append("Habilidades: " + " | ".join(HABILIDADES.get(grupo(asig)) or ["(dejar vacío)"]))
            cuerpo += [f"{k}: {_plano(v['desc'], 170)}" for k, v in SugeridorOA(curso, asig).oa.items()]
        cuerpo.append("")
        vistos: dict = {}
        cuerpo += [_linea(n, x, vistos) for n, x in enumerate(lote, 1)]
    i = f"L-{secrets.token_hex(3)}"
    with b.c:
        b.c.execute("INSERT INTO lotes(id,tarea,modelo,ids,creado,vence,estado) VALUES(?,?,?,?,?,?,'abierto')",
                    (i, tarea, modelo, json.dumps([x["id"] for x in lote]), time.time(), time.time() + VENCE))
    return i, instruccion(tarea) + "\n\n" + "\n".join(cuerpo) + "\n"


def soltar(b: Base, lote: str) -> None:
    with b.c:
        b.c.execute("UPDATE lotes SET estado='soltado' WHERE id=? AND estado='abierto'", (lote,))


# ------------------------------------------------------------------ recibir y validar

def entregar(b: Base, lote: str, respuesta: str, tokens: int = 0) -> dict:
    r = b.c.execute("SELECT * FROM lotes WHERE id=?", (lote,)).fetchone()
    if not r:
        raise SystemExit(f"No existe el lote {lote}")
    if r["estado"] != "abierto":
        raise SystemExit(f"El lote {lote} ya está {r['estado']}")
    ids, tarea = json.loads(r["ids"]), r["tarea"]
    leidas: dict[int, list[str]] = {}
    malas: list[str] = []
    corrida = False
    for li in respuesta.splitlines():
        m = re.match(r"\s*[`*-]*\s*\[?(\d{1,3})\]?\s*;(.*)$", li)
        if not m:
            continue
        n = int(m[1])
        if not 1 <= n <= len(ids):
            corrida = True
        elif n in leidas:
            malas.append(f"{n}: respondida dos veces")
        else:
            leidas[n] = [c.strip(" `") for c in m[2].split(";")]
    if corrida:                                               # numeración inventada: las respuestas pueden estar corridas
        leidas, malas = {}, ["Hay números que no están en el lote. Se rechaza completo: usa sólo los números entre corchetes."]
    f = {"ubicar": _ubicar, "clasificar": _clasificar, "revisar": _revisar}[tarea]
    buenas = f(b, {ids[n - 1]: (n, c) for n, c in leidas.items()}, r["modelo"], malas)
    with b.c:
        for i in ids:
            ok = i in buenas
            b.c.execute("INSERT INTO hechos VALUES(?,?,?,1,?,'') ON CONFLICT(actividad,tarea) DO UPDATE SET intentos=intentos+1, listo=excluded.listo, modelo=excluded.modelo",
                        (i, tarea, r["modelo"], int(ok)))
        b.c.execute("UPDATE lotes SET estado='entregado', tokens=?, aceptadas=?, rechazadas=? WHERE id=?", (tokens, len(buenas), len(ids) - len(buenas), lote))
    _agotados(b, tarea, [i for i in ids if i not in buenas])
    pasos.avanzar(b)
    return {"lote": lote, "aceptadas": len(buenas), "sin_aceptar": len(ids) - len(buenas), "avisos": malas[:20]}


def _agotados(b: Base, tarea: str, ids: list[str]) -> None:
    """Tras dos intentos fallidos no se gasta más: pasa a una persona."""
    for i in ids:
        h = b.c.execute("SELECT intentos FROM hechos WHERE actividad=? AND tarea=?", (i, tarea)).fetchone()
        if not h or h[0] < INTENTOS:
            continue
        with b.c:
            b.c.execute("UPDATE hechos SET listo=1, nota='sin respuesta válida' WHERE actividad=? AND tarea=?", (i, tarea))
        if tarea == "ubicar":
            a = b.archivo(i)
            b.cambiar(i, extra={**a["extra"], "ubicar_ia": True})
        else:
            banco.decidir({i: {"duda": True}}, "ia")


def _ubicar(b: Base, resp: dict, modelo: str, malas: list[str]) -> set[str]:
    c = metadatos.catalogo()
    ok = set()
    for i, (n, col) in resp.items():
        curso, asig = (col + ["", ""])[:2]
        if curso and curso not in c["cursos"] or asig and asig not in c["asignaturas"]:
            malas.append(f"{n}: curso o asignatura fuera de la lista")
            continue
        a = b.archivo(i)
        b.cambiar(i, f"Propuesto: {curso or 'curso sin definir'}, {asig or 'asignatura sin definir'}", quien=modelo,
                  curso=a["curso"] or curso, asignatura=a["asignatura"] or asig, extra={**a["extra"], "ubicar_ia": True})
        ok.add(i)
    return ok


def _bloques(ids) -> dict[str, dict]:
    docs = {i.rsplit("-", 1)[0] for i in ids}
    return {x["id"]: x for d in docs for x in pasos.actividades(d)}


def _clasificar(b: Base, resp: dict, modelo: str, malas: list[str]) -> set[str]:
    xs, sug, cambios = _bloques(resp), {}, {}
    for i, (n, col) in resp.items():
        x = xs.get(i)
        if not x:
            continue
        oa, hab, niv, clave, duda = (col + [""] * 5)[:5]
        k = (x["curso"], x["asignatura"])
        if k not in sug:
            sug[k] = SugeridorOA(*k).oa
        m = re.fullmatch(r"(?:OA\s*)?0*(\d{1,2})", oa, re.I)
        cod = f"OA {int(m[1])}" if m else None
        habs = HABILIDADES.get(grupo(x["asignatura"])) or []
        hab = hab.lower()
        if cod is None or (cod != "OA 0" and cod not in sug[k]):
            malas.append(f"{n}: el OA «{oa}» no existe en {k[0]} {k[1]}")
            continue
        if habs and hab not in habs:
            malas.append(f"{n}: habilidad «{hab}» fuera de la lista")
            continue
        if niv not in ("1", "2", "3"):
            malas.append(f"{n}: el nivel debe ser 1, 2 o 3")
            continue
        letras = {a[0] for a in x["alternativas"]}
        clave = clave.upper().strip(".) ")
        if clave and letras and clave not in letras:
            malas.append(f"{n}: la clave {clave} no es una alternativa")
            continue
        oficial = bool(x["clave"]) and x["clave_origen"] != "ia"
        # Con clave oficial o con imágenes que la IA no ve, dudar de la clave no aporta.
        c: dict = {"habilidad": hab if habs else "", "nivel": niv, "duda": cod == "OA 0" or (bool(duda) and not oficial and not x["imagenes"])}
        # Lo que declara el propio documento vale más que la opinión de la IA.
        if pasos.oa_de(x)["origen"] not in ("declarado", "tabla", "validado"):
            c["referentes"] = [r for r in x["referentes"] if r["marco"] != "OA"] + ([{"marco": "OA", "codigo": cod, "origen": "ia"}] if cod != "OA 0" else [])
        else:
            c["duda"] = False
        if clave and letras:
            if not x["clave"]:
                c["clave"], c["clave_origen"] = clave, "ia"
            elif x["clave"] != clave and x["clave_origen"] != "ia" and not x["imagenes"]:
                c["duda"], c["observacion"] = True, f"Clave por confirmar: la pauta dice {x['clave']} y la IA obtuvo {clave}."
        cambios[i] = c
    banco.decidir(cambios, "ia")
    return set(cambios)


def _revisar(b: Base, resp: dict, modelo: str, malas: list[str]) -> set[str]:
    xs, cambios = _bloques(resp), {}
    for i, (n, col) in resp.items():
        x = xs.get(i)
        if not x:
            continue
        clave, prob = col[0].upper().strip(".) "), "; ".join(c for c in col[1:] if c)
        letras = {a[0] for a in x["alternativas"]}
        if clave not in letras | {"?"}:
            malas.append(f"{n}: la clave «{clave}» no es una alternativa")
            continue
        c: dict = {"revisado": True, "observacion": _plano(prob, 220) if len(prob) > 3 else ""}
        if clave == "?":
            c["observacion"] = ""                                 # le faltó ver algo; no significa que la pregunta esté mala
        elif not x["clave"]:
            c["clave"], c["clave_origen"] = clave, "ia"
        elif x["clave"] == clave:
            c["clave_confirmada"] = True
        elif not c["observacion"]:
            c["observacion"] = f"Clave por confirmar: figura {x['clave']}, pero en la revisión resultó {clave}."
        cambios[i] = c
    banco.decidir(cambios, "ia")
    return set(cambios)


# ------------------------------------------------------------------ hacerlo solo, con los límites del plan

def correr(b: Base, tarea: str, modelo: str, max_lotes: int = 5, avisar=print) -> Counter:
    """Pide y entrega lotes con un programa instalado (claude o gemini). Se detiene ante el primer fallo del programa."""
    motor = ALIAS.get(modelo) or ("claude" if modelo.startswith("claude") else "gemini" if modelo.startswith("gemini") else None)
    plantilla = {**MOTORES, **base.config().get("motores", {})}.get(motor or modelo)
    if not plantilla:
        raise SystemExit(f"No sé cómo ejecutar «{modelo}». Agrega su comando en {base.CASA / 'config.json'} → motores.")
    cmd = [c.replace("{modelo}", modelo) for c in plantilla]
    entorno = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE") or k == "CLAUDE_CONFIG_DIR"}
    def consultar(texto: str) -> tuple[str, int]:
        r = subprocess.run(cmd, input=texto, capture_output=True, text=True, timeout=900, env=entorno, cwd=tempfile.gettempdir())
        salida, tok = _leer_salida(r.stdout)
        if r.returncode or not salida.strip():
            raise RuntimeError((r.stderr or r.stdout or "sin respuesta")[:300])
        return salida, tok

    t = Counter()
    # Se consulta a la IA de a varios lotes; la base sólo la toca este hilo.
    with ThreadPoolExecutor(A_LA_VEZ) as grupo_:
        while t["pedidos"] < max_lotes and not t["detenido"]:
            en_curso = []
            while len(en_curso) < A_LA_VEZ and t["pedidos"] < max_lotes and (p := pedir(b, tarea, modelo)):
                en_curso.append((p[0], grupo_.submit(consultar, p[1])))
                t["pedidos"] += 1
            if not en_curso:
                break
            for lote, f in en_curso:
                try:
                    salida, tok = f.result()
                except (OSError, subprocess.TimeoutExpired, RuntimeError) as e:
                    soltar(b, lote)
                    avisar(f"Me detengo: {modelo} no respondió ({e}). Lo hecho queda guardado; vuelve a intentarlo más tarde.")
                    t["detenido"] = 1
                    continue
                x = entregar(b, lote, salida, tok)
                t.update(lotes=1, aceptadas=x["aceptadas"], sin_aceptar=x["sin_aceptar"], tokens=tok)
                avisar(f"{lote} · {tarea} · {modelo}: {x['aceptadas']} aceptadas, {x['sin_aceptar']} sin aceptar, {tok} tokens" + (" · " + "; ".join(x["avisos"][:3]) if x["avisos"] else ""))
    del t["pedidos"]
    return t


def _leer_salida(s: str) -> tuple[str, int]:
    try:
        d = json.loads(s)
    except ValueError:
        return s, 0
    if d.get("is_error"):
        raise RuntimeError(str(d.get("result"))[:300])
    u = d.get("usage", {})
    return d.get("result", ""), sum(u.get(k, 0) or 0 for k in ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))


def uso(b: Base) -> list[dict]:
    return [dict(r) for r in b.c.execute("SELECT tarea,modelo,COUNT(*) lotes,SUM(aceptadas) actividades,SUM(tokens) tokens,SUM(rechazadas) rechazadas "
                                         "FROM lotes WHERE estado='entregado' GROUP BY tarea,modelo ORDER BY tarea")]
