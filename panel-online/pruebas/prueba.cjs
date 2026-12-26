// Ejecutar:  node pruebas/prueba.cjs   (sin instalar nada)
'use strict';
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const assert = require('assert/strict');

/* ---------- Dobles de Apps Script ---------- */
let contador = 0;
const carpetas = new Map();

function iterador(lista) {
  let i = 0;
  return { hasNext: () => i < lista.length, next: () => lista[i++] };
}
function nuevoArchivo(nombre, contenido) {
  const id = 'f' + (++contador);
  const fecha = new Date(Date.now() + contador);
  return {
    contenido, getId: () => id, getName: () => nombre, getDateCreated: () => fecha, getLastUpdated: () => fecha,
    getBlob: () => ({ getDataAsString: () => contenido })
  };
}
function nuevaCarpeta(nombre, id = 'c' + (++contador)) {
  const hijas = [], archivos = [];
  const c = {
    hijas, archivos,
    getId: () => id, getName: () => nombre, getUrl: () => 'https://drive.example/' + id,
    getFolders: () => iterador(hijas),
    createFolder: n => { const h = nuevaCarpeta(n); hijas.push(h); return h; },
    getFiles: () => iterador(archivos),
    getFilesByName: n => iterador(archivos.filter(a => a.getName() === n)),
    createFile: (a, contenido) => {
      const f = typeof a === 'string' ? nuevoArchivo(a, contenido) : nuevoArchivo(a.nombre, a.bytes);
      f.tipo = a.tipo;
      archivos.push(f);
      return f;
    }
  };
  carpetas.set(id, c);
  return c;
}

const raiz = nuevaCarpeta('Banco Material', 'RAIZ');
// Un Mac puede dejar el nombre con las tildes descompuestas: no debe duplicarse.
raiz.createFolder('Importación'.normalize('NFD'));

const props = new Map([['RAIZ_ID', 'RAIZ']]);
let usuario = '';
const DUENO = 'utp@colegio.cl';
const cache = new Map();

const contexto = {
  Session: {
    getActiveUser: () => ({ getEmail: () => usuario }),
    getEffectiveUser: () => ({ getEmail: () => DUENO })
  },
  PropertiesService: { getScriptProperties: () => ({
    getProperty: k => (props.has(k) ? props.get(k) : null),
    setProperty: (k, v) => props.set(k, v),
    setProperties: o => Object.entries(o).forEach(([k, v]) => props.set(k, v))
  }) },
  DriveApp: { getFolderById: id => { const c = carpetas.get(id); if (!c) throw new Error('No existe'); return c; } },
  CacheService: { getScriptCache: () => ({
    getAll: claves => Object.fromEntries(claves.filter(k => cache.has(k)).map(k => [k, cache.get(k)])),
    put: (k, v) => cache.set(k, v)
  }) },
  Utilities: {
    formatDate: (d, zona, formato) => {
      const iso = d.toISOString().slice(0, 19);
      return formato.startsWith('yyyyMMdd') ? iso.replace(/[-:]/g, '') : iso + '-00:00';
    },
    getUuid: () => require('crypto').randomUUID(),
    base64Decode: b => Buffer.from(b, 'base64'),
    newBlob: (bytes, tipo, nombre) => ({ bytes, tipo, nombre })
  },
  HtmlService: {}
};
vm.createContext(contexto);
vm.runInContext(fs.readFileSync(path.join(__dirname, '..', 'Code.gs'), 'utf8'), contexto, { filename: 'Code.gs' });
const gs = contexto;

/* ---------- Utilidades de prueba ---------- */
const como = correo => { usuario = correo; };
const plano = x => JSON.parse(JSON.stringify(x)); // los objetos vienen de otro contexto
let hechas = 0;
function prueba(nombre, fn) {
  try { fn(); hechas++; console.log('  ok  ' + nombre); }
  catch (e) { console.log('FALLA ' + nombre + '\n      ' + e.message); process.exitCode = 1; }
}
const rechaza = (fn, patron) => assert.throws(fn, e => (patron || /./).test(e.message));
const carpeta = clave => carpetas.get(props.get(clave));

/* ---------- Instalación ---------- */
prueba('sólo quien administra puede instalar', () => {
  como('otra@colegio.cl');
  rechaza(() => gs.instalar(), /permiso/);
});
como(DUENO);
gs.instalar();
prueba('instalar crea las carpetas y se puede repetir', () => {
  gs.instalar();
  assert.equal(raiz.hijas.length, 2, 'Importación y archivos, sin duplicados');
  assert.equal(carpeta('F_IMPORTACION').hijas.length, 8);
  assert.equal(carpeta('F_ACCIONES').getName(), 'acciones');
  assert.equal(props.get('DOCENTES'), '');
});

const estado = {
  version: 1, generado: '2026-12-25T10:30:00-03:00', pasos: [],
  archivos: [{ id: 'N-1', nombre: 'a.pdf', curso: '', asignatura: '', paso: 'clasificado', estado: 'espera_persona', drive_id: '', revisar_doc: true }],
  ia: [], catalogo: { cursos: ['4° Básico'], asignaturas: ['Matemática'], categorias: [['ensayo_simce', 'Ensayo SIMCE'], ['guia_ejercicios', 'Guía de ejercicios']] }
};
const revision = { version: 1, oa: {}, habilidades: {}, actividades: [
  { id: 'N-1-1', doc: 'N-1', estado: 'propuesto', oa: 'OA 1', clave: 'A', origen: { oa: 'ia', clave: 'ia' } }
] };
carpeta('F_SISTEMA').createFile('estado.json', JSON.stringify(estado));
carpeta('F_SISTEMA').createFile('revision.json', JSON.stringify(revision));
carpeta('F_SISTEMA').createFile('evaluacion.json', JSON.stringify({ version: 1, simce: [] }));
carpeta('F_VISTAS').createFile('N-1.json', JSON.stringify({ 'N-1-1': '<p>hola</p>' }));

const aprobar = { tipo: 'actividad', actividad: 'N-1-1', cambios: { estado: 'aprobado', oa: 'OA 3' } };
const ubicar = { tipo: 'archivo', archivo: 'N-1', accion: 'ubicar', curso: '4° Básico', asignatura: 'Matemática', unidad: 'Unidad 1' };
const pdf = { nombre: 'guia.pdf', base64: Buffer.from('%PDF-1').toString('base64'), tipoMime: 'text/html' };
const nAcciones = () => carpeta('F_ACCIONES').archivos.length;

/* ---------- Roles ---------- */
for (const [quien, correo] of [['sin rol', 'otra@colegio.cl'], ['sin correo', ''], ['de fuera', 'x@otro.cl']]) {
  prueba(quien + ': no ve ni hace nada', () => {
    como(correo);
    assert.deepEqual(Object.keys(gs.inicio()).sort(), ['rol', 'usuario']);
    assert.equal(gs.inicio().rol, '');
    [() => gs.revision(), () => gs.vista('N-1'), () => gs.evaluacion(), () => gs.guardarAccion(aprobar),
      () => gs.subir(pdf), () => gs.instalar()].forEach(f => rechaza(f, /permiso/));
    assert.equal(nAcciones(), 0);
  });
}
prueba('"*" incluye sólo al dominio del colegio', () => {
  props.set('DOCENTES', '*');
  como('cualquiera@colegio.cl'); assert.equal(gs.inicio().rol, 'docente');
  como('x@otro.cl'); assert.equal(gs.inicio().rol, '');
  como(''); assert.equal(gs.inicio().rol, '');
});
props.set('DOCENTES', ' Profe@Colegio.cl , otro@colegio.cl');

prueba('docente: puede revisar y aprobar', () => {
  como('profe@colegio.cl');
  assert.equal(gs.inicio().rol, 'docente');
  assert.equal(gs.revision().actividades.length, 1);
  assert.equal(gs.vista('N-1')['N-1-1'], '<p>hola</p>');
});
prueba('docente: no recibe el estado ni la carpeta de subida', () => {
  como('profe@colegio.cl');
  assert.deepEqual(Object.keys(gs.inicio()).sort(), ['rol', 'usuario']);
});
prueba('docente: no puede subir, ver resultados, mover archivos ni instalar', () => {
  como('profe@colegio.cl');
  rechaza(() => gs.subir(pdf), /permiso/);
  rechaza(() => gs.evaluacion(), /permiso/);
  for (const accion of ['ubicar', 'reintentar', 'descartar', 'aprobar_doc']) {
    rechaza(() => gs.guardarAccion({ ...ubicar, accion }), /permiso/);
  }
  rechaza(() => gs.instalar(), /permiso/);
  assert.equal(nAcciones(), 0);
});

/* ---------- Validación ---------- */
prueba('rechaza acciones inválidas sin escribir nada', () => {
  como(DUENO);
  [null, 'x', [], {}, { tipo: 'borrar' }, { ...aprobar, actividad: '../x' }, { ...aprobar, actividad: 'a b' },
    { ...aprobar, actividad: 'N-9-9' }, { ...aprobar, cambios: {} }, { ...aprobar, cambios: { texto: 'x' } },
    { ...aprobar, cambios: JSON.parse('{"__proto__":"x"}') }, { ...aprobar, cambios: { estado: 'listo' } },
    { ...aprobar, cambios: { clave: 'x'.repeat(501) } }, { ...aprobar, cambios: { oa: 3 } },
    { ...ubicar, accion: 'borrar' }, { ...ubicar, archivo: 'N-9' }, { ...ubicar, curso: '' },
    { ...ubicar, curso: '13° Básico' }, { ...ubicar, unidad: '../../fuera' }, { ...ubicar, unidad: 'a/b' },
    { ...ubicar, categoria: 'inexistente' }
  ].forEach(a => assert.throws(() => gs.guardarAccion(a), undefined, JSON.stringify(a)));
  rechaza(() => gs.vista('../estado'), /no válido/);
  rechaza(() => gs.vista('a/b'), /no válido/);
  assert.equal(nAcciones(), 0);
});
prueba('usuario, fecha e id los pone el servidor', () => {
  como('profe@colegio.cl');
  gs.guardarAccion({ ...aprobar, usuario: 'falso@x.cl', fecha: '1999', id: '../x', extra: 1 });
  const archivo = carpeta('F_ACCIONES').archivos[0];
  const a = JSON.parse(archivo.contenido);
  assert.equal(a.usuario, 'profe@colegio.cl');
  assert.match(a.id, /^\d{8}T\d{6}-[0-9a-z]{6}$/);
  assert.equal(archivo.getName(), a.id + '.json');
  assert.notEqual(a.fecha, '1999');
  assert.equal(a.extra, undefined);
  assert.deepEqual(a.cambios, { estado: 'aprobado', oa: 'OA 3' });
});
prueba('lo pendiente se muestra como guardado al recargar', () => {
  como('profe@colegio.cl');
  const a = plano(gs.revision()).actividades[0];
  assert.equal(a.estado, 'aprobado');
  assert.equal(a.oa, 'OA 3');
  assert.equal(a.origen.oa, 'persona');
  assert.equal(a.origen.clave, 'ia');
  assert.equal(a.porSincronizar, true);
  como(DUENO);
  gs.guardarAccion({ ...ubicar, categoria: 'ensayo_simce' });
  const f = plano(gs.inicio()).estado.archivos[0];
  assert.equal(f.curso, '4° Básico');
  assert.equal(f.categoria, 'ensayo_simce');
  assert.equal(f.categoria_nombre, 'Ensayo SIMCE');
  assert.equal(f.porSincronizar, 'ubicar');
  gs.guardarAccion({ tipo: 'archivo', archivo: 'N-1', accion: 'aprobar_doc' });
  const f2 = plano(gs.inicio()).estado.archivos[0];
  assert.equal(f2.revisar_doc, false);
  assert.equal(f2.porSincronizar, 'aprobar_doc');
});
prueba('un archivo de acción dañado no bota el panel', () => {
  como(DUENO);
  carpeta('F_ACCIONES').createFile('zzz.json', '{a medias');
  assert.equal(gs.revision().actividades.length, 1);
});

/* ---------- Subida ---------- */
prueba('sube con nombre limpio y tipo decidido por el servidor', () => {
  como(DUENO);
  const r = gs.subir({ ...pdf, nombre: '../../..\\ .Guía: "final"?.PDF' });
  assert.equal(r.nombre, 'Guía final .PDF');
  const f = carpeta('F_POR_REVISAR').archivos[0];
  assert.equal(f.tipo, 'application/pdf');
  assert.deepEqual(plano(gs.inicio()).enEspera.map(x => x.nombre), ['Guía final .PDF']);
});
prueba('rechaza extensiones, archivos vacíos y pesos no permitidos', () => {
  como(DUENO);
  const antes = carpeta('F_POR_REVISAR').archivos.length;
  for (const nombre of ['virus.exe', 'pagina.html', 'sin_extension', 'foto.pdf.jpg', 'x.constructor', '...']) {
    rechaza(() => gs.subir({ ...pdf, nombre }));
  }
  rechaza(() => gs.subir({ ...pdf, base64: '' }), /vacío/);
  rechaza(() => gs.subir({ ...pdf, base64: 'A'.repeat(Math.ceil((35 * 1024 * 1024 + 10) / 3) * 4) }), /35 MB/);
  rechaza(() => gs.subir(null));
  assert.equal(carpeta('F_POR_REVISAR').archivos.length, antes);
});

/* ---------- Superficie expuesta ---------- */
prueba('toda función llamable desde el navegador es una de las previstas', () => {
  const codigo = fs.readFileSync(path.join(__dirname, '..', 'Code.gs'), 'utf8');
  const publicas = [...codigo.matchAll(/^function\s+([A-Za-z0-9_]+)/gm)].map(m => m[1]).filter(n => !n.endsWith('_'));
  assert.deepEqual(publicas.sort(), ['doGet', 'evaluacion', 'guardarAccion', 'inicio', 'instalar', 'revision', 'subir', 'vista']);
});

console.log(process.exitCode ? '\nHay pruebas que fallan.' : '\nTodo bien: ' + hechas + ' pruebas.');
