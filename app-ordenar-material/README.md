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

## Modo 1: App de escritorio para preparar descargas antes de subir a Drive (macOS)

Ideal cuando descargas guías, pruebas o presentaciones de internet y quieres **revisarlas, limpiarles el nombre, detectar su curso/asignatura/unidad/OA y dejarlas listas para Drive + IA** sin gastar tokens en pre-procesamiento.

### Cómo abrirla
- **Doble clic** en **`Preparador Material.command`** desde Finder, o desde Terminal:
  ```bash
  python3 app.py
  ```
- **Opcional — instalar como app nativa en tu Mac / Dock**:
  ```bash
  ./instalar_app_macos.sh
  ```
  Crea `~/Applications/Preparador Material.app` (puedes arrastrarla al Dock y además **soltar archivos o carpetas directamente encima del ícono**).

### Flujo en la app
1. **Ingresa archivos** de cualquiera de estas formas:
   - **☁️ Desde Google Drive (nube)**: haz clic en **Explorar Google Drive** para navegar tus carpetas (`mch-material`, `archivos x ubicar`, `archivos`, o cualquier enlace de carpeta). Lee `.docx`, `.doc`, `.pdf`, `.pptx`, `.xlsx`, `.odt` **y también documentos nativos de Google (Docs, Sheets y Slides)**.
   - **Arrastra archivos o carpetas locales** descargadas de internet (o usa los botones nativos de Finder).
2. La app analiza todo localmente (0 tokens), sugiere **nombre limpio (`YYYY-MM-DD_Tema.ext`)** y **ruta exacta de Drive** (`archivos/<Curso>/<Asignatura>/<Unidad>/` o `archivos x ubicar/`), deduciendo incluso la **Unidad** a partir de los OA MINEDUC detectados, y alerta si hay **PII/RUT** o errores mecánicos.
3. **(Opcional) Revisión semántica y clasificación asistida por IA**:
   - Haz clic en **📋 Copiar paquete compacto para IA (`para_ia.md`)** y pégalo en el chat de IA.
   - Pega el bloque `jsonl` que te devuelva en **✨ Pegar respuesta JSONL de la IA** → la app actualiza toda la bandeja automáticamente.
4. **Guardar / Ordenar**:
   - **☁️ Subir / Mover directo en Google Drive**: sube tus descargas locales a la carpeta exacta de `mch-material/archivos/...` y **mueve/renombra en el lugar** los archivos que ya estaban en Drive (por ejemplo, sacándolos de `archivos x ubicar/` sin duplicarlos).
   - **📦 Guardar carpeta local + `para_ia.md`**: crea una copia local ordenada si prefieres subirla manualmente.

### Configuración única para conectar la API de Google Drive (2 minutos)
1. Asegúrate de haber ejecutado `pip3 install -r requirements.txt`.
2. Abre [Google Cloud Console → Google Drive API](https://console.cloud.google.com/apis/library/drive.googleapis.com), crea un proyecto (ej. `Preparador Material`) y haz clic en **Habilitar**.
3. En **APIs y servicios → Pantalla de consentimiento OAuth** elige **Externo** y agrega tu correo en **Usuarios de prueba**.
4. En **Credenciales → Crear credenciales → ID de cliente de OAuth** elige **Aplicación de escritorio** y descarga el archivo JSON.
5. En la app, abre **☁️ Explorar Google Drive**, haz clic en **📄 Cargar `credentials.json`** y luego en **🔐 Conectar mi cuenta de Google Drive**. El token queda guardado localmente en `~/.revisor-material/token.json`.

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
