import type { GroupedMaterialCard, MaterialItem } from "./types";

const MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];

export interface MaterialDisplayName {
  /** Nombre legible: sin prefijo de fecha, extensión ni guiones bajos. */
  title: string;
  /** "20 abr 2026" si el nombre trae fecha; si no, el año del catálogo. */
  dateLabel: string;
  /** AAAAMMDD para ordenar; los archivos sin fecha quedan al final de su año. */
  sortDate: number;
}

export function displayName(m: Pick<MaterialItem, "name" | "anio">): MaterialDisplayName {
  const match = m.name.match(/^\s*(20[12]\d)-(\d{2})-(\d{2})_/);
  const month = match ? MESES[Number(match[2]) - 1] : undefined;
  const base = match && month ? m.name.slice(match[0].length) : m.name;
  const title = base
    .replace(/\.[a-z0-9]{2,5}$/i, "")
    .replace(/_+/g, " ")
    .replace(/\s+/g, " ")
    .trim();
  return {
    title: title || m.name,
    dateLabel: match && month ? `${Number(match[3])} ${month} ${match[1]}` : String(m.anio),
    sortDate: match && month ? Number(`${match[1]}${match[2]}${match[3]}`) : m.anio * 10000,
  };
}

/**
 * Resumen corto para la tarjeta. Muchos extractos parten con el membrete del colegio y campos
 * en blanco (Nombre: ____); si el documento declara su objetivo, se muestra desde ahí.
 * El extracto completo sigue disponible en la vista previa.
 */
export function displayExcerpt(extracto: string): string {
  const clean = extracto
    .replace(/_{2,}/g, " ")
    .replace(/\s*\|\s*/g, " · ")
    .replace(/\s+/g, " ")
    .trim();
  // El catálogo corta los extractos a ~260 caracteres: se quita la palabra trunca y se marca el corte
  const whole = extracto.length >= 255 && !/[.!?)]$/.test(clean) ? `${clean.replace(/\s+\S*$/, "")}…` : clean;
  const objective = whole.match(/\bobjetivos?\b[^:·]{0,40}:[\s\-–•·]*(.+)$/i);
  if (objective && objective[1].length >= 25) return `Objetivo: ${objective[1]}`;
  const rest = whole.replace(/^colegio marina de chile(\s+concepci[oó]n)?[\s·.,:-]*/i, "");
  return rest.length >= 12 ? rest : "";
}

export type MaterialSort = "recientes" | "nombre" | "catalogo";

export function sortGroups(groups: GroupedMaterialCard[], sort: MaterialSort): GroupedMaterialCard[] {
  if (sort === "catalogo") return groups;
  const keyed = groups.map((group) => ({ group, name: displayName(group.primary) }));
  keyed.sort((a, b) => {
    const byTitle = a.name.title.localeCompare(b.name.title, "es", { numeric: true, sensitivity: "base" });
    return sort === "nombre" ? byTitle : b.name.sortDate - a.name.sortDate || byTitle;
  });
  return keyed.map((k) => k.group);
}
