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

    def test_5b_modelos_openai(self):
        self.assertEqual(ia.nombre_corto("gpt-6.1-terra"), "terra")
        self.assertIn("gpt-6.1-terra", ia.comando("terra"))
        self.assertEqual(ia.comando("terra"), ia.comando("gpt-6.1-terra"))
        self.assertGreater(ia.tamano("revisar", "terra"), ia.tamano("revisar", "sonnet"))
        ok = '{"type":"turn.started"}\n{"type":"item.completed","item":{"type":"agent_message","text":"1;A;"}}\n{"type":"turn.completed","usage":{"input_tokens":10,"output_tokens":2}}'
        self.assertEqual(ia._leer_salida(ok), ("1;A;", 12))
        with self.assertRaises(RuntimeError):
            ia._leer_salida('{"type":"turn.failed","error":{"message":"usage limit"}}')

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
        self.assertTrue(str(a_lib["ruta"]).startswith(str(DRIVE / "archivos/SIMCE/4° Básico/Matemática")))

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

    def test_10_destinos_simce_paes_colecciones_y_reubicar(self):
        drv = base.drive()
        casos = [
            ({"origen": "2021_EducandoJuntos_SIMCE-Evaluacion-4b.pdf", "nombre": "2021_EducandoJuntos_SIMCE-Evaluacion-4b.pdf",
              "curso": "4° Básico", "asignatura": "Matemática", "unidad": "Unidad 1", "categoria": "ensayo_simce", "extra": {}},
             drv / "archivos/SIMCE/4° Básico/Matemática"),
            ({"origen": "2021_EducandoJuntos_SIMCE-Pauta-4b.pdf", "nombre": "2021_EducandoJuntos_SIMCE-Pauta-4b.pdf",
              "curso": "4° Básico", "asignatura": "Lenguaje y Comunicación", "unidad": "", "categoria": "instrumento_correccion", "extra": {}},
             drv / "archivos/SIMCE/4° Básico/Lenguaje y Comunicación"),
            ({"origen": "2024_DEMRE_PAES-Evaluacion-M1.pdf", "nombre": "2024_DEMRE_PAES-Evaluacion-M1.pdf",
              "curso": "4° Medio", "asignatura": "Matemática", "unidad": "", "categoria": "ensayo_paes",
              "extra": {"marco": {"prueba": "Matemática 1 (M1)"}}},
             drv / "archivos/PAES/Matemática 1 (M1)"),
            ({"origen": "2022_DEMRE_PAES-Pauta-Clavijero-Competencia-Lectora.pdf", "nombre": "2022_DEMRE_PAES-Pauta-Clavijero-Competencia-Lectora.pdf",
              "curso": "4° Medio", "asignatura": "Lengua y Literatura", "unidad": "", "categoria": "instrumento_correccion", "extra": {}},
             drv / "archivos/PAES/Competencia Lectora"),
            ({"origen": "2023_DEG_LiceosBicentenario-Guia-01.docx", "nombre": "2023_DEG_LiceosBicentenario-Guia-01.docx",
              "curso": "1° Medio", "asignatura": "Lengua y Literatura", "unidad": "Unidad 2", "categoria": "guia_aprendizaje", "extra": {}},
             drv / "archivos/Colecciones/Liceos Bicentenario/1° Medio/Lengua y Literatura/Unidad 2"),
            ({"origen": "2020_DEG_EscuelasArriba-Guia-01.pdf", "nombre": "2020_DEG_EscuelasArriba-Guia-01.pdf",
              "curso": "6° Básico", "asignatura": "Lenguaje y Comunicación", "unidad": "", "categoria": "guia_aprendizaje", "extra": {}},
             drv / "archivos/Colecciones/Escuelas Arriba/6° Básico/Lenguaje y Comunicación"),
            ({"origen": "2020_MINEDUC_AprendoSinParar-Guia-01.pdf", "nombre": "2020_MINEDUC_AprendoSinParar-Guia-01.pdf",
              "curso": "7° Básico", "asignatura": "Matemática", "unidad": "Unidad 1", "categoria": "guia_ejercicios", "extra": {}},
             drv / "archivos/Colecciones/Aprendo Sin Parar/7° Básico/Matemática/Unidad 1"),
            ({"origen": "2012_MINEDUC_EPJA-Guia-01.pdf", "nombre": "2012_MINEDUC_EPJA-Guia-01.pdf",
              "curso": "2° Medio", "asignatura": "Ciencias Naturales", "unidad": "", "categoria": "guia_aprendizaje", "extra": {}},
             drv / "archivos/Colecciones/EPJA/2° Medio/Ciencias Naturales"),
            ({"origen": "2020_DEG_PIAP-Guia-Lesson1.docx", "nombre": "2020_DEG_PIAP-Guia-Lesson1.docx",
              "curso": "1° Medio", "asignatura": "Inglés", "unidad": "Unidad 1", "categoria": "guia_aprendizaje", "extra": {}},
             drv / "archivos/Colecciones/PIAP/1° Medio/Inglés/Unidad 1"),
            ({"origen": "2006_AGENCIA_PISA-Evaluacion-Itemes-Ciencias.pdf", "nombre": "2006_AGENCIA_PISA-Evaluacion-Itemes-Ciencias.pdf",
              "curso": "2° Medio", "asignatura": "Ciencias Naturales", "unidad": "", "categoria": "evaluacion_aula", "extra": {}},
             drv / "archivos/Colecciones/Evaluaciones Internacionales/PISA"),
            ({"origen": "Guia propia docente.docx", "nombre": "Guia propia docente.docx",
              "curso": "5° Básico", "asignatura": "Matemática", "unidad": "Unidad 3", "categoria": "guia_ejercicios", "extra": {}},
             drv / "archivos/5° Básico/Matemática/Unidad 3"),
        ]
        for meta_a, esperado in casos:
            self.assertEqual(pasos.destino(meta_a), esperado, meta_a["nombre"])

        # Probar reubicar_archivados + actualización de ruta_actual/folder_id en catalogo.catalogar
        tmp10 = Path(tempfile.mkdtemp(prefix="flujo10-"))
        drv10 = tmp10 / "Banco Material"
        (drv10 / "archivos").mkdir(parents=True, exist_ok=True)
        (tmp10 / "casa").mkdir()
        (tmp10 / "casa/config.json").write_text(json.dumps({"drive": str(drv10)}), "utf-8")
        old = (base.CASA, pasos.CASA, banco.RAIZ, catalogo.JSON, catalogo.CSV, catalogo.leer_drive_id)
        b10 = None
        try:
            base.CASA = pasos.CASA = tmp10 / "casa"
            banco.RAIZ = tmp10 / "banco"
            json_c = tmp10 / "banco-docente.json"
            csv_c = tmp10 / "materiales.csv"
            json_c.write_bytes(old[3].read_bytes())
            csv_c.write_bytes(old[4].read_bytes())
            catalogo.JSON, catalogo.CSV = json_c, csv_c
            catalogo.leer_drive_id = lambda r: "fld-" + Path(r).name[:8] if Path(r).is_dir() else "did-" + Path(r).name[:8]
            b10 = base.Base()

            arch_orig = drv10 / "archivos/4° Medio/Matemática/2024_DEMRE_PAES-Evaluacion-M1.pdf"
            arch_orig.parent.mkdir(parents=True, exist_ok=True)
            arch_orig.write_bytes(b"%PDF-1.4 paes")
            col_orig = drv10 / "archivos/1° Medio/Lengua y Literatura/Unidad 1/2023_DEG_LiceosBicentenario-Guia-01.docx"
            col_orig.parent.mkdir(parents=True, exist_ok=True)
            col_orig.write_bytes(b"docx-bicentenario")
            b10.crear(id="N-paes10", md5="a" * 32, nombre=arch_orig.name, ruta=str(arch_orig), origen=arch_orig.name,
                      curso="4° Medio", asignatura="Matemática", unidad="", tipo="Evaluación", paso="listo", estado="ok",
                      categoria="ensayo_paes", extra={"marco": {"prueba": "Matemática 1 (M1)"}})
            b10.crear(id="N-bicen10", md5="b" * 32, nombre=col_orig.name, ruta=str(col_orig), origen=col_orig.name,
                      curso="1° Medio", asignatura="Lengua y Literatura", unidad="Unidad 1", tipo="Guía", paso="listo", estado="ok",
                      categoria="guia_aprendizaje", extra={})

            # Catalogar primero en ubicación antigua
            self.assertEqual(catalogo.catalogar(b10), (2, 0))
            # Simular no mueve
            sim = pasos.reubicar_archivados(b10, simular=True)
            self.assertEqual(dict(sim), {"PAES": 1, "Colecciones/Liceos Bicentenario": 1})
            self.assertTrue(arch_orig.exists())

            # Reubicar real y recatalogar -> actualiza ruta_actual y folder_id sin duplicar
            mov = pasos.reubicar_archivados(b10, simular=False)
            self.assertEqual(dict(mov), {"PAES": 1, "Colecciones/Liceos Bicentenario": 1})
            self.assertTrue((drv10 / "archivos/PAES/Matemática 1 (M1)/2024_DEMRE_PAES-Evaluacion-M1.pdf").exists())
            self.assertTrue((drv10 / "archivos/Colecciones/Liceos Bicentenario/1° Medio/Lengua y Literatura/Unidad 1/2023_DEG_LiceosBicentenario-Guia-01.docx").exists())
            self.assertEqual(catalogo.catalogar(b10), (0, 0))

            import csv as _csv
            with open(csv_c, encoding="utf-8") as fh:
                filas = {row["material_id"]: row for row in _csv.DictReader(fh)}
            self.assertEqual(filas["N-paes10"]["ruta_actual"], "Material/PAES/Matemática 1 (M1)/2024_DEMRE_PAES-Evaluacion-M1.pdf")
            self.assertEqual(filas["N-paes10"]["curso"], "4° Medio")
            self.assertEqual(filas["N-paes10"]["drive_file_id"], "did-2024_DEM")
            self.assertEqual(filas["N-paes10"]["folder_id"], "fld-Matemáti")
            self.assertEqual(filas["N-bicen10"]["ruta_actual"],
                             "Material/Colecciones/Liceos Bicentenario/1° Medio/Lengua y Literatura/Unidad 1/2023_DEG_LiceosBicentenario-Guia-01.docx")
            d_json = json.loads(json_c.read_text("utf-8"))
            m_paes = next(m for m in d_json["materials"] if m[0] == "N-paes10")
            self.assertEqual(m_paes[4], "fld-Matemáti")
        finally:
            if b10 is not None:
                b10.close()
            base.CASA, pasos.CASA, banco.RAIZ, catalogo.JSON, catalogo.CSV, catalogo.leer_drive_id = old

    def test_12_reformatear(self):
        """Los ejercicios con partes dejan de ser selección múltiple sin perder su clasificación ni lo que decidió una persona."""
        old = banco.RAIZ
        banco.RAIZ = Path(tempfile.mkdtemp(prefix="flujo12-"))
        try:
            alts = [["A", "28 : 7 ="], ["B", "32 : 2 ="], ["C", "125 : 25 ="]]
            lista = "1. Calcula las siguientes divisiones.\na. 28 : 7 =\nb. 32 : 2 =\nc. 125 : 25 ="
            real = "2. ¿Cuánto es 25 + 17?\na) 32\nb) 42\nc) 43"
            x = lambda i, t, **k: {"id": i, "formato": "seleccion_multiple", "texto": t, "instruccion": "", "alternativas": alts, "clave": "", "alertas": [], **k}
            banco.escribir(banco.RAIZ / "documentos/D-1.json", {"id": "D-1", "bloques": [x("D-1-1", lista), x("D-1-2", real), x("D-1-3", lista, clave="A"), x("D-1-4", lista)]})
            banco.decidir({"D-1-1": {"habilidad": "procedimiento", "clave": "B", "clave_origen": "ia", "duda": True}}, "ia")
            banco.decidir({"D-1-4": {"clave": "C"}}, "persona")
            self.b.c.execute("INSERT INTO hechos VALUES('D-1-1','revisar','m',2,1,'sin respuesta válida')")
            ver = lambda: [y["formato"] for y in banco.leer(banco.RAIZ / "documentos/D-1.json")["bloques"]]
            self.assertEqual(pasos.reformatear(self.b, simular=True)["ejercicio"], 1)
            self.assertEqual(ver(), ["seleccion_multiple"] * 4, "simular no escribe")
            pasos.reformatear(self.b)
            self.assertEqual(ver(), ["ejercicio"] + ["seleccion_multiple"] * 3)
            d = banco.decisiones()["bloques"]
            self.assertEqual((d["D-1-1"]["habilidad"], d["D-1-1"]["clave"], d["D-1-1"]["duda"]), ("procedimiento", "", False))
            self.assertEqual(d["D-1-4"]["clave"], "C")
            self.assertEqual(pasos.reformatear(self.b)["documentos"], 0, "repetirlo no cambia nada")
        finally:
            self.b.c.execute("DELETE FROM hechos WHERE actividad='D-1-1'")
            self.b.c.commit()
            banco.RAIZ = old

    def test_13_rehacer_fichas(self):
        """La fundamentación deja de ser pregunta; la pregunta conserva o hereda lo que ya decidió la IA."""
        from docx import Document
        old = banco.RAIZ
        banco.RAIZ = Path(tempfile.mkdtemp(prefix="flujo13-"))
        try:
            q1 = ["1. ¿Dónde vivía el zorro del cuento?", "a) En el pueblo.", "b) En el cerro.", "c) En la playa."]
            f1 = ["III. Fundamentación", "a) INCORRECTA. Sólo baja.", "b) CORRECTA. Es explícito.", "c) INCORRECTA. No se nombra."]
            q2 = ["2. ¿Cuándo bajaba el zorro al pueblo?", "a) De día.", "b) De noche.", "c) Nunca."]
            for n in ("D-1", "D-2"):
                w = Document()
                for li in q1 + f1 + q2 + f1:
                    w.add_paragraph(li)
                (banco.RAIZ / "originales").mkdir(exist_ok=True)
                w.save(banco.RAIZ / f"originales/{n}.docx")
                x = lambda i, t: {"id": f"{n}-{i}", "clase": "item", "formato": "seleccion_multiple", "numero": None, "letra": "", "texto": "\n".join(t), "instruccion": "", "alternativas": [], "clave": "",
                                  "clave_origen": "", "habilidad": "", "nivel": "", "referentes": [], "estado": "propuesto", "estimulos": [], "alertas": [], "huella": "", "imagenes": 0}
                banco.escribir(banco.RAIZ / f"documentos/{n}.json", {"id": n, "nombre": "x.docx", "curso": "4° Básico", "asignatura": "Matemática", "unidad": "", "anio": "", "tipo": "", "fuente": "", "drive": "",
                               "rol": "instrumento", "oas": [], "oas_origen": "documento", "auditoria": [], "tablas": [], "bloques": [x(0, q1 + f1), x(7, ["II. Ítem"] + q2), x(12, f1)]})
            banco.decidir({"D-1-0": {"habilidad": "localizar", "clave": "B"}, "D-1-7": {"habilidad": "inferir", "duda": True}}, "ia")
            banco.decidir({"D-2-0": {"clave": "C"}}, "persona")
            self.b.c.execute("INSERT INTO hechos VALUES('D-1-7','clasificar','m',1,1,'')")
            antes = [banco.leer(banco.RAIZ / f"documentos/{n}.json") for n in ("D-1", "D-2")]
            r = pasos.rehacer_fichas(self.b, simular=True)
            self.assertEqual((r["documentos"], r["preguntas antes"], r["preguntas después"]), (1, 3, 2))
            self.assertEqual([banco.leer(banco.RAIZ / f"documentos/{n}.json") for n in ("D-1", "D-2")], antes, "simular no escribe")
            pasos.rehacer_fichas(self.b)
            bs = banco.leer(banco.RAIZ / "documentos/D-1.json")["bloques"]
            self.assertEqual([(y["id"], y["clase"]) for y in bs], [("D-1-0", "item"), ("D-1-4", "contenido"), ("D-1-8", "item"), ("D-1-12", "contenido")])
            self.assertEqual(bs[0]["texto"], "\n".join(q1))
            d = banco.decisiones()["bloques"]
            self.assertEqual((d["D-1-0"]["clave"], d["D-1-8"]["habilidad"], d["D-1-8"]["duda"]), ("B", "inferir", True))
            self.assertEqual(self.b.c.execute("SELECT count(*) FROM hechos WHERE actividad='D-1-8'").fetchone()[0], 1)
            self.assertEqual(banco.leer(banco.RAIZ / "documentos/D-2.json")["bloques"], antes[1]["bloques"], "con decisiones de una persona no se toca")
            self.assertEqual(pasos.rehacer_fichas(self.b)["documentos"], 0, "repetirlo no cambia nada")
        finally:
            self.b.c.execute("DELETE FROM hechos WHERE actividad LIKE 'D-1-%'")
            self.b.c.commit()
            banco.RAIZ = old

    def test_14_claves_de_fichas(self):
        """La clave de la ficha reemplaza a la de la IA; si difieren avisa, y lo que decidió una persona queda igual."""
        old = banco.RAIZ
        banco.RAIZ = Path(tempfile.mkdtemp(prefix="flujo14-"))
        try:
            def tres(n, letra, dice="B"):
                f = f"I. Descripción\nN° | {n} | Nivel | 7º\nEje | Lectura\nClave | {letra} | Habilidad | Localizar\nOA Relacionado | OA 3\nIndicador | Explican"
                g = lambda k, c, t, **z: {"id": f"D-1-{n}{k}", "clase": c, "formato": "", "texto": t, "alternativas": [], "clave": "", "clave_origen": "", **z}
                return [g("a", "contenido", f), g("b", "item", "¿Cuál?", formato="seleccion_multiple", alternativas=[["A", "x"], ["B", "y"], ["C", "z"]]),
                        g("c", "contenido", "III. Fundamentación\n" + "\n".join(f"{l.lower()}) {'CORRECTA' if l == dice else 'INCORRECTA'}. Porque sí." for l in "ABC"))]
            bs = tres(1, "B") + tres(2, "B") + tres(3, "B") + tres(4, "B") + tres(5, "C") + tres(6, "E", "") + tres(7, "A", "A")
            banco.escribir(banco.RAIZ / "documentos/D-1.json", {"id": "D-1", "bloques": bs})
            banco.decidir({"D-1-2b": {"clave": "B", "clave_origen": "ia"}, "D-1-3b": {"clave": "C", "clave_origen": "ia"}}, "ia")
            banco.decidir({"D-1-4b": {"clave": "A", "clave_origen": "persona"}}, "persona")
            self.assertEqual(pasos.claves_fichas(self.b, simular=True)["preguntas con clave oficial"], 4)
            self.assertFalse(any(x["clave"] for x in banco.leer(banco.RAIZ / "documentos/D-1.json")["bloques"]), "simular no escribe")
            pasos.claves_fichas(self.b)
            k = {x["id"][-2]: x["clave"] for x in banco.leer(banco.RAIZ / "documentos/D-1.json")["bloques"] if x["id"].endswith("b")}
            self.assertEqual(k, {"1": "B", "2": "B", "3": "B", "4": "", "5": "", "6": "", "7": "A"}, "sin letra válida o con fundamentación contraria no se usa")
            d = banco.decisiones()["bloques"]
            self.assertEqual((d["D-1-2b"]["clave_origen"], d["D-1-2b"]["clave_confirmada"]), ("la ficha del ítem", True))
            self.assertEqual((d["D-1-3b"]["clave"], d["D-1-3b"]["duda"]), ("B", True))
            self.assertIn("la pauta dice B y la IA obtuvo C", d["D-1-3b"]["observacion"])
            self.assertEqual(d["D-1-4b"]["clave"], "A")
            self.assertEqual(pasos.claves_fichas(self.b)["documentos"], 0, "repetirlo no cambia nada")
        finally:
            banco.RAIZ = old

    def test_11_sin_auditoria_llega_a_su_carpeta(self):
        """Un documento que no se audita también se guarda en su carpeta, y uno atrasado no detiene el catálogo."""
        tmp11 = Path(tempfile.mkdtemp(prefix="flujo11-"))
        drv11 = tmp11 / "Banco Material"
        entrada = drv11 / "Importación/1 Por revisar"
        entrada.mkdir(parents=True)
        (tmp11 / "casa").mkdir()
        (tmp11 / "casa/config.json").write_text(json.dumps({"drive": str(drv11)}), "utf-8")
        old = (base.CASA, pasos.CASA, banco.RAIZ, catalogo.JSON, catalogo.CSV, catalogo.leer_drive_id)
        b = None
        try:
            base.CASA = pasos.CASA = tmp11 / "casa"
            banco.RAIZ = tmp11 / "banco"
            for q in ("JSON", "CSV"):
                c = tmp11 / getattr(catalogo, q).name
                c.write_bytes(getattr(catalogo, q).read_bytes()); setattr(catalogo, q, c)
            catalogo.leer_drive_id = lambda r: "id-" + Path(r).name[:8]
            b = base.Base()
            prueba("Manual docente Matemática 4° Básico.docx", "Manual para la gestión del curso", 4).rename(entrada / "Manual docente Matemática 4° Básico.docx")
            pasos.registrar(b); pasos.avanzar(b)
            i = b.archivos()[0]["id"]
            b.cambiar(i, categoria="no_estudiantil", paso="ia_clasifica")
            lote, _ = ia.pedir(b, "clasificar", "chico")
            ia.entregar(b, lote, "\n".join(f"{n};OA 3;procedimiento;1;A;" for n in range(1, 5)))
            lote, _ = ia.pedir(b, "revisar", "mediano")
            ia.entregar(b, lote, "\n".join(f"{n};A;" for n in range(1, 5)))
            a = b.archivo(i)
            self.assertEqual((a["paso"], a["estado"]), ("persona", "ok"))
            self.assertIn(drv11 / "archivos", Path(a["ruta"]).parents)

            # Como quedaban antes: esperando aprobación, pero todavía en «2 En proceso»
            b.mover(a, base.carpeta("proceso"))
            self.assertEqual(catalogo.catalogar(b), (0, 0), "se salta, no se cae")
            pasos.avanzar(b)
            a = b.archivo(i)
            self.assertEqual(a["paso"], "persona")
            self.assertIn(drv11 / "archivos", Path(a["ruta"]).parents)
            self.assertEqual(catalogo.catalogar(b), (1, 0))
        finally:
            if b is not None:
                b.close()
            base.CASA, pasos.CASA, banco.RAIZ, catalogo.JSON, catalogo.CSV, catalogo.leer_drive_id = old


if __name__ == "__main__":
    unittest.main()
