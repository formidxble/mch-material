/* Datos INVENTADOS para probar index.html en un computador. No se sube a Apps Script.
 * Opciones en la dirección: index.html#s=aprobar&rol=docente&datos=viejo
 *   rol:   admin | docente | ninguno
 *   datos: viejo | vacio | error
 *   s:     subir | aprobar | resultados    abre: id de archivo    editar: 1
 */
(function () {
  'use strict';
  var op = {};
  location.hash.slice(1).split('&').forEach(function (p) { var x = p.split('='); if (x[0]) op[x[0]] = x[1] || '1'; });

  function hace(horas) { return new Date(Date.now() - horas * 3600000).toISOString(); }
  var generado = hace(op.datos === 'viejo' ? 50 : 3);

  var pasos = [
    ['registrado', 'Recibido', 'computador'], ['leido', 'Texto extraído', 'computador'],
    ['clasificado', 'Curso, asignatura y categoría', 'computador'], ['separado', 'Separado en actividades', 'computador'],
    ['verificado', 'Chequeo automático', 'computador'], ['ia_clasifica', 'OA / Marco y habilidad', 'ia'],
    ['ia_revisa', 'Revisión de ítems', 'ia'], ['ia_pedagogica', 'Revisión pedagógica', 'ia'],
    ['persona', 'Aprobación docente', 'persona'], ['listo', 'En el banco', 'computador']
  ].map(function (p) { return { id: p[0], nombre: p[1], quien: p[2] }; });

  var categorias = [
    ['ensayo_simce', 'Ensayo SIMCE'], ['ensayo_paes', 'Ensayo PAES'], ['diagnostico', 'Diagnóstico / DIA'],
    ['evaluacion_aula', 'Evaluación de aula'], ['guia_aprendizaje', 'Guía de aprendizaje'],
    ['guia_ejercicios', 'Guía de ejercicios'], ['autoaprendizaje', 'Material de autoaprendizaje'],
    ['guia_estudio', 'Guía de estudio / Lectura'], ['taller_proyecto', 'Taller / Proyecto / Formativa'],
    ['instrumento_correccion', 'Pauta / Rúbrica'], ['no_estudiantil', 'Planificación / PPT / Gestión']
  ];
  var nomCat = {};
  categorias.forEach(function (c) { nomCat[c[0]] = c[1]; });

  function archivo(id, nombre, curso, asig, paso, estado, detalle, horas, bloques, porAprobar, extra) {
    var cat = /Ensayo/.test(nombre) ? 'ensayo_simce' : /Prueba/.test(nombre) ? 'evaluacion_aula' : /Taller/.test(nombre) ? 'taller_proyecto' : 'guia_aprendizaje';
    return Object.assign({ id: id, nombre: nombre, curso: curso, asignatura: asig, unidad: '', tipo: /Ensayo|Prueba/.test(nombre) ? 'Evaluación' : 'Guía',
      categoria: cat, categoria_nombre: nomCat[cat] || '', revisar_doc: false,
      calidad: { marco: {}, hallazgos_locales: [], especificaciones: {}, auditoria_ia: {} },
      paso: paso, estado: estado, detalle: detalle, actualizado: hace(horas), drive_id: 'demo' + id, bloques: bloques, por_aprobar: porAprobar,
      historial: [[hace(horas + 2), 'computador', 'Archivo recibido'], [hace(horas), 'computador', 'Texto extraído: 4 páginas']] }, extra || {});
  }
  var archivos = [
    archivo('N-demo0001', 'Ensayo de ejemplo números.docx', '4° Básico', 'Matemática', 'persona', 'espera_persona', '', 4, 4, 4, {
      revisar_doc: true,
      calidad: {
        marco: { sistema: 'SIMCE', nivel_oficial: true },
        hallazgos_locales: [{ categoria: 'formato_simce', severidad: 'moderado', titulo: '1 pregunta no tiene 4 alternativas (estándar SIMCE)', evidencia: 'P3', regla: 'opciones_no_simce' }],
        especificaciones: { actividades: 4, sm: 3, niveles: { '1': 1, '2': 2, '3': 1 }, visuales_pendientes: 1, alertas_balance: [] },
        auditoria_ia: { veredicto: 'ajustar', aspectos: ['progresion_niveles'], observacion: 'Verificar ítem con imagen y confirmar formato de 4 alternativas.' }
      }
    }),
    archivo('N-demo0002', 'Guía de ejemplo comprensión lectora.docx', '6° Básico', 'Lenguaje y Comunicación', 'persona', 'espera_persona', '', 5, 2, 2),
    archivo('N-demo0003', 'escaneo_sin_nombre_0034.pdf', '', '', 'clasificado', 'espera_persona', 'No se pudo saber el curso ni la asignatura.', 6, 0, 0, { categoria: '', categoria_nombre: '' }),
    archivo('N-demo0004', 'Prueba de ejemplo dañada.pdf', '2° Básico', 'Matemática', 'leido', 'error', 'El PDF está dañado y no se pudo leer.', 7, 0, 0),
    archivo('N-demo0005', 'Guía de ejemplo fracciones.docx', '5° Básico', 'Matemática', 'ia_clasifica', 'ok', '', 3, 12, 12, { categoria: 'guia_ejercicios', categoria_nombre: nomCat.guia_ejercicios }),
    archivo('N-demo0006', 'Taller de ejemplo ecosistemas.pptx', '6° Básico', 'Ciencias Naturales', 'ia_revisa', 'ok', '', 9, 8, 0),
    archivo('N-demo0007', 'Guía de ejemplo sumas.docx', '2° Básico', 'Matemática', 'listo', 'ok', '', 30, 10, 0),
    archivo('N-demo0008', 'Guía de ejemplo restas.docx', '2° Básico', 'Matemática', 'listo', 'ok', '', 31, 9, 0),
    archivo('N-demo0009', 'Copia de Guía de ejemplo sumas.docx', '2° Básico', 'Matemática', 'registrado', 'duplicado', 'Igual a «Guía de ejemplo sumas.docx».', 12, 0, 0),
    archivo('N-demo0010', 'Lista de ejemplo.xlsx', '', '', 'leido', 'privado', 'Parece una lista con datos de estudiantes.', 13, 0, 0, { categoria: '', categoria_nombre: '' }),
    archivo('N-demo0011', 'Guía de ejemplo historia.pdf', '8° Básico', 'Historia, Geografía y Ciencias Sociales', 'verificado', 'ok', '', 3, 0, 0),
    archivo('N-demo0012', 'Guía autónoma de ejemplo.docx', '7° Básico', 'Matemática', 'ia_pedagogica', 'ok', '', 2, 6, 0, { categoria: 'autoaprendizaje', categoria_nombre: nomCat.autoaprendizaje })
  ];

  var estado = {
    version: 1, generado: generado, pasos: pasos, archivos: archivos,
    ia: [{ tarea: 'clasificar', modelo: 'claude-haiku-4-5', lotes: 4, actividades: 160, tokens: 21000, rechazadas: 3 },
      { tarea: 'revisar', modelo: 'claude-sonnet-5-5', lotes: 2, actividades: 60, tokens: 34500, rechazadas: 0 },
      { tarea: 'auditar', modelo: 'claude-sonnet-5-5', lotes: 1, actividades: 10, tokens: 12400, rechazadas: 0 }],
    rechazos: [{ id: 'demo-r1', fecha: hace(5), usuario: 'docente@ejemplo.cl', motivo: 'La clave E no es una alternativa' }],
    catalogo: { cursos: ['1° Básico', '2° Básico', '3° Básico', '4° Básico', '5° Básico', '6° Básico', '7° Básico', '8° Básico'],
      asignaturas: ['Ciencias Naturales', 'Historia, Geografía y Ciencias Sociales', 'Lenguaje y Comunicación', 'Matemática'],
      categorias: categorias }
  };

  var mate = '4° Básico|Matemática', leng = '6° Básico|Lenguaje y Comunicación';
  function actividad(n, texto, alts, oa, hab, clave, extra) {
    return Object.assign({ id: 'N-demo0001-' + n, doc: 'N-demo0001', archivo: 'Ensayo de ejemplo números.docx', curso: '4° Básico',
      asignatura: 'Matemática', categoria: 'ensayo_simce', categoria_nombre: 'Ensayo SIMCE', referentes_extra: ['SIMCE: M4-NUM-01'],
      visual_pendiente: false, texto: texto, alternativas: alts, oa: oa, habilidad: hab, nivel: '2', clave: clave,
      origen: { oa: 'ia', clave: 'ia' }, estado: 'propuesto', alertas: [], observacion: '' }, extra || {});
  }
  var revision = {
    version: 1, generado: generado,
    oa: {}, habilidades: {},
    actividades: [
      actividad(1, '¿Cuál es el número que está formado por 3 unidades de mil, 4 centenas y 7 unidades?', [['A', '347'], ['B', '3407'], ['C', '3470'], ['D', '30407']],
        'OA 1', 'representar', 'B', { alertas: ['dibujos_word'], observacion: 'Revisa que el dibujo de bloques coincida con el enunciado.' }),
      actividad(2, '¿Cuánto es 245 + 138?', [['A', '373'], ['B', '383'], ['C', '483']], 'OA 3', 'procedimiento', 'B', { origen: { oa: 'ia', clave: 'pauta' } }),
      actividad(3, 'Explica con tus palabras cómo redondeas 2 781 a la centena más cercana.', [], 'OA 2', 'argumentar', '', {}),
      actividad(4, 'En una caja hay 6 filas de 8 lápices. ¿Cuántos lápices hay?', [['A', '14'], ['B', '48'], ['C', '68']], 'OA 5', 'resolver problemas', 'B', {}),
      actividad(1, 'Lee el texto. ¿Cuál es la idea principal del primer párrafo?', [['A', 'El viaje'], ['B', 'La familia'], ['C', 'El clima']],
        'OA 4', 'interpretar', 'A', { id: 'N-demo0002-1', doc: 'N-demo0002', archivo: 'Guía de ejemplo comprensión lectora.docx', curso: '6° Básico', asignatura: 'Lenguaje y Comunicación', categoria: 'guia_aprendizaje', categoria_nombre: 'Guía de aprendizaje', referentes_extra: [] })
    ]
  };
  revision.oa[mate] = {
    'OA 1': 'Representar y describir números del 0 al 10 000: contándolos de 10 en 10, de 100 en 100 y de 1 000 en 1 000.',
    'OA 2': 'Describir y aplicar estrategias de cálculo mental para las multiplicaciones hasta 10 × 10.',
    'OA 3': 'Demostrar que comprenden la adición y la sustracción de números hasta 1 000.',
    'OA 5': 'Demostrar que comprenden la multiplicación de números de tres dígitos por un dígito.'
  };
  revision.oa[leng] = { 'OA 4': 'Analizar aspectos relevantes de narraciones leídas para profundizar su comprensión.' };
  revision.habilidades[mate] = ['resolver problemas', 'representar', 'modelar', 'argumentar', 'procedimiento'];
  revision.habilidades[leng] = ['localizar', 'interpretar', 'reflexionar'];

  var bloques = '<svg xmlns="http://www.w3.org/2000/svg" width="260" height="70"><g fill="#bcc9ff" stroke="#1a34b8">' +
    '<rect x="5" y="5" width="60" height="60"/><rect x="72" y="5" width="60" height="60"/><rect x="139" y="5" width="60" height="60"/><rect x="215" y="5" width="12" height="60"/></g></svg>';
  var vistas = { 'N-demo0001': {
    // El script y el onerror son una trampa de prueba: el marco no debe ejecutarlos.
    'N-demo0001-1': '<p><b>1.</b> ¿Cuál es el número que está formado por 3 unidades de mil, 4 centenas y 7 unidades?</p>' +
      '<img alt="Bloques" src="data:image/svg+xml;charset=utf-8,' + encodeURIComponent(bloques) + '">' +
      '<p>A) 347<br>B) 3 407<br>C) 3 470<br>D) 30 407</p>' +
      '<script>document.body.textContent="FALLA: se ejecutó un script"<\/script><img src="x:" alt="" onerror="document.body.textContent=\'FALLA\'">'
  } };

  var evaluacion = {
    version: 1, generado: generado,
    simce: [
      { curso: '4° Básico', asignatura: 'Matemática', anio: 2025, puntaje: 260, nacional: 262, gse: 260,
        niveles: { insuficiente: 42.5, elemental: 35.0, adecuado: 22.5 },
        historia: [{ anio: 2023, puntaje: 251, adecuado: 17.1 }, { anio: 2024, puntaje: 257, adecuado: 19.6 }],
        ejes: [{ eje: 'Geometría', valor: 5 }, { eje: 'Números y operaciones', valor: -3 }] },
      { curso: '8° Básico', asignatura: 'Historia, Geografía y Ciencias Sociales', anio: 2025, puntaje: 248, nacional: 255, gse: null, niveles: null, historia: [], ejes: [] }
    ],
    dia: [{ curso: '8° Básico', letra: 'A', asignatura: 'Matemática', estudiantes: 23, niveles: { I: 65.22, II: 13.04, III: 21.74 }, avanza: 25,
      ejes: [{ eje: 'Números', logro: 46.0 }, { eje: 'Álgebra y funciones', logro: 38.5 }, { eje: 'Probabilidad y estadística', logro: null }],
      oa: [{ oa: 'OA 1', logro: 52.2, preguntas: 4 }, { oa: 'OA 2', logro: 31.2, preguntas: 3 }, { oa: 'OA 7', logro: 40, preguntas: 2 }] }],
    prioridades: [
      { curso: '8° Básico', asignatura: 'Matemática', oa: 'OA 2', descripcion: 'Utilizar las operaciones de multiplicación y división con números enteros.', logro: 31.2, preguntas: 3, actividades_banco: 0, materiales: 4 },
      { curso: '8° Básico', asignatura: 'Matemática', oa: 'OA 7', descripcion: 'Mostrar que comprenden la noción de función.', logro: 40, preguntas: 2, actividades_banco: 6, materiales: 1 },
      { curso: '4° Básico', asignatura: 'Matemática', oa: 'OA 3', descripcion: 'Demostrar que comprenden la adición y la sustracción.', logro: null, preguntas: null, actividades_banco: 12, materiales: 9 }
    ]
  };

  var rol = op.rol === 'docente' ? 'docente' : op.rol === 'ninguno' ? '' : 'admin';
  function responder(valor, ms) {
    return new Promise(function (bien, mal) {
      setTimeout(function () {
        if (op.datos === 'error') mal(new Error('El computador está actualizando los datos. Intenta de nuevo en un minuto.'));
        else bien(valor === undefined ? valor : JSON.parse(JSON.stringify(valor)));
      }, ms || 120);
    });
  }
  var vacio = op.datos === 'vacio';
  window.DEMO = {
    inicio: function () {
      var r = { rol: rol, usuario: 'persona@colegio.example' };
      if (rol === 'admin') {
        r.estado = vacio ? null : estado;
        r.enEspera = vacio ? [] : [{ nombre: 'Guía de ejemplo recién subida.pdf', fecha: hace(1) }];
        r.carpetaSubir = 'https://drive.google.com/';
      }
      return responder(r);
    },
    revision: function () { return responder(vacio ? null : revision); },
    vista: function (doc) { return responder(vistas[doc] || {}); },
    evaluacion: function () { return responder(vacio ? null : evaluacion); },
    guardarAccion: function () { return responder({ id: 'demo' }, 300); },
    subir: function (a) {
      if (/falla/i.test(a.nombre)) return new Promise(function (_, mal) { setTimeout(function () { mal(new Error('Se cortó la conexión. Intenta de nuevo.')); }, 500); });
      return responder({ nombre: a.nombre }, 900);
    }
  };

  // Atajos para las capturas de pantalla.
  function pulsar(sel, texto, ms) {
    setTimeout(function () {
      var b = Array.prototype.filter.call(document.querySelectorAll(sel), function (x) {
        return !texto || x.textContent.indexOf(texto) >= 0;
      })[0];
      if (b) b.click();
    }, ms);
  }
  if (op.s) pulsar('#menu button[data-s="' + op.s + '"]', '', 400);
  if (op.abre) pulsar('#a-' + op.abre + ' > button', '', 500);
  if (op.abre) {
    pulsar('.detalle button', 'Ubicar', 700);
    setTimeout(function () { var f = document.getElementById('a-' + op.abre); if (f) f.scrollIntoView(); }, 900);
  }
  if (op.editar) pulsar('.decidir button', 'Corregir', 1200);
  if (op.s === 'subir') setTimeout(function () {
    var entrada = document.querySelector('#s-subir input[type=file]');
    var dt = new DataTransfer();
    ['Guía de ejemplo.docx', 'Prueba que falla.pdf', 'foto.jpg'].forEach(function (n) { dt.items.add(new File(['x'], n)); });
    entrada.files = dt.files;
    entrada.dispatchEvent(new Event('change'));
  }, 700);
})();
