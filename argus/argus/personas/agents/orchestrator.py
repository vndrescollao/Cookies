"""Capa 2 · Orquestador: reparte el trabajo, controla el alcance y la bitácora.

Flujo de un escaneo:
  alcance firmado → 4 recolectores en paralelo → resolución (¿eres tú?) →
  grafo + analista (riesgo) → listo para eliminar.
Cada paso publica eventos en el bus, que el panel recibe por SSE.
"""
from __future__ import annotations

import asyncio
import json
import uuid
from datetime import datetime, timezone

from argus.core import audit, db
from argus.core.presupuesto import Budget
from argus.personas import graph as graphmod
from argus.personas.identity.scope import Scope
from . import analyst, bus, collectors, resolver


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def create_scan(scope: Scope, token: str) -> str:
    scan_id = uuid.uuid4().hex[:12]
    db.execute("INSERT INTO scans (id, status, scope, created_at) VALUES (?,?,?,?)",
               (scan_id, "en_curso", token, _now()))
    audit.log("orquestador", "escaneo.iniciado", scan=scan_id, semillas=[s["id"] for s in scope.seeds])
    return scan_id


def findings_of(scan_id: str) -> list[dict]:
    return [json.loads(r["data"]) for r in db.all_rows("SELECT data FROM findings WHERE scan_id=?", (scan_id,))]


# Parte del tiempo se reserva para resolver y analizar: recolectar no puede comérselo todo.
RESERVA_ANALISIS = 0.35


def budget_of(scan_id: str) -> dict | None:
    row = db.one("SELECT budget FROM scans WHERE id=?", (scan_id,))
    return json.loads(row["budget"]) if row and row["budget"] else None


async def _phase(coro, seconds: float):
    """Corre una fase con plazo; si se vence, devuelve None (lo reunido hasta ahí ya se guardó)."""
    try:
        return await asyncio.wait_for(coro, timeout=max(0.1, seconds))
    except asyncio.TimeoutError:
        return None


async def run_scan(scan_id: str, scope: Scope, budget: Budget | None = None) -> None:
    budget = budget or Budget()
    pub = lambda ev, data: bus.publish(scan_id, ev, data)
    pub("inicio", {"scan_id": scan_id, "semillas": scope.seeds, "agentes": collectors.AGENTS,
                   "presupuesto": budget.to_dict()})
    raw: dict[str, dict] = {}

    async def on_result(agent: str, res) -> None:
        pub("herramienta", {"agente": agent, "tool": res.tool, "estado": res.status,
                            "motivo": res.reason, "hallazgos": len(res.findings)})
        for f in res.findings:
            d = f.to_dict()
            if d["id"] in raw:
                continue
            raw[d["id"]] = d
            pub("hallazgo", d)

    try:
        for a in collectors.AGENTS:
            pub("agente", {"agente": a, "estado": "trabajando"})
        gathered = await _phase(asyncio.gather(*(collectors.run_agent(a, scope, on_result, budget)
                                                 for a in collectors.AGENTS)),
                                budget.remaining() * (1 - RESERVA_ANALISIS))
        if gathered is None:
            budget.cut("tiempo")
            pub("presupuesto", {"aviso": "Se acabó el tiempo para buscar: sigo con lo encontrado.",
                                **budget.to_dict()})
        pub("agente", {"agente": "resolucion", "estado": "trabajando"})

        found = list(raw.values())
        # copias: si el plazo vence, el hilo del modelo sigue vivo pero ya no toca lo que se guarda
        resolved = await _phase(asyncio.to_thread(resolver.resolve, scope.seeds, [dict(f) for f in found],
                                                  budget), budget.remaining() * 0.6)
        if resolved is None:  # el modelo no alcanzó: se resuelve con reglas, sin esperar más
            budget.cut("tiempo")
            findings, _ = resolver.resolve(scope.seeds, found, use_llm=False)
            mode = "heuristica (presupuesto agotado)"
        else:
            findings, mode = resolved
        for f in findings:
            db.put_json("findings", f["id"], f, scan_id=scan_id)
            pub("resuelto", {"id": f["id"], "is_me": f["is_me"], "confidence": f["confidence"],
                             "reason": f["reason"]})
        audit.log("resolucion", "hallazgos.resueltos", scan=scan_id, total=len(findings),
                  descartados=sum(1 for f in findings if not f["is_me"]), modo=mode)

        pub("agente", {"agente": "analista", "estado": "trabajando"})
        g = graphmod.build(scope.seeds, findings)
        r = await _phase(asyncio.to_thread(analyst.analyze, g, budget), budget.remaining())
        if r is None:
            budget.cut("tiempo")
            r = analyst.analyze(g, use_llm=False)
        pub("riesgo", r)
        used = budget.to_dict()
        db.execute("UPDATE scans SET status=?, finished_at=?, budget=? WHERE id=?",
                   ("listo", _now(), json.dumps(used), scan_id))
        audit.log("orquestador", "escaneo.terminado", scan=scan_id, puntaje=r["score"], usado_s=used["usado_s"],
                  herramientas=used["herramientas"]["usadas"], llm=used["llm"]["usadas"], corte=used["motivos_corte"])
        pub("fin", {"scan_id": scan_id, "hallazgos": len(findings), "modo_resolucion": mode, "presupuesto": used})
    except Exception as exc:
        db.execute("UPDATE scans SET status=?, finished_at=?, budget=? WHERE id=?",
                   ("error", _now(), json.dumps(budget.to_dict()), scan_id))
        audit.log("orquestador", "escaneo.error", scan=scan_id, error=str(exc)[:200])
        pub("error", {"mensaje": str(exc)[:300]})
        raise
