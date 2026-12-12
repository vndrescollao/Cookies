from __future__ import annotations

from argus.core import config

from .apis import GitHub, Gravatar, HIBP, MercadoPublico, WebSearch
from .base import Tool
from .chile import PoderJudicial, Rutificador
from .clis import GHunt, Holehe, Ignorant, Maigret, Sherlock, TheHarvester

REGISTRY: dict[str, Tool] = {
    t.name: t
    for t in (
        WebSearch(), TheHarvester(),                                   # agente web
        Gravatar(), GitHub(), Holehe(), Ignorant(), Maigret(), Sherlock(), GHunt(),  # agente social
        HIBP(),                                                        # agente filtraciones
        MercadoPublico(), PoderJudicial(), Rutificador(),              # agente Chile
    )
}


def by_kind(kind: str, agent: str | None = None) -> list[Tool]:
    return [t for t in REGISTRY.values() if kind in t.kinds and (agent is None or t.agent == agent)]


def status() -> list[dict]:
    out = []
    for t in REGISTRY.values():
        ok, why = t.available()
        out.append({"name": t.name, "label": t.label, "agent": t.agent, "kinds": sorted(t.kinds),
                    "type": t.kind_of_source, "available": ok, "simulated": config.FUENTES == "simuladas", "reason": why, "info": t.url_info})
    return out
