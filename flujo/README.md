# Importador de material

Lleva cada guía o prueba nueva desde «1 Por revisar» hasta el banco. El computador hace casi todo gratis; la IA sólo ve lo que necesita criterio;
una persona aprueba lo delicado.

| Paso | Quién | Qué pasa |
|---|---|---|
| Recibido | computador | Detecta repetidos por contenido, aunque tengan otro nombre |
| Texto extraído | computador | Lee Word, PDF y PDF escaneado. Si hay RUT, diagnósticos o listas de estudiantes, lo aparta |
| Curso, asignatura y categoría | computador | Por carpeta, nombre y encabezado (11 categorías: SIMCE, PAES, guías, autoaprendizaje, taller, rúbrica…). Si no se reconoce, pregunta a la IA |
| Separado en actividades | computador | Cada pregunta queda como una pieza reutilizable |
| Chequeo automático | computador | Refina categoría por estructura y corre validaciones según tipo (opciones SIMCE/PAES, formatos PSU obsoletos, autosuficiencia, puntajes, pauta incrustada) |
| OA / Marco y habilidad | IA pequeña | 40 actividades por lote, 80 con OpenAI (OA MINEDUC 1°B–4°M/Electivos, cruce SIMCE o ejes DEMRE PAES) |
| Revisión de ítems | IA mediana, otra distinta | Resuelve de nuevo sin ver la clave. En ensayos SIMCE/PAES audita todos los ítems SM con modo psicométrico |
| Revisión pedagógica | IA mediana | 10 fichas de documento por lote: evalúa alineación, progresión, autosuficiencia o criterios según categoría (`apto`, `ajustar`, `rehacer`) |
| Aprobación docente | persona | Claves puestas por la IA, OA/marco dudosos, visuales pendientes, observaciones y documentos `ajustar`/`rehacer` o con hallazgos críticos |
| En el banco | computador | El archivo queda en `archivos/curso/asignatura/unidad` |

## Uso diario

1. Deja los archivos en la carpeta de Drive `Importación/1 Por revisar`, o súbelos en el panel desde cualquier computador.
2. En este Mac, abre `flujo/abrir.command` con doble clic y deja la ventana abierta. Procesa lo nuevo y actualiza el panel cada minuto.
3. Cuando quieras que la IA avance:
   ```
   python3 flujo/flujo.py ia clasificar --modelo haiku --lotes 5
   python3 flujo/flujo.py ia revisar --modelo sonnet --lotes 5
   python3 flujo/flujo.py ia auditar --modelo sonnet --lotes 3
   python3 flujo/flujo.py ia revisar --modelo terra --lotes 10     (OpenAI, con Codex instalado: astra, sol, terra o luna)
   ```
   O pídele a cualquier IA que abra este proyecto: «sigue AGENTS.md y haz 5 lotes de clasificar».

Si el Mac está apagado, los archivos esperan. No se pierde nada.

**Para que la IA avance sola** mientras la ventana está abierta, agrega en `~/Library/Application Support/mch-flujo/config.json`:
`"ia": {"tareas": {"ubicar": "haiku", "clasificar": "haiku", "revisar": "sonnet", "auditar": "sonnet"}, "lotes_por_vuelta": 1}`. Usa los límites de tu plan.

## Una carpeta grande del computador

```
python3 flujo/flujo.py traer "~/Downloads/carpeta" --simular      muestra qué es nuevo y qué está repetido
python3 flujo/flujo.py traer "~/Downloads/carpeta" --limite 100   copia los primeros 100 nuevos
```
Los originales no se tocan, y lo repetido no se copia.

## Si algo sale mal

- `python3 flujo/flujo.py deshacer 5` devuelve los últimos 5 archivos movidos. Nunca se borra nada.
- `python3 flujo/flujo.py reformatear --simular` muestra qué ejercicios con partes a), b), c) están guardados como selección múltiple; sin `--simular` los corrige.
- `python3 flujo/flujo.py claves-fichas` usa la clave oficial que trae la ficha de cada pregunta; si la IA obtuvo otra, deja el aviso «Clave por confirmar». También acepta `--simular`.
- `python3 flujo/flujo.py rehacer-fichas --simular` muestra los documentos hechos con fichas de ítem (descripción, ítem y fundamentación) que están guardados con las explicaciones como si fueran preguntas; sin `--simular` los vuelve a separar y conserva lo ya clasificado.
- Un archivo en `Errores` se puede reintentar desde el panel.
- Un archivo en `Datos personales` que en realidad no los tiene se libera desde el panel.

## Dónde queda cada cosa

- Avance del proceso: `~/Library/Application Support/mch-flujo/flujo.sqlite` (sólo en este Mac).
- Actividades, claves y decisiones: `../mch-bloques-privado` (iCloud, fuera de GitHub).
- Lo que ve el panel: `Importación/_sistema` en Drive.

Quien pueda leer la carpeta del banco en Drive también puede abrir `Importación`. Por eso los resultados DIA no se envían al panel
hasta que agregues `"dia_en_panel": true` en `config.json`. Antes, deja `Importación` sin compartir con otras personas.

`python3 flujo/flujo.py --help` muestra todos los comandos. `python3 flujo/medir_modelos.py haiku sonnet` compara modelos con preguntas de clave conocida.
