// Argus · prototipo para PYMES. Funciona en dos modos:
// - Conectado: usa la API de Argus (mismo origen o ?api=URL).
// - Demo en este equipo: motor determinista en el navegador con el MISMO contrato de datos,
//   sin red. Lo usa si la API no responde, o con ?local=1. Todos los datos son ficticios.
(function () {
  "use strict";
  const D = window.ARGUS_DATOS;
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => Array.from(el.querySelectorAll(s));
  const esc = s => String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  const fmt = n => Number(n).toLocaleString("es-CL");
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const params = new URLSearchParams(location.search);

  /* ═══════════════════════ API ═══════════════════════ */
  const API = {
    base: params.get("api") || (location.protocol.startsWith("http") && !location.hostname.endsWith("github.io") ? location.origin : ""),
    on: false,
    logEl: null,
    log(line) {
      const el = $("#api-log");
      if (el.dataset.empty !== "no") { el.textContent = ""; el.dataset.empty = "no"; }
      el.textContent += line + "\n";
      el.scrollTop = el.scrollHeight;
    },
    async probe() {
      if (params.get("local") === "1" || !this.base) return false;
      try {
        const ctl = new AbortController();
        const t = setTimeout(() => ctl.abort(), 1500);
        const r = await fetch(this.base + "/health", { signal: ctl.signal });
        clearTimeout(t);
        this.on = r.ok;
      } catch { this.on = false; }
      return this.on;
    },
    async call(method, path, body, isForm) {
      if (!this.on) throw new Error("sin API");
      const opt = { method, headers: {} };
      if (body && !isForm) { opt.headers["Content-Type"] = "application/json"; opt.body = JSON.stringify(body); }
      if (isForm) opt.body = body;
      const r = await fetch(this.base + path, opt);
      const txt = await r.text();
      this.log(`${method} ${path} → ${r.status}${txt ? "  " + txt.slice(0, 160).replace(/\s+/g, " ") + (txt.length > 160 ? "…" : "") : ""}`);
      if (!r.ok) throw new Error(`${r.status}`);
      return txt ? JSON.parse(txt) : {};
    },
    url(u) { return /^https?:/.test(u) ? u : this.base + u; },
  };

  /* ═══════════════════════ Utilidades ═══════════════════════ */
  function parseCSV(text) {
    const rows = []; let row = [], f = "", q = false;
    text = text.replace(/^﻿/, "");
    const sep = (text.split("\n")[0].match(/;/g) || []).length > (text.split("\n")[0].match(/,/g) || []).length ? ";" : ",";
    for (let i = 0; i < text.length; i++) {
      const c = text[i];
      if (q) {
        if (c === '"') { if (text[i + 1] === '"') { f += '"'; i++; } else q = false; } else f += c;
      } else if (c === '"') q = true;
      else if (c === sep) { row.push(f); f = ""; }
      else if (c === "\n") { row.push(f.replace(/\r$/, "")); rows.push(row); row = []; f = ""; }
      else f += c;
    }
    if (f || row.length) { row.push(f); rows.push(row); }
    return { rows: rows.filter(r => r.some(x => x !== "")), sep };
  }
  function toCSV(rows, sep = ",") {
    return rows.map(r => r.map(v => {
      v = String(v ?? "");
      return /[",;\n]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v;
    }).join(sep)).join("\n") + "\n";
  }
  async function sha256(data) {
    try {
      const buf = typeof data === "string" ? new TextEncoder().encode(data) : data;
      const h = await crypto.subtle.digest("SHA-256", buf);
      return Array.from(new Uint8Array(h), b => b.toString(16).padStart(2, "0")).join("");
    } catch { return "no disponible en este navegador"; }
  }
  function blobFile(nombre, contenido, tipo) {
    const blob = contenido instanceof Blob ? contenido : new Blob([contenido], { type: tipo || "text/plain;charset=utf-8" });
    return { nombre, url: URL.createObjectURL(blob), blob };
  }
  const ext = n => (n.split(".").pop() || "").toLowerCase();
  // El ojo de Argus, animado a baja tasa de cuadros (ver .ojo-vivo en prototipo.css).
  // Solo el ojo (el travesaño de la A), para el avatar de cada mensaje: más grande y con párpado.
  const OJO_SOLO = cls => `<svg class="ojo-vivo ojo-solo ${cls || ""}" viewBox="36 80 72 38" aria-hidden="true"><g class="parpado"><path d="M100 98 C88 84 58 84 44 100 C58 114 90 114 100 98" fill="none" stroke="currentColor" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/><g class="pupila"><circle class="iris" cx="72" cy="99" r="7.5"/></g></g></svg>`;
  const OJO = cls => `<svg class="ojo-vivo ${cls || ""}" viewBox="10 2 116 146" aria-hidden="true"><path d="M18 142 C34 104 54 56 70 22 C76 8 84 8 88 22 C98 58 108 104 118 142 C112 116 106 104 100 98 C88 84 58 84 44 100 C58 114 90 114 100 98" fill="none" stroke="currentColor" stroke-width="9" stroke-linecap="round" stroke-linejoin="round"/><g class="pupila"><circle class="iris" cx="72" cy="99" r="7"/></g></svg>`;

  /* ═══════════════════════ Detectores ═══════════════════════ */
  function rutDV(n) { let s = 0, m = 2; for (const d of String(n).split("").reverse()) { s += +d * m; m = m === 7 ? 2 : m + 1; } const r = 11 - s % 11; return r === 11 ? "0" : r === 10 ? "K" : String(r); }
  function luhn(num) { let s = 0, alt = false; for (let i = num.length - 1; i >= 0; i--) { let d = +num[i]; if (alt) { d *= 2; if (d > 9) d -= 9; } s += d; alt = !alt; } return s % 10 === 0; }
  const RE = {
    rut: /\b(\d{1,2}\.?\d{3}\.?\d{3})-([\dkK])\b/g,
    email: /\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b/g,
    tel: /(?:\+?56\s?)?\b9[\s-]?\d{4}[\s-]?\d{4}\b/g,
    tarjeta: /\b(?:\d[ -]?){13,19}\b/g,
    cuenta: /\bcuenta (?:corriente|vista|rut|de ahorro)?\s*(?:N[°º]\s*)?([\d-]{6,})/gi,
    domicilio: /\b(?:domicilio|domiciliad[oa] en|dirección)\s*:?\s*([^\n,]+\d+[^\n,]*(?:,\s*[^\n,]+)?)/gi,
    nacimiento: /\b(?:fecha de nacimiento|nacid[oa] el)\s*:?\s*(\d{4}-\d{2}-\d{2}|\d{1,2}[/-]\d{1,2}[/-]\d{4})/gi,
    sindicato: /\b(?:afiliad[oa] al |)sindicato[^\n.,]*/gi,
    prevision: /\b(?:fonasa(?: [a-d])?|isapre [a-záéíóú]+|afp [a-záéíóú]+)\b/gi,
  };
  const SALUD = [
    ["vih", "VIH"], ["sida", "VIH"], ["diab[eé]t", "diabetes"], ["embaraz", "embarazo"], ["depresi", "depresión"],
    ["sertralina", "medicamento psiquiátrico"], ["fluoxetina", "medicamento psiquiátrico"], ["ansiedad", "ansiedad"],
    ["hipertens", "hipertensión"], ["losart", "medicamento"], ["metformina", "medicamento"], ["alergia", "alergia"],
    ["c[aá]ncer", "cáncer"], ["psiqui", "salud mental"], ["licencia m[eé]dica", "licencia médica"], ["lumbago", "diagnóstico"],
    ["epilep", "epilepsia"], ["asma", "asma"], ["sedaci[oó]n", "procedimiento"], ["antecedentes m[oó]rbidos", "antecedentes"],
    ["gineco", "salud sexual y reproductiva"],
  ].map(([p, l]) => [new RegExp("\\b" + p + "[\\wáéíóú]*", "gi"), l]);
  const TERCEROS = /\b(?:la mam[aá]|el pap[aá]|del marido|de la esposa|el marido|la esposa|(?:su|el|la) (?:hermano|hermana|hijo|hija)|contacto de emergencia)\b[^\n.;]*/gi;

  function maskRut(s) { const m = /(\d{1,2})\.?(\d{3})\.?(\d{3})-([\dkK])/.exec(s); return m ? `••.•••.${m[3]}-${m[4]}` : "••••"; }
  function maskEmail(s) { const [u, d] = s.split("@"); return (u.slice(0, 2) + "•••@" + d); }
  function maskTel(s) { const d = s.replace(/\D/g, ""); return "+56 9 •••• " + d.slice(-4); }
  function maskCard(s) { const d = s.replace(/\D/g, ""); return "•••• •••• •••• " + d.slice(-4); }
  function maskCuenta(s) { const d = s.replace(/\D/g, ""); return "••••••" + d.slice(-3); }

  function validRut(m) { const n = m[1].replace(/\./g, ""); return rutDV(n) === m[2].toUpperCase(); }
  function findCards(s) { const out = []; for (const m of s.matchAll(RE.tarjeta)) { const d = m[0].replace(/\D/g, ""); if (d.length >= 13 && d.length <= 19 && luhn(d)) out.push(m); } return out; }
  function findSalud(s) { const out = []; for (const [re, l] of SALUD) for (const m of s.matchAll(re)) out.push({ m, l }); return out; }

  /* ═══════════════════════ Catálogo de categorías ═══════════════════════ */
  const CAT = {
    salud: { etiqueta: "Datos de salud", sensible: true, riesgo: "alto",
      porque: "Diagnósticos, embarazos y medicamentos son datos sensibles: la Ley 21.719 los protege con más fuerza y su filtración puede discriminar a una persona en el trabajo o con su seguro. Escritos en una columna de texto libre, cualquiera que abre la planilla los ve.",
      base: "Prestación de salud (Ley 20.584). Acceso solo del equipo clínico." },
    sindicato: { etiqueta: "Afiliación sindical", sensible: true, riesgo: "alto",
      porque: "Es un dato sensible: puede usarse para discriminar. Solo debe conocerlo quien calcula la cuota sindical.",
      base: "Obligación legal (descuento de cuota sindical)." },
    tarjeta: { etiqueta: "Tarjetas completas", sensible: false, riesgo: "medio",
      porque: "Con el número completo se puede intentar compras a distancia. Ningún comercio necesita guardarlo: basta con los últimos 4 dígitos para identificar el pago.",
      base: "Pago (contrato). No debe guardarse completo." },
    cuenta: { etiqueta: "Cuenta bancaria", sensible: false, riesgo: "medio",
      porque: "Junto al RUT permite suplantar a la persona en transferencias o phishing dirigido.",
      base: "Pago de remuneraciones (contrato de trabajo)." },
    rut: { etiqueta: "RUT", sensible: false, riesgo: "medio",
      porque: "Identifica a la persona sin duda y une todo lo demás. Es necesario para boletas y fichas, pero no debe viajar en archivos que salen de la empresa.",
      base: "Ejecución del contrato y obligación tributaria." },
    nombre: { etiqueta: "Nombre", sensible: false, riesgo: "bajo",
      porque: "Identifica a la persona. Es normal tenerlo; el riesgo está en lo que queda junto a él.",
      base: "Ejecución del contrato de prestación." },
    contacto: { etiqueta: "Correo y teléfono", sensible: false, riesgo: "medio",
      porque: "Sirven para contactar al cliente, y también para estafarlo si se filtran junto a su historial.",
      base: "Ejecución del contrato (avisos y confirmación de horas)." },
    direccion: { etiqueta: "Dirección", sensible: false, riesgo: "bajo",
      porque: "Ubica a la persona en su casa. Guárdala solo si la usas.",
      base: "Ejecución del contrato." },
    nacimiento: { etiqueta: "Fecha de nacimiento", sensible: false, riesgo: "bajo",
      porque: "Junto a la comuna y el género basta para reidentificar a muchas personas.",
      base: "Prestación de salud (Ley 20.584)." },
    prevision: { etiqueta: "Previsión", sensible: false, riesgo: "bajo",
      porque: "Revela el tramo de ingresos (Fonasa A a D) o la isapre.",
      base: "Prestación de salud y cobro a la aseguradora." },
    terceros: { etiqueta: "Datos de terceros", sensible: false, riesgo: "bajo",
      porque: "Hay datos de personas que no son tus clientes (familiares, contactos). No consintieron nada y no tienes por qué guardarlos.",
      base: "Sin base clara: conviene no guardarlos." },
  };
  const OPC = {
    mover: { titulo: "Mover a un archivo clínico aparte", detalle: "Lo clínico sale de la planilla de uso diario y queda en un archivo restringido. En la planilla queda «Ver ficha F-1001»." },
    anular: { titulo: "Anular solo la frase sensible", detalle: "Se reemplaza por [dato anulado] y el resto del texto queda igual." },
    enmascarar: { titulo: "Enmascarar", detalle: "Se dejan visibles solo los últimos dígitos." },
    suprimir: { titulo: "Suprimir la columna", detalle: "Se vacía el dato. No se puede recuperar desde el archivo corregido." },
    mantener: { titulo: "Mantener y documentar", detalle: "Es necesario para operar: queda en el registro con su base legal." },
    generalizar: { titulo: "Dejar solo el año", detalle: "1988-03-14 pasa a 1988." },
  };
  const OPC_POR_CAT = {
    tabla: { salud: ["mover", "anular", "mantener"], sindicato: ["anular", "mantener"], tarjeta: ["enmascarar", "suprimir"],
      cuenta: ["enmascarar", "mantener"], rut: ["mantener", "enmascarar"], nombre: ["mantener"], contacto: ["mantener", "enmascarar"],
      direccion: ["mantener", "suprimir"], nacimiento: ["mantener", "generalizar"], prevision: ["mantener"], terceros: ["anular", "mantener"] },
    texto: { salud: ["anular", "mantener"], sindicato: ["anular", "mantener"], tarjeta: ["enmascarar"], cuenta: ["enmascarar", "mantener"],
      rut: ["enmascarar", "mantener"], contacto: ["enmascarar", "mantener"], direccion: ["anular", "mantener"],
      nacimiento: ["generalizar", "mantener"], prevision: ["mantener", "anular"], terceros: ["anular", "mantener"] },
  };

  /* ═══════════════════════ Motor local: tablas ═══════════════════════ */
  function colKind(name) {
    const n = name.toLowerCase();
    if (/^rut|run\b|rut_/.test(n)) return "rut";
    if (/nombre|apellido|paciente|cliente/.test(n)) return "nombre";
    if (/mail|correo/.test(n)) return "contacto";
    if (/tel|celular|fono|whats/.test(n)) return "contacto";
    if (/direcc|domicil|calle/.test(n)) return "direccion";
    if (/nacim|birth/.test(n)) return "nacimiento";
    if (/previs|isapre|fonasa/.test(n)) return "prevision";
    if (/tarjeta|card|pan\b/.test(n)) return "tarjeta";
    if (/cuenta|banco/.test(n)) return "cuenta";
    if (/diagn|observ|nota|coment|detalle|anamnesis/.test(n)) return "libre";
    return null;
  }

  function analyzeTable(rows, meta) {
    const header = rows[0].map(String), body = rows.slice(1);
    const total = body.length, out = [];
    header.forEach((h, ci) => {
      const vals = body.map(r => String(r[ci] ?? "")).filter(Boolean);
      if (!vals.length) return;
      let kind = colKind(h);
      const hit = (fn) => vals.filter(fn).length;
      const nRut = hit(v => [...v.matchAll(RE.rut)].some(validRut));
      const nCard = hit(v => findCards(v).length > 0);
      const nMail = hit(v => RE.email.test(v) && !(RE.email.lastIndex = 0));
      RE.email.lastIndex = 0;
      if (!kind || kind === "libre") {
        if (nRut > vals.length * .6) kind = "rut";
        else if (nCard > vals.length * .5) kind = "tarjeta";
        else if (nMail > vals.length * .6) kind = "contacto";
      }
      const push = (cat, cantidad, ejemplo, extra = {}) => {
        const c = CAT[cat];
        const opciones = OPC_POR_CAT.tabla[cat] || ["mantener"];
        out.push({ id: `${cat}:${h}`, donde: meta.nombre, columna: h, ci, categoria: cat, etiqueta: c.etiqueta, sensible: c.sensible,
          riesgo: c.riesgo, cantidad, total, ejemplo, porque: c.porque, base: c.base, opciones, elegida: opciones[0], ...extra });
      };
      if (kind === "rut") push("rut", nRut || vals.length, maskRut(vals.find(v => RE.rut.test(v)) || vals[0]));
      else if (kind === "nombre") push("nombre", vals.length, vals[0].split(" ")[0] + " •••");
      else if (kind === "contacto") push("contacto", vals.length, vals[0].includes("@") ? maskEmail(vals[0]) : maskTel(vals[0]));
      else if (kind === "direccion") push("direccion", vals.length, vals[0].replace(/\d+/g, "••••"));
      else if (kind === "nacimiento") push("nacimiento", vals.length, vals[0].slice(0, 4) + "-••-••");
      else if (kind === "prevision") push("prevision", vals.length, vals[0]);
      else if (kind === "tarjeta") push("tarjeta", nCard, maskCard(vals.find(v => findCards(v).length) || ""));
      else if (kind === "cuenta") push("cuenta", vals.length, maskCuenta(vals[0]));
      // Texto libre: salud y terceros escondidos.
      if (kind === "libre" || !kind) {
        const salud = vals.filter(v => findSalud(v).length);
        if (salud.length) {
          const terms = {};
          salud.forEach(v => findSalud(v).forEach(x => terms[x.l] = (terms[x.l] || 0) + 1));
          push("salud", salud.length, "«" + (salud.find(v => /sertralina|vih|embaraz/i.test(v)) || salud[0]).slice(0, 60) + "»",
            { detalle: Object.entries(terms).sort((a, b) => b[1] - a[1]).map(([t, n]) => `${t} (${n})`).join(", ") });
        }
        const ter = vals.filter(v => { TERCEROS.lastIndex = 0; return TERCEROS.test(v); });
        if (ter.length) push("terceros", ter.length, "«" + ter[0].slice(0, 60) + "»");
      }
    });
    return finish(out, meta, "tabla", { header, total });
  }

  /* ═══════════════════════ Motor local: documentos ═══════════════════════ */
  function spansOf(text) {
    const sp = [];
    const add = (cat, m, start, end) => sp.push({ cat, start, end, txt: text.slice(start, end) });
    for (const m of text.matchAll(RE.rut)) if (validRut(m)) add("rut", m, m.index, m.index + m[0].length);
    for (const m of text.matchAll(RE.email)) add("contacto", m, m.index, m.index + m[0].length);
    for (const m of text.matchAll(RE.tel)) add("contacto", m, m.index, m.index + m[0].length);
    for (const m of findCards(text)) add("tarjeta", m, m.index, m.index + m[0].length);
    for (const m of text.matchAll(RE.cuenta)) { const i = m.index + m[0].indexOf(m[1]); add("cuenta", m, i, i + m[1].length); }
    for (const m of text.matchAll(RE.domicilio)) { const i = m.index + m[0].indexOf(m[1]); add("direccion", m, i, i + m[1].length); }
    for (const m of text.matchAll(RE.nacimiento)) { const i = m.index + m[0].lastIndexOf(m[1]); add("nacimiento", m, i, i + m[1].length); }
    for (const m of text.matchAll(RE.sindicato)) add("sindicato", m, m.index, m.index + m[0].length);
    for (const m of text.matchAll(RE.prevision)) add("prevision", m, m.index, m.index + m[0].length);
    // Salud: se marca la frase completa donde aparece el término.
    for (const { m } of findSalud(text)) {
      let s = m.index, e = m.index + m[0].length;
      while (s > 0 && !/[\n.:;]/.test(text[s - 1])) s--;
      while (e < text.length && !/[\n.;]/.test(text[e])) e++;
      while (/\s/.test(text[s])) s++;
      add("salud", m, s, e);
    }
    TERCEROS.lastIndex = 0;
    for (const m of text.matchAll(TERCEROS)) add("terceros", m, m.index, m.index + m[0].length);
    // Quita solapes: gana el más largo y, a igual largo, el sensible.
    sp.sort((a, b) => (b.end - b.start) - (a.end - a.start) || (CAT[b.cat].sensible - CAT[a.cat].sensible));
    const kept = [];
    for (const s of sp) if (!kept.some(k => s.start < k.end && k.start < s.end)) kept.push(s);
    return kept.sort((a, b) => a.start - b.start);
  }

  function analyzeText(text, meta) {
    const spans = spansOf(text);
    const by = {};
    spans.forEach(s => (by[s.cat] = by[s.cat] || []).push(s));
    const out = Object.entries(by).map(([cat, list]) => {
      const c = CAT[cat], opciones = OPC_POR_CAT.texto[cat] || ["mantener"];
      const first = list[0].txt;
      const ejemplo = cat === "rut" ? maskRut(first) : cat === "tarjeta" ? maskCard(first) : cat === "cuenta" ? maskCuenta(first)
        : cat === "contacto" ? (first.includes("@") ? maskEmail(first) : maskTel(first)) : cat === "direccion" ? first.replace(/\d+/g, "••••")
        : cat === "nacimiento" ? first.slice(0, 4) + "-••-••" : "«" + first.slice(0, 60) + "»";
      return { id: cat, donde: meta.nombre, columna: null, categoria: cat, etiqueta: c.etiqueta, sensible: c.sensible, riesgo: c.riesgo,
        cantidad: list.length, total: null, ejemplo, porque: c.porque, base: c.base, opciones, elegida: opciones[0] };
    });
    const order = ["salud", "sindicato", "tarjeta", "cuenta", "rut", "contacto", "direccion", "nacimiento", "prevision", "terceros"];
    out.sort((a, b) => order.indexOf(a.categoria) - order.indexOf(b.categoria));
    return finish(out, meta, "texto", { text, spans });
  }

  function finish(hallazgos, meta, tipo, extra) {
    const order = ["salud", "sindicato", "tarjeta", "cuenta", "rut", "contacto", "terceros", "nombre", "direccion", "nacimiento", "prevision"];
    hallazgos.sort((a, b) => order.indexOf(a.categoria) - order.indexOf(b.categoria));
    const has = c => hallazgos.find(h => h.categoria === c);
    let p = 0;
    for (const h of hallazgos) {
      const frac = h.total ? Math.min(1, h.cantidad / h.total) : 1;
      if (h.sensible) p += 30 + 15 * frac;
      else if (h.categoria === "tarjeta" || h.categoria === "cuenta") p += 12 + 6 * frac;
      else if (h.categoria === "rut") p += 6;
      else if (h.categoria === "contacto") p += 4;
      else p += 2;
    }
    if ((has("salud") || has("sindicato")) && (has("rut") || has("nombre"))) p += 12;
    // Mismo sentido que el backend: 100 es bien protegido, 0 es lo peor.
    const riesgo = Math.min(100, Math.round(p));
    const puntaje = 100 - riesgo;
    const nivel = riesgo >= 75 ? "critico" : riesgo >= 50 ? "alto" : riesgo >= 25 ? "medio" : "bajo";
    return { origen: "local", tipo, conexion: { id: "local-" + Date.now(), nombre: meta.nombre, formato: meta.formato },
      puntaje, nivel, resumen: resumen(hallazgos, tipo, extra), hallazgos, ...extra, meta };
  }

  function resumen(h, tipo, extra) {
    const g = c => h.find(x => x.categoria === c);
    const quien = tipo === "tabla" ? (extra.header.some(x => /pacient|ficha/i.test(x)) ? "pacientes" : "personas") : null;
    const partes = [];
    const s = g("salud");
    if (s && tipo === "tabla") partes.push(`Tu planilla tiene datos de salud de ${s.cantidad} de ${s.total} ${quien}, escritos en «${s.columna}», en la misma fila que su ${g("nombre") ? "nombre" : ""}${g("nombre") && g("rut") ? " y " : ""}${g("rut") ? "RUT" : ""}.`);
    else if (s) partes.push(`El documento tiene ${s.cantidad} ${s.cantidad === 1 ? "dato" : "datos"} de salud junto al nombre de la persona.`);
    if (g("sindicato")) partes.push("También dice a qué sindicato está afiliada la persona, que es un dato sensible.");
    const t = g("tarjeta");
    if (t) partes.push(tipo === "tabla" ? `Además guarda ${t.cantidad} números de tarjeta completos.` : "Además aparece un número de tarjeta completo.");
    if (g("cuenta")) partes.push("Incluye un número de cuenta bancaria.");
    if (!partes.length) partes.push(h.length ? "Encontré datos personales comunes. Nada sensible, pero conviene documentarlos." : "No encontré datos personales.");
    return partes.join(" ");
  }

  /* ═══════════════════════ Motor local: corrección ═══════════════════════ */
  function anularFrases(v, cat) {
    if (cat === "salud") {
      return v.split(/(?<=[.;])\s*/).map(fr => findSalud(fr).length ? "[dato de salud anulado]" : fr).join(" ").replace(/\s+/g, " ").trim();
    }
    if (cat === "terceros") { TERCEROS.lastIndex = 0; return v.replace(TERCEROS, "[dato de tercero anulado]"); }
    return "[dato anulado]";
  }

  function corregirTabla(res) {
    const rows = res.meta.rows.map(r => r.slice());
    const header = rows[0];
    const fichaCol = header.findIndex(h => /^ficha|^id$/i.test(h));
    const cambios = [], restringido = [["ficha", "columna", "contenido_original"]];
    const salud = res.hallazgos.find(h => h.categoria === "salud");
    for (const h of res.hallazgos) {
      const op = h.elegida;
      if (op === "mantener") continue;
      for (let ri = 1; ri < rows.length; ri++) {
        const v = String(rows[ri][h.ci] ?? "");
        if (!v) continue;
        let nv = v, motivo = "";
        if (h.categoria === "salud") {
          if (!findSalud(v).length) continue;
          if (op === "mover") {
            const id = fichaCol >= 0 ? rows[ri][fichaCol] : `fila ${ri + 1}`;
            restringido.push([id, h.columna, v]);
            nv = `Ver ficha clínica ${id}`; motivo = "Dato de salud movido al archivo clínico restringido";
          } else { nv = anularFrases(v, "salud"); motivo = "Frase con dato de salud anulada"; }
        } else if (h.categoria === "terceros") {
          TERCEROS.lastIndex = 0;
          const cur = String(rows[ri][h.ci]);
          if (!TERCEROS.test(cur)) continue;
          nv = anularFrases(cur, "terceros"); motivo = "Dato de un tercero anulado";
        } else if (op === "enmascarar") {
          nv = h.categoria === "tarjeta" ? maskCard(v) : h.categoria === "rut" ? maskRut(v) : h.categoria === "cuenta" ? maskCuenta(v)
            : v.includes("@") ? maskEmail(v) : maskTel(v);
          motivo = h.categoria === "tarjeta" ? "Tarjeta enmascarada: quedan los últimos 4 dígitos" : "Dato enmascarado";
        } else if (op === "suprimir") { nv = ""; motivo = "Dato suprimido por minimización"; }
        else if (op === "generalizar") { nv = v.slice(0, 4); motivo = "Fecha generalizada al año"; }
        else if (op === "anular") { nv = anularFrases(v, h.categoria); motivo = "Dato anulado"; }
        if (nv !== v) {
          rows[ri][h.ci] = nv;
          const antes = h.categoria === "salud" || h.categoria === "terceros" ? "[texto clínico]" : h.categoria === "tarjeta" ? maskCard(v) : h.categoria === "rut" ? maskRut(v) : "••••";
          cambios.push({ donde: `fila ${ri + 1}`, columna: h.columna, antes, despues: nv, motivo });
        }
      }
    }
    return { rows, cambios, restringido: restringido.length > 1 ? restringido : null, salud };
  }

  function corregirTexto(res) {
    const text = res.text;
    const elegida = Object.fromEntries(res.hallazgos.map(h => [h.categoria, h.elegida]));
    let out = "", last = 0;
    const cambios = [];
    for (const s of res.spans) {
      const op = elegida[s.cat];
      out += text.slice(last, s.start);
      let nv = s.txt, motivo = "";
      if (op === "anular") { nv = s.cat === "salud" ? "[dato de salud anulado]" : s.cat === "sindicato" ? "[afiliación sindical anulada]" : s.cat === "direccion" ? "[domicilio anulado]" : s.cat === "terceros" ? "[dato de tercero anulado]" : "[dato anulado]"; motivo = "Anulado en la versión para compartir"; }
      else if (op === "enmascarar") {
        nv = s.cat === "rut" ? maskRut(s.txt) : s.cat === "tarjeta" ? maskCard(s.txt) : s.cat === "cuenta" ? maskCuenta(s.txt) : s.txt.includes("@") ? maskEmail(s.txt) : maskTel(s.txt);
        motivo = "Enmascarado";
      } else if (op === "generalizar") { nv = s.txt.slice(0, 4); motivo = "Generalizado al año"; }
      if (nv !== s.txt) cambios.push({ donde: `línea ${text.slice(0, s.start).split("\n").length}`, columna: CAT[s.cat].etiqueta, antes: "••••", despues: nv, motivo });
      out += nv; last = s.end;
    }
    out += text.slice(last);
    out = out.replace(/\[dato de salud anulado\](?:[.,;]?[ \t]*\n?[ \t]*\[dato de salud anulado\])+/g, "[datos de salud anulados]");
    return { text: out, cambios };
  }

  async function entregaLocal(res, modo) {
    const base = res.meta.nombre.replace(/\.[^.]+$/, "");
    const archivos = [];
    let cambios = [], corregido, restringido = null;
    if (res.tipo === "tabla") {
      const c = corregirTabla(res);
      cambios = c.cambios; restringido = c.restringido;
      if (res.meta.formato === "xlsx") corregido = blobFile(`${base}_corregido.xlsx`, ArgusXlsx.writeXlsx(c.rows, "Corregido"));
      else corregido = blobFile(`${base}_corregido.csv`, toCSV(c.rows, res.meta.sep), "text/csv;charset=utf-8");
      if (restringido) archivos.push({ ...blobFile(`${base}_clinico_RESTRINGIDO.csv`, toCSV(restringido), "text/csv;charset=utf-8"), desc: "Lo clínico, aparte. Guárdalo con acceso solo del equipo clínico." });
    } else {
      const c = corregirTexto(res);
      cambios = c.cambios;
      corregido = blobFile(`${base}_para_compartir.txt`, c.text);
      res.textoCorregido = c.text;
    }
    const detalle = blobFile(`${base}_detalle_de_cambios.csv`, toCSV([["donde", "columna", "antes", "despues", "motivo"], ...cambios.map(c => [c.donde, c.columna, c.antes, c.despues, c.motivo])]), "text/csv;charset=utf-8");
    const hashOrig = await sha256(res.meta.bytes);
    const hashCorr = await sha256(new Uint8Array(await corregido.blob.arrayBuffer()));
    const doc = blobFile(`${base}_documentacion.html`, documentacion(res, cambios, hashOrig, hashCorr, modo, corregido.nombre), "text/html;charset=utf-8");
    const pasos = pasosManuales(res);
    if (modo === "archivo") archivos.unshift({ ...corregido, desc: res.tipo === "tabla" ? "Tu planilla, ya corregida. Mismo formato que subiste." : "Versión para enviar a terceros (aseguradora, contador, abogado)." });
    archivos.push({ ...detalle, desc: `${cambios.length} cambios, uno por línea, para revisar o deshacer.` });
    archivos.push({ ...doc, desc: "Registro de lo que guardas, por qué y qué se corrigió. Listo para imprimir." });
    return { archivos, cambios, pasos, resumen: modo === "archivo" ? `Apliqué ${cambios.length} cambios.` : `Te dejo ${pasos.length} pasos para corregirlo tú.` };
  }

  function pasosManuales(res) {
    const pasos = [];
    for (const h of res.hallazgos) {
      if (h.elegida === "mantener") continue;
      const col = h.columna ? `la columna «${h.columna}»` : "el documento";
      const t = {
        mover: { titulo: `Saca lo clínico de ${col}`, detalle: `Copia ${col} a un archivo aparte, guardado en una carpeta a la que solo entra el equipo clínico. En la planilla, reemplaza cada texto por «Ver ficha» y el número de ficha.` },
        anular: { titulo: `Borra las frases sensibles en ${col}`, detalle: `Busca (Ctrl+F) ${h.categoria === "salud" ? "diagnósticos, embarazos o medicamentos" : "las menciones a familiares"} y reemplaza solo esa frase por [dato anulado].` },
        enmascarar: { titulo: `Enmascara ${col}`, detalle: h.categoria === "tarjeta" ? "Deja solo los últimos 4 dígitos. En Excel: =\"•••• \"&DERECHA(celda;4). Pide a tu procesador de pagos que guarde el resto." : "Deja visibles solo los últimos dígitos." },
        suprimir: { titulo: `Vacía ${col}`, detalle: "Si no la usas para atender ni cobrar, bórrala. Menos datos, menos riesgo." },
        generalizar: { titulo: `Deja solo el año en ${col}`, detalle: "En Excel: =AÑO(celda)." },
      }[h.elegida];
      if (t) pasos.push({ ...t, sql: null });
    }
    pasos.push({ titulo: "Guarda la documentación junto a la planilla", detalle: "Si la autoridad o un cliente pregunta, ese documento muestra qué datos tienes, por qué y qué hiciste.", sql: null });
    return pasos;
  }

  function documentacion(res, cambios, hashOrig, hashCorr, modo, nombreCorr) {
    const fecha = new Date().toLocaleString("es-CL");
    const inv = res.hallazgos.map(h => `<tr><td>${esc(h.etiqueta)}</td><td>${esc(h.columna || "texto")}</td><td>${h.total ? `${h.cantidad} de ${h.total}` : h.cantidad}</td><td>${h.sensible ? "Sí" : "No"}</td><td>${esc(h.base)}</td><td>${esc(OPC[h.elegida].titulo)}</td></tr>`).join("");
    const cam = cambios.slice(0, 200).map(c => `<tr><td>${esc(c.donde)}</td><td>${esc(c.columna)}</td><td>${esc(c.antes)}</td><td>${esc(c.despues)}</td><td>${esc(c.motivo)}</td></tr>`).join("");
    return `<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><title>Documentación de datos personales · ${esc(res.meta.nombre)}</title>
<style>body{font:15px/1.55 "IBM Plex Sans",system-ui,sans-serif;color:#141414;max-width:900px;margin:40px auto;padding:0 24px}h1{font-size:28px;margin:0 0 8px}h2{font-size:20px;margin:32px 0 8px;border-bottom:1px solid #141414;padding-bottom:6px}table{border-collapse:collapse;width:100%;font-size:13px}th,td{text-align:left;border-bottom:1px solid #E3E3DF;padding:6px}th{color:#5C5C5C;font-weight:500}code{font:12px "IBM Plex Mono",monospace;word-break:break-all}.n{border:1px solid #C9C9C4;border-radius:4px;padding:12px 16px;background:#F6F6F4}</style></head><body>
<h1>Registro de datos personales y bitácora de cambios</h1>
<p><b>Responsable:</b> Clínica Dental Sonrisa del Sur SpA (empresa ficticia de demostración)<br><b>Archivo revisado:</b> ${esc(res.meta.nombre)}<br><b>Fecha:</b> ${esc(fecha)}<br><b>Revisado por:</b> Argus, ${res.origen === "local" ? "motor determinista en el equipo" : "servidor Argus"}<br><b>Nivel de riesgo:</b> ${esc(res.nivel)} (${res.puntaje}/100)</p>
<h2>1. Qué datos personales guarda este archivo</h2>
<table><tr><th>Dato</th><th>Dónde</th><th>Cantidad</th><th>Sensible</th><th>Base legal sugerida</th><th>Decisión</th></tr>${inv}</table>
<h2>2. Cambios aplicados</h2>
<p>${modo === "archivo" ? `Se entregó el archivo corregido <code>${esc(nombreCorr)}</code> con ${cambios.length} cambios.` : `La empresa eligió aplicar las correcciones por su cuenta (${cambios.length} cambios propuestos).`}</p>
<table><tr><th>Dónde</th><th>Columna</th><th>Antes</th><th>Después</th><th>Motivo</th></tr>${cam}</table>
<h2>3. Integridad</h2>
<p>SHA-256 del archivo original:<br><code>${hashOrig}</code><br>SHA-256 del archivo corregido:<br><code>${hashCorr}</code></p>
<h2>4. Pendiente</h2>
<ul><li>Definir quién del equipo puede abrir el archivo clínico restringido.</li><li>Fijar cuánto tiempo se guardan los datos de pacientes inactivos.</li><li>Pedir al procesador de pagos que no envíe números de tarjeta completos.</li></ul>
<p class="n">Borrador generado automáticamente para una demostración con datos ficticios. Las bases legales son sugerencias y deben validarse con asesoría. La Ley 21.719 entra en vigencia el 15 de octubre de 2027 (Ley 21.855).</p>
</body></html>`;
  }

  /* ═══════════════════════ Motor local: antes de enviar ═══════════════════════ */
  const PRE = (() => {
    const att = D.atributos, pop = D.poblacion, CHILE = pop.chile;
    const HEALTH_GROUP_P = { "una infección crónica": 0.05, "una enfermedad crónica": 0.4, "un cáncer": 0.02, "una enfermedad grave": 0.05, "un tema de salud mental": 0.2, "un tema de salud": 0.6, "una condición del neurodesarrollo": 0.02 };
    const DECADE = { 2: "veinti tantos", 3: "treinta y tantos", 4: "cuarenta y tantos", 5: "cincuenta y tantos", 6: "sesenta y tantos", 7: "setenta y tantos", 8: "ochenta y tantos" };
    const DECADE_P = { 1: 0.14, 2: 0.15, 3: 0.15, 4: 0.14, 5: 0.13, 6: 0.1, 7: 0.06, 8: 0.03, 9: 0.006 };
    const REGION = { "Metropolitana": "la Región Metropolitana", "Biobío": "la Región del Biobío", "Maule": "la Región del Maule", "Ñuble": "la Región de Ñuble" };
    const COST = { comuna: 1, ocupacion: 1, edad: 1, lugar_trabajo: 1, origen: 2, salud: 3 };
    const reEsc = s => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

    function detect(text) {
      const low = text.toLowerCase(), out = [];
      const add = (tipo, valor, i, len, ladder, sensible, nota) => {
        if (out.some(a => i < a.end && a.start < i + len)) return;
        out.push({ tipo, valor, start: i, end: i + len, evidencia: text.slice(i, i + len), ladder, sensible: !!sensible, nota: nota || "" });
      };
      // Lugar de trabajo con nombre propio.
      const lt = /\b((?:la |el )?(?:UCI|urgencia|pabellón|turno de noche)?\s*(?:del |de la |en el |en la )?(?:Hospital|Clínica|Cesfam|Colegio|Liceo|Municipalidad|Universidad|Juzgado)(?: [A-ZÁÉÍÓÚÑ][\wáéíóúñ]+| de(?:l)?| la)+)/g;
      for (const m of text.matchAll(lt)) {
        const tipoLugar = /hospital|clínica|cesfam|uci/i.test(m[0]) ? "un centro de salud" : /colegio|liceo|universidad/i.test(m[0]) ? "un establecimiento educacional" : "una institución pública";
        add("lugar_trabajo", m[0].trim(), m.index + (m[0].length - m[0].trimStart().length), m[0].trim().length,
          [{ p: 0.0004, text: m[0].trim() }, { p: 0.03, text: tipoLugar }], false, "Un lugar de trabajo con nombre reduce el grupo a su dotación.");
      }
      for (const o of att.ocupaciones) {
        for (const w of new Set([o.f, o.m])) {
          const re = new RegExp("(?<![\\wáéíóúñ])" + reEsc(w) + "(?![\\wáéíóúñ])", "i");
          const m = re.exec(text);
          if (m) { add("ocupacion", w, m.index, w.length, [{ p: o.p, text: w }, { p: att.sectores[o.sector] || 0.05, text: `parte del personal de ${o.sector}` }, { p: att.trabajadores, text: "trabajador" }]); break; }
        }
      }
      for (const [com, [reg, n]] of Object.entries(pop.comunas)) {
        const re = new RegExp("(?<![\\wáéíóúñ])" + reEsc(com) + "(?![\\wáéíóúñ])");
        const m = re.exec(text);
        if (m && !out.some(a => m.index >= a.start && m.index < a.end)) {
          const rp = pop.regiones[reg];
          add("comuna", com, m.index, com.length, [{ p: n / CHILE, text: com }, { p: rp / CHILE, text: REGION[reg] || `la región de ${reg}` }, { p: 1, text: "Chile" }]);
        }
      }
      const ed = /\b(\d{2}) años\b/.exec(text);
      if (ed) { const d = Math.floor(+ed[1] / 10); add("edad", ed[1] + " años", ed.index, ed[0].length, [{ p: 0.014, text: ed[0] }, { p: DECADE_P[d] || 0.1, text: (DECADE[d] || "varios") + " años" }], false); }
      for (const s of att.salud) {
        const re = new RegExp("(?<![\\wáéíóúñ])" + reEsc(s.termino) + "(?![\\wáéíóúñ])", "i");
        const m = re.exec(text);
        if (m) add("salud", s.termino, m.index, s.termino.length, [{ p: s.p, text: m[0] }, { p: HEALTH_GROUP_P[s.grupo] || 0.3, text: s.grupo }], true, "Dato sensible: si te reidentifican, también sabrán esto.");
      }
      for (const o of att.origen) {
        for (const w of (o.termino ? [o.termino] : [o.f, o.m]).filter(Boolean)) {
          const re = new RegExp("(?<![\\wáéíóúñ])" + reEsc(w) + "(?![\\wáéíóúñ])", "i");
          const m = re.exec(text);
          if (m) { add("origen", w, m.index, m[0].length, [{ p: o.p, text: m[0] }, { p: o.p_grupo || 0.2, text: o.grupo === "extranjero" ? "de otro país" : o.grupo }], true); break; }
        }
      }
      return out.sort((a, b) => a.start - b.start);
    }
    const kOf = (attrs, lv) => attrs.reduce((k, a, i) => k * a.ladder[Math.min(lv[i] || 0, a.ladder.length - 1)].p, CHILE);
    function level(k) { return k < 5 ? ["critico", "Es muy probable que te identifiquen: casi nadie más calza con todo esto."] : k < 50 ? ["alto", "El grupo de personas que calza contigo es pequeño."] : k < 500 ? ["medio", "Te pueden acotar a un grupo mediano."] : ["bajo", "Hay muchas personas que calzan con lo que escribiste."]; }
    function minimal(attrs, target) {
      const lv = attrs.map(() => 0);
      let guard = 0;
      while (kOf(attrs, lv) < target && guard++ < 40) {
        let best = -1, bestScore = -Infinity;
        attrs.forEach((a, i) => {
          if (lv[i] + 1 >= a.ladder.length) return;
          const gain = Math.log(a.ladder[lv[i] + 1].p / a.ladder[lv[i]].p);
          const sc = gain / (COST[a.tipo] || 1);
          if (sc > bestScore) { bestScore = sc; best = i; }
        });
        if (best < 0) break;
        lv[best]++;
      }
      return lv;
    }
    function analyze(texto, target = 50) {
      const attrs = detect(texto);
      const lv0 = attrs.map(() => 0);
      const k = kOf(attrs, lv0);
      const [nivel, mensaje] = level(k);
      const advertencias = [];
      const sens = attrs.filter(a => a.sensible);
      if (sens.length && k < 50) advertencias.push("El dato sensible queda unido a un grupo chico: quien te identifique también sabrá eso.");
      const res = { atributos: attrs.map(a => ({ tipo: a.tipo, valor: a.valor, evidencia: a.evidencia, sensible: a.sensible, p: a.ladder[0].p, nota: a.nota, generalizacion: null })),
        k: Math.round(k * 1000) / 1000, nivel, mensaje, advertencias, k_objetivo: target, modo: "reglas en el navegador (demo)",
        supuestos: "k = población × producto de las fracciones que comparten cada atributo, suponiendo independencia. Población: Censo 2017; fracciones aproximadas.", reescritura: null };
      if (k < target && attrs.length) {
        const lv = minimal(attrs, target);
        let nt = "", last = 0; const cambios = [];
        attrs.forEach((a, i) => {
          nt += texto.slice(last, a.start);
          if (lv[i] > 0) { const g = a.ladder[lv[i]].text; nt += g; cambios.push({ de: a.evidencia, a: g, tipo: a.tipo }); res.atributos[i].generalizacion = g; }
          else nt += a.evidencia;
          last = a.end;
        });
        nt += texto.slice(last);
        const k2 = kOf(attrs, lv);
        res.reescritura = { texto: nt, cambios, k: Math.round(k2 * 1000) / 1000, nivel: level(k2)[0], alcanza: k2 >= target };
      }
      return res;
    }
    return { analyze };
  })();

  /* ═══════════════════════ Servicio (API o local) ═══════════════════════ */
  async function leerArchivo(file) {
    const formato = ext(file.name);
    const bytes = new Uint8Array(await file.arrayBuffer());
    const meta = { nombre: file.name, formato, bytes, file };
    if (formato === "xlsx") { meta.rows = await ArgusXlsx.readXlsx(bytes.buffer); meta.tipo = "tabla"; }
    else if (formato === "csv") { const p = parseCSV(new TextDecoder().decode(bytes)); meta.rows = p.rows; meta.sep = p.sep; meta.tipo = "tabla"; }
    else if (formato === "txt" || formato === "md") { meta.text = new TextDecoder().decode(bytes); meta.tipo = "texto"; }
    else throw new Error("Por ahora el prototipo lee Excel (.xlsx), CSV y texto.");
    return meta;
  }

  const Servicio = {
    async analizar(file) {
      const meta = await leerArchivo(file);
      const local = meta.tipo === "tabla" ? analyzeTable(meta.rows, meta) : analyzeText(meta.text, meta);
      if (API.on) {
        try {
          const fd = new FormData(); fd.append("archivo", file, file.name);
          const r = await API.call("POST", "/empresas/subir", fd, true);
          // Usamos la respuesta del servidor y conservamos lo local para marcar el documento.
          return { ...local, origen: "api", conexion: r.conexion, puntaje: r.puntaje ?? local.puntaje, nivel: r.nivel || local.nivel,
            resumen: r.resumen || local.resumen, acciones: r.acciones || [],
            hallazgos: (r.hallazgos || []).map((h, i) => ({ ...h, id: h.id || `api${i}`, etiqueta: h.etiqueta || CAT[h.categoria]?.etiqueta || h.categoria,
              porque: CAT[h.categoria]?.porque || "", base: CAT[h.categoria]?.base || "", opciones: null, elegida: "mantener" })) };
        } catch (e) { API.log(`↳ la API no respondió (${e.message}); sigo con el motor local.`); }
      } else {
        API.log(`POST /empresas/subir (motor local, mismo contrato) → ${local.hallazgos.length} hallazgos, nivel ${local.nivel}`);
      }
      return local;
    },
    async entregar(res, modo) {
      if (res.origen === "api") {
        try {
          const id = res.conexion.id;
          const out = { archivos: [], cambios: [], pasos: [] };
          if (modo === "archivo") {
            const ids = res.acciones.filter(a => a._ok !== false).map(a => a.id);
            const c = await API.call("POST", `/empresas/connections/${id}/corregir`, { acciones: ids });
            out.archivos.push(...(c.archivos || []).map(a => ({ ...a, url: API.url(a.url), desc: "Archivo corregido por Argus." })));
            out.cambios = c.cambios || []; out.resumen = c.resumen;
          } else {
            const c = await API.call("GET", `/empresas/connections/${id}/correcciones`);
            out.pasos = c.pasos || [];
          }
          const d = await API.call("GET", `/empresas/connections/${id}/documentacion`);
          out.archivos.push(...(d.archivos || []).map(a => ({ ...a, url: API.url(a.url), desc: "Documentación generada por Argus." })));
          return out;
        } catch (e) {
          API.log(`↳ la API no respondió (${e.message}); preparo la entrega con el motor local.`);
          const meta = await leerArchivo(res.meta.file);
          res = meta.tipo === "tabla" ? analyzeTable(meta.rows, meta) : analyzeText(meta.text, meta);
        }
      }
      API.log(`${modo === "archivo" ? "POST /empresas/connections/{id}/corregir" : "GET /empresas/connections/{id}/correcciones"} (motor local)`);
      return entregaLocal(res, modo);
    },
    async preenvio(texto) {
      if (API.on) {
        try { return { ...(await API.call("POST", "/preenvio/analizar", { texto })), origen: "api" }; }
        catch (e) { API.log(`↳ /preenvio/analizar no respondió (${e.message}); uso las reglas locales.`); }
      } else API.log("POST /preenvio/analizar (reglas locales, mismo contrato)");
      return { ...PRE.analyze(texto), origen: "local" };
    },
  };

  /* ═══════════════════════ Vista: Revisar ═══════════════════════ */
  let actual = null;
  const NIVEL = { critico: "crítico", alto: "alto", medio: "medio", bajo: "bajo" };
  const OPC_CORTA = { mover: "Mover a archivo aparte", anular: "Borrar la frase", enmascarar: "Dejar últimos dígitos", suprimir: "Vaciar", mantener: "Dejar igual", generalizar: "Dejar solo el año" };
  function fileFromEjemplo(id) {
    const e = D.ejemplos.find(x => x.id === id);
    return new File([e.contenido], e.archivo, { type: e.formato === "csv" ? "text/csv" : "text/plain" });
  }
  function renderEjemplos() {
    const desc = { clinica_csv: "40 pacientes con observaciones escritas a mano.", ficha: "Antecedentes médicos, contacto y pago.", contrato: "Datos bancarios y afiliación sindical." };
    $("#ejemplos").innerHTML = D.ejemplos.map(e => `<button class="ej" data-ej="${e.id}"><span class="ext">${esc(e.formato)}</span><span><b>${esc(e.nombre)}</b><span>${esc(desc[e.id] || "")}</span></span></button>`).join("");
    $$("#ejemplos .ej").forEach(b => b.onclick = () => revisar(fileFromEjemplo(b.dataset.ej)));
  }
  function paso(n) {
    $$("#stepper li").forEach(li => { const s = +li.dataset.s; li.classList.toggle("ok", s < n); if (s === n) li.setAttribute("aria-current", "step"); else li.removeAttribute("aria-current"); });
  }
  function mostrar(id) { ["subir", "cargando", "error", "resultado", "entrega"].forEach(x => $("#" + x).classList.toggle("hide", !id.includes(x))); }
  const PASOS = ["Abriendo el archivo", "Buscando RUT, correos, teléfonos y tarjetas", "Leyendo las notas escritas a mano", "Preparando la propuesta"];

  async function revisar(file) {
    paso(2); mostrar(["cargando"]);
    window.scrollTo(0, 0);
    $("#c-titulo").textContent = `Revisando ${file.name}`;
    const ol = $("#pasos");
    ol.innerHTML = PASOS.map(p => `<li><span>${p}<span class="puntos" aria-hidden="true"></span></span></li>`).join("");
    const lis = $$("li", ol);
    const prom = Servicio.analizar(file).then(r => ({ r }), e => ({ e }));
    for (let i = 0; i < lis.length; i++) { lis[i].className = "on"; await sleep(i === 2 ? 600 : 350); lis[i].className = "ok"; }
    const { r, e } = await prom;
    if (e) {
      paso(1); mostrar(["subir", "error"]);
      $("#error").innerHTML = `<h2>No pudimos leer «${esc(file.name)}»</h2><p>${esc(e.message)}</p><div class="row"><button class="btn pri" id="err-otra">Elegir otro archivo</button><button class="btn" id="err-ej">Probar con el ejemplo</button></div>`;
      $("#err-otra").onclick = () => $("#file").click();
      $("#err-ej").onclick = () => revisar(fileFromEjemplo("clinica_csv"));
      return;
    }
    actual = r;
    renderResultado(r);
  }

  function opcionesHTML(h) {
    if (!h.opciones || h.opciones.length < 2) return "";
    return `<fieldset class="seg-opc"><legend>Qué hacer</legend>${h.opciones.map(o => `<label><input type="radio" name="op-${esc(h.id)}" value="${o}" ${o === h.elegida ? "checked" : ""}><span>${OPC_CORTA[o]}</span></label>`).join("")}</fieldset>
      <p class="opc-det" data-det="${esc(h.id)}">${esc(OPC[h.elegida].detalle)}</p>`;
  }

  function titular(r) {
    return { critico: "Hay que corregir este archivo", alto: "Conviene corregir esto pronto", medio: "Hay algunos detalles por mejorar", bajo: "Está bien guardado" }[r.nivel] || "Revisión lista";
  }

  function renderResultado(r) {
    paso(2); mostrar(["resultado", "entrega"]);
    const el = $("#resultado");
    const urgentes = r.hallazgos.filter(h => r.origen === "api" ? h.riesgo !== "bajo" : h.opciones && h.opciones[0] !== "mantener");
    const resto = r.hallazgos.filter(h => !urgentes.includes(h));
    const n = h => h.total ? `${fmt(h.cantidad)} de ${fmt(h.total)} filas` : `${fmt(h.cantidad)} ${h.cantidad === 1 ? "vez" : "veces"}`;
    const card = h => `<article class="hall" data-id="${esc(h.id)}">
        <div class="hall-top"><h3>${esc(h.etiqueta)}${h.columna ? ` en <span class="mono">«${esc(h.columna)}»</span>` : ""}</h3><span class="chip ${h.sensible ? "sens" : h.riesgo}">${h.sensible ? "Sensible" : "Riesgo " + h.riesgo}</span></div>
        <p>${esc(h.porque)}</p>
        <p class="ej-dato"><span class="mono">${esc(h.ejemplo)}</span><span class="mut">${n(h)}</span></p>
        ${opcionesHTML(h)}</article>`;
    const fila = h => `<li><div><b>${esc(h.etiqueta)}</b>${h.columna ? ` <span class="mono mut">${esc(h.columna)}</span>` : ""}<span class="mut">${esc(h.base || "")}</span></div><span class="mut">${n(h)}</span></li>`;
    const acciones = r.origen === "api" && r.acciones?.length ? `<div class="card stack"><h2>Lo que Argus va a corregir</h2><div class="opc">${r.acciones.map(a => `<label><input type="checkbox" data-acc="${esc(a.id)}" checked><span><b>${esc(a.descripcion)}</b></span></label>`).join("")}</div></div>` : "";
    const doc = r.tipo === "texto" ? `<details class="card plain"><summary>Ver el documento con lo encontrado marcado</summary><div class="doc" style="margin-top:var(--sp3)">${marcarDoc(r.text, r.spans)}</div></details>` : "";
    el.innerHTML = `
      <div class="card veredicto">
        <div class="ver-top"><span class="archivo-nombre mono">${esc(r.meta?.nombre || r.conexion?.nombre || "")}</span><button class="btn sm" id="otra">Revisar otro archivo</button></div>
        <div class="resumen">
          <div class="puntaje"><b>${r.puntaje}<span class="de">/100</span></b><div class="meter" data-n="${r.nivel}" role="img" aria-label="Puntaje de protección ${r.puntaje} de 100"><i style="width:${Math.max(3, r.puntaje)}%"></i></div><span class="nivel" data-n="${r.nivel}">Riesgo ${NIVEL[r.nivel] || r.nivel}</span></div>
          <div class="stack" style="gap:var(--sp2)"><h2 class="titular">${esc(titular(r))}</h2><p class="frase">${esc(r.resumen)}</p></div>
        </div>
      </div>
      ${urgentes.length ? `<section class="stack"><h2>Qué corregir <span class="cuenta">${urgentes.length}</span></h2><div class="halls">${urgentes.map(card).join("")}</div></section>` : `<div class="card ok-card"><h2>No hay nada urgente</h2><p>Los datos que guardas son los normales para tu negocio. Igual te dejamos la documentación.</p></div>`}
      ${acciones}
      ${resto.length ? `<details class="card plain"><summary>Datos que puedes mantener <span class="cuenta">${resto.length}</span></summary><p class="mut" style="margin:var(--sp3) 0">Son necesarios para atender o cobrar. Quedan en la documentación con su base legal.</p><ul class="mantener">${resto.map(fila).join("")}</ul></details>` : ""}
      ${doc}
      <p class="nota">${r.origen === "local" ? "Revisado en este equipo: el archivo no salió del navegador." : "Revisado por el servidor de Argus."}</p>`;
    $("#otra").onclick = () => { paso(1); mostrar(["subir"]); $("#file").value = ""; window.scrollTo(0, 0); };
    $$('input[type=radio]', el).forEach(inp => inp.onchange = () => {
      const h = r.hallazgos.find(x => `op-${x.id}` === inp.name); h.elegida = inp.value;
      $(`[data-det="${CSS.escape(h.id)}"]`, el).textContent = OPC[h.elegida].detalle;
    });
    $$('input[data-acc]', el).forEach(inp => inp.onchange = () => { const a = r.acciones.find(x => String(x.id) === inp.dataset.acc); a._ok = inp.checked; });
    renderEntregaOpciones(r);
    window.scrollTo(0, 0);
    $(".titular", el).setAttribute("tabindex", "-1"); $(".titular", el).focus({ preventScroll: true });
  }

  function marcarDoc(text, spans) {
    let out = "", last = 0;
    for (const s of spans) {
      out += esc(text.slice(last, s.start));
      out += `<mark class="${CAT[s.cat].sensible ? "s" : ""}" title="${esc(CAT[s.cat].etiqueta)}">${esc(s.txt)}</mark>`;
      last = s.end;
    }
    return out + esc(text.slice(last));
  }

  function renderEntregaOpciones(r) {
    const el = $("#entrega");
    el.innerHTML = `<div class="stack" style="gap:var(--sp4)">
      <h2>¿Cómo quieres la solución?</h2>
      <div class="elige" role="radiogroup" aria-label="Cómo recibir la solución">
        <label><input type="radio" name="modo" value="archivo" checked><b>Corrígelo por mí</b><span>${r.tipo === "tabla" ? "Te devolvemos tu planilla corregida, en el mismo formato." : "Te devolvemos una versión lista para compartir."}</span></label>
        <label><input type="radio" name="modo" value="correcciones"><b>Lo corrijo yo</b><span>Te damos los pasos para que tú o tu equipo hagan los cambios.</span></label>
      </div>
      <div class="row"><button class="btn pri lg" id="entregar">Corregir y descargar</button><span class="mut">Incluye la documentación para la Ley 21.719.</span></div>
      <div id="entrega-res" class="stack hide" style="gap:var(--sp4)" aria-live="polite"></div></div>`;
    $$('input[name=modo]', el).forEach(i => i.onchange = () => { $("#entregar").textContent = i.value === "archivo" ? "Corregir y descargar" : "Ver los pasos"; });
    $("#entregar").onclick = async () => {
      const modo = $('input[name=modo]:checked', el).value;
      const btn = $("#entregar"); btn.disabled = true; const t = btn.textContent; btn.textContent = "Preparando…";
      let out;
      try { out = await Servicio.entregar(r, modo); }
      catch (e) { btn.disabled = false; btn.textContent = t; $("#entrega-res").innerHTML = `<p class="aviso">No pudimos preparar la entrega: ${esc(e.message)}. Inténtalo de nuevo.</p>`; $("#entrega-res").classList.remove("hide"); return; }
      btn.disabled = false; btn.textContent = t;
      paso(3); $$("#stepper li").forEach(li => li.classList.toggle("ok", +li.dataset.s <= 3));
      const res = $("#entrega-res");
      const [princ, ...otros] = modo === "archivo" ? out.archivos : [null, ...out.archivos];
      const docu = otros.find(a => /documentacion|registro/i.test(a.nombre)) || otros[otros.length - 1];
      const fileRow = a => `<li class="archivo"><span class="ext">${esc(ext(a.nombre))}</span><div><b>${esc(a.nombre)}</b><span>${esc(a.desc || "")}</span></div><a class="btn sm" href="${esc(a.url)}" download="${esc(a.nombre)}"${ext(a.nombre) === "html" ? ' target="_blank" rel="noopener"' : ""}>Descargar</a></li>`;
      const hero = princ ? `<div class="hero-dl"><div><h3>${esc(princ.nombre)}</h3><p class="mut">${esc(princ.desc || "")}</p></div><a class="btn pri lg" href="${esc(princ.url)}" download="${esc(princ.nombre)}">Descargar archivo corregido</a></div>` : "";
      const pasos = modo === "correcciones" ? `<ol class="pasos-fix">${out.pasos.map(p => `<li><b>${esc(p.titulo)}</b><p>${esc(p.detalle)}</p>${p.sql ? `<pre>${esc(p.sql)}</pre>` : ""}</li>`).join("")}</ol>` : "";
      const cambios = modo === "archivo" && out.cambios?.length ? `<details class="plain"><summary>Ver ejemplos de los cambios</summary><ul class="antes-despues">${out.cambios.slice(0, 6).map(c => `<li><span class="mono mut">${esc(c.donde)} · ${esc(c.columna)}</span><span><s>${esc(c.antes)}</s> → <b>${esc(c.despues)}</b></span></li>`).join("")}</ul></details>` : "";
      const prev = r.tipo === "texto" && modo === "archivo" && r.textoCorregido ? `<details class="plain"><summary>Ver la versión para compartir</summary><div class="doc" style="margin-top:var(--sp3)">${esc(r.textoCorregido)}</div></details>` : "";
      res.innerHTML = `<div class="listo"><h2>${modo === "archivo" ? `Listo: ${fmt(out.cambios?.length || 0)} cambios aplicados` : "Estos son los pasos"}</h2></div>${hero}${pasos}${cambios}${prev}
        <h3>También te dejamos</h3><ul class="archivos">${otros.map(fileRow).join("")}</ul>
        ${docu && ext(docu.nombre) === "html" ? `<div class="row"><a class="btn" href="${esc(docu.url)}" target="_blank" rel="noopener">Abrir la documentación</a></div>` : ""}`;
      res.classList.remove("hide");
      res.scrollIntoView({ behavior: "auto", block: "start" });
    };
  }

  /* ═══════════════════════ Vista: Antes de enviar ═══════════════════════ */
  const EJ_PRE = [
    ["Enfermera", "Soy enfermera en la UCI del Hospital Regional de Concepción, tengo 41 años y me diagnosticaron depresión. ¿Puedo pedir licencia sin que se entere mi jefatura?"],
    ["Recepcionista", "Trabajo de recepcionista en una clínica dental de Chiguayante y tengo 34 años. Una paciente con VIH me pidió cambiar su hora, ¿cómo le respondo sin incomodarla?"],
    ["Comerciante", "Tengo 67 años, soy comerciante mapuche de Chillán Viejo y vendo alimentos al Estado. Tengo diabetes. ¿Me conviene pasarme a boleta electrónica?"],
  ];
  function renderPreEjemplos() {
    $("#pre-ejemplos").innerHTML = EJ_PRE.map(([n], i) => `<button class="btn sm" data-pe="${i}">${n}</button>`).join("");
    $$("#pre-ejemplos button").forEach(b => b.onclick = () => { $("#pre-texto").value = EJ_PRE[+b.dataset.pe][1]; preRevisar(); });
    $("#pre-btn").onclick = () => preRevisar();
    $("#pre-texto").onkeydown = e => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) preRevisar(); };
  }
  function marcarPre(texto, atributos) {
    const spans = [];
    for (const a of atributos) { const i = texto.indexOf(a.evidencia); if (i >= 0 && !spans.some(s => i < s.e && s.s < i + a.evidencia.length)) spans.push({ s: i, e: i + a.evidencia.length, a }); }
    spans.sort((x, y) => x.s - y.s);
    let out = "", last = 0;
    for (const sp of spans) { out += esc(texto.slice(last, sp.s)) + `<mark class="${sp.a.sensible ? "s" : ""}">${esc(texto.slice(sp.s, sp.e))}</mark>`; last = sp.e; }
    return out + esc(texto.slice(last));
  }
  /* ═══════════════════════ Antes de enviar: tokenizar archivos ═══════════════════════ */
  // Reemplaza cada dato personal por un token estable ([RUT_1], [CORREO_2]…). El mismo valor
  // recibe siempre el mismo token, así la IA puede razonar sobre él sin verlo. La tabla de
  // tokens queda solo en este navegador (sessionStorage) y se descarga para revertir.
  const TOK_PRE = { rut: "RUT", tarjeta: "TARJETA", cuenta: "CUENTA", direccion: "DIRECCION", nacimiento: "FECHA_NAC",
    sindicato: "SINDICATO", prevision: "PREVISION", salud: "SALUD", terceros: "TERCERO", nombre: "NOMBRE", correo: "CORREO", telefono: "TELEFONO" };
  const TOK_ETQ = { rut: "RUT", tarjeta: "Tarjeta", cuenta: "Cuenta bancaria", direccion: "Dirección", nacimiento: "Fecha de nacimiento",
    sindicato: "Afiliación sindical", prevision: "Previsión", salud: "Salud", terceros: "Datos de terceros", nombre: "Nombre", correo: "Correo", telefono: "Teléfono" };
  const SENS_TOK = new Set(["salud", "sindicato"]);
  const RE_NOMBRE = /\b(?:[Nn]ombre(?: completo)?|[Pp]aciente|[Tt]rabajador[a]?|[Cc]liente|[Pp]rofesional tratante|[Ss]r\.?|[Ss]ra\.?|[Dd]r\.?|[Dd]ra\.?|[Dd]on|[Dd]oña)\s*:?\s+([A-ZÁÉÍÓÚÑ][a-záéíóúñ]+(?:\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+){1,3})/g;
  function tokCat(cat, txt) { return cat === "contacto" ? (txt.includes("@") ? "correo" : "telefono") : cat; }
  const Tok = {
    mapa: new Map(), cuenta: {},
    reset() { this.mapa = new Map(); this.cuenta = {}; },
    de(cat, valor) {
      const v = valor.trim(); if (!v) return valor;
      const k = cat + "\u0000" + v.toLowerCase();
      if (!this.mapa.has(k)) { this.cuenta[cat] = (this.cuenta[cat] || 0) + 1; this.mapa.set(k, { token: `[${TOK_PRE[cat]}_${this.cuenta[cat]}]`, cat, valor: v, veces: 0 }); }
      const e = this.mapa.get(k); e.veces++; return e.token;
    },
    texto(t) {
      const sp = spansOf(t).map(x => ({ ...x, cat: tokCat(x.cat, x.txt) }));
      RE_NOMBRE.lastIndex = 0;
      for (const m of t.matchAll(RE_NOMBRE)) { const i = m.index + m[0].lastIndexOf(m[1]); if (!sp.some(x => i < x.end && x.start < i + m[1].length)) sp.push({ cat: "nombre", start: i, end: i + m[1].length, txt: m[1] }); }
      sp.sort((a, b) => a.start - b.start);
      let out = "", last = 0;
      for (const x of sp) { out += t.slice(last, x.start) + this.de(x.cat, x.txt); last = x.end; }
      return out + t.slice(last);
    },
    tabla(rows) {
      const [cab, ...datos] = rows;
      const tipos = cab.map(c => { const k = colKind(String(c)); return k === "contacto" ? (/mail|correo/i.test(c) ? "correo" : "telefono") : k; });
      return [cab, ...datos.map(r => r.map((celda, j) => {
        const v = celda == null ? "" : String(celda), k = tipos[j];
        if (!v.trim()) return v;
        if (k && k !== "libre" && TOK_PRE[k]) return this.de(k, v);
        return this.texto(v);
      }))];
    },
    restaurar(t) {
      const por = new Map([...this.mapa.values()].map(e => [e.token, e.valor]));
      return t.replace(/\[[A-Z_]+_\d+\]/g, x => por.get(x) || x);
    },
  };
  function csvDe(rows, sep) { const q = v => { let s = v == null ? "" : String(v); if (/^[=+\-@\t\r]/.test(s)) s = "'" + s; return /["\n;,]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s; }; return rows.map(r => r.map(q).join(sep || ",")).join("\n"); }
  async function tokenizar(file) {
    const el = $("#tok-res");
    let meta;
    try { meta = await leerArchivo(file); }
    catch (e) { el.innerHTML = `<p class="aviso">${esc(e.message)}</p>`; return; }
    Tok.reset();
    const base = file.name.replace(/\.[^.]+$/, "");
    let salida, nombre, vista;
    if (meta.tipo === "tabla") {
      const rows = Tok.tabla(meta.rows);
      salida = csvDe(rows, meta.sep); nombre = `${base}_tokenizado.csv`;
      vista = rows.slice(0, 8).map(r => r.join(" · ")).join("\n") + (rows.length > 8 ? `\n… ${rows.length - 8} filas más` : "");
    } else {
      salida = Tok.texto(meta.text); nombre = `${base}_tokenizado.${meta.formato}`;
      vista = salida;
    }
    const tabla = [...Tok.mapa.values()];
    try { sessionStorage.setItem("argus.tokens", JSON.stringify(tabla.map(({ token, cat, valor }) => ({ token, cat, valor })))); } catch { }
    const por = {}; tabla.forEach(e => (por[e.cat] = por[e.cat] || []).push(e));
    const orden = ["salud", "sindicato", "rut", "nombre", "tarjeta", "cuenta", "correo", "telefono", "direccion", "nacimiento", "prevision", "terceros"];
    const cats = orden.filter(c => por[c]);
    if (!tabla.length) {
      el.innerHTML = `<div class="ok-card card"><h3>No encontramos datos personales</h3><p>Igual revisa nombres propios o detalles que te identifiquen por contexto: pégalos arriba, en «Revisa un mensaje».</p></div>`;
      return;
    }
    const fArch = blobFile(nombre, salida, meta.tipo === "tabla" ? "text/csv;charset=utf-8" : "text/plain;charset=utf-8");
    const fTabla = blobFile(`${base}_tabla_de_tokens.csv`, csvDe([["token", "tipo", "valor_original"], ...tabla.map(e => [e.token, TOK_ETQ[e.cat], e.valor])]), "text/csv;charset=utf-8");
    const total = tabla.reduce((a, e) => a + e.veces, 0);
    const resaltar = t => esc(t).replace(/\[([A-Z_]+)_(\d+)\]/g, (m, p) => `<mark class="${p === "SALUD" || p === "SINDICATO" ? "s" : ""}">${m}</mark>`);
    el.innerHTML = `
      <div class="tok-sum"><b>${total} ${total === 1 ? "dato reemplazado" : "datos reemplazados"}</b><span class="mut">${tabla.length} ${tabla.length === 1 ? "valor distinto" : "valores distintos"} en «${esc(file.name)}»</span></div>
      <ul class="tok-cats">${cats.map(c => `<li><span>${esc(TOK_ETQ[c])}${SENS_TOK.has(c) ? ' <span class="chip sens">Sensible</span>' : ""}</span><span class="mono mut">${por[c].length === 1 ? por[c][0].token : `${por[c][0].token} … ${por[c][por[c].length - 1].token}`}</span></li>`).join("")}</ul>
      <div class="tok-grid">
        <div class="stack" style="gap:var(--sp2)"><h3>Así lo verá la IA</h3><pre class="doc tok-vista">${resaltar(vista)}</pre>
          <div class="row"><a class="btn pri" href="${fArch.url}" download="${esc(fArch.nombre)}">Descargar archivo tokenizado</a><button class="btn" id="tok-copiar">Copiar texto</button></div></div>
        <div class="stack" style="gap:var(--sp2)"><h3>Tabla de tokens</h3>
          <div class="tok-tabla"><table><thead><tr><th>Token</th><th>Tipo</th><th>Valor original</th></tr></thead><tbody>${tabla.map(e => `<tr><td class="mono">${e.token}</td><td>${esc(TOK_ETQ[e.cat])}</td><td>${esc(e.valor)}</td></tr>`).join("")}</tbody></table></div>
          <p class="mut">Guárdala y no la envíes: es lo único que une los tokens con las personas. Queda en este navegador hasta que cierres la pestaña.</p>
          <div class="row"><a class="btn" href="${fTabla.url}" download="${esc(fTabla.nombre)}">Descargar tabla de tokens</a></div></div>
      </div>
      <details class="card plain"><summary>Recuperar los datos en la respuesta de la IA</summary>
        <div class="stack" style="margin-top:var(--sp3)"><label class="lbl" for="tok-resp">Pega la respuesta</label><textarea id="tok-resp" placeholder="Por ejemplo: Escríbele a [CORREO_1] para confirmar la hora de [NOMBRE_1]."></textarea>
        <div class="row"><button class="btn pri" id="tok-rest">Restaurar datos</button></div><pre class="doc hide" id="tok-out"></pre></div></details>`;
    $("#tok-copiar").onclick = async () => { try { await navigator.clipboard.writeText(salida); $("#tok-copiar").textContent = "Copiado"; } catch { $("#tok-copiar").textContent = "No se pudo copiar"; } };
    $("#tok-rest").onclick = () => { const o = $("#tok-out"); o.textContent = Tok.restaurar($("#tok-resp").value); o.classList.remove("hide"); };
    el.scrollIntoView({ block: "nearest" });
  }
  function tokUI() {
    const nombres = { ficha: "Ficha clínica", contrato: "Contrato", clinica_csv: "Planilla de clínica" };
    $("#tok-ejemplos").innerHTML = ["ficha", "contrato", "clinica_csv"].filter(id => D.ejemplos.some(e => e.id === id)).map(id => `<button class="btn sm" data-tok-ej="${id}">${nombres[id]}</button>`).join("");
    $$("[data-tok-ej]").forEach(b => b.onclick = () => tokenizar(fileFromEjemplo(b.dataset.tokEj)));
    $("#tok-file").onchange = e => { const f = e.target.files[0]; if (f) tokenizar(f); e.target.value = ""; };
    $("#tok-msg").onclick = () => { const t = $("#pre-texto").value.trim(); if (!t) { $("#pre-texto").focus(); return; } tokenizar(new File([t], "mensaje.txt", { type: "text/plain" })); };
  }
  const TIPO = { ocupacion: "Ocupación", lugar_trabajo: "Lugar de trabajo", comuna: "Comuna", edad: "Edad", salud: "Salud", origen: "Origen", familia: "Familia", rutina: "Rutina", otro: "Otro", implicito: "Deducido" };
  const kTxt = k => k < 1.5 ? "Solo tú" : k < 10 ? `${Math.round(k)} personas` : `${fmt(Math.round(k))} personas`;
  const kFrase = k => k < 1.5 ? "calzas con todo lo que escribiste, y casi nadie más en Chile." : "en Chile calzan con todo lo que escribiste.";

  async function preRevisar() {
    const texto = $("#pre-texto").value.trim();
    const el = $("#pre-res");
    if (!texto) { $("#pre-texto").focus(); $("#pre-texto").setAttribute("aria-invalid", "true"); return; }
    $("#pre-texto").removeAttribute("aria-invalid");
    const btn = $("#pre-btn"); btn.disabled = true; btn.textContent = "Revisando…";
    if (el.classList.contains("vacio")) $(".ojo-vivo", el)?.classList.add("busca");
    let r;
    try { r = await Servicio.preenvio(texto); }
    catch (e) { el.className = "card stack"; el.innerHTML = `<p class="aviso">No pudimos revisar el mensaje. Inténtalo de nuevo.</p>`; return; }
    finally { btn.disabled = false; btn.textContent = "Revisar mensaje"; }
    const atrs = r.atributos.map(a => `<li><div><b>${esc(TIPO[a.tipo] || a.tipo)}</b>${a.sensible ? ' <span class="chip sens">Sensible</span>' : ""}<span>${esc(a.evidencia)}${a.generalizacion ? ` <span class="mut">→ ${esc(a.generalizacion)}</span>` : ""}</span></div><span class="mono mut">1 de cada ${fmt(Math.round(1 / a.p))}</span></li>`).join("");
    const rw = r.reescritura;
    el.className = "card stack";
    el.innerHTML = `
      <div class="k" data-n="${r.nivel}"><b>${esc(kTxt(r.k))}</b><span class="nivel" data-n="${r.nivel}">Riesgo ${NIVEL[r.nivel] || r.nivel}</span></div>
      <p class="frase">${esc(kFrase(r.k))}</p>
      <div class="doc prosa">${marcarPre(texto, r.atributos)}</div>
      ${(r.advertencias || []).map(a => `<p class="aviso">${esc(a)}</p>`).join("")}
      ${rw ? `<div class="reesc"><h3>Envíalo así</h3><p>${esc(rw.texto)}</p><p class="mut">Con esta versión calzan ${esc(kTxt(rw.k).toLowerCase())}. Tu pregunta sigue igual.</p>
        <div class="row"><button class="btn pri" id="pre-copiar">Copiar esta versión</button><button class="btn" id="pre-usar">Revisarla de nuevo</button></div></div>` : `<div class="card ok-card"><h3>Puedes enviarlo</h3><p>No hace falta cambiar nada.</p></div>`}
      <details class="plain"><summary>Qué te delata <span class="cuenta">${r.atributos.length}</span></summary><ul class="atrs">${atrs}</ul></details>
      <details class="plain"><summary>Cómo lo calculamos</summary><p class="mut" style="margin-top:var(--sp2)">${esc(r.supuestos || "")} ${r.origen === "local" ? "Revisado en este equipo: el mensaje no salió del navegador." : "Revisado por Argus; el texto no se guarda."}</p></details>`;
    if (rw) {
      $("#pre-usar").onclick = () => { $("#pre-texto").value = rw.texto; preRevisar(); };
      $("#pre-copiar").onclick = async () => { try { await navigator.clipboard.writeText(rw.texto); $("#pre-copiar").textContent = "Copiado"; } catch { $("#pre-texto").value = rw.texto; $("#pre-copiar").textContent = "Pegado arriba"; } };
    }
    if (matchMedia("(max-width:900px)").matches) el.scrollIntoView({ block: "start" });
  }

  /* ═══════════════════════ Vista: Asistente (chat) ═══════════════════════ */
  const Chat = {
    sesion: null, modo: null, ultimo: null, usarApi: true,
    hora() { return new Date().toLocaleTimeString("es-CL", { hour: "2-digit", minute: "2-digit" }); },
    pintar(m, dir) {
      const b = document.createElement("div");
      b.className = "b " + dir;
      let html = esc(m.texto || "");
      if (m.archivo) html += `<a class="file" href="${esc(m.archivo.url)}" download="${esc(m.archivo.nombre)}"${ext(m.archivo.nombre) === "html" ? ' target="_blank"' : ""}><span class="ext">${esc(ext(m.archivo.nombre))}</span><span>${esc(m.archivo.nombre)}</span></a>`;
      if (m.botones?.length) html += `<div class="bots">${m.botones.map(x => `<button data-b="${esc(x.id)}">${esc(x.texto)}</button>`).join("")}</div>`;
      b.innerHTML = html + `<span class="hora">${this.hora()}</span>`;
      $$(".bots button", b).forEach(btn => btn.onclick = () => { $$(".bots button", b).forEach(x => x.disabled = true); this.boton(btn.dataset.b, btn.textContent); });
      if (dir === "in") {
        // Cada mensaje de Argus lleva el ojo al lado; solo el último sigue vivo.
        $$("#msgs .fila .ojo-vivo").forEach(o => o.classList.add("quieto"));
        const fila = document.createElement("div"); fila.className = "fila";
        fila.innerHTML = `<span class="av-msg">${OJO_SOLO("")}</span>`;
        fila.appendChild(b);
        $("#msgs").appendChild(fila);
      } else $("#msgs").appendChild(b);
      $("#msgs").scrollTop = $("#msgs").scrollHeight;
    },
    async recibir(mensajes) {
      for (const m of mensajes) {
        const t = document.createElement("div"); t.className = "fila typing";
        t.innerHTML = `<span class="av-msg">${OJO_SOLO("busca")}</span><span>Argus está escribiendo<span class="puntos" aria-hidden="true"></span></span>`;
        $("#msgs").appendChild(t); $("#msgs").scrollTop = $("#msgs").scrollHeight;
        $("#chat-av svg").classList.add("busca");
        await sleep(Math.min(900, 250 + (m.texto || "").length * 4));
        t.remove(); $("#chat-av svg").classList.remove("busca");
        this.pintar(m, "in");
      }
    },
    async enviar(body, archivo) {
      if (API.on && this.usarApi) {
        try {
          let r;
          if (archivo) { const fd = new FormData(); if (this.sesion) fd.append("sesion", this.sesion); fd.append("archivo", archivo, archivo.name); r = await API.call("POST", "/chat/adjunto", fd, true); }
          else r = await API.call("POST", "/chat", { sesion: this.sesion, ...body });
          this.sesion = r.sesion || this.sesion;
          return (r.mensajes || []).map(m => m.archivo ? { ...m, archivo: { ...m.archivo, url: API.url(m.archivo.url) } } : m);
        } catch (e) { API.log(`↳ el bot de la API no respondió (${e.message}); sigo con el motor local.`); this.usarApi = false; }
      }
      API.log(archivo ? `POST /chat/adjunto (motor local) archivo=${archivo.name}` : `POST /chat (motor local) ${JSON.stringify(body)}`);
      return this.local(body, archivo);
    },
    async texto(t) { this.pintar({ texto: t }, "out"); await this.recibir(await this.enviar({ texto: t })); },
    async boton(id, label) { this.pintar({ texto: label }, "out"); await this.recibir(await this.enviar({ boton: id })); },
    async adjunto(file) { this.pintar({ texto: "", archivo: { nombre: file.name, url: URL.createObjectURL(file) } }, "out"); await this.recibir(await this.enviar({}, file)); },
    // Motor local con el mismo contrato que POST /chat.
    async local(body, archivo) {
      const MENU = [{ id: "revisar_archivo", texto: "Revisar una planilla o documento" }, { id: "revisar_mensaje", texto: "Revisar un mensaje antes de enviarlo" }, { id: "plan", texto: "Planes y precio" }];
      const saludo = [{ texto: "Hola, soy Argus. Reviso los datos personales de tu negocio y te devuelvo todo corregido y documentado.\n¿Qué quieres hacer?", botones: MENU }];
      if (archivo) {
        const r = await Servicio.analizar(archivo);
        this.ultimo = r; this.modo = null;
        const top = r.hallazgos.filter(h => h.riesgo !== "bajo").slice(0, 4).map(h => `• ${h.etiqueta}${h.columna ? ` en «${h.columna}»` : ""}: ${h.total ? `${h.cantidad} de ${h.total}` : h.cantidad}`).join("\n");
        return [
          { texto: `Revisé «${archivo.name}». Riesgo ${{ critico: "crítico", alto: "alto", medio: "medio", bajo: "bajo" }[r.nivel]}: tu puntaje de protección es ${r.puntaje} de 100.` },
          { texto: r.resumen },
          { texto: `Lo más importante:\n${top || "• Nada sensible."}` },
          { texto: "¿Cómo quieres que lo solucione?", botones: [{ id: "corregido", texto: "Mándame el archivo corregido" }, { id: "correcciones", texto: "Dime qué cambiar y lo hago yo" }, { id: "explicar", texto: "¿Por qué es un riesgo?" }] },
        ];
      }
      const b = body.boton, t = (body.texto || "").trim();
      if (!b && !t) return saludo;
      if (b === "revisar_archivo") return [{ texto: "Mándame el archivo aquí mismo con el clip: Excel, CSV o un documento de texto. Te explico qué encontré y te lo devuelvo corregido." }];
      if (b === "revisar_mensaje") { this.modo = "mensaje"; return [{ texto: "Escríbeme el mensaje tal como lo enviarías a un chatbot o a un proveedor. Te digo qué se deduce de ti antes de que lo mandes. No lo guardo." }]; }
      if (b === "plan") return [{ texto: "Plan PYME: $9.990 mensuales.\n• Revisión de tus planillas y documentos desde este chat\n• Archivo corregido o instrucciones, tú eliges\n• Documentación lista para la Ley 21.719\n• Aviso antes de enviar datos a terceros\n\nProtege los datos de tu negocio desde WhatsApp por $9.990 mensuales. Nosotros nos encargamos de la documentación.", botones: [{ id: "revisar_archivo", texto: "Probar con un archivo" }] }];
      if (b === "explicar") return [{ texto: "Los datos de salud, como diagnósticos o embarazos, son datos sensibles. Si se filtran pueden discriminar a tus pacientes en el trabajo o con su seguro.\n\nDesde el 15 de octubre de 2027 la Ley 21.719 exige saber qué datos guardas, por qué, y protegerlos. Las infracciones gravísimas pueden llegar a 20.000 UTM.\n\nLa buena noticia: se arregla en minutos.", botones: [{ id: "corregido", texto: "Mándame el archivo corregido" }, { id: "correcciones", texto: "Dime qué cambiar y lo hago yo" }] }];
      if ((b === "corregido" || b === "correcciones") && this.ultimo) {
        const out = await Servicio.entregar(this.ultimo, b === "corregido" ? "archivo" : "correcciones");
        const msgs = [];
        if (b === "corregido") {
          msgs.push({ texto: `Listo. ${out.resumen || ""} Aquí va tu archivo corregido:`, archivo: out.archivos[0] });
          for (const a of out.archivos.slice(1, -1)) msgs.push({ texto: a.desc || "", archivo: a });
        } else {
          msgs.push({ texto: "Estos son los pasos:\n\n" + out.pasos.map((p, i) => `${i + 1}. ${p.titulo}\n${p.detalle}`).join("\n\n") });
        }
        const doc = out.archivos[out.archivos.length - 1];
        msgs.push({ texto: "Y tu documentación, con la huella SHA-256 de cada archivo para probar qué se entregó. Guárdala junto a la planilla:", archivo: doc, botones: [{ id: "revisar_archivo", texto: "Revisar otro archivo" }, { id: "menu", texto: "Volver al menú" }] });
        return msgs;
      }
      if (b === "corregido" || b === "correcciones") return [{ texto: "Primero mándame un archivo con el clip." }];
      if (b === "usar") return [{ texto: "Perfecto. Copia esa versión y envíala tranquilo.", botones: [{ id: "revisar_mensaje", texto: "Revisar otro mensaje" }, { id: "menu", texto: "Volver al menú" }] }];
      if (b === "menu" || /^(hola|menu|menú|inicio|buenas)/i.test(t)) { this.modo = null; return saludo; }
      if (t && (this.modo === "mensaje" || t.length > 50)) {
        const r = await Servicio.preenvio(t);
        const lista = r.atributos.map(a => `• ${TIPO[a.tipo] || a.tipo}: ${a.evidencia}${a.sensible ? " (sensible)" : ""}`).join("\n");
        const msgs = [{ texto: `${r.k < 1.5 ? "Con ese mensaje te pueden identificar: calzas solo tú en Chile" : `Con ese mensaje te pueden acotar a ${kTxt(r.k)} en Chile`}. Riesgo ${{ critico: "crítico", alto: "alto", medio: "medio", bajo: "bajo" }[r.nivel]}.\n\nLo que te delata:\n${lista || "• Nada en particular."}` }];
        if (r.reescritura) msgs.push({ texto: `Te propongo enviarlo así (calzan ${kTxt(r.reescritura.k).toLowerCase()}):\n\n${r.reescritura.texto}`, botones: [{ id: "usar", texto: "Usar esta versión" }, { id: "revisar_mensaje", texto: "Revisar otro mensaje" }] });
        return msgs;
      }
      return [{ texto: "No te entendí. ¿Qué quieres hacer?", botones: MENU }];
    },
    async reset() { this.sesion = null; this.modo = null; this.ultimo = null; this.usarApi = true; $("#msgs").innerHTML = ""; await this.recibir(await this.enviar({})); },
  };

  /* ═══════════════════════ Vista: Diagnóstico inicial ═══════════════════════ */
  // Preguntas sobre el NEGOCIO y dónde guarda sus datos, no sobre personas. Las respuestas
  // solo viven en este navegador (localStorage) y sirven para elegir las herramientas.
  const PREG = {
    quien: { t: "¿Para quién es Argus hoy?", tipo: "uno", ops: [
      ["pyme", "Para mi negocio", "Una PYME, consulta, tienda o emprendimiento que guarda datos de clientes, pacientes o trabajadores."],
      ["persona", "Para mí", "Quiero cuidar mis propios datos personales."]] },
    rubro: { t: "¿A qué se dedica tu negocio?", tipo: "uno", ops: [
      ["salud", "Salud", "Clínica, consulta, dental, kinesiología, farmacia, laboratorio."],
      ["comercio", "Comercio", "Tienda física u online, distribuidora, restaurante."],
      ["servicios", "Servicios profesionales", "Contabilidad, abogados, inmobiliaria, recursos humanos."],
      ["educacion", "Educación", "Colegio, jardín, preuniversitario, academia."],
      ["otro", "Otro rubro", ""]] },
    donde: { t: "¿Dónde guardas los datos de tus clientes?", tipo: "varios", ops: [
      ["nube", "En la nube", "Planillas o carpetas en Google Drive, OneDrive o Dropbox."],
      ["software", "En un programa de agenda, ventas o facturación", "Un sistema en línea que te arrienda un proveedor."],
      ["base", "En una base de datos propia", "MySQL, PostgreSQL, SQL Server, Access o un sistema hecho a medida."],
      ["archivos", "En archivos en el computador", "Excel, Word o PDF guardados en el equipo o en un pendrive."],
      ["papel", "En papel", "Fichas, cuadernos, carpetas o formularios impresos."]] },
    cuantos: { t: "¿Cuántas personas hay en tus registros?", tipo: "uno", ops: [
      ["100", "Menos de 100", ""], ["1000", "Entre 100 y 1.000", ""], ["10000", "Entre 1.000 y 10.000", ""], ["mas", "Más de 10.000", ""]] },
    canal: { t: "¿Cómo prefieres trabajar con Argus?", tipo: "uno", ops: [
      ["chat", "Por chat, desde el celular", "Mandas tus archivos por mensaje y recibes todo corregido."],
      ["panel", "En este panel, desde el computador", "Ves el detalle de cada hallazgo y eliges qué hacer."]] },
    preocupa: { t: "¿Qué te preocupa más?", tipo: "varios", ops: [
      ["mensajes", "Lo que comparto en chatbots o mensajes", "Que alguien deduzca quién soy aunque no ponga mi nombre."],
      ["rastro", "Lo que internet sabe de mí", "Datos míos publicados en sitios, registros o redes."],
      ["empresas", "Lo que una empresa guarda de mí", "Quiero saber qué datos tienen y pedir que los borren."]] },
  };
  const FLUJO = { pyme: ["quien", "rubro", "donde", "cuantos", "canal"], persona: ["quien", "preocupa"] };
  const Diag = {
    r: JSON.parse(localStorage.getItem("argus.diag") || "{}"), i: 0,
    flujo() { return FLUJO[this.r.quien] || ["quien"]; },
    guardar() { localStorage.setItem("argus.diag", JSON.stringify(this.r)); },
    pintar() {
      const el = $("#diag"), fl = this.flujo(), k = fl[this.i], q = PREG[k];
      const total = this.r.quien ? fl.length : (this.r.quien === undefined ? 5 : fl.length);
      const val = this.r[k] || (q.tipo === "varios" ? [] : null);
      el.innerHTML = `
        <div class="prog" role="progressbar" aria-label="Avance del diagnóstico" aria-valuemin="1" aria-valuemax="${total}" aria-valuenow="${this.i + 1}"><i style="width:${Math.round((this.i + 1) / total * 100)}%"></i></div>
        <h2 tabindex="-1" id="d-q">${q.t}</h2>
        <div class="resp" role="${q.tipo === "uno" ? "radiogroup" : "group"}">${q.ops.map(([id, t, d]) => `<label><input type="${q.tipo === "uno" ? "radio" : "checkbox"}" name="d-${k}" value="${id}" ${(q.tipo === "uno" ? val === id : val.includes(id)) ? "checked" : ""}><span><b>${t}</b>${d ? `<small>${d}</small>` : ""}</span></label>`).join("")}</div>
        <div class="row"><button class="btn pri" id="d-sig" ${(q.tipo === "uno" ? !val : !val.length) ? "disabled" : ""}>${this.i === fl.length - 1 && this.r.quien ? "Ver mi plan" : "Siguiente"}</button>${this.i > 0 ? '<button class="btn" id="d-atras">Atrás</button>' : '<button class="btn" id="d-saltar">Saltar e ir directo a revisar</button>'}<span class="paso">${this.i + 1} de ${total}</span></div>
        ${this.i === 0 ? '<p class="nota">Son preguntas sobre tu negocio y dónde guardas los datos, no sobre las personas. Las respuestas se quedan en este navegador.</p>' : ""}`;
      $$("input", el).forEach(inp => inp.onchange = () => {
        if (q.tipo === "uno") { this.r[k] = inp.value; if (k === "quien") this.r = { quien: inp.value }; }
        else this.r[k] = $$("input:checked", el).map(x => x.value);
        this.guardar();
        $("#d-sig").disabled = q.tipo === "uno" ? false : !this.r[k].length;
        if (k === "quien") {
          const t = this.flujo().length;
          $("#d-sig").textContent = "Siguiente";
          $(".paso", el).textContent = `1 de ${t}`;
          $(".prog", el).setAttribute("aria-valuemax", t); $(".prog i", el).style.width = Math.round(100 / t) + "%";
        }
      });
      $("#d-sig").onclick = () => this.siguiente();
      if (this.i > 0) $("#d-q").focus({ preventScroll: true });
      $("#d-atras") && ($("#d-atras").onclick = () => { this.i--; this.pintar(); });
      $("#d-saltar") && ($("#d-saltar").onclick = () => ir("revisar"));
    },
    siguiente() { if (this.i < this.flujo().length - 1) { this.i++; this.pintar(); } else this.plan(); },
    reiniciar() { this.r = {}; this.i = 0; this.guardar(); this.pintar(); },
    plan() {
      const el = $("#diag"), r = this.r;
      if (r.quien === "persona") return this.planPersona();
      const salud = r.rubro === "salud", edu = r.rubro === "educacion";
      const volumen = { 100: "menos de 100", 1000: "hasta 1.000", 10000: "hasta 10.000", mas: "más de 10.000" }[r.cuantos];
      const frase = salud ? `Tu negocio es de salud: diagnósticos, tratamientos y medicamentos son datos sensibles, y tienes ${volumen} personas en tus registros. Es el caso que la Ley 21.719 cuida con más fuerza.`
        : edu ? `Trabajas con datos de menores de edad, que la ley protege de forma especial, y tienes ${volumen} personas en tus registros.`
        : `Tienes ${volumen} personas en tus registros. Lo más común en tu rubro son RUT, contactos y datos de pago mal guardados.`;
      const cards = [];
      const d = r.donde || [];
      if (d.includes("nube")) cards.push(`<div class="card"><div class="row" style="justify-content:space-between"><h3>Conecta tu nube</h3><span class="tag">Simulado en la demo</span></div>
        <p>Argus lee tus planillas en solo lectura, sin moverlas ni copiarlas. Puedes desconectarlo cuando quieras.</p>
        ${["Google Drive", "OneDrive", "Dropbox"].map(n => `<div class="conn"><span>${n}</span><button class="btn sm" data-conn="${n}">Conectar</button></div>`).join("")}</div>`);
      if (d.includes("software")) cards.push(`<div class="card"><div class="row" style="justify-content:space-between"><h3>Tu programa de agenda o ventas</h3><span class="tag">Guía</span></div>
        <ol class="guia"><li>Entra al programa con tu usuario de administrador.</li><li>Busca «Exportar» o «Reportes» en la sección de clientes o pacientes.</li><li>Descarga la lista en Excel o CSV y súbela aquí o mándala por el chat.</li></ol>
        <p class="mut">Cuando tu proveedor tenga integración, Argus se conecta directo.</p><div class="row"><button class="btn sm" data-ir="revisar">Subir la exportación</button></div></div>`);
      if (d.includes("base")) cards.push(`<div class="card full"><div class="row" style="justify-content:space-between"><h3>Conecta tu base de datos en solo lectura</h3><span class="tag">Simulado en la demo</span></div>
        <p>Crea un usuario que solo pueda leer. Argus nunca guarda la clave de escritura: las correcciones se ensayan primero y puedes deshacerlas.</p>
        <pre class="doc" style="max-height:none;padding:var(--sp3)">CREATE USER argus_lectura WITH PASSWORD '••••••••';
GRANT SELECT ON ALL TABLES IN SCHEMA public TO argus_lectura;</pre>
        <div class="form"><label>Motor<select><option>PostgreSQL</option><option>MySQL</option><option>SQL Server</option><option>SQLite</option></select></label><label>Servidor<input placeholder="ej. 10.0.0.5:5432"></label><label>Base<input placeholder="ej. clinica"></label><label>Usuario<input value="argus_lectura"></label></div>
        <div class="row"><button class="btn sm" data-conn="base">Probar conexión</button><button class="btn sm" data-ir="revisar">Usar la base de demo</button></div></div>`);
      if (d.includes("archivos")) cards.push(`<div class="card"><div class="row" style="justify-content:space-between"><h3>Sube tus archivos</h3><span class="tag">Disponible</span></div>
        <p>Excel, CSV, Word, PDF o texto. Te digo qué encontré y te los devuelvo corregidos.</p><div class="row"><button class="btn pri sm" data-ir="revisar">Subir archivos</button></div></div>`);
      if (d.includes("papel")) cards.push(`<div class="card"><div class="row" style="justify-content:space-between"><h3>Tus registros en papel</h3><span class="tag">Guía</span></div>
        <ol class="guia"><li>Guarda fichas y carpetas bajo llave, con una lista de quién puede abrirlas.</li><li>Digitaliza solo lo que usas seguido; lo demás, define cuánto tiempo guardarlo.</li><li>Sube fotos o escaneos: Argus los lee y te dice qué es sensible.</li></ol>
        <p class="mut">La lectura de fotos (OCR) corre en el servidor de Argus; en esta demo usa la ficha de ejemplo, ya pasada a texto.</p><div class="row"><button class="btn sm" data-ej-ir="ficha">Ver la ficha de ejemplo</button></div></div>`);
      const otras = [["Google Sheets", "Planillas en línea"], ["Correo", "Gmail u Outlook: adjuntos y contactos"], ["Agenda o reservas", "Software de horas y pacientes"], ["Punto de venta", "Caja, boletas y clientes"], ["Contabilidad o ERP", "Facturas, proveedores y trabajadores"], ["CRM", "Clientes y oportunidades"], ["Formularios web", "Lo que llega desde tu sitio"], ["Base de datos propia", "PostgreSQL, MySQL, SQL Server"]]
        .filter(([n]) => !(n === "Base de datos propia" && d.includes("base")));
      cards.push(`<div class="card full"><div class="row" style="justify-content:space-between"><h3>Conecta otras fuentes</h3><span class="tag">Simulado en la demo</span></div>
        <p>Conecta todas las que uses: Argus las revisa juntas, en solo lectura, y las suma a tu documentación.</p>
        <div class="catalogo">${otras.map(([n, t]) => `<div class="conn"><span><b>${n}</b><small>${t}</small></span><button class="btn sm" data-conn="${n}">Conectar</button></div>`).join("")}</div>
        <form class="otra" id="d-otra"><label for="d-otra-n">¿Usas otra herramienta?</label><div class="row"><input id="d-otra-n" placeholder="Nombre del programa o servicio" autocomplete="off"><button class="btn sm" type="submit">Pedir conector</button></div><p class="mut" id="d-otra-r" aria-live="polite"></p></form></div>`);
      cards[r.canal === "chat" ? "unshift" : "push"](`<div class="card"><div class="row" style="justify-content:space-between"><h3>${r.canal === "chat" ? "Tu asistente por chat" : "También por chat"}</h3><span class="tag">$9.990 al mes</span></div>
        <p>Protege los datos de tu negocio desde WhatsApp por $9.990 mensuales. Nosotros nos encargamos de la documentación.</p><div class="row"><button class="btn ${r.canal === "chat" ? "pri" : ""} sm" data-ir="asistente">Abrir el asistente</button></div></div>`);
      el.innerHTML = `${this.cabeza()}
        <p class="frase">${esc(frase)}</p><div class="herr">${cards.map((c, i) => i === 0 ? c.replace('<div class="card', '<div class="card pri-card').replace(/<span class="tag">[^<]*<\/span>/, '<span class="chip pri-chip">Empieza aquí</span>').replace('class="btn sm"', 'class="btn pri sm"') : c).join("")}</div>`;
      this.enlazar(el);
    },
    planPersona() {
      const el = $("#diag"), p = this.r.preocupa || [];
      const cards = [];
      if (p.includes("mensajes")) cards.push(`<div class="card"><h3>Antes de enviar</h3><p>Pega lo que vas a mandar y te digo qué se deduce de ti y a cuántas personas te acota, con una versión que te vuelve a esconder.</p><div class="row"><button class="btn pri sm" data-ir="antes">Revisar un mensaje</button></div></div>`);
      if (p.includes("rastro")) cards.push(`<div class="card"><h3>Tu rastro en internet</h3><p>Argus Personas busca lo publicado sobre ti, solo desde datos que pruebas que son tuyos (ClaveÚnica, código por correo o SMS), y pide que lo borren.</p><div class="row">${API.on ? '<a class="btn sm" href="/panel">Abrir Argus Personas</a>' : '<span class="tag">Disponible con el servidor de Argus</span>'}</div></div>`);
      if (p.includes("empresas")) cards.push(`<div class="card full"><h3>Pide a una empresa tus datos</h3><p>Hoy la Ley 19.628 te da derecho a saber qué datos tiene una empresa sobre ti y a pedir que los corrija o borre. Desde octubre de 2027, la Ley 21.719 lo amplía. Te dejo la carta lista para completar.</p><div class="row"><button class="btn sm" id="d-carta">Descargar carta</button></div></div>`);
      el.innerHTML = `${this.cabeza()}
        <div class="herr">${cards.join("")}</div>`;
      this.enlazar(el);
      $("#d-carta") && ($("#d-carta").onclick = () => {
        const f = blobFile("solicitud_de_acceso_y_eliminacion.txt", `Señores [nombre de la empresa]:\n\nEn ejercicio de los derechos que me otorga la Ley 19.628 sobre protección de la vida privada (artículo 12), solicito:\n\n1. Saber qué datos personales míos tienen, de dónde los obtuvieron y para qué los usan.\n2. Que eliminen los datos que no sean necesarios para una relación vigente conmigo.\n\nNombre: [tu nombre]\nRUT: [tu RUT]\nCorreo para la respuesta: [tu correo]\n\nPido respuesta dentro de los plazos legales.\n\n[Fecha y firma]\n\n(Modelo generado por Argus. Revísalo antes de enviarlo.)`);
        const a = document.createElement("a"); a.href = f.url; a.download = f.nombre; a.click();
      });
    },
    cabeza() {
      const fl = this.flujo();
      const txt = k => { const q = PREG[k], v = this.r[k]; const nom = id => (q.ops.find(o => o[0] === id) || [, id])[1]; return Array.isArray(v) ? v.map(nom).join(", ") : (v ? nom(v) : ""); };
      return `<div class="diag-top"><h2>Esto es lo que te recomiendo</h2><div class="row"><button class="btn sm" id="d-volver">Atrás</button><button class="btn sm" id="d-rehacer">Empezar de nuevo</button></div></div>
        <details class="card plain resp-diag"><summary>Tus respuestas</summary><dl>${fl.map((k, i) => `<div><dt>${esc(PREG[k].t)}</dt><dd>${esc(txt(k) || "Sin responder")}</dd><button class="btn sm" data-editar="${i}">Cambiar</button></div>`).join("")}</dl></details>`;
    },
    enlazar(el) {
      $("#d-rehacer").onclick = () => this.reiniciar();
      $("#d-volver").onclick = () => { this.i = this.flujo().length - 1; this.pintar(); };
      $$("[data-editar]", el).forEach(b => b.onclick = () => { this.i = +b.dataset.editar; this.pintar(); });
      const otra = $("#d-otra", el);
      otra && (otra.onsubmit = e => {
        e.preventDefault(); const n = $("#d-otra-n", el).value.trim();
        $("#d-otra-r", el).textContent = n ? `Anotamos «${n}». Te avisamos cuando el conector esté listo; mientras, puedes exportar y subir el archivo. (Simulado en la demo.)` : "Escribe el nombre de la herramienta.";
        if (n) $("#d-otra-n", el).value = "";
      });
      $$("[data-ir]", el).forEach(b => b.onclick = () => ir(b.dataset.ir));
      $$("[data-ej-ir]", el).forEach(b => b.onclick = () => { ir("revisar"); revisar(fileFromEjemplo(b.dataset.ejIr)); });
      $$("[data-conn]", el).forEach(b => b.onclick = () => {
        b.disabled = true; b.textContent = "Conectando…";
        setTimeout(() => {
          const cont = b.closest(".conn") || b.parentElement;
          const ok = document.createElement("span"); ok.className = "ok"; ok.textContent = b.dataset.conn === "base" ? "Conectado en solo lectura (demo)" : "Conectado en solo lectura (demo)";
          b.replaceWith(ok);
          if (!$("[data-conn-rev]", el)) {
            const r = document.createElement("div"); r.className = "row"; r.style.marginTop = "var(--sp2)";
            r.innerHTML = `<button class="btn pri sm" data-conn-rev>Revisar «clinica_dental» (ejemplo)</button>`;
            cont.closest(".card").appendChild(r);
            $("[data-conn-rev]", r).onclick = () => { ir("revisar"); revisar(fileFromEjemplo("clinica_csv")); };
          }
        }, 900);
      });
    },
  };
  function ir(view) { if (location.hash === "#/" + view) rutear(); else location.hash = "#/" + view; }

  /* ═══════════════════════ Arranque ═══════════════════════ */
  // Ruteo del lado del cliente con hash (#/diagnostico, #/revisar…): funciona igual con
  // servidor y abriendo el archivo con doble clic, y el botón atrás del navegador vuelve.
  const VISTAS = ["diagnostico", "revisar", "antes", "asistente"];
  const SECCIONES = ["como", "recibes", "precio", "preguntas"];
  let rutaActual = null;
  function rutear() {
    let h = location.hash.replace(/^#\/?/, "");
    if (h === "inicio") h = "";
    const vista = VISTAS.includes(h) ? h : "inicio";
    document.body.dataset.ruta = vista;
    $("#v-inicio").classList.toggle("hide", vista !== "inicio");
    $("#app").classList.toggle("hide", vista === "inicio");
    $$("main .view").forEach(v => v.classList.toggle("hide", v.id !== "v-" + vista));
    $$(".tabs a").forEach(a => a.dataset.view === vista ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
    document.title = vista === "inicio" ? "Argus · Protege los datos de tu negocio" : `${$(`.tabs a[data-view="${vista}"]`).textContent} · Argus`;
    if (vista === "asistente" && !$("#msgs").children.length) Chat.reset();
    if (SECCIONES.includes(h)) { const t = document.getElementById(h); t && t.scrollIntoView({ block: "start" }); }
    else if (rutaActual !== vista) window.scrollTo(0, 0);
    rutaActual = vista;
  }
  function tabs() {
    window.addEventListener("hashchange", rutear);
    // Compatibilidad con los enlaces viejos (#revisar sin barra).
    const h = location.hash.slice(1);
    if (VISTAS.includes(h)) history.replaceState(null, "", "#/" + h);
    rutear();
  }
  function subida() {
    const drop = $("#drop"), inp = $("#file");
    inp.onchange = () => inp.files[0] && revisar(inp.files[0]);
    ["dragenter", "dragover"].forEach(ev => drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.add("over"); }));
    ["dragleave", "drop"].forEach(ev => drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.remove("over"); }));
    drop.addEventListener("drop", e => { const f = e.dataTransfer.files[0]; if (f) revisar(f); });
  }
  function chatUI() {
    $("#compose").onsubmit = e => { e.preventDefault(); const v = $("#chat-in").value.trim(); if (!v) return; $("#chat-in").value = ""; Chat.texto(v); };
    $("#chat-file").onchange = e => { const f = e.target.files[0]; if (f) Chat.adjunto(f); e.target.value = ""; };
    $$("[data-chat]").forEach(b => b.onclick = () => Chat.texto(b.dataset.chat));
    $$("[data-chat-ej]").forEach(b => b.onclick = () => Chat.adjunto(fileFromEjemplo(b.dataset.chatEj)));
    $("#chat-reset").onclick = () => Chat.reset();
  }

  async function init() {
    renderEjemplos(); renderPreEjemplos(); tokUI(); subida(); chatUI(); Diag.pintar();
    const on = await API.probe();
    const m = $("#modo");
    m.dataset.api = on ? "on" : "off";
    $("span", m).textContent = on ? "Conectado a Argus" : "Modo demo en este equipo";
    $("#api-nota").textContent = on
      ? `Conectado a ${API.base}. Si un endpoint aún no existe, el prototipo sigue con el motor local y lo anota aquí.`
      : "Sin servidor: el motor local responde con el mismo contrato que la API (POST /chat, /chat/adjunto, /empresas/subir, /preenvio/analizar). Todo es ficticio y nada sale del equipo.";
    tabs();
  }
  init();
  window.ArgusProto = { Servicio, PRE, analyzeTable, analyzeText, Chat };
})();
