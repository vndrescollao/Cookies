"""Fundamentos legales (ADR 0018): corpus válido y ninguna cita inventada llega a la persona."""
import json

from argus.core import leyes, llm
from argus.personas import legal
from argus.personas.agents import analyst, takedown
from argus.personas.preenvio import analyze


def test_corpus_is_consistent():
    c = leyes.corpus()
    assert len(c["articulos"]) >= 20
    for aid, a in c["articulos"].items():
        assert a["resumen"] and a["temas"] and a["fuente"].startswith("https://")
        assert len(a["extracto"]) <= 260  # extractos cortos; el texto completo está en la fuente


def test_every_id_used_in_code_exists():
    used = analyst.CITAS_REGLAS + [i for ids in legal.CITAS.values() for i in ids] + \
        [p["cita"] for p in legal.deadlines(__import__("datetime").date(2026, 12, 12)) if p.get("cita")]
    from argus.personas.preenvio import analysis
    used += analysis.CITA_IDENTIFICABLE + analysis.CITA_SENSIBLE
    assert used and all(leyes.articulo(i) for i in used), [i for i in used if not leyes.articulo(i)]


def test_invented_or_not_given_citations_are_dropped():
    given = leyes.fundamentos(["eliminacion"])
    real_not_given = next(a for a in leyes.corpus()["articulos"] if a not in {g["id"] for g in given})
    valid, dropped = leyes.revisar({"citas": [given[0]["id"], "L19628-A999", real_not_given]}, given)
    assert [c["id"] for c in valid] == [given[0]["id"]]
    assert set(dropped) == {"L19628-A999", real_not_given}


def test_takedown_prompt_carries_law_and_output_is_validated(monkeypatch):
    sent = []

    def fake(system, user, schema, **k):
        sent.append((system, json.loads(user), schema))
        return {"asunto": "a", "cuerpo": "b", "citas": ["L19628-A12", "L21719-A99"]}

    monkeypatch.setattr(llm, "available", lambda role: True)
    monkeypatch.setattr(llm, "ask_json", fake)
    f = {"id": "f1", "tool": "rutificador", "category": "mencion", "title": "t", "url": "", "source": "x.cl",
         "exposed": ["rut"]}
    d = takedown.draft(f)
    system, payload, schema = sent[0]
    assert "citas" in schema["required"] and payload["fundamentos"] and "No cites" in system
    assert [c["id"] for c in d["citas"]] == ["L19628-A12"]  # la inventada no llega


def test_pre_send_cites_identifiability_and_sensitive_data():
    r = analyze("Soy enfermera en Tortel, tengo 34 años y me diagnosticaron VIH")
    ids = {c["id"] for c in r["fundamentos"]}
    assert {"L19628-2027-A2F", "L19628-A2", "L19628-2027-A16BIS"} <= ids
    assert analyze("Hola, ¿a qué hora abren mañana?")["fundamentos"] == []


def test_api_lists_corpus():
    from fastapi.testclient import TestClient

    from argus.api.main import app

    body = TestClient(app).get("/leyes", params={"tema": "salud"}).json()
    assert body["articulos"] and all("url" in a for a in body["articulos"])
