"""Exportación del reporte HTML interactivo, CSV (Excel/Sheets) y JSON."""
from __future__ import annotations

import csv
import json
import os
from collections import defaultdict

CAT_LABEL = {
    "error_disciplinar": "Error disciplinar",
    "oa_numero_erroneo": "OA erróneo",
    "oa_ausente": "OA ausente",
    "oa_incoherente": "OA incoherente",
    "desfase_curso_asig": "Desfase curso/asig.",
    "puntaje_inconsistente": "Puntaje inconsistente",
    "estructura_rota": "Estructura rota",
    "plantilla_copypaste": "Plantilla / IA / copy-paste",
    "ortografia_redaccion": "Ortografía y redacción",
    "pii_nee": "Privacidad (PII/NEE)",
}


def _sanitizar_doc(d: dict) -> dict:
    return {k: v for k, v in d.items() if k != "_texto"}


def _exportar_csv(docs: list[dict], path: str) -> None:
    campos = [
        "id", "severity", "revisado_semantica", "curso", "asignatura", "unidad", "tipo", "anio",
        "docente", "name", "ruta", "ext", "tam_kb", "estado", "grupo_version", "n_versiones",
        "oas_codigos", "n_criticos", "n_moderados", "n_info", "categorias", "hallazgos_resumen",
        "contenido_real", "recomendacion", "drive_url",
    ]
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=campos)
        w.writeheader()
        for d in docs:
            hs = d["hallazgos"]
            crit = [h for h in hs if h["severidad"] == "critico"]
            mod = [h for h in hs if h["severidad"] == "moderado"]
            info = [h for h in hs if h["severidad"] == "info"]
            cats = sorted({h["categoria"] for h in crit + mod})
            oas = sorted({f"OA {o['num']}" for o in d.get("oas_declarados", [])})
            resumen_h = " | ".join(f"[{h['severidad'].upper()}] {h['titulo']}" for h in crit + mod)
            w.writerow({
                "id": d["id"],
                "severity": d["severity"],
                "revisado_semantica": "Sí" if d.get("revisado_semantica") else "No",
                "curso": d["curso"],
                "asignatura": d["asignatura"],
                "unidad": d["unidad"],
                "tipo": d["tipo"],
                "anio": d["anio"],
                "docente": d["docente"],
                "name": d["name"],
                "ruta": d["ruta"],
                "ext": d["ext"],
                "tam_kb": d["tam_kb"],
                "estado": d["estado"],
                "grupo_version": d["grupo_version"],
                "n_versiones": d["n_versiones"],
                "oas_codigos": ", ".join(oas),
                "n_criticos": len(crit),
                "n_moderados": len(mod),
                "n_info": len(info),
                "categorias": ", ".join(cats),
                "hallazgos_resumen": resumen_h,
                "contenido_real": d.get("contenido_real", ""),
                "recomendacion": d.get("recomendacion", ""),
                "drive_url": f"https://drive.google.com/file/d/{d['drive_id']}/view" if d.get("drive_id") else "",
            })


HTML_PLANTILLA = """<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Revisor Local de Material Docente</title>
<style>
:root{
  --bg:#f8fafc;--card:#ffffff;--ink:#0f172a;--muted:#64748b;--line:#e2e8f0;
  --crit:#dc2626;--crit-bg:#fef2f2;--mod:#d97706;--mod-bg:#fffbeb;
  --ok:#16a34a;--ok-bg:#f0fdf4;--info:#0284c7;--info-bg:#f0f9ff;--accent:#2563eb;
}
*{box-sizing:border-box}
body{margin:0;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;background:var(--bg);color:var(--ink);line-height:1.45}
header{background:#0f172a;color:#fff;padding:18px 24px;display:flex;flex-wrap:wrap;gap:12px;align-items:center;justify-content:space-between}
header h1{margin:0;font-size:18px;font-weight:700}
header .sub{font-size:12px;color:#94a3b8;margin-top:2px}
main{max-width:1320px;margin:0 auto;padding:18px 20px 60px}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px;margin-bottom:16px}
.kpi{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px 14px}
.kpi .v{font-size:24px;font-weight:700}
.kpi .l{font-size:12px;color:var(--muted)}
.kpi.crit .v{color:var(--crit)} .kpi.mod .v{color:var(--mod)} .kpi.ok .v{color:var(--ok)} .kpi.acc .v{color:var(--accent)}
.tabs{display:flex;gap:6px;border-bottom:1px solid var(--line);margin-bottom:14px}
.tab{padding:9px 14px;border:none;background:none;font-size:14px;font-weight:600;color:var(--muted);cursor:pointer;border-bottom:2px solid transparent}
.tab.active{color:var(--accent);border-bottom-color:var(--accent)}
.filters{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px;display:grid;grid-template-columns:2fr repeat(5,minmax(120px,1fr));gap:8px;margin-bottom:12px}
@media(max-width:960px){.filters{grid-template-columns:1fr 1fr}}
input,select{width:100%;padding:7px 10px;border:1px solid var(--line);border-radius:7px;font-size:13px;background:#fff;color:var(--ink)}
.bar{display:flex;justify-content:space-between;align-items:center;font-size:13px;color:var(--muted);margin:8px 2px 12px;flex-wrap:wrap;gap:8px}
.doc{background:var(--card);border:1px solid var(--line);border-radius:10px;margin-bottom:10px;overflow:hidden}
.doc.sev-critico{border-left:4px solid var(--crit)}
.doc.sev-moderado{border-left:4px solid var(--mod)}
.doc.sev-limpio{border-left:4px solid var(--ok)}
.doc-head{padding:11px 14px;display:flex;justify-content:space-between;align-items:flex-start;gap:12px;cursor:pointer}
.doc-head:hover{background:#f8fafc}
.doc-title{font-weight:600;font-size:14px}
.doc-meta{font-size:12px;color:var(--muted);margin-top:3px;display:flex;flex-wrap:wrap;gap:6px}
.badges{display:flex;flex-wrap:wrap;gap:5px;justify-content:flex-end;align-items:center}
.badge{font-size:11px;font-weight:600;padding:2px 8px;border-radius:99px;white-space:nowrap}
.b-critico{background:var(--crit-bg);color:var(--crit)}
.b-moderado{background:var(--mod-bg);color:var(--mod)}
.b-limpio{background:var(--ok-bg);color:var(--ok)}
.b-info{background:var(--info-bg);color:var(--info)}
.b-ia{background:#ede9fe;color:#6d28d9}
.b-ver{background:#f1f5f9;color:#475569}
.doc-body{display:none;border-top:1px solid var(--line);padding:12px 16px;background:#fcfdff}
.doc.open .doc-body{display:block}
.finding{padding:8px 10px;border-radius:8px;margin-bottom:7px;font-size:13px;border:1px solid var(--line);background:#fff}
.finding.critico{border-left:3px solid var(--crit);background:var(--crit-bg)}
.finding.moderado{border-left:3px solid var(--mod);background:var(--mod-bg)}
.finding.info{border-left:3px solid var(--info);background:var(--info-bg)}
.finding .ft{font-weight:600}
.finding .fe{font-size:12px;color:#334155;margin-top:3px}
.finding .fm{font-size:11px;color:var(--muted);margin-top:3px}
.actions{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px}
.btn{font-size:12px;padding:5px 10px;border-radius:6px;border:1px solid var(--line);background:#fff;cursor:pointer;color:var(--ink);text-decoration:none}
.btn:hover{background:#f1f5f9}
table{width:100%;border-collapse:collapse;background:var(--card);border:1px solid var(--line);border-radius:10px;overflow:hidden;font-size:13px}
th,td{padding:8px 10px;border-bottom:1px solid var(--line);text-align:left}
th{background:#f1f5f9;font-weight:600;font-size:12px;color:#334155}
.pill-row{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:12px}
.pill{font-size:12px;padding:4px 10px;border-radius:99px;border:1px solid var(--line);background:#fff;cursor:pointer}
.pill.active{background:var(--accent);color:#fff;border-color:var(--accent)}
.hidden{display:none}
.rec{background:#f5f3ff;border:1px solid #ddd6fe;border-radius:8px;padding:9px 12px;margin-bottom:10px;font-size:13px}
</style>
</head>
<body>
<header>
  <div>
    <h1>Revisor Local de Material Docente</h1>
    <div class="sub" id="sub"></div>
  </div>
  <div class="sub" id="semInfo"></div>
</header>
<main>
  <div class="kpis" id="kpis"></div>
  <div class="tabs">
    <button class="tab active" data-tab="docs">Documentos</button>
    <button class="tab" data-tab="catalogo">Catálogo por Curso / Asignatura</button>
    <button class="tab" data-tab="versiones">Versiones y Duplicados</button>
  </div>

  <section id="tab-docs">
    <div class="filters">
      <input id="q" type="search" placeholder="Buscar por archivo, docente, hallazgo, OA, ruta…">
      <select id="fSev"><option value="">Severidad: todas</option><option value="critico">Crítico</option><option value="moderado">Moderado</option><option value="limpio">Limpio</option></select>
      <select id="fCat"><option value="">Categoría: todas</option></select>
      <select id="fCurso"><option value="">Curso: todos</option></select>
      <select id="fAsig"><option value="">Asignatura: todas</option></select>
      <select id="fTipo"><option value="">Tipo: todos</option></select>
    </div>
    <div class="bar">
      <span id="count"></span>
      <label><input type="checkbox" id="showInfo" style="width:auto"> Mostrar observaciones informativas (info)</label>
    </div>
    <div id="list"></div>
    <div style="text-align:center;margin-top:14px"><button class="btn hidden" id="more">Mostrar más</button></div>
  </section>

  <section id="tab-catalogo" class="hidden"></section>
  <section id="tab-versiones" class="hidden"></section>
</main>
<script>
const DATA = __DATA__;
const CATS = __CATS__;
const {resumen, docs} = DATA;

const esc = s => String(s??"").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
document.getElementById("sub").textContent = `${resumen.carpeta} · Generado ${resumen.generado} · Reglas v${resumen.version_reglas} (${resumen.segundos}s)`;
const pq = resumen.paquete || {};
const ahorro = pq.tokens_sin_filtrar ? Math.max(0, Math.round((1 - (pq.tokens_estimados||0)/pq.tokens_sin_filtrar)*100)) : 0;
document.getElementById("semInfo").textContent = `Paquete semántico: ${pq.docs_en_paquete||0} docs en ${pq.lotes||0} lotes (~${(pq.tokens_estimados||0).toLocaleString()} tokens, -${ahorro}%)`;

const sev = resumen.por_severidad || {};
document.getElementById("kpis").innerHTML = [
  ["Total archivos", resumen.total, ""],
  ["Críticos", sev.critico||0, "crit"],
  ["Moderados", sev.moderado||0, "mod"],
  ["Limpios", sev.limpio||0, "ok"],
  ["Grupos versión", resumen.grupos_version||0, ""],
  ["Con revisión IA", `${resumen.revisados_semantica||0}/${resumen.requieren_semantica||0}`, "acc"],
].map(([l,v,c]) => `<div class="kpi ${c}"><div class="v">${v}</div><div class="l">${l}</div></div>`).join("");

function fill(id, vals){
  const el = document.getElementById(id);
  vals.filter(Boolean).sort((a,b)=>a.localeCompare(b,"es")).forEach(v=>{
    const o=document.createElement("option"); o.value=v; o.textContent=CATS[v]||v; el.appendChild(o);
  });
}
fill("fCat", [...new Set(docs.flatMap(d=>d.hallazgos.filter(h=>h.severidad!=="info").map(h=>h.categoria)))]);
fill("fCurso", [...new Set(docs.map(d=>d.curso))]);
fill("fAsig", [...new Set(docs.map(d=>d.asignatura))]);
fill("fTipo", [...new Set(docs.map(d=>d.tipo))]);

let filtered = docs, shown = 80;
function apply(){
  const q = document.getElementById("q").value.trim().toLowerCase();
  const s = document.getElementById("fSev").value;
  const c = document.getElementById("fCat").value;
  const cu = document.getElementById("fCurso").value;
  const a = document.getElementById("fAsig").value;
  const t = document.getElementById("fTipo").value;
  filtered = docs.filter(d=>{
    if(s && d.severity!==s) return false;
    if(cu && d.curso!==cu) return false;
    if(a && d.asignatura!==a) return false;
    if(t && d.tipo!==t) return false;
    if(c && !d.hallazgos.some(h=>h.categoria===c && h.severidad!=="info")) return false;
    if(q){
      const hay = (d.name+" "+d.ruta+" "+d.docente+" "+d.curso+" "+d.asignatura+" "+(d.contenido_real||"")+" "+
        d.hallazgos.map(h=>h.titulo+" "+h.evidencia).join(" ")).toLowerCase();
      if(!hay.includes(q)) return false;
    }
    return true;
  });
  const ord = {critico:0, moderado:1, limpio:2};
  filtered.sort((x,y)=>(ord[x.severity]-ord[y.severity]) || (y.hallazgos.length-x.hallazgos.length) || x.name.localeCompare(y.name));
  shown = 80;
  render();
}

function render(){
  const showInfo = document.getElementById("showInfo").checked;
  document.getElementById("count").textContent = `Mostrando ${Math.min(shown, filtered.length)} de ${filtered.length} documentos`;
  const list = document.getElementById("list");
  list.innerHTML = filtered.slice(0, shown).map(d=>{
    const hs = d.hallazgos.filter(h=>showInfo || h.severidad!=="info");
    const nInfo = d.hallazgos.filter(h=>h.severidad==="info").length;
    const cats = [...new Set(d.hallazgos.filter(h=>h.severidad!=="info").map(h=>h.categoria))];
    const oas = [...new Set((d.oas_declarados||[]).map(o=>"OA "+o.num))];
    const drive = d.drive_id ? `<a class="btn" target="_blank" href="https://drive.google.com/file/d/${esc(d.drive_id)}/view">Abrir en Drive</a>` : "";
    return `<div class="doc sev-${d.severity}">
      <div class="doc-head" onclick="this.parentElement.classList.toggle('open')">
        <div>
          <div class="doc-title">${esc(d.name)}</div>
          <div class="doc-meta">
            <span>${esc(d.curso||"Sin curso")}</span> · <span>${esc(d.asignatura||"Sin asignatura")}</span> ·
            <span>${esc(d.unidad)}</span> · <span>${esc(d.tipo)}</span> · <span>${d.anio}</span>
            ${d.docente?`· <span>Prof. ${esc(d.docente)}</span>`:""}
            ${oas.length?`· <span>${esc(oas.slice(0,5).join(", "))}</span>`:""}
          </div>
        </div>
        <div class="badges">
          ${d.revisado_semantica?'<span class="badge b-ia">IA ✓</span>':""}
          ${d.grupo_version?`<span class="badge b-ver">${esc(d.grupo_version)} (×${d.n_versiones})</span>`:""}
          ${cats.map(k=>`<span class="badge b-${d.severity}">${esc(CATS[k]||k)}</span>`).join("")}
          ${!cats.length?`<span class="badge b-limpio">Limpio${nInfo?` (+${nInfo} info)`:""}</span>`:""}
        </div>
      </div>
      <div class="doc-body">
        <div class="doc-meta" style="margin-bottom:8px">Ruta: <code>${esc(d.ruta)}</code> · ${d.tam_kb} KB · ${d.n_caracteres.toLocaleString()} caracteres · Estado: ${esc(d.estado)}</div>
        ${d.contenido_real?`<div class="rec"><strong>Contenido:</strong> ${esc(d.contenido_real)}${d.recomendacion?`<br><strong>Recomendación:</strong> ${esc(d.recomendacion)}`:""}</div>`:""}
        ${hs.length ? hs.map(h=>`<div class="finding ${h.severidad}">
          <div class="ft">[${esc(CATS[h.categoria]||h.categoria)}] ${esc(h.titulo)}</div>
          <div class="fe">${esc(h.evidencia)}</div>
          <div class="fm">Severidad: ${h.severidad} · Regla: ${esc(h.regla)} · Origen: ${h.confianza==="ia"?"Revisión semántica IA":"Regla local"}</div>
        </div>`).join("") : '<div class="doc-meta">Sin hallazgos visibles.</div>'}
        <div class="actions">
          <button class="btn" onclick="navigator.clipboard?.writeText(${JSON.stringify(d.ruta_abs)})">Copiar ruta local</button>
          ${drive}
        </div>
      </div>
    </div>`;
  }).join("");
  document.getElementById("more").classList.toggle("hidden", shown >= filtered.length);
}

["q","fSev","fCat","fCurso","fAsig","fTipo","showInfo"].forEach(id=>{
  document.getElementById(id).addEventListener("input", apply);
  document.getElementById(id).addEventListener("change", apply);
});
document.getElementById("more").onclick = () => { shown += 80; render(); };

// Catálogo agrupado
function renderCatalogo(){
  const grp = {};
  docs.forEach(d=>{
    const k = `${d.curso||"(Sin curso)"}|||${d.asignatura||"(Sin asignatura)"}`;
    const g = grp[k] ||= {curso:d.curso||"(Sin curso)", asig:d.asignatura||"(Sin asignatura)", tot:0, crit:0, mod:0, ok:0, oas:new Set()};
    g.tot++; g[d.severity==="critico"?"crit":d.severity==="moderado"?"mod":"ok"]++;
    (d.oas_declarados||[]).forEach(o=>g.oas.add("OA "+o.num));
  });
  const rows = Object.values(grp).sort((a,b)=>a.curso.localeCompare(b.curso,"es")||a.asig.localeCompare(b.asig,"es"));
  document.getElementById("tab-catalogo").innerHTML = `<table>
    <thead><tr><th>Curso</th><th>Asignatura</th><th>Total</th><th>Críticos</th><th>Moderados</th><th>Limpios</th><th>OA detectados</th></tr></thead>
    <tbody>${rows.map(r=>`<tr><td>${esc(r.curso)}</td><td>${esc(r.asig)}</td><td><strong>${r.tot}</strong></td>
      <td style="color:var(--crit)">${r.crit}</td><td style="color:var(--mod)">${r.mod}</td><td style="color:var(--ok)">${r.ok}</td>
      <td style="font-size:12px;color:var(--muted)">${esc([...r.oas].sort().slice(0,12).join(", "))}</td></tr>`).join("")}</tbody></table>`;
}

// Versiones y duplicados
function renderVersiones(){
  const grp = {};
  docs.filter(d=>d.grupo_version).forEach(d=>{ (grp[d.grupo_version] ||= []).push(d); });
  const keys = Object.keys(grp).sort();
  if(!keys.length){
    document.getElementById("tab-versiones").innerHTML = '<div class="kpi">No se detectaron duplicados ni versiones casi idénticas.</div>';
    return;
  }
  document.getElementById("tab-versiones").innerHTML = keys.map(k=>`<div class="doc" style="padding:12px 14px">
    <div class="doc-title">${esc(k)} — ${grp[k].length} archivos casi idénticos (solo el primero va a revisión semántica)</div>
    <ul style="margin:6px 0 0;padding-left:18px;font-size:13px">${grp[k].map(d=>`<li><strong>${esc(d.name)}</strong> <span style="color:var(--muted)">(${esc(d.ruta)} · ${d.anio})</span></li>`).join("")}</ul>
  </div>`).join("");
}

document.querySelectorAll(".tab").forEach(b=>b.onclick=()=>{
  document.querySelectorAll(".tab").forEach(x=>x.classList.remove("active"));
  b.classList.add("active");
  ["docs","catalogo","versiones"].forEach(t=>document.getElementById("tab-"+t).classList.toggle("hidden", b.dataset.tab!==t));
});

renderCatalogo(); renderVersiones(); apply();
</script>
</body>
</html>
"""


def exportar(docs: list[dict], resumen: dict, salida: str) -> list[str]:
    limpios = [_sanitizar_doc(d) for d in docs]
    html_path = os.path.join(salida, "reporte.html")
    csv_path = os.path.join(salida, "catalogo_material.csv")
    json_path = os.path.join(salida, "auditoria_local.json")

    datos = json.dumps({"resumen": resumen, "docs": limpios}, ensure_ascii=False).replace("</", "<\\/")
    html = HTML_PLANTILLA.replace("__DATA__", datos).replace("__CATS__", json.dumps(CAT_LABEL, ensure_ascii=False))
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(html)
    _exportar_csv(limpios, csv_path)
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump({"resumen": resumen, "items": limpios}, f, ensure_ascii=False, indent=1)
    return [html_path, csv_path, json_path]
