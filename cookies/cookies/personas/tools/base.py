from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import shutil
import tempfile
from dataclasses import asdict, dataclass, field
from typing import Any

from cookies.core import audit, config
from cookies.personas.identity.scope import Scope, ScopeError

log = logging.getLogger("cookies.tools")

# Tiempo máximo por herramienta. Medido a ojo en la hackatón; ajústalo si tu red es lenta.
TIMEOUT_API_S = 15
TIMEOUT_CLI_S = 120
MAX_TEXT = 400


def clip(x: Any, n: int = MAX_TEXT) -> str:
    s = "" if x is None else str(x)
    s = " ".join(s.split())
    return s if len(s) <= n else s[: n - 1] + "…"


@dataclass
class Finding:
    tool: str
    category: str  # cuenta | mencion | filtracion | registro_publico | perfil
    title: str
    seed_id: str
    seed_kind: str
    url: str = ""
    source: str = ""  # dominio o sitio
    data: dict = field(default_factory=dict)  # atributos expuestos: dirección, cargo, foto…
    exposed: list[str] = field(default_factory=list)  # tipos de dato expuestos
    demo: bool = False
    id: str = ""
    confidence: float | None = None  # lo llena el agente de resolución
    is_me: bool | None = None
    reason: str = ""

    def __post_init__(self) -> None:
        self.title = clip(self.title, 160)
        self.url = clip(self.url, 500)
        if self.demo and not self.title.startswith("[DEMO]"):
            self.title = "[DEMO] " + self.title
        if not self.id:
            h = hashlib.sha256(f"{self.tool}|{self.seed_id}|{self.url}|{self.title}".encode())
            self.id = h.hexdigest()[:12]

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ToolResult:
    tool: str
    status: str  # ok | demo | omitida | bloqueada | error
    findings: list[Finding] = field(default_factory=list)
    reason: str = ""


class Tool:
    """Interfaz común. Subclases implementan `available()` y `query()`."""

    name: str = "tool"
    label: str = ""
    kinds: set[str] = set()
    agent: str = "web"  # qué agente recolector la usa
    kind_of_source: str = "api"  # api | cli
    url_info: str = ""

    def available(self) -> tuple[bool, str]:
        return True, ""

    async def query(self, kind: str, value: str, seed_id: str) -> list[Finding]:
        raise NotImplementedError

    def demo(self, kind: str, value: str, seed_id: str) -> list[Finding]:
        return []

    async def run(self, scope: Scope, seed: dict) -> ToolResult:
        kind, value, seed_id = seed["kind"], seed["value"], seed["id"]
        try:
            scope.require(kind, value, self.name)  # la regla dura, en código
        except ScopeError as exc:
            return ToolResult(self.name, "bloqueada", reason=str(exc))

        ok, why = self.available()
        if not ok:
            if config.DEMO_MODE:
                found = self.demo(kind, value, seed_id)
                for f in found:
                    f.demo = True
                    f.__post_init__()
                audit.log(self.name, "consulta.demo", seed=seed_id, motivo=why, hallazgos=len(found))
                return ToolResult(self.name, "demo", found, reason=why)
            return ToolResult(self.name, "omitida", reason=why)

        try:
            timeout = TIMEOUT_CLI_S if self.kind_of_source == "cli" else TIMEOUT_API_S * 2
            found = await asyncio.wait_for(self.query(kind, value, seed_id), timeout=timeout)
        except asyncio.TimeoutError:
            audit.log(self.name, "consulta.timeout", seed=seed_id)
            return ToolResult(self.name, "error", reason="tiempo agotado")
        except Exception as exc:  # una herramienta rota no tumba el escaneo
            log.exception("Herramienta %s falló", self.name)
            audit.log(self.name, "consulta.error", seed=seed_id, error=clip(exc, 200))
            return ToolResult(self.name, "error", reason=clip(exc, 200))
        audit.log(self.name, "consulta.ok", seed=seed_id, hallazgos=len(found))
        return ToolResult(self.name, "ok", found)


class CliTool(Tool):
    """Envuelve un programa de línea de órdenes (Holehe, Maigret, Sherlock…)."""

    kind_of_source = "cli"
    binary: str = ""
    pip_name: str = ""

    def available(self) -> tuple[bool, str]:
        if shutil.which(self.binary):
            return True, ""
        return False, f"{self.binary} no está instalado (pip install {self.pip_name or self.binary})"

    async def exec(self, *args: str, timeout: int = TIMEOUT_CLI_S, cwd: str | None = None) -> str:
        # Sin shell: la semilla va como argumento, nunca se interpola en un comando.
        env = {k: v for k, v in os.environ.items() if not k.endswith(("_API_KEY", "_SECRET", "_TOKEN"))}
        proc = await asyncio.create_subprocess_exec(
            shutil.which(self.binary) or self.binary, *args,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT, cwd=cwd, env=env,
        )
        try:
            out, _ = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        except asyncio.TimeoutError:
            proc.kill()
            raise
        return out.decode(errors="replace")

    @staticmethod
    def tmpdir() -> str:
        return tempfile.mkdtemp(prefix="cookies-")

    @staticmethod
    def read_json(path: str) -> Any:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
