"""Confirma qué modelos atienden a Argus y que responden.  Uso:  python scripts/check_llm.py

Prueba el proveedor de la nube (LLM_PROVIDER) y el modelo local (LOCAL_LLM_*), y
muestra qué rol va a cuál. Los roles sensibles solo usan el modelo local (ADR 0012).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from argus.core import config, llm  # noqa: E402

SCHEMA = {
    "type": "object",
    "properties": {"ok": {"type": "boolean"}, "saludo": {"type": "string"}},
    "required": ["ok", "saludo"],
    "additionalProperties": False,
}
ASK = ("Responde solo con el JSON pedido.",
       "Devuelve ok=true y un saludo de una línea para un equipo en una hackatón en Concepción.")


def _try(provider: str, role: str | None = None) -> bool:
    try:
        out = llm._ADAPTERS[provider](*ASK, SCHEMA, 2000, role=role)
    except llm.LLMError as exc:
        print(f"  ✘ {exc}")
        return False
    except Exception as exc:
        print(f"  ✘ Error inesperado: {type(exc).__name__}: {exc}")
        return False
    print(f"  ✔ Responde: {out.get('saludo')}")
    return True


def main() -> int:
    print(f"Fuentes: {config.FUENTES}  ·  DEMO_MODE={config.DEMO_MODE}  ·  solo local={config.LLM_SOLO_LOCAL}\n")
    ok = True
    cloud = config.LLM_PROVIDER
    print(f"Proveedor principal: {llm.describe()}")
    if cloud == "local":
        print("  (es el mismo modelo local; se prueba abajo)")
    elif not llm._configured(cloud):
        var = "OPENAI_API_KEY y OPENAI_MODEL" if cloud == "openai" else "ANTHROPIC_API_KEY"
        print(f"  ✘ Falta {var} en .env (cp .env.example .env y pega tu clave).")
        ok = False
    elif cloud == "anthropic":
        # un rol por nivel: así se prueban los dos modelos (fuerte y rápido)
        for role in ("resolucion", "eliminacion"):
            print(f"  {role}: {llm.anthropic_model(role)} · esfuerzo {llm.effort(role)}")
            ok = _try(cloud, role) and ok
    else:
        ok = _try(cloud) and ok

    print(f"\nModelo local: {config.LOCAL_LLM_URL} · {config.LOCAL_LLM_MODEL or '(sin LOCAL_LLM_MODEL)'}")
    if not config.LOCAL_LLM_MODEL:
        print("  – Sin modelo local: los roles sensibles usarán solo reglas.")
    else:
        up, why = llm.ping_local()
        print(f"  {'✔' if up else '✘'} {why}")
        ok = (_try("local") if up else False) and ok

    print("\nRol             sensible  proveedor   modelo")
    for r in llm.policy():
        prov = r["proveedor"] or "reglas (sin modelo)"
        model = f"{r['modelo']} ({r['esfuerzo']})" if r.get("esfuerzo") else (r.get("modelo") or "")
        print(f"  {r['rol']:<14} {'sí' if r['sensible'] else 'no':<9} {prov:<11} {model}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
