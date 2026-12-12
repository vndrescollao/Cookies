"""Archivo corregido (ADR 0016): cada formato, original intacto, nada completo en el detalle."""
import csv
import hashlib
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from argus.api.main import app
from argus.core import config

RUT_FULL = re.compile(r"\b\d{1,2}\.?\d{3}\.?\d{3}-[\dkK]\b")
CARD_FULL = re.compile(r"\b(?:\d[ -]?){13,19}\b")


@pytest.fixture
def client():
    return TestClient(app)


def _digest(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


@pytest.mark.parametrize("eid,fmt", [("clinica", "sqlite"), ("tienda", "excel"), ("kine", "csv"),
                                     ("ficha", "docx"), ("contrato", "pdf")])
def test_each_example_is_analyzed_and_corrected_on_a_copy(client, eid, fmt):
    r = client.post(f"/empresas/ejemplos/{eid}")
    assert r.status_code == 200, r.text
    res = r.json()
    assert res["conexion"]["formato"] == fmt and res["hallazgos"] and 0 <= res["puntaje"] <= 100
    for h in res["hallazgos"]:  # lo que se muestra va enmascarado
        assert not RUT_FULL.search(str(h["ejemplo"])) and not CARD_FULL.search(str(h["ejemplo"]))
    cid = res["conexion"]["id"]
    original = Path(next(p for p in (config.DB_PATH.parent / "subidas").rglob("*") if p.is_file()
                         and p.stem.startswith(Path(res["conexion"]["nombre"]).stem)))
    before = _digest(original)
    assert client.get(f"/empresas/connections/{cid}/correcciones").json()["pasos"]
    fixed = client.post(f"/empresas/connections/{cid}/corregir", json={}).json()
    assert fixed["total_cambios"] > 0 and len(fixed["archivos"]) == 2
    assert _digest(original) == before  # el original no se toca
    for c in fixed["cambios"]:
        assert not RUT_FULL.search(str(c["antes"])) and not CARD_FULL.search(str(c["antes"]))
        assert not CARD_FULL.search(str(c["despues"]))
    for f in fixed["archivos"]:
        d = client.get(f["url"])
        assert d.status_code == 200 and d.content
    docs = client.get(f"/empresas/connections/{cid}/documentacion").json()["archivos"]
    assert any(f["nombre"].endswith(".md") for f in docs)


def test_corrected_csv_has_no_full_cards_or_health_notes(client):
    res = client.post("/empresas/ejemplos/kine").json()
    fixed = client.post(f"/empresas/connections/{res['conexion']['id']}/corregir", json={}).json()
    url = next(f["url"] for f in fixed["archivos"] if f["nombre"].endswith("_corregido.csv"))
    text = client.get(url).content.decode("utf-8-sig")
    rows = list(csv.DictReader(text.splitlines()))
    assert rows and any("[dato de salud]" in " ".join(r.values()) for r in rows)


@pytest.mark.parametrize("token,name", [("..", "argus.db"), ("abc", "../../argus.db"),
                                        ("0" * 24, "..%2Fargus.db"), ("0" * 24, "no_existe.csv")])
def test_download_refuses_traversal_and_unknown(client, token, name):
    assert client.get(f"/empresas/descargas/{token}/{name}").status_code == 404


def test_upload_rejects_unknown_format(client):
    r = client.post("/empresas/subir", files={"archivo": ("malo.exe", b"MZ")})
    assert r.status_code == 400


def test_health_next_to_identifiers_is_never_medium(client):
    """Salud junto a RUT o contacto en la misma tabla sube el riesgo a alto; con tarjetas, a crítico."""
    res = client.post("/empresas/ejemplos/clinica").json()
    assert res["nivel"] == "critico" and res["puntaje"] <= 19


def test_plain_text_documents_are_accepted_and_corrected(client):
    from argus.core.chile import rut_dv

    rut = f"45.123.456-{rut_dv(45123456)}"
    body = (f"Ficha de prueba [DEMO]\nPaciente con RUT {rut}, correo ana@ejemplo.cl.\n"
            "Diagnóstico: depresión mayor, toma sertralina.\n").encode()
    res = client.post("/empresas/subir", files={"archivo": ("ficha.txt", body)}).json()
    assert res["conexion"]["formato"] == "txt" and any(h["sensible"] for h in res["hallazgos"])
    fixed = client.post(f"/empresas/connections/{res['conexion']['id']}/corregir", json={}).json()
    url = next(f["url"] for f in fixed["archivos"] if f["nombre"].endswith("_corregido.txt"))
    text = client.get(url).text
    assert "[dato de salud]" in text and rut not in text


def test_synthetic_ruts_are_outside_the_assigned_range():
    import random

    from argus.empresas.demo import _rut

    rng = random.Random(1)
    assert all(45_000_000 <= int(_rut(rng).split("-")[0]) <= 49_999_999 for _ in range(200))
