import React, { useMemo, useRef, useState } from "react";
import { ArrowRightLeft, BookmarkCheck, BookmarkPlus, ExternalLink, Eye, Layers, LayoutGrid, List, RotateCcw, Search, SlidersHorizontal } from "lucide-react";
import { CICLO_ORDER, FUENTE_ORDER, getSourceBadgeClass, groupMaterialsForDisplay, isExternalSource, normText, sortCursos, type BancoDataset, type MaterialItem } from "../types";
import { displayExcerpt, displayName, sortGroups, type MaterialSort } from "../display";
import MaterialCard from "./MaterialCard";

interface VisualSearchProps {
  dataset: BancoDataset;
  plannedIds: Set<string>;
  relocatedIds: Set<string>;
  onPreview: (m: MaterialItem) => void;
  onTogglePlan: (m: MaterialItem) => void;
  onRelocate: (m: MaterialItem) => void;
}

export default function VisualSearch({
  dataset,
  plannedIds,
  relocatedIds,
  onPreview,
  onTogglePlan,
  onRelocate,
}: VisualSearchProps) {
  const [q, setQ] = useState("");
  const [ciclo, setCiclo] = useState("");
  const [curso, setCurso] = useState("");
  const [asig, setAsig] = useState("");
  const [unidad, setUnidad] = useState("");
  const [tipo, setTipo] = useState("");
  const [origen, setOrigen] = useState("");
  const [anio, setAnio] = useState("");
  const [collapseVersions, setCollapseVersions] = useState(true);
  const [moreFiltersOpen, setMoreFiltersOpen] = useState(false);
  const [viewMode, setViewMode] = useState<"cards" | "table">("cards");
  const [sort, setSort] = useState<MaterialSort>("recientes");
  const [page, setPage] = useState(1);
  const resultsRef = useRef<HTMLDivElement | null>(null);
  const pageSize = viewMode === "cards" ? 24 : 35;

  const extraFiltersCount =
    (ciclo ? 1 : 0) +
    (unidad ? 1 : 0) +
    (origen ? 1 : 0) +
    (anio ? 1 : 0) +
    (!collapseVersions ? 1 : 0);

  const allMaterialsById = useMemo(() => {
    const map = new Map<string, MaterialItem>();
    for (const m of dataset.materials) map.set(m.id, m);
    return map;
  }, [dataset.materials]);

  const cursosFacet = useMemo(() => {
    const s = new Set<string>();
    for (const m of dataset.materials) {
      if (!ciclo || m.ciclo === ciclo) s.add(m.curso);
    }
    return sortCursos(Array.from(s));
  }, [dataset.materials, ciclo]);

  const asigsFacet = useMemo(() => {
    const s = new Set<string>();
    for (const m of dataset.materials) {
      if ((!ciclo || m.ciclo === ciclo) && (!curso || m.curso === curso)) s.add(m.asignatura);
    }
    return Array.from(s).sort((a, b) => a.localeCompare(b, "es"));
  }, [dataset.materials, ciclo, curso]);

  const tiposFacet = useMemo(
    () => Array.from(new Set(dataset.materials.map((m) => m.tipo))).sort((a, b) => a.localeCompare(b, "es")),
    [dataset.materials],
  );

  const origenCounts = useMemo(() => {
    const map = new Map<string, number>();
    let extTotal = 0;
    for (const m of dataset.materials) {
      map.set(m.origen, (map.get(m.origen) || 0) + 1);
      if (isExternalSource(m.origen)) extTotal++;
    }
    return { map, extTotal };
  }, [dataset.materials]);

  const filtered = useMemo(() => {
    const tokens = normText(q).split(/\s+/).filter(Boolean);
    return dataset.materials.filter((m) => {
      if (ciclo && m.ciclo !== ciclo) return false;
      if (curso && m.curso !== curso) return false;
      if (asig && m.asignatura !== asig) return false;
      if (unidad && m.unidad !== unidad) return false;
      if (tipo && m.tipo !== tipo) return false;
      if (origen === "__EXT__") {
        if (!isExternalSource(m.origen)) return false;
      } else if (origen && m.origen !== origen) {
        return false;
      }
      if (anio === "__CROSS__") {
        if (!m.hasCrossYearVersions) return false;
      } else if (anio === "__MULTI__") {
        if (m.versionCount < 2) return false;
      } else if (anio && String(m.anio) !== anio) {
        return false;
      }
      for (const tok of tokens) {
        if (!m.searchText.includes(tok)) return false;
      }
      return true;
    });
  }, [dataset.materials, q, ciclo, curso, asig, unidad, tipo, origen, anio]);

  const grouped = useMemo(
    () => sortGroups(groupMaterialsForDisplay(filtered, allMaterialsById, collapseVersions), sort),
    [filtered, allMaterialsById, collapseVersions, sort],
  );

  const totalPages = Math.max(1, Math.ceil(grouped.length / pageSize));
  const safePage = Math.min(page, totalPages);
  const pageItems = grouped.slice((safePage - 1) * pageSize, safePage * pageSize);

  const goToPage = (next: number) => {
    setPage(Math.min(totalPages, Math.max(1, next)));
    resultsRef.current?.scrollIntoView({ block: "start" });
  };

  const reset = () => {
    setQ("");
    setCiclo("");
    setCurso("");
    setAsig("");
    setUnidad("");
    setTipo("");
    setOrigen("");
    setAnio("");
    setCollapseVersions(true);
    setPage(1);
  };

  return (
    <section aria-label="Buscador visual global de materiales">
      <div className="section-head is-joined">
        <div>
          <h1>Buscador Global</h1>
          <p>
            Busca por tema, OA (ej. <code>OA 3</code>), contenido del encabezado, curso o tipo de evaluación en todo el colegio.
          </p>
        </div>
        <div className="segmented" role="group" aria-label="Modo de visualización">
          <button
            type="button"
            className={`segmented-btn ${viewMode === "cards" ? "active" : ""}`}
            aria-pressed={viewMode === "cards"}
            onClick={() => {
              setViewMode("cards");
              setPage(1);
            }}
          >
            <LayoutGrid size={14} /> Tarjetas
          </button>
          <button
            type="button"
            className={`segmented-btn ${viewMode === "table" ? "active" : ""}`}
            aria-pressed={viewMode === "table"}
            onClick={() => {
              setViewMode("table");
              setPage(1);
            }}
          >
            <List size={14} /> Tabla
          </button>
        </div>
      </div>

      <div className="hero-band">
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
          <div className="search-wrap" style={{ flex: "1 1 260px" }}>
            <Search size={15} />
            <input
              type="search"
              className="input"
              aria-label="Buscar en todo el banco"
              placeholder="Ej. fracciones, fotosíntesis, comprensión lectora, OA 4, rúbrica..."
              value={q}
              onChange={(e) => {
                setQ(e.target.value);
                setPage(1);
              }}
            />
          </div>

          <select
            className="select"
            style={{ width: 155 }}
            aria-label="Filtrar por curso"
            value={curso}
            onChange={(e) => {
              setCurso(e.target.value);
              setAsig("");
              setPage(1);
            }}
          >
            <option value="">Curso: Todos</option>
            {cursosFacet.map((c) => (
              <option key={c} value={c}>{c}</option>
            ))}
          </select>

          <select
            className="select"
            style={{ width: 175 }}
            aria-label="Filtrar por asignatura"
            value={asig}
            onChange={(e) => {
              setAsig(e.target.value);
              setPage(1);
            }}
          >
            <option value="">Asignatura: Todas</option>
            {asigsFacet.map((a) => (
              <option key={a} value={a}>{a}</option>
            ))}
          </select>

          <select
            className="select"
            style={{ width: 155 }}
            aria-label="Filtrar por tipo de material"
            value={tipo}
            onChange={(e) => {
              setTipo(e.target.value);
              setPage(1);
            }}
          >
            <option value="">Tipo: Todos</option>
            {tiposFacet.map((t) => (
              <option key={t} value={t}>{t}</option>
            ))}
          </select>

          <button
            type="button"
            className={`btn btn-sm ${moreFiltersOpen || extraFiltersCount > 0 ? "btn-primary" : ""}`}
            onClick={() => setMoreFiltersOpen((v) => !v)}
            aria-expanded={moreFiltersOpen}
          >
            <SlidersHorizontal size={13} /> Más filtros
            {extraFiltersCount > 0 && <span className="filter-count-dot tabular">{extraFiltersCount}</span>}
          </button>

          {(q || ciclo || curso || asig || unidad || tipo || origen || anio || !collapseVersions) && (
            <button
              type="button"
              className="btn btn-sm"
              onClick={reset}
            >
              <RotateCcw size={13} /> Limpiar
            </button>
          )}
        </div>

        {moreFiltersOpen && (
          <div className="filter-drawer-grid" style={{ paddingTop: 10, borderTop: "1px solid #4262ea" }}>
            <select
              className="select"
              aria-label="Filtrar por ciclo"
              value={ciclo}
              onChange={(e) => {
                setCiclo(e.target.value);
                setCurso("");
                setAsig("");
                setPage(1);
              }}
            >
              <option value="">Ciclo: Todos</option>
              {CICLO_ORDER.map((c) => (
                <option key={c} value={c}>{c}</option>
              ))}
            </select>

            <select
              className="select"
              aria-label="Filtrar por unidad"
              value={unidad}
              onChange={(e) => {
                setUnidad(e.target.value);
                setPage(1);
              }}
            >
              <option value="">Unidad: Todas</option>
              <option value="Unidad 1">Unidad 1</option>
              <option value="Unidad 2">Unidad 2</option>
              <option value="Unidad 3">Unidad 3</option>
              <option value="Unidad 4">Unidad 4</option>
              <option value="Transversal">Transversal</option>
            </select>

            <select
              className="select"
              value={origen}
              onChange={(e) => {
                setOrigen(e.target.value);
                setPage(1);
              }}
              aria-label="Filtrar por origen del material"
            >
              <option value="">Origen: Todos</option>
              <option value="Docentes Colegio">
                Docentes Colegio ({(origenCounts.map.get("Docentes Colegio") || 0).toLocaleString("es-CL")})
              </option>
              <option value="__EXT__">
                Solo Externos ({origenCounts.extTotal.toLocaleString("es-CL")})
              </option>
              {FUENTE_ORDER.filter((f) => f !== "Docentes Colegio" && (origenCounts.map.get(f) || 0) > 0).map((f) => (
                <option key={f} value={f}>
                  ↳ {f} ({origenCounts.map.get(f) || 0})
                </option>
              ))}
            </select>

            <select
              className="select"
              aria-label="Filtrar por año o versiones"
              value={anio}
              onChange={(e) => {
                setAnio(e.target.value);
                setPage(1);
              }}
            >
              <option value="">Año / Versiones: Todos</option>
              <option value="2026">Solo 2026</option>
              <option value="2025">Solo 2025</option>
              <option value="__CROSS__">Versiones 2025 + 2026</option>
              <option value="__MULTI__">Todos con varias versiones</option>
            </select>

            <label style={{ display: "inline-flex", alignItems: "center", gap: 7, fontSize: 12.5, fontWeight: 600, cursor: "pointer", padding: "6px 4px" }}>
              <input
                type="checkbox"
                checked={collapseVersions}
                onChange={(e) => {
                  setCollapseVersions(e.target.checked);
                  setPage(1);
                }}
              />
              Agrupar versiones
            </label>
          </div>
        )}
      </div>

      <div className="results-bar" ref={resultsRef}>
        <span className="tabular" role="status">
          <strong>{grouped.length.toLocaleString("es-CL")}</strong> {grouped.length === 1 ? "material" : "materiales"}
          {filtered.length > grouped.length &&
            ` (${filtered.length.toLocaleString("es-CL")} archivos contando versiones)`}
          {totalPages > 1 && ` · Página ${safePage} de ${totalPages}`}
        </span>
        <label className="results-sort">
          Ordenar
          <select
            className="select"
            value={sort}
            onChange={(e) => {
              setSort(e.target.value as MaterialSort);
              setPage(1);
            }}
          >
            <option value="recientes">Más recientes</option>
            <option value="nombre">Nombre (A–Z)</option>
            <option value="catalogo">Orden del catálogo</option>
          </select>
        </label>
      </div>

      {grouped.length === 0 ? (
        <div className="panel empty-state">
          <strong>No encontramos materiales{q.trim() ? ` para “${q.trim()}”` : " con estos filtros"}.</strong>
          <p>Prueba con menos palabras o quita algún filtro. La búsqueda no distingue tildes ni mayúsculas.</p>
          <button type="button" className="btn" onClick={reset}>
            <RotateCcw size={13} /> Limpiar búsqueda y filtros
          </button>
        </div>
      ) : viewMode === "cards" ? (
        <div className="cards-grid">
          {pageItems.map(({ primary, versions }) => (
            <MaterialCard
              key={primary.id}
              material={primary}
              versions={versions}
              isPlanned={plannedIds.has(primary.id)}
              plannedIds={plannedIds}
              isRelocated={relocatedIds.has(primary.id)}
              onPreview={onPreview}
              onTogglePlan={onTogglePlan}
              onRelocate={onRelocate}
              showCourseBadge
              oaCatalog={dataset.oaCatalog}
            />
          ))}
        </div>
      ) : (
        <div className="panel">
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Archivo y encabezado</th>
                  <th>Curso / Asignatura</th>
                  <th>Unidad / OA</th>
                  <th>Tipo / Origen / Fecha</th>
                  <th style={{ textAlign: "right" }}>Acciones</th>
                </tr>
              </thead>
              <tbody>
                {pageItems.map(({ primary: m, versions }) => {
                  const planned = plannedIds.has(m.id);
                  const relocated = relocatedIds.has(m.id);
                  const name = displayName(m);
                  const excerpt = displayExcerpt(m.extracto);
                  return (
                    <tr key={m.id}>
                      <td>
                        <div style={{ fontWeight: 700, color: "var(--navy-950)", display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
                          <span title={m.name}>{name.title}</span>
                          {versions.length > 1 && (
                            <span className="badge badge-versions">
                              <Layers size={11} /> {versions.length} versiones ({m.versionYears.join(" / ")})
                            </span>
                          )}
                          {relocated && <span className="badge badge-warn">Reubicado</span>}
                        </div>
                        {versions.length > 1 && (
                          <div style={{ display: "flex", gap: 4, flexWrap: "wrap", marginTop: 4 }}>
                            {versions.map((v) => (
                              <button
                                key={v.id}
                                type="button"
                                className={`version-pill ${v.id === m.id ? "active" : ""}`}
                                onClick={() => onPreview(v)}
                                title={`Abrir vista previa de ${v.name}`}
                              >
                                {v.versionTag || String(v.anio)}
                              </button>
                            ))}
                          </div>
                        )}
                        {excerpt && (
                          <div style={{ fontSize: 11.5, color: "var(--ink-500)", marginTop: 2 }}>
                            {excerpt.length > 125 ? `${excerpt.slice(0, 125).trimEnd()}…` : excerpt}
                          </div>
                        )}
                      </td>
                      <td>
                        <strong>{m.curso}</strong>
                        <div style={{ fontSize: 11.5, color: "var(--ink-700)" }}>{m.asignatura}</div>
                      </td>
                      <td>
                        <span className="badge badge-neutral">{m.unidad}</span>
                        <div style={{ display: "flex", flexWrap: "wrap", gap: 3, marginTop: 4 }}>
                          {m.oas.map((o) => (
                            <span key={o} className="badge badge-ok mono">{o}</span>
                          ))}
                        </div>
                      </td>
                      <td>
                        <div style={{ display: "flex", flexWrap: "wrap", gap: 4 }}>
                          <span className="badge badge-navy">{m.tipo}</span>
                          <span className={`badge ${getSourceBadgeClass(m.origen)}`}>{m.origen}</span>
                        </div>
                        <div className="mono tabular" style={{ fontSize: 11.5, color: "var(--ink-500)", marginTop: 3 }}>
                          {name.dateLabel}
                        </div>
                      </td>
                      <td style={{ textAlign: "right", whiteSpace: "nowrap" }}>
                        <div style={{ display: "inline-flex", gap: 5 }}>
                          <button type="button" className="btn btn-sm btn-primary" onClick={() => onPreview(m)}>
                            <Eye size={12} /> Ver
                          </button>
                          <button type="button" className="btn btn-sm" onClick={() => onRelocate(m)} title="Reubicar o marcar que no corresponde" aria-label="Reubicar o marcar que no corresponde">
                            <ArrowRightLeft size={12} />
                          </button>
                          <a href={m.driveUrl} target="_blank" rel="noopener noreferrer" className="btn btn-sm" title="Abrir en Drive" aria-label="Abrir en Drive">
                            <ExternalLink size={12} />
                          </a>
                          <button
                            type="button"
                            className={`btn btn-sm ${planned ? "btn-ok" : ""}`}
                            onClick={() => onTogglePlan(m)}
                            title={planned ? "Quitar de Mi Planificación" : "Agregar a Mi Planificación"}
                            aria-label={planned ? "Quitar de Mi Planificación" : "Agregar a Mi Planificación"}
                          >
                            {planned ? <BookmarkCheck size={12} /> : <BookmarkPlus size={12} />}
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {totalPages > 1 && (
        <div style={{ display: "flex", justifyContent: "center", gap: 8, marginTop: 18 }}>
          <button
            type="button"
            className="btn"
            disabled={safePage <= 1}
            onClick={() => goToPage(safePage - 1)}
          >
            Anterior
          </button>
          <span className="tabular" style={{ alignSelf: "center", padding: "0 6px" }}>
            {safePage} / {totalPages}
          </span>
          <button
            type="button"
            className="btn"
            disabled={safePage >= totalPages}
            onClick={() => goToPage(safePage + 1)}
          >
            Siguiente
          </button>
        </div>
      )}
    </section>
  );
}
