"""python3 -m unittest discover flujo/pruebas   (usa carpetas temporales: no toca Drive ni el banco)"""
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="flujo-"))
os.environ["FLUJO_DIR"], os.environ["BLOQUES_DIR"] = str(TMP / "casa"), str(TMP / "banco")
DRIVE = TMP / "Banco Material"
DRIVE.mkdir()
(TMP / "casa").mkdir()
(TMP / "casa/config.json").write_text(json.dumps({"drive": str(DRIVE)}), "utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from docx import Document  # noqa: E402

from motor import base, catalogo, ia, pasos, perfiles, sincronizar  # noqa: E402
from nucleo import banco  # noqa: E402

base.quieto = lambda p, seg=20: True
ENTRADA = DRIVE / "Importación/1 Por revisar"


def prueba(nombre: str, extra: str = "", n: int = 6) -> Path:
    d = Document()
    d.add_paragraph("Evaluación de Matemática 4° Básico")
    if extra:
        d.add_paragraph(extra)
    for i in range(1, n + 1):
        d.add_paragraph(f"{i}. ¿Cuál es el resultado de la suma {100 + i} + {200 + i} que hizo la feria escolar?")
        for k, l in enumerate("ABCD"):
            d.add_paragraph(f"{l}) {300 + 2 * i + k}")
    ENTRADA.mkdir(parents=True, exist_ok=True)
    d.save(ENTRADA / nombre)
    return ENTRADA / nombre


class Flujo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = base.Base()

    def test_1_recorrido(self):
        b = self.b
        prueba("Prueba Matemática 4° Básico suma.docx")
        pasos.registrar(b); pasos.avanzar(b)
        a = b.archivos()[0]
        self.assertEqual((a["paso"], a["curso"], a["asignatura"]), ("ia_clasifica", "4° Básico", "Matemática"), a)
        self.assertEqual(Path(a["ruta"]).parent.name, "2 En proceso")

        lote, texto = ia.pedir(b, "clasificar", "chico")
        n = len(re.findall(r"^\[\d+\]", texto, re.M))
        self.assertEqual(n, 6)
        self.assertIsNone(ia.pedir(b, "clasificar", "otro"), "un lote tomado no se entrega dos veces")
        # 1 a 3 bien; 4 con OA inventado; 5 con clave imposible; 6 no contestada
        r = ia.entregar(b, lote, "Claro, aquí va:\n1;OA 3;resolver problemas;1;A;\n2;3;procedimiento;2;A;\n[3];OA 3;procedimiento;2;A;d\n4;OA 77;procedimiento;1;A;\n5;OA 3;procedimiento;1;E;")
        self.assertEqual((r["aceptadas"], r["sin_aceptar"]), (3, 3))
        self.assertRaises(SystemExit, ia.entregar, b, lote, "1;OA 3;procedimiento;1;A;")
        lote, texto = ia.pedir(b, "clasificar", "chico")
        self.assertEqual(len(re.findall(r"^\[\d+\]", texto, re.M)), 3, "sólo se repite lo que falló")
        ia.entregar(b, lote, "1;OA 3;procedimiento;1;A;\n2;OA 3;procedimiento;1;A;\nmala")
        self.assertEqual(b.archivos()[0]["paso"], "ia_revisa", "tras dos intentos fallidos sigue adelante, con duda")

        c = ia.pedir(b, "revisar", "corrido")[0]
        r = ia.entregar(b, c, "\n".join(f"{i};A;" for i in range(2, 8)))
        self.assertEqual(r["aceptadas"], 0, "si hay un número que no existe, puede estar todo corrido")
        self.assertIsNone(ia.pedir(b, "revisar", "chico"), "el modelo que clasificó no se revisa a sí mismo")
        lote, texto = ia.pedir(b, "revisar", "mediano")
        self.assertNotIn("clave: A", texto)
        ia.entregar(b, lote, "\n".join(["1;A;", "2;C;", "3;A;Hay dos correctas"] + [f"{i};A;" for i in range(4, 7)]))
        a = b.archivos()[0]
        self.assertEqual(a["paso"], "ia_pedagogica")
        lote, texto = ia.pedir(b, "auditar", "mediano")
        self.assertIn("Categoría:", texto)
        r_aud = ia.entregar(b, lote, "1;apto;;")
        self.assertEqual((r_aud["aceptadas"], r_aud["sin_aceptar"]), (1, 0))
        a = b.archivos()[0]
        self.assertEqual(a["paso"], "persona")
        self.assertTrue(str(a["ruta"]).startswith(str(DRIVE / "archivos/4° Básico/Matemática")))
        act = pasos.actividades(a["id"])
        self.assertIn("Clave por confirmar", act[1]["observacion"])

        sincronizar.sincronizar(b)
        sis = DRIVE / "Importación/_sistema"
        rev = json.loads((sis / "revision.json").read_text("utf-8"))["actividades"]
        self.assertEqual(len(rev), 6)
        self.assertTrue(json.loads((sis / "vistas" / f"{a['id']}.json").read_text("utf-8")))
        for k, x in enumerate(rev):
            (sis / "acciones" / f"2026-{k}.json").write_text(json.dumps(
                {"id": f"2026-{k}", "tipo": "actividad", "actividad": x["id"], "usuario": "a@b", "cambios": {"estado": "aprobado", "clave": "A" if k else "Z"}}), "utf-8")
        sincronizar.sincronizar(b)
        est = json.loads((sis / "estado.json").read_text("utf-8"))
        self.assertEqual(len(est["rechazos"]), 1, "la clave Z no existe")
        self.assertFalse(list((sis / "acciones").glob("*.json")))
        (sis / "acciones" / "2026-9.json").write_text(json.dumps({"id": "2026-9", "tipo": "actividad", "actividad": rev[0]["id"], "cambios": {"estado": "aprobado"}}), "utf-8")
        sincronizar.sincronizar(b)
        self.assertEqual(b.archivos()[0]["paso"], "listo")
        x = pasos.actividades(a["id"])[1]
        self.assertEqual((x["clave"], x["clave_origen"], pasos.oa_de(x)["origen"]), ("A", "persona", "validado"))
        banco.decidir({x["id"]: {"clave": "B"}}, "ia")
        self.assertEqual(pasos.actividades(a["id"])[1]["clave"], "A", "la IA no pisa lo que decidió una persona")

        # Catálogo de la página, sobre copias
        for q in ("JSON", "CSV"):
            c = TMP / getattr(catalogo, q).name
            c.write_bytes(getattr(catalogo, q).read_bytes()); setattr(catalogo, q, c)
        catalogo.leer_drive_id = lambda r: "id-" + Path(r).name[:5]
        antes = len(json.loads(catalogo.JSON.read_text("utf-8"))["materials"])
        self.assertEqual(catalogo.catalogar(b), (1, 0))
        self.assertEqual(catalogo.catalogar(b), (0, 0), "no se agrega dos veces")
        self.assertEqual(len(json.loads(catalogo.JSON.read_text("utf-8"))["materials"]), antes + 1)

    def test_2_duplicado_y_privado(self):
        b = self.b
        p = prueba("copia.docx", n=7)
        (ENTRADA / "copia 2.docx").write_bytes(p.read_bytes())
        prueba("con rut.docx", "Estudiante 12.345.678-9")
        pasos.registrar(b); pasos.avanzar(b)
        self.assertEqual([Path(a["ruta"]).parent.name for a in b.archivos("estado='duplicado'")], ["Duplicados"])
        x = b.archivos("estado='privado'")
        self.assertEqual([a["nombre"] for a in x], ["con rut.docx"])
        self.assertEqual(Path(x[0]["ruta"]).parent.name, "Datos personales")
        self.assertFalse(any(x[0]["id"] in i["id"] for i in ia.pendientes(b, "clasificar")))

    def test_3_ubicar_y_deshacer(self):
        b = self.b
        d = Document(); d.add_paragraph("Lee y responde con tus palabras lo que más te gustó del recreo.")
        d.save(ENTRADA / "actividad suelta.docx")
        pasos.registrar(b); pasos.avanzar(b)
        lote, _ = ia.pedir(b, "ubicar", "chico")
        ia.entregar(b, lote, "1;;")
        a = b.archivos("nombre='actividad suelta.docx'")[0]
        self.assertEqual(a["estado"], "espera_persona")
        self.assertEqual(Path(a["ruta"]).parent.name, "3 Necesita revisión")
        b.deshacer(1)
        self.assertEqual(Path(b.archivo(a["id"])["ruta"]).parent.name, "2 En proceso")

    def test_4_archivo_malo(self):
        (ENTRADA / "roto.docx").write_bytes(b"esto no es un word")
        pasos.registrar(self.b); pasos.avanzar(self.b)
        a = self.b.archivos("nombre='roto.docx'")[0]
        self.assertEqual((a["estado"], Path(a["ruta"]).parent.name), ("error", "Errores"))

    def test_5_programa_falla(self):
        b = self.b
        base.guardar_config({**base.config(), "motores": {"roto": ["false"], "eco": ["cat"]}})
        antes = len(ia.pendientes(b, "clasificar"))
        self.assertGreater(antes, 0)
        self.assertEqual(ia.correr(b, "clasificar", "roto", 2, avisar=lambda *_: 0)["detenido"], 1)
        self.assertEqual(len(ia.pendientes(b, "clasificar")), antes, "un fallo del programa no gasta intentos")

    def test_6_ensayo_paes_marco_y_obsoletos(self):
        b = self.b
        d = Document()
        d.add_paragraph("Ensayo PAES Matemática 1 (M1) 4° Medio")
        for i in range(1, 5):
            d.add_paragraph(f"{i}. ¿Cuál es el valor de {i}x + 2 cuando x = {i + 1} en una función lineal?")
            for k, l in enumerate("ABCDE"):
                d.add_paragraph(f"{l}) {i * (i + 1) + 2 + k}")
        d.save(ENTRADA / "Ensayo PAES M1 4° Medio.docx")
        # También un ensayo de Competencia Lectora con sección PSU obsoleta
        d2 = Document()
        d2.add_paragraph("Ensayo PAES Competencia Lectora 4° Medio")
        d2.add_paragraph("I. Plan de redacción")
        d2.add_paragraph("1. ¿Cuál es el orden lógico de las oraciones sobre el sistema solar?")
        for k, l in enumerate("ABCD"):
            d2.add_paragraph(f"{l}) Orden {k + 1}")
        d2.save(ENTRADA / "Ensayo PAES Competencia Lectora 4° Medio.docx")
        pasos.registrar(b); pasos.avanzar(b)

        a_m1 = b.archivos("nombre='Ensayo PAES M1 4° Medio.docx'")[0]
        a_cl = b.archivos("nombre='Ensayo PAES Competencia Lectora 4° Medio.docx'")[0]
        self.assertEqual(a_m1["categoria"], "ensayo_paes")
        self.assertEqual(a_m1["extra"]["marco"]["prueba"], "Matemática 1 (M1)")
        self.assertTrue(any(h["regla"] == "formato_psu_obsoleto" and h["severidad"] == "critico" for h in a_m1["extra"]["hallazgos_locales"]))
        self.assertTrue(any(h["regla"] == "formato_psu_obsoleto" and h["severidad"] == "critico" for h in a_cl["extra"]["hallazgos_locales"]))

        # Poner clave oficial de pauta en una pregunta de M1: en ensayo PAES igual debe ir a revisar
        act_m1 = pasos.actividades(a_m1["id"])
        banco.decidir({act_m1[0]["id"]: {"clave": "A", "clave_origen": "pauta"}}, "pauta")
        self.assertTrue(pasos.necesita(pasos.actividades(a_m1["id"])[0], "revisar", "ensayo_paes"))
        self.assertFalse(pasos.necesita(pasos.actividades(a_m1["id"])[0], "revisar", "evaluacion_aula"))

        # Clasificar con marco PAES DEMRE (retener temporalmente otros lotes de pruebas previas)
        otros_lotes = []
        try:
            lote, texto = ia.pedir(b, "clasificar", "chico")
            while "PAES Regular" not in texto:
                otros_lotes.append(lote)
                res_p = ia.pedir(b, "clasificar", "chico")
                if not res_p:
                    self.fail("No se encontró un lote PAES pendiente")
                lote, texto = res_p
            if "Matemática 1 (M1)" in texto:
                r = ia.entregar(b, lote, "\n".join(f"{i};PAES-ALG;modelar;2;A;" for i in range(1, 5)))
                self.assertEqual(r["aceptadas"], 4)
                self.assertEqual(pasos.referente_principal(pasos.actividades(a_m1["id"])[0])["marco"], "PAES")
            else:
                ia.soltar(b, lote)
        finally:
            for l_otro in otros_lotes:
                ia.soltar(b, l_otro)

    def test_7_ensayo_simce_cruce_compuerta_y_visual(self):
        b = self.b
        d = Document()
        d.add_paragraph("Ensayo SIMCE Matemática 4° Básico")
        for i in range(1, 5):
            d.add_paragraph(f"{i}. Calcula el resultado de {20 + i} + {30 + i} en la feria escolar de compras.")
            for k, l in enumerate("ABCD"):
                d.add_paragraph(f"{l}) {50 + 2 * i + k}")
        d.add_paragraph("Pauta de corrección del docente: 1-A, 2-A, 3-A, 4-A.")
        d.save(ENTRADA / "Ensayo SIMCE 4° Básico.docx")
        pasos.registrar(b); pasos.avanzar(b)

        a = b.archivos("nombre='Ensayo SIMCE 4° Básico.docx'")[0]
        self.assertEqual(a["categoria"], "ensayo_simce")
        self.assertTrue(any(h["regla"] == "pauta_incrustada" and h["severidad"] == "critico" for h in a["extra"]["hallazgos_locales"]))

        # Clasificar con cruce automático a referente SIMCE
        sug_oa = ia.SugeridorOA("4° Básico", "Matemática")
        oa_con_simce = next((k for k, v in sug_oa.simce.items() if v), "OA 3")
        acts = pasos.actividades(a["id"])
        banco.decidir({acts[0]["id"]: {"imagenes": 1}}, "persona")  # simula ítem visual
        resp_c = {acts[0]["id"]: (1, [oa_con_simce, "resolver problemas", "2", "A", ""])}
        ia._clasificar(b, resp_c, "chico", [])
        refs_0 = pasos.actividades(a["id"])[0]["referentes"]
        if sug_oa.simce.get(oa_con_simce):
            self.assertTrue(any(r["marco"] == "SIMCE" for r in refs_0), refs_0)

        # Revisar visual con '?' debe marcar visual_pendiente
        ia._revisar(b, {acts[0]["id"]: (1, ["?", ""])}, "mediano", [])
        self.assertTrue(pasos.actividades(a["id"])[0].get("visual_pendiente"))
        self.assertTrue(pasos.por_aprobar(pasos.actividades(a["id"])[0]))

        # Simular avance a ia_pedagogica y auditar -> compuerta debe retener en 3 Necesita revisión
        with b.c:
            for x in acts:
                b.c.execute("INSERT OR REPLACE INTO hechos VALUES(?,?,?,?,1,'')", (x["id"], "clasificar", "chico", 1))
                b.c.execute("INSERT OR REPLACE INTO hechos VALUES(?,?,?,?,1,'')", (x["id"], "revisar", "mediano", 1))
            b.c.execute("UPDATE archivos SET paso='ia_revisa' WHERE id=?", (a["id"],))
        pasos.revisar_avance(b)
        self.assertEqual(b.archivo(a["id"])["paso"], "ia_pedagogica")
        with b.c:
            b.c.execute("INSERT OR REPLACE INTO hechos VALUES(?,?,?,?,1,'')", (a["id"], "auditar", "mediano", 1))
        b.cambiar(a["id"], extra={**b.archivo(a["id"])["extra"], "auditoria_ia": {"veredicto": "apto", "aspectos": [], "observacion": ""}})
        pasos.revisar_avance(b)
        a_ret = b.archivo(a["id"])
        self.assertEqual((a_ret["paso"], a_ret["estado"]), ("persona", "espera_persona"))
        self.assertEqual(Path(a_ret["ruta"]).parent.name, "3 Necesita revisión")
        self.assertTrue(pasos.pendiente_doc(a_ret))

        # Aprobar documento libera la retención y archiva
        self.assertEqual(sincronizar.accion_local(b, {"tipo": "archivo", "archivo": a["id"], "accion": "aprobar_doc"}), "ok")
        a_lib = b.archivo(a["id"])
        self.assertFalse(pasos.pendiente_doc(a_lib))
        self.assertTrue(str(a_lib["ruta"]).startswith(str(DRIVE / "archivos/4° Básico/Matemática")))

    def test_8_guias_autoaprendizaje_literario_diagnostico_y_migracion(self):
        b = self.b
        # Regresión: ensayo literario NO es ensayo_paes ni Evaluación
        cat_lit, _ = perfiles.inferir_categoria("", "2025-10-17_2025 GUÍA EL ENSAYO LITERARIO NM3.docx", "Guía sobre el ensayo literario", "Guía", "Lengua y Literatura", "3° Medio")
        self.assertNotEqual(cat_lit, "ensayo_paes")
        self.assertNotEqual(pasos.tipo_de("2025 GUÍA EL ENSAYO LITERARIO NM3.docx", "Guía"), "Evaluación")

        # Autoaprendizaje CON solucionario no marca pauta_incrustada; SIN solucionario marca crítico y dependiente_aula
        d_ok = Document()
        d_ok.add_paragraph("Guía de trabajo autónomo 7° Básico Matemática")
        d_ok.add_paragraph("Objetivo: aprender a sumar enteros paso a paso.")
        d_ok.add_paragraph("Ejemplo resuelto: -3 + 5 = 2. " + "Avanza en la recta numérica hacia la derecha desde el número inicial. " * 10)
        d_ok.add_paragraph("1. ¿Cuánto es -4 + 9?")
        d_ok.add_paragraph("2. ¿Cuánto es -2 + 7?")
        d_ok.add_paragraph("Solucionario y autoevaluación: 1) 5, 2) 5.")
        d_ok.save(ENTRADA / "Autoaprendizaje OK 7° Básico.docx")

        d_mal = Document()
        d_mal.add_paragraph("Guía de autoaprendizaje 7° Básico Matemática")
        d_mal.add_paragraph("Trabaja en parejas y pregunta a tu profesor antes de continuar.")
        d_mal.add_paragraph("1. ¿Cuánto es 10 + 15?")
        d_mal.add_paragraph("2. ¿Cuánto es 20 + 25?")
        d_mal.save(ENTRADA / "Autoaprendizaje incompleto 7° Básico.docx")

        # Guía de ejercicios genérica ("Guía N° 1") debe refinarse a guia_ejercicios
        d_ej = Document()
        d_ej.add_paragraph("Guía N° 1 Matemática 5° Básico")
        for i in range(1, 5):
            d_ej.add_paragraph(f"{i}. Calcula la suma de {i * 10} + {i * 5} en tu cuaderno.")
        d_ej.save(ENTRADA / "Guia N1 5° Básico Matemática.docx")

        # Guía de estudio extensa (≥40 palabras, 0 actividades) debe ir a ia_pedagogica
        d_est = Document()
        d_est.add_paragraph("Resumen de contenido Historia 6° Básico")
        d_est.add_paragraph("La independencia de Chile fue un proceso político y social desarrollado a comienzos del siglo XIX. " * 8)
        d_est.save(ENTRADA / "Resumen Historia 6° Básico.docx")

        # Diagnóstico con OA de curso anterior NO marca crítico
        cat_diag, _ = perfiles.inferir_categoria("", "Evaluación diagnóstica 5° Básico Matemática.docx", "Diagnóstico inicial OA 3 (4° básico)", "Diagnóstico", "Matemática", "5° Básico")
        self.assertEqual(cat_diag, "diagnostico")
        ver_diag = perfiles.verificar_documento(
            {"nombre": "Diag.docx", "curso": "5° Básico", "asignatura": "Matemática", "categoria": "diagnostico", "extra": {}},
            "Diagnóstico inicial OA 3 (4° básico): Representar y describir números del 0 al 10 000.",
            None,
            [],
        )
        self.assertFalse(any(h["severidad"] == "critico" for h in ver_diag["hallazgos_locales"]))

        # Rúbrica (instrumento_correccion / rubrica) va a auditoría; pauta se archiva a listo
        d_rub = Document()
        d_rub.add_paragraph("Rúbrica de evaluación Lengua y Literatura 1° Medio")
        d_rub.add_paragraph("Criterios de evaluación con niveles Destacado, Logrado, Básico y Por lograr sobre redacción argumentativa. " * 6)
        d_rub.save(ENTRADA / "Rubrica 1° Medio Lenguaje.docx")

        d_pau = Document()
        d_pau.add_paragraph("Pauta de corrección Prueba Matemática 4° Básico")
        d_pau.add_paragraph("1 A  2 B  3 C  4 D  5 A")
        d_pau.save(ENTRADA / "Pauta Prueba 4° Básico Matemática.docx")

        pasos.registrar(b); pasos.avanzar(b)

        a_ok = b.archivos("nombre='Autoaprendizaje OK 7° Básico.docx'")[0]
        self.assertEqual(a_ok["categoria"], "autoaprendizaje")
        self.assertFalse(any(h["regla"] == "pauta_incrustada" for h in a_ok["extra"]["hallazgos_locales"]))

        a_mal = b.archivos("nombre='Autoaprendizaje incompleto 7° Básico.docx'")[0]
        reglas_mal = {h["regla"] for h in a_mal["extra"]["hallazgos_locales"]}
        self.assertIn("sin_autoevaluacion", reglas_mal)
        self.assertIn("dependiente_aula", reglas_mal)

        a_ej = b.archivos("nombre='Guia N1 5° Básico Matemática.docx'")[0]
        self.assertEqual(a_ej["categoria"], "guia_ejercicios")

        a_est = b.archivos("nombre='Resumen Historia 6° Básico.docx'")[0]
        self.assertEqual(a_est["categoria"], "guia_estudio")
        self.assertEqual(a_est["paso"], "ia_pedagogica")

        a_rub = b.archivos("nombre='Rubrica 1° Medio Lenguaje.docx'")[0]
        self.assertEqual(a_rub["categoria"], "instrumento_correccion")
        self.assertEqual(a_rub["paso"], "ia_pedagogica")

        a_pau = b.archivos("nombre='Pauta Prueba 4° Básico Matemática.docx'")[0]
        self.assertEqual(a_pau["categoria"], "instrumento_correccion")
        self.assertEqual(a_pau["paso"], "listo")

        # Verificar migración SQLite sin columna categoria
        import sqlite3
        mig_dir = TMP / "mig"
        mig_dir.mkdir(exist_ok=True)
        conn = sqlite3.connect(mig_dir / "flujo.sqlite")
        conn.execute(
            "CREATE TABLE archivos(id TEXT PRIMARY KEY, md5 TEXT, nombre TEXT, ruta TEXT, origen TEXT, curso TEXT DEFAULT '',"
            " asignatura TEXT DEFAULT '', unidad TEXT DEFAULT '', tipo TEXT DEFAULT '', paso TEXT, estado TEXT DEFAULT 'ok',"
            " detalle TEXT DEFAULT '', actualizado TEXT, drive_id TEXT DEFAULT '', extra TEXT DEFAULT '{}')"
        )
        conn.commit()
        conn.close()
        old_casa = base.CASA
        try:
            base.CASA = mig_dir
            bm = base.Base()
            cols = {r[1] for r in bm.c.execute("PRAGMA table_info(archivos)").fetchall()}
            self.assertIn("categoria", cols)
            bm.close()
        finally:
            base.CASA = old_casa

    def test_9_legacy_sin_categoria_y_ciclo_auditar_completo(self):
        # Base y banco aislados para validar filas heredadas (categoria='') sin interferencia.
        iso = TMP / "iso9"
        casa9, banco9, drv9 = iso / "casa", iso / "banco", iso / "drive"
        (drv9 / "Importación/1 Por revisar").mkdir(parents=True, exist_ok=True)
        casa9.mkdir(parents=True, exist_ok=True)
        banco9.mkdir(parents=True, exist_ok=True)
        (casa9 / "config.json").write_text(json.dumps({"drive": str(drv9)}), "utf-8")
        repo_pub = iso / "repo"
        (repo_pub / "public/data").mkdir(parents=True, exist_ok=True)

        old = (base.CASA, pasos.CASA, banco.RAIZ, base.REPO)
        base.CASA = pasos.CASA = casa9
        banco.RAIZ = banco9
        b9 = None
        try:
            b9 = base.Base()
            d = Document()
            d.add_paragraph("Ensayo PAES Matemática 1 (M1) 4° Medio")
            for i in range(1, 5):
                d.add_paragraph(f"{i}. ¿Cuál es el resultado de {i}x + 3 cuando x = {i} en una función lineal?")
                for k, l in enumerate("ABCD"):
                    d.add_paragraph(f"{l}) {i * i + 3 + k}")
            p_doc = drv9 / "Importación/1 Por revisar/Legacy PAES M1 4° Medio.docx"
            d.save(p_doc)
            pasos.registrar(b9)
            pasos.avanzar(b9)
            a0 = b9.archivos()[0]
            # Simular fila heredada creada antes de la columna `categoria`
            with b9.c:
                b9.c.execute("UPDATE archivos SET categoria='', paso='ia_clasifica', estado='ok', extra='{}' WHERE id=?", (a0["id"],))
            self.assertEqual(b9.archivo(a0["id"])["categoria"], "")

            # ia.pendientes() no debe mutar SQLite (flujo estado corre sin candado)
            pend_c = ia.pendientes(b9, "clasificar")
            self.assertEqual(len(pend_c), 4)
            self.assertEqual(b9.archivo(a0["id"])["categoria"], "")

            lote_c, txt_c = ia.pedir(b9, "clasificar", "chico")
            self.assertIn("PAES Regular (DEMRE 2026)", txt_c)
            r_c = ia.entregar(b9, lote_c, "\n".join(f"{i};PAES-ALG;modelar;2;A;" for i in range(1, 5)))
            self.assertEqual(r_c["aceptadas"], 4)
            self.assertEqual(b9.archivo(a0["id"])["paso"], "ia_revisa")
            self.assertEqual(b9.archivo(a0["id"])["categoria"], "ensayo_paes")

            lote_r, txt_r = ia.pedir(b9, "revisar", "mediano")
            self.assertIn("Modo psicométrico activo", txt_r)
            r_r = ia.entregar(
                b9,
                lote_r,
                "1;A;\n2;A;[distractor] La opción B es absurda y anula el ítem\n3;A;\n4;A;",
            )
            self.assertEqual(r_r["aceptadas"], 4)
            self.assertEqual(b9.archivo(a0["id"])["paso"], "ia_pedagogica")

            # Rechazar aspecto inválido y `ajustar` sin observación
            lote_a, txt_a = ia.pedir(b9, "auditar", "mediano")
            self.assertIn("Aspectos válidos:", txt_a)
            r_bad1 = ia.entregar(b9, lote_a, "1;ajustar;inventado;Falta Geometría")
            self.assertEqual((r_bad1["aceptadas"], r_bad1["sin_aceptar"]), (0, 1))
            lote_a2, _ = ia.pedir(b9, "auditar", "mediano")
            r_bad2 = ia.entregar(b9, lote_a2, "1;ajustar;cobertura_ejes;")
            self.assertEqual((r_bad2["aceptadas"], r_bad2["sin_aceptar"]), (0, 1))
            # Al agotar 2 intentos pasa a persona con auditoria_ia fallback `ajustar`
            a_fall = b9.archivo(a0["id"])
            self.assertEqual(a_fall["paso"], "persona")
            self.assertTrue(pasos.pendiente_doc(a_fall))

            # También probar aceptación explícita de `ajustar;cobertura_ejes;...`
            with b9.c:
                b9.c.execute("DELETE FROM hechos WHERE actividad=? AND tarea='auditar'", (a0["id"],))
                b9.c.execute("UPDATE archivos SET paso='ia_pedagogica', estado='ok' WHERE id=?", (a0["id"],))
            lote_a3, _ = ia.pedir(b9, "auditar", "mediano")
            r_ok = ia.entregar(b9, lote_a3, "1;ajustar;cobertura_ejes;Faltan preguntas de Geometría")
            self.assertEqual((r_ok["aceptadas"], r_ok["sin_aceptar"]), (1, 0))
            a_adj = b9.archivo(a0["id"])
            self.assertEqual(a_adj["paso"], "persona")
            self.assertEqual(a_adj["extra"]["auditoria_ia"]["veredicto"], "ajustar")
            self.assertTrue(pasos.pendiente_doc(a_adj))

            # Aprobar documento y todas las actividades -> listo
            self.assertEqual(sincronizar.accion_local(b9, {"tipo": "archivo", "archivo": a0["id"], "accion": "aprobar_doc"}), "ok")
            for act in pasos.actividades(a0["id"]):
                self.assertEqual(
                    sincronizar.accion_local(b9, {"tipo": "actividad", "actividad": act["id"], "cambios": {"estado": "aprobado"}}),
                    "ok",
                )
            self.assertEqual(b9.archivo(a0["id"])["paso"], "listo")

            # Resumen público: 10 pasos y sin nombres de archivo
            base.REPO = repo_pub
            try:
                pub_path = sincronizar.publicar(b9)
            finally:
                base.REPO = old[3]
            pub = json.loads(pub_path.read_text("utf-8"))
            self.assertEqual(len(pub["pasos"]), 10)
            self.assertNotIn("Legacy PAES M1", json.dumps(pub, ensure_ascii=False))
        finally:
            if b9 is not None:
                b9.close()
            base.CASA, pasos.CASA, banco.RAIZ, base.REPO = old


if __name__ == "__main__":
    unittest.main()
