"""Cliente LLM único para todos los agentes.

Soporta Anthropic (por defecto) y OpenAI con LLM_PROVIDER. Cada agente pide
una salida JSON con esquema fijo; si no hay clave, devuelve None y el agente
usa su heurística local, así la demo nunca se cae.
"""
from __future__ import annotations

import json
import logging
import os
from typing import Any

from . import config

log = logging.getLogger("cookies.llm")


class LLMError(RuntimeError):
    pass


def available() -> bool:
    if config.LLM_PROVIDER == "openai":
        return bool(os.getenv("OPENAI_API_KEY"))
    return bool(os.getenv("ANTHROPIC_API_KEY"))


def describe() -> str:
    if config.LLM_PROVIDER == "openai":
        return f"openai:{config.OPENAI_MODEL or '(sin OPENAI_MODEL)'}"
    return f"anthropic:{config.ANTHROPIC_MODEL}"


_anthropic_client = None


def _anthropic():
    global _anthropic_client
    if _anthropic_client is None:
        import anthropic  # la clave se lee sola desde ANTHROPIC_API_KEY

        _anthropic_client = anthropic.Anthropic(max_retries=2, timeout=120)
    return _anthropic_client


def _anthropic_json(system: str, user: str, schema: dict[str, Any], max_tokens: int) -> dict:
    import anthropic

    client = _anthropic()
    kwargs: dict[str, Any] = dict(
        model=config.ANTHROPIC_MODEL,
        max_tokens=max_tokens,
        system=system,
        messages=[{"role": "user", "content": user}],
        output_config={
            "effort": config.LLM_EFFORT,
            "format": {"type": "json_schema", "schema": schema},
        },
    )
    try:
        if config.LLM_FALLBACKS:
            # Si el modelo rechaza la solicitud, la API la reintenta con otro modelo.
            resp = client.beta.messages.create(
                betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs
            )
        else:
            resp = client.messages.create(**kwargs)
    except anthropic.BadRequestError as exc:
        if not config.LLM_FALLBACKS:
            raise LLMError(f"Solicitud rechazada por la API: {exc}") from exc
        log.warning("Reintentando sin fallbacks: %s", exc)
        resp = client.messages.create(**kwargs)
    except anthropic.AuthenticationError as exc:
        raise LLMError("ANTHROPIC_API_KEY inválida o revocada") from exc
    except anthropic.RateLimitError as exc:
        raise LLMError("Límite de uso alcanzado; espera un momento") from exc
    except anthropic.APIConnectionError as exc:
        raise LLMError("Sin conexión con la API de Anthropic") from exc

    if resp.stop_reason == "refusal":
        raise LLMError("El modelo rechazó la solicitud")
    text = next((b.text for b in resp.content if b.type == "text"), "")
    return json.loads(text)


def _openai_json(system: str, user: str, schema: dict[str, Any], max_tokens: int) -> dict:
    try:
        from openai import OpenAI
    except ImportError as exc:  # pragma: no cover
        raise LLMError("Instala el SDK: pip install openai") from exc
    if not config.OPENAI_MODEL:
        raise LLMError("Define OPENAI_MODEL en .env")
    client = OpenAI()
    resp = client.chat.completions.create(
        model=config.OPENAI_MODEL,
        max_completion_tokens=max_tokens,
        response_format={
            "type": "json_schema",
            "json_schema": {"name": "salida", "schema": schema, "strict": True},
        },
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
    )
    return json.loads(resp.choices[0].message.content or "{}")


def ask_json(system: str, user: str, schema: dict[str, Any], max_tokens: int = 8000) -> dict | None:
    """Pide al LLM una respuesta JSON que cumple `schema`. None si no hay LLM."""
    if not available():
        return None
    if config.LLM_PROVIDER == "openai":
        return _openai_json(system, user, schema, max_tokens)
    return _anthropic_json(system, user, schema, max_tokens)
