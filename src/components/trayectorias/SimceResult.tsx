import React, { useEffect, useState } from "react";
import type { ProgressionThread, SubjectGroup } from "./types";

export interface SimceResultado {
  curso: string;
  asignatura: SubjectGroup;
  anio: number;
  puntaje: number;
  nacional: number | null;
  gse: number | null;
  niveles: { insuficiente: number; elemental: number; adecuado: number } | null;
  historia: { anio: number; puntaje: number | null; adecuado?: number | null }[];
  ejes: { eje: string; valor: number }[];
  vs_nacional?: string;
  vs_gse?: string;
  vs_anterior?: string;
}

let cache: Promise<SimceResultado[]> | null = null;

export function useSimce(): SimceResultado[] {
  const [data, setData] = useState<SimceResultado[]>([]);
  useEffect(() => {
    cache ??= fetch("./data/simce-2025.json")
      .then((r) => (r.ok ? r.json() : { resultados: [] }))
      .then((d) => d.resultados as SimceResultado[])
      .catch(() => []);
    let vivo = true;
    cache.then((d) => vivo && setData(d));
    return () => {
      vivo = false;
    };
  }, []);
  return data;
}

export const pct = (n: number) => `${n.toLocaleString("es-CL", { maximumFractionDigits: 1 })}%`;

/** Eje del informe SIMCE al que aporta cada habilidad de la trayectoria. */
export function ejeDe(t: ProgressionThread, r: SimceResultado): string | undefined {
  const claves: Record<string, RegExp> = {
    "MAT-NUM": /^números/i, "MAT-OPE": /^números/i, "MAT-FRA": /^números/i,
    "MAT-ALG": /álgebra/i, "MAT-ECU": /álgebra/i,
    "MAT-FIG": /^geometría/i, "MAT-ISO": /^geometría/i, "MAT-MED": /^medición|^geometría/i, "MAT-DAT": /probabilidad/i,
    "HIS-CHI": /^historia/i, "HIS-UNI": /^historia/i, "HIS-UTE": /^historia/i, "HIS-GEO": /^geografía/i, "HIS-FCI": /ciudadana/i,
  };
  const re = claves[t.id] ?? (t.id.startsWith("LEC") ? new RegExp(`^${t.ejeMacro.split(" ")[0]}`, "i") : null);
  if (!re) return undefined;
  // En 4° básico Medición es un eje propio; en 8° y 2° medio va dentro de Geometría.
  if (t.id === "MAT-MED") return (r.ejes.find((e) => /^medición/i.test(e.eje)) || r.ejes.find((e) => re.test(e.eje)))?.eje;
  return r.ejes.find((e) => re.test(e.eje))?.eje;
}

const NIVELES = [
  ["insuficiente", "Insuficiente"],
  ["elemental", "Elemental"],
  ["adecuado", "Adecuado"],
] as const;

export function SimceResult({ r }: { r: SimceResultado }) {
  const serie = r.historia.filter((h) => typeof h.adecuado === "number") as { anio: number; adecuado: number }[];
  const antes = serie.filter((h) => h.anio < r.anio).at(-1);
  const comparar = (nombre: string, valor: number | null, juicio?: string) =>
    valor == null ? null : (
      <div>
        <dt>{nombre}</dt>
        <dd>
          {valor} {juicio && <span>El colegio está {juicio === "similar" ? "en un nivel similar" : juicio.replace("más ", "significativamente más ")}</span>}
        </dd>
      </div>
    );
  return (
    <div className="simce">
      <div className="simce-main">
        {r.niveles ? (
          <>
            <p className="simce-big">
              <strong>{pct(r.niveles.adecuado)}</strong> de estudiantes en nivel Adecuado
            </p>
            {antes && (
              <p className="simce-change">
                {pct(antes.adecuado)} en {antes.anio}: {r.niveles.adecuado >= antes.adecuado ? "sube" : "baja"}{" "}
                {Math.abs(r.niveles.adecuado - antes.adecuado).toLocaleString("es-CL", { maximumFractionDigits: 1 })} puntos porcentuales
              </p>
            )}
            <div className="simce-bar" aria-hidden="true">
              {NIVELES.map(([k]) => (
                <i key={k} className={`is-${k}`} style={{ flexGrow: r.niveles![k] }} />
              ))}
            </div>
            <ul className="simce-legend">
              {NIVELES.map(([k, n]) => (
                <li key={k}>
                  <i className={`is-${k}`} aria-hidden="true" />
                  {n} {pct(r.niveles![k])}
                </li>
              ))}
            </ul>
          </>
        ) : (
          <p className="simce-big">
            <strong>{r.puntaje}</strong> puntos. Esta prueba no informa porcentajes por nivel.
          </p>
        )}
      </div>
      <dl className="simce-scores">
        <div>
          <dt>Puntaje del colegio</dt>
          <dd>
            {r.puntaje} {r.vs_anterior && <span>{r.vs_anterior === "similar" ? "Similar a la medición anterior" : `Significativamente ${r.vs_anterior} que la medición anterior`}</span>}
          </dd>
        </div>
        {comparar("Colegios del mismo grupo", r.gse, r.vs_gse)}
        {comparar("Promedio nacional", r.nacional, r.vs_nacional)}
      </dl>
      {serie.length > 1 && (
        <div className="simce-years">
          <h3>Nivel Adecuado por año</h3>
          <ol>
            {serie.map((h) => (
              <li key={h.anio} className={h.anio === r.anio ? "is-now" : ""}>
                <span>{pct(h.adecuado)}</span>
                <i style={{ height: `${Math.max(2, h.adecuado * 0.9)}px` }} aria-hidden="true" />
                <b>{h.anio}</b>
              </li>
            ))}
          </ol>
        </div>
      )}
    </div>
  );
}
