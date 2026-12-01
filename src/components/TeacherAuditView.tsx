import React, { useMemo, useState } from "react";
import {
  AlertOctagon,
  AlertTriangle,
  CheckCircle2,
  ClipboardCopy,
  Download,
  ExternalLink,
  Eye,
  FolderOpen,
  Printer,
  Search,
  Users,
} from "lucide-react";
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

type SeverityFilter = "errores" | "critico" | "moderado" | "limpio" | "todos";

function cicloOfCurso(curso: string): "1° Ciclo" | "2° Ciclo" | "Otro" {
  if (["Kínder", "1° Básico", "2° Básico", "3° Básico", "4° Básico"].includes(curso)) return "1° Ciclo";
  if (["5° Básico", "6° Básico", "7° Básico", "8° Básico"].includes(curso)) return "2° Ciclo";
  return "Otro";
}

export default function TeacherAuditView({ audit, dataset, onPreview, onCopyText }: Props) {
  const [selectedTeacher, setSelectedTeacher] = useState<string>("ALL");
  const [cicloFilter, setCicloFilter] = useState<string>("");
  const [severityFilter, setSeverityFilter] = useState<SeverityFilter>("errores");
  const [categoryFilter, setCategoryFilter] = useState<string>("");
  const [anioFilter, setAnioFilter] = useState<string>("");
  const [cursoFilter, setCursoFilter] = useState<string>("");
  const [asigFilter, setAsigFilter] = useState<string>("");
  const [query, setQuery] = useState<string>("");
  const [showLimit, setShowLimit] = useState<number>(60);

  const materialById = useMemo(() => {
    const map = new Map<string, MaterialItem>();
    for (const m of dataset.materials) {
      map.set(m.id, m);
      map.set(m.driveId, m);
    }
    return map;
  }, [dataset.materials]);

  const activeSummary = useMemo(
    () => audit.teachers.find((t) => t.teacher === selectedTeacher) || null,
    [audit.teachers, selectedTeacher],
  );

  const teacherScopedItems = useMemo(() => {
    return audit.items.filter((it) => {
      if (selectedTeacher !== "ALL" && !it.teachers.includes(selectedTeacher)) return false;
      if (cicloFilter && cicloOfCurso(it.curso) !== cicloFilter) return false;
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
      for (const cat of it.error_categories) {
        map.set(cat, (map.get(cat) || 0) + 1);
      }
    }
    return map;
  }, [teacherScopedItems]);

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
      if (severityFilter === "errores" && it.severity === "limpio") return false;
      if (severityFilter === "critico" && it.severity !== "critico") return false;
      if (severityFilter === "moderado" && it.severity !== "moderado") return false;
      if (severityFilter === "limpio" && it.severity !== "limpio") return false;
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
    const sevRank = { critico: 0, moderado: 1, limpio: 2 };
    return list.sort((a, b) => {
      const sr = sevRank[a.severity] - sevRank[b.severity];
      if (sr !== 0) return sr;
      if (b.hallazgos.length !== a.hallazgos.length) return b.hallazgos.length - a.hallazgos.length;
      if (b.anio !== a.anio) return b.anio - a.anio;
      return a.name.localeCompare(b.name, "es");
    });
  }, [teacherScopedItems, severityFilter, categoryFilter, anioFilter, cursoFilter, asigFilter, query]);

  const visibleItems = filteredItems.slice(0, showLimit);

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
    const label = activeSummary ? activeSummary.teacher : "Las 4 docentes auditadas (2025–2026)";
    const errs = teacherScopedItems.filter((x) => x.severity !== "limpio");
    const crits = errs.filter((x) => x.severity === "critico");
    const mods = errs.filter((x) => x.severity === "moderado");
    const topCats = Array.from(categoryCounts.entries())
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

    const folderUrl = activeSummary ? activeSummary.folder_url : audit.meta.errores_folder_url;
    const brief = [
      `PAUTA DE RETROALIMENTACIÓN UTP (2025–2026) — ${label}`,
      `Documentos revisados: ${teacherScopedItems.length} | Críticos: ${crits.length} | Moderados: ${mods.length} | Sin errores: ${teacherScopedItems.length - errs.length}`,
      `Carpeta Drive con copias de respaldo (errores/): ${folderUrl}`,
      "",
      "PATRONES RECURRENTES DETECTADOS:",
      topCats || "- Sin patrones de error.",
      "",
      "EJEMPLOS CRÍTICOS PRIORITARIOS PARA REVISIÓN EN REUNIÓN:",
      sampleCrits || "- Sin hallazgos críticos.",
    ].join("\n");

    onCopyText(brief, `Pauta de retroalimentación copiada (${label})`);
  };

  const handleExportCsv = () => {
    const header = [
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
    const slug = selectedTeacher === "ALL" ? "4_docentes" : selectedTeacher.toLowerCase().replace(/\s+/g, "_");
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

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      {/* Cabecera ejecutiva */}
      <section className="panel panel-pad">
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "flex-start",
            gap: 12,
            flexWrap: "wrap",
          }}
        >
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
              <span className="badge badge-danger" style={{ fontWeight: 700 }}>
                <AlertOctagon size={12} /> Auditoría Curricular UTP · 2025–2026
              </span>
              <span className="badge badge-navy tabular">
                {audit.meta.total_unique_docs} documentos únicos auditados
              </span>
              <span className="badge badge-warn tabular">
                {audit.meta.total_con_errores} con hallazgos ({audit.meta.total_criticos} críticos ·{" "}
                {audit.meta.total_moderados} moderados)
              </span>
            </div>
            <h2 style={{ margin: "8px 0 4px", fontSize: 19, color: "var(--navy-950)" }}>
              Revisión Exhaustiva de Material Docente — Coherencia OA y Calidad Técnica
            </h2>
            <p style={{ margin: 0, fontSize: 13, color: "var(--ink-600)", maxWidth: 860 }}>
              Evaluación documento por documento del material pedagógico (2025–2026) elaborado por{" "}
              <strong>Docente</strong>, <strong>Docente</strong>, <strong>Docente</strong> y{" "}
              <strong>Docente</strong>, contrastado contra el catálogo oficial de OA MINEDUC. Todos los
              documentos con hallazgos fueron <strong>copiados</strong> (sin mover los originales) a la carpeta{" "}
              <code>errores/</code> en Google Drive.
            </p>
          </div>

          <div className="no-print" style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <a
              href={
                activeSummary && cicloFilter === "2° Ciclo" && activeSummary.folder_2c_url
                  ? activeSummary.folder_2c_url
                  : activeSummary
                    ? activeSummary.folder_url
                    : audit.meta.errores_folder_url
              }
              target="_blank"
              rel="noopener noreferrer"
              className="btn btn-primary"
            >
              <FolderOpen size={14} />{" "}
              {activeSummary && cicloFilter === "2° Ciclo" && activeSummary.folder_2c_url
                ? `Carpeta errores/${activeSummary.teacher} — 2° Ciclo`
                : activeSummary
                  ? `Carpeta errores/${activeSummary.teacher}`
                  : "Abrir carpeta errores/"}
              <ExternalLink size={12} />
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
        </div>

        {/* Selector de las 4 docentes */}
        <div className="audit-teacher-grid" style={{ marginTop: 14 }}>
          <button
            type="button"
            className={`audit-teacher-card ${selectedTeacher === "ALL" ? "active" : ""}`}
            onClick={() => {
              setSelectedTeacher("ALL");
              setCicloFilter("");
              setCursoFilter("");
              setAsigFilter("");
              setShowLimit(60);
            }}
          >
            <div className="audit-teacher-top">
              <span style={{ display: "inline-flex", alignItems: "center", gap: 6, fontWeight: 700 }}>
                <Users size={15} /> Vista consolidada (4 docentes)
              </span>
              <span className="badge badge-navy tabular">{audit.meta.total_unique_docs} docs</span>
            </div>
            <div className="audit-kpi-row tabular">
              <span className="audit-pill crit">{audit.meta.total_criticos} críticos</span>
              <span className="audit-pill mod">{audit.meta.total_moderados} moderados</span>
              <span className="audit-pill clean">{audit.meta.total_limpios} limpios</span>
            </div>
            <div style={{ fontSize: 11.5, color: "var(--ink-500)", marginTop: 6 }}>
              {Math.round((100 * audit.meta.total_con_errores) / Math.max(1, audit.meta.total_unique_docs))}% con
              observaciones (incluye trabajos en dupla)
            </div>
          </button>

          {audit.teachers.map((t) => {
            const topCatEntries = Object.entries(t.by_category)
              .sort((a, b) => b[1] - a[1])
              .slice(0, 3);
            const has2c = t.cursos.some((c) => cicloOfCurso(c) === "2° Ciclo");
            return (
              <div
                key={t.teacher}
                className={`audit-teacher-card ${selectedTeacher === t.teacher ? "active" : ""}`}
                role="button"
                tabIndex={0}
                onClick={() => {
                  setSelectedTeacher(t.teacher);
                  setCicloFilter("");
                  setCursoFilter("");
                  setAsigFilter("");
                  setShowLimit(60);
                }}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    setSelectedTeacher(t.teacher);
                    setCicloFilter("");
                    setCursoFilter("");
                    setAsigFilter("");
                    setShowLimit(60);
                  }
                }}
              >
                <div className="audit-teacher-top">
                  <span style={{ fontWeight: 700, fontSize: 14, color: "var(--navy-950)" }}>
                    {t.teacher}
                  </span>
                  <span className="badge badge-navy tabular">{t.total_docs} docs</span>
                </div>

                <div className="audit-kpi-row tabular">
                  <span className="audit-pill crit">{t.criticos} críticos</span>
                  <span className="audit-pill mod">{t.moderados} moderados</span>
                  <span className="audit-pill clean">{t.limpios} limpios</span>
                </div>

                <div className="audit-bar-track" title={`${t.tasa_error_pct}% con errores`}>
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
                  <strong>{t.tasa_error_pct}%</strong> con hallazgos · 2025 ({t.docs_2025}) / 2026 ({t.docs_2026})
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
                  {has2c ? (
                    <button
                      type="button"
                      className={`version-pill ${selectedTeacher === t.teacher && cicloFilter === "2° Ciclo" ? "active" : ""}`}
                      onClick={(e) => {
                        e.stopPropagation();
                        setSelectedTeacher(t.teacher);
                        setCicloFilter("2° Ciclo");
                        setCursoFilter("");
                        setAsigFilter("");
                        setShowLimit(60);
                      }}
                      title={`Ver solo material de 2° Ciclo (5° a 8° Básico) de ${t.teacher}`}
                    >
                      Solo 2° Ciclo
                    </button>
                  ) : (
                    <span />
                  )}
                  <a
                    href={t.folder_2c_url && selectedTeacher === t.teacher && cicloFilter === "2° Ciclo" ? t.folder_2c_url : t.folder_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="audit-folder-link"
                    onClick={(e) => e.stopPropagation()}
                  >
                    <FolderOpen size={12} /> Drive errores <ExternalLink size={11} />
                  </a>
                </div>
              </div>
            );
          })}
        </div>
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
            {selectedTeacher === "ALL" ? "Consolidado 4 docentes" : selectedTeacher}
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
                  if (severityFilter === "limpio") setSeverityFilter("errores");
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
              placeholder="Buscar por archivo, OA, tema o palabra clave del error..."
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                setShowLimit(60);
              }}
            />
          </div>

          <select
            className="select"
            value={severityFilter}
            onChange={(e) => {
              setSeverityFilter(e.target.value as SeverityFilter);
              setShowLimit(60);
            }}
            aria-label="Filtrar por severidad"
          >
            <option value="errores">Con errores (Críticos + Moderados)</option>
            <option value="critico">Solo Críticos</option>
            <option value="moderado">Solo Moderados</option>
            <option value="limpio">Sin errores relevantes</option>
            <option value="todos">Todos los documentos</option>
          </select>

          <select
            className="select"
            value={cicloFilter}
            onChange={(e) => {
              setCicloFilter(e.target.value);
              setCursoFilter("");
              setShowLimit(60);
            }}
            aria-label="Filtrar por ciclo"
          >
            <option value="">Todos los ciclos</option>
            <option value="1° Ciclo">1° Ciclo (1°–4° Básico)</option>
            <option value="2° Ciclo">2° Ciclo (5°–8° Básico)</option>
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
                setShowLimit(60);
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
                    {it.severity === "limpio" && (
                      <span className="audit-pill clean">
                        <CheckCircle2 size={12} /> Sin errores relevantes
                      </span>
                    )}
                    <span className="badge badge-navy">{it.teachers.join(" · ")}</span>
                    <span className="badge">{it.anio}</span>
                    <span className="badge">{it.curso}</span>
                    <span className="badge">{it.asignatura}</span>
                    <span className="badge">{it.tipo}</span>
                    <span className="badge tabular" style={{ opacity: 0.75 }}>
                      {it.mat_id}
                    </span>
                  </div>

                  <h4 style={{ margin: "2px 0 0", fontSize: 14.5, color: "var(--navy-950)", wordBreak: "break-word" }}>
                    {it.name}
                  </h4>
                </div>

                <div className="no-print" style={{ display: "flex", gap: 6, flexWrap: "wrap", flexShrink: 0 }}>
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
                          <span className={`audit-pill ${h.severidad === "critico" ? "crit" : "mod"}`}>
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
            <button type="button" className="btn btn-primary" onClick={() => setShowLimit((n) => n + 60)}>
              Mostrar más documentos ({filteredItems.length - showLimit} restantes)
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
