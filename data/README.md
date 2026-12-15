# Diccionario de Datos (`data/`)

Este directorio contiene el respaldo estructurado, legible y reproducible de las **bases curriculares**, **relaciones** y **base de datos sanitizada** utilizadas por las aplicaciones de `formidxble/mch-material`.

> **Importante:** Los archivos pedagógicos reales (Word, PDF, PPT, Excel) **NO** están en GitHub; permanecen en Google Drive dentro de [`mch-material/archivos`](https://drive.google.com/drive/folders/1xw20x9I5jbkHiRSrDEIB1PMBI3KTL_tu) (`1xw20x9I5jbkHiRSrDEIB1PMBI3KTL_tu`). Ver [`DRIVE_Y_DATOS.md`](../DRIVE_Y_DATOS.md).

---

## Inventario de archivos

### `data/bases/` — Bases Curriculares Oficiales MINEDUC y Banco OA
| Archivo | Filas | Columnas clave | Origen |
|---|---:|---|---|
| `oa_por_unidad_mineduc.csv` | 2.465 | `Ciclo`, `Curso`, `Asignatura`, `Unidad`, `Nombre de la unidad`, `OA`, `Eje (Bases Curriculares)`, `Objetivo de Aprendizaje`, `Programa de estudio (Drive)` | Hoja `OA por unidad` de `OA por Unidad – Programas de Estudio MINEDUC` |
| `ejes_bases_curriculares.csv` | 345 | `Curso`, `Asignatura`, `OA desde`, `OA hasta`, `Eje`, `Fuente` | Hoja `Ejes (Bases Curriculares)` de `OA por Unidad – Programas de Estudio MINEDUC` |
| `oa_electivos_hc.csv` | 165 | `oa_key`, `ciclo`, `curso`, `asignatura`, `unidad`, `nombre_unidad`, `oa_codigo`, `eje`, `objetivo_aprendizaje`, `programa_url` | Hoja `oa_electivos_hc` de `BD_App_Banco_Material_UTP` |
| `banco_oa_todos.csv` | 2.663 | `Ciclo`, `Curso`, `Asignatura`, `Unidad`, `Nombre de la Unidad`, `Eje Curricular`, `OA`, `Descripción del Objetivo de Aprendizaje (MINEDUC)`, `N° Materiales`, `Estado Cobertura`, `Carpeta Drive` | Hoja `Todos los OA (2663)` de `Banco-OA` (hipervínculos resueltos a URLs de Drive) |

### `data/relaciones/` — Tablas Relacionales, Cobertura y Estándares SIMCE
| Archivo | Filas | Columnas clave | Origen |
|---|---:|---|---|
| `alias_asignaturas.csv` | 134 | `ciclo`, `curso_mineduc`, `asignatura_mineduc`, `curso_carpeta`, `asignatura_carpeta`, `es_basal_3m_4m`, `es_electivo` | Hoja `alias_asignaturas` de `BD_App_Banco_Material_UTP` |
| `carpetas_drive.csv` | 762 | `folder_key`, `drive_folder_id`, `ciclo`, `curso`, `asignatura`, `es_electivo`, `unidad`, `ruta_completa`, `estado` | Hoja `carpetas_drive` de `BD_App_Banco_Material_UTP` |
| `material_oas_actual.csv` | 6.266 | `material_id`, `drive_file_id`, `oa_key`, `ciclo`, `curso`, `asignatura`, `unidad`, `oa_codigo`, `tipo_match`, `justificacion_ia` | Relación material ↔ OA reconstruida desde los 5.478 registros sanitizados de `public/data/banco-docente.json` + justificación de `BD_App_Banco_Material_UTP` |
| `resumen_cobertura.csv` | 518 | `ciclo`, `curso`, `asignatura`, `unidad`, `total_oa_mineduc`, `oas_cubiertos`, `porcentaje_cobertura`, `total_materiales`, `oas_cubiertos_lista`, `oas_faltantes_detectados` | Estado de cobertura por unidad calculado desde `public/data/banco-docente.json` |
| `catalogo_estandares_simce.csv` | 155 | `doc_id`, `documento`, `archivo_pdf`, `drive_file_id`, `asignatura`, `curso_evaluado`, `cobertura_tramo`, `puntaje_elemental`, `puntaje_adecuado`, `codigo_indicador`, `eje_simce`, `tema`, `nivel_minimo`, `descriptor_elemental`, `descriptor_adecuado`, `descriptor_sobre_adecuado` | Catálogo oficial de los 10 documentos SIMCE desde `public/data/estandares-oa.json` |
| `cruce_oa_estandares.csv` | 1.364 | `Ciclo`, `Curso`, `Asignatura`, `Unidad`, `OA`, `Eje`, `Indicador SIMCE`, `Eje SIMCE`, `Tema`, etc. | Copia sincronizada de `public/data/matriz_estandares_oa_unidad.csv` |
| `plan_anual_por_estandares.csv` | 323 | `Ciclo`, `Curso`, `Asignatura`, `Documento Estándares`, `Código Estándar`, `OA Vinculados`, etc. | Copia sincronizada de `public/data/plan_anual_por_estandares.csv` |
| `resumen_estandares_curso_unidad.csv` | 109 | `Ciclo`, `Curso`, `Asignatura`, `Unidad`, `Documento Estándares`, `Tipo de Vínculo`, `Total OAs Unidad`, `OAs con Estándar`, `Códigos Estándares Asociados`, `Cobertura Banco (%)`, `Materiales en Banco` | Hoja `Resumen por Curso y Unidad` de `Matriz Estándares SIMCE` |
| `pauta_diseno_guias.csv` | 3 | `Momento / Tramo de la Guía`, `Nivel de Aprendizaje SIMCE`, `Propósito Pedagógico`, `Cómo redactar actividades en Lectura`, `Cómo redactar actividades en Matemática`, `Cómo redactar actividades en Historia`, `Peso sugerido en Guía / Evaluación` | Hoja `Pauta Diseño Guías` de `Matriz Estándares SIMCE` |

### `data/bd/` — Base de Datos Sanitizada del Banco Docente
| Archivo | Filas | Columnas clave | Origen y notas |
|---|---:|---|---|
| `materiales.csv` | 5.478 | `material_id`, `drive_file_id`, `md5_checksum`, `nombre_archivo`, `formato`, `url_drive`, `folder_id`, `ruta_actual`, `anio`, `ciclo`, `curso`, `asignatura`, `es_electivo`, `unidad`, `tipo_recurso`, `fuente_origen`, `oas_codigos`, `grupo_version`, `extracto_encabezado`, `confianza_clasif`, `estado_validacion`, `notas_ia_utp` | Construida desde el catálogo limpio `public/data/banco-docente.json` (5.478 recursos) enriquecida por `drive_file_id` con `BD_App_Banco_Material_UTP`. **Excluye `cuarentena_pii` y 85 registros antiguos depurados.** |
| `log_auditoria.csv` | 1 | `timestamp`, `origen`, `proceso`, `accion`, `drive_file_id`, `ruta_origen`, `ruta_destino`, `detalle` | Hoja `log_auditoria` de `BD_App_Banco_Material_UTP` |

### `data/xlsx/` — Libros Excel Curriculares Puros
- `OA_por_Unidad_MINEDUC.xlsx` (242 KB)
- `Banco-OA.xlsx` (453 KB)
- `Matriz_Estandares_SIMCE_OA.xlsx` (250 KB)

> `BD_App_Banco_Material_UTP.xlsx` y `Banco-Material.xlsx` **no** se suben en formato `.xlsx` crudo porque contienen hojas operativas privadas o snapshots previos sin la depuración PII final.

---

## Reproducibilidad

Para regenerar toda la carpeta `data/` desde los exports de Google Drive:
```bash
python3 scripts/export_github_data.py --drive-exports-dir /tmp/drive_inspect
```
