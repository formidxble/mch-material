import React, { useCallback, useState } from "react";
import {
  Compass,
  ExternalLink,
  LayoutGrid,
  Rocket,
  Route,
  Table2,
  TrendingUp,
} from "lucide-react";
import {
  type CourseOaItem,
  type SubjectGroup,
  type TrajectoriesDataset,
} from "./types";
import StandardPath from "./StandardPath";
import InteractiveMesh from "./InteractiveMesh";
import TrajectoryMap from "./TrajectoryMap";
import ProgressionLadder from "./ProgressionLadder";
import LevelJumpSimulator from "./LevelJumpSimulator";
import "./trayectorias.css";

type ActiveSubView = "path" | "mesh" | "map" | "ladder" | "jumps";

const DEFAULT_MILESTONE: Record<SubjectGroup, string> = {
  Lectura: "4_Lectura",
  Matemática: "4_Matematica",
  Historia: "8_Historia",
};

interface TrayectoriasViewProps {
  dataset: TrajectoriesDataset | null;
  loadError?: string;
  onCopyText: (text: string, label: string) => void;
  onOpenUnitInPlanner: (ciclo: string, curso: string, asig: string, unidad: string) => void;
}

export default function TrayectoriasView({
  dataset,
  loadError,
  onCopyText,
  onOpenUnitInPlanner,
}: TrayectoriasViewProps) {
  const [view, setView] = useState<ActiveSubView>("path");
  const [subject, setSubject] = useState<SubjectGroup>("Matemática");
  const [milestoneId, setMilestoneId] = useState<string>("4_Matematica");
  const [threadId, setThreadId] = useState<string>("MAT-NUM");

  const handleSelectSubject = useCallback(
    (next: SubjectGroup) => {
      setSubject(next);
      setMilestoneId(DEFAULT_MILESTONE[next]);
      if (dataset) {
        const firstThread = dataset.threads.find((t) => t.subjectGroup === next);
        if (firstThread) setThreadId(firstThread.id);
      }
    },
    [dataset],
  );

  const handleJumpToThread = useCallback((tid: string) => {
    setThreadId(tid);
    setView("ladder");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }, []);

  const handleOpenMilestoneMap = useCallback((docId: string) => {
    setMilestoneId(docId);
    setView("map");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }, []);

  const handleOpenOaInPlanner = useCallback(
    (oa: CourseOaItem) => {
      const courseMeta = dataset?.courses.find(
        (c) => c.curso === oa.curso && c.subjectGroup === oa.subjectGroup,
      );
      const ciclo = courseMeta?.ciclo || "";
      const unidad = oa.units[0] || "Todas";
      onOpenUnitInPlanner(ciclo, oa.curso, oa.asignatura, unidad);
    },
    [dataset, onOpenUnitInPlanner],
  );

  if (loadError) {
    return (
      <div className="panel panel-pad">
        <h2 style={{ marginTop: 0 }}>No se pudo cargar el atlas de Trayectorias SIMCE</h2>
        <p style={{ color: "var(--ink-700)", marginBottom: 0 }}>{loadError}</p>
      </div>
    );
  }

  if (!dataset) {
    return (
      <div className="panel panel-pad" style={{ textAlign: "center", padding: "48px 24px" }}>
        <div style={{ fontWeight: 700, fontSize: 16, color: "var(--navy-900)" }}>
          Cargando Trayectorias SIMCE — Colegio Marina de Chile…
        </div>
        <p style={{ color: "var(--ink-500)", fontSize: 13, marginBottom: 0 }}>
          Preparando 10 hitos SIMCE, 155 estándares y 421 OA en progresión curricular
        </p>
      </div>
    );
  }

  return (
    <div className="trayectorias-scope">
      <div className="trayectorias-subnav no-print" role="region" aria-label="Vistas de Trayectorias SIMCE">
        <div className="trayectorias-subnav-tabs" role="tablist">
          <button
            type="button"
            role="tab"
            aria-selected={view === "path"}
            className={`trayectorias-subnav-tab ${view === "path" ? "active" : ""}`}
            onClick={() => setView("path")}
          >
            <Route size={15} /> Camino al estándar
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={view === "mesh"}
            className={`trayectorias-subnav-tab ${view === "mesh" ? "active" : ""}`}
            onClick={() => setView("mesh")}
          >
            <LayoutGrid size={15} /> Malla Interactiva
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={view === "map"}
            className={`trayectorias-subnav-tab ${view === "map" ? "active" : ""}`}
            onClick={() => setView("map")}
          >
            <Compass size={15} /> Mapa de Trayectorias
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={view === "ladder"}
            className={`trayectorias-subnav-tab ${view === "ladder" ? "active" : ""}`}
            onClick={() => setView("ladder")}
          >
            <TrendingUp size={15} /> Escalera 2°B → 2°M
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={view === "jumps"}
            className={`trayectorias-subnav-tab ${view === "jumps" ? "active" : ""}`}
            onClick={() => setView("jumps")}
          >
            <Rocket size={15} /> Subir de Nivel
          </button>
        </div>

        <div className="trayectorias-subnav-links">
          <a
            href={dataset.meta.sheet_matrix_url}
            target="_blank"
            rel="noopener noreferrer"
            className="trayectorias-subnav-link"
          >
            <Table2 size={13} /> Matriz Sheets <ExternalLink size={11} />
          </a>
        </div>
      </div>

      {view === "path" && (
        <StandardPath
          dataset={dataset}
          subject={subject}
          onSelectSubject={handleSelectSubject}
          milestoneId={milestoneId}
          onSelectMilestone={setMilestoneId}
          threadId={threadId}
          onSelectThread={setThreadId}
          onOpenOaInPlanner={handleOpenOaInPlanner}
        />
      )}

      {view === "mesh" && (
        <InteractiveMesh
          dataset={dataset}
          subject={subject}
          onSelectSubject={handleSelectSubject}
          milestoneId={milestoneId}
          onSelectMilestone={setMilestoneId}
          onCopyText={onCopyText}
          onJumpToThread={handleJumpToThread}
          onOpenOaInPlanner={handleOpenOaInPlanner}
        />
      )}

      {view === "map" && (
        <TrajectoryMap
          dataset={dataset}
          subject={subject}
          onSelectSubject={handleSelectSubject}
          milestoneId={milestoneId}
          onSelectMilestone={setMilestoneId}
          onCopyText={onCopyText}
          onJumpToThread={handleJumpToThread}
          onOpenOaInPlanner={handleOpenOaInPlanner}
        />
      )}

      {view === "ladder" && (
        <ProgressionLadder
          dataset={dataset}
          subject={subject}
          onSelectSubject={handleSelectSubject}
          selectedThreadId={threadId}
          onSelectThread={setThreadId}
          onCopyText={onCopyText}
          onOpenMilestoneMap={handleOpenMilestoneMap}
        />
      )}

      {view === "jumps" && (
        <LevelJumpSimulator
          dataset={dataset}
          subject={subject}
          onSelectSubject={handleSelectSubject}
          milestoneId={milestoneId}
          onSelectMilestone={setMilestoneId}
          onCopyText={onCopyText}
        />
      )}
    </div>
  );
}
