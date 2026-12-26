# Revisor Local de Material Docente (sin tokens de IA)

Herramienta en Python para **macOS** (compatible también con Linux/Windows) que recorre tu carpeta local de **Google Drive para escritorio** (`mch-material`), cataloga todos los documentos, detecta errores mecánicos **sin gastar tokens de IA** y genera **paquetes compactos e incrementales** para hacer la revisión semántica (disciplinar y curricular) en la nube gastando una fracción mínima de tokens.

---

## ¿Qué hace localmente (0 tokens) vs. qué queda para la IA?

| Revisión | Local (Python en tu Mac) | Semántica (IA en la nube) |
|---|---|---|
| Extracción de texto (`docx`, `doc` vía `textutil`, `pdf`, `pptx`, `xlsx`, `odt`) | ✅ En paralelo + caché SQLite incremental | — |
| Catálogo (curso, asignatura, unidad, tipo, año, docente, OA) | ✅ Automático (carpeta + nombre + encabezado) | — |
| Duplicados exactos y versiones casi idénticas (Fila A/B, 2025→2026) | ✅ Agrupados automáticamente (solo 1 va a IA) | — |
| Puntajes (aprobación vs. % exigencia, suma de ítems, totales contradictorios) | ✅ Reglas deterministas | Solo casos ambiguos |
| OA vs. catálogo oficial MINEDUC (1.605 OA embebidos) | ✅ Verifica existencia, cruces de número y curso | Coherencia profunda OA ↔ preguntas |
| Estructura (numeración de ítems/preguntas, alternativas, Markdown, fechas, identificación) | ✅ Reglas deterministas | — |
| Plantilla / Copy-paste (restos de ChatGPT, pauta incrustada, año viejo, título ≠ archivo) | ✅ Reglas deterministas | — |
| Ortografía (tildes, acentos graves, mezcla tú/usted, palabras repetidas) | ✅ Lista escolar + `pyspellchecker` | Redacción fina |
| Barrera PII/NEE (RUT y menciones NEE/TEA/PIE) | ✅ Detecta y anonimiza antes de salir del Mac | — |
| Errores disciplinares (alternativas dobles, datos falsos, pauta errónea) | — | ✅ Recibe fichas comprimidas |

---

## Instalación en macOS (una sola vez)

1. Abre **Terminal** y clona el repositorio unificado (o descárgalo):
   ```bash
   git clone https://github.com/formidxble/mch-material.git
   cd mch-material/app-ordenar-material
   ```
2. Instala las dos dependencias opcionales recomendadas (para leer PDF y ampliar el corrector de tildes):
   ```bash
   pip3 install -r requirements.txt
   ```
   > Los `.docx`, `.pptx`, `.xlsx`, `.odt` se leen con la biblioteca estándar de Python, y los `.doc` antiguos se leen con `textutil` (ya incluido en macOS).

---

## Modo 1: App local unificada (`Preparador Material` → `flujo/` y `bloques/`)

Interfaz web local con diseño **Cobalto** que usa directamente el motor de [`flujo/`](../flujo/) y [`bloques/`](../bloques/). Al agregar archivos o carpetas, el computador ejecuta de inmediato todo el proceso local y sube/sincroniza automáticamente el material ya avanzado en Google Drive.

### Cómo abrirla
- **Recomendado en macOS — app nativa en `~/Applications/`** (aparece en Spotlight y puedes fijarla en el Dock):
  ```bash
  ./scripts/instalar_apps_macos.sh
  ```
  (O sólo esta app con `./instalar_app_macos.sh` desde `app-ordenar-material/`.) Crea `~/Applications/Preparador Material.app`, donde también puedes **soltar archivos o carpetas directamente encima del ícono**. Si ya está abierta, envía los archivos nuevos a la misma ventana.
- **Desde Terminal**:
  ```bash
  npm run preparador
  # o dentro de app-ordenar-material/:
  python3 app.py
  ```
  En macOS moderno, el doble clic sobre archivos `.command` en Finder suele quedar bloqueado; usa la `.app` nativa o Terminal.

### Qué hace al agregar archivos
1. **Arrastra archivos o carpetas** (o usa `+ Elegir archivos` / `Elegir carpeta`). Acepta `.docx`, `.doc`, `.pdf`, `.pptx`, `.xlsx`, `.odt`. Tus originales no se tocan.
2. **En este computador (sin IA)**:
   - Detecta duplicados por contenido (MD5) contra el banco y lo ya ingresado (los repetidos no se suben a Drive).
   - Extrae el texto (y aplica OCR en macOS si el PDF está escaneado).
   - **Barrera de datos personales ANTES de subir**: si detecta RUT, diagnósticos o nóminas de estudiantes, el archivo queda en cuarentena local (`~/Library/Application Support/mch-flujo/cuarentena/`) y **no se sube a Google Drive** ni aparece en `_sistema/estado.json`.
   - Detecta curso, asignatura, unidad, tipo y OA.
   - Separa guías y pruebas en actividades reutilizables con `bloques/` (y empareja pautas subidas en el mismo lote).
3. **Subida y sincronización automática con Google Drive**:
   - Copia los archivos limpios a `Importación/2 En proceso/` (o directo a `archivos/<curso>/<asignatura>/<unidad>/` si no tienen actividades para separar) y actualiza `_sistema/*.json` para el panel online.
   - Si falta curso o asignatura, puedes elegirlos en **Ubicar ahora** y la app separa actividades y vuelve a sincronizar al instante.
4. **Visor de actividades, vigilancia e IA**:
   - Desde cada tarjeta o en la pestaña **Archivos** puedes abrir **Ver actividades** (con vista previa segura) o **Mostrar en Finder**.
   - La app vigila `Importación/1 Por revisar` cada 60 segundos (puedes pausarla en **IA y herramientas**).
   - En **IA y herramientas** también puedes pedir/entregar lotes manuales (`ubicar`, `clasificar`, `revisar`), deshacer el último movimiento, sumar terminados al catálogo web o actualizar el resumen público.

> **Requisitos para separar PDFs y Word:** `python-docx`, `lxml`, `pypdfium2`, `pillow`, `numpy` (y `xcode-select --install` en macOS para OCR de PDF escaneados).

---

## Modo 2: Revisar todo tu Google Drive completo (línea de comandos)

### 1. Catalogar, revisar localmente y generar lotes semánticos

Si usas **Google Drive para escritorio**, el script busca automáticamente `mch-material/archivos` (con respaldo de `Banco Material/Material`):

```bash
python3 revisar.py revisar
```

O indicando explícitamente la carpeta (puedes arrastrar la carpeta desde Finder a la Terminal):

```bash
python3 revisar.py revisar "/Users/tu_usuario/Library/CloudStorage/GoogleDrive-.../Mi unidad/mch-material/archivos"
```

Si quieres además enlazar cada documento a Google Drive en el reporte HTML/CSV (leyendo los atributos de Google Drive para escritorio en macOS):

```bash
python3 revisar.py revisar --drive-ids
```

Al terminar (la primera corrida extrae todos los archivos; las siguientes leen solo lo nuevo o modificado gracias al caché en `~/.revisor-material/cache.sqlite`), genera en `./salida_revisor/`:

- **`reporte.html`** — Se abre automáticamente en tu navegador. Incluye filtros por severidad, categoría, curso, asignatura, tipo, buscador instantáneo, pestaña de catálogo por curso/asignatura y pestaña de versiones/duplicados.
- **`catalogo_material.csv`** — Listo para abrir en Excel, Numbers o Google Sheets (con tildes correctas).
- **`auditoria_local.json`** — Datos estructurados para integraciones.
- **`revision_semantica/lote_001.md`, `lote_002.md`, …** — Paquetes comprimidos (sin plantilla institucional repetida, sin Fila B duplicada, sin PII y sin repetir lo ya detectado localmente) listos para pegar o subir a la revisión con IA.

### 2. Hacer la revisión semántica (cuando quieras, por lotes)

1. Sube o pega uno o más archivos `salida_revisor/revision_semantica/lote_001.md` en el chat de IA.
2. La IA responderá un bloque `jsonl` (una línea por documento). Guarda esa respuesta en `salida_revisor/revision_semantica/respuestas/lote_001.jsonl`.
3. Integra las respuestas en tu caché local y regenera el reporte:
   ```bash
   python3 revisar.py integrar salida_revisor/revision_semantica/respuestas --carpeta "/ruta/a/Material"
   ```

Los documentos ya revisados quedan registrados por su huella de contenido: **no volverán a incluirse en futuros lotes** a menos que el docente modifique el archivo (o pases `--reenviar`).

---

## Opciones útiles

```bash
python3 revisar.py revisar --lote 15          # 15 documentos por lote semántico (default: 12)
python3 revisar.py revisar --max-chars 5000   # límite de caracteres por ficha (default: 6000)
python3 revisar.py revisar --incluir-gestion  # incluir Gestión/Transversal en lotes semánticos
python3 revisar.py revisar -o mi_reporte      # carpeta de salida personalizada
```
