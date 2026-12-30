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


    def test_ficha_de_item(self):
        """Descripción (con la clave) y fundamentación no son preguntas; la pregunta queda limpia y unida a su texto."""
        def ficha(d, n, romano=True):
            d.add_paragraph("I. Descripción" if romano else "Descripción")
            t = d.add_table(rows=0, cols=4)
            for f in (["N°", str(n), "Nivel", "7º"], ["Eje", "Lectura", "", ""], ["Clave", "B", "Habilidad", "Localizar"], ["OA Relacionado", "OA 3", "", ""], ["Indicador", "Explican el texto", "", ""]):
                for c, v in zip(t.add_row().cells, f):
                    c.text = v
            d.add_paragraph("II. Ítem" if romano else "Ítem")
        d = Document()
        for li in ("Lee el siguiente texto y responde las preguntas 1 y 2.", "Había una vez un zorro que vivía en el cerro y bajaba cada noche al pueblo a buscar comida."):
            d.add_paragraph(li)
        ficha(d, 1)
        for li in ("1. ¿Dónde vivía el zorro?", "a) En el pueblo.", "b) En el cerro.", "c) En la playa.", "d) En el río.",
                   "III. Fundamentación", "a) INCORRECTA. Al pueblo sólo bajaba en busca de comida durante cada una de las noches del relato.",
                   "b) CORRECTA. Se dice de manera explícita en la primera línea.", "c) INCORRECTA. No se nombra.", "d) INCORRECTA. No se nombra."):
            d.add_paragraph(li)
        ficha(d, 2)
        for li in ("2. Según el texto, se puede afirmar que el zorro:", "I. Come.", "II. Baja del cerro.", "III. Vuela.", "a) Solo I", "b) I y II", "c) I y III", "d) I, II y III",
                   "III Fundamentación", "a) INCORRECTA. Está incompleta.", "b) CORRECTA. Las dos aparecen.", "c) INCORRECTA. No vuela.", "d) INCORRECTA. No vuela."):
            d.add_paragraph(li)
        ficha(d, 9, romano=False)
        for li in ("9. ¿Cuánto es 25 + 17?", "a) 32", "b) 42", "c) 43", "d) 52", "Fundamentación.", "Este tipo de ejercicios se trabaja en la guía 2.",
                   "Justificación de alternativas:", "a) No suma la reserva, por lo que obtiene un número menor al que corresponde en este caso.", "b) (Clave) Suma bien.", "c) Se equivoca en la unidad.", "d) Suma dos veces la reserva."):
            d.add_paragraph(li)
        r = banco.RAIZ / "originales/T-ficha.docx"
        r.parent.mkdir(parents=True, exist_ok=True)
        d.save(r)
        _, bs, _ = separar(abrir(str(r))[1])
        q = [b for b in bs if b.clase in ("item", "actividad")]
        self.assertEqual([b.numero for b in q], [1, 2, 9])
        for b in q:
            self.assertEqual([a[0] for a in alternativas(b.texto)], list("ABCD"))
            self.assertNotRegex(b.texto + b.instruccion, "(?i)correcta|clave|fundamentaci|ítem")
        self.assertIn("III. Vuela.", q[1].texto)
        self.assertEqual([[bs[e].texto[:8] for e in b.estimulos] for b in q], [["Lee el s"], ["Lee el s"], []])
        resto = [b for b in bs if b.clase == "contenido"]
        self.assertEqual(len(resto), 6)
        self.assertTrue(all("respondida" in b.alertas for b in resto))

    def test_justificacion_del_estudiante_no_se_separa(self):
        """«Justificación:» para que responda el estudiante sigue siendo parte de la pregunta."""
        _, bs, _ = separar(abrir(guardar("T-just", ["1. ¿Es 7 un número primo?", "a) Sí", "b) No", "c) A veces", "Justificación:", "________________", "2. ¿Cuánto es 3 + 4 en total?", "a) 6", "b) 7", "c) 8"]))[1])
        self.assertEqual([(b.clase, b.numero) for b in bs], [("item", 1), ("item", 2)])
        self.assertIn("Justificación", bs[0].texto)

    def test_partes_no_son_alternativas(self):
        from types import SimpleNamespace
        from nucleo.clasificar import formato
        ver = lambda t: formato(SimpleNamespace(texto=t, instruccion=""), alternativas(t))
        for esperado, t in [
            ("ejercicio", "1. Calcula el resultado de las siguientes divisiones.\na. 28 : 7 =\nb. 32 : 2 =\nc. 125 : 25 ="),
            ("ejercicio", "3. Identifica las coordenadas del punto.\na. A\nb. B\nc. C\nd. D\ne. E\nf. F\ng. G"),
            ("respuesta_abierta", "1. Consideremos una deuda de $8.000.\na) ¿Qué número la representa?\nb) ¿Cuánto falta si se abonan $5.000?\nc) ¿Cómo se elimina?"),
            ("respuesta_abierta", "2. Lucas hizo una encuesta. ¿Cuáles fueron las respuestas?\na) Completa la tabla.\nb) ¿Cuál es la moda?\nc) Compara los promedios."),
            ("verdadero_falso", "2. Responde V (Verdadero) o F (Falso).\na. ____ Es un cono.\nb. ____ Es un cubo.\nc. ____ Es un prisma."),
            ("pareados", "3. Match the objects with the rooms.\nA. Bed | 1. ____ Kitchen\nB. Fridge | 2. ____ Bathroom\nC. Shower | 3. ____ Bedroom"),
            ("completar", "2. Complete the sentences.\na. The cat ____ black.\nb. They ____ happy.\nc. I ____ tired."),
            ("respuesta_abierta", "5. Practica\n1. ¿Cuánto es 2 + 2?\na) 3\nb) 4\nc) 5\n2. ¿Cuánto es 3 + 3?\na) 5\nb) 6\nc) 7"),
        ]:
            self.assertEqual(ver(t), esperado, t)
        for t in [
            "1. ¿Cuánto es 25 + 17?\na) 32\nb) 42\nc) 43\nd) 52",
            "2. ¿Qué pregunta responde el párrafo?\nA) ¿Qué son los buses?\nB) ¿Quién los usa?\nC) ¿Cuánto cuestan?",
            "3. ¿Qué función cumple el fragmento?\nA) Define un oficio.\nB) Explica una causa.\nC) Compara dos ideas.",
            "4. Ordena los siguientes números de menor a mayor: 5, 3, 8\nA) 3 - 5 - 8\nB) 8 - 5 - 3\nC) 5 - 3 - 8",
            "5. ¿Cuál de las siguientes afirmaciones es verdadera?\nA) Todo cuadrado es un rombo.\nB) Todo rombo es un cuadrado.\nC) Ninguna.",
            "6. El Estado se propuso la tarea de unir a las distintas zonas mediante\nA) la marina.\nB) los trenes.\nC) los caminos.",
        ]:
            self.assertEqual(ver(t), "seleccion_multiple", t)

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
