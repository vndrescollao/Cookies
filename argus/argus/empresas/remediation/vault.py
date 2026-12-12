"""Bóveda de deshacer: imágenes previas y posteriores de las filas, CIFRADAS.

Las imágenes previas son datos personales (a veces de salud): se cifran con
AES-256-GCM antes de guardarse, la bitácora solo registra su huella SHA-256 y
la cantidad de filas, y se borran al vencer la retención. Borrar la entrada
de la bóveda equivale a borrado criptográfico del deshacer.

Clave: ARGUS_UNDO_KEY (64 caracteres hex). Si falta, se deriva de
ARGUS_SECRET con HKDF y se avisa: sirve para la demo, no para producción.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
from datetime import datetime, timedelta, timezone

from argus.core import config, db

from .engine import decode_rows, encode_rows

log = logging.getLogger("argus.empresas.vault")
SCHEMA = """CREATE TABLE IF NOT EXISTS emp_undo (
  action_id TEXT PRIMARY KEY, nonce BLOB NOT NULL, blob BLOB NOT NULL, digest TEXT NOT NULL,
  rows INTEGER NOT NULL, created_at TEXT NOT NULL, expires_at TEXT NOT NULL)"""


class VaultError(RuntimeError):
    pass


def _key() -> bytes:
    raw = config.env("ARGUS_UNDO_KEY")
    if raw:
        key = bytes.fromhex(raw)
        if len(key) != 32:
            raise VaultError("ARGUS_UNDO_KEY debe tener 64 caracteres hex (32 bytes)")
        return key
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF

    log.warning("ARGUS_UNDO_KEY no está definida: se deriva de ARGUS_SECRET (solo demo)")
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=b"argus-undo-v1", info=b"undo").derive(
        config.SECRET.encode())


def _aead():
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    return AESGCM(_key())


def put(action_id: str, before: list[dict], after: list[dict]) -> dict:
    db.execute(SCHEMA)
    plain = json.dumps({"before": encode_rows(before), "after": encode_rows(after)},
                       ensure_ascii=False, sort_keys=True).encode()
    nonce = os.urandom(12)
    blob = _aead().encrypt(nonce, plain, action_id.encode())  # el id va como dato asociado
    now = datetime.now(timezone.utc)
    meta = {"digest": hashlib.sha256(plain).hexdigest(), "rows": len(before),
            "expires_at": (now + timedelta(days=config.UNDO_RETENTION_DAYS)).isoformat(timespec="seconds")}
    db.execute("INSERT OR REPLACE INTO emp_undo VALUES (?,?,?,?,?,?,?)",
               (action_id, nonce, blob, meta["digest"], meta["rows"], now.isoformat(timespec="seconds"),
                meta["expires_at"]))
    return meta


def get(action_id: str) -> tuple[list[dict], list[dict]]:
    db.execute(SCHEMA)
    r = db.one("SELECT nonce, blob, digest FROM emp_undo WHERE action_id=?", (action_id,))
    if not r:
        raise VaultError("No hay deshacer guardado para esta acción (o ya venció)")
    plain = _aead().decrypt(r["nonce"], r["blob"], action_id.encode())
    if hashlib.sha256(plain).hexdigest() != r["digest"]:
        raise VaultError("La imagen guardada no coincide con su huella")
    data = json.loads(plain)
    return decode_rows(data["before"]), decode_rows(data["after"])


def drop(action_id: str) -> None:
    db.execute(SCHEMA)
    db.execute("DELETE FROM emp_undo WHERE action_id=?", (action_id,))


def purge_expired() -> int:
    db.execute(SCHEMA)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    return db.execute("DELETE FROM emp_undo WHERE expires_at < ?", (now,)).rowcount
