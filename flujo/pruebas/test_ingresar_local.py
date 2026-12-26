"""Pruebas de ingreso local inmediato (usa carpetas temporales: no toca Drive ni la base real)."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="flujo-local-"))
os.environ["FLUJO_DIR"] = str(TMP / "casa")
os.environ["BLOQUES_DIR"] = str(TMP / "banco")
DRIVE = TMP / "Banco Material"
DRIVE.mkdir()
(TMP / "casa").mkdir()
(TMP / "casa/config.json").write_text(json.dumps({"drive": str(DRIVE)}), "utf-8")
ORIGEN = TMP / "descargas"
ORIGEN.mkdir()

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from docx import Document  # noqa: E402

from motor import base, pasos, sincronizar  # noqa: E402


def crear_prueba(carpeta: Path, nombre: str, extra: str = "", n: int = 4, titulo: str = "Evaluación de Matemática 4° Básico", desplazamiento: int = 0) -> Path:
    carpeta.mkdir(parents=True, exist_ok=True)
    p = carpeta / nombre
    d = Document()
    d.add_paragraph(titulo)
    if extra:
        d.add_paragraph(extra)
    for i in range(1, n + 1):
        a = 10 + i + desplazamiento
        b = 20 + i + desplazamiento
        d.add_paragraph(f"{i}. ¿Cuál es el resultado de la suma {a} + {b} que hizo el curso?")
        for k, letra in enumerate("ABCD"):
            d.add_paragraph(f"{letra}) {a + b + k}")
    d.save(p)
    return p


class IngresarLocalTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from nucleo import banco
        cls._orig = (base.CASA, pasos.CASA, banco.RAIZ)
        base.CASA = pasos.CASA = TMP / "casa"
        banco.RAIZ = TMP / "banco"
        (TMP / "casa").mkdir(parents=True, exist_ok=True)
        (TMP / "banco").mkdir(parents=True, exist_ok=True)
        (TMP / "casa/config.json").write_text(json.dumps({"drive": str(DRIVE)}), "utf-8")
        cls.b = base.Base()

    @classmethod
    def tearDownClass(cls):
        from nucleo import banco
        cls.b.close()
        base.CASA, pasos.CASA, banco.RAIZ = cls._orig

    def test_1_evaluacion_duplicado_y_sin_actividades(self):
        b = self.b
        p = crear_prueba(ORIGEN, "Prueba Matemática 4° Básico local.docx")
        res = pasos.ingresar_local(b, [(p, p.name)])
        self.assertEqual(len(res), 1)
        r = res[0]
        self.assertEqual((r["paso"], r["estado"], r["curso"], r["asignatura"]), ("ia_clasifica", "ok", "4° Básico", "Matemática"))
        self.assertEqual(r["bloques"], 4)
        self.assertTrue(r["ruta_drive_rel"].startswith("Importación/2 En proceso/"))
        self.assertTrue((DRIVE / r["ruta_drive_rel"]).exists())
        sincronizar.sincronizar(b)
        est_drive = json.loads((DRIVE / "Importación/_sistema/estado.json").read_text("utf-8"))
        self.assertTrue(any(a["id"] == r["id"] for a in est_drive["archivos"]))

        # Duplicado: no se vuelve a copiar a Drive
        antes = list((DRIVE / "Importación/2 En proceso").iterdir())
        dup = pasos.ingresar_local(b, [(p, "otra copia.docx")])
        self.assertEqual(dup[0]["estado"], "duplicado")
        self.assertEqual(list((DRIVE / "Importación/2 En proceso").iterdir()), antes)

        # Duplicado de catálogo
        h_cat = base.md5(p)
        pasos._CAT[h_cat] = {"nombre_archivo": "en_banco.docx", "curso": "4° Básico", "asignatura": "Matemática"}
        try:
            dup_cat = pasos.ingresar_local(b, [(p, "copia catalogo.docx")])
            self.assertEqual(dup_cat[0]["estado"], "duplicado")
            self.assertIn("en_banco.docx", dup_cat[0]["detalle"])
        finally:
            pasos._CAT.pop(h_cat, None)

        # Material sin actividades: archiva directo a listo
        sin_act = ORIGEN / "Resumen Matemática 4° Básico.docx"
        d = Document()
        d.add_paragraph("Matemática 4° Básico")
        d.add_paragraph("Recordatorio breve de propiedades de la suma para la clase.")
        d.save(sin_act)
        res_sa = pasos.ingresar_local(b, [(sin_act, sin_act.name)])[0]
        self.assertEqual(res_sa["paso"], "listo")
        self.assertTrue(res_sa["ruta_drive_rel"].startswith("archivos/4° Básico/Matemática"))
        self.assertTrue((DRIVE / res_sa["ruta_drive_rel"]).exists())

    def test_2_datos_personales_cuarentena_descartar_y_liberar(self):
        b = self.b
        p_desc = crear_prueba(ORIGEN, "nomina descartar.docx", extra="RUT estudiante 12.345.678-9", desplazamiento=40)
        p_lib = crear_prueba(ORIGEN, "falso positivo liberar.docx", extra="RUT de ejemplo 11.222.333-4", desplazamiento=80)
        res = pasos.ingresar_local(b, [(p_desc, p_desc.name), (p_lib, p_lib.name)])
        self.assertTrue(all(x["estado"] == "privado" and x["solo_local"] for x in res))
        self.assertTrue(all(x["ruta_drive_rel"] == "" for x in res))

        # Jamás copiado a ninguna carpeta de Drive
        en_drive = [x.name for x in DRIVE.rglob("*") if x.is_file()]
        self.assertNotIn("nomina descartar.docx", en_drive)
        self.assertNotIn("falso positivo liberar.docx", en_drive)

        # Jamás aparece en estado.json de Drive, sí en estado local
        sincronizar.sincronizar(b)
        est_drive = json.loads((DRIVE / "Importación/_sistema/estado.json").read_text("utf-8"))
        nombres_drive = {a["nombre"] for a in est_drive["archivos"]}
        self.assertNotIn("nomina descartar.docx", nombres_drive)
        self.assertNotIn("falso positivo liberar.docx", nombres_drive)
        est_local = sincronizar.estado(b, incluir_solo_local=True)
        nombres_local = {a["nombre"] for a in est_local["archivos"]}
        self.assertIn("nomina descartar.docx", nombres_local)
        self.assertIn("falso positivo liberar.docx", nombres_local)

        # Descartar borra cuarentena sin tocar Drive
        id_desc = res[0]["id"]
        ruta_cuar = Path(b.archivo(id_desc)["ruta"])
        self.assertTrue(ruta_cuar.exists())
        self.assertEqual(sincronizar.accion_local(b, {"tipo": "archivo", "archivo": id_desc, "accion": "descartar"}), "ok")
        self.assertFalse(ruta_cuar.exists())
        self.assertEqual(b.archivo(id_desc)["estado"], "descartado")
        self.assertNotIn("nomina descartar.docx", [x.name for x in DRIVE.rglob("*") if x.is_file()])

        # No permitir ubicar/reintentar un archivo solo_local sin liberar
        id_lib = res[1]["id"]
        self.assertNotEqual(sincronizar.accion_local(b, {"tipo": "archivo", "archivo": id_lib, "accion": "reintentar"}), "ok")

        # Liberar mueve a Drive y avanza
        self.assertEqual(sincronizar.accion_local(b, {"tipo": "archivo", "archivo": id_lib, "accion": "liberar"}), "ok")
        a_lib = b.archivo(id_lib)
        self.assertFalse(a_lib["extra"].get("solo_local"))
        self.assertEqual((a_lib["estado"], a_lib["paso"]), ("ok", "ia_clasifica"))
        est_drive2 = json.loads((DRIVE / "Importación/_sistema/estado.json").read_text("utf-8"))
        self.assertTrue(any(a["id"] == id_lib for a in est_drive2["archivos"]))

    def test_3_ubicar_y_errores(self):
        b = self.b
        p = ORIGEN / "actividad sin curso.docx"
        d = Document()
        d.add_paragraph("1. ¿Cuál opción representa mejor lo conversado en clase?")
        for letra in "ABCD":
            d.add_paragraph(f"{letra}) Opción {letra}")
        d.save(p)

        roto = ORIGEN / "corrupto.docx"
        roto.write_bytes(b"no soy un docx")
        vacio = ORIGEN / "vacio.pdf"
        vacio.write_bytes(b"")
        txt = ORIGEN / "notas.txt"
        txt.write_text("hola", "utf-8")

        res = pasos.ingresar_local(b, [(p, p.name), (roto, roto.name), (vacio, vacio.name), (txt, txt.name)])
        self.assertEqual(res[0]["paso"], "leido")
        self.assertTrue(res[0]["pide_ubicar"])
        self.assertEqual(res[1]["estado"], "error")
        self.assertEqual(res[2]["estado"], "error")
        self.assertEqual(res[3]["estado"], "ignorado")
        en_drive = [x.name for x in DRIVE.rglob("*") if x.is_file()]
        for malo in ("corrupto.docx", "vacio.pdf", "notas.txt"):
            self.assertNotIn(malo, en_drive)

        # Ubicar limpia pide_ubicar, separa con bloques y pasa a ia_clasifica
        id_ub = res[0]["id"]
        r = sincronizar.accion_local(b, {
            "tipo": "archivo", "archivo": id_ub, "accion": "ubicar",
            "curso": "4° Básico", "asignatura": "Matemática", "unidad": "Unidad 1",
        })
        self.assertEqual(r, "ok")
        a = b.archivo(id_ub)
        self.assertEqual((a["paso"], a["estado"], a["curso"], a["asignatura"]), ("ia_clasifica", "ok", "4° Básico", "Matemática"))
        self.assertFalse(a["extra"].get("pide_ubicar"))
        self.assertTrue((Path(os.environ["BLOQUES_DIR"]) / "documentos" / f"{id_ub}.json").exists())


if __name__ == "__main__":
    unittest.main()
