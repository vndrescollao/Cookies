"""Motor del bot de Argus Empresas (ADR 0015).

Pensado para dueños de PYME sin formación técnica: botones antes que comandos, frases cortas y
siempre una salida clara. Es determinista a propósito: el bot no "conversa" con un LLM, recorre un
flujo fijo (menú → archivo → resumen → pasos / archivo corregido / documentación). El análisis de
fondo es el mismo de la API de Empresas (`empresas.archivos`), así que el canal no agrega reglas.

Qué se guarda de una Sesión: el id de la conexión analizada, el modo (normal o «revisar mensaje»)
y la hora del último uso. Nunca el texto que escribe la persona: en «revisar mensaje» el texto se
analiza en memoria y se descarta (misma regla que Antes de enviar, ADR 0013).

Las Sesiones viven en memoria del proceso, con vencimiento por inactividad. Si el servidor se
reinicia, la persona vuelve al menú; el archivo subido sigue en data/subidas. Persistirlas es
trabajo futuro (ver ADR 0015).
"""
from __future__ import annotations

import re
import secrets
import threading
import time
import unicodedata
from dataclasses import dataclass, field

from argus.core import audit

SESSION_TTL = 2 * 60 * 60  # 2 h sin uso y la sesión se olvida
MAX_SESSIONS = 5000
MAX_TEXT = 4000
SID_RE = re.compile(r"^[A-Za-z0-9:_\-]{8,80}$")


@dataclass
class Session:
    id: str
    conexion: str | None = None
    nombre: str | None = None
    modo: str = "menu"  # menu | revisar
    usado: float = field(default_factory=time.time)


_sessions: dict[str, Session] = {}
_lock = threading.Lock()


def _purge(now: float) -> None:
    for sid in [s for s, v in _sessions.items() if now - v.usado > SESSION_TTL]:
        _sessions.pop(sid, None)
    if len(_sessions) > MAX_SESSIONS:  # se descartan las más antiguas
        for sid, _ in sorted(_sessions.items(), key=lambda kv: kv[1].usado)[: len(_sessions) - MAX_SESSIONS]:
            _sessions.pop(sid, None)


def session(sid: str | None) -> Session:
    now = time.time()
    with _lock:
        _purge(now)
        if not sid or not SID_RE.match(sid) or sid not in _sessions:
            sid = sid if sid and SID_RE.match(sid) else "web-" + secrets.token_urlsafe(12)
            _sessions[sid] = Session(sid)
        s = _sessions[sid]
        s.usado = now
        return s


def reset() -> None:
    """Solo para pruebas."""
    with _lock:
        _sessions.clear()


# ── Mensajes ────────────────────────────────────────────────────────
def msg(texto: str, botones: list[tuple[str, str]] | None = None, archivo: dict | None = None) -> dict:
    m: dict = {"texto": texto}
    if botones:
        m["botones"] = [{"id": i, "texto": t} for i, t in botones]
    if archivo:
        m["archivo"] = archivo
    return m


# WhatsApp corta los títulos de botón a 20 caracteres y los de lista a 24
SHORT = {"clinica": "Clínica dental (base)", "tienda": "Tienda (Excel)", "kine": "Kinesiología (CSV)",
         "ficha": "Ficha clínica (Word)", "contrato": "Contrato (PDF)"}
MENU = [("ejemplos", "Probar un ejemplo"), ("subir", "Subir mi archivo"), ("revisar", "Revisar un mensaje")]
AFTER = [("pasos", "Cómo arreglarlo"), ("corregir", "Archivo corregido"), ("documentos", "Documentación"),
         ("ver", "Ver detalle"), ("menu", "Menú")]


def greeting() -> list[dict]:
    return [msg("Hola, soy Argus. Reviso tus planillas, bases de datos y documentos para encontrar datos "
                "personales mal guardados, como RUT, tarjetas o datos de salud, y te ayudo a corregirlos.\n"
                "Todo lo que ves en esta demo es ficticio. ¿Qué quieres hacer?", MENU)]


def _examples() -> list[dict]:
    from argus.empresas import ejemplos

    items = ejemplos.catalog()
    return [msg("Elige un ejemplo. Son archivos inventados, con datos que parecen reales para que veas cómo "
                "funciona.", [(f"ej:{e['id']}", SHORT.get(e["id"], e["nombre"])) for e in items] + [("menu", "Volver")])]


def _upload_help() -> list[dict]:
    return [msg("Envíame el archivo como adjunto: Excel (.xlsx), CSV, base SQLite (.db), Word (.docx) o PDF, "
                "hasta 15 MB. Trabajo sobre una copia: tu original no se modifica.", [("menu", "Volver")])]


def _nivel_texto(nivel: str) -> str:
    return {"bajo": "riesgo bajo", "medio": "riesgo medio", "alto": "riesgo alto",
            "critico": "riesgo crítico"}.get(nivel, nivel)


def _after_analysis(s: Session, res: dict) -> list[dict]:
    s.conexion, s.nombre, s.modo = res["conexion"]["id"], res["conexion"]["nombre"], "menu"
    top = res["hallazgos"][:4]
    lines = [f"• {h['etiqueta']} en {h['donde']}" + (f", columna «{h['columna']}»" if h["columna"] != "texto" else "") + (" (sensible)" if h["sensible"] else "") for h in top]
    extra = len(res["hallazgos"]) - len(top)
    if extra > 0:
        lines.append(f"• y {extra} más")
    body = (f"{res['resumen']} Eso es {_nivel_texto(res['nivel'])}.\n" + "\n".join(lines)
            if res["hallazgos"] else f"{res['resumen']} No vi datos personales que corregir.")
    return [msg(body, AFTER)]


def _need_file() -> list[dict]:
    return [msg("Primero necesito un archivo. Prueba un ejemplo o envíame el tuyo.", MENU)]


def _detail(s: Session) -> list[dict]:
    from argus.empresas import archivos

    res = archivos.summary(s.conexion)
    lines = [f"• {h['etiqueta']} · {h['donde']} · columna «{h['columna']}» · {h['cantidad']} casos · "
             f"riesgo {h['riesgo']}. Ejemplo: {h['ejemplo']}" for h in res["hallazgos"][:12]]
    return [msg("Esto encontré (los ejemplos van enmascarados):\n" + "\n".join(lines or ["• Nada relevante."]),
                AFTER)]


def _steps(s: Session) -> list[dict]:
    from argus.empresas import archivos

    pasos = archivos.steps(s.conexion)["pasos"]
    lines = [f"{i}. {p['titulo']}. {p['detalle']}" for i, p in enumerate(pasos[:8], 1)]
    tail = ("\nSi tu equipo técnico prefiere hacerlo a mano, en el panel web están las instrucciones SQL "
            "de cada paso." if any(p.get("sql") for p in pasos) else "")
    return [msg("Pasos para tu equipo:\n" + "\n".join(lines) + tail,
                [("corregir", "Hazlo tú por mí"), ("documentos", "Documentación"), ("menu", "Menú")])]


def _correct(s: Session) -> list[dict]:
    from argus.empresas import archivos

    res = archivos.correct(s.conexion)
    out = [msg(res["resumen"])]
    for f in res["archivos"]:
        out.append(msg(f"Aquí va «{f['nombre']}».", archivo=f))
    ejemplos = [f"• {c['columna']}: {c['antes']} → {c['despues']}" for c in res["cambios"][:3]]
    if ejemplos:
        out.append(msg("Algunos cambios:\n" + "\n".join(ejemplos), [("documentos", "Documentación"),
                                                                    ("menu", "Menú")]))
    return out


def _docs(s: Session) -> list[dict]:
    from argus.empresas import archivos

    res = archivos.documentation(s.conexion)
    out = [msg("Preparé el borrador del registro de tratamientos. Completa finalidad, base legal y plazo: "
               "eso lo define tu negocio, no los datos.")]
    out += [msg(f"«{f['nombre']}»", archivo=f) for f in res["archivos"]]
    out[-1]["botones"] = [{"id": "menu", "texto": "Menú"}]
    return out


def _review(text: str) -> list[dict]:
    from argus.personas.preenvio import analyze

    r = analyze(text[:MAX_TEXT])  # el texto no se guarda en la Sesión ni en la bitácora
    k = r["k"]
    gente = "menos de una persona" if k < 1 else f"unas {int(k):,}".replace(",", ".") + " personas"
    attrs = ", ".join(sorted({a["etiqueta"] if "etiqueta" in a else a["tipo"] for a in r["atributos"]}))
    out = [msg(f"{r['mensaje']} Con lo que escribiste calzan {gente} en Chile"
               + (f" (por {attrs})." if attrs else "."))]
    if r["advertencias"]:
        out.append(msg("\n".join("• " + w for w in r["advertencias"])))
    if r["reescritura"]:
        out.append(msg("Te sugiero enviarlo así:\n" + r["reescritura"]["texto"]))
    out[-1]["botones"] = [{"id": "revisar", "texto": "Revisar otro"}, {"id": "menu", "texto": "Menú"}]
    return out


CANCEL = {"menu", "cancelar", "salir", "volver"}
KEYWORDS = [
    ("menu", r"^(hola|buen[oa]s|menu|inicio|empezar|start|ayuda)\b"),
    ("ejemplos", r"\bejemplo"),
    ("pasos", r"\b(paso|como|instruc)"),
    ("corregir", r"\b(corrig|arregl|limpi)"),
    ("documentos", r"\b(document|registro|politica)"),
    ("ver", r"\b(ver|detalle|hallazgo|que encontr)"),
    ("subir", r"\b(subir|adjunt|mi archivo|mi planilla|mi base)"),
    ("revisar", r"\b(revisar|revisa|mensaje)\b"),
]


def _norm(t: str) -> str:
    t = unicodedata.normalize("NFKD", t.lower())
    return "".join(ch for ch in t if not unicodedata.combining(ch)).strip()


def _intent(text: str) -> str | None:
    n = _norm(text)
    for name, pattern in KEYWORDS:
        if re.search(pattern, n):
            return name
    return None


def _run(s: Session, action: str) -> list[dict]:
    if action == "menu":
        s.modo = "menu"
        return greeting()
    if action == "ejemplos":
        return _examples()
    if action.startswith("ej:"):
        from argus.empresas import archivos, ejemplos, service

        path = ejemplos.build(action[3:])
        c = archivos.store_upload(path.name, path.read_bytes())
        service.discover(c["id"])
        return [msg(f"Cargué el ejemplo «{ejemplos.CATALOG[action[3:]]['nombre']}». Lo reviso…")] + \
            _after_analysis(s, archivos.summary(c["id"]))
    if action == "subir":
        return _upload_help()
    if action == "revisar":
        s.modo = "revisar"
        return [msg("Escribe el mensaje que piensas enviar (a un cliente, a una IA o a un grupo). Te digo si "
                    "alguien podría saber de quién hablas, antes de que lo mandes. No guardo el texto.",
                    [("menu", "Cancelar")])]
    if action in {"ver", "pasos", "corregir", "documentos"}:
        if not s.conexion:
            return _need_file()
        return {"ver": _detail, "pasos": _steps, "corregir": _correct, "documentos": _docs}[action](s)
    return [msg("No entendí esa opción.", MENU)]


def handle(sid: str | None, texto: str | None = None, boton: str | None = None,
           canal: str = "web") -> dict:
    """Procesa un turno. Devuelve {sesion, mensajes}."""
    s = session(sid)
    texto = (texto or "")[:MAX_TEXT]
    try:
        if boton:
            action = boton.strip()[:40]
        elif not texto.strip():
            action = "menu"
        elif s.modo == "revisar" and _norm(texto) not in CANCEL:
            s.modo = "menu"
            audit.log(f"canal.{canal}", "chat.turno", accion="revisar_mensaje")
            return {"sesion": s.id, "mensajes": _review(texto)}
        else:
            action = _intent(texto) or "?"
            if action == "?":
                return {"sesion": s.id, "mensajes": [msg("Puedo revisar un archivo tuyo, mostrarte un ejemplo o "
                                                         "revisar un mensaje antes de que lo envíes.", MENU)]}
        out = _run(s, action)
    except KeyError:
        out = [msg("Ese ejemplo no existe.", MENU)]
    except Exception as exc:  # el bot nunca muestra una traza a la persona
        audit.log(f"canal.{canal}", "chat.error", tipo=type(exc).__name__)
        out = [msg("No pude completar eso. Intenta de nuevo o vuelve al menú.", [("menu", "Menú")])]
    audit.log(f"canal.{canal}", "chat.turno", accion=action.split(":")[0], conexion=s.conexion)
    return {"sesion": s.id, "mensajes": out}


def handle_file(sid: str | None, filename: str, content: bytes, canal: str = "web") -> dict:
    """La persona envía un archivo: se guarda como conexión, se analiza y se resume."""
    from argus.empresas import archivos, service
    from argus.empresas.connectors import ConnectorError

    s = session(sid)
    try:
        c = archivos.store_upload(filename, content)
        service.discover(c["id"])
        out = [msg(f"Recibí «{filename}». Lo reviso…")] + _after_analysis(s, archivos.summary(c["id"]))
    except ConnectorError as exc:
        out = [msg(f"No pude abrir ese archivo: {exc}.", [("subir", "Ver formatos"), ("menu", "Menú")])]
    except Exception as exc:
        audit.log(f"canal.{canal}", "chat.error", tipo=type(exc).__name__)
        out = [msg("No pude revisar ese archivo. ¿Está dañado o protegido con clave?", [("menu", "Menú")])]
    audit.log(f"canal.{canal}", "chat.archivo", conexion=s.conexion)
    return {"sesion": s.id, "mensajes": out}
