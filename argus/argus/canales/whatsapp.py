"""Adaptador de WhatsApp Business Platform (Cloud API) para el motor de chat (ADR 0015).

Entrada: el webhook que Meta llama con cada mensaje. Se verifica la firma X-Hub-Signature-256
(HMAC-SHA256 del cuerpo con el App Secret) antes de leer nada. Sin App Secret configurado, el
webhook solo acepta llamadas en modo demo, y lo dice en la respuesta.

Salida: si hay WHATSAPP_TOKEN y WHATSAPP_PHONE_ID, las respuestas se envían por la Graph API;
si no, el envío queda «simulado» y las respuestas vuelven en el cuerpo HTTP (así se ve en la demo
sin tocar servicios de terceros, regla 11.1 de las bases).

El número de teléfono no se guarda en claro: la Sesión se identifica con un HMAC del número.
"""
from __future__ import annotations

import hashlib
import hmac
import logging
import threading
from collections import OrderedDict

import httpx

from argus.core import config
from . import chat

log = logging.getLogger(__name__)
GRAPH = "https://graph.facebook.com"
BUTTON_TITLE = 20  # límite de WhatsApp para botones de respuesta
ROW_TITLE = 24     # límite para filas de una lista
MAX_BUTTONS = 3
MAX_ROWS = 10
_seen: OrderedDict[str, None] = OrderedDict()  # Meta reintenta: se ignoran ids repetidos
_seen_lock = threading.Lock()


class FirmaInvalida(Exception):
    pass


def verify_subscription(mode: str | None, token: str | None, challenge: str | None) -> str | None:
    """GET de verificación: devuelve el challenge solo si el token coincide."""
    expected = config.WHATSAPP_VERIFY_TOKEN
    if mode == "subscribe" and expected and token and hmac.compare_digest(token, expected) and challenge:
        return challenge
    return None


def check_signature(body: bytes, header: str | None) -> str:
    """Devuelve «verificada» o «sin_secreto_demo»; lanza FirmaInvalida si no corresponde."""
    secret = config.WHATSAPP_APP_SECRET
    if not secret:
        if config.DEMO_MODE:
            return "sin_secreto_demo"
        raise FirmaInvalida("Falta WHATSAPP_APP_SECRET")
    if not header or not header.startswith("sha256="):
        raise FirmaInvalida("Falta la firma")
    good = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(good, header[7:]):
        raise FirmaInvalida("Firma inválida")
    return "verificada"


def session_id(wa_id: str) -> str:
    return "wa-" + hmac.new(config.SECRET.encode(), wa_id.encode(), hashlib.sha256).hexdigest()[:32]


def _first_time(message_id: str) -> bool:
    with _seen_lock:
        if message_id in _seen:
            return False
        _seen[message_id] = None
        while len(_seen) > 2000:
            _seen.popitem(last=False)
        return True


def parse(payload: dict) -> list[dict]:
    """Extrae los mensajes entrantes: [{id, de, tipo, texto?, boton?, media?, nombre?}]."""
    out = []
    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            value = change.get("value") or {}
            for m in value.get("messages") or []:
                item = {"id": m.get("id", ""), "de": m.get("from", ""), "tipo": m.get("type")}
                t = m.get("type")
                if t == "text":
                    item["texto"] = (m.get("text") or {}).get("body", "")
                elif t == "interactive":
                    inter = m.get("interactive") or {}
                    reply = inter.get("button_reply") or inter.get("list_reply") or {}
                    item["boton"] = reply.get("id")
                elif t == "button":  # respuesta a una plantilla
                    item["boton"] = (m.get("button") or {}).get("payload")
                elif t == "document":
                    doc = m.get("document") or {}
                    item["media"], item["nombre"] = doc.get("id"), doc.get("filename") or "archivo"
                if item["de"]:
                    out.append(item)
    return out


def to_whatsapp(to: str, m: dict) -> dict:
    """Traduce un mensaje del motor al formato de la Cloud API, respetando sus límites."""
    base = {"messaging_product": "whatsapp", "recipient_type": "individual", "to": to}
    if m.get("archivo"):
        link = m["archivo"]["url"]
        if link.startswith("/"):
            link = config.PUBLIC_URL + link
        return {**base, "type": "document",
                "document": {"link": link, "filename": m["archivo"]["nombre"], "caption": m["texto"][:1024]}}
    buttons = m.get("botones") or []
    if not buttons:
        return {**base, "type": "text", "text": {"body": m["texto"][:4096]}}
    if len(buttons) <= MAX_BUTTONS:
        return {**base, "type": "interactive", "interactive": {
            "type": "button", "body": {"text": m["texto"][:1024]},
            "action": {"buttons": [{"type": "reply", "reply": {"id": b["id"], "title": b["texto"][:BUTTON_TITLE]}}
                                   for b in buttons]}}}
    return {**base, "type": "interactive", "interactive": {
        "type": "list", "body": {"text": m["texto"][:4096]},
        "action": {"button": "Opciones", "sections": [{"title": "Elige", "rows": [
            {"id": b["id"], "title": b["texto"][:ROW_TITLE]} for b in buttons[:MAX_ROWS]]}]}}}


def can_send() -> bool:
    return bool(config.WHATSAPP_TOKEN and config.WHATSAPP_PHONE_ID)


def _url(path: str) -> str:
    return f"{GRAPH}/{config.WHATSAPP_GRAPH_VERSION}/{path}"


def send(to: str, mensajes: list[dict]) -> str:
    if not can_send():
        return "simulado"
    headers = {"Authorization": f"Bearer {config.WHATSAPP_TOKEN}"}
    try:
        with httpx.Client(timeout=15) as client:
            for m in mensajes:
                r = client.post(_url(f"{config.WHATSAPP_PHONE_ID}/messages"), headers=headers, json=to_whatsapp(to, m))
                r.raise_for_status()
        return "enviado"
    except httpx.HTTPError as exc:
        log.warning("WhatsApp: no se pudo enviar (%s)", type(exc).__name__)
        return "error"


def download_media(media_id: str) -> bytes | None:
    """Baja un adjunto: primero se pide su URL temporal y luego el archivo, ambos con el token."""
    if not can_send():
        return None
    headers = {"Authorization": f"Bearer {config.WHATSAPP_TOKEN}"}
    with httpx.Client(timeout=30) as client:
        meta = client.get(_url(media_id), headers=headers)
        meta.raise_for_status()
        r = client.get(meta.json()["url"], headers=headers)
        r.raise_for_status()
        if len(r.content) > 15 * 1024 * 1024:
            return None
        return r.content


def process(payload: dict) -> list[dict]:
    """Procesa un webhook ya verificado. Devuelve lo respondido a cada remitente."""
    results = []
    for item in parse(payload):
        if item["id"] and not _first_time(item["id"]):
            continue
        sid = session_id(item["de"])
        if item.get("media"):
            try:
                content = download_media(item["media"])
            except httpx.HTTPError:
                content = None
            if content is None:
                res = {"sesion": sid, "mensajes": [chat.msg(
                    "En esta demo los archivos se suben desde el panel web; por WhatsApp prueba un ejemplo.",
                    [("ejemplos", "Probar un ejemplo"), ("menu", "Menú")])]}
            else:
                res = chat.handle_file(sid, item["nombre"], content, canal="whatsapp")
        elif item.get("boton"):
            res = chat.handle(sid, boton=item["boton"], canal="whatsapp")
        elif item.get("texto") is not None:
            res = chat.handle(sid, texto=item["texto"], canal="whatsapp")
        else:
            res = {"sesion": sid, "mensajes": [chat.msg("Por ahora entiendo texto, botones y documentos.",
                                                        [("menu", "Menú")])]}
        estado = send(item["de"], res["mensajes"])
        results.append({"sesion": sid, "envio": estado, "mensajes": res["mensajes"]})
    return results
