"""Cliente LLM único para todos los agentes, con ruteo por rol (ADR 0012).

Interfaz:

    ask_json(system, user, schema, role=...) -> dict | None
    available(role) -> bool
    describe(role) -> str
    policy() -> list[dict]

Cada agente declara su ROL. El rol decide a qué proveedor puede ir:

  * roles «sensibles» (datos de terceros o categorías especiales: descubrimiento
    en la base de una PYME, derechos, inferencia antes de enviar) van al modelo
    local o, si no hay, a Anthropic SOLO cuando la organización declaró retención
    cero (ARGUS_ANTHROPIC_ZDR=true, ADR 0014). Si no hay ninguno, devuelven None y
    el agente usa sus reglas: un dato sensible nunca cae a la nube por descuido;
  * el resto va a LLM_PROVIDER (anthropic por defecto; openai o local también).
  * ARGUS_LLM_SOLO_LOCAL=true manda TODOS los roles al modelo local.

Proveedores: Anthropic (SDK oficial), OpenAI y cualquier servidor compatible con
OpenAI en el propio equipo (LM Studio, Ollama, llama.cpp) por HTTP.
"""
from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass
from typing import Any

import httpx

from . import config

log = logging.getLogger("argus.llm")

# Un modelo local en un MacBook puede tardar; medido con un 9B cuantizado en LM Studio
# (2026-12-12, estimación): 20-90 s para salidas de ~1.000 tokens.
TIMEOUT_LOCAL_S = 180
TIMEOUT_CLOUD_S = 120


class LLMError(RuntimeError):
    pass


@dataclass(frozen=True)
class Role:
    name: str
    sensitive: bool
    why: str
    tier: str = "fuerte"  # «fuerte» (Opus) o «rapido» (Sonnet); se puede cambiar por rol en .env


ROLES: dict[str, Role] = {r.name: r for r in (
    Role("resolucion", False, "Datos del propio Titular, a su pedido"),  # decide si dos rastros son la misma persona
    Role("analista", False, "Resumen del riesgo del propio Titular"),
    Role("eliminacion", False, "Redacción de la solicitud del propio Titular", "rapido"),  # carta con plantilla
    Role("descubrimiento", True, "Muestras de la base de la PYME: datos de terceros", "rapido"),  # clasificar columnas
    Role("derechos", True, "Solicitud de un tercero dirigida a la PYME"),
    Role("inferencia", True, "Mensaje que el Titular aún no envía; puede tener salud u origen"),
    Role("prueba", False, "Verificación de la configuración", "rapido"),
)}

CLOUD = {"anthropic", "openai"}


def _role(role: str) -> Role:
    try:
        return ROLES[role]
    except KeyError as exc:
        raise LLMError(f"Rol de LLM desconocido: {role}") from exc


def _configured(provider: str) -> bool:
    if provider == "anthropic":
        return bool(os.getenv("ANTHROPIC_API_KEY"))
    if provider == "openai":
        return bool(os.getenv("OPENAI_API_KEY")) and bool(config.OPENAI_MODEL)
    if provider == "local":
        return bool(config.LOCAL_LLM_MODEL)
    return False


def route(role: str) -> str | None:
    """Proveedor que atiende un rol, o None si ninguno puede (el agente usa sus reglas)."""
    r = _role(role)
    if config.LLM_SOLO_LOCAL:
        return "local" if _configured("local") else None
    if r.sensitive:
        if _configured("local"):
            return "local"
        return "anthropic" if zdr() else None
    provider = config.LLM_PROVIDER
    return provider if _configured(provider) else None


def zdr() -> bool:
    """¿Puede un rol sensible ir a la nube? Solo a Anthropic, con ZDR declarada y clave puesta (ADR 0014)."""
    return config.ANTHROPIC_ZDR and _configured("anthropic")


def available(role: str) -> bool:
    return route(role) is not None


def _model(provider: str, role: str | None = None) -> str:
    if provider == "anthropic":
        return anthropic_model(role)
    return {"openai": config.OPENAI_MODEL, "local": config.LOCAL_LLM_MODEL}.get(provider, "")


def anthropic_model(role: str | None = None) -> str:
    """Modelo de Anthropic para un rol: ARGUS_MODELO_<ROL>, si no el de su nivel (fuerte o rápido)."""
    if role is None:
        return config.ANTHROPIC_MODEL
    r = _role(role)
    override = config.env(f"ARGUS_MODELO_{r.name.upper()}")
    return override or (config.ANTHROPIC_MODEL_RAPIDO if r.tier == "rapido" else config.ANTHROPIC_MODEL)


def effort(role: str | None = None) -> str:
    """Esfuerzo para un rol: ARGUS_ESFUERZO_<ROL>, si no LLM_EFFORT (medio)."""
    return (config.env(f"ARGUS_ESFUERZO_{role.upper()}") if role else "") or config.LLM_EFFORT


def describe(role: str | None = None) -> str:
    if role is None:
        return f"{config.LLM_PROVIDER}:{_model(config.LLM_PROVIDER) or '(sin modelo)'}"
    p = route(role)
    return f"{p}:{_model(p, role)}" if p else "sin modelo (reglas)"


def policy() -> list[dict]:
    """Qué proveedor atiende cada rol, para el panel y la bitácora."""
    return [{"rol": r.name, "sensible": r.sensitive, "motivo": r.why, "proveedor": route(r.name),
             "modelo": _model(route(r.name), r.name) if route(r.name) else None,
             "esfuerzo": effort(r.name) if route(r.name) == "anthropic" else None,
             "local_obligatorio": config.LLM_SOLO_LOCAL or (r.sensitive and not config.ANTHROPIC_ZDR),
             "zdr": r.sensitive and route(r.name) == "anthropic"} for r in ROLES.values()]


# ── Validación mínima de la salida (los modelos locales a veces se desvían) ──
def conforms(schema: dict, value: Any) -> bool:
    t = schema.get("type")
    if "enum" in schema and value not in schema["enum"]:
        return False
    if t == "object":
        if not isinstance(value, dict):
            return False
        props = schema.get("properties", {})
        if any(k not in value for k in schema.get("required", [])):
            return False
        return all(conforms(props[k], v) for k, v in value.items() if k in props)
    if t == "array":
        return isinstance(value, list) and all(conforms(schema.get("items", {}), v) for v in value)
    if t == "string":
        return isinstance(value, str)
    if t == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if t == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if t == "boolean":
        return isinstance(value, bool)
    return True


def _parse(text: str, schema: dict) -> dict:
    text = (text or "").strip()
    fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    if fenced:
        text = fenced.group(1)
    try:
        out = json.loads(text)
    except json.JSONDecodeError as exc:
        raise LLMError("El modelo no devolvió JSON válido") from exc
    if not conforms(schema, out):
        raise LLMError("La salida del modelo no cumple el esquema")
    return out


# ── Adaptador Anthropic ────────────────────────────────────────────
_anthropic_client = None


def _anthropic():
    global _anthropic_client
    if _anthropic_client is None:
        import anthropic  # la clave se lee sola desde ANTHROPIC_API_KEY

        _anthropic_client = anthropic.Anthropic(max_retries=2, timeout=TIMEOUT_CLOUD_S)
    return _anthropic_client


def _anthropic_json(system: str, user: str, schema: dict[str, Any], max_tokens: int,
                    role: str | None = None) -> dict:
    import anthropic

    client = _anthropic()
    kwargs: dict[str, Any] = dict(
        model=anthropic_model(role),
        max_tokens=max_tokens,
        system=system,
        messages=[{"role": "user", "content": user}],
        output_config={
            "effort": effort(role),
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
    return _parse(text, schema)


# ── Adaptador compatible con OpenAI (OpenAI en la nube o LM Studio local) ──
def _chat_json(base_url: str, api_key: str, model: str, system: str, user: str, schema: dict,
               max_tokens: int, timeout: float, transport: httpx.BaseTransport | None = None) -> dict:
    body = {
        "model": model,
        "max_tokens": max_tokens,
        "temperature": 0,
        "response_format": {"type": "json_schema",
                            "json_schema": {"name": "salida", "strict": True, "schema": schema}},
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
    }
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    last: Exception | None = None
    with httpx.Client(timeout=timeout, transport=transport) as client:
        for attempt in range(2):  # un reintento si la salida no cumple el esquema
            try:
                r = client.post(f"{base_url.rstrip('/')}/chat/completions", json=body, headers=headers)
            except httpx.ConnectError as exc:
                raise LLMError(f"No hay servidor en {base_url} (¿LM Studio está corriendo?)") from exc
            except httpx.TimeoutException as exc:
                raise LLMError("El modelo tardó demasiado") from exc
            if r.status_code == 401:
                raise LLMError("Clave rechazada por el proveedor")
            if r.status_code >= 400:
                raise LLMError(f"El proveedor respondió {r.status_code}: {r.text[:200]}")
            try:
                return _parse(r.json()["choices"][0]["message"]["content"], schema)
            except (LLMError, KeyError, IndexError, ValueError) as exc:
                last = exc
                body["messages"].append({"role": "user", "content":
                                         "Responde SOLO con un objeto JSON que cumpla el esquema."})
    raise LLMError(str(last) if last else "Salida inválida")


_transport: httpx.BaseTransport | None = None  # las pruebas inyectan un servidor falso aquí


def _local_json(system: str, user: str, schema: dict, max_tokens: int, role: str | None = None) -> dict:
    return _chat_json(config.LOCAL_LLM_URL, config.LOCAL_LLM_API_KEY, config.LOCAL_LLM_MODEL, system, user,
                      schema, max_tokens, TIMEOUT_LOCAL_S, _transport)


def _openai_json(system: str, user: str, schema: dict, max_tokens: int, role: str | None = None) -> dict:
    return _chat_json("https://api.openai.com/v1", os.getenv("OPENAI_API_KEY", ""), config.OPENAI_MODEL,
                      system, user, schema, max_tokens, TIMEOUT_CLOUD_S, _transport)


_ADAPTERS = {"anthropic": _anthropic_json, "openai": _openai_json, "local": _local_json}


def ask_json(system: str, user: str, schema: dict[str, Any], *, role: str, max_tokens: int = 8000) -> dict | None:
    """Respuesta JSON que cumple `schema`, del proveedor que el ROL permite. None si ninguno."""
    provider = route(role)
    if provider is None:
        return None
    if _role(role).sensitive and provider in CLOUD and not (provider == "anthropic" and zdr()):
        raise LLMError(f"El rol {role} es sensible y no puede ir a {provider} sin ZDR")  # defensa en profundidad
    return _ADAPTERS[provider](system, user, schema, max_tokens, role=role)


def ping_local() -> tuple[bool, str]:
    """¿Responde el servidor local y tiene cargado el modelo configurado?"""
    try:
        with httpx.Client(timeout=5, transport=_transport) as c:
            r = c.get(f"{config.LOCAL_LLM_URL.rstrip('/')}/models")
        ids = [m.get("id") for m in r.json().get("data", [])]
    except Exception as exc:
        return False, f"sin respuesta en {config.LOCAL_LLM_URL}: {type(exc).__name__}"
    if config.LOCAL_LLM_MODEL and config.LOCAL_LLM_MODEL not in ids:
        return False, f"el modelo «{config.LOCAL_LLM_MODEL}» no está cargado; hay: {', '.join(ids[:5]) or 'ninguno'}"
    return True, f"{len(ids)} modelo(s) disponibles"
