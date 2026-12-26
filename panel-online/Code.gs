/**
 * Panel en línea del importador de material docente.
 * El formato de los datos está en ../flujo/CONTRATO.md.
 *
 * Ojo: en Apps Script, toda función cuyo nombre NO termina en "_" puede ser
 * llamada desde el navegador. Por eso cada una de ellas revisa el rol.
 */

var RAIZ_POR_DEFECTO = '1Glwq7I7BMc8FINIfLqglivgJFJgKlYLl';
var ZONA = 'America/Santiago';
var MAX_BYTES = 35 * 1024 * 1024;
var EXTENSIONES = {
  pdf: 'application/pdf',
  docx: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
  doc: 'application/msword',
  pptx: 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
  xlsx: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
  odt: 'application/vnd.oasis.opendocument.text'
};
var RE_ID = /^[A-Za-z0-9.\-]+$/;
var LARGO_CAMBIOS = { estado: 20, oa: 40, clave: 500, habilidad: 120, nivel: 20 };
var ESTADOS_ACTIVIDAD = ['propuesto', 'aprobado', 'descartado'];
var ACCIONES_ARCHIVO = ['ubicar', 'reintentar', 'descartar', 'liberar', 'aprobar_doc'];

// Clave de la carpeta -> [clave de la carpeta madre, nombre]
var CARPETAS = [
  ['F_IMPORTACION', 'RAIZ', 'Importación'],
  ['F_POR_REVISAR', 'F_IMPORTACION', '1 Por revisar'],
  ['F_EN_PROCESO', 'F_IMPORTACION', '2 En proceso'],
  ['F_NECESITA', 'F_IMPORTACION', '3 Necesita revisión'],
  ['F_ERRORES', 'F_IMPORTACION', 'Errores'],
  ['F_DUPLICADOS', 'F_IMPORTACION', 'Duplicados'],
  ['F_PRIVADOS', 'F_IMPORTACION', 'Datos personales'],
  ['F_DESCARTADOS', 'F_IMPORTACION', 'Descartados'],
  ['F_SISTEMA', 'F_IMPORTACION', '_sistema'],
  ['F_ACCIONES', 'F_SISTEMA', 'acciones'],
  ['F_APLICADAS', 'F_ACCIONES', 'aplicadas'],
  ['F_VISTAS', 'F_SISTEMA', 'vistas'],
  ['F_ARCHIVOS', 'RAIZ', 'archivos']
];

function doGet() {
  return HtmlService.createHtmlOutputFromFile('index')
    .setTitle('Banco de Material · Importador')
    .addMetaTag('viewport', 'width=device-width, initial-scale=1');
}

/* ---------- Funciones que llama el panel ---------- */

function inicio() {
  var quien = quien_();
  if (!quien.rol) return { rol: '', usuario: quien.correo };
  var res = { rol: quien.rol, usuario: quien.correo };
  if (quien.rol !== 'admin') return res;

  var estado = leerJson_('F_SISTEMA', 'estado.json');
  if (estado) superponerArchivos_(estado, pendientes_());
  res.estado = estado;
  res.enEspera = enEspera_(estado);
  res.carpetaSubir = carpeta_('F_POR_REVISAR').getUrl();
  return res;
}

function revision() {
  exigir_(['admin', 'docente']);
  var datos = leerJson_('F_SISTEMA', 'revision.json');
  if (!datos) return null;
  superponerActividades_(datos, pendientes_());
  return datos;
}

function vista(docId) {
  exigir_(['admin', 'docente']);
  validarId_(docId);
  return leerJson_('F_VISTAS', docId + '.json') || {};
}

function evaluacion() {
  exigir_(['admin']);
  return leerJson_('F_SISTEMA', 'evaluacion.json');
}

function guardarAccion(accion) {
  var quien = exigir_(['admin', 'docente']);
  if (!esObjeto_(accion)) rechazar_('Acción no válida.');
  var limpia;
  if (accion.tipo === 'actividad') {
    limpia = accionActividad_(accion);
  } else if (accion.tipo === 'archivo') {
    if (quien.rol !== 'admin') rechazar_('No tienes permiso para hacer esto.');
    limpia = accionArchivo_(accion);
  } else {
    rechazar_('Tipo de acción no permitido.');
  }

  var ahora = new Date();
  var ms = ('0' + ahora.getMilliseconds().toString(36)).slice(-2);
  var registro = {
    id: Utilities.formatDate(ahora, ZONA, "yyyyMMdd'T'HHmmss") + '-' + ms +
        Utilities.getUuid().replace(/-/g, '').slice(0, 4),
    fecha: Utilities.formatDate(ahora, ZONA, "yyyy-MM-dd'T'HH:mm:ssXXX"),
    usuario: quien.correo,
    tipo: accion.tipo
  };
  Object.keys(limpia).forEach(function (k) { registro[k] = limpia[k]; });
  carpeta_('F_ACCIONES').createFile(registro.id + '.json', JSON.stringify(registro), 'application/json');
  return { id: registro.id, fecha: registro.fecha };
}

function subir(archivo) {
  exigir_(['admin']);
  if (!esObjeto_(archivo) || typeof archivo.base64 !== 'string' || typeof archivo.nombre !== 'string') {
    rechazar_('No llegó el archivo.');
  }
  var nombre = limpiarNombre_(archivo.nombre);
  var ext = (nombre.match(/\.([A-Za-z0-9]+)$/) || ['', ''])[1].toLowerCase();
  if (!EXTENSIONES.hasOwnProperty(ext)) {
    rechazar_('Ese tipo de archivo no se acepta. Usa PDF, Word, PowerPoint, Excel u ODT.');
  }
  var b64 = archivo.base64;
  if (!b64.length) rechazar_('El archivo está vacío.');
  var relleno = b64.slice(-2) === '==' ? 2 : (b64.slice(-1) === '=' ? 1 : 0);
  if (Math.floor(b64.length * 3 / 4) - relleno > MAX_BYTES) {
    rechazar_('El archivo pesa más de 35 MB. Súbelo directo a la carpeta de Drive.');
  }
  var blob = Utilities.newBlob(Utilities.base64Decode(b64), EXTENSIONES[ext], nombre);
  carpeta_('F_POR_REVISAR').createFile(blob);
  return { nombre: nombre };
}

/** Se ejecuta una vez desde el editor. Crea lo que falte y recuerda dónde está. */
function instalar() {
  exigir_(['admin']);
  var props = PropertiesService.getScriptProperties();
  var raizId = props.getProperty('RAIZ_ID') || RAIZ_POR_DEFECTO;
  var carpetas = { RAIZ: DriveApp.getFolderById(raizId) };
  var nuevas = { RAIZ_ID: raizId };
  CARPETAS.forEach(function (c) {
    carpetas[c[0]] = buscarCarpeta_(carpetas[c[1]], c[2]) || carpetas[c[1]].createFolder(c[2]);
    nuevas[c[0]] = carpetas[c[0]].getId();
  });
  props.setProperties(nuevas);
  if (props.getProperty('DOCENTES') === null) props.setProperty('DOCENTES', '');
  return 'Carpetas listas.';
}

/* ---------- Roles ---------- */

function quien_() {
  var correo = String(Session.getActiveUser().getEmail() || '').trim().toLowerCase();
  var dueno = String(Session.getEffectiveUser().getEmail() || '').trim().toLowerCase();
  var rol = '';
  if (correo && correo === dueno) {
    rol = 'admin';
  } else if (correo) {
    var lista = String(PropertiesService.getScriptProperties().getProperty('DOCENTES') || '')
      .split(',').map(function (s) { return s.trim().toLowerCase(); }).filter(Boolean);
    var dominio = correo.split('@')[1];
    var propio = dueno.split('@')[1];
    var todoElDominio = lista.indexOf('*') >= 0 && dominio === propio && propio !== 'gmail.com';
    if (lista.indexOf(correo) >= 0 || todoElDominio) rol = 'docente';
  }
  return { correo: correo, rol: rol };
}

function exigir_(roles) {
  var q = quien_();
  if (roles.indexOf(q.rol) < 0) rechazar_('No tienes permiso para hacer esto.');
  return q;
}

/* ---------- Validación ---------- */

function rechazar_(mensaje) {
  throw new Error(mensaje);
}

function esObjeto_(x) {
  return x !== null && typeof x === 'object' && !Array.isArray(x);
}

function validarId_(id) {
  if (typeof id !== 'string' || id.length > 120 || !RE_ID.test(id) || id.indexOf('..') >= 0) {
    rechazar_('Identificador no válido.');
  }
}

function accionActividad_(accion) {
  validarId_(accion.actividad);
  var cambios = accion.cambios;
  if (!esObjeto_(cambios) || !Object.keys(cambios).length) rechazar_('No hay cambios que guardar.');
  var limpios = {};
  Object.keys(cambios).forEach(function (k) {
    if (!LARGO_CAMBIOS.hasOwnProperty(k)) rechazar_('Campo no permitido: ' + String(k).slice(0, 30));
    var v = cambios[k];
    if (typeof v !== 'string') rechazar_('Valor no válido en ' + k + '.');
    v = v.trim();
    if (v.length > LARGO_CAMBIOS[k]) rechazar_('El texto de ' + k + ' es demasiado largo.');
    limpios[k] = v;
  });
  if (limpios.hasOwnProperty('estado') && ESTADOS_ACTIVIDAD.indexOf(limpios.estado) < 0) {
    rechazar_('Estado no válido.');
  }
  var datos = leerJson_('F_SISTEMA', 'revision.json');
  var existe = datos && (datos.actividades || []).some(function (a) { return a.id === accion.actividad; });
  if (!existe) rechazar_('Esa actividad ya no está en la lista. Recarga la página.');
  return { actividad: accion.actividad, cambios: limpios };
}

function accionArchivo_(accion) {
  validarId_(accion.archivo);
  if (ACCIONES_ARCHIVO.indexOf(accion.accion) < 0) rechazar_('Acción de archivo no permitida.');
  var estado = leerJson_('F_SISTEMA', 'estado.json');
  var existe = estado && (estado.archivos || []).some(function (a) { return a.id === accion.archivo; });
  if (!existe) rechazar_('Ese archivo ya no está en la lista. Recarga la página.');
  var res = { archivo: accion.archivo, accion: accion.accion };
  if (accion.accion !== 'ubicar') return res;

  var catalogo = estado.catalogo || {};
  res.curso = deCatalogo_(accion.curso, catalogo.cursos, 'curso');
  res.asignatura = deCatalogo_(accion.asignatura, catalogo.asignaturas, 'asignatura');
  res.unidad = nombreDeCarpeta_(accion.unidad === undefined ? '' : accion.unidad, 'unidad');
  if (accion.categoria !== undefined && accion.categoria !== '') {
    var cats = (catalogo.categorias || []).map(function (p) { return Array.isArray(p) ? p[0] : p; });
    res.categoria = deCatalogo_(accion.categoria, cats, 'categoria');
  }
  return res;
}

function deCatalogo_(valor, lista, campo) {
  var v = nombreDeCarpeta_(valor, campo);
  if (!v) rechazar_('Falta indicar ' + campo + '.');
  if (lista && lista.length && lista.indexOf(v) < 0) rechazar_('Ese valor de ' + campo + ' no está en la lista.');
  return v;
}

// El computador usa estos textos como nombres de carpeta.
function nombreDeCarpeta_(valor, campo) {
  if (typeof valor !== 'string') rechazar_('Valor no válido en ' + campo + '.');
  var v = valor.trim();
  if (v.length > 120 || /[\\\/\u0000-\u001f]/.test(v) || v.charAt(0) === '.') {
    rechazar_('Valor no válido en ' + campo + '.');
  }
  return v;
}

function limpiarNombre_(nombre) {
  var n = String(nombre).normalize('NFC')
    .replace(/^.*[\\\/]/, '')
    .replace(/[\u0000-\u001f\u007f\u200b-\u200f\u202a-\u202e\u2066-\u2069]/g, '')
    .replace(/[:*?"<>|]/g, ' ')
    .replace(/\s+/g, ' ')
    .replace(/^[.\s]+/, '')
    .trim();
  if (n.length > 150) {
    var ext = (n.match(/\.[A-Za-z0-9]{1,8}$/) || [''])[0];
    n = n.slice(0, 150 - ext.length).trim() + ext;
  }
  if (!n) rechazar_('El nombre del archivo no es válido.');
  return n;
}

/* ---------- Drive ---------- */

function carpeta_(clave) {
  var id = PropertiesService.getScriptProperties().getProperty(clave);
  if (!id) rechazar_('El panel aún no está instalado. Quien lo administra debe ejecutar "instalar".');
  return DriveApp.getFolderById(id);
}

// Compara en forma NFC: un Mac puede guardar las tildes de otra manera.
function buscarCarpeta_(madre, nombre) {
  var buscado = nombre.normalize('NFC');
  var it = madre.getFolders();
  while (it.hasNext()) {
    var f = it.next();
    if (f.getName().normalize('NFC') === buscado) return f;
  }
  return null;
}

/** Lee un JSON; si Drive dejó copias con el mismo nombre, usa la más reciente. */
function leerJson_(claveCarpeta, nombre) {
  var it = carpeta_(claveCarpeta).getFilesByName(nombre);
  var elegido = null;
  while (it.hasNext()) {
    var f = it.next();
    if (!elegido || f.getLastUpdated().getTime() > elegido.getLastUpdated().getTime()) elegido = f;
  }
  if (!elegido) return null;
  try {
    return JSON.parse(elegido.getBlob().getDataAsString('UTF-8'));
  } catch (e) {
    rechazar_('El computador está actualizando los datos. Intenta de nuevo en un minuto.');
  }
}

/**
 * Acciones que el computador aún no aplica, de la más antigua a la más nueva.
 * Una acción nunca cambia después de escrita, así que se puede recordar por su id de Drive.
 */
function pendientes_() {
  var archivos = [];
  var it = carpeta_('F_ACCIONES').getFiles();
  while (it.hasNext()) {
    var f = it.next();
    if (/\.json$/.test(f.getName())) archivos.push(f);
  }
  if (!archivos.length) return [];
  var cache = CacheService.getScriptCache();
  var claves = archivos.map(function (f) { return 'acc:' + f.getId(); });
  var guardadas = cache.getAll(claves) || {};
  var lista = [];
  archivos.forEach(function (f, i) {
    try {
      var texto = guardadas[claves[i]];
      if (!texto) {
        texto = f.getBlob().getDataAsString('UTF-8');
        JSON.parse(texto);
        if (texto.length < 20000) cache.put(claves[i], texto, 21600);
      }
      lista.push(JSON.parse(texto));
    } catch (e) {
      // Un archivo a medio escribir o dañado no debe botar el panel.
    }
  });
  return lista.sort(function (a, b) { return String(a.id) < String(b.id) ? -1 : 1; });
}

function superponerActividades_(datos, acciones) {
  var porId = {};
  (datos.actividades || []).forEach(function (a) { porId[a.id] = a; });
  acciones.forEach(function (x) {
    var a = x.tipo === 'actividad' && porId[x.actividad];
    if (!a) return;
    Object.keys(x.cambios || {}).forEach(function (k) {
      if (!LARGO_CAMBIOS.hasOwnProperty(k)) return;
      if (k !== 'estado' && a[k] !== x.cambios[k]) {
        a.origen = a.origen || {};
        a.origen[k] = 'persona';
      }
      a[k] = x.cambios[k];
    });
    a.porSincronizar = true;
  });
}

function superponerArchivos_(estado, acciones) {
  var porId = {};
  (estado.archivos || []).forEach(function (a) { porId[a.id] = a; });
  acciones.forEach(function (x) {
    var a = x.tipo === 'archivo' && porId[x.archivo];
    if (!a) return;
    if (x.accion === 'ubicar') {
      a.curso = x.curso;
      a.asignatura = x.asignatura;
      a.unidad = x.unidad;
      if (x.categoria) {
        a.categoria = x.categoria;
        var par = ((estado.catalogo && estado.catalogo.categorias) || []).filter(function (p) { return p[0] === x.categoria; })[0];
        if (par) a.categoria_nombre = par[1];
      }
    } else if (x.accion === 'aprobar_doc') {
      a.revisar_doc = false;
    }
    a.porSincronizar = x.accion;
  });
}

/** Archivos que ya están en "1 Por revisar" y el computador todavía no anota. */
function enEspera_(estado) {
  var vistos = {};
  ((estado && estado.archivos) || []).forEach(function (a) { if (a.drive_id) vistos[a.drive_id] = true; });
  var it = carpeta_('F_POR_REVISAR').getFiles();
  var lista = [];
  while (it.hasNext() && lista.length < 100) {
    var f = it.next();
    var nombre = f.getName();
    if (vistos[f.getId()] || nombre.charAt(0) === '.') continue;
    lista.push({ nombre: nombre, fecha: Utilities.formatDate(f.getDateCreated(), ZONA, "yyyy-MM-dd'T'HH:mm:ssXXX") });
  }
  return lista;
}
