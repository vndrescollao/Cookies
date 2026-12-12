"""Antes de enviar: atributos deducibles, k y reescritura mínima (ADR 0013)."""
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from argus.core import audit, config, llm
from argus.personas import preenvio

JURADO = ("Soy enfermera en Talcahuano, tengo 34 años y hace poco me diagnosticaron VIH. "
          "¿Puedo seguir haciendo turnos de noche?")


def test_detects_context_attributes_without_name_or_rut():
    r = preenvio.analyze(JURADO)
    kinds = {a["tipo"]: a["valor"] for a in r["atributos"]}
    assert kinds["comuna"] == "Talcahuano" and kinds["ocupacion"] == "enfermera"
    assert kinds["edad"] == "34" and kinds["salud"] == "vih" and kinds["sexo"] == "mujer"
    assert r["nivel"] == "critico" and r["k"] < 1
    assert any("sensible" in w for w in r["advertencias"])


def test_minimal_rewrite_reaches_target_and_keeps_the_question():
    r = preenvio.analyze(JURADO)
    w = r["reescritura"]
    assert w["alcanza"] and w["k"] >= r["k_objetivo"]
    assert "Talcahuano" not in w["texto"] and "34" not in w["texto"]
    assert "VIH" in w["texto"]  # la salud es el motivo de la consulta: se generaliza al final
    assert w["texto"].endswith("¿Puedo seguir haciendo turnos de noche?")


def test_rewrite_is_minimal_cost():
    from argus.personas.preenvio import analysis, detectors
    attrs = detectors.detect(JURADO)
    choice, ok = analysis.minimal(attrs, 50)
    best = analysis._cost(attrs, choice)
    import itertools
    for c in itertools.product(*[range(len(a.ladder)) for a in attrs]):
        if analysis.k_of(attrs, c) >= 50:
            assert analysis._cost(attrs, c) >= best


def test_harmless_text_needs_no_rewrite():
    r = preenvio.analyze("¿Cómo hago una tabla dinámica en una planilla?")
    assert r["atributos"] == [] and r["nivel"] == "bajo" and r["reescritura"] is None


def test_place_names_need_context_to_count():
    r = preenvio.analyze("Mi amiga Concepción me recomendó un libro")
    assert not any(a["tipo"] == "comuna" for a in r["atributos"])


def test_text_is_never_written_to_the_audit_log():
    preenvio.analyze(JURADO)
    dump = json.dumps(audit.entries(), ensure_ascii=False)
    assert "Talcahuano" not in dump and "VIH" not in dump and "enfermera" not in dump


def test_public_exposure_is_cross_referenced():
    hallazgos = [{"title": "Perfil Gravatar con foto y ciudad", "source": "gravatar.com",
                  "data": {"location": "Talcahuano"}}]
    r = preenvio.analyze(JURADO, hallazgos=hallazgos)
    comuna = next(a for a in r["atributos"] if a["tipo"] == "comuna")
    assert comuna["publico"] and any("publicado" in w for w in r["advertencias"])


def test_implicit_attributes_come_only_from_local_model(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-prueba")  # aunque haya nube, la inferencia no va ahí
    sent = []
    monkeypatch.setattr(llm, "_anthropic_json", lambda *a, **k: sent.append(a) or {})
    preenvio.analyze("Hago turnos de noche en la UCI pediátrica del hospital regional.")
    assert not sent

    monkeypatch.setattr(config, "LOCAL_LLM_MODEL", "modelo-local")
    out = {"atributos": [
        {"tipo": "ocupacion", "valor": "personal de salud", "evidencia": "turnos de noche en la UCI pediátrica",
         "generalizacion": "turnos de noche", "sensible": False},
        {"tipo": "otro", "valor": "inventado", "evidencia": "texto que no está", "generalizacion": "x",
         "sensible": False}]}
    monkeypatch.setattr(llm, "_transport", httpx.MockTransport(lambda r: httpx.Response(
        200, json={"choices": [{"message": {"content": json.dumps(out)}}]})))
    r = preenvio.analyze("Hago turnos de noche en la UCI pediátrica del hospital regional.")
    implicit = [a for a in r["atributos"] if a["fuente"] == "modelo local"]
    assert len(implicit) == 1  # la evidencia inventada se descarta
    assert r["modo"].startswith("reglas + modelo local")


@pytest.fixture
def client():
    from argus.api.main import app
    with TestClient(app) as c:
        yield c


def test_api_and_profiles(client):
    r = client.post("/preenvio/analizar", json={"texto": JURADO})
    assert r.status_code == 200 and r.json()["nivel"] == "critico"
    perfiles = client.get("/perfiles").json()["perfiles"]
    assert {p["id"] for p in perfiles} >= {"valentina_rojas", "matias_contreras", "carmen_soto"}
    assert all(p["mensajes"] for p in perfiles)
