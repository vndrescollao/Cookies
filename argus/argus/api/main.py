"""API de Argus (FastAPI). Arranca con:  uvicorn argus.api.main:app --reload"""
from __future__ import annotations

import asyncio
import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from argus.core import audit, config, db, llm
from argus.personas import identity
from argus.personas import graph as graphmod
from argus.personas.agents import analyst, bus, orchestrator, takedown
from argus.personas.identity import scope as scopemod
from argus.personas.tools import status as tools_status
from . import canales as canales_api
from . import empresas as empresas_api
from . import oauth
from . import preenvio as preenvio_api

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
WEB = Path(__file__).resolve().parents[2] / "web"

@asynccontextmanager
async def lifespan(_app):
    db.conn()
    from argus.empresas import remediation

    remediation.purge_expired()
    audit.log("sistema", "servidor.iniciado", demo=config.DEMO_MODE, llm=llm.describe(),
              fuentes=config.FUENTES,
              llm_roles={r["rol"]: r["proveedor"] for r in llm.policy()})
    yield


app = FastAPI(title="Argus", version="0.1.0", lifespan=lifespan,
              description="Mapea tu exposición en la web y persigue su eliminación.")
app.include_router(oauth.router)
app.include_router(empresas_api.router)
app.include_router(preenvio_api.router)
app.include_router(canales_api.router)
_tasks: set[asyncio.Task] = set()


class SeedIn(BaseModel):
    kind: str
    value: str
    method: str | None = None


class VerifyIn(BaseModel):
    seed_id: str
    code: str | None = None
    url: str | None = None


class ScanIn(BaseModel):
    scope_token: str


class TakedownIn(BaseModel):
    to: str | None = None
    send: bool = False
    empresa: bool = False  # entregar a una PYME que usa Argus Empresas


def _bad(exc: Exception):
    raise HTTPException(400, str(exc)) from exc


@app.get("/leyes")
def leyes_corpus(tema: str | None = None):
    """Corpus legal que usan los agentes (ADR 0018): artículos citables, con fuente y vigencia."""
    from argus.core import leyes

    c = leyes.corpus()
    ids = [a["id"] for a in leyes.fundamentos([tema], limite=100)] if tema else list(c["articulos"])
    return {"version": c["version"], "articulos": leyes.citas(ids)}


@app.get("/health")
def health():
    return {"ok": True, "demo_mode": config.DEMO_MODE, "fuentes": config.FUENTES, "llm": llm.describe(),
            "llm_configurado": llm.available("resolucion"), "llm_roles": llm.policy()}


@app.get("/.well-known/argus-attestation-key")
def attestation_key():
    """Clave pública con la que las PYMES validan las solicitudes de Personas."""
    from argus.core import attest

    return {"algoritmo": "Ed25519", "version": attest.VERSION, "pem": attest.public_pem()}


@app.get("/tools")
def tools():
    return tools_status()


# ── Identidad ────────────────────────────────────────────────
@app.get("/identity/seeds")
def seeds():
    return {"seeds": identity.list_seeds(), "methods": {k: [identity.DEFAULT_METHOD[k]] + sorted(v - {identity.DEFAULT_METHOD[k]})
                                                    for k, v in identity.METHODS.items()}}


@app.post("/identity/seeds")
def add_seed(body: SeedIn):
    try:
        return identity.add_seed(body.kind, body.value, body.method)
    except identity.VerificationError as exc:
        _bad(exc)


@app.post("/identity/verify")
def verify(body: VerifyIn):
    """Valida el código, la bio o la ClaveÚnica simulada. Si hay semillas verificadas,
    devuelve además el alcance firmado para lanzar escaneos."""
    try:
        seed = identity.verify(body.seed_id, code=body.code, url=body.url)
    except identity.VerificationError as exc:
        _bad(exc)
    return {"seed": seed, **scopemod.issue()}


@app.post("/identity/verify/carnet")
async def verify_carnet(seed_id: str = Form(...), qr_text: str = Form(...), liveness_frames: int = Form(0),
                        selfie: UploadFile | None = File(None), carnet_photo: UploadFile | None = File(None)):
    """Carnet + selfie. Las imágenes se procesan en memoria y no se guardan."""
    try:
        seed = identity.verify(seed_id, qr_text=qr_text, liveness_frames=liveness_frames,
                               selfie=await selfie.read() if selfie else None,
                               carnet_photo=await carnet_photo.read() if carnet_photo else None)
    except identity.VerificationError as exc:
        _bad(exc)
    return {"seed": seed, **scopemod.issue()}


@app.post("/identity/scope")
def new_scope():
    try:
        return scopemod.issue()
    except scopemod.ScopeError as exc:
        _bad(exc)


# ── Escaneos ─────────────────────────────────────────────────
@app.post("/scans")
async def create_scan(body: ScanIn):
    try:
        sc = scopemod.parse(body.scope_token)
    except scopemod.ScopeError as exc:
        _bad(exc)
    scan_id = orchestrator.create_scan(sc, body.scope_token)
    t = asyncio.create_task(orchestrator.run_scan(scan_id, sc))
    _tasks.add(t)
    t.add_done_callback(_tasks.discard)
    return {"scan_id": scan_id, "stream": f"/scans/{scan_id}/stream"}


def _scan(scan_id: str) -> dict:
    s = db.one("SELECT * FROM scans WHERE id=?", (scan_id,))
    if not s:
        raise HTTPException(404, "Escaneo no encontrado")
    return s


@app.get("/scans/{scan_id}/stream")
async def stream(scan_id: str, request: Request):
    """Hallazgos en vivo por Server-Sent Events."""
    _scan(scan_id)
    history, q = bus.subscribe(scan_id)

    async def gen():
        try:
            for m in history:
                yield f"event: {m['event']}\ndata: {json.dumps(m['data'], ensure_ascii=False)}\n\n"
                if m["event"] in {"fin", "error"}:
                    return
            while not await request.is_disconnected():
                try:
                    m = await asyncio.wait_for(q.get(), timeout=15)
                except asyncio.TimeoutError:
                    yield ": ping\n\n"
                    continue
                yield f"event: {m['event']}\ndata: {json.dumps(m['data'], ensure_ascii=False)}\n\n"
                if m["event"] in {"fin", "error"}:
                    return
        finally:
            bus.unsubscribe(scan_id, q)

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


def _graph(scan_id: str):
    s = _scan(scan_id)
    sc = scopemod.parse(s["scope"]) if s["scope"] else None
    return graphmod.build(sc.seeds if sc else [], orchestrator.findings_of(scan_id))


@app.get("/scans/{scan_id}")
def scan(scan_id: str):
    s = _scan(scan_id)
    s.pop("scope", None)
    s["presupuesto"] = json.loads(s.pop("budget") or "null")
    return {**s, "findings": orchestrator.findings_of(scan_id)}


@app.get("/scans/{scan_id}/graph")
def scan_graph(scan_id: str):
    return graphmod.to_json(_graph(scan_id))


@app.get("/scans/{scan_id}/risk")
def scan_risk(scan_id: str):
    return analyst.analyze(_graph(scan_id))


# ── Eliminación ──────────────────────────────────────────────
@app.get("/findings/{finding_id}/takedown")
def preview_takedown(finding_id: str):
    return takedown.draft(_finding(finding_id))


@app.post("/findings/{finding_id}/takedown")
def create_takedown(finding_id: str, body: TakedownIn):
    return takedown.create(_finding(finding_id), body.to, body.send, body.empresa)


def _finding(finding_id: str) -> dict:
    r = db.one("SELECT data FROM findings WHERE id=?", (finding_id,))
    if not r:
        raise HTTPException(404, "Hallazgo no encontrado")
    return json.loads(r["data"])


@app.get("/takedowns")
def takedowns():
    return takedown.all_takedowns()


# ── Bitácora ─────────────────────────────────────────────────
@app.get("/audit")
def audit_log():
    return {"verificacion": audit.verify(), "entradas": audit.entries()}


# ── Panel web ────────────────────────────────────────────────
@app.get("/")
def sitio():
    # Portada y prototipo son una sola página con ruteo por hash (#/diagnostico, #/revisar…).
    return FileResponse(WEB / "prototipo.html", headers=SIN_CACHE)


# Recursos de la página del sitio, servidos en la raíz para que sus rutas relativas
# funcionen igual con servidor y abriendo el archivo con doble clic.
# La demo se actualiza seguido: el navegador revalida en cada carga (ETag) en vez de usar una copia vieja.
SIN_CACHE = {"Cache-Control": "no-cache"}
SITIO_RECURSOS = {"prototipo.css", "landing.css", "prototipo.js", "prototipo-zip.js", "prototipo-datos.js", "vigia.js"}


@app.get("/{nombre}.{ext}")
def sitio_recurso(nombre: str, ext: str):
    archivo = f"{nombre}.{ext}"
    if archivo not in SITIO_RECURSOS:
        raise HTTPException(404, "No encontrado")
    return FileResponse(WEB / archivo, headers=SIN_CACHE)


@app.get("/panel")
def index():
    return FileResponse(WEB / "index.html")


@app.get("/empresas")
def empresas_panel():
    return FileResponse(WEB / "empresas.html")


@app.get("/prototipo")
@app.get("/landing")
def prototipo():
    return RedirectResponse("/#/diagnostico")


app.mount("/static", StaticFiles(directory=WEB), name="static")
