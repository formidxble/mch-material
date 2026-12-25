import React, { useEffect, useMemo, useState } from "react";
import {
  AlertOctagon,
  AlertTriangle,
  CheckCircle2,
  ClipboardCopy,
  Download,
  ExternalLink,
  Eye,
  FolderOpen,
  Info,
  Printer,
  Search,
  Users,
} from "lucide-react";
import { displayName } from "../display";
import {
  AUDIT_CATEGORY_META,
  normText,
  type AuditErrorCategory,
  type BancoDataset,
  type MaterialItem,
  type TeacherAuditDataset,
  type TeacherAuditDoc,
} from "../types";

interface Props {
  audit: TeacherAuditDataset;
  dataset: BancoDataset;
  onPreview: (m: MaterialItem) => void;
  onCopyText: (text: string, label: string) => void;
}

const DOCS_STEP = 20;

const SEVERITY_PILL = { critico: "crit", moderado: "mod", leve: "leve" } as const;
const SEVERITY_LABEL = { critico: "Crítico", moderado: "Moderado", leve: "Leve" } as const;

type SeverityFilter = "errores" | "critico" | "moderado" | "leve" | "limpio" | "todos";
type TeacherSort = "criticos" | "tasa" | "docs" | "nombre";

const CYCLES = ["1° Ciclo", "2° Ciclo", "Enseñanza Media"] as const;

function matchesSeverity(it: TeacherAuditDoc, filter: SeverityFilter): boolean {
  if (filter === "todos") return true;
  if (filter === "errores") return it.severity === "critico" || it.severity === "moderado";
  return it.severity === filter;
}

/** Categorías del documento con al menos un hallazgo crítico o moderado */
function relevantCategories(it: TeacherAuditDoc): Set<AuditErrorCategory> {
  return new Set(it.hallazgos.filter((h) => h.severidad !== "leve").map((h) => h.categoria));
}

function cicloOfDoc(it: { ciclo?: string; curso: string }): string {
  if (it.ciclo && (CYCLES as readonly string[]).includes(it.ciclo)) return it.ciclo;
  if (["Kínder", "1° Básico", "2° Básico", "3° Básico", "4° Básico"].includes(it.curso)) return "1° Ciclo";
  if (["5° Básico", "6° Básico", "7° Básico", "8° Básico"].includes(it.curso)) return "2° Ciclo";
  if (["1° Medio", "2° Medio", "3° Medio", "4° Medio", "Electivos"].includes(it.curso)) return "Enseñanza Media";
  return "1° Ciclo";
}

export default function TeacherAuditView({ audit, dataset, onPreview, onCopyText }: Props) {
  const [selectedTeacher, setSelectedTeacher] = useState<string>("ALL");
  const [cicloFilter, setCicloFilter] = useState<string>("");
  const [teacherSearch, setTeacherSearch] = useState<string>("");
  const [teacherSort, setTeacherSort] = useState<TeacherSort>("criticos");
  const [showAllTeachers, setShowAllTeachers] = useState<boolean>(false);
  const [severityFilter, setSeverityFilter] = useState<SeverityFilter>("errores");
  const [categoryFilter, setCategoryFilter] = useState<string>("");
  const [anioFilter, setAnioFilter] = useState<string>("");
  const [cursoFilter, setCursoFilter] = useState<string>("");
  const [asigFilter, setAsigFilter] = useState<string>("");
  const [query, setQuery] = useState<string>("");
  const [showLimit, setShowLimit] = useState<number>(DOCS_STEP);

  // La evidencia va plegada en pantalla, pero debe salir completa al imprimir
  useEffect(() => {
    let opened: HTMLDetailsElement[] = [];
    const expand = () => {
      opened = Array.from(document.querySelectorAll<HTMLDetailsElement>(".audit-details:not([open])"));
      for (const d of opened) d.open = true;
    };
    const restore = () => {
      for (const d of opened) d.open = false;
      opened = [];
    };
    window.addEventListener("beforeprint", expand);
    window.addEventListener("afterprint", restore);
    return () => {
      window.removeEventListener("beforeprint", expand);
      window.removeEventListener("afterprint", restore);
    };
  }, []);

  const materialById = useMemo(() => {
    const map = new Map<string, MaterialItem>();
    for (const m of dataset.materials) {
      map.set(m.id, m);
      map.set(m.driveId, m);
    }
    return map;
  }, [dataset.materials]);

  // Per-cycle global stats for the cycle tabs
  const cycleStats = useMemo(() => {
    const stats: Record<string, { docs: number; crit: number; mod: number; teachers: Set<string> }> = {};
    for (const c of CYCLES) {
      stats[c] = { docs: 0, crit: 0, mod: 0, teachers: new Set() };
    }
    for (const it of audit.items) {
      const c = cicloOfDoc(it);
      if (!stats[c]) stats[c] = { docs: 0, crit: 0, mod: 0, teachers: new Set() };
      stats[c].docs += 1;
      if (it.severity === "critico") stats[c].crit += 1;
      else if (it.severity === "moderado") stats[c].mod += 1;
      for (const t of it.teachers) stats[c].teachers.add(t);
    }
    return stats;
  }, [audit.items]);

  // Recompute teacher cards scoped to the active cicloFilter
  const scopedTeachers = useMemo(() => {
    const summaryByName = new Map(audit.teachers.map((t) => [t.teacher, t]));
    const map = new Map<
      string,
      {
        teacher: string;
        total_docs: number;
        docs_2025: number;
        docs_2026: number;
        criticos: number;
        moderados: number;
        leves: number;
        limpios: number;
        con_errores: number;
        tasa_error_pct: number;
        by_category: Record<string, number>;
        ciclos: Set<string>;
        folder_url: string;
        cycle_folders: Record<string, string>;
      }
    >();

    for (const it of audit.items) {
      const c = cicloOfDoc(it);
      if (cicloFilter && c !== cicloFilter) continue;
      for (const t of it.teachers) {
        let rec = map.get(t);
        if (!rec) {
          const base = summaryByName.get(t);
          const cf = { ...(base?.cycle_folders || {}) };
          if (base?.folder_2c_url && !cf["2° Ciclo"]) cf["2° Ciclo"] = base.folder_2c_url;
          rec = {
            teacher: t,
            total_docs: 0,
            docs_2025: 0,
            docs_2026: 0,
            criticos: 0,
            moderados: 0,
            leves: 0,
            limpios: 0,
            con_errores: 0,
            tasa_error_pct: 0,
            by_category: {},
            ciclos: new Set(base?.ciclos || []),
            folder_url: base?.folder_url || audit.meta.errores_folder_url,
            cycle_folders: cf,
          };
          map.set(t, rec);
        }
        rec.total_docs += 1;
        if (it.anio === 2025) rec.docs_2025 += 1;
        else rec.docs_2026 += 1;
        if (it.severity === "critico") {
          rec.criticos += 1;
          rec.con_errores += 1;
        } else if (it.severity === "moderado") {
          rec.moderados += 1;
          rec.con_errores += 1;
        } else if (it.severity === "leve") {
          rec.leves += 1;
        } else {
          rec.limpios += 1;
        }
        rec.ciclos.add(c);
        for (const cat of relevantCategories(it)) {
          rec.by_category[cat] = (rec.by_category[cat] || 0) + 1;
        }
      }
    }

    const nq = normText(teacherSearch.trim());
    const arr = Array.from(map.values())
      .map((r) => ({
        ...r,
        tasa_error_pct: Math.round((1000 * r.con_errores) / Math.max(1, r.total_docs)) / 10,
      }))
      .filter((r) => !nq || normText(r.teacher).includes(nq));

    arr.sort((a, b) => {
      if (teacherSort === "nombre") return a.teacher.localeCompare(b.teacher, "es");
      if (teacherSort === "docs") return b.total_docs - a.total_docs || b.criticos - a.criticos;
      if (teacherSort === "tasa") {
        // Put teachers with >=3 docs ahead when sorting by rate
        const aSig = a.total_docs >= 3 ? 1 : 0;
        const bSig = b.total_docs >= 3 ? 1 : 0;
        if (bSig !== aSig) return bSig - aSig;
        return b.tasa_error_pct - a.tasa_error_pct || b.criticos - a.criticos;
      }
      return b.criticos - a.criticos || b.con_errores - a.con_errores || b.total_docs - a.total_docs || a.teacher.localeCompare(b.teacher, "es");
    });

    return arr;
  }, [audit.items, audit.teachers, audit.meta.errores_folder_url, cicloFilter, teacherSearch, teacherSort]);

  const activeSummary = useMemo(
    () => audit.teachers.find((t) => t.teacher === selectedTeacher) || null,
    [audit.teachers, selectedTeacher],
  );

  const teacherScopedItems = useMemo(() => {
    return audit.items.filter((it) => {
      if (selectedTeacher !== "ALL" && !it.teachers.includes(selectedTeacher)) return false;
      if (cicloFilter && cicloOfDoc(it) !== cicloFilter) return false;
      return true;
    });
  }, [audit.items, selectedTeacher, cicloFilter]);

  const availableCursos = useMemo(() => {
    return Array.from(new Set(teacherScopedItems.map((x) => x.curso))).sort((a, b) =>
      a.localeCompare(b, "es"),
    );
  }, [teacherScopedItems]);

  const availableAsigs = useMemo(() => {
    return Array.from(new Set(teacherScopedItems.map((x) => x.asignatura))).sort((a, b) =>
      a.localeCompare(b, "es"),
    );
  }, [teacherScopedItems]);

  const categoryCounts = useMemo(() => {
    const map = new Map<string, number>();
    for (const it of teacherScopedItems) {
      if (!matchesSeverity(it, severityFilter)) continue;
      for (const cat of it.error_categories) {
        map.set(cat, (map.get(cat) || 0) + 1);
      }
    }
    return map;
  }, [teacherScopedItems, severityFilter]);

  const yearTrend = useMemo(() => {
    const stats = {
      y2025: { total: 0, crit: 0, mod: 0 },
      y2026: { total: 0, crit: 0, mod: 0 },
    };
    for (const it of teacherScopedItems) {
      const bucket = it.anio === 2025 ? stats.y2025 : stats.y2026;
      bucket.total += 1;
      if (it.severity === "critico") bucket.crit += 1;
      else if (it.severity === "moderado") bucket.mod += 1;
    }
    return stats;
  }, [teacherScopedItems]);

  const filteredItems = useMemo(() => {
    const nq = normText(query.trim());
    const list = teacherScopedItems.filter((it) => {
      if (!matchesSeverity(it, severityFilter)) return false;
      if (categoryFilter && !it.error_categories.includes(categoryFilter as AuditErrorCategory)) {
        return false;
      }
      if (anioFilter && String(it.anio) !== anioFilter) return false;
      if (cursoFilter && it.curso !== cursoFilter) return false;
      if (asigFilter && it.asignatura !== asigFilter) return false;
      if (nq) {
        const hay = normText(
          `${it.name} ${it.mat_id} ${it.curso} ${it.asignatura} ${it.tipo} ${it.objetivo_declarado} ${it.contenido_real} ${it.teachers.join(" ")} ${it.hallazgos.map((h) => `${h.titulo} ${h.evidencia}`).join(" ")}`,
        );
        if (!hay.includes(nq)) return false;
      }
      return true;
    });
    const sevRank = { critico: 0, moderado: 1, leve: 2, limpio: 3 };
    return list.sort((a, b) => {
      const sr = sevRank[a.severity] - sevRank[b.severity];
      if (sr !== 0) return sr;
      if (b.hallazgos.length !== a.hallazgos.length) return b.hallazgos.length - a.hallazgos.length;
      if (b.anio !== a.anio) return b.anio - a.anio;
      return a.name.localeCompare(b.name, "es");
    });
  }, [teacherScopedItems, severityFilter, categoryFilter, anioFilter, cursoFilter, asigFilter, query]);

  const visibleItems = filteredItems.slice(0, showLimit);

  const resolveActiveFolder = (): { url: string; label: string } => {
    if (activeSummary) {
      if (cicloFilter && activeSummary.cycle_folders?.[cicloFilter]) {
        return {
          url: activeSummary.cycle_folders[cicloFilter],
          label: `Carpeta errores/${cicloFilter}/${activeSummary.teacher}`,
        };
      }
      if (cicloFilter === "2° Ciclo" && activeSummary.folder_2c_url) {
        return {
          url: activeSummary.folder_2c_url,
          label: `Carpeta errores/2° Ciclo/${activeSummary.teacher}`,
        };
      }
      return {
        url: activeSummary.folder_url,
        label: `Carpeta errores/${activeSummary.teacher}`,
      };
    }
    if (cicloFilter && audit.meta.cycle_folder_urls?.[cicloFilter]) {
      return {
        url: audit.meta.cycle_folder_urls[cicloFilter],
        label: `Carpeta errores/${cicloFilter}`,
      };
    }
    return { url: audit.meta.errores_folder_url, label: "Abrir carpeta errores/" };
  };

  const activeFolder = resolveActiveFolder();

  const handleOpenPreview = (it: TeacherAuditDoc, preferHighlighted = true) => {
    const mat = materialById.get(it.mat_id) || materialById.get(it.drive_id);
    const copyId = copyIdForItem(it);
    if (mat && preferHighlighted && copyId) {
      onPreview({
        ...mat,
        name: `[CON DESTACADOR UTP] ${mat.name}`,
        driveId: copyId,
        driveUrl: `https://drive.google.com/file/d/${copyId}/view`,
        previewUrl: `https://drive.google.com/file/d/${copyId}/preview`,
        drivePreviewUrl: `https://drive.google.com/file/d/${copyId}/preview`,
        docsEditPreviewUrl:
          mat.kind === "doc"
            ? `https://docs.google.com/document/d/${copyId}/preview`
            : mat.docsEditPreviewUrl,
        downloadUrl: `https://drive.google.com/uc?export=download&id=${copyId}`,
      });
      return;
    }
    if (mat) {
      onPreview(mat);
    } else {
      const targetId = preferHighlighted && copyId ? copyId : it.drive_id;
      window.open(`https://drive.google.com/file/d/${targetId}/view`, "_blank", "noopener,noreferrer");
    }
  };

  const handleCopyFeedbackBrief = () => {
    const scopeLabel = activeSummary
      ? `${activeSummary.teacher}${cicloFilter ? ` (${cicloFilter})` : ""}`
      : cicloFilter
        ? `Consolidado ${cicloFilter} (${scopedTeachers.length} docentes)`
        : `Consolidado institucional (${audit.teachers.length} docentes)`;
    const errs = teacherScopedItems.filter((x) => x.severity !== "limpio");
    const crits = errs.filter((x) => x.severity === "critico");
    const mods = errs.filter((x) => x.severity === "moderado");
    const leves = errs.filter((x) => x.severity === "leve");
    const catCounts = new Map<string, number>();
    for (const it of errs) {
      for (const cat of relevantCategories(it)) catCounts.set(cat, (catCounts.get(cat) || 0) + 1);
    }
    const topCats = Array.from(catCounts.entries())
      .sort((a, b) => b[1] - a[1])
      .slice(0, 6)
      .map(([k, v]) => `- ${AUDIT_CATEGORY_META[k as AuditErrorCategory]?.label || k}: ${v} docs`)
      .join("\n");

    const sampleCrits = crits
      .slice(0, 12)
      .map((it, idx) => {
        const mainH = it.hallazgos[0];
        return `${idx + 1}. [${it.anio} · ${it.curso} · ${it.asignatura}] ${it.name}\n   - OA declarado: ${it.objetivo_declarado}\n   - Hallazgo: ${mainH ? `${mainH.titulo} — ${mainH.evidencia}` : it.recomendacion}`;
      })
      .join("\n");

    const brief = [
      `PAUTA DE RETROALIMENTACIÓN UTP (2025–2026) — ${scopeLabel}`,
      `Documentos revisados: ${teacherScopedItems.length} | Críticos: ${crits.length} | Moderados: ${mods.length} | Solo detalles leves: ${leves.length} | Sin errores: ${teacherScopedItems.length - errs.length}`,
      `Carpeta Drive con copias destacadas (errores/): ${activeFolder.url}`,
      "",
      "PATRONES RECURRENTES DETECTADOS:",
      topCats || "- Sin patrones de error.",
      "",
      "EJEMPLOS CRÍTICOS PRIORITARIOS PARA REVISIÓN EN REUNIÓN:",
      sampleCrits || "- Sin hallazgos críticos.",
    ].join("\n");

    onCopyText(brief, `Pauta de retroalimentación copiada (${scopeLabel})`);
  };

  const handleExportCsv = () => {
    const header = [
      "Ciclo",
      "Docentes",
      "ID",
      "Año",
      "Curso",
      "Asignatura",
      "Tipo",
      "Archivo",
      "Severidad",
      "Categorías",
      "Objetivo Declarado",
      "Contenido Real",
      "Detalle Hallazgos",
      "Recomendación",
      "URL Drive Original",
    ];
    const esc = (v: string | number) => `"${String(v ?? "").replace(/"/g, '""')}"`;
    const rows = filteredItems.map((it) =>
      [
        cicloOfDoc(it),
        it.teachers.join(" / "),
        it.mat_id,
        it.anio,
        it.curso,
        it.asignatura,
        it.tipo,
        it.name,
        it.severity,
        it.error_categories
          .map((c) => AUDIT_CATEGORY_META[c]?.shortLabel || c)
          .join("; "),
        it.objetivo_declarado,
        it.contenido_real,
        it.hallazgos.map((h) => `[${h.severidad.toUpperCase()} - ${h.titulo}] ${h.evidencia}`).join(" | "),
        it.recomendacion,
        `https://drive.google.com/file/d/${it.drive_id}/view`,
      ]
        .map(esc)
        .join(","),
    );
    const csv = "\uFEFF" + [header.map(esc).join(","), ...rows].join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    const slug =
      selectedTeacher === "ALL"
        ? (cicloFilter || "todos_docentes").toLowerCase().replace(/\s+/g, "_")
        : selectedTeacher.toLowerCase().replace(/\s+/g, "_");
    a.download = `auditoria_material_${slug}_2025_2026.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const copyIdForItem = (it: TeacherAuditDoc): string | null => {
    if (!it.error_copy_ids) return null;
    if (selectedTeacher !== "ALL" && it.error_copy_ids[selectedTeacher]) {
      return it.error_copy_ids[selectedTeacher];
    }
    const vals = Object.values(it.error_copy_ids);
    return vals[0] || null;
  };

  const TEACHER_GRID_CAP = 11;
  const visibleTeachers =
    showAllTeachers || teacherSearch.trim() !== ""
      ? scopedTeachers
      : scopedTeachers.slice(0, TEACHER_GRID_CAP);

  const cycleScopedTotal = useMemo(() => {
    let total = 0;
    let crit = 0;
    let mod = 0;
    let leve = 0;
    let clean = 0;
    for (const it of audit.items) {
      if (cicloFilter && cicloOfDoc(it) !== cicloFilter) continue;
      total += 1;
      if (it.severity === "critico") crit += 1;
      else if (it.severity === "moderado") mod += 1;
      else if (it.severity === "leve") leve += 1;
      else clean += 1;
    }
    return { total, crit, mod, leve, clean, err: crit + mod };
  }, [audit.items, cicloFilter]);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      {/* Cabecera ejecutiva */}
      <header className="section-head" style={{ marginBottom: 10 }}>
          <div>
            <h1>Revisión de Material Docente</h1>
            <p className="tabular">
              Auditoría curricular UTP 2025–2026 · {audit.teachers.length} docentes · {audit.meta.total_unique_docs} documentos
              únicos · {audit.meta.total_con_errores} por corregir ({audit.meta.total_criticos} críticos,{" "}
              {audit.meta.total_moderados} moderados)
              {audit.meta.total_leves ? ` · ${audit.meta.total_leves} solo con detalles leves` : ""}
            </p>
          </div>

          <div className="no-print" style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <a
              href={activeFolder.url}
              target="_blank"
              rel="noopener noreferrer"
              className="btn btn-primary"
            >
              <FolderOpen size={14} /> {activeFolder.label} <ExternalLink size={12} />
            </a>
            <button type="button" className="btn" onClick={handleCopyFeedbackBrief}>
              <ClipboardCopy size={14} /> Copiar pauta reunión
            </button>
            <button type="button" className="btn" onClick={handleExportCsv}>
              <Download size={14} /> Exportar CSV
            </button>
            <button type="button" className="btn" onClick={() => window.print()}>
              <Printer size={14} /> Imprimir
            </button>
          </div>
      </header>

      <section className="panel panel-pad">
        <p style={{ margin: 0, fontSize: 13, color: "var(--ink-600)", maxWidth: 880 }}>
          Evaluación documento por documento del material pedagógico (2025–2026) por ciclo y docente,
          contrastado contra el catálogo oficial de OA MINEDUC. Todos los documentos con hallazgos cuentan
          con <strong>copia destacada en amarillo y portada UTP</strong> (sin mover los originales) en{" "}
          <code>errores/</code> de Google Drive. Esas copias conservan los niveles de la revisión anterior.
        </p>
        <p style={{ margin: "6px 0 0", fontSize: 13, color: "var(--ink-600)", maxWidth: 880 }}>
          <strong>Crítico:</strong> impide responder o cambia la nota. <strong>Moderado:</strong> conviene
          corregirlo antes de volver a usar el material. <strong>Leve:</strong> detalle de forma; no cuenta como
          error.
        </p>

        {/* Selector de Ciclo + Buscador y Orden de Docentes */}
        <div
          className="no-print"
          style={{
            marginTop: 14,
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            gap: 10,
            flexWrap: "wrap",
            paddingTop: 12,
            borderTop: "1px solid var(--border-200)",
          }}
        >
          <div style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
            <button
              type="button"
              className={`audit-cat-chip ${cicloFilter === "" ? "active" : ""}`}
              onClick={() => {
                setCicloFilter("");
                setSelectedTeacher("ALL");
                setCursoFilter("");
                setAsigFilter("");
                setShowLimit(DOCS_STEP);
              }}
            >
              Todos los ciclos <strong className="tabular">({audit.meta.total_unique_docs})</strong>
            </button>
            {CYCLES.map((c) => {
              const st = cycleStats[c];
              if (!st || st.docs === 0) return null;
              return (
                <button
                  key={c}
                  type="button"
                  className={`audit-cat-chip ${cicloFilter === c ? "active" : ""}`}
                  onClick={() => {
                    setCicloFilter(c);
                    setSelectedTeacher("ALL");
                    setCursoFilter("");
                    setAsigFilter("");
                    setShowLimit(DOCS_STEP);
                  }}
                >
                  {c}{" "}
                  <strong className="tabular">
                    ({st.teachers.size} prof. · {st.docs} docs)
                  </strong>
                </button>
              );
            })}
          </div>

          <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
            <div style={{ position: "relative" }}>
              <Search
                size={13}
                style={{
                  position: "absolute",
                  left: 9,
                  top: "50%",
                  transform: "translateY(-50%)",
                  color: "var(--ink-400)",
                }}
              />
              <input
                type="text"
                className="input"
                style={{ paddingLeft: 28, width: 210, fontSize: 12.5 }}
                placeholder="Filtrar docente..."
                value={teacherSearch}
                onChange={(e) => setTeacherSearch(e.target.value)}
              />
            </div>
            <select
              className="select"
              style={{ fontSize: 12.5 }}
              value={teacherSort}
              onChange={(e) => setTeacherSort(e.target.value as TeacherSort)}
              aria-label="Ordenar docentes"
            >
              <option value="criticos">Ordenar: Más críticos</option>
              <option value="tasa">Ordenar: Mayor % con errores</option>
              <option value="docs">Ordenar: Más documentos</option>
              <option value="nombre">Ordenar: Alfabético (A–Z)</option>
            </select>
          </div>
        </div>

        {/* Selector de docentes */}
        <div className="audit-teacher-grid" style={{ marginTop: 12 }}>
          <button
            type="button"
            className={`audit-teacher-card ${selectedTeacher === "ALL" ? "active" : ""}`}
            onClick={() => {
              setSelectedTeacher("ALL");
              setCursoFilter("");
              setAsigFilter("");
              setShowLimit(DOCS_STEP);
            }}
          >
            <div className="audit-teacher-top">
              <span style={{ display: "inline-flex", alignItems: "center", gap: 6, fontWeight: 700 }}>
                <Users size={15} /> {cicloFilter ? `Todos · ${cicloFilter}` : "Vista consolidada"} (
                {scopedTeachers.length} doc.)
              </span>
              <span className="badge badge-navy tabular">{cycleScopedTotal.total} docs</span>
            </div>
            <div className="audit-kpi-row tabular">
              <span className="audit-pill crit">{cycleScopedTotal.crit} críticos</span>
              <span className="audit-pill mod">{cycleScopedTotal.mod} moderados</span>
              <span className="audit-pill leve">{cycleScopedTotal.leve} leves</span>
              <span className="audit-pill clean">{cycleScopedTotal.clean} limpios</span>
            </div>
            <div style={{ fontSize: 11.5, color: "var(--ink-500)", marginTop: 6 }}>
              {Math.round((100 * cycleScopedTotal.err) / Math.max(1, cycleScopedTotal.total))}% por
              corregir (incluye trabajos en dupla)
            </div>
          </button>

          {visibleTeachers.map((t) => {
            const topCatEntries = Object.entries(t.by_category)
              .sort((a, b) => b[1] - a[1])
              .slice(0, 3);
            const tCiclos = Array.from(t.ciclos);
            const cardFolderUrl =
              (cicloFilter && t.cycle_folders[cicloFilter]) ||
              t.folder_url;
            return (
              <div
                key={t.teacher}
                className={`audit-teacher-card ${selectedTeacher === t.teacher ? "active" : ""}`}
                role="button"
                tabIndex={0}
                onClick={() => {
                  setSelectedTeacher(t.teacher);
                  setCursoFilter("");
                  setAsigFilter("");
                  setShowLimit(DOCS_STEP);
                }}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    setSelectedTeacher(t.teacher);
                    setCursoFilter("");
                    setAsigFilter("");
                    setShowLimit(DOCS_STEP);
                  }
                }}
              >
                <div className="audit-teacher-top">
                  <span style={{ fontWeight: 700, fontSize: 13.5, color: "var(--navy-950)" }}>
                    {t.teacher}
                  </span>
                  <span className="badge badge-navy tabular">{t.total_docs} docs</span>
                </div>

                <div className="audit-kpi-row tabular">
                  <span className="audit-pill crit">{t.criticos} críticos</span>
                  <span className="audit-pill mod">{t.moderados} moderados</span>
                  <span className="audit-pill leve">{t.leves} leves</span>
                  <span className="audit-pill clean">{t.limpios} limpios</span>
                </div>

                <div className="audit-bar-track" title={`${t.tasa_error_pct}% con errores críticos o moderados`}>
                  <div
                    className="audit-bar-crit"
                    style={{ width: `${(100 * t.criticos) / Math.max(1, t.total_docs)}%` }}
                  />
                  <div
                    className="audit-bar-mod"
                    style={{ width: `${(100 * t.moderados) / Math.max(1, t.total_docs)}%` }}
                  />
                </div>

                <div style={{ fontSize: 11.5, color: "var(--ink-600)", marginTop: 6 }}>
                  <strong>{t.tasa_error_pct}%</strong> por corregir · 2025 ({t.docs_2025}) / 2026 ({t.docs_2026})
                </div>

                {topCatEntries.length > 0 && (
                  <div style={{ display: "flex", flexWrap: "wrap", gap: 4, marginTop: 6 }}>
                    {topCatEntries.map(([cat, cnt]) => (
                      <span key={cat} className="audit-mini-tag">
                        {AUDIT_CATEGORY_META[cat as AuditErrorCategory]?.shortLabel || cat} ({cnt})
                      </span>
                    ))}
                  </div>
                )}

                <div style={{ marginTop: 8, display: "flex", justifyContent: "space-between", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
                  <div style={{ display: "flex", gap: 4, flexWrap: "wrap" }}>
                    {!cicloFilter && tCiclos.length > 1 && tCiclos.map((c) => (
                      <button
                        key={c}
                        type="button"
                        className="version-pill"
                        onClick={(e) => {
                          e.stopPropagation();
                          setSelectedTeacher(t.teacher);
                          setCicloFilter(c);
                          setCursoFilter("");
                          setAsigFilter("");
                          setShowLimit(DOCS_STEP);
                        }}
                        title={`Ver solo ${c} de ${t.teacher}`}
                      >
                        {c === "Enseñanza Media" ? "Media" : c}
                      </button>
                    ))}
                    {!cicloFilter && tCiclos.length === 1 && (
                      <span style={{ fontSize: 10.5, color: "var(--ink-500)", fontWeight: 600 }}>
                        {tCiclos[0]}
                      </span>
                    )}
                  </div>
                  {t.con_errores > 0 && (
                    <a
                      href={cardFolderUrl}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="audit-folder-link"
                      onClick={(e) => e.stopPropagation()}
                    >
                      <FolderOpen size={12} /> Drive errores <ExternalLink size={11} />
                    </a>
                  )}
                </div>
              </div>
            );
          })}
        </div>

        {scopedTeachers.length > TEACHER_GRID_CAP && teacherSearch.trim() === "" && (
          <div className="no-print" style={{ marginTop: 10, textAlign: "center" }}>
            <button
              type="button"
              className="btn"
              onClick={() => setShowAllTeachers((v) => !v)}
            >
              {showAllTeachers
                ? `Mostrar resumen (${TEACHER_GRID_CAP} principales)`
                : `Ver todos los docentes (${scopedTeachers.length})`}
            </button>
          </div>
        )}
      </section>

      {/* Panel de patrones recurrentes y tendencia 2025 vs 2026 */}
      <section className="panel panel-pad">
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            gap: 10,
            flexWrap: "wrap",
            marginBottom: 10,
          }}
        >
          <h3 style={{ margin: 0, fontSize: 15, color: "var(--navy-900)" }}>
            Patrones de error detectados —{" "}
            {selectedTeacher === "ALL"
              ? cicloFilter
                ? `Consolidado ${cicloFilter}`
                : `Consolidado (${audit.teachers.length} docentes)`
              : `${selectedTeacher}${cicloFilter ? ` · ${cicloFilter}` : ""}`}
          </h3>
          <div style={{ display: "flex", gap: 10, fontSize: 12.5, color: "var(--ink-600)", flexWrap: "wrap" }}>
            <span className="tabular">
              <strong>2025:</strong> {yearTrend.y2025.total} docs ({yearTrend.y2025.crit} crít. ·{" "}
              {yearTrend.y2025.mod} mod. ·{" "}
              {yearTrend.y2025.total
                ? Math.round((100 * (yearTrend.y2025.crit + yearTrend.y2025.mod)) / yearTrend.y2025.total)
                : 0}
              %)
            </span>
            <span className="tabular">
              <strong>2026:</strong> {yearTrend.y2026.total} docs ({yearTrend.y2026.crit} crít. ·{" "}
              {yearTrend.y2026.mod} mod. ·{" "}
              {yearTrend.y2026.total
                ? Math.round((100 * (yearTrend.y2026.crit + yearTrend.y2026.mod)) / yearTrend.y2026.total)
                : 0}
              %)
            </span>
          </div>
        </div>

        <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
          <button
            type="button"
            className={`audit-cat-chip ${categoryFilter === "" ? "active" : ""}`}
            onClick={() => setCategoryFilter("")}
          >
            Todas las categorías
          </button>
          {(Object.keys(AUDIT_CATEGORY_META) as AuditErrorCategory[]).map((cat) => {
            const cnt = categoryCounts.get(cat) || 0;
            if (cnt === 0) return null;
            const meta = AUDIT_CATEGORY_META[cat];
            return (
              <button
                key={cat}
                type="button"
                className={`audit-cat-chip ${meta.tone} ${categoryFilter === cat ? "active" : ""}`}
                onClick={() => {
                  setCategoryFilter(categoryFilter === cat ? "" : cat);
                  if (severityFilter === "limpio") setSeverityFilter("todos");
                }}
              >
                {meta.label} <strong className="tabular">({cnt})</strong>
              </button>
            );
          })}
        </div>
      </section>

      {/* Barra de filtros */}
      <section className="panel panel-pad no-print">
        <div className="audit-filter-row">
          <div style={{ position: "relative", flex: "1 1 240px" }}>
            <Search
              size={14}
              style={{ position: "absolute", left: 10, top: "50%", transform: "translateY(-50%)", color: "var(--ink-400)" }}
            />
            <input
              type="text"
              className="input"
              style={{ paddingLeft: 32, width: "100%" }}
              placeholder="Buscar por archivo, docente, OA, tema o palabra clave del error..."
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                setShowLimit(DOCS_STEP);
              }}
            />
          </div>

          <select
            className="select"
            value={severityFilter}
            onChange={(e) => {
              setSeverityFilter(e.target.value as SeverityFilter);
              setShowLimit(DOCS_STEP);
            }}
            aria-label="Filtrar por severidad"
          >
            <option value="errores">Con errores (Críticos + Moderados)</option>
            <option value="critico">Solo Críticos</option>
            <option value="moderado">Solo Moderados</option>
            <option value="leve">Solo detalles leves</option>
            <option value="limpio">Sin hallazgos</option>
            <option value="todos">Todos los documentos</option>
          </select>

          <select
            className="select"
            value={cicloFilter}
            onChange={(e) => {
              setCicloFilter(e.target.value);
              setCursoFilter("");
              setShowLimit(DOCS_STEP);
            }}
            aria-label="Filtrar por ciclo"
          >
            <option value="">Todos los ciclos</option>
            <option value="1° Ciclo">1° Ciclo (Kínder–4° Básico)</option>
            <option value="2° Ciclo">2° Ciclo (5°–8° Básico)</option>
            <option value="Enseñanza Media">Enseñanza Media (1°–4° Medio)</option>
          </select>

          <select
            className="select"
            value={anioFilter}
            onChange={(e) => setAnioFilter(e.target.value)}
            aria-label="Filtrar por año"
          >
            <option value="">Todos los años</option>
            <option value="2025">2025</option>
            <option value="2026">2026</option>
          </select>

          <select
            className="select"
            value={cursoFilter}
            onChange={(e) => setCursoFilter(e.target.value)}
            aria-label="Filtrar por curso"
          >
            <option value="">Todos los cursos</option>
            {availableCursos.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>

          <select
            className="select"
            value={asigFilter}
            onChange={(e) => setAsigFilter(e.target.value)}
            aria-label="Filtrar por asignatura"
          >
            <option value="">Todas las asignaturas</option>
            {availableAsigs.map((a) => (
              <option key={a} value={a}>
                {a}
              </option>
            ))}
          </select>

          {(query || cicloFilter || categoryFilter || anioFilter || cursoFilter || asigFilter || severityFilter !== "errores") && (
            <button
              type="button"
              className="btn"
              onClick={() => {
                setQuery("");
                setCicloFilter("");
                setCategoryFilter("");
                setAnioFilter("");
                setCursoFilter("");
                setAsigFilter("");
                setSeverityFilter("errores");
                setShowLimit(DOCS_STEP);
              }}
            >
              Limpiar
            </button>
          )}
        </div>

        <div style={{ marginTop: 8, fontSize: 12.5, color: "var(--ink-500)" }}>
          Mostrando <strong className="tabular">{visibleItems.length}</strong> de{" "}
          <strong className="tabular">{filteredItems.length}</strong> documentos que cumplen los filtros.
        </div>
      </section>

      {/* Listado detallado de documentos auditados */}
      <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
        {visibleItems.map((it) => {
          const copyId = copyIdForItem(it);
          return (
            <article key={it.drive_id} className={`panel audit-doc-card sev-${it.severity}`}>
              <div className="audit-doc-header">
                <div style={{ minWidth: 0, flex: 1 }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap", marginBottom: 4 }}>
                    {it.severity === "critico" && (
                      <span className="audit-pill crit">
                        <AlertOctagon size={12} /> Crítico
                      </span>
                    )}
                    {it.severity === "moderado" && (
                      <span className="audit-pill mod">
                        <AlertTriangle size={12} /> Moderado
                      </span>
                    )}
                    {it.severity === "leve" && (
                      <span className="audit-pill leve">
                        <Info size={12} /> Leve
                      </span>
                    )}
                    {it.severity === "limpio" && (
                      <span className="audit-pill clean">
                        <CheckCircle2 size={12} /> Sin hallazgos
                      </span>
                    )}
                    {it.teachers.length > 0 && <span className="badge badge-navy">{it.teachers.join(" · ")}</span>}
                    <span className="badge">{it.anio}</span>
                    <span className="badge">{it.curso}</span>
                    <span className="badge">{it.asignatura}</span>
                    <span className="badge">{it.tipo}</span>
                    <span className="badge tabular" style={{ opacity: 0.75 }}>
                      {it.mat_id}
                    </span>
                  </div>

                  <h4
                    style={{ margin: "2px 0 0", fontSize: 14.5, color: "var(--navy-950)", wordBreak: "break-word" }}
                    title={it.name}
                  >
                    {displayName(it).title}
                  </h4>
                </div>

                <div className="no-print" style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                  <button
                    type="button"
                    className="btn btn-sm btn-primary"
                    onClick={() => handleOpenPreview(it, true)}
                    title={
                      copyId
                        ? "Previsualizar la copia en errores/ con errores marcados con destacador"
                        : "Previsualizar documento en Google Drive"
                    }
                  >
                    <Eye size={13} /> {copyId ? "Vista previa (destacado)" : "Vista previa"}
                  </button>
                  <a
                    href={`https://drive.google.com/file/d/${it.drive_id}/view`}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="btn btn-sm"
                  >
                    Original <ExternalLink size={11} />
                  </a>
                  {copyId && (
                    <a
                      href={`https://drive.google.com/file/d/${copyId}/view`}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="btn btn-sm"
                      title="Abrir copia con destacador en carpeta errores/"
                    >
                      Destacado en Drive <ExternalLink size={11} />
                    </a>
                  )}
                </div>
              </div>

              {it.hallazgos.length > 0 && (
                <ul className="audit-finding-summary">
                  {it.hallazgos.map((h, idx) => (
                    <li key={idx} className={h.severidad}>{h.titulo}</li>
                  ))}
                </ul>
              )}

              <details className="audit-details">
              <summary>Ver evidencia y sugerencia</summary>
              {/* Comparación OA declarado vs Contenido real */}
              <div className="audit-compare-grid">
                <div className="audit-compare-box">
                  <div className="audit-compare-label">Objetivo / OA declarado en el documento</div>
                  <div className="audit-compare-text">{it.objetivo_declarado || "No declara objetivo/OA"}</div>
                </div>
                <div className="audit-compare-box">
                  <div className="audit-compare-label">Contenido / ítems reales detectados</div>
                  <div className="audit-compare-text">{it.contenido_real}</div>
                </div>
              </div>

              {/* Hallazgos específicos */}
              {it.hallazgos.length > 0 && (
                <div className="audit-findings-list">
                  {it.hallazgos.map((h, idx) => {
                    const meta = AUDIT_CATEGORY_META[h.categoria];
                    return (
                      <div key={idx} className={`audit-finding-item ${h.severidad}`}>
                        <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap", marginBottom: 2 }}>
                          <span className={`audit-pill ${SEVERITY_PILL[h.severidad]}`}>
                            {SEVERITY_LABEL[h.severidad]} ·{" "}
                            {meta?.label || h.categoria}
                          </span>
                          <strong style={{ fontSize: 13, color: "var(--ink-900)" }}>{h.titulo}</strong>
                        </div>
                        <div style={{ fontSize: 12.5, color: "var(--ink-700)", lineHeight: 1.45 }}>
                          {h.evidencia}
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}

              {it.recomendacion && (
                <div className="audit-rec-box">
                  <strong>Sugerencia de retroalimentación:</strong> {it.recomendacion}
                </div>
              )}
              </details>
            </article>
          );
        })}

        {filteredItems.length === 0 && (
          <div className="panel panel-pad" style={{ textAlign: "center", color: "var(--ink-500)" }}>
            No se encontraron documentos con los filtros actuales.
          </div>
        )}

        {filteredItems.length > showLimit && (
          <div style={{ textAlign: "center", padding: 8 }}>
            <button type="button" className="btn btn-primary" onClick={() => setShowLimit((n) => n + DOCS_STEP)}>
              Mostrar más documentos ({filteredItems.length - showLimit} restantes)
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
