const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const api = async (path, opts = {}) => {
  const r = await fetch(path, { headers: { "Content-Type": "application/json" }, ...opts });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.detail || r.statusText);
  return j;
};
let current = null;

async function health() {
  const h = await api("/health");
  $("#health").textContent = `${h.llm_configurado ? "✅" : "⚠️ sin clave"} ${h.llm}`;
}

async function loadConns() {
  const cs = await api("/empresas/connections");
  $("#conns").innerHTML = cs.map((c) => `<li><b>${esc(c.name)}</b> <span class="tag">${esc(c.type)}</span>
    <button onclick="discover('${c.id}')">${c.descubierta ? "Volver a descubrir" : "Descubrir datos"}</button>
    ${c.descubierta ? `<button class="ghost" onclick="show('${c.id}')">Ver</button>` : ""}</li>`).join("");
}

$("#demoBtn").onclick = async () => {
  $("#connMsg").textContent = "Creando la base sintética…";
  const c = await api("/empresas/connections/demo", { method: "POST" });
  $("#connMsg").textContent = "Clínica dental conectada. Pulsa «Descubrir datos».";
  await loadConns(); discover(c.id);
};
$("#connForm").onsubmit = async (e) => {
  e.preventDefault();
  try {
    await api("/empresas/connections", { method: "POST", body: JSON.stringify({ name: $("#cName").value, type: $("#cType").value, target: $("#cTarget").value, write_env: $("#cWrite").value.trim() || null }) });
    $("#connMsg").textContent = "Conectada."; loadConns();
  } catch (err) { $("#connMsg").innerHTML = `<span class="bad">${esc(err.message)}</span>`; }
};

async function discover(id) {
  $("#score").textContent = "Descubriendo… (reglas exactas, Presidio si está instalado y Claude para el texto libre)";
  const r = await api(`/empresas/connections/${id}/discover`, { method: "POST" });
  current = id; render(r); loadConns(); loadActions(); loadRights();
}
async function show(id) { current = id; render(await api(`/empresas/connections/${id}/datamap`)); loadActions(); }

function render({ datamap, evaluacion: ev }) {
  $("#score").innerHTML = `<div class="score ${ev.nivel === "crítico" ? "bad" : ev.nivel === "mejorable" ? "no" : "ok"}" style="font-size:44px;font-weight:700">${ev.puntaje}<small>/100</small></div>
    <p>Nivel ${esc(ev.nivel)} · ${ev.columnas_personales} columnas con datos personales, <span class="sens">${ev.columnas_sensibles} sensibles</span>.</p>
    <ul>${ev.hallazgos.map((h) => `<li class="bad">${esc(h.columna)}: ${esc(h.texto)}</li>`).join("")}</ul>
    <p class="hint">Descubrimiento: ${esc(datamap.modo)}</p>`;
  const rows = [];
  datamap.tablas.forEach((t) => t.columnas.forEach((c) => {
    const cats = Object.entries(c.categorias);
    if (!cats.length) return;
    rows.push(`<tr><td>${esc(t.tabla)}</td><td>${esc(c.columna)}</td><td>${t.filas}</td>
      <td>${cats.map(([k, v]) => `<span class="${v.sensible ? "sens" : ""}">${esc(v.etiqueta)}</span>`).join(", ")}</td>
      <td>${cats.map(([k, v]) => esc(v.metodo)).join(", ")}${cats.some(([k, v]) => v.evidencia) ? `<br><span class="hint">${esc(cats.find(([k, v]) => v.evidencia)[1].evidencia)}</span>` : ""}</td></tr>`);
  }));
  $("#map").innerHTML = "<tr><th>Tabla</th><th>Columna</th><th>Filas</th><th>Datos</th><th>Cómo se detectó</th></tr>" + rows.join("");
}

async function loadActions() {
  if (!current) return;
  const acts = await api(`/empresas/connections/${current}/actions`);
  $("#actions").innerHTML = "<tr><th>Acción</th><th>SQL</th><th>Estado</th><th></th></tr>" + acts.map((a) => {
    const e = a.ensayo;
    const info = [
      e ? (e.ok ? `ensayo (${esc(e.metodo)}): ${e.filas} filas` : `ensayo falló: ${esc(e.error)}`) : "",
      a.aprobada_por ? `aprobó: ${esc(a.aprobada_por)} · ${a.filas_afectadas} filas` : "",
      a.deshacer && a.estado === "aplicada" ? `deshacer cifrado hasta ${esc((a.deshacer.vence || "").slice(0, 10))}` : "",
      a.filas_restauradas != null ? `restauradas: ${a.filas_restauradas}` : "",
      (a.conflictos || []).length ? `<span class="bad">${a.conflictos.length} conflicto(s): no se pisaron cambios posteriores</span>` : "",
    ].filter(Boolean).join("<br>");
    return `<tr>
    <td><b>${esc(a.columna)}</b><br>${esc(a.descripcion || a.texto)}<br><span class="hint">${esc(a.texto)} · ${esc(a.origen)}</span></td>
    <td>${a.sql ? `<pre>${esc(a.sql.join(";\n"))};</pre>` : `<span class="hint">${a.operacion ? "se ve al ensayar" : "solo sugerencia"}</span>`}</td>
    <td><b>${esc(a.estado)}</b>${info ? `<br><span class="hint">${info}</span>` : ""}</td>
    <td>${["propuesta", "ensayada", "ensayo fallido"].includes(a.estado) ? `<button onclick="act('${a.id}','rehearse')">Ensayar</button>` : ""}
        ${a.estado === "ensayada" ? `<button onclick="applyA('${a.id}')">Aplicar</button>` : ""}
        ${a.estado === "aplicada" ? `<button class="ghost" onclick="act('${a.id}','revert')">Deshacer</button>` : ""}</td></tr>`;
  }).join("");
}
async function act(id, verb) { try { await api(`/empresas/actions/${id}/${verb}`, { method: "POST" }); } catch (e) { alertMsg(e); } loadActions(); }
async function applyA(id) {
  const who = prompt("¿Quién aprueba esta acción? Quedará en la bitácora.");
  if (!who) return;
  try { await api(`/empresas/actions/${id}/apply`, { method: "POST", body: JSON.stringify({ aprobado_por: who }) }); } catch (e) { alertMsg(e); }
  loadActions();
}
const alertMsg = (e) => { $("#connMsg").innerHTML = `<span class="bad">${esc(e.message)}</span>`; };

async function loadRights() {
  const rs = await api("/empresas/rights");
  $("#rights").innerHTML = rs.length ? rs.map((r) => `<div class="card" style="margin:8px 0">
    <b>${esc(r.tipo)}</b> de ${esc(r.titular.email || r.titular.rut || "titular")} · origen ${esc(r.origen)} ·
    <span class="${r.identidad_verificada ? "ok" : "bad"}">${r.identidad_verificada ? "identidad verificada (firma válida)" : "sin verificar"}</span> ·
    estado <b>${esc(r.estado)}</b> · plazo ${esc(r.plazos[0].vence)} (${esc(r.plazos[0].norma)})
    <div class="row" style="margin-top:6px">
      ${current && r.estado === "recibida" ? `<button onclick="resolveR('${r.id}')">Que el agente la resuelva</button>` : ""}
      ${r.estado === "en revisión" ? `<button onclick="closeR('${r.id}')">Marcar respondida</button>` : ""}
    </div>
    ${r.coincidencias.length ? `<ul>${r.coincidencias.map((m) => `<li>${esc(m.tabla)}.${esc(m.columna)}: ${m.filas} fila(s) ${m.sensible ? '<span class="sens">con datos de salud</span>' : ""}</li>`).join("")}</ul>` : ""}
    ${r.respuesta ? `<details><summary>Respuesta al titular (${esc(r.respuesta.redaccion)})</summary><pre>${esc(r.respuesta.asunto)}\n\n${esc(r.respuesta.cuerpo)}</pre></details>` : ""}
  </div>`).join("") : '<p class="hint">Sin solicitudes todavía. Envía una desde el panel de Personas con «Enviar a Argus Empresas».</p>';
}
async function resolveR(id) {
  try { await api(`/empresas/rights/${id}/resolve`, { method: "POST", body: JSON.stringify({ connection_id: current }) }); } catch (e) { alertMsg(e); }
  loadRights(); loadActions();
}
async function closeR(id) { await api(`/empresas/rights/${id}/close`, { method: "POST" }); loadRights(); }

health(); loadConns(); loadRights();
