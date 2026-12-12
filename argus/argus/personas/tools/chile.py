"""Fuentes públicas chilenas: el diferenciador frente a DeleteMe o Incogni.

PJUD y los rutificadores no tienen API: en la fase siguiente se consultan
con Playwright, respetando términos de uso y límites. Por ahora en modo real
quedan «omitidas»; en fuentes simuladas responden desde los perfiles ficticios.
"""
from __future__ import annotations

from .base import Tool


class PoderJudicial(Tool):
    name = "pjud"
    label = "Poder Judicial (causas)"
    kinds = {"rut", "name"}
    agent = "chile"
    url_info = "https://oficinajudicialvirtual.pjud.cl"

    def available(self):
        return False, "conector Playwright pendiente (fase siguiente)"


class Rutificador(Tool):
    name = "rutificador"
    label = "Rutificadores (nombre ↔ RUT)"
    kinds = {"rut", "name"}
    agent = "chile"

    def available(self):
        return False, "conector Playwright pendiente (fase siguiente)"
