"""Atestación firmada: cómo una PYME sabe que la solicitud viene del titular real.

Cookies Personas firma la solicitud con las semillas que el titular verificó
(correo, RUT...) y el método de verificación. Cookies Empresas comprueba la
firma antes de actuar. En la demo ambos lados comparten COOKIES_SECRET; en
producción, Personas firma con una clave privada y la PYME valida con la pública.
"""
from __future__ import annotations

import hashlib
import hmac
import json

from . import config


def _body(payload: dict) -> bytes:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True).encode()


def sign(payload: dict) -> str:
    return hmac.new(config.SECRET.encode(), _body(payload), hashlib.sha256).hexdigest()


def verify(payload: dict, signature: str) -> bool:
    return hmac.compare_digest(sign(payload), signature or "")
