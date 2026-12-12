"""API de Argus Empresas (prefijo /empresas)."""
from __future__ import annotations

import asyncio

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from argus.empresas import remediation, rights, service
from argus.empresas.connectors import ConnectorError

router = APIRouter(prefix="/empresas", tags=["empresas"])


class ConnectionIn(BaseModel):
    name: str
    type: str  # sqlite | postgres | mysql | csv | excel
    target: str  # URL de LECTURA (usuario solo SELECT) o ruta del archivo
    write_env: str | None = None  # NOMBRE de la variable con la credencial de escritura (ARGUS_WRITE_...)


class ApproveIn(BaseModel):
    aprobado_por: str


class RightsIn(BaseModel):
    payload: dict
    signature: str | None = None


class ResolveIn(BaseModel):
    connection_id: str


def _err(exc: Exception):
    raise HTTPException(400, str(exc)) from exc


def _conn(cid: str) -> dict:
    try:
        return service.get(cid)
    except ConnectorError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.get("/connections")
def connections():
    return service.list_all()


@router.post("/connections")
def add_connection(body: ConnectionIn):
    try:
        return service.public(service.add(body.name, body.type, body.target, body.write_env))
    except ConnectorError as exc:
        _err(exc)


@router.post("/connections/demo")
def demo_connection():
    """Crea la base sintética de la clínica dental y la conecta."""
    from argus.empresas import demo
    from argus.personas.identity import verified_seeds

    seeds = verified_seeds()
    pick = lambda k: next((x["value"] for x in seeds if x["kind"] == k), None)
    path = demo.create(titular={"email": pick("email"), "rut": pick("rut"), "nombre": pick("name")})
    return service.public(service.add("Clínica dental (demo sintética)", "sqlite", str(path)))


@router.post("/connections/{cid}/discover")
async def discover(cid: str):
    _conn(cid)
    try:
        return await asyncio.to_thread(service.discover, cid)
    except ConnectorError as exc:
        _err(exc)


@router.get("/connections/{cid}/datamap")
def datamap(cid: str):
    c = _conn(cid)
    if not c["datamap"]:
        raise HTTPException(409, "Aún no se descubre esta conexión")
    from argus.empresas import score

    return {"datamap": c["datamap"], "evaluacion": score.evaluate(c["datamap"])}


@router.get("/connections/{cid}/actions")
def actions(cid: str):
    _conn(cid)
    return remediation.list_actions(cid)


@router.post("/actions/{aid}/rehearse")
def rehearse_action(aid: str):
    """Ensayo: corre la operación y la deshace (ROLLBACK o base sombra). La base no cambia."""
    try:
        return remediation.rehearse(aid)
    except remediation.RemediationError as exc:
        _err(exc)


@router.post("/actions/{aid}/apply")
def apply_action(aid: str, body: ApproveIn):
    """Aplica con aprobación, guardando antes el deshacer cifrado."""
    try:
        return remediation.apply(aid, body.aprobado_por)
    except remediation.RemediationError as exc:
        _err(exc)


@router.post("/actions/{aid}/revert")
def revert_action(aid: str):
    """Deshace fila por fila, solo donde nadie cambió la fila después."""
    try:
        return remediation.revert(aid)
    except remediation.RemediationError as exc:
        _err(exc)


@router.get("/rights")
def rights_inbox():
    return rights.list_all()


@router.post("/rights")
def rights_receive(body: RightsIn):
    """Entrada para solicitudes externas (firmadas por Argus Personas o manuales)."""
    return rights.receive(body.payload, body.signature, origin="api")


@router.post("/rights/{rid}/resolve")
async def rights_resolve(rid: str, body: ResolveIn):
    try:
        return await asyncio.to_thread(rights.resolve, rid, body.connection_id)
    except (rights.RightsError, ConnectorError) as exc:
        _err(exc)


@router.post("/rights/{rid}/close")
def rights_close(rid: str):
    try:
        return rights.close(rid)
    except (rights.RightsError, remediation.RemediationError) as exc:
        _err(exc)


# ── Archivos: subir, resumir, corregir, documentar (prototipo para no técnicos) ──
class CorregirIn(BaseModel):
    acciones: list[str] | None = None


def _summary_after_upload(c: dict) -> dict:
    from argus.empresas import archivos

    service.discover(c["id"])
    return archivos.summary(c["id"])


@router.get("/ejemplos")
def ejemplos():
    from argus.empresas import ejemplos as ej

    return ej.catalog()


@router.post("/ejemplos/{eid}")
async def cargar_ejemplo(eid: str):
    from argus.empresas import archivos, ejemplos as ej

    try:
        path = await asyncio.to_thread(ej.build, eid)
        c = await asyncio.to_thread(archivos.store_upload, path.name, path.read_bytes())
        return await asyncio.to_thread(_summary_after_upload, c)
    except KeyError:
        raise HTTPException(404, "Ejemplo no encontrado")
    except ConnectorError as exc:
        _err(exc)


@router.post("/subir")
async def subir(archivo: UploadFile = File(...)):
    from argus.empresas import archivos

    content = await archivo.read()
    try:
        c = await asyncio.to_thread(archivos.store_upload, archivo.filename or "archivo", content)
        return await asyncio.to_thread(_summary_after_upload, c)
    except ConnectorError as exc:
        _err(exc)


@router.get("/connections/{cid}/resumen")
async def resumen(cid: str):
    from argus.empresas import archivos

    _conn(cid)
    return await asyncio.to_thread(archivos.summary, cid)


@router.get("/connections/{cid}/correcciones")
async def correcciones(cid: str):
    from argus.empresas import archivos

    _conn(cid)
    return await asyncio.to_thread(archivos.steps, cid)


@router.post("/connections/{cid}/corregir")
async def corregir(cid: str, body: CorregirIn | None = None):
    from argus.empresas import archivos

    _conn(cid)
    try:
        return await asyncio.to_thread(archivos.correct, cid, (body.acciones if body else None))
    except ConnectorError as exc:
        _err(exc)


@router.get("/connections/{cid}/documentacion")
async def documentacion(cid: str):
    from argus.empresas import archivos

    _conn(cid)
    return await asyncio.to_thread(archivos.documentation, cid)


@router.get("/descargas/{token}/{nombre}")
def descargar(token: str, nombre: str):
    from argus.empresas import archivos

    try:
        p = archivos.download_path(token, nombre)
    except ConnectorError:
        raise HTTPException(404, "Descarga no encontrada")
    return FileResponse(p, filename=p.name)
