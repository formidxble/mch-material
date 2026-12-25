"""PDF inventados (se vuelven a crear con pruebas/datos/generar.py) y un banco temporal: no tocan el banco real.
   python3 -m unittest discover -s bloques/pruebas"""
import io
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

os.environ["BLOQUES_DIR"] = tempfile.mkdtemp()
AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))
from docx import Document  # noqa: E402
from nucleo import banco, pdf  # noqa: E402
from nucleo.armar import armar_guia  # noqa: E402
from nucleo.procesar import separar_lista  # noqa: E402
from nucleo.segmentar import alternativas  # noqa: E402
from nucleo.servidor import material  # noqa: E402
from nucleo.vista import ver  # noqa: E402

DOS = AQUI / "datos" / "dos_columnas.pdf"
CRUZA = AQUI / "datos" / "cruza_pagina.pdf"


def separar(ruta):
    d = pdf.PDF(ruta)
    _, bs, _ = d.separar()
    return d, bs, [b for b in bs if b.clase == "item"]


def nuevo(doc_id, ruta):
    """Un material que todavía no está en el catálogo."""
    return {"material_id": f"MAT-{doc_id}", "_ruta": str(ruta), "curso": "4° Básico", "asignatura": "Matemática", "tipo_recurso": "Evaluación"}


def de(doc_id):
    return [b for b in banco.bloques() if b["doc"] == doc_id]


class Separar(unittest.TestCase):
    def test_orden_con_dos_columnas_y_luego_una(self):
        d, bs, its = separar(DOS)
        self.assertEqual([b.numero for b in its], [1, 2, 3, 4, 5, 6, 7])
        self.assertTrue(d.pags[0].medianil)
        self.assertIsNone(d.pags[1].medianil)
        for b in its:
            self.assertEqual([a[0] for a in alternativas(b.texto)], list("ABCD"), b.numero)
        todo = " ".join(b.texto for b in bs)
        self.assertNotIn("Colegio Inventado", todo)      # encabezado repetido
        self.assertNotIn("Página", todo)

    def test_texto_compartido(self):
        _, bs, its = separar(DOS)
        texto = next(i for i, b in enumerate(bs) if b.clase == "estimulo")
        self.assertIn("zorro inventado", bs[texto].texto)
        self.assertEqual([b.estimulos for b in its[:3]], [[texto], [texto], []])

    def test_recortes(self):
        d, _, its = separar(DOS)
        cajas = [d.piezas(b) for b in its]
        self.assertTrue(all(len(c) == 1 for c in cajas))
        x0, y0, x1, y1 = cajas[2][0]["caja"]      # la 3 tiene una figura y está en la columna derecha
        self.assertGreater(x0, 290)
        self.assertGreater(y1 - y0, 180)
        self.assertEqual(its[2].unidades[0].extra["pos"], f"p1.{round(its[2].unidades[0].extra['lineas'][0][1])}d")
        for i, a in enumerate(cajas):      # ninguno invade a otro
            for b in cajas[i + 1:]:
                p, q = a[0], b[0]
                if p["pag"] == q["pag"]:
                    ancho = min(p["caja"][2], q["caja"][2]) - max(p["caja"][0], q["caja"][0])
                    alto = min(p["caja"][3], q["caja"][3]) - max(p["caja"][1], q["caja"][1])
                    self.assertFalse(ancho > 2 and alto > 2, (p, q))

    def test_pregunta_que_cruza_de_pagina(self):
        d, _, its = separar(CRUZA)
        self.assertEqual([b.numero for b in its], [1, 2, 3, 4])
        self.assertEqual([z["pag"] for z in d.piezas(its[2])], [1, 2])
        self.assertEqual([a[0] for a in alternativas(its[2].texto)], list("ABCD"))


class Banco(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = separar_lista([nuevo("P-1", DOS), nuevo("P-2", CRUZA)])
        assert r["ok"] == 2 and not r["malos"], r

    def test_documento(self):
        d = banco.documento("P-1")
        self.assertEqual(d["formato_origen"], "pdf")
        self.assertEqual(d["nombre"], "dos_columnas.pdf")
        self.assertTrue((banco.RAIZ / "originales" / "P-1.pdf").exists())
        self.assertTrue(banco.congelado("P-1"))
        self.assertIn("pag", d["bloques"][1]["piezas"][0])

    def test_guia_y_vista(self):
        bs = de("P-1")
        tres = [next(b for b in bs if b["numero"] == n) for n in (2, 3)]
        g, _, r = armar_guia([b["id"] for b in tres], "Guía de prueba")
        doc = Document(io.BytesIO(g))
        textos = [p.text for p in doc.paragraphs]
        self.assertEqual(r["preguntas"], 2)
        self.assertIn("1.", textos)      # el número nuevo va como texto antes del recorte
        self.assertIn("2.", textos)
        self.assertTrue(any(t.startswith("Usa la siguiente información") for t in textos))
        self.assertEqual(len(doc.inline_shapes), 3)      # el texto compartido y las dos preguntas
        ancho = doc.sections[0].page_width - doc.sections[0].left_margin - doc.sections[0].right_margin
        self.assertTrue(all(s.width <= ancho for s in doc.inline_shapes))
        html = ver(tres[0])
        self.assertIn('class="u" data-pos="p1.', html)
        self.assertGreater(html.count('class="u"'), 3)

    def test_dividir_y_unir(self):
        antes = len(de("P-2"))
        corte = next(b for b in de("P-2") if b["numero"] == 1)["cortes"][1]
        banco.cortar("P-2", corte, "cortar")
        separar_lista([material("P-2")])      # como lo hace la página: el documento no está en el catálogo
        self.assertEqual(len(de("P-2")), antes + 1)
        banco.cortar("P-2", corte, "unir")
        separar_lista([material("P-2")])
        self.assertEqual(len(de("P-2")), antes)

    def test_word_con_ruta(self):
        ruta = Path(tempfile.mkdtemp()) / "nueva.docx"
        d = Document()
        for li in ("1. ¿Cuánto es 25 + 17 en total?", "a) 32", "b) 42", "c) 43"):
            d.add_paragraph(li)
        d.save(ruta)
        r = separar_lista([nuevo("P-3", ruta)])
        self.assertEqual((r["ok"], r["malos"]), (1, []))
        self.assertEqual([b["numero"] for b in de("P-3")], [1])


@unittest.skipUnless(sys.platform == "darwin" and shutil.which("swiftc"), "el OCR necesita macOS con swiftc")
class Escaneado(unittest.TestCase):
    def test_pdf_sin_texto(self):
        original = pdf.PDF(DOS)
        hojas = [original.pagina_imagen(n, 200)[0].convert("L").copy() for n in (1, 2)]
        ruta = Path(tempfile.mkdtemp()) / "escaneado.pdf"
        hojas[0].save(ruta, save_all=True, append_images=hojas[1:], resolution=200)
        d, _, its = separar(ruta)
        self.assertTrue(all(p.ocr for p in d.pags))
        self.assertEqual([b.numero for b in its], [1, 2, 3, 4, 5, 6, 7])
        self.assertIn("escaneado", d.alertas_de(its[0], d.piezas(its[0]), []))


if __name__ == "__main__":
    unittest.main()
