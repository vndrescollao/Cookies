"""Presupuesto de una Tarea (ADR 0017): tiempo total, llamadas al modelo y a herramientas.

Una búsqueda no puede trabajar para siempre. El Presupuesto se crea al iniciar la Tarea y todos
los pasos lo consultan antes de gastar:

  * `take_tool()` / `take_llm()` reservan una llamada; devuelven False si ya no queda, y
    entonces el paso se omite y queda anotado por qué;
  * `remaining()` dice cuántos segundos quedan; se le pasa al modelo en el prompt y se usa como
    plazo de cada fase;
  * `cut(motivo)` registra un corte; la Tarea termina con lo que alcanzó a reunir.

El resultado (`to_dict`) se guarda con la Tarea y se muestra en el panel: tiempo usado,
herramientas usadas, llamadas al modelo y si hubo corte.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field

from . import config


@dataclass
class Budget:
    seconds: float = field(default_factory=lambda: config.PRESUPUESTO_S)
    max_llm: int = field(default_factory=lambda: config.PRESUPUESTO_LLM)
    max_tools: int = field(default_factory=lambda: config.PRESUPUESTO_HERRAMIENTAS)
    started: float = field(default_factory=time.monotonic)
    llm_used: int = 0
    tools_used: list[str] = field(default_factory=list)
    skipped: list[dict] = field(default_factory=list)
    cuts: list[str] = field(default_factory=list)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def elapsed(self) -> float:
        return time.monotonic() - self.started

    def remaining(self) -> float:
        return max(0.0, self.seconds - self.elapsed())

    def exhausted(self) -> bool:
        return self.remaining() <= 0

    def take_tool(self, name: str) -> bool:
        with self._lock:
            if self.exhausted():
                self._skip(name, "tiempo")
                return False
            if len(self.tools_used) >= self.max_tools:
                self._skip(name, "herramientas")
                return False
            self.tools_used.append(name)
            return True

    def take_llm(self, role: str, min_seconds: float = 5) -> bool:
        """Reserva una llamada al modelo si quedan llamadas y al menos `min_seconds`."""
        with self._lock:
            if self.remaining() < min_seconds:
                self._skip(f"llm:{role}", "tiempo")
                return False
            if self.llm_used >= self.max_llm:
                self._skip(f"llm:{role}", "llm")
                return False
            self.llm_used += 1
            return True

    def _skip(self, what: str, why: str) -> None:
        self.skipped.append({"paso": what, "motivo": why})
        if why not in self.cuts:
            self.cuts.append(why)

    def cut(self, why: str) -> None:
        with self._lock:
            if why not in self.cuts:
                self.cuts.append(why)

    def for_prompt(self) -> dict:
        """Lo que el modelo sabe de su presupuesto."""
        return {"segundos_restantes": int(self.remaining()), "segundos_totales": int(self.seconds),
                "llamadas_al_modelo_restantes": max(0, self.max_llm - self.llm_used),
                "instruccion": "Responde en una sola pasada y dentro de este tiempo. Si no alcanzas a revisar "
                               "todo, decide lo seguro y marca el resto con confianza baja."}

    def to_dict(self) -> dict:
        return {"limite_s": self.seconds, "usado_s": round(self.elapsed(), 1),
                "herramientas": {"usadas": len(self.tools_used), "max": self.max_tools,
                                 "nombres": sorted(set(self.tools_used))},
                "llm": {"usadas": self.llm_used, "max": self.max_llm},
                "corte": bool(self.cuts), "motivos_corte": list(self.cuts), "omitidos": self.skipped[:50]}
