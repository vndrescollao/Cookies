"""Remediación en tres niveles. Nada cambia en la base sin una persona que lo apruebe.

  1. SUGERIR  · la recomendación en palabras (siempre).
  2. PREPARAR · el SQL exacto, PROBADO EN UNA COPIA de la base: se mide cuántas
                filas cambia y que la base siga íntegra. La original no se toca.
  3. EJECUTAR · solo con aprobación explícita (quién aprueba queda en la
                bitácora), con respaldo previo y con DESHACER.

Hoy la prueba en copia y la ejecución están implementadas para SQLite (la demo).
Para Postgres y MySQL se entrega el SQL preparado y se ejecuta en una base de
staging del cliente (fase siguiente).
"""
from __future__ import annotations

import json
import shutil
import sqlite3
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

from cookies.core import audit, config, db

from .connectors import _safe



class RemediationError(RuntimeError):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _has_id(datamap: dict, table: str) -> bool:
    t = next((t for t in datamap["tablas"] if t["tabla"] == table), None)
    return bool(t) and any(c["columna"] == "id" for c in t["columnas"])


def sql_for(rec: dict, datamap: dict, dialect: str) -> list[str] | None:
    if rec["columna"] == "*":
        return None
    table, col = (_safe(x) for x in rec["columna"].split(".", 1))
    if rec["accion"] == "enmascarar_tarjeta":
        last4 = f"substr({col}, -4)" if dialect == "sqlite" else f"RIGHT({col}, 4)"
        val = f"CONCAT('**** **** **** ', {last4})" if dialect == "mysql" else f"'**** **** **** ' || {last4}"
        return [f"UPDATE {table} SET {col} = {val} WHERE {col} IS NOT NULL AND {col} NOT LIKE '****%'"]
    if rec["accion"] == "separar_sensibles" and _has_id(datamap, table):
        new = f"{table}_{col}_restringido"
        return [
            f"CREATE TABLE IF NOT EXISTS {new} AS SELECT id AS {table}_id, {col} FROM {table} WHERE {col} IS NOT NULL",
            f"UPDATE {table} SET {col} = NULL WHERE {col} IS NOT NULL",
        ]
    return None


def plan(connection: dict, datamap: dict, evaluation: dict) -> list[dict]:
    """Crea (o recrea) las acciones de remediación para una conexión."""
    db.execute("DELETE FROM emp_actions WHERE connection_id=? AND data NOT LIKE '%\"estado\": \"ejecutada\"%'",
               (connection["id"],))
    actions = []
    for rec in evaluation["recomendaciones"]:
        sql = sql_for(rec, datamap, connection["type"])
        a = {"id": uuid.uuid4().hex[:10], "connection_id": connection["id"], "origen": "mapa de datos",
             **rec, "sql": sql, "nivel": "preparar" if sql else "sugerir", "estado": "pendiente",
             "prueba": None, "creada": _now()}
        db.put_json("emp_actions", a["id"], a, connection_id=connection["id"])
        actions.append(a)
    return actions


def add_action(connection_id: str, columna: str, accion: str, texto: str, sql: list[str] | None,
               origen: str) -> dict:
    a = {"id": uuid.uuid4().hex[:10], "connection_id": connection_id, "origen": origen, "columna": columna,
         "accion": accion, "texto": texto, "sql": sql, "nivel": "preparar" if sql else "sugerir",
         "estado": "pendiente", "prueba": None, "creada": _now()}
    db.put_json("emp_actions", a["id"], a, connection_id=connection_id)
    return a


def get(action_id: str) -> dict:
    r = db.one("SELECT data FROM emp_actions WHERE id=?", (action_id,))
    if not r:
        raise RemediationError("Acción no encontrada")
    return json.loads(r["data"])


def list_actions(connection_id: str) -> list[dict]:
    return [json.loads(r["data"]) for r in
            db.all_rows("SELECT data FROM emp_actions WHERE connection_id=?", (connection_id,))]


def _save(a: dict) -> dict:
    db.put_json("emp_actions", a["id"], a, connection_id=a["connection_id"])
    return a


def _sqlite_path(connection: dict) -> Path:
    if connection["type"] != "sqlite":
        raise RemediationError("La prueba en copia y la ejecución están disponibles para SQLite; "
                               "para Postgres/MySQL usa el SQL preparado en tu base de staging.")
    return Path(connection["target"].removeprefix("sqlite:///"))


def _run(path: Path, statements: list[str]) -> int:
    con = sqlite3.connect(path)
    try:
        before = con.total_changes
        with con:
            for s in statements:
                con.execute(s)
        changed = con.total_changes - before
        if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise RemediationError("La base quedó inconsistente")
        return changed
    finally:
        con.close()


def test_on_copy(action_id: str, connection: dict) -> dict:
    a = get(action_id)
    if not a["sql"]:
        raise RemediationError("Esta acción es solo una sugerencia; no tiene SQL")
    src = _sqlite_path(connection)
    with tempfile.TemporaryDirectory(prefix="cookies-copia-") as d:
        copy = Path(d) / "copia.db"
        shutil.copy2(src, copy)
        try:
            changed = _run(copy, a["sql"])
            a["prueba"] = {"ok": True, "filas_afectadas": changed, "fecha": _now()}
        except Exception as exc:
            a["prueba"] = {"ok": False, "error": str(exc)[:300], "fecha": _now()}
    a["estado"] = "probada" if a["prueba"]["ok"] else "falló la prueba"
    audit.log("empresas.remediacion", "accion.probada_en_copia", accion=a["id"], ok=a["prueba"]["ok"],
              filas=a["prueba"].get("filas_afectadas"))
    return _save(a)


def execute(action_id: str, connection: dict, approved_by: str) -> dict:
    a = get(action_id)
    if not approved_by.strip():
        raise RemediationError("Falta quién aprueba")
    if not (a.get("prueba") or {}).get("ok"):
        raise RemediationError("Primero hay que probar la acción en una copia")
    if a["estado"] == "ejecutada":
        raise RemediationError("La acción ya se ejecutó")
    src = _sqlite_path(connection)
    backups = config.DB_PATH.parent / "respaldos"
    backups.mkdir(parents=True, exist_ok=True)
    backup = backups / f"{connection['id']}_{a['id']}_{datetime.now():%Y%m%d%H%M%S}.db"
    shutil.copy2(src, backup)
    changed = _run(src, a["sql"])
    a.update(estado="ejecutada", nivel="ejecutar", aprobada_por=approved_by.strip()[:80],
             ejecutada=_now(), filas_afectadas=changed, respaldo=str(backup))
    audit.log("empresas.remediacion", "accion.ejecutada", accion=a["id"], aprobada_por=a["aprobada_por"],
              filas=changed, respaldo=backup.name)
    return _save(a)


def undo(action_id: str, connection: dict) -> dict:
    a = get(action_id)
    if a["estado"] != "ejecutada" or not a.get("respaldo"):
        raise RemediationError("Solo se puede deshacer una acción ejecutada")
    shutil.copy2(a["respaldo"], _sqlite_path(connection))
    a.update(estado="deshecha", deshecha=_now())
    audit.log("empresas.remediacion", "accion.deshecha", accion=a["id"])
    return _save(a)
