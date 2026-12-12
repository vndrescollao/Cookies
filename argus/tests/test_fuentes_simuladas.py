"""Fuentes simuladas: deterministas, sin red ni subprocesos, solo perfiles ficticios (ADR 0011)."""
import asyncio
import json
import time

import httpx
import pytest

from argus.core import config
from argus.personas.identity.scope import Scope
from argus.personas.tools import REGISTRY, simulated


def _scope(kind, value):
    return Scope(seeds=[{"kind": kind, "value": value, "id": "s1"}], exp=int(time.time()) + 60)


def _run_all(kind, value):
    sc = _scope(kind, value)
    tools = [t for t in REGISTRY.values() if kind in t.kinds]
    return asyncio.run(_gather(tools, sc, sc.seeds[0]))


async def _gather(tools, sc, seed):
    return await asyncio.gather(*(t.run(sc, seed) for t in tools))


def test_simulated_sources_never_touch_network_or_processes(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("una herramienta intentó salir a la red o ejecutar un programa")
    monkeypatch.setattr(httpx.AsyncClient, "send", boom)
    monkeypatch.setattr(httpx.Client, "send", boom)
    monkeypatch.setattr(asyncio, "create_subprocess_exec", boom)
    for kind, value in [("email", "valentina.rojas@ejemplo.cl"), ("username", "mcontreras-dev"),
                        ("rut", "22222222-2"), ("phone", "+56900000101"), ("name", "Carmen Soto Painemal")]:
        results = _run_all(kind, value)
        assert results and all(r.status == "simulada" for r in results)
        assert any(r.findings for r in results), kind


def test_simulated_sources_are_deterministic():
    a = [[f.to_dict() for f in r.findings] for r in _run_all("email", "valentina.rojas@ejemplo.cl")]
    b = [[f.to_dict() for f in r.findings] for r in _run_all("email", "valentina.rojas@ejemplo.cl")]
    assert a == b and any(a)
    assert all(f["title"].startswith("[SIMULADO]") for fs in a for f in fs)


def test_unknown_seed_gets_nothing_not_invented_data():
    assert all(not r.findings for r in _run_all("email", "nadie@ejemplo.cl"))


def test_scope_still_applies_in_simulation():
    sc = _scope("email", "valentina.rojas@ejemplo.cl")
    tool = REGISTRY["gravatar"]
    res = asyncio.run(tool.run(sc, {"kind": "email", "value": "matias.contreras@ejemplo.cl", "id": "x"}))
    assert res.status == "bloqueada" and not res.findings


def test_real_mode_without_keys_omits_instead_of_inventing(monkeypatch):
    monkeypatch.setattr(config, "FUENTES", "reales")
    res = asyncio.run(REGISTRY["pjud"].run(_scope("rut", "22222222-2"), {"kind": "rut", "value": "22222222-2", "id": "s1"}))
    assert res.status == "omitida" and not res.findings


def test_builtin_profiles_are_valid_and_reference_real_tools():
    simulated.reload()
    ps = simulated.profiles()
    assert len(ps) >= 3
    for p in ps:
        for h in p["hallazgos"]:
            tool = REGISTRY[h["herramienta"]]  # KeyError si la herramienta no existe
            assert h["semilla"] in tool.kinds, (p["id"], h["herramienta"], h["semilla"])


def test_profile_loader_rejects_non_fictitious_and_passwords(tmp_path, monkeypatch):
    base = {"id": "x", "ficticio": True, "nombre": "X", "semillas": {"email": ["x@ejemplo.cl"]},
            "hallazgos": [{"herramienta": "hibp", "semilla": "email", "categoria": "filtracion", "titulo": "t"}]}
    simulated.validate(base)
    with pytest.raises(simulated.ProfileError):
        simulated.validate({**base, "ficticio": False})
    bad = json.loads(json.dumps(base))
    bad["hallazgos"][0]["datos"] = {"password": "123456"}
    with pytest.raises(simulated.ProfileError):
        simulated.validate(bad)


def test_organization_profiles_load_from_env_dir(tmp_path, monkeypatch):
    p = {"id": "org_1", "ficticio": True, "origen": "hackaconce", "nombre": "Perfil Org",
         "semillas": {"email": ["perfil.org@ejemplo.cl"]},
         "hallazgos": [{"herramienta": "gravatar", "semilla": "email", "categoria": "perfil", "titulo": "Foto"}]}
    (tmp_path / "org.json").write_text(json.dumps(p), encoding="utf-8")
    monkeypatch.setenv("ARGUS_PERFILES_DIR", str(tmp_path))
    simulated.reload()
    try:
        res = _run_all("email", "perfil.org@ejemplo.cl")
        assert any(f.tool == "gravatar" for r in res for f in r.findings)
    finally:
        monkeypatch.delenv("ARGUS_PERFILES_DIR")
        simulated.reload()
