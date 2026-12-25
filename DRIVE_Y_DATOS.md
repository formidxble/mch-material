# Mapa de Google Drive y Datos del Proyecto (`mch-material`)

Este documento deja constancia explícita de la arquitectura híbrida **GitHub + Google Drive** del proyecto del Colegio Marina de Chile.

---

## 1. Carpeta en Google Drive que DEBE mantenerse en Drive

| Carpeta / Recurso en Google Drive | ID de Drive | Enlace directo | Estado y regla de permanencia |
|---|---|---|---|
| **`mch-material`** *(antes `Banco Material`)* | `1Glwq7I7BMc8FINIfLqglivgJFJgKlYLl` | [Abrir `mch-material` en Drive](https://drive.google.com/drive/folders/1Glwq7I7BMc8FINIfLqglivgJFJgKlYLl) | **Carpeta raíz maestra en Google Drive.** Centraliza los archivos vivos, planillas de trabajo y respaldos institucionales. |
| **`archivos`** *(antes `Material/`)* | `1xw20x9I5jbkHiRSrDEIB1PMBI3KTL_tu` | [Abrir `archivos` en Drive](https://drive.google.com/drive/folders/1xw20x9I5jbkHiRSrDEIB1PMBI3KTL_tu) | **DEBE MANTENERSE EN GOOGLE DRIVE.** Contiene las 16 carpetas reales por nivel (`Kínder`, `1° Básico`–`4° Medio`, `Electivos`, `Profesores`, `Transversal y Gestión`) con todos los documentos `.docx`, `.doc`, `.pdf`, `.pptx`, `.xlsx`. **Nunca** se suben estos binarios a GitHub (los permisos institucionales se controlan en Drive y el tamaño/privacidad no corresponden a un repo público). |
| **`archivos x ubicar`** *(antes `Material por ubicar`)* | `14nexQIhiE12lqVyi80LZAfl6CbHWxWCv` | [Abrir `archivos x ubicar` en Drive](https://drive.google.com/drive/folders/14nexQIhiE12lqVyi80LZAfl6CbHWxWCv) | **Se mantiene en Drive.** Bandeja de entrada de material pendiente de ordenar con `app-ordenar-material`. |
| **`errores`** | `1IHKPvnhxu8I5gYUSS_DA9ytjQEzVw4Py` | [Abrir `errores` en Drive](https://drive.google.com/drive/folders/1IHKPvnhxu8I5gYUSS_DA9ytjQEzVw4Py) | **Se mantiene en Drive.** Subcarpetas `1° Ciclo`, `2° Ciclo` y `Enseñanza Media` con documentos observados en la auditoría docente UTP. |
| **`auditoria-docentes.json`** | — | Dentro de `mch-material` | **Solo en Drive.** Resultados de la auditoría por docente. No se sube a GitHub (`.gitignore`). La copia local en `public/data/` activa la pestaña Revisión Docente al correr la app en el computador; no compilar y publicar `dist/` a mano desde ahí. |
| **`Programas_mineduc`** | `1sgpRRpahkhtMZowIlM2Jhi8R-EhRf-bo` | [Abrir `Programas_mineduc` en Drive](https://drive.google.com/drive/folders/1sgpRRpahkhtMZowIlM2Jhi8R-EhRf-bo) | **Se mantiene en Drive.** 240 PDFs oficiales (~880,4 MB) de Programas de Estudio y Bases Curriculares MINEDUC. |
| **`SIMCE estándares`** | `1xzfw_bs3C0r3Fd-znc_hvdHPLP1pylE7` | [Abrir `SIMCE estándares` en Drive](https://drive.google.com/drive/folders/1xzfw_bs3C0r3Fd-znc_hvdHPLP1pylE7) | **Se mantiene en Drive.** 10 PDFs oficiales (~13,4 MB) de Estándares de Aprendizaje (2°B a II°M). |

### Google Sheets maestras en Drive
- **`BD_App_Banco_Material_UTP`** (`1DDTgro1I_IhDNF-6WQweCpauviX5j5jdVGNBsCvfe3E`): planilla operativa en Drive conectada a Apps Script (`scripts/apps_script_reubicar.gs`). Contiene la hoja privada `cuarentena_pii` (356 registros excluidos), por lo cual **el libro completo nunca se sube crudo a GitHub**.
- **`OA por Unidad – Programas de Estudio MINEDUC`** (`1aQTiajC3pWCTeO4XpfolpI-PNFCaE1i7_HoxOgJnY9Q`): catálogo oficial de solo lectura (exportado de forma limpia a `data/bases/` y `data/xlsx/`).
- **`Matriz Estándares de Aprendizaje SIMCE – OA por Unidad (1°B a 2°M)`** (`1oSpFEPllj4Jv_Nd5mgkcIc90_ag_ODi-JVGortwY-mI`): matriz oficial SIMCE × OA (exportada a `data/relaciones/` y `data/xlsx/`).
- **`Banco-OA`** (`13Qfmdt3EF6QjjIzHOx8p_GvhS92dinFT8nuyOfa0AE0`): libro estilizado de cobertura de 2.663 OA (exportado a `data/bases/banco_oa_todos.csv` y `data/xlsx/Banco-OA.xlsx`).
- **`Banco-Material`** (`13mxNfismlGq89l26ndZ-PUK_08LXsylIFYJB9TN6eCc`): vista estilizada de inventario para lectura humana en Drive (no se sube el `.xlsx` crudo para mantener sincronía con la versión sanitizada de 5.478 registros en `data/bd/materiales.csv`).

---

## 2. Qué sí se respalda y versiona en GitHub (`data/` y `public/data/`)

| Directorio en GitHub | Contenido | Seguridad / Sanitización |
|---|---|---|
| `data/bases/` | Catálogos base MINEDUC: `oa_por_unidad_mineduc.csv`, `ejes_bases_curriculares.csv`, `oa_electivos_hc.csv`, `banco_oa_todos.csv` | 100% currículo oficial y cobertura numérica (0 PII). |
| `data/relaciones/` | Tablas relacionales: `alias_asignaturas.csv`, `carpetas_drive.csv`, `material_oas_actual.csv`, `resumen_cobertura.csv`, `catalogo_estandares_simce.csv`, `cruce_oa_estandares.csv`, `plan_anual_por_estandares.csv`, `resumen_estandares_curso_unidad.csv`, `pauta_diseno_guias.csv` | Solo vínculos curriculares y metadatos limpios. `material_oas_actual.csv` filtra estrictamente contra los 5.478 registros sanitizados. |
| `data/bd/` | `materiales.csv` (5.478 registros vigentes) y `log_auditoria.csv` | Generado desde `public/data/banco-docente.json` + enriquecimiento sin PII. Excluye `cuarentena_pii` (356 IDs) y los 85 registros antiguos depurados. |
| `data/xlsx/` | Copias exactas de los 3 libros curriculares puros: `OA_por_Unidad_MINEDUC.xlsx`, `Banco-OA.xlsx`, `Matriz_Estandares_SIMCE_OA.xlsx` | Sin hojas de cuarentena ni datos de estudiantes. |
| `public/data/` | JSON/CSV consumidos en tiempo real por la app web (`banco-docente.json`, `estandares-oa.json`, `trayectorias-simce.json`) | Dataset operativo de producción para GitHub Pages. |
| `trayectorias-simce/public/data/` | `trayectorias-simce.json` (10 hitos, 155 estándares, 23 líneas de progresión, 421 OA) | Generado reproduciblemente por `trayectorias-simce/scripts/build_trajectories_data.py`. |
| `app-ordenar-material/revisor/data/` | `oa_catalogo.json` (catálogo embebido para el revisor local sin tokens IA) | Catálogo curricular MINEDUC puro. |

---

## 3. Auditoría de Privacidad (PII/NEE)

- **Excluido definitivamente de GitHub:**
  - Los 356 registros de `cuarentena_pii` de `BD_App_Banco_Material_UTP.xlsx`.
  - Los 85 registros antiguos presentes en la hoja `materiales` de `BD_App_Banco_Material_UTP.xlsx` (snapshot 2026-11-22 de 4.209 filas) que ya fueron retirados en la versión limpia del 2026-11-23 (`public/data/banco-docente.json`, 5.478 filas).
  - El registro `MAT-MED-0273` (horario docente cuyo extracto mencionaba la cabecera `"RUT"`) fue retirado del catálogo público en GitHub (`public/data/banco-docente.json` y `data/bd/materiales.csv`); el archivo original permanece intacto en Google Drive.
- **Verificación ejecutada:** 0 RUTs chilenos, 0 IDs de `cuarentena_pii`, 0 IDs de los 85 registros depurados y 0 menciones al horario docente retirado en todo `data/` y `public/data/`.
