"""Fuentes públicas chilenas: el diferenciador frente a DeleteMe o Incogni.

PJUD y los rutificadores no tienen API: en la fase siguiente se consultan
con Playwright, respetando términos de uso y límites. Por ahora solo
devuelven ejemplos en DEMO_MODE para mostrar el flujo completo.
"""
from __future__ import annotations

from .base import Finding, Tool


class PoderJudicial(Tool):
    name = "pjud"
    label = "Poder Judicial (causas)"
    kinds = {"rut", "name"}
    agent = "chile"
    url_info = "https://oficinajudicialvirtual.pjud.cl"

    def available(self):
        return False, "conector Playwright pendiente (fase siguiente)"

    def demo(self, kind, value, seed_id):
        return [Finding(self.name, "registro_publico", "Causa civil 2018 con nombre y RUT visibles", seed_id,
                        kind, url="https://oficinajudicialvirtual.pjud.cl", source="pjud.cl",
                        data={"tribunal": "Juzgado Civil de Concepción", "tipo": "Civil"},
                        exposed=["nombre", "rut", "domicilio"])]


class Rutificador(Tool):
    name = "rutificador"
    label = "Rutificadores (nombre ↔ RUT)"
    kinds = {"rut", "name"}
    agent = "chile"

    def available(self):
        return False, "conector Playwright pendiente (fase siguiente)"

    def demo(self, kind, value, seed_id):
        return [Finding(self.name, "registro_publico", "Sitio rutificador publica nombre, RUT y dirección",
                        seed_id, kind, url="https://rutificador-ejemplo.cl", source="rutificador-ejemplo.cl",
                        data={"direccion": "Calle Ejemplo 123, Concepción"},
                        exposed=["nombre", "rut", "direccion"])]
