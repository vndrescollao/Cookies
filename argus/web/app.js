// Panel de Argus: sin frameworks, para que corra con solo abrir el navegador.
const $ = (s) => document.querySelector(s);
let scopeToken = null, network = null, nodes = null, edges = null, currentFinding = null;
let selfieBlob = null, livenessFrames = 0, methods = {};

const api = async (path, opts = {}) => {
  const r = await fetch(path, { headers: { "Content-Type": "application/json" }, ...opts });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.detail || r.statusText);
  return j;
};
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const METHOD_LABEL = { otp_email: "Código por correo", oauth_google: "Iniciar sesión con Google", otp_sms: "Código por SMS",
  bio_github: "Código en bio de GitHub", oauth_github: "Iniciar sesión con GitHub", bio_url: "Código en una página o post",
  carnet_selfie: "Carnet + selfie", claveunica: "ClaveÚnica (simulada)" };
const PLACEHOLDER = { email: "tu@correo.cl", phone: "+56912345678", username: "tu_usuario", rut: "12345678-5", name: "Nombre Apellido Apellido" };

async function health() {
  const h = await api("/health");
  $("#health").textContent = `${h.llm_configurado ? "✅" : "⚠️ sin clave"} ${h.llm} · ${h.fuentes === "simuladas" ? "fuentes simuladas (perfiles ficticios)" : "fuentes reales"}`;
}

function fillMethods() {
  const k = $("#kind").value;
  $("#method").innerHTML = (methods[k] || []).map((m) => `<option value="${m}">${METHOD_LABEL[m] || m}</option>`).join("");
  $("#value").placeholder = PLACEHOLDER[k];
  $("#carnetBox").classList.add("hidden");
}

async function loadSeeds() {
  const { seeds, methods: m } = await api("/identity/seeds");
  methods = m; if (!$("#method").options.length) fillMethods();
  $("#seeds").innerHTML = seeds.map((s) => `<li>
      <span class="${s.verified ? "ok" : "no"}">${s.verified ? "✔ verificada" : "● pendiente"}</span>
      <b>${esc(s.kind)}</b> ${esc(s.value)} <span class="tag">${esc(METHOD_LABEL[s.method] || s.method)}</span>
      ${s.verified ? "" : verifyControls(s)}</li>`).join("");
  const anyVerified = seeds.some((s) => s.verified);
  $("#scanBtn").disabled = !anyVerified;
  $("#scanMsg").textContent = anyVerified ? "Solo se buscarán tus semillas verificadas." : "Verifica al menos una semilla.";
  if (anyVerified && !scopeToken) { try { scopeToken = (await api("/identity/scope", { method: "POST" })).scope_token; } catch {} }
}

function verifyControls(s) {
  if (s.method.startsWith("otp")) return `<input id="code-${s.id}" placeholder="código" size="8"><button onclick="verify('${s.id}')">Verificar</button>`;
  if (s.method === "bio_url") return `<input id="url-${s.id}" placeholder="https://… donde pegaste el código"><button onclick="verify('${s.id}')">Verificar</button>`;
  if (s.method === "carnet_selfie") return `<button onclick="verifyCarnet('${s.id}')">Verificar carnet + selfie</button>`;
  if (s.method.startsWith("oauth")) return `<a href="/identity/oauth/${s.method.split("_")[1]}/start?seed=${s.id}"><button type="button">Iniciar sesión</button></a>`;
  return `<button onclick="verify('${s.id}')">Verificar</button>`;
}

$("#kind").onchange = fillMethods;
$("#method").onchange = () => $("#carnetBox").classList.toggle("hidden", $("#method").value !== "carnet_selfie");
$("#seedForm").onsubmit = async (e) => {
  e.preventDefault();
  try {
    const r = await api("/identity/seeds", { method: "POST", body: JSON.stringify({ kind: $("#kind").value, value: $("#value").value, method: $("#method").value }) });
    $("#challenge").innerHTML = esc(r.instructions || "") + (r.demo_code ? ` <b>Código demo: ${r.demo_code}</b>` : "")
      + (r.oauth_url ? ` <a href="${r.oauth_url}">Iniciar sesión →</a>` : "");
    $("#value").value = "";
    await loadSeeds();
  } catch (err) { $("#challenge").innerHTML = `<span class="bad">${esc(err.message)}</span>`; }
};

async function verify(id) {
  const body = { seed_id: id, code: $(`#code-${id}`)?.value, url: $(`#url-${id}`)?.value };
  try { const r = await api("/identity/verify", { method: "POST", body: JSON.stringify(body) }); scopeToken = r.scope_token; $("#challenge").textContent = "Semilla verificada."; }
  catch (err) { $("#challenge").innerHTML = `<span class="bad">${esc(err.message)}</span>`; }
  loadSeeds();
}

$("#selfieBtn").onclick = async () => {
  // Prueba de vida mínima: 3 cuadros mientras la persona gira la cabeza. La imagen no sale del flujo de verificación.
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ video: true });
    const v = $("#cam"); v.srcObject = stream; v.classList.remove("hidden");
    $("#selfieMsg").textContent = "Gira lentamente la cabeza a la izquierda y a la derecha…";
    const c = document.createElement("canvas"); livenessFrames = 0;
    for (let i = 0; i < 3; i++) {
      await new Promise((r) => setTimeout(r, 900));
      c.width = v.videoWidth; c.height = v.videoHeight; c.getContext("2d").drawImage(v, 0, 0);
      livenessFrames++;
    }
    selfieBlob = await new Promise((r) => c.toBlob(r, "image/jpeg", 0.9));
    stream.getTracks().forEach((t) => t.stop()); v.classList.add("hidden");
    $("#selfieMsg").textContent = `Listo: ${livenessFrames} cuadros capturados.`;
  } catch (err) { $("#selfieMsg").textContent = "No se pudo abrir la cámara: " + err.message; }
};

async function verifyCarnet(id) {
  const fd = new FormData();
  fd.append("seed_id", id); fd.append("qr_text", $("#qr").value); fd.append("liveness_frames", livenessFrames);
  if (selfieBlob) fd.append("selfie", selfieBlob, "selfie.jpg");
  if ($("#carnetPhoto").files[0]) fd.append("carnet_photo", $("#carnetPhoto").files[0]);
  const r = await fetch("/identity/verify/carnet", { method: "POST", body: fd });
  const j = await r.json();
  if (!r.ok) { $("#challenge").innerHTML = `<span class="bad">${esc(j.detail)}</span>`; return; }
  scopeToken = j.scope_token; $("#challenge").textContent = "RUT verificado con carnet + selfie."; selfieBlob = null; loadSeeds();
}

async function loadTools() {
  const t = await api("/tools");
  $("#tools").innerHTML = "<tr><th>Herramienta</th><th>Agente</th><th>Semillas</th><th>Estado</th></tr>" + t.map((x) =>
    `<tr><td>${esc(x.label)}</td><td>${esc(x.agent)}</td><td>${esc(x.kinds.join(", "))}</td>
     <td class="${x.simulated || x.available ? "ok" : "no"}">${x.simulated ? "simulada" : x.available ? "lista" : "omitida · " + esc(x.reason)}</td></tr>`).join("");
}

// ── Grafo en vivo ──
const COLORS = { yo: "#7ee787", semilla: "#79c0ff", dato: "#ff7b72", cuenta: "#d2a8ff", perfil: "#d2a8ff",
  mencion: "#f0b72f", filtracion: "#ff7b72", registro_publico: "#ffa657" };
function initGraph() {
  nodes = new vis.DataSet([{ id: "yo", label: "Tú", color: COLORS.yo, shape: "dot", size: 28 }]);
  edges = new vis.DataSet([]);
  network = new vis.Network($("#graph"), { nodes, edges }, {
    nodes: { font: { color: "#e6edf3", size: 12 }, shape: "dot", size: 12 },
    edges: { color: "#30363d", arrows: { to: { enabled: false } } },
    physics: { stabilization: false, barnesHut: { springLength: 110 } },
  });
}
const addNode = (n) => { if (!nodes.get(n.id)) nodes.add(n); };
const addEdge = (a, b) => { const id = a + ">" + b; if (!edges.get(id)) edges.add({ id, from: a, to: b }); };
const feed = (html) => { const li = document.createElement("li"); li.innerHTML = html; $("#feed").prepend(li); };

$("#scanBtn").onclick = async () => {
  if (!scopeToken) scopeToken = (await api("/identity/scope", { method: "POST" })).scope_token;
  initGraph(); $("#feed").innerHTML = ""; $("#risk").innerHTML = ""; $("#findings").innerHTML = ""; $("#budget").innerHTML = "";
  $("#scanBtn").disabled = true;
  let scan;
  try { scan = await api("/scans", { method: "POST", body: JSON.stringify({ scope_token: scopeToken }) }); }
  catch (err) { scopeToken = null; $("#scanMsg").textContent = err.message; $("#scanBtn").disabled = false; return; }
  const es = new EventSource(scan.stream);
  es.addEventListener("inicio", (e) => {
    JSON.parse(e.data).semillas.forEach((s) => { addNode({ id: "seed:" + s.id, label: `${s.kind}: ${s.value}`, color: COLORS.semilla, size: 18 }); addEdge("yo", "seed:" + s.id); });
    const b = JSON.parse(e.data).presupuesto;
    feed(`Escaneo iniciado con alcance firmado. Presupuesto: ${Math.round(b.limite_s)} s, ${b.herramientas.max} herramientas, ${b.llm.max} llamadas al modelo.`);
  });
  es.addEventListener("presupuesto", (e) => { feed(`<span class="no">⏱ ${esc(JSON.parse(e.data).aviso)}</span>`); });
  es.addEventListener("agente", (e) => { const d = JSON.parse(e.data); feed(`🤖 <b>${esc(d.agente)}</b> ${esc(d.estado)}`); });
  es.addEventListener("herramienta", (e) => { const d = JSON.parse(e.data); feed(`🔧 ${esc(d.tool)}: <span class="${d.estado === "ok" ? "ok" : "no"}">${esc(d.estado)}</span> · ${d.hallazgos} hallazgos ${d.motivo ? "· " + esc(d.motivo) : ""}`); });
  es.addEventListener("hallazgo", (e) => {
    const f = JSON.parse(e.data);
    addNode({ id: "f:" + f.id, label: f.title.slice(0, 40), title: f.url, color: COLORS[f.category] || "#8b949e" });
    addEdge("seed:" + f.seed_id, "f:" + f.id);
    (f.exposed || []).forEach((a) => { const k = a.toLowerCase(); addNode({ id: "d:" + k, label: k, color: COLORS.dato, shape: "diamond", size: 9 }); addEdge("f:" + f.id, "d:" + k); });
  });
  es.addEventListener("resuelto", (e) => { const d = JSON.parse(e.data); if (!d.is_me) nodes.update({ id: "f:" + d.id, color: "#30363d", label: "(homónimo)" }); });
  es.addEventListener("riesgo", (e) => {
    const r = JSON.parse(e.data);
    $("#risk").innerHTML = `<div class="score ${r.level === "alto" ? "bad" : r.level === "medio" ? "no" : "ok"}">${r.score}<small>/100</small></div>
      <p>${esc(r.resumen)}</p><ul>${r.prioridades.map((p) => `<li>${esc(p)}</li>`).join("")}</ul><p class="hint">Análisis: ${esc(r.modo)}</p>${citasHtml(r.citas)}`;
  });
  es.addEventListener("fin", async (e) => { es.close(); feed("✅ Listo."); $("#scanBtn").disabled = false; const d = JSON.parse(e.data); lastScan = d.scan_id; showBudget(d.presupuesto, d.hallazgos); showFindings(lastScan); });
  es.addEventListener("error", (e) => { if (e.data) feed(`<span class="bad">${esc(JSON.parse(e.data).mensaje)}</span>`); es.close(); $("#scanBtn").disabled = false; });
};

// Citas legales validadas por el backend (ADR 0018): etiqueta, resumen y enlace a la fuente
function citasHtml(citas, titulo = "Fundamento legal") {
  if (!citas || !citas.length) return "";
  return `<details class="citas"><summary>${esc(titulo)} (${citas.length})</summary><ul>` + citas.map((c) =>
    `<li><a href="${esc(c.url)}" target="_blank" rel="noopener noreferrer">${esc(c.etiqueta)}</a> · ${esc(c.titulo)}` +
    `${c.vigencia && !c.vigencia.startsWith("vigente") ? ` <span class="no">(${esc(c.vigencia)})</span>` : ""}<br><span class="hint">${esc(c.resumen)}</span></li>`).join("") +
    `</ul><p class="hint">Resumen de Argus, no es texto legal. El enlace lleva al texto completo.</p></details>`;
}

const CORTE = { tiempo: "se acabó el tiempo", herramientas: "se alcanzó el tope de herramientas", llm: "se alcanzó el tope de llamadas al modelo" };
function showBudget(b, total) {
  if (!b) return;
  const corte = b.corte ? `<span class="no">Corte: ${b.motivos_corte.map((m) => CORTE[m] || m).join(", ")}. Resultados parciales.</span>` : `<span class="ok">Sin corte.</span>`;
  $("#budget").innerHTML = `Tiempo usado: ${b.usado_s} de ${Math.round(b.limite_s)} s · Herramientas: ${b.herramientas.usadas} de ${b.herramientas.max}` +
    ` (${esc(b.herramientas.nombres.join(", ") || "ninguna")}) · Modelo: ${b.llm.usadas} de ${b.llm.max} llamadas · ${corte}` +
    (total === 0 ? `<br>No encontré nada con estas semillas. En la demo solo existen los perfiles ficticios; Argus no inventa resultados.` : "");
}

async function showFindings(scanId) {
  const s = await api(`/scans/${scanId}`);
  $("#findings").innerHTML = "<tr><th>Hallazgo</th><th>Herramienta</th><th>¿Eres tú?</th><th>Datos expuestos</th><th></th></tr>" +
    s.findings.sort((a, b) => b.confidence - a.confidence).map((f) => `<tr>
      <td>${f.url ? `<a href="${esc(f.url)}" target="_blank" rel="noopener noreferrer">${esc(f.title)}</a>` : esc(f.title)}</td>
      <td>${esc(f.tool)}</td><td class="${f.is_me ? "ok" : "no"}">${f.is_me ? "sí" : "no"} (${Math.round(f.confidence * 100)}%)<br><span class="hint">${esc(f.reason)}</span></td>
      <td>${esc((f.exposed || []).join(", "))}</td>
      <td>${f.is_me ? `<button onclick="openTakedown('${f.id}')">Pedir eliminación</button>` : ""}</td></tr>`).join("");
}

async function openTakedown(id) {
  currentFinding = id;
  const d = await api(`/findings/${id}/takedown`);
  $("#tdTitle").textContent = d.asunto || "Sin solicitud automática";
  $("#tdAction").innerHTML = `${esc(d.clase)}: ${esc(d.accion)}${citasHtml(d.citas, "En qué se basa la solicitud")}`;
  $("#tdBody").value = d.cuerpo || "";
  $("#tdSend").disabled = !d.cuerpo; $("#tdEmpresa").disabled = !d.cuerpo;
  $("#tdDialog").showModal();
}
$("#tdClose").onclick = () => $("#tdDialog").close();
$("#tdSend").onclick = async () => {
  const r = await api(`/findings/${currentFinding}/takedown`, { method: "POST", body: JSON.stringify({ to: $("#tdTo").value, send: true }) });
  $("#tdAction").textContent = `Estado: ${r.estado}. Plazo de respuesta: ${r.plazos[0].vence} (${r.plazos[0].norma}).`;
};

$("#tdEmpresa").onclick = async () => {
  const r = await api(`/findings/${currentFinding}/takedown`, { method: "POST", body: JSON.stringify({ empresa: true }) });
  $("#tdAction").innerHTML = `Estado: ${esc(r.estado)}. Mírala llegar en el <a href="/empresas">panel de Empresas</a>.`;
};

$("#auditBtn").onclick = async () => {
  const a = await api("/audit");
  const v = a.verificacion;
  $("#audit").innerHTML = `<p class="${v.ok ? "ok" : "bad"}">${v.ok ? `✔ Cadena íntegra: ${v.entries} entradas` : `✘ Cadena rota en la entrada ${v.broken_at}`}</p>
    <table><tr><th>#</th><th>Hora</th><th>Actor</th><th>Acción</th><th>Hash</th></tr>${a.entradas.slice(-40).reverse().map((e) =>
    `<tr><td>${e.seq}</td><td>${esc(e.ts.slice(11, 19))}</td><td>${esc(e.actor)}</td><td>${esc(e.action)}</td><td><code>${esc(e.hash.slice(0, 12))}…</code></td></tr>`).join("")}</table>`;
};

const params = new URLSearchParams(location.search);
if (params.get("error")) $("#challenge").innerHTML = `<span class="bad">${esc(params.get("error"))}</span>`;
if (params.get("verified")) $("#challenge").textContent = "Cuenta verificada con inicio de sesión.";
health(); loadSeeds(); loadTools(); initGraph();

// ── Perfiles ficticios (fuentes simuladas) ─────────────────────────
let lastScan = null;
async function loadPerfiles() {
  const { fuentes, perfiles } = await api("/perfiles");
  if (fuentes !== "simuladas" || !perfiles.length) return;
  $("#perfiles").innerHTML = "Fuentes simuladas: usa una semilla de un perfil ficticio. " + perfiles.map((p) =>
    `<div><b>${esc(p.nombre)}</b> · ${esc(p.descripcion)}<br>` + Object.entries(p.semillas).map(([k, vs]) =>
      vs.map((v) => `<a href="#" class="pf" data-k="${esc(k)}" data-v="${esc(v)}">${esc(v)}</a>`).join(" ")).join(" · ") + "</div>").join("");
  document.querySelectorAll(".pf").forEach((a) => a.onclick = (e) => {
    e.preventDefault(); $("#kind").value = a.dataset.k; fillMethods(); $("#value").value = a.dataset.v;
  });
  const opts = perfiles.flatMap((p) => p.mensajes.map((m) => `<option>${esc(m)}</option>`));
  $("#peEjemplos").insertAdjacentHTML("beforeend", opts.join(""));
}

// ── Antes de enviar ────────────────────────────────────────────────
let peTimer = null;
const fmtK = (k) => k < 1 ? "menos de 1" : k < 10 ? k.toFixed(1) : Math.round(k).toLocaleString("es-CL");
async function preenvio() {
  const texto = $("#peText").value.trim();
  if (!texto) { $("#peOut").innerHTML = ""; return; }
  const r = await api("/preenvio/analizar", { method: "POST", body: JSON.stringify({ texto, scan_id: lastScan }) });
  const attrs = r.atributos.map((a) => `<span class="pe-attr ${a.sensible ? "sens" : ""}" title="${esc(a.nota)}">
      ${esc(a.tipo)}: <b>${esc(a.valor)}</b>${a.publico.length ? " · ya público" : ""}</span>`).join("");
  let html = `<div><span class="pe-k pe-${r.nivel}">${fmtK(r.k)}</span> personas calzan con lo que escribiste
    <span class="tag">${esc(r.nivel)}</span></div><p>${esc(r.mensaje)}</p>
    <div class="pe-attrs">${attrs || '<span class="hint">No se detectan atributos que te identifiquen.</span>'}</div>
    ${r.advertencias.map((w) => `<p class="bad">${esc(w)}</p>`).join("")}`;
  if (r.reescritura) {
    const w = r.reescritura;
    html += `<div class="pe-safe"><b>Versión más segura</b> (${fmtK(w.k)} personas${w.alcanza ? "" : ", aún bajo el umbral"}):
      <p>${esc(w.texto)}</p><ul>${w.cambios.map((c) => `<li>${esc(c.de)} → ${esc(c.a)}</li>`).join("")}</ul>
      <button id="peUse" type="button">Usar esta versión</button></div>`;
  }
  html += `<p class="hint">${esc(r.modo)} · ${esc(r.supuestos)}</p>`;
  html += citasHtml(r.fundamentos, "Por qué importa según la ley");
  $("#peOut").innerHTML = html;
  if (r.reescritura) $("#peUse").onclick = () => { $("#peText").value = r.reescritura.texto; preenvio(); };
}
$("#peText").oninput = () => { clearTimeout(peTimer); peTimer = setTimeout(() => preenvio().catch(() => {}), 350); };
$("#peEjemplos").onchange = () => { if ($("#peEjemplos").value) { $("#peText").value = $("#peEjemplos").value; preenvio(); } };
loadPerfiles().catch(() => {});
