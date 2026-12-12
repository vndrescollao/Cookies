"""Capa 6 · Plantillas legales y plazos para pedir la eliminación.

Base legal hoy: Ley 19.628 (art. 12, derecho a eliminación o bloqueo; art. 16,
si el responsable no responde en 2 días hábiles se puede recurrir al juez).
Desde el 15-oct-2027 rige la Ley 21.719 (derecho de supresión y reclamo ante
la Agencia de Protección de Datos Personales; postergada por la Ley 21.855).
Los textos son borradores para la demo: no reemplazan asesoría legal.
"""
from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
from string import Template

TEMPLATES = Path(__file__).parent / "plantillas"

# Artículos que respaldan cada plantilla (ids de core/leyes/corpus.json, ADR 0018)
CITAS = {"ley19628_eliminacion.txt": ["L19628-A12", "L19628-A16", "L19628-2027-A7"],
         "desindexacion_google.txt": ["L19628-A12"]}

# Clasificación por categoría y fuente
PUBLIC_REGISTRIES = {"pjud", "mercado_publico"}
ACCOUNT_TOOLS = {"holehe", "ignorant", "maigret", "sherlock"}


def classify(f: dict) -> dict:
    """borrable | desindexable | publico_legitimo | cuenta_propia | filtracion"""
    if f["category"] == "filtracion":
        return {"clase": "filtracion", "accion": "No se puede borrar de la filtración: cambia la "
                "contraseña, activa doble factor y vigila tus cuentas.", "plantilla": None}
    if f["tool"] in PUBLIC_REGISTRIES:
        return {"clase": "publico_legitimo", "accion": "Registro público con base legal: no se borra, "
                "pero puedes pedir a Google que desindexe las copias en otros sitios.",
                "plantilla": "desindexacion_google.txt"}
    if f["tool"] in ACCOUNT_TOOLS or f["category"] == "cuenta":
        return {"clase": "cuenta_propia", "accion": "Es una cuenta tuya: ciérrala tú o pide su "
                "eliminación al servicio.", "plantilla": "ley19628_eliminacion.txt"}
    if f["tool"] == "rutificador":
        return {"clase": "borrable", "accion": "Sitio que republica tus datos sin base legal: "
                "solicita la eliminación (Ley 19.628 art. 12).", "plantilla": "ley19628_eliminacion.txt"}
    return {"clase": "borrable", "accion": "Pide al sitio que elimine tus datos y, si no responde, "
            "la desindexación en Google.", "plantilla": "ley19628_eliminacion.txt"}


def add_business_days(start: date, n: int) -> date:
    d = start
    while n > 0:
        d += timedelta(days=1)
        if d.weekday() < 5:  # feriados chilenos: fase siguiente
            n -= 1
    return d


def deadlines(sent: date) -> list[dict]:
    return [
        {"norma": "Ley 19.628 art. 16", "vence": add_business_days(sent, 2).isoformat(), "cita": "L19628-A16",
         "si_no_responde": "Recurso de habeas data ante el juez de letras civil."},
        {"norma": "Ley 21.719 (desde 15-oct-2027)", "vence": None, "cita": "L19628-2027-A11",
         "si_no_responde": "Reclamo ante la Agencia de Protección de Datos Personales."},
    ]


def render(template: str, **fields: str) -> str:
    text = (TEMPLATES / template).read_text(encoding="utf-8")
    return Template(text).safe_substitute(**fields)
