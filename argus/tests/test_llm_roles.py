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


def test_sensitive_roles_go_to_anthropic_only_with_declared_zdr(monkeypatch):
    """ADR 0014: sin modelo local, un rol sensible va a la nube solo con ZDR declarada y clave."""
    monkeypatch.setattr(config, "LLM_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-prueba")
    monkeypatch.setattr(config, "OPENAI_MODEL", "otro")
    monkeypatch.setattr(config, "ANTHROPIC_ZDR", True)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert llm.route("inferencia") is None  # ZDR declarada pero sin clave: reglas
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-prueba")
    assert llm.route("inferencia") == "anthropic"  # nunca a openai, aunque sea el proveedor general
    assert llm.route("resolucion") == "openai"
    assert {p["rol"]: p["zdr"] for p in llm.policy()}["inferencia"] is True
    monkeypatch.setattr(config, "ANTHROPIC_ZDR", False)
    assert llm.route("inferencia") is None


def test_local_model_wins_over_zdr_and_solo_local_wins_over_everything(monkeypatch, local_server):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-prueba")
    monkeypatch.setattr(config, "ANTHROPIC_ZDR", True)
    monkeypatch.setattr(config, "LOCAL_LLM_MODEL", "modelo-local")
    assert llm.route("derechos") == "local"
    monkeypatch.setattr(config, "LOCAL_LLM_MODEL", "")
    monkeypatch.setattr(config, "LLM_SOLO_LOCAL", True)
    assert llm.route("derechos") is None and llm.route("resolucion") is None


def test_each_role_gets_its_model_and_effort(monkeypatch):
    """Opus para lo que decide, Sonnet para lo rutinario; ambos con esfuerzo medio; cambiable por rol."""
    monkeypatch.setattr(config, "ANTHROPIC_MODEL", "claude-opus-5-5")
    monkeypatch.setattr(config, "ANTHROPIC_MODEL_RAPIDO", "claude-sonnet-5-5")
    monkeypatch.setattr(config, "LLM_EFFORT", "medium")
    assert llm.anthropic_model("resolucion") == "claude-opus-5-5"
    assert llm.anthropic_model("eliminacion") == "claude-sonnet-5-5"
    assert llm.effort("analista") == "medium"
    monkeypatch.setenv("ARGUS_MODELO_ANALISTA", "claude-sonnet-5-5")
    monkeypatch.setenv("ARGUS_ESFUERZO_RESOLUCION", "high")
    assert llm.anthropic_model("analista") == "claude-sonnet-5-5" and llm.effort("resolucion") == "high"
    sent = []

    class Fake:
        class beta:
            class messages:
                @staticmethod
                def create(**kw):
                    sent.append(kw)
                    raise llm.LLMError("corte")

    monkeypatch.setattr(llm, "_anthropic_client", Fake)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-prueba")
    monkeypatch.setattr(config, "LLM_FALLBACKS", True)
    with pytest.raises(llm.LLMError):
        llm.ask_json("s", "u", SCHEMA, role="eliminacion")
    assert sent[0]["model"] == "claude-sonnet-5-5" and sent[0]["output_config"]["effort"] == "medium"
