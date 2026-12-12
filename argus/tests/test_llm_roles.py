"""Ruteo de roles: lo sensible solo va al modelo local (ADR 0012)."""
import json

import httpx
import pytest

from argus.core import config, llm

SCHEMA = {"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"],
          "additionalProperties": False}


@pytest.fixture
def local_server(monkeypatch):
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.content:
            calls.append(json.loads(request.content))
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": "modelo-local"}]})
        return httpx.Response(200, json={"choices": [{"message": {"content": '```json\n{"ok": true}\n```'}}]})

    monkeypatch.setattr(llm, "_transport", httpx.MockTransport(handler))
    return calls


def test_sensitive_roles_never_use_the_cloud(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-prueba")
    monkeypatch.setattr(config, "LLM_PROVIDER", "anthropic")
    assert llm.route("resolucion") == "anthropic"
    for role in ("descubrimiento", "derechos", "inferencia"):
        assert llm.route(role) is None  # sin modelo local: reglas, nunca la nube
        assert llm.ask_json("s", "u", SCHEMA, role=role) is None


def test_sensitive_roles_use_local_model(monkeypatch, local_server):
    monkeypatch.setattr(config, "LOCAL_LLM_MODEL", "modelo-local")
    assert llm.route("inferencia") == "local"
    assert llm.ask_json("s", "u", SCHEMA, role="inferencia") == {"ok": True}
    assert local_server[-1]["model"] == "modelo-local"
    assert local_server[-1]["response_format"]["type"] == "json_schema"


def test_solo_local_sends_every_role_to_the_local_model(monkeypatch, local_server):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-prueba")
    monkeypatch.setattr(config, "LOCAL_LLM_MODEL", "modelo-local")
    monkeypatch.setattr(config, "LLM_SOLO_LOCAL", True)
    assert {r["proveedor"] for r in llm.policy()} == {"local"}


def test_local_output_must_match_schema(monkeypatch):
    monkeypatch.setattr(config, "LOCAL_LLM_MODEL", "modelo-local")
    monkeypatch.setattr(llm, "_transport", httpx.MockTransport(
        lambda r: httpx.Response(200, json={"choices": [{"message": {"content": '{"otra": 1}'}}]})))
    with pytest.raises(llm.LLMError):
        llm.ask_json("s", "u", SCHEMA, role="inferencia")


def test_unknown_role_is_an_error():
    with pytest.raises(llm.LLMError):
        llm.route("cualquiera")


def test_ping_local(monkeypatch, local_server):
    monkeypatch.setattr(config, "LOCAL_LLM_MODEL", "modelo-local")
    assert llm.ping_local()[0]
    monkeypatch.setattr(config, "LOCAL_LLM_MODEL", "otro")
    assert not llm.ping_local()[0]
