"""Confirma que tu clave del LLM funciona.  Uso:  python scripts/check_llm.py"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cookies.core import config, llm  # noqa: E402

SCHEMA = {
    "type": "object",
    "properties": {"ok": {"type": "boolean"}, "saludo": {"type": "string"}},
    "required": ["ok", "saludo"],
    "additionalProperties": False,
}


def main() -> int:
    print(f"Proveedor: {llm.describe()}  ·  DEMO_MODE={config.DEMO_MODE}")
    if not llm.available():
        var = "OPENAI_API_KEY" if config.LLM_PROVIDER == "openai" else "ANTHROPIC_API_KEY"
        print(f"✘ Falta {var} en el archivo .env (cp .env.example .env y pega tu clave).")
        return 1
    try:
        out = llm.ask_json("Responde solo con el JSON pedido.",
                           "Devuelve ok=true y un saludo de una línea para un equipo en una hackatón en Concepción.",
                           SCHEMA, max_tokens=2000)
    except llm.LLMError as exc:
        print(f"✘ {exc}")
        return 1
    except Exception as exc:
        print(f"✘ Error inesperado: {type(exc).__name__}: {exc}")
        return 1
    print(f"✔ La clave funciona. Respuesta del modelo: {out.get('saludo')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
