"""Pruebas del flujo completo en modo demo (sin red ni clave)."""
import time

import pytest
from fastapi.testclient import TestClient

from cookies.core import audit, db
from cookies.personas.identity import carnet, scope as scopemod


@pytest.fixture
def client(monkeypatch):
    # Sin red: las herramientas que consultan internet sin clave van a modo demo
    from cookies.personas.tools import apis
    monkeypatch.setattr(apis.Gravatar, "available", lambda self: (False, "prueba sin red"))
    monkeypatch.setattr(apis.GitHub, "available", lambda self: (False, "prueba sin red"))
    from cookies.api.main import app
    with TestClient(app) as c:
        yield c


def _verified_email(client):
    r = client.post("/identity/seeds", json={"kind": "email", "value": "Yo@Ejemplo.cl"})
    assert r.status_code == 200, r.text
    s = r.json()
    assert s["value"] == "yo@ejemplo.cl" and "demo_code" in s
    bad = client.post("/identity/verify", json={"seed_id": s["id"], "code": "000000" if s["demo_code"] != "000000" else "111111"})
    assert bad.status_code == 400
    ok = client.post("/identity/verify", json={"seed_id": s["id"], "code": s["demo_code"]})
    assert ok.status_code == 200
    return ok.json()["scope_token"]


def test_no_scope_without_verified_seed(client):
    client.post("/identity/seeds", json={"kind": "email", "value": "otra@ejemplo.cl"})
    assert client.post("/identity/scope").status_code == 400


def test_scope_rejects_tampering(client):
    token = _verified_email(client)
    body, sig = token.split(".")
    assert client.post("/scans", json={"scope_token": body + "." + sig[:-2] + "xx"}).status_code == 400


def test_scope_blocks_unverified_value():
    sc = scopemod.Scope(seeds=[{"kind": "email", "value": "yo@ejemplo.cl", "id": "a"}], exp=int(time.time()) + 60)
    sc.require("email", "yo@ejemplo.cl", "t")
    with pytest.raises(scopemod.ScopeError):
        sc.require("email", "tercero@ejemplo.cl", "t")


def test_full_scan_demo(client):
    token = _verified_email(client)
    scan = client.post("/scans", json={"scope_token": token}).json()
    with client.stream("GET", scan["stream"]) as r:
        events = [l for l in r.iter_lines() if l.startswith("event:")]
    assert "event: fin" in events, events
    s = client.get(f"/scans/{scan['scan_id']}").json()
    assert s["status"] == "listo" and s["findings"]
    assert all(f["seed_kind"] == "email" for f in s["findings"])
    risk = client.get(f"/scans/{scan['scan_id']}/risk").json()
    assert 0 <= risk["score"] <= 100
    g = client.get(f"/scans/{scan['scan_id']}/graph").json()
    assert any(n["id"] == "yo" for n in g["nodes"])
    # eliminación
    f = next(f for f in s["findings"] if f["category"] == "cuenta")
    td = client.post(f"/findings/{f['id']}/takedown", json={"to": "privacidad@sitio.cl", "send": True}).json()
    assert "Ley N° 19.628" in td["cuerpo"] and td["estado"].startswith("enviada")
    assert client.get("/takedowns").json()


def test_breach_never_shows_passwords(client):
    token = _verified_email(client)
    scan = client.post("/scans", json={"scope_token": token}).json()
    with client.stream("GET", scan["stream"]) as r:
        list(r.iter_lines())
    s = client.get(f"/scans/{scan['scan_id']}").json()
    breach = [f for f in s["findings"] if f["category"] == "filtracion"]
    assert breach
    td = client.get(f"/findings/{breach[0]['id']}/takedown").json()
    assert td["clase"] == "filtracion" and not td["cuerpo"]


def test_audit_chain_detects_tampering(client):
    _verified_email(client)
    assert client.get("/audit").json()["verificacion"]["ok"]
    db.execute("UPDATE audit SET detail='{}' WHERE seq=2")
    v = audit.verify()
    assert not v["ok"] and v["broken_at"] == 2


def test_carnet_qr_and_rut():
    assert carnet.rut_dv(12345678) == "5"
    doc = carnet.parse_qr("https://portal.sidiv.registrocivil.cl/docstatus?RUN=12345678-5&type=CEDULA&serial=100200300&mrz=x")
    assert doc["run"] == "12345678-5"
    with pytest.raises(ValueError):
        carnet.parse_qr("https://portal.sidiv.registrocivil.cl/docstatus?RUN=12345678-9&serial=1")
    assert not carnet.match_face(None, None, 0)["ok"]


def test_name_requires_strong_identity(client):
    r = client.post("/identity/seeds", json={"kind": "name", "value": "Nombre Apellido", "method": "otp_email"})
    assert r.status_code == 400
