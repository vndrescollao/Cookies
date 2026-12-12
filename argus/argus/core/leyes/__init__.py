"""Fundamentos legales de los agentes (ADR 0018).

Un corpus de artículos chilenos versionado en el repo (`corpus.json`), cada uno con un id estable
(`L19628-A12`), un **extracto literal** (el comienzo del artículo, copiado de la fuente indicada),
un **resumen** escrito por Argus (no es texto legal), la fuente, desde cuándo rige y sus temas.

Cómo lo usan los agentes:
  1. `fundamentos(temas)` elige los artículos pertinentes y se inyectan en el prompt;
  2. el esquema de salida lleva `citas` (`con_citas(schema)`), con los id usados;
  3. `revisar(salida, entregados)` descarta toda cita que no exista o que no se le haya entregado al
     modelo en ese prompt. Una cita inventada nunca llega a la persona.
El código también cita sin modelo (`cita(id)`), por ejemplo en los plazos y en Antes de enviar.

El extracto es literal y se corta con «[…]»; el resumen no es literal y así se le dice al modelo.
El texto completo está en la fuente de cada artículo. No reemplaza asesoría legal.
"""
from __future__ import annotations

import json
import logging
from functools import lru_cache
from pathlib import Path

log = logging.getLogger("argus.leyes")
CORPUS = Path(__file__).parent / "corpus.json"
MAX_ARTICULOS = 8

REGLA_PROMPT = ("Fundamenta solo con los artículos de «fundamentos» de la ley chilena: «extracto» es "
                "literal y «resumen» es una paráfrasis de Argus, no la cites entre comillas como si fuera la ley. "
                "En «citas» pon los id exactos que usaste (por ejemplo L19628-A12). No cites artículos que "
                "no estén ahí ni inventes números de artículo. Si un artículo rige desde una fecha futura, "
                "dilo así.")


@lru_cache(maxsize=1)
def corpus() -> dict:
    data = json.loads(CORPUS.read_text(encoding="utf-8"))
    ids = [a["id"] for a in data["articulos"]]
    if len(ids) != len(set(ids)):
        raise ValueError("Hay ids de artículos repetidos en el corpus")
    normas = {n["id"]: n for n in data["normas"]}
    for a in data["articulos"]:
        if a["norma"] not in normas:
            raise ValueError(f"Artículo {a['id']} de una norma desconocida: {a['norma']}")
    return {"version": data["version"], "normas": normas, "articulos": {a["id"]: a for a in data["articulos"]}}


def articulo(aid: str) -> dict | None:
    return corpus()["articulos"].get(aid)


def cita(aid: str) -> dict:
    """Cómo se muestra una cita: «Ley 19.628, art. 12», con su URL y vigencia."""
    a = articulo(aid)
    if a is None:
        raise KeyError(aid)
    n = corpus()["normas"][a["norma"]]
    return {"id": aid, "etiqueta": f"{n['nombre']}, {a['articulo']}", "titulo": a["titulo"],
            "resumen": a["resumen"], "url": a.get("fuente") or n["url"], "url_oficial": n["url"],
            "vigencia": a.get("vigencia") or n.get("vigencia", "vigente")}


def citas(ids: list[str]) -> list[dict]:
    return [cita(i) for i in dict.fromkeys(ids) if articulo(i)]


def fundamentos(temas: list[str], limite: int = MAX_ARTICULOS) -> list[dict]:
    """Artículos para el prompt, del más pertinente al menos (más temas en común primero)."""
    temas_s = set(temas)
    ranked = sorted(((len(temas_s & set(a["temas"])), aid) for aid, a in corpus()["articulos"].items()),
                    key=lambda t: (-t[0], t[1]))
    out = []
    for score, aid in ranked:
        if score == 0 or len(out) >= limite:
            break
        a, c = articulo(aid), cita(aid)
        out.append({"id": aid, "cita": c["etiqueta"], "titulo": a["titulo"], "vigencia": c["vigencia"],
                    "extracto": a["extracto"], "resumen": a["resumen"]})
    return out


def con_citas(schema: dict) -> dict:
    """El mismo esquema, con un arreglo obligatorio «citas» de ids."""
    s = json.loads(json.dumps(schema))
    s["properties"]["citas"] = {"type": "array", "items": {"type": "string"}}
    s["required"] = list(dict.fromkeys([*s.get("required", []), "citas"]))
    return s


def revisar(salida: dict, entregados: list[dict]) -> tuple[list[dict], list[str]]:
    """Separa las citas válidas (existen y se entregaron en el prompt) de las descartadas."""
    permitidos = {f["id"] for f in entregados}
    pedidas = [str(x).strip() for x in (salida or {}).get("citas") or []]
    validas = [i for i in dict.fromkeys(pedidas) if i in permitidos and articulo(i)]
    descartadas = [i for i in pedidas if i not in validas]
    if descartadas:
        log.warning("Citas descartadas por no estar en el corpus entregado: %s", descartadas)
    return citas(validas), descartadas
