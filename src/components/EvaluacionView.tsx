import React, { useMemo, useState } from "react";
import { Download, ExternalLink, Maximize2, Printer } from "lucide-react";
import "./evaluacion.css";

export interface SimceHistPoint {
  anio: number;
  puntaje: number | null;
  nacional: number | null;
  insuficiente: number | null;
  elemental: number | null;
  adecuado: number | null;
  no_representativo?: boolean;
}

export interface SimceEje {
  eje: string;
  valor: number | null;
  historia: { anio: number; valor: number }[];
}

export interface SimceItem {
  curso: string;
  ciclo: string;
  asignatura: string;
  asignatura_dia: string;
  anio: number | null;
  puntaje: number | null;
  nacional: number | null;
  gse: number | null;
  dependencia: number | null;
  niveles: { insuficiente: number; elemental: number; adecuado: number } | null;
  historia: SimceHistPoint[];
  ejes: SimceEje[];
  vs_nacional: string;
  vs_gse: string;
  vs_anterior: string;
  nota: string;
}

export interface EstandarVinculo {
  codigo: string;
  doc: string;
  vinculo: string;
  eje: string;
  tema: string;
  elemental: string;
  adecuado: string;
}

export interface MaterialRef {
  nombre: string;
  tipo: string;
  unidad: string;
  url: string;
}

export interface DiaOaItem {
  oa: string;
  logro: number | null;
  preguntas: number;
  eje?: string;
  desc?: string;
  unidades?: string[];
  estandares?: EstandarVinculo[];
  materiales_n: number;
  materiales?: MaterialRef[];
  bloques_n: number;
}

export interface DiaPregunta {
  n: string;
  oa: string[];
  eje: string;
  indicador: string;
  logro: number | null;
  parcial: number | null;
  clave?: string;
}

export interface DiaInforme {
  id: string;
  ciclo: string;
  curso: string;
  letra: string;
  asignatura: string;
  periodo: string;
  anio: number | null;
  estudiantes: number | null;
  niveles: { I: number; II: number; III: number } | null;
  avanza: number | null;
  logro_promedio: number | null;
  ejes: { eje: string; logro: number | null }[];
  oa: DiaOaItem[];
  preguntas: DiaPregunta[];
}

export interface PrioridadOa {
  ciclo: string;
  curso: string;
  asignatura: string;
  oa: string;
  desc: string;
  eje: string;
  unidades: string[];
  logro: number | null;
  preguntas_max: number;
  secciones: { letra: string; logro: number | null; estudiantes: number | null }[];
  estandares: EstandarVinculo[];
  tiene_estandar: boolean;
  materiales_n: number;
  materiales: MaterialRef[];
  bloques_n: number;
  sin_recurso: boolean;
}

export interface MatrizNivel {
  ciclo: string;
  curso: string;
  asignatura: string;
  secciones_n: number;
  estudiantes_total: number;
  niveles_ponderados: { I: number; II: number; III: number } | null;
  avanza_ponderado: number | null;
  logro_promedio: number | null;
  oa_total: number;
  oa_criticos_50: number;
  oa_sin_recurso_50: number;
  simce: {
    anio: number | null;
    puntaje: number | null;
    nacional: number | null;
    adecuado: number | null;
    insuficiente: number | null;
    vs_nacional: string;
    vs_gse: string;
  } | null;
}

export interface EvaluacionDataset {
  meta: {
    generado: string;
    simce_fuente: string;
    simce_anio: number | null;
    dia_periodo: string;
    dia_anio: number | null;
    publico?: boolean;
    totales: {
      simce_pruebas: number;
      dia_informes: number;
      dia_preguntas: number;
      dia_cursos: number;
      dia_secciones: number;
      oa_unicos: number;
      oa_criticos_50: number;
      oa_criticos_sin_recurso: number;
      avanza_mediana: number | null;
      avanza_cursos_n: number;
    };
  };
  simce: SimceItem[];
  dia: DiaInforme[];
  prioridades: PrioridadOa[];
  matriz_niveles: MatrizNivel[];
}

interface EvaluacionViewProps {
  data: EvaluacionDataset;
  onOpenUnitInPlanner: (ciclo: string, curso: string, asig: string, unidad: string) => void;
  onOpenStandards?: (curso: string, asig: string, unidad: string) => void;
}

type EvalSubTab = "panorama" | "simce" | "dia" | "prioridades" | "mapa";

interface TipData {
  x: number;
  y: number;
  title: string;
  lines: string[];
}

const ORDEN_CURSOS = [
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
];
const ORDEN_CICLOS = ["1° Ciclo", "2° Ciclo", "Enseñanza Media"];
const ASIGS_MATRIZ = [
  "Lenguaje y Comunicación",
  "Lengua y Literatura",
  "Matemática",
  "Historia, Geografía y Ciencias Sociales",
  "Ciencias Naturales",
  "Inglés",
];
const ASIG_CORTA: Record<string, string> = {
  "Lenguaje y Comunicación": "Lenguaje",
  "Lengua y Literatura": "Lengua y Lit.",
  "Matemática": "Matemática",
  "Historia, Geografía y Ciencias Sociales": "Historia",
  "Ciencias Naturales": "Ciencias",
  "Inglés": "Inglés",
};
const HITO_CURSO: Record<string, string> = {
  "1° Ciclo": "4° Básico",
  "2° Ciclo": "8° Básico",
  "Enseñanza Media": "2° Medio",
};
const STORE_META = "mch_meta_adecuado_v1";

function isNum(x: unknown): x is number {
  return typeof x === "number" && Number.isFinite(x);
}
function fmtNum(x: number | null | undefined, dec = 1): string {
  return isNum(x) ? x.toLocaleString("es-CL", { maximumFractionDigits: dec }) : "—";
}
function fmtPct(x: number | null | undefined): string {
  return isNum(x) ? `${fmtNum(x, 1)}%` : "—";
}
function oaNum(c: string): number {
  const m = String(c).match(/\d+/);
  return m ? parseInt(m[0], 10) : 999;
}
function ordCurso(a: string, b: string): number {
  const ia = ORDEN_CURSOS.indexOf(a);
  const ib = ORDEN_CURSOS.indexOf(b);
  return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib) || a.localeCompare(b, "es");
}
function normTxt(s: string): string {
  return s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
}
function uniq(arr: string[]): string[] {
  return Array.from(new Set(arr.filter(Boolean)));
}
function sevClase(val: number | null): string {
  if (!isNum(val)) return "ok";
  return val < 40 ? "bad" : val < 60 ? "warn" : "ok";
}

function StackedBar({
  values,
  labels,
  small = false,
}: {
  values: [number, number, number];
  labels: [string, string, string];
  small?: boolean;
}) {
  return (
    <div
      className={`eval-apilada ${small ? "sm" : ""}`}
      role="img"
      aria-label={labels.map((l, i) => `${l} ${fmtPct(values[i])}`).join(", ")}
    >
      {values.map((v, i) =>
        v > 0 ? <i key={labels[i]} className={`l${i + 1}`} style={{ flexGrow: v }} /> : null,
      )}
    </div>
  );
}

function SigChip({ val }: { val: string }) {
  if (!val) return null;
  const cls = val === "más alto" ? "good" : val === "más bajo" ? "bad" : "";
  return <span className={`eval-chip ${cls}`}>{val}</span>;
}

export default function EvaluacionView({
  data,
  onOpenUnitInPlanner,
  onOpenStandards,
}: EvaluacionViewProps) {
  const { meta, simce, dia, prioridades, matriz_niveles: matriz } = data;
  const [subTab, setSubTab] = useState<EvalSubTab>("panorama");
  const [metaAdecuado, setMetaAdecuado] = useState<number>(() => {
    try {
      const saved = parseFloat(localStorage.getItem(STORE_META) || "30");
      if (Number.isFinite(saved) && saved >= 5 && saved <= 90) return saved;
    } catch {
      // ignore storage errors
    }
    return 30;
  });
  const [tip, setTip] = useState<TipData | null>(null);

  // SIMCE
  const [simceIdx, setSimceIdx] = useState(0);
  const [simceComparar, setSimceComparar] = useState(false);
  const [simceModo, setSimceModo] = useState<"puntaje" | "niveles">("puntaje");

  // DIA
  const [diaVista, setDiaVista] = useState<"tarjetas" | "detalle">("tarjetas");
  const [diaCiclo, setDiaCiclo] = useState("");
  const [diaCurso, setDiaCurso] = useState("");
  const [diaAsig, setDiaAsig] = useState("");
  const [diaLetra, setDiaLetra] = useState("");
  const [diaSelId, setDiaSelId] = useState(dia[0]?.id || "");
  const [diaOaOrden, setDiaOaOrden] = useState<"oa" | "logro">("oa");
  const [diaPregOa, setDiaPregOa] = useState("");
  const [diaPregEje, setDiaPregEje] = useState("");
  const [diaPregBajo, setDiaPregBajo] = useState(false);
  const [diaPregBusca, setDiaPregBusca] = useState("");
  const [openDiaDrawers, setOpenDiaDrawers] = useState<Record<string, "std" | "mat" | null>>({});

  // Prioridades
  const [priCiclo, setPriCiclo] = useState("");
  const [priCurso, setPriCurso] = useState("");
  const [priAsig, setPriAsig] = useState("");
  const [priUmbral, setPriUmbral] = useState("50");
  const [priRecurso, setPriRecurso] = useState("");
  const [priEstandar, setPriEstandar] = useState("");
  const [priBusca, setPriBusca] = useState("");
  const [priSelKey, setPriSelKey] = useState("");
  const [openPriDrawers, setOpenPriDrawers] = useState<Record<string, boolean>>({});

  const priMap = useMemo(() => {
    const m = new Map<string, PrioridadOa>();
    for (const p of prioridades) m.set(`${p.curso}|${p.asignatura}|${p.oa}`, p);
    return m;
  }, [prioridades]);

  const updateMeta = (raw: string) => {
    const v = Math.max(5, Math.min(90, parseInt(raw, 10) || 30));
    setMetaAdecuado(v);
    try {
      localStorage.setItem(STORE_META, String(v));
    } catch {
      // ignore
    }
  };

  const showTip = (e: React.MouseEvent, title: string, lines: string[]) => {
    const clean = lines.filter(Boolean);
    setTip({ x: e.clientX, y: e.clientY, title, lines: clean });
  };
  const moveTip = (e: React.MouseEvent) => {
    setTip((prev) => (prev ? { ...prev, x: e.clientX, y: e.clientY } : null));
  };
  const hideTip = () => setTip(null);

  const filteredPrioridades = useMemo(() => {
    const umb = priUmbral === "all" ? 101 : parseFloat(priUmbral);
    const q = normTxt(priBusca);
    return prioridades.filter((p) => {
      if (priCiclo && p.ciclo !== priCiclo) return false;
      if (priCurso && p.curso !== priCurso) return false;
      if (priAsig && p.asignatura !== priAsig) return false;
      if (umb < 101 && !(isNum(p.logro) && p.logro < umb)) return false;
      if (priRecurso === "sin" && !p.sin_recurso) return false;
      if (priRecurso === "con" && p.sin_recurso) return false;
      if (priEstandar === "si" && !p.tiene_estandar) return false;
      if (q) {
        const stdTxt = p.estandares.map((st) => `${st.codigo} ${st.tema}`).join(" ");
        if (!normTxt(`${p.oa} ${p.curso} ${p.asignatura} ${p.eje} ${p.desc} ${stdTxt}`).includes(q)) {
          return false;
        }
      }
      return true;
    });
  }, [prioridades, priCiclo, priCurso, priAsig, priUmbral, priRecurso, priEstandar, priBusca]);

  const exportCsv = () => {
    const rows =
      filteredPrioridades.length > 0
        ? filteredPrioridades
        : prioridades.filter((p) => isNum(p.logro) && p.logro < 50);
    const esc = (v: unknown) => {
      const s = String(v ?? "");
      return /[",;\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
    };
    const header = [
      "Ciclo",
      "Curso",
      "Asignatura",
      "OA",
      "Eje",
      "Logro DIA %",
      "Preguntas",
      "Secciones",
      "Estándares SIMCE",
      "Materiales Drive",
      "Bloques Locales",
      "Sin Recurso",
      "Descripción OA",
    ];
    const lines = [header.map(esc).join(";")];
    for (const p of rows) {
      const sec = p.secciones
        .map((s) => `${s.letra}:${isNum(s.logro) ? `${s.logro}%` : "-"}`)
        .join(" | ");
      const stds = p.estandares.map((e) => `${e.codigo} (${e.vinculo})`).join(" | ");
      lines.push(
        [
          p.ciclo,
          p.curso,
          p.asignatura,
          p.oa,
          p.eje,
          isNum(p.logro) ? p.logro : "",
          p.preguntas_max,
          sec,
          stds,
          p.materiales_n,
          p.bloques_n,
          p.sin_recurso ? "Sí" : "No",
          p.desc,
        ]
          .map(esc)
          .join(";"),
      );
    }
    const blob = new Blob([`\uFEFF${lines.join("\r\n")}`], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "prioridades-oa-dia-simce.csv";
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };

  const t = meta.totales;
  const adecList = simce
    .filter((s) => s.niveles && isNum(s.niveles.adecuado))
    .map((s) => s.niveles!.adecuado);
  const masAlto = simce.filter((s) => s.vs_nacional === "más alto").length;
  const similar = simce.filter((s) => s.vs_nacional === "similar").length;
  const masBajo = simce.filter((s) => s.vs_nacional === "más bajo").length;

  const renderSimceComparativoSvg = () => {
    const W = 600;
    const rowH = 44;
    const padT = 18;
    const padB = 30;
    const padL = 162;
    const padR = 76;
    const H = padT + simce.length * rowH + padB;
    const vals: number[] = [];
    for (const s of simce) {
      for (const v of [s.puntaje, s.nacional, s.gse, s.dependencia]) {
        if (isNum(v)) vals.push(v);
      }
    }
    const minV = vals.length ? Math.floor((Math.min(...vals) - 12) / 10) * 10 : 200;
    const maxV = vals.length ? Math.ceil((Math.max(...vals) + 12) / 10) * 10 : 305;
    const x = (v: number) => padL + ((v - minV) / (maxV - minV)) * (W - padL - padR);
    const ticks: number[] = [];
    for (let tk = minV; tk <= maxV; tk += 20) ticks.push(tk);

    return (
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="SIMCE frente a promedios oficiales">
        {ticks.map((tk) => (
          <g key={tk}>
            <line x1={x(tk)} y1={padT - 4} x2={x(tk)} y2={H - padB} stroke="#e5eaff" strokeWidth={1} />
            <text x={x(tk)} y={H - padB + 15} textAnchor="middle" fontSize={10.5} fill="#52608f">
              {tk}
            </text>
          </g>
        ))}
        {simce.map((s, i) => {
          const cy = padT + i * rowH + rowH / 2;
          const col =
            s.vs_nacional === "más bajo"
              ? "#c83232"
              : s.vs_nacional === "más alto"
                ? "#0d6542"
                : "#1f3fd6";
          return (
            <g key={`${s.curso}|${s.asignatura}`}>
              <text x={padL - 10} y={cy + 4} textAnchor="end" fontSize={11.5} fontWeight={650} fill="#0e1a4a">
                {`${s.curso} · ${s.asignatura}`}
              </text>
              <rect x={padL} y={cy - 10} width={W - padL - padR} height={20} rx={4} fill="#f3f5ff" />
              {isNum(s.puntaje) && (
                <>
                  <rect
                    x={padL}
                    y={cy - 9}
                    width={Math.max(4, x(s.puntaje) - padL)}
                    height={18}
                    rx={4}
                    fill={col}
                    fillOpacity={0.88}
                    onMouseEnter={(e) =>
                      showTip(e, `${s.curso} · ${s.asignatura}`, [
                        `Colegio: ${fmtNum(s.puntaje, 0)} pts (${s.vs_nacional || "—"} vs Nacional)`,
                        isNum(s.nacional) ? `Nacional: ${fmtNum(s.nacional, 0)} pts` : "",
                        isNum(s.gse) ? `Mismo GSE: ${fmtNum(s.gse, 0)} pts (${s.vs_gse || "—"})` : "",
                        isNum(s.dependencia) ? `Dependencia: ${fmtNum(s.dependencia, 0)} pts` : "",
                      ])
                    }
                    onMouseMove={moveTip}
                    onMouseLeave={hideTip}
                  />
                  <text x={W - padR + 8} y={cy + 4} fontSize={12} fontWeight={750} fill="#0e1a4a">
                    {`${fmtNum(s.puntaje, 0)} pts`}
                  </text>
                </>
              )}
              {isNum(s.dependencia) && (
                <line x1={x(s.dependencia)} y1={cy - 13} x2={x(s.dependencia)} y2={cy + 13} stroke="#64748b" strokeWidth={2.5} />
              )}
              {isNum(s.gse) && (
                <polygon
                  points={`${x(s.gse)},${cy - 6} ${x(s.gse) + 6},${cy} ${x(s.gse)},${cy + 6} ${x(s.gse) - 6},${cy}`}
                  fill="#d97706"
                  stroke="#fff"
                  strokeWidth={1}
                />
              )}
              {isNum(s.nacional) && (
                <circle cx={x(s.nacional)} cy={cy} r={5} fill="#0e1a4a" stroke="#fff" strokeWidth={1.5} />
              )}
            </g>
          );
        })}
      </svg>
    );
  };

  const renderSimceNivelesSvg = () => {
    const W = 600;
    const rowH = 44;
    const padT = 22;
    const padB = 30;
    const padL = 162;
    const padR = 88;
    const H = padT + simce.length * rowH + padB;
    const bw = W - padL - padR;
    const x = (p: number) => padL + (Math.max(0, Math.min(100, p)) / 100) * bw;

    return (
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Distribución de niveles SIMCE">
        {[0, 25, 50, 75, 100].map((tk) => (
          <text key={tk} x={x(tk)} y={H - padB + 15} textAnchor="middle" fontSize={10.5} fill="#52608f">
            {`${tk}%`}
          </text>
        ))}
        {simce.map((s, i) => {
          const cy = padT + i * rowH + rowH / 2;
          if (!s.niveles) {
            return (
              <g key={`${s.curso}|${s.asignatura}`}>
                <text x={padL - 10} y={cy + 4} textAnchor="end" fontSize={11.5} fontWeight={650} fill="#0e1a4a">
                  {`${s.curso} · ${s.asignatura}`}
                </text>
                <rect x={padL} y={cy - 10} width={bw} height={20} rx={4} fill="#f3f5ff" stroke="#d9e1ff" strokeDasharray="4 3" />
                <text x={padL + bw / 2} y={cy + 4} textAnchor="middle" fontSize={10.5} fill="#52608f">
                  Sin Estándares de Aprendizaje vigentes
                </text>
                <text x={W - padR + 8} y={cy + 4} fontSize={11} fill="#52608f">
                  N/A
                </text>
              </g>
            );
          }
          const parts: [string, number, string][] = [
            ["Adecuado", s.niveles.adecuado, "#0e1a4a"],
            ["Elemental", s.niveles.elemental, "#4262ea"],
            ["Insuficiente", s.niveles.insuficiente, "#d97706"],
          ];
          let curX = padL;
          const diff = s.niveles.adecuado - metaAdecuado;
          return (
            <g key={`${s.curso}|${s.asignatura}`}>
              <text x={padL - 10} y={cy + 4} textAnchor="end" fontSize={11.5} fontWeight={650} fill="#0e1a4a">
                {`${s.curso} · ${s.asignatura}`}
              </text>
              {parts.map(([name, val, fill]) => {
                const w = (val / 100) * bw;
                const sx = curX;
                curX += w;
                if (w <= 0) return null;
                return (
                  <g key={name}>
                    <rect
                      x={sx}
                      y={cy - 10}
                      width={w}
                      height={20}
                      fill={fill}
                      onMouseEnter={(e) =>
                        showTip(e, `${s.curso} · ${s.asignatura}`, [
                          `${name}: ${fmtPct(val)}`,
                          `Meta Adecuado: ${fmtPct(metaAdecuado)}`,
                        ])
                      }
                      onMouseMove={moveTip}
                      onMouseLeave={hideTip}
                    />
                    {w >= 34 && (
                      <text x={sx + w / 2} y={cy + 4} textAnchor="middle" fontSize={10.5} fontWeight={700} fill="#fff">
                        {fmtPct(val)}
                      </text>
                    )}
                  </g>
                );
              })}
              <text x={W - padR + 8} y={cy + 4} fontSize={11} fontWeight={700} fill={diff >= 0 ? "#0d6542" : "#a81c1c"}>
                {`${diff >= 0 ? "+" : ""}${fmtNum(diff, 1)} pp`}
              </text>
            </g>
          );
        })}
        <line x1={x(metaAdecuado)} y1={padT - 4} x2={x(metaAdecuado)} y2={H - padB} stroke="#b91c1c" strokeWidth={2} strokeDasharray="5 3" />
        <text x={x(metaAdecuado)} y={padT - 8} textAnchor="middle" fontSize={10.5} fontWeight={750} fill="#b91c1c">
          {`Meta ${metaAdecuado}%`}
        </text>
      </svg>
    );
  };

  const renderHistChart = (r: SimceItem) => {
    if (simceModo === "puntaje") {
      const hist = r.historia;
      const vals: number[] = [];
      for (const h of hist) {
        if (isNum(h.puntaje)) vals.push(h.puntaje);
        if (isNum(h.nacional)) vals.push(h.nacional);
      }
      if (!vals.length) return <p className="eval-vacio">Sin puntajes históricos disponibles.</p>;
      const W = 760;
      const H = 250;
      const padL = 52;
      const padR = 26;
      const padT = 22;
      const padB = 34;
      const minV = Math.floor((Math.min(...vals) - 10) / 10) * 10;
      const maxV = Math.ceil((Math.max(...vals) + 10) / 10) * 10;
      const x = (i: number) =>
        hist.length === 1 ? (padL + W - padR) / 2 : padL + (i / (hist.length - 1)) * (W - padL - padR);
      const y = (v: number) => padT + (1 - (v - minV) / (maxV - minV)) * (H - padT - padB);
      const ticks: number[] = [];
      for (let tk = minV; tk <= maxV; tk += 15) ticks.push(tk);

      const segs = (campo: "puntaje" | "nacional", color: string, dashed: boolean) => {
        const lines: React.ReactNode[] = [];
        let prev: { x: number; y: number; i: number } | null = null;
        hist.forEach((h, i) => {
          const val = h[campo];
          if (!isNum(val)) return;
          const cx = x(i);
          const cy = y(val);
          if (prev) {
            const gap = i - prev.i > 1;
            lines.push(
              <line
                key={`${campo}-${i}`}
                x1={prev.x}
                y1={prev.y}
                x2={cx}
                y2={cy}
                stroke={color}
                strokeWidth={dashed ? 2 : 2.8}
                strokeDasharray={gap ? "3 5" : dashed ? "6 4" : undefined}
              />,
            );
          }
          prev = { x: cx, y: cy, i };
        });
        return lines;
      };

      return (
        <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Evolución histórica puntaje SIMCE">
          {ticks.map((tk) => (
            <g key={tk}>
              <line x1={padL} y1={y(tk)} x2={W - padR} y2={y(tk)} stroke="#e8edff" strokeWidth={1} />
              <text x={padL - 8} y={y(tk) + 4} textAnchor="end" fontSize={10.5} fill="#52608f">
                {tk}
              </text>
            </g>
          ))}
          {segs("nacional", "#64748b", true)}
          {segs("puntaje", "#1f3fd6", false)}
          {hist.map((h, i) => {
            const cx = x(i);
            return (
              <g key={h.anio}>
                <text x={cx} y={H - padB + 16} textAnchor="middle" fontSize={11} fill="#34426f" fontWeight={600}>
                  {h.anio}
                </text>
                {isNum(h.nacional) && <circle cx={cx} cy={y(h.nacional)} r={3.5} fill="#64748b" />}
                {isNum(h.puntaje) ? (
                  <>
                    <circle
                      cx={cx}
                      cy={y(h.puntaje)}
                      r={6}
                      fill={h.no_representativo ? "#fff" : "#1f3fd6"}
                      stroke="#1f3fd6"
                      strokeWidth={2.5}
                      onMouseEnter={(e) =>
                        showTip(e, `SIMCE ${h.anio} · Colegio`, [
                          `Puntaje: ${fmtNum(h.puntaje, 0)} pts`,
                          isNum(h.nacional) ? `Nacional: ${fmtNum(h.nacional, 0)} pts` : "",
                          isNum(h.adecuado) ? `Nivel Adecuado: ${fmtPct(h.adecuado)}` : "",
                          h.no_representativo ? "Resultado no representativo (baja cobertura)." : "",
                        ])
                      }
                      onMouseMove={moveTip}
                      onMouseLeave={hideTip}
                    />
                    <text x={cx} y={y(h.puntaje) - 11} textAnchor="middle" fontSize={11} fontWeight={750} fill="#0e1a4a">
                      {fmtNum(h.puntaje, 0)}
                    </text>
                  </>
                ) : (
                  <text x={cx} y={padT + 14} textAnchor="middle" fontSize={10} fill="#64748b">
                    s/p
                  </text>
                )}
              </g>
            );
          })}
        </svg>
      );
    }

    const hist = r.historia.filter((h) => isNum(h.adecuado) || isNum(h.elemental) || isNum(h.insuficiente));
    if (!hist.length) return <p className="eval-vacio">Esta prueba no informa distribución histórica por niveles.</p>;
    const W = 760;
    const H = 250;
    const padL = 46;
    const padR = 24;
    const padT = 20;
    const padB = 34;
    const bw = Math.min(62, ((W - padL - padR) / hist.length) * 0.62);
    const x = (i: number) => padL + ((i + 0.5) / hist.length) * (W - padL - padR);
    const y = (p: number) => padT + (1 - p / 100) * (H - padT - padB);
    return (
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Evolución histórica niveles SIMCE">
        {[0, 25, 50, 75, 100].map((tk) => (
          <g key={tk}>
            <line x1={padL} y1={y(tk)} x2={W - padR} y2={y(tk)} stroke="#e8edff" strokeWidth={1} />
            <text x={padL - 8} y={y(tk) + 4} textAnchor="end" fontSize={10.5} fill="#52608f">
              {`${tk}%`}
            </text>
          </g>
        ))}
        {hist.map((h, i) => {
          const cx = x(i);
          let yBot = y(0);
          const segs: [string, number, string][] = [
            ["Adecuado", h.adecuado || 0, "#0e1a4a"],
            ["Elemental", h.elemental || 0, "#4262ea"],
            ["Insuficiente", h.insuficiente || 0, "#d97706"],
          ];
          return (
            <g key={h.anio}>
              {segs.map(([lbl, val, fill]) => {
                if (val <= 0) return null;
                const sh = (val / 100) * (H - padT - padB);
                const sy = yBot - sh;
                yBot = sy;
                return (
                  <g key={lbl}>
                    <rect
                      x={cx - bw / 2}
                      y={sy}
                      width={bw}
                      height={sh}
                      fill={fill}
                      onMouseEnter={(e) =>
                        showTip(e, `SIMCE ${h.anio}`, [
                          `${lbl}: ${fmtPct(val)}`,
                          h.no_representativo ? "Resultado no representativo." : "",
                        ])
                      }
                      onMouseMove={moveTip}
                      onMouseLeave={hideTip}
                    />
                    {sh >= 18 && (
                      <text x={cx} y={sy + sh / 2 + 4} textAnchor="middle" fontSize={10.5} fontWeight={700} fill="#fff">
                        {fmtPct(val)}
                      </text>
                    )}
                  </g>
                );
              })}
              <text x={cx} y={H - padB + 16} textAnchor="middle" fontSize={11} fontWeight={600} fill="#34426f">
                {`${h.anio}${h.no_representativo ? "*" : ""}`}
              </text>
            </g>
          );
        })}
        <line x1={padL} y1={y(metaAdecuado)} x2={W - padR} y2={y(metaAdecuado)} stroke="#b91c1c" strokeWidth={2} strokeDasharray="5 3" />
        <text x={W - padR} y={y(metaAdecuado) - 5} textAnchor="end" fontSize={10.5} fontWeight={700} fill="#b91c1c">
          {`Meta ${metaAdecuado}%`}
        </text>
      </svg>
    );
  };

  const renderPanorama = () => (
    <>
      <div className="eval-kpis">
        <div className="eval-kpi">
          <span className="eval-kpi-k">{`SIMCE ${meta.simce_anio || ""} · % Adecuado`}</span>
          <span className="eval-kpi-v">
            {adecList.length ? `${fmtNum(Math.min(...adecList))}% – ${fmtNum(Math.max(...adecList))}%` : "—"}
          </span>
          <span className="eval-kpi-d">{`Vs Nacional: ${masAlto} más alto · ${similar} similar · ${masBajo} más bajo`}</span>
        </div>
        <div className="eval-kpi">
          <span className="eval-kpi-k">{`Cobertura DIA ${meta.dia_anio || ""}`}</span>
          <span className="eval-kpi-v">{`${t.dia_informes} informes`}</span>
          <span className="eval-kpi-d">{`${t.dia_secciones} secciones · ${t.dia_cursos} cursos · ${t.dia_preguntas.toLocaleString("es-CL")} ítems`}</span>
        </div>
        <div className="eval-kpi alerta">
          <span className="eval-kpi-k">Focos críticos (OA &lt; 50%)</span>
          <span className="eval-kpi-v">{`${t.oa_criticos_50} de ${t.oa_unicos} OA`}</span>
          <span className="eval-kpi-d">{`${t.oa_criticos_sin_recurso} sin material ni bloques en el banco`}</span>
        </div>
        <div className="eval-kpi">
          <span className="eval-kpi-k">Movilidad Diagnóstico → Cierre</span>
          <span className="eval-kpi-v">{fmtPct(t.avanza_mediana)}</span>
          <span className="eval-kpi-d">{`Mediana % que avanza de nivel (${t.avanza_cursos_n} informes)`}</span>
        </div>
      </div>

      <div className="eval-meta-bar">
        <strong>Meta % en nivel Adecuado:</strong>
        <input
          type="range"
          min={5}
          max={90}
          step={1}
          value={metaAdecuado}
          aria-label="Meta institucional porcentaje Adecuado"
          onChange={(e) => updateMeta(e.target.value)}
        />
        <input
          type="number"
          min={5}
          max={90}
          step={1}
          value={metaAdecuado}
          aria-label="Meta porcentaje Adecuado"
          onChange={(e) => updateMeta(e.target.value)}
        />
        <span className="eval-nota" style={{ margin: 0 }}>
          % (referencia editable; traza la línea punteada en los gráficos de niveles SIMCE).
        </span>
      </div>

      <div className="eval-grid-2">
        <section className="eval-card" style={{ margin: 0 }}>
          <div className="eval-card-head">
            <div>
              <h2>{`SIMCE ${meta.simce_anio || ""} vs Nacional, GSE y Dependencia`}</h2>
              <p className="eval-nota">Barras: puntaje del colegio. Marcadores: promedios oficiales.</p>
            </div>
          </div>
          <div className="eval-chart-wrap">{renderSimceComparativoSvg()}</div>
          <ul className="eval-leyenda">
            <li><i className="eval-sw" style={{ background: "#1f3fd6" }} />Colegio</li>
            <li><i className="eval-sw" style={{ background: "#0e1a4a", borderRadius: 99 }} />Nacional</li>
            <li><i className="eval-sw" style={{ background: "#d97706", transform: "rotate(45deg)", width: 9, height: 9 }} />Mismo GSE</li>
            <li><i className="eval-sw" style={{ background: "#64748b", width: 4, height: 12 }} />Dependencia</li>
          </ul>
        </section>

        <section className="eval-card" style={{ margin: 0 }}>
          <div className="eval-card-head">
            <div>
              <h2>{`Distribución de Niveles SIMCE ${meta.simce_anio || ""}`}</h2>
              <p className="eval-nota">Insuficiente, Elemental y Adecuado frente a la meta fijada.</p>
            </div>
          </div>
          <div className="eval-chart-wrap">{renderSimceNivelesSvg()}</div>
          <ul className="eval-leyenda">
            <li><i className="eval-sw l3" />Adecuado</li>
            <li><i className="eval-sw l2" />Elemental</li>
            <li><i className="eval-sw l1" />Insuficiente</li>
            <li><i className="eval-sw meta" />Meta % Adecuado</li>
          </ul>
        </section>
      </div>

      <div className="eval-metodo">
        <strong>Nota metodológica DIA:</strong> Cada curso se analiza de forma independiente; el DIA es formativo y no compara paralelos ni arma rankings.
      </div>

      <section className="eval-card">
        <div className="eval-card-head">
          <h2>Mapa por Ciclo: Hito SIMCE y Estado DIA</h2>
        </div>
        <div className="eval-grid-3">
          {ORDEN_CICLOS.map((ciclo) => {
            const sims = simce.filter((s) => s.ciclo === ciclo);
            const filas = matriz.filter((m) => m.ciclo === ciclo);
            return (
              <div key={ciclo} className="eval-ciclo-box">
                <div>
                  <h3 style={{ margin: 0, fontSize: 15 }}>{ciclo}</h3>
                  <p className="eval-nota">{`Hito SIMCE: ${HITO_CURSO[ciclo]}`}</p>
                </div>
                {sims.length > 0 && (
                  <div className="eval-ciclo-hito">
                    <div className="eval-ciclo-hito-tit">{`SIMCE ${meta.simce_anio || ""} · ${HITO_CURSO[ciclo]}`}</div>
                    {sims.map((s) => (
                      <div key={s.asignatura} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 6, fontSize: 12.5, padding: "2px 0" }}>
                        <span>
                          <strong>{`${s.asignatura}: `}</strong>
                          <span className="tabular">{`${fmtNum(s.puntaje, 0)} pts`}</span>
                          {s.niveles ? ` · Ad. ${fmtPct(s.niveles.adecuado)}` : " · sin niveles"}
                        </span>
                        <SigChip val={s.vs_nacional} />
                      </div>
                    ))}
                  </div>
                )}
                <div className="eval-nota" style={{ fontWeight: 650 }}>{`DIA Cierre ${meta.dia_anio || ""} (clic para abrir curso)`}</div>
                <ul className="eval-ciclo-list">
                  {filas.map((m) => (
                    <li key={`${m.curso}|${m.asignatura}`}>
                      <button
                        type="button"
                        className="eval-ciclo-row"
                        onClick={() => {
                          setDiaCiclo(m.ciclo);
                          setDiaCurso(m.curso);
                          setDiaAsig(m.asignatura);
                          setDiaLetra("");
                          setDiaVista("tarjetas");
                          setSubTab("dia");
                        }}
                      >
                        <span style={{ fontSize: 12.5, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                          {`${m.curso} · ${ASIG_CORTA[m.asignatura] || m.asignatura}`}
                        </span>
                        <span style={{ fontSize: 11.5, color: "var(--ink-500)" }}>{`${m.oa_criticos_50} OA <50%`}</span>
                        <span className={`eval-chip tabular ${sevClase(m.logro_promedio)}`}>
                          {fmtPct(m.logro_promedio)}
                        </span>
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            );
          })}
        </div>
      </section>
    </>
  );

  const renderSimce = () => {
    if (!simce.length) return <p className="eval-vacio">No hay resultados SIMCE cargados.</p>;
    const r = simce[Math.min(simceIdx, simce.length - 1)];
    const delta = (ref: number | null) => {
      if (!isNum(r.puntaje) || !isNum(ref)) return "";
      const d = Math.round(r.puntaje - ref);
      return d === 0 ? "Igual al referente" : `${d > 0 ? "+" : ""}${d} pts colegio vs referente`;
    };
    const matchingDia = dia.filter((d) => d.curso === r.curso && d.asignatura === r.asignatura_dia);

    return (
      <>
        <div className="eval-pills">
          {simce.map((s, i) => (
            <button
              key={`${s.curso}|${s.asignatura}`}
              type="button"
              className={`eval-pill ${!simceComparar && simceIdx === i ? "active" : ""}`}
              onClick={() => {
                setSimceComparar(false);
                setSimceIdx(i);
              }}
            >
              {`${s.curso} ${s.asignatura}`}
              <small>{s.niveles ? fmtPct(s.niveles.adecuado) : `${fmtNum(s.puntaje, 0)}p`}</small>
            </button>
          ))}
          <button
            type="button"
            className={`eval-pill ${simceComparar ? "active" : ""}`}
            onClick={() => setSimceComparar((v) => !v)}
          >
            {`Comparar las ${simce.length}`}
          </button>
        </div>

        {simceComparar ? (
          <div className="eval-grid-cards">
            {simce.map((s, i) => (
              <article key={`${s.curso}|${s.asignatura}`} className="eval-card" style={{ margin: 0 }}>
                <div className="eval-card-head" style={{ marginBottom: 8 }}>
                  <div>
                    <h3>{`${s.curso} · ${s.asignatura}`}</h3>
                    <p className="eval-nota">{`SIMCE ${s.anio || ""}`}</p>
                  </div>
                  <SigChip val={s.vs_nacional} />
                </div>
                <div style={{ display: "flex", alignItems: "baseline", gap: 10, marginBottom: 8 }}>
                  <strong style={{ fontSize: 24, color: "var(--navy-950)" }} className="tabular">
                    {`${fmtNum(s.puntaje, 0)} pts`}
                  </strong>
                  <span className="eval-nota">{`Nac. ${fmtNum(s.nacional, 0)} · GSE ${fmtNum(s.gse, 0)}`}</span>
                </div>
                {s.niveles ? (
                  <>
                    <StackedBar
                      values={[s.niveles.insuficiente, s.niveles.elemental, s.niveles.adecuado]}
                      labels={["Insuficiente", "Elemental", "Adecuado"]}
                    />
                    <ul className="eval-leyenda">
                      <li><i className="eval-sw l1" />{`Insuf.: ${fmtPct(s.niveles.insuficiente)}`}</li>
                      <li><i className="eval-sw l2" />{`Elem.: ${fmtPct(s.niveles.elemental)}`}</li>
                      <li><i className="eval-sw l3" />{`Adec.: ${fmtPct(s.niveles.adecuado)}`}</li>
                    </ul>
                  </>
                ) : (
                  <p className="eval-nota">{s.nota || "Sin estándares vigentes."}</p>
                )}
                <button
                  type="button"
                  className="btn eval-btn-sm"
                  style={{ marginTop: 10 }}
                  onClick={() => {
                    setSimceComparar(false);
                    setSimceIdx(i);
                  }}
                >
                  Ver trayectoria y ejes
                </button>
              </article>
            ))}
          </div>
        ) : (
          <>
            <section className="eval-card">
              <div className="eval-card-head">
                <div>
                  <h2>{`${r.curso} · ${r.asignatura} (SIMCE ${r.anio || ""})`}</h2>
                  <p className="eval-nota">{r.nota || (r.vs_anterior ? `Vs medición anterior: ${r.vs_anterior}` : "")}</p>
                </div>
                <div className="segmented" role="group" aria-label="Modo de gráfico">
                  <button
                    type="button"
                    className={`segmented-btn ${simceModo === "puntaje" ? "active" : ""}`}
                    onClick={() => setSimceModo("puntaje")}
                  >
                    {`Puntaje 2016–${r.anio || ""}`}
                  </button>
                  <button
                    type="button"
                    className={`segmented-btn ${simceModo === "niveles" ? "active" : ""}`}
                    onClick={() => setSimceModo("niveles")}
                  >
                    Niveles %
                  </button>
                </div>
              </div>
              <div className="eval-score-strip">
                <div className="eval-score-tile main">
                  <div className="k">Puntaje Colegio</div>
                  <div className="v">{fmtNum(r.puntaje, 0)}</div>
                  <div className="d">{`Anterior: ${r.vs_anterior || "—"}`}</div>
                </div>
                <div className="eval-score-tile">
                  <div className="k">Promedio Nacional</div>
                  <div className="v">{fmtNum(r.nacional, 0)}</div>
                  <div className="d">{`${delta(r.nacional)}${r.vs_nacional ? ` · ${r.vs_nacional}` : ""}`}</div>
                </div>
                <div className="eval-score-tile">
                  <div className="k">Mismo GSE</div>
                  <div className="v">{fmtNum(r.gse, 0)}</div>
                  <div className="d">{`${delta(r.gse)}${r.vs_gse ? ` · ${r.vs_gse}` : ""}`}</div>
                </div>
                <div className="eval-score-tile">
                  <div className="k">Misma Dependencia</div>
                  <div className="v">{fmtNum(r.dependencia, 0)}</div>
                  <div className="d">{delta(r.dependencia)}</div>
                </div>
              </div>
              <div className="eval-chart-wrap">{renderHistChart(r)}</div>
              <ul className="eval-leyenda">
                {simceModo === "puntaje" ? (
                  <>
                    <li><i className="eval-sw" style={{ background: "#1f3fd6" }} />Colegio</li>
                    <li><i className="eval-sw nac" />Nacional</li>
                    <li><i className="eval-sw" style={{ background: "#fff", border: "2px solid #1f3fd6", borderRadius: 99 }} />Año no representativo</li>
                    <li><i className="eval-sw" style={{ width: 14, height: 0, borderTop: "2px dotted #94a3b8", borderRadius: 0 }} />Sin puntaje informado</li>
                  </>
                ) : (
                  <>
                    <li><i className="eval-sw l3" />Adecuado</li>
                    <li><i className="eval-sw l2" />Elemental</li>
                    <li><i className="eval-sw l1" />Insuficiente</li>
                    <li><i className="eval-sw meta" />{`Meta ${metaAdecuado}%`}</li>
                  </>
                )}
              </ul>
            </section>

            <section className="eval-card">
              <div className="eval-card-head">
                <div>
                  <h2>Ejes del informe SIMCE (escala 0 a 10)</h2>
                  <p className="eval-nota">Se resaltan en ámbar los ejes con puntaje 4/10 o inferior.</p>
                </div>
              </div>
              <div className="eval-ejes-grid">
                {r.ejes.map((ej) => {
                  const bajo = isNum(ej.valor) && ej.valor <= 4;
                  return (
                    <div key={ej.eje} className={`eval-eje-card ${bajo ? "bajo" : ""}`}>
                      <div className="eval-eje-nom">{ej.eje}</div>
                      <div style={{ display: "flex", alignItems: "baseline", justifyContent: "space-between" }}>
                        <span className="eval-eje-val" style={{ color: bajo ? "#a05a00" : "var(--navy-900)" }}>
                          {isNum(ej.valor) ? `${fmtNum(ej.valor, 0)} / 10` : "—"}
                        </span>
                        {bajo && <span className="eval-chip warn">Foco</span>}
                      </div>
                      {ej.historia.length > 0 && (
                        <div className="eval-mini-bars">
                          {ej.historia.map((h) => (
                            <div key={h.anio} className="eval-mini-col">
                              <i className={h.valor <= 4 ? "bajo" : ""} style={{ height: `${Math.max(4, (h.valor / 10) * 30)}px` }} />
                              <span>{String(h.anio).slice(2)}</span>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </section>

            <section className="eval-card">
              <div className="eval-card-head">
                <div>
                  <h2>{`Puente con DIA Cierre ${meta.dia_anio || ""} (${r.curso} · ${r.asignatura_dia})`}</h2>
                  <p className="eval-nota">Cada sección se lee por separado para identificar OA concretos sin comparar paralelos.</p>
                </div>
              </div>
              {matchingDia.length > 0 ? (
                <div className="eval-grid-cards">
                  {matchingDia.map((d) => {
                    const deb = d.oa
                      .filter((o) => isNum(o.logro))
                      .slice()
                      .sort((a, b) => (a.logro ?? 999) - (b.logro ?? 999))
                      .slice(0, 4);
                    return (
                      <div key={d.id} className="eval-dia-card">
                        <div className="eval-dia-head">
                          <div>
                            <h3>{`${d.curso} ${d.letra}`}</h3>
                            <div className="eval-nota">
                              {`${d.asignatura}${isNum(d.estudiantes) ? ` · ${d.estudiantes} est.` : ""}`}
                            </div>
                          </div>
                          {isNum(d.avanza) && <span className="eval-chip ok">{`Avanza ${fmtPct(d.avanza)}`}</span>}
                        </div>
                        {d.niveles ? (
                          <StackedBar values={[d.niveles.I, d.niveles.II, d.niveles.III]} labels={["Nivel I", "Nivel II", "Nivel III"]} />
                        ) : (
                          <p className="eval-nota">Sin niveles informados.</p>
                        )}
                        <div className="eval-oa-mini">
                          {deb.map((o) => (
                            <span key={o.oa} className={`eval-chip tabular ${sevClase(o.logro)}`}>
                              {`${o.oa} ${fmtNum(o.logro, 0)}%`}
                            </span>
                          ))}
                        </div>
                        <div className="eval-dia-foot">
                          <span className="eval-nota">{`Logro medio: ${fmtPct(d.logro_promedio)}`}</span>
                          <button
                            type="button"
                            className="btn btn-primary eval-btn-sm"
                            onClick={() => {
                              setDiaSelId(d.id);
                              setDiaVista("detalle");
                              setDiaPregOa("");
                              setDiaPregEje("");
                              setDiaPregBajo(false);
                              setDiaPregBusca("");
                              setOpenDiaDrawers({});
                              setSubTab("dia");
                            }}
                          >
                            Explorar OA e indicadores
                          </button>
                        </div>
                      </div>
                    );
                  })}
                </div>
              ) : (
                <p className="eval-vacio">No hay informes DIA de este curso y asignatura.</p>
              )}
            </section>
          </>
        )}
      </>
    );
  };

  const renderDia = () => {
    const cursosOpts = uniq(dia.filter((d) => !diaCiclo || d.ciclo === diaCiclo).map((d) => d.curso)).sort(ordCurso);
    const asigsOpts = uniq(
      dia.filter((d) => (!diaCiclo || d.ciclo === diaCiclo) && (!diaCurso || d.curso === diaCurso)).map((d) => d.asignatura),
    );
    const letrasOpts = uniq(
      dia.filter((d) => (!diaCurso || d.curso === diaCurso) && (!diaAsig || d.asignatura === diaAsig)).map((d) => d.letra),
    ).sort();

    if (diaVista === "detalle") {
      const d = dia.find((x) => x.id === diaSelId) || dia[0];
      if (!d) return <p className="eval-vacio">Sin informes DIA.</p>;
      const oas = d.oa.slice().sort((a, b) =>
        diaOaOrden === "logro"
          ? (a.logro ?? 999) - (b.logro ?? 999) || oaNum(a.oa) - oaNum(b.oa)
          : oaNum(a.oa) - oaNum(b.oa),
      );
      const pOaOpts = uniq(d.preguntas.flatMap((p) => p.oa)).sort((a, b) => oaNum(a) - oaNum(b));
      const pEjeOpts = uniq(d.preguntas.map((p) => p.eje));
      const q = normTxt(diaPregBusca);
      const pregs = d.preguntas.filter(
        (p) =>
          (!diaPregOa || p.oa.includes(diaPregOa)) &&
          (!diaPregEje || p.eje === diaPregEje) &&
          (!diaPregBajo || (isNum(p.logro) && p.logro < 50)) &&
          (!q || normTxt(`${p.indicador} ${p.eje} ${p.oa.join(" ")}`).includes(q)),
      );
      const tieneClave = d.preguntas.some((p) => Boolean(p.clave));

      return (
        <>
          <div className="eval-metodo">
            <strong>Uso formativo del DIA:</strong> Cada curso se analiza de forma independiente; el DIA es formativo y no compara paralelos ni arma rankings.
          </div>
          <div className="eval-filtros">
            <label className="eval-campo">
              Seleccionar informe DIA
              <select
                value={d.id}
                onChange={(e) => {
                  setDiaSelId(e.target.value);
                  setDiaPregOa("");
                  setDiaPregEje("");
                  setDiaPregBajo(false);
                  setDiaPregBusca("");
                  setOpenDiaDrawers({});
                }}
              >
                {dia.map((x) => (
                  <option key={x.id} value={x.id}>{`${x.curso} ${x.letra} · ${x.asignatura}`}</option>
                ))}
              </select>
            </label>
            <label className="eval-campo">
              Ordenar OA
              <select value={diaOaOrden} onChange={(e) => setDiaOaOrden(e.target.value as "oa" | "logro")}>
                <option value="oa">Por número de OA</option>
                <option value="logro">Menor logro en este curso</option>
              </select>
            </label>
            <div>
              <button type="button" className="btn" onClick={() => setDiaVista("tarjetas")}>
                ← Volver a tarjetas
              </button>
            </div>
          </div>

          <section className="eval-card">
            <div className="eval-card-head">
              <div>
                <h2>{`${d.curso} ${d.letra} · ${d.asignatura}`}</h2>
                <p className="eval-nota">
                  {`${isNum(d.estudiantes) ? `${d.estudiantes} estudiantes · ` : ""}${d.preguntas.length} ítems · Logro medio ${fmtPct(d.logro_promedio)}`}
                </p>
              </div>
              {isNum(d.avanza) && <span className="eval-chip ok">{`Avanza desde diagnóstico: ${fmtPct(d.avanza)}`}</span>}
            </div>
            {d.niveles ? (
              <>
                <StackedBar values={[d.niveles.I, d.niveles.II, d.niveles.III]} labels={["Nivel I", "Nivel II", "Nivel III"]} />
                <ul className="eval-leyenda">
                  <li><i className="eval-sw l1" />{`Nivel I: ${fmtPct(d.niveles.I)}`}</li>
                  <li><i className="eval-sw l2" />{`Nivel II: ${fmtPct(d.niveles.II)}`}</li>
                  <li><i className="eval-sw l3" />{`Nivel III: ${fmtPct(d.niveles.III)}`}</li>
                </ul>
              </>
            ) : (
              <p className="eval-nota">Este informe no entrega distribución por niveles de logro.</p>
            )}
            {d.ejes.length > 0 && (
              <ul className="eval-barras" style={{ marginTop: 12 }}>
                {d.ejes.map((ej) => (
                  <li key={ej.eje}>
                    <span className="nom">{ej.eje}</span>
                    <div className="eval-medida">
                      <i className={sevClase(ej.logro)} style={{ width: `${isNum(ej.logro) ? ej.logro : 0}%` }} />
                    </div>
                    <span className="pct">{fmtPct(ej.logro)}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="eval-card">
            <div className="eval-card-head">
              <h2>{`Objetivos de Aprendizaje evaluados (${oas.length})`}</h2>
            </div>
            <div className="eval-table-wrap">
              <table className="eval-table">
                <thead>
                  <tr>
                    <th>OA</th>
                    <th>Descripción MINEDUC</th>
                    <th className="n">Preg.</th>
                    <th>Logro %</th>
                    <th>Estándar SIMCE</th>
                    <th>Recursos / Banco</th>
                  </tr>
                </thead>
                <tbody>
                  {oas.map((o) => {
                    const ref = priMap.get(`${d.curso}|${d.asignatura}|${o.oa}`);
                    const desc = o.desc || ref?.desc || "";
                    const eje = o.eje || ref?.eje || "";
                    const unidades = o.unidades || ref?.unidades || [];
                    const estandares = o.estandares || ref?.estandares || [];
                    const materiales = o.materiales || ref?.materiales || [];
                    const dKey = o.oa;
                    const mode = openDiaDrawers[dKey] || null;
                    const toggle = (target: "std" | "mat") =>
                      setOpenDiaDrawers((prev) => ({ ...prev, [dKey]: prev[dKey] === target ? null : target }));
                    const firstUnit = unidades[0] || "Todas";

                    return (
                      <React.Fragment key={o.oa}>
                        <tr>
                          <td>
                            <strong>{o.oa}</strong>
                            {unidades.length > 0 && <div className="eval-nota">{unidades.join(", ")}</div>}
                          </td>
                          <td>
                            <div>{desc || "—"}</div>
                            {eje && <div className="eval-nota">{`Eje: ${eje}`}</div>}
                          </td>
                          <td className="n">{o.preguntas}</td>
                          <td style={{ minWidth: 140 }}>
                            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                              <div className="eval-medida" style={{ flex: 1 }}>
                                <i className={sevClase(o.logro)} style={{ width: `${isNum(o.logro) ? o.logro : 0}%` }} />
                              </div>
                              <strong className="tabular">{fmtPct(o.logro)}</strong>
                            </div>
                          </td>
                          <td>
                            {estandares.length > 0 ? (
                              <div style={{ display: "flex", flexWrap: "wrap", gap: 4 }}>
                                <button type="button" className="btn eval-btn-sm" onClick={() => toggle("std")}>
                                  {`${estandares.length} estándar${estandares.length > 1 ? "es" : ""}`}
                                </button>
                                {onOpenStandards && (
                                  <button
                                    type="button"
                                    className="btn eval-btn-sm"
                                    onClick={() => onOpenStandards(d.curso, d.asignatura, firstUnit)}
                                  >
                                    Ver estándar
                                  </button>
                                )}
                              </div>
                            ) : (
                              <span className="eval-nota">—</span>
                            )}
                          </td>
                          <td>
                            <div style={{ display: "flex", flexWrap: "wrap", gap: 4, alignItems: "center" }}>
                              {o.materiales_n || o.bloques_n ? (
                                <button type="button" className="btn eval-btn-sm" onClick={() => toggle("mat")}>
                                  {`${o.materiales_n} arch. · ${o.bloques_n} blq.`}
                                </button>
                              ) : (
                                <span className="eval-chip bad">Sin material</span>
                              )}
                              <button
                                type="button"
                                className="btn eval-btn-sm"
                                onClick={() => onOpenUnitInPlanner(d.ciclo, d.curso, d.asignatura, firstUnit)}
                              >
                                Abrir en Banco
                              </button>
                            </div>
                          </td>
                        </tr>
                        {mode && (
                          <tr className="eval-drawer">
                            <td colSpan={6}>
                              {mode === "std" && (
                                <div>
                                  <strong>{`Estándares SIMCE vinculados a ${o.oa}`}</strong>
                                  {estandares.map((st) => (
                                    <div key={st.codigo} className="eval-std-detail">
                                      <div>
                                        <span className="eval-chip ok">{st.codigo}</span>{" "}
                                        <span className="eval-chip">{st.vinculo}</span>{" "}
                                        <strong>{st.tema}</strong>
                                      </div>
                                      {st.elemental && <p><strong>Elemental:</strong> {st.elemental}</p>}
                                      {st.adecuado && <p><strong>Adecuado:</strong> {st.adecuado}</p>}
                                    </div>
                                  ))}
                                </div>
                              )}
                              {mode === "mat" && (
                                <div>
                                  <strong>{`Materiales en Drive (${o.materiales_n}) · Bloques locales (${o.bloques_n})`}</strong>
                                  {materiales.length > 0 ? (
                                    <ul className="eval-mat-list">
                                      {materiales.map((m) => (
                                        <li key={`${m.nombre}|${m.unidad}`}>
                                          {m.url ? (
                                            <a href={m.url} target="_blank" rel="noopener noreferrer">
                                              {m.nombre} <ExternalLink size={11} />
                                            </a>
                                          ) : (
                                            <strong>{m.nombre}</strong>
                                          )}
                                          <div className="eval-nota">{[m.tipo, m.unidad].filter(Boolean).join(" · ")}</div>
                                        </li>
                                      ))}
                                    </ul>
                                  ) : (
                                    <p className="eval-nota">Sin archivos etiquetados con este OA en Drive.</p>
                                  )}
                                </div>
                              )}
                            </td>
                          </tr>
                        )}
                      </React.Fragment>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>

          <section className="eval-card">
            <div className="eval-card-head">
              <h2>{tieneClave ? "Pregunta por pregunta" : "Indicadores por pregunta"}</h2>
            </div>
            <div className="eval-filtros">
              <label className="eval-campo">
                OA
                <select value={diaPregOa} onChange={(e) => setDiaPregOa(e.target.value)}>
                  <option value="">Todos</option>
                  {pOaOpts.map((x) => <option key={x} value={x}>{x}</option>)}
                </select>
              </label>
              <label className="eval-campo">
                Eje
                <select value={diaPregEje} onChange={(e) => setDiaPregEje(e.target.value)}>
                  <option value="">Todos</option>
                  {pEjeOpts.map((x) => <option key={x} value={x}>{x}</option>)}
                </select>
              </label>
              <label className="eval-campo">
                Buscar indicador
                <input
                  type="search"
                  value={diaPregBusca}
                  placeholder="Buscar indicador…"
                  onChange={(e) => setDiaPregBusca(e.target.value)}
                />
              </label>
              <label style={{ display: "flex", alignItems: "center", gap: 8, minHeight: 36, fontSize: 13, fontWeight: 600 }}>
                <input
                  type="checkbox"
                  checked={diaPregBajo}
                  onChange={(e) => setDiaPregBajo(e.target.checked)}
                />
                Solo &lt; 50% logro
              </label>
            </div>
            <p className="eval-nota" style={{ marginBottom: 8 }}>{`Mostrando ${pregs.length} de ${d.preguntas.length} indicadores`}</p>
            <div className="eval-table-wrap">
              <table className="eval-table">
                <thead>
                  <tr>
                    <th className="n">N°</th>
                    <th>OA</th>
                    <th>Eje</th>
                    <th>Indicador oficial DIA</th>
                    <th className="n">Logro %</th>
                    {tieneClave && <th className="n">Clave</th>}
                  </tr>
                </thead>
                <tbody>
                  {pregs.map((p, idx) => (
                    <tr key={`${p.n}-${idx}`}>
                      <td className="n">{p.n}</td>
                      <td>{p.oa.join(", ") || "—"}</td>
                      <td>{p.eje || "—"}</td>
                      <td>{p.indicador || "—"}</td>
                      <td className="n">
                        <span className={`eval-chip tabular ${sevClase(p.logro)}`}>{fmtPct(p.logro)}</span>
                        {isNum(p.parcial) && p.parcial > 0 && (
                          <div className="eval-nota">{`Parcial: ${fmtPct(p.parcial)}`}</div>
                        )}
                      </td>
                      {tieneClave && <td className="n">{p.clave || "—"}</td>}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      );
    }

    const filtrados = dia.filter(
      (d) =>
        (!diaCiclo || d.ciclo === diaCiclo) &&
        (!diaCurso || d.curso === diaCurso) &&
        (!diaAsig || d.asignatura === diaAsig) &&
        (!diaLetra || d.letra === diaLetra),
    );

    return (
      <>
        <div className="eval-metodo">
          <strong>Uso formativo del DIA:</strong> Cada curso se analiza de forma independiente; el DIA es formativo y no compara paralelos ni arma rankings. Ordenado por nivel escolar y letra.
        </div>
        <div className="eval-card-head">
          <div className="segmented" role="group" aria-label="Vista DIA">
            <button type="button" className={`segmented-btn ${diaVista === "tarjetas" ? "active" : ""}`} onClick={() => setDiaVista("tarjetas")}>
              Tarjetas por curso
            </button>
            <button type="button" className="segmented-btn" onClick={() => setDiaVista("detalle")}>
              Detalle de un curso (OA e indicadores)
            </button>
          </div>
        </div>
        <div className="eval-filtros">
          <label className="eval-campo">
            Ciclo
            <select value={diaCiclo} onChange={(e) => { setDiaCiclo(e.target.value); setDiaCurso(""); setDiaAsig(""); setDiaLetra(""); }}>
              <option value="">Todos</option>
              {ORDEN_CICLOS.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
          </label>
          <label className="eval-campo">
            Curso
            <select value={diaCurso} onChange={(e) => { setDiaCurso(e.target.value); setDiaAsig(""); setDiaLetra(""); }}>
              <option value="">Todos</option>
              {cursosOpts.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
          </label>
          <label className="eval-campo">
            Asignatura
            <select value={diaAsig} onChange={(e) => setDiaAsig(e.target.value)}>
              <option value="">Todas</option>
              {asigsOpts.map((a) => <option key={a} value={a}>{a}</option>)}
            </select>
          </label>
          <label className="eval-campo">
            Sección
            <select value={diaLetra} onChange={(e) => setDiaLetra(e.target.value)}>
              <option value="">Todas</option>
              {letrasOpts.map((l) => <option key={l} value={l}>{l}</option>)}
            </select>
          </label>
        </div>
        <p className="eval-nota" style={{ marginBottom: 12 }}>{`Mostrando ${filtrados.length} de ${dia.length} informes (orden curricular).`}</p>
        <div className="eval-grid-cards">
          {filtrados.map((d) => {
            const deb = d.oa
              .filter((o) => isNum(o.logro))
              .slice()
              .sort((a, b) => (a.logro ?? 999) - (b.logro ?? 999) || oaNum(a.oa) - oaNum(b.oa))
              .slice(0, 3);
            return (
              <article key={d.id} className="eval-dia-card">
                <div className="eval-dia-head">
                  <div>
                    <h3>{`${d.curso} ${d.letra}`}</h3>
                    <div className="eval-nota">{`${d.asignatura}${isNum(d.estudiantes) ? ` · ${d.estudiantes} estudiantes` : ""}`}</div>
                  </div>
                  {isNum(d.avanza) ? (
                    <span className="eval-chip ok">{`Avanza ${fmtPct(d.avanza)}`}</span>
                  ) : (
                    <span className="eval-chip">Sin movilidad</span>
                  )}
                </div>
                {d.niveles ? (
                  <>
                    <StackedBar values={[d.niveles.I, d.niveles.II, d.niveles.III]} labels={["Nivel I", "Nivel II", "Nivel III"]} />
                    <ul className="eval-leyenda" style={{ marginTop: 2 }}>
                      <li><i className="eval-sw l1" />{`I: ${fmtPct(d.niveles.I)}`}</li>
                      <li><i className="eval-sw l2" />{`II: ${fmtPct(d.niveles.II)}`}</li>
                      <li><i className="eval-sw l3" />{`III: ${fmtPct(d.niveles.III)}`}</li>
                    </ul>
                  </>
                ) : (
                  <p className="eval-nota">Sin niveles informados.</p>
                )}
                {d.ejes.length > 0 && (
                  <ul className="eval-barras">
                    {d.ejes.map((ej) => (
                      <li key={ej.eje}>
                        <span className="nom" title={ej.eje}>{ej.eje}</span>
                        <div className="eval-medida">
                          <i className={sevClase(ej.logro)} style={{ width: `${isNum(ej.logro) ? ej.logro : 0}%` }} />
                        </div>
                        <span className="pct">{fmtPct(ej.logro)}</span>
                      </li>
                    ))}
                  </ul>
                )}
                {deb.length > 0 && (
                  <div>
                    <div className="eval-nota" style={{ fontWeight: 650, marginBottom: 4 }}>3 OA más descendidos en este curso:</div>
                    <div className="eval-oa-mini">
                      {deb.map((o) => (
                        <span key={o.oa} className={`eval-chip tabular ${sevClase(o.logro)}`}>
                          {`${o.oa} · ${fmtNum(o.logro, 0)}%`}
                        </span>
                      ))}
                    </div>
                  </div>
                )}
                <div className="eval-dia-foot">
                  <span className="eval-nota">{`Logro medio: ${fmtPct(d.logro_promedio)} · ${d.preguntas.length} ítems`}</span>
                  <button
                    type="button"
                    className="btn btn-primary eval-btn-sm"
                    onClick={() => {
                      setDiaSelId(d.id);
                      setDiaVista("detalle");
                      setDiaPregOa("");
                      setDiaPregEje("");
                      setDiaPregBajo(false);
                      setDiaPregBusca("");
                      setOpenDiaDrawers({});
                    }}
                  >
                    Explorar OA e indicadores
                  </button>
                </div>
              </article>
            );
          })}
        </div>
      </>
    );
  };

  const renderPrioridades = () => {
    const cursosOpts = uniq(prioridades.filter((p) => !priCiclo || p.ciclo === priCiclo).map((p) => p.curso)).sort(ordCurso);
    const asigsOpts = uniq(
      prioridades.filter((p) => (!priCiclo || p.ciclo === priCiclo) && (!priCurso || p.curso === priCurso)).map((p) => p.asignatura),
    );
    const sinRec = filteredPrioridades.filter((p) => p.sin_recurso).length;
    const conStd = filteredPrioridades.filter((p) => p.tiene_estandar).length;
    const keyOf = (p: PrioridadOa) => `${p.curso}|${p.asignatura}|${p.oa}`;
    const shown = (priSelKey ? filteredPrioridades.filter((p) => keyOf(p) === priSelKey) : filteredPrioridades)
      .slice()
      .sort((a, b) => {
        if (a.sin_recurso !== b.sin_recurso) return a.sin_recurso ? -1 : 1;
        return (a.logro ?? 999) - (b.logro ?? 999);
      });

    // Cuadrantes SVG
    const W = 960;
    const H = 300;
    const padL = 56;
    const padR = 26;
    const padT = 24;
    const padB = 40;
    const pw = W - padL - padR;
    const ph = H - padT - padB;
    const sx = (l: number) => padL + (Math.max(0, Math.min(100, l)) / 100) * pw;
    const sy = (r: number) => padT + (1 - Math.max(0, Math.min(20, r)) / 20) * ph;
    const conLogro = filteredPrioridades.filter((p) => isNum(p.logro));

    return (
      <section className="eval-card">
        <div className="eval-card-head">
          <div>
            <h2>Prioridades de Reforzamiento por OA</h2>
            <p className="eval-nota">Logro ponderado por estudiantes de cada curso, cruzado con Estándares SIMCE, materiales en Drive y bloques locales.</p>
          </div>
        </div>
        <div className="eval-filtros">
          <label className="eval-campo">
            Ciclo
            <select value={priCiclo} onChange={(e) => { setPriCiclo(e.target.value); setPriCurso(""); setPriAsig(""); setPriSelKey(""); }}>
              <option value="">Todos</option>
              {ORDEN_CICLOS.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
          </label>
          <label className="eval-campo">
            Curso
            <select value={priCurso} onChange={(e) => { setPriCurso(e.target.value); setPriAsig(""); setPriSelKey(""); }}>
              <option value="">Todos</option>
              {cursosOpts.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
          </label>
          <label className="eval-campo">
            Asignatura
            <select value={priAsig} onChange={(e) => { setPriAsig(e.target.value); setPriSelKey(""); }}>
              <option value="">Todas</option>
              {asigsOpts.map((a) => <option key={a} value={a}>{a}</option>)}
            </select>
          </label>
          <label className="eval-campo">
            Umbral de logro
            <select value={priUmbral} onChange={(e) => { setPriUmbral(e.target.value); setPriSelKey(""); }}>
              <option value="40">&lt; 40% (urgente)</option>
              <option value="50">&lt; 50% (crítico)</option>
              <option value="60">&lt; 60%</option>
              <option value="all">Todos los OA</option>
            </select>
          </label>
          <label className="eval-campo">
            Recursos en banco
            <select value={priRecurso} onChange={(e) => { setPriRecurso(e.target.value); setPriSelKey(""); }}>
              <option value="">Todos</option>
              <option value="sin">Sin material ni bloques</option>
              <option value="con">Con material disponible</option>
            </select>
          </label>
          <label className="eval-campo">
            Vínculo SIMCE
            <select value={priEstandar} onChange={(e) => { setPriEstandar(e.target.value); setPriSelKey(""); }}>
              <option value="">Todos</option>
              <option value="si">Solo con Estándar SIMCE</option>
            </select>
          </label>
          <label className="eval-campo">
            Buscar
            <input
              type="search"
              value={priBusca}
              placeholder="OA, tema, eje, estándar…"
              onChange={(e) => { setPriBusca(e.target.value); setPriSelKey(""); }}
            />
          </label>
        </div>

        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap", marginBottom: 8 }}>
          <p className="eval-nota" style={{ margin: 0 }}>
            {`${filteredPrioridades.length} OA coinciden · ${sinRec} sin material ni bloques · ${conStd} vinculados a Estándar SIMCE.`}
          </p>
          {priSelKey && (
            <button type="button" className="btn eval-btn-sm" onClick={() => setPriSelKey("")}>
              Quitar selección del gráfico
            </button>
          )}
        </div>

        <div className="eval-chart-wrap">
          <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Cuadrantes logro DIA vs recursos">
            <rect x={padL} y={sy(3)} width={sx(50) - padL} height={sy(0) - sy(3)} fill="#fff1f1" />
            <rect x={padL} y={padT} width={sx(50) - padL} height={sy(3) - padT} fill="#fff8eb" />
            <rect x={sx(50)} y={sy(3)} width={W - padR - sx(50)} height={sy(0) - sy(3)} fill="#f3f6ff" />
            <rect x={sx(50)} y={padT} width={W - padR - sx(50)} height={sy(3) - padT} fill="#eef9f4" />
            <line x1={sx(50)} y1={padT} x2={sx(50)} y2={sy(0)} stroke="#94a3b8" strokeDasharray="4 4" />
            <line x1={padL} y1={sy(3)} x2={W - padR} y2={sy(3)} stroke="#94a3b8" strokeDasharray="4 4" />
            <text x={padL + 8} y={sy(0) - 8} fontSize={10.5} fontWeight={700} fill="#a81c1c">Urgente: bajo logro y poco/sin material</text>
            <text x={padL + 8} y={padT + 14} fontSize={10.5} fontWeight={700} fill="#8a5300">Reforzar hoy: bajo logro con material</text>
            <text x={W - padR - 8} y={sy(0) - 8} textAnchor="end" fontSize={10.5} fontWeight={700} fill="#34426f">Consolidar banco</text>
            <text x={W - padR - 8} y={padT + 14} textAnchor="end" fontSize={10.5} fontWeight={700} fill="#0d6542">Fortaleza</text>
            {[0, 25, 50, 75, 100].map((tk) => (
              <text key={tk} x={sx(tk)} y={sy(0) + 17} textAnchor="middle" fontSize={10.5} fill="#52608f">{`${tk}%`}</text>
            ))}
            {[0, 3, 10, 20].map((tk) => (
              <text key={tk} x={padL - 8} y={sy(tk) + 4} textAnchor="end" fontSize={10.5} fill="#52608f">{tk === 20 ? "20+" : tk}</text>
            ))}
            <text x={padL + pw / 2} y={H - 6} textAnchor="middle" fontSize={11.5} fontWeight={650} fill="#34426f">Logro DIA ponderado (%)</text>
            <text x={15} y={padT + ph / 2} textAnchor="middle" fontSize={11.5} fontWeight={650} fill="#34426f" transform={`rotate(-90 15 ${padT + ph / 2})`}>
              Recursos (Drive + Bloques)
            </text>
            {conLogro.map((p, i) => {
              const rec = p.materiales_n + p.bloques_n;
              const k = keyOf(p);
              const sel = priSelKey === k;
              const cx = sx(p.logro!) + (((i * 17) % 9) - 4) * 0.6;
              const cy = sy(Math.min(20, rec)) + (((i * 23) % 7) - 3) * 0.5;
              const fill = p.logro! < 50 ? (p.sin_recurso ? "#c83232" : "#d98a00") : "#1f3fd6";
              return (
                <circle
                  key={k}
                  cx={cx}
                  cy={cy}
                  r={sel ? 8 : p.tiene_estandar ? 5.5 : 4.5}
                  fill={fill}
                  fillOpacity={sel ? 1 : 0.78}
                  stroke={sel ? "#0e1a4a" : "#fff"}
                  strokeWidth={sel ? 2.5 : 1.1}
                  style={{ cursor: "pointer" }}
                  onClick={() => setPriSelKey((prev) => (prev === k ? "" : k))}
                  onMouseEnter={(e) =>
                    showTip(e, `${p.curso} · ${p.oa} (${ASIG_CORTA[p.asignatura] || p.asignatura})`, [
                      `Logro DIA: ${fmtPct(p.logro)}`,
                      `Recursos: ${p.materiales_n} arch. Drive + ${p.bloques_n} blq.`,
                      p.tiene_estandar ? "Con Estándar SIMCE" : "Sin Estándar SIMCE directo",
                    ])
                  }
                  onMouseMove={moveTip}
                  onMouseLeave={hideTip}
                />
              );
            })}
          </svg>
        </div>

        <ul className="eval-leyenda" style={{ marginBottom: 14 }}>
          <li><i className="eval-sw" style={{ background: "#c83232", borderRadius: 99 }} />Sin material (&lt;50%)</li>
          <li><i className="eval-sw" style={{ background: "#d98a00", borderRadius: 99 }} />Con material (&lt;50%)</li>
          <li><i className="eval-sw" style={{ background: "#1f3fd6", borderRadius: 99 }} />Logro ≥ 50%</li>
          <li><span className="eval-nota" style={{ margin: 0 }}>Clic en un punto para filtrar ese OA en la tabla.</span></li>
        </ul>

        <div className="eval-table-wrap">
          <table className="eval-table">
            <thead>
              <tr>
                <th>OA / Curso</th>
                <th>Descripción MINEDUC</th>
                <th>Logro DIA</th>
                <th className="n">Preg.</th>
                <th>Estándar</th>
                <th>Recursos / Banco</th>
              </tr>
            </thead>
            <tbody>
              {shown.slice(0, 200).map((p) => {
                const k = keyOf(p);
                const open = Boolean(openPriDrawers[k]);
                const firstUnit = p.unidades[0] || "Todas";
                return (
                  <React.Fragment key={k}>
                    <tr className={priSelKey === k ? "hl" : undefined}>
                      <td>
                        <strong>{p.oa}</strong>
                        <div className="eval-nota">{p.curso}</div>
                        <div className="eval-nota">{ASIG_CORTA[p.asignatura] || p.asignatura}</div>
                      </td>
                      <td>
                        <div>{p.desc || "—"}</div>
                        {p.eje && <div className="eval-nota">{`Eje: ${p.eje}`}</div>}
                      </td>
                      <td>
                        <span className={`eval-chip tabular ${sevClase(p.logro)}`}>{fmtPct(p.logro)}</span>
                        <div style={{ display: "flex", flexWrap: "wrap", gap: 4, marginTop: 4 }}>
                          {p.secciones.map((sc) => (
                            <span key={sc.letra} className="eval-chip tabular">
                              {`${sc.letra}: ${isNum(sc.logro) ? `${fmtNum(sc.logro, 0)}%` : "—"}`}
                            </span>
                          ))}
                        </div>
                      </td>
                      <td className="n">{p.preguntas_max}</td>
                      <td>
                        {p.estandares.length > 0 ? (
                          p.estandares.slice(0, 2).map((st) => (
                            <div key={st.codigo} style={{ marginBottom: 3 }}>
                              <span className="eval-chip ok">{st.codigo}</span>
                            </div>
                          ))
                        ) : (
                          <span className="eval-nota">—</span>
                        )}
                      </td>
                      <td>
                        <div style={{ display: "flex", flexWrap: "wrap", gap: 4, alignItems: "center" }}>
                          {p.sin_recurso ? (
                            <span className="eval-chip bad">Sin material</span>
                          ) : (
                            <button
                              type="button"
                              className="btn eval-btn-sm"
                              onClick={() => setOpenPriDrawers((prev) => ({ ...prev, [k]: !prev[k] }))}
                            >
                              {`${p.materiales_n} arch. · ${p.bloques_n} blq.`}
                            </button>
                          )}
                          <button
                            type="button"
                            className="btn eval-btn-sm"
                            onClick={() => onOpenUnitInPlanner(p.ciclo, p.curso, p.asignatura, firstUnit)}
                          >
                            Abrir en Banco
                          </button>
                        </div>
                      </td>
                    </tr>
                    {open && (
                      <tr className="eval-drawer">
                        <td colSpan={6}>
                          {p.estandares.length > 0 && (
                            <div style={{ marginBottom: 8 }}>
                              <strong>Estándares SIMCE:</strong>
                              {p.estandares.map((st) => (
                                <div key={st.codigo} className="eval-std-detail">
                                  <span className="eval-chip ok">{st.codigo}</span>{" "}
                                  <span className="eval-chip">{st.vinculo}</span>{" "}
                                  <strong>{st.tema}</strong>
                                  {st.adecuado && <div className="eval-nota">{`Meta Adecuado: ${st.adecuado}`}</div>}
                                </div>
                              ))}
                            </div>
                          )}
                          <strong>{`Materiales en Drive (${p.materiales_n}) · Bloques locales (${p.bloques_n})`}</strong>
                          {p.materiales.length > 0 ? (
                            <ul className="eval-mat-list">
                              {p.materiales.map((m) => (
                                <li key={`${m.nombre}|${m.unidad}`}>
                                  {m.url ? (
                                    <a href={m.url} target="_blank" rel="noopener noreferrer">
                                      {m.nombre} <ExternalLink size={11} />
                                    </a>
                                  ) : (
                                    <strong>{m.nombre}</strong>
                                  )}
                                  <div className="eval-nota">{[m.tipo, m.unidad].filter(Boolean).join(" · ")}</div>
                                </li>
                              ))}
                            </ul>
                          ) : (
                            <p className="eval-nota">Sin archivos etiquetados con este OA en Drive.</p>
                          )}
                        </td>
                      </tr>
                    )}
                  </React.Fragment>
                );
              })}
              {shown.length > 200 && (
                <tr>
                  <td colSpan={6} className="eval-nota">
                    {`Mostrando los primeros 200 OA. Usa los filtros o exporta CSV para ver los ${shown.length}.`}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>
    );
  };

  const renderMapa = () => {
    const porCA = new Map<string, MatrizNivel>();
    for (const m of matriz) porCA.set(`${m.curso}|${m.asignatura}`, m);

    return (
      <>
        <div className="eval-metodo">
          <strong>Vista general del colegio:</strong> Haz clic en cualquier celda para abrir los cursos correspondientes en DIA por Curso. Las barras combinan las secciones del mismo nivel ponderadas por estudiantes.
        </div>
        <section className="eval-card">
          <div className="eval-card-head">
            <div>
              <h2>Mapa por Nivel y Asignatura</h2>
              <p className="eval-nota">{`DIA Cierre ${meta.dia_anio || ""} (1° Básico a 2° Medio) + insignia SIMCE ${meta.simce_anio || ""} en cursos evaluados.`}</p>
            </div>
          </div>
          <div className="eval-table-wrap">
            <table className="eval-table eval-matriz">
              <thead>
                <tr>
                  <th>Curso</th>
                  {ASIGS_MATRIZ.map((a) => (
                    <th key={a}>{ASIG_CORTA[a] || a}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {ORDEN_CURSOS.map((curso) => (
                  <tr key={curso}>
                    <td>{curso}</td>
                    {ASIGS_MATRIZ.map((asig) => {
                      const m = porCA.get(`${curso}|${asig}`);
                      if (!m) return <td key={asig} className="empty">—</td>;
                      return (
                        <td key={asig}>
                          <button
                            type="button"
                            className="eval-cell-btn"
                            onClick={() => {
                              setDiaCiclo("");
                              setDiaCurso(m.curso);
                              setDiaAsig(m.asignatura);
                              setDiaLetra("");
                              setDiaVista("tarjetas");
                              setSubTab("dia");
                            }}
                          >
                            {m.niveles_ponderados ? (
                              <StackedBar
                                values={[m.niveles_ponderados.I, m.niveles_ponderados.II, m.niveles_ponderados.III]}
                                labels={["Nivel I", "Nivel II", "Nivel III"]}
                                small
                              />
                            ) : (
                              <span className="eval-nota">Sin niveles</span>
                            )}
                            <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11.5 }}>
                              <strong className="tabular">{`Logro ${fmtPct(m.logro_promedio)}`}</strong>
                              {isNum(m.avanza_ponderado) && <span className="tabular">{`↑ ${fmtPct(m.avanza_ponderado)}`}</span>}
                            </div>
                            <div style={{ display: "flex", flexWrap: "wrap", gap: 4 }}>
                              <span className={`eval-chip ${m.oa_criticos_50 ? "bad" : "ok"}`}>
                                {`${m.oa_criticos_50} OA <50%`}
                              </span>
                              {m.simce && (
                                <span className={`eval-chip ${m.simce.vs_nacional === "más bajo" ? "warn" : "ok"}`}>
                                  {`SIMCE ${fmtNum(m.simce.puntaje, 0)}`}
                                </span>
                              )}
                            </div>
                          </button>
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      </>
    );
  };

  return (
    <section className="eval-view" aria-label="Resultados DIA y SIMCE">
      <div className="eval-head">
        <div>
          <h1>Resultados DIA y SIMCE</h1>
          <p>
            {`Colegio Marina de Chile · SIMCE ${meta.simce_anio || ""} · DIA ${meta.dia_periodo ? `${meta.dia_periodo.charAt(0).toUpperCase()}${meta.dia_periodo.slice(1)} ` : ""}${meta.dia_anio || ""} · ${t.dia_informes} informes agregados por curso`}
          </p>
        </div>
        <div className="eval-actions">
          <button type="button" className="btn" onClick={exportCsv}>
            <Download size={14} /> Exportar prioridades CSV
          </button>
          <button type="button" className="btn" onClick={() => window.print()}>
            <Printer size={14} /> Imprimir / PDF
          </button>
          <a className="btn btn-primary" href="./evaluaciones/">
            <Maximize2 size={14} /> Pantalla completa
          </a>
        </div>
      </div>

      <div className="eval-subtabs" role="tablist" aria-label="Vistas de Resultados DIA y SIMCE">
        {(
          [
            ["panorama", "Panorama del Colegio"],
            ["simce", "SIMCE Histórico y Ejes"],
            ["dia", "DIA por Curso"],
            ["prioridades", "Matriz OA y Prioridades"],
            ["mapa", "Mapa por Nivel y Asignatura"],
          ] as [EvalSubTab, string][]
        ).map(([id, label]) => (
          <button
            key={id}
            type="button"
            role="tab"
            aria-selected={subTab === id}
            className={`eval-subtab ${subTab === id ? "active" : ""}`}
            onClick={() => {
              hideTip();
              setSubTab(id);
            }}
          >
            {label}
          </button>
        ))}
      </div>

      {subTab === "panorama" && renderPanorama()}
      {subTab === "simce" && renderSimce()}
      {subTab === "dia" && renderDia()}
      {subTab === "prioridades" && renderPrioridades()}
      {subTab === "mapa" && renderMapa()}

      <footer className="eval-foot">
        <span>Resultados institucionales agregados por curso (SIMCE y DIA) — sin nombres ni datos individuales de estudiantes.</span>
        <span>{meta.simce_fuente}</span>
      </footer>

      {tip && (
        <div
          className="eval-tip"
          style={{
            left: Math.min(tip.x + 14, window.innerWidth - 300),
            top: Math.max(8, Math.min(tip.y + 14, window.innerHeight - 120)),
          }}
        >
          <strong>{tip.title}</strong>
          {tip.lines.map((l, i) => (
            <div key={i}>{l}</div>
          ))}
        </div>
      )}
    </section>
  );
}
