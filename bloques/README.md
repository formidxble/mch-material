# Banco de bloques

Separa guías y pruebas en Word y PDF en **bloques** (una pregunta, una actividad o un texto compartido) y arma guías nuevas eligiendo bloques de distintos documentos.

Funciona en tu computador, sin internet y sin gastar tokens. La IA sólo se usa, si quieres, para proponer el OA donde las reglas no alcanzan.

## Uso diario

En macOS, instala las apps nativas en `~/Applications/` con `./scripts/instalar_apps_macos.sh` y abre **Banco de Bloques** desde Spotlight o el Dock (el doble clic sobre `.command` suele quedar bloqueado en macOS).

También puedes abrirlo desde Terminal:

```
npm run bloques
# o:
python3 bloques/bloques.py abrir
```

1. Filtra por curso, asignatura, OA, formato o estado.
2. Revisa cada actividad: corrige OA, clave o nivel; apruébala o descártala. Si quedó mal cortada, divídela o únela con la siguiente.
3. Agrégala a «Tu guía», ordena y descarga. Salen dos Word: la guía y su pauta.

Requisitos: Python 3.11 o posterior y `pip install python-docx lxml pypdfium2 pillow numpy`. Para leer PDF escaneados, además macOS con `swiftc` (`xcode-select --install`).

## Agregar otro curso o asignatura

```
python3 bloques/bloques.py separar --curso "5° Básico" --asignatura "Matemática"
python3 bloques/bloques.py resumen --curso "5° Básico" --asignatura "Matemática"
```

Volver a separar no borra tus decisiones: se guardan aparte.

Para proponer OA con IA (opcional):

```
python3 bloques/bloques.py dudas --curso "5° Básico" --asignatura "Matemática" > dudas.txt
python3 bloques/bloques.py aplicar respuestas.txt
```

`dudas.txt` lleva sólo el texto de lo no resuelto. La respuesta es una línea por actividad: `id;OA;habilidad;nivel;clave`. Lo que decidió una persona nunca se reemplaza.

También se puede armar sin abrir la página:

```
python3 bloques/bloques.py armar --titulo "Repaso OA 3" --oa "OA 3" --curso "4° Básico" --asignatura "Matemática" --cantidad 10
```

## Qué guarda cada bloque

| Campo | Contenido |
|---|---|
| `id` | documento y posición, por ejemplo `1C-0940-293`; no cambia |
| `clase` | `item`, `actividad`, `estimulo` (texto o imagen compartida), `contenido` (también la descripción y la fundamentación de una ficha de ítem, con la alerta `respondida`), `instruccion` |
| `formato` | selección múltiple, problema, completar, pareados, etc. Si a), b), c) son partes del ejercicio y no opciones para elegir, no es selección múltiple y `alternativas` queda vacío |
| `piezas` | qué partes del Word original se copian; en PDF, qué recortes de la hoja |
| `estimulos` | textos compartidos que necesita; se incluyen solos y una sola vez |
| `alternativas`, `clave`, `clave_origen`, `puntaje` | la clave indica de dónde salió |
| `habilidad`, `nivel` | nivel 1 básico, 2 medio, 3 desafiante |
| `referentes` | lista de `{marco, codigo, origen}` |
| `estado` | `propuesto`, `aprobado` o `descartado` |
| `alertas` | qué conviene mirar antes de usarlo |
| `igual_a` | si repite otra pregunta, cuál |

`origen` dice cuánto confiar: `validado` (persona), `declarado` (lo dice el documento), `ia`, `catalogo`, `sugerido` (por palabras: falla a menudo).

## PDF

En un PDF no se puede copiar texto editable con fidelidad: **un bloque es un recorte de la hoja** (imagen) más su texto, que sirve para buscar y clasificar. El documento queda con `"formato_origen": "pdf"` y su copia en `originales/<id>.pdf`.

- Lee a una o dos columnas, aunque cambie de una hoja a otra, y quita encabezados y pies repetidos.
- `piezas` es una lista de `{"pag": 3, "caja": [x0, y0, x1, y1]}` en puntos PDF, con origen arriba a la izquierda. Una pregunta que sigue en otra columna u hoja tiene varias.
- El `id` es `<documento>-p<hoja>.<altura>` (con `d` si está en la mitad derecha): no cambia si mejoran las reglas.
- En la guía va el número nuevo como texto y debajo el recorte. El número antiguo se pinta de blanco sólo si se ubicó con seguridad; si no, se ve.
- Dividir y unir funcionan igual que en Word (el corte es por renglón).
- Las tablas de respuestas (`1 B`, `2 C`…, también en varias columnas) se leen como claves. Las hojas de respuestas en blanco se ignoran.
- PDF escaneado: se lee con el OCR de macOS (`nucleo/ocr.swift`), en el computador. Se compila una vez en `~/Library/Caches/mch-ocr/`; la primera vez puede tardar varios minutos. Sin `swiftc` queda la alerta `escaneado` y no hay texto.

Un material que aún no está en el catálogo se separa indicando su archivo (sirve igual para Word):

```python
from nucleo.procesar import separar_lista
separar_lista([{"material_id": "MAT-X1", "_ruta": "/ruta/ensayo.pdf", "curso": "4° Básico", "asignatura": "Matemática"}])
```

Alertas propias: `escaneado` (el texto viene del OCR y puede traer errores), `columnas_dudosas`, `sin_recorte`, `varias_preguntas`, `respondida`, `muy_largo`.

## SIMCE y PAES

Un mismo bloque admite varios `referentes`. Una pregunta puede tener su OA y, además, una marca `SIMCE` o `PAES`, sin rehacer nada. Las pruebas, ejes y habilidades PAES de `marcos/paes.json` vienen de los temarios DEMRE, Admisión 2026.

Para tratarla como pregunta de ensayo conviene exigir: `item` de selección múltiple, clave, habilidad y estado `aprobado`.

## Dónde está cada cosa

- `bloques/`: el programa.
- `../mch-bloques-privado/`: copias de los originales, preguntas, claves, decisiones y guías. **Queda fuera del repositorio porque éste es público.** `decisiones.json` es lo único que no se puede regenerar: respáldalo.

## Límites conocidos

- Lee `.docx` y `.pdf`. Los `.doc` y Excel se cuentan, pero no se separan.
- En PDF, revisa antes de usar:
  - Un texto o dibujo que sirve a varias preguntas sólo se reconoce si lo anuncian («Lee… y responde las preguntas 5 a 8»). Sin aviso, queda pegado a la pregunta anterior.
  - Si las hojas vienen desordenadas en el archivo, los textos compartidos quedan mal asociados.
  - En cuadernillos con renglones para escribir, el último puede quedar en el recorte siguiente.
  - Un recorte puede arrastrar una esquina de recuadro, un adorno o el borde de un afiche vecino.
  - Escaneados: el OCR se salta números y símbolos sueltos; las fórmulas quedan mal escritas en el texto (en el recorte se ven bien).
  - Los libros de actividades sin preguntas numeradas no se han probado.
- El texto de un PDF no conserva fracciones ni exponentes: para leer la pregunta, mira el recorte.
- Las guías se ven mejor en Word: la vista previa de macOS descoloca los dibujos flotantes y muestra completas las fotos recortadas.
- Los bloques sacados de pautas traen la respuesta escrita y no entran en guías.

## Pruebas

```
python3 -m unittest discover -s bloques/pruebas
```
