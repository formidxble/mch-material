import React, { useEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { Printer, X } from "lucide-react";
import {
  type CourseOaItem,
  type ProgressionThread,
  type SimceMilestone,
  type StandardIndicator,
  type SubjectGroup,
  type TrajectoriesDataset,
} from "./types";
import { ejeDe, pct, SimceResult, useSimce } from "./SimceResult";
import "./camino.css";

/** Nombres cortos para los botones; el título completo se muestra en el detalle. */
const SHORT_NAMES: Record<string, string> = {
  "MAT-NUM": "Números",
  "MAT-OPE": "Operatoria",
  "MAT-FRA": "Fracciones y porcentajes",
  "MAT-ALG": "Álgebra",
  "MAT-ECU": "Ecuaciones",
  "MAT-FIG": "Figuras",
  "MAT-ISO": "Ubicación y vectores",
  "MAT-MED": "Medición",
  "MAT-DAT": "Datos y azar",
  "LEC-LOC": "Localizar",
  "LEC-TEM": "Tema y propósito",
  "LEC-INF": "Inferir",
  "LEC-SEC": "Secuencia y causas",
  "LEC-PER": "Personajes",
  "LEC-VOC": "Vocabulario",
  "LEC-REC": "Recursos gráficos",
  "LEC-REF": "Opinar y evaluar",
  "HIS-UTE": "Tiempo y mapas",
  "HIS-FUE": "Fuentes",
  "HIS-CHI": "Chile y América",
  "HIS-UNI": "Historia Universal",
  "HIS-GEO": "Geografía",
  "HIS-FCI": "Ciudadanía",
};
const shortName = (t: ProgressionThread) => SHORT_NAMES[t.id] || t.title;

const SUBJECTS: SubjectGroup[] = ["Matemática", "Lectura", "Historia"];

type PaperScope = "one" | "all";

interface StandardPathProps {
  dataset: TrajectoriesDataset;
  subject: SubjectGroup;
  onSelectSubject: (s: SubjectGroup) => void;
  milestoneId: string;
  onSelectMilestone: (docId: string) => void;
  threadId: string;
  onSelectThread: (id: string) => void;
  onOpenOaInPlanner: (oa: CourseOaItem) => void;
}

export default function StandardPath({
  dataset,
  subject,
  onSelectSubject,
  milestoneId,
  onSelectMilestone,
  threadId,
  onSelectThread,
  onOpenOaInPlanner,
}: StandardPathProps) {
  const [indicatorCode, setIndicatorCode] = useState("");
  const [paper, setPaper] = useState<PaperScope | null>(null);
  const detailRef = useRef<HTMLDivElement>(null);
  const simce = useSimce();

  // Ctrl/Cmd+P desde la vista normal también imprime la versión en papel.
  useEffect(() => {
    let auto = false;
    const before = () => {
      flushSync(() =>
        setPaper((p) => {
          auto = p === null;
          return p ?? "one";
        }),
      );
    };
    const after = () => {
      if (auto) setPaper(null);
      auto = false;
    };
    window.addEventListener("beforeprint", before);
    window.addEventListener("afterprint", after);
    return () => {
      window.removeEventListener("beforeprint", before);
      window.removeEventListener("afterprint", after);
    };
  }, []);

  const milestones = dataset.milestones
    .filter((m) => m.subjectGroup === subject)
    .sort((a, b) => a.gradeOrder - b.gradeOrder);
  const milestone = milestones.find((m) => m.docId === milestoneId) || milestones[0];
  if (!milestone) return null;

  const courses = milestone.fullCoverageCourses;
  const threads = dataset.threads.filter(
    (t) => t.subjectGroup === subject && t.steps[milestone.docId]?.length,
  );
  const thread = threads.find((t) => t.id === threadId) || threads[0];
  const indicatorsOf = (t: ProgressionThread) =>
    milestone.indicadores.filter((i) => i.threads.includes(t.id));
  const indicators = indicatorsOf(thread);
  const indicator = indicators.find((i) => i.code === indicatorCode) || indicators[0];

  const oasOf = (curso: string, t?: ProgressionThread) =>
    (dataset.courseOas[`${curso}|${subject}`] || []).filter((o) => !t || o.threads.includes(t.id));
  const allOas = courses.flatMap((c) => oasOf(c));
  const coveredCount = allOas.filter((o) => o.covered).length;

  const selectThread = (id: string) => {
    onSelectThread(id);
    if (window.matchMedia("(max-width: 640px)").matches) {
      requestAnimationFrame(() => detailRef.current?.scrollIntoView({ block: "start" }));
    }
  };

  // Lo que manda es el resultado SIMCE; el material sólo dice con qué contamos para mejorarlo.
  const resultOf = (curso: string) => simce.find((x) => x.curso === curso && x.asignatura === subject);
  const result = resultOf(milestone.cursoEvaluado);
  const next = milestones.filter((m) => m.gradeOrder > milestone.gradeOrder).map((m) => m.cursoEvaluado).find(resultOf);
  const scoreOf = (t: ProgressionThread) => {
    const eje = result && ejeDe(t, result);
    return eje ? result!.ejes.find((e) => e.eje === eje) : undefined;
  };
  const lowest = result ? Math.min(...result.ejes.map((e) => e.valor)) : 0;
  const weak = result && result.ejes.some((e) => e.valor > lowest) ? result.ejes.filter((e) => e.valor === lowest) : [];

  const title = `${subject}, camino a ${milestone.cursoEvaluado}`;
  const summary = `${coveredCount} de ${allOas.length} OA tienen material para preparar clases`;

  if (paper) {
    const shown = paper === "all" ? threads : [thread];
    return (
      <section className="camino camino-paper" aria-label="Versión para imprimir">
        <div className="camino-paper-bar no-print">
          <div className="camino-paper-scope" role="group" aria-label="Qué imprimir">
            <button type="button" aria-pressed={paper === "one"} onClick={() => setPaper("one")}>
              Solo {shortName(thread)}
            </button>
            <button type="button" aria-pressed={paper === "all"} onClick={() => setPaper("all")}>
              Todas las habilidades
            </button>
          </div>
          <button type="button" className="camino-paper-go" onClick={() => window.print()}>
            <Printer size={16} /> Imprimir
          </button>
          <button type="button" onClick={() => setPaper(null)}>
            <X size={16} /> Volver
          </button>
        </div>

        <h1>{title}</h1>
        {result && (
          <p className="camino-paper-sub">
            <b>
              SIMCE {result.anio}: {result.puntaje} puntos
              {result.niveles && `, ${pct(result.niveles.adecuado)} en nivel Adecuado, ${pct(result.niveles.insuficiente)} en Insuficiente`}.
            </b>{" "}
            {weak.length > 0 && `Eje con menor resultado: ${weak.map((e) => e.eje).join(", ")}.`}
          </p>
        )}
        <p className="camino-paper-sub">{summary}</p>

        <table className="camino-paper-table">
          <caption>OA con material sobre el total de OA de cada curso</caption>
          <thead>
            <tr>
              <th scope="col">Habilidad</th>
              {courses.map((c) => (
                <th key={c} scope="col">{c}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {threads.map((t) => (
              <tr key={t.id} className={paper === "one" && t.id === thread.id ? "is-current" : ""}>
                <th scope="row">{shortName(t)}</th>
                {courses.map((c) => {
                  const list = oasOf(c, t);
                  const n = list.filter((o) => o.covered).length;
                  return (
                    <td key={c}>
                      {list.length === 0 ? "–" : n === 0 ? <b className="camino-gap">0/{list.length}</b> : `${n}/${list.length}`}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>

        {shown.map((t) => (
          <div key={t.id} className="camino-paper-skill">
            <h2>{t.title}</h2>
            {(paper === "all" ? indicatorsOf(t) : [indicator]).map((i) => (
              <div key={i.code} className="camino-paper-std">
                <h3>{i.tema}</h3>
                <Levels indicator={i} milestone={milestone} />
              </div>
            ))}
            <Courses
              courses={courses}
              oasOf={(c) => oasOf(c, t)}
              directCode={paper === "one" ? indicator.code : undefined}
            />
          </div>
        ))}
        <p className="camino-paper-foot">
          Colegio Marina de Chile, Banco de Material Docente. Datos del {dataset.meta.generated_at.slice(0, 10).split("-").reverse().join("-")}.
          «Sin material» indica que ningún archivo del banco está etiquetado con ese OA.
        </p>
      </section>
    );
  }

  return (
    <section className="camino" aria-label="Camino de OA hacia el estándar">
      <div className="camino-hero">
        <div className="camino-controls">
          <div className="camino-pick" role="group" aria-label="Asignatura">
            {SUBJECTS.map((s) => (
              <button key={s} type="button" aria-pressed={s === subject} onClick={() => onSelectSubject(s)}>
                {s}
              </button>
            ))}
          </div>
          <div className="camino-pick" role="group" aria-label="Curso evaluado">
            {milestones.map((m) => (
              <button
                key={m.docId}
                type="button"
                aria-pressed={m.docId === milestone.docId}
                onClick={() => onSelectMilestone(m.docId)}
              >
                {m.cursoEvaluado}
                {resultOf(m.cursoEvaluado)?.niveles && <small>{pct(resultOf(m.cursoEvaluado)!.niveles!.adecuado)}</small>}
              </button>
            ))}
          </div>
          <button type="button" className="camino-print" onClick={() => setPaper("one")}>
            <Printer size={16} /> Versión para imprimir
          </button>
        </div>

        <h1>{result ? `${subject} ${milestone.cursoEvaluado}, SIMCE ${result.anio}` : title}</h1>
        {result ? (
          <SimceResult r={result} />
        ) : simce.length > 0 ? (
          <p className="camino-summary">
            No hay resultados SIMCE de {milestone.cursoEvaluado} cargados.
            {next && ` El avance de este tramo se mide en ${next}.`}
          </p>
        ) : null}

        <h2 className="camino-focus">
          {weak.length
            ? `Por dónde empezar: ${weak.map((e) => e.eje).join(", ")}`
            : result
              ? "Los ejes tienen un resultado parejo"
              : "Habilidades del estándar"}
        </h2>
        <p className="camino-summary">
          {weak.length > 0 && `Son los ejes con menor resultado (${lowest} de 10). `}
          Material de apoyo: {summary}.
        </p>

        <div className="camino-skills" role="group" aria-label="Habilidad">
          {threads.map((t) => (
            <button key={t.id} type="button" aria-pressed={t.id === thread.id} onClick={() => selectThread(t.id)}>
              {shortName(t)}
              {weak.length > 0 && scoreOf(t) && (
                <small className={weak.includes(scoreOf(t)!) ? "is-weak" : ""}>
                  SIMCE: {scoreOf(t)!.valor} de 10
                </small>
              )}
              <span className="camino-bars">
                {courses.map((c) => {
                  const list = oasOf(c, t);
                  const n = list.filter((o) => o.covered).length;
                  const state = list.length === 0 ? "none" : n === 0 ? "gap" : n < list.length ? "part" : "full";
                  const label = list.length ? `${c}: ${n} de ${list.length} OA con material` : `${c}: sin OA de esta habilidad`;
                  return <i key={c} className={`is-${state}`} title={label} role="img" aria-label={label} />;
                })}
              </span>
            </button>
          ))}
        </div>
        <div className="camino-key">
          <span>Cada barra es el material de un curso, de {courses[0]} a {courses[courses.length - 1]}</span>
          <span><i className="is-full" /> Completo</span>
          <span><i className="is-part" /> Parcial</span>
          <span><i className="is-gap" /> Sin material</span>
        </div>
      </div>

      <div className="camino-body" ref={detailRef}>
        <h2>{thread.title}</h2>
        {indicators.length > 1 ? (
          <label className="camino-select">
            Tema del estándar
            <select value={indicator.code} onChange={(e) => setIndicatorCode(e.target.value)}>
              {indicators.map((i) => (
                <option key={i.code} value={i.code}>{i.tema}</option>
              ))}
            </select>
          </label>
        ) : (
          <p className="camino-topic">{indicator.tema}</p>
        )}
        <Levels indicator={indicator} milestone={milestone} />
        <Courses
          courses={courses}
          oasOf={(c) => oasOf(c, thread)}
          directCode={indicator.code}
          onOpen={onOpenOaInPlanner}
        />
      </div>
    </section>
  );
}

function Levels({ indicator, milestone }: { indicator: StandardIndicator; milestone: SimceMilestone }) {
  const levels: Array<[string, string, string | null]> = [
    ["Elemental", milestone.puntajes.elemental, indicator.elemental],
    ["Adecuado", milestone.puntajes.adecuado, indicator.adecuado],
    ["Sobre Adecuado", "Expectativa curricular", indicator.avanzado],
  ];
  return (
    <div className="camino-levels">
      {levels.map(([name, score, text]) => (
        <div key={name}>
          <h4>{name}</h4>
          <span>{score}</span>
          <p>{text || "El estándar no describe este tema en este nivel."}</p>
        </div>
      ))}
    </div>
  );
}

function Courses({
  courses,
  oasOf,
  directCode,
  onOpen,
}: {
  courses: string[];
  oasOf: (curso: string) => CourseOaItem[];
  directCode?: string;
  onOpen?: (oa: CourseOaItem) => void;
}) {
  return (
    <div className="camino-courses" style={{ "--cols": courses.length } as React.CSSProperties}>
      {courses.map((c) => {
        const list = oasOf(c);
        return (
          <div key={c}>
            <h4>{c}</h4>
            {list.length === 0 && <p className="camino-empty">Sin OA de esta habilidad</p>}
            {list.map((o) => {
              const files = `${o.mats} ${o.mats === 1 ? "archivo" : "archivos"}`;
              return (
                <div key={o.id} className={`camino-oa ${o.covered ? "" : "is-gap"}`}>
                  <b>{o.oa}</b>
                  {directCode && o.directIndicators.includes(directCode) && <span className="camino-direct">Directo al estándar</span>}
                  <p>{o.desc.split("•")[0].replace(/\s+/g, " ").trim().replace(/:$/, "")}</p>
                  {!o.covered ? (
                    <em>Sin material</em>
                  ) : onOpen ? (
                    <button type="button" onClick={() => onOpen(o)} title={`Abrir ${o.units[0] || "la unidad"} en el Banco`}>
                      {files}
                    </button>
                  ) : (
                    <em>{files}</em>
                  )}
                </div>
              );
            })}
          </div>
        );
      })}
    </div>
  );
}
