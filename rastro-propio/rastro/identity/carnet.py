"""Carnet + selfie: identidad fuerte disponible hoy, sin convenio con el Estado.

1. El QR del reverso del carnet chileno trae una URL del Registro Civil con
   el RUN, el tipo de documento y el número de serie, por ejemplo:
   https://portal.sidiv.registrocivil.cl/docstatus?RUN=12345678-5&type=CEDULA&serial=123456789&mrz=...
   Se valida el dígito verificador del RUN. (Fase siguiente: consultar la
   vigencia de la serie en el Registro Civil.)
2. La selfie se compara con la foto del carnet EN MEMORIA y no se guarda.
   Si está instalado `face_recognition`, la comparación es real; si no, en
   DEMO_MODE se acepta y queda marcada como simulada en la bitácora.
3. Prueba de vida: el panel captura varios cuadros mientras la persona gira
   la cabeza; aquí solo se exige un mínimo de cuadros (detección de
   movimiento real: fase siguiente).
"""
from __future__ import annotations

import io
from urllib.parse import parse_qs, urlparse

from .. import config

MIN_LIVENESS_FRAMES = 3
FACE_TOLERANCE = 0.55


def rut_dv(num: int) -> str:
    s, m = 0, 2
    for d in reversed(str(num)):
        s += int(d) * m
        m = 2 if m == 7 else m + 1
    r = 11 - s % 11
    return {11: "0", 10: "K"}.get(r, str(r))


def valid_rut(rut: str) -> bool:
    try:
        num, dv = rut.replace(".", "").upper().split("-")
        return rut_dv(int(num)) == dv
    except (ValueError, AttributeError):
        return False


def parse_qr(text: str) -> dict:
    text = (text or "").strip()
    if not text:
        raise ValueError("Falta el contenido del QR del carnet")
    q = parse_qs(urlparse(text).query)
    run = (q.get("RUN") or q.get("run") or [""])[0].upper()
    serial = (q.get("serial") or [""])[0]
    if not run or not serial:
        raise ValueError("El QR no parece de un carnet chileno (falta RUN o serie)")
    if not valid_rut(run):
        raise ValueError("El RUN del QR tiene un dígito verificador inválido")
    return {"run": run, "serial": serial, "type": (q.get("type") or [""])[0]}


def match_face(carnet_photo: bytes | None, selfie: bytes | None, liveness_frames: int) -> dict:
    if liveness_frames < MIN_LIVENESS_FRAMES:
        return {"ok": False, "reason": "Prueba de vida incompleta: gira la cabeza frente a la cámara"}
    try:
        import face_recognition  # opcional: pip install face_recognition
    except ImportError:
        if config.DEMO_MODE:
            return {"ok": True, "mode": "comparación facial SIMULADA"}
        return {"ok": False, "reason": "Instala face_recognition para comparar caras"}
    if not (carnet_photo and selfie):
        return {"ok": False, "reason": "Faltan la foto del carnet o la selfie"}
    a = face_recognition.face_encodings(face_recognition.load_image_file(io.BytesIO(carnet_photo)))
    b = face_recognition.face_encodings(face_recognition.load_image_file(io.BytesIO(selfie)))
    if not a or not b:
        return {"ok": False, "reason": "No se detectó una cara en alguna de las imágenes"}
    dist = float(face_recognition.face_distance([a[0]], b[0])[0])
    if dist > FACE_TOLERANCE:
        return {"ok": False, "reason": "La selfie no coincide con la foto del carnet"}
    return {"ok": True, "mode": f"comparación local, distancia {dist:.2f}"}
