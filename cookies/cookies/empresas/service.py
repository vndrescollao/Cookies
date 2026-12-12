"""Conexiones registradas de la PYME y su mapa de datos."""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

from cookies.core import audit, db

from . import discovery, remediation, score
from .connectors import ConnectorError, open_connector


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def add(name: str, type_: str, target: str) -> dict:
    open_connector(type_, target).tables()  # valida que se puede leer
    cid = uuid.uuid4().hex[:10]
    db.execute("INSERT INTO emp_connections (id, name, type, target, created_at) VALUES (?,?,?,?,?)",
               (cid, name[:80], type_, target, _now()))
    audit.log("empresas", "conexion.agregada", conexion=cid, tipo=type_)  # el destino no se registra
    return get(cid)


def get(cid: str) -> dict:
    c = db.one("SELECT * FROM emp_connections WHERE id=?", (cid,))
    if not c:
        raise ConnectorError("Conexión no encontrada")
    c["datamap"] = json.loads(c["datamap"]) if c["datamap"] else None
    return c


def public(c: dict) -> dict:
    return {k: c[k] for k in ("id", "name", "type", "created_at")} | {"descubierta": bool(c["datamap"])}


def list_all() -> list[dict]:
    return [public(get(r["id"])) for r in db.all_rows("SELECT id FROM emp_connections ORDER BY created_at")]


def discover(cid: str) -> dict:
    c = get(cid)
    dm = discovery.discover(open_connector(c["type"], c["target"]))
    db.execute("UPDATE emp_connections SET datamap=? WHERE id=?", (json.dumps(dm, ensure_ascii=False), cid))
    ev = score.evaluate(dm)
    remediation.plan(c, dm, ev)
    audit.log("empresas", "mapa.descubierto", conexion=cid, modo=dm["modo"], puntaje=ev["puntaje"],
              sensibles=ev["columnas_sensibles"])
    return {"datamap": dm, "evaluacion": ev}
