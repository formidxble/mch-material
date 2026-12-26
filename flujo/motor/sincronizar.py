"""Publica el avance para el panel y aplica lo que las personas aprobaron en él. Ver CONTRATO.md."""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from bloques import HABILIDADES, grupo
from nucleo import banco, vista
from nucleo.clasificar import SugeridorOA
from revisor import metadatos
from revisor.principal import leer_drive_id

from . import base, ia, pasos, perfiles
from .base import Base

MAX_REVISION = 600
SIMCE = base.REPO / "public/data/simce-2025.json"


def _escribir(p: Path, dato) -> bool:
    """Escribe sobre el mismo archivo (Drive conserva su enlace) y sólo si algo cambió, aparte de la hora."""
    p.parent.mkdir(parents=True, exist_ok=True)
    igual = lambda d: json.dumps({k: v for k, v in d.items() if k != "generado"}, ensure_ascii=False, sort_keys=True)
    try:
        if igual(json.loads(p.read_text("utf-8"))) == igual(dato):
            return False
    except (FileNotFoundError, ValueError):
        pass
    p.write_text(json.dumps(dato, ensure_ascii=False), "utf-8")
    return True


# ------------------------------------------------------------------ lo que ve el panel

def estado(b: Base, incluir_solo_local: bool = False) -> dict:
    fs = []
    drv = base.drive_disponible() if incluir_solo_local else None
    for a in b.archivos("1 ORDER BY actualizado DESC"):
        solo_local = bool(a["extra"].get("solo_local"))
        if solo_local and not incluir_solo_local:
            continue
        if not solo_local and not a["drive_id"] and Path(a["ruta"]).exists():
            a["drive_id"] = leer_drive_id(a["ruta"]) or ""
            if a["drive_id"]:
                with b.c:
                    b.c.execute("UPDATE archivos SET drive_id=? WHERE id=?", (a["drive_id"], a["id"]))
        act = pasos.actividades(a["id"]) if (banco.RAIZ / "documentos" / f"{a['id']}.json").exists() else []
        ex = a.get("extra") or {}
        cat, marco_ef = perfiles.categoria_efectiva(a, base.texto_de(a["id"]))
        rev_doc = pasos.pendiente_doc(a)
        fila = {**{k: a[k] for k in ("id", "nombre", "curso", "asignatura", "unidad", "tipo", "paso", "estado", "detalle", "actualizado", "drive_id")},
                "categoria": cat, "categoria_nombre": perfiles.nombre_categoria(cat),
                "revisar_doc": rev_doc,
                "calidad": {
                    "marco": marco_ef,
                    "hallazgos_locales": ex.get("hallazgos_locales") or [],
                    "especificaciones": ex.get("especificaciones") or {},
                    "auditoria_ia": ex.get("auditoria_ia") or {},
                },
                "bloques": len(act), "por_aprobar": sum(map(pasos.por_aprobar, act)), "historial": b.historial(a["id"])[-12:]}
        if a["paso"] == "persona" and (a["estado"] == "ok" or rev_doc):
            fila["estado"] = "espera_persona"
        if incluir_solo_local:
            fila["solo_local"] = solo_local
            fila["pide_ubicar"] = bool(a["extra"].get("pide_ubicar")) and not (a["curso"] and a["asignatura"])
            fila["ruta_rel"] = "" if solo_local else pasos._ruta_rel_drive(a["ruta"], drv)
        fs.append(fila)
    c = metadatos.catalogo()
    rech = [dict(r) for r in b.c.execute("SELECT id,fecha,usuario,resultado motivo FROM acciones WHERE resultado<>'ok' ORDER BY fecha DESC LIMIT 20")]
    return {"version": 1, "generado": base.ahora(), "pasos": [dict(zip(("id", "nombre", "quien"), p)) for p in base.PASOS],
            "archivos": fs, "ia": ia.uso(b), "rechazos": rech,
            "catalogo": {"cursos": c["cursos"], "asignaturas": c["asignaturas"], "categorias": perfiles.CATALOGO_CATEGORIAS}}


def por_revisar(b: Base) -> list[dict]:
    """Actividades que necesitan una persona: primero lo importado, después el banco que ya estaba separado."""
    aqui = {a["id"]: a for a in b.archivos()}
    docs = [a["id"] for a in aqui.values() if a["paso"] == "persona" and a["estado"] == "ok"]
    docs += [d["id"] for d in banco.documentos() if d["id"] not in aqui]
    out = []
    for i in docs:
        out += [x for x in pasos.actividades(i) if pasos.por_aprobar(x) and "sin_texto" not in x["alertas"] and "respondida" not in x["alertas"]]
        if len(out) >= MAX_REVISION:
            break
    return out[:MAX_REVISION]


def revision(xs: list[dict], b: Base | None = None) -> dict:
    meta_docs = {a["id"]: a for a in b.archivos()} if b is not None else {}
    oas, habs, out = {}, {}, []
    for x in xs:
        k = f"{x['curso']}|{x['asignatura']}"
        if k not in oas:
            oas[k] = {o: re.sub(r"\s+", " ", d["desc"])[:260] for o, d in SugeridorOA(x["curso"], x["asignatura"]).oa.items()}
            habs[k] = list(HABILIDADES.get(grupo(x["asignatura"])) or [])
        a_doc = meta_docs.get(x["doc"], {})
        cat, marco = perfiles.categoria_efectiva(a_doc, base.texto_de(x["doc"])) if a_doc else ("", {})
        if cat == "ensayo_paes":
            prueba = marco.get("prueba") or perfiles.detectar_prueba_paes(a_doc.get("origen", ""), x["nombre"], "", x["asignatura"])
            for pc, pdesc in perfiles.codigos_paes(prueba).items():
                oas[k].setdefault(pc, pdesc)
            for ph in perfiles.habilidades_paes(prueba):
                if ph not in habs[k]:
                    habs[k].append(ph)
        o = pasos.referente_principal(x)
        refs_extra = [f"{r['marco']}: {r['codigo']}" for r in x["referentes"] if not (r["marco"] == o["marco"] and r["codigo"] == o["codigo"])] if o.get("codigo") else [f"{r['marco']}: {r['codigo']}" for r in x["referentes"]]
        obs = x.get("observacion") or ("Contiene imagen: confirmar clave mirando la vista previa." if x.get("visual_pendiente") else ("La IA no está segura de esta clasificación." if x.get("duda") else ""))
        out.append({"id": x["id"], "doc": x["doc"], "archivo": x["nombre"], "curso": x["curso"], "asignatura": x["asignatura"],
                    "categoria": cat, "categoria_nombre": perfiles.nombre_categoria(cat),
                    "referentes_extra": refs_extra,
                    "visual_pendiente": bool(x.get("visual_pendiente")),
                    "texto": x["texto"][:1500], "alternativas": x["alternativas"], "oa": o["codigo"], "habilidad": x["habilidad"], "nivel": str(x["nivel"]),
                    "clave": x["clave"], "origen": {"oa": "persona" if o["origen"] == "validado" else o["origen"],
                                                    "clave": "ia" if x["clave_origen"] == "ia" else "persona" if x["clave_origen"] == "persona" else "pauta" if x["clave"] else ""},
                    "estado": x["estado"], "alertas": x["alertas"],
                    "observacion": obs})
    return {"version": 1, "generado": base.ahora(), "oa": oas, "habilidades": habs, "actividades": out}


def vistas(xs: list[dict], sis: Path) -> int:
    g = defaultdict(list)
    for x in xs:
        g[x["doc"]].append(x)
    n = 0
    for doc, ys in g.items():
        p = sis / "vistas" / f"{doc}.json"
        try:
            hay = set(json.loads(p.read_text("utf-8")))
        except (FileNotFoundError, ValueError):
            hay = set()
        if {y["id"] for y in ys} <= hay:
            continue
        d = {e["id"]: e for e in banco.documento(doc)["bloques"]}
        v = {}
        for y in ys:
            try:
                v[y["id"]] = "".join(vista.ver({"doc": doc, **d[e]}) for e in y["estimulos"] if e in d) + vista.ver(y)
            except Exception:                              # sin vista, el panel muestra el texto
                continue
        n += _escribir(p, v)
    return n


def evaluacion() -> dict:
    s = json.loads(SIMCE.read_text("utf-8")) if SIMCE.exists() else {"resultados": []}
    # Quien pueda leer la carpeta de Drive podría abrir este archivo: el DIA sólo se incluye si se pide en config.json.
    dia = (banco.leer(banco.RAIZ / "evaluaciones/dia.json", []) or []) if base.config().get("dia_en_panel") else []
    return {"version": 1, "generado": base.ahora(), "simce": s["resultados"], "dia": [{k: v for k, v in d.items() if k != "preguntas"} for d in dia],
            "prioridades": prioridades(dia)}


def prioridades(dia: list[dict], bajo: float = 50, por_grupo: int = 6) -> list[dict]:
    """OA con menos de la mitad de respuestas correctas en el nivel, y cuánto material hay para trabajarlos."""
    acc: dict[tuple, list] = defaultdict(lambda: [0.0, 0, 0])
    for d in dia:
        for o in d["oa"]:
            t = acc[d["curso"], d["asignatura"], o["oa"]]
            n = d["estudiantes"] or 1
            t[0] += o["logro"] * n
            t[1] += n
            t[2] = max(t[2], o["preguntas"])
    mats, acts = Counter(), Counter()
    for m in banco.materiales():
        for o in set(re.findall(r"OA \d+", m["oas_codigos"] or "")):
            mats[m["curso"], m["asignatura"], o] += 1
    for x in banco.bloques(False):
        o = pasos.oa_de(x)
        if x["clase"] in ("item", "actividad") and not x.get("igual_a") and o["origen"] not in ("", "sugerido"):
            acts[x["curso"], x["asignatura"], o["codigo"]] += 1
    g = defaultdict(list)
    for (c, a, o), (s, n, q) in acc.items():
        if s / n < bajo:
            g[c, a].append((s / n, o, q))
    out = []
    for (c, a), ls in g.items():
        cat = SugeridorOA(c, a).oa
        for logro, o, q in sorted(ls, key=lambda t: (t[2] < 2, t[0]))[:por_grupo]:   # con una sola pregunta el dato es débil
            out.append({"curso": c, "asignatura": a, "oa": o, "descripcion": re.sub(r"\s+", " ", cat.get(o, {}).get("desc", ""))[:220], "logro": round(logro, 1),
                        "preguntas": q, "actividades_banco": acts[c, a, o], "materiales": mats[c, a, o]})
    return out


# ------------------------------------------------------------------ lo que las personas deciden

def _actividad(x: dict) -> str:
    i, c = x.get("actividad", ""), x.get("cambios")
    doc = i.rsplit("-", 1)[0]
    if not re.fullmatch(r"[\w.\-]+", i) or not isinstance(c, dict) or not (banco.RAIZ / "documentos" / f"{doc}.json").exists():
        return "La actividad ya no existe"
    y = {z["id"]: z for z in pasos.actividades(doc)}.get(i)
    if not y:
        return "La actividad ya no está por revisar"
    d: dict = {}
    if "estado" in c:
        if c["estado"] not in ("propuesto", "aprobado", "descartado"):
            return "Estado no válido"
        d["estado"] = c["estado"]
    todos_paes = {pc for m in perfiles.PAES_EJES.values() for pc in m}
    if c.get("oa"):
        if c["oa"].startswith("PAES-"):
            if c["oa"] not in todos_paes:
                return f"{c['oa']} no es un código PAES válido"
        elif c["oa"] not in SugeridorOA(y["curso"], y["asignatura"]).oa:
            return f"{c['oa']} no existe en {y['curso']} {y['asignatura']}"
    letras = {a[0] for a in y["alternativas"]}
    if c.get("clave") and letras and c["clave"] not in letras:
        return f"La clave {c['clave']} no es una alternativa"
    if c.get("nivel") and c["nivel"] not in ("1", "2", "3"):
        return "Nivel no válido"
    aprueba = d.get("estado") == "aprobado"
    oa = c.get("oa", pasos.referente_principal(y)["codigo"])
    if ("oa" in c or aprueba) and oa:
        marco = "PAES" if oa.startswith("PAES-") else "OA"
        d["referentes"] = [r for r in y["referentes"] if r["marco"] != marco] + [{"marco": marco, "codigo": oa, "origen": "validado"}]
    clave = c.get("clave", y["clave"])
    if "clave" in c or (aprueba and clave):
        d["clave"], d["clave_origen"] = clave, "persona"
    d.update({k: c[k] for k in ("habilidad", "nivel") if k in c})
    if aprueba:
        d["observacion"], d["duda"], d["visual_pendiente"] = "", False, False
    banco.decidir({i: d})
    return "ok"


def _archivo(b: Base, x: dict) -> str:
    a = b.archivo(str(x.get("archivo")))
    if not a:
        return "El archivo ya no existe"
    quien = x.get("usuario") or "persona"
    if a["paso"] == "listo" or not Path(a["ruta"]).exists():
        return "El archivo ya terminó o fue movido"
    if x["accion"] == "descartar":
        if a["extra"].get("solo_local"):
            p = Path(a["ruta"]).resolve()
            cuar = (base.CASA / "cuarentena").resolve()
            if cuar in p.parents and p.exists():
                p.unlink()
            b.cambiar(a["id"], "Descartado en este computador", quien=quien, estado="descartado", detalle="Descartado en este computador")
            return "ok"
        b.mover(a, base.carpeta("descartado"))
        b.cambiar(a["id"], "Descartado", quien=quien, estado="descartado", detalle="Descartado")
        return "ok"
    if x["accion"] == "aprobar_doc":
        if a["paso"] != "persona" and not pasos.pendiente_doc(a):
            return "El documento no está pendiente de aprobación"
        ex = {**a["extra"], "doc_aprobado": quien}
        b.cambiar(a["id"], "Documento aprobado por revisión humana", quien=quien, estado="ok", detalle="", extra=ex)
        pasos.archivar(b, b.archivo(a["id"]), "Documento aprobado", paso=a["paso"])
        return "ok"
    if x["accion"] == "ubicar":
        if a["extra"].get("solo_local"):
            return "Confirma primero que no tiene datos personales"
        c = metadatos.catalogo()
        if x.get("curso") not in c["cursos"] or x.get("asignatura") not in c["asignaturas"] or re.search(r"[/\\]|^\.", x.get("unidad") or ""):
            return "Curso, asignatura o unidad no válidos"
        if x.get("tipo_material") and x["tipo_material"] not in c["tipos"]:
            return "Tipo de material no válido"
        if x.get("categoria") and x["categoria"] not in perfiles.CATEGORIAS:
            return "Categoría no válida"
        if a["paso"] in ("ia_clasifica", "ia_revisa", "ia_pedagogica", "persona"):
            return "El archivo ya está separado; no se puede cambiar de curso"
        ex = {k: v for k, v in a["extra"].items() if k != "pide_ubicar"}
        dat = dict(curso=x["curso"], asignatura=x["asignatura"], unidad=x.get("unidad") or "", extra=ex)
        if x.get("tipo_material"):
            dat["tipo"] = x["tipo_material"]
        if x.get("categoria"):
            dat["categoria"] = x["categoria"]
            ex["categoria_origen"] = "persona"
            ex["categoria_provisional"] = False
            if not x.get("tipo_material"):
                dat["tipo"] = perfiles.CATEGORIAS[x["categoria"]]["tipo_defecto"]
        nota = f"Ubicado en {x['curso']}, {x['asignatura']}" + (f" · {perfiles.nombre_categoria(x['categoria'])}" if x.get("categoria") else "")
    elif x["accion"] == "reintentar":
        if a["extra"].get("solo_local"):
            return "Confirma primero que no tiene datos personales"
        dat, nota = {}, "Se vuelve a intentar"
    elif x["accion"] == "liberar":
        if a["estado"] != "privado":
            return "El archivo no estaba apartado por datos personales"
        ex = {**a["extra"], "liberado": quien}
        ex.pop("solo_local", None)
        dat, nota = {"extra": ex}, "Una persona confirmó que no tiene datos personales"
    else:
        return "Acción desconocida"
    if a["estado"] == "duplicado":
        return "Es un duplicado: ya está en el banco"
    b.mover(a, base.carpeta("proceso"))
    b.cambiar(a["id"], nota, quien=quien, estado="ok", detalle="", **({"paso": "registrado"} if a["estado"] in ("error", "privado") else {}), **dat)
    return "ok"


def accion_local(b: Base, x: dict) -> str:
    """Aplica una acción desde la interfaz local en este computador, avanza y sincroniza Drive."""
    x = {**x, "usuario": x.get("usuario") or "persona"}
    res = _actividad(x) if x.get("tipo") == "actividad" else _archivo(b, x) if x.get("tipo") == "archivo" else "Acción desconocida"
    if res == "ok":
        pasos.avanzar(b)
        sincronizar(b)
    return res


def aplicar(b: Base) -> tuple[Counter, list[Path]]:
    """Aplica las acciones del panel en orden. Los archivos se apartan recién cuando el avance ya se publicó."""
    r, leidas = Counter(), []
    d = base.carpeta("sistema") / "acciones"
    d.mkdir(exist_ok=True)
    for p in sorted(d.glob("*.json")):
        try:
            x = json.loads(p.read_text("utf-8"))
            i = str(x["id"])
        except (ValueError, KeyError, OSError, TypeError):
            r["ilegibles"] += 1                              # Drive aún la está bajando: se intenta en la próxima vuelta
            continue
        leidas.append(p)
        if b.c.execute("SELECT 1 FROM acciones WHERE id=?", (i,)).fetchone():
            continue
        try:
            res = _actividad(x) if x.get("tipo") == "actividad" else _archivo(b, x) if x.get("tipo") == "archivo" else "Acción desconocida"
        except Exception as e:
            res = f"Error: {type(e).__name__}: {e}"[:200]
        with b.c:
            b.c.execute("INSERT INTO acciones VALUES(?,?,?,?)", (i, x.get("fecha", ""), x.get("usuario", ""), res))
        r["aplicadas" if res == "ok" else "rechazadas"] += 1
    if leidas:
        pasos.avanzar(b)
    return r, leidas


def sincronizar(b: Base) -> Counter:
    r, leidas = aplicar(b)
    sis = base.carpeta("sistema")
    xs = por_revisar(b)
    r["vistas"] = vistas(xs, sis)
    r["revision"] = _escribir(sis / "revision.json", revision(xs, b=b))
    r["evaluacion"] = _escribir(sis / "evaluacion.json", evaluacion())
    e = estado(b)
    if not _escribir(sis / "estado.json", e):                # deja constancia de que el computador sigue encendido
        (sis / "estado.json").write_text(json.dumps(e, ensure_ascii=False), "utf-8")
    ap = sis / "acciones" / "aplicadas"
    ap.mkdir(exist_ok=True)
    for p in leidas:
        p.rename(ap / p.name)
    return +r


def publicar(b: Base) -> Path:
    """Resumen para la página pública: sólo totales, sin nombres de archivos ni preguntas."""
    e = estado(b)
    nombres = {"error": "con error", "espera_persona": "falta un dato", "privado": "con datos personales", "duplicado": "duplicados", "descartado": "descartados"}
    vivos = [a for a in e["archivos"] if a["estado"] not in ("duplicado", "privado", "descartado")]
    g: dict[tuple, dict] = {}
    for a in vivos:
        if a["curso"] and a["asignatura"]:
            x = g.setdefault((a["curso"], a["asignatura"]), {"curso": a["curso"], "asignatura": a["asignatura"], "archivos": 0, "listos": 0, "actividades": 0, "por_aprobar": 0})
            x["archivos"] += 1
            x["listos"] += a["paso"] == "listo"
            x["actividades"] += a["bloques"]
            x["por_aprobar"] += a["por_aprobar"] if a["paso"] == "persona" else 0
    det = Counter(a["estado"] for a in e["archivos"] if a["estado"] != "ok" and not (a["paso"] == "persona" and a["estado"] == "espera_persona"))
    p = base.REPO / "public/data/importacion.json"
    p.write_text(json.dumps({
        "generado": e["generado"], "panel_url": base.config().get("panel_url", ""),
        "pasos": [{**q, "archivos": sum(a["paso"] == q["id"] for a in vivos)} for q in e["pasos"]],
        "detenidos": [{"motivo": nombres.get(k, k), "archivos": n} for k, n in det.most_common()],
        "por_aprobar": sum(x["por_aprobar"] for x in g.values()), "grupos": list(g.values())}, ensure_ascii=False, indent=1), "utf-8")
    return p
