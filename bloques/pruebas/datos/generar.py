"""Vuelve a crear los PDF inventados de las pruebas con Chrome sin ventana (no hace falta para correrlas)."""
import subprocess
import tempfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

ESTILO = """<meta charset="utf-8"><style>
@page { size: 216mm 279mm; margin: 0 }
body { margin: 0; font: 11pt/1.35 Arial, Helvetica, sans-serif }
.hoja { width: 216mm; height: 279mm; position: relative; overflow: hidden; break-after: page }
.cab, .pie { position: absolute; left: 18mm; right: 18mm; font-size: 8pt; color: #444 }
.cab { top: 9mm; border-bottom: 1px solid #000 } .pie { bottom: 8mm; text-align: right }
.cuerpo { position: absolute; top: 22mm; left: 18mm; right: 18mm; bottom: 20mm }
.col { position: absolute; top: 0; width: 84mm } .izq { left: 0 } .der { right: 0 }
p { margin: 0 0 6pt } .alt { margin: 0 0 3pt 14pt } .q { margin-bottom: 16pt }
</style>"""


def pregunta(n, enunciado, alts, extra=""):
    return f'<div class="q"><p>{n}. {enunciado}</p>{extra}' + "".join(f'<p class="alt">{x}) {t}</p>' for x, t in zip("ABCD", alts)) + "</div>"


def hoja(n, cuerpo):
    return f'<div class="hoja"><div class="cab">Colegio Inventado · Ensayo de práctica</div><div class="cuerpo">{cuerpo}</div><div class="pie">Página {n}</div></div>'


FIGURA = """<svg width="200" height="110" viewBox="0 0 200 110"><rect x="10" y="20" width="70" height="70" fill="#999" stroke="#000"/>
<circle cx="145" cy="55" r="40" fill="none" stroke="#000" stroke-width="3"/></svg>"""

DOS_COLUMNAS = hoja(1, '<div class="col izq">'
    '<p><b>Lee el texto y responde las preguntas 1 y 2.</b></p>'
    '<p>El zorro inventado salió temprano de su cueva a buscar moras. Caminó junto al río durante toda la mañana y volvió cuando '
    'el sol empezaba a bajar, con la canasta llena y las patas cansadas de tanto andar entre las piedras.</p>'
    + pregunta(1, "¿Qué fue a buscar el zorro cuando salió de su cueva?", ["Moras", "Nueces", "Agua", "Leña"])
    + pregunta(2, "¿Cuándo volvió el zorro a su casa ese día?", ["Al amanecer", "A mediodía", "Al atardecer", "A medianoche"])
    + '</div><div class="col der">'
    + pregunta(3, "Observa las figuras. ¿Cuál es la figura pintada de gris?", ["Cuadrado", "Círculo", "Triángulo", "Rombo"], FIGURA)
    + pregunta(4, "¿Cuánto es 25 más 17 en total?", ["32", "42", "43", "52"])
    + pregunta(5, "¿Cuál de estos números es mayor que 1500?", ["1050", "1499", "1501", "1005"])
    + '</div>') + hoja(2,
    pregunta(6, "Esta hoja va a una sola columna y el renglón es largo de lado a lado: ¿cuántos lados tiene un hexágono regular dibujado en el cuaderno?", ["Cuatro", "Cinco", "Seis", "Ocho"])
    + pregunta(7, "Una semana tiene siete días y cada día tiene veinticuatro horas. ¿Cuántas horas suman dos días completos de esa semana?", ["24", "36", "48", "72"]))

CRUZA = hoja(1, '<div style="position:absolute;top:0">' + pregunta(1, "¿Cuál es un número par?", ["3", "5", "8", "9"])
    + pregunta(2, "¿Cuál es un número impar?", ["2", "4", "6", "7"]) + '</div>'
    '<div style="position:absolute;bottom:0"><p>3. María ordena sus libros en repisas iguales y quiere saber cuántos caben en total si cada repisa tiene</p>'
    '<p>ocho libros y en la pieza hay cuatro repisas del mismo tamaño puestas en la pared.</p></div>') + hoja(2,
    "".join(f'<p class="alt">{x}) {t}</p>' for x, t in zip("ABCD", ["12 libros", "24 libros", "32 libros", "48 libros"]))
    + '<div style="height:24pt"></div>' + pregunta(4, "¿Cuánto es la mitad de 90?", ["30", "40", "45", "50"]))

if __name__ == "__main__":
    for nombre, cuerpo in (("dos_columnas", DOS_COLUMNAS), ("cruza_pagina", CRUZA)):
        with tempfile.TemporaryDirectory() as t:
            html = Path(t) / "p.html"
            html.write_text("<!doctype html>" + ESTILO + cuerpo, "utf-8")
            subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", f"--user-data-dir={t}/perfil",
                            f"--print-to-pdf={AQUI / nombre}.pdf", html.as_uri()], check=True, capture_output=True, timeout=120)
