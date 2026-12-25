# Panel en línea del importador

Una página web para ver cómo avanzan los archivos, subir guías y pruebas, aprobar actividades y mirar resultados.
Funciona en computador y teléfono. Los datos quedan en tu Google Drive.

## Antes de empezar

Usa la **cuenta institucional del colegio**, y que sea una que pueda editar la carpeta principal del banco en Drive
(la que antes se llamaba «Banco Material»). Esa cuenta será **quien administra**: la única que ve todo.

## Instalar (una sola vez, unos 10 minutos)

1. Entra a <https://script.google.com> y pulsa **Nuevo proyecto**.
2. Arriba, cambia el nombre «Proyecto sin título» por `Panel Banco de Material`.
3. Verás un archivo llamado `Código.gs`. Borra lo que trae y pega **todo** el contenido de `Code.gs`.
4. Junto a «Archivos», pulsa **+** → **HTML**. Ponle de nombre `index` (sin `.html`).
   Borra lo que trae y pega todo el contenido de `index.html`.
5. A la izquierda, abre **Configuración del proyecto** (la rueda) y marca
   **Mostrar el archivo de manifiesto «appsscript.json» en el editor**.
6. Vuelve al **Editor**, abre `appsscript.json`, borra todo y pega el contenido del `appsscript.json` de esta carpeta.
7. Pulsa **Guardar** (el disquete).
8. Abre `Código.gs`. Arriba, en la lista de funciones, elige **instalar** y pulsa **Ejecutar**.
9. Google pedirá permiso para usar tu Drive y saber tu correo. Acepta.
   Cuando abajo diga que la ejecución terminó, las carpetas están listas.
10. Arriba a la derecha: **Implementar** → **Nueva implementación**. En la rueda elige **Aplicación web**.
    - **Ejecutar como:** Yo.
    - **Quién tiene acceso:** Cualquier usuario de tu organización.
11. Pulsa **Implementar** y copia la dirección que termina en `/exec`. Esa es la dirección del panel.
    Guárdala en los favoritos.

No copies `demo.js` ni la carpeta `pruebas`: sólo sirven para probar.

**Si la carpeta principal es otra:** antes del paso 8, en **Configuración del proyecto** → **Propiedades de la secuencia de comandos**,
agrega `RAIZ_ID` con el identificador de la carpeta (lo que va después de `/folders/` en su dirección).

## Dar acceso a docentes

En **Configuración del proyecto** → **Propiedades de la secuencia de comandos**, edita `DOCENTES`:

- Varios correos separados por comas: `ana@colegio.cl, luis@colegio.cl`
- Un asterisco `*`: cualquier persona con correo del colegio.
- Vacío: sólo entra quien administra.

Guarda. El cambio es inmediato. Para quitar acceso, borra el correo.

Un docente **sólo** puede revisar actividades y aprobarlas, corregirlas o descartarlas.
No puede subir archivos, moverlos ni ver los resultados.

No hace falta compartirles la carpeta de Drive. Tampoco les des acceso de edición al proyecto de Apps Script.

## Actualizar el panel

1. En script.google.com, abre el proyecto y reemplaza el contenido de los archivos que cambiaron.
2. Guarda.
3. **Implementar** → **Gestionar implementaciones** → lápiz → en **Versión** elige **Nueva versión** → **Implementar**.

Así la dirección del panel **no cambia**. Si usas «Nueva implementación», saldrá una dirección distinta.

## Cómo se usa

- **Avance:** lo primero es lo que necesita tu atención. Si arriba dice que el computador parece apagado,
  el último dato tiene más de un día: enciéndelo y espera a que Drive se ponga al día.
- **Subir:** hasta 35 MB por archivo. Los más grandes, o carpetas completas, déjalos directo en «1 Por revisar».
  **Nunca subas documentos con datos de estudiantes.**
- **Aprobar:** con teclado, `A` aprueba, `C` corrige, `D` descarta, `Z` deshace y las flechas cambian de actividad.
- **Resultados:** SIMCE, DIA y los OA que conviene reforzar.

«Guardado, por sincronizar» significa que tu cambio está guardado y el computador aún no lo aplica.

## Problemas comunes

| Mensaje | Qué hacer |
|---|---|
| No tienes acceso | Agrega el correo en `DOCENTES`, o entra con la cuenta correcta. Con varias cuentas abiertas, prueba en una ventana privada. |
| El panel aún no está instalado | Repite el paso 8. |
| El computador está actualizando los datos | Espera un minuto y recarga. |

## Probar sin instalar (para quien programa)

- `node pruebas/prueba.cjs` revisa los permisos y las validaciones.
- Abre `index.html` en el navegador: usa datos inventados de `demo.js`.
  Puedes agregar al final de la dirección `#rol=docente`, `#datos=viejo`, `#datos=vacio` o `#datos=error`.
