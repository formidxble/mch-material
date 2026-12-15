import React, { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  Award,
  CheckCircle2,
  Copy,
  ExternalLink,
  GitBranch,
  LayoutGrid,
  Pin,
  Search,
  Sparkles,
  Target,
  TrendingUp,
  X,
} from "lucide-react";
import {
  formatTrajectoryClipboard,
  normText,
  shortOaExcerpt,
  type CourseOaItem,
  type ProgressionThread,
  type SimceMilestone,
  type StandardIndicator,
  type SubjectGroup,
  type TrajectoriesDataset,
} from "./types";

interface InteractiveMeshProps {
  dataset: TrajectoriesDataset;
  subject: SubjectGroup;
  onSelectSubject: (s: SubjectGroup) => void;
  milestoneId: string;
  onSelectMilestone: (docId: string) => void;
  onCopyText: (text: string, label: string) => void;
  onJumpToThread: (threadId: string) => void;
  onOpenOaInPlanner?: (oa: CourseOaItem) => void;
}

type MeshScope = "all" | string; // "all" or milestone docId

type FocusTarget =
  | { kind: "oa"; id: string }
  | { kind: "std"; docId: string; code: string }
  | null;

type CardRole = "idle" | "selected" | "prev" | "next" | "same" | "direct-std" | "dim";

interface ArrowSegment {
  id: string;
  fromId: string;
  toId: string;
  kind: "prev" | "next" | "std";
  primary: boolean;
}

interface ArrowGeom {
  id: string;
  d: string;
  kind: "prev" | "next" | "std";
  primary: boolean;
}

const GRADE_ORDER: Record<string, number> = {
  "1° Básico": 1,
  "2° Básico": 2,
  "3° Básico": 3,
  "4° Básico": 4,
  "5° Básico": 5,
  "6° Básico": 6,
  "7° Básico": 7,
  "8° Básico": 8,
  "1° Medio": 9,
  "2° Medio": 10,
};

function shortCourseCode(curso: string): string {
  return curso.replace(" Básico", "°B").replace(" Medio", "°M").replace("°°", "°");
}

function shortThreadLabel(title: string): string {
  const first = title.split(",")[0].split(":")[0].trim();
  return first.length > 26 ? first.slice(0, 25).trimEnd() + "…" : first;
}

export default function InteractiveMesh({
  dataset,
  subject,
  onSelectSubject,
  milestoneId,
  onSelectMilestone,
  onCopyText,
  onJumpToThread,
  onOpenOaInPlanner,
}: InteractiveMeshProps) {
  const [scope, setScope] = useState<MeshScope>("all");
  const [threadFilter, setThreadFilter] = useState<string>("");
  const [searchQuery, setSearchQuery] = useState<string>("");
  const [showArrows, setShowArrows] = useState<boolean>(true);
  const [highlightGaps, setHighlightGaps] = useState<boolean>(false);
  const [pinned, setPinned] = useState<FocusTarget>(null);
  const [hoveredOaId, setHoveredOaId] = useState<string | null>(null);

  const gridWrapRef = useRef<HTMLDivElement | null>(null);
  const cardRefs = useRef<Map<string, HTMLButtonElement>>(new Map());
  const detailRef = useRef<HTMLDivElement | null>(null);
  const [svgSize, setSvgSize] = useState<{ w: number; h: number }>({ w: 0, h: 0 });
  const [arrowGeoms, setArrowGeoms] = useState<ArrowGeom[]>([]);

  const milestonesForSubject = useMemo(
    () =>
      dataset.milestones
        .filter((m) => m.subjectGroup === subject)
        .sort((a, b) => a.gradeOrder - b.gradeOrder),
    [dataset.milestones, subject],
  );

  const milestoneByCourse = useMemo(() => {
    const m = new Map<string, SimceMilestone>();
    for (const ms of milestonesForSubject) {
      m.set(ms.cursoEvaluado, ms);
    }
    return m;
  }, [milestonesForSubject]);

  const activeMilestone = useMemo(
    () =>
      milestonesForSubject.find((m) => m.docId === (scope === "all" ? milestoneId : scope)) ||
      milestonesForSubject[0],
    [milestonesForSubject, scope, milestoneId],
  );

  const threadsForSubject = useMemo(
    () => dataset.threads.filter((t) => t.subjectGroup === subject),
    [dataset.threads, subject],
  );

  const threadById = useMemo(() => {
    const m = new Map<string, ProgressionThread>();
    for (const t of dataset.threads) m.set(t.id, t);
    return m;
  }, [dataset.threads]);

  // Reset local filters when subject changes
  useEffect(() => {
    setScope("all");
    setThreadFilter("");
    setSearchQuery("");
    setPinned(null);
    setHoveredOaId(null);
  }, [subject]);

  // Allow Esc key to clear pinned selection
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setPinned(null);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  // Courses shown as columns
  const visibleCourses = useMemo(() => {
    const allSubjectCourses = dataset.courses
      .filter((c) => c.subjectGroup === subject)
      .map((c) => c.curso)
      .sort((a, b) => (GRADE_ORDER[a] || 99) - (GRADE_ORDER[b] || 99));

    if (scope === "all") return allSubjectCourses;
    const ms = milestonesForSubject.find((m) => m.docId === scope);
    if (!ms) return allSubjectCourses;
    return ms.fullCoverageCourses;
  }, [dataset.courses, subject, scope, milestonesForSubject]);

  // All OAs per visible column, filtered by thread and search query
  const columns = useMemo(() => {
    const q = normText(searchQuery.trim());
    return visibleCourses.map((curso) => {
      const rawOas = dataset.courseOas[`${curso}|${subject}`] || [];
      const filtered = rawOas.filter((oa) => {
        if (threadFilter && !oa.threads.includes(threadFilter)) return false;
        if (q) {
          const hay = normText(`${oa.oa} ${oa.desc} ${oa.eje} ${oa.directIndicators.join(" ")}`);
          if (!hay.includes(q)) return false;
        }
        return true;
      });
      return {
        curso,
        gradeIdx: GRADE_ORDER[curso] || 0,
        milestone: milestoneByCourse.get(curso) || null,
        oas: filtered,
        totalRaw: rawOas.length,
      };
    });
  }, [visibleCourses, dataset.courseOas, subject, threadFilter, searchQuery, milestoneByCourse]);

  // Fast lookup maps for visible OAs
  const { oaById, colIndexByOaId, totalVisibleOas, totalGaps } = useMemo(() => {
    const map = new Map<string, CourseOaItem>();
    const cMap = new Map<string, number>();
    let gaps = 0;
    columns.forEach((col, idx) => {
      for (const oa of col.oas) {
        map.set(oa.id, oa);
        cMap.set(oa.id, idx);
        if (!oa.covered) gaps += 1;
      }
    });
    return { oaById: map, colIndexByOaId: cMap, totalVisibleOas: map.size, totalGaps: gaps };
  }, [columns]);

  // Clear pinned OA if it is filtered out
  useEffect(() => {
    if (pinned?.kind === "oa" && !oaById.has(pinned.id)) {
      setPinned(null);
    }
  }, [pinned, oaById]);

  // Active focus: pinned takes precedence over hover if user explicitly locked a card or standard;
  // if nothing is pinned, hovering previews the progression immediately!
  const activeFocus: FocusTarget = useMemo(() => {
    if (pinned) return pinned;
    if (hoveredOaId && oaById.has(hoveredOaId)) return { kind: "oa", id: hoveredOaId };
    return null;
  }, [pinned, hoveredOaId, oaById]);

  // Resolve standard object if focused on a standard
  const focusedStandardObj = useMemo(() => {
    if (activeFocus?.kind !== "std") return null;
    const ms = milestonesForSubject.find((m) => m.docId === activeFocus.docId);
    if (!ms) return null;
    const ind = ms.indicadores.find((i) => i.code === activeFocus.code);
    if (!ind) return null;
    return { milestone: ms, indicator: ind };
  }, [activeFocus, milestonesForSubject]);

  // Compute role of every visible OA card + directional arrow segments
  const { roleByOaId, arrowSegments, chainSummary } = useMemo(() => {
    const roles = new Map<string, CardRole>();
    const segments: ArrowSegment[] = [];
    const prevByCourse = new Map<string, CourseOaItem[]>();
    const nextByCourse = new Map<string, CourseOaItem[]>();
    const sameList: CourseOaItem[] = [];

    if (!activeFocus) {
      for (const id of oaById.keys()) roles.set(id, "idle");
      return {
        roleByOaId: roles,
        arrowSegments: segments,
        chainSummary: { prevByCourse, nextByCourse, sameList, prevCount: 0, nextCount: 0, directCount: 0 },
      };
    }

    if (activeFocus.kind === "oa") {
      const target = oaById.get(activeFocus.id);
      if (!target) {
        for (const id of oaById.keys()) roles.set(id, "idle");
        return {
          roleByOaId: roles,
          arrowSegments: segments,
          chainSummary: { prevByCourse, nextByCourse, sameList, prevCount: 0, nextCount: 0, directCount: 0 },
        };
      }

      const targetColIdx = colIndexByOaId.get(target.id) ?? 0;
      const targetThreads = new Set(target.threads);
      const activeByCol = new Map<number, CourseOaItem[]>();
      let prevCount = 0;
      let nextCount = 0;

      columns.forEach((col, cIdx) => {
        const matchedInCol: CourseOaItem[] = [];
        for (const oa of col.oas) {
          if (oa.id === target.id) {
            roles.set(oa.id, "selected");
            matchedInCol.push(oa);
            continue;
          }
          const sharesThread = oa.threads.some((t) => targetThreads.has(t));
          if (!sharesThread) {
            roles.set(oa.id, "dim");
            continue;
          }
          if (cIdx < targetColIdx) {
            roles.set(oa.id, "prev");
            matchedInCol.push(oa);
            prevCount += 1;
            const list = prevByCourse.get(col.curso) || [];
            list.push(oa);
            prevByCourse.set(col.curso, list);
          } else if (cIdx > targetColIdx) {
            roles.set(oa.id, "next");
            matchedInCol.push(oa);
            nextCount += 1;
            const list = nextByCourse.get(col.curso) || [];
            list.push(oa);
            nextByCourse.set(col.curso, list);
          } else {
            roles.set(oa.id, "same");
            sameList.push(oa);
          }
        }
        if (matchedInCol.length > 0) activeByCol.set(cIdx, matchedInCol);
      });

      // Build clean step-by-step arrows (adjacent active columns only -> zero spaghetti!)
      const prevCols = Array.from(activeByCol.keys())
        .filter((c) => c < targetColIdx)
        .sort((a, b) => a - b);
      const nextCols = Array.from(activeByCol.keys())
        .filter((c) => c > targetColIdx)
        .sort((a, b) => a - b);

      // Primary incoming arrows: nearest previous active column -> target OA (up to 4 cleanest matches)
      if (prevCols.length > 0) {
        const nearestPrevCol = prevCols[prevCols.length - 1];
        const prevOas = (activeByCol.get(nearestPrevCol) || []).slice(0, 4);
        for (const poa of prevOas) {
          segments.push({
            id: `prev-main-${poa.id}-${target.id}`,
            fromId: poa.id,
            toId: target.id,
            kind: "prev",
            primary: true,
          });
        }
        // Secondary chain hops for earlier columns (1 representative per thread to keep it super readable)
        for (let i = prevCols.length - 1; i > 0; i--) {
          const fromList = activeByCol.get(prevCols[i - 1]) || [];
          const toList = activeByCol.get(prevCols[i]) || [];
          if (fromList.length > 0 && toList.length > 0) {
            const pairs = Math.min(2, fromList.length, toList.length);
            for (let k = 0; k < pairs; k++) {
              segments.push({
                id: `prev-hop-${fromList[k].id}-${toList[k].id}`,
                fromId: fromList[k].id,
                toId: toList[k].id,
                kind: "prev",
                primary: false,
              });
            }
          }
        }
      }

      // Primary outgoing arrows: target OA -> nearest next active column (up to 4 cleanest matches)
      if (nextCols.length > 0) {
        const nearestNextCol = nextCols[0];
        const nextOas = (activeByCol.get(nearestNextCol) || []).slice(0, 4);
        for (const noa of nextOas) {
          segments.push({
            id: `next-main-${target.id}-${noa.id}`,
            fromId: target.id,
            toId: noa.id,
            kind: "next",
            primary: true,
          });
        }
        // Secondary chain hops for later columns
        for (let i = 0; i < nextCols.length - 1; i++) {
          const fromList = activeByCol.get(nextCols[i]) || [];
          const toList = activeByCol.get(nextCols[i + 1]) || [];
          if (fromList.length > 0 && toList.length > 0) {
            const pairs = Math.min(2, fromList.length, toList.length);
            for (let k = 0; k < pairs; k++) {
              segments.push({
                id: `next-hop-${fromList[k].id}-${toList[k].id}`,
                fromId: fromList[k].id,
                toId: toList[k].id,
                kind: "next",
                primary: false,
              });
            }
          }
        }
      }

      return {
        roleByOaId: roles,
        arrowSegments: segments,
        chainSummary: { prevByCourse, nextByCourse, sameList, prevCount, nextCount, directCount: 0 },
      };
    }

    // Standard-focused mode: highlight all OAs required to achieve the selected SIMCE standard
    if (activeFocus.kind === "std" && focusedStandardObj) {
      const { milestone, indicator } = focusedStandardObj;
      const targetGrade = GRADE_ORDER[milestone.cursoEvaluado] || 10;
      const stdThreads = new Set(indicator.threads);
      const activeByCol = new Map<number, CourseOaItem[]>();
      let prevCount = 0;
      let directCount = 0;
      let nextCount = 0;

      columns.forEach((col, cIdx) => {
        const matched: CourseOaItem[] = [];
        for (const oa of col.oas) {
          const isDirect =
            oa.directDocId === milestone.docId && oa.directIndicators.includes(indicator.code);
          const sharesThread = oa.threads.some((t) => stdThreads.has(t));

          if (isDirect) {
            roles.set(oa.id, "direct-std");
            matched.push(oa);
            directCount += 1;
          } else if (sharesThread && col.gradeIdx < targetGrade) {
            roles.set(oa.id, "prev");
            matched.push(oa);
            prevCount += 1;
            const list = prevByCourse.get(col.curso) || [];
            list.push(oa);
            prevByCourse.set(col.curso, list);
          } else if (sharesThread && col.gradeIdx > targetGrade) {
            roles.set(oa.id, "next");
            matched.push(oa);
            nextCount += 1;
            const list = nextByCourse.get(col.curso) || [];
            list.push(oa);
            nextByCourse.set(col.curso, list);
          } else {
            roles.set(oa.id, "dim");
          }
        }
        if (matched.length > 0) activeByCol.set(cIdx, matched);
      });

      const activeColIdxs = Array.from(activeByCol.keys()).sort((a, b) => a - b);
      for (let i = 0; i < activeColIdxs.length - 1; i++) {
        const cFrom = activeColIdxs[i];
        const cTo = activeColIdxs[i + 1];
        const fromList = activeByCol.get(cFrom) || [];
        const toList = activeByCol.get(cTo) || [];
        const isFinalHop = columns[cTo]?.curso === milestone.cursoEvaluado;
        const limit = isFinalHop ? 3 : 2;
        for (let k = 0; k < Math.min(limit, fromList.length); k++) {
          const targetOa = toList[Math.min(k, toList.length - 1)];
          if (targetOa) {
            segments.push({
              id: `std-hop-${fromList[k].id}-${targetOa.id}`,
              fromId: fromList[k].id,
              toId: targetOa.id,
              kind: isFinalHop ? "std" : "prev",
              primary: isFinalHop,
            });
          }
        }
      }

      return {
        roleByOaId: roles,
        arrowSegments: segments,
        chainSummary: { prevByCourse, nextByCourse, sameList, prevCount, nextCount, directCount },
      };
    }

    for (const id of oaById.keys()) roles.set(id, "idle");
    return {
      roleByOaId: roles,
      arrowSegments: segments,
      chainSummary: { prevByCourse, nextByCourse, sameList, prevCount: 0, nextCount: 0, directCount: 0 },
    };
  }, [activeFocus, oaById, colIndexByOaId, columns, focusedStandardObj]);

  // Measure real card positions to render crisp SVG arrows over the HTML grid
  const recomputeArrows = useCallback(() => {
    const container = gridWrapRef.current;
    if (!container || !showArrows || arrowSegments.length === 0) {
      setArrowGeoms([]);
      return;
    }

    const cRect = container.getBoundingClientRect();
    const scrollW = container.scrollWidth;
    const scrollH = container.scrollHeight;
    setSvgSize({ w: scrollW, h: scrollH });

    const geoms: ArrowGeom[] = [];
    for (const seg of arrowSegments) {
      const fromEl = cardRefs.current.get(seg.fromId);
      const toEl = cardRefs.current.get(seg.toId);
      if (!fromEl || !toEl) continue;

      const r1 = fromEl.getBoundingClientRect();
      const r2 = toEl.getBoundingClientRect();

      const x1 = r1.right - cRect.left + container.scrollLeft;
      const y1 = r1.top + r1.height / 2 - cRect.top + container.scrollTop;
      const x2 = r2.left - cRect.left + container.scrollLeft - 3;
      const y2 = r2.top + r2.height / 2 - cRect.top + container.scrollTop;

      const dx = Math.max(32, Math.abs(x2 - x1) * 0.45);
      const d = `M ${x1} ${y1} C ${x1 + dx} ${y1}, ${x2 - dx} ${y2}, ${x2} ${y2}`;
      geoms.push({ id: seg.id, d, kind: seg.kind, primary: seg.primary });
    }
    setArrowGeoms(geoms);
  }, [arrowSegments, showArrows]);

  useLayoutEffect(() => {
    recomputeArrows();
  }, [recomputeArrows, columns, threadFilter, scope]);

  useEffect(() => {
    const container = gridWrapRef.current;
    if (!container) return;
    const ro = new ResizeObserver(() => recomputeArrows());
    ro.observe(container);
    window.addEventListener("resize", recomputeArrows);
    return () => {
      ro.disconnect();
      window.removeEventListener("resize", recomputeArrows);
    };
  }, [recomputeArrows]);

  // Details for the bottom UChile-style detail panel
  const inspectedOa = activeFocus?.kind === "oa" ? oaById.get(activeFocus.id) || null : null;

  const inspectedOaStandards = useMemo(() => {
    if (!inspectedOa) return [] as Array<{ milestone: SimceMilestone; indicator: StandardIndicator; direct: boolean }>;
    const results: Array<{ milestone: SimceMilestone; indicator: StandardIndicator; direct: boolean }> = [];
    const seen = new Set<string>();

    // First: direct standards of its immediate SIMCE milestone
    const directMs = milestonesForSubject.find((m) => m.docId === inspectedOa.directDocId);
    if (directMs) {
      for (const code of inspectedOa.directIndicators) {
        const ind = directMs.indicadores.find((i) => i.code === code);
        if (ind) {
          results.push({ milestone: directMs, indicator: ind, direct: true });
          seen.add(`${directMs.docId}|${ind.code}`);
        }
      }
    }

    // Second: later SIMCE milestones that share threads with this OA
    const oaGrade = GRADE_ORDER[inspectedOa.curso] || 0;
    for (const ms of milestonesForSubject) {
      if ((GRADE_ORDER[ms.cursoEvaluado] || 0) < oaGrade) continue;
      for (const ind of ms.indicadores) {
        const key = `${ms.docId}|${ind.code}`;
        if (seen.has(key)) continue;
        if (ind.threads.some((t) => inspectedOa.threads.includes(t))) {
          results.push({ milestone: ms, indicator: ind, direct: false });
          seen.add(key);
        }
      }
    }
    return results;
  }, [inspectedOa, milestonesForSubject]);

  const handleCardClick = (oaId: string) => {
    setPinned((cur) => (cur?.kind === "oa" && cur.id === oaId ? null : { kind: "oa", id: oaId }));
  };

  const handleSelectStandard = (docId: string, code: string) => {
    if (!code) {
      setPinned(null);
      return;
    }
    setPinned({ kind: "std", docId, code });
  };

  const handleSelectScope = (nextScope: MeshScope) => {
    setScope(nextScope);
    if (nextScope !== "all") {
      onSelectMilestone(nextScope);
    }
  };

  const registerCardRef = useCallback((id: string, el: HTMLButtonElement | null) => {
    if (el) cardRefs.current.set(id, el);
    else cardRefs.current.delete(id);
  }, []);

  const handleCopyStandardRoute = () => {
    if (!focusedStandardObj) return;
    const { milestone, indicator } = focusedStandardObj;
    const routeByCourse = columns
      .map((col) => ({
        curso: col.curso,
        relation:
          col.curso === milestone.cursoEvaluado
            ? "Directo"
            : milestone.immediateCourses.includes(col.curso)
            ? "Progresión a Directo"
            : "Base previa del ciclo",
        oas: col.oas.filter((o) => {
          const r = roleByOaId.get(o.id);
          return r === "direct-std" || r === "prev";
        }),
      }))
      .filter((x) => x.oas.length > 0);

    const text = formatTrajectoryClipboard({ milestone, indicator, routeByCourse });
    onCopyText(text, `Trayectoria de ${indicator.code} copiada al portapapeles`);
  };

  const selectedStdValue =
    pinned?.kind === "std" && activeMilestone && pinned.docId === activeMilestone.docId ? pinned.code : "";

  return (
    <section aria-label="Malla Interactiva de OA y Estándares SIMCE">
      <div className="hero-head">
        <div>
          <h1>Malla Interactiva de Progresión Curricular</h1>
          <p>
            Explora los <strong>Objetivos de Aprendizaje (OA)</strong> organizados curso a curso al estilo de una{" "}
            <strong>malla curricular interactiva</strong>. Pasa el cursor o haz clic en cualquier OA para iluminar en{" "}
            <strong style={{ color: "#1d4ed8" }}>azul lo que se construye antes</strong> y en{" "}
            <strong style={{ color: "#0f766e" }}>verde lo que proyecta después</strong>, o elige un{" "}
            <strong>Estándar SIMCE</strong> para ver su ruta exacta de OA requeridos.
          </p>
        </div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          {pinned && (
            <button
              type="button"
              className="btn"
              onClick={() => detailRef.current?.scrollIntoView({ behavior: "smooth", block: "start" })}
            >
              Ver ficha detallada ↓
            </button>
          )}
          {pinned && (
            <button type="button" className="btn" onClick={() => setPinned(null)}>
              <X size={14} /> Limpiar selección
            </button>
          )}
        </div>
      </div>

      {/* Controles principales */}
      <div className="control-strip no-print">
        <div className="control-row">
          <div>
            <div className="control-label">1. Asignatura</div>
            <div className="segmented" role="tablist" aria-label="Seleccionar asignatura">
              {(["Lectura", "Matemática", "Historia"] as SubjectGroup[]).map((s) => (
                <button
                  key={s}
                  type="button"
                  role="tab"
                  aria-selected={subject === s}
                  className={`seg-btn ${subject === s ? "active" : ""}`}
                  onClick={() => onSelectSubject(s)}
                >
                  {s === "Historia" ? "Historia, Geografía y Cs. Sociales" : s}
                </button>
              ))}
            </div>
          </div>

          <div>
            <div className="control-label">2. Alcance de la Malla</div>
            <div className="segmented" role="tablist" aria-label="Alcance de cursos">
              <button
                type="button"
                className={`seg-btn ${scope === "all" ? "active" : ""}`}
                onClick={() => handleSelectScope("all")}
              >
                <LayoutGrid size={13} /> Malla completa ({subject === "Historia" ? "5°B–8°B" : "1°B–2°M"})
              </button>
              {milestonesForSubject.map((m) => (
                <button
                  key={m.docId}
                  type="button"
                  className={`seg-btn ${scope === m.docId ? "active" : ""}`}
                  onClick={() => handleSelectScope(m.docId)}
                >
                  {m.shortLabel.replace("SIMCE ", "")}
                </button>
              ))}
            </div>
          </div>
        </div>

        {/* Filtro por Línea de Progresión (como áreas de una malla universitaria) */}
        <div style={{ paddingTop: 6, borderTop: "1px solid var(--border)" }}>
          <div className="control-label">3. Filtrar por Línea de Progresión (opcional — simplifica la vista)</div>
          <div style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
            <button
              type="button"
              className={`chip ${threadFilter === "" ? "active" : ""}`}
              onClick={() => setThreadFilter("")}
            >
              Todas las líneas ({threadsForSubject.length})
            </button>
            {threadsForSubject.map((th) => {
              const isActive = threadFilter === th.id;
              return (
                <button
                  key={th.id}
                  type="button"
                  className={`chip ${isActive ? "active" : ""}`}
                  onClick={() => setThreadFilter(isActive ? "" : th.id)}
                  style={
                    isActive
                      ? { background: th.color, borderColor: th.color, color: "#ffffff" }
                      : undefined
                  }
                  title={th.title}
                >
                  <span
                    style={{
                      display: "inline-block",
                      width: 8,
                      height: 8,
                      borderRadius: "50%",
                      background: isActive ? "#ffffff" : th.color,
                      marginRight: 6,
                      verticalAlign: "middle",
                    }}
                  />
                  {shortThreadLabel(th.title)}
                </button>
              );
            })}
          </div>
        </div>

        {/* Barra de estándar objetivo + búsqueda + toggles visuales */}
        <div className="control-row" style={{ paddingTop: 8, borderTop: "1px solid var(--border)" }}>
          <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap", flex: "1 1 360px" }}>
            <Target size={15} style={{ color: "var(--navy-800)", flexShrink: 0 }} />
            <span style={{ fontSize: 12, fontWeight: 700, color: "var(--ink-700)", whiteSpace: "nowrap" }}>
              Iluminar Estándar ({activeMilestone?.shortLabel}):
            </span>
            {activeMilestone && (
              <select
                value={selectedStdValue}
                onChange={(e) => handleSelectStandard(activeMilestone.docId, e.target.value)}
                aria-label="Seleccionar estándar SIMCE para iluminar su trayectoria de OA"
                className="mesh-select"
              >
                <option value="">— Selecciona un estándar para ver sus OA requeridos —</option>
                {activeMilestone.indicadores.map((ind) => (
                  <option key={ind.code} value={ind.code}>
                    {ind.code} · {ind.tema} ({ind.nivelMinimo})
                  </option>
                ))}
              </select>
            )}
          </div>

          <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
            <div className="mesh-search-wrap">
              <Search size={13} className="mesh-search-icon" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Buscar OA o tema…"
                className="mesh-search-input"
                aria-label="Buscar OA en la malla"
              />
              {searchQuery && (
                <button
                  type="button"
                  className="mesh-search-clear"
                  onClick={() => setSearchQuery("")}
                  aria-label="Limpiar búsqueda"
                >
                  <X size={12} />
                </button>
              )}
            </div>

            <label className={`mesh-toggle ${showArrows ? "on" : ""}`}>
              <input
                type="checkbox"
                checked={showArrows}
                onChange={(e) => setShowArrows(e.target.checked)}
              />
              Flechas de progresión
            </label>

            <label className={`mesh-toggle ${highlightGaps ? "warn" : ""}`}>
              <input
                type="checkbox"
                checked={highlightGaps}
                onChange={(e) => setHighlightGaps(e.target.checked)}
              />
              Brechas ({totalGaps})
            </label>
          </div>
        </div>
      </div>

      {/* Leyenda UChile + Barra de estado de selección */}
      <div className="mesh-legend-bar">
        <div className="mesh-legend-items">
          <span className="mesh-legend-pill">
            <span className="mesh-swatch swatch-selected" /> OA en foco
          </span>
          <span className="mesh-legend-pill">
            <span className="mesh-swatch swatch-prev" /> Base previa (lograr antes)
          </span>
          <span className="mesh-legend-pill">
            <span className="mesh-swatch swatch-next" /> Progresión posterior (después)
          </span>
          <span className="mesh-legend-pill">
            <span className="mesh-swatch swatch-direct" /> Directo al Estándar SIMCE
          </span>
        </div>

        <div className="mesh-status-pill">
          {pinned?.kind === "oa" && inspectedOa ? (
            <>
              <Pin size={12} />
              <strong>
                {inspectedOa.curso} · {inspectedOa.oa}
              </strong>
              <span>
                ({chainSummary.prevCount} previos · {chainSummary.nextCount} siguientes)
              </span>
              <button type="button" className="mesh-clear-mini" onClick={() => setPinned(null)}>
                Soltar
              </button>
            </>
          ) : pinned?.kind === "std" && focusedStandardObj ? (
            <>
              <Award size={12} />
              <strong>{focusedStandardObj.indicator.code}</strong>
              <span>
                ({chainSummary.prevCount} base previa · {chainSummary.directCount} directos)
              </span>
              <button type="button" className="mesh-clear-mini" onClick={() => setPinned(null)}>
                Soltar
              </button>
            </>
          ) : (
            <span>
              Mostrando <strong>{totalVisibleOas} OA</strong> en <strong>{columns.length} cursos</strong> · Haz clic en
              cualquier OA para fijar su ruta
            </span>
          )}
        </div>
      </div>

      {/* Lienzo de la Malla Interactiva (Columnas de cursos + capa SVG de flechas) */}
      <div className="mesh-board-card">
        <div className="mesh-scroll" ref={gridWrapRef} onScroll={recomputeArrows}>
          <div className="mesh-stage">
            {/* Capa SVG de flechas superpuestas */}
            {showArrows && arrowGeoms.length > 0 && (
              <svg
                className="mesh-arrows-svg"
                width={svgSize.w}
                height={svgSize.h}
                aria-hidden="true"
              >
                <defs>
                  <marker
                    id="arrow-prev"
                    viewBox="0 0 10 10"
                    refX="8"
                    refY="5"
                    markerWidth="6.5"
                    markerHeight="6.5"
                    orient="auto-start-reverse"
                  >
                    <path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="#2563eb" />
                  </marker>
                  <marker
                    id="arrow-next"
                    viewBox="0 0 10 10"
                    refX="8"
                    refY="5"
                    markerWidth="6.5"
                    markerHeight="6.5"
                    orient="auto-start-reverse"
                  >
                    <path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="#0d9488" />
                  </marker>
                  <marker
                    id="arrow-std"
                    viewBox="0 0 10 10"
                    refX="8"
                    refY="5"
                    markerWidth="7"
                    markerHeight="7"
                    orient="auto-start-reverse"
                  >
                    <path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="#b45309" />
                  </marker>
                </defs>

                {arrowGeoms.map((ag) => {
                  const stroke =
                    ag.kind === "prev" ? "#2563eb" : ag.kind === "next" ? "#0d9488" : "#b45309";
                  const marker =
                    ag.kind === "prev"
                      ? "url(#arrow-prev)"
                      : ag.kind === "next"
                      ? "url(#arrow-next)"
                      : "url(#arrow-std)";
                  return (
                    <path
                      key={ag.id}
                      d={ag.d}
                      fill="none"
                      stroke={stroke}
                      strokeWidth={ag.primary ? 2.4 : 1.5}
                      strokeDasharray={ag.primary ? undefined : "5 4"}
                      opacity={ag.primary ? 0.9 : 0.45}
                      markerEnd={marker}
                      className="mesh-arrow-path"
                    />
                  );
                })}
              </svg>
            )}

            {/* Columnas por curso */}
            <div className="mesh-columns">
              {columns.map((col) => {
                const isSimceCol = Boolean(col.milestone);
                const activeInCol = col.oas.filter((o) => {
                  const r = roleByOaId.get(o.id);
                  return r && r !== "idle" && r !== "dim";
                }).length;

                return (
                  <div key={col.curso} className={`mesh-col ${isSimceCol ? "is-simce" : ""}`}>
                    <div className={`mesh-col-head ${isSimceCol ? "is-simce" : ""}`}>
                      <div className="mesh-col-head-top">
                        <span className="mesh-col-name">{col.curso}</span>
                        <span className="mesh-col-count mono tabular">
                          {activeFocus && activeInCol > 0 ? `${activeInCol}/` : ""}
                          {col.oas.length}
                        </span>
                      </div>
                      {col.milestone ? (
                        <button
                          type="button"
                          className="mesh-simce-badge"
                          onClick={() => {
                            onSelectMilestone(col.milestone!.docId);
                            setScope(col.milestone!.docId);
                          }}
                          title={`Enfocar malla en ${col.milestone.shortLabel}`}
                        >
                          <Award size={11} /> {col.milestone.shortLabel}
                        </button>
                      ) : (
                        <span className="mesh-col-sub">Base curricular</span>
                      )}
                    </div>

                    <div className="mesh-col-body">
                      {col.oas.length === 0 ? (
                        <div className="mesh-col-empty">Sin OA con este filtro</div>
                      ) : (
                        col.oas.map((oa) => {
                          const role = roleByOaId.get(oa.id) || "idle";
                          const mainThread = threadById.get(oa.threads[0]);
                          const accentColor = mainThread?.color || "#1c3d6e";
                          const isGap = highlightGaps && !oa.covered;

                          return (
                            <button
                              key={oa.id}
                              ref={(el) => registerCardRef(oa.id, el)}
                              type="button"
                              className={`mesh-card role-${role} ${isGap ? "is-gap" : ""}`}
                              style={{ "--oa-accent": accentColor } as React.CSSProperties}
                              onMouseEnter={() => setHoveredOaId(oa.id)}
                              onMouseLeave={() => setHoveredOaId((cur) => (cur === oa.id ? null : cur))}
                              onClick={() => handleCardClick(oa.id)}
                              aria-pressed={pinned?.kind === "oa" && pinned.id === oa.id}
                            >
                              <div className="mesh-card-top">
                                <span className="mesh-card-code mono">{oa.oa}</span>
                                <div className="mesh-card-badges">
                                  {role === "prev" && <span className="mesh-role-tag tag-prev">← Antes</span>}
                                  {role === "next" && <span className="mesh-role-tag tag-next">Después →</span>}
                                  {role === "direct-std" && (
                                    <span className="mesh-role-tag tag-direct">★ Estándar</span>
                                  )}
                                  {role === "selected" && <span className="mesh-role-tag tag-sel">En foco</span>}
                                  {role === "idle" && (
                                    <span
                                      className={`mesh-cov-dot ${oa.covered ? "ok" : "gap"}`}
                                      title={
                                        oa.covered
                                          ? `${oa.mats} recursos en Banco Material`
                                          : "Brecha: sin material en Banco Docente"
                                      }
                                    />
                                  )}
                                </div>
                              </div>

                              <div className="mesh-card-desc">{shortOaExcerpt(oa.desc, 64)}</div>

                              <div className="mesh-card-foot">
                                <span className="mesh-card-thread">
                                  {mainThread ? shortThreadLabel(mainThread.title) : oa.eje}
                                </span>
                                {oa.directIndicators.length > 0 && (
                                  <span
                                    className="mesh-card-std-count mono"
                                    title={`${oa.directIndicators.length} estándares SIMCE asociados`}
                                  >
                                    {oa.directIndicators.length} est.
                                  </span>
                                )}
                              </div>
                            </button>
                          );
                        })
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      </div>

      {/* Ficha Detallada Inferior (estilo UChile: "Ver la descripción del curso al final de la malla") */}
      <div className="mesh-detail-panel" ref={detailRef}>
        {inspectedOa ? (
          <div className="mesh-detail-grid">
            {/* Columna 1: Información curricular del OA */}
            <div className="mesh-detail-main">
              <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap", marginBottom: 8 }}>
                <span className="badge badge-navy mono">
                  {inspectedOa.curso} · {inspectedOa.oa}
                </span>
                <span className="badge badge-neutral">{inspectedOa.eje}</span>
                {inspectedOa.covered ? (
                  <span className="badge badge-ok">
                    <CheckCircle2 size={11} /> {inspectedOa.mats} recursos en Banco
                  </span>
                ) : (
                  <span className="badge badge-warn">
                    <AlertCircle size={11} /> Brecha sin material
                  </span>
                )}
              </div>

              <h2 className="serif" style={{ margin: "0 0 8px", fontSize: 19, color: "var(--ink-950)" }}>
                {inspectedOa.oa} — {inspectedOa.curso} ({inspectedOa.asignatura})
              </h2>

              <p style={{ margin: "0 0 12px", fontSize: 13.5, color: "var(--ink-900)", lineHeight: 1.55 }}>
                {inspectedOa.desc}
              </p>

              {inspectedOa.units.length > 0 && (
                <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginBottom: 10 }}>
                  {inspectedOa.units.map((u) => (
                    <span key={u} className="badge badge-neutral">
                      {u}
                    </span>
                  ))}
                </div>
              )}

              {inspectedOa.sugerencia && (
                <div className="mesh-tip-box">
                  <Sparkles size={14} style={{ flexShrink: 0, marginTop: 2 }} />
                  <div>
                    <strong>Foco sugerido para aula / evaluación:</strong> {inspectedOa.sugerencia}
                  </div>
                </div>
              )}

              <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginTop: 12 }}>
                {inspectedOa.threads.map((tid) => {
                  const th = threadById.get(tid);
                  if (!th) return null;
                  return (
                    <button
                      key={tid}
                      type="button"
                      className="btn btn-sm"
                      onClick={() => onJumpToThread(tid)}
                    >
                      <TrendingUp size={12} /> Ver escalera: {shortThreadLabel(th.title)}
                    </button>
                  );
                })}
                {onOpenOaInPlanner ? (
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => onOpenOaInPlanner(inspectedOa)}
                  >
                    Ver guías en Planificador <ArrowRight size={11} />
                  </button>
                ) : (
                  <a
                    href={dataset.meta.banco_app_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="btn btn-sm"
                  >
                    Banco Material <ExternalLink size={11} />
                  </a>
                )}
              </div>
            </div>

            {/* Columna 2: Estándares SIMCE que construye */}
            <div className="mesh-detail-col">
              <div className="mesh-detail-heading">
                <Award size={15} /> Estándares SIMCE asociados ({inspectedOaStandards.length})
              </div>
              {inspectedOaStandards.length === 0 ? (
                <p style={{ fontSize: 12.5, color: "var(--ink-500)", margin: 0 }}>
                  Sin estándares SIMCE vinculados en esta vista.
                </p>
              ) : (
                <div className="mesh-std-list">
                  {inspectedOaStandards.slice(0, 8).map(({ milestone, indicator, direct }) => (
                    <button
                      key={`${milestone.docId}-${indicator.code}`}
                      type="button"
                      className="mesh-std-item"
                      onClick={() => setPinned({ kind: "std", docId: milestone.docId, code: indicator.code })}
                    >
                      <div style={{ display: "flex", justifyContent: "space-between", gap: 6, alignItems: "center" }}>
                        <span className="mono" style={{ fontWeight: 700, fontSize: 11.5, color: "var(--navy-800)" }}>
                          {indicator.code}
                        </span>
                        <span className={`badge ${direct ? "badge-ok" : "badge-neutral"}`}>
                          {direct ? `Directo · ${milestone.shortLabel.replace("SIMCE ", "")}` : milestone.shortLabel.replace("SIMCE ", "")}
                        </span>
                      </div>
                      <div style={{ fontSize: 12, color: "var(--ink-900)", marginTop: 3, textAlign: "left" }}>
                        {indicator.tema}
                      </div>
                    </button>
                  ))}
                </div>
              )}
            </div>

            {/* Columna 3: Cadena de Progresión (Antes -> Ahora -> Después) */}
            <div className="mesh-detail-col">
              <div className="mesh-detail-heading">
                <GitBranch size={15} /> Navegar Progresión del OA
              </div>

              <div className="mesh-chain-section">
                <div className="mesh-chain-label prev">
                  <ArrowLeft size={12} /> Base previa ({chainSummary.prevCount} OA)
                </div>
                {chainSummary.prevCount === 0 ? (
                  <div className="mesh-chain-empty">Inicio de la trayectoria en esta malla.</div>
                ) : (
                  <div className="mesh-chain-chips">
                    {Array.from(chainSummary.prevByCourse.entries()).map(([curso, list]) =>
                      list.slice(0, 3).map((item) => (
                        <button
                          key={item.id}
                          type="button"
                          className="mesh-chain-chip prev"
                          onClick={() => setPinned({ kind: "oa", id: item.id })}
                          title={item.desc}
                        >
                          <span className="mono">{shortCourseCode(curso)}</span> {item.oa}
                        </button>
                      )),
                    )}
                  </div>
                )}
              </div>

              <div className="mesh-chain-section" style={{ marginTop: 12 }}>
                <div className="mesh-chain-label next">
                  <ArrowRight size={12} /> Progresión posterior ({chainSummary.nextCount} OA)
                </div>
                {chainSummary.nextCount === 0 ? (
                  <div className="mesh-chain-empty">Último curso de la trayectoria en esta malla.</div>
                ) : (
                  <div className="mesh-chain-chips">
                    {Array.from(chainSummary.nextByCourse.entries()).map(([curso, list]) =>
                      list.slice(0, 3).map((item) => (
                        <button
                          key={item.id}
                          type="button"
                          className="mesh-chain-chip next"
                          onClick={() => setPinned({ kind: "oa", id: item.id })}
                          title={item.desc}
                        >
                          <span className="mono">{shortCourseCode(curso)}</span> {item.oa}
                        </button>
                      )),
                    )}
                  </div>
                )}
              </div>
            </div>
          </div>
        ) : focusedStandardObj ? (
          <div className="mesh-detail-grid std-mode">
            <div className="mesh-detail-main">
              <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap", marginBottom: 8 }}>
                <span className="badge badge-navy mono">{focusedStandardObj.indicator.code}</span>
                <span className="badge badge-ok">{focusedStandardObj.milestone.shortLabel}</span>
                <span className="badge badge-neutral">{focusedStandardObj.indicator.eje}</span>
              </div>
              <h2 className="serif" style={{ margin: "0 0 10px", fontSize: 19, color: "var(--ink-950)" }}>
                {focusedStandardObj.indicator.tema}
              </h2>

              <div className="mesh-levels-stack">
                {focusedStandardObj.indicator.elemental && (
                  <div className="mesh-level-box elem">
                    <div className="mesh-level-title">
                      Nivel Elemental ({focusedStandardObj.milestone.puntajes.elemental})
                    </div>
                    <p>{focusedStandardObj.indicator.elemental}</p>
                  </div>
                )}
                {focusedStandardObj.indicator.adecuado && (
                  <div className="mesh-level-box adec">
                    <div className="mesh-level-title">
                      Nivel Adecuado ({focusedStandardObj.milestone.puntajes.adecuado})
                    </div>
                    <p>{focusedStandardObj.indicator.adecuado}</p>
                  </div>
                )}
                {focusedStandardObj.indicator.avanzado && (
                  <div className="mesh-level-box adv">
                    <div className="mesh-level-title">Sobre Adecuado / Expectativa Curricular</div>
                    <p>{focusedStandardObj.indicator.avanzado}</p>
                  </div>
                )}
              </div>

              <div style={{ marginTop: 12, display: "flex", gap: 8, flexWrap: "wrap" }}>
                <button type="button" className="btn btn-primary btn-sm" onClick={handleCopyStandardRoute}>
                  <Copy size={13} /> Copiar trayectoria de OA
                </button>
              </div>
            </div>

            <div className="mesh-detail-col" style={{ gridColumn: "span 2" }}>
              <div className="mesh-detail-heading">
                <Target size={15} /> Objetivos de Aprendizaje requeridos para este Estándar (
                {chainSummary.prevCount + chainSummary.directCount} OA)
              </div>
              <div className="mesh-std-route-cols">
                {columns
                  .map((col) => ({
                    curso: col.curso,
                    oas: col.oas.filter((o) => {
                      const r = roleByOaId.get(o.id);
                      return r === "direct-std" || r === "prev";
                    }),
                  }))
                  .filter((x) => x.oas.length > 0)
                  .map((step) => (
                    <div key={step.curso} className="mesh-route-step">
                      <div className="mesh-route-step-head">
                        <strong>{step.curso}</strong>
                        <span className="mono">{step.oas.length} OA</span>
                      </div>
                      <div className="mesh-route-step-list">
                        {step.oas.map((o) => {
                          const isDirect = roleByOaId.get(o.id) === "direct-std";
                          return (
                            <button
                              key={o.id}
                              type="button"
                              className={`mesh-chain-chip ${isDirect ? "direct" : "prev"}`}
                              onClick={() => setPinned({ kind: "oa", id: o.id })}
                              title={o.desc}
                            >
                              <span className="mono">{o.oa}</span> {shortOaExcerpt(o.desc, 42)}
                            </button>
                          );
                        })}
                      </div>
                    </div>
                  ))}
              </div>
            </div>
          </div>
        ) : (
          <div className="mesh-detail-placeholder">
            <LayoutGrid size={22} style={{ color: "var(--navy-700)", flexShrink: 0 }} />
            <div>
              <strong>¿Cómo usar esta Malla Interactiva?</strong>
              <p style={{ margin: "3px 0 0", fontSize: 13, color: "var(--ink-700)" }}>
                Pasa el cursor o haz clic sobre cualquier tarjeta de <strong>OA</strong> para ver en{" "}
                <strong style={{ color: "#1d4ed8" }}>azul sus prerrequisitos (cursos previos)</strong> y en{" "}
                <strong style={{ color: "#0f766e" }}>verde su progresión posterior (cursos siguientes)</strong>. También
                puedes seleccionar un <strong>Estándar SIMCE</strong> arriba para iluminar todos los OA que requiere.
              </p>
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
