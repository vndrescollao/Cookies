#!/usr/bin/env python3
"""Verificación de calidad de Argus: lo mismo corre en el hook de pre-commit y en la revisión de cada PR.

  python calidad/verificar.py            todo el repo
  python calidad/verificar.py --rapido   lo que usa el hook (secretos solo en lo preparado)

Bloquea: secretos, datos reales, errores de Python (sintaxis, nombres indefinidos),
sintaxis JS del panel y pruebas rotas. No bloquea por estilo ni formato.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
ARGUS = RAIZ / "argus"
PY = sys.executable


def correr(nombre: str, cmd: list[str], cwd: Path = RAIZ) -> bool:
    print(f"\n── {nombre}")
    r = subprocess.run(cmd, cwd=cwd)
    print(f"   {'OK' if r.returncode == 0 else 'FALLA'}: {nombre}")
    return r.returncode == 0


def main() -> int:
    rapido = "--rapido" in sys.argv
    resultados: dict[str, bool | None] = {}
    resultados["secretos"] = correr("Secretos", [PY, "calidad/secretos.py"] + (["--staged"] if rapido else []))
    resultados["datos reales"] = correr("Datos reales", [PY, "calidad/datos_sinteticos.py"])

    if shutil.which("ruff"):
        # Solo errores que rompen: sintaxis, nombres indefinidos, imports rotos. El estilo no bloquea.
        resultados["ruff"] = correr("Ruff (errores)", ["ruff", "check", "--isolated", "--select", "E9,F63,F7,F82", "argus"])
    else:
        resultados["ruff"] = correr("Compilación Python", [PY, "-m", "compileall", "-q", "argus/argus", "argus/tests"])

    if shutil.which("node"):
        js = sorted(str(p.relative_to(RAIZ)) for p in (ARGUS / "web").rglob("*.js"))
        ok = all(subprocess.run(["node", "--check", f], cwd=RAIZ).returncode == 0 for f in js)
        print(f"\n── JS del panel\n   {'OK' if ok else 'FALLA'}: node --check en {len(js)} archivo(s)")
        resultados["js"] = ok
    else:
        print("\n── JS del panel\n   OMITIDO: node no está instalado")
        resultados["js"] = None

    resultados["pytest"] = correr("Pruebas (pytest)", [PY, "-m", "pytest", "-q", "-x", "--no-header"], cwd=ARGUS)

    print("\n══ Resumen")
    for k, v in resultados.items():
        print(f"   {'OK     ' if v else 'OMITIDO' if v is None else 'FALLA  '} {k}")
    fallos = [k for k, v in resultados.items() if v is False]
    if fallos:
        print(f"\nNo pasa: {', '.join(fallos)}. Corrige antes de subir (en emergencia: git commit --no-verify).")
        return 1
    print("\nTodo en verde (el estilo y el formato no se revisan).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
