"""Adaptadores de motor para la remediación (la costura entre Argus y la base de la PYME).

Una sola implementación sobre SQLAlchemy Core cubre SQLite, Postgres y MySQL:
las sentencias se construyen como objetos (nunca concatenando texto), así que
las comillas, los parámetros y el «igual que admite nulos» salen correctos en
cada dialecto. Lo que de verdad varía entre motores está aislado aquí:

  ENSAYO (ADR 0004)
    * SQLite y Postgres tienen DDL transaccional: la operación se corre dentro
      de una transacción, se mide y se hace ROLLBACK. La base no cambia.
    * MySQL hace commit implícito con el DDL. Las operaciones que solo cambian
      datos se ensayan igual (InnoDB); las que crean tablas («mover») se
      ensayan en una BASE SOMBRA: copia de las tablas involucradas en una base
      temporal, que se borra al terminar.

  APLICACIÓN
    Una transacción: se bloquean y leen las filas (imagen previa), se
    comprueba que son las mismas que se ensayaron (huella), se aplica, se lee
    la imagen posterior y se confirma.

  REVERSIÓN (deshacer granular, ADR 0005)
    Fila por fila y CONDICIONAL: solo se restaura una fila si hoy sigue igual
    a como la dejó Argus. Si alguien la cambió después, no se pisa: se
    informa como conflicto.
"""
from __future__ import annotations

import base64
import datetime as dt
import decimal
import hashlib
import json
import uuid
from dataclasses import dataclass

import sqlalchemy as sa

from .operations import Operation


class EngineError(RuntimeError):
    pass


class StaleRehearsal(EngineError):
    """Las filas afectadas cambiaron entre el ensayo y la aplicación."""


@dataclass
class Rehearsal:
    rows: int
    fingerprint: str
    method: str
    sql: list[str]


@dataclass
class Applied:
    rows: int
    before: list[dict]
    after: list[dict]


@dataclass
class Reverted:
    restored: int
    conflicts: list[dict]


# ── Codificación de filas con sus tipos (para cifrarlas y restaurarlas tal cual) ──
def encode_value(v):
    if isinstance(v, dt.datetime):
        return {"$t": "datetime", "v": v.isoformat()}
    if isinstance(v, dt.date):
        return {"$t": "date", "v": v.isoformat()}
    if isinstance(v, dt.time):
        return {"$t": "time", "v": v.isoformat()}
    if isinstance(v, decimal.Decimal):
        return {"$t": "decimal", "v": str(v)}
    if isinstance(v, (bytes, bytearray, memoryview)):
        return {"$t": "bytes", "v": base64.b64encode(bytes(v)).decode()}
    return v


def decode_value(v):
    if isinstance(v, dict) and "$t" in v:
        t, x = v["$t"], v["v"]
        return {"datetime": dt.datetime.fromisoformat, "date": dt.date.fromisoformat,
                "time": dt.time.fromisoformat, "decimal": decimal.Decimal,
                "bytes": base64.b64decode}[t](x)
    return v


def encode_rows(rows: list[dict]) -> list[dict]:
    return [{k: encode_value(v) for k, v in r.items()} for r in rows]


def decode_rows(rows: list[dict]) -> list[dict]:
    return [{k: decode_value(v) for k, v in r.items()} for r in rows]


class Engine:
    """Adaptador de escritura. Se construye con la CREDENCIAL DE ESCRITURA,
    que nunca se guarda (ADR 0002)."""

    def __init__(self, write_url: str):
        if write_url.startswith("sqlite"):
            self.engine = sa.create_engine(write_url)

            # pysqlite no abre transacción antes del DDL: sin esto, un CREATE TABLE
            # dentro del ensayo se confirmaría solo y el ROLLBACK no lo desharía.
            @sa.event.listens_for(self.engine, "connect")
            def _no_implicit(dbapi_conn, _):
                dbapi_conn.isolation_level = None

            @sa.event.listens_for(self.engine, "begin")
            def _begin(conn):
                conn.exec_driver_sql("BEGIN")
        else:
            self.engine = sa.create_engine(write_url, pool_pre_ping=True)
        self.dialect = self.engine.dialect.name  # sqlite | postgresql | mysql

    # ── Reflexión y validación ─────────────────────────────────────────
    def _table(self, name: str, conn, schema: str | None = None) -> sa.Table:
        try:
            return sa.Table(name, sa.MetaData(), autoload_with=conn, schema=schema)
        except sa.exc.NoSuchTableError as exc:
            raise EngineError(f"No existe la tabla {name}") from exc

    @staticmethod
    def _pk(t: sa.Table) -> list[sa.Column]:
        pk = list(t.primary_key.columns)
        if not pk:
            raise EngineError(f"La tabla {t.name} no tiene clave primaria: no se puede deshacer fila por fila, "
                              "así que la acción queda solo como sugerencia")
        return pk

    def _check(self, op: Operation, t: sa.Table) -> None:
        for c in (*op.columns, op.where.column):
            if c not in t.c:
                raise EngineError(f"No existe la columna {t.name}.{c}")
        if op.kind == "enmascarar":
            for c in op.columns:
                if not isinstance(t.c[c].type, sa.String):
                    raise EngineError(f"{t.name}.{c} no es texto: no se puede enmascarar sin cambiar su tipo")
        if op.kind in {"anular", "mover"}:
            for c in op.columns:
                if not t.c[c].nullable:
                    raise EngineError(f"{t.name}.{c} no admite nulos")
        self._pk(t)

    def _check_cascades(self, op: Operation, t: sa.Table, conn) -> None:
        """Suprimir con ON DELETE CASCADE / SET NULL cambiaría filas de OTRAS tablas
        que no están en la imagen previa: el deshacer quedaría incompleto. Se rechaza."""
        if op.kind != "suprimir":
            return
        insp = sa.inspect(conn)
        for other in insp.get_table_names(schema=t.schema):
            for fk in insp.get_foreign_keys(other, schema=t.schema):
                if fk.get("referred_table") != t.name:
                    continue
                ondelete = ((fk.get("options") or {}).get("ondelete") or "").upper()
                if ondelete in {"CASCADE", "SET NULL", "SET DEFAULT"}:
                    raise EngineError(f"{other} referencia a {t.name} con ON DELETE {ondelete}: suprimir "
                                      "cambiaría filas que el deshacer no cubre. Usa «anular».")

    def _pred(self, t: sa.Table, op: Operation):
        col = t.c[op.where.column]
        if op.where.value is None:
            return col.is_not(None)
        return sa.func.lower(sa.cast(col, sa.String)) == op.where.value.lower()

    # ── Sentencias ────────────────────────────────────────────────────
    def _target(self, op: Operation, t: sa.Table) -> sa.Table:
        pk = self._pk(t)
        cols = [sa.Column(f"{t.name}_{c.name}", c.type.copy(), primary_key=True) for c in pk]
        src = t.c[op.columns[0]]
        cols.append(sa.Column(src.name, src.type.copy()))
        return sa.Table(op.target_table, sa.MetaData(), *cols, schema=t.schema)

    def _mutate(self, conn, op: Operation, t: sa.Table) -> int:
        pred = self._pred(t, op)
        if op.kind == "enmascarar":
            k = op.keep_last
            values = {}
            for c in op.columns:
                col = sa.cast(t.c[c], sa.String)
                values[c] = sa.literal("**** ").concat(sa.func.substr(col, sa.func.length(col) - (k - 1)))
            masked = sa.and_(*[~t.c[c].like("****%") for c in op.columns])
            return conn.execute(sa.update(t).where(pred, masked).values(**values)).rowcount
        if op.kind == "anular":
            return conn.execute(sa.update(t).where(pred).values({c: None for c in op.columns})).rowcount
        if op.kind == "suprimir":
            return conn.execute(sa.delete(t).where(pred)).rowcount
        if op.kind == "mover":
            target = self._target(op, t)
            if sa.inspect(conn).has_table(target.name, schema=t.schema):
                raise EngineError(f"Ya existe la tabla {target.name}")
            target.create(conn)
            pk = self._pk(t)
            src = op.columns[0]
            conn.execute(sa.insert(target).from_select(
                [*(f"{t.name}_{c.name}" for c in pk), src],
                sa.select(*pk, t.c[src]).where(pred)))
            return conn.execute(sa.update(t).where(pred).values({src: None})).rowcount
        raise EngineError(f"Operación desconocida: {op.kind}")

    def _snapshot(self, conn, op: Operation, t: sa.Table, lock: bool) -> list[dict]:
        pk = self._pk(t)
        cols = list(t.c) if op.kind == "suprimir" else [*pk, *(t.c[c] for c in op.columns)]
        q = sa.select(*cols).where(self._pred(t, op)).order_by(*pk)
        if lock and self.dialect != "sqlite":
            q = q.with_for_update()
        return [dict(r._mapping) for r in conn.execute(q)]

    def _rows_by_pk(self, conn, t: sa.Table, cols: list[str], keys: list[tuple]) -> list[dict]:
        pk = self._pk(t)
        if not keys:
            return []
        q = sa.select(*pk, *(t.c[c] for c in cols)).where(sa.tuple_(*pk).in_(keys)).order_by(*pk)
        return [dict(r._mapping) for r in conn.execute(q)]

    def _fingerprint(self, t: sa.Table, rows: list[dict]) -> str:
        keys = sorted(json.dumps([encode_value(r[c.name]) for c in self._pk(t)], default=str) for r in rows)
        return hashlib.sha256(("\n".join(keys)).encode()).hexdigest()

    def preview(self, op: Operation) -> list[str]:
        """El SQL que verá la persona que aprueba, con los valores a la vista."""
        with self.engine.connect() as conn:
            t = self._table(op.table, conn)
            self._check(op, t)
            pred = self._pred(t, op)
            stmts = []
            if op.kind == "mover":
                stmts.append(str(sa.schema.CreateTable(self._target(op, t)).compile(self.engine)).strip())
                pk = self._pk(t)
                stmts.append(sa.insert(self._target(op, t)).from_select(
                    [*(f"{t.name}_{c.name}" for c in pk), op.columns[0]],
                    sa.select(*pk, t.c[op.columns[0]]).where(pred)))
                stmts.append(sa.update(t).where(pred).values({op.columns[0]: None}))
            elif op.kind == "suprimir":
                stmts.append(sa.delete(t).where(pred))
            elif op.kind == "anular":
                stmts.append(sa.update(t).where(pred).values({c: None for c in op.columns}))
            else:
                k = op.keep_last
                vals = {c: sa.literal("**** ").concat(sa.func.substr(sa.cast(t.c[c], sa.String),
                        sa.func.length(sa.cast(t.c[c], sa.String)) - (k - 1))) for c in op.columns}
                stmts.append(sa.update(t).where(pred, *[~t.c[c].like("****%") for c in op.columns]).values(**vals))
        out = []
        for s in stmts:
            out.append(s if isinstance(s, str) else
                       str(s.compile(self.engine, compile_kwargs={"literal_binds": True})))
        return out

    # ── Ensayo ────────────────────────────────────────────────────────
    def rehearse(self, op: Operation) -> Rehearsal:
        if self.dialect == "mysql" and op.changes_structure:
            return self._rehearse_shadow(op)
        with self.engine.connect() as conn:
            tx = conn.begin()
            try:
                t = self._table(op.table, conn)
                self._check(op, t)
                self._check_cascades(op, t, conn)
                rows = self._snapshot(conn, op, t, lock=False)
                n = self._mutate(conn, op, t)
                if self.dialect == "sqlite":
                    if conn.exec_driver_sql("PRAGMA foreign_key_check").fetchall():
                        raise EngineError("La operación dejaría referencias rotas (claves foráneas)")
                    conn.exec_driver_sql("PRAGMA integrity_check")
            finally:
                tx.rollback()
        return Rehearsal(rows=n, fingerprint=self._fingerprint(t, rows),
                         method="transacción con ROLLBACK", sql=self.preview(op))

    def _rehearse_shadow(self, op: Operation) -> Rehearsal:  # pragma: no cover - requiere MySQL
        shadow = f"argus_sombra_{uuid.uuid4().hex[:8]}"
        with self.engine.connect() as conn:
            src_schema = conn.exec_driver_sql("SELECT DATABASE()").scalar()
            t = self._table(op.table, conn)
            self._check(op, t)
            rows = self._snapshot(conn, op, t, lock=False)
            conn.exec_driver_sql(f"CREATE DATABASE `{shadow}`")
            try:
                conn.exec_driver_sql(f"CREATE TABLE `{shadow}`.`{op.table}` LIKE `{src_schema}`.`{op.table}`")
                conn.exec_driver_sql(f"INSERT INTO `{shadow}`.`{op.table}` SELECT * FROM `{src_schema}`.`{op.table}`")
                conn.commit()
                st = self._table(op.table, conn, schema=shadow)
                with conn.begin():
                    n = self._mutate(conn, op, st)
            finally:
                conn.exec_driver_sql(f"DROP DATABASE IF EXISTS `{shadow}`")
                conn.commit()
        return Rehearsal(rows=n, fingerprint=self._fingerprint(t, rows), method="base sombra (MySQL)",
                         sql=self.preview(op))

    # ── Aplicación ────────────────────────────────────────────────────
    def apply(self, op: Operation, expected_fingerprint: str, on_images=None) -> Applied:
        """Aplica en una transacción. `on_images(before, after)` se llama ANTES del
        commit para guardar el deshacer: si falla, la base no cambia."""
        with self.engine.connect() as conn:
            if self.dialect == "mysql" and op.changes_structure:  # pragma: no cover
                with conn.begin():
                    t = self._table(op.table, conn)
                    self._target(op, t).create(conn)  # el DDL se confirma solo en MySQL
            with conn.begin():
                t = self._table(op.table, conn)
                self._check(op, t)
                self._check_cascades(op, t, conn)
                before = self._snapshot(conn, op, t, lock=True)
                if self._fingerprint(t, before) != expected_fingerprint:
                    raise StaleRehearsal("Las filas cambiaron desde el ensayo: vuelve a ensayar antes de aplicar")
                n = self._mutate(conn, op, t) if not (self.dialect == "mysql" and op.changes_structure) \
                    else self._mutate_mysql_move(conn, op, t)
                if n != len(before) and op.kind != "enmascarar":
                    raise EngineError(f"Se esperaban {len(before)} filas y cambiaron {n}; no se aplicó nada")
                keys = [tuple(r[c.name] for c in self._pk(t)) for r in before]
                after = [] if op.kind == "suprimir" else self._rows_by_pk(conn, t, list(op.columns), keys)
                if on_images:
                    on_images(before, after)
        return Applied(rows=n, before=before, after=after)

    def _mutate_mysql_move(self, conn, op, t):  # pragma: no cover - requiere MySQL
        target = self._target(op, t)
        pk = self._pk(t)
        pred = self._pred(t, op)
        conn.execute(sa.insert(target).from_select([*(f"{t.name}_{c.name}" for c in pk), op.columns[0]],
                                                   sa.select(*pk, t.c[op.columns[0]]).where(pred)))
        return conn.execute(sa.update(t).where(pred).values({op.columns[0]: None})).rowcount

    # ── Reversión condicional ─────────────────────────────────────────
    def revert(self, op: Operation, before: list[dict], after: list[dict]) -> Reverted:
        restored, conflicts = 0, []
        with self.engine.connect() as conn:
            with conn.begin():
                t = self._table(op.table, conn)
                pk = self._pk(t)
                after_by_key = {tuple(r[c.name] for c in pk): r for r in after}
                for row in before:
                    key = tuple(row[c.name] for c in pk)
                    match = sa.and_(*[c == row[c.name] for c in pk])
                    if op.kind == "suprimir":
                        exists = conn.execute(sa.select(sa.func.count()).select_from(t).where(match)).scalar()
                        if exists:
                            conflicts.append({"clave": list(key), "motivo": "la fila volvió a existir"})
                            continue
                        conn.execute(sa.insert(t).values(**row))
                        restored += 1
                        continue
                    now = after_by_key.get(key)
                    if now is None:
                        conflicts.append({"clave": list(key), "motivo": "sin imagen posterior"})
                        continue
                    unchanged = sa.and_(*[t.c[c].is_not_distinct_from(now[c]) for c in op.columns])
                    res = conn.execute(sa.update(t).where(match, unchanged)
                                       .values({c: row[c] for c in op.columns}))
                    if res.rowcount == 1:
                        restored += 1
                    else:
                        conflicts.append({"clave": list(key), "motivo": "la fila cambió después de aplicar"})
                if op.kind == "mover" and not conflicts and self.dialect != "mysql":
                    self._target(op, t).drop(conn)
            if op.kind == "mover" and not conflicts and self.dialect == "mysql":  # pragma: no cover
                with conn.begin():
                    self._target(op, self._table(op.table, conn)).drop(conn)
        return Reverted(restored=restored, conflicts=conflicts)
