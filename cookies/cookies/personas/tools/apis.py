"""Herramientas que son APIs HTTP."""
from __future__ import annotations

import hashlib
from urllib.parse import urlparse

import httpx

from cookies.core import config
from .base import TIMEOUT_API_S, Finding, Tool, clip


def _client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=TIMEOUT_API_S, headers={"User-Agent": config.USER_AGENT},
                             follow_redirects=True)


def _domain(url: str) -> str:
    return urlparse(url).netloc.removeprefix("www.")


class WebSearch(Tool):
    """Buscador web (Brave o Tavily). Busca la semilla exacta entre comillas."""

    name = "web_search"
    label = "Buscador web (Brave / Tavily)"
    kinds = {"email", "phone", "username", "name", "rut"}
    agent = "web"
    url_info = "https://api-dashboard.search.brave.com · https://app.tavily.com"

    def available(self):
        if config.BRAVE_API_KEY or config.TAVILY_API_KEY:
            return True, ""
        return False, "sin BRAVE_API_KEY ni TAVILY_API_KEY"

    @staticmethod
    def _query(kind: str, value: str) -> str:
        if kind == "rut":
            # el RUT aparece con y sin puntos
            num, dv = value.split("-")
            dotted = f"{int(num):,}".replace(",", ".") + f"-{dv}"
            return f'"{value}" OR "{dotted}"'
        return f'"{value}"'

    async def query(self, kind, value, seed_id):
        q = self._query(kind, value)
        async with _client() as c:
            if config.BRAVE_API_KEY:
                r = await c.get("https://api.search.brave.com/res/v1/web/search",
                                params={"q": q, "count": 20, "country": "cl"},
                                headers={"X-Subscription-Token": config.BRAVE_API_KEY})
                r.raise_for_status()
                items = [(i.get("url"), i.get("title"), i.get("description"))
                         for i in r.json().get("web", {}).get("results", [])]
            else:
                r = await c.post("https://api.tavily.com/search",
                                 json={"query": q, "max_results": 20},
                                 headers={"Authorization": f"Bearer {config.TAVILY_API_KEY}"})
                r.raise_for_status()
                items = [(i.get("url"), i.get("title"), i.get("content"))
                         for i in r.json().get("results", [])]
        return [
            Finding(self.name, "mencion", title or url, seed_id, kind, url=url, source=_domain(url),
                    data={"fragmento": clip(snippet, 300)}, exposed=[kind])
            for url, title, snippet in items if url
        ]

    def demo(self, kind, value, seed_id):
        return [
            Finding(self.name, "mencion", f"Nómina de asistentes a seminario 2019 menciona {kind}",
                    seed_id, kind, url="https://ejemplo.cl/seminario-2019.pdf", source="ejemplo.cl",
                    data={"fragmento": "Listado con nombre, correo y comuna"}, exposed=[kind, "comuna"]),
            Finding(self.name, "mencion", "Comentario antiguo en foro de autos", seed_id, kind,
                    url="https://foro-ejemplo.cl/t/12345", source="foro-ejemplo.cl", exposed=[kind]),
        ]


class Gravatar(Tool):
    """Perfil público de Gravatar asociado al correo (sin clave)."""

    name = "gravatar"
    label = "Gravatar"
    kinds = {"email"}
    agent = "social"
    url_info = "https://docs.gravatar.com"

    async def query(self, kind, value, seed_id):
        h = hashlib.sha256(value.strip().lower().encode()).hexdigest()
        async with _client() as c:
            r = await c.get(f"https://api.gravatar.com/v3/profiles/{h}")
        if r.status_code != 200:
            return []
        p = r.json()
        exposed = ["foto"] + [k for k in ("display_name", "location", "job_title", "company") if p.get(k)]
        f = [Finding(self.name, "perfil", f"Perfil Gravatar: {clip(p.get('display_name'), 80)}", seed_id,
                     kind, url=p.get("profile_url", ""), source="gravatar.com",
                     data={k: clip(p.get(k), 120) for k in ("display_name", "location", "job_title",
                                                             "company", "avatar_url") if p.get(k)},
                     exposed=exposed)]
        for acc in p.get("verified_accounts", [])[:20]:
            f.append(Finding(self.name, "cuenta", f"Cuenta vinculada en Gravatar: {clip(acc.get('service_label'), 40)}",
                             seed_id, kind, url=acc.get("url", ""), source=_domain(acc.get("url", "")),
                             exposed=["usuario"]))
        return f

    def demo(self, kind, value, seed_id):
        return [Finding(self.name, "perfil", "Perfil Gravatar con foto y ciudad", seed_id, kind,
                        url="https://gravatar.com/ejemplo", source="gravatar.com",
                        data={"location": "Concepción"}, exposed=["foto", "location"])]


class GitHub(Tool):
    """Perfil público de GitHub para un usuario verificado."""

    name = "github"
    label = "GitHub API"
    kinds = {"username"}
    agent = "social"
    url_info = "https://docs.github.com/rest"

    async def query(self, kind, value, seed_id):
        headers = {"Accept": "application/vnd.github+json"}
        if config.GITHUB_TOKEN:
            headers["Authorization"] = f"Bearer {config.GITHUB_TOKEN}"
        async with _client() as c:
            r = await c.get(f"https://api.github.com/users/{value}", headers=headers)
            if r.status_code == 404:
                return []
            r.raise_for_status()
            u = r.json()
        fields = {k: clip(u.get(k), 120) for k in ("name", "company", "blog", "location", "email",
                                                   "bio", "twitter_username") if u.get(k)}
        out = [Finding(self.name, "perfil", f"GitHub: {value}", seed_id, kind, url=u.get("html_url", ""),
                       source="github.com", data=fields, exposed=list(fields) + ["foto"])]
        if u.get("blog"):
            blog = u["blog"] if u["blog"].startswith("http") else "https://" + u["blog"]
            out.append(Finding(self.name, "cuenta", "Sitio personal enlazado desde GitHub", seed_id, kind,
                               url=blog, source=_domain(blog), exposed=["sitio"]))
        return out

    def demo(self, kind, value, seed_id):
        return [Finding(self.name, "perfil", f"GitHub: {value}", seed_id, kind,
                        url=f"https://github.com/{value}", source="github.com",
                        data={"location": "Chile", "company": "Universidad"}, exposed=["location", "company"])]


class HIBP(Tool):
    """Have I Been Pwned: en qué filtraciones aparece el correo.

    Solo se muestran el nombre de la filtración, su fecha y los TIPOS de datos
    expuestos. Cookies nunca obtiene ni muestra contraseñas filtradas.
    """

    name = "hibp"
    label = "Have I Been Pwned"
    kinds = {"email"}
    agent = "breach"
    url_info = "https://haveibeenpwned.com/API/v3"

    def available(self):
        return (True, "") if config.HIBP_API_KEY else (False, "sin HIBP_API_KEY")

    async def query(self, kind, value, seed_id):
        async with _client() as c:
            r = await c.get(f"https://haveibeenpwned.com/api/v3/breachedaccount/{value}",
                            params={"truncateResponse": "false"},
                            headers={"hibp-api-key": config.HIBP_API_KEY})
        if r.status_code == 404:
            return []
        r.raise_for_status()
        return [
            Finding(self.name, "filtracion", f"Filtración: {clip(b.get('Title'), 80)} ({b.get('BreachDate', '')[:4]})",
                    seed_id, kind, url=f"https://haveibeenpwned.com/PwnedWebsites#{b.get('Name')}",
                    source=clip(b.get("Domain"), 80),
                    data={"fecha": b.get("BreachDate"), "datos": [clip(d, 40) for d in b.get("DataClasses", [])][:15]},
                    exposed=[clip(d, 40) for d in b.get("DataClasses", [])][:15])
            for b in r.json()[:50]
        ]

    def demo(self, kind, value, seed_id):
        return [Finding(self.name, "filtracion", "Filtración: ServicioEjemplo (2021)", seed_id, kind,
                        url="https://haveibeenpwned.com/PwnedWebsites", source="servicioejemplo.com",
                        data={"fecha": "2021-03-10", "datos": ["Email addresses", "Phone numbers", "Passwords"]},
                        exposed=["Email addresses", "Phone numbers", "Passwords"])]


class MercadoPublico(Tool):
    """Registro de proveedores del Estado (ChileCompra) por RUT."""

    name = "mercado_publico"
    label = "Mercado Público (proveedores)"
    kinds = {"rut"}
    agent = "chile"
    url_info = "https://api.mercadopublico.cl"

    def available(self):
        return (True, "") if config.MERCADOPUBLICO_TICKET else (False, "sin MERCADOPUBLICO_TICKET")

    async def query(self, kind, value, seed_id):
        num, dv = value.split("-")
        dotted = f"{int(num):,}".replace(",", ".") + f"-{dv}"
        async with _client() as c:
            r = await c.get("https://api.mercadopublico.cl/servicios/v1/Publico/Empresas/BuscarProveedor",
                            params={"rutempresaproveedor": dotted, "ticket": config.MERCADOPUBLICO_TICKET})
        r.raise_for_status()
        out = []
        for e in (r.json().get("listaEmpresas") or [])[:10]:
            out.append(Finding(self.name, "registro_publico",
                               f"Proveedor del Estado: {clip(e.get('NombreEmpresa'), 80)}", seed_id, kind,
                               url="https://www.mercadopublico.cl", source="mercadopublico.cl",
                               data={"codigo": clip(e.get("CodigoEmpresa"), 20)}, exposed=["rut", "nombre"]))
        return out

    def demo(self, kind, value, seed_id):
        return [Finding(self.name, "registro_publico", "Proveedor del Estado: persona natural", seed_id, kind,
                        url="https://www.mercadopublico.cl", source="mercadopublico.cl",
                        data={"rubro": "Servicios profesionales"}, exposed=["rut", "nombre", "rubro"])]
