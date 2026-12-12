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

from cookies.core import audit, db
from cookies.personas import graph as graphmod
from cookies.personas.identity.scope import Scope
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


async def run_scan(scan_id: str, scope: Scope) -> None:
    pub = lambda ev, data: bus.publish(scan_id, ev, data)
    pub("inicio", {"scan_id": scan_id, "semillas": scope.seeds, "agentes": collectors.AGENTS})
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
        await asyncio.gather(*(collectors.run_agent(a, scope, on_result) for a in collectors.AGENTS))
        pub("agente", {"agente": "resolucion", "estado": "trabajando"})

        findings, mode = await asyncio.to_thread(resolver.resolve, scope.seeds, list(raw.values()))
        for f in findings:
            db.put_json("findings", f["id"], f, scan_id=scan_id)
            pub("resuelto", {"id": f["id"], "is_me": f["is_me"], "confidence": f["confidence"],
                             "reason": f["reason"]})
        audit.log("resolucion", "hallazgos.resueltos", scan=scan_id, total=len(findings),
                  descartados=sum(1 for f in findings if not f["is_me"]), modo=mode)

        pub("agente", {"agente": "analista", "estado": "trabajando"})
        g = graphmod.build(scope.seeds, findings)
        r = await asyncio.to_thread(analyst.analyze, g)
        pub("riesgo", r)
        db.execute("UPDATE scans SET status=?, finished_at=? WHERE id=?", ("listo", _now(), scan_id))
        audit.log("orquestador", "escaneo.terminado", scan=scan_id, puntaje=r["score"])
        pub("fin", {"scan_id": scan_id, "hallazgos": len(findings), "modo_resolucion": mode})
    except Exception as exc:
        db.execute("UPDATE scans SET status=?, finished_at=? WHERE id=?", ("error", _now(), scan_id))
        audit.log("orquestador", "escaneo.error", scan=scan_id, error=str(exc)[:200])
        pub("error", {"mensaje": str(exc)[:300]})
        raise
