import React from "react";
import { ExternalLink } from "lucide-react";
import { sortCursos } from "../types";

export interface ImportSummary {
  generado: string;
  panel_url: string;
  pasos: { id: string; nombre: string; quien: "computador" | "ia" | "persona"; archivos: number }[];
  detenidos: { motivo: string; archivos: number }[];
  por_aprobar: number;
  grupos: { curso: string; asignatura: string; archivos: number; listos: number; actividades: number; por_aprobar: number }[];
}

const QUIEN = { computador: "Computador", ia: "IA", persona: "Docente" };

/** Resumen público: sólo totales. Los nombres de archivos y las preguntas se ven en el panel, con cuenta. */
export default function ImportView({ data }: { data: ImportSummary }) {
  const total = data.pasos.reduce((s, p) => s + p.archivos, 0);
  const listos = data.pasos.find((p) => p.id === "listo")?.archivos ?? 0;
  const max = Math.max(1, ...data.pasos.map((p) => p.archivos));
  const orden = sortCursos([...new Set(data.grupos.map((g) => g.curso))]);
  const grupos = [...data.grupos].sort((a, b) => orden.indexOf(a.curso) - orden.indexOf(b.curso) || a.asignatura.localeCompare(b.asignatura));
  return (
    <section className="import-view">
      <div className="import-head">
        <div>
          <h1>{total ? `${listos} de ${total} archivos nuevos ya están en el banco` : "Todavía no se ha importado material nuevo"}</h1>
          <p>
            Resumen del {new Date(data.generado).toLocaleDateString("es-CL", { day: "numeric", month: "long", year: "numeric" })}.
            {data.por_aprobar > 0 && ` Hay ${data.por_aprobar.toLocaleString("es-CL")} actividades esperando que un docente las apruebe.`}
          </p>
        </div>
        {data.panel_url && (
          <a className="btn btn-primary" href={data.panel_url} target="_blank" rel="noopener noreferrer">
            Abrir el panel <ExternalLink size={14} />
          </a>
        )}
      </div>
      {!data.panel_url && (
        <p className="import-note">El panel para subir archivos y aprobar actividades aún no está instalado.</p>
      )}

      <ol className="import-steps">
        {data.pasos.map((p) => (
          <li key={p.id}>
            <span>{p.nombre}</span>
            <em>{QUIEN[p.quien]}</em>
            <i aria-hidden="true">
              <b style={{ width: `${(100 * p.archivos) / max}%` }} />
            </i>
            <strong>{p.archivos}</strong>
          </li>
        ))}
      </ol>
      {data.detenidos.length > 0 && (
        <p className="import-note">Detenidos: {data.detenidos.map((d) => `${d.motivo} (${d.archivos})`).join(", ")}.</p>
      )}

      {grupos.length > 0 && (
        <div className="import-table">
          <table>
            <thead>
              <tr>
                <th scope="col">Curso</th>
                <th scope="col">Asignatura</th>
                <th scope="col">En el banco</th>
                <th scope="col">Actividades</th>
                <th scope="col">Por aprobar</th>
              </tr>
            </thead>
            <tbody>
              {grupos.map((g) => (
                <tr key={g.curso + g.asignatura}>
                  <td>{g.curso}</td>
                  <td>{g.asignatura}</td>
                  <td>
                    {g.listos} de {g.archivos}
                  </td>
                  <td>{g.actividades}</td>
                  <td>{g.por_aprobar}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
