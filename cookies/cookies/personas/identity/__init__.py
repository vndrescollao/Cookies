"""Capa 1 · Identidad (gatekeeper).

Solo se busca lo que el usuario probó que es suyo. Cada tipo de semilla se
verifica distinto y, al final, se emite un ALCANCE FIRMADO con la lista de
semillas verificadas. Ningún agente corre sin ese alcance y cada herramienta
lo revisa antes de consultar (ver scope.py).
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import uuid
from datetime import datetime, timezone

import httpx

from cookies.core import audit, config, db
from . import carnet, mailer

KINDS = {"email", "phone", "username", "name", "rut"}

# Qué métodos de verificación acepta cada tipo de semilla
METHODS = {
    "email": {"otp_email", "oauth_google"},
    "phone": {"otp_sms"},
    "username": {"oauth_github", "bio_github", "bio_url"},
    # Nombre y RUT solo con identidad fuerte. El QR del carnet trae el RUN pero
    # no el nombre, así que el nombre exige ClaveÚnica (OIDC).
    "name": {"claveunica"},
    "rut": {"carnet_selfie", "claveunica"},
}


DEFAULT_METHOD = {"email": "otp_email", "phone": "otp_sms", "username": "bio_github",
                  "name": "claveunica", "rut": "carnet_selfie"}


class VerificationError(ValueError):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _hash_code(code: str) -> str:
    return hmac.new(config.SECRET.encode(), code.encode(), hashlib.sha256).hexdigest()


def normalize(kind: str, value: str) -> str:
    value = value.strip()
    if kind == "email":
        value = value.lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
            raise VerificationError("Correo inválido")
    elif kind == "phone":
        value = re.sub(r"[^\d+]", "", value)
        if not re.fullmatch(r"\+?\d{8,15}", value):
            raise VerificationError("Teléfono inválido (usa formato +569XXXXXXXX)")
    elif kind == "rut":
        value = value.replace(".", "").upper()
        if not re.fullmatch(r"\d{7,8}-[\dK]", value):
            raise VerificationError("RUT inválido (usa 12345678-9)")
    elif kind == "username":
        value = value.lstrip("@")
        if not re.fullmatch(r"[A-Za-z0-9_.\-]{2,40}", value):
            raise VerificationError("Usuario inválido")
    elif kind == "name":
        value = " ".join(value.split())
        if len(value) < 5:
            raise VerificationError("Nombre demasiado corto")
    return value


def add_seed(kind: str, value: str, method: str | None = None) -> dict:
    """Registra una semilla SIN verificar y prepara su desafío."""
    if kind not in KINDS:
        raise VerificationError(f"Tipo de semilla desconocido: {kind}")
    value = normalize(kind, value)
    method = method or DEFAULT_METHOD[kind]
    if method not in METHODS[kind]:
        raise VerificationError(f"{kind} se verifica con: {', '.join(sorted(METHODS[kind]))}")

    seed_id = uuid.uuid4().hex[:12]
    out: dict = {"id": seed_id, "kind": kind, "value": value, "method": method, "verified": False}
    challenge = ""

    if method in {"otp_email", "otp_sms"}:
        code = f"{secrets.randbelow(10**6):06d}"
        challenge = _hash_code(code)  # el código nunca se guarda en claro
        if method == "otp_email" and config.RESEND_API_KEY:
            mailer.send(value, "Tu código de Cookies", f"Tu código es {code}. Vence en 10 minutos.")
            out["instructions"] = f"Te enviamos un código a {value}."
        elif method == "otp_sms" and config.TWILIO_ACCOUNT_SID:
            mailer.send_sms(value, f"Cookies: tu código es {code}")
            out["instructions"] = f"Te enviamos un SMS a {value}."
        else:
            # Sin proveedor (o SMS): modo demo, el código se muestra en pantalla y consola.
            print(f"[Cookies] Código para {value}: {code}")
            out["instructions"] = "Modo demo: el código aparece abajo y en la terminal."
            if config.DEMO_MODE:
                out["demo_code"] = code
    elif method in {"bio_github", "bio_url"}:
        challenge = "cookies-" + secrets.token_hex(4)
        out["challenge"] = challenge
        where = "la bio de tu perfil de GitHub" if method == "bio_github" else "la página o post (URL)"
        out["instructions"] = f"Pon el texto «{challenge}» en {where} y luego pulsa verificar."
    elif method == "claveunica":
        out["instructions"] = (
            "ClaveÚnica real requiere ser institución acreditada ante Gobierno Digital. "
            "Hoy se usa un proveedor OIDC que la imita (Keycloak) o, sin él, una simulación."
        )
        if config.CLAVEUNICA_ISSUER:
            out["oauth_url"] = f"/identity/oauth/claveunica/start?seed={seed_id}"
    elif method == "carnet_selfie":
        out["instructions"] = (
            "Escanea el QR del reverso de tu carnet y toma una selfie moviendo la cabeza. "
            "Comparamos el RUN del QR con la semilla; la cara se compara en memoria y no se guarda."
        )
    elif method in {"oauth_github", "oauth_google"}:
        provider = method.split("_")[1]
        if not (config.GITHUB_CLIENT_ID if provider == "github" else config.GOOGLE_CLIENT_ID):
            raise VerificationError(
                f"OAuth de {provider} no está configurado en .env; usa "
                + ("la prueba por bio (bio_github)" if provider == "github" else "el código por correo")
            )
        out["instructions"] = "Inicia sesión con el botón para probar que la cuenta es tuya."
        out["oauth_url"] = f"/identity/oauth/{provider}/start?seed={seed_id}"

    db.execute(
        "INSERT INTO seeds (id, kind, value, verified, method, challenge, created_at) VALUES (?,?,?,?,?,?,?)",
        (seed_id, kind, value, 0, method, challenge, _now()),
    )
    audit.log("usuario", "semilla.agregada", seed=seed_id, kind=kind, method=method)
    return out


def _mark_verified(seed: dict, evidence: str) -> dict:
    db.execute("UPDATE seeds SET verified=1, verified_at=?, challenge='' WHERE id=?", (_now(), seed["id"]))
    audit.log("identidad", "semilla.verificada", seed=seed["id"], kind=seed["kind"],
              method=seed["method"], evidence=evidence)
    seed.update(verified=True)
    return {k: seed[k] for k in ("id", "kind", "value", "method", "verified")}


def get_seed(seed_id: str) -> dict:
    seed = db.one("SELECT * FROM seeds WHERE id=?", (seed_id,))
    if not seed:
        raise VerificationError("Semilla no encontrada")
    return seed


def verify(seed_id: str, code: str | None = None, url: str | None = None,
           qr_text: str | None = None, selfie: bytes | None = None, carnet_photo: bytes | None = None,
           liveness_frames: int = 0) -> dict:
    seed = get_seed(seed_id)
    if seed["verified"]:
        return _mark_verified(seed, "ya verificada")
    m = seed["method"]

    if m in {"otp_email", "otp_sms"}:
        if not code or not hmac.compare_digest(_hash_code(code.strip()), seed["challenge"]):
            audit.log("identidad", "semilla.rechazada", seed=seed_id, reason="código incorrecto")
            raise VerificationError("Código incorrecto")
        return _mark_verified(seed, "código correcto")

    if m == "bio_github":
        r = httpx.get(f"https://api.github.com/users/{seed['value']}", timeout=10,
                      headers={"User-Agent": config.USER_AGENT})
        bio = (r.json().get("bio") or "") if r.status_code == 200 else ""
        if seed["challenge"] not in bio:
            raise VerificationError("No encontramos el código en tu bio de GitHub (puede tardar 1 min)")
        return _mark_verified(seed, "código en bio de GitHub")

    if m == "bio_url":
        if not url or not url.startswith(("https://", "http://")):
            raise VerificationError("Indica la URL donde publicaste el código")
        r = httpx.get(url, timeout=10, follow_redirects=True, headers={"User-Agent": config.USER_AGENT})
        if seed["challenge"] not in r.text:
            raise VerificationError("No encontramos el código en esa URL")
        return _mark_verified(seed, f"código en {url}")

    if m == "carnet_selfie":
        try:
            doc = carnet.parse_qr(qr_text or "")
        except ValueError as exc:
            raise VerificationError(str(exc)) from exc
        if doc["run"] != seed["value"]:
            raise VerificationError("El RUN del carnet no coincide con la semilla")
        face = carnet.match_face(carnet_photo, selfie, liveness_frames)
        if not face["ok"]:
            raise VerificationError(face["reason"])
        return _mark_verified(seed, f"carnet serie ***{doc['serial'][-3:]} + selfie ({face['mode']})")

    if m == "claveunica":
        if config.CLAVEUNICA_ISSUER:
            raise VerificationError("Esta semilla se verifica con el botón de ClaveÚnica")
        if not config.DEMO_MODE:
            raise VerificationError("Configura CLAVEUNICA_ISSUER o activa DEMO_MODE")
        return _mark_verified(seed, "ClaveÚnica SIMULADA (demo)")

    if m.startswith("oauth_"):
        raise VerificationError("Esta semilla se verifica con el botón de inicio de sesión")
    raise VerificationError(f"Método desconocido: {m}")


def verify_oauth(seed_id: str, provider: str, account_value: str) -> dict:
    """Llamado por el callback OAuth con el usuario/correo que devolvió el proveedor."""
    seed = get_seed(seed_id)
    if " ".join(seed["value"].lower().split()) != " ".join(account_value.lower().split()):
        audit.log("identidad", "semilla.rechazada", seed=seed_id, reason=f"OAuth {provider} no coincide")
        raise VerificationError(f"La cuenta de {provider} ({account_value}) no coincide con la semilla")
    return _mark_verified(seed, f"OAuth {provider}")


def list_seeds() -> list[dict]:
    return db.all_rows(
        "SELECT id, kind, value, method, verified, created_at, verified_at FROM seeds ORDER BY created_at"
    )


def verified_seeds() -> list[dict]:
    return [s for s in list_seeds() if s["verified"]]
