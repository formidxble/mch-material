import React, { useEffect, useState } from "react";
import { ArrowRightLeft, BookmarkCheck, BookmarkPlus, ExternalLink, Eye, FileSpreadsheet, FileText, Globe, Layers, Presentation, School } from "lucide-react";
import { getSourceBadgeClass, isExternalSource, type FileKind, type MaterialItem } from "../types";

interface MaterialCardProps {
  material: MaterialItem;
  versions?: MaterialItem[];
  isPlanned: boolean;
  plannedIds?: Set<string>;
  isRelocated?: boolean;
  onPreview: (m: MaterialItem) => void;
  onTogglePlan: (m: MaterialItem) => void;
  onRelocate: (m: MaterialItem) => void;
  onClickOa?: (oa: string) => void;
  showCourseBadge?: boolean;
}

const KIND_LABELS: Record<FileKind, string> = {
  pdf: "PDF",
  doc: "Word",
  ppt: "PPT",
  xls: "Excel",
  file: "Archivo",
};

function KindIcon({ kind }: { kind: FileKind }) {
  if (kind === "ppt") return <Presentation size={12} />;
  if (kind === "xls") return <FileSpreadsheet size={12} />;
  return <FileText size={12} />;
}

export default function MaterialCard({
  material,
  versions,
  isPlanned,
  plannedIds,
  isRelocated = false,
  onPreview,
  onTogglePlan,
  onRelocate,
  onClickOa,
  showCourseBadge = false,
}: MaterialCardProps) {
  const versionList = versions && versions.length > 1 ? versions : [material];
  const [selectedId, setSelectedId] = useState<string>(material.id);

  useEffect(() => {
    setSelectedId(material.id);
  }, [material.id]);

  const active = versionList.find((v) => v.id === selectedId) || material;
  const activePlanned = plannedIds ? plannedIds.has(active.id) : isPlanned;
  const external = isExternalSource(active.origen);
  const hasMultiple = versionList.length > 1;
  const yearsLabel = active.versionYears.length > 1 ? active.versionYears.join(" / ") : String(active.anio);

  return (
    <article className={`mat-card ${activePlanned ? "planned" : ""}`}>
      <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
        <div className="mat-card-top">
          <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
            <span className={`file-badge ${active.kind}`}>
              <KindIcon kind={active.kind} /> {KIND_LABELS[active.kind]}
            </span>
            <span className="badge badge-navy">{active.tipo}</span>
            <span
              className={`badge ${getSourceBadgeClass(active.origen)}`}
              title={
                external
                  ? `Material externo: ${active.origen}`
                  : "Material elaborado por docentes del Colegio Marina de Chile"
              }
            >
              {external ? <Globe size={11} /> : <School size={11} />}
              {active.origen}
            </span>
            {hasMultiple && (
              <span
                className="badge badge-versions"
                title={`Este material cuenta con ${versionList.length} versiones agrupadas (${yearsLabel}). Usa los botones inferiores para alternar entre versiones.`}
              >
                <Layers size={11} /> {versionList.length} versiones · {yearsLabel}
              </span>
            )}
            {isRelocated && (
              <span className="badge badge-warn" title="Reubicado visualmente (pendiente sincronizar en Drive)">
                Reubicado
              </span>
            )}
          </div>
          <span className="mono tabular" style={{ fontSize: 11.5, color: "var(--ink-500)", fontWeight: 600 }}>
            {active.anio}
          </span>
        </div>

        <div>
          <div className="mat-title">{active.name}</div>
          {showCourseBadge && (
            <div className="mat-sub">
              {active.curso} · {active.asignatura} · {active.unidad}
            </div>
          )}
        </div>

        {hasMultiple && (
          <div className="version-strip" role="group" aria-label="Seleccionar versión del material">
            <span className="version-strip-label">Versiones:</span>
            {versionList.map((v, idx) => (
              <button
                key={v.id}
                type="button"
                className={`version-pill ${v.id === active.id ? "active" : ""}`}
                onClick={() => setSelectedId(v.id)}
                title={`${v.name} (${v.anio} · ${KIND_LABELS[v.kind]})`}
              >
                {v.versionTag || `${v.anio}`}
                {idx === 0 && versionList.length > 1 ? " ★" : ""}
              </button>
            ))}
          </div>
        )}

        {active.extracto && (
          <div className="mat-excerpt" title={active.extracto}>
            {active.extracto}
          </div>
        )}

        <div style={{ display: "flex", flexWrap: "wrap", gap: 4 }}>
          {active.oas.length > 0 ? (
            active.oas.map((oa) => (
              <button
                key={oa}
                type="button"
                className="badge badge-ok mono"
                style={{ cursor: onClickOa ? "pointer" : "default" }}
                onClick={() => onClickOa?.(oa)}
                title={`Filtrar por ${oa}`}
              >
                {oa}
              </button>
            ))
          ) : (
            <span className="badge badge-neutral">Sin OA etiquetado</span>
          )}
          {!showCourseBadge && (
            <span className="badge badge-neutral">{active.unidad}</span>
          )}
        </div>
      </div>

      <div className="mat-actions">
        <button
          type="button"
          className="btn btn-sm btn-primary"
          onClick={() => onPreview(active)}
          title="Ver vista previa del documento aquí mismo"
        >
          <Eye size={13} /> Vista previa
        </button>

        <a
          href={active.driveUrl}
          target="_blank"
          rel="noopener noreferrer"
          className="btn btn-sm"
          title={
            active.kind === "doc"
              ? "Abrir documento completo en Google Docs (todas las páginas)"
              : "Abrir archivo completo en Google Drive"
          }
        >
          <ExternalLink size={12} />{" "}
          {active.kind === "doc" ? "Docs" : active.kind === "ppt" ? "Slides" : active.kind === "xls" ? "Sheets" : "Drive"}
        </a>

        <button
          type="button"
          className="btn btn-sm"
          onClick={() => onRelocate(active)}
          title="Marcar que no corresponde aquí o reubicar en otro curso/asignatura/unidad"
        >
          <ArrowRightLeft size={12} /> Reubicar
        </button>

        <button
          type="button"
          className={`btn btn-sm ${activePlanned ? "btn-ok" : ""}`}
          style={{ marginLeft: "auto" }}
          onClick={() => onTogglePlan(active)}
          title={activePlanned ? "Quitar de Mi Planificación" : "Agregar a Mi Planificación de Clase"}
        >
          {activePlanned ? <BookmarkCheck size={13} /> : <BookmarkPlus size={13} />}
          {activePlanned ? "En mi clase" : "Planificar"}
        </button>
      </div>
    </article>
  );
}
