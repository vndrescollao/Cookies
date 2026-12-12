"""Endpoints del bot (ADR 0015): /chat para el panel web y /whatsapp/webhook para WhatsApp."""
from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from argus.canales import chat, whatsapp
from argus.empresas.archivos import MAX_BYTES

router = APIRouter(tags=["canales"])


class ChatIn(BaseModel):
    sesion: str | None = Field(default=None, max_length=80)
    texto: str | None = Field(default=None, max_length=chat.MAX_TEXT)
    boton: str | None = Field(default=None, max_length=40)


@router.post("/chat")
async def chat_turno(body: ChatIn | None = None):
    body = body or ChatIn()
    return await asyncio.to_thread(chat.handle, body.sesion, body.texto, body.boton)


@router.post("/chat/adjunto")
async def chat_adjunto(archivo: UploadFile = File(...), sesion: str | None = Form(default=None)):
    content = await archivo.read(MAX_BYTES + 1)
    if len(content) > MAX_BYTES:
        raise HTTPException(413, "El archivo supera 15 MB")
    return await asyncio.to_thread(chat.handle_file, sesion, archivo.filename or "archivo", content)


@router.get("/whatsapp/webhook")
def whatsapp_verificar(request: Request):
    q = request.query_params
    challenge = whatsapp.verify_subscription(q.get("hub.mode"), q.get("hub.verify_token"), q.get("hub.challenge"))
    if challenge is None:
        raise HTTPException(403, "Token de verificación inválido")
    return PlainTextResponse(challenge)


@router.post("/whatsapp/webhook")
async def whatsapp_recibir(request: Request):
    body = await request.body()
    try:
        firma = whatsapp.check_signature(body, request.headers.get("x-hub-signature-256"))
    except whatsapp.FirmaInvalida as exc:
        raise HTTPException(403, str(exc)) from exc
    try:
        payload = json.loads(body or b"{}")
    except ValueError as exc:
        raise HTTPException(400, "JSON inválido") from exc
    respuestas = await asyncio.to_thread(whatsapp.process, payload)
    return {"firma": firma, "envio": "real" if whatsapp.can_send() else "simulado", "respuestas": respuestas}
