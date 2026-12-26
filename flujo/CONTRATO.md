# Contrato entre las piezas del importador

Tres piezas que sólo se hablan mediante archivos JSON en Google Drive:

```
Computador (flujo/)  ── escribe ──▶  Banco Material/Importación/_sistema/*.json  ── lee ──▶  Panel (panel-online/)
Computador (flujo/)  ◀── lee ──────  Banco Material/Importación/_sistema/acciones/*.json  ◀── escribe ── Panel
```

- La base del proceso (SQLite) vive sólo en el computador y sólo la escribe `flujo`.
- Ninguna IA ni el panel escriben en la base: entregan respuestas o acciones, y `flujo` las valida.
- Todo en UTF-8. Fechas ISO 8601 con zona (`2026-12-25T10:30:00-03:00`).

## Carpetas de Drive (`Banco Material/Importación/`)

| Carpeta | Quién deja archivos ahí |
|---|---|
| `1 Por revisar` | la persona (Drive, teléfono o el botón Subir del panel) |
| `2 En proceso` | `flujo`, al registrar el archivo |
| `3 Necesita revisión` | `flujo`, si falta un dato que sólo una persona puede dar |
| `Errores`, `Duplicados`, `Datos personales`, `Descartados` | `flujo` |
| `_sistema` | `flujo` y el panel; nadie más |

Cuando su contenido ya fue revisado (al entrar en `persona`), el archivo pasa a `Banco Material/archivos/<curso>/<asignatura>/<unidad>/`. Nunca se borra nada.

## Pasos

| id | Nombre visible | Quién |
|---|---|---|
| `registrado` | Recibido | computador |
| `leido` | Texto extraído | computador |
| `clasificado` | Curso, asignatura y categoría | computador |
| `separado` | Separado en actividades | computador |
| `verificado` | Chequeo automático | computador |
| `ia_clasifica` | OA / Marco y habilidad | ia |
| `ia_revisa` | Revisión de ítems | ia |
| `ia_pedagogica` | Revisión pedagógica | ia |
| `persona` | Aprobación docente | persona |
| `listo` | En el banco | computador |

`paso` = el paso que le toca AHORA al archivo (salvo `listo`, que es final).
`estado`: `ok` (avanza solo), `espera_persona`, `error`, `duplicado`, `privado`, `descartado`. Sólo `ok` avanza.

Categorías pedagógicas (`categoria`): `ensayo_simce`, `ensayo_paes`, `diagnostico`, `evaluacion_aula`, `guia_aprendizaje`, `guia_ejercicios`, `autoaprendizaje`, `guia_estudio`, `taller_proyecto`, `instrumento_correccion`, `no_estudiantil`.

## `_sistema/estado.json` (lo escribe el computador)

```json
{
  "version": 1,
  "generado": "2026-12-25T10:30:00-03:00",
  "pasos": [{"id": "registrado", "nombre": "Recibido", "quien": "computador"}],
  "archivos": [{
    "id": "N-3fa91c20", "nombre": "2026-12-25_Ensayo SIMCE.pdf",
    "curso": "4° Básico", "asignatura": "Matemática", "unidad": "", "tipo": "Evaluación",
    "categoria": "ensayo_simce", "categoria_nombre": "Ensayo SIMCE", "revisar_doc": false,
    "calidad": {"marco": {"sistema": "SIMCE", "nivel_oficial": true}, "hallazgos_locales": [], "especificaciones": {}, "auditoria_ia": {}},
    "paso": "ia_clasifica", "estado": "ok", "detalle": "",
    "actualizado": "2026-12-25T10:12:00-03:00", "drive_id": "1AbC…",
    "bloques": 35, "por_aprobar": 35,
    "historial": [["2026-12-25T10:10:00-03:00", "computador", "Texto extraído: 12 páginas"]]
  }],
  "ia": [{"tarea": "clasificar", "modelo": "claude-haiku-4-5", "lotes": 4, "actividades": 160, "tokens": 21000, "rechazadas": 3}],
  "rechazos": [{"id": "…", "fecha": "…", "usuario": "correo@dominio", "motivo": "La clave E no es una alternativa"}],
  "catalogo": {"cursos": ["1° Básico"], "asignaturas": ["Matemática"], "categorias": [["ensayo_simce", "Ensayo SIMCE"]]}
}
```

`curso`, `asignatura`, `unidad`, `tipo`, `detalle` y `drive_id` pueden venir como `""`.

## `_sistema/revision.json` (actividades por aprobar)

```json
{
  "version": 1, "generado": "…",
  "oa": {"4° Básico|Matemática": {"OA 1": "Representar y describir números del 0 al 10 000…"}},
  "habilidades": {"4° Básico|Matemática": ["resolver problemas", "representar", "modelar", "argumentar", "procedimiento"]},
  "actividades": [{
    "id": "N-3fa91c20-12", "doc": "N-3fa91c20", "archivo": "Ensayo SIMCE.pdf",
    "curso": "4° Básico", "asignatura": "Matemática",
    "categoria": "ensayo_simce", "categoria_nombre": "Ensayo SIMCE",
    "referentes_extra": ["SIMCE: M4-NUM-01"], "visual_pendiente": false,
    "texto": "¿Cuál es el resultado…", "alternativas": [["A", "100"], ["B", "200"]],
    "oa": "OA 3", "habilidad": "resolver problemas", "nivel": "2", "clave": "B",
    "origen": {"oa": "ia", "clave": "ia"},
    "estado": "propuesto", "alertas": ["dibujos_word"], "observacion": "La alternativa C también podría ser correcta."
  }]
}
```

`origen.*` ∈ `persona`, `declarado`, `ia`, `catalogo`, `sugerido`, `pauta`, `""`. `estado` ∈ `propuesto`, `aprobado`, `descartado`.

`actividades` trae sólo lo que una persona debe mirar: claves puestas por la IA, OA dudosos, preguntas de alternativas
sin clave y observaciones. Primero lo importado; después, el banco que ya estaba separado. Tope: 600 a la vez.

## `_sistema/vistas/<doc>.json`

`{"<id actividad>": "<fragmento HTML con la actividad tal como se ve, imágenes incluidas como data URI>"}`.
Se pide sólo al abrir una actividad. Puede no existir: entonces se muestra `texto`.

## `_sistema/evaluacion.json` (sólo la ve quien administra)

```json
{
  "version": 1, "generado": "…",
  "simce": [{"curso": "4° Básico", "asignatura": "Matemática", "anio": 2025, "puntaje": 260, "nacional": 262, "gse": 260,
             "niveles": {"insuficiente": 42.5, "elemental": 35.0, "adecuado": 22.5},
             "historia": [{"anio": 2024, "puntaje": 257, "adecuado": 19.6}],
             "ejes": [{"eje": "Geometría", "valor": 5}]}],
  "dia": [{"curso": "8° Básico", "letra": "A", "asignatura": "Matemática", "estudiantes": 23,
           "niveles": {"I": 65.22, "II": 13.04, "III": 21.74}, "avanza": 25,
           "ejes": [{"eje": "Números", "logro": 46.0}],
           "oa": [{"oa": "OA 1", "logro": 52.2, "preguntas": 4}]}],
  "prioridades": [{"curso": "8° Básico", "asignatura": "Matemática", "oa": "OA 2", "descripcion": "…",
                   "logro": 31.2, "preguntas": 3, "actividades_banco": 0, "materiales": 4}]
}
```

`simce.ejes.valor` va de 0 a 10 (escala de la Agencia). `dia.avanza` es el % de estudiantes que subió de nivel entre el
diagnóstico y el cierre. `niveles` de SIMCE puede ser `null` (8° Historia no tiene estándares). `dia` y `prioridades` llegan vacías salvo que `config.json` tenga
`"dia_en_panel": true`. El DIA pide no comparar cursos entre sí:
el panel muestra cada curso por separado y no arma rankings.

## `_sistema/acciones/<fecha>-<azar>.json` (lo escribe el panel, uno por acción)

```json
{"id": "20261225T103000-ab12cd", "fecha": "…", "usuario": "correo@dominio", "tipo": "actividad",
 "actividad": "N-3fa91c20-12", "cambios": {"estado": "aprobado", "oa": "OA 3", "clave": "B", "habilidad": "…", "nivel": "2"}}

{"id": "…", "fecha": "…", "usuario": "…", "tipo": "archivo", "archivo": "N-3fa91c20",
 "accion": "ubicar", "curso": "4° Básico", "asignatura": "Matemática", "unidad": "Unidad 1", "categoria": "ensayo_simce"}
```

`accion` ∈ `ubicar`, `reintentar`, `descartar`, `liberar` (una persona confirma que un archivo apartado no tiene datos personales), `aprobar_doc` (aprueba el documento cuando tiene hallazgos críticos o veredicto `ajustar`/`rehacer`). `categoria` en `ubicar` es opcional. `cambios` lleva sólo lo que cambió. El computador aplica las acciones en orden de nombre,
publica los JSON y recién entonces mueve cada archivo a `acciones/aplicadas/`. Si rechaza una, el motivo va en `rechazos`. Mientras tanto, el panel muestra el cambio como «guardado».
