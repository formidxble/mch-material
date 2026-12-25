export type FileKind = "pdf" | "doc" | "ppt" | "xls" | "file";

export interface MaterialItem {
  id: string;
  driveId: string;
  name: string;
  kind: FileKind;
  folderId: string;
  anio: number;
  ciclo: string;
  curso: string;
  asignatura: string;
  esElectivo: boolean;
  unidad: string;
  tipo: string;
  origen: string;
  oas: string[];
  extracto: string;
  driveUrl: string;
  previewUrl: string;
  drivePreviewUrl: string;
  docsEditPreviewUrl?: string;
  downloadUrl: string;
  searchText: string;
  versionGroup?: string;
  versionTag?: string;
  versionCount: number;
  versionYears: number[];
  hasCrossYearVersions: boolean;
  siblingIds: string[];
}

export interface OaEntry {
  oa: string;
  eje: string;
  u_nom: string;
  desc: string;
}

export interface CoverageItem {
  ciclo: string;
  curso: string;
  asig: string;
  unidad: string;
  tot: number;
  cov: number;
  pct: number;
  mats: number;
  oas: Array<[string, number, number]>; // [oa_code, covered(0/1), mat_count]
}

export interface FolderEntry {
  id: string;
  ciclo: string;
  curso: string;
  asig: string;
  unidad: string;
  ruta: string;
}

export interface BancoDataset {
  meta: {
    generated_at: string;
    sheet_bd_url: string;
    sheet_mineduc_url: string;
    totals: {
      materiales: number;
      carpetas_activas: number;
      unidades: number;
      oas_cubiertos: number;
      oas_totales: number;
    };
  };
  materials: MaterialItem[];
  coverage: CoverageItem[];
  oaCatalog: Record<string, OaEntry[]>;
  folders: FolderEntry[];
}

export interface StandardIndicator {
  code: string;
  eje: string;
  tema: string;
  elemental: string | null;
  adecuado: string | null;
  avanzado: string | null;
  nivelMinimo: string;
}

export interface StandardDoc {
  docId: string;
  fileName: string;
  driveId: string;
  titulo: string;
  asignatura: string;
  cursoEvaluado: string;
  cobertura: string;
  decreto: string;
  puntajes: {
    adecuado: string;
    elemental: string;
    insuficiente: string;
  };
  resumenNiveles: {
    insuficiente: string;
    elemental: string;
    adecuado: string;
    sobreAdecuado: string;
  };
  indicadores: StandardIndicator[];
}

export interface CourseStandardLink {
  ciclo: string;
  curso: string;
  asignatura: string;
  docId: string;
  vinculo: "Directo" | "Progresión a Directo" | "Indirecto";
  notaVinculo: string;
  unidades: string[];
}

export interface OaStandardLink {
  oa: string;
  eje: string;
  indicadores: string[];
  sugerencia: string;
}

export interface UnitStandardLink {
  docId: string;
  vinculo: "Directo" | "Progresión a Directo" | "Indirecto";
  notaVinculo: string;
  indicadoresUnidad: string[];
  oas: OaStandardLink[];
  totalOasUnidad: number;
  oasVinculados: number;
  oasOtroEje: number;
}

export interface StandardsDataset {
  meta: {
    generated_at: string;
    source_folder_url: string;
    sheet_matrix_url: string;
    totals: {
      documentos: number;
      indicadores: number;
      cursos_asignaturas: number;
      unidades_vinculadas: number;
      oas_unidad_vinculados: number;
      oas_unidad_otro_eje: number;
      filas_cruce_oa_estandar: number;
      estandares_anuales_curso?: number;
    };
  };
  docs: StandardDoc[];
  courseLinks: CourseStandardLink[];
  unitLinks: Record<string, UnitStandardLink>;
}

/** critico: impide responder o cambia la nota · moderado: corregir antes de reutilizar · leve: detalle de forma */
export type AuditSeverity = "critico" | "moderado" | "leve" | "limpio";

export type AuditErrorCategory =
  | "oa_incoherente"
  | "oa_numero_erroneo"
  | "oa_ausente"
  | "desfase_curso_asig"
  | "plantilla_copypaste"
  | "puntaje_inconsistente"
  | "error_disciplinar"
  | "estructura_rota"
  | "ortografia_redaccion";

export interface TeacherAuditFinding {
  categoria: AuditErrorCategory;
  severidad: Exclude<AuditSeverity, "limpio">;
  titulo: string;
  evidencia: string;
}

export interface TeacherAuditDoc {
  mat_id: string;
  drive_id: string;
  name: string;
  anio: number;
  ciclo?: string;
  curso: string;
  asignatura: string;
  unidad: string;
  tipo: string;
  teachers: string[];
  severity: AuditSeverity;
  objetivo_declarado: string;
  contenido_real: string;
  error_categories: AuditErrorCategory[];
  hallazgos: TeacherAuditFinding[];
  recomendacion: string;
  error_copy_ids?: Record<string, string>;
}

export interface TeacherAuditSummary {
  teacher: string;
  folder_id: string;
  folder_url: string;
  folder_2c_id?: string;
  folder_2c_url?: string;
  cycle_folders?: Record<string, string>;
  ciclos?: string[];
  total_docs: number;
  docs_2025: number;
  docs_2026: number;
  criticos: number;
  moderados: number;
  leves?: number;
  limpios: number;
  con_errores: number;
  tasa_error_pct: number;
  tasa_critico_pct: number;
  by_category: Record<string, number>;
  cursos: string[];
  asignaturas: string[];
}

export interface TeacherAuditDataset {
  meta: {
    generated_at: string;
    errores_folder_id: string;
    errores_folder_url: string;
    cycle_folder_urls?: Record<string, string>;
    total_unique_docs: number;
    total_con_errores: number;
    total_criticos: number;
    total_moderados: number;
    total_leves?: number;
    total_limpios: number;
    total_teachers?: number;
  };
  teachers: TeacherAuditSummary[];
  items: TeacherAuditDoc[];
}

export const AUDIT_CATEGORY_META: Record<
  AuditErrorCategory,
  { label: string; shortLabel: string; tone: "danger" | "warn" }
> = {
  oa_incoherente: { label: "Incoherencia OA ↔ Contenido", shortLabel: "OA incoherente", tone: "danger" },
  oa_numero_erroneo: { label: "N° de OA erróneo (MINEDUC)", shortLabel: "N° OA erróneo", tone: "danger" },
  oa_ausente: { label: "Sin OA / objetivo declarado", shortLabel: "Sin OA", tone: "warn" },
  desfase_curso_asig: { label: "Desfase curso / asignatura", shortLabel: "Desfase curso/asig", tone: "danger" },
  plantilla_copypaste: { label: "Plantilla mal copiada", shortLabel: "Copy-paste", tone: "warn" },
  puntaje_inconsistente: { label: "Puntaje inconsistente", shortLabel: "Puntaje erróneo", tone: "danger" },
  error_disciplinar: { label: "Error conceptual / disciplinar", shortLabel: "Error disciplinar", tone: "danger" },
  estructura_rota: { label: "Ítems incompletos / duplicados", shortLabel: "Estructura rota", tone: "danger" },
  ortografia_redaccion: { label: "Ortografía / redacción", shortLabel: "Ortografía", tone: "warn" },
};

export function buildStandardAnnualBlueprint(params: {
  curso: string;
  asignatura: string;
  docTitle: string;
  vinculo: string;
  indicator: StandardIndicator;
  oas: Array<{
    oa: string;
    eje: string;
    desc: string;
    units: string[];
    sugerencia: string;
  }>;
}): string {
  const { indicator } = params;
  const lines: string[] = [
    `ESTÁNDAR DE APRENDIZAJE [${indicator.code}] — ${params.curso} · ${params.asignatura} (Plan Anual)`,
    `Eje / Habilidad SIMCE: ${indicator.eje} · Tema: ${indicator.tema}`,
    `Referente oficial: ${params.docTitle} (${params.vinculo})`,
    "",
    "PROGRESIÓN DE NIVELES DEL ESTÁNDAR:",
  ];
  if (indicator.elemental) {
    lines.push(`• Nivel Elemental (Inicio / Nivelación): ${indicator.elemental}`);
  }
  if (indicator.adecuado) {
    lines.push(`• Nivel Adecuado (Desarrollo / Meta): ${indicator.adecuado}`);
  }
  if (indicator.avanzado) {
    lines.push(`• Sobre Adecuado / Expectativa Curricular (Desafío): ${indicator.avanzado}`);
  }
  lines.push("");
  lines.push(`OBJETIVOS DE APRENDIZAJE (OA) QUE INVOLUCRA ESTE ESTÁNDAR (${params.oas.length}):`);
  for (const item of params.oas) {
    const uRef = item.units.map((u) => (u.startsWith("Transversal") ? "Transversal" : u)).join(", ");
    lines.push(`\n• ${item.oa} (${item.eje}${uRef ? ` · Ref. ${uRef}` : ""}):`);
    lines.push(`  ${item.desc}`);
    if (item.sugerencia) {
      lines.push(`  → Orientación para guía: ${item.sugerencia}`);
    }
  }
  return lines.join("\n");
}

export function buildOaGuideBlueprint(params: {
  curso: string;
  asignatura: string;
  unidad: string;
  oa: string;
  oaDesc: string;
  docTitle: string;
  vinculo: string;
  sugerencia: string;
  indicators: StandardIndicator[];
}): string {
  const lines: string[] = [
    `PAUTA PARA GUÍA DE APRENDIZAJE / EVALUACIÓN — ${params.curso} · ${params.asignatura} · ${params.unidad}`,
    `Referente SIMCE: ${params.docTitle} (${params.vinculo})`,
    "",
    `OBJETIVO DE APRENDIZAJE (${params.oa}):`,
    params.oaDesc,
    "",
    `ORIENTACIÓN DIDÁCTICA: ${params.sugerencia}`,
    "",
    "PROGRESIÓN DE ESTÁNDARES DE APRENDIZAJE (DISEÑO EN 3 NIVELES):",
  ];
  for (const ind of params.indicators) {
    lines.push(`\n• [${ind.code}] ${ind.eje} — ${ind.tema}`);
    if (ind.elemental) {
      lines.push(`  - Nivel Elemental (Inicio / Nivelación): ${ind.elemental}`);
    }
    if (ind.adecuado) {
      lines.push(`  - Nivel Adecuado (Desarrollo / Meta): ${ind.adecuado}`);
    }
    if (ind.avanzado) {
      lines.push(`  - Expectativa Curricular / Sobre Adecuado (Desafío): ${ind.avanzado}`);
    }
  }
  return lines.join("\n");
}

export type LessonMoment = "inicio" | "desarrollo" | "evaluacion";

export interface PlannedResource {
  materialId: string;
  moment: LessonMoment;
  note: string;
}

export interface LessonPlanState {
  title: string;
  teacher: string;
  courseLabel: string;
  dateRange: string;
  methodNotes: string;
  items: PlannedResource[];
}

export type RelocationAction = "reubicar" | "eliminar" | "pii";

export interface RelocationRequest {
  id: string; // unique request id
  materialId: string;
  driveId: string;
  name: string;
  action: RelocationAction;
  from: {
    ciclo: string;
    curso: string;
    asignatura: string;
    unidad: string;
    folderId: string;
  };
  to?: {
    ciclo: string;
    curso: string;
    asignatura: string;
    unidad: string;
    targetFolderId: string;
    targetRuta: string;
    oas: string[];
  };
  reason: string;
  reportedBy: string;
  createdAt: string;
}

export const CICLO_ORDER = ["1° Ciclo", "2° Ciclo", "Enseñanza Media", "Profesores"] as const;

export const CURSOS_POR_CICLO: Record<string, string[]> = {
  "1° Ciclo": ["Kínder", "1° Básico", "2° Básico", "3° Básico", "4° Básico", "Transversal"],
  "2° Ciclo": ["5° Básico", "6° Básico", "7° Básico", "8° Básico", "Transversal"],
  "Enseñanza Media": ["1° Medio", "2° Medio", "3° Medio", "4° Medio", "Electivos", "Transversal"],
  Profesores: ["Profesores"],
};

export const ELECTIVOS_HC: string[] = [
  "Artes Visuales, Audiovisuales y Multimediales",
  "Biología Celular y Molecular",
  "Biología de los Ecosistemas",
  "Ciencias de la Salud",
  "Ciencias del Ejercicio Físico y Deportivo",
  "Comprensión Histórica del Presente",
  "Creación y Composición Musical",
  "Diseño y Arquitectura",
  "Economía y Sociedad",
  "Estética",
  "Expresión Corporal",
  "Filosofía Política",
  "Física",
  "Geografía, Territorio y Desafíos Socioambientales",
  "Geometría 3D",
  "Interpretación Musical",
  "Interpretación y Creación en Danza",
  "Interpretación y Creación en Teatro",
  "Lectura y Escritura Especializadas",
  "Límites, Derivadas e Integrales",
  "Participación y Argumentación en Democracia",
  "Pensamiento Computacional",
  "Probabilidad y Estadística",
  "Promoción de Estilos de Vida Activos y Saludables",
  "Química",
  "Seminario de Filosofía",
  "Taller de Literatura",
];

export const CURSO_ORDER = [
  "Kínder",
  "1° Básico",
  "2° Básico",
  "3° Básico",
  "4° Básico",
  "5° Básico",
  "6° Básico",
  "7° Básico",
  "8° Básico",
  "1° Medio",
  "2° Medio",
  "3° Medio",
  "4° Medio",
  "Electivos",
  "Transversal",
  "Profesores",
];

export const BASALES_3M_4M = new Set([
  "Lengua y Literatura",
  "Matemática",
  "Filosofía",
  "Educación Ciudadana",
  "Ciencias para la Ciudadanía",
  "Inglés",
  "Artes Visuales",
  "Historia",
  "Música",
  "Educación Física y Salud",
]);

export function getAllowedSubjectsForCourse(curso: string): string[] {
  if (curso === "Profesores") {
    return ["Evaluación Docente", "Portafolio y Formación Docente", "Plan Lector y Mediación"];
  }
  if (curso === "Transversal") return ["Gestión y Transversal"];
  if (curso === "Electivos") return ELECTIVOS_HC;
  if (curso === "3° Medio" || curso === "4° Medio") {
    return [...Array.from(BASALES_3M_4M), "Religión", "Orientación"];
  }
  if (curso === "1° Medio" || curso === "2° Medio") {
    return [
      "Lengua y Literatura",
      "Matemática",
      "Historia, Geografía y Ciencias Sociales",
      "Biología",
      "Física",
      "Química",
      "Inglés",
      "Artes Visuales",
      "Música",
      "Educación Física y Salud",
      "Tecnología",
      "Orientación",
      "Religión",
    ];
  }
  const lang = ["Kínder", "1° Básico", "2° Básico", "3° Básico", "4° Básico", "5° Básico", "6° Básico"].includes(curso)
    ? "Lenguaje y Comunicación"
    : "Lengua y Literatura";
  return [
    lang,
    "Matemática",
    "Historia, Geografía y Ciencias Sociales",
    "Ciencias Naturales",
    "Inglés",
    "Artes Visuales",
    "Música",
    "Educación Física y Salud",
    "Tecnología",
    "Orientación",
    "Religión",
  ];
}

export function getRootForCiclo(ciclo: string): { root: string; transversal: string } {
  if (ciclo === "1° Ciclo") {
    return { root: "Material", transversal: "Transversal y Gestión/Transversal 1° Ciclo y Gestión" };
  }
  if (ciclo === "2° Ciclo") {
    return { root: "Material", transversal: "Transversal y Gestión/Transversal 2° Ciclo y Gestión" };
  }
  return { root: "Material", transversal: "Transversal y Gestión/Transversal Media y Gestión" };
}

export function normText(s: string): string {
  return (s || "")
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();
}

export function sortCursos(cursos: string[]): string[] {
  return [...cursos].sort((a, b) => {
    const ia = CURSO_ORDER.indexOf(a);
    const ib = CURSO_ORDER.indexOf(b);
    if (ia === -1 && ib === -1) return a.localeCompare(b, "es");
    if (ia === -1) return 1;
    if (ib === -1) return -1;
    return ia - ib;
  });
}

export const FUENTE_ORDER = [
  "Docentes Colegio",
  "Lirmi",
  "Aptus",
  "Twinkl",
  "Ziemax",
  "Minisaberes",
  "MINEDUC / Agencia",
  "Editorial / Libro",
  "Preu / Ensayos",
  "Otra Organización",
] as const;

export function isExternalSource(origen: string): boolean {
  return Boolean(origen && origen !== "Docentes Colegio");
}

export function getSourceBadgeClass(origen: string): string {
  switch (origen) {
    case "Docentes Colegio":
      return "badge-src-school";
    case "Lirmi":
      return "badge-src-lirmi";
    case "Aptus":
      return "badge-src-aptus";
    case "Twinkl":
      return "badge-src-twinkl";
    case "Ziemax":
      return "badge-src-ziemax";
    case "Minisaberes":
      return "badge-src-minisaberes";
    case "MINEDUC / Agencia":
      return "badge-src-mineduc";
    case "Editorial / Libro":
      return "badge-src-editorial";
    case "Preu / Ensayos":
      return "badge-src-preu";
    default:
      return "badge-src-ext";
  }
}

interface RawPayload {
  meta: BancoDataset["meta"];
  dict: {
    ciclos: string[];
    cursos: string[];
    asigs: string[];
    unidades: string[];
    tipos: string[];
    fuentes?: string[];
  };
  materials: Array<
    [string, string, string, FileKind, string, number, number, number, number, number, number, number, string[], string, number?, string?]
  >;
  coverage: CoverageItem[];
  oaCatalog: Record<string, OaEntry[]>;
  folders: FolderEntry[];
}

function extractShortDate(name: string): string {
  const m = name.match(/^\s*20[12]\d-(\d{2})-(\d{2})_/);
  return m ? `${m[2]}/${m[1]}` : "";
}

function extractSortableDate(name: string): number {
  const m = name.match(/^\s*(20[12]\d)-(\d{2})-(\d{2})_/);
  return m ? Number(`${m[1]}${m[2]}${m[3]}`) : 0;
}

const KIND_PRIO: Record<FileKind, number> = { doc: 0, ppt: 1, xls: 2, pdf: 3, file: 4 };
const KIND_SHORT: Record<FileKind, string> = { doc: "Word", ppt: "PPT", xls: "Excel", pdf: "PDF", file: "Arch" };

export function unpackDataset(raw: RawPayload): BancoDataset {
  const { ciclos, cursos, asigs, unidades, tipos, fuentes } = raw.dict;
  const materials: MaterialItem[] = raw.materials.map((row) => {
    const [id, driveId, name, kind, folderId, anio, ci, cui, ai, el, ui, ti, oas, extracto, fi, vg] = row;
    const ciclo = ciclos[ci] || "";
    const curso = cursos[cui] || "";
    const asignatura = asigs[ai] || "";
    const unidad = unidades[ui] || "";
    const tipo = tipos[ti] || "";
    const origen = (fuentes && typeof fi === "number" ? fuentes[fi] : "") || "Docentes Colegio";
    const versionGroup = vg || undefined;
    const drivePreviewUrl = `https://drive.google.com/file/d/${driveId}/preview`;
    const downloadUrl = `https://drive.google.com/uc?export=download&id=${driveId}`;
    let driveUrl = `https://drive.google.com/file/d/${driveId}/view`;
    let previewUrl = drivePreviewUrl;
    let docsEditPreviewUrl: string | undefined;

    if (kind === "doc") {
      driveUrl = `https://docs.google.com/document/d/${driveId}/edit?rtpof=true&sd=true`;
      previewUrl = `https://docs.google.com/document/d/${driveId}/preview?rtpof=true&sd=true`;
      docsEditPreviewUrl = `https://docs.google.com/document/d/${driveId}/edit?rm=minimal&rtpof=true&sd=true`;
    } else if (kind === "ppt") {
      driveUrl = `https://docs.google.com/presentation/d/${driveId}/edit?rtpof=true&sd=true`;
    } else if (kind === "xls") {
      driveUrl = `https://docs.google.com/spreadsheets/d/${driveId}/edit?rtpof=true&sd=true`;
    }

    const scopeToken = isExternalSource(origen) ? "externo organizacion" : "propio colegio";
    return {
      id,
      driveId,
      name,
      kind,
      folderId,
      anio,
      ciclo,
      curso,
      asignatura,
      esElectivo: el === 1,
      unidad,
      tipo,
      origen,
      oas,
      extracto,
      driveUrl,
      previewUrl,
      drivePreviewUrl,
      docsEditPreviewUrl,
      downloadUrl,
      searchText: normText(`${name} ${curso} ${asignatura} ${unidad} ${tipo} ${origen} ${scopeToken} ${oas.join(" ")} ${extracto} ${id}`),
      versionGroup,
      versionCount: 1,
      versionYears: [anio],
      hasCrossYearVersions: false,
      siblingIds: [id],
    };
  });

  // Enrich multi-version families with ordered siblingIds & concise human versionTag
  const groups = new Map<string, MaterialItem[]>();
  for (const m of materials) {
    if (!m.versionGroup) continue;
    const arr = groups.get(m.versionGroup);
    if (arr) arr.push(m);
    else groups.set(m.versionGroup, [m]);
  }

  for (const grp of groups.values()) {
    if (grp.length < 2) continue;
    grp.sort((a, b) => {
      if (b.anio !== a.anio) return b.anio - a.anio;
      const da = extractSortableDate(a.name);
      const db = extractSortableDate(b.name);
      if (db !== da) return db - da;
      const kp = KIND_PRIO[a.kind] - KIND_PRIO[b.kind];
      if (kp !== 0) return kp;
      return a.name.localeCompare(b.name, "es");
    });

    const years = Array.from(new Set(grp.map((x) => x.anio))).sort((a, b) => b - a);
    const hasCrossYear = years.length >= 2;
    const siblingIds = grp.map((x) => x.id);
    const yearCounts = new Map<number, number>();
    for (const x of grp) yearCounts.set(x.anio, (yearCounts.get(x.anio) || 0) + 1);

    const usedTags = new Map<string, number>();
    for (const x of grp) {
      let tag = String(x.anio);
      if ((yearCounts.get(x.anio) || 0) > 1) {
        const sd = extractShortDate(x.name);
        const sameYearSameDate = grp.filter((y) => y.anio === x.anio && extractShortDate(y.name) === sd);
        if (sd && sameYearSameDate.length === 1) {
          tag = `${x.anio} · ${sd}`;
        } else {
          const sameKind = sameYearSameDate.filter((y) => y.kind === x.kind);
          if (sameKind.length === 1) {
            tag = sd ? `${x.anio} · ${KIND_SHORT[x.kind]}` : `${x.anio} · ${KIND_SHORT[x.kind]}`;
          } else {
            tag = sd ? `${x.anio} · ${sd}` : `${x.anio}`;
          }
        }
      }
      const seen = usedTags.get(tag) || 0;
      usedTags.set(tag, seen + 1);
      if (seen > 0) tag = `${tag} (v${seen + 1})`;

      x.versionTag = tag;
      x.versionCount = grp.length;
      x.versionYears = years;
      x.hasCrossYearVersions = hasCrossYear;
      x.siblingIds = siblingIds;
      x.searchText = `${x.searchText} versiones ${years.join(" ")}`;
    }
  }

  return {
    meta: raw.meta,
    materials,
    coverage: raw.coverage,
    oaCatalog: raw.oaCatalog,
    folders: raw.folders,
  };
}

export interface GroupedMaterialCard {
  primary: MaterialItem;
  versions: MaterialItem[];
}

export function groupMaterialsForDisplay(
  filtered: MaterialItem[],
  allMaterialsById: Map<string, MaterialItem>,
  collapse: boolean,
): GroupedMaterialCard[] {
  if (!collapse) {
    return filtered.map((m) => ({ primary: m, versions: [m] }));
  }

  const out: GroupedMaterialCard[] = [];
  const seenGroups = new Set<string>();
  const filteredByGroup = new Map<string, MaterialItem[]>();

  for (const m of filtered) {
    if (!m.versionGroup || m.versionCount < 2) continue;
    const arr = filteredByGroup.get(m.versionGroup);
    if (arr) arr.push(m);
    else filteredByGroup.set(m.versionGroup, [m]);
  }

  for (const m of filtered) {
    if (!m.versionGroup || m.versionCount < 2) {
      out.push({ primary: m, versions: [m] });
      continue;
    }
    if (seenGroups.has(m.versionGroup)) continue;
    seenGroups.add(m.versionGroup);

    // Order sibling versions using canonical siblingIds order (newest first)
    const allSiblings = m.siblingIds
      .map((id) => allMaterialsById.get(id))
      .filter((x): x is MaterialItem => Boolean(x));
    const matchingSiblings = filteredByGroup.get(m.versionGroup) || [m];
    const matchingSet = new Set(matchingSiblings.map((x) => x.id));
    // Primary is the newest sibling that matched the active filters
    const primary = allSiblings.find((x) => matchingSet.has(x.id)) || matchingSiblings[0];
    out.push({
      primary,
      versions: allSiblings.length >= 2 ? allSiblings : matchingSiblings,
    });
  }
  return out;
}

export function scanPiiText(filename: string, text: string): {
  blocked: boolean;
  kind: "ok" | "pii" | "feedback";
  reasons: string[];
} {
  const raw = `${filename}\n${text}`;
  const clean = normText(raw).replace(/[_-]+/g, " ");
  if (/retroalimentacion.*aula|observacion.*aula|acompanamiento\s*docente/i.test(clean)) {
    return { blocked: true, kind: "feedback", reasons: ["FICHA_RETROALIMENTACION_DOCENTE"] };
  }
  const reasons: string[] = [];
  if (/\b\d{1,2}\.\d{3}\.\d{3}\s*[-–]\s*[0-9kK]\b/.test(raw) || /\b(?:run|rut)\s*[:.\-]?\s*\d{7,9}\b/i.test(raw)) {
    reasons.push("RUT_RUN_ESTUDIANTE");
  }
  if (/\b(?:paci|pai)\b/i.test(clean)) reasons.push("PAI_PACI");
  if (/\b(?:integracion\s*escolar|informe\s*pie|paec|tea|acompanamiento\s*emocional)\b/i.test(clean)) {
    reasons.push("PIE_NEE_PAEC");
  }
  if (/\b(?:conners|anamnesis|psicopedagogic|infcafp|certificado\s*anual|resumen\s*(?:de|para)\s*apoderad|nomina\s*de\s*(?:alumnos|estudiantes)|lista\s*de\s*(?:curso|alumnos))\b/i.test(clean)) {
    reasons.push("CLINICO_SIGE_NOMINA");
  }
  return reasons.length > 0
    ? { blocked: true, kind: "pii", reasons }
    : { blocked: false, kind: "ok", reasons: [] };
}
