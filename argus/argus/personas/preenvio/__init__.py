"""Antes de enviar: qué se puede deducir de un mensaje aunque no tenga nombre ni RUT.

Responde la pregunta del jurado del track 01: un texto sin identificadores directos
puede identificar a su autor por COMBINACIÓN de atributos (comuna, ocupación, edad,
enfermedad, origen). Este módulo:

  1. detecta los atributos deducibles: reglas deterministas siempre, y un modelo
     LOCAL para lo implícito si está configurado (rol «inferencia», ADR 0012);
  2. mide el riesgo de reidentificación como el tamaño esperado del grupo que
     comparte todos esos atributos (k, anonimato estimado);
  3. cruza los atributos con la exposición pública del propio Titular (sus
     Hallazgos), porque lo que ya está publicado se puede vincular;
  4. propone la reescritura MÍNIMA que lleva k sobre el umbral, generalizando
     primero lo que menos cambia el sentido de la pregunta (la enfermedad, que
     suele ser el motivo de la consulta, se generaliza al final).

Interfaz:

    analyze(texto, k_objetivo=None, hallazgos=None) -> dict

El texto nunca se guarda ni se escribe en la bitácora (ADR 0013).
"""
from __future__ import annotations

from .analysis import analyze

__all__ = ["analyze"]
