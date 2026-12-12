// Argus · «El ojo que vigila»: portada interactiva. Todo es ficticio.
// El ojo mira a saltos (~10 fps, como .ojo-vivo); los datos que lo rodean siguen el cursor con suavidad;
// debajo crece una conversación falsa cuyos mensajes se difuminan al subir hacia el ojo.
(() => {
  const raiz = document.getElementById("vigia");
  if (!raiz) return;
  const quieto = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const sleep = ms => new Promise(r => setTimeout(r, quieto ? Math.min(ms, 200) : ms));
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const ojo = raiz.querySelector(".vig-ojo"), pupila = ojo.querySelector(".pupila"), chat = raiz.querySelector(".vig-chat");

  /* Datos alrededor del ojo: [texto, tipo, explicación de Argus, x %, y %, profundidad] */
  const DATOS = [
    ["49.354.364-4", "RUT", "Un RUT identifica a una persona sin ambigüedad. Limito quién lo ve y anoto para qué lo usas.", 6, 7, 1.0],
    ["Extracción", "Salud", "Un tratamiento es dato de salud, sensible. Lo cifro, y se puede revertir fila por fila.", 70, 5, 1.6],
    ["+56 9 0000 1271", "Teléfono", "Con un teléfono te pueden contactar y, junto a otros datos, identificar. Reviso quién lo usa.", 2, 22, 1.3],
    ["Talcahuano", "Comuna", "La comuna sola no identifica, pero junto a la edad y el trabajo acota mucho. Te aviso antes de enviar.", 76, 21, 0.8],
    ["5555 5555 5555 4444", "Tarjeta", "Un número de tarjeta completo no debería estar en una planilla. Dejo solo los últimos 4 dígitos.", 58, 40, 1.9],
    ["Fonasa B", "Previsión", "La previsión revela el tramo de ingresos. La trato como dato personal y la incluyo en tu registro.", 6, 40, 1.5]
  ];
  const chips = DATOS.map(([v, t, a, x, y, z]) => {
    const b = document.createElement("button");
    b.type = "button"; b.className = "vig-dato"; b.textContent = v;
    if (x > 50) b.style.right = (100 - x - 22) + "%"; else b.style.left = x + "%";
    b.style.top = y + "%";
    if (z > 1.4 && y > 30) b.classList.add("vig-extra");
    b.setAttribute("aria-label", `${t}: ${v}. Pregúntale a Argus`);
    b.dataset.t = t; b.dataset.a = a;
    raiz.appendChild(b);
    // Cada dato tiene su propio ritmo: inercia, amplitud y una deriva lenta distinta.
    const azar = (a, b) => a + Math.random() * (b - a);
    return { b, z, x: 0, y: 0, k: azar(0.025, 0.09), ax: azar(0.6, 1.3), ay: azar(0.5, 1.4),
      fx: azar(0.00025, 0.0006), fy: azar(0.0002, 0.0005), px: azar(0, 6.3), py: azar(0, 6.3), d: azar(1.5, 3.5) };
  });

  /* Pupila: apunta al cursor o al dato, a saltos de 100 ms */
  let mira = { x: 0, y: 0 };
  const apuntar = (px, py) => {
    const o = ojo.getBoundingClientRect(), cx = o.left + o.width * 0.53, cy = o.top + o.height * 0.66;
    const dx = px - cx, dy = py - cy, d = Math.hypot(dx, dy) || 1;
    mira = d < 12 ? { x: 0, y: 0 } : { x: Math.round(dx / d * 3) * 3, y: Math.round(dy / d * 1.5) * 2 };
  };
  if (!quieto) setInterval(() => pupila.setAttribute("transform", `translate(${mira.x} ${mira.y})`), 100);

  /* Datos: siguen el cursor con suavidad, cada uno a su ritmo, y derivan lento aunque el cursor no se mueva */
  let meta = { x: 0, y: 0 };
  const paso = t => {
    if (raiz.offsetParent) {
      for (const c of chips) {
        const tx = meta.x * c.z * c.ax + Math.sin(t * c.fx + c.px) * c.d;
        const ty = meta.y * c.z * c.ay + Math.cos(t * c.fy + c.py) * c.d;
        c.x += (tx - c.x) * c.k; c.y += (ty - c.y) * c.k;
        c.b.style.transform = `translate(${c.x.toFixed(2)}px, ${c.y.toFixed(2)}px)`;
      }
    }
    requestAnimationFrame(paso);
  };
  raiz.addEventListener("pointermove", e => {
    const r = raiz.getBoundingClientRect();
    if (!e.target.classList.contains("vig-dato")) apuntar(e.clientX, e.clientY);
    meta = { x: ((e.clientX - r.left) / r.width - 0.5) * 18, y: ((e.clientY - r.top) / r.height - 0.5) * 12 };
  });
  raiz.addEventListener("pointerleave", () => { mira = { x: 0, y: 0 }; meta = { x: 0, y: 0 }; });
  if (!quieto) requestAnimationFrame(paso);

  /* Conversación falsa que crece */
  const LIMITE = 12;
  const pintar = (html, out) => {
    const m = document.createElement("div");
    m.className = "vig-b" + (out ? " out" : "");
    m.innerHTML = `<b>${out ? "Clínica" : "Argus"}</b><span>${html}</span>`;
    chat.appendChild(m);
    while (chat.children.length > LIMITE) chat.firstElementChild.remove();
  };
  let ocupado = false, cola = Promise.resolve();
  const argus = async (texto, ms) => {
    const t = document.createElement("div");
    t.className = "vig-b vig-esc"; t.innerHTML = `<b>Argus</b><span>escribiendo<span class="puntos" aria-hidden="true"></span></span>`;
    chat.appendChild(t); ojo.classList.add("busca");
    await sleep(ms || 1800);
    t.remove(); ojo.classList.remove("busca");
    pintar(esc(texto));
  };
  const GUION = [
    ["out", `<span class="vig-arch">pacientes_clinica.csv</span>`, 1500],
    ["in", "Revisé tu planilla. Hay datos de salud en «tratamiento» y tarjetas completas.", 2600],
    ["out", "¿Es grave?", 1800],
    ["in", "La salud es dato sensible. Desde el 15 de octubre de 2027 la Ley 21.719 te pide protegerla.", 2600],
    ["out", "Corrígelo tú", 1900],
    ["in", "Listo. Lo ensayé en una copia y te dejé el archivo para aprobar. Tu registro de datos quedó al día.", 2800],
    ["out", "Gracias.", 4200]
  ];
  const ciclo = async () => {
    for (;;) {
      for (const [quien, txt, pausa] of GUION) {
        while (!raiz.offsetParent) await sleep(800);
        await cola;
        if (quien === "out") pintar(txt, true); else await argus(txt);
        await sleep(pausa);
      }
    }
  };
  for (const c of chips) {
    const preguntar = () => {
      if (ocupado) return;
      ocupado = true;
      chips.forEach(o => o.b.setAttribute("aria-pressed", String(o === c)));
      const r = c.b.getBoundingClientRect(); apuntar(r.left + r.width / 2, r.top + r.height / 2);
      cola = (async () => { pintar(`¿Qué haces con ${esc(c.b.textContent)}?`, true); await argus(c.b.dataset.a, 1400); ocupado = false; })();
    };
    c.b.addEventListener("click", preguntar);
    c.b.addEventListener("pointerenter", () => { const r = c.b.getBoundingClientRect(); apuntar(r.left + r.width / 2, r.top + r.height / 2); });
  }
  ciclo();
})();
