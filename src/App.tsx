import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowRightLeft,
  Award,
  BarChart3,
  BookOpen,
  ChevronDown,
  ClipboardList,
  ExternalLink,
  FolderOpen,
  GitBranch,
  Search,
  ShieldAlert,
  Table2,
  TrendingUp,
  Upload,
  Wrench,
} from "lucide-react";
import {
  normText,
  sortCursos,
  unpackDataset,
  type BancoDataset,
  type LessonMoment,
  type LessonPlanState,
  type MaterialItem,
  type RelocationRequest,
  type StandardsDataset,
  type TeacherAuditDataset,
} from "./types";
import PlannerBoard from "./components/PlannerBoard";
import VisualSearch from "./components/VisualSearch";
import LessonBasket from "./components/LessonBasket";
import CoveragePrepView from "./components/CoveragePrepView";
import RelocationsView from "./components/RelocationsView";
import StandardsView from "./components/StandardsView";
import TrayectoriasView from "./components/trayectorias/TrayectoriasView";
import { type TrajectoriesDataset } from "./components/trayectorias/types";
import TeacherAuditView from "./components/TeacherAuditView";
import ImportView, { type ImportSummary } from "./components/ImportView";
import EvaluacionView, { type EvaluacionDataset } from "./components/EvaluacionView";
import PreviewModal from "./components/PreviewModal";
import RelocateModal from "./components/RelocateModal";

type ActiveTab =
  | "planner"
  | "evaluacion"
  | "standards"
  | "trajectories"
  | "search"
  | "basket"
  | "relocations"
  | "importacion"
  | "coverage"
  | "audit";
type NavSection = "banco" | "planificacion" | "curriculo" | "gestion";

function sectionForTab(tab: ActiveTab): NavSection {
  if (tab === "planner" || tab === "search") return "banco";
  if (tab === "basket") return "planificacion";
  if (tab === "evaluacion" || tab === "standards" || tab === "trajectories" || tab === "coverage") return "curriculo";
  return "gestion";
}

const PLAN_STORAGE_KEY = "cmc_banco_docente_plan_v1";
const REL_STORAGE_KEY = "cmc_banco_docente_relocations_v1";
const APPS_SCRIPT_KEY = "cmc_banco_docente_apps_script_url_v1";

const DEFAULT_PLAN: LessonPlanState = {
  title: "",
  teacher: "",
  courseLabel: "",
  dateRange: "",
  methodNotes: "",
  items: [],
};

function inferDefaultMoment(tipo: string): LessonMoment {
  const low = tipo.toLowerCase();
  if (low.includes("diagn") || low.includes("present") || low.includes("lectura")) return "inicio";
  if (low.includes("evalua") || low.includes("rúbrica") || low.includes("rubrica")) return "evaluacion";
  return "desarrollo";
}

export default function App() {
  const [baseDataset, setBaseDataset] = useState<BancoDataset | null>(null);
  const [standards, setStandards] = useState<StandardsDataset | null>(null);
  const [trajectories, setTrajectories] = useState<TrajectoriesDataset | null>(null);
  const [trajectoriesError, setTrajectoriesError] = useState("");
  const [teacherAudit, setTeacherAudit] = useState<TeacherAuditDataset | null>(null);
  const [importacion, setImportacion] = useState<ImportSummary | null>(null);
  const [evaluacion, setEvaluacion] = useState<EvaluacionDataset | null>(null);
  const [loadError, setLoadError] = useState("");
  const [tab, setTab] = useState<ActiveTab>(() => {
    try {
      const params = new URLSearchParams(window.location.search);
      if (params.get("tab") === "resultados" || window.location.hash === "#resultados") {
        return "evaluacion";
      }
    } catch {
      // ignore URL errors
    }
    return "planner";
  });

  const [selectedCiclo, setSelectedCiclo] = useState("");
  const [selectedCurso, setSelectedCurso] = useState("1° Medio");
  const [selectedAsig, setSelectedAsig] = useState("Matemática");
  const [selectedUnit, setSelectedUnit] = useState("Unidad 1");
  const [stdJumpTarget, setStdJumpTarget] = useState<{ curso: string; asig: string; unidad: string } | null>(null);

  const [previewMaterial, setPreviewMaterial] = useState<MaterialItem | null>(null);
  const [relocateTarget, setRelocateTarget] = useState<MaterialItem | null>(null);
  const [toast, setToast] = useState("");
  const [linksMenuOpen, setLinksMenuOpen] = useState(false);
  const linksMenuRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!linksMenuOpen) return;
    const handleClick = (e: MouseEvent) => {
      if (linksMenuRef.current && !linksMenuRef.current.contains(e.target as Node)) {
        setLinksMenuOpen(false);
      }
    };
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setLinksMenuOpen(false);
    };
    document.addEventListener("mousedown", handleClick);
    document.addEventListener("keydown", handleKey);
    return () => {
      document.removeEventListener("mousedown", handleClick);
      document.removeEventListener("keydown", handleKey);
    };
  }, [linksMenuOpen]);

  const [plan, setPlan] = useState<LessonPlanState>(() => {
    try {
      const saved = localStorage.getItem(PLAN_STORAGE_KEY);
      if (saved) return { ...DEFAULT_PLAN, ...JSON.parse(saved) };
    } catch {
      // ignore storage errors
    }
    return DEFAULT_PLAN;
  });

  const [relocations, setRelocations] = useState<RelocationRequest[]>(() => {
    try {
      const saved = localStorage.getItem(REL_STORAGE_KEY);
      if (saved) return JSON.parse(saved) as RelocationRequest[];
    } catch {
      // ignore
    }
    return [];
  });

  const [appsScriptUrl, setAppsScriptUrl] = useState<string>(() => {
    try {
      return localStorage.getItem(APPS_SCRIPT_KEY) || "";
    } catch {
      return "";
    }
  });

  useEffect(() => {
    try {
      localStorage.setItem(PLAN_STORAGE_KEY, JSON.stringify(plan));
    } catch {
      // ignore
    }
  }, [plan]);

  useEffect(() => {
    try {
      localStorage.setItem(REL_STORAGE_KEY, JSON.stringify(relocations));
    } catch {
      // ignore
    }
  }, [relocations]);

  const handleSaveAppsScriptUrl = useCallback((url: string) => {
    setAppsScriptUrl(url);
    try {
      localStorage.setItem(APPS_SCRIPT_KEY, url);
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    fetch("./data/banco-docente.json")
      .then((res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json();
      })
      .then((raw) => setBaseDataset(unpackDataset(raw)))
      .catch((err) => setLoadError(String(err)));

    fetch("./data/estandares-oa.json")
      .then((res) => (res.ok ? res.json() : null))
      .then((data: StandardsDataset | null) => {
        if (data) setStandards(data);
      })
      .catch(() => {
        // optional enrichment
      });

    fetch("./data/trayectorias-simce.json")
      .then((res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json();
      })
      .then((data: TrajectoriesDataset) => setTrajectories(data))
      .catch((err) => setTrajectoriesError(String(err)));

    fetch("./data/importacion.json")
      .then((res) => (res.ok ? res.json() : null))
      .then((data: ImportSummary | null) => {
        if (data) setImportacion(data);
      })
      .catch(() => {
        // optional enrichment
      });

    fetch("./data/evaluacion-dia-simce.json")
      .then((res) => (res.ok ? res.json() : null))
      .then((data: EvaluacionDataset | null) => {
        if (data) setEvaluacion(data);
      })
      .catch(() => {
        // optional enrichment
      });

    fetch("./data/auditoria-docentes.json")
      .then((res) => (res.ok ? res.json() : null))
      .then((data: TeacherAuditDataset | null) => {
        if (data) setTeacherAudit(data);
      })
      .catch(() => {
        // optional enrichment
      });
  }, []);

  // Aplicar visualmente las reubicaciones pendientes en tiempo real
  const relocationByMatId = useMemo(() => {
    const map = new Map<string, RelocationRequest>();
    for (const r of relocations) map.set(r.materialId, r);
    return map;
  }, [relocations]);

  const relocatedIds = useMemo(
    () => new Set(relocations.filter((r) => r.action === "reubicar").map((r) => r.materialId)),
    [relocations],
  );

  const dataset = useMemo<BancoDataset | null>(() => {
    if (!baseDataset) return null;
    if (relocations.length === 0) return baseDataset;

    const effectiveMaterials: MaterialItem[] = [];
    for (const m of baseDataset.materials) {
      const req = relocationByMatId.get(m.id);
      if (!req) {
        effectiveMaterials.push(m);
        continue;
      }
      if (req.action === "eliminar" || req.action === "pii") {
        // Ocultar visualmente del banco hasta deshacer o aplicar
        continue;
      }
      if (req.action === "reubicar" && req.to) {
        const nextCurso = req.to.curso;
        const nextAsig = req.to.asignatura;
        const nextUnit = req.to.unidad;
        const nextOas = req.to.oas.length > 0 ? req.to.oas : m.oas;
        effectiveMaterials.push({
          ...m,
          ciclo: req.to.ciclo,
          curso: nextCurso,
          asignatura: nextAsig,
          esElectivo: nextCurso === "Electivos",
          unidad: nextUnit,
          folderId: req.to.targetFolderId || m.folderId,
          oas: nextOas,
          searchText: normText(
            `${m.name} ${nextCurso} ${nextAsig} ${nextUnit} ${m.tipo} ${nextOas.join(" ")} ${m.extracto} ${m.id}`,
          ),
        });
      }
    }

    return {
      ...baseDataset,
      meta: {
        ...baseDataset.meta,
        totals: {
          ...baseDataset.meta.totals,
          materiales: effectiveMaterials.length,
        },
      },
      materials: effectiveMaterials,
    };
  }, [baseDataset, relocations, relocationByMatId]);

  const showToast = useCallback((msg: string) => {
    setToast(msg);
    setTimeout(() => {
      setToast((cur) => (cur === msg ? "" : cur));
    }, 3000);
  }, []);

  const handleCopyText = useCallback(
    (text: string, label: string) => {
      if (navigator.clipboard?.writeText) {
        void navigator.clipboard.writeText(text).then(() => showToast(label));
      } else {
        showToast(label);
      }
    },
    [showToast],
  );

  const plannedIds = useMemo(() => new Set(plan.items.map((x) => x.materialId)), [plan.items]);

  const handleTogglePlan = useCallback(
    (m: MaterialItem) => {
      setPlan((prev) => {
        const exists = prev.items.some((x) => x.materialId === m.id);
        if (exists) {
          showToast("Quitado de Mi Planificación");
          return { ...prev, items: prev.items.filter((x) => x.materialId !== m.id) };
        }
        showToast(`Agregado a Mi Planificación (${m.tipo})`);
        return {
          ...prev,
          courseLabel: prev.courseLabel || `${m.curso} · ${m.asignatura}`,
          items: [
            ...prev.items,
            { materialId: m.id, moment: inferDefaultMoment(m.tipo), note: "" },
          ],
        };
      });
    },
    [showToast],
  );

  const handleSaveRelocation = useCallback(
    (req: RelocationRequest) => {
      setRelocations((prev) => {
        const filtered = prev.filter((x) => x.materialId !== req.materialId);
        return [req, ...filtered];
      });
      if (req.action === "reubicar" && req.to) {
        showToast(`Reubicado visualmente a ${req.to.curso} · ${req.to.asignatura} (${req.to.unidad})`);
      } else if (req.action === "pii") {
        showToast("Marcado para cuarentena PII y ocultado de tu vista");
      } else {
        showToast("Marcado como 'No corresponde' (revisa la pestaña Reubicaciones)");
      }
    },
    [showToast],
  );

  const handleSelectCiclo = useCallback(
    (ciclo: string) => {
      setSelectedCiclo(ciclo);
      if (!dataset) return;
      if (!ciclo) return;
      const cursos = sortCursos(
        Array.from(new Set(dataset.materials.filter((m) => m.ciclo === ciclo).map((m) => m.curso))),
      );
      const nextCurso = cursos[0] || "";
      setSelectedCurso(nextCurso);
      const asigs = Array.from(
        new Set(
          dataset.materials
            .filter((m) => m.ciclo === ciclo && m.curso === nextCurso)
            .map((m) => m.asignatura),
        ),
      ).sort((a, b) => a.localeCompare(b, "es"));
      setSelectedAsig(asigs[0] || "");
      setSelectedUnit(nextCurso === "Transversal" ? "Transversal" : nextCurso === "Profesores" ? "Todas" : "Unidad 1");
    },
    [dataset],
  );

  const handleSelectCurso = useCallback(
    (curso: string) => {
      setSelectedCurso(curso);
      if (!dataset) return;
      const counts = new Map<string, number>();
      for (const m of dataset.materials) {
        if ((!selectedCiclo || m.ciclo === selectedCiclo) && m.curso === curso) {
          counts.set(m.asignatura, (counts.get(m.asignatura) || 0) + 1);
        }
      }
      const bestAsig = Array.from(counts.entries()).sort((a, b) => b[1] - a[1])[0]?.[0] || "";
      setSelectedAsig(bestAsig);
      setSelectedUnit(curso === "Transversal" ? "Transversal" : "Todas");
    },
    [dataset, selectedCiclo],
  );

  const handleOpenUnitInPlanner = useCallback(
    (ciclo: string, curso: string, asig: string, unidad: string) => {
      setSelectedCiclo(ciclo);
      setSelectedCurso(curso);
      setSelectedAsig(asig);
      setSelectedUnit(unidad);
      setTab("planner");
      window.scrollTo({ top: 0, behavior: "smooth" });
    },
    [],
  );

  const handleOpenUnitInStandards = useCallback(
    (curso: string, asig: string, unidad: string) => {
      setStdJumpTarget({ curso, asig, unidad });
      setTab("standards");
      window.scrollTo({ top: 0, behavior: "smooth" });
    },
    [],
  );

  if (loadError) {
    return (
      <div className="shell">
        <div className="panel panel-pad">
          <h2>No se pudo cargar el banco de material</h2>
          <p>{loadError}</p>
        </div>
      </div>
    );
  }

  if (!dataset) {
    return (
      <div className="shell" style={{ textAlign: "center", paddingTop: 90 }}>
        <div style={{ fontWeight: 700, fontSize: 16, color: "var(--navy-900)" }}>
          Cargando Banco de Material Docente — Colegio Marina de Chile...
        </div>
        <p style={{ color: "var(--ink-500)", fontSize: 13 }}>
          Preparando los recursos y los Objetivos de Aprendizaje MINEDUC
        </p>
      </div>
    );
  }

  const activeSection = sectionForTab(tab);

  return (
    <div>
      <header className="topbar">
        <div className="topbar-inner">
          <div className="brand">
            <div className="brand-mark">CMC</div>
            <div>
              <div className="brand-title">Banco Docente</div>
              <div className="brand-sub">Colegio Marina de Chile · Kínder a 4° Medio</div>
            </div>
          </div>

          <nav className="nav-tabs" aria-label="Navegación principal">
            <button
              type="button"
              className={`nav-tab ${activeSection === "banco" ? "active" : ""}`}
              onClick={() => {
                if (activeSection !== "banco") setTab("planner");
              }}
            >
              <BookOpen size={15} /> Banco
            </button>
            <button
              type="button"
              className={`nav-tab ${activeSection === "planificacion" ? "active" : ""}`}
              onClick={() => setTab("basket")}
            >
              <ClipboardList size={15} /> Mi Planificación
              {plan.items.length > 0 && (
                <span className="nav-pill-count tabular">{plan.items.length}</span>
              )}
            </button>
            <button
              type="button"
              className={`nav-tab ${activeSection === "curriculo" ? "active" : ""}`}
              onClick={() => {
                if (activeSection !== "curriculo") {
                  setStdJumpTarget(null);
                  setTab(evaluacion ? "evaluacion" : standards ? "standards" : "coverage");
                }
              }}
            >
              <Award size={15} /> Currículo y SIMCE
            </button>
            <button
              type="button"
              className={`nav-tab ${activeSection === "gestion" ? "active" : ""}`}
              onClick={() => {
                if (activeSection !== "gestion") {
                  setTab(teacherAudit ? "audit" : "relocations");
                }
              }}
            >
              <Wrench size={15} /> Gestión UTP
              {relocations.length > 0 && (
                <span className="nav-pill-count tabular">
                  {relocations.length}
                </span>
              )}
            </button>
          </nav>

          <div className="topbar-menu-wrap" ref={linksMenuRef}>
            <button
              type="button"
              className="topbar-link"
              aria-expanded={linksMenuOpen}
              aria-haspopup="menu"
              onClick={() => setLinksMenuOpen((v) => !v)}
            >
              Enlaces <ChevronDown size={13} />
            </button>
            {linksMenuOpen && (
              <div className="topbar-dropdown" role="menu">
                <a
                  href="https://drive.google.com/drive/folders/1xw20x9I5jbkHiRSrDEIB1PMBI3KTL_tu"
                  target="_blank"
                  rel="noopener noreferrer"
                  className="dropdown-item"
                  role="menuitem"
                  onClick={() => setLinksMenuOpen(false)}
                >
                  <span className="dropdown-item-left">
                    <FolderOpen size={14} style={{ color: "var(--navy-700)" }} />
                    Google Drive (archivos/)
                  </span>
                  <ExternalLink size={12} style={{ opacity: 0.6 }} />
                </a>
                <a
                  href={dataset.meta.sheet_bd_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="dropdown-item"
                  role="menuitem"
                  onClick={() => setLinksMenuOpen(false)}
                >
                  <span className="dropdown-item-left">
                    <Table2 size={14} style={{ color: "var(--navy-700)" }} />
                    Base de Datos (Sheets)
                  </span>
                  <ExternalLink size={12} style={{ opacity: 0.6 }} />
                </a>
                <a
                  href="./evaluaciones/"
                  className="dropdown-item"
                  role="menuitem"
                  onClick={() => setLinksMenuOpen(false)}
                >
                  <span className="dropdown-item-left">
                    <TrendingUp size={14} style={{ color: "var(--navy-700)" }} />
                    Panel DIA y SIMCE (pantalla completa)
                  </span>
                  <ExternalLink size={12} style={{ opacity: 0.6 }} />
                </a>
                <a
                  href="./trayectorias/"
                  className="dropdown-item"
                  role="menuitem"
                  onClick={() => setLinksMenuOpen(false)}
                >
                  <span className="dropdown-item-left">
                    <GitBranch size={14} style={{ color: "var(--navy-700)" }} />
                    Atlas Trayectorias (app aparte)
                  </span>
                  <ExternalLink size={12} style={{ opacity: 0.6 }} />
                </a>
              </div>
            )}
          </div>
        </div>
      </header>

      <main className="shell">
        {activeSection === "banco" && (
          <div className="subnav-bar no-print">
            <div className="segmented" role="tablist" aria-label="Vistas del Banco">
              <button
                type="button"
                role="tab"
                aria-selected={tab === "planner"}
                className={`segmented-btn ${tab === "planner" ? "active" : ""}`}
                onClick={() => setTab("planner")}
              >
                <BookOpen size={14} /> Por Curso y Unidad
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={tab === "search"}
                className={`segmented-btn ${tab === "search" ? "active" : ""}`}
                onClick={() => setTab("search")}
              >
                <Search size={14} /> Buscador Global ({dataset.meta.totals.materiales.toLocaleString("es-CL")})
              </button>
            </div>
          </div>
        )}

        {activeSection === "curriculo" && (
          <div className="subnav-bar no-print">
            <div className="segmented" role="tablist" aria-label="Vistas de Currículo y SIMCE">
              {evaluacion && (
                <button
                  type="button"
                  role="tab"
                  aria-selected={tab === "evaluacion"}
                  className={`segmented-btn ${tab === "evaluacion" ? "active" : ""}`}
                  onClick={() => setTab("evaluacion")}
                >
                  <TrendingUp size={14} /> Resultados DIA y SIMCE
                </button>
              )}
              {standards && (
                <button
                  type="button"
                  role="tab"
                  aria-selected={tab === "standards"}
                  className={`segmented-btn ${tab === "standards" ? "active" : ""}`}
                  onClick={() => {
                    setStdJumpTarget(null);
                    setTab("standards");
                  }}
                >
                  <Award size={14} /> Estándares SIMCE
                </button>
              )}
              <button
                type="button"
                role="tab"
                aria-selected={tab === "trajectories"}
                className={`segmented-btn ${tab === "trajectories" ? "active" : ""}`}
                onClick={() => setTab("trajectories")}
              >
                <GitBranch size={14} /> Trayectorias SIMCE
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={tab === "coverage"}
                className={`segmented-btn ${tab === "coverage" ? "active" : ""}`}
                onClick={() => setTab("coverage")}
              >
                <BarChart3 size={14} /> Cobertura OA y Privacidad
              </button>
            </div>
          </div>
        )}

        {activeSection === "gestion" && (
          <div className="subnav-bar no-print">
            <div className="segmented" role="tablist" aria-label="Vistas de Gestión UTP">
              {teacherAudit && (
                <button
                  type="button"
                  role="tab"
                  aria-selected={tab === "audit"}
                  className={`segmented-btn ${tab === "audit" ? "active" : ""}`}
                  onClick={() => setTab("audit")}
                >
                  <ShieldAlert size={14} /> Revisión Docente
                  <span className="badge badge-err tabular" style={{ padding: "1px 6px", fontSize: 10.5 }}>
                    {teacherAudit.meta.total_con_errores}
                  </span>
                </button>
              )}
              {importacion && (
                <button
                  type="button"
                  role="tab"
                  aria-selected={tab === "importacion"}
                  className={`segmented-btn ${tab === "importacion" ? "active" : ""}`}
                  onClick={() => setTab("importacion")}
                >
                  <Upload size={14} /> Importación
                </button>
              )}
              <button
                type="button"
                role="tab"
                aria-selected={tab === "relocations"}
                className={`segmented-btn ${tab === "relocations" ? "active" : ""}`}
                onClick={() => setTab("relocations")}
              >
                <ArrowRightLeft size={14} /> Reubicaciones
                {relocations.length > 0 && (
                  <span className="badge badge-warn tabular" style={{ padding: "1px 6px", fontSize: 10.5 }}>
                    {relocations.length}
                  </span>
                )}
              </button>
            </div>
          </div>
        )}
        {tab === "planner" && (
          <PlannerBoard
            dataset={dataset}
            standards={standards}
            plannedIds={plannedIds}
            relocatedIds={relocatedIds}
            selectedCiclo={selectedCiclo}
            selectedCurso={selectedCurso}
            selectedAsig={selectedAsig}
            selectedUnit={selectedUnit}
            onSelectCiclo={handleSelectCiclo}
            onSelectCurso={handleSelectCurso}
            onSelectAsig={setSelectedAsig}
            onSelectUnit={setSelectedUnit}
            onPreview={setPreviewMaterial}
            onTogglePlan={handleTogglePlan}
            onRelocate={setRelocateTarget}
            onCopyText={handleCopyText}
            onOpenStandards={handleOpenUnitInStandards}
          />
        )}

        {tab === "evaluacion" && evaluacion && (
          <EvaluacionView
            data={evaluacion}
            onOpenUnitInPlanner={handleOpenUnitInPlanner}
            onOpenStandards={handleOpenUnitInStandards}
          />
        )}

        {tab === "standards" && standards && (
          <StandardsView
            key={stdJumpTarget ? `${stdJumpTarget.curso}|${stdJumpTarget.asig}|${stdJumpTarget.unidad}` : "default"}
            dataset={dataset}
            standards={standards}
            initialCurso={stdJumpTarget?.curso}
            initialAsig={stdJumpTarget?.asig}
            initialUnit={stdJumpTarget?.unidad}
            onOpenUnitInPlanner={handleOpenUnitInPlanner}
            onOpenTrajectories={() => {
              setTab("trajectories");
              window.scrollTo({ top: 0, behavior: "smooth" });
            }}
            onCopyText={handleCopyText}
          />
        )}

        {tab === "trajectories" && (
          <TrayectoriasView
            dataset={trajectories}
            loadError={trajectoriesError}
            onCopyText={handleCopyText}
            onOpenUnitInPlanner={handleOpenUnitInPlanner}
          />
        )}

        {tab === "search" && (
          <VisualSearch
            dataset={dataset}
            plannedIds={plannedIds}
            relocatedIds={relocatedIds}
            onPreview={setPreviewMaterial}
            onTogglePlan={handleTogglePlan}
            onRelocate={setRelocateTarget}
          />
        )}

        {tab === "basket" && (
          <LessonBasket
            dataset={dataset}
            plan={plan}
            onUpdatePlan={setPlan}
            onPreview={setPreviewMaterial}
            onRemoveItem={(id) =>
              setPlan((p) => ({ ...p, items: p.items.filter((x) => x.materialId !== id) }))
            }
            onClearAll={() => {
              setPlan(DEFAULT_PLAN);
              showToast("Planificación vaciada");
            }}
            onCopyText={handleCopyText}
          />
        )}

        {tab === "relocations" && (
          <RelocationsView
            requests={relocations}
            appsScriptUrl={appsScriptUrl}
            onSaveAppsScriptUrl={(url) => {
              handleSaveAppsScriptUrl(url);
              showToast("URL de Apps Script guardada");
            }}
            onRemoveRequest={(id) => {
              setRelocations((prev) => prev.filter((r) => r.id !== id));
              showToast("Cambio deshecho");
            }}
            onClearAll={() => {
              setRelocations([]);
              showToast("Se deshicieron todas las reubicaciones pendientes");
            }}
            onCopyText={handleCopyText}
          />
        )}

        {tab === "importacion" && importacion && <ImportView data={importacion} />}

        {tab === "coverage" && (
          <CoveragePrepView
            dataset={dataset}
            onOpenUnitInPlanner={handleOpenUnitInPlanner}
            onCopyText={handleCopyText}
          />
        )}

        {tab === "audit" && teacherAudit && (
          <TeacherAuditView
            audit={teacherAudit}
            dataset={dataset}
            onPreview={setPreviewMaterial}
            onCopyText={handleCopyText}
          />
        )}
      </main>

      <PreviewModal
        material={previewMaterial}
        versions={
          previewMaterial && previewMaterial.versionGroup && previewMaterial.siblingIds.length > 1
            ? previewMaterial.siblingIds
                .map((sid) => dataset.materials.find((x) => x.id === sid))
                .filter((x): x is MaterialItem => Boolean(x))
            : undefined
        }
        oaCatalog={dataset.oaCatalog}
        isPlanned={previewMaterial ? plannedIds.has(previewMaterial.id) : false}
        onClose={() => setPreviewMaterial(null)}
        onSelectVersion={setPreviewMaterial}
        onTogglePlan={handleTogglePlan}
        onRelocate={setRelocateTarget}
        onCopyText={handleCopyText}
      />

      <RelocateModal
        material={relocateTarget}
        dataset={dataset}
        existingRequest={relocateTarget ? relocationByMatId.get(relocateTarget.id) : null}
        defaultReporter={plan.teacher}
        onClose={() => setRelocateTarget(null)}
        onSave={handleSaveRelocation}
      />

      {toast && (
        <div className="toast" role="status" aria-live="polite">
          {toast}
        </div>
      )}
    </div>
  );
}
