# Reporte de Consolidación y Traspaso de Hilo — `formidxble/mch-material`

**Fecha:** 2026-12-15 (UTC) / 2026-12-14 (hora local)  
**Repositorio unificado:** [`https://github.com/formidxble/mch-material`](https://github.com/formidxble/mch-material)  
**Rama de trabajo / PR:** `feat/unificar-repos-y-datos` → `main`

---

## 1. Resumen Ejecutivo de lo Realizado

Se consolidaron en un único repositorio (**`formidxble/mch-material`**) los tres proyectos que antes estaban separados, conservando el historial Git completo de cada uno, integrando sus despliegues web en un solo sitio de GitHub Pages, actualizando las rutas hacia las carpetas actuales de Google Drive y exportando a `data/` todas las bases curriculares, relaciones y base de datos sanitizada (0 PII/NEE).

---

## 2. Qué quedó en dónde (Mapa GitHub)

| Origen anterior | Destino en `formidxble/mch-material` | Historial Git conservado | Estado / Despliegue |
|---|---|---|---|
| `formidxble/mch-material` *(antes `banco-material-docente`)* | Raíz del repositorio (`/`, `src/`, `public/data/`, `scripts/`) | 24 commits base hasta `305835b` | App principal en `https://formidxble.github.io/mch-material/` |
| [`formidxble/trayectorias-simce`](https://github.com/formidxble/trayectorias-simce) | [`trayectorias-simce/`](./trayectorias-simce/) | 2 commits base (`105adb5`, `ee5dd60`) | Integrada como sub-app en `https://formidxble.github.io/mch-material/trayectorias/` |
| [`formidxble/app-ordenar-material`](https://github.com/formidxble/app-ordenar-material) | [`app-ordenar-material/`](./app-ordenar-material/) | 3 commits base (`8cd794f`, `8baf994`, `1b6eb2a`) | Herramienta local Python/macOS conectada a `mch-material/archivos` y `archivos x ubicar` |
| Planillas y matrices desde Google Drive `mch-material` | [`data/`](./data/) (`bases/`, `relaciones/`, `bd/`, `xlsx/`) | Generado con `scripts/export_github_data.py` | 15 CSV sanitizados + 3 XLSX curriculares puros |

---

## 3. Qué se mantiene en Google Drive (constancia explícita)

- **Carpeta raíz en Drive — [`mch-material`](https://drive.google.com/drive/folders/1Glwq7I7BMc8FINIfLqglivgJFJgKlYLl)** (ID: `1Glwq7I7BMc8FINIfLqglivgJFJgKlYLl`, antes `Banco Material`).
- **Carpeta de documentos pedagógicos — [`archivos`](https://drive.google.com/drive/folders/1xw20x9I5jbkHiRSrDEIB1PMBI3KTL_tu)** (ID: `1xw20x9I5jbkHiRSrDEIB1PMBI3KTL_tu`, antes `Material/`): **SE MANTIENE EXCLUSIVAMENTE EN GOOGLE DRIVE.** No se subieron documentos binarios a GitHub.
- También permanecen en Drive:
  - [`archivos x ubicar`](https://drive.google.com/drive/folders/14nexQIhiE12lqVyi80LZAfl6CbHWxWCv) (`14nexQIhiE12lqVyi80LZAfl6CbHWxWCv`)
  - [`errores`](https://drive.google.com/drive/folders/1IHKPvnhxu8I5gYUSS_DA9ytjQEzVw4Py) (`1IHKPvnhxu8I5gYUSS_DA9ytjQEzVw4Py`)
  - [`Programas_mineduc`](https://drive.google.com/drive/folders/1sgpRRpahkhtMZowIlM2Jhi8R-EhRf-bo) (`1sgpRRpahkhtMZowIlM2Jhi8R-EhRf-bo`, 240 PDFs / 880,4 MB)
  - [`SIMCE estándares`](https://drive.google.com/drive/folders/1xzfw_bs3C0r3Fd-znc_hvdHPLP1pylE7) (`1xzfw_bs3C0r3Fd-znc_hvdHPLP1pylE7`, 10 PDFs / 13,4 MB)
  - Planillas maestras en Drive (`BD_App_Banco_Material_UTP`, `Banco-Material`, `Banco-OA`, `OA por Unidad – Programas de Estudio MINEDUC`, `Matriz Estándares de Aprendizaje SIMCE`).

---

## 4. Cambios técnicos e integraciones realizadas

1. **Integración Web & CI/CD (`.github/workflows/deploy.yml`, `package.json`, `src/`, `trayectorias-simce/`)**:
   - Se actualizó `package.json` (`"name": "mch-material"`) con `dev:trayectorias`, `build:trayectorias` y `build:all` (compila la app principal en `dist/` y `trayectorias-simce` en `dist/trayectorias/`).
   - Se actualizó `.github/workflows/deploy.yml` para instalar ambos proyectos, correr `npm run build:all`, verificar `dist/index.html` y `dist/trayectorias/index.html` y desplegar `./dist` a GitHub Pages. Se eliminó el workflow duplicado `trayectorias-simce/.github/`.
   - En `src/App.tsx` se añadió el acceso directo **Trayectorias SIMCE** (`./trayectorias/`) en la barra superior y se actualizó la referencia de Drive a `Drive: archivos/`.
   - En `src/components/StandardsView.tsx` se reemplazó el enlace obsoleto `https://for-mi-da-ble.github.io/trayectorias-simce/` por `./trayectorias/`.
   - En `src/components/RelocationsView.tsx` se actualizó `GITHUB_REPO` de `for-mi-da-ble/banco-material-docente` a `formidxble/mch-material`.
   - En `trayectorias-simce/scripts/build_trajectories_data.py` se cambiaron las rutas absolutas obsoletas por rutas relativas al monorepo y se actualizó `banco_app_url` a `../`; se regeneró `trayectorias-simce/public/data/trayectorias-simce.json` (10 hitos, 155 indicadores, 23 líneas, 421 OA) y se ajustó `trayectorias-simce/src/App.tsx` para volver directamente con `../`.
   - En `scripts/generate_human_sheets.py` se corrigió la ruta relativa a `public/data/banco-docente.json`.
   - En `scripts/apps_script_reubicar.gs` se actualizaron los comentarios de carpeta (`mch-material/archivos`) manteniendo intacto `UNIFIED_MATERIAL_ROOT_ID = "1xw20x9I5jbkHiRSrDEIB1PMBI3KTL_tu"`.
   - Se dejó de versionar `tsconfig.tsbuildinfo` y se reforzó `.gitignore` (`*.tsbuildinfo`, `credentials.json`, `token.json`, `salida_revisor/`, `*.sqlite`).

2. **Actualización de `app-ordenar-material` para los nuevos nombres de Drive**:
   - `revisor/drive_api.py`: `IDS_PROYECTO` actualizado a `mch-material` (`1Glwq7I7BMc8FINIfLqglivgJFJgKlYLl`), `archivos x ubicar` (`14nexQIhiE12lqVyi80LZAfl6CbHWxWCv`) y `archivos` (`1xw20x9I5jbkHiRSrDEIB1PMBI3KTL_tu`), con búsqueda de respaldo por nombres nuevos y legados.
   - `revisor/preparador.py`: `ruta_drive_sugerida()` actualizada a `archivos x ubicar` y `archivos/...` (incluyendo `archivos/Transversal y Gestión/...`).
   - `revisor/app.py` y `revisor/cli.py`: autodetección de macOS y accesos rápidos actualizados para priorizar `mch-material/archivos` y `archivos x ubicar` (manteniendo compatibilidad con `Banco Material/Material`).
   - `app-ordenar-material/README.md`: instrucciones actualizadas al nuevo repo y estructura de carpetas.

3. **Exportación reproducible de datos (`scripts/export_github_data.py` → `data/`)**:
   - `data/bases/`: `oa_por_unidad_mineduc.csv` (2.465 filas), `ejes_bases_curriculares.csv` (345 filas), `oa_electivos_hc.csv` (165 filas), `banco_oa_todos.csv` (2.663 filas con hipervínculos reales resueltos).
   - `data/relaciones/`: `alias_asignaturas.csv` (134), `carpetas_drive.csv` (762), `material_oas_actual.csv` (6.266), `resumen_cobertura.csv` (518), `catalogo_estandares_simce.csv` (155), `cruce_oa_estandares.csv` (1.364), `plan_anual_por_estandares.csv` (323), `resumen_estandares_curso_unidad.csv` (109), `pauta_diseno_guias.csv` (3).
   - `data/bd/`: `materiales.csv` (5.478 registros vigentes sanitizados), `log_auditoria.csv` (1).
   - `data/xlsx/`: 3 libros curriculares puros (`OA_por_Unidad_MINEDUC.xlsx`, `Banco-OA.xlsx`, `Matriz_Estandares_SIMCE_OA.xlsx`).

---

## 5. Auditoría de Privacidad (PII/NEE)

- **Excluido de GitHub:**
  - `cuarentena_pii` completa (356 registros).
  - 85 registros de un snapshot antiguo de `BD_App_Banco_Material_UTP` (4.209 filas, 22-nov) que habían sido depurados del catálogo vigente `public/data/banco-docente.json` (5.478 filas tras la limpieza final).
  - El registro `MAT-MED-0273` (horario docente cuyo extracto mencionaba la cabecera `"RUT"`), retirado de `public/data/banco-docente.json` y `data/bd/materiales.csv` a solicitud de UTP (el archivo original permanece intacto en Google Drive).
  - Los `.xlsx` operativos crudos `BD_App_Banco_Material_UTP.xlsx` y `Banco-Material.xlsx`.
- **Resultado de verificación sobre `data/` y `public/data/`:** 0 RUTs, 0 IDs de `cuarentena_pii`, 0 IDs de los 85 registros depurados y 0 referencias al horario docente retirado.

---

## 6. Estado final y cierre

1. **Pull Request #1** (`feat/unificar-repos-y-datos` → `main` en `https://github.com/formidxble/mch-material`) aprobado para merge conservando el historial completo de commits.
2. **Despliegue unificado en GitHub Pages**:
   - App principal: `https://formidxble.github.io/mch-material/`
   - Trayectorias SIMCE: `https://formidxble.github.io/mch-material/trayectorias/`
3. **Repositorios antiguos archivados (solo lectura)**:
   - `formidxble/trayectorias-simce`
   - `formidxble/app-ordenar-material`

---

## 7. Bloque listo para copiar y pegar al mudar a un nuevo hilo

```markdown
Contexto del proyecto Colegio Marina de Chile (continuación de hilo):

1. Repositorio único principal en GitHub: `https://github.com/formidxble/mch-material`
   - Raíz (`/`): App web "Planificador y Banco de Material Docente" (5.478 recursos, 2.663 OA MINEDUC, Auditoría Docente de 2.390 documentos). Despliegue: `https://formidxble.github.io/mch-material/`.
   - `trayectorias-simce/`: App visual de progresión SIMCE (10 hitos, 155 estándares, 23 líneas, 421 OA). Despliegue integrado: `https://formidxble.github.io/mch-material/trayectorias/`.
   - `app-ordenar-material/`: App local Python/macOS (`app.py` / `revisar.py`) conectada a la API de Google Drive para revisar, limpiar PII y ordenar material.
   - `data/`: Respaldo sanitizado en CSV y XLSX curriculares puros (`bases/`, `relaciones/`, `bd/`, `xlsx/`) regenerable con `python3 scripts/export_github_data.py`.
   - Los repositorios antiguos `formidxble/trayectorias-simce` y `formidxble/app-ordenar-material` quedaron archivados en solo lectura.

2. Google Drive del proyecto (NO subir archivos binarios a GitHub):
   - Carpeta raíz `mch-material` (ID: `1Glwq7I7BMc8FINIfLqglivgJFJgKlYLl`, https://drive.google.com/drive/folders/1Glwq7I7BMc8FINIfLqglivgJFJgKlYLl).
   - Carpeta `archivos/` (ID: `1xw20x9I5jbkHiRSrDEIB1PMBI3KTL_tu`, https://drive.google.com/drive/folders/1xw20x9I5jbkHiRSrDEIB1PMBI3KTL_tu) — DEBE mantenerse en Google Drive.
   - Carpeta `archivos x ubicar/` (ID: `14nexQIhiE12lqVyi80LZAfl6CbHWxWCv`), carpeta `errores/` (ID: `1IHKPvnhxu8I5gYUSS_DA9ytjQEzVw4Py`), `Programas_mineduc/` (ID: `1sgpRRpahkhtMZowIlM2Jhi8R-EhRf-bo`) y `SIMCE estándares/` (ID: `1xzfw_bs3C0r3Fd-znc_hvdHPLP1pylE7`).
   - Planilla operativa `BD_App_Banco_Material_UTP` (ID: `1DDTgro1I_IhDNF-6WQweCpauviX5j5jdVGNBsCvfe3E`): su hoja `cuarentena_pii` es estrictamente privada y nunca debe subirse a GitHub.

3. Regla de gobernanza: El repo `formidxble/mch-material` es público; mantener 0 PII/NEE (sin RUTs, sin nóminas ni adecuaciones con nombres de estudiantes). Ver detalles completos en `REPORTE_CONSOLIDACION.md` y `DRIVE_Y_DATOS.md`.

Siguiente tarea que necesito realizar: [ESCRIBE AQUÍ TU NUEVA SOLICITUD]
```
