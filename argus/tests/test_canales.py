"""Bot (ADR 0015): flujo por botones, revisión sin guardar texto y webhook de WhatsApp firmado."""
import hashlib
import hmac
import json

import pytest
from fastapi.testclient import TestClient

from argus.api.main import app
from argus.canales import chat, whatsapp
from argus.core import config, db


@pytest.fixture
def client():
    chat.reset()
    whatsapp._seen.clear()
    return TestClient(app)


def _ids(res):
    return [b["id"] for m in res["mensajes"] for b in m.get("botones", [])]


def test_menu_example_steps_correct_and_documents(client):
    first = client.post("/chat", json={}).json()
    sid = first["sesion"]
    assert {"ejemplos", "subir", "revisar"} <= set(_ids(first))
    assert "ej:kine" in _ids(client.post("/chat", json={"sesion": sid, "boton": "ejemplos"}).json())
    res = client.post("/chat", json={"sesion": sid, "boton": "ej:kine"}).json()
    assert res["sesion"] == sid and "corregir" in _ids(res)
    pasos = client.post("/chat", json={"sesion": sid, "texto": "¿cómo lo arreglo?"}).json()
    assert pasos["mensajes"][0]["texto"].startswith("Pasos")
    fixed = client.post("/chat", json={"sesion": sid, "boton": "corregir"}).json()
    files = [m["archivo"] for m in fixed["mensajes"] if m.get("archivo")]
    assert any(f["nombre"].endswith("_corregido.csv") for f in files)
    assert client.get(files[0]["url"]).status_code == 200
    docs = client.post("/chat", json={"sesion": sid, "boton": "documentos"}).json()
    assert any(m.get("archivo") for m in docs["mensajes"])


def test_actions_need_a_file_first(client):
    res = client.post("/chat", json={"boton": "corregir"}).json()
    assert "Primero necesito un archivo" in res["mensajes"][0]["texto"]


def test_attachment_and_bad_format(client):
    from argus.empresas import ejemplos

    p = ejemplos.build("ficha")
    res = client.post("/chat/adjunto", files={"archivo": (p.name, p.read_bytes())}).json()
    assert "corregir" in _ids(res)
    bad = client.post("/chat/adjunto", files={"archivo": ("x.exe", b"MZ")}).json()
    assert "No pude abrir" in bad["mensajes"][0]["texto"]


def test_review_mode_analyzes_and_never_stores_the_text(client):
    sid = client.post("/chat", json={"boton": "revisar"}).json()["sesion"]
    secret = "Hola, soy enfermera en Tortel, tengo 34 años y me diagnosticaron VIH"
    res = client.post("/chat", json={"sesion": sid, "texto": secret}).json()
    joined = " ".join(m["texto"] for m in res["mensajes"])
    assert "calzan" in joined and "Te sugiero" in joined  # se analizó (no volvió al menú por el «Hola»)
    assert secret not in json.dumps(vars(chat._sessions[sid]))
    rows = db.conn().execute("SELECT detail FROM audit").fetchall()
    assert all("Tortel" not in r["detail"] and "VIH" not in r["detail"] for r in rows)


def test_whatsapp_verification_token(client, monkeypatch):
    monkeypatch.setattr(config, "WHATSAPP_VERIFY_TOKEN", "tok")
    q = {"hub.mode": "subscribe", "hub.verify_token": "tok", "hub.challenge": "123"}
    assert client.get("/whatsapp/webhook", params=q).text == "123"
    assert client.get("/whatsapp/webhook", params={**q, "hub.verify_token": "otro"}).status_code == 403
    monkeypatch.setattr(config, "WHATSAPP_VERIFY_TOKEN", "")
    assert client.get("/whatsapp/webhook", params={**q, "hub.verify_token": ""}).status_code == 403


def _payload(mid, **msg):
    return {"entry": [{"changes": [{"value": {"messages": [{"id": mid, "from": "56900000001", **msg}]}}]}]}


def test_whatsapp_signature_is_required_when_secret_is_set(client, monkeypatch):
    monkeypatch.setattr(config, "WHATSAPP_APP_SECRET", "s3")
    body = json.dumps(_payload("wamid.1", type="text", text={"body": "hola"})).encode()
    assert client.post("/whatsapp/webhook", content=body).status_code == 403
    bad = {"x-hub-signature-256": "sha256=" + "0" * 64}
    assert client.post("/whatsapp/webhook", content=body, headers=bad).status_code == 403
    sig = "sha256=" + hmac.new(b"s3", body, hashlib.sha256).hexdigest()
    r = client.post("/whatsapp/webhook", content=body, headers={"x-hub-signature-256": sig})
    assert r.status_code == 200 and r.json()["firma"] == "verificada"
    assert r.json()["respuestas"][0]["envio"] == "simulado"


def test_whatsapp_without_secret_only_in_demo(client, monkeypatch):
    monkeypatch.setattr(config, "WHATSAPP_APP_SECRET", "")
    body = _payload("wamid.2", type="text", text={"body": "hola"})
    assert client.post("/whatsapp/webhook", json=body).json()["firma"] == "sin_secreto_demo"
    monkeypatch.setattr(config, "DEMO_MODE", False)
    assert client.post("/whatsapp/webhook", json=_payload("wamid.3", type="text", text={"body": "x"})).status_code == 403


def test_whatsapp_buttons_retries_and_phone_not_stored(client):
    r1 = client.post("/whatsapp/webhook", json=_payload("wamid.4", type="interactive",
                                                        interactive={"type": "button_reply",
                                                                     "button_reply": {"id": "ejemplos"}})).json()
    sid = r1["respuestas"][0]["sesion"]
    assert "56900000001" not in sid and "ej:tienda" in _ids(r1["respuestas"][0])
    again = client.post("/whatsapp/webhook", json=_payload("wamid.4", type="text", text={"body": "hola"})).json()
    assert again["respuestas"] == []  # Meta reintenta: no se responde dos veces


def test_whatsapp_formatting_respects_limits():
    menu = whatsapp.to_whatsapp("569", chat.greeting()[0])
    assert menu["interactive"]["type"] == "button"
    assert all(len(b["reply"]["title"]) <= 20 for b in menu["interactive"]["action"]["buttons"])
    lista = whatsapp.to_whatsapp("569", chat._examples()[0])
    rows = lista["interactive"]["action"]["sections"][0]["rows"]
    assert lista["interactive"]["type"] == "list" and all(len(r["title"]) <= 24 for r in rows)
    doc = whatsapp.to_whatsapp("569", chat.msg("x", archivo={"nombre": "a.csv", "url": "/empresas/descargas/t/a.csv"}))
    assert doc["document"]["link"].startswith(config.PUBLIC_URL)
