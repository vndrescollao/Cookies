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


# Cuándo usar cada Herramienta y qué tan fuerte es su evidencia. Lo lee el modelo (ADR 0017):
# el código decide qué corre según la Semilla y el Alcance; el modelo sabe qué hizo cada una para
# pesar sus Hallazgos.
WHEN: dict[str, tuple[str, str]] = {
    "web_search": ("Menciones públicas del nombre, correo, teléfono, usuario o RUT en buscadores.",
                   "débil si solo coincide el nombre; fuerte si aparece un identificador exacto"),
    "theharvester": ("Correos y subdominios asociados a un dominio o correo propio.", "media"),
    "gravatar": ("Perfil público ligado al hash del correo.", "fuerte: coincidencia exacta del correo"),
    "github": ("Cuenta y repositorios del usuario verificado.", "fuerte: usuario exacto"),
    "holehe": ("En qué servicios está registrado el correo (sin iniciar sesión).", "fuerte: correo exacto"),
    "ignorant": ("En qué servicios está registrado el teléfono.", "fuerte: teléfono exacto"),
    "maigret": ("Perfiles con el mismo usuario en cientos de sitios.", "media: un usuario puede repetirse"),
    "sherlock": ("Perfiles con el mismo usuario en redes sociales.", "media: un usuario puede repetirse"),
    "ghunt": ("Datos públicos de una cuenta de Google del correo.", "fuerte: correo exacto"),
    "hibp": ("Filtraciones donde aparece el correo. Nunca muestra contraseñas.", "fuerte: correo exacto"),
    "mercado_publico": ("Compras públicas donde aparece el RUT como proveedor.", "fuerte: RUT exacto"),
    "pjud": ("Causas del Poder Judicial por RUT o nombre.", "fuerte con RUT; débil solo con nombre"),
    "rutificador": ("Sitios que publican RUT, nombre y domicilio.", "fuerte con RUT; débil solo con nombre"),
}


def catalog() -> list[dict]:
    """Catálogo para el prompt: nombre, agente, Semillas que acepta, cuándo se usa y su evidencia."""
    out = []
    for t in REGISTRY.values():
        when, strength = WHEN.get(t.name, (t.label, "media"))
        out.append({"herramienta": t.name, "agente": t.agent, "semillas": sorted(t.kinds),
                    "cuando": when, "evidencia": strength})
    return out
