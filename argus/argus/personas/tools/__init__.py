"""Capa de herramientas OSINT (el «set de manos» de los agentes).

Mismo patrón que Zodiac con Strix y artex: cada herramienta externa (API o
programa de código abierto) se envuelve con una interfaz común:

  * declara qué tipos de semilla acepta (correo, teléfono, usuario, RUT, nombre);
  * antes de consultar, valida el ALCANCE FIRMADO (scope.require): solo
    recibe semillas verificadas, nunca datos de un tercero;
  * corre con tiempo máximo; si falla o no está instalada, queda «omitida»
    con su motivo y el escaneo sigue (cobertura visible en el panel);
  * su salida es dato no confiable: se toma solo lo conocido, con largos
    acotados, y se traduce a `Finding` normalizado para el grafo.

Dos adaptadores detrás de la misma interfaz (ADR 0011), elegidos con ARGUS_FUENTES:
  * simuladas (por defecto): ninguna red ni subproceso; los Hallazgos salen de
    Perfiles ficticios deterministas y llevan la marca [SIMULADO];
  * reales: cada herramienta consulta su fuente; sin clave o sin el programa
    instalado queda «omitida», nunca se rellena con datos inventados.
"""
from .base import Finding, Tool, ToolResult
from .registry import REGISTRY, by_kind, status

__all__ = ["Finding", "Tool", "ToolResult", "REGISTRY", "by_kind", "status"]
