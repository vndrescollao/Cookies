"""Operaciones de remediación: un álgebra cerrada, no SQL libre (ADR 0003).

Cada Operación sabe tres cosas: qué filas toca (su predicado), qué columnas
cambia y cómo se ve antes y después. Con eso el motor puede ENSAYARLA,
capturar IMÁGENES PREVIAS de las filas y construir su INVERSA. Un SQL
arbitrario no permite ninguna de las tres con garantías, por eso no existe.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Literal

OpKind = Literal["enmascarar", "anular", "suprimir", "mover"]


@dataclass(frozen=True)
class Predicate:
    """Qué filas toca una operación. `column = value` (sin distinguir mayúsculas)
    o, si value es None, todas las filas donde `column` no es nula."""

    column: str
    value: str | None = None

    def describe(self) -> str:
        return f"{self.column} = '{self.value}'" if self.value is not None else f"{self.column} no es nula"


@dataclass(frozen=True)
class Operation:
    kind: OpKind
    table: str
    where: Predicate
    columns: tuple[str, ...] = field(default_factory=tuple)
    keep_last: int = 4  # enmascarar: dígitos que se conservan
    target_table: str | None = None  # mover: tabla restringida de destino

    def __post_init__(self) -> None:
        if self.kind in {"enmascarar", "anular", "mover"} and not self.columns:
            raise ValueError(f"La operación «{self.kind}» necesita columnas")
        if self.kind == "mover" and (len(self.columns) != 1 or not self.target_table):
            raise ValueError("«mover» lleva una columna y una tabla de destino")
        if self.kind == "suprimir" and self.columns:
            raise ValueError("«suprimir» borra filas completas; no lleva columnas")

    @property
    def changes_structure(self) -> bool:
        """True si crea tablas (DDL). En MySQL el DDL no se puede deshacer con ROLLBACK."""
        return self.kind == "mover"

    def describe(self) -> str:
        cols = ", ".join(self.columns)
        return {
            "enmascarar": f"Enmascarar {self.table}.{cols} (conserva los últimos {self.keep_last}) donde {self.where.describe()}",
            "anular": f"Dejar en blanco {self.table}.[{cols}] donde {self.where.describe()}",
            "suprimir": f"Eliminar filas de {self.table} donde {self.where.describe()}",
            "mover": f"Mover {self.table}.{cols} a {self.target_table} (acceso restringido) y dejarla en blanco",
        }[self.kind]

    def to_dict(self) -> dict:
        d = asdict(self)
        d["columns"] = list(self.columns)
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "Operation":
        return cls(kind=d["kind"], table=d["table"], where=Predicate(**d["where"]),
                   columns=tuple(d.get("columns") or ()), keep_last=d.get("keep_last", 4),
                   target_table=d.get("target_table"))
