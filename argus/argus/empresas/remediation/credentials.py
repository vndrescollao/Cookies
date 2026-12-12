"""Credencial de ESCRITURA, separada de la de lectura (ADR 0002).

La conexión que usa Argus para descubrir es de solo lectura. Para aplicar
una remediación hace falta otra credencial, con permisos acotados (UPDATE y
DELETE sobre las tablas afectadas), que la PYME entrega por una variable de
entorno cuyo NOMBRE queda en la conexión. El valor nunca se guarda en la base
de Argus ni pasa por la bitácora. En SQLite (la demo) la escritura es el
mismo archivo abierto sin `mode=ro`.
"""
from __future__ import annotations

import os
import re


class CredentialError(RuntimeError):
    pass


ENV_NAME = re.compile(r"^ARGUS_WRITE_[A-Z0-9_]{1,40}$")


def write_url(connection: dict) -> str:
    if connection["type"] == "sqlite":
        target = connection["target"]
        return target if target.startswith("sqlite") else f"sqlite:///{target}"
    if connection["type"] not in {"postgres", "mysql"}:
        raise CredentialError("Los archivos CSV/Excel no se modifican: exporta los cambios desde tu sistema")
    name = connection.get("write_env") or ""
    if not ENV_NAME.match(name):
        raise CredentialError("Esta conexión no tiene credencial de escritura. Define una variable "
                              "ARGUS_WRITE_<NOMBRE> con la URL de un usuario con permisos acotados y asóciala.")
    url = os.environ.get(name)
    if not url:
        raise CredentialError(f"La variable {name} no está definida en el entorno del servidor")
    return url
