"""Envío de correo con Resend (códigos OTP y solicitudes de eliminación)."""
from __future__ import annotations

import httpx

from cookies.core import config


def send(to: str, subject: str, text: str, reply_to: str | None = None) -> dict:
    if not config.RESEND_API_KEY:
        print(f"[Cookies] (correo simulado) a {to}: {subject}\n{text}\n")
        return {"sent": False, "simulated": True}
    payload = {"from": config.MAIL_FROM, "to": [to], "subject": subject, "text": text}
    if reply_to:
        payload["reply_to"] = reply_to
    r = httpx.post(
        "https://api.resend.com/emails",
        json=payload,
        headers={"Authorization": f"Bearer {config.RESEND_API_KEY}"},
        timeout=15,
    )
    r.raise_for_status()
    return {"sent": True, "id": r.json().get("id")}


def send_sms(to: str, text: str) -> dict:
    """SMS con Twilio. Sin credenciales, se simula en la consola."""
    if not (config.TWILIO_ACCOUNT_SID and config.TWILIO_AUTH_TOKEN and config.TWILIO_FROM):
        print(f"[Cookies] (SMS simulado) a {to}: {text}")
        return {"sent": False, "simulated": True}
    r = httpx.post(
        f"https://api.twilio.com/2010-04-01/Accounts/{config.TWILIO_ACCOUNT_SID}/Messages.json",
        data={"To": to, "From": config.TWILIO_FROM, "Body": text},
        auth=(config.TWILIO_ACCOUNT_SID, config.TWILIO_AUTH_TOKEN),
        timeout=15,
    )
    r.raise_for_status()
    return {"sent": True, "id": r.json().get("sid")}
