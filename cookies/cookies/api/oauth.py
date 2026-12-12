"""OAuth de GitHub y Google, y ClaveÚnica simulada con un proveedor OIDC (Keycloak).

ClaveÚnica real usa OpenID Connect y devuelve el RUN en el claim `RolUnico`
({"numero": 12345678, "DV": "5"}) y el nombre en `name` ({"nombres": [...],
"apellidos": [...]}). Un Keycloak con esos claims configurados la imita, así
el cambio a la real en la fase siguiente es solo cambiar CLAVEUNICA_ISSUER.
"""
from __future__ import annotations

import secrets
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, HTTPException
from fastapi.responses import RedirectResponse

from cookies.core import config
from cookies.personas import identity

router = APIRouter(prefix="/identity/oauth", tags=["identidad"])
_states: dict[str, tuple[str, str]] = {}  # state -> (proveedor, seed_id)


def _cb(provider: str) -> str:
    return f"{config.PUBLIC_URL}/identity/oauth/{provider}/callback"


async def _oidc_conf() -> dict:
    async with httpx.AsyncClient(timeout=10) as c:
        r = await c.get(f"{config.CLAVEUNICA_ISSUER}/.well-known/openid-configuration")
        r.raise_for_status()
        return r.json()


@router.get("/{provider}/start")
async def start(provider: str, seed: str):
    state = secrets.token_urlsafe(16)
    _states[state] = (provider, seed)
    if provider == "github" and config.GITHUB_CLIENT_ID:
        q = {"client_id": config.GITHUB_CLIENT_ID, "redirect_uri": _cb("github"), "state": state,
             "scope": "read:user"}
        return RedirectResponse("https://github.com/login/oauth/authorize?" + urlencode(q))
    if provider == "google" and config.GOOGLE_CLIENT_ID:
        q = {"client_id": config.GOOGLE_CLIENT_ID, "redirect_uri": _cb("google"), "state": state,
             "response_type": "code", "scope": "openid email"}
        return RedirectResponse("https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(q))
    if provider == "claveunica" and config.CLAVEUNICA_ISSUER:
        conf = await _oidc_conf()
        q = {"client_id": config.CLAVEUNICA_CLIENT_ID, "redirect_uri": _cb("claveunica"), "state": state,
             "response_type": "code", "scope": "openid run name"}
        return RedirectResponse(conf["authorization_endpoint"] + "?" + urlencode(q))
    raise HTTPException(400, f"{provider} no está configurado en .env")


async def _account(provider: str, code: str, seed_kind: str) -> str:
    async with httpx.AsyncClient(timeout=15, headers={"Accept": "application/json"}) as c:
        if provider == "github":
            t = await c.post("https://github.com/login/oauth/access_token", data={
                "client_id": config.GITHUB_CLIENT_ID, "client_secret": config.GITHUB_CLIENT_SECRET,
                "code": code, "redirect_uri": _cb("github")})
            tok = t.json()["access_token"]
            u = await c.get("https://api.github.com/user", headers={"Authorization": f"Bearer {tok}"})
            return u.json()["login"]
        if provider == "google":
            t = await c.post("https://oauth2.googleapis.com/token", data={
                "client_id": config.GOOGLE_CLIENT_ID, "client_secret": config.GOOGLE_CLIENT_SECRET,
                "code": code, "redirect_uri": _cb("google"), "grant_type": "authorization_code"})
            tok = t.json()["access_token"]
            u = (await c.get("https://openidconnect.googleapis.com/v1/userinfo",
                             headers={"Authorization": f"Bearer {tok}"})).json()
            if not u.get("email_verified"):
                raise HTTPException(400, "Google no confirma ese correo")
            return u["email"]
        conf = await _oidc_conf()
        t = await c.post(conf["token_endpoint"], data={
            "client_id": config.CLAVEUNICA_CLIENT_ID, "client_secret": config.CLAVEUNICA_CLIENT_SECRET,
            "code": code, "redirect_uri": _cb("claveunica"), "grant_type": "authorization_code"})
        tok = t.json()["access_token"]
        u = (await c.get(conf["userinfo_endpoint"], headers={"Authorization": f"Bearer {tok}"})).json()
        if seed_kind == "rut":
            ru = u.get("RolUnico") or {}
            return f"{ru.get('numero')}-{str(ru.get('DV', '')).upper()}"
        n = u.get("name") or {}
        if isinstance(n, dict):
            return " ".join([*n.get("nombres", []), *n.get("apellidos", [])])
        return str(n)


@router.get("/{provider}/callback")
async def callback(provider: str, code: str, state: str):
    prov, seed_id = _states.pop(state, (None, None))
    if prov != provider:
        raise HTTPException(400, "Estado OAuth inválido o vencido")
    seed = identity.get_seed(seed_id)
    try:
        account = await _account(provider, code, seed["kind"])
        identity.verify_oauth(seed_id, provider, account)
    except identity.VerificationError as exc:
        return RedirectResponse(f"/?error={str(exc)}")
    return RedirectResponse("/?verified=" + seed_id)
