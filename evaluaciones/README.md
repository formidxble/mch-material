# Evaluaciones DIA y SIMCE

Esta carpeta contiene scripts locales (sin uso de IA ni tokens) para leer los informes DIA y generar un **panel interactivo privado** que cruza los resultados SIMCE y DIA con el catálogo curricular MINEDUC, los Estándares de Aprendizaje, los materiales de Drive y el banco local de bloques.

## Uso rápido

1. Haz doble clic en [abrir.command](abrir.command) (o ejecútalo desde terminal) para regenerar y abrir el panel completo en tu navegador:
   ```bash
   python3 evaluaciones/panel.py --abrir
   ```
2. Para volver a leer una carpeta con nuevos informes PDF del DIA (omite automáticamente las páginas con nombres de estudiantes):
   ```bash
   python3 evaluaciones/leer_dia.py "<carpeta con los informes DIA>"
   ```
3. Para generar la versión compacta (optimizada para vista incrustada en T3 Code):
   ```bash
   python3 evaluaciones/panel.py --t3
   ```
4. Para actualizar los archivos públicos del sitio web (`public/data/evaluacion-dia-simce.json` y `public/evaluaciones/index.html`, sin claves ni datos personales):
   ```bash
   python3 evaluaciones/panel.py --publico
   ```

## Dónde se guardan los archivos privados

Por seguridad, los datos y los paneles HTML generados **nunca** se escriben dentro de este repositorio público:

- Datos leídos del DIA: `../mch-bloques-privado/evaluaciones/dia.json`
- Panel completo offline e imprimible: `../mch-bloques-privado/evaluaciones/panel-dia-simce.html`
- Resumen interactivo compacto: `../mch-bloques-privado/evaluaciones/panel-resumen-t3.html`

El script `panel.py` bloquea la escritura dentro del repositorio `mch-material` y `.gitignore` excluye `evaluaciones/panel-*.html` y `public/data/simce-2025.json`.

## Regla metodológica del DIA

El DIA es una evaluación formativa para cada curso: el panel ordena siempre los cursos por nivel escolar (`1° Básico` a `2° Medio`), letra (`A`, `B`, `C`) y asignatura, y **no** arma rankings ni compara secciones paralelas entre sí.

## Pruebas

```bash
python3 -m unittest evaluaciones/test_panel.py -v
```
