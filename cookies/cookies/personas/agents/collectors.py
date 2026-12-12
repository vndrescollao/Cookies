"""Capa 3 · Agentes recolectores (web, social, filtraciones, Chile).

Cada recolector toma las semillas del alcance y corre, en paralelo, las
herramientas de su especialidad que aceptan ese tipo de semilla.
"""
from __future__ import annotations

import asyncio

from cookies.personas.identity.scope import Scope
from cookies.personas.tools import by_kind
from cookies.personas.tools.base import ToolResult

AGENTS = {
    "web": "Agente web: buscadores y páginas que te mencionan.",
    "social": "Agente social: cuentas y perfiles asociados a tu correo, teléfono o usuario.",
    "breach": "Agente de filtraciones: brechas donde aparece tu correo (nunca contraseñas).",
    "chile": "Agente Chile: registros públicos y sitios chilenos (PJUD, Mercado Público, rutificadores).",
}


async def run_agent(agent: str, scope: Scope, on_result) -> list[ToolResult]:
    jobs = []
    for seed in scope.seeds:
        for tool in by_kind(seed["kind"], agent):
            jobs.append(tool.run(scope, seed))
    results: list[ToolResult] = []
    for coro in asyncio.as_completed(jobs):
        res = await coro
        results.append(res)
        await on_result(agent, res)
    return results
