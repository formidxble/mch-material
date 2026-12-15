# `mch-material` — Ecosistema Unificado de Material Docente y Trayectorias SIMCE (Colegio Marina de Chile)

Repositorio principal unificado del **Colegio Marina de Chile** que consolida en un solo lugar las tres aplicaciones del proyecto, sus bases curriculares MINEDUC, las matrices de Estándares SIMCE, las relaciones y la base de datos sanitizada del banco docente.

---

## Aplicaciones y módulos integrados

| Módulo | Ubicación en este repo | Uso y despliegue |
|---|---|---|
| **1. Planificador Visual y Banco de Material Docente** | Raíz (`/`, `src/`, `public/data/`) | App web principal en GitHub Pages: **`https://formidxble.github.io/mch-material/`**. Planificador por `Ciclo → Curso → Asignatura → Unidad`, buscador de 5.479 recursos, vista previa Drive, cesta de clase, cobertura OA, reubicaciones y auditoría docente. |
| **2. Trayectorias SIMCE — Atlas Visual de Progresión Curricular** | [`trayectorias-simce/`](./trayectorias-simce/) | Sub-aplicación web integrada bajo **`https://formidxble.github.io/mch-material/trayectorias/`** (Malla Interactiva estilo FCFM, Mapa SVG de trayectorias 1°B–2°M, Escalera Longitudinal 2°B–2°M y Simulador de Subir de Nivel). |
| **3. App Local / Revisor y Ordenador de Material (macOS/Python)** | [`app-ordenar-material/`](./app-ordenar-material/) | Herramienta de escritorio en Python (`app.py` / `revisar.py`) que revisa documentos sin gastar tokens IA, detecta PII/RUT y sube/mueve archivos directamente a la carpeta `mch-material/archivos/` en Google Drive. |
| **4. Bases, Relaciones y Base de Datos Sanitizada** | [`data/`](./data/) y [`public/data/`](./public/data/) | Versionado reproducible en GitHub de los catálogos MINEDUC, matrices SIMCE×OA, alias, carpetas Drive y tabla maestra sanitizada (`5.479` recursos, **0 PII/NEE**). |

---

## Relación con Google Drive (qué vive en GitHub y qué permanece en Drive)

- **Carpeta raíz en Google Drive — [`mch-material`](https://drive.google.com/drive/folders/1Glwq7I7BMc8FINIfLqglivgJFJgKlYLl)** (antes `Banco Material`, ID `1Glwq7I7BMc8FINIfLqglivgJFJgKlYLl`):
  - **Se mantiene en Drive:** la carpeta **[`archivos/`](https://drive.google.com/drive/folders/1xw20x9I5jbkHiRSrDEIB1PMBI3KTL_tu)** (antes `Material/`, ID `1xw20x9I5jbkHiRSrDEIB1PMBI3KTL_tu`) con los documentos binarios reales (Word, PDF, PPT, Excel) organizados por curso/asignatura/unidad **se mantiene exclusivamente en Google Drive**. GitHub solo almacena metadatos curriculares sanitizados y enlaces por `drive_file_id`.
  - También permanecen en Drive: `archivos x ubicar/` (`14nexQIhiE12lqVyi80LZAfl6CbHWxWCv`), `errores/` (`1IHKPvnhxu8I5gYUSS_DA9ytjQEzVw4Py`), `Programas_mineduc/` (`1sgpRRpahkhtMZowIlM2Jhi8R-EhRf-bo`, 240 PDFs / ~880 MB), `SIMCE estándares/` (`1xzfw_bs3C0r3Fd-znc_hvdHPLP1pylE7`, 10 PDFs / ~13,4 MB) y la planilla operativa `BD_App_Banco_Material_UTP` (que incluye la hoja privada `cuarentena_pii`).
- Consulta el mapa detallado y el diccionario de tablas en **[`DRIVE_Y_DATOS.md`](./DRIVE_Y_DATOS.md)** y **[`data/README.md`](./data/README.md)**.

---

## Privacidad y Gobernanza (0 PII/NEE en GitHub)

Este repositorio es **público**. Por política estricta:
- **No se almacenan archivos binarios de docentes ni documentos con datos personales de estudiantes (RUT, diagnósticos NEE/PIE/TEA, nóminas).**
- La hoja `cuarentena_pii` (356 registros) y 85 filas antiguas depuradas de `BD_App_Banco_Material_UTP` están **estrictamente excluidas** de `data/` y de `public/data/`.
- Todos los scripts y exportaciones pasan por verificación automática de ausencia de RUTs e IDs en cuarentena (`scripts/export_github_data.py`).

---

## Desarrollo local y compilación unificada

### Apps web (`mch-material` + `trayectorias-simce`)
```bash
# Instalar dependencias de ambas apps
npm ci
npm --prefix trayectorias-simce ci

# Desarrollo local
npm run dev                  # App principal (Banco Docente)
npm run dev:trayectorias     # Sub-app Trayectorias SIMCE

# Compilación unificada (genera dist/ y dist/trayectorias/)
npm run build:all
```

### App local de escritorio (`app-ordenar-material`)
```bash
cd app-ordenar-material
pip3 install -r requirements.txt
python3 app.py
```
Ver instrucciones completas en [`app-ordenar-material/README.md`](./app-ordenar-material/README.md).

### Regenerar datos sanitizados desde Google Drive
```bash
# 1. Exportar libros de Drive a /tmp/drive_inspect/ (ver encabezado de scripts/export_github_data.py)
# 2. Regenerar data/ (CSV + XLSX curriculares puros)
python3 scripts/export_github_data.py

# 3. Regenerar datos de Trayectorias SIMCE desde public/data/
python3 trayectorias-simce/scripts/build_trajectories_data.py
```

---

## Documentación clave del repositorio
- [`DRIVE_Y_DATOS.md`](./DRIVE_Y_DATOS.md) — Constancia de qué permanece en Google Drive (`mch-material` y `archivos`) vs. qué está versionado en GitHub.
- [`data/README.md`](./data/README.md) — Diccionario de columnas y conteo de filas de todas las tablas en `data/`.
- [`REPORTE_CONSOLIDACION.md`](./REPORTE_CONSOLIDACION.md) — Reporte completo de la unificación de los 3 repositorios y contexto listo para mudar de hilo.
