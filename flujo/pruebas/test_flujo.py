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

from motor import base, catalogo, ia, pasos, sincronizar  # noqa: E402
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


if __name__ == "__main__":
    unittest.main()
