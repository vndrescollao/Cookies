"""API de «Antes de enviar» (prefijo /preenvio) y de los perfiles ficticios."""
from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from argus.core import config, db
from argus.personas import preenvio
from argus.personas.tools import simulated

router = APIRouter()


class TextoIn(BaseModel):
    texto: str = Field(..., max_length=4000)
    k_objetivo: float | None = Field(None, ge=2, le=1_000_000)
    scan_id: str | None = None  # para cruzar con la exposición pública del Titular


@router.post("/preenvio/analizar")
def analizar(body: TextoIn):
    """Revisa un mensaje ANTES de enviarlo. El texto no se guarda."""
    hallazgos = None
    if body.scan_id:
        rows = db.all_rows("SELECT data FROM findings WHERE scan_id=?", (body.scan_id,))
        if not rows and not db.one("SELECT id FROM scans WHERE id=?", (body.scan_id,)):
            raise HTTPException(404, "Escaneo no encontrado")
        hallazgos = [json.loads(r["data"]) for r in rows]
    return preenvio.analyze(body.texto, body.k_objetivo, hallazgos)


@router.get("/perfiles")
def perfiles():
    """Perfiles ficticios cargados (solo con fuentes simuladas)."""
    if config.FUENTES != "simuladas":
        return {"fuentes": config.FUENTES, "perfiles": []}
    return {"fuentes": config.FUENTES, "perfiles": simulated.summary()}
