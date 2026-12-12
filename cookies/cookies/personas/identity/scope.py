"""Alcance firmado: la lista de semillas verificadas que un escaneo puede usar.

La regla vive en el CÓDIGO, no en el prompt: cada herramienta llama a
`scope.require(kind, value)` antes de consultar una fuente. Si el valor no es
una semilla verificada, la consulta no se hace y queda en la bitácora.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from dataclasses import dataclass, field

from cookies.core import audit, config
from . import verified_seeds

TTL_SECONDS = 2 * 60 * 60  # el alcance vence en 2 horas


class ScopeError(PermissionError):
    pass


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _sig(body: str) -> str:
    return _b64(hmac.new(config.SECRET.encode(), body.encode(), hashlib.sha256).digest())


def issue() -> dict:
    seeds = [{"kind": s["kind"], "value": s["value"], "id": s["id"]} for s in verified_seeds()]
    if not seeds:
        raise ScopeError("No hay semillas verificadas: verifica al menos una antes de buscar")
    claims = {"seeds": seeds, "iat": int(time.time()), "exp": int(time.time()) + TTL_SECONDS}
    body = _b64(json.dumps(claims, ensure_ascii=False, sort_keys=True).encode())
    token = f"{body}.{_sig(body)}"
    audit.log("identidad", "alcance.emitido", seeds=[s["id"] for s in seeds], exp=claims["exp"])
    return {"scope_token": token, "seeds": seeds, "expires_at": claims["exp"]}


@dataclass
class Scope:
    seeds: list[dict]
    exp: int
    used: list[tuple[str, str]] = field(default_factory=list)

    def values(self, kind: str) -> list[str]:
        return [s["value"] for s in self.seeds if s["kind"] == kind]

    def allows(self, kind: str, value: str) -> bool:
        return value.lower() in {v.lower() for v in self.values(kind)}

    def require(self, kind: str, value: str, tool: str) -> None:
        if time.time() > self.exp:
            raise ScopeError("Alcance vencido")
        if not self.allows(kind, value):
            audit.log("guardia", "consulta.bloqueada", tool=tool, kind=kind)
            raise ScopeError(f"{tool}: «{value}» no es una semilla verificada")
        self.used.append((tool, kind))


def parse(token: str) -> Scope:
    try:
        body, sig = token.split(".", 1)
    except ValueError as exc:
        raise ScopeError("Alcance mal formado") from exc
    if not hmac.compare_digest(sig, _sig(body)):
        raise ScopeError("Firma del alcance inválida")
    claims = json.loads(_unb64(body))
    if time.time() > claims["exp"]:
        raise ScopeError("Alcance vencido")
    return Scope(seeds=claims["seeds"], exp=claims["exp"])
