"""Argus Empresas: descubrimiento, remediación en tres niveles y derechos."""
import sqlite3

import pytest
from fastapi.testclient import TestClient

from argus.core import attest
from argus.core.chile import luhn_ok, valid_rut
from argus.empresas import connectors, detectors


@pytest.fixture
def client(monkeypatch):
    from argus.personas.tools import apis
    monkeypatch.setattr(apis.Gravatar, "available", lambda self: (False, "prueba sin red"))
    monkeypatch.setattr(apis.GitHub, "available", lambda self: (False, "prueba sin red"))
    from argus.api.main import app
    with TestClient(app) as c:
        yield c


def test_exact_rules():
    assert valid_rut("12345678-5") and not valid_rut("12345678-9")
    assert luhn_ok("4111 1111 1111 1111") and not luhn_ok("4111 1111 1111 1112")
    hits = detectors.exact(["12345678-5", "x@y.cl", "+56 9 1234 5678", "diabético"])
    assert set(hits) == {"rut", "email", "telefono", "salud"}
    assert detectors.mask("rut 12.345.678-5 correo x@y.cl") == "rut [RUT] correo [CORREO]"


def test_connector_is_read_only(tmp_path):
    p = tmp_path / "x.db"
    con = sqlite3.connect(p)
    con.execute("CREATE TABLE t (id INTEGER, email TEXT)")
    con.execute("INSERT INTO t VALUES (1, 'a@b.cl')")
    con.commit()
    con.close()
    c = connectors.open_connector("sqlite", str(p))
    assert c.tables()[0].rows == 1
    from sqlalchemy import text
    with pytest.raises(Exception):
        with c.engine.begin() as conn:
            conn.execute(text("DELETE FROM t"))
    with pytest.raises(connectors.ConnectorError):
        c.sample("t; DROP TABLE t", "email")


def test_csv_connector(tmp_path):
    p = tmp_path / "clientes.csv"
    p.write_text("nombre,correo\nAna Soto,ana@ejemplo.cl\n", encoding="utf-8")
    c = connectors.open_connector("csv", str(p))
    assert c.tables()[0].name == "clientes" and c.find("clientes", "correo", "ANA@ejemplo.cl")


def test_demo_discovery_and_remediation(client):
    c = client.post("/empresas/connections/demo").json()
    r = client.post(f"/empresas/connections/{c['id']}/discover").json()
    cols = {(t["tabla"], col["columna"]): col["categorias"] for t in r["datamap"]["tablas"] for col in t["columnas"]}
    assert cols[("atenciones", "observaciones")]["salud"]["sensible"]
    assert "tarjeta" in cols[("pagos", "tarjeta")] and "rut" in cols[("pacientes", "rut")]
    assert r["evaluacion"]["puntaje"] < 75

    acts = client.get(f"/empresas/connections/{c['id']}/actions").json()
    card = next(a for a in acts if a["columna"] == "pagos.tarjeta")
    assert client.post(f"/empresas/actions/{card['id']}/apply", json={"aprobado_por": "Ana"}).status_code == 400
    r = client.post(f"/empresas/actions/{card['id']}/rehearse").json()
    assert r["estado"] == "ensayada" and r["ensayo"]["filas"] > 0 and r["sql"]
    from argus.empresas import service
    db_path = service.get(c["id"])["target"]
    before = sqlite3.connect(db_path).execute("SELECT tarjeta FROM pagos ORDER BY id LIMIT 1").fetchone()[0]
    assert not before.startswith("****")  # el ensayo no cambió la base
    assert client.post(f"/empresas/actions/{card['id']}/apply", json={"aprobado_por": " "}).status_code == 400
    done = client.post(f"/empresas/actions/{card['id']}/apply", json={"aprobado_por": "Ana (encargada)"}).json()
    assert done["estado"] == "aplicada"
    assert sqlite3.connect(db_path).execute("SELECT tarjeta FROM pagos ORDER BY id LIMIT 1").fetchone()[0].startswith("****")
    back = client.post(f"/empresas/actions/{card['id']}/revert").json()
    assert back["estado"] == "revertida"
    assert sqlite3.connect(db_path).execute("SELECT tarjeta FROM pagos ORDER BY id LIMIT 1").fetchone()[0] == before


def test_rights_requires_valid_signature(client):
    payload = {"tipo": "supresion", "titular": {"email": "x@ejemplo.cl"}}
    r = client.post("/empresas/rights", json={"payload": payload, "signature": "falsa"}).json()
    assert not r["identidad_verificada"]
    c = client.post("/empresas/connections/demo").json()
    client.post(f"/empresas/connections/{c['id']}/discover")
    assert client.post(f"/empresas/rights/{r['id']}/resolve", json={"connection_id": c["id"]}).status_code == 400
    ok = client.post("/empresas/rights", json={"payload": payload, "signature": attest.sign(payload)}).json()
    assert ok["identidad_verificada"]
    tampered = {**payload, "titular": {"email": "otra@ejemplo.cl"}}
    assert not attest.verify(tampered, attest.sign(payload))


def test_personas_request_reaches_empresa(client):
    """Una solicitud de Argus Personas llega firmada a la PYME y su agente la resuelve."""
    s = client.post("/identity/seeds", json={"kind": "email", "value": "valentina.rojas@ejemplo.cl"}).json()
    token = client.post("/identity/verify", json={"seed_id": s["id"], "code": s["demo_code"]}).json()["scope_token"]
    conn = client.post("/empresas/connections/demo").json()  # la clínica tiene al titular como paciente
    client.post(f"/empresas/connections/{conn['id']}/discover")
    scan = client.post("/scans", json={"scope_token": token}).json()
    with client.stream("GET", scan["stream"]) as r:
        list(r.iter_lines())
    f = next(x for x in client.get(f"/scans/{scan['scan_id']}").json()["findings"] if x["category"] == "cuenta")
    td = client.post(f"/findings/{f['id']}/takedown", json={"empresa": True}).json()
    assert td["estado"] == "entregada a Argus Empresas"
    req = next(x for x in client.get("/empresas/rights").json() if x["id"] == td["solicitud_empresa"])
    assert req["identidad_verificada"] and req["titular"]["email"] == "valentina.rojas@ejemplo.cl"
    res = client.post(f"/empresas/rights/{req['id']}/resolve", json={"connection_id": conn["id"]}).json()
    m = next(x for x in res["coincidencias"] if x["tabla"] == "pacientes")
    assert m["filas"] == 1 and m["sensible"]  # ficha con salud: se anonimiza, no se borra
    acts = {a["id"]: a for a in client.get(f"/empresas/connections/{conn['id']}/actions").json()}
    a = acts[res["acciones"][0]]
    assert a["operacion"]["kind"] == "anular" and "email" in a["operacion"]["columns"]
    r = client.post(f"/empresas/actions/{a['id']}/rehearse").json()
    assert r["ensayo"]["filas"] == 1 and "UPDATE pacientes" in r["sql"][0]
    assert res["respuesta"]["cuerpo"]
