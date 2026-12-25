import React, { useEffect, useState } from "react";
import { ArrowRightLeft, BookmarkCheck, BookmarkPlus, ExternalLink, Eye, FileSpreadsheet, FileText, Globe, Presentation } from "lucide-react";
import { displayExcerpt, displayName } from "../display";
import { getSourceBadgeClass, isExternalSource, type FileKind, type MaterialItem, type OaEntry } from "../types";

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
  showUnit?: boolean;
  oaCatalog?: Record<string, OaEntry[]>;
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
  showUnit = false,
  oaCatalog,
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
  const { title, dateLabel } = displayName(active);
  const excerpt = displayExcerpt(active.extracto);
  const context = showCourseBadge
    ? `${active.curso} · ${active.asignatura} · ${active.unidad}`
    : showUnit
      ? active.unidad
      : "";
  const openIn =
    active.kind === "doc"
      ? "Google Docs"
      : active.kind === "ppt"
        ? "Google Slides"
        : active.kind === "xls"
          ? "Google Sheets"
          : "Google Drive";
  const catalogUnit = active.curso === "Electivos" ? "General" : active.unidad;
  const catalogOas = oaCatalog?.[`${active.curso}|${active.asignatura}|${catalogUnit}`];
  const describeOa = (code: string) => {
    const desc = catalogOas?.find((o) => o.oa === code)?.desc;
    return [desc ? `${code}: ${desc}` : code, onClickOa ? "Clic para filtrar" : ""].filter(Boolean).join("\n");
  };

  return (
    <article className={`mat-card ${activePlanned ? "planned" : ""}`}>
      <div className="mat-body">
        <div className="mat-card-top">
          <div className="mat-kind">
            <span className={`file-badge ${active.kind}`}>
              <KindIcon kind={active.kind} /> {KIND_LABELS[active.kind]}
            </span>
            <span className="mat-type">{active.tipo}</span>
          </div>
          <span className="mat-date tabular">{dateLabel}</span>
        </div>

        <div>
          <h3 className="mat-title" title={active.name}>{title}</h3>
          {context && <div className="mat-sub">{context}</div>}
        </div>

        {(external || isRelocated) && (
          <div className="mat-flags">
            {external && (
              <span
                className={`badge ${getSourceBadgeClass(active.origen)}`}
                title={`Material externo: ${active.origen}`}
              >
                <Globe size={11} /> {active.origen}
              </span>
            )}
            {isRelocated && (
              <span className="badge badge-warn" title="Reubicado visualmente (pendiente sincronizar en Drive)">
                Reubicado
              </span>
            )}
          </div>
        )}

        {excerpt && <p className="mat-excerpt mat-excerpt-short">{excerpt}</p>}

        {hasMultiple && (
          <div className="version-strip" role="group" aria-label="Seleccionar versión del material">
            <span className="version-strip-label">{versionList.length} versiones:</span>
            {versionList.map((v) => (
              <button
                key={v.id}
                type="button"
                className={`version-pill ${v.id === active.id ? "active" : ""}`}
                aria-pressed={v.id === active.id}
                onClick={() => setSelectedId(v.id)}
                title={`${v.name} (${v.anio} · ${KIND_LABELS[v.kind]})`}
              >
                {v.versionTag || `${v.anio}`}
              </button>
            ))}
          </div>
        )}

        <div className="mat-oas">
          {active.oas.length === 0 && <span className="mat-sub">Sin OA etiquetado</span>}
          {active.oas.map((oa) =>
            onClickOa ? (
              <button
                key={oa}
                type="button"
                className="badge badge-ok mono mat-oa-btn"
                onClick={() => onClickOa(oa)}
                title={describeOa(oa)}
              >
                {oa}
              </button>
            ) : (
              <span key={oa} className="badge badge-ok mono" title={describeOa(oa)}>
                {oa}
              </span>
            ),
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

        <button
          type="button"
          className={`btn btn-sm ${activePlanned ? "btn-ok" : ""}`}
          onClick={() => onTogglePlan(active)}
          title={activePlanned ? "Quitar de Mi Planificación" : "Agregar a Mi Planificación de Clase"}
        >
          {activePlanned ? <BookmarkCheck size={13} /> : <BookmarkPlus size={13} />}
          {activePlanned ? "En mi clase" : "Planificar"}
        </button>

        <div className="mat-actions-secondary">
          <a
            href={active.driveUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="btn btn-sm btn-icon"
            title={`Abrir en ${openIn}`}
            aria-label={`Abrir en ${openIn}`}
          >
            <ExternalLink size={14} />
          </a>
          <button
            type="button"
            className="btn btn-sm btn-icon"
            onClick={() => onRelocate(active)}
            title="No corresponde aquí / reubicar en otro curso, asignatura o unidad"
            aria-label="Reubicar o marcar que no corresponde"
          >
            <ArrowRightLeft size={14} />
          </button>
        </div>
      </div>
    </article>
  );
}
