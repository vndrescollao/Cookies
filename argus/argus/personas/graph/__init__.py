"""Capa 5 · Grafo de exposición y puntaje de riesgo (NetworkX).

Nodos: tú (centro) → semillas verificadas → hallazgos → datos expuestos.
El riesgo no es la suma de hallazgos: lo que importa son las CADENAS que
permiten encontrarte físicamente o suplantarte (dirección + rutina + foto).
"""
from __future__ import annotations

import networkx as nx

# Peso de cada tipo de dato expuesto (0-10). Claves en minúscula.
WEIGHTS = {
    "direccion": 10, "domicilio": 10, "rutina": 8, "ubicaciones": 7, "rut": 7,
    "passwords": 9, "telefono": 6, "phone numbers": 6, "foto": 4, "location": 4,
    "comuna": 4, "fecha de nacimiento": 6, "dates of birth": 6, "company": 3,
    "email": 3, "email addresses": 3, "nombre": 2, "usuario": 1,
}

CHAINS = [
    ({"direccion", "foto"}, 25, "Tu dirección y tu cara están publicadas: alguien puede reconocerte y llegar a tu casa."),
    ({"ubicaciones", "rutina"}, 20, "Tus reseñas o check-ins revelan una rutina: dónde estás y a qué hora."),
    ({"rut", "direccion"}, 20, "RUT + dirección permiten suplantación en trámites y compras a crédito."),
    ({"passwords", "email"}, 15, "Tu correo aparece en filtraciones con contraseñas: riesgo de toma de cuentas."),
    ({"telefono", "nombre"}, 10, "Teléfono + nombre facilitan estafas por llamada haciéndose pasar por tu banco."),
]

ALIASES = {"domicilio": "direccion", "phone numbers": "telefono", "location": "ubicaciones",
           "email addresses": "email", "dates of birth": "fecha de nacimiento", "display_name": "nombre",
           "fullname": "nombre", "name": "nombre", "image": "foto", "avatar_url": "foto"}


def norm(attr: str) -> str:
    a = attr.strip().lower()
    return ALIASES.get(a, a)


def build(seeds: list[dict], findings: list[dict]) -> nx.DiGraph:
    g = nx.DiGraph()
    g.add_node("yo", label="Tú", type="yo")
    for s in seeds:
        g.add_node(f"seed:{s['id']}", label=f"{s['kind']}: {s['value']}", type="semilla", kind=s["kind"])
        g.add_edge("yo", f"seed:{s['id']}")
    for f in findings:
        if f.get("is_me") is False:
            continue  # homónimos y ruido no entran al grafo
        fid = f"f:{f['id']}"
        g.add_node(fid, label=f["title"], type=f["category"], url=f.get("url", ""), tool=f["tool"],
                   confidence=f.get("confidence"), demo=f.get("demo", False))
        g.add_edge(f"seed:{f['seed_id']}", fid)
        for attr in f.get("exposed", []):
            a = norm(attr)
            g.add_node(f"d:{a}", label=a, type="dato", weight=WEIGHTS.get(a, 2))
            g.add_edge(fid, f"d:{a}")
    return g


def to_json(g: nx.DiGraph) -> dict:
    return {
        "nodes": [{"id": n, **d} for n, d in g.nodes(data=True)],
        "edges": [{"source": a, "target": b} for a, b in g.edges()],
    }


def risk(g: nx.DiGraph) -> dict:
    exposed = {d["label"] for _, d in g.nodes(data=True) if d.get("type") == "dato"}
    findings = [n for n, d in g.nodes(data=True) if d.get("type") not in {"yo", "semilla", "dato"}]
    base = sum(WEIGHTS.get(a, 2) for a in exposed)
    reasons = []
    chain_pts = 0
    for needed, pts, text in CHAINS:
        if needed <= exposed:
            chain_pts += pts
            reasons.append({"puntos": pts, "explicacion": text, "datos": sorted(needed)})
    # cuántas fuentes distintas repiten tus datos (más copias, más difícil borrarlas)
    spread = min(15, len(findings))
    score = min(100, round(base * 0.6 + chain_pts + spread))
    level = "alto" if score >= 60 else "medio" if score >= 30 else "bajo"
    top = sorted(exposed, key=lambda a: -WEIGHTS.get(a, 2))[:6]
    return {"score": score, "level": level, "cadenas": reasons, "datos_expuestos": top,
            "hallazgos": len(findings)}
