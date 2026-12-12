"""Remediación: el único camino por el que Argus cambia la base de una PYME.

Interfaz (todo lo que un llamador necesita saber):

    propose(connection, op | None, texto, origen) -> Acción
    rehearse(action_id)                           -> Acción  (ensayo, la base no cambia)
    apply(action_id, aprobado_por)                -> Acción  (respaldo granular + aplicación)
    revert(action_id)                             -> Acción  (deshacer condicional)

Ciclo de vida de una Acción (las transiciones las impone este módulo):

    sugerencia                      (sin operación: solo texto)
    propuesta ──ensayar──▶ ensayada ──aplicar──▶ aplicada ──revertir──▶ revertida
        ▲                    │  ▲                   │                    (o «revertida con conflictos»)
        └──ensayo fallido◀───┘  └──re-ensayar si las filas cambiaron (huella)

Reglas que no dependen de la buena voluntad de nadie:
  * No se aplica sin un ensayo exitoso, y la huella de las filas del ensayo
    debe coincidir con la de las filas al aplicar.
  * No se aplica sin el nombre de quien aprueba.
  * El deshacer (imágenes cifradas) se guarda ANTES del commit.
  * Todo paso queda en la bitácora, sin datos personales.
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

from argus.core import audit, db

from . import credentials, vault
from .engine import Engine, EngineError, StaleRehearsal
from .operations import Operation, Predicate

__all__ = ["Operation", "Predicate", "RemediationError", "propose", "rehearse", "apply", "revert", "get",
           "list_actions", "purge_expired"]


class RemediationError(RuntimeError):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _connection(cid: str) -> dict:
    from argus.empresas import service

    return service.get(cid)


def _save(a: dict) -> dict:
    db.put_json("emp_actions", a["id"], a, connection_id=a["connection_id"])
    return a


def get(action_id: str) -> dict:
    r = db.one("SELECT data FROM emp_actions WHERE id=?", (action_id,))
    if not r:
        raise RemediationError("Acción no encontrada")
    return json.loads(r["data"])


def list_actions(connection_id: str) -> list[dict]:
    rows = db.all_rows("SELECT data FROM emp_actions WHERE connection_id=?", (connection_id,))
    return sorted((json.loads(r["data"]) for r in rows), key=lambda a: a["creada"])


def propose(connection: dict, op: Operation | None, texto: str, origen: str, columna: str = "*") -> dict:
    a = {"id": uuid.uuid4().hex[:10], "connection_id": connection["id"], "origen": origen,
         "columna": columna, "texto": texto, "creada": _now(), "historial": []}
    if op is None:
        a.update(estado="sugerencia", operacion=None, descripcion=texto, sql=None)
    else:
        a.update(estado="propuesta", operacion=op.to_dict(), descripcion=op.describe(), sql=None)
    a["historial"].append({"fecha": _now(), "estado": a["estado"]})
    audit.log("empresas.remediacion", "accion.propuesta", accion=a["id"], conexion=connection["id"],
              tipo=op.kind if op else "sugerencia", origen=origen)
    return _save(a)


def _transition(a: dict, estado: str, **extra) -> dict:
    a.update(estado=estado, **extra)
    a["historial"].append({"fecha": _now(), "estado": estado})
    return _save(a)


def _engine(a: dict) -> tuple[Engine, Operation]:
    if not a.get("operacion"):
        raise RemediationError("Esta acción es solo una sugerencia")
    try:
        url = credentials.write_url(_connection(a["connection_id"]))
    except credentials.CredentialError as exc:
        raise RemediationError(str(exc)) from exc
    return Engine(url), Operation.from_dict(a["operacion"])


def rehearse(action_id: str) -> dict:
    a = get(action_id)
    if a["estado"] not in {"propuesta", "ensayada", "ensayo fallido"}:
        raise RemediationError(f"No se puede ensayar una acción en estado «{a['estado']}»")
    eng, op = _engine(a)
    try:
        r = eng.rehearse(op)
    except (EngineError, Exception) as exc:
        audit.log("empresas.remediacion", "accion.ensayo_fallido", accion=a["id"], error=str(exc)[:200])
        return _transition(a, "ensayo fallido", ensayo={"ok": False, "error": str(exc)[:300], "fecha": _now()})
    audit.log("empresas.remediacion", "accion.ensayada", accion=a["id"], filas=r.rows, metodo=r.method)
    return _transition(a, "ensayada", sql=r.sql, ensayo={"ok": True, "filas": r.rows, "metodo": r.method,
                                                          "huella": r.fingerprint, "fecha": _now()})


def apply(action_id: str, aprobado_por: str) -> dict:
    a = get(action_id)
    approver = (aprobado_por or "").strip()[:80]
    if not approver:
        raise RemediationError("Falta el nombre de quien aprueba")
    if a["estado"] != "ensayada" or not (a.get("ensayo") or {}).get("ok"):
        raise RemediationError("Primero hay que ensayar la acción con éxito")
    eng, op = _engine(a)
    try:
        res = eng.apply(op, a["ensayo"]["huella"],
                        on_images=lambda before, after: vault.put(a["id"], before, after))
    except StaleRehearsal as exc:
        vault.drop(a["id"])
        audit.log("empresas.remediacion", "accion.ensayo_vencido", accion=a["id"])
        _transition(a, "propuesta", ensayo=None)
        raise RemediationError(str(exc)) from exc
    except Exception as exc:
        vault.drop(a["id"])  # la transacción hizo rollback: el deshacer no sirve
        audit.log("empresas.remediacion", "accion.fallo_al_aplicar", accion=a["id"], error=str(exc)[:200])
        raise RemediationError(f"No se aplicó nada: {exc}") from exc
    meta = db.one("SELECT digest, expires_at FROM emp_undo WHERE action_id=?", (a["id"],)) or {}
    audit.log("empresas.remediacion", "accion.aplicada", accion=a["id"], aprobada_por=approver,
              filas=res.rows, deshacer_huella=meta.get("digest"), deshacer_vence=meta.get("expires_at"))
    return _transition(a, "aplicada", aprobada_por=approver, aplicada=_now(), filas_afectadas=res.rows,
                       deshacer={"filas": len(res.before), "vence": meta.get("expires_at")})


def revert(action_id: str) -> dict:
    a = get(action_id)
    if a["estado"] != "aplicada":
        raise RemediationError("Solo se puede deshacer una acción aplicada")
    eng, op = _engine(a)
    try:
        before, after = vault.get(a["id"])
    except vault.VaultError as exc:
        raise RemediationError(str(exc)) from exc
    r = eng.revert(op, before, after)
    estado = "revertida" if not r.conflicts else "revertida con conflictos"
    audit.log("empresas.remediacion", "accion.revertida", accion=a["id"], filas=r.restored,
              conflictos=len(r.conflicts))
    if not r.conflicts:
        vault.drop(a["id"])
    return _transition(a, estado, revertida=_now(), filas_restauradas=r.restored,
                       conflictos=[{"motivo": c["motivo"]} for c in r.conflicts][:50])


def purge_expired() -> int:
    n = vault.purge_expired()
    if n:
        audit.log("empresas.remediacion", "deshacer.vencido_borrado", entradas=n)
    return n
