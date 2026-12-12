"""Capa 3 · Agentes recolectores (web, social, filtraciones, Chile).

Cada recolector toma las semillas del alcance y corre, en paralelo, las
herramientas de su especialidad que aceptan ese tipo de semilla. Cada llamada
se descuenta del Presupuesto de la Tarea (ADR 0017): si ya no queda, la
herramienta se informa como «omitida» con el motivo, en vez de correr.
"""
from __future__ import annotations

import asyncio

from argus.core.presupuesto import Budget
from argus.personas.identity.scope import Scope
from argus.personas.tools import by_kind
from argus.personas.tools.base import ToolResult

AGENTS = {
    "web": "Agente web: buscadores y páginas que te mencionan.",
    "social": "Agente social: cuentas y perfiles asociados a tu correo, teléfono o usuario.",
    "breach": "Agente de filtraciones: brechas donde aparece tu correo (nunca contraseñas).",
    "chile": "Agente Chile: registros públicos y sitios chilenos (PJUD, Mercado Público, rutificadores).",
}

REASON = {"tiempo": "presupuesto de tiempo agotado", "herramientas": "tope de herramientas alcanzado"}


async def run_agent(agent: str, scope: Scope, on_result, budget: Budget | None = None) -> list[ToolResult]:
    jobs = []
    results: list[ToolResult] = []
    for seed in scope.seeds:
        for tool in by_kind(seed["kind"], agent):
            if budget is not None and not budget.take_tool(tool.name):
                res = ToolResult(tool.name, "omitida", reason=REASON.get(budget.skipped[-1]["motivo"], "presupuesto"))
                results.append(res)
                await on_result(agent, res)
                continue
            jobs.append(tool.run(scope, seed))
    for coro in asyncio.as_completed(jobs):
        res = await coro
        results.append(res)
        await on_result(agent, res)
    return results
