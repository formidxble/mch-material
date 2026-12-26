"""Pruebas con documentos inventados y un banco temporal: no tocan el banco real.
   python3 -m unittest discover -s bloques/pruebas"""
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ["BLOQUES_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from docx import Document  # noqa: E402
from nucleo import banco  # noqa: E402
from nucleo.armar import Armador  # noqa: E402
from nucleo.clasificar import huella  # noqa: E402
from nucleo.docx_lectura import abrir  # noqa: E402
from nucleo.procesar import piezas  # noqa: E402
from nucleo.segmentar import alternativas, separar  # noqa: E402

PRUEBA = ["Prueba de Matemática", "Nombre: ________ Curso: ____",
          "1. ¿Cuánto es 25 + 17 en total?", "a) 32", "b) 42", "c) 43", "d) 52",
          "2. ¿Cuál de estos números es mayor que 1.500?", "a) 1.050", "b) 1.499", "c) 1.501", "d) 1.005",
          "3. Explica con tus palabras cómo restas 100 - 37."]


def guardar(nombre, lineas):
    d = Document()
    for li in lineas:
        d.add_paragraph(li)
    c = banco.RAIZ / "originales"
    c.mkdir(parents=True, exist_ok=True)
    d.save(c / f"{nombre}.docx")
    return str(c / f"{nombre}.docx")


def armado(doc_id, trozos, **k):
    a = Armador()
    a.poner(doc_id, trozos, **k)
    return [p.text for p in Document(io.BytesIO(a.guardar())).paragraphs if p.text.strip()]


class Pruebas(unittest.TestCase):
    def test_separa_tres_preguntas(self):
        _, els = abrir(guardar("T-1", PRUEBA))
        _, bs, _ = separar(els)
        bs = [b for b in bs if b.clase in ("item", "actividad")]
        self.assertEqual([b.numero for b in bs], [1, 2, 3])
        self.assertEqual([a[0] for a in alternativas(bs[1].texto)], list("ABCD"))
        t = armado("T-1", piezas(bs[1]), numero=7)
        self.assertEqual(t[0], "7. ¿Cuál de estos números es mayor que 1.500?")
        self.assertEqual(len(t), 5)

    def test_quita_romano_antiguo(self):
        guardar("T-2", ["II.- Lee y responde.", "Texto."])
        self.assertEqual(armado("T-2", [{"desde": 0, "hasta": 1}], numero=6)[0], "6. Lee y responde.")

    def test_conserva_afirmaciones_romanas(self):
        guardar("T-3", ["I. Es par.", "II. Es primo."])
        self.assertIn("I. Es par.", armado("T-3", [{"desde": 0, "hasta": 1}], numero=2)[0])

    def test_texto_compartido(self):
        guardar("T-4", ["10. A partir de la tabla responde.", "Dato"])
        self.assertEqual(armado("T-4", [{"desde": 0, "hasta": 1}])[0], "A partir de la tabla responde.")
        guardar("T-5", ["1. Corta el papel.", "2. Pega el papel."])
        self.assertEqual(armado("T-5", [{"desde": 0, "hasta": 1}])[0], "1. Corta el papel.")

    def test_repetidas(self):
        t = "3. ¿Cuál es el resultado de sumar veinticinco y diecisiete en total? a) 32 b) 42 c) 43"
        al = [("A", "32"), ("B", "42"), ("C", "43")]
        self.assertEqual(huella(t, [b"x"], al), huella("9" + t[1:], [b"y"], al))
        self.assertNotEqual(huella("¿Qué fracción es?", [b"x"]), huella("¿Qué fracción es?", [b"y"]))


    def test_pauta_en_dos_columnas(self):
        from nucleo.procesar import claves_pauta
        self.assertEqual(claves_pauta("1 D 1 NÚMEROS 4 C 1 AZAR\n2 C 1 NÚMEROS 5 A 1 AZAR\n3 B 1 NÚMEROS"), dict(zip("12345", "DCBCA")))
        self.assertEqual(claves_pauta("Del 5 a 8 de mayo hay 3 a 4 cosas"), {})

    def test_sugeridor_oa_media_y_electivos(self):
        from nucleo.clasificar import SugeridorOA
        for curso, asig in [
            ("3° Medio", "Matemática"),
            ("4° Medio", "Matemática"),
            ("3° Medio", "Lengua y Literatura"),
            ("4° Medio", "Lengua y Literatura"),
            ("3° Medio", "Historia, Geografía y Ciencias Sociales"),
            ("1° Medio", "Biología"),
            ("Electivos", "Geometría 3D"),
        ]:
            sug = SugeridorOA(curso, asig)
            self.assertGreater(len(sug.oa), 0, f"Catálogo vacío para {curso} · {asig}")


if __name__ == "__main__":
    unittest.main()
