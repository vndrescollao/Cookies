"""Fuentes simuladas: el adaptador de demostración del set de Herramientas.

Con ARGUS_FUENTES=simuladas (por defecto), ninguna Herramienta consulta la red
ni ejecuta un programa: `Tool.run` le pide a este módulo los Hallazgos que la
Herramienta habría encontrado para esa Semilla en los Perfiles ficticios
cargados. Es determinista: la misma Semilla da siempre los mismos Hallazgos.

Las bases de Hackaconce (11.1) prohíben ingresar datos reales y consultar o
escanear servicios ajenos; este adaptador es la forma de cumplirlo sin tocar
la arquitectura de producción (ADR 0011).

Perfiles: JSON en `argus/personas/perfiles/` y, si se define, en
ARGUS_PERFILES_DIR (ahí van los perfiles que entrega la organización). El
formato está en `perfiles/README.md`.
"""
from __future__ import annotations

import json
import logging
from functools import lru_cache
from pathlib import Path

from argus.core import config

from .base import Finding

log = logging.getLogger("argus.tools.simulated")

BUILTIN_DIR = Path(__file__).resolve().parents[1] / "perfiles"
KINDS = {"email", "phone", "username", "name", "rut"}
CATEGORIES = {"cuenta", "mencion", "filtracion", "registro_publico", "perfil"}
FORBIDDEN_KEYS = {"password", "passwords", "contrasena", "contraseña", "clave", "hash"}


class ProfileError(ValueError):
    pass


def _key(kind: str, value: str) -> str:
    from argus.personas.identity import normalize

    v = normalize(kind, value)
    return v.casefold() if kind in {"username", "name"} else v


def validate(p: dict, origin: str = "") -> dict:
    """Rechaza un Perfil mal formado o que no se declare ficticio."""
    where = f" ({origin})" if origin else ""
    if p.get("ficticio") is not True:
        raise ProfileError(f"Perfil sin «ficticio»: true{where}: solo se cargan datos ficticios")
    for field in ("id", "nombre", "semillas", "hallazgos"):
        if field not in p:
            raise ProfileError(f"Falta «{field}»{where}")
    for kind, values in p["semillas"].items():
        if kind not in KINDS or not isinstance(values, list) or not values:
            raise ProfileError(f"Semilla inválida «{kind}»{where}")
        for v in values:
            _key(kind, v)  # lanza si el valor no es válido para su tipo
    for i, h in enumerate(p["hallazgos"]):
        for field in ("herramienta", "semilla", "categoria", "titulo"):
            if field not in h:
                raise ProfileError(f"Hallazgo {i} sin «{field}»{where}")
        if h["semilla"] not in p["semillas"]:
            raise ProfileError(f"Hallazgo {i}: el perfil no tiene semilla «{h['semilla']}»{where}")
        if h["categoria"] not in CATEGORIES:
            raise ProfileError(f"Hallazgo {i}: categoría «{h['categoria']}» desconocida{where}")
        bad = FORBIDDEN_KEYS & {k.casefold() for k in (h.get("datos") or {})}
        if bad:
            raise ProfileError(f"Hallazgo {i}: los perfiles no llevan contraseñas ({', '.join(bad)}){where}")
    return p


def _dirs() -> list[Path]:
    dirs = [BUILTIN_DIR]
    extra = config.env("ARGUS_PERFILES_DIR")
    if extra:
        dirs.append(Path(extra).expanduser())
    return dirs


@lru_cache(maxsize=1)
def profiles() -> tuple[dict, ...]:
    out, seen = [], set()
    for d in _dirs():
        if not d.is_dir():
            log.warning("ARGUS_PERFILES_DIR no existe: %s", d)
            continue
        for path in sorted(d.glob("*.json")):
            p = validate(json.loads(path.read_text(encoding="utf-8")), path.name)
            if p["id"] in seen:
                raise ProfileError(f"Perfil repetido «{p['id']}» ({path.name})")
            seen.add(p["id"])
            out.append(p)
    return tuple(out)


def reload() -> None:
    profiles.cache_clear()


def owner(kind: str, value: str) -> dict | None:
    """El Perfil ficticio al que pertenece una Semilla, o None."""
    k = _key(kind, value)
    for p in profiles():
        if any(_key(kind, v) == k for v in p["semillas"].get(kind, [])):
            return p
    return None


def findings_for(tool: str, kind: str, value: str, seed_id: str) -> list[Finding]:
    p = owner(kind, value)
    if not p:
        return []
    out = []
    for h in p["hallazgos"]:
        if h["herramienta"] != tool or h["semilla"] != kind:
            continue
        out.append(Finding(tool, h["categoria"], h["titulo"], seed_id, kind, url=h.get("url", ""),
                           source=h.get("fuente", ""), data=dict(h.get("datos") or {}),
                           exposed=list(h.get("expuestos") or []), demo=True))
    return out


def summary() -> list[dict]:
    """Lo que el panel muestra: perfiles disponibles y sus semillas (todas ficticias)."""
    return [{"id": p["id"], "nombre": p["nombre"], "descripcion": p.get("descripcion", ""),
             "origen": p.get("origen", "ejemplo"), "semillas": p["semillas"],
             "mensajes": p.get("mensajes", [])} for p in profiles()]
