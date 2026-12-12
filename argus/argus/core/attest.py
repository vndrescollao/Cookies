"""Atestación firmada entre módulos (ADR 0006): cómo una PYME sabe que la
solicitud viene de un titular verificado, sin compartir secretos.

Argus Personas firma cada solicitud con su clave PRIVADA Ed25519 (las
semillas verificadas del titular y el método de verificación van dentro).
Argus Empresas la valida con la clave PÚBLICA de Personas, publicada en
/.well-known/argus-attestation-key. Una PYME nunca puede fabricar
solicitudes, y una solicitud alterada en el camino deja de validar.

Las claves se generan la primera vez en data/keys/ (ignorado por git). La
PYME puede fijar la clave pública esperada con ARGUS_PERSONAS_PUBLIC_KEY
(ruta a un PEM); si no, en la demo usa la local.
"""
from __future__ import annotations

import base64
import json
import os
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from . import config

VERSION = "argus-attest-v1"


def _keys_dir() -> Path:
    return config.DB_PATH.parent / "keys"


def _private() -> Ed25519PrivateKey:
    path = _keys_dir() / "personas_ed25519.pem"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        key = Ed25519PrivateKey.generate()
        pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                serialization.NoEncryption())
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as fh:
            fh.write(pem)
    return serialization.load_pem_private_key(path.read_bytes(), password=None)


def public_pem() -> str:
    return _private().public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()


def _expected_public() -> Ed25519PublicKey:
    path = config.env("ARGUS_PERSONAS_PUBLIC_KEY")
    pem = Path(path).read_bytes() if path else public_pem().encode()
    return serialization.load_pem_public_key(pem)


def _body(payload: dict) -> bytes:
    return json.dumps({"v": VERSION, "p": payload}, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode()


def sign(payload: dict) -> str:
    return base64.b64encode(_private().sign(_body(payload))).decode()


def verify(payload: dict, signature: str | None) -> bool:
    if not signature:
        return False
    try:
        _expected_public().verify(base64.b64decode(signature), _body(payload))
        return True
    except (InvalidSignature, ValueError):
        return False
