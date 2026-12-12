"""Configuración leída desde .env (ver .env.example)."""
from __future__ import annotations

import os
import secrets
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")


def _bool(name: str, default: bool) -> bool:
    val = os.getenv(name)
    if val is None or val.strip() == "":
        return default
    return val.strip().lower() in {"1", "true", "yes", "si", "sí", "on"}


def env(name: str, default: str = "") -> str:
    return (os.getenv(name) or default).strip()


LLM_PROVIDER = env("LLM_PROVIDER", "anthropic").lower()
ANTHROPIC_MODEL = env("ANTHROPIC_MODEL", "claude-opus-5-5")
LLM_EFFORT = env("LLM_EFFORT", "medium")
LLM_FALLBACKS = _bool("LLM_FALLBACKS", True)
OPENAI_MODEL = env("OPENAI_MODEL")

DEMO_MODE = _bool("DEMO_MODE", True)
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
