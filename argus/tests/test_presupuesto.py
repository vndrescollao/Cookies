"""Presupuesto por Tarea (ADR 0017): tiempo total, topes de llamadas y corte limpio."""
import asyncio
import json
import time

from argus.core import db, llm
from argus.core.presupuesto import Budget
from argus.personas.agents import orchestrator, resolver
from argus.personas.identity.scope import Scope
from argus.personas.tools import base
from argus.personas.tools.registry import REGISTRY, catalog


def _scope(*seeds):
    return Scope(seeds=[{"kind": k, "value": v, "id": f"s{i}"} for i, (k, v) in enumerate(seeds)],
                 exp=int(time.time()) + 300)


def _scan(scope, budget):
    sid = orchestrator.create_scan(scope, "t")
    asyncio.run(orchestrator.run_scan(sid, scope, budget))
    return sid, db.one("SELECT status FROM scans WHERE id=?", (sid,))["status"], orchestrator.budget_of(sid)


def test_full_scan_reports_budget_used():
    sid, status, used = _scan(_scope(("email", "valentina.rojas@ejemplo.cl")), Budget(seconds=60))
    assert status == "listo" and used["corte"] is False
    assert used["herramientas"]["usadas"] > 0 and used["usado_s"] < 60
    assert orchestrator.findings_of(sid)


def test_tool_cap_cuts_cleanly_and_keeps_partial_results():
    sid, status, used = _scan(_scope(("email", "valentina.rojas@ejemplo.cl"), ("username", "vale.rojas")),
                              Budget(seconds=60, max_tools=2))
    assert status == "listo" and used["corte"] and "herramientas" in used["motivos_corte"]
    assert used["herramientas"]["usadas"] == 2 and used["omitidos"]


def test_time_budget_cuts_a_slow_search(monkeypatch):
    async def slow(self, scope, seed):
        await asyncio.sleep(5)
        return base.ToolResult(self.name, "ok")

    monkeypatch.setattr(base.Tool, "run", slow)
    t0 = time.monotonic()
    sid, status, used = _scan(_scope(("email", "valentina.rojas@ejemplo.cl")), Budget(seconds=1))
    assert time.monotonic() - t0 < 3  # no espera a la herramienta lenta
    assert status == "listo" and "tiempo" in used["motivos_corte"]


def test_unknown_name_finds_nothing_and_invents_nothing():
    sid, status, used = _scan(_scope(("name", "Persona Que No Existe En Los Perfiles")), Budget(seconds=30))
    assert status == "listo" and orchestrator.findings_of(sid) == [] and used["corte"] is False


def test_model_gets_remaining_time_and_tool_catalog(monkeypatch):
    sent = []
    monkeypatch.setattr(llm, "available", lambda role: True)
    monkeypatch.setattr(llm, "ask_json", lambda s, u, sch, **k: sent.append(json.loads(u)) or {"decisions": []})
    b = Budget(seconds=100, max_llm=1)
    f = {"id": "x", "tool": "hibp", "seed_kind": "email", "category": "filtracion", "title": "t"}
    resolver.resolve([{"kind": "email", "value": "a@ejemplo.cl"}], [dict(f)], b)
    assert 0 < sent[0]["presupuesto"]["segundos_restantes"] <= 100
    assert {c["herramienta"] for c in sent[0]["herramientas"]} == set(REGISTRY)
    _, mode = resolver.resolve([{"kind": "email", "value": "a@ejemplo.cl"}], [dict(f)], b)
    assert len(sent) == 1 and "presupuesto" in mode  # el tope de llamadas al modelo se respeta


def test_catalog_says_when_to_use_every_tool():
    from argus.personas.tools.registry import WHEN

    assert set(WHEN) == set(REGISTRY) and all(c["cuando"] and c["evidencia"] for c in catalog())
