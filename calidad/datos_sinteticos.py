#!/usr/bin/env python3
"""Revisa que no entren datos personales reales al repo (bases Hackaconce 11.1).

Falla si encuentra, en los archivos versionados:
  - un RUT con dígito verificador válido fuera del rango sintético (45 a 49 millones) y de la lista;
  - un correo en un dominio de correo personal (gmail, hotmail, outlook, etc.);
  - un archivo de base de datos, respaldo, planilla o llave (.db, .sqlite, .xlsx, .csv, .pem, .env...);
    las planillas solo se aceptan en las carpetas de ejemplos sintéticos (CARPETAS_EJEMPLOS).
Avisa (sin fallar) por teléfonos móviles chilenos que no tengan pinta de ficticios.

Si un dato es sintético y aun así salta, agrégalo a calidad/datos-sinteticos.txt.
Uso: python calidad/datos_sinteticos.py   (desde la raíz del repo)
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
PERMITIDOS = RAIZ / "calidad" / "datos-sinteticos.txt"

RUT = re.compile(r"(?<![\d.])(\d{1,2}\.?\d{3}\.?\d{3})-([\dkK])(?![\w])")
CORREO = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+\.)*([A-Za-z0-9-]+\.[A-Za-z]{2,})")
MOVIL = re.compile(r"\+?56\s?9\s?\d{4}\s?\d{4}")
DOMINIOS_PERSONALES = {
    "gmail.com", "googlemail.com", "hotmail.com", "hotmail.cl", "outlook.com", "outlook.cl",
    "live.com", "live.cl", "yahoo.com", "yahoo.es", "yahoo.cl", "icloud.com", "me.com",
    "protonmail.com", "proton.me", "msn.com", "aol.com",
}
EXT_PROHIBIDAS = {
    ".db", ".sqlite", ".sqlite3", ".xlsx", ".xls", ".csv", ".parquet", ".dump", ".bak",
    ".pem", ".key", ".p12", ".pfx", ".env",
}
# Rango de RUN sintéticos del proyecto: 45 a 49 millones, fuera de los asignados hoy.
RANGO_SINTETICO = (45_000_000, 49_999_999)
# Carpetas de ejemplos sintéticos donde sí se permiten planillas (.csv, .xlsx).
CARPETAS_EJEMPLOS = ("argus/web/ejemplos/", "argus/tests/fixtures/")
EXT_PLANILLA = {".csv", ".xlsx", ".xls"}
# Prefijos de móvil que el proyecto usa como ficticios.
MOVIL_FICTICIO = ("9000", "9111", "91234")


def dv(cuerpo: str) -> str:
    suma, factor = 0, 2
    for c in reversed(cuerpo):
        suma += int(c) * factor
        factor = 2 if factor == 7 else factor + 1
    r = 11 - suma % 11
    return {11: "0", 10: "K"}.get(r, str(r))


def permitidos() -> set[str]:
    if not PERMITIDOS.exists():
        return set()
    out = set()
    for linea in PERMITIDOS.read_text(encoding="utf-8").splitlines():
        linea = linea.split("#", 1)[0].strip()
        if linea:
            out.add(linea.replace(".", "").upper())
    return out


def archivos() -> list[Path]:
    salida = subprocess.run(
        ["git", "ls-files", "-z"], cwd=RAIZ, capture_output=True, check=True
    ).stdout.decode()
    return [RAIZ / p for p in salida.split("\0") if p]


def main() -> int:
    ok_lista = permitidos()
    errores: list[str] = []
    avisos: list[str] = []
    for ruta in archivos():
        rel = ruta.relative_to(RAIZ).as_posix()
        if rel == "calidad/datos-sinteticos.txt" or not ruta.is_file():
            continue
        nombre = ruta.name.lower()
        en_ejemplos = rel.startswith(CARPETAS_EJEMPLOS) and ruta.suffix.lower() in EXT_PLANILLA
        if (ruta.suffix.lower() in EXT_PROHIBIDAS and not en_ejemplos) or (nombre.startswith(".env") and nombre != ".env.example"):
            errores.append(f"{rel}: archivo de datos, respaldo o llave; no se versiona")
            continue
        try:
            texto = ruta.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for n, linea in enumerate(texto.splitlines(), 1):
            for m in RUT.finditer(linea):
                cuerpo = m.group(1).replace(".", "")
                rut = f"{cuerpo}-{m.group(2).upper()}"
                sintetico = RANGO_SINTETICO[0] <= int(cuerpo) <= RANGO_SINTETICO[1]
                if dv(cuerpo) == m.group(2).upper() and rut not in ok_lista and not sintetico:
                    errores.append(f"{rel}:{n}: RUT válido {m.group(0)} (si es sintético, agrégalo a calidad/datos-sinteticos.txt)")
            for m in CORREO.finditer(linea):
                if m.group(2).lower() in DOMINIOS_PERSONALES and m.group(0).lower() not in ok_lista:
                    errores.append(f"{rel}:{n}: correo personal {m.group(0)} (usa @ejemplo.cl)")
            for m in MOVIL.finditer(linea):
                digitos = re.sub(r"\D", "", m.group(0))[2:]
                if not digitos.startswith(MOVIL_FICTICIO):
                    avisos.append(f"{rel}:{n}: móvil {m.group(0)}: confirma que es ficticio")
    for a in avisos:
        print(f"AVISO    {a}")
    for e in errores:
        print(f"DATO     {e}")
    if errores:
        print(f"\n{len(errores)} posible(s) dato(s) real(es). Las bases prohíben datos reales: usa datos sintéticos.")
        return 1
    print(f"Sin datos reales detectados ({len(avisos)} aviso(s)).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
