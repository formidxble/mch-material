"""Los pasos que hace el computador, sin IA y sin gastar nada del plan."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import unicodedata
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

from nucleo import banco, procesar
from nucleo.clasificar import SugeridorOA
from revisor import chequeos, extraer, metadatos, preparador

from . import base, perfiles
from .base import Base, CASA, EXT

CON_ACTIVIDADES = {"Evaluación", "Guía", "Diagnóstico", "Taller/Actividad", "Lectura", "Gestión/Transversal"}
_CAT: dict[str, dict] = {}


def catalogo_md5() -> dict[str, dict]:
    if not _CAT:
        _CAT.update({m["md5_checksum"]: m for m in banco.materiales() if m["md5_checksum"]})
    return _CAT


# ------------------------------------------------------------------ 1. registrar

def registrar(b: Base, carpetas: list[Path] | None = None, copiar: bool = False, limite: int = 0) -> Counter:
    """Toma lo que hay en «1 Por revisar» (o en otra carpeta) y lo pasa a «2 En proceso».
    Con `copiar`, el original queda donde estaba."""
    r = Counter()
    entrada = base.carpeta("entrada")
    for raiz in carpetas or [entrada]:
        for p in sorted(Path(raiz).rglob("*")):
            if limite and r["nuevos"] >= limite:
                return r
            if not p.is_file() or p.name.startswith((".", "~$")):
                continue
            if p.suffix.lower() not in EXT:
                r["otro formato"] += 1
                continue
            if not base.quieto(p):
                r["copiándose todavía"] += 1
                continue
            h = base.md5(p)
            rel = str(p.relative_to(raiz))
            previo = b.archivos("md5=?", h)
            if previo and copiar:
                r["ya registrados"] += 1
                continue
            i = "N-" + h[:8]
            if previo:
                k = 2
                while b.archivo(f"{i}-{k}"):
                    k += 1
                i = f"{i}-{k}"
            ya = catalogo_md5().get(h)
            dup = ya and f"Ya está en el banco: {ya['nombre_archivo']} ({ya['curso']}, {ya['asignatura']})" or \
                previo and f"Repetido de {previo[0]['nombre']}" or ""
            if copiar:
                if dup:                                       # no se copia algo que ya se tiene
                    r["ya en el banco"] += 1
                    continue
                dst = base.carpeta("proceso") / base.nombre_seguro(p.name)
                k = 2
                while dst.exists():
                    dst = dst.with_name(f"{p.stem} ({k}){p.suffix}")
                    k += 1
                shutil.copyfile(p, dst)
                ruta = dst
            else:
                ruta = p
            b.crear(id=i, md5=h, nombre=p.name, ruta=str(ruta), origen=rel, paso="registrado", extra={})
            a = b.archivo(i)
            if dup:
                b.mover(a, base.carpeta("duplicado"))
                b.cambiar(i, dup, estado="duplicado", detalle=dup)
                r["duplicados"] += 1
            else:
                if not copiar:
                    b.mover(a, base.carpeta("proceso"))
                b.cambiar(i, "Recibido")
                r["nuevos"] += 1
    return r


# ------------------------------------------------------------------ 2 a 4

_PAL = r"[A-ZÁÉÍÓÚÑ][a-záéíóúñü]+|[A-ZÁÉÍÓÚÑÜ]{3,}"
RE_PERSONA = re.compile(rf"^\W*\d{{0,2}}\W*(?:{_PAL}),?(?:\s+(?:de|del|la|DE|DEL|LA|{_PAL}),?){{2,5}}\W*$")

RE_SALUD = re.compile(r"(?i)trastorno del? (?:espectro|lenguaje|d[eé]ficit)|asperger|d[eé]ficit atencional|diagn[oó]stico m[eé]dico|informe (?:psico|neurol)|necesidades educativas especiales")
RE_SIGLA = re.compile(r"\b(?:TEA|TDAH?|NEE[PT]?|PIE|FIL)\b")          # en mayúsculas: «pie» y «tea» son palabras comunes


def datos_personales(texto: str) -> str:
    """Motivo por el que un archivo no puede pasar a la IA, o vacío. Ante la duda se aparta: lo libera una persona."""
    if any(x.severidad == "critico" for x in chequeos.chequear_pii(texto)):
        return "Contiene RUT"
    if RE_SALUD.search(texto) or len(RE_SIGLA.findall(texto)) >= 2:
        return "Menciona diagnósticos o necesidades educativas"
    # Una nómina son muchas filas seguidas que sólo tienen un nombre completo.
    seguidas = mejor = 0
    for li in texto.splitlines():
        c = re.split(r"\s*[|\t]\s*", li.strip(" |"))
        c = [x for x in c if x and not re.fullmatch(r"[\d.,%\s\-–xX✓]+", x)]
        if not c:
            continue
        seguidas = seguidas + 1 if RE_PERSONA.match(c[0]) and len(c[0].split()) >= 3 else 0
        mejor = max(mejor, seguidas)
    return "Parece tener una lista de estudiantes" if mejor >= 8 else ""


def leer(b: Base, a: dict) -> None:
    d = extraer.extraer(a["ruta"])
    texto = d.texto
    if d.estado == "escaneado":
        texto = _ocr_pdf(Path(a["ruta"])) or texto
        d.estado = "ok" if len(texto) > 200 else "escaneado"
    if d.estado in ("error", "sin_soporte"):
        b.mover(a, base.carpeta("error"))
        b.cambiar(a["id"], f"No se pudo abrir: {d.detalle}", estado="error", detalle=d.detalle or "No se pudo abrir")
        return
    (CASA / "textos").mkdir(parents=True, exist_ok=True)
    (CASA / "textos" / f"{a['id']}.txt").write_text(texto, "utf-8")
    pii = "" if a["extra"].get("liberado") else datos_personales(texto)
    if pii:
        b.mover(a, base.carpeta("privado"))
        b.cambiar(a["id"], f"{pii}: no pasa a la IA ni al banco", estado="privado", detalle=f"{pii}. Quítalo y vuelve a subirlo.")
        return
    ex = {**a["extra"], "paginas": d.paginas, "lectura": d.estado}
    b.cambiar(a["id"], f"Texto extraído: {len(texto.split())} palabras" + (", leído de imagen" if d.estado == "ok" and d.lineas == [] else ""),
              paso="leido", extra=ex)


def _ocr_pdf(p: Path, max_pag: int = 40) -> str:
    try:
        import tempfile
        import pypdfium2
        from nucleo.pdf import ocr_imagen
    except ImportError:
        return ""
    doc, out = pypdfium2.PdfDocument(str(p)), []
    with tempfile.TemporaryDirectory() as t:
        for i in range(min(len(doc), max_pag)):
            f = Path(t) / f"{i}.png"
            doc[i].render(scale=2).to_pil().save(f)
            out += [x["texto"] for x in ocr_imagen(f)]
    return "\n".join(out)


ASIG = [(r"matem[aá]tic", "Matemática"), (r"lenguaje|lengua y literatura|comprensi[oó]n (?:de )?lect|competencia lectora|simce (?:de )?lectura|\blectura (?:y|e) ", "Lenguaje y Comunicación"),
        (r"historia,? (?:geo|y )|ciencias sociales|\bc\. ?sociales|comprensi[oó]n del medio", "Historia, Geografía y Ciencias Sociales"),
        (r"ciencias naturales|naturaleza|/ciencias/", "Ciencias Naturales"), (r"\bingl[eé]s\b|english", "Inglés")]


def asignatura_de(origen: str, texto: str, m: dict) -> str:
    """Completa lo que el revisor no reconoce. «historia» dentro de un cuento no significa Historia."""
    cab = texto[:400]
    dudosa = m["fuente_asig"] == "encabezado" and m["asignatura"].startswith("Historia") and not re.search(ASIG[2][0], cab, re.I)
    if m["asignatura"] and not dudosa:
        return m["asignatura"]
    for donde in (origen, cab):
        v = [a for p, a in ASIG if re.search(p, donde, re.I)]
        if len(v) == 1:
            return v[0]
    return ""


def tipo_de(nombre: str, tipo: str) -> str:
    n = nombre.lower()
    if perfiles.es_ensayo_escrito("", nombre):
        return tipo
    if re.search(r"pauta|solucionario|ensayo|simce|paes|\bpsu\b", n) and not re.search(r"r[uú]brica|cotejo|apreciaci|ppt", n):
        return "Evaluación"                                   # una pauta se une después a su prueba
    return tipo


def clasificar(b: Base, a: dict) -> None:
    texto = base.texto_de(a["id"])
    # La ruta de origen («SIMCE 4° BÁSICO/Matemática/…») suele decir más que el nombre.
    m = metadatos.inferir(a["origen"], texto)
    oas = chequeos.extraer_oas(texto)
    curso = a["curso"] or m["curso"]
    asig = a["asignatura"] or asignatura_de(a["origen"], texto, m)
    if asig in ("Lenguaje y Comunicación", "Lengua y Literatura") and curso:
        asig = "Lengua y Literatura" if curso[0] in "78" and "Básico" in curso or "Medio" in curso else "Lenguaje y Comunicación"
    uni = a["unidad"] or (m["unidad"] if m["unidad"] != "Transversal" else "") or preparador.inferir_unidad_por_oa(curso, asig, oas)
    tipo_final = a["tipo"] or tipo_de(a["nombre"], m["tipo"])
    ex = {**a["extra"], "anio": m["anio"], "oas": sorted({f"OA {o['num']}" for o in oas}), "docente": bool(m["docente"])}
    cat_actual = a.get("categoria") or ""
    if ex.get("categoria_origen") in ("persona", "ia") and cat_actual in perfiles.CATEGORIAS:
        cat_final = cat_actual
    else:
        cat_final, cat_info = perfiles.inferir_categoria(a["origen"], a["nombre"], texto, tipo_final, asig, curso)
        ex["categoria_provisional"] = cat_info["provisional"]
        ex["marco"] = cat_info["marco"]
        ex["subtipo"] = cat_info["subtipo"]
        ex["categoria_origen"] = "reglas"
    dat = dict(curso=curso, asignatura=asig, unidad=uni, tipo=tipo_final, categoria=cat_final, extra=ex)
    if curso and asig:
        et_cat = perfiles.nombre_categoria(cat_final)
        b.cambiar(a["id"], f"{curso}, {asig}" + (f", {uni}" if uni else "") + (f" · {et_cat}" if et_cat else ""), paso="clasificado", **dat)
    elif ex.get("ubicar_ia"):                               # la IA ya lo intentó
        falta_persona(b, a, "Falta saber " + " y ".join(x for x, v in (("el curso", curso), ("la asignatura", asig)) if not v), **dat)
    else:
        ex["pide_ubicar"] = True
        b.cambiar(a["id"], "No se reconoce el curso o la asignatura: se consulta a la IA", **dat)


def falta_persona(b: Base, a: dict, motivo: str, **k) -> None:
    b.mover(a, base.carpeta("persona"))
    b.cambiar(a["id"], motivo, estado="espera_persona", detalle=motivo, **k)


def como_material(a: dict) -> dict:
    """La misma forma que una fila del catálogo, para usar el separador de bloques."""
    return {"material_id": a["id"], "nombre_archivo": a["nombre"], "curso": a["curso"], "asignatura": a["asignatura"], "unidad": a["unidad"],
            "anio": a["extra"].get("anio") or "", "tipo_recurso": a["tipo"], "fuente_origen": "", "oas_codigos": "",
            "url_drive": f"https://drive.google.com/file/d/{a['drive_id']}/view" if a["drive_id"] else "", "_ruta": a.get("_ruta") or a["ruta"]}


def convertir(a: dict) -> Path | None:
    """Word antiguo a .docx con la herramienta del propio Mac. Pierde las imágenes, así que sólo se usa si no tiene."""
    p = Path(a["ruta"])
    datos = p.read_bytes()
    if datos[:2] == b"PK":                                    # un .docx mal nombrado
        c = CASA / "convertidos" / f"{a['id']}.docx"
        c.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(p, c)
        return c
    if re.search(rb"\x89PNG\r\n|\xff\xd8\xff[\xe0\xe1\xdb]|\x20EMF|\xd7\xcd\xc6\x9a", datos):
        return None
    c = CASA / "convertidos" / f"{a['id']}.docx"
    c.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(["textutil", "-convert", "docx", "-output", str(c), str(p)], capture_output=True, timeout=60)
    return c if r.returncode == 0 and c.exists() else None


def separar(b: Base, docs: list[dict]) -> None:
    pend = []
    for a in docs:
        cat = a.get("categoria") or ""
        if cat in perfiles.CATEGORIAS:
            debe_sep = perfiles.CATEGORIAS[cat]["separa"] or (cat == "instrumento_correccion" and a["extra"].get("subtipo") == "pauta")
        else:
            debe_sep = a["tipo"] in CON_ACTIVIDADES
        ext = Path(a["ruta"]).suffix.lower()
        if ext in (".docx", ".pdf") and debe_sep:
            pend.append(a)
        elif ext == ".doc" and debe_sep:
            c = convertir(a)
            if c:
                a["_ruta"] = str(c)
                pend.append(a)
            else:
                falta_persona(b, a, "Es un Word antiguo (.doc) con imágenes. Ábrelo y guárdalo como .docx para no perderlas.")
        else:
            b.cambiar(a["id"], "No requiere separación en ítems", paso="separado")
    if not pend:
        return
    r = procesar.separar_lista([como_material(a) for a in pend])
    malos = dict(r["malos"])
    for a in pend:
        i = a["id"]
        if i in malos or not (banco.RAIZ / "documentos" / f"{i}.json").exists():
            det = malos.get(i, "No se pudo separar")
            b.mover(a, base.carpeta("error"))
            b.cambiar(i, f"No se pudo separar: {det}", estado="error", detalle=det)
            continue
        n = len(actividades(i))
        if n:
            b.cambiar(i, f"Separado en {n} actividades", paso="separado")
        else:
            pauta = banco.documento(i)["rol"] == "pauta"
            b.cambiar(i, "Pauta de corrección" if pauta else "Sin actividades separables", paso="separado")


def verificar(b: Base, a: dict) -> None:
    """Paso `verificado` (0 tokens): refina la categoría y corre chequeos deterministas según el perfil."""
    i = a["id"]
    texto = base.texto_de(i)
    doc_existe = (banco.RAIZ / "documentos" / f"{i}.json").exists()
    doc_bloques = banco.documento(i) if doc_existe else None
    acts = actividades(i) if doc_existe else []
    cat, info = perfiles.refinar_categoria_con_bloques(a, texto, doc_bloques)
    a_tmp = {**a, "categoria": cat, "extra": {**a["extra"], "marco": info["marco"], "subtipo": info["subtipo"], "categoria_provisional": False}}
    ver = perfiles.verificar_documento(a_tmp, texto, doc_bloques, acts)
    ex = {**a_tmp["extra"], "hallazgos_locales": ver["hallazgos_locales"], "resumen_estructura": ver["resumen_estructura"]}
    if cat == "no_estudiantil" or (cat == "instrumento_correccion" and info["subtipo"] == "pauta"):
        n_mod = sum(1 for h in ver["hallazgos_locales"] if h.get("severidad") == "moderado")
        nota = "Pauta de corrección" if cat == "instrumento_correccion" else "Material sin actividades estudiantiles"
        if n_mod:
            nota += f" ({n_mod} aviso(s))"
        b.cambiar(i, categoria=cat, extra=ex)
        archivar(b, b.archivo(i), nota, paso="listo")
        return
    n_crit = sum(1 for h in ver["hallazgos_locales"] if h.get("severidad") == "critico")
    n_mod = sum(1 for h in ver["hallazgos_locales"] if h.get("severidad") == "moderado")
    b.cambiar(
        i,
        f"Verificación automática ({perfiles.nombre_categoria(cat)}): {n_crit} crítico(s), {n_mod} moderado(s)",
        paso="verificado",
        categoria=cat,
        extra=ex,
    )


def actividades(doc: str) -> list[dict]:
    """Lo que vale la pena revisar: sin repetidos, sin pautas y sin descartados."""
    dec = banco.decisiones_leidas()["bloques"]
    d = banco.documento(doc)
    out = []
    for x in d["bloques"]:
        y = {**{k: d[k] for k in ("curso", "asignatura", "nombre", "rol")}, "doc": doc, **x}
        c = dec.get(x["id"], {})
        y.update({k: v for k, v in c.items() if not k.startswith("_")})
        y["_por"] = c.get("_por", {})
        if y["clase"] in ("item", "actividad") and not y.get("igual_a") and d["rol"] != "pauta" and y["estado"] != "descartado":
            out.append(y)
    return out


def oa_de(x: dict) -> dict:
    return next((r for r in x["referentes"] if r["marco"] == "OA"), {"codigo": "", "origen": ""})


def referente_principal(x: dict) -> dict:
    return next((r for r in x["referentes"] if r["marco"] == "PAES"), None) or oa_de(x)


def por_aprobar(x: dict) -> bool:
    """Qué debe mirar una persona: claves puestas por la IA, OA/marco dudosos, visuales pendientes y observaciones."""
    if x["estado"] != "propuesto":
        return False
    o = referente_principal(x)["origen"]
    return bool(x.get("observacion") or x.get("duda") or x.get("visual_pendiente") or o in ("", "sugerido", "catalogo") or x.get("clave_origen") == "ia"
                or (x["formato"] == "seleccion_multiple" and not x["clave"]))


def asegurar_categoria(b: Base, a: dict) -> dict:
    """Completa `categoria` (y `marco`/`subtipo`) en filas heredadas; sólo para rutas con candado."""
    if a.get("categoria") in perfiles.CATEGORIAS:
        return a
    i = a["id"]
    texto = base.texto_de(i)
    doc_existe = (banco.RAIZ / "documentos" / f"{i}.json").exists()
    doc_bloques = banco.documento(i) if doc_existe else None
    cat, info = perfiles.inferir_categoria(
        a.get("origen", ""), a.get("nombre", ""), texto, a.get("tipo", ""), a.get("asignatura", ""), a.get("curso", "")
    )
    ex = {**a["extra"], "categoria_provisional": info["provisional"], "marco": info["marco"], "subtipo": info["subtipo"], "categoria_origen": "reglas"}
    if doc_bloques and (info["provisional"] or doc_bloques.get("rol") == "pauta"):
        cat, info_ref = perfiles.refinar_categoria_con_bloques({**a, "categoria": cat, "extra": ex}, texto, doc_bloques)
        ex["marco"] = info_ref["marco"]
        ex["subtipo"] = info_ref["subtipo"]
        ex["categoria_provisional"] = False
    b.cambiar(i, categoria=cat, extra=ex)
    return b.archivo(i) or a


def necesita_auditoria(a: dict, act: list[dict] | None = None) -> bool:
    """Determina si el documento requiere revisión pedagógica (`ia_pedagogica` / tarea `auditar`)."""
    cat = a.get("categoria") or ""
    ex = a.get("extra") or {}
    subtipo = ex.get("subtipo", "")
    if cat not in perfiles.CATEGORIAS:
        cat, _ = perfiles.categoria_efectiva(a, base.texto_de(a["id"]))
    if cat == "no_estudiantil" or (cat == "instrumento_correccion" and subtipo == "pauta"):
        return False
    if act is None:
        doc_existe = (banco.RAIZ / "documentos" / f"{a['id']}.json").exists()
        act = actividades(a["id"]) if doc_existe else []
    hay_critico = any(h.get("severidad") == "critico" for h in ex.get("hallazgos_locales") or [])
    if len(act) == 0 and len(base.texto_de(a["id"]).split()) < 40 and not hay_critico:
        return False
    return True


def pendiente_doc(a: dict) -> bool:
    """Indica si el documento requiere aprobación o descarte explícito a nivel documental."""
    ex = a.get("extra") or {}
    if ex.get("doc_aprobado"):
        return False
    aud = ex.get("auditoria_ia") or {}
    hay_critico = any(h.get("severidad") == "critico" for h in ex.get("hallazgos_locales") or [])
    return aud.get("veredicto") in ("ajustar", "rehacer") or hay_critico


# ------------------------------------------------------------------ 8. archivar

COLECCIONES = [
    (r"deg_liceosbicentenario|liceos?\s*bicentenario", "Liceos Bicentenario"),
    (r"mineduc_epja|\bepja\b", "EPJA"),
    (r"mineduc_aprendosinparar|aprendo\s*sin\s*parar", "Aprendo Sin Parar"),
    (r"deg_piap|\bpiap\b", "PIAP"),
    (r"deg_escuelasarriba|escuelas?\s*arriba", "Escuelas Arriba"),
    (r"agencia_(pisa|timss|serce|terce|pirls|iccs)|\b(pisa|timss|serce|terce|pirls|iccs)\b", "Evaluaciones Internacionales"),
    (r"leo\s*primero", "Leo Primero"),
    (r"sumo\s*primero", "Sumo Primero"),
    (r"\baptus\b", "Aptus"),
    (r"santillana", "Santillana"),
    (r"\b(?:ed\.?\s*sm|editorial\s*sm|savia)\b", "Editorial SM"),
    (r"puntaje\s*nacional", "Puntaje Nacional"),
    (r"\bziemax\b", "Ziemax"),
    (r"\btwinkl\b", "Twinkl"),
]


def coleccion_de(a: dict) -> tuple[str, str]:
    """Devuelve `(coleccion, subcarpeta)` si el archivo pertenece a una colección reconocida."""
    texto = f"{a.get('origen', '')} {a.get('nombre', '')}"
    for pat, nombre in COLECCIONES:
        m = re.search(pat, texto, re.I)
        if m:
            if nombre == "Evaluaciones Internacionales":
                sub = (m.group(1) or m.group(2) or "").upper()
                return nombre, sub
            return nombre, ""
    return "", ""


def _prueba_paes_destino(a: dict) -> str:
    ex = a.get("extra") or {}
    cat = a.get("categoria") or ""
    origen = a.get("origen") or ""
    nombre = a.get("nombre") or ""
    curso = a.get("curso") or ""
    asig = a.get("asignatura") or ""
    es_paes = cat == "ensayo_paes" or (
        not perfiles.es_ensayo_escrito(origen, nombre)
        and bool(re.search(r"demre_paes|\b(?:paes|demre|pdt|ptu|psu)\b", f"{origen} {nombre}", re.I))
        and (not curso or "Medio" in curso or curso in ("Electivos", "Transversal"))
    )
    if not es_paes:
        return ""
    prueba = (ex.get("marco") or {}).get("prueba") or perfiles.detectar_prueba_paes(origen, nombre, "", asig)
    return base.nombre_seguro(prueba)


def _es_simce_destino(a: dict) -> bool:
    return (
        a.get("categoria") == "ensayo_simce"
        or bool(re.search(r"_simce\b|\bsimce\b", f"{a.get('origen', '')} {a.get('nombre', '')}", re.I))
    )


def destino(a: dict) -> Path:
    raiz = base.drive() / "archivos"
    prueba = _prueba_paes_destino(a)
    if prueba:
        return raiz / "PAES" / prueba
    if _es_simce_destino(a):
        d = raiz / "SIMCE"
        for part in (a.get("curso"), a.get("asignatura")):
            if part:
                d = d / base.nombre_seguro(part)
        return d
    col, sub = coleccion_de(a)
    if col:
        d = raiz / "Colecciones" / col
        if sub:
            return d / sub
        for part in (a.get("curso"), a.get("asignatura"), a.get("unidad")):
            if part:
                d = d / base.nombre_seguro(part)
        return d
    d = raiz / a["curso"] / a["asignatura"]
    return d / a["unidad"] if a.get("unidad") else d


def reubicar_archivados(b: Base, simular: bool = False) -> Counter:
    """Reubica archivos ya archivados en `archivos/` hacia SIMCE/, PAES/ o Colecciones/<nombre>/ según corresponda."""
    drv = base.drive()
    archivos_dir = (drv / "archivos").resolve()
    r = Counter()
    for a in b.archivos("estado='ok' AND paso IN ('persona','listo')"):
        p = Path(a["ruta"])
        if not p.exists():
            continue
        try:
            p_res = p.resolve()
        except OSError:
            continue
        if archivos_dir not in p_res.parents:
            continue
        if simular:
            cat, marco = perfiles.categoria_efectiva(a, base.texto_de(a["id"]))
            a_eval = {**a, "categoria": cat, "extra": {**a["extra"], "marco": marco or a["extra"].get("marco") or {}}}
        else:
            a_eval = asegurar_categoria(b, a)
        dest = destino(a_eval)
        dest_res = dest.resolve()
        if p_res.parent == dest_res:
            continue
        b.mover(a_eval, dest, simular=simular)
        rel_dest = dest_res.relative_to(drv.resolve())
        if not simular:
            b.cambiar(a_eval["id"], f"Reubicado en {rel_dest}", detalle="")
        partes = dest_res.relative_to(archivos_dir).parts
        etiqueta = "/".join(partes[:2]) if len(partes) >= 2 and partes[0] == "Colecciones" else (partes[0] if partes else "archivos")
        r[etiqueta] += 1
    return r


def archivar(b: Base, a: dict, nota: str, paso: str = "listo") -> None:
    if not a["unidad"] and (CASA / "x").parent.exists() and (banco.RAIZ / "documentos" / f"{a['id']}.json").exists():
        sug = SugeridorOA(a["curso"], a["asignatura"])
        c = Counter(u for x in actividades(a["id"]) for u in sug.oa.get(oa_de(x)["codigo"], {}).get("unidades", [])[:1])
        if c and c.most_common(1)[0][1] >= 0.6 * sum(c.values()):
            a["unidad"] = c.most_common(1)[0][0]
    n = b.mover(a, destino(a))
    b.cambiar(a["id"], f"{nota}. Guardado en {n.parent.relative_to(base.drive())}", paso=paso, unidad=a["unidad"], detalle="")


def _limpiar_nombre_entrada(nombre: str) -> str:
    n = unicodedata.normalize("NFC", nombre or "")
    n = re.sub(r"^.*[\\/]", "", n)
    n = re.sub(r"[\u0000-\u001f\u007f\u200b-\u200f\u202a-\u202e\u2066-\u2069]", "", n)
    n = re.sub(r'[:*?"<>|]', " ", n)
    n = re.sub(r"\s+", " ", n).lstrip(". ").strip()
    n = base.nombre_seguro(n)
    if len(n) > 150:
        ext = Path(n).suffix
        n = n[: max(1, 150 - len(ext))].rstrip(". ") + ext
    return n or "archivo"


def _ruta_rel_drive(ruta: str, drv: Path | None) -> str:
    if not drv or not ruta:
        return ""
    try:
        return str(Path(ruta).resolve().relative_to(drv.resolve()))
    except ValueError:
        return ""


def ingresar_local(b: Base, entradas: list[tuple[Path, str]], on_progreso=None) -> list[dict]:
    """Procesa archivos locales de inmediato: valida, extrae texto/OCR, revisa datos personales
    ANTES de copiar a Google Drive, clasifica y separa actividades en bloques."""
    drv = base.drive()
    total = len(entradas)
    aviso = on_progreso or (lambda *_args: None)
    pendientes: list[dict] = []

    for idx, (ruta_in, rel) in enumerate(entradas, 1):
        p = Path(ruta_in)
        nombre = _limpiar_nombre_entrada(p.name or Path(rel).name)
        aviso(idx, total, nombre, "revisando", "Comprobando archivo y contenido duplicado…")
        if not p.is_file():
            pendientes.append({"id": "", "nombre": nombre, "origen": rel, "paso": "", "estado": "error",
                               "detalle": "No se encontró el archivo en el computador.", "curso": "", "asignatura": "",
                               "unidad": "", "tipo": "", "categoria": "", "categoria_nombre": "", "bloques": 0,
                               "pide_ubicar": False, "solo_local": False, "ruta_drive_rel": ""})
            continue
        if p.suffix.lower() not in EXT:
            pendientes.append({"id": "", "nombre": nombre, "origen": rel, "paso": "", "estado": "ignorado",
                               "detalle": f"Formato no compatible ({p.suffix.lower() or 'sin extensión'}).",
                               "curso": "", "asignatura": "", "unidad": "", "tipo": "", "categoria": "",
                               "categoria_nombre": "", "bloques": 0, "pide_ubicar": False, "solo_local": False,
                               "ruta_drive_rel": ""})
            continue
        if p.stat().st_size == 0:
            pendientes.append({"id": "", "nombre": nombre, "origen": rel, "paso": "", "estado": "error",
                               "detalle": "El archivo está vacío.", "curso": "", "asignatura": "", "unidad": "",
                               "tipo": "", "categoria": "", "categoria_nombre": "", "bloques": 0,
                               "pide_ubicar": False, "solo_local": False, "ruta_drive_rel": ""})
            continue
        try:
            h = base.md5(p)
            ya = catalogo_md5().get(h)
            previos = [x for x in b.archivos("md5=?", h) if x["estado"] != "descartado"]
            if ya or previos:
                if ya:
                    dup = f"Ya está en el banco: {ya['nombre_archivo']} ({ya['curso']}, {ya['asignatura']})"
                    ref = {"id": "", "paso": "listo", "curso": ya["curso"], "asignatura": ya["asignatura"],
                           "unidad": ya.get("unidad", ""), "tipo": ya.get("tipo_recurso", ""),
                           "categoria": "", "categoria_nombre": ""}
                else:
                    pv = previos[0]
                    dup = f"Repetido de {pv['nombre']}"
                    ref = {"id": pv["id"], "paso": pv["paso"], "curso": pv["curso"], "asignatura": pv["asignatura"],
                           "unidad": pv["unidad"], "tipo": pv["tipo"],
                           "categoria": pv.get("categoria", ""), "categoria_nombre": perfiles.nombre_categoria(pv.get("categoria", ""))}
                pendientes.append({**ref, "nombre": nombre, "origen": rel, "estado": "duplicado", "detalle": dup,
                                   "bloques": 0, "pide_ubicar": False, "solo_local": False, "ruta_drive_rel": ""})
                continue

            i = "N-" + h[:8]
            if b.archivo(i):
                k = 2
                while b.archivo(f"{i}-{k}"):
                    k += 1
                i = f"{i}-{k}"

            aviso(idx, total, nombre, "extrayendo", "Extrayendo texto localmente (y OCR si es escaneado)…")
            d = extraer.extraer(str(p))
            texto = d.texto
            if d.estado == "escaneado":
                aviso(idx, total, nombre, "ocr", "Leyendo páginas escaneadas en este computador…")
                texto = _ocr_pdf(p) or texto
                d.estado = "ok" if len(texto) > 200 else "escaneado"
            if d.estado in ("error", "sin_soporte", "google_nativo"):
                det = d.detalle or "No se pudo abrir el archivo."
                pendientes.append({"id": "", "nombre": nombre, "origen": rel, "paso": "", "estado": "error",
                                   "detalle": det, "curso": "", "asignatura": "", "unidad": "", "tipo": "",
                                   "categoria": "", "categoria_nombre": "", "bloques": 0, "pide_ubicar": False,
                                   "solo_local": False, "ruta_drive_rel": ""})
                continue

            (CASA / "textos").mkdir(parents=True, exist_ok=True)
            (CASA / "textos" / f"{i}.txt").write_text(texto, "utf-8")

            aviso(idx, total, nombre, "privacidad", "Verificando que no tenga datos personales…")
            pii = datos_personales(texto)
            if pii:
                cuar = CASA / "cuarentena"
                cuar.mkdir(parents=True, exist_ok=True)
                dst = cuar / f"{i}{p.suffix.lower()}"
                shutil.copyfile(p, dst)
                det = f"{pii}. No se subió a Google Drive."
                b.crear(id=i, md5=h, nombre=nombre, ruta=str(dst), origen=rel, paso="registrado",
                        estado="privado", detalle=det, extra={"solo_local": True, "paginas": d.paginas})
                b.cambiar(i, f"{pii}: retenido en este computador, no se subió a Google Drive",
                          estado="privado", detalle=det)
                pendientes.append({"id": i, "origen": rel})
                continue

            aviso(idx, total, nombre, "clasificando", "Detectando curso, asignatura, unidad y copiando a Drive…")
            proceso = base.carpeta("proceso")
            dst = proceso / nombre
            k = 2
            while dst.exists():
                dst = proceso / f"{Path(nombre).stem} ({k}){Path(nombre).suffix}"
                k += 1
            shutil.copyfile(p, dst)
            ex = {"paginas": d.paginas, "lectura": d.estado}
            b.crear(id=i, md5=h, nombre=nombre, ruta=str(dst), origen=rel, paso="leido", extra=ex)
            b.cambiar(i, "Recibido desde este computador")
            b.cambiar(i, f"Texto extraído: {len(texto.split())} palabras" + (", leído de imagen" if d.estado == "ok" and d.lineas == [] else ""),
                      paso="leido", extra=ex)
            clasificar(b, b.archivo(i))
            pendientes.append({"id": i, "origen": rel})
        except Exception as e:
            det = f"{type(e).__name__}: {e}"[:200]
            pendientes.append({"id": "", "nombre": nombre, "origen": rel, "paso": "", "estado": "error",
                               "detalle": det, "curso": "", "asignatura": "", "unidad": "", "tipo": "",
                               "categoria": "", "categoria_nombre": "", "bloques": 0, "pide_ubicar": False,
                               "solo_local": False, "ruta_drive_rel": ""})

    ids_nuevos = [x["id"] for x in pendientes if x.get("id") and len(x) == 2]
    grupos: dict[tuple[str, str], list[dict]] = {}
    for i in ids_nuevos:
        a = b.archivo(i)
        if a and a["paso"] == "clasificado" and a["estado"] == "ok":
            grupos.setdefault((a["curso"], a["asignatura"]), []).append(a)
    for (curso, asig), g in grupos.items():
        aviso(total, total, f"{curso} · {asig}", "separando", f"Separando {len(g)} archivo(s) en actividades…")
        separar(b, g)
    for i in ids_nuevos:
        a = b.archivo(i)
        if a and a["paso"] == "separado" and a["estado"] == "ok":
            aviso(total, total, a["nombre"], "verificando", "Ejecutando chequeos automáticos por categoría…")
            verificar(b, a)
    revisar_avance(b)

    salida: list[dict] = []
    for item in pendientes:
        if len(item) > 2:
            salida.append(item)
            continue
        a = b.archivo(item["id"])
        if not a:
            continue
        doc_existe = (banco.RAIZ / "documentos" / f"{a['id']}.json").exists()
        solo_local = bool(a["extra"].get("solo_local"))
        salida.append({
            "id": a["id"],
            "nombre": a["nombre"],
            "origen": item["origen"],
            "paso": a["paso"],
            "estado": a["estado"],
            "detalle": a["detalle"],
            "curso": a["curso"],
            "asignatura": a["asignatura"],
            "unidad": a["unidad"],
            "tipo": a["tipo"],
            "categoria": a.get("categoria", ""),
            "categoria_nombre": perfiles.nombre_categoria(a.get("categoria", "")),
            "bloques": len(actividades(a["id"])) if doc_existe else 0,
            "pide_ubicar": bool(a["extra"].get("pide_ubicar")) and not (a["curso"] and a["asignatura"]),
            "solo_local": solo_local,
            "ruta_drive_rel": "" if solo_local else _ruta_rel_drive(a["ruta"], drv),
        })
    return salida


def avanzar(b: Base, dejar_en_paz: set[str] = frozenset()) -> Counter:
    """Lleva cada archivo tan lejos como se pueda sin IA."""
    r = Counter()
    for paso, f in (("registrado", leer), ("leido", clasificar)):
        for a in b.archivos("paso=? AND estado='ok'", paso):
            if paso == "leido" and a["extra"].get("pide_ubicar") and not a["extra"].get("ubicar_ia") and not (a["curso"] and a["asignatura"]):
                continue
            try:
                f(b, a)
                r[paso] += 1
            except Exception as e:                        # un archivo malo no detiene al resto
                b.cambiar(a["id"], f"Error inesperado: {type(e).__name__}: {e}"[:200], estado="error", detalle=f"{type(e).__name__}: {e}"[:200])
                r["errores"] += 1
    grupos: dict[tuple, list] = {}
    for a in b.archivos("paso='clasificado' AND estado='ok'"):
        grupos.setdefault((a["curso"], a["asignatura"]), []).append(a)
    for g in grupos.values():
        separar(b, g)
        r["clasificado"] += len(g)
    for a in b.archivos("paso='separado' AND estado='ok'"):
        try:
            verificar(b, a)
            r["separado"] += 1
        except Exception as e:
            b.cambiar(a["id"], f"Error inesperado: {type(e).__name__}: {e}"[:200], estado="error", detalle=f"{type(e).__name__}: {e}"[:200])
            r["errores"] += 1
    revisar_avance(b)
    return r


def revisar_avance(b: Base) -> None:
    """Avanza archivos por verificación, IA (ítems y auditoría pedagógica) y compuerta docente."""
    hechos = {(x["actividad"], x["tarea"]) for x in b.c.execute("SELECT actividad, tarea FROM hechos WHERE listo=1")}
    archivos_dir = (base.drive() / "archivos").resolve()
    for a in b.archivos("estado='ok' AND paso IN ('verificado','ia_clasifica','ia_revisa','ia_pedagogica','persona')"):
        a = asegurar_categoria(b, a)
        doc_existe = (banco.RAIZ / "documentos" / f"{a['id']}.json").exists()
        doc_bloques = banco.documento(a["id"]) if doc_existe else None
        act = actividades(a["id"]) if doc_existe else []
        cat = a.get("categoria") or ""
        paso = a["paso"]
        if paso == "verificado":
            if any((x["id"], "clasificar") not in hechos and necesita(x, "clasificar", cat) for x in act):
                b.cambiar(a["id"], paso="ia_clasifica")
                paso = "ia_clasifica"
            else:
                b.cambiar(a["id"], paso="ia_revisa")
                paso = "ia_revisa"
        if paso == "ia_clasifica" and all((x["id"], "clasificar") in hechos or not necesita(x, "clasificar", cat) for x in act):
            b.cambiar(a["id"], "OA/marco y habilidad propuestos" if act else "Sin actividades para clasificar", quien="ia" if act else "computador", paso="ia_revisa")
            paso = "ia_revisa"
        if paso == "ia_revisa" and all((x["id"], "revisar") in hechos or not necesita(x, "revisar", cat) for x in act):
            esp = perfiles.calcular_especificaciones(a, act, doc_bloques)
            ex = {**a["extra"], "especificaciones": esp}
            a["extra"] = ex
            if necesita_auditoria(a, act):
                b.cambiar(a["id"], "Ítems revisados; pasa a revisión pedagógica", quien="ia" if act else "computador", paso="ia_pedagogica", extra=ex)
            else:
                b.cambiar(a["id"], paso="ia_pedagogica", extra=ex)     # sin auditoría: el bloque siguiente lo guarda en su carpeta
            paso = "ia_pedagogica"
        if paso == "ia_pedagogica" and ((a["id"], "auditar") in hechos or not necesita_auditoria(a, act)):
            esp = perfiles.calcular_especificaciones(a, act, doc_bloques)
            ex = {**a["extra"], "especificaciones": esp}
            a["extra"] = ex
            aud = ex.get("auditoria_ia") or {}
            criticos = [h for h in ex.get("hallazgos_locales") or [] if h.get("severidad") == "critico"]
            if pendiente_doc(a) and (criticos or aud.get("veredicto") == "rehacer"):
                if aud.get("veredicto") == "rehacer":
                    motivo = f"Revisión pedagógica: rehacer — {aud.get('observacion', '')[:120]}"
                else:
                    motivo = f"Hallazgo crítico: {criticos[0]['titulo'][:120]}"
                b.cambiar(a["id"], extra=ex)
                b.mover(a, base.carpeta("persona"))
                b.cambiar(a["id"], motivo, paso="persona", estado="espera_persona", detalle=motivo)
                continue
            b.cambiar(a["id"], extra=ex)
            archivar(b, b.archivo(a["id"]), "Contenido revisado", paso="persona")
            paso = "persona"
        if paso == "persona" and not pendiente_doc(a):
            aprobado = not any(por_aprobar(x) for x in act)
            ya_archivado = False
            try:
                ya_archivado = archivos_dir in Path(b.archivo(a["id"])["ruta"]).resolve().parents
            except OSError:
                ya_archivado = False
            if aprobado and ya_archivado:
                b.cambiar(a["id"], "Aprobado", quien="persona", paso="listo", detalle="")
            elif aprobado:
                archivar(b, b.archivo(a["id"]), "Aprobado", paso="listo")
            elif not ya_archivado and Path(a["ruta"]).exists():     # quedó atrás en «2 En proceso»
                archivar(b, b.archivo(a["id"]), "Contenido revisado", paso="persona")


def reformatear(b: Base, simular: bool = False) -> Counter:
    """Corrige lo ya separado: ejercicios con partes a), b), c) guardados como selección múltiple.
    No vuelve a separar: se conservan los identificadores, el OA y la habilidad. Lo que decidió una persona no se toca."""
    from nucleo import clasificar
    from nucleo.segmentar import alternativas
    dec = banco.decisiones()["bloques"]
    agotada = {t: {f[0] for f in b.c.execute("SELECT actividad FROM hechos WHERE tarea=? AND nota!=''", (t,))} for t in ("clasificar", "revisar")}
    r, cambios = Counter(), {}
    for p in sorted((banco.RAIZ / "documentos").glob("*.json")):
        d = banco.leer(p)
        n = 0
        for x in d["bloques"]:
            y = dec.get(x["id"], {})
            if x["formato"] != "seleccion_multiple" or x["clave"] or "persona" in y.get("_por", {}).values():
                continue                                          # con clave de una pauta, las letras sí son alternativas
            alts = alternativas(x["texto"]) or x["alternativas"]
            porque = clasificar.partes(x["texto"], x["instruccion"], alts) if len(alts) >= 3 else ""
            if not porque:
                continue
            n += 1
            x["formato"] = clasificar.formato(SimpleNamespace(texto=x["texto"], instruccion=x["instruccion"]), alts)
            x["alternativas"] = []
            x["alertas"] = sorted(set(x["alertas"]) - {"alternativas_incompletas"} | ({"varias_preguntas"} if porque == "varias" else set()))
            r["varias preguntas juntas" if porque == "varias" else x["formato"]] += 1
            if not y:
                continue
            c: dict = {}
            if y.get("clave"):
                c.update(clave="", clave_origen="", clave_confirmada=False)
            if porque == "varias":
                if not y.get("observacion"):
                    c["observacion"] = "Junta varias preguntas: conviene separarlas."
            else:
                if y.get("visual_pendiente"):
                    c["visual_pendiente"] = False
                if y.get("duda") and x["id"] in agotada["revisar"] - agotada["clasificar"]:
                    c["duda"] = False                             # la duda era sólo por no poder elegir una letra
            if c:
                cambios[x["id"]] = c
        if n:
            r["documentos"] += 1
            if not simular:
                banco.escribir(p, d)
    r["decisiones de la IA corregidas"] = len(cambios)
    if not simular and cambios:
        banco.decidir(cambios, "ia")
    return r


_SQ = re.compile(r"\W+")
_ROTULO = re.compile(r"^\W*(?:II\W+)?[íi]tem\W*\n", re.I)
PREGUNTA = ("item", "actividad")


def _de_antes(d: dict) -> dict:
    """La misma forma que una fila del catálogo, con los datos que ya tiene el documento separado."""
    return {"material_id": d["id"], "nombre_archivo": d["nombre"], "curso": d["curso"], "asignatura": d["asignatura"], "unidad": d["unidad"],
            "anio": d["anio"], "tipo_recurso": d["tipo"], "fuente_origen": d["fuente"], "url_drive": d["drive"],
            "oas_codigos": ", ".join(d["oas"]) if d["oas_origen"] == "catalogo" else ""}


def rehacer_fichas(b: Base, simular: bool = False) -> Counter:
    """Vuelve a separar los documentos hechos con fichas de ítem (descripción, ítem y fundamentación).
    La descripción y la fundamentación dejan de ser preguntas. Las preguntas conservan identificador, OA, habilidad, clave y observaciones;
    si alguna cambia de identificador, hereda lo que la IA ya había decidido. Un documento con decisiones de una persona no se toca."""
    from nucleo import segmentar as sg
    todas = banco.decisiones()["bloques"]
    sug: dict = {}
    r, cambios, hereda, grupos = Counter(), {}, [], set()
    plano = lambda t: _SQ.sub("", sg.norm(_ROTULO.sub("", t)))
    for p in sorted((banco.RAIZ / "documentos").glob("*.json")):
        d = banco.leer(p)
        if d.get("formato_origen") == "pdf" or not any(
                sg.es_ficha(x["texto"]) or any(sg.RE_FUND.match(li) or sg.RE_RAZON.match(li) for li in x["texto"].split("\n")) for x in d["bloques"]):
            continue
        if any("persona" in todas.get(x["id"], {}).get("_por", {}).values() for x in d["bloques"]):
            r["documentos con decisiones de una persona (sin tocar)"] += 1
            continue
        nuevo = procesar.procesar(_de_antes(d), sug, {})
        if [(x["id"], x["clase"]) for x in nuevo["bloques"]] == [(x["id"], x["clase"]) for x in d["bloques"]]:
            continue
        antes = {x["id"]: x for x in d["bloques"]}
        con_ia = [(plano(x["texto"]), i) for i, x in antes.items() if x["clase"] in PREGUNTA and i in todas]
        bloques = []
        for x in nuevo["bloques"]:
            o = antes.get(x["id"])
            if o and o["clase"] == x["clase"] and o["texto"] == x["texto"]:
                x = {**o, "estimulos": x["estimulos"]}
            elif o and x["clase"] in PREGUNTA and o["clase"] in PREGUNTA:
                x.update({k: o[k] for k in ("clave", "clave_origen", "habilidad", "nivel", "referentes", "estado", "eje_tabla", "objetivo_tabla") if k in o})
                r["preguntas a las que se les quitó la explicación"] += 1
            elif x["clase"] in PREGUNTA:
                t = plano(x["texto"])
                de = next((i for y, i in con_ia if t and t in y), "") if x["id"] not in todas else ""
                if de:
                    cambios[x["id"]] = {k: v for k, v in todas[de].items() if not k.startswith("_")}
                    hereda.append((x["id"], de))
                r["preguntas con identificador nuevo"] += 1
            bloques.append(x)
        r["documentos"] += 1
        r["preguntas antes"] += sum(x["clase"] in PREGUNTA for x in d["bloques"])
        r["preguntas después"] += sum(x["clase"] in PREGUNTA for x in bloques)
        grupos.add((d["curso"], d["asignatura"]))
        if not simular:
            banco.escribir(p, {**d, "bloques": bloques})
    r["heredan lo que decidió la IA"] = len(cambios)
    if simular or not r["documentos"]:
        return r
    if cambios:
        banco.decidir(cambios, "ia")
        b.c.executemany("INSERT OR IGNORE INTO hechos SELECT ?, tarea, modelo, intentos, listo, nota FROM hechos WHERE actividad=?", hereda)
        b.c.commit()
    docs = [d for d in banco.documentos() if (d["curso"], d["asignatura"]) in grupos]
    previo = {d["id"]: [x.get("igual_a") for x in d["bloques"]] for d in docs}
    procesar.marcar_repetidos(docs)
    for d in docs:
        if [x.get("igual_a") for x in d["bloques"]] != previo[d["id"]]:
            banco.escribir(banco.RAIZ / "documentos" / f"{d['id']}.json", d)
            r["documentos con repetidos actualizados"] += 1
    return r


def claves_fichas(b: Base, simular: bool = False) -> Counter:
    """Usa la clave oficial que trae la ficha de cada pregunta. Si la IA obtuvo otra, queda la oficial con el aviso para una persona.
    No cambia claves de otra pauta ni nada que haya decidido una persona sobre la clave."""
    todas = banco.decisiones()["bloques"]
    r, cambios = Counter(), {}
    for p in sorted((banco.RAIZ / "documentos").glob("*.json")):
        d = banco.leer(p)
        n = 0
        for i, letra in procesar.claves_de_fichas(d["bloques"]).items():
            x = d["bloques"][i]
            y = todas.get(x["id"], {})
            if x["clave"] or y.get("_por", {}).get("clave") == "persona" or y.get("estado") == "aprobado":
                continue
            procesar.aplicar_tabla(x, {"clave": letra}, procesar.FICHA)
            n += 1
            ia = y.get("clave", "")
            r["la IA no tenía clave" if not ia else "igual a la de la IA" if ia == letra else "distinta de la de la IA"] += 1
            if "clave" not in y:
                continue
            c = {"clave": letra, "clave_origen": procesar.FICHA}
            if ia == letra:
                c["clave_confirmada"] = True
            elif ia:
                aviso = f"Clave por confirmar: la pauta dice {letra} y la IA obtuvo {ia}."
                previa = re.sub(r"^Clave por confirmar: figura \w, pero en la revisión resultó \w\.\s*", "", y.get("observacion") or "")
                c.update(clave_confirmada=False, duda=True, observacion=f"{aviso} {previa}".strip())
            cambios[x["id"]] = c
        if n:
            r["documentos"] += 1
            r["preguntas con clave oficial"] += n
            if not simular:
                banco.escribir(p, d)
    if cambios and not simular:
        banco.decidir(cambios, "ia")
    return r


def necesita(x: dict, tarea: str, categoria: str = "") -> bool:
    if "sin_texto" in x["alertas"] or "respondida" in x["alertas"] or x["estado"] == "aprobado":
        return False
    if tarea == "clasificar":
        r = referente_principal(x)
        return x["_por"].get("referentes") != "persona" and not (r["origen"] in ("ia", "validado") and x["habilidad"])
    # En ensayos estandarizados (SIMCE/PAES) se auditan todos los ítems SM, incluso con pauta.
    if categoria in perfiles.ESTANDARIZADAS:
        return x["formato"] == "seleccion_multiple"
    # Si la pauta oficial y quien clasificó llegaron a la misma clave, la pregunta funciona: no se gasta otra revisión.
    return x["formato"] == "seleccion_multiple" and (x["clave_origen"] in ("", "ia") or bool(x.get("duda")))


def rutas_vivas(b: Base) -> int:
    """Si alguien movió el archivo a mano en Drive, se avisa en vez de fallar."""
    n = 0
    for a in b.archivos("estado IN ('ok','espera_persona')"):
        if a["paso"] != "listo" and not os.path.exists(a["ruta"]):
            b.cambiar(a["id"], "El archivo ya no está donde quedó", estado="error", detalle="El archivo fue movido o borrado en Drive")
            n += 1
    return n
