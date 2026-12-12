"""Configuración leída desde .env (ver .env.example)."""
from __future__ import annotations

import os
import secrets
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
# override=True: el .env gana sobre variables ya exportadas en la sesión (por ejemplo, una app de
# escritorio que exporta ANTHROPIC_BASE_URL). Si no hay .env, se usan las del entorno.
load_dotenv(ROOT / ".env", override=True)


def _bool(name: str, default: bool) -> bool:
    val = os.getenv(name)
    if val is None or val.strip() == "":
        return default
    return val.strip().lower() in {"1", "true", "yes", "si", "sí", "on"}


def env(name: str, default: str = "") -> str:
    return (os.getenv(name) or default).strip()


LLM_PROVIDER = env("LLM_PROVIDER", "anthropic").lower()
# Dos niveles: «fuerte» para resolver identidad, analizar y derechos; «rápido» para lo rutinario.
# Cada rol se puede cambiar con ARGUS_MODELO_<ROL> y ARGUS_ESFUERZO_<ROL> (ver core/llm.py).
ANTHROPIC_MODEL = env("ANTHROPIC_MODEL", "claude-opus-5-5")
ANTHROPIC_MODEL_RAPIDO = env("ANTHROPIC_MODEL_RAPIDO", "claude-sonnet-5-5")
LLM_EFFORT = env("LLM_EFFORT", "medium")
LLM_FALLBACKS = _bool("LLM_FALLBACKS", True)
OPENAI_MODEL = env("OPENAI_MODEL")
if LLM_PROVIDER not in {"anthropic", "openai", "local"}:
    raise RuntimeError("LLM_PROVIDER debe ser anthropic, openai o local")
# Modelo local con API compatible con OpenAI (LM Studio, Ollama, llama.cpp). ADR 0012.
LOCAL_LLM_URL = env("LOCAL_LLM_URL", "http://localhost:1234/v1")
LOCAL_LLM_MODEL = env("LOCAL_LLM_MODEL")
LOCAL_LLM_API_KEY = env("LOCAL_LLM_API_KEY")
LLM_SOLO_LOCAL = _bool("ARGUS_LLM_SOLO_LOCAL", False)
# Datos sensibles a la nube solo con retención cero (ZDR) declarada en el contrato con Anthropic. ADR 0014.
ANTHROPIC_ZDR = _bool("ARGUS_ANTHROPIC_ZDR", False)
# Antes de enviar: tamaño mínimo del grupo (k) que se considera aceptable (ADR 0013)
PREENVIO_K = float(env("ARGUS_PREENVIO_K", "50") or 50)

# Presupuesto de cada Tarea (ADR 0017): tiempo total y topes de llamadas. Al agotarse, la
# Tarea termina con resultados parciales y lo informa.
PRESUPUESTO_S = float(env("ARGUS_PRESUPUESTO_S", "180") or 180)
PRESUPUESTO_LLM = int(env("ARGUS_PRESUPUESTO_LLM", "4") or 4)
PRESUPUESTO_HERRAMIENTAS = int(env("ARGUS_PRESUPUESTO_HERRAMIENTAS", "40") or 40)

DEMO_MODE = _bool("DEMO_MODE", True)
# De dónde salen los Hallazgos de Personas (ADR 0011): «simuladas» (perfiles
# ficticios, sin red) o «reales». Por defecto sigue a DEMO_MODE.
FUENTES = env("ARGUS_FUENTES", "simuladas" if DEMO_MODE else "reales").lower()
if FUENTES not in {"simuladas", "reales"}:
    raise RuntimeError("ARGUS_FUENTES debe ser «simuladas» o «reales»")
SECRET = env("ARGUS_SECRET") or secrets.token_hex(32)

BRAVE_API_KEY = env("BRAVE_API_KEY")
HIBP_API_KEY = env("HIBP_API_KEY")
GITHUB_TOKEN = env("GITHUB_TOKEN")

RESEND_API_KEY = env("RESEND_API_KEY")
MAIL_FROM = env("MAIL_FROM", "Argus <onboarding@resend.dev>")

PUBLIC_URL = env("PUBLIC_URL", "http://localhost:8000").rstrip("/")
GITHUB_CLIENT_ID = env("GITHUB_CLIENT_ID")
GITHUB_CLIENT_SECRET = env("GITHUB_CLIENT_SECRET")
GOOGLE_CLIENT_ID = env("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = env("GOOGLE_CLIENT_SECRET")

DB_PATH = Path(env("ARGUS_DB", str(ROOT / "data" / "argus.db")))
USER_AGENT = "Argus/0.1 (hackathon demo)"
TAVILY_API_KEY = env("TAVILY_API_KEY")
MERCADOPUBLICO_TICKET = env("MERCADOPUBLICO_TICKET")

# SMS (opcional) con Twilio
TWILIO_ACCOUNT_SID = env("TWILIO_ACCOUNT_SID")
TWILIO_AUTH_TOKEN = env("TWILIO_AUTH_TOKEN")
TWILIO_FROM = env("TWILIO_FROM")

# ClaveÚnica simulada con un proveedor OIDC (p. ej. Keycloak). Vacío = simulación.
CLAVEUNICA_ISSUER = env("CLAVEUNICA_ISSUER").rstrip("/")
CLAVEUNICA_CLIENT_ID = env("CLAVEUNICA_CLIENT_ID")
CLAVEUNICA_CLIENT_SECRET = env("CLAVEUNICA_CLIENT_SECRET")

# Días que se guarda el deshacer cifrado de una remediación
UNDO_RETENTION_DAYS = int(env("ARGUS_UNDO_RETENTION_DAYS", "30") or 30)

# WhatsApp Business Platform (ADR 0015). Sin token ni número, el envío queda simulado.
WHATSAPP_VERIFY_TOKEN = env("WHATSAPP_VERIFY_TOKEN")
WHATSAPP_APP_SECRET = env("WHATSAPP_APP_SECRET")
WHATSAPP_TOKEN = env("WHATSAPP_TOKEN")
WHATSAPP_PHONE_ID = env("WHATSAPP_PHONE_ID")
WHATSAPP_GRAPH_VERSION = env("WHATSAPP_GRAPH_VERSION", "v23.0")
