"""Pasa un documento del banco de material a bloques guardados."""
from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

from . import banco, clasificar
from .docx_lectura import A, V, abrir
from .segmentar import RE_PREG, alternativas, es_ficha, norm, separar

R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
RE_ROL_PAUTA = re.compile(r"pauta|solucionario|\bclaves?\b|tabla de|especificacion|rubrica|escala de aprec|lista de cotejo|correccion", re.I)
LECTURA = re.compile(r"Leng|Ingl", re.I)


def imagenes_de(doc, b) -> list[bytes]:
    out = []
    for u in b.unidades:
        for e in list(u.nodo.iter(A + "blip")) + list(u.nodo.iter(V + "imagedata")):
            rid = e.get(R + "embed") or e.get(R + "id")
            try:
                out.append(doc.part.related_parts[rid].blob)
            except Exception:
                pass
    return out


def pos(u) -> str:
    return str(u.el) if u.fila is None else f"{u.el}.{u.fila}"


def piezas(b) -> list:
    """Forma compacta: [[desde, hasta], ...] para elementos y [el, [filas]] para filas de tabla."""
    out: list = []
    for u in b.unidades:
        if u.fila is not None:
            if out and out[-1].get("el") == u.el:
                out[-1]["filas"].append(u.fila)
            else:
                out.append({"el": u.el, "filas": [u.fila]})
        elif out and out[-1].get("hasta") == u.el - 1:
            out[-1]["hasta"] = u.el
        else:
            out.append({"desde": u.el, "hasta": u.el})
    return out


def origen(m: dict) -> Path | None:
    """El archivo de un material: `m["_ruta"]` si viene (material que aún no está en el catálogo) o el del banco."""
    if m.get("_ruta"):
        p = Path(m["_ruta"])
        return p if p.is_file() else None
    return banco.ruta_original(m)


def procesar(m: dict, sugeridores: dict, auditoria: dict) -> dict:
    """Separa un .docx o .pdf. Mínimo en `m`: material_id y, si no está en el catálogo, _ruta."""
    doc_id = banco.limpia_id(m["material_id"])
    # Si ya hay copia congelada no se vuelve a leer Drive (puede ser lento o estar sin conexión).
    orig = None if banco.congelado(doc_id) else origen(m)
    if orig is None and not banco.congelado(doc_id):
        raise FileNotFoundError("no encuentro el archivo original")
    copia, sha = banco.congelar(doc_id, orig)
    curso, asignatura = m.get("curso", ""), m.get("asignatura", "")
    nombre = m.get("nombre_archivo") or Path(m.get("_ruta") or copia).name
    cortes = banco.decisiones()["cortes"].get(doc_id)
    lectura = bool(LECTURA.search(asignatura))
    hoja = None          # sólo en PDF
    if copia.suffix == ".pdf":
        from .pdf import PDF

        hoja = PDF(copia)
        cab, bs, claves = hoja.separar(cortes, lectura=lectura)
        recortes = [hoja.piezas(b) for b in bs]
    else:
        doc, els = abrir(str(copia))
        cab, bs, claves = separar(els, cortes, lectura=lectura)
        recortes = [piezas(b) for b in bs]
    texto_cab = "\n".join(u.texto for u in cab)
    es_pauta = bool(RE_ROL_PAUTA.search(norm(nombre) + " " + norm(texto_cab[:200])))
    oas = clasificar.oas_declarados(texto_cab)
    origen_doc = "documento"
    if not oas:
        oas, origen_doc = [o.strip() for o in re.findall(r"OA \d+", m.get("oas_codigos") or "")], "catalogo"
    k = (curso, asignatura)
    if k not in sugeridores:
        sugeridores[k] = clasificar.SugeridorOA(*k)
    sug = sugeridores[k]
    oas = [o for o in oas if o in sug.oa]
    if hoja:
        lineas = [[linea[0] for u in b.unidades for linea in u.extra["lineas"] if not linea[2].es_figura] for b in bs]
        ids = [f"{doc_id}-{b.unidades[0].extra['pos']}" for b in bs]
    else:
        lineas = [[pos(u) for u in b.unidades if not u.vacia] for b in bs]
        ids = [f"{doc_id}-{pos(b.unidades[0])}" for b in bs]
    # Las claves de una tabla corresponden a la prueba que la precede (o a todo, si va al inicio).
    por_clave: dict[int, dict] = {}
    for el, tabla in claves:
        antes = [i for i, b in enumerate(bs) if b.numero and b.clase == "item" and b.unidades[0].el < el and i not in por_clave]
        if antes:
            ult = bs[antes[-1]].prueba
            antes = [i for i in antes if bs[i].prueba == ult]
        elif len(claves) == 1:
            antes = [i for i, b in enumerate(bs) if b.numero and b.clase == "item"]
        for i in antes:
            if bs[i].numero in tabla:
                por_clave[i] = tabla[bs[i].numero]
    salida = []
    for i, b in enumerate(bs):
        alts = alternativas(b.texto)
        fmt = clasificar.formato(b, alts) if b.clase in ("item", "actividad") else ""
        c = por_clave.get(i)
        if alts and c and c.get("clave") in {l for l, _ in alts}:
            fmt = "seleccion_multiple"             # la pauta del documento trae una letra: son alternativas
        x = {
            "id": ids[i], "clase": b.clase, "formato": fmt, "numero": b.numero, "letra": b.letra,
            "piezas": recortes[i], "cortes": lineas[i][1:],
            "texto": b.texto[:6000], "instruccion": b.instruccion,
            "alternativas": [[l, t[:300]] for l, t in alts] if fmt in ("", "seleccion_multiple") else [],
            "imagenes": sum(u.imagenes for u in b.unidades),
            "estimulos": [ids[e] for e in b.estimulos],
            "puntaje": clasificar.puntaje(b.texto) or clasificar.puntaje(b.instruccion),
            "clave": "", "clave_origen": "", "habilidad": "", "nivel": "",
            "referentes": [], "estado": "propuesto",
            "huella": clasificar.huella(b.texto, hoja.huellas_imagen(b) if hoja else imagenes_de(doc, b), alts),
            "alertas": clasificar.alertas(b, alts, fmt),
        }
        if hoja:
            x["alertas"] = hoja.alertas_de(b, recortes[i], x["alertas"])
        if es_pauta and b.clase in ("item", "actividad") and "respondida" not in x["alertas"]:
            x["alertas"].append("respondida")      # trae la respuesta escrita: no puede ir en una guía
        if c:
            aplicar_tabla(x, c, "el mismo documento")
        salida.append(x)
    for i, letra in claves_de_fichas(salida).items():
        if not salida[i]["clave"]:
            aplicar_tabla(salida[i], {"clave": letra}, FICHA)
    tablas = [{str(n): v for n, v in t.items()} for _, t in claves]
    if es_pauta:
        todas = claves_pauta(_texto_plano(copia, None if hoja else els))
        previa = tablas[0] if tablas else {}
        if len(todas) > len(previa):
            limpio = lambda c: {k: v for k, v in c.items() if not (k == "eje" and re.search(r"\d", v))}
            tablas = [{n: {**limpio(previa.get(n, {})), "clave": l} for n, l in todas.items()}]
    d = {
        "id": doc_id, "sha": sha, "nombre": nombre, "curso": curso, "asignatura": asignatura,
        "unidad": m.get("unidad", ""), "anio": m.get("anio", ""), "tipo": m.get("tipo_recurso", ""), "fuente": m.get("fuente_origen", ""),
        "drive": m.get("url_drive", ""), "rol": "pauta" if es_pauta else "instrumento", "oas": oas, "oas_origen": origen_doc,
        "auditoria": auditoria.get(m["material_id"], []), "bloques": salida,
        "tablas": tablas,
    }
    if hoja:
        d["formato_origen"] = "pdf"
    asignar_oa(d, sug)
    return d


FICHA = "la ficha del ítem"


def claves_de_fichas(bloques: list[dict]) -> dict[int, str]:
    """{posición de la pregunta: letra} según la ficha que la precede. Sólo si entre esa ficha y la siguiente hay una única pregunta
    con esa alternativa, y la fundamentación no señala otra letra."""
    fichas = [(k, m[1].upper()) for k, x in enumerate(bloques) if x["clase"] == "contenido" and es_ficha(x["texto"])
              for m in [re.search(r"\bclave\W*\|\W*([A-E])\b", x["texto"], re.I)] if m]
    cortes = [k for k, x in enumerate(bloques) if x["clase"] == "contenido" and es_ficha(x["texto"])] + [len(bloques)]
    out = {}
    for k, letra in fichas:
        fin = next(c for c in cortes if c > k)
        q = [i for i in range(k + 1, fin) if bloques[i]["clase"] in ("item", "actividad")]
        if len(q) != 1 or bloques[q[0]]["formato"] != "seleccion_multiple" or letra not in {a[0] for a in bloques[q[0]]["alternativas"]}:
            continue
        expl = "\n".join(x["texto"] for x in bloques[q[0] + 1:fin] if x["clase"] == "contenido")
        dice = {a.upper() for a in re.findall(r"(?:^|\n)\W*([A-E])\s*[).|]\W*(?:\(?clave\b|correct[ao]\b|(?:esta\s+)?(?:es\s+)?(?:la\s+)?respuesta\s+(?:es\s+)?correcta\b)", expl, re.I)}
        if len(dice) == 1 and letra not in dice:
            continue
        out[q[0]] = letra
    return out


def aplicar_tabla(x: dict, c: dict, origen: str) -> None:
    letras = {a[0] for a in x["alternativas"]}
    if c.get("clave") and (not letras or c["clave"] in letras):
        x["clave"], x["clave_origen"] = c["clave"], origen
    if c.get("habilidad"):
        x["habilidad"] = c["habilidad"]
    if c.get("eje"):
        x["eje_tabla"] = c["eje"]
    if c.get("objetivo"):
        x["objetivo_tabla"] = c["objetivo"]


def asignar_oa(d: dict, sug) -> None:
    por_id = {b["id"]: b for b in d["bloques"]}
    # Un ensayo o un libro abarca muchos objetivos, aunque el catálogo le haya puesto uno.
    muchos = sum(b["clase"] == "item" for b in d["bloques"]) > 20
    for x in d["bloques"]:
        if x["clase"] == "instruccion":
            continue
        t = " ".join([x["instruccion"], x["texto"], x.get("objetivo_tabla", ""), x.get("eje_tabla", "")] + [por_id[e]["texto"][:300] for e in x["estimulos"] if e in por_id])
        if len(d["oas"]) == 1 and not (d["oas_origen"] == "catalogo" and muchos):
            refs = [{"marco": "OA", "codigo": d["oas"][0], "origen": "declarado" if d["oas_origen"] == "documento" else "catalogo"}]
        else:
            r = sug.puntuar(t, d["oas"] if d["oas"] and not muchos else None)
            if not r or r[0][1] < 0.06:
                refs = []
            else:
                # En la prueba del piloto esta sugerencia acertó menos de la mitad: siempre hay que confirmarla.
                refs = [{"marco": "OA", "codigo": r[0][0], "origen": "sugerido"}]
        x["referentes"] = refs


# ------------------------------------------------------------------ pautas en archivos aparte

def _claves_nombre(d: dict) -> set[str]:
    t = norm(d["nombre"] + " " + str(d.get("titulo", "")))
    t = re.sub(r"\.(?:docx|pdf).*|^\d{4}-\d\d-\d\d_|\(\d+\)", " ", t)
    return {w for w in re.findall(r"[a-z]{3,}|\d+", t) if w not in
            {"pauta", "correccion", "solucionario", "tabla", "ejes", "habilidades", "especificaciones", "del", "los", "las", "semana", "septiembre", "basico", "matematica", "matematicas", "lenguaje"}} | (
        {"letra_" + m for m in re.findall(r"\b([a-h])\b", t)})


def _texto_plano(copia: Path, els) -> str:
    if els is None:
        import pypdfium2

        doc = pypdfium2.PdfDocument(str(copia))
        return "\n".join(doc[i].get_textpage().get_text_range() for i in range(min(len(doc), 6)))
    W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    return "\n".join("".join(t.text or "" for t in p.iter(W + "t")) for e in els for p in ([e] if e.tag == W + "p" else e.iter(W + "p")))


def claves_pauta(texto: str) -> dict[str, str]:
    """Todas las parejas «número, letra» de una pauta, aunque venga en dos columnas o como lista: 1 D 1 NÚMEROS 16 C 1 …"""
    v: dict[int, set[str]] = {}
    for n, l in re.findall(r"(?<![\d.,])(\d{1,2})\s*[.)|°º\-–:]*\s*([A-Ea-e])(?![\w])", texto):
        v.setdefault(int(n), set()).add(l.upper())
    d = {n: next(iter(l)) for n, l in v.items() if n and len(l) == 1}
    # Una pauta de verdad cubre casi todos los números seguidos.
    return {str(n): d[n] for n in sorted(d)} if len(d) >= 5 and len(d) >= 0.6 * max(d) else {}


def unir_pautas(docs: list[dict]) -> list[tuple[str, str, int]]:
    """Empareja cada pauta con su prueba por curso, asignatura, parecido del nombre y cantidad de preguntas.
    Sólo se aplica si hay un único candidato claro."""
    hechos = []
    for p in docs:
        if not p["tablas"] or (p["rol"] != "pauta" and any(b["clase"] == "item" for b in p["bloques"])):
            continue
        cand = []
        for q in docs:
            if q is p or (q["curso"], q["asignatura"]) != (p["curso"], p["asignatura"]) or q["rol"] == "pauta":
                continue
            its = [b for b in q["bloques"] if b["clase"] == "item" and b["numero"]]
            t = p["tablas"][0]
            if len(its) < 5 or len({b["numero"] for b in its}) < 0.8 * len(its):
                continue
            mayor = max(b["numero"] for b in its)
            a, b_ = _claves_nombre(p), _claves_nombre(q)
            nombre = len(a & b_) / max(1, len(a | b_))
            la, lb = ({w for w in x if w.startswith("letra_")} for x in (a, b_))
            if la and lb and la != lb:                         # Ensayo A no es Ensayo C
                continue
            if abs(max(map(int, t)) - mayor) <= 4 and len(t) >= 0.5 * mayor and nombre >= 0.3:
                cand.append((nombre, q, its))
        cand.sort(key=lambda c: -c[0])
        # La misma prueba puede estar en Word y en PDF: la pauta sirve para las dos.
        iguales = [c for c in cand if _claves_nombre(c[1]) == _claves_nombre(cand[0][1])]
        otros = [c for c in cand if c not in iguales]
        if not cand or (otros and iguales[0][0] <= otros[0][0] + 0.1):
            continue
        for _, q, its in iguales:
            for b in its:
                c = p["tablas"][0].get(str(b["numero"]))
                if c:
                    aplicar_tabla(b, c, p["id"])
            hechos.append((p["id"], q["id"], len(its)))
    return hechos


def marcar_repetidos(docs: list[dict]) -> int:
    n = Counter(b["huella"] for d in docs for b in d["bloques"] if b["huella"])
    primero: dict[str, str] = {}
    k = 0
    # La copia más reciente queda como principal.
    for d in sorted(docs, key=lambda d: (d["rol"] == "pauta", -int(d["anio"] or 0), d["id"])):
        for b in d["bloques"]:
            b.pop("igual_a", None)
            if b["huella"] and n[b["huella"]] > 1:
                if b["huella"] in primero:
                    b["igual_a"] = primero[b["huella"]]
                    k += 1
                else:
                    primero[b["huella"]] = b["id"]
    return k


def separar_lista(ms: list[dict]) -> dict:
    """Separa los materiales pedidos y actualiza pautas y repetidos de esos cursos y asignaturas."""
    import json
    from collections import defaultdict
    aud = defaultdict(list)
    p = banco.REPO / "public/data/auditoria-docentes.json"
    if p.exists():
        for it in json.loads(p.read_text("utf-8"))["items"]:
            aud[it["mat_id"]] = [h["titulo"] for h in it["hallazgos"] if h["severidad"] == "critico"]
    ejemplos = defaultdict(list)          # lo que ya validó una persona o la IA enseña a clasificar lo siguiente
    for b in banco.bloques(False):
        for r in b["referentes"]:
            if r["marco"] == "OA" and r["origen"] in ("validado", "ia"):
                ejemplos[b["curso"], b["asignatura"]].append((b["instruccion"] + " " + b["texto"], r["codigo"]))
    sug, formatos, malos, ok = {}, Counter(), [], 0
    for m in ms:
        k = (m.get("curso", ""), m.get("asignatura", ""))
        if k not in sug:
            sug[k] = clasificar.SugeridorOA(*k, ejemplos[k])
        try:
            hay = banco.congelado(banco.limpia_id(m["material_id"]))
            o = None if hay else origen(m)
            if hay:
                pass
            elif o is None or o.suffix.lower() not in (".docx", ".pdf"):
                formatos[o.suffix.lower() if o else "no encontrado"] += 1
                continue
            d = procesar(m, sug, aud)
            banco.escribir(banco.RAIZ / "documentos" / f"{d['id']}.json", d)
            ok += 1
        except Exception as e:
            malos.append((m["material_id"], f"{type(e).__name__}: {e}"[:90]))
    docs = [d for d in banco.documentos() if (d["curso"], d["asignatura"]) in sug]
    antes = {d["id"]: json.dumps(d, sort_keys=True) for d in docs}
    pares, rep = unir_pautas(docs), marcar_repetidos(docs)
    for d in docs:
        if json.dumps(d, sort_keys=True) != antes[d["id"]]:
            banco.escribir(banco.RAIZ / "documentos" / f"{d['id']}.json", d)
    return {"ok": ok, "formatos": dict(formatos), "malos": malos, "pautas": pares, "repetidos": rep}
