"""Pruebas HTTP de extremo a extremo para app-ordenar-material/revisor/app.py (directorios temporales)."""
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="prep-app-"))
os.environ["FLUJO_DIR"] = str(TMP / "casa")
os.environ["BLOQUES_DIR"] = str(TMP / "banco")
DRIVE = TMP / "Banco Material"
DRIVE.mkdir()
(TMP / "casa").mkdir()
(TMP / "casa/config.json").write_text(json.dumps({"drive": str(DRIVE)}), "utf-8")

APP_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP_DIR))
from docx import Document  # noqa: E402

from revisor import app as prep_app  # noqa: E402


def crear_docx(ruta: Path, titulo: str, preguntas: int = 3, extra: str = "", desplazamiento: int = 0) -> Path:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    d = Document()
    d.add_paragraph(titulo)
    if extra:
        d.add_paragraph(extra)
    for i in range(1, preguntas + 1):
        a = i + 5 + desplazamiento
        b = i + 10 + desplazamiento
        d.add_paragraph(f"{i}. ¿Cuál es el resultado de {a} + {b}?")
        for k, letra in enumerate("ABCD"):
            d.add_paragraph(f"{letra}) {a + b + k}")
    d.save(ruta)
    return ruta


class PrepAppTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv, cls.motor = prep_app.crear_servidor(puerto=0, iniciar_vigilante=False)
        cls.puerto = cls.srv.server_address[1]
        cls.base_url = f"http://127.0.0.1:{cls.puerto}"
        cls.hilo = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.hilo.start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.motor.cerrar()

    def _req(self, metodo: str, ruta: str, data=None, headers=None):
        h = dict(headers or {})
        body = None
        if isinstance(data, (dict, list)):
            body = json.dumps(data).encode("utf-8")
            h.setdefault("Content-Type", "application/json")
        elif isinstance(data, (bytes, bytearray)):
            body = bytes(data)
        req = urllib.request.Request(self.base_url + ruta, data=body, headers=h, method=metodo)
        with urllib.request.urlopen(req, timeout=10) as r:
            ct = r.headers.get("Content-Type", "")
            raw = r.read()
            return r.status, (json.loads(raw.decode("utf-8")) if "json" in ct else raw.decode("utf-8"))

    def _esperar_job(self, jid: str) -> dict:
        for _ in range(80):
            _, job = self._req("GET", f"/api/trabajo/{jid}")
            if job["estado"] in ("listo", "error"):
                return job
            time.sleep(0.05)
        self.fail(f"Trabajo {jid} no terminó a tiempo")

    def test_1_seguridad_y_basicos(self):
        # Origin ajeno -> 403
        req = urllib.request.Request(self.base_url + "/api/estado", headers={"Origin": "https://malicioso.example"})
        with self.assertRaises(urllib.error.HTTPError) as cm:
            urllib.request.urlopen(req, timeout=5)
        self.assertEqual(cm.exception.code, 403)

        # Host ajeno -> 403
        req_host = urllib.request.Request(self.base_url + "/api/ping", headers={"Host": "evil.example"})
        with self.assertRaises(urllib.error.HTTPError) as cm2:
            urllib.request.urlopen(req_host, timeout=5)
        self.assertEqual(cm2.exception.code, 403)

        code, html = self._req("GET", "/")
        self.assertEqual(code, 200)
        self.assertIn("Preparador de Material", html)

        _, ping = self._req("GET", "/api/ping")
        self.assertEqual(ping["app"], "preparador-flujo")

        _, est = self._req("GET", "/api/estado")
        self.assertTrue(est["drive"]["disponible"])
        self.assertIn("unidades", est["estado"]["catalogo"])
        self.assertIn("tipos", est["estado"]["catalogo"])

    def test_2_subida_streaming_actividades_y_vista(self):
        src = crear_docx(TMP / "src" / "Evaluación Álgebra.docx", "Guía de ejercicios", preguntas=3)
        _, lote = self._req("POST", "/api/lote/nuevo")
        lid = lote["lote_id"]
        rel = "4° Básico/Matemática/Evaluación Álgebra.docx"
        _, sub = self._req(
            "POST",
            f"/api/lote/{lid}/archivo",
            data=src.read_bytes(),
            headers={
                "X-Filename": urllib.parse.quote(src.name),
                "X-Relpath": urllib.parse.quote(rel),
            },
        )
        self.assertTrue(sub["ok"])
        _, job_ini = self._req("POST", f"/api/lote/{lid}/ejecutar")
        job = self._esperar_job(job_ini["id"])
        self.assertEqual(job["estado"], "listo", job)
        self.assertTrue(job["sincronizado"])
        r = job["resultados"][0]
        self.assertEqual((r["paso"], r["curso"], r["asignatura"], r["bloques"]), ("ia_clasifica", "4° Básico", "Matemática", 3))
        self.assertTrue((DRIVE / "Importación/_sistema/estado.json").exists())

        _, acts = self._req("GET", f"/api/archivo/{r['id']}/actividades")
        self.assertEqual(len(acts["actividades"]), 3)
        bloque_id = acts["actividades"][0]["id"]
        _, vis = self._req("GET", f"/api/archivo/{r['id']}/vista?bloque={urllib.parse.quote(bloque_id)}")
        self.assertIn("5", vis["html"])

        # Lote IA: pedir, soltar, pedir y entregar
        _, ped = self._req("POST", "/api/ia/pedir", {"tarea": "clasificar", "modelo": "test-a"})
        self.assertTrue(ped["lote"])
        self._req("POST", "/api/ia/soltar", {"lote": ped["lote"]})
        _, ped2 = self._req("POST", "/api/ia/pedir", {"tarea": "clasificar", "modelo": "test-a"})
        self.assertTrue(ped2["lote"])
        resp = "\n".join(f"{i};OA 3;resolver problemas;1;A;" for i in range(1, 4))
        _, ent = self._req("POST", "/api/ia/entregar", {"lote": ped2["lote"], "respuesta": resp})
        self.assertEqual(ent["aceptadas"], 3)

    def test_3_rutas_carpeta_y_acciones_archivo(self):
        carpeta = TMP / "carpeta_drop" / "5° Básico" / "Matemática"
        crear_docx(carpeta / "Taller Números.docx", "Taller", preguntas=2, desplazamiento=0)
        sin_curso = crear_docx(TMP / "sueltos" / "ficha suelta.docx", "Lee y responde", preguntas=2, desplazamiento=30)
        con_rut = crear_docx(TMP / "sueltos" / "planilla.docx", "Evaluación 5° Básico Matemática", extra="RUT 12.345.678-9", desplazamiento=60)

        _, job_ini = self._req("POST", "/api/ingresar/rutas", {"rutas": [str(TMP / "carpeta_drop"), str(sin_curso), str(con_rut)]})
        job = self._esperar_job(job_ini["id"])
        self.assertEqual(job["estado"], "listo", job)
        por_nombre = {x["nombre"]: x for x in job["resultados"]}
        self.assertEqual((por_nombre["Taller Números.docx"]["curso"], por_nombre["Taller Números.docx"]["asignatura"]),
                         ("5° Básico", "Matemática"))
        self.assertTrue(por_nombre["ficha suelta.docx"]["pide_ubicar"])
        self.assertTrue(por_nombre["planilla.docx"]["solo_local"])

        # Ubicar ficha suelta
        _, acc_ub = self._req("POST", "/api/archivo/accion", {
            "tipo": "archivo", "archivo": por_nombre["ficha suelta.docx"]["id"],
            "accion": "ubicar", "curso": "5° Básico", "asignatura": "Matemática", "unidad": "Unidad 1",
        })
        self.assertTrue(acc_ub["ok"])
        self.assertEqual(acc_ub["archivo"]["paso"], "ia_clasifica")

        # Descartar cuarentena local
        _, acc_des = self._req("POST", "/api/archivo/accion", {
            "tipo": "archivo", "archivo": por_nombre["planilla.docx"]["id"], "accion": "descartar",
        })
        self.assertTrue(acc_des["ok"])
        self.assertEqual(acc_des["archivo"]["estado"], "descartado")
        self.assertNotIn("planilla.docx", [x.name for x in DRIVE.rglob("*") if x.is_file()])

    def test_4_workflow_categorias_auditar_y_aprobar_doc(self):
        src = crear_docx(
            TMP / "src" / "Ensayo SIMCE Matemática 4° Básico.docx",
            "Ensayo SIMCE Matemática 4° Básico",
            preguntas=6,
            desplazamiento=120,
        )
        doc = Document(src)
        doc.add_paragraph("Pauta de corrección del docente: 1-A, 2-A, 3-A, 4-A, 5-A, 6-A.")
        doc.save(src)
        _, lote = self._req("POST", "/api/lote/nuevo")
        lid = lote["lote_id"]
        self._req(
            "POST",
            f"/api/lote/{lid}/archivo",
            data=src.read_bytes(),
            headers={
                "X-Filename": urllib.parse.quote(src.name),
                "X-Relpath": urllib.parse.quote("4° Básico/Matemática/" + src.name),
            },
        )
        _, job_ini = self._req("POST", f"/api/lote/{lid}/ejecutar")
        job = self._esperar_job(job_ini["id"])
        self.assertEqual(job["estado"], "listo", job)
        arch_id = job["resultados"][0]["id"]

        _, est = self._req("GET", "/api/estado")
        self.assertIn("categorias", est["estado"]["catalogo"])
        self.assertIn("auditar", est["pendientes_ia"])
        fila = next(a for a in est["estado"]["archivos"] if a["id"] == arch_id)
        self.assertEqual(fila["categoria"], "ensayo_simce")
        self.assertTrue(any(h["regla"] == "pauta_incrustada" for h in fila["calidad"]["hallazgos_locales"]))

        # Clasificar (grupo más grande: 6 ítems 4° Básico Matemática SIMCE)
        _, ped_c = self._req("POST", "/api/ia/pedir", {"tarea": "clasificar", "modelo": "chico"})
        self.assertIn("Estándares SIMCE", ped_c["texto"])
        resp_c = "\n".join(f"{i};OA 3;resolver problemas;2;A;" for i in range(1, 7))
        _, ent_c = self._req("POST", "/api/ia/entregar", {"lote": ped_c["lote"], "respuesta": resp_c})
        self.assertEqual(ent_c["aceptadas"], 6)

        # Revisar (modelo distinto, modo psicométrico activo)
        _, ped_r = self._req("POST", "/api/ia/pedir", {"tarea": "revisar", "modelo": "mediano"})
        self.assertIn("Modo psicométrico activo", ped_r["texto"])
        resp_r = "\n".join(f"{i};A;" for i in range(1, 7))
        _, ent_r = self._req("POST", "/api/ia/entregar", {"lote": ped_r["lote"], "respuesta": resp_r})
        self.assertEqual(ent_r["aceptadas"], 6)

        # Auditar (documento completo)
        _, est_aud = self._req("GET", "/api/estado")
        self.assertGreaterEqual(est_aud["pendientes_ia"]["auditar"], 1)
        _, ped_a = self._req("POST", "/api/ia/pedir", {"tarea": "auditar", "modelo": "mediano"})
        self.assertIn("Ensayo SIMCE", ped_a["texto"])
        _, ent_a = self._req("POST", "/api/ia/entregar", {"lote": ped_a["lote"], "respuesta": "1;apto;;"})
        self.assertEqual(ent_a["aceptadas"], 1)

        # Compuerta de calidad retiene en persona con revisar_doc=True por pauta_incrustada crítica
        _, est2 = self._req("GET", "/api/estado")
        fila2 = next(a for a in est2["estado"]["archivos"] if a["id"] == arch_id)
        self.assertEqual(fila2["paso"], "persona")
        self.assertTrue(fila2["revisar_doc"])

        # Aprobar documento vía API local
        _, acc_ap = self._req("POST", "/api/archivo/accion", {
            "tipo": "archivo", "archivo": arch_id, "accion": "aprobar_doc",
        })
        self.assertTrue(acc_ap["ok"])
        self.assertFalse(acc_ap["archivo"]["revisar_doc"])


if __name__ == "__main__":
    unittest.main()
