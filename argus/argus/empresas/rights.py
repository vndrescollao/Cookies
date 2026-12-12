"""Atención de derechos: la solicitud del titular llega y el agente la resuelve.

Flujo: Argus Personas envía una solicitud firmada (atestación con las
semillas verificadas del titular) → la bandeja la valida → el agente busca al
titular en las columnas que el mapa marcó como correo o RUT → propone qué
hacer con cada tabla → prepara el SQL (que pasa por los mismos tres niveles de
remediación) → redacta la respuesta y controla el plazo.

Ojo legal: una ficha clínica se debe conservar (Ley 20.584), así que en
tablas con datos de salud el agente no borra: anonimiza el contacto y lo explica.
"""
from __future__ import annotations

import json
import logging
import uuid
from datetime import date, datetime, timezone

from argus.core import attest, audit, db, leyes, llm
from argus.personas import legal

from . import remediation, service
from .connectors import open_connector

log = logging.getLogger("argus.empresas.rights")

SYSTEM = """Eres el agente de atención de derechos de Argus Empresas. Redacta, en español de
Chile, la respuesta formal de una PYME a una solicitud de supresión de datos personales.
Sé claro y cortés. Explica qué se eliminará, qué se anonimizará y qué se conserva por
obligación legal (p. ej. la ficha clínica, Ley 20.584). No inventes hechos ni plazos.
""" + leyes.REGLA_PROMPT

TEMAS = ["derechos", "plazos", "ficha_clinica", "datos_sensibles"]

SCHEMA = {"type": "object", "properties": {"asunto": {"type": "string"}, "cuerpo": {"type": "string"}},
          "required": ["asunto", "cuerpo"], "additionalProperties": False}


class RightsError(RuntimeError):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def receive(payload: dict, signature: str | None, origin: str) -> dict:
    verified = bool(signature) and attest.verify(payload, signature)
    rid = uuid.uuid4().hex[:10]
    today = date.today()
    req = {"id": rid, "origen": origin, "tipo": payload.get("tipo", "supresion"),
           "titular": payload.get("titular", {}), "url": payload.get("url", ""),
           "mensaje": payload.get("mensaje", "")[:4000], "identidad_verificada": verified,
           "verificacion": payload.get("verificacion", ""), "recibida": today.isoformat(),
           "plazos": legal.deadlines(today), "estado": "recibida", "acciones": [], "coincidencias": []}
    db.put_json("emp_rights", rid, req)
    audit.log("empresas.derechos", "solicitud.recibida", solicitud=rid, origen=origin,
              identidad_verificada=verified)
    return req


def get(rid: str) -> dict:
    r = db.one("SELECT data FROM emp_rights WHERE id=?", (rid,))
    if not r:
        raise RightsError("Solicitud no encontrada")
    return json.loads(r["data"])


def list_all() -> list[dict]:
    return [json.loads(r["data"]) for r in db.all_rows("SELECT data FROM emp_rights")]


def _save(req: dict) -> dict:
    db.put_json("emp_rights", req["id"], req)
    return req


def resolve(rid: str, connection_id: str) -> dict:
    req = get(rid)
    if not req["identidad_verificada"]:
        raise RightsError("La identidad del titular no está verificada: pide verificación antes de actuar")
    conn = service.get(connection_id)
    if not conn["datamap"]:
        raise RightsError("Primero descubre el mapa de datos de esta conexión")
    connector = open_connector(conn["type"], conn["target"])
    titular = req["titular"]
    keys = {"email": titular.get("email"), "rut": titular.get("rut")}
    matches = []
    for t in conn["datamap"]["tablas"]:
        cats_by_col = {c["columna"]: c["categorias"] for c in t["columnas"]}
        for col, cats in cats_by_col.items():
            for k, v in keys.items():
                if v and k in cats:
                    rows = connector.find(t["tabla"], col, v)
                    if rows:
                        sensitive = any(i["sensible"] for cs in cats_by_col.values() for i in cs.values())
                        contact = [c for c, cs in cats_by_col.items()
                                   if set(cs) & {"email", "telefono", "direccion"}]
                        matches.append({"tabla": t["tabla"], "columna": col, "por": k, "filas": len(rows),
                                        "sensible": sensitive, "contacto": contact})
    actions = []
    for m in matches:
        value = keys[m["por"]]
        where = remediation.Predicate(m["columna"], value)
        if m["sensible"]:
            if not m["contacto"]:
                continue
            op = remediation.Operation("anular", m["tabla"], where, tuple(m["contacto"]))
            text = (f"{m['tabla']}: contiene datos de salud que deben conservarse (Ley 20.584). "
                    "Se anonimiza el contacto y se restringe el uso.")
        else:
            op = remediation.Operation("suprimir", m["tabla"], where)
            text = f"{m['tabla']}: eliminar las {m['filas']} filas del titular."
        a = remediation.propose(conn, op, text, origen=f"solicitud {rid}", columna=f"{m['tabla']}.{m['columna']}")
        actions.append(a["id"])
    req.update(coincidencias=matches, acciones=actions, conexion=connection_id, estado="en revisión",
               respuesta=_draft_response(req, matches))
    audit.log("empresas.derechos", "solicitud.resuelta_por_agente", solicitud=rid, tablas=len(matches),
              acciones=len(actions))
    return _save(req)


def _draft_response(req: dict, matches: list[dict]) -> dict:
    nombre = req["titular"].get("nombre") or "titular"
    lines = [f"- {m['tabla']}: " + ("se anonimizan sus datos de contacto; la ficha clínica se conserva por "
                                    "obligación legal (Ley 20.584)." if m["sensible"] else "se eliminan sus datos.")
             for m in matches] or ["- No encontramos datos suyos en nuestros registros."]
    base = {"asunto": "Respuesta a su solicitud de supresión de datos personales",
            "cuerpo": f"Estimado/a {nombre}:\n\nRecibimos su solicitud ({req['recibida']}) y verificamos su "
                      f"identidad. Resultado:\n" + "\n".join(lines) +
                      "\n\nQuedamos atentos a cualquier consulta.\n\nEncargado de datos personales",
            "redaccion": "plantilla",
            "citas": leyes.citas(["L19628-A12", "L19628-2027-A7"] + (["L20584-A13"] if any(m["sensible"] for m in matches) else []))}
    if llm.available("derechos"):
        fund = leyes.fundamentos(TEMAS)
        try:
            out = llm.ask_json(SYSTEM, json.dumps({"solicitud": {k: req[k] for k in ("tipo", "recibida", "mensaje")},
                                                   "resultado": matches, "borrador": base["cuerpo"],
                                                   "fundamentos": fund},
                                                  ensure_ascii=False), leyes.con_citas(SCHEMA), max_tokens=4000,
                               role="derechos")
            if out:
                valid, _ = leyes.revisar(out, fund)
                return {"asunto": out["asunto"], "cuerpo": out["cuerpo"], "citas": valid or base["citas"],
                        "redaccion": f"llm ({llm.describe("derechos")})"}
        except Exception as exc:
            log.warning("Respuesta con LLM falló: %s", exc)
    return base


def close(rid: str) -> dict:
    req = get(rid)
    pending = [a for a in req["acciones"] if remediation.get(a)["estado"] != "aplicada"]
    req["estado"] = "respondida" if not pending else "respondida (acciones pendientes)"
    req["respondida"] = _now()
    audit.log("empresas.derechos", "solicitud.respondida", solicitud=rid, pendientes=len(pending))
    return _save(req)
