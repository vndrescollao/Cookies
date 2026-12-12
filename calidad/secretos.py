#!/usr/bin/env python3
"""Busca secretos en los archivos versionados (o en los preparados, con --staged).

Patrones de llaves conocidas (Anthropic, OpenAI, GitHub, AWS, Google, Slack, Resend,
llaves privadas) y asignaciones del tipo CLAVE = "valor largo" en variables sensibles.
Si gitleaks está instalado, también lo corre. Uso: python calidad/secretos.py [--staged]
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]

PATRONES = {
    "llave Anthropic": r"sk-ant-[A-Za-z0-9_-]{20,}",
    "llave OpenAI": r"sk-(proj-)?[A-Za-z0-9]{32,}",
    "token GitHub": r"(ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,}",
    "llave AWS": r"AKIA[0-9A-Z]{16}",
    "llave Google": r"AIza[0-9A-Za-z_-]{35}",
    "token Slack": r"xox[abprs]-[A-Za-z0-9-]{10,}",
    "llave Resend": r"re_[A-Za-z0-9]{8,}_[A-Za-z0-9]{16,}",
    "llave privada": r"-----BEGIN ([A-Z ]+ )?PRIVATE KEY-----",
    "asignación de secreto": (
        r"(?i)\b[A-Z0-9_]*(API_KEY|SECRET|TOKEN|PASSWORD|PASSWD|PRIVATE_KEY|TICKET)[A-Z0-9_]*\s*[:=]\s*"
        r"[\"']?(?!\$\{|os\.|config\.|getenv|environ|None|null|tu_|<|xxx|changeme)[A-Za-z0-9_\-/+=]{16,}"
    ),
}
EXCLUIR = {"calidad/secretos.py"}


def archivos(staged: bool) -> list[str]:
    cmd = ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z"] if staged else ["git", "ls-files", "-z"]
    out = subprocess.run(cmd, cwd=RAIZ, capture_output=True, check=True).stdout.decode()
    return [p for p in out.split("\0") if p and p not in EXCLUIR]


def contenido(rel: str, staged: bool) -> str | None:
    try:
        if staged:
            datos = subprocess.run(["git", "show", f":{rel}"], cwd=RAIZ, capture_output=True, check=True).stdout
        else:
            datos = (RAIZ / rel).read_bytes()
        return datos.decode("utf-8")
    except (subprocess.CalledProcessError, OSError, UnicodeDecodeError):
        return None


def main() -> int:
    staged = "--staged" in sys.argv
    hallazgos = []
    regex = {k: re.compile(v) for k, v in PATRONES.items()}
    for rel in archivos(staged):
        nombre = Path(rel).name
        if nombre == ".env" or (nombre.startswith(".env") and nombre != ".env.example"):
            hallazgos.append(f"{rel}: archivo .env; nunca se sube")
            continue
        texto = contenido(rel, staged)
        if texto is None:
            continue
        for n, linea in enumerate(texto.splitlines(), 1):
            if "noqa: secreto" in linea:
                continue
            for tipo, rx in regex.items():
                if rx.search(linea):
                    hallazgos.append(f"{rel}:{n}: {tipo}")
                    break
    for h in hallazgos:
        print(f"SECRETO  {h}")
    codigo = 1 if hallazgos else 0
    if shutil.which("gitleaks"):
        args = ["gitleaks", "protect", "--staged", "-v"] if staged else ["gitleaks", "detect", "--no-git", "-v", "--source", "."]
        codigo |= subprocess.run(args, cwd=RAIZ).returncode
    if not hallazgos:
        print("Sin secretos detectados" + ("" if shutil.which("gitleaks") else " (gitleaks no instalado: solo patrones propios)."))
    else:
        print("\nSi es un falso positivo, agrega «# noqa: secreto» al final de la línea.")
    return codigo


if __name__ == "__main__":
    sys.exit(main())
