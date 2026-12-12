"""Remediación: ensayo, aplicación con deshacer cifrado y reversión condicional.

Corre contra SQLite siempre y contra Postgres si ARGUS_TEST_PG_URL apunta a un
servidor (p. ej. postgresql+psycopg://postgres@localhost:55432/postgres).
MySQL (base sombra) NO se ejercita en estas pruebas: queda NO MEDIDO.
"""
import datetime as dt
import os
import uuid

import pytest
import sqlalchemy as sa

from argus.core import audit, db
from argus.empresas import remediation, service
from argus.empresas.remediation import Operation, Predicate, vault

PG = os.environ.get("ARGUS_TEST_PG_URL")
BACKENDS = ["sqlite"] + (["postgres"] if PG else [])


def _schema(eng, with_fk: bool):
    md = sa.MetaData()
    sa.Table("pacientes", md, sa.Column("id", sa.Integer, primary_key=True), sa.Column("email", sa.String(80)),
             sa.Column("telefono", sa.String(20)), sa.Column("nacimiento", sa.Date),
             sa.Column("tarjeta", sa.String(30)), sa.Column("notas", sa.Text))
    fk = [sa.ForeignKey("pacientes.id")] if with_fk else []
    sa.Table("citas", md, sa.Column("id", sa.Integer, primary_key=True), sa.Column("paciente_id", sa.Integer, *fk))
    sa.Table("sin_pk", md, sa.Column("email", sa.String(80)))
    md.drop_all(eng)
    md.create_all(eng)
    with eng.begin() as c:
        c.execute(md.tables["pacientes"].insert(), [
            {"id": i, "email": f"p{i}@ejemplo.cl", "telefono": f"+5691111000{i}", "nacimiento": dt.date(1990, 1, i),
             "tarjeta": "4111111111111111", "notas": "diabético" if i % 2 else None} for i in range(1, 6)])
        c.execute(md.tables["citas"].insert(), [{"id": 1, "paciente_id": 1}])
        c.execute(md.tables["sin_pk"].insert(), [{"email": "x@ejemplo.cl"}])


@pytest.fixture(params=BACKENDS)
def conn(request, tmp_path, monkeypatch):
    if request.param == "sqlite":
        path = tmp_path / "pyme.db"
        url = f"sqlite:///{path}"
        eng = sa.create_engine(url)
        _schema(eng, with_fk=False)
        c = service.add("pyme", "sqlite", str(path))
    else:
        eng = sa.create_engine(PG)
        _schema(eng, with_fk=True)
        monkeypatch.setenv("ARGUS_WRITE_TEST", PG)
        c = service.add("pyme", "postgres", PG, write_env="ARGUS_WRITE_TEST")
    c["engine"] = eng
    yield c
    eng.dispose()


def _val(eng, sql):
    with eng.connect() as c:
        return c.execute(sa.text(sql)).scalar()


def _propose(c, op):
    return remediation.propose(c, op, "prueba", "test")


def test_rehearsal_never_changes_data(conn):
    a = _propose(conn, Operation("enmascarar", "pacientes", Predicate("tarjeta"), ("tarjeta",)))
    with pytest.raises(remediation.RemediationError):
        remediation.apply(a["id"], "Ana")  # sin ensayo no se aplica
    r = remediation.rehearse(a["id"])
    assert r["estado"] == "ensayada" and r["ensayo"]["filas"] == 5
    assert _val(conn["engine"], "SELECT COUNT(*) FROM pacientes WHERE tarjeta LIKE '****%'") == 0


def test_apply_and_revert_restore_exact_values(conn):
    a = _propose(conn, Operation("anular", "pacientes", Predicate("email", "P2@EJEMPLO.CL"),
                                 ("email", "telefono", "nacimiento")))
    remediation.rehearse(a["id"])
    with pytest.raises(remediation.RemediationError):
        remediation.apply(a["id"], "   ")
    done = remediation.apply(a["id"], "Ana")
    assert done["estado"] == "aplicada" and done["filas_afectadas"] == 1
    assert _val(conn["engine"], "SELECT email FROM pacientes WHERE id=2") is None
    # el deshacer está cifrado: el correo no aparece en claro ni en la bóveda ni en la bitácora
    blob = db.one("SELECT blob FROM emp_undo WHERE action_id=?", (a["id"],))["blob"]
    assert b"p2@ejemplo.cl" not in blob
    assert all("p2@ejemplo.cl" not in str(e["detail"]) for e in audit.entries())
    back = remediation.revert(a["id"])
    assert back["estado"] == "revertida" and back["filas_restauradas"] == 1
    assert _val(conn["engine"], "SELECT email FROM pacientes WHERE id=2") == "p2@ejemplo.cl"
    assert str(_val(conn["engine"], "SELECT nacimiento FROM pacientes WHERE id=2")) == "1990-01-02"
    assert audit.verify()["ok"]


def test_stale_rehearsal_is_rejected(conn):
    a = _propose(conn, Operation("enmascarar", "pacientes", Predicate("tarjeta"), ("tarjeta",)))
    remediation.rehearse(a["id"])
    with conn["engine"].begin() as c:
        c.execute(sa.text("INSERT INTO pacientes (id, email, tarjeta) VALUES (99, 'n@ejemplo.cl', '5555555555554444')"))
    with pytest.raises(remediation.RemediationError, match="vuelve a ensayar"):
        remediation.apply(a["id"], "Ana")
    assert remediation.get(a["id"])["estado"] == "propuesta"
    assert _val(conn["engine"], "SELECT COUNT(*) FROM pacientes WHERE tarjeta LIKE '****%'") == 0


def test_revert_does_not_overwrite_later_changes(conn):
    a = _propose(conn, Operation("enmascarar", "pacientes", Predicate("tarjeta"), ("tarjeta",)))
    remediation.rehearse(a["id"])
    remediation.apply(a["id"], "Ana")
    with conn["engine"].begin() as c:  # alguien edita una fila después
        c.execute(sa.text("UPDATE pacientes SET tarjeta='nueva' WHERE id=3"))
    r = remediation.revert(a["id"])
    assert r["estado"] == "revertida con conflictos" and r["filas_restauradas"] == 4 and len(r["conflictos"]) == 1
    assert _val(conn["engine"], "SELECT tarjeta FROM pacientes WHERE id=3") == "nueva"
    assert _val(conn["engine"], "SELECT tarjeta FROM pacientes WHERE id=1") == "4111111111111111"


def test_move_creates_restricted_table_and_revert_drops_it(conn):
    target = f"notas_restringidas_{uuid.uuid4().hex[:6]}"
    a = _propose(conn, Operation("mover", "pacientes", Predicate("notas"), ("notas",), target_table=target))
    assert remediation.rehearse(a["id"])["ensayo"]["filas"] == 3
    assert not sa.inspect(conn["engine"]).has_table(target)  # el ensayo no dejó la tabla
    remediation.apply(a["id"], "Ana")
    assert _val(conn["engine"], f"SELECT COUNT(*) FROM {target}") == 3
    assert _val(conn["engine"], "SELECT COUNT(*) FROM pacientes WHERE notas IS NOT NULL") == 0
    remediation.revert(a["id"])
    assert _val(conn["engine"], "SELECT COUNT(*) FROM pacientes WHERE notas IS NOT NULL") == 3
    assert not sa.inspect(conn["engine"]).has_table(target)


def test_delete_and_restore_rows(conn):
    a = _propose(conn, Operation("suprimir", "pacientes", Predicate("email", "p4@ejemplo.cl")))
    remediation.rehearse(a["id"])
    remediation.apply(a["id"], "Ana")
    assert _val(conn["engine"], "SELECT COUNT(*) FROM pacientes WHERE id=4") == 0
    remediation.revert(a["id"])
    assert _val(conn["engine"], "SELECT telefono FROM pacientes WHERE id=4") == "+56911110004"


@pytest.mark.skipif(not PG, reason="requiere Postgres (ARGUS_TEST_PG_URL)")
def test_rehearsal_catches_foreign_key_violation(conn):
    if conn["type"] != "postgres":
        pytest.skip("solo Postgres declara la clave foránea en este esquema")
    a = _propose(conn, Operation("suprimir", "pacientes", Predicate("email", "p1@ejemplo.cl")))
    r = remediation.rehearse(a["id"])
    assert r["estado"] == "ensayo fallido"
    assert _val(conn["engine"], "SELECT COUNT(*) FROM pacientes WHERE id=1") == 1


def test_tables_without_primary_key_are_refused(conn):
    a = _propose(conn, Operation("suprimir", "sin_pk", Predicate("email", "x@ejemplo.cl")))
    assert remediation.rehearse(a["id"])["estado"] == "ensayo fallido"


def test_write_credential_is_required(tmp_path, monkeypatch):
    if not PG:
        pytest.skip("requiere Postgres")
    c = service.add("sin escritura", "postgres", PG)
    a = remediation.propose(c, Operation("anular", "pacientes", Predicate("id", "1"), ("email",)), "x", "test")
    with pytest.raises(remediation.RemediationError, match="credencial de escritura"):
        remediation.rehearse(a["id"])


def test_vault_purges_expired(conn, monkeypatch):
    vault.put("a1", [{"id": 1}], [{"id": 1}])
    db.execute("UPDATE emp_undo SET expires_at='2000-01-01T00:00:00+00:00' WHERE action_id='a1'")
    assert remediation.purge_expired() == 1
    with pytest.raises(vault.VaultError):
        vault.get("a1")


def test_delete_refused_when_children_cascade(conn):
    """Suprimir no se ensaya si otra tabla borraría o anularía filas en cascada."""
    eng = conn["engine"]
    md = sa.MetaData()
    md.reflect(eng, only=["pacientes"])
    recetas = sa.Table("recetas", md, sa.Column("id", sa.Integer, primary_key=True),
             sa.Column("paciente_id", sa.Integer, sa.ForeignKey("pacientes.id", ondelete="CASCADE")))
    recetas.drop(eng, checkfirst=True)
    recetas.create(eng)
    try:
        a = _propose(conn, Operation("suprimir", "pacientes", Predicate("email", "p3@ejemplo.cl")))
        r = remediation.rehearse(a["id"])
        assert r["estado"] == "ensayo fallido" and "CASCADE" in r["ensayo"]["error"]
    finally:
        recetas.drop(eng)
