"""Pruebas unitarias para evaluaciones/panel.py (solo carpetas temporales)."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "evaluaciones"))
import panel  # noqa: E402


def _extraer_js(html: str) -> str:
    bloques = re.findall(r"<script(?:\s[^>]*)?>(.*?)</script>", html, re.S)
    # El último <script> es la lógica de la interfaz; el primero es application/json.
    return bloques[-1] if bloques else ""


class PanelEvaluacionesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="panel-eval-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_consolidacion_casos_especiales_y_orden(self):
        simce_raw = {
            "fuente": "Test",
            "anio": 2025,
            "resultados": [
                {
                    "curso": "8° Básico",
                    "asignatura": "Historia",
                    "anio": 2025,
                    "puntaje": 243,
                    "nacional": 250,
                    "gse": 248,
                    "dependencia": 237,
                    "niveles": None,
                    "historia": [
                        {"anio": 2019, "puntaje": 226, "nacional": 250},
                        {"anio": 2025, "puntaje": 243, "nacional": 250},
                    ],
                    "ejes": [{"eje": "Historia", "valor": 4, "historia": [{"anio": 2025, "valor": 4}]}],
                },
                {
                    "curso": "2° Medio",
                    "asignatura": "Matemática",
                    "anio": 2025,
                    "puntaje": 248,
                    "nacional": 263,
                    "gse": 267,
                    "niveles": {"insuficiente": 56.5, "elemental": 33.3, "adecuado": 10.1},
                    "historia": [
                        {"anio": 2022, "puntaje": 231, "nacional": 252, "no_representativo": True},
                        {"anio": 2023, "puntaje": None, "nacional": None, "adecuado": 7.4},
                        {"anio": 2025, "puntaje": 248, "nacional": 263, "adecuado": 10.1},
                    ],
                    "ejes": [],
                },
            ],
        }
        dia_raw = [
            # Intencionalmente desordenado (8B antes que 1B) y con campo extra simulando PII
            {
                "curso": "8° Básico",
                "letra": "B",
                "asignatura": "Matemática",
                "periodo": "cierre",
                "anio": 2026,
                "estudiantes": 10,
                "niveles": {"_dudoso": {"I": 99.0}},
                "avanza": 20.0,
                "ejes": [{"eje": "Números", "logro": 30.0}],
                "oa": [{"oa": "OA 1", "logro": 30.0, "preguntas": 2}],
                "preguntas": [{"n": "1", "oa": ["OA 1"], "eje": "Números", "indicador": "Item", "clave": "A", "logro": 30.0, "parcial": None}],
                "nombre_estudiante": "NO DEBE APARECER",
                "rut": "12.345.678-9",
            },
            {
                "curso": "8° Básico",
                "letra": "A",
                "asignatura": "Matemática",
                "periodo": "cierre",
                "anio": 2026,
                "estudiantes": 30,
                "niveles": {"I": 50.0, "II": 30.0, "III": 20.0},
                "avanza": 40.0,
                "ejes": [{"eje": "Números", "logro": 60.0}],
                "oa": [{"oa": "OA 1", "logro": 60.0, "preguntas": 2}],
                "preguntas": [{"n": "1", "oa": ["OA 1"], "eje": "Números", "indicador": "Item", "clave": "A", "logro": 60.0, "parcial": 5.0}],
            },
            {
                "curso": "1° Básico",
                "letra": "A",
                "asignatura": "Lenguaje y Comunicación",
                "periodo": "cierre",
                "anio": 2026,
                "estudiantes": 12,
                "niveles": None,
                "avanza": None,
                "ejes": [{"eje": "Localizar", "logro": 80.0}],
                "oa": [{"oa": "OA 1", "logro": 80.0, "preguntas": 2}],
                "preguntas": [{"n": "1", "oa": ["OA 1"], "eje": "Localizar", "indicador": "Item", "clave": "B", "logro": 80.0, "parcial": None}],
            },
        ]

        # Banco privado temporal con decisiones.json["bloques"]
        priv = self.tmp / "priv"
        (priv / "documentos").mkdir(parents=True)
        (priv / "documentos" / "DOC1.json").write_text(
            json.dumps(
                {
                    "id": "DOC1",
                    "curso": "8° Básico",
                    "asignatura": "Matemática",
                    "bloques": [
                        {"id": "DOC1-1", "clase": "item", "referentes": [{"marco": "OA", "codigo": "OA 1", "origen": "sugerido"}], "estado": "propuesto"},
                        {"id": "DOC1-2", "clase": "item", "referentes": [{"marco": "OA", "codigo": "OA 1", "origen": "ia"}], "estado": "propuesto"},
                        {"id": "DOC1-3", "clase": "item", "igual_a": "DOC1-2", "referentes": [{"marco": "OA", "codigo": "OA 1", "origen": "validado"}]},
                    ],
                }
            ),
            encoding="utf-8",
        )
        (priv / "decisiones.json").write_text(
            json.dumps(
                {
                    "bloques": {
                        "DOC1-1": {"referentes": [{"marco": "OA", "codigo": "OA 1", "origen": "validado"}], "estado": "aprobado"}
                    }
                }
            ),
            encoding="utf-8",
        )

        datos = panel.construir_datos(None, None, REPO, priv, simce_raw=simce_raw, dia_raw=dia_raw)

        # Orden curricular estricto: 1°B A, 8°B A, 8°B B (nunca ranking por logro)
        ids = [(d["curso"], d["letra"]) for d in datos["dia"]]
        self.assertEqual(ids, [("1° Básico", "A"), ("8° Básico", "A"), ("8° Básico", "B")])

        # Niveles dudosos filtrados a None y claves PII descartadas
        self.assertIsNone(datos["dia"][2]["niveles"])
        self.assertNotIn("NO DEBE APARECER", json.dumps(datos))
        self.assertNotIn("12.345.678-9", json.dumps(datos))

        # Promedio ponderado por estudiantes en 8°B Matemática OA 1: (60*30 + 30*10) / 40 = 52.5
        oa8 = [p for p in datos["prioridades"] if p["curso"] == "8° Básico" and p["oa"] == "OA 1"][0]
        self.assertEqual(oa8["logro"], 52.5)
        self.assertTrue(oa8["desc"])  # Enriquecido desde oa_por_unidad_mineduc.csv
        self.assertEqual(oa8["bloques_n"], 2)  # DOC1-1 promovido por decisiones.json["bloques"] + DOC1-2 (DOC1-3 es igual_a)
        self.assertTrue(oa8["tiene_estandar"])  # Enriquecido desde cruce_oa_estandares.csv (con BOM)

        # Matriz niveles mantiene null en 2°M 2023 y no_representativo en 2022
        sim2m = [s for s in datos["simce"] if s["curso"] == "2° Medio"][0]
        self.assertIsNone(sim2m["historia"][1]["puntaje"])
        self.assertTrue(sim2m["historia"][0]["no_representativo"])

        # Matriz 8°B Mat tiene avanza ponderado: (40*30 + 20*10)/40 = 35.0
        m8 = [m for m in datos["matriz_niveles"] if m["curso"] == "8° Básico"][0]
        self.assertEqual(m8["avanza_ponderado"], 35.0)
        self.assertEqual(m8["niveles_ponderados"], {"I": 50.0, "II": 30.0, "III": 20.0})

    def test_seguridad_json_y_bloqueo_repo(self):
        peligroso = {"texto": "</script><script>alert(1)</script><!--x-->\u2028\u2029"}
        s = panel.serializar_json_seguro(peligroso)
        self.assertNotIn("</script>", s)
        self.assertNotIn("<!--", s)
        self.assertEqual(json.loads(s), peligroso)

        datos = panel.datos_demo()
        with self.assertRaises(ValueError):
            panel.generar_html(datos, panel.PLANTILLA_COMPLETA, REPO / "evaluaciones" / "panel-prohibido.html")

    def test_generacion_plantillas_y_sintaxis_js(self):
        datos = panel.datos_demo()
        sal_full = self.tmp / "full.html"
        sal_t3 = self.tmp / "t3.html"
        panel.generar_html(datos, panel.PLANTILLA_COMPLETA, sal_full)
        panel.generar_html(panel.datos_compactos_t3(datos), panel.PLANTILLA_T3, sal_t3)

        for ruta in (sal_full, sal_t3):
            html = ruta.read_text(encoding="utf-8")
            self.assertNotIn(panel.MARCADOR_DATOS, html)
            js_file = self.tmp / (ruta.stem + ".js")
            js_file.write_text(_extraer_js(html), encoding="utf-8")
            res = subprocess.run(["node", "--check", str(js_file)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, msg=f"Error JS en {ruta.name}: {res.stderr}")

    def test_datos_publicos_sin_claves_ni_pii(self):
        datos = panel.datos_demo()
        pub = panel.datos_publicos(datos)
        self.assertTrue(pub["meta"]["publico"])
        for inf in pub["dia"]:
            for p in inf["preguntas"]:
                self.assertNotIn("clave", p)
            for o in inf["oa"]:
                for k in ("desc", "unidades", "estandares", "materiales"):
                    self.assertNotIn(k, o)

        con_rut = json.loads(json.dumps(datos))
        con_rut["dia"][0]["preguntas"][0]["indicador"] = "Caso 12.345.678-9"
        with self.assertRaises(ValueError):
            panel.datos_publicos(con_rut)

        con_correo = json.loads(json.dumps(datos))
        con_correo["dia"][0]["preguntas"][0]["indicador"] = "Contacto docente@colegio.cl"
        with self.assertRaises(ValueError):
            panel.datos_publicos(con_correo)

        json_path, html_path = panel.publicar_web(datos, self.tmp / "repo-pub")
        self.assertTrue(json_path.exists())
        self.assertTrue(html_path.exists())
        html = html_path.read_text(encoding="utf-8")
        self.assertIn("../data/evaluacion-dia-simce.json", html)
        self.assertNotIn(panel.MARCADOR_DATOS, html)
        js_file = self.tmp / "pub.js"
        js_file.write_text(_extraer_js(html), encoding="utf-8")
        res = subprocess.run(["node", "--check", str(js_file)], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, msg=f"Error JS en public index.html: {res.stderr}")


if __name__ == "__main__":
    unittest.main()
