"""Descubrimiento en tres capas, de la más barata y segura a la más flexible:

1. REGLAS EXACTAS (sin falsos positivos que importen): RUT con dígito
   verificador módulo 11, tarjetas con Luhn, correos, teléfonos chilenos,
   y pistas por nombre de columna (nombre, dirección, nacimiento...).
2. PRESIDIO (opcional, `pip install presidio-analyzer`): entidades en texto
   libre (personas, lugares, fechas).
3. CLAUDE, solo para lo AMBIGUO: columnas de texto libre (observaciones,
   notas) donde pueden esconderse datos sensibles: salud, religión, etc.
   Antes de enviarle muestras, los identificadores ya detectados se ENMASCARAN.
"""
from __future__ import annotations

import re

from cookies.core.chile import RUT_RE, luhn_ok, valid_rut

EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE_RE = re.compile(r"(?:\+?56\s?)?9\s?\d{4}\s?\d{4}\b")
CARD_RE = re.compile(r"\b(?:\d[ -]?){13,19}\b")

# Categorías y si son SENSIBLES según la Ley 21.719 (art. 2: salud, perfil
# biológico, vida sexual, origen étnico, ideología, afiliación sindical,
# creencias religiosas, datos biométricos...).
CATEGORIES = {
    "rut": ("Identificador (RUT)", False),
    "nombre": ("Nombre", False),
    "email": ("Correo", False),
    "telefono": ("Teléfono", False),
    "direccion": ("Dirección", False),
    "fecha_nacimiento": ("Fecha de nacimiento", False),
    "tarjeta": ("Tarjeta de pago", False),
    "financiero": ("Dato financiero", False),
    "salud": ("Salud", True),
    "vida_sexual": ("Vida u orientación sexual", True),
    "religion": ("Creencias religiosas o filosóficas", True),
    "etnia": ("Origen étnico o racial", True),
    "ideologia": ("Opinión política o sindical", True),
    "biometrico": ("Biométrico", True),
    "menor_edad": ("Datos de niños, niñas y adolescentes", True),
}

NAME_HINTS = {
    "rut": ("rut", "run", "documento"),
    "nombre": ("nombre", "apellido", "name"),
    "email": ("email", "correo", "mail"),
    "telefono": ("telefono", "fono", "celular", "phone", "movil"),
    "direccion": ("direccion", "domicilio", "address", "calle"),
    "fecha_nacimiento": ("nacimiento", "birth", "fnac"),
    "tarjeta": ("tarjeta", "card"),
    "financiero": ("cuenta", "banco", "sueldo", "renta", "deuda"),
    "salud": ("diagnostico", "alergia", "enfermedad", "medicamento", "prevision", "isapre"),
}
FREE_TEXT_HINTS = ("observacion", "nota", "comentario", "detalle", "descripcion", "anamnesis", "glosa")

# Señales baratas de salud en texto libre (la LLM confirma y encuentra el resto)
HEALTH_WORDS = re.compile(
    r"\b(diab[eé]tic\w*|hipertens\w*|embaraz\w*|vih|sida|depresi[oó]n|ansiedad|c[aá]ncer|"
    r"epilep\w*|alergi\w*|anticoagul\w*|sertralina|insulina|quimioterapia|psiqui\w*)\b", re.I)


def mask(text: str) -> str:
    """Enmascara identificadores exactos antes de mandar texto a un LLM."""
    t = EMAIL_RE.sub("[CORREO]", str(text))
    t = RUT_RE.sub(lambda m: "[RUT]" if valid_rut(f"{m.group(1)}-{m.group(2)}") else m.group(0), t)
    t = CARD_RE.sub(lambda m: "[TARJETA]" if luhn_ok(m.group(0)) else m.group(0), t)
    return PHONE_RE.sub("[TELEFONO]", t)


def exact(values: list) -> dict[str, int]:
    """Cuenta valores que cumplen cada regla exacta."""
    hits = {"rut": 0, "email": 0, "telefono": 0, "tarjeta": 0, "salud": 0}
    for v in values:
        s = str(v)
        for m in RUT_RE.finditer(s):
            if valid_rut(f"{m.group(1)}-{m.group(2)}"):
                hits["rut"] += 1
                break
        if EMAIL_RE.search(s):
            hits["email"] += 1
        if PHONE_RE.search(s):
            hits["telefono"] += 1
        if any(luhn_ok(m.group(0)) for m in CARD_RE.finditer(s)):
            hits["tarjeta"] += 1
        if HEALTH_WORDS.search(s):
            hits["salud"] += 1
    return {k: v for k, v in hits.items() if v}


def by_name(column: str) -> list[str]:
    c = column.lower()
    return [cat for cat, hints in NAME_HINTS.items() if any(h in c for h in hints)]


def is_free_text(column: str, values: list) -> bool:
    if any(h in column.lower() for h in FREE_TEXT_HINTS):
        return True
    strs = [str(v) for v in values if isinstance(v, str)]
    return bool(strs) and sum(len(s) for s in strs) / len(strs) > 40


def presidio(values: list) -> dict[str, int]:
    try:
        from presidio_analyzer import AnalyzerEngine
    except ImportError:
        return {}
    engine = AnalyzerEngine()  # requiere un modelo spaCy; ver README
    hits: dict[str, int] = {}
    mapping = {"PERSON": "nombre", "LOCATION": "direccion", "DATE_TIME": "fecha_nacimiento"}
    for v in values[:50]:
        for r in engine.analyze(text=str(v), language="en"):
            cat = mapping.get(r.entity_type)
            if cat and r.score >= 0.6:
                hits[cat] = hits.get(cat, 0) + 1
    return hits
