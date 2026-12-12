"""Herramientas OSINT de código abierto que corren como programas locales.

Se activan solas si están instaladas (`pip install holehe maigret ...`).
Sus formatos de salida cambian entre versiones: el parseo es tolerante y,
si no entiende la salida, devuelve cero hallazgos en vez de inventar.
"""
from __future__ import annotations

import glob
import os
import re

from .base import CliTool, Finding, clip

_PLUS = re.compile(r"^\s*\[\+\]\s*(.+?)\s*$")


class Holehe(CliTool):
    """¿En qué sitios tiene cuenta este correo? (flujo de «recuperar contraseña»,
    sin avisarle al dueño). github.com/megadose/holehe"""

    name = "holehe"
    label = "Holehe (correo → cuentas)"
    kinds = {"email"}
    agent = "social"
    binary = "holehe"
    url_info = "https://github.com/megadose/holehe"

    async def query(self, kind, value, seed_id):
        out = await self.exec(value, "--only-used", "--no-color", "--no-clear")
        sites = []
        for line in out.splitlines():
            m = _PLUS.match(line)
            if m and "Email used" not in m.group(1):
                sites.append(clip(m.group(1).split()[0], 60))
        return [Finding(self.name, "cuenta", f"Cuenta registrada en {s}", seed_id, kind,
                        source=s, url=f"https://{s}" if "." in s else "", exposed=["email"])
                for s in dict.fromkeys(sites)]

    def demo(self, kind, value, seed_id):
        return [Finding(self.name, "cuenta", f"Cuenta registrada en {s}", seed_id, kind,
                        source=s, url=f"https://{s}", exposed=["email"])
                for s in ("spotify.com", "instagram.com", "duolingo.com", "pinterest.com")]


class Ignorant(CliTool):
    """¿En qué sitios está registrado este teléfono? github.com/megadose/ignorant"""

    name = "ignorant"
    label = "Ignorant (teléfono → cuentas)"
    kinds = {"phone"}
    agent = "social"
    binary = "ignorant"
    url_info = "https://github.com/megadose/ignorant"

    async def query(self, kind, value, seed_id):
        digits = value.lstrip("+")
        cc, num = (digits[:2], digits[2:]) if digits.startswith("56") else ("56", digits)
        out = await self.exec(cc, num, "--only-used", "--no-color", "--no-clear")
        sites = [clip(m.group(1).split()[0], 60) for line in out.splitlines() if (m := _PLUS.match(line))]
        return [Finding(self.name, "cuenta", f"Teléfono registrado en {s}", seed_id, kind,
                        source=s, exposed=["telefono"]) for s in dict.fromkeys(sites)]

    def demo(self, kind, value, seed_id):
        return [Finding(self.name, "cuenta", "Teléfono registrado en instagram.com", seed_id, kind,
                        source="instagram.com", exposed=["telefono"])]


class Maigret(CliTool):
    """Mismo usuario en cientos de sitios, con datos del perfil. github.com/soxoj/maigret"""

    name = "maigret"
    label = "Maigret (usuario → perfiles)"
    kinds = {"username"}
    agent = "social"
    binary = "maigret"
    url_info = "https://github.com/soxoj/maigret"

    async def query(self, kind, value, seed_id):
        d = self.tmpdir()
        await self.exec(value, "--json", "simple", "--folderoutput", d, "--no-progressbar",
                        "--timeout", "10", "--top-sites", "300")
        files = glob.glob(os.path.join(d, "*.json"))
        if not files:
            return []
        data = self.read_json(files[0]) or {}
        out = []
        for site, info in list(data.items())[:200]:
            st = info.get("status") or {}
            if str(st.get("status", "")).lower() not in {"claimed", "found"}:
                continue
            ids = {k: clip(v, 100) for k, v in (st.get("ids") or {}).items()
                   if k in {"fullname", "location", "bio", "image", "created_at", "links"}}
            out.append(Finding(self.name, "cuenta", f"Perfil en {clip(site, 40)}", seed_id, kind,
                               url=info.get("url_user", ""), source=clip(site, 60),
                               data=ids, exposed=["usuario", *ids.keys()]))
        return out

    def demo(self, kind, value, seed_id):
        return [Finding(self.name, "cuenta", f"Perfil en {s}", seed_id, kind,
                        url=f"https://{s}/{value}", source=s, exposed=["usuario"])
                for s in ("reddit.com", "instagram.com", "chess.com")]


class Sherlock(CliTool):
    """Mismo usuario en ~400 sitios (solo existencia). github.com/sherlock-project/sherlock"""

    name = "sherlock"
    label = "Sherlock (usuario → sitios)"
    kinds = {"username"}
    agent = "social"
    binary = "sherlock"
    url_info = "https://github.com/sherlock-project/sherlock"

    async def query(self, kind, value, seed_id):
        d = self.tmpdir()
        out = await self.exec(value, "--print-found", "--no-color", "--timeout", "10", "--folderoutput", d)
        found = []
        for line in out.splitlines():
            m = _PLUS.match(line)
            if m and ": " in m.group(1):
                site, url = m.group(1).split(": ", 1)
                found.append(Finding(self.name, "cuenta", f"Usuario existe en {clip(site, 40)}", seed_id,
                                     kind, url=url, source=clip(site, 60), exposed=["usuario"]))
        return found

    def demo(self, kind, value, seed_id):
        return [Finding(self.name, "cuenta", "Usuario existe en Steam", seed_id, kind,
                        url=f"https://steamcommunity.com/id/{value}", source="Steam", exposed=["usuario"])]


class GHunt(CliTool):
    """Cuenta de Google asociada a un correo (nombre, foto, reseñas de Maps).
    Requiere `ghunt login` previo con una cuenta de Google de prueba."""

    name = "ghunt"
    label = "GHunt (cuenta Google)"
    kinds = {"email"}
    agent = "social"
    binary = "ghunt"
    url_info = "https://github.com/mxrch/GHunt"

    async def query(self, kind, value, seed_id):
        d = self.tmpdir()
        path = os.path.join(d, "ghunt.json")
        await self.exec("email", value, "--json", path)
        if not os.path.exists(path):
            return []
        data = self.read_json(path) or {}
        prof = (data.get("PROFILE_CONTAINER") or {}).get("profile") or {}
        out = []
        if prof:
            out.append(Finding(self.name, "perfil", "Cuenta de Google con perfil público", seed_id, kind,
                               source="google.com", exposed=["foto", "nombre"]))
        maps = (data.get("MAPS_DATA") or {})
        if maps:
            out.append(Finding(self.name, "mencion", "Reseñas públicas en Google Maps (revelan lugares)",
                               seed_id, kind, source="maps.google.com", exposed=["ubicaciones", "rutina"]))
        return out

    def demo(self, kind, value, seed_id):
        return [Finding(self.name, "mencion", "Reseñas públicas en Google Maps (gimnasio, clínica, café)",
                        seed_id, kind, source="maps.google.com", exposed=["ubicaciones", "rutina"])]


class TheHarvester(CliTool):
    """Correos y subdominios públicos de un DOMINIO propio (solo si tu correo
    es de un dominio tuyo, no de gmail/hotmail). github.com/laramies/theHarvester"""

    name = "theharvester"
    label = "theHarvester (dominio propio)"
    kinds = {"email"}
    agent = "web"
    binary = "theHarvester"
    pip_name = "theHarvester (ver GitHub)"
    url_info = "https://github.com/laramies/theHarvester"
    PUBLIC = {"gmail.com", "hotmail.com", "outlook.com", "yahoo.com", "live.cl", "icloud.com", "udd.cl"}

    async def query(self, kind, value, seed_id):
        domain = value.split("@", 1)[1]
        if domain in self.PUBLIC:
            return []
        out = await self.exec("-d", domain, "-b", "duckduckgo,crtsh", "-l", "100")
        emails = sorted({e for e in re.findall(r"[\w.+-]+@" + re.escape(domain), out)})
        if value not in emails:
            return []
        return [Finding(self.name, "mencion", f"Tu correo aparece indexado en fuentes públicas de {domain}",
                        seed_id, kind, source=domain, exposed=["email"])]
